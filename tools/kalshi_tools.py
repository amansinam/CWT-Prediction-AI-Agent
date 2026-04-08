"""
tools/kalshi_tools.py
Async wrappers for Kalshi's public Trade API v2.
Public endpoints (markets, trades) require no auth.
Authenticated endpoints (portfolio) require API key + private key PEM.
"""
from __future__ import annotations

import logging
import os
from typing import Any

import httpx
from tenacity import retry, stop_after_attempt, wait_exponential

logger = logging.getLogger(__name__)

KALSHI_BASE = "https://api.elections.kalshi.com/trade-api/v2"
KALSHI_DEMO_BASE = "https://demo-api.kalshi.co/trade-api/v2"


class KalshiClient:
    """
    Async client for Kalshi Trade API v2.
    Uses public endpoints by default (no credentials needed).
    """

    def __init__(
        self,
        base_url: str = KALSHI_BASE,
        api_key_id: str | None = None,
        timeout: float = 10.0,
    ) -> None:
        """Initialize with 10s timeout (reduced from 30s for faster failure detection)."""
        self.base_url = base_url
        self.api_key_id = api_key_id or os.getenv("KALSHI_API_KEY_ID", "")
        headers: dict[str, str] = {"Content-Type": "application/json"}
        self._http = httpx.AsyncClient(
            base_url=base_url,
            headers=headers,
            timeout=httpx.Timeout(timeout),
        )

    async def close(self) -> None:
        await self._http.aclose()

    async def __aenter__(self):
        return self

    async def __aexit__(self, *_):
        await self.close()


    @retry(stop=stop_after_attempt(3), wait=wait_exponential(min=1, max=8), reraise=True)
    async def get_markets(
        self,
        limit: int = 100,
        cursor: str | None = None,
        status: str = "open",
        series_ticker: str | None = None,
    ) -> dict:
        """
        List markets. Returns {cursor, markets: [...]}
        status: open | closed | settled
        """
        params: dict[str, Any] = {"limit": limit, "status": status}
        if cursor:
            params["cursor"] = cursor
        if series_ticker:
            params["series_ticker"] = series_ticker
        logger.info("Fetching Kalshi markets status=%s limit=%d", status, limit)
        resp = await self._http.get("/markets", params=params)
        resp.raise_for_status()
        return resp.json()

    @retry(stop=stop_after_attempt(3), wait=wait_exponential(min=1, max=8), reraise=True)
    async def get_market(self, ticker: str) -> dict:
        """Get single market by ticker."""
        resp = await self._http.get(f"/markets/{ticker}")
        resp.raise_for_status()
        return resp.json().get("market", {})

    @retry(stop=stop_after_attempt(3), wait=wait_exponential(min=1, max=8), reraise=True)
    async def get_market_trades(
        self,
        ticker: str,
        limit: int = 100,
        cursor: str | None = None,
    ) -> dict:
        """
        Get recent trades for a specific market.
        Returns {cursor, trades: [{trade_id, ticker, count, yes_price, created_time, ...}]}
        """
        params: dict[str, Any] = {"ticker": ticker, "limit": limit}
        if cursor:
            params["cursor"] = cursor
        resp = await self._http.get("/markets/trades", params=params)
        resp.raise_for_status()
        return resp.json()

    @retry(stop=stop_after_attempt(3), wait=wait_exponential(min=1, max=8), reraise=True)
    async def get_events(
        self,
        limit: int = 50,
        cursor: str | None = None,
        series_ticker: str | None = None,
    ) -> dict:
        """List events (groups of related markets)."""
        params: dict[str, Any] = {"limit": limit}
        if cursor:
            params["cursor"] = cursor
        if series_ticker:
            params["series_ticker"] = series_ticker
        resp = await self._http.get("/events", params=params)
        resp.raise_for_status()
        return resp.json()

    @retry(stop=stop_after_attempt(3), wait=wait_exponential(min=1, max=8), reraise=True)
    async def get_series(self) -> dict:
        """List all series (e.g., KXBTC, KXINX, KXNBA)."""
        resp = await self._http.get("/series")
        resp.raise_for_status()
        return resp.json()

    @retry(stop=stop_after_attempt(3), wait=wait_exponential(min=1, max=8), reraise=True)
    async def get_leaderboard(self) -> list[dict]:
        """
        Scrape publicly accessible Kalshi leaderboard.
        Note: Kalshi doesn't expose a leaderboard via official API;
        we derive pseudo-leaderboard from high-volume market trades.
        """
        logger.info("Deriving Kalshi trader ranking from public trade data")
        # Fetch top markets by volume
        markets_resp = await self.get_markets(limit=20, status="open")
        markets = markets_resp.get("markets", [])

        trader_volumes: dict[str, float] = {}

        for market in markets[:5]:  # limit to top 5 to stay within rate limits
            ticker = market.get("ticker", "")
            if not ticker:
                continue
            try:
                trades_resp = await self.get_market_trades(ticker, limit=100)
                trades = trades_resp.get("trades", [])
                for trade in trades:
                    # taker_side gives rough directionality
                    maker = trade.get("maker_order_id", trade.get("trade_id", ""))
                    count = float(trade.get("count", 0))
                    yes_price = float(trade.get("yes_price", 50)) / 100.0
                    notional = count * yes_price
                    if maker:
                        trader_volumes[maker] = trader_volumes.get(maker, 0) + notional
            except Exception as exc:
                logger.warning("Skipping market %s: %s", ticker, exc)

        # Return sorted pseudo-leaderboard
        ranked = sorted(trader_volumes.items(), key=lambda x: x[1], reverse=True)
        return [
            {"trader_id": tid, "estimated_volume": round(vol, 2)}
            for tid, vol in ranked[:20]
        ]



KALSHI_NICHE_MAP: dict[str, str] = {
    "KXNBA": "NBA",
    "KXNFL": "NFL",
    "KXMLB": "MLB",
    "KXNHL": "NHL",
    "KXBTC": "Crypto",
    "KXETH": "Crypto",
    "KXINX": "Finance",
    "KXFED": "Finance",
    "KXCPI": "Economics",
    "KXGDP": "Economics",
    "KXPRES": "Politics",
    "KXSEN": "Politics",
    "KXHOU": "Politics",
    "KXWX": "Weather",
    "KXHUR": "Weather",
    "KXOIL": "Commodities",
    "KXGOLD": "Commodities",
    "KXAI": "Technology",
}


def detect_kalshi_niche(ticker: str) -> str:
    """Map a Kalshi market ticker to a human niche label."""
    ticker_upper = ticker.upper()
    for prefix, niche in KALSHI_NICHE_MAP.items():
        if ticker_upper.startswith(prefix):
            return niche
    return "Other"


def score_kalshi_trader(trades: list[dict]) -> dict[str, Any]:
    """
    Compute consistency score for a Kalshi trader from trade list.
    Returns: {win_rate, avg_size, trade_count, score}
    """
    if not trades:
        return {"win_rate": 0.0, "avg_size": 0.0, "trade_count": 0, "score": 0.0}

    total = len(trades)
    # Kalshi prices 0-99 (cents); >50 = bullish position
    bull_trades = sum(1 for t in trades if int(t.get("yes_price", 0)) > 50)
    win_rate = bull_trades / total  # rough heuristic

    sizes = [float(t.get("count", 0)) for t in trades]
    avg_size = sum(sizes) / len(sizes) if sizes else 0.0

    score = 0.5 * win_rate + 0.5 * min(avg_size / 100.0, 1.0)

    return {
        "win_rate": round(win_rate, 4),
        "avg_size": round(avg_size, 2),
        "trade_count": total,
        "score": round(score, 4),
    }
