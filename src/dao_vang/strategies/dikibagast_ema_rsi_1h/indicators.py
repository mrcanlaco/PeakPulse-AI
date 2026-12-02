"""Pure-Python/NumPy TA-Lib-compatible indicators (EMA, Wilder RSI, Wilder ATR).

Strictly causal (zero lookahead) and mathematically identical to TA-Lib C routines
used inside official Freqtrade 2026.9 (`TA_EMA`, `TA_RSI`, `TA_ATR`).
"""

from __future__ import annotations

import numpy as np


def talib_ema(values: np.ndarray, timeperiod: int) -> np.ndarray:
    """SMA-seeded Exponential Moving Average matching TA-Lib `TA_EMA`."""
    arr = np.asarray(values, dtype=np.float64)
    n = arr.shape[0]
    out = np.full(n, np.nan, dtype=np.float64)
    if timeperiod <= 0 or n < timeperiod:
        return out

    # Find first contiguous window of length `timeperiod` without NaNs
    finite = np.isfinite(arr)
    start_idx = -1
    run = 0
    for i in range(n):
        if finite[i]:
            run += 1
            if run == timeperiod:
                start_idx = i
                break
        else:
            run = 0
    if start_idx < 0:
        return out

    k = 2.0 / (timeperiod + 1.0)
    prev = float(np.mean(arr[start_idx - timeperiod + 1 : start_idx + 1]))
    out[start_idx] = prev
    for i in range(start_idx + 1, n):
        v = arr[i]
        if not np.isfinite(v):
            out[i] = np.nan
            continue
        prev = (v - prev) * k + prev
        out[i] = prev
    return out


def talib_rsi(close: np.ndarray, timeperiod: int = 14) -> np.ndarray:
    """Wilder-smoothed RSI matching TA-Lib `TA_RSI`."""
    arr = np.asarray(close, dtype=np.float64)
    n = arr.shape[0]
    out = np.full(n, np.nan, dtype=np.float64)
    if timeperiod <= 0 or n <= timeperiod:
        return out

    gains = 0.0
    losses = 0.0
    for i in range(1, timeperiod + 1):
        diff = arr[i] - arr[i - 1]
        if diff > 0.0:
            gains += diff
        elif diff < 0.0:
            losses -= diff

    avg_gain = gains / timeperiod
    avg_loss = losses / timeperiod
    denom = avg_gain + avg_loss
    out[timeperiod] = 100.0 * (avg_gain / denom) if denom > 0.0 else 0.0

    for i in range(timeperiod + 1, n):
        diff = arr[i] - arr[i - 1]
        gain = diff if diff > 0.0 else 0.0
        loss = -diff if diff < 0.0 else 0.0
        avg_gain = (avg_gain * (timeperiod - 1) + gain) / timeperiod
        avg_loss = (avg_loss * (timeperiod - 1) + loss) / timeperiod
        denom = avg_gain + avg_loss
        out[i] = 100.0 * (avg_gain / denom) if denom > 0.0 else 0.0
    return out


def talib_atr(
    high: np.ndarray,
    low: np.ndarray,
    close: np.ndarray,
    timeperiod: int = 14,
) -> np.ndarray:
    """Wilder-smoothed Average True Range matching TA-Lib `TA_ATR`."""
    h = np.asarray(high, dtype=np.float64)
    lo = np.asarray(low, dtype=np.float64)
    c = np.asarray(close, dtype=np.float64)
    n = c.shape[0]
    out = np.full(n, np.nan, dtype=np.float64)
    if timeperiod <= 0 or n <= timeperiod:
        return out

    tr = np.empty(n, dtype=np.float64)
    tr[0] = h[0] - lo[0]
    for i in range(1, n):
        hl = h[i] - lo[i]
        hc = abs(h[i] - c[i - 1])
        lc = abs(lo[i] - c[i - 1])
        tr[i] = max(hl, hc, lc)

    # TA-Lib TA_ATR seeds at index `timeperiod` with mean(tr[1 : timeperiod + 1])
    prev = float(np.mean(tr[1 : timeperiod + 1]))
    out[timeperiod] = prev
    for i in range(timeperiod + 1, n):
        prev = (prev * (timeperiod - 1) + tr[i]) / timeperiod
        out[i] = prev
    return out
