from __future__ import annotations

from pathlib import Path
from typing import Any, Callable

from .mediapipe_pose import extract_pose_landmarks
from .sit_up import SPORT_CODE as SIT_UP_CODE
from .sit_up import SPORT_NAME as SIT_UP_NAME
from .sit_up import analyze_sit_up
from .squat import SPORT_CODE as SQUAT_CODE
from .squat import SPORT_NAME as SQUAT_NAME
from .squat import analyze_squat
from .standing_long_jump import SPORT_CODE as STANDING_LONG_JUMP_CODE
from .standing_long_jump import SPORT_NAME as STANDING_LONG_JUMP_NAME
from .standing_long_jump import analyze_standing_long_jump


Analyzer = Callable[[dict[str, Any]], dict[str, Any]]

_ALIASES = {
    "standing_long_jump": STANDING_LONG_JUMP_CODE,
    "standing-long-jump": STANDING_LONG_JUMP_CODE,
    "long_jump": STANDING_LONG_JUMP_CODE,
    "long-jump": STANDING_LONG_JUMP_CODE,
    "slj": STANDING_LONG_JUMP_CODE,
    "立定跳远": STANDING_LONG_JUMP_CODE,
    "sit_up": SIT_UP_CODE,
    "sit-up": SIT_UP_CODE,
    "situp": SIT_UP_CODE,
    "one_minute_sit_up": SIT_UP_CODE,
    "one-minute-sit-up": SIT_UP_CODE,
    "1分钟仰卧起坐": SIT_UP_CODE,
    "一分钟仰卧起坐": SIT_UP_CODE,
    "仰卧起坐": SIT_UP_CODE,
    "squat": SQUAT_CODE,
    "deep_squat": SQUAT_CODE,
    "deep-squat": SQUAT_CODE,
    "half_squat": SQUAT_CODE,
    "half-squat": SQUAT_CODE,
    "深蹲": SQUAT_CODE,
    "半蹲": SQUAT_CODE,
    "深蹲/半蹲训练": SQUAT_CODE,
}

_ANALYZERS: dict[str, dict[str, Any]] = {
    STANDING_LONG_JUMP_CODE: {
        "sport_code": STANDING_LONG_JUMP_CODE,
        "sport_name": STANDING_LONG_JUMP_NAME,
        "analyzer": analyze_standing_long_jump,
    },
    SIT_UP_CODE: {
        "sport_code": SIT_UP_CODE,
        "sport_name": SIT_UP_NAME,
        "analyzer": analyze_sit_up,
    },
    SQUAT_CODE: {
        "sport_code": SQUAT_CODE,
        "sport_name": SQUAT_NAME,
        "analyzer": analyze_squat,
    },
}


class UnsupportedSportError(ValueError):
    """Raised when no analyzer is registered for a sport code."""


def normalize_sport_code(sport_code: str) -> str:
    normalized = (sport_code or "").strip().lower()
    return _ALIASES.get(normalized, normalized)


def get_supported_sports() -> list[dict[str, str]]:
    return [
        {
            "sport_code": entry["sport_code"],
            "sport_name": entry["sport_name"],
        }
        for entry in _ANALYZERS.values()
    ]


def get_analyzer(sport_code: str) -> Analyzer:
    normalized = normalize_sport_code(sport_code)
    entry = _ANALYZERS.get(normalized)
    if not entry:
        supported = ", ".join(sorted(_ANALYZERS))
        raise UnsupportedSportError(f"Unsupported sport_code '{sport_code}'. Supported sports: {supported}.")
    return entry["analyzer"]


def analyze_pose_for_sport(
    pose_data: dict[str, Any],
    sport_code: str,
    include_keypoints: bool = False,
) -> dict[str, Any]:
    analyzer = get_analyzer(sport_code)
    result = analyzer(pose_data)
    if include_keypoints:
        result["keypoints"] = {
            "format": pose_data.get("pose_model", {}).get("landmark_format", "mediapipe_pose_33_normalized_pixel_v1"),
            "frames": pose_data.get("frames", []),
        }
        if "pose_model" in pose_data:
            result["pose_model"] = pose_data["pose_model"]
    return result


def analyze_video_for_sport(
    video_path: str | Path,
    sport_code: str,
    include_keypoints: bool = True,
    pose_options: dict[str, Any] | None = None,
) -> dict[str, Any]:
    pose_data = extract_pose_landmarks(video_path, **(pose_options or {}))
    return analyze_pose_for_sport(pose_data, sport_code=sport_code, include_keypoints=include_keypoints)
