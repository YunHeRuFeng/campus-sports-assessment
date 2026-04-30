from __future__ import annotations

from dataclasses import dataclass
from statistics import mean, pstdev
from typing import Any

from .geometry import (
    angle_three_points,
    clamp,
    range_or_none,
    safe_mean,
    score_from_thresholds,
    signed_angle_from_vertical,
    smooth_numeric_series,
    value_at,
)
from .metric_series import cumulative_count_series, event_series, feature_series, metric


SPORT_CODE = "squat"
SPORT_NAME = "深蹲/半蹲训练"
ANALYZER_VERSION = "0.1.0"

SIDE_LANDMARKS = {
    "left": {"shoulder": 11, "hip": 23, "knee": 25, "ankle": 27},
    "right": {"shoulder": 12, "hip": 24, "knee": 26, "ankle": 28},
}

CORE_JOINTS = ("shoulder", "hip", "knee", "ankle")
PHASE_NAMES = {
    "ready": "准备站立",
    "descent": "下蹲控制",
    "bottom": "最低点控制",
    "ascent": "蹬伸还原",
    "finish": "结束稳定",
}


@dataclass(frozen=True)
class AnalyzerConfig:
    min_visibility: float = 0.35
    smoothing_window: int = 5
    interpolation_gap: int = 5


class SquatAnalyzer:
    def __init__(self, config: AnalyzerConfig | None = None) -> None:
        self.config = config or AnalyzerConfig()

    def analyze(self, pose_data: dict[str, Any]) -> dict[str, Any]:
        frames = list(pose_data.get("frames") or [])
        video_meta = dict(pose_data.get("video_meta") or {})
        fps = float(video_meta.get("analysis_fps") or video_meta.get("fps") or 30.0)
        base_quality = dict(pose_data.get("quality") or {})

        if not frames:
            return self._empty_result(video_meta, base_quality, "No pose frames were supplied.")

        side = self._select_main_side(frames)
        features = self._smooth_features(self._extract_features(frames, side))
        valid_indices = [index for index, valid in enumerate(features["valid"]) if valid]
        warnings = list(base_quality.get("warnings") or [])

        if len(valid_indices) < max(8, len(frames) * 0.2):
            warnings.append("Too few high-confidence frames for reliable squat analysis.")
            return self._low_confidence_result(video_meta, base_quality, side, warnings)

        cycle = self._detect_reps(features, valid_indices, fps)
        key_positions = self._key_positions(valid_indices, cycle)
        phases = self._build_phases(frames, key_positions, valid_indices)
        metrics = self._compute_metrics(frames, features, cycle, valid_indices)
        score = self._score(metrics)
        feedback = self._feedback(metrics, score)

        return {
            "sport_code": SPORT_CODE,
            "sport_name": SPORT_NAME,
            "analyzer_version": ANALYZER_VERSION,
            "video_meta": video_meta,
            "quality": {
                **base_quality,
                "valid_frame_ratio": round(len(valid_indices) / len(frames), 4),
                "mean_visibility": base_quality.get("mean_visibility", self._mean_visibility(frames)),
                "main_side": side,
                "warnings": warnings,
            },
            "key_frames": {name: self._frame_number(frames, position) for name, position in key_positions.items()},
            "phases": phases,
            "metrics": metrics,
            "score": score,
            "feedback": feedback,
        }

    def _extract_features(self, frames: list[dict[str, Any]], side: str) -> dict[str, list[Any]]:
        ids = SIDE_LANDMARKS[side]
        features: dict[str, list[Any]] = {
            "valid": [],
            "hip_x": [],
            "hip_y": [],
            "knee_angle": [],
            "hip_angle": [],
            "trunk_angle": [],
            "knee_ankle_dx": [],
            "shoulder_hip_dx": [],
        }

        for frame in frames:
            landmarks = frame.get("landmarks") or []
            points = {joint: self._landmark(landmarks, index) for joint, index in ids.items()}
            visible_core = [points[joint] for joint in CORE_JOINTS if self._is_visible(points[joint])]
            good_landmark_count = sum(
                1
                for landmark in landmarks
                if float(landmark.get("visibility", 0.0) or 0.0) >= self.config.min_visibility
            )
            valid = len(visible_core) == len(CORE_JOINTS) and good_landmark_count >= 16

            shoulder = points["shoulder"]
            hip = points["hip"]
            knee = points["knee"]
            ankle = points["ankle"]
            trunk_angle = signed_angle_from_vertical(hip, shoulder) if valid else None

            features["valid"].append(valid)
            features["hip_x"].append(self._coord(hip, "x") if valid else None)
            features["hip_y"].append(self._coord(hip, "y") if valid else None)
            features["knee_angle"].append(angle_three_points(hip, knee, ankle) if valid else None)
            features["hip_angle"].append(angle_three_points(shoulder, hip, knee) if valid else None)
            features["trunk_angle"].append(abs(trunk_angle) if trunk_angle is not None else None)
            if valid and knee and ankle:
                features["knee_ankle_dx"].append(abs(float(knee["x"]) - float(ankle["x"])))
            else:
                features["knee_ankle_dx"].append(None)
            if valid and shoulder and hip:
                features["shoulder_hip_dx"].append(abs(float(shoulder["x"]) - float(hip["x"])))
            else:
                features["shoulder_hip_dx"].append(None)

        return features

    def _smooth_features(self, raw: dict[str, list[Any]]) -> dict[str, list[Any]]:
        smoothed: dict[str, list[Any]] = {"valid": list(raw["valid"])}
        for name, values in raw.items():
            if name == "valid":
                continue
            smoothed[name] = smooth_numeric_series(
                values,
                window_size=self.config.smoothing_window,
                max_gap=self.config.interpolation_gap,
            )
        return smoothed

    def _detect_reps(self, features: dict[str, list[Any]], valid_indices: list[int], fps: float) -> dict[str, Any]:
        knee_values = [value_at(features["knee_angle"], index) for index in valid_indices]
        numeric = [value for value in knee_values if value is not None]
        if not numeric:
            return {"count": 0, "bottom_indices": [], "top_indices": [], "intervals_ms": []}

        top = max(numeric)
        bottom = min(numeric)
        movement_range = top - bottom
        bottom_threshold = top - max(26.0, movement_range * 0.62)
        top_threshold = top - max(12.0, movement_range * 0.22)

        state = "top"
        bottom_indices: list[int] = []
        top_indices: list[int] = []
        last_transition = valid_indices[0]
        min_gap = max(3, int(round(fps * 0.25)))

        for index in valid_indices:
            knee_angle = value_at(features["knee_angle"], index)
            if knee_angle is None:
                continue
            if state == "top" and knee_angle <= bottom_threshold and index - last_transition >= min_gap:
                bottom_indices.append(index)
                last_transition = index
                state = "bottom"
            elif state == "bottom" and knee_angle >= top_threshold and index - last_transition >= min_gap:
                top_indices.append(index)
                last_transition = index
                state = "top"

        completed = min(len(bottom_indices), len(top_indices))
        intervals_ms = [
            (top_indices[index] - top_indices[index - 1]) * 1000 / fps
            for index in range(1, completed)
        ]
        return {
            "count": completed,
            "bottom_indices": bottom_indices[:completed],
            "top_indices": top_indices[:completed],
            "intervals_ms": intervals_ms,
        }

    def _compute_metrics(
        self,
        frames: list[dict[str, Any]],
        features: dict[str, list[Any]],
        cycle: dict[str, Any],
        valid_indices: list[int],
    ) -> list[dict[str, Any]]:
        bottom_indices = cycle["bottom_indices"]
        if bottom_indices:
            bottom_windows = sorted(
                {
                    index
                    for bottom in bottom_indices
                    for index in range(max(valid_indices[0], bottom - 2), min(valid_indices[-1], bottom + 2) + 1)
                }
            )
        else:
            bottom_windows = valid_indices

        knee_values = [value_at(features["knee_angle"], index) for index in valid_indices]
        hip_x_values = [value_at(features["hip_x"], index) for index in valid_indices]
        first = valid_indices[0]
        last = valid_indices[-1]
        first_bottom = bottom_indices[0] if bottom_indices else first
        last_top = cycle["top_indices"][-1] if cycle["top_indices"] else last
        rhythm_score = self._rhythm_score(cycle["intervals_ms"])
        rhythm_events = [
            (cycle["top_indices"][index], interval)
            for index, interval in enumerate(cycle["intervals_ms"], start=1)
            if index < len(cycle["top_indices"])
        ]
        metric_defs = [
            ("rep_count", "完成次数", int(cycle["count"]), "count", "completion", cumulative_count_series(frames, cycle["top_indices"])),
            ("min_knee_angle", "最低点膝角", self._min(knee_values), "degree", "depth", feature_series(frames, features["knee_angle"], first, last)),
            ("knee_flexion_range", "膝关节屈伸幅度", range_or_none(knee_values), "degree", "depth", feature_series(frames, features["knee_angle"], first, last_top)),
            ("min_hip_angle", "最低点髋角", self._min([value_at(features["hip_angle"], index) for index in bottom_windows]), "degree", "depth", feature_series(frames, features["hip_angle"], max(first, first_bottom - 3), min(last, first_bottom + 3))),
            ("trunk_forward_angle_bottom", "最低点躯干前倾角", safe_mean([value_at(features["trunk_angle"], index) for index in bottom_windows]), "degree", "trunk", feature_series(frames, features["trunk_angle"], max(first, first_bottom - 3), min(last, first_bottom + 3))),
            ("knee_ankle_offset_bottom", "膝踝水平偏移", safe_mean([value_at(features["knee_ankle_dx"], index) for index in bottom_windows]), "normalized", "knee_tracking", feature_series(frames, features["knee_ankle_dx"], max(first, first_bottom - 3), min(last, first_bottom + 3))),
            ("hip_sway", "髋点水平晃动", range_or_none(hip_x_values), "normalized", "stability", feature_series(frames, features["hip_x"], first, last)),
            ("shoulder_hip_alignment", "肩髋对齐偏差", safe_mean([value_at(features["shoulder_hip_dx"], index) for index in bottom_windows]), "normalized", "stability", feature_series(frames, features["shoulder_hip_dx"], first, last)),
            ("rhythm_consistency", "动作节奏稳定性", rhythm_score, "score", "rhythm", rhythm_events or event_series(frames, [(first, rhythm_score), (last, rhythm_score)])),
        ]
        return [metric(code, name, value, unit, group, series) for code, name, value, unit, group, series in metric_defs]

    def _score(self, metrics: list[dict[str, Any]]) -> dict[str, Any]:
        values = {metric["code"]: metric["value"] for metric in metrics}
        items = [
            {"code": "depth_control", "name": "下蹲深度", "weight": 30, "score": self._score_depth(values)},
            {"code": "trunk_stability", "name": "躯干稳定", "weight": 20, "score": self._score_trunk(values)},
            {"code": "knee_tracking", "name": "膝踝轨迹", "weight": 20, "score": self._score_knee_tracking(values)},
            {"code": "rhythm", "name": "动作节奏", "weight": 15, "score": self._value(values, "rhythm_consistency", 60)},
            {"code": "finish_stability", "name": "复位稳定", "weight": 15, "score": self._score_stability(values)},
        ]
        total = round(sum(item["score"] * item["weight"] for item in items) / 100)
        return {
            "total": int(total),
            "grade": self._grade(total),
            "items": [{**item, "score": round(item["score"], 1)} for item in items],
            "summary": self._summary(total),
        }

    def _feedback(self, metrics: list[dict[str, Any]], score: dict[str, Any]) -> list[dict[str, Any]]:
        values = {metric["code"]: metric["value"] for metric in metrics}
        feedback: list[dict[str, Any]] = []
        if self._value(values, "min_knee_angle") > 135 or self._value(values, "knee_flexion_range") < 30:
            feedback.append(self._feedback_item(
                "depth_control",
                "medium",
                "下蹲深度偏浅，髋膝屈曲不够充分。",
                ["先做半蹲到稳定深度，再逐步增加下蹲幅度。", "提示学生髋部向后坐，膝关节自然屈曲。"],
                ["min_knee_angle", "knee_flexion_range"],
            ))
        if self._value(values, "trunk_forward_angle_bottom") > 45:
            feedback.append(self._feedback_item(
                "trunk_stability",
                "medium",
                "下蹲最低点躯干前倾较大，可能出现腰背代偿。",
                ["保持胸廓打开和核心收紧。", "降低速度，先练习靠墙半蹲或徒手箱式深蹲。"],
                ["trunk_forward_angle_bottom"],
            ))
        if self._value(values, "knee_ankle_offset_bottom", 0) > 0.12:
            feedback.append(self._feedback_item(
                "knee_tracking",
                "medium",
                "最低点膝踝轨迹偏差较大，需关注膝盖方向控制。",
                ["提示膝盖朝脚尖方向移动。", "减少塌膝或膝盖明显前顶。"],
                ["knee_ankle_offset_bottom"],
            ))
        if self._value(values, "hip_sway", 0) > 0.10:
            feedback.append(self._feedback_item(
                "finish_stability",
                "low",
                "动作过程中髋点水平晃动较大，稳定性不足。",
                ["降低动作速度，保持双脚站距稳定。"],
                ["hip_sway"],
            ))
        if not feedback:
            feedback.append(self._feedback_item(
                "overall_good",
                "low",
                f"深蹲/半蹲训练动作整体达到 {score['grade']} 等级，深度和稳定性较好。",
                ["继续保持膝踝同向、核心收紧和受控节奏。"],
                [],
            ))
        return feedback

    def _score_depth(self, values: dict[str, Any]) -> float:
        knee = self._value(values, "min_knee_angle")
        if 70 <= knee <= 125:
            knee_score = 100.0
        elif knee > 125:
            knee_score = score_from_thresholds(knee, 125, 165, False)
        else:
            knee_score = score_from_thresholds(knee, 70, 45, True)
        range_score = score_from_thresholds(self._value(values, "knee_flexion_range"), 50, 18, True)
        return safe_mean([knee_score, range_score]) or 0.0

    def _score_trunk(self, values: dict[str, Any]) -> float:
        return score_from_thresholds(self._value(values, "trunk_forward_angle_bottom"), 28, 58, False)

    def _score_knee_tracking(self, values: dict[str, Any]) -> float:
        return score_from_thresholds(self._value(values, "knee_ankle_offset_bottom", 0.2), 0.06, 0.18, False)

    def _score_stability(self, values: dict[str, Any]) -> float:
        hip = score_from_thresholds(self._value(values, "hip_sway", 0.2), 0.04, 0.13, False)
        alignment = score_from_thresholds(self._value(values, "shoulder_hip_alignment", 0.2), 0.06, 0.18, False)
        return safe_mean([hip, alignment]) or 0.0

    def _key_positions(self, valid_indices: list[int], cycle: dict[str, Any]) -> dict[str, int]:
        first = valid_indices[0]
        bottom = cycle["bottom_indices"][0] if cycle["bottom_indices"] else first
        top = cycle["top_indices"][0] if cycle["top_indices"] else bottom
        return {"ready": first, "bottom": max(first, bottom), "return_top": max(bottom, top), "finish": valid_indices[-1]}

    def _build_phases(self, frames: list[dict[str, Any]], key_positions: dict[str, int], valid_indices: list[int]) -> list[dict[str, Any]]:
        first = valid_indices[0]
        last = valid_indices[-1]
        bottom = key_positions["bottom"]
        return_top = key_positions["return_top"]
        ranges = [
            ("ready", first, first),
            ("descent", first, bottom),
            ("bottom", max(first, bottom - 2), min(last, bottom + 2)),
            ("ascent", bottom, return_top),
            ("finish", return_top, last),
        ]
        return [
            {
                "code": code,
                "name": PHASE_NAMES[code],
                "start_frame": self._frame_number(frames, start),
                "end_frame": self._frame_number(frames, end),
                "start_time_ms": frames[start].get("timestamp_ms"),
                "end_time_ms": frames[end].get("timestamp_ms"),
            }
            for code, start, end in ranges
        ]

    def _empty_result(self, video_meta: dict[str, Any], quality: dict[str, Any], warning: str) -> dict[str, Any]:
        warnings = list(quality.get("warnings") or [])
        warnings.append(warning)
        return {
            "sport_code": SPORT_CODE,
            "sport_name": SPORT_NAME,
            "analyzer_version": ANALYZER_VERSION,
            "video_meta": video_meta,
            "quality": {**quality, "valid_frame_ratio": 0.0, "warnings": warnings},
            "key_frames": {},
            "phases": [],
            "metrics": [],
            "score": {"total": 0, "grade": "D", "items": [], "summary": "未检测到可用于分析的深蹲姿态。"},
            "feedback": [self._feedback_item("pose_not_detected", "high", "未检测到稳定人体姿态。", ["请使用侧面固定机位，确保全身完整入镜。"], [])],
        }

    def _low_confidence_result(self, video_meta: dict[str, Any], quality: dict[str, Any], side: str, warnings: list[str]) -> dict[str, Any]:
        return {
            "sport_code": SPORT_CODE,
            "sport_name": SPORT_NAME,
            "analyzer_version": ANALYZER_VERSION,
            "video_meta": video_meta,
            "quality": {**quality, "main_side": side, "warnings": warnings},
            "key_frames": {},
            "phases": [],
            "metrics": [],
            "score": {"total": 0, "grade": "D", "items": [], "summary": "关键点置信度不足，建议重新拍摄。"},
            "feedback": [self._feedback_item("low_pose_quality", "high", "有效姿态帧过少，当前评分不可靠。", ["避免遮挡髋、膝、踝，保持全身在画面中。"], [])],
        }

    def _select_main_side(self, frames: list[dict[str, Any]]) -> str:
        side_scores: dict[str, list[float]] = {"left": [], "right": []}
        for frame in frames:
            landmarks = frame.get("landmarks") or []
            for side, ids in SIDE_LANDMARKS.items():
                for joint in CORE_JOINTS:
                    landmark = self._landmark(landmarks, ids[joint])
                    if landmark:
                        side_scores[side].append(float(landmark.get("visibility", 0.0) or 0.0))
        return "left" if (safe_mean(side_scores["left"]) or 0.0) >= (safe_mean(side_scores["right"]) or 0.0) else "right"

    @staticmethod
    def _metric(code: str, name: str, value: Any, unit: str, group: str) -> dict[str, Any]:
        return metric(code, name, value, unit, group)

    @staticmethod
    def _rhythm_score(intervals_ms: list[float]) -> float:
        if len(intervals_ms) < 2:
            return 65.0
        interval_mean = mean(intervals_ms)
        if interval_mean <= 0:
            return 45.0
        return 100 - clamp((pstdev(intervals_ms) / interval_mean) * 180, 0, 70)

    @staticmethod
    def _min(values: list[Any]) -> float | None:
        numeric_values = [float(value) for value in values if value is not None]
        return min(numeric_values) if numeric_values else None

    @staticmethod
    def _value(values: dict[str, Any], key: str, default: float = 45.0) -> float:
        value = values.get(key)
        return default if value is None else float(value)

    @staticmethod
    def _grade(total: float) -> str:
        if total >= 90:
            return "A"
        if total >= 75:
            return "B"
        if total >= 60:
            return "C"
        return "D"

    @staticmethod
    def _summary(total: float) -> str:
        if total >= 90:
            return "深蹲/半蹲动作规范，深度、轨迹和稳定性较好。"
        if total >= 75:
            return "深蹲/半蹲动作较好，局部姿态控制仍可优化。"
        if total >= 60:
            return "深蹲/半蹲基本完成，需要重点纠正深度或膝踝轨迹。"
        return "深蹲/半蹲动作规范性不足，建议降低难度并重新练习。"

    @staticmethod
    def _feedback_item(code: str, severity: str, message: str, suggestions: list[str], related_metrics: list[str]) -> dict[str, Any]:
        return {"code": code, "severity": severity, "message": message, "suggestions": suggestions, "related_metrics": related_metrics}

    def _landmark(self, landmarks: list[dict[str, Any]], index: int) -> dict[str, Any] | None:
        if index < len(landmarks):
            return landmarks[index]
        for landmark in landmarks:
            if landmark.get("index") == index:
                return landmark
        return None

    def _is_visible(self, landmark: dict[str, Any] | None) -> bool:
        return bool(landmark and float(landmark.get("visibility", 0.0) or 0.0) >= self.config.min_visibility)

    @staticmethod
    def _coord(landmark: dict[str, Any] | None, key: str) -> float | None:
        if landmark is None:
            return None
        value = landmark.get(key)
        return None if value is None else float(value)

    @staticmethod
    def _frame_number(frames: list[dict[str, Any]], position: int) -> int:
        return int(frames[position].get("frame_index", position))

    @staticmethod
    def _mean_visibility(frames: list[dict[str, Any]]) -> float:
        values = [float(landmark.get("visibility", 0.0) or 0.0) for frame in frames for landmark in frame.get("landmarks", [])]
        return round(sum(values) / len(values), 4) if values else 0.0


def analyze_squat(pose_data: dict[str, Any], **kwargs: Any) -> dict[str, Any]:
    config = AnalyzerConfig(**kwargs) if kwargs else None
    return SquatAnalyzer(config).analyze(pose_data)
