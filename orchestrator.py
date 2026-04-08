"""
orchestrator.py
Main orchestrator that coordinates all agents and implements the
"closed learning loop" — comparing trader predictions vs outcomes
and updating scores based on feedback.
"""
from __future__ import annotations

import asyncio
import json
import logging
import os
import time
from pathlib import Path
from typing import Any

from rich.console import Console
from rich.table import Table
from rich.panel import Panel
from rich import print as rprint

from tools.llm_client import LLMClient
from agents.polymarket_agent import PolymarketTrackerAgent
from agents.kalshi_agent import KalshiTrackerAgent
from agents.niche_agent import NicheMappingAgent
from agents.research_agent import ResearchAgent
from agents.chat_agent import ChatAgent
from agents.recommendation_agent import RecommendationAgent
from rag.store import RAGStore
from tools.trader_store import TraderStore

logger = logging.getLogger(__name__)
console = Console()

DATA_DIR = Path(os.getenv("DATA_DIR", "./data"))
LOG_DIR = Path(os.getenv("LOG_DIR", "./logs"))


class Orchestrator:
    """
    Coordinates the full CrowdWisdomTrading pipeline:
    1. Discover traders (Polymarket + Kalshi concurrently)
    2. Map traders to niches
    3. Enrich RAG with event research
    4. Enable chat-based copy-trade recommendations
    5. Run closed learning loop feedback
    """

    def __init__(self) -> None:
        api_key = os.getenv("OPENROUTER_API_KEY", "")
        if not api_key:
            logger.warning(
                "OPENROUTER_API_KEY not set — LLM calls will fail. "
                "Set it in .env or export it."
            )

        self.llm = LLMClient(api_key=api_key)
        self.rag = RAGStore()
        self.trader_store = TraderStore(str(DATA_DIR))

        # Instantiate all agents
        self.poly_agent = PolymarketTrackerAgent(self.llm)
        self.kalshi_agent = KalshiTrackerAgent(self.llm)
        self.niche_agent = NicheMappingAgent(self.llm)
        self.research_agent = ResearchAgent(self.llm, self.rag)
        self.chat_agent = ChatAgent(self.llm, self.rag)
        self.recommendation_agent = RecommendationAgent(self.llm, self.niche_agent)

        # Load existing traders to build on previous runs
        self._traders: list[dict] = self.trader_store.load()
        self._feedback_path = LOG_DIR / "feedback_loop.jsonl"

    async def run_full_pipeline(self, top_n: int = 10) -> dict[str, Any]:
        """Full pipeline: discover traders, map niches, research, generate recommendations, update scores."""
        console.rule("[bold blue]CrowdWisdomTrading Pipeline Starting")

        results: dict[str, Any] = {}

        # Step 1 & 2: Discover traders from both platforms concurrently
        console.print("\n[bold cyan]Step 1/4: Discovering traders (Polymarket + Kalshi)...")
        poly_traders, kalshi_traders = await asyncio.gather(
            self.poly_agent.discover_traders(top_n=top_n),
            self.kalshi_agent.discover_traders(top_n=top_n),
            return_exceptions=True,
        )

        if isinstance(poly_traders, Exception):
            logger.error("Polymarket discovery failed: %s", poly_traders)
            poly_traders = []
        if isinstance(kalshi_traders, Exception):
            logger.error("Kalshi discovery failed: %s", kalshi_traders)
            kalshi_traders = []

        all_traders = list(poly_traders) + list(kalshi_traders)
        console.print(f"  [green][OK][/] Found [green]{len(poly_traders)}[/] Polymarket + [green]{len(kalshi_traders)}[/] Kalshi traders")

        results["polymarket_traders"] = poly_traders
        results["kalshi_traders"] = kalshi_traders

        # Step 3: Niche mapping
        console.print("\n[bold cyan]Step 2/4: Mapping traders to niches...")
        enriched_traders = await self.niche_agent.map_traders(all_traders)
        console.print(f"  [green][OK][/] Mapped [green]{len(enriched_traders)}[/] traders to niches")

        self._traders = enriched_traders
        self.chat_agent.update_traders(enriched_traders)
        self._save_traders(enriched_traders)
        results["enriched_traders"] = enriched_traders

        # Step 4: RAG enrichment for top niches
        console.print("\n[bold cyan]Step 3/5: Enriching RAG with event research...")
        top_events = self._extract_top_events(enriched_traders)
        for event in top_events[:3]:  # limit to 3 events to stay within rate limits
            try:
                await self.research_agent.research_event(event["title"], event["niche"])
                console.print(f"  [green]*[/] Researched: [italic]{event['title'][:60]}[/]")
            except Exception as exc:
                logger.warning("Research failed for %s: %s", event.get("title"), exc)

        results["rag_stats"] = self.rag.stats()
        console.print(f"  [green]*[/] RAG store: [green]{results['rag_stats']['total_docs']}[/] documents")

        # Step 5: Generate recommendations for sample events
        console.print("\n[bold cyan]Step 4/5: Generating recommendations...")
        recommendations = await self._generate_sample_recommendations(enriched_traders)
        results["recommendations"] = recommendations
        self._display_recommendations(recommendations)

        # Step 6: Closed learning loop
        console.print("\n[bold cyan]Step 5/5: Running closed learning loop...")
        loop_result = await self._closed_learning_loop(enriched_traders)
        results["learning_loop"] = loop_result
        console.print(f"  [green]*[/] Feedback loop: [green]{loop_result['feedback_records']}[/] records written")

        # Display summary table
        self._display_trader_table(enriched_traders)

        console.rule("[bold green]Pipeline Complete")
        return results

    async def _generate_sample_recommendations(
        self, traders: list[dict]
    ) -> list[dict]:
        """Generate recommendations for sample events from each niche."""
        if not traders:
            logger.warning("No traders available for recommendations")
            return []
        
        # Sample events from each niche
        sample_events = [
            {"event": "Will Bitcoin hit $50k by Q2 2026?", "niche": "Crypto"},
            {"event": "Which party will control the Senate after 2026 elections?", "niche": "Politics"},
            {"event": "Will the Fed cut interest rates this quarter?", "niche": "Finance"},
            {"event": "NBA Finals 2026 - Lakers or Celtics?", "niche": "Sports"},
            {"event": "Major hurricane formation in 2026 Atlantic season?", "niche": "Weather"},
        ]
        
        recommendations = []
        for query in sample_events:
            try:
                # Get RAG context if available
                rag_context = ""
                try:
                    rag_results = self.rag.search(query["event"], top_k=3)
                    if rag_results:
                        rag_context = "\n".join([doc.get("snippet", "") for doc in rag_results[:2]])
                except:
                    pass
                
                # Generate recommendation
                rec = await self.recommendation_agent.recommend(
                    event=query["event"],
                    traders=traders,
                    rag_context=rag_context,
                )
                recommendations.append(rec)
                logger.info(
                    "Recommendation: %s → %s (confidence=%.2f)",
                    query["event"][:40],
                    rec.get("recommended_trader_id", "NONE")[:12],
                    rec.get("confidence", 0),
                )
            except Exception as exc:
                logger.error("Recommendation generation failed for %s: %s", query["event"], exc)
        
        return recommendations

    async def recommend_trader(self, event_query: str) -> dict[str, Any]:
        """
        Main recommendation endpoint.
        Classify event niche, find best trader, return structured recommendation.
        """
        if not self._traders:
            self._traders = self.trader_store.load()
        
        if not self._traders:
            logger.error("No traders loaded")
            return {
                "event": event_query,
                "error": "No traders available",
                "recommended_trader": None,
            }
        
        try:
            rag_context = ""
            try:
                rag_results = self.rag.search(event_query, top_k=3)
                if rag_results:
                    rag_context = "\n".join([doc.get("snippet", "") for doc in rag_results[:2]])
            except:
                pass
            
            recommendation = await self.recommendation_agent.recommend(
                event=event_query,
                traders=self._traders,
                rag_context=rag_context,
            )
            return recommendation
        except Exception as exc:
            logger.error("Recommendation failed: %s", exc)
            return {
                "event": event_query,
                "error": str(exc),
                "recommended_trader": None,
            }

    def _display_recommendations(self, recommendations: list[dict]) -> None:
        """Display recommendations in a formatted table."""
        if not recommendations:
            console.print("[yellow]No recommendations generated[/yellow]")
            return
        
        table = Table(
            title="📊 Sample Recommendations",
            show_header=True,
            header_style="bold cyan"
        )
        table.add_column("Event", width=45, style="dim")
        table.add_column("Niche", width=12, style="cyan")
        table.add_column("Trader ID", width=20, style="green")
        table.add_column("Win Rate", justify="right", width=10)
        table.add_column("Confidence", justify="right", width=12)
        
        for rec in recommendations:
            if "error" in rec:
                continue
            
            event_short = rec.get("event", "")[:43]
            niche = rec.get("niche", "?")
            trader_id = rec.get("recommended_trader_id", "?")[:18]
            win_rate = f"{rec.get('win_rate', 0):.1%}"
            confidence = f"[bold green]{rec.get('confidence', 0):.0%}[/]" if rec.get('confidence', 0) >= 0.7 else f"{rec.get('confidence', 0):.0%}"
            
            table.add_row(event_short, niche, trader_id, win_rate, confidence)
        
        console.print(table)

    async def _closed_learning_loop(self, traders: list[dict]) -> dict:
        """Evaluate trader performance and update scores with persistent feedback."""
        feedback_records = 0
        total_score_change = 0.0

        for trader in traders:
            tid = trader.get("id", trader.get("address", trader.get("trader_id", "unknown")))
            old_score = float(trader.get("score", 0.5))

            # Evaluate trader performance (simulated)
            evaluation = await self._evaluate_trader_performance(trader)
            
            # Update score with momentum (weighted average)
            score_delta = evaluation.get("score_adjustment", 0.0)
            new_score = min(1.0, max(0.0, old_score + score_delta * 0.1))
            trader["score"] = round(new_score, 4)
            trader["last_evaluated"] = time.time()
            
            total_score_change += abs(new_score - old_score)

            # Write feedback record for this trader
            feedback = {
                "trader": tid,
                "platform": trader.get("platform"),
                "old_score": old_score,
                "new_score": new_score,
                "score_delta": score_delta,
                "niche": trader.get("primary_niche"),
                "evaluation": evaluation,
            }
            self.trader_store.append_feedback(feedback)
            feedback_records += 1
            
            logger.info(
                "Updated trader %s score %.3f → %.3f | %s",
                tid[:20], old_score, new_score, evaluation.get("reasoning")
            )

        # Persist updated scores
        self._save_traders(traders)

        return {
            "feedback_records": feedback_records,
            "avg_score_change": round(total_score_change / max(len(traders), 1), 4),
            "traders_updated": len(traders),
        }

    async def _evaluate_trader_performance(self, trader: dict) -> dict:
        """
        Use LLM to evaluate a trader's consistency and suggest score adjustment.
        In production, this would compare actual resolved market outcomes.
        """
        prompt = f"""Evaluate this prediction market trader's performance and suggest a score adjustment.

Trader data:
{json.dumps(trader, indent=2, default=str)}

Based on win_rate, ROI, trade_count, and niche specialization:
- If the trader seems highly consistent and profitable: suggest +0.05 to +0.15
- If performance is average: suggest -0.02 to +0.02  
- If underperforming: suggest -0.05 to -0.15

Respond ONLY with a JSON object:
{{"score_adjustment": <float>, "reasoning": "<brief string>", "recommendation": "strong_buy|buy|hold|avoid"}}"""

        try:
            text = await self.llm.simple(prompt)
            # Parse JSON
            start = text.find("{")
            end = text.rfind("}") + 1
            if start != -1 and end > start:
                return json.loads(text[start:end])
        except Exception as exc:
            logger.warning("Evaluation failed for trader: %s", exc)

        # Default neutral evaluation
        return {"score_adjustment": 0.0, "reasoning": "insufficient data", "recommendation": "hold"}


    async def chat_loop(self) -> None:
        """Interactive REPL for copy-trade chat."""
        if not self._traders:
            console.print("[yellow]No trader data loaded. Running pipeline first...[/]")
            await self.run_full_pipeline(top_n=5)

        self.chat_agent.update_traders(self._traders)

        console.print(Panel(
            "[bold green]CrowdWisdom Chat[/bold green]\n"
            "Ask me anything about traders, niches, or copy-trade recommendations.\n"
            "Type [bold]'exit'[/bold] or [bold]'quit'[/bold] to stop.\n"
            "Type [bold]'clear'[/bold] to reset conversation.",
            title="💬 Copy-Trade Advisor",
        ))

        while True:
            try:
                user_input = console.input("\n[bold blue]You:[/bold blue] ").strip()
            except (EOFError, KeyboardInterrupt):
                break

            if not user_input:
                continue
            if user_input.lower() in ("exit", "quit", "q"):
                break
            if user_input.lower() == "clear":
                self.chat_agent.clear_history()
                console.print("[dim]Conversation cleared.[/dim]")
                continue

            try:
                with console.status("[bold green]Thinking..."):
                    response = await self.chat_agent.chat(user_input)
                console.print(f"\n[bold green]CrowdWisdom:[/bold green] {response}")
            except Exception as exc:
                console.print(f"[red]Error: {exc}[/red]")
                logger.error("Chat error: %s", exc)


    def _extract_top_events(self, traders: list[dict]) -> list[dict]:
        """Derive representative events to research from trader niches."""
        niche_counts: dict[str, int] = {}
        for t in traders:
            n = t.get("primary_niche", "Other")
            niche_counts[n] = niche_counts.get(n, 0) + 1

        # Map top niches to representative events
        niche_events = {
            "NBA": {"title": "NBA Finals 2025 winner", "niche": "NBA"},
            "Politics": {"title": "US Senate control 2026 elections", "niche": "Politics"},
            "Crypto": {"title": "Bitcoin price prediction end of 2025", "niche": "Crypto"},
            "Finance": {"title": "Fed interest rate decision 2025", "niche": "Finance"},
            "Weather": {"title": "Atlantic hurricane season 2025", "niche": "Weather"},
            "NFL": {"title": "Super Bowl LX winner 2026", "niche": "NFL"},
            "Technology": {"title": "OpenAI GPT-5 release date", "niche": "Technology"},
        }
        top_niches = sorted(niche_counts, key=lambda k: niche_counts[k], reverse=True)
        return [niche_events[n] for n in top_niches if n in niche_events]

    def _display_trader_table(self, traders: list[dict]) -> None:
        table = Table(title="🏆 Top Traders Discovered", show_header=True, header_style="bold magenta")
        table.add_column("Platform", style="cyan", width=12)
        table.add_column("Trader ID", style="dim", width=20)
        table.add_column("Score", justify="right", width=8)
        table.add_column("Win Rate", justify="right", width=10)
        table.add_column("Primary Niche", width=16)
        table.add_column("Recommendation", width=14)

        sorted_traders = sorted(traders, key=lambda t: t.get("score", 0), reverse=True)
        for t in sorted_traders[:15]:
            # Support both old (address/trader_id) and new (id) schema
            tid = t.get("id", t.get("address", t.get("trader_id", "?")))
            short_id = tid[:18] + "…" if len(tid) > 18 else tid
            score = t.get("score", 0)
            score_color = "green" if score > 0.65 else "yellow" if score > 0.5 else "red"
            rec = "[green]COPY[/]" if score > 0.65 else "[yellow]WATCH[/]" if score > 0.5 else "[red]SKIP[/]"
            win_rate = t.get("win_rate", 0)
            win_rate_str = f"{win_rate:.2%}" if isinstance(win_rate, (int, float)) else str(win_rate)
            
            table.add_row(
                t.get("platform", "?"),
                short_id,
                f"[{score_color}]{score:.3f}[/]",
                win_rate_str,
                t.get("primary_niche", "?"),
                rec,
            )
        console.print(table)

    def _append_feedback(self, record: dict) -> None:
        self.trader_store.append_feedback(record)

    def _save_traders(self, traders: list[dict]) -> None:
        """Save traders with merge and backup."""
        success = self.trader_store.save(traders, mode="merge")
        if success:
            self._traders = traders
            logger.info("Trader persistence: saved %d traders", len(traders))
        else:
            logger.error("Failed to persist traders")

    def _load_traders(self) -> list[dict]:
        """Load existing traders from persistent storage."""
        return self.trader_store.load()

    async def close(self) -> None:
        await self.llm.close()
        await self.poly_agent.close()
        await self.kalshi_agent.close()
