"""
tools/apify_tools.py
Apify integration for web scraping and RAG enrichment.
Uses Apify's free-tier actors: Google Search Scraper, Website Content Crawler.
"""
from __future__ import annotations

import logging
import os
from typing import Any

from apify_client import ApifyClient

logger = logging.getLogger(__name__)

APIFY_TOKEN = os.getenv("APIFY_TOKEN", "")

# Apify actor IDs (free/cheap actors)
GOOGLE_SEARCH_ACTOR = "apify/google-search-scraper"
WEBSITE_CRAWLER_ACTOR = "apify/website-content-crawler"
TWITTER_SCRAPER_ACTOR = "apidojo/twitter-user-scraper"


def _get_client() -> ApifyClient:
    token = APIFY_TOKEN or os.getenv("APIFY_TOKEN", "")
    if not token:
        raise ValueError(
            "APIFY_TOKEN not set. Get a free token at https://apify.com"
        )
    return ApifyClient(token)


async def search_event_info(query: str, max_results: int = 5) -> list[dict]:
    """
    Use Apify's Google Search Scraper to gather current info about a
    prediction market event.

    Returns list of {title, url, snippet} dicts.
    """
    logger.info("Apify search: %s", query)
    client = _get_client()

    try:
        run_input = {
            "queries": query,
            "maxPagesPerQuery": 1,
            "resultsPerPage": max_results,
            "mobileResults": False,
            "languageCode": "en",
            "countryCode": "us",
            "includeUnfilteredResults": False,
            "saveHtml": False,
            "saveHtmlToKeyValueStore": False,
        }

        run = client.actor(GOOGLE_SEARCH_ACTOR).call(run_input=run_input)
        results = []

        for item in client.dataset(run["defaultDatasetId"]).iterate_items():
            organic = item.get("organicResults", [])
            for r in organic[:max_results]:
                results.append(
                    {
                        "title": r.get("title", ""),
                        "url": r.get("url", ""),
                        "snippet": r.get("description", ""),
                        "source": "google_search",
                    }
                )
        logger.info("Apify returned %d search results", len(results))
        return results

    except Exception as exc:
        logger.error("Apify search failed: %s", exc)
        return _mock_search_results(query)  # fallback for demo


async def crawl_url(url: str, max_depth: int = 0) -> list[dict]:
    """
    Use Apify Website Content Crawler to extract clean text from a URL.
    max_depth=0 means only crawl the given page.

    Returns list of {url, title, text} dicts.
    """
    logger.info("Apify crawl: %s", url)
    client = _get_client()

    try:
        run_input = {
            "startUrls": [{"url": url}],
            "maxCrawlingDepth": max_depth,
            "maxPagesPerCrawl": 3,
            "proxyConfiguration": {"useApifyProxy": True},
        }
        run = client.actor(WEBSITE_CRAWLER_ACTOR).call(run_input=run_input)
        results = []
        for item in client.dataset(run["defaultDatasetId"]).iterate_items():
            results.append(
                {
                    "url": item.get("url", url),
                    "title": item.get("title", ""),
                    "text": item.get("text", "")[:2000],  # cap per page
                    "source": "website_crawler",
                }
            )
        return results
    except Exception as exc:
        logger.error("Apify crawl failed: %s", exc)
        return []



def _mock_search_results(query: str) -> list[dict]:
    """Return placeholder results when Apify token is not available."""
    logger.warning("Using mock Apify results (set APIFY_TOKEN for real data)")
    return [
        {
            "title": f"[Mock] Latest news on: {query}",
            "url": "https://example.com/news",
            "snippet": (
                f"This is a placeholder result for '{query}'. "
                "In production, real Apify search results would appear here."
            ),
            "source": "mock",
        }
    ]


async def enrich_event(event_title: str, niche: str) -> list[dict]:
    """
    High-level helper: search for current event info and return
    structured chunks ready for the RAG store.
    """
    queries = [
        f"{event_title} prediction market odds",
        f"{event_title} {niche} latest news 2025",
    ]
    all_results: list[dict] = []
    for q in queries:
        results = await search_event_info(q, max_results=3)
        all_results.extend(results)

    # Deduplicate by URL
    seen: set[str] = set()
    unique: list[dict] = []
    for r in all_results:
        if r["url"] not in seen:
            seen.add(r["url"])
            unique.append({**r, "event": event_title, "niche": niche})

    return unique
