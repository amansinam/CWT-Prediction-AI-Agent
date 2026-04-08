"""
tests/test_agents.py
Unit tests for CrowdWisdomTrading agents.
Uses mock data so no real API keys are needed.
Run: pytest tests/ -v
"""
import asyncio
import json
import pytest
import pytest_asyncio

# ── Fixtures ──────────────────────────────────────────────────────────────────

@pytest.fixture
def mock_traders():
    return [
        {
            "address": "0xAAA000",
            "platform": "polymarket",
            "win_rate": 0.68,
            "roi": 0.35,
            "trade_count": 120,
            "score": 0.71,
            "market_titles": ["Trump wins 2024", "Senate Democrats"],
        },
        {
            "address": "0xBBB000",
            "platform": "polymarket",
            "win_rate": 0.61,
            "roi": 0.20,
            "trade_count": 85,
            "score": 0.60,
            "market_titles": ["Lakers NBA Finals", "Celtics championship"],
        },
        {
            "trader_id": "kalshi_001",
            "platform": "kalshi",
            "estimated_volume": 30000.0,
            "active_niches": ["Finance", "Politics"],
            "score": 0.75,
        },
    ]


# ── Scoring tests ─────────────────────────────────────────────────────────────

def test_polymarket_score_trader():
    from tools.polymarket_tools import score_trader
    trades = [
        {"price": "0.75", "size": "100"},
        {"price": "0.80", "size": "200"},
        {"price": "0.30", "size": "150"},  # loss
    ]
    result = score_trader(trades)
    assert result["trade_count"] == 3
    assert 0 <= result["win_rate"] <= 1
    assert "score" in result


def test_polymarket_score_empty():
    from tools.polymarket_tools import score_trader
    result = score_trader([])
    assert result["score"] == 0.0
    assert result["trade_count"] == 0


def test_kalshi_score_trader():
    from tools.kalshi_tools import score_kalshi_trader
    trades = [
        {"yes_price": 70, "count": 50},  # bullish
        {"yes_price": 80, "count": 30},  # bullish
        {"yes_price": 30, "count": 20},  # bearish
    ]
    result = score_kalshi_trader(trades)
    assert result["trade_count"] == 3
    assert 0 <= result["win_rate"] <= 1


def test_kalshi_niche_detection():
    from tools.kalshi_tools import detect_kalshi_niche
    assert detect_kalshi_niche("KXNBA-25FINAL-CLE") == "NBA"
    assert detect_kalshi_niche("KXBTC-25DEC-B100000") == "Crypto"
    assert detect_kalshi_niche("KXFED-25DEC-CUT") == "Finance"
    assert detect_kalshi_niche("KXWX-25HUR-A") == "Weather"
    assert detect_kalshi_niche("UNKNOWN-TICKER") == "Other"


# ── RAG store tests ───────────────────────────────────────────────────────────

def test_rag_store_add_and_search(tmp_path):
    from rag.store import RAGStore
    store = RAGStore(path=str(tmp_path / "rag.json"))

    store.add({"title": "NBA Finals prediction", "snippet": "Celtics favored", "niche": "NBA"})
    store.add({"title": "Bitcoin price outlook", "snippet": "BTC above 100k", "niche": "Crypto"})
    store.add({"title": "Fed rate decision", "snippet": "Rate cut expected", "niche": "Finance"})

    assert len(store) == 3

    results = store.search("NBA basketball celtics")
    assert len(results) >= 1
    assert "NBA" in results[0].get("niche", "")


def test_rag_store_niche_filter(tmp_path):
    from rag.store import RAGStore
    store = RAGStore(path=str(tmp_path / "rag.json"))
    store.add({"title": "NBA doc", "niche": "NBA", "snippet": "x"})
    store.add({"title": "Crypto doc", "niche": "Crypto", "snippet": "x"})

    nba_docs = store.search_by_niche("NBA")
    assert len(nba_docs) == 1


def test_rag_store_persistence(tmp_path):
    from rag.store import RAGStore
    path = str(tmp_path / "rag.json")
    s1 = RAGStore(path=path)
    s1.add({"title": "test", "snippet": "data", "niche": "Test"})
    s1.save()

    s2 = RAGStore(path=path)
    assert len(s2) == 1


# ── Niche mapping tests ───────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_niche_keyword_classification():
    """Test keyword-based niche classification (no LLM required)."""
    from unittest.mock import AsyncMock, MagicMock
    from agents.niche_agent import NicheMappingAgent

    mock_llm = MagicMock()
    agent = NicheMappingAgent(mock_llm)

    result = await agent._tool_classify_keywords(
        trader_id="test_trader",
        market_titles=["Lakers NBA championship 2025", "Celtics Finals 2025"],
    )
    assert result["primary_niche"] == "NBA"
    assert result["niche_confidence"] > 0.5


@pytest.mark.asyncio
async def test_niche_mapping_with_existing_niches(mock_traders):
    """Traders that already have active_niches should pass through cleanly."""
    from unittest.mock import MagicMock
    from agents.niche_agent import NicheMappingAgent

    mock_llm = MagicMock()
    agent = NicheMappingAgent(mock_llm)

    kalshi_trader = mock_traders[2]  # has active_niches
    enriched = await agent.map_traders([kalshi_trader])
    assert enriched[0]["primary_niche"] == "Finance"  # first in active_niches list


# ── Chat agent tests ──────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_chat_agent_filter_by_niche(mock_traders, tmp_path):
    from unittest.mock import MagicMock
    from rag.store import RAGStore
    from agents.chat_agent import ChatAgent

    rag = RAGStore(path=str(tmp_path / "rag.json"))
    mock_llm = MagicMock()
    agent = ChatAgent(mock_llm, rag, mock_traders)

    # Add niche fields to traders
    mock_traders[0]["primary_niche"] = "Politics"
    mock_traders[0]["all_niches"] = ["Politics"]
    mock_traders[1]["primary_niche"] = "NBA"
    mock_traders[1]["all_niches"] = ["NBA"]

    results = await agent._tool_get_traders(niche="NBA", top_n=5)
    assert all("NBA" in t.get("all_niches", []) for t in results)


@pytest.mark.asyncio
async def test_chat_agent_get_top_traders(mock_traders, tmp_path):
    from unittest.mock import MagicMock
    from rag.store import RAGStore
    from agents.chat_agent import ChatAgent

    rag = RAGStore(path=str(tmp_path / "rag.json"))
    mock_llm = MagicMock()
    agent = ChatAgent(mock_llm, rag, mock_traders)

    results = await agent._tool_get_traders(min_score=0.65, top_n=10)
    assert all(t["score"] >= 0.65 for t in results)
    # Should be sorted descending by score
    scores = [t["score"] for t in results]
    assert scores == sorted(scores, reverse=True)


# ── Pipeline parsing tests ────────────────────────────────────────────────────

def test_parse_traders_from_llm_text():
    from agents.polymarket_agent import _parse_traders
    text = """Here are the top traders I found:
```json
[
  {"address": "0xABC", "win_rate": 0.65, "roi": 0.3, "trade_count": 50, "score": 0.68},
  {"address": "0xDEF", "win_rate": 0.55, "roi": 0.1, "trade_count": 30, "score": 0.52}
]
```
These traders show consistent performance."""
    traders = _parse_traders(text, "polymarket")
    assert len(traders) == 2
    assert traders[0]["platform"] == "polymarket"
    assert traders[0]["win_rate"] == 0.65


def test_parse_traders_fallback():
    from agents.polymarket_agent import _parse_traders
    # Invalid JSON should return mock data
    traders = _parse_traders("No JSON here, sorry!", "polymarket")
    assert len(traders) > 0
    assert all(t["platform"] == "polymarket" for t in traders)
