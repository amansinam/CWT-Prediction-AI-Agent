"""
tools/polymarket_tools.py
Async wrappers for Polymarket's public Data & Gamma APIs.
No authentication required for read operations.
"""
from __future__ import annotations

import logging
from typing import Any

import httpx
from tenacity import retry, stop_after_attempt, wait_exponential

logger = logging.getLogger(__name__)

DATA_API = "https://data-api.polymarket.com"
GAMMA_API = "https://gamma-api.polymarket.com"

# Minimum win-rate threshold for "consistent" trader classification
MIN_WIN_RATE = 0.55
MIN_TRADES = 10


class PolymarketClient:
    """Async client for Polymarket public APIs with retry and timeout handling."""

    def __init__(self, timeout: float = 10.0) -> None:
        """Initialize with 10s timeout (reduced from 30s to handle network failures faster)."""
        self._http = httpx.AsyncClient(
            timeout=httpx.Timeout(timeout),
        )

    async def close(self) -> None:
        await self._http.aclose()

    async def __aenter__(self):
        return self

    async def __aexit__(self, *_):
        await self.close()


    @retry(stop=stop_after_attempt(3), wait=wait_exponential(min=1, max=8), reraise=True)
    async def get_leaderboard(
        self, limit: int = 50, offset: int = 0
    ) -> list[dict]:
        """
        Fetch trader leaderboard from Polymarket.
        Returns list of {address, profit, volume, win_rate, ...}
        """
        url = f"{DATA_API}/leaderboard"
        params = {"limit": limit, "offset": offset}
        logger.info("Fetching Polymarket leaderboard limit=%d", limit)
        resp = await self._http.get(url, params=params)
        resp.raise_for_status()
        data = resp.json()
        # API may return list or {data: [...]}
        return data if isinstance(data, list) else data.get("data", [])


    @retry(stop=stop_after_attempt(3), wait=wait_exponential(min=1, max=8), reraise=True)
    async def get_wallet_trades(
        self, address: str, limit: int = 200
    ) -> list[dict]:
        """Fetch trade history for a specific proxy wallet."""
        url = f"{DATA_API}/trades"
        params = {"maker": address, "limit": limit}
        logger.info("Fetching trades for wallet=%s", address[:10] + "...")
        resp = await self._http.get(url, params=params)
        resp.raise_for_status()
        data = resp.json()
        return data if isinstance(data, list) else data.get("data", [])

    @retry(stop=stop_after_attempt(3), wait=wait_exponential(min=1, max=8), reraise=True)
    async def get_wallet_positions(self, address: str) -> list[dict]:
        """Fetch current open positions for a wallet."""
        url = f"{DATA_API}/positions"
        params = {"user": address}
        resp = await self._http.get(url, params=params)
        resp.raise_for_status()
        data = resp.json()
        return data if isinstance(data, list) else data.get("data", [])


    @retry(stop=stop_after_attempt(3), wait=wait_exponential(min=1, max=8), reraise=True)
    async def get_markets(
        self,
        limit: int = 100,
        active: bool = True,
        tag_slug: str | None = None,
    ) -> list[dict]:
        """Fetch markets from Gamma API with optional tag filter."""
        url = f"{GAMMA_API}/markets"
        params: dict[str, Any] = {"limit": limit, "active": str(active).lower()}
        if tag_slug:
            params["tag_slug"] = tag_slug
        resp = await self._http.get(url, params=params)
        resp.raise_for_status()
        data = resp.json()
        return data if isinstance(data, list) else data.get("markets", [])

    @retry(stop=stop_after_attempt(3), wait=wait_exponential(min=1, max=8), reraise=True)
    async def get_market_by_id(self, market_id: str) -> dict:
        """Fetch single market metadata."""
        url = f"{GAMMA_API}/markets/{market_id}"
        resp = await self._http.get(url)
        resp.raise_for_status()
        return resp.json()



def score_trader(trades: list[dict]) -> dict[str, Any]:
    """
    Compute basic consistency score from trade history.
    Returns: {win_rate, roi, trade_count, score}
    """
    if not trades:
        return {"win_rate": 0.0, "roi": 0.0, "trade_count": 0, "score": 0.0}

    wins = sum(1 for t in trades if float(t.get("price", 0)) > 0.5)
    total = len(trades)
    win_rate = wins / total if total > 0 else 0.0

    total_in = sum(float(t.get("size", 0)) * float(t.get("price", 0)) for t in trades)
    total_out = sum(float(t.get("size", 0)) for t in trades)
    roi = (total_out - total_in) / total_in if total_in > 0 else 0.0

    # Composite score: 60% win_rate + 40% roi (capped)
    roi_norm = min(max(roi, -1.0), 2.0) / 2.0  # normalize [-1,2] → [-0.5,1]
    score = 0.6 * win_rate + 0.4 * roi_norm

    return {
        "win_rate": round(win_rate, 4),
        "roi": round(roi, 4),
        "trade_count": total,
        "score": round(score, 4),
    }
