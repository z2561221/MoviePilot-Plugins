"""辅助铺种任务接口模型。"""

from pydantic import BaseModel, Field


class StopRequest(BaseModel):
    """仅停止明确指定的当前任务。"""

    task_id: str = Field(min_length=1, max_length=100)


class TaskResult(BaseModel):
    """轻量任务状态与计数。"""

    task_id: str = ""
    status: str = "idle"
    mode: str = "iyuu"
    preview: bool = False
    phase: str = ""
    message: str = ""
    scanned: int = 0
    matched: int = 0
    added: int = 0
    skipped: int = 0
    failed: int = 0
    pending: int = 0
    result_count: int = 0
    submission_count: int = 0
    addition_limit: int = 20
    source_limit: int = 0
    query_retries: int = 0
    resumed: bool = False
    scan_pending: bool = False
    created_at: float = 0
    updated_at: float = 0


class ResultItem(BaseModel):
    """不包含站点凭据的候选处理回执。"""

    state: str
    message: str
    source_hash: str = ""
    site: str = ""
    target_hash: str = ""
    downloader: str = ""
    source_name: str = ""
    source_downloader: str = ""
    provider: str = "iyuu"
    stage: str = ""
    reason_code: str = ""
    recorded_at: float = 0


class HistoryPage(BaseModel):
    """当前及保留轮次的轻量摘要。"""

    items: list[TaskResult] = Field(default_factory=list)
    total: int = 0
    retention_days: int = 30
    max_runs: int = 100


class ResultCounts(BaseModel):
    """完整结果集的互斥分类，分页前计算。"""

    added: int = 0
    failed: int = 0
    pending: int = 0
    skipped: int = 0


class ResultPage(BaseModel):
    """当前任务结果的分页视图。"""

    task_id: str
    items: list[ResultItem] = Field(default_factory=list)
    total: int = 0
    task: TaskResult = Field(default_factory=TaskResult)
    counts: ResultCounts = Field(default_factory=ResultCounts)
