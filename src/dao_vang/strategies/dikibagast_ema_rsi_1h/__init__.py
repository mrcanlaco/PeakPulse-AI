"""Track C: DikibagastEmaRsi1h strategy plugin (FreqPilot SHA-256 `355afab9d5`)."""

from dao_vang.strategies.dikibagast_ema_rsi_1h.indicators import (
    talib_atr,
    talib_ema,
    talib_rsi,
)
from dao_vang.strategies.dikibagast_ema_rsi_1h.strategy import (
    DEFAULT_SYMBOLS,
    PROVENANCE_SHA256,
    STRATEGY_ID,
    DikibagastEmaRsi1hStrategy,
    DikibagastParams,
    compute_dikibagast_signals,
)

__all__ = [
    "DEFAULT_SYMBOLS",
    "DikibagastEmaRsi1hStrategy",
    "DikibagastParams",
    "PROVENANCE_SHA256",
    "STRATEGY_ID",
    "compute_dikibagast_signals",
    "talib_atr",
    "talib_ema",
    "talib_rsi",
]
