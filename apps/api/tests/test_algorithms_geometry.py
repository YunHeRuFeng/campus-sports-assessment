from __future__ import annotations

from pathlib import Path
import sys


API_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(API_ROOT))

from app.algorithms.geometry import angle_three_points, interpolate_missing, moving_average


def test_angle_three_points_returns_degrees() -> None:
    assert round(angle_three_points((0, 0), (1, 0), (1, 1))) == 90


def test_interpolate_missing_short_gap() -> None:
    assert interpolate_missing([1, None, None, 4], max_gap=2) == [1, 2, 3, 4]


def test_moving_average_uses_available_neighbors() -> None:
    assert moving_average([1, 3, 5], window_size=3) == [2, 3, 4]
