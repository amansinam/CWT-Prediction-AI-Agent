"""
main.py
Entry point for CrowdWisdomTrading Prediction AI Agent System.

Usage:
  python main.py                          # Full pipeline
  python main.py --mode chat              # Interactive chat
  python main.py --mode polymarket        # Polymarket only
  python main.py --mode kalshi            # Kalshi only
  python main.py --mode research --query "NBA Finals 2025"
  python main.py --top-n 20              # Discover more traders
"""
from __future__ import annotations

import argparse
import asyncio
import logging
import os
import sys
from pathlib import Path

from dotenv import load_dotenv
from rich.console import Console
from rich.logging import RichHandler

def _ensure_log_dir() -> bool:
    Path(os.getenv("LOG_DIR", "./logs")).mkdir(parents=True, exist_ok=True)
    return True

load_dotenv()

LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO").upper()
logging.basicConfig(
    level=LOG_LEVEL,
    format="%(message)s",
    datefmt="[%X]",
    handlers=[
        RichHandler(rich_tracebacks=True, show_path=False),
        logging.FileHandler(
            Path(os.getenv("LOG_DIR", "./logs")) / "crowdwisdom.log",
            mode="a",
            encoding="utf-8",
        ) if Path(os.getenv("LOG_DIR", "./logs")).exists() or _ensure_log_dir() else logging.NullHandler(),
    ],
)





logger = logging.getLogger(__name__)
console = Console()



def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        description="CrowdWisdomTrading — Prediction Market AI Agent System",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python main.py                             Run full discovery + research pipeline
  python main.py --mode chat                 Interactive copy-trade chat
  python main.py --mode polymarket           Polymarket trader discovery only
  python main.py --mode kalshi               Kalshi trader discovery only
  python main.py --mode research \\
      --query "NBA Finals 2025" \\
      --niche NBA                            Research a specific event
  python main.py --top-n 20 --no-research   Fast run, skip RAG enrichment
        """,
    )
    p.add_argument(
        "--mode",
        choices=["full", "chat", "polymarket", "kalshi", "research", "demo", "recommendation"],
        default="full",
        help="Pipeline mode to run (default: full)",
    )
    p.add_argument("--top-n", type=int, default=10, help="Number of traders to discover per platform")
    p.add_argument("--query", type=str, default="", help="Event query for research/recommendation mode")
    p.add_argument("--niche", type=str, default="Other", help="Niche for research mode")
    p.add_argument("--no-research", action="store_true", help="Skip RAG enrichment step")
    p.add_argument("--json-output", action="store_true", help="Print final results as JSON")
    return p



async def run_full(args: argparse.Namespace) -> None:
    from orchestrator import Orchestrator
    orch = Orchestrator()
    try:
        results = await orch.run_full_pipeline(top_n=args.top_n)
        if args.json_output:
            import json
            print(json.dumps(results, indent=2, default=str))
    finally:
        await orch.close()


async def run_chat(args: argparse.Namespace) -> None:
    from orchestrator import Orchestrator
    orch = Orchestrator()
    try:
        await orch.chat_loop()
    finally:
        await orch.close()


async def run_polymarket(args: argparse.Namespace) -> None:
    import json
    from tools.llm_client import LLMClient
    from agents.polymarket_agent import PolymarketTrackerAgent

    llm = LLMClient()
    agent = PolymarketTrackerAgent(llm)
    try:
        console.print("[bold cyan]Discovering Polymarket traders...")
        traders = await agent.discover_traders(top_n=args.top_n)
        console.print(f"Found [green]{len(traders)}[/] traders")
        if args.json_output:
            print(json.dumps(traders, indent=2, default=str))
        else:
            for t in traders:
                console.print(f"  {t.get('address','?')[:20]}… score={t.get('score',0):.3f} win_rate={t.get('win_rate','?')}")
    finally:
        await agent.close()
        await llm.close()


async def run_kalshi(args: argparse.Namespace) -> None:
    import json
    from tools.llm_client import LLMClient
    from agents.kalshi_agent import KalshiTrackerAgent

    llm = LLMClient()
    agent = KalshiTrackerAgent(llm)
    try:
        console.print("[bold cyan]Discovering Kalshi traders...")
        traders = await agent.discover_traders(top_n=args.top_n)
        console.print(f"Found [green]{len(traders)}[/] traders")
        if args.json_output:
            print(json.dumps(traders, indent=2, default=str))
        else:
            for t in traders:
                console.print(f"  {t.get('trader_id','?')[:20]}… score={t.get('score',0):.3f} niches={t.get('active_niches','?')}")
    finally:
        await agent.close()
        await llm.close()


async def run_research(args: argparse.Namespace) -> None:
    from tools.llm_client import LLMClient
    from agents.research_agent import ResearchAgent
    from rag.store import RAGStore

    if not args.query:
        console.print("[red]--query is required for research mode[/]")
        sys.exit(1)

    llm = LLMClient()
    rag = RAGStore()
    agent = ResearchAgent(llm, rag)
    try:
        console.print(f"[bold cyan]Researching: {args.query} (niche: {args.niche})")
        summary = await agent.research_event(args.query, args.niche)
        console.print(f"\n[bold green]Research Summary:[/]\n{summary}")
        console.print(f"\n[dim]RAG store: {len(rag)} docs[/]")
    finally:
        await llm.close()


async def run_demo(args: argparse.Namespace) -> None:
    """Demo mode — uses mock data, no API keys required."""
    import json
    from tools.llm_client import LLMClient
    from agents.polymarket_agent import _mock_traders, _mock_leaderboard
    from agents.kalshi_agent import _mock_kalshi_traders
    from agents.niche_agent import NicheMappingAgent
    from agents.chat_agent import ChatAgent
    from rag.store import RAGStore

    console.rule("[bold blue]CrowdWisdomTrading — DEMO MODE")
    console.print("[dim]Using mock data. No API keys required for demo.[/]\n")

    llm = LLMClient()
    rag = RAGStore()

    # Load mock traders
    poly = _mock_traders("polymarket")
    kalshi = _mock_kalshi_traders()
    all_traders = poly + kalshi

    # Map niches using keyword matching (no LLM needed)
    niche_agent = NicheMappingAgent(llm)

    # Add mock market titles for classification
    poly[0]["market_titles"] = ["Will Trump win 2024 election", "Senate Democrats majority"]
    poly[1]["market_titles"] = ["Lakers win NBA championship", "Celtics finals"]
    poly[2]["market_titles"] = ["Bitcoin above 100k", "ETH price prediction"]

    enriched = await niche_agent.map_traders(all_traders)

    # Display table
    from orchestrator import Orchestrator
    orch = Orchestrator.__new__(Orchestrator)
    orch._display_trader_table(enriched)

    # Seed mock RAG
    rag.add_many([
        {
            "title": "NBA Finals 2025: Celtics favored",
            "snippet": "Boston Celtics are heavy favorites heading into the 2025 NBA Finals at 65% on Polymarket.",
            "source": "mock",
            "event": "NBA Finals 2025",
            "niche": "NBA",
        },
        {
            "title": "Bitcoin ETF inflows accelerate",
            "snippet": "Spot Bitcoin ETFs saw record inflows in Q2 2025, pushing BTC above $95k.",
            "source": "mock",
            "event": "Bitcoin price 2025",
            "niche": "Crypto",
        },
    ])

    # Demo chat
    chat_agent = ChatAgent(llm, rag, enriched)
    console.print("\n[bold green]Demo Chat Session:[/]")

    demo_questions = [
        "Who are the top 3 traders I should copy?",
        "Which Polymarket traders are best for NBA markets?",
        "What do you know about the NBA Finals 2025?",
    ]

    for q in demo_questions:
        console.print(f"\n[bold blue]User:[/] {q}")
        try:
            with console.status("Thinking..."):
                answer = await chat_agent.chat(q)
            console.print(f"[bold green]CrowdWisdom:[/] {answer[:500]}...")
        except Exception as exc:
            console.print(f"[red]LLM error (check OPENROUTER_API_KEY): {exc}[/]")
            console.print("[dim]Demo continues with mock response...[/]")

    await llm.close()
    console.rule("[bold green]Demo Complete")


async def run_recommendation(args: argparse.Namespace) -> None:
    """Recommendation mode — recommend trader for a given event."""
    import json
    from orchestrator import Orchestrator

    if not args.query:
        args.query = console.input("[bold blue]Enter event query:[/bold blue] ").strip()

    if not args.query:
        console.print("[red]Event query required for recommendation mode[/red]")
        return

    orch = Orchestrator()
    try:
        console.print(f"\n[bold cyan]Processing: {args.query}[/]")
        with console.status("[bold green]Analyzing traders and generating recommendation..."):
            result = await orch.recommend_trader(args.query)

        if "error" in result:
            console.print(f"[red]Error:[/] {result['error']}")
        else:
            # Display recommendation with details
            console.print("\n" + "=" * 70)
            console.print("[bold green]FINAL RECOMMENDATION[/]")
            console.print("=" * 70)
            console.print(f"[cyan]Event:[/] {result.get('event')}")
            console.print(f"[cyan]Niche:[/] [bold yellow]{result.get('niche')}[/]")
            console.print(f"[cyan]Recommended Trader:[/] [bold green]{result.get('recommended_trader_id')}[/]")
            console.print(f"[cyan]Platform:[/] {result.get('platform')}")
            console.print(f"[cyan]Win Rate:[/] [bold green]{result.get('win_rate', 0):.1%}[/]")
            console.print(f"[cyan]Consistency Score:[/] {result.get('score', 0):.3f}")
            console.print(f"[cyan]Confidence:[/] [bold yellow]{result.get('confidence', 0):.0%}[/]")
            console.print(f"[cyan]Reason:[/] {result.get('reason')}")
            console.print("=" * 70 + "\n")

        if args.json_output:
            print(json.dumps(result, indent=2, default=str))
    finally:
        await orch.close()



async def main() -> None:
    # Ensure directories exist
    for d in ["./data", "./logs"]:
        Path(d).mkdir(parents=True, exist_ok=True)

    parser = build_parser()
    args = parser.parse_args()

    mode_map = {
        "full": run_full,
        "chat": run_chat,
        "polymarket": run_polymarket,
        "kalshi": run_kalshi,
        "research": run_research,
        "demo": run_demo,
        "recommendation": run_recommendation,
    }

    runner = mode_map[args.mode]
    await runner(args)


if __name__ == "__main__":
    asyncio.run(main())
