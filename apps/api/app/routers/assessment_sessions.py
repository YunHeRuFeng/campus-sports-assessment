from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, UploadFile, status
from sqlalchemy.orm import Session

from app.core.errors import ApiException, not_found
from app.db.database import get_db
from app.models.entities import AnalysisTask, AssessmentSession, Sport, Student, Video
from app.schemas.analysis import AnalysisTaskOut
from app.schemas.assessments import AssessmentSessionCreate, AssessmentSessionOut
from app.schemas.videos import UploadVideoOut, VideoOut
from app.services.analysis_dispatcher import dispatch_analysis_task
from app.services.defaults import get_default_teacher_id
from app.services.video_storage import (
    build_storage_path,
    normalize_mp4_for_browser,
    probe_video,
    safe_original_filename,
    save_upload_file,
)

router = APIRouter(prefix="/assessment-sessions", tags=["assessment sessions"])


@router.post("", response_model=AssessmentSessionOut, status_code=status.HTTP_201_CREATED)
def create_assessment_session(
    payload: AssessmentSessionCreate, db: Session = Depends(get_db)
) -> AssessmentSessionOut:
    student = db.get(Student, payload.student_id)
    if student is None:
        raise not_found("学生不存在")

    sport = db.query(Sport).filter(Sport.code == payload.sport_code).first()
    if sport is None or not sport.is_active:
        raise not_found("体育项目不存在或未启用")

    session = AssessmentSession(
        student_id=student.id,
        sport_id=sport.id,
        teacher_user_id=payload.teacher_user_id or get_default_teacher_id(db),
        title=payload.title,
        recorded_at=payload.recorded_at,
        status="draft",
    )
    db.add(session)
    db.commit()
    db.refresh(session)
    return _session_out(session)


@router.get("/{session_id}", response_model=AssessmentSessionOut)
def get_assessment_session(
    session_id: str, db: Session = Depends(get_db)
) -> AssessmentSessionOut:
    session = db.get(AssessmentSession, session_id)
    if session is None:
        raise not_found("评估会话不存在")
    return _session_out(session)


@router.post(
    "/{session_id}/videos",
    response_model=UploadVideoOut,
    status_code=status.HTTP_201_CREATED,
)
async def upload_video(
    session_id: str,
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    camera_view: str = Form("unknown"),
    notes: str | None = Form(None),
    db: Session = Depends(get_db),
) -> UploadVideoOut:
    session = db.get(AssessmentSession, session_id)
    if session is None:
        raise not_found("评估会话不存在")
    if camera_view not in {"side", "front_side", "unknown"}:
        raise ApiException("VALIDATION_ERROR", "camera_view 仅支持 side/front_side/unknown")

    original_filename = safe_original_filename(file.filename)
    storage_path = build_storage_path(session.id, original_filename)
    file_size = await save_upload_file(file, storage_path)
    normalized_size = normalize_mp4_for_browser(storage_path)
    if normalized_size is not None:
        file_size = normalized_size
    metadata = probe_video(storage_path)

    video = Video(
        session_id=session.id,
        original_filename=original_filename,
        storage_path=str(storage_path),
        mime_type=file.content_type,
        file_size_bytes=file_size,
        duration_ms=metadata.get("duration_ms"),
        width=metadata.get("width"),
        height=metadata.get("height"),
        fps=metadata.get("fps"),
        frame_count=metadata.get("frame_count"),
    )
    task = AnalysisTask(video=video, status="pending", progress=0)
    session.status = "analyzing"

    db.add(video)
    db.add(task)
    db.commit()
    db.refresh(video)
    db.refresh(task)

    background_tasks.add_task(dispatch_analysis_task, task.id)

    return UploadVideoOut(
        video=_video_out(video),
        task=_task_out(task),
    )


def _session_out(session: AssessmentSession) -> AssessmentSessionOut:
    return AssessmentSessionOut(
        id=session.id,
        student_id=session.student_id,
        sport_code=session.sport.code,
        title=session.title,
        recorded_at=session.recorded_at,
        status=session.status,
        created_at=session.created_at,
        updated_at=session.updated_at,
    )


def _video_out(video: Video) -> VideoOut:
    return VideoOut(
        id=video.id,
        original_filename=video.original_filename,
        url=f"/api/v1/videos/{video.id}/file",
        annotated_url=(
            f"/api/v1/videos/{video.id}/annotated-file" if video.annotated_path else None
        ),
        mime_type=video.mime_type,
        file_size_bytes=video.file_size_bytes,
        duration_ms=video.duration_ms,
        width=video.width,
        height=video.height,
        fps=video.fps,
        frame_count=video.frame_count,
    )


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
