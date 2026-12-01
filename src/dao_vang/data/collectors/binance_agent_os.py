"""Binance Agent OS token-information client.

The Binance Skills Hub ``query-token-info`` search endpoint returns a
Binance-standard ``marketCap`` value for a token search result.  This module
keeps the integration read-only and intentionally uses the search response so
the dashboard can resolve a futures symbol without storing chain-specific
contract addresses.

Official skill:
https://www.binance.com/en/skills/detail/binance-web3/query-token-info
"""

from __future__ import annotations

from typing import Any, cast

import httpx

from dao_vang.config.settings import BinanceAgentOSConfig
from dao_vang.logging import get_logger

logger = get_logger(__name__)

_TOKEN_SEARCH_PATH = (
    "/bapi/defi/v5/public/wallet-direct/buw/wallet/market/token/search/ai"
)


def _clean_symbol(symbol: str) -> str:
    return (
        str(symbol or "")
        .upper()
        .replace("USDT", "")
        .replace("BUSD", "")
        .replace("USDC", "")
        .replace("PERP", "")
        .strip()
    )


def _positive_float(value: Any) -> float | None:
    try:
        parsed = float(value)
    except (TypeError, ValueError):
        return None
    return parsed if parsed > 0 else None


def _search_rows(payload: dict[str, Any]) -> list[dict[str, Any]]:
    """Extract token rows from the Agent OS response envelope."""
    data = payload.get("data")
    if isinstance(data, list):
        return [row for row in data if isinstance(row, dict)]
    if isinstance(data, dict):
        for key in ("list", "items", "tokens", "data"):
            rows = data.get(key)
            if isinstance(rows, list):
                return [row for row in rows if isinstance(row, dict)]
    return []


def fetch_market_cap(
    symbol: str,
    config: BinanceAgentOSConfig,
    *,
    reference_price: float | None = None,
) -> float | None:
    """Fetch a token's Binance Agent OS market cap in USD (price-verified & anti-impersonator).

    Search results encode numeric market fields as strings and can return
    impersonator contracts with inflated supply/marketCap. When ``reference_price``
    is supplied, candidates must match the Binance Futures unit price within 2x;
    otherwise candidates are ranked by real 24h trading volume rather than raw
    ``max(marketCap)``.
    """
    if not config.enabled:
        return None

    from dao_vang.data.collectors.coinmarketcap import (
        _price_matches_reference,
        symbol_price_multiplier,
    )

    clean_symbol = _clean_symbol(symbol)
    if not clean_symbol:
        return None
    unit_ref = (
        reference_price / symbol_price_multiplier(symbol)
        if reference_price is not None and reference_price > 0
        else None
    )

    try:
        with httpx.Client(
            timeout=config.timeout_seconds,
            headers={
                "Accept-Encoding": "identity",
                "User-Agent": "dao-vang/binance-agent-os",
            },
        ) as client:
            response = client.get(
                f"{config.base_url.rstrip('/')}{_TOKEN_SEARCH_PATH}",
                params={
                    "keyword": clean_symbol,
                    "chainIds": config.chain_ids,
                    "orderBy": "volume24h",
                },
            )
            if response.status_code == 404:
                logger.debug(
                    "binance_agent_os_market_cap_not_found",
                    symbol=symbol,
                )
                return None
            response.raise_for_status()
            raw_payload = response.json()
            if not isinstance(raw_payload, dict):
                return None
            payload = cast(dict[str, Any], raw_payload)
    except (httpx.HTTPError, OSError, TypeError, ValueError) as exc:
        logger.warning(
            "binance_agent_os_market_cap_fetch_failed",
            symbol=symbol,
            error=str(exc),
        )
        return None

    code = payload.get("code")
    if code is not None and str(code) not in {"0", "000000"}:
        logger.debug(
            "binance_agent_os_market_cap_business_error",
            symbol=symbol,
            code=code,
        )
        return None

    rows = _search_rows(payload)
    candidates: list[tuple[float, float | None, float, float | None]] = []
    for row in rows:
        market_cap = _positive_float(
            row.get("marketCap", row.get("market_cap"))
        )
        if market_cap is None:
            continue
        row_symbol = _clean_symbol(str(row.get("symbol", "")))
        if row_symbol != clean_symbol:
            continue
        cand_price = _positive_float(row.get("price", row.get("priceUsd")))
        vol_24h = _positive_float(row.get("volume24h", row.get("volume_24h"))) or 0.0
        liq_usd = _positive_float(row.get("liquidity", row.get("liquidityUsd")))
        if unit_ref is not None and not _price_matches_reference(cand_price, unit_ref):
            continue
        candidates.append((market_cap, cand_price, vol_24h, liq_usd))

    if not candidates:
        return None

    if unit_ref is not None:
        # Pick the exact-symbol match whose unit price is closest to Binance Futures
        best = max(
            candidates,
            key=lambda c: (
                -abs((c[1] or 0.0) - unit_ref) / unit_ref,
                c[2],
                c[3] or 0.0,
            ),
        )
        return best[0]

    # Without reference_price: prefer highest real trading volume/liquidity over inflated supply
    with_vol = [c for c in candidates if c[2] > 0]
    if with_vol:
        liquid = [c for c in with_vol if c[3] is None or c[3] >= 10_000.0]
        pool = liquid if liquid else with_vol
        return max(pool, key=lambda c: (c[2], c[3] or 0.0))[0]
    return max(c[0] for c in candidates)
