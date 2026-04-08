"""
agents/recommendation_agent.py
Recommendation Agent: Returns best trader to copy for a given event.
Combines trader analysis, niche classification, and RAG context.
"""
from __future__ import annotations

import json
import logging
from typing import Any

from agents.niche_agent import NicheMappingAgent
from tools.llm_client import LLMClient
from tools.trader_schema import ALLOWED_NICHES

logger = logging.getLogger(__name__)


class RecommendationAgent:
    """
    Recommends the best trader to copy for a given event/query.
    Takes into account: event niche, trader specialization, win rate, score, past performance.
    """
    
    def __init__(self, llm: LLMClient, niche_agent: NicheMappingAgent | None = None) -> None:
        self.llm = llm
        self.niche_agent = niche_agent or NicheMappingAgent(llm)
    
    async def recommend(
        self,
        event: str,
        traders: list[dict],
        rag_context: str = "",
    ) -> dict[str, Any]:
        """
        Recommend the best trader for a given event.
        
        Args:
            event: Event/query description (e.g., "Will Bitcoin hit $50k?")
            traders: List of available traders
            rag_context: Optional context from RAG system
        
        Returns:
            {
                "event": str,
                "niche": str (ONLY ONE from ALLOWED_NICHES),
                "recommended_trader_id": str,
                "win_rate": float,
                "score": float,
                "reason": str,
                "confidence": float (0.0-1.0)
            }
        """
        
        if not traders:
            logger.error("No traders available for recommendation")
            return self._fallback_recommendation(event, traders)
        
        try:
            # Step 1: Classify event niche
            niche = await self._classify_event_niche(event, rag_context)
            logger.info("Event '%s' classified to niche: %s", event[:50], niche)
            
            # Step 2: Filter traders by niche
            niche_traders = self._filter_by_niche(traders, niche)
            
            # If no traders in target niche, use all
            if not niche_traders:
                logger.warning(
                    "No traders found for niche %s, using all traders", niche
                )
                niche_traders = traders
            
            # Step 3: Rank by composite score
            ranked = self._rank_traders(niche_traders)
            
            if not ranked:
                logger.warning("No traders to rank, using fallback")
                return self._fallback_recommendation(event, traders)
            
            best_trader = ranked[0]
            
            # Step 4: Generate explanation
            reason = self._generate_reason(best_trader, niche, rag_context)
            
            result = {
                "event": event,
                "niche": niche,
                "recommended_trader_id": best_trader.get("id", best_trader.get("address", "?")),
                "win_rate": float(best_trader.get("win_rate", 0.5)),
                "score": float(best_trader.get("score", 0.5)),
                "platform": best_trader.get("platform", "unknown"),
                "reason": reason,
                "confidence": self._calculate_confidence(best_trader, niche_traders),
            }
            
            logger.info(
                "Recommendation: %s (win_rate=%.2f, score=%.2f)",
                result["recommended_trader_id"][:20],
                result["win_rate"],
                result["score"],
            )
            
            return result
        
        except Exception as e:
            logger.error("Recommendation failed: %s", e)
            return self._fallback_recommendation(event, traders)
    
    async def _classify_event_niche(self, event: str, rag_context: str) -> str:
        """Classify the event into EXACTLY ONE niche."""
        prompt = f"""Classify this prediction market event into ONE niche ONLY.

Event: {event}

Available niches: {', '.join(ALLOWED_NICHES)}

Context: {rag_context[:500] if rag_context else 'None'}

Respond with ONLY the niche name, nothing else."""
        
        try:
            answer = await self.llm.simple(prompt)
            answer = answer.strip().strip('"').strip("'")
            
            # Find first matching allowed niche
            for niche in ALLOWED_NICHES:
                if niche.lower() in answer.lower():
                    return niche
            
            # Default to first niche if none matched
            logger.debug("LLM niche response '%s' not recognized, defaulting", answer)
            return list(ALLOWED_NICHES)[0]
        
        except Exception as e:
            logger.warning("Niche classification failed: %s, defaulting", e)
            return list(ALLOWED_NICHES)[0]
    
    @staticmethod
    def _filter_by_niche(traders: list[dict], niche: str) -> list[dict]:
        """Filter traders by primary niche."""
        filtered = [
            t for t in traders
            if t.get("primary_niche") == niche
        ]
        logger.debug(
            "Filtered %d traders by niche %s → %d traders",
            len(traders), niche, len(filtered)
        )
        return filtered
    
    @staticmethod
    def _rank_traders(traders: list[dict]) -> list[dict]:
        """
        Rank traders by composite score.
        Score = (win_rate * 0.5 + score * 0.5)
        """
        scored = []
        for t in traders:
            win_rate = float(t.get("win_rate", 0.5))
            score = float(t.get("score", 0.5))
            composite = (win_rate * 0.5) + (score * 0.5)
            t_copy = dict(t)
            t_copy["_composite_score"] = composite
            scored.append(t_copy)
        
        scored.sort(key=lambda x: x["_composite_score"], reverse=True)
        return scored
    
    def _generate_reason(
        self, trader: dict, niche: str, rag_context: str
    ) -> str:
        """Generate a human-readable recommendation reason."""
        win_rate = float(trader.get("win_rate", 0.5))
        score = float(trader.get("score", 0.5))
        platform = trader.get("platform", "unknown")
        
        reason_parts = [
            f"Strong {niche} specialist on {platform.capitalize()}",
            f"Win rate: {win_rate:.1%}",
            f"Consistency score: {score:.2f}/1.0",
        ]
        
        # Add RAG insight if available
        if rag_context:
            reason_parts.append(f"Context: Market research available")
        
        return " | ".join(reason_parts)
    
    @staticmethod
    def _calculate_confidence(best_trader: dict, all_traders: list[dict]) -> float:
        """
        Calculate confidence score (0.0 - 1.0).
        Higher if best trader is clearly superior to others.
        """
        if not all_traders or len(all_traders) == 0:
            return 0.5
        
        best_score = best_trader.get("_composite_score", 0.5)
        
        if len(all_traders) == 1:
            return 0.8
        
        # Compare to second-best
        second_best = all_traders[1].get("_composite_score", 0.0)
        
        if second_best == 0:
            return 0.9
        
        gap = (best_score - second_best) / best_score if best_score > 0 else 0
        confidence = min(1.0, 0.5 + gap * 0.5)
        
        return round(confidence, 2)
    
    def _fallback_recommendation(
        self, event: str, traders: list[dict]
    ) -> dict[str, Any]:
        """
        Fallback recommendation when main logic fails.
        Returns highest win_rate trader overall.
        """
        logger.warning("Using fallback recommendation for event '%s'", event[:50])
        
        if not traders:
            return {
                "event": event,
                "niche": "Other",
                "recommended_trader_id": "NONE",
                "win_rate": 0.0,
                "score": 0.0,
                "reason": "No traders available",
                "confidence": 0.0,
            }
        
        # Find highest win_rate trader
        best = max(traders, key=lambda t: float(t.get("win_rate", 0)))
        
        return {
            "event": event,
            "niche": best.get("primary_niche", "Other"),
            "recommended_trader_id": best.get("id", best.get("address", "?")),
            "win_rate": float(best.get("win_rate", 0.5)),
            "score": float(best.get("score", 0.5)),
            "platform": best.get("platform", "unknown"),
            "reason": "Fallback: highest win_rate trader",
            "confidence": 0.3,
        }
