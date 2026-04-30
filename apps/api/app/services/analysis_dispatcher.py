import asyncio
import inspect
import json
from datetime import datetime, timezone
from typing import Any, Callable

from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.database import SessionLocal
from app.models.entities import (
    AnalysisResult,
    AnalysisTask,
    FeedbackItem,
    MetricValue,
    PhaseSegment,
    ScoringRuleVersion,
)


def dispatch_analysis_task(task_id: str) -> None:
    with SessionLocal() as db:
        task = db.get(AnalysisTask, task_id)
        if task is None:
            return

        try:
            from app.workers.analysis_worker import run_analysis_task
        except Exception as exc:
            _mark_failed(db, task, "WORKER_IMPORT_FAILED", str(exc))
            return

        task.status = "processing"
        task.progress = max(task.progress, 1)
        task.started_at = task.started_at or _now()
        task.updated_at = _now()
        if task.video and task.video.session:
            task.video.session.status = "analyzing"
        db.commit()

        try:
            result = _call_worker(run_analysis_task, db, task_id)
            if inspect.isawaitable(result):
                result = asyncio.run(result)
            if isinstance(result, dict):
                _persist_result(db, task_id, result)
        except Exception as exc:
            db.rollback()
            task = db.get(AnalysisTask, task_id)
            if task is not None:
                _mark_failed(db, task, "ANALYSIS_TASK_FAILED", str(exc))


def _call_worker(worker: Callable[..., Any], db: Session, task_id: str) -> Any:
    try:
        signature = inspect.signature(worker)
    except (TypeError, ValueError):
        return worker(db, task_id)

    parameters = signature.parameters
    has_varargs = any(
        param.kind == inspect.Parameter.VAR_POSITIONAL
        for param in parameters.values()
    )
    if has_varargs:
        return worker(db, task_id)
    if "task_id" in parameters and ("db" in parameters or "session" in parameters):
        kwarg_name = "db" if "db" in parameters else "session"
        return worker(task_id=task_id, **{kwarg_name: db})
    if "task_id" in parameters:
        return worker(task_id=task_id)
    if len(parameters) == 0:
        return worker()
    if len(parameters) >= 2:
        return worker(db, task_id)
    return worker(task_id)


def _mark_failed(db: Session, task: AnalysisTask, code: str, message: str) -> None:
    task.status = "failed"
    task.progress = min(task.progress or 0, 99)
    task.error_code = task.error_code or code
    task.error_message = task.error_message or message
    task.finished_at = _now()
    task.updated_at = _now()
    if task.video and task.video.session:
        task.video.session.status = "failed"
    db.commit()


def _persist_result(db: Session, task_id: str, worker_result: dict[str, Any]) -> None:
    task = db.get(AnalysisTask, task_id)
    if task is None or task.video is None or task.video.session is None:
        return

    session = task.video.session
    score = worker_result.get("score") or {}
    total_score = _as_float(score.get("total"), 0.0)
    grade = str(score.get("grade") or _grade_from_score(total_score))
    summary = score.get("summary") or worker_result.get("summary")
    keypoints_path = _save_keypoints_if_present(task_id, worker_result)
    rule = (
        db.query(ScoringRuleVersion)
        .filter(
            ScoringRuleVersion.sport_id == session.sport_id,
            ScoringRuleVersion.is_active.is_(True),
        )
        .order_by(ScoringRuleVersion.created_at.desc())
        .first()
    )

    result = db.query(AnalysisResult).filter(AnalysisResult.task_id == task_id).first()
    if result is None:
        result = AnalysisResult(
            task_id=task_id,
            session_id=session.id,
            total_score=total_score,
            grade=grade,
            summary=summary,
            keypoints_path=keypoints_path,
            result_json=_result_summary(worker_result),
            scoring_rule_version_id=rule.id if rule else None,
        )
        db.add(result)
        db.flush()
    else:
        result.total_score = total_score
        result.grade = grade
        result.summary = summary
        result.keypoints_path = keypoints_path or result.keypoints_path
        result.result_json = _result_summary(worker_result)
        result.scoring_rule_version_id = rule.id if rule else None
        result.phases.clear()
        result.metrics.clear()
        result.feedback_items.clear()
        db.flush()

    for phase in worker_result.get("phases") or []:
        db.add(
            PhaseSegment(
                result_id=result.id,
                phase_code=str(phase.get("code") or phase.get("phase_code") or "unknown"),
                phase_name=str(phase.get("name") or phase.get("phase_name") or "未知阶段"),
                start_frame=int(phase.get("start_frame") or 0),
                end_frame=int(phase.get("end_frame") or phase.get("start_frame") or 0),
                start_time_ms=int(phase.get("start_time_ms") or 0),
                end_time_ms=int(phase.get("end_time_ms") or phase.get("start_time_ms") or 0),
                confidence=_optional_float(phase.get("confidence")),
            )
        )

    for metric in worker_result.get("metrics") or []:
        db.add(
            MetricValue(
                result_id=result.id,
                metric_code=str(metric.get("code") or metric.get("metric_code") or "unknown"),
                metric_name=str(metric.get("name") or metric.get("metric_name") or "未知指标"),
                value=_optional_float(metric.get("value")),
                unit=metric.get("unit"),
                series_json=_series_payload(metric),
                level=metric.get("level"),
                description=metric.get("description"),
            )
        )

    for item in worker_result.get("feedback") or []:
        db.add(
            FeedbackItem(
                result_id=result.id,
                severity=_normalize_severity(item.get("severity")),
                title=str(item.get("title") or _title_from_code(item.get("code"))),
                body=_feedback_body(item),
                related_metric_code=_first_or_none(item.get("related_metrics"))
                or item.get("related_metric_code"),
                related_phase_code=item.get("related_phase_code"),
                teacher_edited=False,
            )
        )

    task.status = "succeeded"
    task.progress = 100
    task.error_code = None
    task.error_message = None
    task.finished_at = _now()
    task.updated_at = _now()
    session.status = "completed"
    db.commit()


def _save_keypoints_if_present(task_id: str, worker_result: dict[str, Any]) -> str | None:
    keypoints = worker_result.get("keypoints") or worker_result.get("keypoint_frames")
    if not keypoints:
        return None
    settings.ensure_storage_dirs()
    path = settings.keypoints_dir / f"{task_id}.json"
    with path.open("w", encoding="utf-8") as file:
        json.dump(keypoints, file, ensure_ascii=False)
    return str(path)


def _result_summary(worker_result: dict[str, Any]) -> dict[str, Any]:
    score = worker_result.get("score") or {}
    return {
        "confidence": (worker_result.get("quality") or {}).get("mean_visibility"),
        "quality": worker_result.get("quality") or {},
        "video_meta": worker_result.get("video_meta") or {},
        "key_frames": worker_result.get("key_frames") or {},
        "score_items": _score_items(score.get("items") or []),
        "raw_score": score,
        "analyzer_version": worker_result.get("analyzer_version"),
    }


def _score_items(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    normalized: list[dict[str, Any]] = []
    for item in items:
        weight = _as_float(item.get("weight"), 100.0)
        normalized.append(
            {
                "code": item.get("code"),
                "name": item.get("name"),
                "score": _optional_float(item.get("score")),
                "max_score": weight,
                "level": item.get("level"),
                "reason": item.get("reason"),
                "related_metric_code": item.get("related_metric_code"),
                "related_phase_code": item.get("related_phase_code"),
            }
        )
    return normalized


def _feedback_body(item: dict[str, Any]) -> str:
    message = str(item.get("body") or item.get("message") or "")
    suggestions = item.get("suggestions") or []
    if suggestions:
        return message + "\n" + "\n".join(f"- {suggestion}" for suggestion in suggestions)
    return message or "请结合视频回放进一步观察动作细节。"


def _normalize_severity(value: Any) -> str:
    mapping = {
        "low": "info",
        "medium": "warning",
        "high": "risk",
        "info": "info",
        "warning": "warning",
        "risk": "risk",
    }
    return mapping.get(str(value or "info"), "info")


def _title_from_code(value: Any) -> str:
    return str(value or "动作反馈").replace("_", " ")


def _first_or_none(value: Any) -> str | None:
    if isinstance(value, list) and value:
        return str(value[0])
    if isinstance(value, str):
        return value
    return None


def _series_payload(metric: dict[str, Any]) -> list[dict[str, Any]]:
    series = metric.get("series")
    if series is None:
        series = metric.get("series_json")
    if isinstance(series, str):
        try:
            series = json.loads(series)
        except json.JSONDecodeError:
            return []
    return series if isinstance(series, list) else []


def _optional_float(value: Any) -> float | None:
    if value is None:
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _as_float(value: Any, default: float) -> float:
    parsed = _optional_float(value)
    return default if parsed is None else parsed


def _grade_from_score(score: float) -> str:
    if score >= 90:
        return "A"
    if score >= 75:
        return "B"
    if score >= 60:
        return "C"
    return "D"


def _now() -> datetime:
    return datetime.now(timezone.utc)
