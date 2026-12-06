"""Validated P1 + P2 Adaptive Execution Policy (v4.0.27) for Fibo Trend Short.

Pure, side-effect-free calculations backed by the locked 2020-2025 PIT ablation
study (`artifacts/fibo_trend_short/vps_improvements_20261201/CLEAN_COMBOS.json`):
- P1.1b (1D Priority): prioritize 1d setups over 4h when competing for slots.
- P1.2  (Maker Reduce-Only Limit TP): handled by ExecutionEngine staged Limit TP.
- P1.3  (First-Attempt-Only Per Wave): reject late entries after a wave's first
        qualified candle was skipped due to portfolio capacity.
- P2.1  (Macro Regime-Adaptive Gate & Defensive Multiplier):
        * btc_weak == True  -> allow `sniper_risk` (1.0x risk).
        * btc_weak == False -> require `elite_sniper_risk` (Carver PST) and apply
          defensive risk multiplier (default 0.5x).
- P2.2  (Tiered PIT Liquidity & Wick Sizing):
        * Top 1..35 & wick_p90_pct < 2.4% -> 1.0x risk, prioritized first.
        * Rank > 35 or wick_p90_pct >= 2.4% -> 0.5x risk, ranked behind core tier.

Does NOT alter frozen `paper_oos_v1` accounts or enable live trading.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Sequence


@dataclass(frozen=True)
class AdaptivePolicyConfig:
    version: str = "4.0.27"
    prioritize_d1: bool = True
    first_attempt_only_wave: bool = True
    adaptive_regime_sizing: bool = True
    defensive_regime_multiplier: float = 0.50
    tiered_pit_sizing: bool = True
    core_pit_max_rank: int = 35
    core_max_wick_p90_pct: float = 2.4
    tail_tier_multiplier: float = 0.50
    require_nonnegative_funding: bool = True
    # K3 Strong Bear Opportunity Mode (validated on 6Y PIT 2020-2025: VIP6 +31.24%, Stress +10.54%)
    strong_bear_ewmac_d1_threshold: float = -1.0
    btc_atr_shock_cap_normal: float = 2.2
    btc_atr_shock_cap_strong_bear: float = 3.0
    risk_free_slot_release: bool = True
    strong_bear_extra_slots: int = 2
    # H1c SL Cap Parity (validated on 6Y PIT 2020-2025: VIP6 +29.60% vs +22.59%, Stress DD 6.93%)
    max_sl_pct_risk_sized: float = 25.0


def resolve_risk_sized_policies(
    matched_policies: Sequence[str] | None,
    eligible_milestones: Sequence[str] | None,
    *,
    entry_price: float,
    stop_loss: float,
    max_sl_pct: float = 25.0,
) -> set[str]:
    """Resolve effective v4.0.21 policy names for risk-sized (`0.5% NAV`) Shadow/Paper engines.

    Preserves `sl_within_cap <= 12%` untouched for public `v4.0.21` Telegram alerts while
    restoring 6-year PIT parity (`H1c`: `SL <= 25%`) for risk-sized Shadow/Paper ledgers
    where wider stops automatically scale down notional to preserve exact `0.5% NAV` risk.
    """
    policies = {str(p).strip() for p in (matched_policies or []) if str(p).strip()}
    if entry_price <= 0 or stop_loss <= entry_price:
        return policies
    sl_pct = (stop_loss - entry_price) / entry_price * 100.0
    if sl_pct > max_sl_pct + 1e-9:
        return policies
    milestones = {str(m).strip() for m in (eligible_milestones or []) if str(m).strip()}
    if "m6_f4_sniper" in milestones:
        policies.add("sniper_risk")
    if "m6_f4_elite_sniper" in milestones:
        policies.add("elite_sniper_risk")
    return policies


def is_strong_bear_from_btc_context(
    btc_context: dict[str, Any] | None,
    *,
    ewmac_d1_threshold: float = -1.0,
) -> tuple[bool, float | None]:
    """Return `(is_strong_bear, btc_ewmac_d1)` strictly from closed BTC 4H/1D context (PIT)."""
    if not isinstance(btc_context, dict):
        return False, None
    by_tf = btc_context.get("by_tf") or {}
    if not isinstance(by_tf, dict):
        return False, None
    d1 = by_tf.get("1d") or {}
    h4 = by_tf.get("4h") or {}
    raw_ew = d1.get("ewmac_16_64") if isinstance(d1, dict) else None
    ew_d1 = float(raw_ew) if raw_ew is not None else None
    d1_weak = bool(d1.get("btc_weak")) if isinstance(d1, dict) else False
    h4_ok = bool(h4.get("btc_weak")) if isinstance(h4, dict) and h4 else True
    strong = bool(d1_weak and h4_ok and ew_d1 is not None and ew_d1 <= ewmac_d1_threshold)
    return strong, ew_d1


@dataclass(frozen=True)
class AdaptiveDecision:
    allowed: bool
    risk_multiplier: float
    tier: str
    reason: str | None = None


def is_tail_pit_symbol(
    pit_rank: int | None,
    pit_wick_p90_pct: float | None,
    config: AdaptivePolicyConfig = AdaptivePolicyConfig(),
) -> bool:
    """Return True when a symbol sits in the noisier PIT liquidity/wick tail."""
    if pit_rank is not None and pit_rank > config.core_pit_max_rank:
        return True
    if pit_wick_p90_pct is not None and pit_wick_p90_pct >= config.core_max_wick_p90_pct:
        return True
    return False


def evaluate_adaptive_signal(
    *,
    btc_weak: bool | None,
    matched_policies: Sequence[str] | None,
    pit_rank: int | None,
    pit_wick_p90_pct: float | None,
    funding_rate: float | None = None,
    wave_key: str | None = None,
    attempted_waves: set[str] | None = None,
    config: AdaptivePolicyConfig = AdaptivePolicyConfig(),
) -> AdaptiveDecision:
    """Evaluate P1.3 + P2.1 + P2.2 + Funding Crowding Guard admission and risk scaling."""
    if (
        config.first_attempt_only_wave
        and wave_key
        and attempted_waves is not None
        and wave_key in attempted_waves
    ):
        return AdaptiveDecision(
            allowed=False,
            risk_multiplier=0.0,
            tier="rejected",
            reason="wave_first_attempt_missed",
        )

    if (
        config.require_nonnegative_funding
        and funding_rate is not None
        and float(funding_rate) < 0.0
    ):
        return AdaptiveDecision(
            allowed=False,
            risk_multiplier=0.0,
            tier="rejected",
            reason="negative_funding_short_squeeze_guard",
        )

    risk_mult = 1.0
    if config.adaptive_regime_sizing and btc_weak is False:
        policies = {str(p).strip() for p in (matched_policies or []) if str(p).strip()}
        if policies and "elite_sniper_risk" not in policies:
            return AdaptiveDecision(
                allowed=False,
                risk_multiplier=0.0,
                tier="rejected",
                reason="regime_requires_elite_sniper",
            )
        risk_mult *= config.defensive_regime_multiplier

    tail = config.tiered_pit_sizing and is_tail_pit_symbol(
        pit_rank, pit_wick_p90_pct, config
    )
    if tail:
        risk_mult *= config.tail_tier_multiplier

    tier = "tail" if tail else "core"
    return AdaptiveDecision(
        allowed=True,
        risk_multiplier=risk_mult,
        tier=tier,
        reason=None,
    )


def priority_sort_key(
    signal: Any,
    config: AdaptivePolicyConfig = AdaptivePolicyConfig(),
) -> tuple[int, int, float, str]:
    """Deterministic ordering: 1D before 4H, Core Top-35/low-wick before Tail, then higher score."""
    tf = str(getattr(signal, "higher_timeframe", None) or "").lower()
    tf_ord = 0 if (config.prioritize_d1 and tf == "1d") else (1 if config.prioritize_d1 else 0)
    tail_ord = (
        1
        if (
            config.tiered_pit_sizing
            and is_tail_pit_symbol(
                getattr(signal, "pit_rank", None),
                getattr(signal, "pit_wick_p90_pct", None),
                config,
            )
        )
        else 0
    )
    score = float(getattr(signal, "score", None) or 0.0)
    symbol = str(getattr(signal, "symbol", "") or "")
    return (tf_ord, tail_ord, -score, symbol)
