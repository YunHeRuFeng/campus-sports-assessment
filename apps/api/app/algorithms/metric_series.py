from __future__ import annotations

import math
from collections.abc import Sequence
from typing import Any


Number = int | float


def feature_series(
    frames: Sequence[dict[str, Any]],
    values: Sequence[Number | None],
    start: int | None = None,
    end: int | None = None,
) -> list[dict[str, Any]]:
    """Convert a per-frame feature vector into the API chart point shape."""
    if not frames or not values:
        return []

    first = max(0, start if start is not None else 0)
    last = min(len(frames) - 1, len(values) - 1, end if end is not None else len(values) - 1)
    if last < first:
        return []

    points: list[dict[str, Any]] = []
    for index in range(first, last + 1):
        value = _finite_float(values[index])
        if value is None:
            continue
        points.append(_point(frames[index], value, index))
    return points


def event_series(
    frames: Sequence[dict[str, Any]],
    events: Sequence[tuple[int, Number | None]],
) -> list[dict[str, Any]]:
    """Build sparse points for event-like metrics such as counts or durations."""
    points: list[dict[str, Any]] = []
    for index, value in events:
        if index < 0 or index >= len(frames):
            continue
        numeric_value = _finite_float(value)
        if numeric_value is None:
            continue
        points.append(_point(frames[index], numeric_value, index))
    return points


def cumulative_count_series(
    frames: Sequence[dict[str, Any]],
    indices: Sequence[int],
) -> list[dict[str, Any]]:
    return event_series(frames, [(index, count) for count, index in enumerate(indices, start=1)])


def metric(
    code: str,
    name: str,
    value: Any,
    unit: str,
    group: str,
    series: Sequence[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    return {
        "code": code,
        "name": name,
        "value": _rounded(value),
        "unit": unit,
        "group": group,
        "series": list(series or []),
    }


def _point(frame: dict[str, Any], value: float, fallback_index: int) -> dict[str, Any]:
    return {
        "frame": int(frame.get("frame_index", frame.get("analysis_index", fallback_index)) or 0),
        "time_ms": int(frame.get("timestamp_ms", frame.get("time_ms", 0)) or 0),
        "value": round(value, 3),
    }


def _rounded(value: Any) -> float | None:
    numeric_value = _finite_float(value)
    return round(numeric_value, 3) if numeric_value is not None else None


def _finite_float(value: Any) -> float | None:
    if value is None:
        return None
    try:
        numeric_value = float(value)
    except (TypeError, ValueError):
        return None
    return numeric_value if math.isfinite(numeric_value) else None
