from __future__ import annotations

from pathlib import Path
import sys


API_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(API_ROOT))

from app.services import video_storage


def test_normalize_mp4_skips_browser_ready_h264(tmp_path, monkeypatch) -> None:
    path = tmp_path / "ready.mp4"
    path.write_bytes(b"video")
    monkeypatch.setattr(
        video_storage,
        "probe_video",
        lambda _: {"fourcc": "h264", "width": 1280, "height": 720, "fps": 30.0},
    )

    assert video_storage.normalize_mp4_for_browser(path) is None
    assert path.read_bytes() == b"video"


def test_normalize_mp4_skips_when_metadata_is_incomplete(tmp_path, monkeypatch) -> None:
    path = tmp_path / "incomplete.mp4"
    path.write_bytes(b"video")
    monkeypatch.setattr(video_storage, "probe_video", lambda _: {"fourcc": "FMP4"})

    assert video_storage.normalize_mp4_for_browser(path) is None
    assert path.read_bytes() == b"video"
