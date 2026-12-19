"""memory_store 子域操作；共享门面实例的状态、锁与兼容方法，不反向导入门面。"""

from dataclasses import replace
from typing import Any, List, Mapping, Optional, Tuple
from ..model.archive import ArchiveFeedback
from ..model.feedback_decision import MemoryProposal
from ..model.memory import MemoryProjectionResult, PreferenceMemory, PreferenceMemoryItem


def save_archive(self, archive: ArchiveFeedback) -> None:
    """保存当前用户忽略归档。"""
    self._plugin.save_data(
        key=self._profile_key("archive", archive.profile_id), value=archive.to_dict()
    )

def load_archive(self, profile_id: str) -> ArchiveFeedback:
    """读取当前用户归档；不存在或损坏时返回空归档。"""
    archive = self._load_scoped_model(
        self._profile_key("archive", profile_id), ArchiveFeedback, profile_id
    )
    return archive or ArchiveFeedback(profile_id=profile_id)

def _load_preference_memory(
    self, profile_id: str, *, strict: bool = False
) -> PreferenceMemory:
    """读取确认态偏好记忆；新键缺失时返回空 schema。"""
    key = self._profile_key("preference_memory", profile_id)
    value = self._plugin.get_data(key=key)
    if value is None:
        return PreferenceMemory.empty(profile_id)
    try:
        memory = PreferenceMemory.from_dict(value)
        if memory.profile_id != str(profile_id):
            raise ValueError("preference memory profile_id mismatch")
        return memory
    except (TypeError, ValueError, KeyError) as error:
        self._record_recovery(key, "ignored_corrupt_data", str(error))
        if strict:
            raise ValueError("preference memory is corrupt") from error
        return PreferenceMemory.empty(profile_id)

def load_preference_memory(self, profile_id: str) -> PreferenceMemory:
    """读取当前 profile 的确认态偏好记忆。"""
    with self._feedback_lock(profile_id):
        return self._load_preference_memory(profile_id)

def project_preference_memory(
    self,
    profile_id: str,
    items: List[PreferenceMemoryItem],
    *,
    expected_revision: int,
    source_event_sequence: int,
) -> MemoryProjectionResult:
    """以 profile 锁和 CAS 投影确认记忆，拒绝乱序覆盖。"""
    proposed = list(items or [])
    with self._feedback_lock(profile_id):
        key = self._profile_key("preference_memory", profile_id)
        old_memory = self._plugin.get_data(key=key)
        memory = self._load_preference_memory(profile_id, strict=True)
        result = memory.project(
            proposed,
            expected_revision=expected_revision,
            source_event_sequence=source_event_sequence,
        )
        if not result.applied:
            return result
        try:
            self._plugin.save_data(key=key, value=result.memory.to_dict())
            stored = self._load_preference_memory(profile_id, strict=True)
            if stored != result.memory:
                raise ValueError("preference memory readback mismatch")
        except Exception:
            self._restore_raw(key, old_memory)
            raise
        return result

def load_memory_proposals(self, profile_id: str) -> List[MemoryProposal]:
    """读取按 profile 隔离的有界待确认记忆提案。"""
    target = str(profile_id or "").strip()
    self._scope(target, "profile_id")
    key = self._learning_key("memory_proposals", target)
    with self._feedback_lock(target):
        value = self._plugin.get_data(key=key)
        if value is None:
            return []
        if not isinstance(value, list):
            self._record_recovery(
                key, "ignored_corrupt_data", "memory proposals must be a list"
            )
            return []
        result: List[MemoryProposal] = []
        for item in value:
            if not isinstance(item, Mapping) or str(
                item.get("record_type") or ""
            ) != "memory_proposal":
                continue
            try:
                proposal = MemoryProposal.from_dict(item)
                if proposal.profile_id != target:
                    raise ValueError("memory proposal profile mismatch")
            except (TypeError, ValueError, KeyError) as error:
                self._record_recovery(
                    key, "ignored_corrupt_item", str(error)
                )
                continue
            result.append(proposal)
        return sorted(
            result, key=lambda item: (item.event_sequence, item.proposal_id)
        )

def load_memory_proposal(
    self, profile_id: str, event_id: str
) -> Optional[MemoryProposal]:
    """按来源事件读取已有记忆提案。"""
    target_event = str(event_id or "").strip()
    if not target_event:
        raise ValueError("event_id is required")
    return next(
        (
            item
            for item in self.load_memory_proposals(profile_id)
            if item.event_id == target_event
        ),
        None,
    )

def get_memory_proposal(
    self, profile_id: str, proposal_id: str
) -> Optional[MemoryProposal]:
    """按提案身份读取指定 profile 的记忆提案。"""
    target_id = str(proposal_id or "").strip()
    if not target_id:
        raise ValueError("proposal_id is required")
    return next(
        (
            item
            for item in self.load_memory_proposals(profile_id)
            if item.proposal_id == target_id
        ),
        None,
    )

def append_memory_proposal(
    self, proposal: MemoryProposal, *, limit: int = 500
) -> MemoryProposal:
    """按 event_id 幂等追加待确认记忆提案并执行有界保留。"""
    if not isinstance(proposal, MemoryProposal):
        raise TypeError("proposal must be MemoryProposal")
    keep_limit = max(1, min(int(limit), 100000))
    key = self._learning_key("memory_proposals", proposal.profile_id)
    with self._feedback_lock(proposal.profile_id):
        value = self._plugin.get_data(key=key)
        if value is None:
            items: List[Any] = []
        elif isinstance(value, list):
            items = list(value)
        else:
            self._record_recovery(
                key, "ignored_corrupt_data", "memory proposals must be a list"
            )
            raise ValueError("memory proposal data is corrupt")
        for item in items:
            if not isinstance(item, Mapping) or str(
                item.get("record_type") or ""
            ) != "memory_proposal":
                continue
            if str(item.get("event_id") or "") != proposal.event_id:
                continue
            existing = MemoryProposal.from_dict(item)
            if existing.profile_id != proposal.profile_id:
                raise ValueError("memory proposal profile mismatch")
            return existing
        items.append(proposal.to_dict())
        retained = self._retain_pending_records(
            items, keep_limit, {"pending_confirmation"}
        )
        self._atomic_raw_update(
            updates={key: retained},
            recovery_key=key,
            action="memory_proposal_write_failed",
        )
        return proposal

def replace_memory_proposal(
    self, proposal: MemoryProposal, *, expected_status: str
) -> bool:
    """仅在当前状态匹配时原位替换记忆提案。"""
    if not isinstance(proposal, MemoryProposal):
        raise TypeError("proposal must be MemoryProposal")
    expected = str(expected_status or "").strip()
    if not expected:
        raise ValueError("expected_status is required")
    key = self._learning_key("memory_proposals", proposal.profile_id)
    with self._feedback_lock(proposal.profile_id):
        value = self._plugin.get_data(key=key)
        if not isinstance(value, list):
            return False
        updated = list(value)
        for index, item in enumerate(updated):
            if not isinstance(item, Mapping) or str(
                item.get("record_type") or ""
            ) != "memory_proposal":
                continue
            if str(item.get("proposal_id") or "") != proposal.proposal_id:
                continue
            current = MemoryProposal.from_dict(item)
            if current.profile_id != proposal.profile_id:
                raise ValueError("memory proposal profile mismatch")
            if current.status != expected:
                return False
            updated[index] = proposal.to_dict()
            self._atomic_raw_update(
                updates={key: updated},
                recovery_key=key,
                action="memory_proposal_replace_failed",
            )
            return True
        return False

def project_memory_proposal(
    self,
    proposal: MemoryProposal,
    items: List[PreferenceMemoryItem],
    *,
    confirmed_by_mp_user_id: str,
    resolved_at: str,
) -> Tuple[MemoryProjectionResult, MemoryProposal]:
    """原子投影确认记忆并把提案更新为确认或被替代状态。"""
    if not isinstance(proposal, MemoryProposal):
        raise TypeError("proposal must be MemoryProposal")
    proposed = list(items or [])
    if not proposed or any(
        not isinstance(item, PreferenceMemoryItem) for item in proposed
    ):
        raise TypeError("items must contain preference memory items")
    actor = str(confirmed_by_mp_user_id or "").strip()
    if not actor or len(actor) > 128:
        raise ValueError("confirmed_by_mp_user_id is invalid")
    proposal_key = self._learning_key(
        "memory_proposals", proposal.profile_id
    )
    memory_key = self._profile_key(
        "preference_memory", proposal.profile_id
    )
    with self._feedback_lock(proposal.profile_id):
        raw_proposals = self._plugin.get_data(key=proposal_key)
        if not isinstance(raw_proposals, list):
            raise ValueError("memory proposal data is corrupt")
        stored_index = None
        current = None
        for index, raw in enumerate(raw_proposals):
            if not isinstance(raw, Mapping) or str(
                raw.get("record_type") or ""
            ) != "memory_proposal":
                continue
            if str(raw.get("proposal_id") or "") != proposal.proposal_id:
                continue
            stored_index = index
            current = MemoryProposal.from_dict(raw)
            break
        if stored_index is None or current is None:
            raise ValueError("memory proposal is unavailable")
        if current.profile_id != proposal.profile_id:
            raise ValueError("memory proposal profile mismatch")
        if current != proposal:
            raise ValueError("memory proposal changed before projection")
        if current.status != "pending_confirmation":
            raise ValueError("memory proposal is already resolved")

        memory = self._load_preference_memory(
            proposal.profile_id, strict=True
        )
        result = memory.project(
            proposed,
            expected_revision=current.expected_memory_revision,
            source_event_sequence=current.event_sequence,
        )
        if result.applied:
            updated_proposal = replace(
                current,
                status="confirmed",
                reminder_policy="unselected",
                next_remind_at="",
                resolved_at=resolved_at,
                resolved_by_mp_user_id=actor,
                resolved_memory_revision=result.actual_revision,
                projected_memory_item_ids=tuple(
                    item.item_id for item in proposed
                ),
                resolution_reason="",
            )
        else:
            updated_proposal = replace(
                current,
                status="superseded",
                reminder_policy="unselected",
                next_remind_at="",
                resolved_at=resolved_at,
                resolved_by_mp_user_id=actor,
                resolved_memory_revision=result.actual_revision,
                projected_memory_item_ids=(),
                resolution_reason=result.reason,
            )
        updated_proposals = list(raw_proposals)
        updated_proposals[stored_index] = updated_proposal.to_dict()
        updates = {proposal_key: updated_proposals}
        if result.applied:
            updates = {
                memory_key: result.memory.to_dict(),
                proposal_key: updated_proposals,
            }
        self._atomic_raw_update(
            updates=updates,
            recovery_key=proposal_key,
            action="memory_proposal_projection_failed",
        )
        stored_proposal = self.get_memory_proposal(
            proposal.profile_id, proposal.proposal_id
        )
        if stored_proposal != updated_proposal:
            raise ValueError("memory proposal projection readback mismatch")
        if result.applied and self._load_preference_memory(
            proposal.profile_id, strict=True
        ) != result.memory:
            raise ValueError("preference memory projection readback mismatch")
        return result, updated_proposal
