from __future__ import annotations

import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any


LANDMARK_NAMES = [
    "nose",
    "left_eye_inner",
    "left_eye",
    "left_eye_outer",
    "right_eye_inner",
    "right_eye",
    "right_eye_outer",
    "left_ear",
    "right_ear",
    "mouth_left",
    "mouth_right",
    "left_shoulder",
    "right_shoulder",
    "left_elbow",
    "right_elbow",
    "left_wrist",
    "right_wrist",
    "left_pinky",
    "right_pinky",
    "left_index",
    "right_index",
    "left_thumb",
    "right_thumb",
    "left_hip",
    "right_hip",
    "left_knee",
    "right_knee",
    "left_ankle",
    "right_ankle",
    "left_heel",
    "right_heel",
    "left_foot_index",
    "right_foot_index",
]

POSE_CONNECTIONS = (
    (11, 12),
    (11, 13),
    (13, 15),
    (12, 14),
    (14, 16),
    (11, 23),
    (12, 24),
    (23, 24),
    (23, 25),
    (25, 27),
    (27, 29),
    (29, 31),
    (27, 31),
    (24, 26),
    (26, 28),
    (28, 30),
    (30, 32),
    (28, 32),
)


class MediaPipePoseError(RuntimeError):
    """Base exception for pose extraction failures."""


class MediaPipeDependencyError(MediaPipePoseError):
    """Raised when MediaPipe or OpenCV cannot be imported."""


class VideoReadError(MediaPipePoseError):
    """Raised when the input video cannot be opened or decoded."""


@dataclass(frozen=True)
class PoseExtractorConfig:
    model_path: Path | None = None
    mediapipe_root: Path | None = None
    min_confidence: float = 0.35
    max_frames: int | None = None
    target_fps: float | None = None


def _project2_root() -> Path | None:
    current = Path(__file__).resolve()
    for parent in current.parents:
        if (parent / "mediapipe-0.10.35").exists():
            return parent
    return None


def default_mediapipe_root() -> Path | None:
    root = _project2_root()
    return root / "mediapipe-0.10.35" if root else None


def default_project_model_path() -> Path | None:
    backend_root = Path(__file__).resolve().parents[2]
    model_path = backend_root / "models" / "pose_landmarker_lite.task"
    return model_path if model_path.exists() else None


def default_model_path() -> Path | None:
    project_model_path = default_project_model_path()
    if project_model_path:
        return project_model_path
    root = default_mediapipe_root()
    return root / "models" / "pose_landmarker_lite.task" if root else None


def _avoid_importing_repo_source(repo_root: Path | None) -> None:
    if repo_root is None:
        return
    try:
        resolved_repo_root = repo_root.resolve()
    except OSError:
        return

    cleaned_path: list[str] = []
    for entry in sys.path:
        try:
            resolved = Path(entry).resolve() if entry else Path.cwd().resolve()
        except OSError:
            cleaned_path.append(entry)
            continue
        if resolved == resolved_repo_root:
            continue
        cleaned_path.append(entry)
    sys.path = cleaned_path


def _load_runtime(mediapipe_root: Path | None):
    _avoid_importing_repo_source(mediapipe_root)
    try:
        import cv2  # type: ignore[import-not-found]
    except Exception as exc:  # pragma: no cover - depends on host env
        raise MediaPipeDependencyError(
            "OpenCV dependency is unavailable. Install opencv-python before running video analysis."
        ) from exc

    try:
        import mediapipe as mp  # type: ignore[import-not-found]
        from mediapipe.tasks import python  # type: ignore[import-not-found]
        from mediapipe.tasks.python import vision  # type: ignore[import-not-found]
    except Exception as exc:  # pragma: no cover - depends on host env
        raise MediaPipeDependencyError(
            "MediaPipe dependency is unavailable or the local source tree is shadowing the wheel. "
            "Install mediapipe==0.10.35 and run outside the MediaPipe repository root, or set "
            "mediapipe_root so the repository path can be removed from sys.path."
        ) from exc

    return cv2, mp, python, vision


def landmark_is_visible(landmark: Any, min_confidence: float) -> bool:
    visibility = float(getattr(landmark, "visibility", 1.0) or 0.0)
    presence = float(getattr(landmark, "presence", 1.0) or 0.0)
    return visibility >= min_confidence and presence >= min_confidence


def _landmark_to_dict(landmark: Any, index: int, width: int, height: int) -> dict[str, Any]:
    x = float(getattr(landmark, "x", 0.0))
    y = float(getattr(landmark, "y", 0.0))
    z = float(getattr(landmark, "z", 0.0))
    visibility = float(getattr(landmark, "visibility", 1.0) or 0.0)
    presence = float(getattr(landmark, "presence", 1.0) or 0.0)
    return {
        "index": index,
        "name": LANDMARK_NAMES[index] if index < len(LANDMARK_NAMES) else f"landmark_{index}",
        "x": x,
        "y": y,
        "z": z,
        "visibility": visibility,
        "presence": presence,
        "pixel": {
            "x": int(min(max(round(x * width), 0), max(width - 1, 0))),
            "y": int(min(max(round(y * height), 0), max(height - 1, 0))),
        },
    }


def _video_meta(cap: Any, cv2: Any) -> dict[str, Any]:
    width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH) or 0)
    height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT) or 0)
    fps = float(cap.get(cv2.CAP_PROP_FPS) or 0.0)
    if fps <= 0:
        fps = 30.0
    frame_count = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
    return {
        "fps": fps,
        "frame_count": frame_count,
        "width": width,
        "height": height,
        "duration_ms": int(frame_count * 1000 / fps) if frame_count else None,
    }


def _sample_interval(source_fps: float, target_fps: float | None) -> int:
    if not target_fps or target_fps <= 0 or source_fps <= target_fps:
        return 1
    return max(1, round(source_fps / target_fps))


class PoseLandmarkerVideoExtractor:
    """MediaPipe Tasks PoseLandmarker wrapper for single-person 2D video analysis."""

    def __init__(self, config: PoseExtractorConfig | None = None, **kwargs: Any) -> None:
        if config is not None and kwargs:
            raise ValueError("Pass either PoseExtractorConfig or keyword options, not both.")
        self.config = config or PoseExtractorConfig(**kwargs)

    def extract(self, video_path: str | Path) -> dict[str, Any]:
        model_path = Path(self.config.model_path or default_model_path() or "")
        if not model_path.exists():
            raise MediaPipePoseError(
                "Pose model file not found. Expected apps/api/models/pose_landmarker_lite.task "
                f"or a configured model_path. Resolved path: {model_path}."
            )

        mediapipe_root = Path(self.config.mediapipe_root) if self.config.mediapipe_root else default_mediapipe_root()
        cv2, mp, mp_python, vision = _load_runtime(mediapipe_root)

        resolved_video_path = Path(video_path).resolve()
        if not resolved_video_path.exists():
            raise VideoReadError(f"Video file not found: {resolved_video_path}")

        cap = cv2.VideoCapture(str(resolved_video_path))
        if not cap.isOpened():
            raise VideoReadError(f"Could not open video file: {resolved_video_path}")

        meta = _video_meta(cap, cv2)
        interval = _sample_interval(float(meta["fps"]), self.config.target_fps)
        effective_fps = float(meta["fps"]) / interval if interval > 1 else float(meta["fps"])
        frames: list[dict[str, Any]] = []
        frames_with_pose = 0
        visibility_values: list[float] = []
        warnings: list[str] = []
        source_frame_index = 0
        processed_frames = 0
        last_timestamp_ms = -1

        options = vision.PoseLandmarkerOptions(
            base_options=mp_python.BaseOptions(model_asset_buffer=model_path.read_bytes()),
            running_mode=vision.RunningMode.VIDEO,
            num_poses=1,
            min_pose_detection_confidence=self.config.min_confidence,
            min_pose_presence_confidence=self.config.min_confidence,
            min_tracking_confidence=self.config.min_confidence,
        )

        try:
            with vision.PoseLandmarker.create_from_options(options) as landmarker:
                while True:
                    ok, frame = cap.read()
                    if not ok:
                        break

                    should_process = source_frame_index % interval == 0
                    if should_process:
                        rgb_frame = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
                        mp_image = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb_frame)
                        timestamp_ms = int(source_frame_index * 1000 / float(meta["fps"]))
                        timestamp_ms = max(timestamp_ms, last_timestamp_ms + 1)
                        last_timestamp_ms = timestamp_ms
                        result = landmarker.detect_for_video(mp_image, timestamp_ms)
                        pose_landmarks = (result.pose_landmarks or [None])[0]

                        landmarks: list[dict[str, Any]] = []
                        if pose_landmarks:
                            landmarks = [
                                _landmark_to_dict(landmark, index, int(meta["width"]), int(meta["height"]))
                                for index, landmark in enumerate(pose_landmarks)
                            ]
                            frame_visibility = [
                                float(landmark["visibility"])
                                for landmark in landmarks
                                if float(landmark.get("visibility", 0.0)) >= self.config.min_confidence
                            ]
                            if frame_visibility:
                                visibility_values.extend(frame_visibility)
                            frames_with_pose += 1

                        frames.append(
                            {
                                "frame_index": source_frame_index,
                                "analysis_index": processed_frames,
                                "timestamp_ms": timestamp_ms,
                                "pose_detected": bool(pose_landmarks),
                                "landmarks": landmarks,
                            }
                        )
                        processed_frames += 1
                        if self.config.max_frames and processed_frames >= self.config.max_frames:
                            break

                    source_frame_index += 1
        finally:
            cap.release()

        if not frames:
            raise VideoReadError(f"Could not decode any frames from video: {resolved_video_path}")

        valid_frame_ratio = frames_with_pose / len(frames) if frames else 0.0
        if valid_frame_ratio < 0.5:
            warnings.append("Pose was detected in fewer than half of processed frames.")

        meta["processed_frame_count"] = len(frames)
        meta["analysis_fps"] = effective_fps
        meta["sample_interval"] = interval

        return {
            "video_meta": meta,
            "pose_model": {
                "runtime": "mediapipe.tasks.vision.PoseLandmarker",
                "model_path": str(model_path),
                "landmark_format": "mediapipe_pose_33_normalized_pixel_v1",
                "connections": [list(connection) for connection in POSE_CONNECTIONS],
            },
            "quality": {
                "frames_with_pose": frames_with_pose,
                "processed_frames": len(frames),
                "valid_frame_ratio": round(valid_frame_ratio, 4),
                "mean_visibility": round(sum(visibility_values) / len(visibility_values), 4)
                if visibility_values
                else 0.0,
                "warnings": warnings,
            },
            "frames": frames,
        }


def extract_pose_landmarks(
    video_path: str | Path,
    model_path: str | Path | None = None,
    mediapipe_root: str | Path | None = None,
    min_confidence: float = 0.35,
    max_frames: int | None = None,
    target_fps: float | None = None,
) -> dict[str, Any]:
    config = PoseExtractorConfig(
        model_path=Path(model_path) if model_path else None,
        mediapipe_root=Path(mediapipe_root) if mediapipe_root else None,
        min_confidence=min_confidence,
        max_frames=max_frames,
        target_fps=target_fps,
    )
    return PoseLandmarkerVideoExtractor(config).extract(video_path)


def extract_video_pose(video_path: str | Path, **kwargs: Any) -> dict[str, Any]:
    return extract_pose_landmarks(video_path, **kwargs)
