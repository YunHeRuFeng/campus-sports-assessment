from datetime import datetime
from typing import Any

from pydantic import BaseModel


class AnalysisTaskOut(BaseModel):
    id: str
    status: str
    progress: int
    error_code: str | None = None
    error_message: str | None = None
    result_id: str | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None
    started_at: datetime | None = None
    finished_at: datetime | None = None


class PhaseOut(BaseModel):
    code: str
    name: str
    start_frame: int
    end_frame: int
    start_time_ms: int
    end_time_ms: int
    confidence: float | None = None


class MetricOut(BaseModel):
    code: str
    name: str
    value: float | None = None
    unit: str | None = None
    level: str | None = None
    description: str | None = None
    series: Any = None


class FeedbackOut(BaseModel):
    id: str
    severity: str
    title: str
    body: str
    related_metric_code: str | None = None
    related_phase_code: str | None = None
    teacher_edited: bool


class FeedbackUpdate(BaseModel):
    title: str | None = None
    body: str | None = None


class AnalysisResultOut(BaseModel):
    id: str
    session: dict[str, Any]
    video: dict[str, Any]
    score: dict[str, Any]
    key_frames: dict[str, Any]
    phases: list[PhaseOut]
    metrics: list[MetricOut]
    score_items: list[dict[str, Any]]
    feedback: list[FeedbackOut]
