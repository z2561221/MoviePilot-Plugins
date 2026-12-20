"""board_store 子域操作；共享门面实例的状态、锁与兼容方法，不反向导入门面。"""

import copy
from typing import Any, Dict, Iterable, List, Mapping, Optional
from ..model.analysis import RecommendationAnalysis
from ..model.archive import ArchiveFeedback
from ..model.profile import UserProfile
from ..model.board import RecommendationBoard
from ..model.feedback import BoardConsumption
from ..model.outcome import OutcomeAttribution
from ..model.run import RecommendationRun


def load_outcome_attributions(
    self, profile_id: str, *, strict: bool = False
) -> List[OutcomeAttribution]:
    """读取 profile 隔离的结果归因；严格模式拒绝覆盖损坏数据。"""
    target = str(profile_id or "").strip()
    key = self._learning_key("attribution", target)
    raw = self._plugin.get_data(key=key)
    if raw is None:
        return []
    if not isinstance(raw, list):
        self._record_recovery(
            key, "ignored_corrupt_data", "outcome attribution must be a list"
        )
        if strict:
            raise ValueError("outcome attribution data is corrupt")
        return []
    records: List[OutcomeAttribution] = []
    for value in raw:
        try:
            record = OutcomeAttribution.from_dict(value)
            if record.profile_id != target:
                raise ValueError("outcome attribution profile_id mismatch")
        except (TypeError, ValueError, KeyError) as error:
            self._record_recovery(key, "ignored_corrupt_item", str(error))
            if strict:
                raise ValueError("outcome attribution item is corrupt") from error
            continue
        records.append(record)
    return records

def save_outcome_attributions(
    self,
    profile_id: str,
    records: Iterable[OutcomeAttribution],
    *,
    limit: int = 500,
) -> None:
    """原子保存有界归因列表并拒绝重复 ID 或跨 profile 数据。"""
    target = str(profile_id or "").strip()
    values = list(records or ())
    if any(
        not isinstance(item, OutcomeAttribution) or item.profile_id != target
        for item in values
    ):
        raise ValueError("outcome attribution profile scope mismatch")
    attribution_ids = [item.attribution_id for item in values]
    if len(set(attribution_ids)) != len(attribution_ids):
        raise ValueError("outcome attribution ids must be unique")
    keep_limit = max(1, min(int(limit), 100000))
    retained = values[-keep_limit:]
    key = self._learning_key("attribution", target)
    self._atomic_raw_update(
        updates={key: [item.to_dict() for item in retained]},
        recovery_key=key,
        action="outcome_attribution_save_failed",
    )

def _load_board_consumptions(self, profile_id: str) -> List[BoardConsumption]:
    """读取当前 profile 的榜单消费记录并忽略损坏或串 profile 数据。"""
    key = self._learning_key("board_consumption", profile_id)
    raw = self._plugin.get_data(key=key)
    values = list(raw.values()) if isinstance(raw, Mapping) else raw
    if not isinstance(values, list):
        if raw is not None:
            self._record_recovery(
                key, "ignored_corrupt_data", "consumption must be a list"
            )
        return []
    result: List[BoardConsumption] = []
    for value in values:
        try:
            current = BoardConsumption.from_dict(value)
            if current.profile_id != str(profile_id):
                raise ValueError("board consumption profile mismatch")
        except (TypeError, ValueError, KeyError) as error:
            self._record_recovery(key, "ignored_corrupt_item", str(error))
            continue
        result.append(current)
    return result

def load_board_consumptions(
    self, profile_id: str, *, limit: Optional[int] = None
) -> List[BoardConsumption]:
    """读取当前 profile 最近的榜单消费记录。"""
    with self._feedback_lock(profile_id):
        items = self._load_board_consumptions(profile_id)
    items.sort(
        key=lambda item: (
            item.last_interaction_at or item.exposed_at,
            item.run_id,
            item.board_revision,
        ),
        reverse=True,
    )
    return items[: max(0, int(limit))] if limit is not None else items

def load_board_consumption(
    self, profile_id: str, run_id: str, board_revision: int
) -> Optional[BoardConsumption]:
    """按 run_id 与 board revision 读取一条榜单消费记录。"""
    target_run = str(run_id or "").strip()
    target_revision = max(1, int(board_revision or 1))
    for item in self.load_board_consumptions(profile_id):
        if item.run_id == target_run and item.board_revision == target_revision:
            return item
    return None

def save_board_consumption(self, consumption: BoardConsumption) -> BoardConsumption:
    """幂等保存榜单消费记录并保留有界历史。"""
    if not isinstance(consumption, BoardConsumption):
        raise TypeError("consumption must be BoardConsumption")
    profile_id = consumption.profile_id
    key = self._learning_key("board_consumption", profile_id)
    with self._feedback_lock(profile_id):
        items = self._load_board_consumptions(profile_id)
        replaced = False
        retained: List[BoardConsumption] = []
        for item in items:
            if (
                item.run_id == consumption.run_id
                and item.board_revision == consumption.board_revision
            ):
                if not replaced:
                    retained.append(consumption)
                    replaced = True
            else:
                retained.append(item)
        if not replaced:
            retained.append(consumption)
        retained.sort(
            key=lambda item: (
                item.last_interaction_at or item.exposed_at,
                item.run_id,
                item.board_revision,
            ),
            reverse=True,
        )
        self._plugin.save_data(
            key=key,
            value=[item.to_dict() for item in retained[: self._history_limit]],
        )
    return consumption

def record_board_exposure(
    self,
    profile_id: str,
    run_id: str,
    board_revision: int,
    candidate_ids: Iterable[Any],
    observed_at: str,
) -> BoardConsumption:
    """记录一次真实页面曝光；同一榜单 revision 重复上报保持幂等。"""
    target = str(profile_id or "").strip()
    with self._feedback_lock(target):
        current = self.load_board_consumption(target, run_id, board_revision)
        if current is None:
            current = BoardConsumption(
                profile_id=target,
                run_id=str(run_id or "").strip(),
                board_revision=board_revision,
            )
        return self.save_board_consumption(
            current.with_exposure(candidate_ids, observed_at)
        )

def record_board_detail_opened(
    self,
    profile_id: str,
    run_id: str,
    board_revision: int,
    candidate_id: str,
    observed_at: str,
) -> BoardConsumption:
    """幂等记录当前榜单某个候选的详情打开。"""
    target = str(profile_id or "").strip()
    with self._feedback_lock(target):
        current = self.load_board_consumption(target, run_id, board_revision)
        if current is None:
            current = BoardConsumption(
                profile_id=target,
                run_id=str(run_id or "").strip(),
                board_revision=board_revision,
            )
        return self.save_board_consumption(
            current.with_detail_opened(candidate_id, observed_at)
        )

def record_board_interaction(
    self,
    profile_id: str,
    run_id: str,
    board_revision: int,
    kind: str,
    observed_at: str,
) -> BoardConsumption:
    """记录榜单上的结果交互状态，不改变反馈事件语义。"""
    target = str(profile_id or "").strip()
    with self._feedback_lock(target):
        current = self.load_board_consumption(target, run_id, board_revision)
        if current is None:
            current = BoardConsumption(
                profile_id=target,
                run_id=str(run_id or "").strip(),
                board_revision=board_revision,
            )
        return self.save_board_consumption(
            current.with_interaction(kind, observed_at)
        )

def save_board(self, board: RecommendationBoard) -> None:
    """保存当前用户榜单。"""
    board_key = self._profile_key("recommendation_board", board.profile_id)
    history_key = self._board_history_key(board.profile_id)
    with self._board_archive_lock, self._feedback_lock(board.profile_id):
        self._atomic_raw_update(
            updates={
                board_key: board.to_dict(),
                history_key: self._board_history_after_save(board),
            },
            recovery_key=board_key,
            action="recommendation_board_write_failed",
        )

def load_board(self, profile_id: str) -> Optional[RecommendationBoard]:
    """读取当前用户榜单；损坏或不存在时返回空。"""
    return self._load_scoped_model(
        self._profile_key("recommendation_board", profile_id),
        RecommendationBoard,
        profile_id,
    )

def _board_history_after_save(
    self, board: RecommendationBoard
) -> List[Dict[str, Any]]:
    """基于当前原始快照生成幂等的历史榜单列表。"""
    key = self._board_history_key(board.profile_id)
    raw_history = self._plugin.get_data(key=key)
    if raw_history is None:
        history: List[Any] = []
    elif isinstance(raw_history, list):
        history = list(raw_history)
    else:
        self._record_recovery(
            key, "ignored_corrupt_data", "board history must be a list"
        )
        history = []
    run_id = str(board.run_id or "").strip()
    if run_id and board.recommendations:
        has_snapshot = any(
            isinstance(item, Mapping)
            and str(item.get("profile_id") or "").strip() == board.profile_id
            and str(item.get("run_id") or "").strip() == run_id
            for item in history
        )
        if not has_snapshot:
            # 深拷贝避免测试替身或宿主缓存继续持有可变 board 引用。
            history.insert(0, copy.deepcopy(board.to_dict()))
    return history[: self._history_limit]

def load_board_history(self, profile_id: str) -> List[RecommendationBoard]:
    """容错读取当前用户的历史榜单快照。"""
    target = str(profile_id or "").strip()
    key = self._board_history_key(target)
    value = self._plugin.get_data(key=key)
    if value is None:
        return []
    if not isinstance(value, list):
        self._record_recovery(
            key, "ignored_corrupt_data", "board history must be a list"
        )
        return []
    result: List[RecommendationBoard] = []
    for item in value[: self._history_limit]:
        try:
            board = RecommendationBoard.from_dict(item)
            if board.profile_id != target:
                raise ValueError("board history profile_id mismatch")
        except (TypeError, ValueError, KeyError) as error:
            self._record_recovery(key, "ignored_corrupt_item", str(error))
            continue
        result.append(board)
    return result

def append_run(self, run: RecommendationRun) -> None:
    """把运行记录写入对应用户历史头部并执行上限裁剪。"""
    key = self._profile_key("run_history", run.profile_id)
    raw_history = self._plugin.get_data(key=key)
    history = list(raw_history) if isinstance(raw_history, list) else []
    history.insert(0, run.to_dict())
    self._plugin.save_data(key=key, value=history[: self._history_limit])

def load_run_history(self, profile_id: str) -> List[RecommendationRun]:
    """容错读取当前用户的有界运行历史。"""
    key = self._profile_key("run_history", profile_id)
    value = self._plugin.get_data(key=key)
    if value is None:
        return []
    if not isinstance(value, list):
        self._record_recovery(key, "ignored_corrupt_data", "history must be a list")
        return []
    result: List[RecommendationRun] = []
    for item in value[: self._history_limit]:
        try:
            run = RecommendationRun.from_dict(item)
        except (TypeError, ValueError, KeyError) as error:
            self._record_recovery(key, "ignored_corrupt_item", str(error))
            continue
        if run.profile_id == profile_id:
            result.append(run)
        else:
            self._record_recovery(key, "ignored_cross_profile_item", run.profile_id)
    return result

def annotate_run(
    self,
    profile_id: str,
    run_id: str,
    status: str,
    metrics: Dict[str, Any] = None,
    errors: List[str] = None,
) -> bool:
    """更新指定运行记录的状态与后处理证据。"""
    key = self._profile_key("run_history", profile_id)
    value = self._plugin.get_data(key=key)
    if not isinstance(value, list):
        return False
    changed = False
    updated: List[Any] = []
    for item in value:
        if (
            not changed
            and isinstance(item, Mapping)
            and str(item.get("profile_id") or "") == profile_id
            and str(item.get("run_id") or "") == run_id
        ):
            current = dict(item)
            current["status"] = status
            current_metrics = dict(current.get("metrics") or {})
            current_metrics.update(metrics or {})
            current["metrics"] = current_metrics
            current_errors = [str(error) for error in current.get("errors") or []]
            current_errors.extend(str(error) for error in errors or [])
            current["errors"] = current_errors
            updated.append(current)
            changed = True
        else:
            updated.append(item)
    if changed:
        self._plugin.save_data(key=key, value=updated[: self._history_limit])
    return changed


def save_board_with_recommendation_analyses(
    self,
    board: RecommendationBoard,
    analyses: Iterable[RecommendationAnalysis],
    *,
    limit: int = 500,
    archive: ArchiveFeedback = None,
) -> None:
    """原子保存榜单与同轮分析，并可一并替换忽略归档。"""
    if archive is not None and archive.profile_id != board.profile_id:
        raise ValueError("board and archive profile_id mismatch")
    values = list(analyses or ())
    expected = {item.candidate_id: item.analysis_id for item in board.recommendations}
    actual: Dict[str, str] = {}
    for analysis in values:
        if not isinstance(analysis, RecommendationAnalysis):
            raise TypeError("analyses must contain RecommendationAnalysis")
        if analysis.profile_id != board.profile_id or analysis.run_id != board.run_id:
            raise ValueError("board and recommendation analysis scope mismatch")
        actual[analysis.candidate_id] = analysis.analysis_id
    if (
        actual != expected
        or len(actual) != len(values)
        or len(expected) != len(board.recommendations)
    ):
        raise ValueError("board recommendation analyses are incomplete")
    keep_limit = max(len(values), min(max(1, int(limit)), 100000))
    board_key = self._profile_key("recommendation_board", board.profile_id)
    analysis_key = self._learning_key("agent_analysis", board.profile_id)
    with self._board_archive_lock, self._feedback_lock(board.profile_id):
        raw = self._plugin.get_data(key=analysis_key)
        if raw is None:
            items: List[Any] = []
        elif isinstance(raw, list):
            items = list(raw)
        else:
            self._record_recovery(
                analysis_key,
                "ignored_corrupt_data",
                "agent analysis must be a list",
            )
            raise ValueError("agent analysis data is corrupt")
        replacement_ids = {analysis.analysis_id for analysis in values}
        retained = [
            item
            for item in items
            if not (
                isinstance(item, Mapping)
                and str(item.get("record_type") or "")
                == "recommendation_analysis"
                and str(item.get("analysis_id") or "") in replacement_ids
            )
        ]
        retained.extend(analysis.to_dict() for analysis in values)
        updates = {
            board_key: board.to_dict(),
            analysis_key: retained[-keep_limit:],
            self._board_history_key(board.profile_id): self._board_history_after_save(
                board
            ),
        }
        if archive is not None:
            updates[self._profile_key("archive", board.profile_id)] = (
                archive.to_dict()
            )
        self._atomic_raw_update(
            updates=updates,
            recovery_key=analysis_key,
            action="recommendation_analysis_write_failed",
        )


def save_board_and_archive(
    self, board: RecommendationBoard, archive: ArchiveFeedback
) -> None:
    """原子替换同一用户的榜单和归档，失败时恢复两者。"""
    if board.profile_id != archive.profile_id:
        raise ValueError("board and archive profile_id mismatch")
    board_key = self._profile_key("recommendation_board", board.profile_id)
    archive_key = self._profile_key("archive", archive.profile_id)
    history_key = self._board_history_key(board.profile_id)
    with self._board_archive_lock, self._feedback_lock(board.profile_id):
        self._atomic_raw_update(
            updates={
                board_key: board.to_dict(),
                archive_key: archive.to_dict(),
                history_key: self._board_history_after_save(board),
            },
            recovery_key=board_key,
            action="board_archive_write_failed",
        )

def capture_board_archive_raw(self, profile_id: str) -> Dict[str, Any]:
    """捕获榜单和归档原始值，供复合反馈失败时逐字段恢复。"""
    board_key = self._profile_key("recommendation_board", profile_id)
    archive_key = self._profile_key("archive", profile_id)
    return {
        board_key: self._plugin.get_data(key=board_key),
        archive_key: self._plugin.get_data(key=archive_key),
    }

def restore_board_archive_raw(
    self, profile_id: str, values: Mapping[str, Any]
) -> None:
    """原子恢复同一 profile 的榜单和归档原始状态。"""
    expected_keys = {
        self._profile_key("recommendation_board", profile_id),
        self._profile_key("archive", profile_id),
    }
    if set(values) != expected_keys:
        raise ValueError("board archive rollback snapshot is invalid")
    updates = {key: value for key, value in values.items() if value is not None}
    deletes = [key for key, value in values.items() if value is None]
    self._atomic_raw_update(
        updates=updates,
        delete_keys=deletes,
        recovery_key=self._profile_key("feedback_action", profile_id),
        action="feedback_action_board_rollback_failed",
    )

def capture_feedback_action_raw(self, profile_id: str) -> Dict[str, Any]:
    """捕获反馈动作涉及的榜单、归档和结构化分析原始值。"""
    keys = (
        self._profile_key("recommendation_board", profile_id),
        self._profile_key("archive", profile_id),
        self._board_history_key(profile_id),
        self._learning_key("agent_analysis", profile_id),
    )
    return {key: self._plugin.get_data(key=key) for key in keys}

def restore_feedback_action_raw(
    self, profile_id: str, values: Mapping[str, Any]
) -> None:
    """原子恢复反馈动作涉及的榜单、归档和结构化分析。"""
    expected_keys = {
        self._profile_key("recommendation_board", profile_id),
        self._profile_key("archive", profile_id),
        self._board_history_key(profile_id),
        self._learning_key("agent_analysis", profile_id),
    }
    if set(values) != expected_keys:
        raise ValueError("feedback action rollback snapshot is invalid")
    updates = {key: value for key, value in values.items() if value is not None}
    deletes = [key for key, value in values.items() if value is None]
    self._atomic_raw_update(
        updates=updates,
        delete_keys=deletes,
        recovery_key=self._profile_key("feedback_action", profile_id),
        action="feedback_action_rollback_failed",
    )

def save_profile_and_board(
    self, profile: UserProfile, board: RecommendationBoard
) -> None:
    """原子替换同一用户的画像与榜单，失败时恢复两者。"""
    if profile.profile_id != board.profile_id:
        raise ValueError("profile and board profile_id mismatch")
    profile_key = self._profile_key("profile_snapshot", profile.profile_id)
    board_key = self._profile_key("recommendation_board", board.profile_id)
    history_key = self._board_history_key(board.profile_id)
    with self._board_archive_lock, self._feedback_lock(board.profile_id):
        self._atomic_raw_update(
            updates={
                profile_key: profile.to_dict(),
                board_key: board.to_dict(),
                history_key: self._board_history_after_save(board),
            },
            recovery_key=board_key,
            action="profile_board_write_failed",
        )

def clear_profile_and_board(self, profile_id: str) -> None:
    """原子删除当前用户画像和榜单，失败时恢复原始数据。"""
    profile_key = self._profile_key("profile_snapshot", profile_id)
    board_key = self._profile_key("recommendation_board", profile_id)
    with self._board_archive_lock, self._feedback_lock(profile_id):
        old_profile = self._plugin.get_data(key=profile_key)
        old_board = self._plugin.get_data(key=board_key)
        try:
            self._plugin.del_data(key=profile_key)
            self._plugin.del_data(key=board_key)
        except Exception:
            self._restore_raw(profile_key, old_profile)
            self._restore_raw(board_key, old_board)
            raise
