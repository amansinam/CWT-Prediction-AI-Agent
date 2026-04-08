"""
agents/research_agent.py
Agent 4: Enriches the RAG store with current event information via Apify.
Searches for market-relevant news, stats, and context.
"""
from __future__ import annotations

import logging

from agents.base_agent import BaseAgent, Tool
from tools.llm_client import LLMClient
from tools.apify_tools import enrich_event, search_event_info
from rag.store import RAGStore

logger = logging.getLogger(__name__)


class ResearchAgent(BaseAgent):
    name = "ResearchAgent"
    system_prompt = """You are a prediction market research analyst.
Your job is to gather current, relevant information about prediction market events
using web search to enrich our knowledge base.

For each event or query:
1. Search for the latest news and statistics
2. Identify key factors that would influence the outcome
3. Note any expert predictions or consensus views
4. Return structured findings that help traders make better decisions

Always cite your sources and note the recency of information."""

    def __init__(self, llm: LLMClient, rag_store: RAGStore) -> None:
        super().__init__(llm)
        self._rag = rag_store
        self._register_tools()

    def _register_tools(self) -> None:
        self.register_tool(Tool(
            name="search_event_news",
            description="Search the web for current information about a prediction market event",
            parameters={
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "Search query for the event"},
                    "max_results": {"type": "integer", "default": 5},
                },
                "required": ["query"],
            },
            fn=self._tool_search,
        ))

        self.register_tool(Tool(
            name="enrich_event_rag",
            description="Search for comprehensive info about an event and save it to the RAG store",
            parameters={
                "type": "object",
                "properties": {
                    "event_title": {"type": "string", "description": "The prediction market event title"},
                    "niche": {"type": "string", "description": "The market niche e.g. NBA, Politics"},
                },
                "required": ["event_title", "niche"],
            },
            fn=self._tool_enrich,
        ))

        self.register_tool(Tool(
            name="query_rag_store",
            description="Query the existing RAG knowledge base for relevant information",
            parameters={
                "type": "object",
                "properties": {
                    "query": {"type": "string"},
                    "top_k": {"type": "integer", "default": 5},
                },
                "required": ["query"],
            },
            fn=self._tool_query_rag,
        ))

    async def _tool_search(self, query: str, max_results: int = 5) -> list[dict]:
        return await search_event_info(query, max_results=max_results)

    async def _tool_enrich(self, event_title: str, niche: str) -> dict:
        docs = await enrich_event(event_title, niche)
        self._rag.add_many(docs)
        return {
            "event": event_title,
            "niche": niche,
            "docs_added": len(docs),
            "rag_total": len(self._rag),
        }

    async def _tool_query_rag(self, query: str, top_k: int = 5) -> list[dict]:
        docs = self._rag.search(query, top_k=top_k)
        return docs

    async def research_event(self, event_title: str, niche: str) -> str:
        """
        Full research pipeline: search + enrich RAG + summarize findings.
        Returns a markdown summary of current event context.
        """
        task = f"""
Research this prediction market event: "{event_title}" (niche: {niche})

Steps:
1. Call enrich_event_rag to fetch and store current news about this event
2. Call query_rag_store with the event title to retrieve the stored docs
3. Synthesize the key facts, odds drivers, and expert consensus into a 
   concise 3-5 bullet point summary that would help a trader decide

Return the summary in markdown format with bullet points.
"""
        summary = await self.run(task)
        logger.info("Research complete for event: %s", event_title)
        return summary

    async def bulk_research(self, events: list[dict]) -> dict[str, str]:
        """
        Research multiple events concurrently.
        events: list of {title, niche} dicts
        Returns: {event_title: summary_markdown}
        """
        import asyncio
        summaries: dict[str, str] = {}
        tasks = [
            self.research_event(e["title"], e.get("niche", "Other"))
            for e in events
        ]
        results = await asyncio.gather(*tasks, return_exceptions=True)
        for event, result in zip(events, results):
            title = event["title"]
            if isinstance(result, Exception):
                logger.error("Research failed for %s: %s", title, result)
                summaries[title] = f"Research failed: {result}"
            else:
                summaries[title] = str(result)
        return summaries
