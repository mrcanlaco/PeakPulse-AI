"""Parity & No-Lookahead verification tests for Track C (`DikibagastEmaRsi1h`).

Verifies:
1. Pure-NumPy SMA-seeded EMA, Wilder RSI, and Wilder ATR match reference recurrence (< 1e-12).
2. Strict causality (no lookahead): perturbing future bars after index `t` never alters
   any indicator or entry/exit decision at `t`.
3. When the frozen FreqPilot run archive `b9f8eb39c3` (`E:/FreqPilot/...`) is present on disk,
   verifies 100% entry-timestamp parity across all 30 trades recorded by official Freqtrade 2026.9.
"""

from __future__ import annotations

import json
import zipfile
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pytest

from dao_vang.strategies.base import validate_intent
from dao_vang.strategies.dikibagast_ema_rsi_1h import (
    DikibagastEmaRsi1hStrategy,
    DikibagastParams,
    compute_dikibagast_signals,
    talib_atr,
    talib_ema,
    talib_rsi,
)

FREQPILOT_ARCHIVE_ZIP = Path(
    r"E:\FreqPilot\freqpilot\work\release-dossiers-10k\freqpilot-10k-DikibagastEmaRsi1h-b9f8eb39c3.zip"
)


def _synthetic_trending_ohlcv(n: int = 320) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    # Strong uptrend followed by oscillatory downtrend so RSI sits inside (60,80) and (20,40)
    t = np.arange(n, dtype=np.float64)
    close = np.where(
        t < 160,
        100.0 + 0.55 * t + 2.2 * np.sin(t / 3.0),
        188.0 - 0.55 * (t - 160) + 3.2 * np.sin(t / 2.2),
    )
    high = close + 0.8
    low = close - 0.8
    vol = np.full(n, 1500.0, dtype=np.float64)
    return high, low, close, vol


def test_talib_ema_rsi_atr_exact_formulas() -> None:
    # Known exact values on monotonic series
    c = np.arange(1.0, 31.0, dtype=np.float64)
    ema5 = talib_ema(c, 5)
    assert np.all(np.isnan(ema5[:4]))
    assert ema5[4] == pytest.approx(3.0, abs=1e-12)
    # Step 5: k = 2/6 = 1/3 -> 3 + (6-3)/3 = 4.0
    assert ema5[5] == pytest.approx(4.0, abs=1e-12)

    rsi14 = talib_rsi(c, 14)
    assert np.all(np.isnan(rsi14[:14]))
    assert rsi14[14] == pytest.approx(100.0, abs=1e-12)
    assert rsi14[-1] == pytest.approx(100.0, abs=1e-12)

    # Constant high-low range = 2.0, step = 1.0 -> TR = 2.0 everywhere
    h = c + 1.0
    lo = c - 1.0
    atr14 = talib_atr(h, lo, c, 14)
    assert np.all(np.isnan(atr14[:14]))
    assert atr14[14] == pytest.approx(2.0, abs=1e-12)
    assert atr14[-1] == pytest.approx(2.0, abs=1e-12)


def test_dikibagast_strictly_causal_no_lookahead() -> None:
    h, lo, c, v = _synthetic_trending_ohlcv(260)
    full = compute_dikibagast_signals(high=h, low=lo, close=c, volume=v)

    cutoff = 155
    prefix = compute_dikibagast_signals(
        high=h[: cutoff + 1],
        low=lo[: cutoff + 1],
        close=c[: cutoff + 1],
        volume=v[: cutoff + 1],
    )
    for key in ("ema_short", "ema_long", "rsi", "atr"):
        np.testing.assert_allclose(prefix[key], full[key][: cutoff + 1], rtol=0, atol=1e-12, equal_nan=True)
    for key in ("enter_long", "enter_short", "exit_long", "exit_short"):
        np.testing.assert_array_equal(prefix[key], full[key][: cutoff + 1])

    # Perturb all bars after cutoff wildly -> signals at <= cutoff must remain identical
    c_mod = c.copy()
    c_mod[cutoff + 1 :] *= 3.5
    h_mod = h.copy()
    h_mod[cutoff + 1 :] *= 3.6
    lo_mod = lo.copy()
    lo_mod[cutoff + 1 :] *= 3.4
    perturbed = compute_dikibagast_signals(high=h_mod, low=lo_mod, close=c_mod, volume=v)
    for key in ("enter_long", "enter_short", "exit_long", "exit_short"):
        np.testing.assert_array_equal(perturbed[key][: cutoff + 1], full[key][: cutoff + 1])


def test_dikibagast_strategy_emits_valid_long_and_short_intents() -> None:
    h, lo, c, v = _synthetic_trending_ohlcv(260)
    res = compute_dikibagast_signals(high=h, low=lo, close=c, volume=v)
    long_bars = np.where(res["enter_long"])[0]
    short_bars = np.where(res["enter_short"])[0]
    assert len(long_bars) > 0
    assert len(short_bars) > 0

    strat = DikibagastEmaRsi1hStrategy(symbols=("BTCUSDT",))
    base_ts = int(datetime(2026, 12, 1, 0, 0, tzinfo=timezone.utc).timestamp() * 1000)

    for target_idx, expected_side in ((int(long_bars[0]), "LONG"), (int(short_bars[0]), "SHORT")):
        klines = [
            {
                "open_time": base_ts + i * 3_600_000,
                "close_time": base_ts + (i + 1) * 3_600_000,
                "open": float(c[i]),
                "high": float(h[i]),
                "low": float(lo[i]),
                "close": float(c[i]),
                "volume": float(v[i]),
            }
            for i in range(target_idx + 1)
        ]
        now_dt = datetime.fromtimestamp((base_ts + (target_idx + 1) * 3_600_000) / 1000.0, tz=timezone.utc)
        intents = strat.evaluate(now_utc=now_dt, context={"klines_1h": {"BTCUSDT": klines}})
        enters = [x for x in intents if x.action == "ENTER"]
        assert len(enters) == 1
        assert enters[0].side == expected_side
        assert validate_intent(enters[0], now_utc=now_dt) == (True, None)


def test_dikibagast_parity_against_frozen_freqpilot_b9f8eb39c3_archive() -> None:
    """When FreqPilot frozen archive `b9f8eb39c3` exists locally, verify 100% entry signal parity."""
    if not FREQPILOT_ARCHIVE_ZIP.is_file():
        pytest.skip("FreqPilot local archive not present in this environment")

    import io

    import pandas as pd

    with zipfile.ZipFile(FREQPILOT_ARCHIVE_ZIP) as zf:
        names = zf.namelist()
        bt_zips = [n for n in names if n.endswith(".zip") and "backtest-result" in n]
        assert bt_zips, f"No backtest result zip inside {FREQPILOT_ARCHIVE_ZIP}"
        with zipfile.ZipFile(io.BytesIO(zf.read(bt_zips[0]))) as bzf:
            json_names = [n for n in bzf.namelist() if n.endswith(".json") and not n.endswith("_config.json")]
            bt_payload = json.loads(bzf.read(json_names[0]).decode("utf-8"))

        strat_bt = bt_payload["strategy"]["DikibagastEmaRsi1h"]
        trades = strat_bt["trades"]
        assert len(trades) == 30

        # Load 1h feather dataframes for BTC & ETH from the frozen archive
        pair_signals: dict[str, dict[int, tuple[bool, bool]]] = {}
        for pair, fname in (
            ("BTC/USDT:USDT", "BTC_USDT_USDT-1h-futures.feather"),
            ("ETH/USDT:USDT", "ETH_USDT_USDT-1h-futures.feather"),
        ):
            matches = [n for n in names if n.endswith(fname)]
            assert matches, f"Missing {fname} in frozen archive"
            df = pd.read_feather(io.BytesIO(zf.read(matches[0])))
            res = compute_dikibagast_signals(
                high=df["high"].to_numpy(),
                low=df["low"].to_numpy(),
                close=df["close"].to_numpy(),
                volume=df["volume"].to_numpy(),
                params=DikibagastParams(),
            )
            # Freqtrade evaluates entry signal on candle `t` and opens the trade at candle `t + 1` open
            open_ms = df["date"].astype("datetime64[ms, UTC]").astype("int64").to_numpy()
            sig_map: dict[int, tuple[bool, bool]] = {}
            for i in range(len(df) - 1):
                next_bar_open_ms = int(open_ms[i + 1])
                sig_map[next_bar_open_ms] = (bool(res["enter_long"][i]), bool(res["enter_short"][i]))
            pair_signals[pair] = sig_map

        # Every single one of the 30 Freqtrade trades MUST match our exact bar-level signal
        matched = 0
        for tr in trades:
            pair = tr["pair"]
            open_ts = int(tr["open_timestamp"])
            is_short = bool(tr.get("is_short", False))
            el, es = pair_signals[pair].get(open_ts, (False, False))
            assert (es if is_short else el) is True, (
                f"Parity mismatch for {pair} open_ts={open_ts} is_short={is_short}"
            )
            matched += 1
        assert matched == 30
