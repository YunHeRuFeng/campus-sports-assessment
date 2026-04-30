from pydantic import BaseModel

from app.schemas.analysis import AnalysisTaskOut


class VideoOut(BaseModel):
    id: str
    original_filename: str
    url: str | None = None
    annotated_url: str | None = None
    mime_type: str | None = None
    file_size_bytes: int
    duration_ms: int | None = None
    width: int | None = None
    height: int | None = None
    fps: float | None = None
    frame_count: int | None = None


class UploadVideoOut(BaseModel):
    video: VideoOut
    task: AnalysisTaskOut
