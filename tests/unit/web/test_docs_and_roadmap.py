from __future__ import annotations

import io
import json
from pathlib import Path
from unittest.mock import MagicMock

from dao_vang.web.api_server import APIHandler
from dao_vang.web.version_history import GITHUB_REPO_URL, MILESTONES


def test_version_history_milestones_include_v427_and_all_states() -> None:
    assert GITHUB_REPO_URL.endswith("/PeakPulse-AI")
    ids = {m["id"] for m in MILESTONES}
    assert "v4-0-21-fibo-prod" in ids
    assert "v4-0-27-adaptive-exec" in ids
    assert "v4-0-27-oos-validation" in ids
    assert "v4-live-gate" in ids

    statuses = {m["status"] for m in MILESTONES}
    assert {"COMPLETED", "IN_PROGRESS", "PLANNED"}.issubset(statuses)


def test_research_reports_include_pit_v427_and_g2_reports() -> None:
    handler = MagicMock(spec=APIHandler)
    handler.wfile = io.BytesIO()
    APIHandler.get_research_reports(handler)

    payload = json.loads(handler.wfile.getvalue().decode("utf-8"))
    report_ids = [r["id"] for r in payload["reports"]]
    assert "pit_2020_2025_year2023_g2_guard" in report_ids
    assert "pit_2020_2025_p1_p2_execution_study" in report_ids
    # Latest v4.0.27 studies appear first
    assert report_ids[0] == "pit_2020_2025_year2023_g2_guard"
    assert Path("docs/INDEX.md").is_file()
