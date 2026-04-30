from __future__ import annotations

import math
from pathlib import Path
import sys


API_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(API_ROOT))

from app.algorithms.registry import UnsupportedSportError, analyze_pose_for_sport
from app.algorithms.registry import get_supported_sports
from app.algorithms.standing_long_jump import StandingLongJumpAnalyzer, analyze_standing_long_jump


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


def _pose_frame(frame_index: int, hip_x: float, hip_y: float, flex: float) -> dict:
    landmarks = [_landmark(index, 0.2 + index * 0.005, 0.2, 0.8) for index in range(33)]
    knee_x = hip_x + 0.04 + 0.09 * flex
    knee_y = hip_y + 0.20 - 0.04 * flex
    ankle_x = hip_x + 0.08 - 0.04 * flex
    ankle_y = hip_y + 0.40 - 0.05 * flex
    shoulder_x = hip_x - 0.03 + 0.02 * flex
    shoulder_y = hip_y - 0.23
    elbow_x = shoulder_x - 0.08 + 0.16 * (1 - flex)
    elbow_y = shoulder_y + 0.12
    wrist_x = elbow_x - 0.06 + 0.18 * (1 - flex)
    wrist_y = elbow_y + 0.10

    for side_offset in (0, 1):
        shoulder = 11 + side_offset
        elbow = 13 + side_offset
        wrist = 15 + side_offset
        hip = 23 + side_offset
        knee = 25 + side_offset
        ankle = 27 + side_offset
        heel = 29 + side_offset
        foot = 31 + side_offset
        x_offset = side_offset * 0.015
        landmarks[shoulder] = _landmark(shoulder, shoulder_x + x_offset, shoulder_y)
        landmarks[elbow] = _landmark(elbow, elbow_x + x_offset, elbow_y)
        landmarks[wrist] = _landmark(wrist, wrist_x + x_offset, wrist_y)
        landmarks[hip] = _landmark(hip, hip_x + x_offset, hip_y)
        landmarks[knee] = _landmark(knee, knee_x + x_offset, knee_y)
        landmarks[ankle] = _landmark(ankle, ankle_x + x_offset, ankle_y)
        landmarks[heel] = _landmark(heel, ankle_x - 0.03 + x_offset, ankle_y + 0.02)
        landmarks[foot] = _landmark(foot, ankle_x + 0.06 + x_offset, ankle_y + 0.02)

    return {
        "frame_index": frame_index,
        "analysis_index": frame_index,
        "timestamp_ms": frame_index * 40,
        "pose_detected": True,
        "landmarks": landmarks,
    }


def _synthetic_pose_data() -> dict:
    frames = []
    for index in range(70):
        if index < 18:
            phase = index / 17
            hip_y = 0.50 + 0.10 * phase
            flex = phase
        elif index < 34:
            phase = (index - 18) / 15
            hip_y = 0.60 - 0.18 * phase
            flex = 1 - 0.8 * phase
        elif index < 50:
            phase = (index - 34) / 15
            hip_y = 0.42 - 0.05 * (1 - abs(phase * 2 - 1))
            flex = 0.2 + 0.5 * phase
        elif index < 58:
            phase = (index - 50) / 7
            hip_y = 0.45 + 0.12 * phase
            flex = 0.7
        else:
            phase = (index - 58) / 11
            hip_y = 0.57 + 0.01 * min(phase, 1)
            flex = 0.7 - 0.25 * min(phase, 1)
        hip_x = 0.40 + 0.20 * min(index / 58, 1)
        frames.append(_pose_frame(index, hip_x, hip_y, flex))
    return {
        "video_meta": {"fps": 25, "analysis_fps": 25, "frame_count": len(frames), "width": 1280, "height": 720},
        "quality": {"valid_frame_ratio": 1.0, "mean_visibility": 0.9, "warnings": []},
        "frames": frames,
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


def _sit_up_pose_data() -> dict:
    frames = []
    angles = [10, 14, 24, 40, 58, 72, 66, 48, 28, 12] * 4
    for index, angle in enumerate(angles):
        frames.append(_sit_up_frame(index, angle))
    return {
        "video_meta": {"fps": 25, "analysis_fps": 25, "frame_count": len(frames), "width": 1280, "height": 720},
        "quality": {"valid_frame_ratio": 1.0, "mean_visibility": 0.9, "warnings": []},
        "frames": frames,
    }


def _squat_frame(frame_index: int, flex: float) -> dict:
    landmarks = [_landmark(index, 0.2 + index * 0.005, 0.2, 0.8) for index in range(33)]
    hip_x = 0.48 - 0.06 * flex
    hip_y = 0.38 + 0.20 * flex
    knee_x = 0.55 + 0.05 * flex
    knee_y = 0.62 + 0.03 * flex
    ankle_x = 0.59
    ankle_y = 0.84
    shoulder_x = hip_x + 0.02 + 0.08 * flex
    shoulder_y = hip_y - 0.27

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


def _squat_pose_data() -> dict:
    frames = []
    flex_values = [0.0, 0.1, 0.35, 0.65, 0.95, 1.0, 0.8, 0.45, 0.15, 0.0] * 3
    for index, flex in enumerate(flex_values):
        frames.append(_squat_frame(index, flex))
    return {
        "video_meta": {"fps": 25, "analysis_fps": 25, "frame_count": len(frames), "width": 1280, "height": 720},
        "quality": {"valid_frame_ratio": 1.0, "mean_visibility": 0.9, "warnings": []},
        "frames": frames,
    }


def test_standing_long_jump_output_shape() -> None:
    result = analyze_standing_long_jump(_synthetic_pose_data())

    assert result["sport_code"] == "standing_long_jump"
    assert set(result["key_frames"]) == {"preparation_lowest", "takeoff", "flight_peak", "landing", "stabilized"}
    assert len(result["phases"]) == 5
    assert 0 <= result["score"]["total"] <= 100
    assert result["feedback"]
    assert {metric["code"] for metric in result["metrics"]} >= {
        "min_knee_angle_before_takeoff",
        "flight_duration_ms",
        "landing_knee_angle",
    }
    landing_metric = next(metric for metric in result["metrics"] if metric["code"] == "landing_knee_angle")
    assert landing_metric["series"]
    assert {"frame", "time_ms", "value"} <= set(landing_metric["series"][0])


def test_registry_dispatches_standing_long_jump_alias() -> None:
    result = analyze_pose_for_sport(_synthetic_pose_data(), "立定跳远")
    assert result["sport_code"] == "standing_long_jump"


def test_registry_dispatches_sit_up_alias() -> None:
    result = analyze_pose_for_sport(_sit_up_pose_data(), "1分钟仰卧起坐")
    assert result["sport_code"] == "sit_up"
    assert len(result["phases"]) == 4
    assert {metric["code"] for metric in result["metrics"]} >= {"rep_count", "trunk_curl_range", "rhythm_consistency"}
    assert result["score"]["total"] > 0
    assert next(metric for metric in result["metrics"] if metric["code"] == "trunk_curl_range")["series"]


def test_registry_dispatches_squat_alias() -> None:
    result = analyze_pose_for_sport(_squat_pose_data(), "深蹲/半蹲训练")
    assert result["sport_code"] == "squat"
    assert len(result["phases"]) == 5
    assert {metric["code"] for metric in result["metrics"]} >= {"min_knee_angle", "knee_ankle_offset_bottom", "hip_sway"}
    assert result["score"]["total"] > 0
    assert next(metric for metric in result["metrics"] if metric["code"] == "min_knee_angle")["series"]


def test_supported_sports_include_new_actions() -> None:
    codes = {sport["sport_code"] for sport in get_supported_sports()}
    assert {"standing_long_jump", "sit_up", "squat"} <= codes


def test_registry_rejects_unsupported_sport() -> None:
    try:
        analyze_pose_for_sport(_synthetic_pose_data(), "basketball")
    except UnsupportedSportError as exc:
        assert "Unsupported sport_code" in str(exc)
    else:
        raise AssertionError("Expected UnsupportedSportError")


def test_arm_timing_uses_takeoff_near_forward_velocity() -> None:
    analyzer = StandingLongJumpAnalyzer()
    fps = 25.0
    prep = 30
    takeoff = 60
    landing = 72
    length = 90
    features = {
        "hip_x": [0.35 + index * 0.003 for index in range(length)],
        "shoulder_x": [0.50 for _ in range(length)],
        "wrist_x": [0.15 for _ in range(length)],
    }

    for index in range(8, 15):
        features["wrist_x"][index] += (index - 7) * 0.08
    for index, value in [(54, 0.20), (55, 0.25), (56, 0.33), (57, 0.43), (58, 0.54), (59, 0.61), (60, 0.65)]:
        features["wrist_x"][index] = value

    delta_ms = analyzer._arm_swing_timing_delta_ms(features, prep, takeoff, landing, fps)

    assert delta_ms is not None
    assert -250 <= delta_ms <= 80


def test_extension_sync_uses_coupled_velocity_not_isolated_peaks() -> None:
    analyzer = StandingLongJumpAnalyzer()
    fps = 25.0
    prep = 30
    takeoff = 60
    length = 80
    features = {
        "knee_angle_velocity": [0.0 for _ in range(length)],
        "hip_angle_velocity": [0.0 for _ in range(length)],
    }
    features["knee_angle_velocity"][34] = 500.0
    features["hip_angle_velocity"][58] = 500.0
    for offset, index in enumerate(range(52, 57)):
        features["knee_angle_velocity"][index] = 220.0 + offset * 12.0
        features["hip_angle_velocity"][index] = 210.0 + offset * 10.0

    score = analyzer._extension_sync_score(features, prep, takeoff, fps)

    assert score >= 80
