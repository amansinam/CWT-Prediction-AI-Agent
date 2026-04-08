"""
agents/niche_agent.py
Agent 3: Maps traders from both platforms into SINGLE primary niche.
Uses keyword matching first, then LLM for ambiguous cases.
Deterministic: each trader gets exactly ONE niche.
"""
from __future__ import annotations

import json
import logging
import re
from typing import Any

from agents.base_agent import BaseAgent, Tool
from tools.llm_client import LLMClient
from tools.trader_schema import ALLOWED_NICHES

logger = logging.getLogger(__name__)

# Only the 5 allowed niches
KNOWN_NICHES = list(ALLOWED_NICHES)

# Keyword → niche mapping for fast classification without LLM
KEYWORD_NICHE: dict[str, str] = {
    # Sports
    "nba": "Sports", "basketball": "Sports", "lakers": "Sports", "celtics": "Sports",
    "nfl": "Sports", "football": "Sports", "super bowl": "Sports",
    "mlb": "Sports", "baseball": "Sports", "world series": "Sports",
    "nhl": "Sports", "hockey": "Sports", "nba finals": "Sports",
    "soccer": "Sports", "fifa": "Sports", "premier league": "Sports",
    "sports": "Sports", "playoff": "Sports", "championship": "Sports",
    
    # Politics
    "trump": "Politics", "biden": "Politics", "senate": "Politics",
    "election": "Politics", "congress": "Politics", "impeach": "Politics",
    "politics": "Politics", "government": "Politics", "president": "Politics",
    "vote": "Politics", "campaign": "Politics", "amendment": "Politics",
    
    # Crypto
    "bitcoin": "Crypto", "btc": "Crypto", "ethereum": "Crypto",
    "eth": "Crypto", "crypto": "Crypto", "blockchain": "Crypto",
    "nft": "Crypto", "defi": "Crypto", "altcoin": "Crypto",
    "solana": "Crypto", "cardano": "Crypto", "dogecoin": "Crypto",
    
    # Finance
    "fed": "Finance", "interest rate": "Finance", "cpi": "Finance",
    "gdp": "Finance", "inflation": "Finance", "recession": "Finance",
    "stock": "Finance", "s&p": "Finance", "dow": "Finance",
    "nasdaq": "Finance", "earnings": "Finance", "dividend": "Finance",
    "treasury": "Finance", "bond": "Finance", "credit": "Finance",
    
    # Weather
    "hurricane": "Weather", "tornado": "Weather", "earthquake": "Weather",
    "weather": "Weather", "temperature": "Weather", "snowstorm": "Weather",
    "flood": "Weather", "rain": "Weather", "storm": "Weather",
}


class NicheMappingAgent(BaseAgent):
    name = "NicheMappingAgent"
    system_prompt = f"""You are a prediction market niche classification expert.
Given a trader's information, classify them into EXACTLY ONE niche:

{', '.join(KNOWN_NICHES)}

Rules:
- Each trader must have ONLY ONE primary niche
- Choose the single most likely niche based on their trading history
- If ambiguous, pick the highest-frequency niche from their activity

Return ONLY the niche name, nothing else.
"""

    def __init__(self, llm: LLMClient) -> None:
        super().__init__(llm)
        self._register_tools()

    def _register_tools(self) -> None:
        self.register_tool(Tool(
            name="classify_trader_by_keywords",
            description="Fast keyword-based niche classification for a trader",
            parameters={
                "type": "object",
                "properties": {
                    "trader_id": {"type": "string"},
                    "market_titles": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "List of market titles this trader has traded in",
                    },
                },
                "required": ["trader_id", "market_titles"],
            },
            fn=self._tool_classify_keywords,
        ))

    async def _tool_classify_keywords(
        self, trader_id: str, market_titles: list[str]
    ) -> dict:
        """Fast keyword matching — returns ONE primary niche."""
        niche_counts: dict[str, int] = {}
        for title in market_titles:
            title_lower = title.lower()
            for kw, niche in KEYWORD_NICHE.items():
                if kw in title_lower:
                    niche_counts[niche] = niche_counts.get(niche, 0) + 1

        if not niche_counts:
            primary = "Other"
            confidence = 0.3
        else:
            # Get THE SINGLE highest niche
            primary = max(niche_counts, key=lambda k: niche_counts[k])
            total = sum(niche_counts.values())
            confidence = niche_counts[primary] / total if total > 0 else 0.5

        return {
            "trader_id": trader_id,
            "primary_niche": primary,
            "confidence": round(confidence, 3),
        }

    async def map_traders(self, traders: list[dict]) -> list[dict]:
        """
        Enrich each trader dict with SINGLE primary niche classification.
        Deterministic: each trader gets exactly ONE niche.
        """
        enriched: list[dict] = []
        
        for trader in traders:
            trader_copy = dict(trader)
            
            # Determine primary niche - use existing if present
            existing_niche = trader.get("primary_niche")
            if existing_niche and existing_niche in ALLOWED_NICHES:
                logger.info(
                    "Trader %s → niche=%s (existing)",
                    trader_copy.get("id", trader_copy.get("address", "?"))[:12],
                    existing_niche,
                )
                enriched.append(trader_copy)
                continue
            
            # Try keyword matching first
            market_titles: list[str] = trader.get("market_titles", [])
            active_niches: list[str] = trader.get("active_niches", [])
            
            primary_niche = "Other"
            confidence = 0.3
            
            if active_niches:
                # Use first active niche if available (from Kalshi agent)
                for niche in active_niches:
                    if niche in ALLOWED_NICHES:
                        primary_niche = niche
                        confidence = 0.85
                        break
                if primary_niche == "Other" and active_niches:
                    # Map the first active niche to allowed list
                    primary_niche = self._map_niche_to_allowed(active_niches[0])
                    confidence = 0.7
            elif market_titles:
                result = await self._tool_classify_keywords(
                    trader.get("id", trader.get("address", "?")),
                    market_titles,
                )
                primary_niche = result["primary_niche"]
                confidence = result["confidence"]
            else:
                # Use LLM as last resort for ambiguous cases
                primary_niche = await self._llm_classify_single(trader_copy)
                confidence = 0.5
            
            trader_copy["primary_niche"] = primary_niche
            trader_copy["niche_confidence"] = confidence
            
            logger.info(
                "Trader %s assigned niche %s (confidence=%.2f)",
                trader_copy.get("id", trader_copy.get("address", "?"))[:12],
                primary_niche,
                confidence,
            )
            
            enriched.append(trader_copy)
        
        logger.info(
            "Niche mapping complete | total=%d | avg_confidence=%.2f",
            len(enriched),
            sum(t.get("niche_confidence", 0.5) for t in enriched) / len(enriched) if enriched else 0,
        )
        return enriched

    async def _llm_classify_single(self, trader: dict) -> str:
        """Ask the LLM for a SINGLE niche classification."""
        prompt = f"""Classify this trader into ONE niche from: {', '.join(KNOWN_NICHES)}
Trader: {json.dumps(trader, default=str)[:200]}
Answer with ONLY the niche name."""
        try:
            answer = await self.llm.simple(prompt)
            answer = answer.strip().strip('"').strip("'")
            
            # Find first matching allowed niche
            for niche in KNOWN_NICHES:
                if niche.lower() in answer.lower():
                    logger.debug("LLM classified as: %s", niche)
                    return niche
            
            logger.debug("LLM response '%s' not recognized, defaulting to Other", answer)
            return "Other"
        except Exception as exc:
            logger.warning("LLM classify failed: %s, defaulting to Other", exc)
            return "Other"
    
    @staticmethod
    def _map_niche_to_allowed(niche_str: str) -> str:
        """Map any niche string to one of the allowed niches."""
        niche_lower = niche_str.lower()
        
        # Map variants to allowed niches
        if any(x in niche_lower for x in ["nba", "nfl", "mlb", "nhl", "soccer", "playoff"]):
            return "Sports"
        elif any(x in niche_lower for x in ["trump", "biden", "senate", "congress", "election", "vote"]):
            return "Politics"
        elif any(x in niche_lower for x in ["bitcoin", "btc", "ethereum", "eth", "crypto", "blockchain"]):
            return "Crypto"
        elif any(x in niche_lower for x in ["fed", "interest", "stock", "treasury", "gdp", "inflation"]):
            return "Finance"
        elif any(x in niche_lower for x in ["hurricane", "weather", "tornado", "earthquake", "storm"]):
            return "Weather"
        
        return "Other"
