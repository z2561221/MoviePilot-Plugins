"""C4 转种通过真实元数据核验等价 hash 和续办目标。"""

import hashlib
import threading
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from app.plugins.downloadmanagerlocal.service import rename, transfer
from app.schemas.types import MediaType
from bencode import bencode


@pytest.fixture
def make_transfer_case(monkeypatch, tmp_path):
    """源任务用 qB 字典，目标分别模拟 qB 和 Transmission 的原生 ID 查询。"""
    def make(kind="v2", source_form="short", target_form="full", target_kind="qbittorrent"):
        info = {b"name": b"Example.2026.1080p", b"piece length": 16384,
                b"meta version": 2, b"file tree": {b"Example.mkv": {b"": {b"length": 1}}}}
        if kind == "hybrid":
            info.update({b"length": 1, b"pieces": b"a" * 20})
        raw = bencode(info)
        full = hashlib.sha256(raw).hexdigest()
        hashes = {"full": full, "short": full[:40], "v1": hashlib.sha1(raw).hexdigest()}
        source_hash, target_hash = hashes[source_form], hashes[target_form]
        content = bencode({b"announce": b"https://tracker.invalid/announce", b"info": info})
        (tmp_path / f"{source_hash}.torrent").write_bytes(content)
        source_task = {"hash": source_hash, "name": "Example.2026.1080p", "save_path": "/source",
                       "added_on": 12, "state": "uploading", "progress": 1, "total_size": 1}
        data = {}
        deleted, queried = [], []
        target_ids = {target_hash}

        def query(ids=None):
            queried.append(list(ids) if ids is not None else None)
            matched = target_ids if ids is None else target_ids.intersection(ids)
            if target_kind == "qbittorrent":
                return [{"hash": value, "name": "Example.2026.1080p"} for value in matched], False
            return [SimpleNamespace(hashString=value, name="Example.2026.1080p") for value in matched], False

        source = SimpleNamespace(name="source", type="qbittorrent", instance=SimpleNamespace(
            get_completed_torrents=lambda: [source_task],
            delete_torrents=lambda **kwargs: deleted.extend(kwargs["ids"]) or True,
        ))
        target = SimpleNamespace(name="target", type=target_kind, instance=SimpleNamespace(get_torrents=query))
        plugin = SimpleNamespace(
            _event=threading.Event(), _transfer_stop_generation=0,
            _fromdownloader="source", _todownloader="target", _fromtorrentpath=str(tmp_path),
            _nopaths="", _includecategory="", _nolabels="", _includelabels="",
            _transferemptylabel=True, _deleteduplicate=True, _deletesource=True,
            _seed_skipverify=True, _seed_autostart=False,
            _frompath="/source", _topath="/target", _notify=False,
            service_info=lambda name: source if name == "source" else target,
            get_hash=lambda task, _kind: task["hash"],
            get_save_path=lambda task, _kind: task["save_path"],
            get_label=lambda *_args: [], get_category=lambda *_args: "",
            convert_save_path=lambda *_args: "/target",
            get_data=lambda key=None: data.get(key) if key is not None else data,
            save_data=lambda key, value: data.__setitem__(key, value),
            _register_seed_recheck=Mock(), _retry_failed_renames=Mock(),
        )
        add = Mock(return_value=target_hash)
        processed = Mock(return_value=True)
        monkeypatch.setattr(transfer, "download_torrent", add)
        monkeypatch.setattr(transfer, "post_transfer_process", processed)
        monkeypatch.setattr(transfer, "is_downloader_type", lambda kind, service: kind == service.type)
        return SimpleNamespace(plugin=plugin, hashes=hashes, source_hash=source_hash, target_hash=target_hash,
                               source=source, target=target, data=data, deleted=deleted, queried=queried,
                               add=add, processed=processed, target_ids=target_ids, content=content)
    return make


@pytest.mark.parametrize("target_kind", ["qbittorrent", "transmission"])
@pytest.mark.parametrize(("kind", "source_form", "target_form"), [
    ("v2", "short", "full"), ("v2", "full", "short"),
    ("hybrid", "v1", "full"), ("hybrid", "v1", "short"),
    ("hybrid", "full", "v1"), ("hybrid", "short", "v1"),
])
def test_transfer_deduplicates_equivalent_v2_and_hybrid_identities(
    make_transfer_case, kind, source_form, target_form, target_kind,
):
    """同一 info 的 v1、完整 v2 和截断 v2 身份不能触发再次添加。"""
    case = make_transfer_case(kind, source_form, target_form, target_kind)
    transfer.transfer(case.plugin)
    case.add.assert_not_called()
    assert case.deleted == [case.source_hash]
    case.processed.assert_not_called()


def test_transfer_resumes_saved_target_when_its_native_hash_differs(make_transfer_case):
    """旧续办记录存的是目标 ID，重试必须使用它完成后处理。"""
    case = make_transfer_case("hybrid", "v1", "full")
    case.data[f"source-{case.source_hash}"] = {
        "to_download": "target", "to_download_id": case.target_hash,
        "transfer_state": "stopped_after_add", "delete_source": False,
    }
    transfer.transfer(case.plugin)
    case.add.assert_not_called()
    case.processed.assert_called_once_with(case.plugin, case.target, case.target_hash, 0)
    assert case.data[f"source-{case.source_hash}"]["transfer_state"] == "completed"
    assert case.deleted == [case.source_hash]


def test_failed_equivalent_hash_query_preserves_source(make_transfer_case):
    """等价身份查询的通信失败不能作为目标不存在的证据。"""
    case = make_transfer_case()
    case.target.instance.get_torrents = Mock(return_value=([], True))
    transfer.transfer(case.plugin)
    case.add.assert_not_called()
    assert case.deleted == []


def test_unrelated_target_hash_is_not_treated_as_a_duplicate(make_transfer_case):
    """同长的另一个 hash 无法通过本种元数据身份核验。"""
    case = make_transfer_case()
    case.target_ids.clear()
    case.target_ids.add("f" * 64)
    transfer.transfer(case.plugin)
    case.add.assert_called_once()
    assert case.deleted == [case.source_hash]


def test_invalid_source_metadata_cannot_authorize_duplicate_deletion(make_transfer_case, tmp_path):
    """确认等价关系必须使用可信元数据，不能只截取任意 hash 前缀。"""
    case = make_transfer_case()
    (tmp_path / f"{case.source_hash}.torrent").write_bytes(b"not a torrent")
    transfer.transfer(case.plugin)
    case.add.assert_not_called()
    assert case.deleted == []


@pytest.mark.parametrize("row_format", ["mapping", "host_rows"])
def test_original_name_lookup_follows_saved_source_and_target_hashes(
    make_transfer_case, monkeypatch, row_format,
):
    """目标 ID 不同也应从唯一转种关系找回源种子文件中的发布名。"""
    case = make_transfer_case("hybrid", "v1", "full")
    case.data[f"source-{case.source_hash}"] = {
        "to_download": "target", "to_download_id": case.target_hash, "transfer_state": "completed",
    }
    if row_format == "host_rows":
        case.plugin.get_data = lambda key=None: (
            case.data.get(key) if key is not None
            else [SimpleNamespace(key=key, value=value) for key, value in case.data.items()]
        )
    monkeypatch.setattr(rename, "get_download_history_by_hash", lambda _hash: None)
    assert rename.resolve_retry_original_name(case.plugin, case.target_hash, "") == "Example.2026.1080p"


@pytest.mark.parametrize("change", ["other_downloader", "retired", "ambiguous"])
def test_original_name_lookup_rejects_unrelated_or_ambiguous_transfer_records(
    make_transfer_case, monkeypatch, change,
):
    """不同目标下载器、退役关系或多个来源均不能提供猜测的发布名。"""
    case = make_transfer_case("hybrid", "v1", "full")
    record = {"to_download": "target", "to_download_id": case.target_hash, "transfer_state": "completed"}
    case.data[f"source-{case.source_hash}"] = record
    if change == "other_downloader":
        record["to_download"] = "another-target"
    elif change == "retired":
        record["auto_delete_retired"] = True
    else:
        case.data[f"source-{'e' * 40}"] = dict(record)
    monkeypatch.setattr(rename, "get_download_history_by_hash", lambda _hash: None)
    assert rename.resolve_retry_original_name(case.plugin, case.target_hash, "") == ""


def test_rename_uses_original_download_history_after_hash_changes(make_transfer_case, monkeypatch):
    """重命名优先沿已保存关系读取源下载媒体身份，下载器写入仍使用目标 ID。"""
    case = make_transfer_case("hybrid", "v1", "full")
    case.data[f"source-{case.source_hash}"] = {
        "to_download": "target", "to_download_id": case.target_hash, "transfer_state": "completed",
    }
    history = SimpleNamespace(type=MediaType.MOVIE.value, torrent_name="Example.2026.1080p",
                              media_source="tmdb", media_id="123", seasons="", episodes="")
    monkeypatch.setattr(rename, "get_download_history_by_hash", lambda identity: history if identity == case.source_hash else None)
    monkeypatch.setattr(rename, "_build_rename_meta", lambda _name, _history: object())
    monkeypatch.setattr(
        rename, "resolve_media_identity",
        lambda *, media_source, media_id: (media_source, media_id),
    )
    monkeypatch.setattr(rename, "format_torrent_name", lambda *_args: "Human title (2026)")
    recognize = Mock(return_value=SimpleNamespace(type=MediaType.MOVIE))
    case.plugin.chain = SimpleNamespace(recognize_media=recognize)
    case.plugin._rename_exclude_dirs = ""
    case.plugin._rename_movie_format = "{{ title }}"
    case.plugin._rename_tv_format = "{{ title }}"
    rename_call = Mock()
    case.target.instance.qbc = SimpleNamespace(torrents_rename=rename_call)
    assert rename.rename_torrent(
        case.plugin, case.target.instance, "qbittorrent", case.target_hash, "Example.2026.1080p", "/target",
    ) is True
    assert recognize.call_args.kwargs["media_source"] == "tmdb"
    assert str(recognize.call_args.kwargs["media_id"]) == "123"
    rename_call.assert_called_once_with(torrent_hash=case.target_hash, new_torrent_name="Human title (2026)")
