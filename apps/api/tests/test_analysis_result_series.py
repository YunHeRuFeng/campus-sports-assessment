from __future__ import annotations

import math
import sys
from pathlib import Path
from types import SimpleNamespace


API_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(API_ROOT))

from app.routers.analysis import _fallback_metric_series_by_code, _metric_series


def _landmark(index: int, x: float, y: float, visibility: float = 0.9) -> dict:
    return {
        "index": index,
        "name": f"landmark_{index}",
        "x": x,
        "y": y,
        "z": 0.0,
        "visibility": visibility,
        "presence": visibility,
        "pixel": {"x": int(x * 1280), "y": int(y * 720)},
    }


def _sit_up_frame(frame_index: int, trunk_angle: float) -> dict:
    landmarks = [_landmark(index, 0.2 + index * 0.005, 0.2, 0.8) for index in range(33)]
    hip_x = 0.50
    hip_y = 0.68
    trunk_length = 0.30
    radians = math.radians(trunk_angle)
    shoulder_x = hip_x - math.cos(radians) * trunk_length
    shoulder_y = hip_y - math.sin(radians) * trunk_length
    knee_x = hip_x + 0.22
    knee_y = hip_y - 0.15
    ankle_x = hip_x + 0.42
    ankle_y = hip_y - 0.02

    for side_offset in (0, 1):
        x_offset = side_offset * 0.015
        landmarks[11 + side_offset] = _landmark(11 + side_offset, shoulder_x + x_offset, shoulder_y)
        landmarks[23 + side_offset] = _landmark(23 + side_offset, hip_x + x_offset, hip_y)
        landmarks[25 + side_offset] = _landmark(25 + side_offset, knee_x + x_offset, knee_y)
        landmarks[27 + side_offset] = _landmark(27 + side_offset, ankle_x + x_offset, ankle_y)

    return {
        "frame_index": frame_index,
        "analysis_index": frame_index,
        "timestamp_ms": frame_index * 40,
        "pose_detected": True,
        "landmarks": landmarks,
    }


def test_metric_series_normalizes_null_and_json_points() -> None:
    assert _metric_series(None) == []
    assert _metric_series("null") == []
    assert _metric_series('[{"frame": 3, "time_ms": 120, "value": 45.1234}]') == [
        {"frame": 3, "time_ms": 120, "value": 45.123}
    ]


def test_fallback_metric_series_uses_saved_keypoints(tmp_path: Path) -> None:
    frames = [_sit_up_frame(index, angle) for index, angle in enumerate([10, 16, 30, 52, 72, 60, 38, 18] * 3)]
    keypoints_path = tmp_path / "keypoints.json"
    keypoints_path.write_text(
        '{"format":"mediapipe_pose_33","frames":' + __import__("json").dumps(frames) + "}",
        encoding="utf-8",
    )

    result = SimpleNamespace(
        keypoints_path=str(keypoints_path),
        result_json={"quality": {"valid_frame_ratio": 1.0, "mean_visibility": 0.9, "warnings": []}},
        metrics=[SimpleNamespace(series_json=None)],
        session=SimpleNamespace(sport=SimpleNamespace(code="sit_up")),
    )
    video = SimpleNamespace(fps=25.0, width=1280, height=720, duration_ms=960)

    fallback = _fallback_metric_series_by_code(result, video)

    assert fallback["trunk_curl_range"]
    assert {"frame", "time_ms", "value"} <= set(fallback["trunk_curl_range"][0])
