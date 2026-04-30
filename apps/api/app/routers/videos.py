from pathlib import Path

from fastapi import APIRouter, Depends
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.core.errors import not_found
from app.db.database import get_db
from app.models.entities import Video

router = APIRouter(prefix="/videos", tags=["videos"])


@router.get("/{video_id}/file")
def get_video_file(video_id: str, db: Session = Depends(get_db)) -> FileResponse:
    video = db.get(Video, video_id)
    if video is None:
        raise not_found("视频不存在")
    return _file_response(video.storage_path, video.mime_type, video.original_filename)


@router.get("/{video_id}/annotated-file")
def get_annotated_video_file(video_id: str, db: Session = Depends(get_db)) -> FileResponse:
    video = db.get(Video, video_id)
    if video is None:
        raise not_found("视频不存在")
    if not video.annotated_path:
        raise not_found("标注视频不存在")
    return _file_response(video.annotated_path, video.mime_type, video.original_filename)


def _file_response(path_value: str, mime_type: str | None, filename: str) -> FileResponse:
    path = Path(path_value)
    if not path.exists() or not path.is_file():
        raise not_found("视频文件不存在")
    return FileResponse(
        path,
        media_type=mime_type or "application/octet-stream",
        filename=filename,
        content_disposition_type="inline",
    )
