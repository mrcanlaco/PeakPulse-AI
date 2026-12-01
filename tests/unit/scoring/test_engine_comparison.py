from __future__ import annotations

import pytest

from dao_vang.config.settings import ScoringConfig
from dao_vang.scoring.engine_comparison import (
    _calculate_summary,
    _unavailable_engine_comparison,
    evaluate_scoring_engines_comparison,
)


class _BrokenConnection:
    def execute(self, *_args, **_kwargs):
        raise RuntimeError("no comparison tables")


def test_query_failure_returns_unavailable_without_synthetic_metrics() -> None:
    result = evaluate_scoring_engines_comparison(
        _BrokenConnection(),
        ScoringConfig(),
    )

    assert result["status"] == "unavailable"
    assert result["sample_count"] == 0
    assert result["comparison"] == {}
    assert result["verdict"] is None


def test_summary_uses_observed_lead_times() -> None:
    signals = [
        {
            "hit_tp1": True,
            "hit_tp2": False,
            "breach_sl": False,
            "mae": 0.01,
            "mfe": 0.05,
            "lead_time_min": 10.0,
        },
        {
            "hit_tp1": True,
            "hit_tp2": True,
            "breach_sl": False,
            "mae": 0.02,
            "mfe": 0.09,
            "lead_time_min": 30.0,
        },
    ]

    summary = _calculate_summary(signals, "engine", "version")

    assert summary.mean_lead_time_min == pytest.approx(20.0)


def test_empty_summary_does_not_invent_baseline_metrics() -> None:
    summary = _calculate_summary([], "engine", "version").to_dict()
    unavailable = _unavailable_engine_comparison("no_rows")

    assert summary["total_signals"] == 0
    assert summary["mean_lead_time_min"] is None
    assert summary["precision_score"] == 0.0
    assert unavailable["comparison"] == {}


def test_path_dependent_tp_before_sl_does_not_count_as_sl_breach() -> None:
    from datetime import datetime, timedelta, timezone
    from unittest.mock import patch

    import pandas as pd

    t0 = datetime(2026, 11, 1, 0, 0, tzinfo=timezone.utc)

    class _FakeResult:
        def __init__(self, df=None, rows=None):
            self._df = df
            self._rows = rows or []

        def df(self):
            return self._df

        def fetchall(self):
            return self._rows

    class _FakeConn:
        def execute(self, query, _params):
            if "FROM feature_results" in query:
                return _FakeResult(
                    df=pd.DataFrame(
                        [
                            {
                                "symbol": "TESTUSDT",
                                "feature_time": t0,
                                "current_price": 100.0,
                                "price_ret_24h": 0.25,
                            }
                        ]
                    )
                )
            # Candle 1 hits TP1 (-5%), Candle 2 hits TP2 (-9%), Candle 3 bounces +6%
            return _FakeResult(
                rows=[
                    (t0 + timedelta(minutes=5), 101.0, 95.0, 96.0),
                    (t0 + timedelta(minutes=10), 96.0, 91.0, 92.0),
                    (t0 + timedelta(minutes=15), 106.0, 92.0, 105.0),
                ]
            )

    class _Score:
        total_score = 80.0
        htf_state = "OVERHEATED"
        ltf_state = "TRIGGER"

    with (
        patch("dao_vang.scoring.engine_comparison.compute_distribution_score", return_value=_Score()),
        patch("dao_vang.scoring.engine_comparison.compute_two_tier_distribution_score", return_value=_Score()),
    ):
        res = evaluate_scoring_engines_comparison(_FakeConn(), ScoringConfig(), sample_limit=10)

    assert res["status"] == "success"
    v2 = res["comparison"]["v2"]
    assert v2["total_signals"] == 1
    assert v2["tp1_hits"] == 1
    assert v2["tp2_hits"] == 1
    assert v2["sl_breaches"] == 0
    assert v2["sl_breach_rate"] == 0.0
