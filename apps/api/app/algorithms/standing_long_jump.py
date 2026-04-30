from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from .geometry import (
    angle_from_horizontal,
    angle_three_points,
    clamp,
    first_derivative,
    range_or_none,
    safe_mean,
    score_from_thresholds,
    signed_angle_from_vertical,
    smooth_numeric_series,
    value_at,
)
from .metric_series import event_series, feature_series, metric


SPORT_CODE = "standing_long_jump"
SPORT_NAME = "立定跳远"
ANALYZER_VERSION = "0.2.0"

SIDE_LANDMARKS = {
    "left": {
        "shoulder": 11,
        "elbow": 13,
        "wrist": 15,
        "hip": 23,
        "knee": 25,
        "ankle": 27,
        "heel": 29,
        "foot_index": 31,
    },
    "right": {
        "shoulder": 12,
        "elbow": 14,
        "wrist": 16,
        "hip": 24,
        "knee": 26,
        "ankle": 28,
        "heel": 30,
        "foot_index": 32,
    },
}

CORE_JOINTS = ("shoulder", "hip", "knee", "ankle")
PHASE_NAMES = {
    "preparation": "起跳准备",
    "arm_swing_takeoff": "摆臂蹬伸",
    "flight": "腾空阶段",
    "landing_buffer": "落地缓冲",
    "stabilization": "稳定结束",
}


@dataclass(frozen=True)
class AnalyzerConfig:
    min_visibility: float = 0.35
    smoothing_window: int = 5
    interpolation_gap: int = 5


class StandingLongJumpAnalyzer:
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
        raw_features = self._extract_features(frames, side)
        features = self._smooth_features(raw_features, fps)
        valid_indices = [index for index, valid in enumerate(features["valid"]) if valid]

        warnings = list(base_quality.get("warnings") or [])
        if len(valid_indices) < max(8, len(frames) * 0.2):
            warnings.append("Too few high-confidence frames for reliable standing long jump analysis.")
            return self._low_confidence_result(video_meta, base_quality, side, warnings)

        key_positions = self._detect_key_positions(features, valid_indices, fps)
        key_frames = {
            name: self._frame_number(frames, position)
            for name, position in key_positions.items()
        }
        phases = self._build_phases(frames, key_positions, valid_indices)
        metrics = self._compute_metrics(frames, features, key_positions, fps)
        score = self._score(metrics)
        feedback = self._feedback(metrics, score)

        valid_frame_ratio = len(valid_indices) / len(frames)
        quality = {
            **base_quality,
            "valid_frame_ratio": round(valid_frame_ratio, 4),
            "mean_visibility": base_quality.get("mean_visibility", self._mean_visibility(frames)),
            "main_side": side,
            "warnings": warnings,
        }

        return {
            "sport_code": SPORT_CODE,
            "sport_name": SPORT_NAME,
            "analyzer_version": ANALYZER_VERSION,
            "video_meta": video_meta,
            "quality": quality,
            "key_frames": key_frames,
            "phases": phases,
            "metrics": metrics,
            "score": score,
            "feedback": feedback,
        }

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
            "score": {
                "total": 0,
                "grade": "D",
                "items": [],
                "summary": "未检测到可用于分析的姿态关键点。",
            },
            "feedback": [
                {
                    "code": "pose_not_detected",
                    "severity": "high",
                    "message": "未检测到稳定的人体姿态，无法完成动作规范评估。",
                    "suggestions": ["请使用单人完整入镜、固定机位、光线充足的横屏视频重新分析。"],
                    "related_metrics": [],
                }
            ],
        }

    def _low_confidence_result(
        self,
        video_meta: dict[str, Any],
        quality: dict[str, Any],
        side: str,
        warnings: list[str],
    ) -> dict[str, Any]:
        return {
            "sport_code": SPORT_CODE,
            "sport_name": SPORT_NAME,
            "analyzer_version": ANALYZER_VERSION,
            "video_meta": video_meta,
            "quality": {**quality, "main_side": side, "warnings": warnings},
            "key_frames": {},
            "phases": [],
            "metrics": [],
            "score": {
                "total": 0,
                "grade": "D",
                "items": [],
                "summary": "关键点置信度不足，建议重新拍摄。",
            },
            "feedback": [
                {
                    "code": "low_pose_quality",
                    "severity": "high",
                    "message": "有效姿态帧过少，当前评分不可靠。",
                    "suggestions": ["确保学生从起跳准备到落地稳定完整入镜，避免遮挡。"],
                    "related_metrics": [],
                }
            ],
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
        left_score = safe_mean(side_scores["left"]) or 0.0
        right_score = safe_mean(side_scores["right"]) or 0.0
        return "left" if left_score >= right_score else "right"

    def _extract_features(self, frames: list[dict[str, Any]], side: str) -> dict[str, list[Any]]:
        ids = SIDE_LANDMARKS[side]
        opposite_side = "right" if side == "left" else "left"
        opposite_ids = SIDE_LANDMARKS[opposite_side]
        features: dict[str, list[Any]] = {
            "valid": [],
            "hip_x": [],
            "hip_y": [],
            "foot_y": [],
            "foot_x": [],
            "shoulder_x": [],
            "wrist_x": [],
            "wrist_angle": [],
            "knee_angle": [],
            "hip_angle": [],
            "ankle_angle": [],
            "elbow_angle": [],
            "trunk_angle": [],
            "thigh_angle": [],
            "shoulder_hip_dx": [],
            "symmetry_knee_delta": [],
        }

        for frame in frames:
            landmarks = frame.get("landmarks") or []
            points = {joint: self._landmark(landmarks, index) for joint, index in ids.items()}
            opposite_points = {
                joint: self._landmark(landmarks, index)
                for joint, index in opposite_ids.items()
                if joint in {"hip", "knee", "ankle"}
            }
            visible_core = [
                points[joint]
                for joint in CORE_JOINTS
                if self._is_visible(points[joint])
            ]
            good_landmark_count = sum(
                1
                for landmark in landmarks
                if float(landmark.get("visibility", 0.0) or 0.0) >= self.config.min_visibility
            )
            valid = len(visible_core) == len(CORE_JOINTS) and good_landmark_count >= 20

            hip = points["hip"]
            knee = points["knee"]
            ankle = points["ankle"]
            foot = points["foot_index"] or points["heel"] or ankle
            shoulder = points["shoulder"]
            elbow = points["elbow"]
            wrist = points["wrist"]

            knee_angle = angle_three_points(hip, knee, ankle)
            opposite_knee_angle = angle_three_points(
                opposite_points.get("hip"),
                opposite_points.get("knee"),
                opposite_points.get("ankle"),
            )

            features["valid"].append(valid)
            features["hip_x"].append(self._coord(hip, "x") if valid else None)
            features["hip_y"].append(self._coord(hip, "y") if valid else None)
            features["foot_y"].append(self._coord(foot, "y") if valid else None)
            features["foot_x"].append(self._coord(foot, "x") if valid else None)
            features["shoulder_x"].append(self._coord(shoulder, "x") if valid else None)
            features["wrist_x"].append(self._coord(wrist, "x") if valid else None)
            features["wrist_angle"].append(angle_from_horizontal(shoulder, wrist) if valid else None)
            features["knee_angle"].append(knee_angle if valid else None)
            features["hip_angle"].append(angle_three_points(shoulder, hip, knee) if valid else None)
            features["ankle_angle"].append(angle_three_points(knee, ankle, foot) if valid else None)
            features["elbow_angle"].append(angle_three_points(shoulder, elbow, wrist) if valid else None)
            trunk_angle = signed_angle_from_vertical(hip, shoulder) if valid else None
            features["trunk_angle"].append(abs(trunk_angle) if trunk_angle is not None else None)
            features["thigh_angle"].append(angle_from_horizontal(hip, knee) if valid else None)
            if valid and shoulder and hip:
                features["shoulder_hip_dx"].append(abs(float(shoulder["x"]) - float(hip["x"])))
            else:
                features["shoulder_hip_dx"].append(None)
            if knee_angle is not None and opposite_knee_angle is not None:
                features["symmetry_knee_delta"].append(abs(knee_angle - opposite_knee_angle))
            else:
                features["symmetry_knee_delta"].append(None)

        return features

    def _smooth_features(self, raw: dict[str, list[Any]], fps: float) -> dict[str, list[Any]]:
        smoothed: dict[str, list[Any]] = {"valid": list(raw["valid"])}
        for name, values in raw.items():
            if name == "valid":
                continue
            smoothed[name] = smooth_numeric_series(
                values,
                window_size=self.config.smoothing_window,
                max_gap=self.config.interpolation_gap,
            )
        smoothed["hip_vx"] = first_derivative(smoothed["hip_x"], fps)
        smoothed["hip_vy"] = first_derivative(smoothed["hip_y"], fps)
        smoothed["knee_angle_velocity"] = first_derivative(smoothed["knee_angle"], fps)
        smoothed["hip_angle_velocity"] = first_derivative(smoothed["hip_angle"], fps)
        return smoothed

    def _detect_key_positions(
        self,
        features: dict[str, list[Any]],
        valid_indices: list[int],
        fps: float,
    ) -> dict[str, int]:
        last_index = len(features["valid"]) - 1
        search_end = valid_indices[min(len(valid_indices) - 1, max(0, int(len(valid_indices) * 0.65)))]
        preparation_candidates = [index for index in valid_indices if index <= search_end]
        if not preparation_candidates:
            preparation_candidates = valid_indices

        preparation_lowest = self._argmin_metric(
            preparation_candidates,
            features["knee_angle"],
            fallback_metric=features["hip_y"],
            fallback_mode="max",
        )

        takeoff = self._find_takeoff(features, valid_indices, preparation_lowest)
        flight_peak = self._argmin_metric(
            [index for index in valid_indices if index >= takeoff],
            features["hip_y"],
            fallback_metric=features["foot_y"],
            fallback_mode="min",
        )
        landing = self._find_landing(features, valid_indices, takeoff, flight_peak)
        stabilized = self._find_stabilized(features, valid_indices, landing, fps)

        return {
            "preparation_lowest": preparation_lowest,
            "takeoff": max(preparation_lowest, takeoff),
            "flight_peak": max(takeoff, flight_peak),
            "landing": max(flight_peak, landing),
            "stabilized": min(max(landing, stabilized), last_index),
        }

    def _find_takeoff(self, features: dict[str, list[Any]], valid_indices: list[int], preparation_lowest: int) -> int:
        candidates = [index for index in valid_indices if index > preparation_lowest]
        if not candidates:
            return preparation_lowest

        prep_hip_y = value_at(features["hip_y"], preparation_lowest)
        prep_knee_angle = value_at(features["knee_angle"], preparation_lowest)
        for index in candidates:
            hip_y = value_at(features["hip_y"], index)
            knee_angle = value_at(features["knee_angle"], index)
            hip_vy = value_at(features["hip_vy"], index)
            if hip_y is None or knee_angle is None:
                continue
            hip_has_lifted = prep_hip_y is not None and hip_y < prep_hip_y - 0.025
            knee_has_extended = prep_knee_angle is not None and knee_angle > prep_knee_angle + 18
            upward_motion = hip_vy is not None and hip_vy < -0.25
            if hip_has_lifted and knee_has_extended and upward_motion:
                return index

        return self._argmin_metric(candidates, features["hip_vy"], fallback_metric=features["knee_angle_velocity"], fallback_mode="max")

    def _find_landing(
        self,
        features: dict[str, list[Any]],
        valid_indices: list[int],
        takeoff: int,
        flight_peak: int,
    ) -> int:
        candidates = [index for index in valid_indices if index > flight_peak]
        if not candidates:
            return flight_peak
        takeoff_foot_y = value_at(features["foot_y"], takeoff)
        for index in candidates:
            foot_y = value_at(features["foot_y"], index)
            hip_vy = value_at(features["hip_vy"], index)
            if foot_y is None:
                continue
            foot_returned = takeoff_foot_y is not None and foot_y >= takeoff_foot_y - 0.015
            descending = hip_vy is not None and hip_vy > 0.05
            if foot_returned and descending:
                return index
        return self._argmax_metric(candidates, features["foot_y"])

    def _find_stabilized(
        self,
        features: dict[str, list[Any]],
        valid_indices: list[int],
        landing: int,
        fps: float,
    ) -> int:
        window = max(5, int(round(fps * 0.4)))
        candidates = [index for index in valid_indices if index >= landing + 2]
        for index in candidates:
            start = max(landing, index - window + 1)
            hip_x_range = range_or_none(features["hip_x"][start:index + 1])
            hip_y_range = range_or_none(features["hip_y"][start:index + 1])
            if hip_x_range is not None and hip_y_range is not None and hip_x_range < 0.025 and hip_y_range < 0.025:
                return index
        fallback = landing + max(5, int(round(fps * 0.5)))
        return min(fallback, valid_indices[-1])

    def _build_phases(
        self,
        frames: list[dict[str, Any]],
        key_positions: dict[str, int],
        valid_indices: list[int],
    ) -> list[dict[str, Any]]:
        first = valid_indices[0]
        last = valid_indices[-1]
        phase_ranges = [
            ("preparation", first, key_positions["preparation_lowest"]),
            ("arm_swing_takeoff", key_positions["preparation_lowest"], key_positions["takeoff"]),
            ("flight", key_positions["takeoff"], key_positions["landing"]),
            ("landing_buffer", key_positions["landing"], key_positions["stabilized"]),
            ("stabilization", key_positions["stabilized"], last),
        ]
        phases: list[dict[str, Any]] = []
        for code, start, end in phase_ranges:
            start = max(first, min(start, last))
            end = max(start, min(end, last))
            phases.append(
                {
                    "code": code,
                    "name": PHASE_NAMES[code],
                    "start_frame": self._frame_number(frames, start),
                    "end_frame": self._frame_number(frames, end),
                    "start_time_ms": frames[start].get("timestamp_ms"),
                    "end_time_ms": frames[end].get("timestamp_ms"),
                }
            )
        return phases

    def _compute_metrics(
        self,
        frames: list[dict[str, Any]],
        features: dict[str, list[Any]],
        key_positions: dict[str, int],
        fps: float,
    ) -> list[dict[str, Any]]:
        prep = key_positions["preparation_lowest"]
        takeoff = key_positions["takeoff"]
        peak = key_positions["flight_peak"]
        landing = key_positions["landing"]
        stabilized = key_positions["stabilized"]

        before_takeoff = slice(0, takeoff + 1)
        flight = slice(takeoff, landing + 1)
        landing_window = slice(landing, stabilized + 1)

        min_knee_pre = self._min(features["knee_angle"][before_takeoff])
        min_hip_pre = self._min(features["hip_angle"][before_takeoff])
        knee_takeoff = value_at(features["knee_angle"], takeoff)
        hip_takeoff = value_at(features["hip_angle"], takeoff)
        arm_peak_to_takeoff_delta_ms = self._arm_swing_timing_delta_ms(features, prep, takeoff, landing, fps)

        extension_sync_score = self._extension_sync_score(features, prep, takeoff, fps)

        landing_knee = value_at(features["knee_angle"], landing)
        min_knee_after_landing = self._min(features["knee_angle"][landing_window])
        knee_flexion_after_landing = (
            max(0.0, landing_knee - min_knee_after_landing)
            if landing_knee is not None and min_knee_after_landing is not None
            else None
        )

        prep_series_start = max(0, prep - int(round(fps * 0.6)))
        takeoff_series_start = max(0, prep - int(round(fps * 0.2)))
        landing_series_end = min(len(features["valid"]) - 1, stabilized + int(round(fps * 0.3)))

        metric_defs = [
            (
                "min_knee_angle_before_takeoff",
                "起跳前最小膝角",
                min_knee_pre,
                "degree",
                "preparation",
                feature_series(frames, features["knee_angle"], prep_series_start, takeoff),
            ),
            (
                "min_hip_angle_before_takeoff",
                "起跳前最小髋角",
                min_hip_pre,
                "degree",
                "preparation",
                feature_series(frames, features["hip_angle"], prep_series_start, takeoff),
            ),
            (
                "trunk_forward_angle_preparation",
                "准备阶段躯干前倾角",
                safe_mean(features["trunk_angle"][0:takeoff + 1]),
                "degree",
                "preparation",
                feature_series(frames, features["trunk_angle"], 0, takeoff),
            ),
            (
                "max_arm_swing_angle",
                "摆臂幅度",
                range_or_none(features["wrist_angle"][0:takeoff + 1]),
                "degree",
                "arm_swing",
                feature_series(frames, features["wrist_angle"], takeoff_series_start, takeoff),
            ),
            (
                "arm_peak_to_takeoff_delta_ms",
                "摆臂发力与起跳时间差",
                arm_peak_to_takeoff_delta_ms,
                "ms",
                "arm_swing",
                event_series(frames, [(prep, 0), (takeoff, arm_peak_to_takeoff_delta_ms)]),
            ),
            (
                "elbow_extension_at_takeoff",
                "起跳时肘部伸展",
                value_at(features["elbow_angle"], takeoff),
                "degree",
                "arm_swing",
                feature_series(frames, features["elbow_angle"], takeoff_series_start, takeoff),
            ),
            (
                "knee_extension_delta",
                "膝角从准备到起跳的变化",
                knee_takeoff - min_knee_pre if knee_takeoff is not None and min_knee_pre is not None else None,
                "degree",
                "lower_limb_extension",
                feature_series(frames, features["knee_angle"], prep, takeoff),
            ),
            (
                "hip_extension_delta",
                "髋角从准备到起跳的变化",
                hip_takeoff - min_hip_pre if hip_takeoff is not None and min_hip_pre is not None else None,
                "degree",
                "lower_limb_extension",
                feature_series(frames, features["hip_angle"], prep, takeoff),
            ),
            (
                "extension_sync_score",
                "髋膝伸展同步性",
                extension_sync_score,
                "score",
                "lower_limb_extension",
                event_series(frames, [(prep, extension_sync_score), (takeoff, extension_sync_score)]),
            ),
            (
                "flight_duration_ms",
                "腾空持续时间",
                max(0, landing - takeoff) * 1000 / fps,
                "ms",
                "flight",
                event_series(frames, [(takeoff, 0), (landing, max(0, landing - takeoff) * 1000 / fps)]),
            ),
            (
                "trunk_angle_flight",
                "腾空躯干姿态",
                safe_mean(features["trunk_angle"][flight]),
                "degree",
                "flight",
                feature_series(frames, features["trunk_angle"], takeoff, landing),
            ),
            (
                "knee_tuck_degree",
                "腾空收腿程度",
                self._knee_tuck(features, takeoff, peak, landing),
                "degree",
                "flight",
                feature_series(frames, features["knee_angle"], takeoff, landing),
            ),
            (
                "landing_knee_angle",
                "落地瞬间膝角",
                landing_knee,
                "degree",
                "landing",
                feature_series(frames, features["knee_angle"], max(takeoff, landing - 3), landing_series_end),
            ),
            (
                "knee_flexion_after_landing",
                "落地后屈膝幅度",
                knee_flexion_after_landing,
                "degree",
                "landing",
                feature_series(frames, features["knee_angle"], landing, landing_series_end),
            ),
            (
                "trunk_backward_angle_landing",
                "落地后躯干后仰",
                safe_mean(features["trunk_angle"][landing_window]),
                "degree",
                "landing",
                feature_series(frames, features["trunk_angle"], landing, landing_series_end),
            ),
            (
                "hip_sway_after_landing",
                "落地后髋点晃动",
                range_or_none(features["hip_x"][landing_window]),
                "normalized",
                "stability",
                feature_series(frames, features["hip_x"], landing, landing_series_end),
            ),
            (
                "shoulder_hip_alignment",
                "肩髋对齐偏差",
                safe_mean(features["shoulder_hip_dx"][landing_window]),
                "normalized",
                "stability",
                feature_series(frames, features["shoulder_hip_dx"], landing, landing_series_end),
            ),
            (
                "left_right_symmetry",
                "左右侧膝角对称性",
                100 - clamp((safe_mean(features["symmetry_knee_delta"]) or 25) / 45 * 100, 0, 100),
                "score",
                "stability",
                feature_series(frames, features["symmetry_knee_delta"], 0, stabilized),
            ),
        ]

        return [metric(code, name, value, unit, group, series) for code, name, value, unit, group, series in metric_defs]

    def _score(self, metrics: list[dict[str, Any]]) -> dict[str, Any]:
        values = {metric["code"]: metric["value"] for metric in metrics}
        items = [
            {
                "code": "preparation",
                "name": "起跳准备",
                "weight": 20,
                "score": self._score_preparation(values),
            },
            {
                "code": "arm_swing",
                "name": "摆臂协调",
                "weight": 20,
                "score": self._score_arm_swing(values),
            },
            {
                "code": "lower_limb_extension",
                "name": "下肢蹬伸",
                "weight": 20,
                "score": self._score_extension(values),
            },
            {
                "code": "flight",
                "name": "腾空姿态",
                "weight": 15,
                "score": self._score_flight(values),
            },
            {
                "code": "landing",
                "name": "落地缓冲",
                "weight": 15,
                "score": self._score_landing(values),
            },
            {
                "code": "stability",
                "name": "身体稳定",
                "weight": 10,
                "score": self._score_stability(values),
            },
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

        if self._value(values, "min_knee_angle_before_takeoff") > 135 or self._value(values, "min_hip_angle_before_takeoff") > 145:
            feedback.append(
                self._feedback_item(
                    "preparation_depth",
                    "medium",
                    "起跳前屈膝屈髋不够充分，蓄力姿势偏浅。",
                    ["起跳前适度屈膝屈髋，先形成稳定蓄力姿势。", "练习原地半蹲摆臂，感受下肢发力准备。"],
                    ["min_knee_angle_before_takeoff", "min_hip_angle_before_takeoff"],
                )
            )
        if abs(self._value(values, "arm_peak_to_takeoff_delta_ms", 0)) > 300 or self._value(values, "max_arm_swing_angle") < 35:
            feedback.append(
                self._feedback_item(
                    "arm_swing_timing",
                    "medium",
                    "摆臂幅度或摆臂与起跳同步性不足。",
                    ["手臂后摆到位后快速前摆，同时完成下肢蹬伸。", "做连续摆臂起跳练习，每组 8 次。"],
                    ["max_arm_swing_angle", "arm_peak_to_takeoff_delta_ms"],
                )
            )
        if self._value(values, "knee_extension_delta") < 30 or self._value(values, "extension_sync_score") < 65:
            feedback.append(
                self._feedback_item(
                    "lower_limb_extension",
                    "medium",
                    "下肢蹬伸幅度或连续性不足。",
                    ["起跳时注意髋、膝、踝充分伸展。", "可加入纵跳和蹲跳练习，提高蹬伸连续性。"],
                    ["knee_extension_delta", "hip_extension_delta", "extension_sync_score"],
                )
            )
        if self._value(values, "landing_knee_angle") > 155 or self._value(values, "knee_flexion_after_landing") < 12:
            feedback.append(
                self._feedback_item(
                    "landing_buffer",
                    "high",
                    "落地缓冲不足，膝关节弯曲不够明显。",
                    ["落地时主动屈膝，避免膝关节接近伸直触地。", "双脚落地后保持重心向前，减少后坐。"],
                    ["landing_knee_angle", "knee_flexion_after_landing"],
                )
            )
        if self._value(values, "hip_sway_after_landing", 0) > 0.07 or self._value(values, "trunk_backward_angle_landing", 0) > 35:
            feedback.append(
                self._feedback_item(
                    "landing_stability",
                    "medium",
                    "落地后身体稳定性不足。",
                    ["落地后保持核心收紧，双臂辅助平衡。", "练习定点落地稳定保持 2 秒。"],
                    ["hip_sway_after_landing", "trunk_backward_angle_landing"],
                )
            )

        if not feedback:
            feedback.append(
                self._feedback_item(
                    "overall_good",
                    "low",
                    f"动作整体达到 {score['grade']} 等级，主要阶段完成较稳定。",
                    ["继续保持完整摆臂、充分蹬伸和主动落地缓冲。"],
                    [],
                )
            )
        return feedback

    def _score_preparation(self, values: dict[str, Any]) -> float:
        knee = self._value(values, "min_knee_angle_before_takeoff")
        hip = self._value(values, "min_hip_angle_before_takeoff")
        trunk = self._value(values, "trunk_forward_angle_preparation")
        if 75 <= knee <= 130:
            knee_score = 100.0
        elif knee > 130:
            knee_score = score_from_thresholds(knee, 130, 165, False)
        else:
            knee_score = score_from_thresholds(knee, 75, 45, True)
        hip_score = score_from_thresholds(hip, 120, 165, False)
        trunk_score = score_from_thresholds(trunk, 22, 48, False)
        return safe_mean([knee_score, hip_score, trunk_score]) or 0.0

    def _score_arm_swing(self, values: dict[str, Any]) -> float:
        amplitude = score_from_thresholds(self._value(values, "max_arm_swing_angle"), 55, 20, True)
        timing = score_from_thresholds(abs(self._value(values, "arm_peak_to_takeoff_delta_ms", 600)), 120, 600, False)
        elbow = score_from_thresholds(self._value(values, "elbow_extension_at_takeoff"), 145, 85, True)
        return safe_mean([amplitude, timing, elbow]) or 0.0

    def _score_extension(self, values: dict[str, Any]) -> float:
        knee = score_from_thresholds(self._value(values, "knee_extension_delta"), 45, 10, True)
        hip = score_from_thresholds(self._value(values, "hip_extension_delta"), 30, 8, True)
        sync = self._value(values, "extension_sync_score")
        return safe_mean([knee, hip, sync]) or 0.0

    def _score_flight(self, values: dict[str, Any]) -> float:
        duration = score_from_thresholds(self._value(values, "flight_duration_ms"), 280, 100, True)
        trunk = score_from_thresholds(self._value(values, "trunk_angle_flight"), 22, 55, False)
        tuck = score_from_thresholds(self._value(values, "knee_tuck_degree"), 25, 5, True)
        return safe_mean([duration, trunk, tuck]) or 0.0

    def _score_landing(self, values: dict[str, Any]) -> float:
        knee_angle = score_from_thresholds(self._value(values, "landing_knee_angle"), 135, 175, False)
        buffer = score_from_thresholds(self._value(values, "knee_flexion_after_landing"), 25, 5, True)
        trunk = score_from_thresholds(self._value(values, "trunk_backward_angle_landing"), 25, 55, False)
        return safe_mean([knee_angle, buffer, trunk]) or 0.0

    def _score_stability(self, values: dict[str, Any]) -> float:
        hip_sway = score_from_thresholds(self._value(values, "hip_sway_after_landing", 0.2), 0.025, 0.1, False)
        alignment = score_from_thresholds(self._value(values, "shoulder_hip_alignment", 0.2), 0.035, 0.12, False)
        symmetry = self._value(values, "left_right_symmetry", 55)
        return safe_mean([hip_sway, alignment, symmetry]) or 0.0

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
            return "动作规范，起跳、腾空与落地衔接较好。"
        if total >= 75:
            return "动作较好，有局部技术细节可以优化。"
        if total >= 60:
            return "动作基本完成，需要重点纠正薄弱阶段。"
        return "动作规范性不足，建议重新教学并复拍。"

    @staticmethod
    def _feedback_item(
        code: str,
        severity: str,
        message: str,
        suggestions: list[str],
        related_metrics: list[str],
    ) -> dict[str, Any]:
        return {
            "code": code,
            "severity": severity,
            "message": message,
            "suggestions": suggestions,
            "related_metrics": related_metrics,
        }

    def _landmark(self, landmarks: list[dict[str, Any]], index: int) -> dict[str, Any] | None:
        if index < len(landmarks):
            return landmarks[index]
        for landmark in landmarks:
            if landmark.get("index") == index:
                return landmark
        return None

    def _is_visible(self, landmark: dict[str, Any] | None) -> bool:
        return bool(
            landmark
            and float(landmark.get("visibility", 0.0) or 0.0) >= self.config.min_visibility
            and float(landmark.get("presence", 1.0) or 0.0) >= self.config.min_visibility
        )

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
    def _argmin_metric(
        indices: Any,
        metric: list[Any],
        fallback_metric: list[Any] | None = None,
        fallback_mode: str = "min",
    ) -> int:
        values = [(index, value_at(metric, index)) for index in indices]
        values = [(index, value) for index, value in values if value is not None]
        if values:
            return min(values, key=lambda item: item[1])[0]
        if fallback_metric is not None:
            return (
                StandingLongJumpAnalyzer._argmax_metric(indices, fallback_metric)
                if fallback_mode == "max"
                else StandingLongJumpAnalyzer._argmin_metric(indices, fallback_metric)
            )
        return next(iter(indices), 0)

    @staticmethod
    def _argmax_metric(indices: Any, metric: list[Any]) -> int:
        values = [(index, value_at(metric, index)) for index in indices]
        values = [(index, value) for index, value in values if value is not None]
        if values:
            return max(values, key=lambda item: item[1])[0]
        return next(iter(indices), 0)

    @staticmethod
    def _min(values: list[Any]) -> float | None:
        numeric_values = [float(value) for value in values if value is not None]
        return min(numeric_values) if numeric_values else None

    @staticmethod
    def _value(values: dict[str, Any], key: str, default: float = 45.0) -> float:
        value = values.get(key)
        return default if value is None else float(value)

    def _arm_swing_timing_delta_ms(
        self,
        features: dict[str, list[Any]],
        prep: int,
        takeoff: int,
        landing: int,
        fps: float,
    ) -> float | None:
        movement_sign = self._movement_sign(features, prep, takeoff, landing)
        forward_positions = [
            (float(wrist_x) - float(shoulder_x)) * movement_sign
            if wrist_x is not None and shoulder_x is not None
            else None
            for wrist_x, shoulder_x in zip(features["wrist_x"], features["shoulder_x"])
        ]
        forward_velocity = first_derivative(forward_positions, fps)
        start = max(prep, takeoff - int(round(fps * 0.65)))
        end = min(len(forward_velocity) - 1, takeoff + int(round(fps * 0.10)))
        if end < start:
            return None

        velocities = [
            (index, value_at(forward_velocity, index))
            for index in range(start, end + 1)
        ]
        positive_velocities = [
            (index, float(value))
            for index, value in velocities
            if value is not None and float(value) > 0
        ]
        if not positive_velocities:
            return None

        peak_velocity = max(value for _, value in positive_velocities)
        threshold = max(peak_velocity * 0.55, 0.02)
        strong_candidates = [
            (index, value)
            for index, value in positive_velocities
            if value >= threshold
        ]
        if not strong_candidates:
            return None

        chosen_index = min(
            strong_candidates,
            key=lambda item: (abs(item[0] - takeoff), -item[1]),
        )[0]
        return (chosen_index - takeoff) * 1000 / fps

    @staticmethod
    def _movement_sign(features: dict[str, list[Any]], prep: int, takeoff: int, landing: int) -> int:
        start_x = value_at(features["hip_x"], prep)
        end_x = value_at(features["hip_x"], landing) or value_at(features["hip_x"], takeoff)
        if start_x is None or end_x is None:
            return 1
        return 1 if end_x - start_x >= 0 else -1

    def _extension_sync_score(
        self,
        features: dict[str, list[Any]],
        prep: int,
        takeoff: int,
        fps: float,
    ) -> float:
        start = max(0, prep - int(round(fps * 0.10)))
        end = min(len(features["knee_angle_velocity"]) - 1, takeoff)
        if end < start:
            return 45.0

        window = list(range(start, end + 1))
        knee_velocities = [max(0.0, value_at(features["knee_angle_velocity"], index) or 0.0) for index in window]
        hip_velocities = [max(0.0, value_at(features["hip_angle_velocity"], index) or 0.0) for index in window]
        max_knee = max(knee_velocities) if knee_velocities else 0.0
        max_hip = max(hip_velocities) if hip_velocities else 0.0
        if max_knee <= 0 or max_hip <= 0:
            return 45.0

        coupled = [
            (
                index,
                min(knee_velocity / max_knee, hip_velocity / max_hip),
            )
            for index, knee_velocity, hip_velocity in zip(window, knee_velocities, hip_velocities)
        ]
        coupled_index, coupled_strength = max(coupled, key=lambda item: item[1])
        if coupled_strength < 0.18:
            return 45.0

        radius = max(2, int(round(fps * 0.20)))
        local_start = max(start, coupled_index - radius)
        local_end = min(end, coupled_index + radius)
        local_window = range(local_start, local_end + 1)
        knee_peak = self._argmax_metric(local_window, features["knee_angle_velocity"])
        hip_peak = self._argmax_metric(local_window, features["hip_angle_velocity"])
        sync_delta_ms = abs(knee_peak - hip_peak) * 1000 / fps
        return 100 - clamp(sync_delta_ms / 450 * 100, 0, 100)

    @staticmethod
    def _knee_tuck(features: dict[str, list[Any]], takeoff: int, peak: int, landing: int) -> float | None:
        takeoff_knee = value_at(features["knee_angle"], takeoff)
        min_flight_knee = StandingLongJumpAnalyzer._min(features["knee_angle"][peak:landing + 1])
        if takeoff_knee is None or min_flight_knee is None:
            return None
        return max(0.0, takeoff_knee - min_flight_knee)

    @staticmethod
    def _mean_visibility(frames: list[dict[str, Any]]) -> float:
        values = [
            float(landmark.get("visibility", 0.0) or 0.0)
            for frame in frames
            for landmark in frame.get("landmarks", [])
        ]
        return round(sum(values) / len(values), 4) if values else 0.0


def analyze_standing_long_jump(pose_data: dict[str, Any], **kwargs: Any) -> dict[str, Any]:
    config = AnalyzerConfig(**kwargs) if kwargs else None
    return StandingLongJumpAnalyzer(config).analyze(pose_data)
