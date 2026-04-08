"""
agents/chat_agent.py
Agent 5: Conversational interface for copy-trade recommendations.
"Chat with the data" — the user can ask about traders, niches, events,
and get personalized copy-trade suggestions.
"""
from __future__ import annotations

import json
import logging
from typing import Any

from agents.base_agent import BaseAgent, Tool
from tools.llm_client import LLMClient
from rag.store import RAGStore

logger = logging.getLogger(__name__)


class ChatAgent(BaseAgent):
    name = "ChatAgent"
    system_prompt = """You are CrowdWisdom, an expert prediction market copy-trading advisor.
You have access to a database of top traders from Polymarket and Kalshi, their performance
scores, niche specializations, and current event research.

When recommending traders to copy, consider:
- Win rate and ROI consistency (higher is better)
- Niche expertise alignment with the user's interests
- Platform (Polymarket = crypto-native; Kalshi = CFTC-regulated)
- Current event research and market context

Be specific, cite trader scores, and explain your reasoning.
If the user asks about a specific event or niche, surface relevant research from the RAG store.

Always remind users that prediction market trading involves risk and past performance 
does not guarantee future results."""

    def __init__(
        self,
        llm: LLMClient,
        rag_store: RAGStore,
        traders: list[dict] | None = None,
    ) -> None:
        super().__init__(llm)
        self._rag = rag_store
        self._traders = traders or []
        self._conversation: list[dict] = []
        self._register_tools()

    def update_traders(self, traders: list[dict]) -> None:
        self._traders = traders
        logger.info("ChatAgent: loaded %d traders", len(traders))

    def _register_tools(self) -> None:
        self.register_tool(Tool(
            name="get_top_traders",
            description="Get top traders filtered by platform, niche, or minimum score",
            parameters={
                "type": "object",
                "properties": {
                    "platform": {"type": "string", "description": "polymarket or kalshi or all"},
                    "niche": {"type": "string", "description": "Filter by niche e.g. NBA"},
                    "min_score": {"type": "number", "description": "Minimum composite score 0-1"},
                    "top_n": {"type": "integer", "default": 5},
                },
                "required": [],
            },
            fn=self._tool_get_traders,
        ))

        self.register_tool(Tool(
            name="search_event_context",
            description="Search the RAG store for research on a specific event or topic",
            parameters={
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "Event name or topic"},
                    "top_k": {"type": "integer", "default": 3},
                },
                "required": ["query"],
            },
            fn=self._tool_search_context,
        ))

        self.register_tool(Tool(
            name="get_trader_profile",
            description="Get detailed profile for a specific trader by address or ID",
            parameters={
                "type": "object",
                "properties": {
                    "trader_id": {"type": "string", "description": "Wallet address or trader ID"},
                },
                "required": ["trader_id"],
            },
            fn=self._tool_trader_profile,
        ))

        self.register_tool(Tool(
            name="compare_traders",
            description="Compare two traders side by side",
            parameters={
                "type": "object",
                "properties": {
                    "trader_id_a": {"type": "string"},
                    "trader_id_b": {"type": "string"},
                },
                "required": ["trader_id_a", "trader_id_b"],
            },
            fn=self._tool_compare,
        ))

    async def _tool_get_traders(
        self,
        platform: str = "all",
        niche: str | None = None,
        min_score: float = 0.0,
        top_n: int = 5,
    ) -> list[dict]:
        results = self._traders
        if platform and platform != "all":
            results = [t for t in results if t.get("platform", "") == platform]
        if niche:
            results = [
                t for t in results
                if niche.lower() in t.get("primary_niche", "").lower()
                or any(niche.lower() in n.lower() for n in t.get("all_niches", []))
            ]
        results = [t for t in results if t.get("score", 0) >= min_score]
        results.sort(key=lambda t: t.get("score", 0), reverse=True)
        return results[:top_n]

    async def _tool_search_context(self, query: str, top_k: int = 3) -> list[dict]:
        docs = self._rag.search(query, top_k=top_k)
        # Return lightweight version
        return [
            {
                "title": d.get("title", ""),
                "snippet": d.get("snippet", d.get("text", ""))[:300],
                "source": d.get("source", ""),
                "event": d.get("event", ""),
            }
            for d in docs
        ]

    async def _tool_trader_profile(self, trader_id: str) -> dict:
        for t in self._traders:
            tid = t.get("address", t.get("trader_id", ""))
            if trader_id.lower() in tid.lower():
                return t
        return {"error": f"Trader {trader_id} not found"}

    async def _tool_compare(self, trader_id_a: str, trader_id_b: str) -> dict:
        a = await self._tool_trader_profile(trader_id_a)
        b = await self._tool_trader_profile(trader_id_b)
        return {"trader_a": a, "trader_b": b}

    async def chat(self, user_message: str) -> str:
        """
        Multi-turn conversational interface.
        Maintains conversation history for context.
        """
        # Build system prompt with current trader summary
        system = self.system_prompt + "\n\n" + self._trader_summary()

        # Add user message to history
        self._conversation.append({"role": "user", "content": user_message})

        # Build full message list
        messages = [{"role": "system", "content": system}] + self._conversation[-10:]  # last 10 turns

        # Run tool-calling loop with conversation context
        response = await self.llm.chat(
            messages=messages,
            tools=self.tool_schemas,
        )

        from tools.llm_client import _extract_text, _extract_tool_calls
        import json

        tool_calls = _extract_tool_calls(response)
        text = _extract_text(response)

        if tool_calls:
            # Execute tools and get final response
            messages.append({"role": "assistant", "content": text or "", "tool_calls": tool_calls})
            for call in tool_calls:
                fn_name = call["function"]["name"]
                args = json.loads(call["function"].get("arguments", "{}"))
                try:
                    result = await self._dispatch(fn_name, args)
                except Exception as exc:
                    result = {"error": str(exc)}
                messages.append({
                    "role": "tool",
                    "tool_call_id": call.get("id", fn_name),
                    "name": fn_name,
                    "content": json.dumps(result, default=str),
                })
            final = await self.llm.chat(messages=messages)
            text = _extract_text(final)

        # Store assistant response in conversation history
        self._conversation.append({"role": "assistant", "content": text})
        return text

    def _trader_summary(self) -> str:
        """Compact summary of available traders for system prompt context."""
        if not self._traders:
            return "No trader data loaded yet."
        lines = ["## Available Traders"]
        for t in sorted(self._traders, key=lambda x: x.get("score", 0), reverse=True)[:10]:
            tid = t.get("address", t.get("trader_id", "?"))[:16]
            score = t.get("score", 0)
            niche = t.get("primary_niche", "?")
            platform = t.get("platform", "?")
            wr = t.get("win_rate", "?")
            lines.append(f"- [{platform}] {tid}… | score={score:.2f} | niche={niche} | win_rate={wr}")
        return "\n".join(lines)

    def clear_history(self) -> None:
        self._conversation.clear()
