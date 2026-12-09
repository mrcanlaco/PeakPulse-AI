"""Portfolio Mixer: Risk-budget allocation, same-symbol netting/stacking, and portfolio risk guards."""

from __future__ import annotations

from collections import Counter, defaultdict
from datetime import datetime, timezone
from typing import Any, Sequence

from dao_vang.portfolio.models import (
    ApprovedAllocation,
    AttributionLeg,
    ConflictEvent,
    MixResult,
)
from dao_vang.strategies.base import StrategyIntent, validate_intent
from dao_vang.strategies.registry import StrategiesManifest, StrategyRegistration


def _compute_intent_sizing(
    intent: StrategyIntent,
    reg: StrategyRegistration,
    idm: float,
) -> tuple[float, float]:
    """Return `(allocated_risk_pct, notional_pct)` for one strategy intent."""
    alloc_risk = reg.weight * idm * min(intent.suggested_risk_pct, reg.risk_per_trade_pct)
    stop_dist = abs(intent.reference_price - float(intent.stop_loss or 0.0)) / intent.reference_price
    max_strat_notional = reg.weight * min(intent.max_notional_pct, reg.max_notional_pct)
    if intent.exit_mode == "signal_exit":
        # Signal-exit strategies (e.g. Dikibagast with -25% catastrophe SL) size by weight * max_notional
        notional = max_strat_notional
    else:
        notional = min(alloc_risk / max(stop_dist, 1e-6), max_strat_notional)
    return max(0.0, alloc_risk), max(0.0, notional)


def _merge_same_side_group(
    *,
    symbol: str,
    side: str,
    items: list[tuple[StrategyIntent, StrategyRegistration, float, float]],
    max_sym_risk: float,
    max_sym_notional: float,
    now_iso: str,
    conflicts: list[ConflictEvent],
    resolution_override: str | None = None,
    scale_factor: float = 1.0,
) -> ApprovedAllocation:
    # Guardrail: a single strategy_id must never self-stack on the same symbol
    # (e.g., simultaneous 4h + 1d intents); keep its highest-conviction intent only.
    dedup_by_strat: dict[str, tuple[StrategyIntent, StrategyRegistration, float, float]] = {}
    for item in items:
        sid = item[0].strategy_id
        prev = dedup_by_strat.get(sid)
        if prev is None or (item[0].conviction, item[2]) > (prev[0].conviction, prev[2]):
            dedup_by_strat[sid] = item
    items = list(dedup_by_strat.values())

    raw_risk = sum(r for _, _, r, _ in items) * scale_factor
    raw_notional = sum(n for _, _, _, n in items) * scale_factor

    cap_mult = 1.0
    if raw_risk > max_sym_risk and raw_risk > 0:
        cap_mult = min(cap_mult, max_sym_risk / raw_risk)
    if raw_notional > max_sym_notional and raw_notional > 0:
        cap_mult = min(cap_mult, max_sym_notional / raw_notional)

    final_risk = raw_risk * cap_mult
    final_notional = raw_notional * cap_mult

    # Primary intent (highest conviction) defines reference_price, exit_mode & TP ladder
    ordered = sorted(items, key=lambda x: (-x[0].conviction, -x[2]))
    primary = ordered[0][0]

    # Most conservative stop-loss (closest to reference_price) protects against exceeding cap
    stops = [float(i.stop_loss) for i, _, _, _ in items if i.stop_loss is not None]
    conservative_sl = max(stops) if side == "LONG" else min(stops)

    horizons = [i.horizon_hours for i, _, _, _ in items if i.horizon_hours is not None]
    min_horizon = min(horizons) if horizons else None

    total_raw_n = sum(n for _, _, _, n in items) or 1.0
    attributions = tuple(
        AttributionLeg(
            strategy_id=intent.strategy_id,
            track_code=reg.track_code,
            share=n / total_raw_n,
            allocated_risk_pct=r * scale_factor * cap_mult,
            notional_pct=n * scale_factor * cap_mult,
        )
        for intent, reg, r, n in items
    )

    resolution = resolution_override or ("capped_stack" if len(items) > 1 else "single")
    if len(items) > 1 and resolution_override is None:
        conflicts.append(
            ConflictEvent(
                timestamp_utc=now_iso,
                symbol=symbol,
                resolution="capped_stack",
                strategy_ids=tuple(i.strategy_id for i, _, _, _ in items),
                details=f"Same-side {side} stacked ({len(items)} branches) -> risk {final_risk:.2f}% / notional {final_notional:.1f}%",
            )
        )

    weighted_conv = sum(i.conviction * n for i, _, _, n in items) / total_raw_n
    return ApprovedAllocation(
        symbol=symbol,
        side="LONG" if side == "LONG" else "SHORT",
        reference_price=primary.reference_price,
        stop_loss=conservative_sl,
        exit_mode=primary.exit_mode,
        tp_legs=primary.tp_legs,
        horizon_hours=min_horizon,
        total_risk_pct=final_risk,
        total_notional_pct=final_notional,
        combined_conviction=round(weighted_conv, 4),
        attributions=attributions,
        source_intent_ids=tuple(i.intent_id for i, _, _, _ in items),
        timeframe=primary.timeframe,
        conflict_resolution=resolution,
    )


def _is_position_risk_free(pos: dict[str, Any]) -> bool:
    """Return True when SL has ratcheted to breakeven or better (C1 risk-free slot release)."""
    state = str(pos.get("sl_ratchet_state") or "").upper()
    if state in ("BE_LOCKED", "TP1_LOCKED", "RATCHETED"):
        return True
    entry = float(pos.get("entry_price") or 0.0)
    active = float(pos.get("active_stop") or 0.0)
    if entry <= 0 or active <= 0:
        return False
    side = str(pos.get("side") or "SHORT").upper()
    return (active >= entry - 1e-12) if side == "LONG" else (active <= entry + 1e-12)


def mix_strategy_intents(
    intents: Sequence[StrategyIntent],
    *,
    manifest: StrategiesManifest,
    current_open_positions: dict[str, dict[str, Any]],
    current_drawdown_pct: float,
    now_utc: datetime,
    max_signal_age_sec: float | None = 86_400.0,
    btc_atr_shock_ratio: float | None = None,
    daily_loss_paused: bool = False,
    strong_bear_active: bool = False,
) -> MixResult:
    """Resolve conflicts and enforce portfolio-level risk guards across all enabled strategies."""
    port = manifest.portfolio
    enabled = manifest.enabled_strategies()
    now_iso = now_utc.astimezone(timezone.utc).isoformat()

    result = MixResult()
    rejected: Counter[str] = Counter()
    valid_enters: list[tuple[StrategyIntent, StrategyRegistration]] = []

    for intent in intents:
        reg = enabled.get(intent.strategy_id)
        if reg is None:
            rejected["strategy_disabled_or_unknown"] += 1
            continue
        if intent.side not in reg.sides:
            rejected["side_not_permitted_for_strategy"] += 1
            continue
        ok, err = validate_intent(intent, now_utc=now_utc, max_signal_age_sec=max_signal_age_sec)
        if not ok:
            rejected[err or "invalid_intent"] += 1
            continue
        if intent.action == "EXIT":
            result.exit_intents.append(intent)
        else:
            valid_enters.append((intent, reg))

    # Drawdown circuit breaker pauses new entries while still permitting EXIT intents
    if current_drawdown_pct >= port.drawdown_pause_pct:
        if valid_enters:
            rejected["drawdown_circuit_breaker"] += len(valid_enters)
        result.rejected_counts = dict(rejected)
        return result

    # Rolling 24h loss circuit breaker pauses new entries while permitting EXIT intents
    if daily_loss_paused:
        if valid_enters:
            rejected["daily_loss_circuit_breaker"] += len(valid_enters)
        result.rejected_counts = dict(rejected)
        return result

    # G3 · Asymmetric BTC 1H ATR Shock Guard (6Y PIT 2020-2025 K3 validated: 2.2x normal / 3.0x Strong Bear)
    eff_atr_cap = (
        port.btc_atr_shock_ratio_cap_strong_bear
        if strong_bear_active
        else port.btc_atr_shock_ratio_cap
    )
    if btc_atr_shock_ratio is not None and btc_atr_shock_ratio >= eff_atr_cap:
        if valid_enters:
            rejected["btc_atr_shock_pause"] += len(valid_enters)
        result.rejected_counts = dict(rejected)
        return result

    # Group ENTER intents by symbol
    by_symbol: dict[str, list[tuple[StrategyIntent, StrategyRegistration, float, float]]] = defaultdict(list)
    for intent, reg in valid_enters:
        r_pct, n_pct = _compute_intent_sizing(intent, reg, port.diversification_multiplier)
        if r_pct <= 0 or n_pct <= 0:
            rejected["zero_allocation"] += 1
            continue
        by_symbol[intent.symbol.upper()].append((intent, reg, r_pct, n_pct))

    # Same-symbol conflict resolution
    candidate_allocs: list[ApprovedAllocation] = []
    for sym, grp in by_symbol.items():
        longs = [x for x in grp if x[0].side == "LONG"]
        shorts = [x for x in grp if x[0].side == "SHORT"]

        if longs and shorts:
            strat_ids = tuple(x[0].strategy_id for x in grp)
            long_risk = sum(x[2] for x in longs)
            short_risk = sum(x[2] for x in shorts)
            if port.conflict_policy == "stand_aside":
                result.conflicts.append(
                    ConflictEvent(
                        timestamp_utc=now_iso,
                        symbol=sym,
                        resolution="netted_to_flat",
                        strategy_ids=strat_ids,
                        details="Opposite LONG/SHORT signals stood aside by policy",
                    )
                )
                rejected["opposite_signal_stand_aside"] += 1
                continue
            if port.conflict_policy == "highest_conviction":
                max_l = max(x[0].conviction for x in longs)
                max_s = max(x[0].conviction for x in shorts)
                winner = longs if max_l >= max_s else shorts
                win_side = "LONG" if max_l >= max_s else "SHORT"
                result.conflicts.append(
                    ConflictEvent(
                        timestamp_utc=now_iso,
                        symbol=sym,
                        resolution="highest_conviction",
                        strategy_ids=strat_ids,
                        details=f"Resolved opposite signals -> {win_side} (conv {max(max_l, max_s):.2f})",
                    )
                )
                candidate_allocs.append(
                    _merge_same_side_group(
                        symbol=sym,
                        side=win_side,
                        items=winner,
                        max_sym_risk=port.max_single_symbol_risk_pct,
                        max_sym_notional=port.max_single_symbol_notional_pct,
                        now_iso=now_iso,
                        conflicts=result.conflicts,
                        resolution_override="highest_conviction",
                    )
                )
                continue

            # Default: `net_exposure`
            net_risk = long_risk - short_risk
            min_risk_floor = port.min_net_conviction * 0.5
            if abs(net_risk) < min_risk_floor:
                result.conflicts.append(
                    ConflictEvent(
                        timestamp_utc=now_iso,
                        symbol=sym,
                        resolution="netted_to_flat",
                        strategy_ids=strat_ids,
                        details=f"LONG ({long_risk:.3f}%) vs SHORT ({short_risk:.3f}%) netted to flat (|net|={abs(net_risk):.3f}%)",
                    )
                )
                rejected["netted_to_flat"] += 1
                continue

            dom_side = "LONG" if net_risk > 0 else "SHORT"
            dom_group = longs if net_risk > 0 else shorts
            dom_risk = long_risk if net_risk > 0 else short_risk
            scale = abs(net_risk) / max(dom_risk, 1e-9)
            result.conflicts.append(
                ConflictEvent(
                    timestamp_utc=now_iso,
                    symbol=sym,
                    resolution="netted_partial",
                    strategy_ids=strat_ids,
                    details=f"LONG ({long_risk:.3f}%) vs SHORT ({short_risk:.3f}%) -> net {dom_side} ({scale * 100:.0f}%)",
                )
            )
            candidate_allocs.append(
                _merge_same_side_group(
                    symbol=sym,
                    side=dom_side,
                    items=dom_group,
                    max_sym_risk=port.max_single_symbol_risk_pct,
                    max_sym_notional=port.max_single_symbol_notional_pct,
                    now_iso=now_iso,
                    conflicts=result.conflicts,
                    resolution_override="netted_partial",
                    scale_factor=scale,
                )
            )
        else:
            side = "LONG" if longs else "SHORT"
            items = longs if longs else shorts
            candidate_allocs.append(
                _merge_same_side_group(
                    symbol=sym,
                    side=side,
                    items=items,
                    max_sym_risk=port.max_single_symbol_risk_pct,
                    max_sym_notional=port.max_single_symbol_notional_pct,
                    now_iso=now_iso,
                    conflicts=result.conflicts,
                )
            )

    # Sort candidates by conviction descending for deterministic admission under caps
    candidate_allocs.sort(key=lambda a: (-a.combined_conviction, -a.total_risk_pct, a.symbol))

    # Compute current portfolio exposure & per-strategy counts (C1 risk-free slot release + C2 Strong Bear capacity)
    open_symbols = {str(p.get("symbol", "")).upper() for p in current_open_positions.values()}
    total_open_count = len(current_open_positions)
    active_risk_count = 0
    open_stop_risk = 0.0
    long_notional = 0.0
    short_notional = 0.0
    strat_risk_counts: Counter[str] = Counter()
    strat_total_counts: Counter[str] = Counter()
    for p in current_open_positions.values():
        rf = port.risk_free_slot_release and _is_position_risk_free(p)
        if not rf:
            active_risk_count += 1
            open_stop_risk += float(p.get("stop_risk_pct") or 0.0)
        notional_live = float(p.get("notional_pct") or 0.0) * float(p.get("rem", 1.0))
        if p.get("side") == "LONG":
            long_notional += notional_live
        else:
            short_notional += notional_live
        for leg in p.get("attributions") or []:
            sid = str(leg.get("strategy_id") or "")
            if sid:
                strat_total_counts[sid] += 1
                if not rf:
                    strat_risk_counts[sid] += 1

    eff_max_risk_positions = port.max_open_positions + (
        port.strong_bear_extra_positions if strong_bear_active else 0
    )
    eff_max_total_positions = eff_max_risk_positions + (3 if port.risk_free_slot_release else 0)
    eff_stop_risk_cap = (
        port.strong_bear_stop_risk_pct if strong_bear_active else port.max_portfolio_stop_risk_pct
    )

    # Enforce portfolio-level caps
    for alloc in candidate_allocs:
        if alloc.symbol in open_symbols:
            rejected["already_open_symbol"] += 1
            continue
        if active_risk_count >= eff_max_risk_positions or total_open_count >= eff_max_total_positions:
            rejected["max_portfolio_positions_cap"] += 1
            continue
        if open_stop_risk + alloc.total_risk_pct > eff_stop_risk_cap + 1e-9:
            rejected["max_portfolio_stop_risk_cap"] += 1
            continue

        # Check per-strategy position cap (C1 releases BE slots; C2 expands SHORT tracks in Strong Bear)
        strat_cap_hit = False
        for leg in alloc.attributions:
            reg = enabled.get(leg.strategy_id)
            if reg is not None:
                extra_s = (
                    port.strong_bear_extra_positions
                    if (strong_bear_active and alloc.side == "SHORT" and "SHORT" in reg.sides)
                    else 0
                )
                eff_strat_risk_cap = reg.max_positions + extra_s
                eff_strat_total_cap = eff_strat_risk_cap + (2 if port.risk_free_slot_release else 0)
                if (
                    strat_risk_counts[leg.strategy_id] >= eff_strat_risk_cap
                    or strat_total_counts[leg.strategy_id] >= eff_strat_total_cap
                ):
                    strat_cap_hit = True
                    break
        if strat_cap_hit:
            rejected["strategy_max_positions_cap"] += 1
            continue

        # Net directional exposure cap
        if alloc.side == "LONG":
            new_net_long = (long_notional + alloc.total_notional_pct) - short_notional
            if new_net_long > port.max_net_long_notional_pct + 1e-9:
                rejected["max_net_long_exposure_cap"] += 1
                continue
            long_notional += alloc.total_notional_pct
        else:
            new_net_short = (short_notional + alloc.total_notional_pct) - long_notional
            if new_net_short > port.max_net_short_notional_pct + 1e-9:
                rejected["max_net_short_exposure_cap"] += 1
                continue
            short_notional += alloc.total_notional_pct

        open_symbols.add(alloc.symbol)
        total_open_count += 1
        active_risk_count += 1
        open_stop_risk += alloc.total_risk_pct
        for leg in alloc.attributions:
            strat_risk_counts[leg.strategy_id] += 1
            strat_total_counts[leg.strategy_id] += 1
        result.approved_entries.append(alloc)

    result.rejected_counts = dict(rejected)
    return result
