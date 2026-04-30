from __future__ import annotations

import json
from collections.abc import Mapping
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from app.algorithms.registry import analyze_video_for_sport as _analyze_video_for_sport


class AnalysisWorkerError(RuntimeError):
    """Raised when a task cannot be resolved or updated by the worker adapter."""


def analyze_video_for_sport(
    video_path: str | Path,
    sport_code: str,
    include_keypoints: bool = True,
    pose_options: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Pure algorithm entry point for routers, tests, or scripts."""
    return _analyze_video_for_sport(
        video_path=video_path,
        sport_code=sport_code,
        include_keypoints=include_keypoints,
        pose_options=pose_options,
    )


def run_analysis_task(*args: Any, **kwargs: Any) -> dict[str, Any]:
    """Run an analysis task with a loose db/session adapter.

    Supported call styles:
    - run_analysis_task(db, task_id)
    - run_analysis_task(task_id, db=session)
    - run_analysis_task(task_object_or_dict)

    Because the database models are implemented by another worker, this adapter
    intentionally uses duck typing and falls back to the pure function when a
    video path and sport code are supplied directly.
    """
    db, task_ref = _parse_call_args(args, kwargs)
    sport_code = kwargs.get("sport_code")
    video_path = kwargs.get("video_path")
    include_keypoints = bool(kwargs.get("include_keypoints", True))
    pose_options = kwargs.get("pose_options")

    if db is None and task_ref is not None and not isinstance(task_ref, Mapping) and not hasattr(task_ref, "__dict__"):
        return _run_task_from_session(
            task_ref,
            sport_code=sport_code,
            video_path=video_path,
            include_keypoints=include_keypoints,
            pose_options=pose_options,
        )

    task = _resolve_task(db, task_ref)
    if task is not None:
        video_path = video_path or _read_task_video_path(task)
        sport_code = sport_code or _read_task_sport_code(task)

    if not video_path:
        raise AnalysisWorkerError(
            "Cannot run analysis task: no video_path found. Pass video_path directly or provide a task with "
            "video_path/file_path/storage_path/source_path."
        )
    if not sport_code:
        sport_code = "standing_long_jump"

    try:
        _mark_task_running(task, db)
        result = analyze_video_for_sport(
            video_path=video_path,
            sport_code=sport_code,
            include_keypoints=include_keypoints,
            pose_options=pose_options,
        )
        _mark_task_completed(task, db, result)
        return result
    except Exception as exc:
        _mark_task_failed(task, db, exc)
        raise


def _parse_call_args(args: tuple[Any, ...], kwargs: dict[str, Any]) -> tuple[Any | None, Any | None]:
    db = kwargs.get("db") or kwargs.get("session")
    task_ref = kwargs.get("task_id") or kwargs.get("task")

    if len(args) == 1:
        if _looks_like_db(args[0]) and task_ref is not None:
            db = args[0]
        else:
            task_ref = args[0]
    elif len(args) >= 2:
        first, second = args[0], args[1]
        if _looks_like_db(first):
            db = first
            task_ref = second
        else:
            task_ref = first
            db = second

    return db, task_ref


def _looks_like_db(value: Any) -> bool:
    return any(hasattr(value, attr) for attr in ("commit", "query", "execute", "get"))


def _resolve_task(db: Any | None, task_ref: Any | None) -> Any | None:
    if task_ref is None:
        return None
    if isinstance(task_ref, (Mapping,)) or hasattr(task_ref, "__dict__"):
        return task_ref
    if db is None:
        return None

    for method_name in ("get_analysis_task", "get_task", "fetch_task"):
        method = getattr(db, method_name, None)
        if callable(method):
            task = method(task_ref)
            if task is not None:
                return task

    # SQLAlchemy 2.x Session.get requires a model class. Try common names only
    # if backend models already exist; otherwise leave resolution to routers.
    for module_name, class_name in (
        ("app.models.entities", "AnalysisTask"),
        ("app.models.analysis", "AnalysisTask"),
        ("app.models.task", "AnalysisTask"),
        ("app.models", "AnalysisTask"),
        ("app.models", "Task"),
    ):
        try:
            module = __import__(module_name, fromlist=[class_name])
            model = getattr(module, class_name)
        except Exception:
            continue
        get_method = getattr(db, "get", None)
        if callable(get_method):
            task = get_method(model, task_ref)
            if task is not None:
                return task
        query_method = getattr(db, "query", None)
        if callable(query_method):
            task = query_method(model).filter(model.id == task_ref).first()
            if task is not None:
                return task

    raise AnalysisWorkerError(
        "Cannot resolve analysis task from db/session. Pass a task object/dict or call analyze_video_for_sport."
    )


def _read_task_video_path(task: Any) -> str | None:
    for key in ("video_path", "file_path", "storage_path", "source_path", "path"):
        value = _get_value(task, key)
        if value:
            return str(value)

    video = _get_value(task, "video")
    if video is not None:
        for key in ("video_path", "file_path", "storage_path", "source_path", "path"):
            value = _get_value(video, key)
            if value:
                return str(value)
    return None


def _read_task_sport_code(task: Any) -> str | None:
    for key in ("sport_code", "sport", "event_code"):
        value = _get_value(task, key)
        if isinstance(value, str) and value:
            return value
        if value is not None:
            nested = _get_value(value, "code") or _get_value(value, "sport_code")
            if nested:
                return str(nested)

    video = _get_value(task, "video")
    session = _get_value(video, "session") if video is not None else None
    sport = _get_value(session, "sport") if session is not None else None
    nested = _get_value(sport, "code") or _get_value(sport, "sport_code")
    if nested:
        return str(nested)
    return None


def _get_value(obj: Any, key: str) -> Any:
    if isinstance(obj, Mapping):
        return obj.get(key)
    return getattr(obj, key, None)


def _set_value(obj: Any, key: str, value: Any) -> bool:
    if obj is None:
        return False
    if isinstance(obj, dict):
        obj[key] = value
        return True
    if hasattr(obj, key):
        setattr(obj, key, value)
        return True
    return False


def _mark_task_running(task: Any | None, db: Any | None) -> None:
    if task is None:
        return
    _set_first_existing(task, ("status", "state"), "processing")
    _set_first_existing(task, ("progress",), 5)
    _set_first_existing(task, ("started_at", "analysis_started_at"), _now())
    _set_first_existing(task, ("updated_at",), _now())
    _commit(db)


def _mark_task_completed(task: Any | None, db: Any | None, result: dict[str, Any]) -> None:
    if task is None:
        return
    persisted = _persist_backend_result(db, task, result)
    _set_first_existing(task, ("status", "state"), "completed")
    _set_first_existing(task, ("progress",), 100)
    if not persisted:
        _set_result_payload(task, result)
    _set_first_existing(task, ("score", "total_score"), result.get("score", {}).get("total"))
    _set_first_existing(task, ("grade",), result.get("score", {}).get("grade"))
    _set_first_existing(task, ("completed_at", "finished_at", "analysis_finished_at"), _now())
    _set_first_existing(task, ("updated_at",), _now())
    video = _get_value(task, "video")
    session = _get_value(video, "session") if video is not None else None
    _set_first_existing(session, ("status",), "completed")
    _commit(db)


def _mark_task_failed(task: Any | None, db: Any | None, exc: Exception) -> None:
    _rollback(db)
    if task is None:
        return
    _set_first_existing(task, ("status", "state"), "failed")
    _set_first_existing(task, ("progress",), 100)
    _set_first_existing(task, ("error_code",), exc.__class__.__name__)
    _set_first_existing(task, ("error_message", "error", "failure_reason"), str(exc))
    _set_first_existing(task, ("completed_at", "finished_at", "analysis_finished_at"), _now())
    _set_first_existing(task, ("updated_at",), _now())
    video = _get_value(task, "video")
    session = _get_value(video, "session") if video is not None else None
    _set_first_existing(session, ("status",), "failed")
    _commit(db)


def _run_task_from_session(
    task_id: Any,
    sport_code: str | None,
    video_path: str | None,
    include_keypoints: bool,
    pose_options: dict[str, Any] | None,
) -> dict[str, Any]:
    try:
        from app.db.database import SessionLocal
        from app.models.entities import AnalysisTask
    except Exception as exc:
        raise AnalysisWorkerError(
            "Cannot open backend database session. Pass db/session explicitly or call analyze_video_for_sport."
        ) from exc

    with SessionLocal() as db:
        task = db.get(AnalysisTask, task_id)
        if task is None:
            raise AnalysisWorkerError(f"Analysis task not found: {task_id}")

        resolved_video_path = video_path or _read_task_video_path(task)
        resolved_sport_code = sport_code or _read_task_sport_code(task) or "standing_long_jump"
        if not resolved_video_path:
            raise AnalysisWorkerError(f"Analysis task {task_id} has no readable video path.")

        try:
            _mark_task_running(task, db)
            result = analyze_video_for_sport(
                video_path=resolved_video_path,
                sport_code=resolved_sport_code,
                include_keypoints=include_keypoints,
                pose_options=pose_options,
            )
            _mark_task_completed(task, db, result)
            return result
        except Exception as exc:
            _mark_task_failed(task, db, exc)
            raise


def _set_result_payload(task: Any, result: dict[str, Any]) -> None:
    if isinstance(task, dict):
        for key in ("result_json", "analysis_result", "report_json", "result"):
            if key in task:
                task[key] = result
                return
        task["result"] = result
        return
    for key in ("result_json", "analysis_result", "report_json"):
        if hasattr(task, key):
            setattr(task, key, result)
            return


def _persist_backend_result(db: Any | None, task: Any, result: dict[str, Any]) -> bool:
    if db is None:
        return False
    try:
        from app.core.config import settings
        from app.models.entities import AnalysisResult, FeedbackItem, MetricValue, PhaseSegment
    except Exception:
        return False

    video = _get_value(task, "video")
    session = _get_value(video, "session") if video is not None else None
    session_id = _get_value(video, "session_id") or _get_value(session, "id")
    if not session_id:
        return False

    existing_result = _get_value(task, "result")
    if existing_result is not None:
        db.delete(existing_result)
        db.flush()

    keypoints_path = _write_keypoints_file(settings, _get_value(task, "id"), result.get("keypoints"))
    result_json = _compact_result_json(result)
    score = result.get("score") or {}
    analysis_result = AnalysisResult(
        task_id=_get_value(task, "id"),
        session_id=session_id,
        total_score=float(score.get("total") or 0),
        grade=str(score.get("grade") or "D"),
        summary=score.get("summary"),
        keypoints_path=keypoints_path,
        result_json=result_json,
    )
    db.add(analysis_result)
    db.flush()

    for phase in result.get("phases", []):
        db.add(
            PhaseSegment(
                result_id=analysis_result.id,
                phase_code=phase.get("code", ""),
                phase_name=phase.get("name", ""),
                start_frame=int(phase.get("start_frame") or 0),
                end_frame=int(phase.get("end_frame") or 0),
                start_time_ms=int(phase.get("start_time_ms") or 0),
                end_time_ms=int(phase.get("end_time_ms") or 0),
                confidence=float(phase.get("confidence") or 0.7),
            )
        )

    for metric in result.get("metrics", []):
        db.add(
            MetricValue(
                result_id=analysis_result.id,
                metric_code=metric.get("code", ""),
                metric_name=metric.get("name", ""),
                value=metric.get("value"),
                unit=metric.get("unit"),
                level=metric.get("level"),
                description=metric.get("description"),
                series_json=_series_payload(metric),
            )
        )

    for item in result.get("feedback", []):
        related_metrics = item.get("related_metrics") or []
        db.add(
            FeedbackItem(
                result_id=analysis_result.id,
                severity=item.get("severity", "medium"),
                title=_feedback_title(item),
                body=_feedback_body(item),
                related_metric_code=related_metrics[0] if related_metrics else None,
                related_phase_code=item.get("related_phase_code"),
            )
        )

    return True


def _compact_result_json(result: dict[str, Any]) -> dict[str, Any]:
    compact = {key: value for key, value in result.items() if key != "keypoints"}
    if "score" in result:
        compact["score_items"] = result["score"].get("items", [])
    return compact


def _write_keypoints_file(settings: Any, task_id: Any, keypoints: Any) -> str | None:
    if not keypoints or not task_id:
        return None
    settings.ensure_storage_dirs()
    path = settings.keypoints_dir / f"{task_id}.json"
    with path.open("w", encoding="utf-8") as file:
        json.dump(keypoints, file, ensure_ascii=False)
    return str(path)


def _feedback_title(item: dict[str, Any]) -> str:
    message = str(item.get("message") or item.get("code") or "动作建议")
    return message[:80]


def _feedback_body(item: dict[str, Any]) -> str:
    message = str(item.get("message") or "")
    suggestions = item.get("suggestions") or []
    if suggestions:
        return message + "\n" + "\n".join(f"- {suggestion}" for suggestion in suggestions)
    return message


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


def _set_first_existing(obj: Any, keys: tuple[str, ...], value: Any) -> bool:
    for key in keys:
        if isinstance(obj, dict) or hasattr(obj, key):
            return _set_value(obj, key, value)
    if isinstance(obj, dict) and keys:
        obj[keys[0]] = value
        return True
    return False


def _commit(db: Any | None) -> None:
    commit = getattr(db, "commit", None)
    if callable(commit):
        commit()


def _rollback(db: Any | None) -> None:
    rollback = getattr(db, "rollback", None)
    if callable(rollback):
        rollback()


def _now() -> datetime:
    return datetime.now(timezone.utc)
