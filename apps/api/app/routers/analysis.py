import json
from pathlib import Path
from statistics import median
from typing import Any

from fastapi import APIRouter, BackgroundTasks, Depends, status
from sqlalchemy.orm import Session

from app.core.errors import not_found
from app.db.database import get_db
from app.models.entities import (
    AnalysisResult,
    AnalysisTask,
    FeedbackItem,
    Video,
)
from app.schemas.analysis import (
    AnalysisResultOut,
    AnalysisTaskOut,
    FeedbackOut,
    FeedbackUpdate,
    MetricOut,
    PhaseOut,
)
from app.services.analysis_dispatcher import dispatch_analysis_task

router = APIRouter(tags=["analysis"])


@router.get("/analysis-tasks/{task_id}", response_model=AnalysisTaskOut)
def get_analysis_task(task_id: str, db: Session = Depends(get_db)) -> AnalysisTaskOut:
    task = db.get(AnalysisTask, task_id)
    if task is None:
        raise not_found("分析任务不存在")
    return _task_out(task)


@router.post(
    "/analysis-tasks/{task_id}/retry",
    response_model=AnalysisTaskOut,
    status_code=status.HTTP_201_CREATED,
)
def retry_analysis_task(
    task_id: str,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
) -> AnalysisTaskOut:
    task = db.get(AnalysisTask, task_id)
    if task is None:
        raise not_found("分析任务不存在")

    new_task = AnalysisTask(video_id=task.video_id, status="pending", progress=0)
    if task.video and task.video.session:
        task.video.session.status = "analyzing"
    db.add(new_task)
    db.commit()
    db.refresh(new_task)
    background_tasks.add_task(dispatch_analysis_task, new_task.id)
    return _task_out(new_task)


@router.get("/analysis-results/{result_id}", response_model=AnalysisResultOut)
def get_analysis_result(result_id: str, db: Session = Depends(get_db)) -> AnalysisResultOut:
    result = db.get(AnalysisResult, result_id)
    if result is None:
        raise not_found("分析结果不存在")
    return _result_out(result)


@router.get("/analysis-results/{result_id}/keypoints")
def get_keypoints(result_id: str, db: Session = Depends(get_db)) -> dict[str, Any]:
    result = db.get(AnalysisResult, result_id)
    if result is None:
        raise not_found("分析结果不存在")

    video = _video_for_result(result)
    if result.keypoints_path:
        path = Path(result.keypoints_path)
        if path.exists():
            with path.open("r", encoding="utf-8") as file:
                return _normalize_keypoints(json.load(file), video)

    return {
        "fps": video.fps,
        "width": video.width,
        "height": video.height,
        "landmark_schema": "mediapipe_pose_33",
        "frames": [],
    }


@router.patch("/feedback-items/{feedback_id}", response_model=FeedbackOut)
def update_feedback(
    feedback_id: str, payload: FeedbackUpdate, db: Session = Depends(get_db)
) -> FeedbackOut:
    item = db.get(FeedbackItem, feedback_id)
    if item is None:
        raise not_found("反馈项不存在")

    data = payload.model_dump(exclude_unset=True)
    for field, value in data.items():
        setattr(item, field, value)
    if data:
        item.teacher_edited = True
    db.commit()
    db.refresh(item)
    return _feedback_out(item)


def _task_out(task: AnalysisTask) -> AnalysisTaskOut:
    status_value = _task_status(task.status)
    return AnalysisTaskOut(
        id=task.id,
        status=status_value,
        progress=_task_progress(status_value, task.progress),
        error_code=task.error_code,
        error_message=task.error_message,
        result_id=task.result.id if task.result else None,
        created_at=task.created_at,
        updated_at=task.updated_at,
        started_at=task.started_at,
        finished_at=task.finished_at,
    )


def _task_status(value: str) -> str:
    return {"running": "processing", "completed": "succeeded"}.get(value, value)


def _task_progress(status_value: str, value: int) -> int:
    if status_value == "failed":
        return min(value, 99)
    return value


def _result_out(result: AnalysisResult) -> AnalysisResultOut:
    session = result.session
    student = session.student
    sport = session.sport
    video = _video_for_result(result)
    result_json = result.result_json or {}
    fallback_series = _fallback_metric_series_by_code(result, video)

    return AnalysisResultOut(
        id=result.id,
        session={
            "id": session.id,
            "student": {
                "id": student.id,
                "student_no": student.student_no,
                "name": student.name,
            },
            "sport": {
                "code": sport.code,
                "name": sport.name,
            },
        },
        video={
            "id": video.id if video else None,
            "url": f"/api/v1/videos/{video.id}/file" if video else None,
            "annotated_url": (
                f"/api/v1/videos/{video.id}/annotated-file"
                if video and video.annotated_path
                else None
            ),
            "duration_ms": video.duration_ms if video else None,
            "fps": video.fps if video else None,
            "width": video.width if video else None,
            "height": video.height if video else None,
        },
        score={
            "total": result.total_score,
            "grade": result.grade,
            "summary": result.summary,
        },
        key_frames=result_json.get("key_frames", {}),
        phases=[
            PhaseOut(
                code=phase.phase_code,
                name=phase.phase_name,
                start_frame=phase.start_frame,
                end_frame=phase.end_frame,
                start_time_ms=phase.start_time_ms,
                end_time_ms=phase.end_time_ms,
                confidence=phase.confidence,
            )
            for phase in result.phases
        ],
        metrics=[
            MetricOut(
                code=metric.metric_code,
                name=metric.metric_name,
                value=metric.value,
                unit=metric.unit,
                level=metric.level,
                description=metric.description,
                series=_metric_series(metric.series_json, fallback_series.get(metric.metric_code)),
            )
            for metric in result.metrics
        ],
        score_items=result_json.get("score_items", []),
        feedback=[_feedback_out(item) for item in result.feedback_items],
    )


def _video_for_result(result: AnalysisResult) -> Video | None:
    if result.task and result.task.video:
        return result.task.video
    return result.session.videos[-1] if result.session.videos else None


def _normalize_keypoints(payload: dict[str, Any], video: Video | None) -> dict[str, Any]:
    """Return the frontend keypoint shape regardless of raw extractor format."""
    frames = payload.get("frames") or []
    if "fps" in payload and frames and "frame" in frames[0]:
        return payload

    fps = video.fps if video and video.fps else payload.get("fps")
    width = video.width if video and video.width else payload.get("width")
    height = video.height if video and video.height else payload.get("height")
    landmark_schema = payload.get("landmark_schema") or payload.get("format") or "mediapipe_pose_33"

    return {
        "fps": fps,
        "width": width,
        "height": height,
        "landmark_schema": landmark_schema,
        "frames": [
            {
                "frame": frame.get("frame", frame.get("frame_index", frame.get("analysis_index", 0))),
                "time_ms": frame.get("time_ms", frame.get("timestamp_ms", 0)),
                "pose_detected": bool(frame.get("pose_detected", frame.get("landmarks"))),
                "landmarks": frame.get("landmarks") or [],
            }
            for frame in frames
        ],
    }


def _fallback_metric_series_by_code(result: AnalysisResult, video: Video | None) -> dict[str, list[dict[str, Any]]]:
    if not result.metrics or all(_metric_series(metric.series_json) for metric in result.metrics):
        return {}
    if not result.keypoints_path:
        return {}

    path = Path(result.keypoints_path)
    if not path.exists():
        return {}

    try:
        with path.open("r", encoding="utf-8") as file:
            keypoint_payload = json.load(file)
        frames = keypoint_payload.get("frames") or []
        if not frames:
            return {}

        result_json = result.result_json or {}
        video_meta = dict(result_json.get("video_meta") or {})
        video_meta.setdefault("fps", video.fps if video and video.fps else _infer_analysis_fps(frames, None))
        video_meta.setdefault("analysis_fps", _infer_analysis_fps(frames, video_meta.get("fps")))
        video_meta.setdefault("duration_ms", video.duration_ms if video else None)
        video_meta.setdefault("width", video.width if video else keypoint_payload.get("width"))
        video_meta.setdefault("height", video.height if video else keypoint_payload.get("height"))
        video_meta.setdefault("frame_count", len(frames))

        pose_data = {
            "video_meta": video_meta,
            "quality": result_json.get("quality") or {},
            "frames": frames,
            "pose_model": {"landmark_format": keypoint_payload.get("format") or keypoint_payload.get("landmark_schema")},
        }

        from app.algorithms.registry import analyze_pose_for_sport

        analyzed = analyze_pose_for_sport(pose_data, result.session.sport.code, include_keypoints=False)
        return {
            str(metric.get("code")): _metric_series(metric.get("series"))
            for metric in analyzed.get("metrics", [])
            if metric.get("code") and _metric_series(metric.get("series"))
        }
    except Exception:
        return {}


def _metric_series(
    value: Any,
    fallback: list[dict[str, Any]] | None = None,
) -> list[dict[str, Any]]:
    raw = value
    if raw is None:
        raw = fallback or []
    elif isinstance(raw, str):
        try:
            raw = json.loads(raw)
        except json.JSONDecodeError:
            raw = []
    if not isinstance(raw, list):
        raw = fallback or []

    normalized: list[dict[str, Any]] = []
    for index, point in enumerate(raw):
        if not isinstance(point, dict):
            continue
        metric_value = _optional_number(point.get("value"))
        if metric_value is None:
            continue
        frame = _optional_int(point.get("frame", point.get("frame_index", point.get("analysis_index"))))
        time_ms = _optional_int(point.get("time_ms", point.get("timestamp_ms")))
        normalized.append(
            {
                "frame": frame if frame is not None else index,
                "time_ms": time_ms if time_ms is not None else 0,
                "value": round(metric_value, 3),
            }
        )
    return normalized


def _infer_analysis_fps(frames: list[dict[str, Any]], fallback: Any) -> float:
    timestamps = [
        _optional_number(frame.get("timestamp_ms", frame.get("time_ms")))
        for frame in frames
    ]
    valid_timestamps = [value for value in timestamps if value is not None]
    deltas = [
        later - earlier
        for earlier, later in zip(valid_timestamps, valid_timestamps[1:])
        if later > earlier
    ]
    if deltas:
        return round(1000 / median(deltas), 3)

    fallback_value = _optional_number(fallback)
    return fallback_value if fallback_value and fallback_value > 0 else 30.0


def _optional_int(value: Any) -> int | None:
    number = _optional_number(value)
    return int(round(number)) if number is not None else None


def _optional_number(value: Any) -> float | None:
    if value is None:
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _feedback_out(item: FeedbackItem) -> FeedbackOut:
    return FeedbackOut(
        id=item.id,
        severity=item.severity,
        title=item.title,
        body=item.body,
        related_metric_code=item.related_metric_code,
        related_phase_code=item.related_phase_code,
        teacher_edited=item.teacher_edited,
    )
