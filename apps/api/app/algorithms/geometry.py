from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from statistics import mean
from typing import Any


Number = int | float
PointLike = Mapping[str, Any] | Sequence[Number]


def clamp(value: Number, lower: Number, upper: Number) -> float:
    return float(max(lower, min(upper, value)))


def point_xy(point: PointLike | None) -> tuple[float, float] | None:
    """Read an (x, y) tuple from a dict-like landmark or a two-value sequence."""
    if point is None:
        return None
    try:
        if isinstance(point, Mapping):
            return float(point["x"]), float(point["y"])
        return float(point[0]), float(point[1])
    except (KeyError, IndexError, TypeError, ValueError):
        return None


def euclidean_distance(a: PointLike | None, b: PointLike | None) -> float | None:
    pa = point_xy(a)
    pb = point_xy(b)
    if pa is None or pb is None:
        return None
    return math.hypot(pa[0] - pb[0], pa[1] - pb[1])


def angle_between_vectors(
    vector_a: Sequence[Number] | None,
    vector_b: Sequence[Number] | None,
) -> float | None:
    if vector_a is None or vector_b is None:
        return None
    try:
        ax, ay = float(vector_a[0]), float(vector_a[1])
        bx, by = float(vector_b[0]), float(vector_b[1])
    except (IndexError, TypeError, ValueError):
        return None

    mag_a = math.hypot(ax, ay)
    mag_b = math.hypot(bx, by)
    if mag_a == 0 or mag_b == 0:
        return None

    cosine = clamp((ax * bx + ay * by) / (mag_a * mag_b), -1.0, 1.0)
    return math.degrees(math.acos(cosine))


def angle_three_points(
    a: PointLike | None,
    b: PointLike | None,
    c: PointLike | None,
) -> float | None:
    """Return angle ABC in degrees."""
    pa = point_xy(a)
    pb = point_xy(b)
    pc = point_xy(c)
    if pa is None or pb is None or pc is None:
        return None
    return angle_between_vectors(
        (pa[0] - pb[0], pa[1] - pb[1]),
        (pc[0] - pb[0], pc[1] - pb[1]),
    )


def signed_angle_from_vertical(a: PointLike | None, b: PointLike | None) -> float | None:
    """Angle of vector a->b against image-up vertical; positive means leaning right."""
    pa = point_xy(a)
    pb = point_xy(b)
    if pa is None or pb is None:
        return None
    dx = pb[0] - pa[0]
    dy = pb[1] - pa[1]
    if dx == 0 and dy == 0:
        return None
    return math.degrees(math.atan2(dx, -dy))


def angle_from_horizontal(a: PointLike | None, b: PointLike | None) -> float | None:
    pa = point_xy(a)
    pb = point_xy(b)
    if pa is None or pb is None:
        return None
    dx = pb[0] - pa[0]
    dy = pb[1] - pa[1]
    if dx == 0 and dy == 0:
        return None
    return math.degrees(math.atan2(dy, dx))


def safe_mean(values: Sequence[Number | None]) -> float | None:
    valid_values = [float(value) for value in values if value is not None and math.isfinite(float(value))]
    if not valid_values:
        return None
    return float(mean(valid_values))


def moving_average(values: Sequence[Number | None], window_size: int = 5) -> list[float | None]:
    if window_size <= 1:
        return [None if value is None else float(value) for value in values]

    radius = window_size // 2
    smoothed: list[float | None] = []
    for index in range(len(values)):
        start = max(0, index - radius)
        end = min(len(values), index + radius + 1)
        smoothed.append(safe_mean(values[start:end]))
    return smoothed


def interpolate_missing(values: Sequence[Number | None], max_gap: int = 5) -> list[float | None]:
    result = [None if value is None else float(value) for value in values]
    index = 0
    while index < len(result):
        if result[index] is not None:
            index += 1
            continue

        gap_start = index
        while index < len(result) and result[index] is None:
            index += 1
        gap_end = index
        gap_size = gap_end - gap_start

        left_index = gap_start - 1
        right_index = gap_end
        if (
            gap_size <= max_gap
            and left_index >= 0
            and right_index < len(result)
            and result[left_index] is not None
            and result[right_index] is not None
        ):
            left_value = float(result[left_index])
            right_value = float(result[right_index])
            for offset in range(1, gap_size + 1):
                ratio = offset / (gap_size + 1)
                result[gap_start + offset - 1] = left_value + (right_value - left_value) * ratio

    return result


def smooth_numeric_series(
    values: Sequence[Number | None],
    window_size: int = 5,
    max_gap: int = 5,
) -> list[float | None]:
    return moving_average(interpolate_missing(values, max_gap=max_gap), window_size=window_size)


def first_derivative(values: Sequence[Number | None], fps: Number) -> list[float | None]:
    if not values:
        return []
    rate = float(fps) if fps else 30.0
    derivatives: list[float | None] = [None]
    for previous, current in zip(values, values[1:]):
        if previous is None or current is None:
            derivatives.append(None)
        else:
            derivatives.append((float(current) - float(previous)) * rate)
    return derivatives


def range_or_none(values: Sequence[Number | None]) -> float | None:
    valid_values = [float(value) for value in values if value is not None and math.isfinite(float(value))]
    if not valid_values:
        return None
    return max(valid_values) - min(valid_values)


def value_at(values: Sequence[Number | None], index: int | None) -> float | None:
    if index is None or index < 0 or index >= len(values):
        return None
    value = values[index]
    return None if value is None else float(value)


def score_from_thresholds(
    value: Number | None,
    good: Number,
    poor: Number,
    higher_is_better: bool = True,
) -> float:
    """Map a metric to 0-100 with a linear ramp between poor and good."""
    if value is None:
        return 45.0
    numeric_value = float(value)
    if good == poor:
        return 100.0 if numeric_value == good else 0.0
    if higher_is_better:
        return clamp((numeric_value - poor) / (good - poor) * 100.0, 0.0, 100.0)
    return clamp((poor - numeric_value) / (poor - good) * 100.0, 0.0, 100.0)
