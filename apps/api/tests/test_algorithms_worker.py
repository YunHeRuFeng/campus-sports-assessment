from __future__ import annotations

from pathlib import Path
import sys
from unittest.mock import patch


API_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(API_ROOT))

from app.workers.analysis_worker import run_analysis_task


def test_run_analysis_task_updates_mapping_task() -> None:
    task = {
        "video_path": "demo.mp4",
        "sport_code": "standing_long_jump",
        "status": "pending",
        "result_json": None,
        "score": None,
        "grade": None,
    }
    fake_result = {"score": {"total": 88, "grade": "B"}, "feedback": []}

    with patch("app.workers.analysis_worker.analyze_video_for_sport", return_value=fake_result):
        result = run_analysis_task(task)

    assert result == fake_result
    assert task["status"] == "completed"
    assert task["result_json"] == fake_result
    assert task["score"] == 88
    assert task["grade"] == "B"
