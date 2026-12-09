"""Thin read-only adapter converting Track A (`Fibo Short`) snapshots into `StrategyIntent`s.

Does NOT modify any Track A scanner, Telegram, or `paper_oos_v1` rule or SQLite ledger.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

from dao_vang.domain.time import SYSTEM_TIMEZONE
from dao_vang.fibo_short.adaptive_policy_v427 import (
    AdaptivePolicyConfig,
    evaluate_adaptive_signal,
    resolve_risk_sized_policies,
)
from dao_vang.strategies.base import StrategyIntent, TakeProfitLeg

STRATEGY_ID = "fibo_short_v421"
PROVENANCE_SHA256 = "3b394d2dc14e001a"


def _parse_utc(raw: Any, fallback: datetime) -> datetime:
    """Parse ISO or `YYYY-MM-DD HH:MM` timestamps into UTC.

    Track A (`dao_vang.fibo_short.scanner_lane`) formats naive `signal_time` strings
    in `SYSTEM_TIMEZONE` (`Asia/Ho_Chi_Minh`, UTC+7). Treating them as naive UTC made
    them appear 7h in the future and triggered fail-closed `future_signal_timestamp`
    rejections in `PortfolioMixer`.
    """
    if isinstance(raw, datetime):
        return (
            raw.astimezone(timezone.utc)
            if raw.tzinfo is not None
            else raw.replace(tzinfo=SYSTEM_TIMEZONE).astimezone(timezone.utc)
        )
    if isinstance(raw, str) and raw.strip():
        try:
            dt = datetime.fromisoformat(raw.strip().replace("Z", "+00:00"))
            return (
                dt.astimezone(timezone.utc)
                if dt.tzinfo is not None
                else dt.replace(tzinfo=SYSTEM_TIMEZONE).astimezone(timezone.utc)
            )
        except ValueError:
            pass
    return fallback.astimezone(timezone.utc)


def fibo_snapshot_to_intents(
    snapshot: dict[str, Any] | None,
    *,
    now_utc: datetime,
    policy_cfg: AdaptivePolicyConfig | None = None,
    max_signal_age_sec: float = 7_200.0,
) -> list[StrategyIntent]:
    """Convert fresh, qualified Track A `FIRED_CONFIRMED_SHORT` items into canonical `StrategyIntent`s."""
    if not isinstance(snapshot, dict):
        return []
    items = snapshot.get("items") or []
    if not isinstance(items, list):
        return []

    cfg = policy_cfg or AdaptivePolicyConfig()
    now_aware = now_utc.astimezone(timezone.utc)
    out: list[StrategyIntent] = []

    for item in items:
        if not isinstance(item, dict):
            continue
        if item.get("stage") != "FIRED_CONFIRMED_SHORT":
            continue
        h1 = item.get("h1_confirmation") or {}
        if not h1.get("confirmed", False):
            continue

        # Enforce H1 signal freshness (aligns Blended with H3 consume_on_atr_pause=True so
        # stale signals blocked hours earlier by ATR shock cannot late-enter after cooldown).
        raw_candle = h1.get("candle_time")
        sig_dt = _parse_utc(item.get("signal_time"), now_aware)
        observed_dt = (
            _parse_utc(raw_candle, now_aware) + timedelta(hours=1)
            if raw_candle
            else sig_dt
        )
        if max_signal_age_sec > 0 and (now_aware - observed_dt).total_seconds() > max_signal_age_sec:
            continue

        ts = item.get("trade_setup") or {}
        entry = float(ts.get("entry_price") or item.get("current_price") or 0.0)
        stop = float(ts.get("sl_m6") or ts.get("stop_loss") or 0.0)
        tp1 = float(ts.get("tp1") or 0.0)
        tp2 = float(ts.get("tp2") or 0.0)
        tp3 = float(ts.get("tp3") or 0.0)
        sl_pct = ((stop - entry) / entry * 100.0) if entry > 0 else 999.0
        if not (stop > entry > tp1 > tp2 > tp3 > 0) or sl_pct > cfg.max_sl_pct_risk_sized + 1e-9:
            continue

        matched = sorted(
            resolve_risk_sized_policies(
                item.get("matched_policies"),
                item.get("eligible_milestones"),
                entry_price=entry,
                stop_loss=stop,
                max_sl_pct=cfg.max_sl_pct_risk_sized,
            )
        )
        if "sniper_risk" not in matched and "elite_sniper_risk" not in matched:
            continue

        al = item.get("alpha_layers") or {}
        decision = evaluate_adaptive_signal(
            btc_weak=al.get("btc_weak"),
            matched_policies=matched,
            pit_rank=al.get("pit_top50_rank"),
            pit_wick_p90_pct=al.get("wick_p90_pct"),
            funding_rate=al.get("funding_rate"),
            config=cfg,
        )
        if not decision.allowed:
            continue

        sym = str(item.get("symbol") or "").strip().upper()
        tf = str(item.get("higher_timeframe") or "4h").lower()
        wave = item.get("wave") or {}
        wave_key = f"{sym}|{tf}|{wave.get('swing_high_time', '')}|{wave.get('impulse_low_time', '')}"
        score = float(item.get("score") or 50.0)
        conviction = max(0.1, min(1.0, score / 100.0))
        horizon = 120 if tf == "1d" else 72

        out.append(
            StrategyIntent(
                intent_id=f"{STRATEGY_ID}|{wave_key}",
                strategy_id=STRATEGY_ID,
                symbol=sym,
                side="SHORT",
                action="ENTER",
                signal_time_utc=sig_dt,
                reference_price=entry,
                conviction=round(conviction, 4),
                stop_loss=stop,
                exit_mode="price_ladder",
                tp_legs=(
                    TakeProfitLeg(price=tp1, fraction=0.50, ratchet_sl_to=entry),
                    TakeProfitLeg(price=tp2, fraction=0.30, ratchet_sl_to=tp1),
                    TakeProfitLeg(price=tp3, fraction=0.20, ratchet_sl_to=None),
                ),
                horizon_hours=horizon,
                suggested_risk_pct=round(0.5 * decision.risk_multiplier, 4),
                max_notional_pct=20.0,
                timeframe=tf,
                provenance_sha256=PROVENANCE_SHA256,
                metadata={
                    "track_code": "A",
                    "primary_policy": item.get("primary_policy"),
                    "tier": decision.tier,
                    "risk_multiplier": decision.risk_multiplier,
                    "btc_weak": al.get("btc_weak"),
                    "funding_rate_bps": al.get("funding_rate_bps"),
                },
            )
        )
    # Deduplicate by symbol within Track A (prioritize 1d over 4h per P1.1b, then higher conviction)
    # so 4h + 1d confirmations on the same symbol never self-stack inside PortfolioMixer.
    best_by_symbol: dict[str, StrategyIntent] = {}
    for intent in out:
        prev = best_by_symbol.get(intent.symbol)
        if prev is None:
            best_by_symbol[intent.symbol] = intent
            continue
        cur_rank = (0 if intent.timeframe == "1d" else 1, -intent.conviction)
        prev_rank = (0 if prev.timeframe == "1d" else 1, -prev.conviction)
        if cur_rank < prev_rank:
            best_by_symbol[intent.symbol] = intent
    return list(best_by_symbol.values())
