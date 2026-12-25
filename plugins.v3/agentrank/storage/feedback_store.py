"""feedback_store 子域操作；共享门面实例的状态、锁与兼容方法，不反向导入门面。"""

import uuid
from dataclasses import replace
from datetime import datetime, timezone
from typing import Iterable, List, Optional, Tuple
from ..model.feedback import (
    FeedbackAppendResult,
    FeedbackEvent,
    FeedbackEventPointer,
    FeedbackEventSegment,
    FeedbackLedgerIndex,
    ShortTermSignal,
)
from ..model.feedback_queue import FeedbackQueueJob


def _load_short_term_signals(self, profile_id: str) -> List[ShortTermSignal]:
    """读取当前 profile 的短期信号并过滤损坏数据。"""
    key = self._learning_key("short_term_signals", profile_id)
    raw = self._plugin.get_data(key=key)
    if not isinstance(raw, list):
        if raw is not None:
            self._record_recovery(
                key, "ignored_corrupt_data", "signals must be a list"
            )
        return []
    result: List[ShortTermSignal] = []
    for value in raw:
        try:
            signal = ShortTermSignal.from_dict(value)
            if signal.profile_id != str(profile_id):
                raise ValueError("short-term signal profile mismatch")
        except (TypeError, ValueError, KeyError) as error:
            self._record_recovery(key, "ignored_corrupt_item", str(error))
            continue
        result.append(signal)
    return result

def load_short_term_signals(
    self, profile_id: str, *, limit: Optional[int] = None
) -> List[ShortTermSignal]:
    """读取当前 profile 的短期偏好信号。"""
    with self._feedback_lock(profile_id):
        items = self._load_short_term_signals(profile_id)
    if limit is None:
        return items
    return items[-max(0, int(limit)) :]

def append_short_term_signal(
    self, signal: ShortTermSignal
) -> Tuple[ShortTermSignal, bool]:
    """同意图重试复用原信号及衰减起点，不接受其他载荷变化。"""
    if not isinstance(signal, ShortTermSignal):
        raise TypeError("signal must be ShortTermSignal")
    profile_id = signal.profile_id
    key = self._learning_key("short_term_signals", profile_id)
    with self._feedback_lock(profile_id):
        items = self._load_short_term_signals(profile_id)
        for item in items:
            if item.idempotency_key == signal.idempotency_key:
                replay = replace(signal, observed_at=item.observed_at)
                if item.to_dict() != replay.to_dict():
                    raise ValueError("short-term signal idempotency conflict")
                return item, False
        items.append(signal)
        self._plugin.save_data(
            key=key,
            value=[
                item.to_dict()
                for item in items[-max(1, self._history_limit * 10) :]
            ],
        )
    return signal, True

def _load_feedback_index(
    self, profile_id: str, *, strict: bool = False
) -> FeedbackLedgerIndex:
    """读取反馈索引；查询时容错，写入前则拒绝覆盖损坏数据。"""
    key = self._feedback_index_key(profile_id)
    value = self._plugin.get_data(key=key)
    if value is None:
        return FeedbackLedgerIndex.empty(profile_id)
    try:
        index = FeedbackLedgerIndex.from_dict(value)
        if index.profile_id != str(profile_id):
            raise ValueError("feedback ledger index profile_id mismatch")
        return index
    except (TypeError, ValueError, KeyError) as error:
        self._record_recovery(key, "ignored_corrupt_data", str(error))
        if strict:
            raise ValueError("feedback ledger index is corrupt") from error
        return FeedbackLedgerIndex.empty(profile_id)

def _load_feedback_segment(
    self,
    profile_id: str,
    segment_id: int,
    *,
    strict: bool = False,
) -> Optional[FeedbackEventSegment]:
    """读取一个反馈事件段并校验其 profile 与段号。"""
    key = self._feedback_segment_key(profile_id, segment_id)
    value = self._plugin.get_data(key=key)
    if value is None:
        return None
    try:
        segment = FeedbackEventSegment.from_dict(value)
        if segment.profile_id != str(profile_id):
            raise ValueError("feedback event segment profile_id mismatch")
        if segment.segment_id != int(segment_id):
            raise ValueError("feedback event segment id mismatch")
        return segment
    except (TypeError, ValueError, KeyError) as error:
        self._record_recovery(key, "ignored_corrupt_data", str(error))
        if strict:
            raise ValueError("feedback event segment is corrupt") from error
        return None

def _find_feedback_event(
    self,
    index: FeedbackLedgerIndex,
    idempotency_key: str,
    *,
    strict: bool = False,
) -> Optional[FeedbackEvent]:
    """按索引指针回读幂等键对应的原始事件。"""
    pointer = index.idempotency.get(str(idempotency_key))
    if pointer is None:
        return None
    segment = self._load_feedback_segment(
        index.profile_id, pointer.segment_id, strict=strict
    )
    if segment is not None:
        for event in segment.events:
            if (
                event.sequence == pointer.sequence
                and event.idempotency_key == idempotency_key
            ):
                return event
    detail = f"missing idempotent event at sequence {pointer.sequence}"
    self._record_recovery(
        self._feedback_index_key(index.profile_id),
        "ignored_broken_idempotency_pointer",
        detail,
    )
    if strict:
        raise ValueError(detail)
    return None

def _enforce_feedback_retention(
    self, profile_id: str, index: FeedbackLedgerIndex
) -> None:
    """在事件提交后尽力执行保留上限，并显式标记维护失败。"""
    event_count = sum(reference.event_count for reference in index.segments)
    if event_count <= self._feedback_event_limit:
        return
    try:
        self.prune_feedback_events(profile_id, self._feedback_event_limit)
    except Exception:
        self._mark_retention_failure(profile_id, "feedback_events")

def append_feedback_event(self, event: FeedbackEvent) -> FeedbackAppendResult:
    """幂等追加反馈事件，并标记调用方是否应触发后续学习。"""
    if not isinstance(event, FeedbackEvent):
        raise TypeError("event must be FeedbackEvent")
    if event.is_persisted:
        raise ValueError("only draft feedback events can be appended")
    profile_id = event.profile_id
    with self._feedback_lock(profile_id):
        index_key = self._feedback_index_key(profile_id)
        old_index = self._plugin.get_data(key=index_key)
        index = self._load_feedback_index(profile_id, strict=True)
        existing = self._find_feedback_event(
            index, event.idempotency_key, strict=True
        )
        if existing is not None:
            self._enforce_feedback_retention(profile_id, index)
            return FeedbackAppendResult(event=existing, created=False)

        last_reference = index.segments[-1] if index.segments else None
        creates_segment = not (
            last_reference is not None
            and last_reference.event_count < self._feedback_segment_size
        )
        if not creates_segment:
            segment_id = last_reference.segment_id
            segment = self._load_feedback_segment(
                profile_id, segment_id, strict=True
            )
            if segment is None:
                raise ValueError("feedback ledger references a missing segment")
        else:
            segment_id = last_reference.segment_id + 1 if last_reference else 1
            segment = FeedbackEventSegment(
                profile_id=profile_id,
                segment_id=segment_id,
            )

        segment_key = self._feedback_segment_key(profile_id, segment_id)
        old_segment = self._plugin.get_data(key=segment_key)
        if creates_segment and old_segment is not None:
            self._record_recovery(
                segment_key,
                "preserved_orphan_feedback_segment",
                "segment exists without an index reference",
            )
            raise ValueError("unindexed feedback event segment already exists")
        persisted = event.assign_persistence(
            event_id=uuid.uuid4().hex,
            sequence=index.next_sequence,
            created_at=datetime.now(timezone.utc).isoformat(),
        )
        updated_segment = segment.append(persisted)
        updated_index = index.with_event(updated_segment, persisted)

        try:
            self._plugin.save_data(
                key=segment_key,
                value=updated_segment.to_dict(),
            )
            verified_segment = self._load_feedback_segment(
                profile_id, segment_id, strict=True
            )
            if (
                verified_segment is None
                or verified_segment.events[-1] != persisted
            ):
                raise ValueError("feedback event segment readback mismatch")

            self._plugin.save_data(key=index_key, value=updated_index.to_dict())
            verified_index = self._load_feedback_index(profile_id, strict=True)
            verified_event = self._find_feedback_event(
                verified_index, event.idempotency_key, strict=True
            )
            if verified_event != persisted:
                raise ValueError("feedback ledger index readback mismatch")
        except Exception as error:
            rollback_errors: List[str] = []
            for key, value in (
                (index_key, old_index),
                (segment_key, old_segment),
            ):
                try:
                    self._restore_raw(key, value)
                except Exception as rollback_error:
                    rollback_errors.append(f"{key}: {rollback_error}")
            if rollback_errors:
                self._record_recovery(
                    index_key,
                    "feedback_ledger_rollback_failed",
                    "; ".join(rollback_errors),
                )
                raise RuntimeError(
                    "feedback ledger append and rollback both failed"
                ) from error
            raise
        self._enforce_feedback_retention(profile_id, updated_index)
        return FeedbackAppendResult(event=persisted, created=True)

def load_feedback_event(
    self, profile_id: str, idempotency_key: str
) -> Optional[FeedbackEvent]:
    """按幂等键读取原事件；损坏指针不会生成替代事件。"""
    target_key = str(idempotency_key or "").strip()
    if not target_key:
        raise ValueError("idempotency_key is required")
    with self._feedback_lock(profile_id):
        index = self._load_feedback_index(profile_id)
        return self._find_feedback_event(index, target_key)

def load_feedback_events(
    self,
    profile_id: str,
    *,
    after_sequence: int = 0,
    limit: Optional[int] = None,
) -> List[FeedbackEvent]:
    """按 sequence 顺序读取一个 profile 的反馈事件。"""
    cursor = max(0, int(after_sequence))
    requested_limit = None if limit is None else max(0, int(limit))
    if requested_limit == 0:
        return []
    with self._feedback_lock(profile_id):
        index = self._load_feedback_index(profile_id)
        result: List[FeedbackEvent] = []
        for reference in index.segments:
            if reference.end_sequence <= cursor:
                continue
            segment = self._load_feedback_segment(
                profile_id, reference.segment_id
            )
            if segment is None:
                continue
            try:
                actual_reference = segment.to_reference()
                if actual_reference != reference:
                    raise ValueError("feedback segment reference mismatch")
            except ValueError as error:
                self._record_recovery(
                    self._feedback_segment_key(profile_id, reference.segment_id),
                    "ignored_corrupt_data",
                    str(error),
                )
                continue
            for stored_event in segment.events:
                if stored_event.sequence <= cursor:
                    continue
                result.append(stored_event)
                if requested_limit is not None and len(result) >= requested_limit:
                    return result
        return result

def load_feedback_polarities(self, profile_id: str, run_id: str) -> dict[str, str]:
    """按账本序号增量投影赞踩；裁剪、重置或恢复后重建，有界缓存不写磁盘。"""
    target_run = str(run_id or "").strip()
    if not target_run:
        return {}
    with self._feedback_lock(profile_id):
        index = self._load_feedback_index(profile_id)
        return self._feedback_projection.project(
            str(profile_id),
            target_run,
            index,
            lambda cursor: self.load_feedback_events(profile_id, after_sequence=cursor),
        )

def prune_feedback_events(self, profile_id: str, limit: int) -> int:
    """裁剪反馈事件旧段，保留单调序号与可重放尾部。"""
    keep_limit = max(1, min(int(limit), 100000))
    with self._feedback_lock(profile_id):
        index = self._load_feedback_index(profile_id, strict=True)
        events: List[FeedbackEvent] = []
        old_segment_keys: List[str] = []
        for reference in index.segments:
            old_segment_keys.append(
                self._feedback_segment_key(profile_id, reference.segment_id)
            )
            segment = self._load_feedback_segment(
                profile_id, reference.segment_id, strict=True
            )
            if segment is None:
                raise ValueError("feedback ledger references a missing segment")
            events.extend(segment.events)
        if len(events) <= keep_limit:
            return 0
        retention_start = max(0, len(events) - keep_limit)
        pending_sequences = [
            job.event_sequence
            for job in self._load_feedback_queue_locked(
                profile_id, strict=True
            )
            if not job.terminal
        ]
        if pending_sequences:
            earliest_pending = min(pending_sequences)
            pending_index = next(
                (
                    index
                    for index, event in enumerate(events)
                    if event.sequence >= earliest_pending
                ),
                0,
            )
            retention_start = min(retention_start, pending_index)
        retained_events = events[retention_start:]
        segments: List[FeedbackEventSegment] = []
        for offset in range(0, len(retained_events), self._feedback_segment_size):
            segment_id = len(segments) + 1
            segments.append(
                FeedbackEventSegment(
                    profile_id=profile_id,
                    segment_id=segment_id,
                    events=tuple(
                        retained_events[offset : offset + self._feedback_segment_size]
                    ),
                )
            )
        references = tuple(segment.to_reference() for segment in segments)
        idempotency = {
            event.idempotency_key: FeedbackEventPointer(
                segment_id=segment.segment_id,
                sequence=event.sequence,
            )
            for segment in segments
            for event in segment.events
        }
        updated_index = FeedbackLedgerIndex(
            profile_id=profile_id,
            next_sequence=index.next_sequence,
            retained_from_sequence=retained_events[0].sequence,
            segments=references,
            idempotency=idempotency,
        ).to_dict()
        updates = {
            self._feedback_segment_key(profile_id, segment.segment_id): segment.to_dict()
            for segment in segments
        }
        updates[self._feedback_index_key(profile_id)] = updated_index
        delete_keys = [
            key
            for key in old_segment_keys
            if key not in updates
        ]
        self._atomic_raw_update(
            updates=updates,
            delete_keys=delete_keys,
            recovery_key=self._feedback_index_key(profile_id),
            action="feedback_event_prune_failed",
        )
        return len(events) - len(retained_events)

def _load_feedback_queue_locked(
    self, profile_id: str, *, strict: bool = False
) -> List[FeedbackQueueJob]:
    """在 profile 反馈锁内恢复队列，并拒绝静默丢失未完成任务。"""
    key = self._learning_key("feedback_queue", profile_id)
    value = self._plugin.get_data(key=key)
    if value is None:
        return []
    if not isinstance(value, list):
        self._record_recovery(
            key, "ignored_corrupt_data", "feedback queue must be a list"
        )
        if strict:
            raise ValueError("feedback queue data is corrupt")
        return []
    result: List[FeedbackQueueJob] = []
    seen_job_ids = set()
    seen_sequences = set()
    for raw in value:
        try:
            job = FeedbackQueueJob.from_dict(raw)
        except (TypeError, ValueError, KeyError) as error:
            self._record_recovery(key, "ignored_corrupt_item", str(error))
            if strict:
                raise ValueError("feedback queue contains a corrupt job") from error
            continue
        if (
            job.profile_id != profile_id
            or job.job_id in seen_job_ids
            or job.event_sequence in seen_sequences
        ):
            self._record_recovery(
                key,
                "ignored_cross_profile_or_duplicate_item",
                job.job_id,
            )
            if strict:
                raise ValueError("feedback queue scope or identity is invalid")
            continue
        seen_job_ids.add(job.job_id)
        seen_sequences.add(job.event_sequence)
        result.append(job)
    return sorted(result, key=lambda item: (item.event_sequence, item.job_id))

def load_feedback_queue(self, profile_id: str) -> List[FeedbackQueueJob]:
    """按 profile 返回经过校验的持久反馈任务。"""
    target = str(profile_id or "").strip()
    self._scope(target, "profile_id")
    with self._feedback_lock(target):
        return self._load_feedback_queue_locked(target)

def _save_feedback_queue_locked(
    self, profile_id: str, jobs: Iterable[FeedbackQueueJob]
) -> None:
    """在反馈锁内原子保存同一 profile 的完整队列。"""
    target = str(profile_id or "").strip()
    self._scope(target, "profile_id")
    values = list(jobs or ())
    if any(job.profile_id != target for job in values):
        raise ValueError("feedback queue contains a cross-profile job")
    key = self._learning_key("feedback_queue", target)
    self._atomic_raw_update(
        updates={key: [job.to_dict() for job in values]},
        recovery_key=key,
        action="feedback_queue_save_failed",
    )

def enqueue_feedback_job(
    self,
    job: FeedbackQueueJob,
    *,
    limit: int = 200,
    debounce_until: datetime = None,
) -> FeedbackQueueJob:
    """幂等追加任务，并可把同 profile 未认领任务推迟到统一截止时间。"""
    if not isinstance(job, FeedbackQueueJob):
        raise TypeError("job must be FeedbackQueueJob")
    keep_limit = max(1, min(int(limit), 100000))
    with self._feedback_lock(job.profile_id):
        jobs = self._load_feedback_queue_locked(job.profile_id, strict=True)
        if debounce_until is not None:
            jobs = [
                item.defer(debounce_until)
                if not item.terminal and item.status != "running"
                else item
                for item in jobs
            ]
        existing = next(
            (item for item in jobs if item.job_id == job.job_id), None
        )
        if existing is not None:
            self._save_feedback_queue_locked(job.profile_id, jobs)
            return existing
        while len(jobs) >= keep_limit:
            terminal_index = next(
                (index for index, item in enumerate(jobs) if item.terminal), None
            )
            if terminal_index is None:
                raise ValueError("feedback queue is full of unfinished jobs")
            jobs.pop(terminal_index)
        jobs.append(job)
        jobs.sort(key=lambda item: (item.event_sequence, item.job_id))
        self._save_feedback_queue_locked(job.profile_id, jobs)
        return job

def claim_next_feedback_job(
    self, profile_id: str, *, lease_id: str, now: datetime = None
) -> Optional[FeedbackQueueJob]:
    """按事件序号认领一个就绪任务，并持久化唯一租约。"""
    target = str(profile_id or "").strip()
    self._scope(target, "profile_id")
    with self._feedback_lock(target):
        jobs = self._load_feedback_queue_locked(target, strict=True)
        for index, job in enumerate(jobs):
            if job.terminal:
                continue
            if not job.ready(now):
                return None
            claimed = job.claim(lease_id, now)
            jobs[index] = claimed
            self._save_feedback_queue_locked(target, jobs)
            return claimed
        return None

def replace_feedback_job(
    self,
    job: FeedbackQueueJob,
    *,
    expected_lease_id: str = "",
) -> bool:
    """仅在租约仍匹配时替换任务，拒绝迟到旧进程覆盖恢复结果。"""
    if not isinstance(job, FeedbackQueueJob):
        raise TypeError("job must be FeedbackQueueJob")
    expected = str(expected_lease_id or "").strip()
    with self._feedback_lock(job.profile_id):
        jobs = self._load_feedback_queue_locked(job.profile_id, strict=True)
        for index, current in enumerate(jobs):
            if current.job_id != job.job_id:
                continue
            if expected and (
                current.status != "running" or current.lease_id != expected
            ):
                return False
            jobs[index] = job
            self._save_feedback_queue_locked(job.profile_id, jobs)
            return True
        return False

def recover_feedback_queue(
    self, profile_id: str, *, now: datetime = None
) -> int:
    """重启时把遗留 running 任务恢复为 queued，并清除旧租约。"""
    target = str(profile_id or "").strip()
    self._scope(target, "profile_id")
    with self._feedback_lock(target):
        jobs = self._load_feedback_queue_locked(target, strict=True)
        recovered = [job.recover(now) for job in jobs]
        count = sum(before != after for before, after in zip(jobs, recovered))
        if count:
            self._save_feedback_queue_locked(target, recovered)
        return count

def prune_feedback_queue(self, profile_id: str, limit: int) -> int:
    """裁剪最旧终态任务，未完成任务即使超上限也全部保留。"""
    target = str(profile_id or "").strip()
    self._scope(target, "profile_id")
    keep_limit = max(1, min(int(limit), 100000))
    with self._feedback_lock(target):
        jobs = self._load_feedback_queue_locked(target, strict=True)
        if len(jobs) <= keep_limit:
            return 0
        active = [job for job in jobs if not job.terminal]
        terminal_slots = max(0, keep_limit - len(active))
        terminal = [job for job in jobs if job.terminal]
        selected_terminal_ids = {
            job.job_id for job in terminal[-terminal_slots:]
        } if terminal_slots else set()
        retained = [
            job
            for job in jobs
            if not job.terminal or job.job_id in selected_terminal_ids
        ]
        removed = len(jobs) - len(retained)
        if removed:
            self._save_feedback_queue_locked(target, retained)
        return removed
