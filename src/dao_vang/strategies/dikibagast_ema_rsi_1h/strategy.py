"""Track C Strategy Plugin: `DikibagastEmaRsi1h` ported verbatim from FreqPilot.

Source provenance:
- Strategy: `DikibagastEmaRsi1h` (FreqPilot run `b9f8eb39c3`, SHA-256 `355afab9d5`)
- Baseline parameters (Holdout-verified, unoptimized):
  - `timeframe = "1h"`, `startup_candle_count = 125`
  - `ema_short = 50`, `ema_long = 100`, `slope_lookback = 21`
  - `atr_period = 14`, `rsi_period = 14`, `sep_mult = 2.0`
  - `rsi_entry_offset = 10` (60/40), `rsi_exit_offset = 30` (80/20)
  - `hard_stoploss_pct = 0.25`, `use_exit_signal = True`
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Sequence

import numpy as np

from dao_vang.fibo_short.scanner_lane import fetch_closed_klines
from dao_vang.strategies.base import StrategyIntent
from dao_vang.strategies.dikibagast_ema_rsi_1h.indicators import (
    talib_atr,
    talib_ema,
    talib_rsi,
)

STRATEGY_ID = "dikibagast_ema_rsi_1h"
STRATEGY_VERSION = "1.0.0-baseline"
PROVENANCE_SHA256 = "355afab9d5"
DEFAULT_SYMBOLS: tuple[str, ...] = ("BTCUSDT", "ETHUSDT")


@dataclass(frozen=True)
class DikibagastParams:
    ema_short: int = 50
    ema_long: int = 100
    slope_lookback: int = 21
    atr_period: int = 14
    rsi_period: int = 14
    sep_mult: float = 2.0
    rsi_entry_offset: int = 10
    rsi_exit_offset: int = 30
    hard_stoploss_pct: float = 0.25
    startup_candle_count: int = 125
    max_notional_pct: float = 20.0
    suggested_risk_pct: float = 0.50


def compute_dikibagast_signals(
    *,
    high: Sequence[float] | np.ndarray,
    low: Sequence[float] | np.ndarray,
    close: Sequence[float] | np.ndarray,
    volume: Sequence[float] | np.ndarray,
    params: DikibagastParams = DikibagastParams(),
) -> dict[str, np.ndarray]:
    """Compute vectorized entry/exit boolean arrays strictly matching FreqPilot `DikibagastEmaRsi1h`."""
    h = np.asarray(high, dtype=np.float64)
    lo = np.asarray(low, dtype=np.float64)
    c = np.asarray(close, dtype=np.float64)
    v = np.asarray(volume, dtype=np.float64)
    n = c.shape[0]

    es = talib_ema(c, params.ema_short)
    el = talib_ema(c, params.ema_long)
    rsi = talib_rsi(c, params.rsi_period)
    atr = talib_atr(h, lo, c, params.atr_period)

    el_shifted = np.full(n, np.nan, dtype=np.float64)
    if n > params.slope_lookback:
        el_shifted[params.slope_lookback :] = el[: n - params.slope_lookback]
    slope = el - el_shifted

    valid_vol = np.isfinite(v) & (v > 0.0)
    sep = np.isfinite(es) & np.isfinite(el) & np.isfinite(atr) & (np.abs(es - el) >= params.sep_mult * atr)
    en_off = params.rsi_entry_offset
    ex_off = params.rsi_exit_offset

    enter_long = (
        valid_vol
        & (es > el)
        & (slope > 0.0)
        & sep
        & (rsi > 50.0 + en_off)
        & (rsi < 50.0 + ex_off)
    )
    enter_short = (
        valid_vol
        & (es < el)
        & (slope < 0.0)
        & sep
        & (rsi < 50.0 - en_off)
        & (rsi > 50.0 - ex_off)
    )
    exit_long = valid_vol & ((es < el) | (rsi >= 50.0 + ex_off))
    exit_short = valid_vol & ((es > el) | (rsi <= 50.0 - ex_off))

    return {
        "ema_short": es,
        "ema_long": el,
        "slope": slope,
        "rsi": rsi,
        "atr": atr,
        "enter_long": enter_long,
        "enter_short": enter_short,
        "exit_long": exit_long,
        "exit_short": exit_short,
    }


def _parse_bar_time(candle: dict[str, Any], fallback: datetime) -> datetime:
    for key in ("close_time", "open_time"):
        raw = candle.get(key)
        if isinstance(raw, (int, float)) and raw > 0:
            ts = float(raw) / 1000.0 if raw > 1e11 else float(raw)
            return datetime.fromtimestamp(ts, tz=timezone.utc)
        if isinstance(raw, str) and raw.strip():
            try:
                dt = datetime.fromisoformat(raw.strip().replace("Z", "+00:00"))
                return dt.astimezone(timezone.utc) if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
            except ValueError:
                continue
    return fallback.astimezone(timezone.utc)


class DikibagastEmaRsi1hStrategy:
    """Track C plugin (`StrategyContract`) evaluating closed 1H candles on BTCUSDT & ETHUSDT."""

    strategy_id = STRATEGY_ID
    version = STRATEGY_VERSION
    provenance_sha256 = PROVENANCE_SHA256

    def __init__(
        self,
        *,
        symbols: Sequence[str] = DEFAULT_SYMBOLS,
        params: DikibagastParams | None = None,
        base_url: str = "https://fapi.binance.com",
    ) -> None:
        self.symbols = tuple(str(s).strip().upper() for s in symbols if str(s).strip())
        self.params = params or DikibagastParams()
        self.base_url = base_url.rstrip("/")

    def evaluate_symbol_klines(
        self,
        symbol: str,
        klines: Sequence[dict[str, Any]],
        *,
        now_utc: datetime,
    ) -> list[StrategyIntent]:
        """Evaluate closed 1H candles for a single symbol and emit canonical intents (fail-closed)."""
        if len(klines) < self.params.startup_candle_count:
            return []

        high = np.array([float(k["high"]) for k in klines], dtype=np.float64)
        low = np.array([float(k["low"]) for k in klines], dtype=np.float64)
        close = np.array([float(k["close"]) for k in klines], dtype=np.float64)
        volume = np.array([float(k["volume"]) for k in klines], dtype=np.float64)

        res = compute_dikibagast_signals(
            high=high,
            low=low,
            close=close,
            volume=volume,
            params=self.params,
        )
        idx = len(klines) - 1
        last_close = float(close[idx])
        if not np.isfinite(last_close) or last_close <= 0:
            return []

        bar_dt = _parse_bar_time(klines[idx], now_utc)
        bar_key = bar_dt.strftime("%Y%m%d%H")
        es = float(res["ema_short"][idx])
        el = float(res["ema_long"][idx])
        rsi = float(res["rsi"][idx])
        atr = float(res["atr"][idx])
        sep_ratio = abs(es - el) / atr if (np.isfinite(atr) and atr > 0) else 0.0
        # Normalize conviction smoothly into [0.55, 0.95] based on EMA separation strength
        conviction = round(max(0.55, min(0.95, 0.55 + 0.10 * max(0.0, sep_ratio - self.params.sep_mult))), 4)

        common_meta = {
            "track_code": "C",
            "ema_short": round(es, 4) if np.isfinite(es) else None,
            "ema_long": round(el, 4) if np.isfinite(el) else None,
            "rsi_14": round(rsi, 2) if np.isfinite(rsi) else None,
            "atr_14": round(atr, 4) if np.isfinite(atr) else None,
            "sep_atr_ratio": round(sep_ratio, 3),
            "freqpilot_run_id": "b9f8eb39c3",
        }

        intents: list[StrategyIntent] = []

        # Emit EXIT intents first (signal_exit semantics)
        if bool(res["exit_long"][idx]):
            intents.append(
                StrategyIntent(
                    intent_id=f"{STRATEGY_ID}|{symbol}|EXIT_LONG|{bar_key}",
                    strategy_id=STRATEGY_ID,
                    symbol=symbol,
                    side="LONG",
                    action="EXIT",
                    signal_time_utc=bar_dt,
                    reference_price=last_close,
                    conviction=1.0,
                    stop_loss=None,
                    exit_mode="signal_exit",
                    timeframe="1h",
                    provenance_sha256=PROVENANCE_SHA256,
                    metadata=common_meta,
                )
            )
        if bool(res["exit_short"][idx]):
            intents.append(
                StrategyIntent(
                    intent_id=f"{STRATEGY_ID}|{symbol}|EXIT_SHORT|{bar_key}",
                    strategy_id=STRATEGY_ID,
                    symbol=symbol,
                    side="SHORT",
                    action="EXIT",
                    signal_time_utc=bar_dt,
                    reference_price=last_close,
                    conviction=1.0,
                    stop_loss=None,
                    exit_mode="signal_exit",
                    timeframe="1h",
                    provenance_sha256=PROVENANCE_SHA256,
                    metadata=common_meta,
                )
            )

        # Emit ENTER intents
        if bool(res["enter_long"][idx]):
            intents.append(
                StrategyIntent(
                    intent_id=f"{STRATEGY_ID}|{symbol}|ENTER_LONG|{bar_key}",
                    strategy_id=STRATEGY_ID,
                    symbol=symbol,
                    side="LONG",
                    action="ENTER",
                    signal_time_utc=bar_dt,
                    reference_price=last_close,
                    conviction=conviction,
                    stop_loss=last_close * (1.0 - self.params.hard_stoploss_pct),
                    exit_mode="signal_exit",
                    horizon_hours=None,
                    suggested_risk_pct=self.params.suggested_risk_pct,
                    max_notional_pct=self.params.max_notional_pct,
                    timeframe="1h",
                    provenance_sha256=PROVENANCE_SHA256,
                    metadata=common_meta,
                )
            )
        elif bool(res["enter_short"][idx]):
            intents.append(
                StrategyIntent(
                    intent_id=f"{STRATEGY_ID}|{symbol}|ENTER_SHORT|{bar_key}",
                    strategy_id=STRATEGY_ID,
                    symbol=symbol,
                    side="SHORT",
                    action="ENTER",
                    signal_time_utc=bar_dt,
                    reference_price=last_close,
                    conviction=conviction,
                    stop_loss=last_close * (1.0 + self.params.hard_stoploss_pct),
                    exit_mode="signal_exit",
                    horizon_hours=None,
                    suggested_risk_pct=self.params.suggested_risk_pct,
                    max_notional_pct=self.params.max_notional_pct,
                    timeframe="1h",
                    provenance_sha256=PROVENANCE_SHA256,
                    metadata=common_meta,
                )
            )
        return intents

    def evaluate(
        self,
        *,
        now_utc: datetime,
        context: dict[str, Any],
    ) -> list[StrategyIntent]:
        """Fetch or read closed 1H klines for BTCUSDT & ETHUSDT and return validated intents."""
        klines_by_symbol: dict[str, Sequence[dict[str, Any]]] = context.get("klines_1h") or {}
        out: list[StrategyIntent] = []
        for sym in self.symbols:
            bars = klines_by_symbol.get(sym)
            if bars is None:
                try:
                    bars = fetch_closed_klines(sym, "1h", base_url=self.base_url, limit=250)
                except Exception:
                    continue
            if bars:
                out.extend(self.evaluate_symbol_klines(sym, bars, now_utc=now_utc))
        return out
