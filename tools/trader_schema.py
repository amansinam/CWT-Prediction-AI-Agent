"""
tools/trader_schema.py
Standardized trader schema and validation for both Polymarket and Kalshi.
Ensures consistent trader structure across all agents.
"""
from __future__ import annotations

from dataclasses import dataclass, field, asdict
from typing import Literal

ALLOWED_NICHES = {"Sports", "Politics", "Crypto", "Finance", "Weather"}


@dataclass
class Trader:
    """Standardized trader object for both platforms."""
    
    id: str                                    # wallet_id or trader_id
    platform: Literal["polymarket", "kalshi"]  # Source platform
    win_rate: float                            # 0.0-1.0
    total_trades: int                          # Number of trades
    score: float                               # 0.0-1.0 consistency score
    primary_niche: str = "Other"               # Single primary niche
    source: Literal["real", "fallback"] = "real"  # Whether from API or fallback
    additional_niches: list[str] = field(default_factory=list)  # Other possible niches
    
    def __post_init__(self):
        """Validate trader data."""
        if not isinstance(self.win_rate, (int, float)) or not (0 <= self.win_rate <= 1):
            self.win_rate = 0.5
        if not isinstance(self.score, (int, float)) or not (0 <= self.score <= 1):
            self.score = 0.5
        if self.total_trades < 0:
            self.total_trades = 0
        # Ensure primary_niche is in allowed list or "Other"
        if self.primary_niche not in ALLOWED_NICHES and self.primary_niche != "Other":
            self.primary_niche = "Other"
    
    def to_dict(self) -> dict:
        """Convert to dictionary for JSON serialization."""
        return asdict(self)
    
    @classmethod
    def from_dict(cls, data: dict) -> Trader:
        """Create from dictionary, filling in defaults."""
        return cls(
            id=data.get("id", data.get("address", data.get("trader_id", "unknown"))),
            platform=data.get("platform", "polymarket"),
            win_rate=float(data.get("win_rate", 0.5)),
            total_trades=int(data.get("total_trades", data.get("trade_count", 0))),
            score=float(data.get("score", 0.5)),
            primary_niche=data.get("primary_niche", "Other"),
            source=data.get("source", "real"),
            additional_niches=data.get("additional_niches", []),
        )


def normalize_trader(data: dict) -> Trader:
    """Convert any trader-like dict to standardized Trader object."""
    return Trader.from_dict(data)


def normalize_traders(data: list[dict]) -> list[Trader]:
    """Normalize a list of traders."""
    return [normalize_trader(t) for t in data]
