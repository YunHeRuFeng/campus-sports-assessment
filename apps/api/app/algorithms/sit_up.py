from __future__ import annotations

from dataclasses import dataclass
from statistics import mean, pstdev
from typing import Any

from .geometry import (
    angle_from_horizontal,
    angle_three_points,
    clamp,
    range_or_none,
    safe_mean,
    score_from_thresholds,
    smooth_numeric_series,
    value_at,
)
from .metric_series import cumulative_count_series, event_series, feature_series, metric


SPORT_CODE = "sit_up"
SPORT_NAME = "1 分钟仰卧起坐"
ANALYZER_VERSION = "0.1.0"

SIDE_LANDMARKS = {
    "left": {
        "shoulder": 11,
        "hip": 23,
        "knee": 25,
        "ankle": 27,
    },
    "right": {
        "shoulder": 12,
        "hip": 24,
        "knee": 26,
        "ankle": 28,
    },
}

CORE_JOINTS = ("shoulder", "hip", "knee")
PHASE_NAMES = {
    "start_down": "起始仰卧",
    "curl_up": "卷腹起身",
    "return_down": "还原触垫",
    "continuous_reps": "连续完成",
}


@dataclass(frozen=True)
class AnalyzerConfig:
    min_visibility: float = 0.35
    smoothing_window: int = 5
    interpolation_gap: int = 5


class SitUpAnalyzer:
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
            warnings.append("Too few high-confidence frames for reliable sit-up analysis.")
            return self._low_confidence_result(video_meta, base_quality, side, warnings)

        cycle = self._detect_reps(features, valid_indices, fps)
        key_positions = self._key_positions(valid_indices, cycle)
        phases = self._build_phases(frames, key_positions, valid_indices)
        metrics = self._compute_metrics(frames, features, cycle, valid_indices, fps, video_meta)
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
            "trunk_angle": [],
            "hip_angle": [],
            "knee_angle": [],
            "shoulder_y": [],
            "hip_y": [],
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
            valid = len(visible_core) == len(CORE_JOINTS) and good_landmark_count >= 12

            shoulder = points["shoulder"]
            hip = points["hip"]
            knee = points["knee"]
            ankle = points["ankle"]
            trunk_angle = self._angle_to_horizontal(hip, shoulder) if valid else None

            features["valid"].append(valid)
            features["trunk_angle"].append(trunk_angle)
            features["hip_angle"].append(angle_three_points(shoulder, hip, knee) if valid else None)
            features["knee_angle"].append(angle_three_points(hip, knee, ankle) if valid else None)
            features["shoulder_y"].append(self._coord(shoulder, "y") if valid else None)
            features["hip_y"].append(self._coord(hip, "y") if valid else None)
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
        angles = [value_at(features["trunk_angle"], index) for index in valid_indices]
        numeric_angles = [angle for angle in angles if angle is not None]
        if not numeric_angles:
            return {"count": 0, "up_indices": [], "down_indices": [], "intervals_ms": []}

        low = min(numeric_angles)
        high = max(numeric_angles)
        angle_range = high - low
        down_threshold = low + max(10.0, angle_range * 0.35)
        up_threshold = low + max(24.0, angle_range * 0.65)

        state = "down"
        up_indices: list[int] = []
        down_indices: list[int] = []
        last_transition = valid_indices[0]
        min_gap = max(3, int(round(fps * 0.25)))

        for index in valid_indices:
            angle = value_at(features["trunk_angle"], index)
            if angle is None:
                continue
            if state == "down" and angle >= up_threshold and index - last_transition >= min_gap:
                up_indices.append(index)
                last_transition = index
                state = "up"
            elif state == "up" and angle <= down_threshold and index - last_transition >= min_gap:
                down_indices.append(index)
                last_transition = index
                state = "down"

        completed = min(len(up_indices), len(down_indices))
        intervals_ms = [
            (down_indices[index] - down_indices[index - 1]) * 1000 / fps
            for index in range(1, completed)
        ]
        return {
            "count": completed,
            "up_indices": up_indices[:completed],
            "down_indices": down_indices[:completed],
            "intervals_ms": intervals_ms,
        }

    def _compute_metrics(
        self,
        frames: list[dict[str, Any]],
        features: dict[str, list[Any]],
        cycle: dict[str, Any],
        valid_indices: list[int],
        fps: float,
        video_meta: dict[str, Any],
    ) -> list[dict[str, Any]]:
        first = valid_indices[0]
        last = valid_indices[-1]
        duration_ms = float(video_meta.get("duration_ms") or ((last - first + 1) * 1000 / fps))
        duration_minutes = max(duration_ms / 60000, 1 / 60)
        rep_count = int(cycle["count"])
        trunk_values = [value_at(features["trunk_angle"], index) for index in valid_indices]
        knee_range = range_or_none([value_at(features["knee_angle"], index) for index in valid_indices])
        first_up = cycle["up_indices"][0] if cycle["up_indices"] else first
        last_down = cycle["down_indices"][-1] if cycle["down_indices"] else last
        rhythm_events = [
            (cycle["down_indices"][index], interval)
            for index, interval in enumerate(cycle["intervals_ms"], start=1)
            if index < len(cycle["down_indices"])
        ]

        metric_defs = [
            ("rep_count", "完成次数", rep_count, "count", "completion", cumulative_count_series(frames, cycle["down_indices"])),
            (
                "rep_rate_per_min",
                "折算每分钟次数",
                rep_count / duration_minutes,
                "count/min",
                "completion",
                event_series(frames, [(first, 0), (last, rep_count / duration_minutes)]),
            ),
            (
                "trunk_curl_range",
                "躯干卷腹幅度",
                range_or_none(trunk_values),
                "degree",
                "movement_quality",
                feature_series(frames, features["trunk_angle"], first, last),
            ),
            (
                "top_trunk_angle",
                "起身最高躯干角",
                self._max(trunk_values),
                "degree",
                "movement_quality",
                feature_series(frames, features["trunk_angle"], first, last_down),
            ),
            (
                "bottom_trunk_angle",
                "还原最低躯干角",
                self._min(trunk_values),
                "degree",
                "movement_quality",
                feature_series(frames, features["trunk_angle"], first_up, last),
            ),
            (
                "knee_angle_range",
                "膝关节稳定变化",
                knee_range,
                "degree",
                "stability",
                feature_series(frames, features["knee_angle"], first, last),
            ),
            (
                "rhythm_consistency",
                "动作节奏稳定性",
                self._rhythm_score(cycle["intervals_ms"]),
                "score",
                "rhythm",
                rhythm_events or event_series(frames, [(first, self._rhythm_score(cycle["intervals_ms"])), (last, self._rhythm_score(cycle["intervals_ms"]))]),
            ),
            (
                "shoulder_hip_alignment",
                "肩髋水平偏移",
                safe_mean([value_at(features["shoulder_hip_dx"], index) for index in valid_indices]),
                "normalized",
                "stability",
                feature_series(frames, features["shoulder_hip_dx"], first, last),
            ),
        ]
        return [metric(code, name, value, unit, group, series) for code, name, value, unit, group, series in metric_defs]

    def _score(self, metrics: list[dict[str, Any]]) -> dict[str, Any]:
        values = {metric["code"]: metric["value"] for metric in metrics}
        items = [
            {"code": "completion", "name": "完成数量", "weight": 25, "score": self._score_completion(values)},
            {"code": "curl_range", "name": "卷腹幅度", "weight": 25, "score": self._score_range(values)},
            {"code": "return_quality", "name": "还原质量", "weight": 20, "score": self._score_return(values)},
            {"code": "body_stability", "name": "身体稳定", "weight": 15, "score": self._score_stability(values)},
            {"code": "rhythm", "name": "动作节奏", "weight": 15, "score": self._value(values, "rhythm_consistency", 60)},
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
        if self._value(values, "trunk_curl_range") < 35 or self._value(values, "top_trunk_angle") < 45:
            feedback.append(self._feedback_item(
                "curl_range",
                "medium",
                "起身幅度不足，卷腹阶段没有形成明确上体抬起。",
                ["提示学生收腹带动肩部上移，避免只抬头。", "可做慢速卷腹练习，先保证每次动作完整。"],
                ["trunk_curl_range", "top_trunk_angle"],
            ))
        if self._value(values, "bottom_trunk_angle", 90) > 35:
            feedback.append(self._feedback_item(
                "return_down",
                "medium",
                "还原不充分，肩背未明显回到垫面附近。",
                ["强调每次起身后主动控制下放。", "用口令控制“起身-还原”节奏，减少半程动作。"],
                ["bottom_trunk_angle"],
            ))
        if self._value(values, "knee_angle_range", 0) > 35:
            feedback.append(self._feedback_item(
                "knee_stability",
                "low",
                "膝关节位置变化较大，可能存在脚部借力或下肢不稳定。",
                ["固定双脚位置，保持膝关节角度相对稳定。"],
                ["knee_angle_range"],
            ))
        if self._value(values, "rhythm_consistency", 100) < 60:
            feedback.append(self._feedback_item(
                "rhythm",
                "low",
                "动作节奏波动较大，后程可能出现抢速或停顿。",
                ["建议按固定口令练习，先稳定节奏再提升速度。"],
                ["rhythm_consistency"],
            ))
        if not feedback:
            feedback.append(self._feedback_item(
                "overall_good",
                "low",
                f"仰卧起坐动作整体达到 {score['grade']} 等级，起身和还原过程较稳定。",
                ["继续保持完整卷腹和受控还原，避免后程动作幅度变小。"],
                [],
            ))
        return feedback

    def _score_completion(self, values: dict[str, Any]) -> float:
        return score_from_thresholds(self._value(values, "rep_rate_per_min"), 38, 12, True)

    def _score_range(self, values: dict[str, Any]) -> float:
        trunk_range = score_from_thresholds(self._value(values, "trunk_curl_range"), 45, 18, True)
        top = score_from_thresholds(self._value(values, "top_trunk_angle"), 58, 32, True)
        return safe_mean([trunk_range, top]) or 0.0

    def _score_return(self, values: dict[str, Any]) -> float:
        return score_from_thresholds(self._value(values, "bottom_trunk_angle", 90), 24, 55, False)

    def _score_stability(self, values: dict[str, Any]) -> float:
        knee = score_from_thresholds(self._value(values, "knee_angle_range", 60), 18, 45, False)
        alignment = score_from_thresholds(self._value(values, "shoulder_hip_alignment", 0.2), 0.08, 0.22, False)
        return safe_mean([knee, alignment]) or 0.0

    def _key_positions(self, valid_indices: list[int], cycle: dict[str, Any]) -> dict[str, int]:
        first = valid_indices[0]
        up = cycle["up_indices"][0] if cycle["up_indices"] else first
        down = cycle["down_indices"][0] if cycle["down_indices"] else up
        return {"start_down": first, "curl_up": max(first, up), "return_down": max(up, down), "finish": valid_indices[-1]}

    def _build_phases(
        self,
        frames: list[dict[str, Any]],
        key_positions: dict[str, int],
        valid_indices: list[int],
    ) -> list[dict[str, Any]]:
        first = valid_indices[0]
        last = valid_indices[-1]
        ranges = [
            ("start_down", first, key_positions["start_down"]),
            ("curl_up", key_positions["start_down"], key_positions["curl_up"]),
            ("return_down", key_positions["curl_up"], key_positions["return_down"]),
            ("continuous_reps", key_positions["return_down"], last),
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
            "score": {"total": 0, "grade": "D", "items": [], "summary": "未检测到可用于分析的仰卧起坐姿态。"},
            "feedback": [self._feedback_item("pose_not_detected", "high", "未检测到稳定人体姿态。", ["请使用单人完整侧面入镜视频重新分析。"], [])],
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
            "score": {"total": 0, "grade": "D", "items": [], "summary": "关键点置信度不足，建议重新拍摄。"},
            "feedback": [self._feedback_item("low_pose_quality", "high", "有效姿态帧过少，当前评分不可靠。", ["保持侧面固定机位，确保肩、髋、膝完整入镜。"], [])],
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
    def _angle_to_horizontal(a: dict[str, Any] | None, b: dict[str, Any] | None) -> float | None:
        angle = angle_from_horizontal(a, b)
        if angle is None:
            return None
        absolute = abs(angle)
        return min(absolute, abs(180 - absolute))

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
    def _max(values: list[Any]) -> float | None:
        numeric_values = [float(value) for value in values if value is not None]
        return max(numeric_values) if numeric_values else None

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
            return "仰卧起坐动作规范，节奏和幅度控制较好。"
        if total >= 75:
            return "仰卧起坐动作较好，局部幅度或节奏仍可优化。"
        if total >= 60:
            return "仰卧起坐基本完成，需要重点纠正动作完整性。"
        return "仰卧起坐动作规范性不足，建议降低速度并重新练习。"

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


def analyze_sit_up(pose_data: dict[str, Any], **kwargs: Any) -> dict[str, Any]:
    config = AnalyzerConfig(**kwargs) if kwargs else None
    return SitUpAnalyzer(config).analyze(pose_data)
