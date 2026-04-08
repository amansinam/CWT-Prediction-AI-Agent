"""
rag/store.py
Lightweight in-memory + JSON-persisted RAG (Retrieval-Augmented Generation) store.
Stores event research chunks and provides keyword + recency-based retrieval.
"""
from __future__ import annotations

import json
import logging
import os
import time
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)


class RAGStore:
    """
    Simple document store for prediction market event knowledge.
    Documents are chunks from Apify scraped pages.
    Persistence: JSON file on disk.
    """

    def __init__(self, path: str | None = None) -> None:
        self._path = Path(path or os.getenv("DATA_DIR", "./data") + "/rag_store.json")
        self._docs: list[dict] = []
        self._load()


    def add(self, doc: dict) -> None:
        """Add a single research document chunk."""
        doc.setdefault("ts", time.time())
        self._docs.append(doc)
        logger.debug("RAG: added doc from %s", doc.get("source", "?"))

    def add_many(self, docs: list[dict]) -> None:
        for doc in docs:
            self.add(doc)
        self.save()


    def search(self, query: str, top_k: int = 5) -> list[dict]:
        """
        Keyword-based retrieval. Scores each doc by term overlap with query.
        Returns top_k most relevant docs.
        """
        query_terms = set(query.lower().split())
        scored: list[tuple[float, dict]] = []

        for doc in self._docs:
            text = " ".join([
                doc.get("title", ""),
                doc.get("snippet", ""),
                doc.get("text", ""),
                doc.get("event", ""),
                doc.get("niche", ""),
            ]).lower()
            term_hits = sum(1 for t in query_terms if t in text)
            if term_hits > 0:
                scored.append((term_hits, doc))

        scored.sort(key=lambda x: x[0], reverse=True)
        return [doc for _, doc in scored[:top_k]]

    def search_by_niche(self, niche: str, top_k: int = 10) -> list[dict]:
        """Retrieve all docs matching a specific niche."""
        results = [
            d for d in self._docs
            if niche.lower() in d.get("niche", "").lower()
        ]
        return results[:top_k]

    def get_all_events(self) -> list[str]:
        """List all unique event titles in the store."""
        events: set[str] = set()
        for doc in self._docs:
            ev = doc.get("event")
            if ev:
                events.add(ev)
        return sorted(events)

    def format_context(self, docs: list[dict], max_chars: int = 3000) -> str:
        """Format retrieved docs into a readable context string for LLM prompts."""
        parts: list[str] = []
        total = 0
        for doc in docs:
            chunk = f"[{doc.get('source', 'web')}] {doc.get('title', '')}\n{doc.get('snippet', doc.get('text', ''))[:400]}"
            if total + len(chunk) > max_chars:
                break
            parts.append(chunk)
            total += len(chunk)
        return "\n\n---\n\n".join(parts)


    def save(self) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        with open(self._path, "w") as f:
            json.dump(self._docs, f, indent=2, default=str)
        logger.debug("RAG store saved: %d docs → %s", len(self._docs), self._path)

    def _load(self) -> None:
        if self._path.exists():
            try:
                with open(self._path) as f:
                    self._docs = json.load(f)
                logger.info("RAG store loaded: %d docs from %s", len(self._docs), self._path)
            except Exception as exc:
                logger.warning("RAG store load failed: %s", exc)
                self._docs = []
        else:
            self._docs = []

    def __len__(self) -> int:
        return len(self._docs)

    def stats(self) -> dict:
        niches: dict[str, int] = {}
        for doc in self._docs:
            n = doc.get("niche", "unknown")
            niches[n] = niches.get(n, 0) + 1
        return {"total_docs": len(self._docs), "by_niche": niches, "events": self.get_all_events()}
