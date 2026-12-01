"""CoinMarketCap client synced with Binance official CMC endpoints.

This module provides authoritative CoinMarketCap data (Market Cap, Name, Slug,
Rank, and URL) for Binance-listed futures and spot assets without requiring an
API key. It uses Binance's composite promo CoinMarketCap endpoints, which are
directly synced with both Binance and CoinMarketCap.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import httpx

from dao_vang.logging import get_logger

logger = get_logger(__name__)

_PROMO_QUOTES_PATH = "/bapi/composite/v1/public/promo/cmc/cryptocurrency/quotes/latest"
_PROMO_MAP_PATH = "/bapi/composite/v1/public/promo/cmc/cryptocurrency/map"
_DEFAULT_BASE_URL = "https://www.binance.com"
_DEFAULT_TIMEOUT_SECONDS = 10.0
_USER_AGENT = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"

_MULTIPLIERS = ("1000000", "100000", "10000", "1000")
_SETTLEMENTS = ("USDT", "BUSD", "USDC", "PERP")
_SYMBOL_ALIASES: dict[str, str] = {
    "1MBABYDOGE": "BABYDOGE",
    "RONIN": "RON",
    "VELODROME": "VELO",
    "DODOX": "DODO",
    "BEAMX": "BEAM",
    "LUNA2": "LUNA",
    "1000CAT": "CAT",
    "1000SATS": "SATS",
    "1000RATS": "RATS",
    "1000CHEEMS": "CHEEMS",
    "1000WHY": "WHY",
    "1000X": "X",
    "1000LUNC": "LUNC",
}

# Cache for static slug mapping
_SLUG_MAP: dict[str, dict[str, Any]] | None = None


@dataclass(frozen=True)
class CoinMarketCapData:
    """Market metadata and metrics from CoinMarketCap."""

    symbol: str
    clean_symbol: str
    name: str
    slug: str
    market_cap_usd: float | None
    price_usd: float | None
    cmc_rank: int | None
    cmc_url: str
    fdv_usd: float | None = None
    circulating_supply: float | None = None


def symbol_price_multiplier(symbol: str) -> float:
    """Return the Futures contract unit multiplier (e.g. 1000 for 1000PEPEUSDT)."""
    s = str(symbol or "").upper().strip()
    for settlement in _SETTLEMENTS:
        if s.endswith(settlement):
            s = s[: -len(settlement)]
            break
    if s.startswith("1M") and s in _SYMBOL_ALIASES:
        return 1_000_000.0
    for mult in _MULTIPLIERS:
        if s.startswith(mult):
            return float(mult)
    return 1.0


def _price_matches_reference(
    candidate_price: float | None,
    unit_ref_price: float | None,
    max_ratio: float = 2.0,
) -> bool:
    """Verify candidate token price matches Binance Futures unit price within bounds."""
    if unit_ref_price is None or unit_ref_price <= 0:
        return True
    if candidate_price is None or candidate_price <= 0:
        return False
    hi = max(candidate_price, unit_ref_price)
    lo = min(candidate_price, unit_ref_price)
    return (hi / lo) <= max_ratio


def clean_symbol(symbol: str) -> str:
    """Normalize exchange symbol to standard CMC ticker."""
    s = str(symbol or "").upper().strip()
    for settlement in _SETTLEMENTS:
        if s.endswith(settlement):
            s = s[: -len(settlement)]
            break
    for mult in _MULTIPLIERS:
        if s.startswith(mult):
            s = s[len(mult) :]
            break
    return _SYMBOL_ALIASES.get(s, s)


def _load_slug_map() -> dict[str, dict[str, Any]]:
    """Load local pre-generated slug mapping file with fallback."""
    global _SLUG_MAP
    if _SLUG_MAP is not None:
        return _SLUG_MAP

    map_path = Path(__file__).resolve().parent.parent / "cmc_slug_map.json"
    if not map_path.exists():
        # Look in src/dao_vang/data/cmc_slug_map.json
        map_path = Path(__file__).resolve().parent.parent.parent / "dao_vang" / "data" / "cmc_slug_map.json"
    if map_path.exists():
        try:
            with open(map_path, "r", encoding="utf-8") as f:
                _SLUG_MAP = json.load(f)
                return _SLUG_MAP
        except Exception as exc:
            logger.warning("cmc_slug_map_load_failed", error=str(exc))

    _SLUG_MAP = {}
    return _SLUG_MAP


def resolve_token_meta(symbol: str) -> dict[str, Any]:
    """Resolve token name, slug, and CoinMarketCap URL offline or from cache."""
    s = str(symbol or "").upper().strip()
    slug_map = _load_slug_map()

    # 1. Exact match (e.g. CVCUSDT or CVC)
    if s in slug_map:
        return dict(slug_map[s])

    # 2. Cleaned symbol match
    cleaned = clean_symbol(s)
    if cleaned in slug_map:
        return dict(slug_map[cleaned])

    # 3. Fallback: standard lowercase slug
    slug = cleaned.lower()
    return {
        "slug": slug,
        "name": cleaned,
        "cmc_url": f"https://coinmarketcap.com/currencies/{slug}/",
        "rank": None,
        "id": None,
    }


def _select_best_token(
    tokens: list[dict[str, Any]],
    unit_ref_price: float | None = None,
) -> dict[str, Any] | None:
    """Select the best matching token among multiple CMC results (price-verified when ref given)."""
    if not tokens:
        return None

    filtered = tokens
    if unit_ref_price is not None and unit_ref_price > 0:
        matched: list[dict[str, Any]] = []
        for it in tokens:
            quote_usd = (
                it.get("quote", {}).get("USD", {})
                if isinstance(it.get("quote"), dict)
                else {}
            )
            raw_px = quote_usd.get("price")
            try:
                cand_px = float(raw_px) if raw_px is not None else None
            except (TypeError, ValueError):
                cand_px = None
            if _price_matches_reference(cand_px, unit_ref_price):
                matched.append(it)
        if not matched:
            return None
        filtered = matched

    def _rank_key(it: dict[str, Any]) -> tuple[int, bool, float, int, float]:
        active = 1 if it.get("is_active") == 1 else 0
        quote_usd = it.get("quote", {}).get("USD", {}) if isinstance(it.get("quote"), dict) else {}
        mcap = float(quote_usd.get("market_cap") or 0.0)
        cmc_rank = it.get("cmc_rank")
        rank_score = -cmc_rank if cmc_rank is not None else -999999999
        closeness = 0.0
        if unit_ref_price is not None and unit_ref_price > 0:
            try:
                px = float(quote_usd.get("price") or 0.0)
                if px > 0:
                    closeness = -abs(px - unit_ref_price) / unit_ref_price
            except (TypeError, ValueError):
                closeness = -999.0
        return (active, mcap > 0, closeness, rank_score, mcap)

    return max(filtered, key=_rank_key)


def _extract_cmc_data(
    orig_symbol: str,
    cleaned: str,
    best: dict[str, Any],
) -> CoinMarketCapData:
    slug = best.get("slug") or cleaned.lower()
    quote_usd = best.get("quote", {}).get("USD", {}) if isinstance(best.get("quote"), dict) else {}
    mcap = quote_usd.get("market_cap")
    mcap_usd = float(mcap) if mcap is not None and float(mcap) > 0 else None
    fdv = quote_usd.get("fully_diluted_market_cap")
    fdv_usd = float(fdv) if fdv is not None and float(fdv) > 0 else None
    circ = best.get("circulating_supply")
    circ_supply = float(circ) if circ is not None and float(circ) > 0 else None
    price = quote_usd.get("price")
    price_usd = float(price) if price is not None and float(price) > 0 else None
    return CoinMarketCapData(
        symbol=orig_symbol,
        clean_symbol=cleaned,
        name=best.get("name") or cleaned,
        slug=slug,
        market_cap_usd=mcap_usd,
        price_usd=price_usd,
        cmc_rank=best.get("cmc_rank"),
        cmc_url=f"https://coinmarketcap.com/currencies/{slug}/",
        fdv_usd=fdv_usd,
        circulating_supply=circ_supply,
    )


def fetch_market_data(
    symbol: str,
    config: Any = None,
    *,
    reference_price: float | None = None,
) -> CoinMarketCapData | None:
    """Fetch market data for a symbol from Binance CMC endpoint."""
    cleaned = clean_symbol(symbol)
    if not cleaned:
        return None

    base_url = getattr(config, "base_url", _DEFAULT_BASE_URL) if config else _DEFAULT_BASE_URL
    timeout = getattr(config, "timeout_seconds", _DEFAULT_TIMEOUT_SECONDS) if config else _DEFAULT_TIMEOUT_SECONDS

    url = f"{base_url.rstrip('/')}{_PROMO_QUOTES_PATH}"
    params = {"symbol": cleaned}
    headers = {
        "User-Agent": _USER_AGENT,
        "Accept": "application/json",
    }

    try:
        with httpx.Client(timeout=timeout, headers=headers) as client:
            resp = client.get(url, params=params)
            resp.raise_for_status()
            payload = resp.json()
    except Exception as exc:
        logger.warning("cmc_quotes_fetch_failed", symbol=symbol, error=str(exc))
        meta = resolve_token_meta(symbol)
        slug = meta.get("slug") or cleaned.lower()
        return CoinMarketCapData(
            symbol=symbol,
            clean_symbol=cleaned,
            name=meta.get("name") or cleaned,
            slug=slug,
            market_cap_usd=None,
            price_usd=None,
            cmc_rank=meta.get("rank"),
            cmc_url=meta.get("cmc_url") or f"https://coinmarketcap.com/currencies/{slug}/",
        )

    body_data = payload.get("data", {}).get("body", {}).get("data", {})
    tokens = body_data.get(cleaned, [])
    unit_ref = (
        reference_price / symbol_price_multiplier(symbol)
        if reference_price is not None and reference_price > 0
        else None
    )
    best = _select_best_token(tokens, unit_ref_price=unit_ref)

    if not best:
        meta = resolve_token_meta(symbol)
        slug = meta.get("slug") or cleaned.lower()
        return CoinMarketCapData(
            symbol=symbol,
            clean_symbol=cleaned,
            name=meta.get("name") or cleaned,
            slug=slug,
            market_cap_usd=None,
            price_usd=None,
            cmc_rank=meta.get("rank"),
            cmc_url=meta.get("cmc_url") or f"https://coinmarketcap.com/currencies/{slug}/",
        )

    return _extract_cmc_data(symbol, cleaned, best)


def batch_fetch_market_data(
    symbols: list[str],
    config: Any = None,
    chunk_size: int = 30,
    *,
    reference_prices: dict[str, float] | None = None,
) -> dict[str, CoinMarketCapData]:
    """Fetch market data for multiple symbols in batch (price-verified when reference_prices supplied)."""
    if not symbols:
        return {}

    base_url = getattr(config, "base_url", _DEFAULT_BASE_URL) if config else _DEFAULT_BASE_URL
    timeout = getattr(config, "timeout_seconds", _DEFAULT_TIMEOUT_SECONDS) if config else _DEFAULT_TIMEOUT_SECONDS
    ref_map = {str(k).upper(): float(v) for k, v in (reference_prices or {}).items() if v and float(v) > 0}

    cleaned_to_orig: dict[str, list[str]] = {}
    for s in symbols:
        c = clean_symbol(s)
        if c:
            cleaned_to_orig.setdefault(c, []).append(s)

    unique_cleaned = list(cleaned_to_orig.keys())
    results: dict[str, CoinMarketCapData] = {}
    url = f"{base_url.rstrip('/')}{_PROMO_QUOTES_PATH}"
    headers = {
        "User-Agent": _USER_AGENT,
        "Accept": "application/json",
    }

    with httpx.Client(timeout=timeout, headers=headers) as client:
        for i in range(0, len(unique_cleaned), chunk_size):
            chunk = unique_cleaned[i : i + chunk_size]
            query_str = ",".join(chunk)
            try:
                resp = client.get(url, params={"symbol": query_str})
                resp.raise_for_status()
                payload = resp.json()
                body_data = payload.get("data", {}).get("body", {}).get("data", {})
            except Exception as exc:
                logger.warning("cmc_batch_quotes_failed", chunk=chunk, error=str(exc))
                body_data = {}

            for clean_sym in chunk:
                orig_symbols = cleaned_to_orig.get(clean_sym, [])
                tokens = body_data.get(clean_sym, [])
                for orig in orig_symbols:
                    raw_ref = ref_map.get(orig.upper())
                    unit_ref = (
                        raw_ref / symbol_price_multiplier(orig)
                        if raw_ref is not None and raw_ref > 0
                        else None
                    )
                    best = _select_best_token(tokens, unit_ref_price=unit_ref)
                    if best:
                        data = _extract_cmc_data(orig, clean_sym, best)
                    else:
                        meta = resolve_token_meta(orig)
                        slug = meta.get("slug") or clean_sym.lower()
                        data = CoinMarketCapData(
                            symbol=orig,
                            clean_symbol=clean_sym,
                            name=meta.get("name") or clean_sym,
                            slug=slug,
                            market_cap_usd=None,
                            price_usd=None,
                            cmc_rank=meta.get("rank"),
                            cmc_url=meta.get("cmc_url") or f"https://coinmarketcap.com/currencies/{slug}/",
                        )
                    results[orig] = data

    return results


def fetch_market_cap(
    symbol: str,
    config: Any = None,
    *,
    reference_price: float | None = None,
) -> float | None:
    """Fetch market cap in USD for a token."""
    data = fetch_market_data(symbol, config, reference_price=reference_price)
    return data.market_cap_usd if data else None
