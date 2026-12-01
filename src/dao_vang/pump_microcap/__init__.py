"""Independent Strategy Track B: Pump-Dump Micro-Cap ($10M-$500M) PIT Scanner & Research Lane.

Strictly isolated from Track A (`dao_vang.fibo_short` / Top-50 Trend-Following Short):
- Own universe: high-momentum Binance USD-M futures with price-verified circulating
  market cap in [$10M, $500M].
- Own SQLite PIT ledger (`data_live/pump_microcap/pit_snapshots.sqlite3`) recording
  exact point-in-time market cap, FDV, funding, OI contract quantity, L1/L2 spread/depth,
  and closed-candle H1 weakness with zero fabrication (missing fields stay `None`).
- Advisory/research only: never sends automatic orders or public Telegram alerts.
"""

from __future__ import annotations

from dao_vang.pump_microcap.scanner_lane import (
    PumpMicrocapPitStore,
    classify_market_cap_band,
    run_cycle,
)
from dao_vang.pump_microcap.shadow_ledger import (
    PumpMicrocapShadowStore,
    evaluate_shadow_entry_gate,
    update_pump_microcap_shadow,
)

__all__ = [
    "PumpMicrocapPitStore",
    "PumpMicrocapShadowStore",
    "classify_market_cap_band",
    "evaluate_shadow_entry_gate",
    "run_cycle",
    "update_pump_microcap_shadow",
]
