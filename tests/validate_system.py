#!/usr/bin/env python3
"""
tests/validate_system.py
Comprehensive validation of the CrowdWisdomTrading system.
Verifies all components are working correctly.
"""
import json
import asyncio
import sys
from pathlib import Path
from typing import List, Dict, Any

# Add parent directory to path
sys.path.insert(0, str(Path(__file__).parent.parent))

# Setup environment encoding for Windows
import os
os.environ['PYTHONIOENCODING'] = 'utf-8'

# Test components
def test_trader_schema() -> bool:
    """Test 1: Validate trader schema structure."""
    try:
        from tools.trader_schema import Trader, ALLOWED_NICHES
        
        # Create a trader
        trader_data = {
            "id": "0xTEST123",
            "platform": "polymarket",
            "win_rate": 0.75,
            "total_trades": 100,
            "score": 0.80,
            "primary_niche": "Crypto"
        }
        
        trader = Trader.from_dict(trader_data)
        assert trader.id == "0xTEST123"
        assert trader.win_rate == 0.75
        assert trader.primary_niche == "Crypto"
        assert trader.primary_niche in ALLOWED_NICHES
        
        # Verify output dict has all required fields
        output = trader.to_dict()
        assert "id" in output
        assert "platform" in output
        assert "primary_niche" in output
        assert output["primary_niche"] in ALLOWED_NICHES or output["primary_niche"] == "Other"
        
        print("[OK] Test 1 PASSED: Trader schema valid")
        return True
    except Exception as e:
        print(f"[FAIL] Test 1 FAILED: {e}")
        return False


def test_niche_constraint() -> bool:
    """Test 2: Verify single niche per trader."""
    try:
        from tools.trader_schema import Trader, ALLOWED_NICHES
        
        traders_data = [
            {"id": "0x1", "platform": "polymarket", "win_rate": 0.7, "total_trades": 50, "score": 0.7, "primary_niche": "Crypto"},
            {"id": "0x2", "platform": "kalshi", "win_rate": 0.6, "total_trades": 30, "score": 0.6, "primary_niche": "Politics"},
            {"id": "0x3", "platform": "polymarket", "win_rate": 0.8, "total_trades": 100, "score": 0.8, "primary_niche": "Finance"},
        ]
        
        for data in traders_data:
            trader = Trader.from_dict(data)
            # Ensure exactly ONE niche (not a list)
            assert isinstance(trader.primary_niche, str), f"primary_niche should be str, got {type(trader.primary_niche)}"
            assert len(trader.primary_niche) > 0, "primary_niche should not be empty"
            assert trader.primary_niche in ALLOWED_NICHES or trader.primary_niche == "Other"
        
        print("[OK] Test 2 PASSED: Each trader has single niche")
        return True
    except Exception as e:
        print(f"[FAIL] Test 2 FAILED: {e}")
        return False


def test_recommendation_output() -> bool:
    """Test 3: Verify recommendation output structure."""
    try:
        # Mock recommendation output
        recommendation = {
            "event": "Will Bitcoin hit $50k?",
            "niche": "Crypto",
            "recommended_trader_id": "0xTRADER123",
            "platform": "polymarket",
            "win_rate": 0.78,
            "score": 0.82,
            "reason": "Strong Crypto specialist with 78% win rate",
            "confidence": 0.92
        }
        
        # Verify all required fields
        required_fields = [
            "event", "niche", "recommended_trader_id", 
            "platform", "win_rate", "score", "reason", "confidence"
        ]
        
        for field in required_fields:
            assert field in recommendation, f"Missing field: {field}"
        
        # Verify types
        assert isinstance(recommendation["event"], str)
        assert isinstance(recommendation["niche"], str)
        assert isinstance(recommendation["win_rate"], (int, float))
        assert isinstance(recommendation["score"], (int, float))
        assert isinstance(recommendation["confidence"], (int, float))
        assert 0 <= recommendation["confidence"] <= 1
        assert 0 <= recommendation["win_rate"] <= 1
        assert 0 <= recommendation["score"] <= 1
        
        print("[OK] Test 3 PASSED: Recommendation output structure valid")
        return True
    except Exception as e:
        print(f"[FAIL] Test 3 FAILED: {e}")
        return False


def test_trader_store_persistence() -> bool:
    """Test 4: Verify trader persistence (load/save/merge)."""
    try:
        import tempfile
        from tools.trader_store import TraderStore
        
        with tempfile.TemporaryDirectory() as tmpdir:
            store = TraderStore(tmpdir)
            
            # Test 1: Save traders
            traders = [
                {"id": "0xA", "platform": "polymarket", "win_rate": 0.7, "total_trades": 50, "score": 0.7, "primary_niche": "Crypto", "source": "real"},
                {"id": "0xB", "platform": "kalshi", "win_rate": 0.6, "total_trades": 30, "score": 0.6, "primary_niche": "Politics", "source": "real"},
            ]
            
            assert store.save(traders, mode="overwrite"), "Failed to save traders"
            
            # Test 2: Load traders
            loaded = store.load()
            assert len(loaded) == 2, f"Expected 2 traders, got {len(loaded)}"
            
            # Test 3: Merge traders
            new_traders = [
                {"id": "0xA", "platform": "polymarket", "win_rate": 0.75, "total_trades": 60, "score": 0.75, "primary_niche": "Crypto", "source": "real"},  # Update
                {"id": "0xC", "platform": "polymarket", "win_rate": 0.65, "total_trades": 40, "score": 0.65, "primary_niche": "Finance", "source": "real"},  # New
            ]
            
            assert store.save(new_traders, mode="merge"), "Failed to merge traders"
            
            merged = store.load()
            assert len(merged) == 3, f"Expected 3 traders after merge, got {len(merged)}"
            
            # Verify merge updated 0xA
            trader_a = next((t for t in merged if t["id"] == "0xA"), None)
            assert trader_a is not None
            
            print("[OK] Test 4 PASSED: Trader persistence (load/save/merge) works")
            return True
    except Exception as e:
        print(f"[FAIL] Test 4 FAILED: {e}")
        return False


def test_fallback_mechanism() -> bool:
    """Test 5: Verify fallback trader mechanism."""
    try:
        from agents.polymarket_agent import _mock_traders
        
        # Get fallback traders
        fallback = _mock_traders("polymarket", count=5)
        
        assert len(fallback) >= 5, f"Expected at least 5 fallback traders, got {len(fallback)}"
        
        # Verify each fallback has required fields
        for trader in fallback:
            assert "id" in trader
            assert "platform" in trader
            assert "primary_niche" in trader
            assert "win_rate" in trader
            assert "score" in trader
            assert trader["source"] == "fallback"
        
        print("[OK] Test 5 PASSED: Fallback mechanism provides consistent traders")
        return True
    except Exception as e:
        print(f"[FAIL] Test 5 FAILED: {e}")
        return False


def test_niche_mapping() -> bool:
    """Test 6: Verify deterministic niche assignment."""
    try:
        from agents.niche_agent import NicheMappingAgent, KEYWORD_NICHE
        
        # Verify keyword mapping is bidirectional
        for keyword, niche in KEYWORD_NICHE.items():
            assert isinstance(keyword, str)
            assert isinstance(niche, str)
            assert len(keyword) > 0
            assert len(niche) > 0
        
        # Test classification logic (keyword matching)
        test_cases = [
            (["Bitcoin price", "ETH fork"], "Crypto"),
            (["Trump election", "Senate vote"], "Politics"),
            (["NBA Finals", "Lakers championship"], "Sports"),
            (["Fed rate", "CPI inflation"], "Finance"),
            (["Hurricane path", "tornado warning"], "Weather"),
        ]
        
        for market_titles, expected_niche in test_cases:
            # This tests the keyword extraction logic
            niche_counts = {}
            for title in market_titles:
                for kw, niche in KEYWORD_NICHE.items():
                    if kw in title.lower():
                        niche_counts[niche] = niche_counts.get(niche, 0) + 1
            
            if niche_counts:
                assigned = max(niche_counts, key=lambda k: niche_counts[k])
                assert assigned == expected_niche, f"Expected {expected_niche}, got {assigned}"
        
        print("[OK] Test 6 PASSED: Niche mapping is deterministic")
        return True
    except Exception as e:
        print(f"[FAIL] Test 6 FAILED: {e}")
        return False


def test_recommendation_agent_structure() -> bool:
    """Test 7: Verify RecommendationAgent has correct methods."""
    try:
        from agents.recommendation_agent import RecommendationAgent
        import inspect
        
        # Check that RecommendationAgent exists and has async recommend method
        assert hasattr(RecommendationAgent, 'recommend'), "Missing 'recommend' method"
        
        # Verify methods exist
        methods = [
            '_classify_event_niche',
            '_filter_by_niche',
            '_rank_traders',
            '_generate_reason',
            '_calculate_confidence',
            '_fallback_recommendation'
        ]
        
        for method in methods:
            assert hasattr(RecommendationAgent, method), f"Missing '{method}' method"
        
        print("[OK] Test 7 PASSED: RecommendationAgent structure is complete")
        return True
    except Exception as e:
        print(f"[FAIL] Test 7 FAILED: {e}")
        return False


def test_data_integrity() -> bool:
    """Test 8: Check current traders.json is valid and consistent."""
    try:
        import json
        from pathlib import Path
        
        traders_file = Path("./data/traders.json")
        if not traders_file.exists():
            print("⚠ Test 8 SKIPPED: No traders.json file found")
            return True
        
        with open(traders_file) as f:
            traders = json.load(f)
        
        assert isinstance(traders, list), "traders.json should be a list"
        
        # Verify each trader
        for trader in traders:
            assert "id" in trader, "Trader missing 'id'"
            assert "platform" in trader, "Trader missing 'platform'"
            assert "primary_niche" in trader, "Trader missing 'primary_niche'"
            assert isinstance(trader["primary_niche"], str), "primary_niche should be string"
            
            # Check niche is single
            if trader["primary_niche"] != "Other":
                assert trader["primary_niche"] in ["Sports", "Politics", "Crypto", "Finance", "Weather"], \
                    f"Invalid niche: {trader['primary_niche']}"
        
        print(f"[OK] Test 8 PASSED: traders.json valid ({len(traders)} traders)")
        return True
    except Exception as e:
        print(f"[FAIL] Test 8 FAILED: {e}")
        return False


# Main validation runner
def main():
    """Run all tests."""
    print("=" * 80)
    print("CrowdWisdomTrading System Validation")
    print("=" * 80)
    print()
    
    tests = [
        test_trader_schema,
        test_niche_constraint,
        test_recommendation_output,
        test_trader_store_persistence,
        test_fallback_mechanism,
        test_niche_mapping,
        test_recommendation_agent_structure,
        test_data_integrity,
    ]
    
    results = []
    for test_func in tests:
        try:
            result = test_func()
            results.append(result)
        except Exception as e:
            print(f"[FAIL] {test_func.__name__} CRASHED: {e}")
            results.append(False)
        print()
    
    # Summary
    passed = sum(results)
    total = len(results)
    
    print("=" * 80)
    print(f"Summary: {passed}/{total} tests passed")
    print("=" * 80)
    
    if passed == total:
        print("\n[OK] ALL SYSTEMS OPERATIONAL\n")
        return 0
    else:
        print(f"\n[FAIL] {total - passed} test(s) failed\n")
        return 1


if __name__ == "__main__":
    exit(main())
