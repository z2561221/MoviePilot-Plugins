"""用原生宿主检查独立片名、TMDB 目标及消息恢复后的 Telegram 排版。"""

import html
from dataclasses import replace
from html.parser import HTMLParser

import pytest
from app.plugins.agentrank.model import notification as fmt


class TitleParser(HTMLParser):
    """记录链接所在容器，避免片名进入字段表或引用块。"""

    def __init__(self):
        """初始化 HTML 容器栈与链接记录。"""
        super().__init__(convert_charrefs=True)
        self.stack = []
        self.links = []

    def handle_starttag(self, tag, attrs):
        """记录每个链接的父容器，不把空元素压入栈。"""
        if tag == "a":
            self.links.append((dict(attrs)["href"], tuple(self.stack)))
        if tag not in {"br", "img"}:
            self.stack.append(tag)

    def handle_endtag(self, tag):
        """要求标签完整闭合。"""
        assert self.stack.pop() == tag


@pytest.mark.parametrize("kind", ["board_selection", "board_summary"])
def test_board_titles_are_links_above_each_reason_after_host_restore(kind):
    """宿主恢复后片名为普通字号链接，每部推荐和简介仍在独立说明框。"""
    if not fmt.supports_rich_plugin_notice():
        pytest.skip("此宿主没有结构化通知 SDK")
    from app.adapters.external.telegram import telegram_notification_rich_payload
    from app.schemas.message import Message
    from app.schemas.types import ContentType, NotificationChannel

    items = [
        {"candidate_id": "tmdb:movie:1", "title": "电影 <甲>&", "year": 2026,
         "media_type": "anime", "reason": "理由甲 <安全>", "summary": "简介甲"},
        {"candidate_id": "tmdb:tv:2", "title": "剧集乙", "year": 2025,
         "media_type": "tv", "reason": "理由乙", "summary": "简介乙"},
    ]
    card = (fmt.build_board_selection_card(title=fmt.BOARD_SELECTION_TITLE,
            selected_ids=["tmdb:movie:1"], items=items) if kind == "board_selection"
            else fmt.build_board_summary_card(agent_name="示例", count=2, items=items))
    payload = card.rich_payload()
    # 原生结构化链接会进入字段表，显式 HTML 必须成为 Telegram 的实际来源。
    assert payload["rich_content"] is None
    message = Message(ctype=ContentType.PluginMessage, channel=NotificationChannel.Telegram, **payload)
    restored = Message.model_validate(message.model_dump(mode="json"))
    source, source_format, _ = telegram_notification_rich_payload(restored)
    assert source_format == "html"
    parser = TitleParser()
    parser.feed(source)
    parser.close()
    assert not parser.stack
    assert [url for url, _ in parser.links] == [
        "https://www.themoviedb.org/movie/1", "https://www.themoviedb.org/tv/2",
    ]
    assert all("b" in parents and not {"h1", "h2", "h3", "table", "blockquote"}.intersection(parents)
               for _, parents in parser.links)
    assert source.index("电影 &lt;甲&gt;&amp;") < source.index("理由甲 &lt;安全&gt;") < source.index("剧集乙")
    assert source.index("理由甲 &lt;安全&gt;") < source.index("简介甲") < source.index("剧集乙")
    assert source.index("剧集乙") < source.index("理由乙") < source.index("简介乙")
    assert source.count("<blockquote>") == 2
    assert "<blockquote>推荐：理由甲 &lt;安全&gt;<br>简介：简介甲</blockquote>" in source
    assert "<blockquote>推荐：理由乙<br>简介：简介乙</blockquote>" in source
    assert "<blockquote expandable>" not in source
    if kind == "board_selection":
        assert "2026　✓" in source
    preview = Message(ctype=ContentType.PluginMessage, channel=NotificationChannel.Telegram,
                      title=card.title, text=card.content().plain_text(), rich_content=card.content())
    preview_source, preview_format, _ = telegram_notification_rich_payload(preview)
    assert preview_format == "html" and preview_source == source


@pytest.mark.parametrize(("item", "expected"), [
    ({"media_source": "themoviedb", "media_id": "12", "media_type": "电影"}, "movie/12"),
    ({"media_source": "tmdb", "media_id": "13", "media_type": "电视剧"}, "tv/13"),
    ({"candidate_id": "tmdb:movie:14", "media_type": "anime"}, "movie/14"),
    ({"source_ids": {"themoviedb_id": "15"}, "media_type": "tv"}, "tv/15"),
    ({"source_ids": {"tmdb": "0"}, "media_type": "movie"}, None),
    ({"source_ids": {"tmdb": "１２"}, "media_type": "movie"}, None),
    ({"source_ids": {"douban": "16"}, "media_type": "movie"}, None),
    ({"source_ids": ["invalid"], "media_type": "movie"}, None),
    ({"source_ids": {"tmdb": "17"}, "media_type": "unknown"}, None),
])
def test_tmdb_title_uses_proven_source_and_movie_tv_identity(item, expected):
    """不能把其他来源的数字、未知类型或无效 ID 拼成 TMDB 页面。"""
    result = fmt._tmdb_link(item, 1, "片名")
    assert result == (("01　片名", "https://www.themoviedb.org/" + expected) if expected else None)


def test_board_html_keeps_unlinked_titles_and_escapes_dynamic_text():
    """没有可靠 TMDB 身份也保留独立片名，动态文本不得变成 HTML。"""
    card = fmt.build_board_summary_card(agent_name="示例", count=1, items=[
        {"title": "<script>片名</script>", "reason": "<a href='bad'>推荐</a>", "summary": "简介"},
    ])
    source = card.telegram_html_source()
    assert "<p><b>01　&lt;script&gt;片名&lt;/script&gt;</b></p>" in source
    assert html.escape("<a href='bad'>推荐</a>", quote=False) in source
    assert "<script>" not in source and '<a href="bad"' not in source


def test_static_board_sample_title_override_keeps_links_and_plain_data():
    """预览自定义标题仍保留逐部链接，样本不携带额外业务对象字段。"""
    if not fmt.supports_rich_plugin_notice():
        pytest.skip("此宿主没有结构化通知 SDK")
    from app.plugins.agentrank.model.notification_types import build_notification_types
    from app.schemas.notification import NotificationTextFormat

    sample = build_notification_types()[0].sample
    content = replace(sample.content, title="自定义标题")
    source = content.render(NotificationTextFormat.RICH_HTML)
    assert source.startswith("<h3>自定义标题</h3>")
    assert source.count('<p><b><a href="https://www.themoviedb.org/movie/') == 5
    assert source.count("<blockquote>") == 5
    assert "<blockquote expandable>" not in source
    assert set(content.to_dict()) == {"title", "fields", "blocks", "links"}
