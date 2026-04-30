import re
import uuid
from pathlib import Path

from fastapi import UploadFile

from app.core.config import settings
from app.core.errors import ApiException


ALLOWED_SUFFIXES = {".mp4", ".mov", ".avi", ".mkv", ".webm"}


def safe_original_filename(filename: str | None) -> str:
    name = Path(filename or "upload.mp4").name
    return name or "upload.mp4"


def build_storage_path(session_id: str, original_filename: str) -> Path:
    suffix = Path(original_filename).suffix.lower() or ".mp4"
    if suffix not in ALLOWED_SUFFIXES:
        raise ApiException(
            "VALIDATION_ERROR",
            "仅支持常见视频文件格式",
            details={"allowed_suffixes": sorted(ALLOWED_SUFFIXES)},
        )
    session_part = re.sub(r"[^A-Za-z0-9_-]", "_", session_id)
    return settings.videos_dir / f"{session_part}_{uuid.uuid4().hex}{suffix}"


async def save_upload_file(upload: UploadFile, destination: Path) -> int:
    settings.ensure_storage_dirs()
    size = 0
    try:
        with destination.open("wb") as out_file:
            while True:
                chunk = await upload.read(1024 * 1024)
                if not chunk:
                    break
                size += len(chunk)
                if size > settings.max_video_size_bytes:
                    out_file.close()
                    destination.unlink(missing_ok=True)
                    raise ApiException("VIDEO_TOO_LARGE", "视频文件过大")
                out_file.write(chunk)
    finally:
        await upload.close()
    return size


def probe_video(path: Path) -> dict[str, int | float | str | None]:
    try:
        import cv2
    except Exception:
        return {}

    capture = cv2.VideoCapture(str(path))
    if not capture.isOpened():
        capture.release()
        return {}

    try:
        fps = float(capture.get(cv2.CAP_PROP_FPS) or 0)
        frame_count = int(capture.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
        width = int(capture.get(cv2.CAP_PROP_FRAME_WIDTH) or 0)
        height = int(capture.get(cv2.CAP_PROP_FRAME_HEIGHT) or 0)
        fourcc_value = int(capture.get(cv2.CAP_PROP_FOURCC) or 0)
        fourcc = "".join(chr(fourcc_value >> 8 * index & 0xFF) for index in range(4)) if fourcc_value else None
        duration_ms = int(frame_count / fps * 1000) if fps > 0 and frame_count > 0 else None
        return {
            "duration_ms": duration_ms,
            "width": width or None,
            "height": height or None,
            "fps": fps or None,
            "frame_count": frame_count or None,
            "fourcc": fourcc,
        }
    finally:
        capture.release()


def normalize_mp4_for_browser(path: Path) -> int | None:
    metadata = probe_video(path)
    fourcc = str(metadata.get("fourcc") or "").lower()
    if path.suffix.lower() != ".mp4" or fourcc in {"h264", "avc1"}:
        return None
    if not metadata.get("width") or not metadata.get("height") or not metadata.get("fps"):
        return None

    try:
        import cv2
    except Exception:
        return None

    source = path.with_name(f"{path.stem}_{uuid.uuid4().hex}_source{path.suffix}")
    temp = path.with_name(f"{path.stem}_{uuid.uuid4().hex}_h264_tmp{path.suffix}")
    path.replace(source)

    capture = cv2.VideoCapture(str(source))
    writer = None
    restored = False
    try:
        if not capture.isOpened():
            source.replace(path)
            restored = True
            return None

        width = int(metadata["width"] or 0)
        height = int(metadata["height"] or 0)
        fps = float(metadata["fps"] or 30.0)
        writer = cv2.VideoWriter(str(temp), cv2.VideoWriter_fourcc(*"avc1"), fps, (width, height))
        if not writer.isOpened():
            source.replace(path)
            restored = True
            return None

        written = 0
        while True:
            ok, frame = capture.read()
            if not ok:
                break
            writer.write(frame)
            written += 1

        if written <= 0:
            source.replace(path)
            restored = True
            return None
    except Exception:
        if source.exists() and not path.exists():
            source.replace(path)
            restored = True
        return None
    finally:
        capture.release()
        if writer is not None:
            writer.release()
        if restored:
            temp.unlink(missing_ok=True)

    replacement_metadata = probe_video(temp)
    replacement_fourcc = str(replacement_metadata.get("fourcc") or "").lower()
    if replacement_fourcc not in {"h264", "avc1"}:
        source.replace(path)
        temp.unlink(missing_ok=True)
        return None

    temp.replace(path)
    source.unlink(missing_ok=True)
    return path.stat().st_size
