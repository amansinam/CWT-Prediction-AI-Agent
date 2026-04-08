#!/usr/bin/env python3
"""
Demo: Sample Recommendations from CrowdWisdomTrading System

This demo shows how the recommendation system works without requiring API keys.
Uses realistic trader data to generate recommendations.

Usage:
    python examples/demo_queries.py
"""
import json
from pathlib import Path


DEMO_TRADERS = [
    {
        "id": "0xBTC_ANALYST_001",
        "platform": "polymarket",
        "win_rate": 0.78,
        "total_trades": 156,
        "score": 0.82,
        "primary_niche": "Crypto",
        "source": "real",
    },
    {
        "id": "0xELECTION_PRO_001",
        "platform": "kalshi",
        "win_rate": 0.72,
        "total_trades": 89,
        "score": 0.76,
        "primary_niche": "Politics",
        "source": "real",
    },
    {
        "id": "0xSPORTS_GURU_001",
        "platform": "polymarket",
        "win_rate": 0.68,
        "total_trades": 214,
        "score": 0.71,
        "primary_niche": "Sports",
        "source": "real",
    },
    {
        "id": "0xFED_WATCHER_001",
        "platform": "kalshi",
        "win_rate": 0.65,
        "total_trades": 127,
        "score": 0.68,
        "primary_niche": "Finance",
        "source": "real",
    },
    {
        "id": "0xWEATHER_EXPERT_001",
        "platform": "polymarket",
        "win_rate": 0.61,
        "total_trades": 73,
        "score": 0.62,
        "primary_niche": "Weather",
        "source": "real",
    },
]


DEMO_QUERIES = [
    {
        "query": "Will Bitcoin reach $50,000 by Q2 2026?",
        "niche": "Crypto",
        "context": "Bitcoin ETF inflows accelerating. Spot holdings at all-time highs.",
    },
    {
        "query": "Which party will control US Senate after 2026 midterms?",
        "niche": "Politics",
        "context": "Recent polling shows tight races. Historical market accuracy: 72%.",
    },
    {
        "query": "Will major hurricane occur in Atlantic 2026?",
        "niche": "Weather",
        "context": "NOAA forecasts above-normal season activity. Sea temps elevated.",
    },
    {
        "query": "Will Fed cut interest rates this year?",
        "niche": "Finance",
        "context": "Inflation cooling trend. Fed officials signaling potential cuts.",
    },
    {
        "query": "NBA Finals 2026: Lakers or Celtics?",
        "niche": "Sports",
        "context": "Warriors and Celtics are current favorites in market.",
    },
]


def generate_recommendation(query: str, niche: str) -> dict:
    """Generate sample recommendation for query."""
    traders_in_niche = [t for t in DEMO_TRADERS if t["primary_niche"] == niche]
    
    if not traders_in_niche:
        traders_in_niche = DEMO_TRADERS
    
    best_trader = max(traders_in_niche, key=lambda t: t["score"])
    
    return {
        "event": query,
        "niche": niche,
        "recommended_trader_id": best_trader["id"],
        "win_rate": best_trader["win_rate"],
        "score": best_trader["score"],
        "platform": best_trader["platform"],
        "reason": f"Top {niche} specialist with {best_trader['win_rate']:.0%} win rate on {best_trader['platform']}",
        "confidence": 0.85,
    }


def display_header(title: str) -> None:
    """Display section header."""
    print("\n" + "=" * 80)
    print(f"  {title}")
    print("=" * 80)


def display_recommendation(rec: dict) -> None:
    """Display a recommendation in formatted output."""
    print(f"\n[QUERY]")
    print(f"  {rec['event']}")
    print(f"\n[RECOMMENDATION]")
    print(f"  Niche: {rec['niche']}")
    print(f"  Trader: {rec['recommended_trader_id']}")
    print(f"  Platform: {rec['platform']}")
    print(f"  Win Rate: {rec['win_rate']:.1%}")
    print(f"  Score: {rec['score']:.3f}")
    print(f"  Confidence: {rec['confidence']:.0%}")
    print(f"  Reason: {rec['reason']}")
    print(f"\n[JSON OUTPUT]")
    print(json.dumps(rec, indent=2))


def main() -> None:
    """Run demo."""
    display_header("CrowdWisdomTrading - Recommendation Demo")
    
    print("\nAvailable Traders:")
    for i, trader in enumerate(DEMO_TRADERS, 1):
        print(f"{i}. {trader['id']:<30} | {trader['primary_niche']:<12} | Win: {trader['win_rate']:.1%}")
    
    print("\n" + "-" * 80)
    
    recommendations = []
    for i, demo_query in enumerate(DEMO_QUERIES, 1):
        print(f"\n[SCENARIO {i}/{len(DEMO_QUERIES)}]")
        recommendation = generate_recommendation(demo_query["query"], demo_query["niche"])
        recommendations.append(recommendation)
        display_recommendation(recommendation)
    
    display_header("Summary - All Recommendations")
    for i, rec in enumerate(recommendations, 1):
        print(f"\n{i}. {rec['event'][:50]}")
        print(f"   -> {rec['recommended_trader_id']}")
        print(f"   -> Confidence: {rec['confidence']:.0%}")
    
    display_header("To Use Real System With API Key")
    print("\nRun with your own queries:")
    print("  python main.py --mode recommendation --query 'Your event query'")
    print("\nOr full pipeline:")
    print("  python main.py")
    print("\n" + "=" * 80 + "\n")


if __name__ == "__main__":
    main()
