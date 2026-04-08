"""
tools/llm_client.py
OpenRouter LLM client — Hermes-style tool-calling interface.
Supports streaming, tool definitions, and automatic retries.
"""
from __future__ import annotations

import json
import logging
import os
from typing import Any

import httpx
from tenacity import retry, stop_after_attempt, wait_exponential

logger = logging.getLogger(__name__)

OPENROUTER_BASE = "https://openrouter.ai/api/v1"
OPENROUTER_CHAT_ENDPOINT = f"{OPENROUTER_BASE}/chat/completions"
DEFAULT_MODEL = os.getenv("OPENROUTER_MODEL", "mistralai/mistral-7b-instruct:free")


class LLMClient:
    """Thin async wrapper around the OpenRouter /chat/completions endpoint."""

    def __init__(
        self,
        api_key: str | None = None,
        model: str = DEFAULT_MODEL,
        timeout: float = 60.0,
    ) -> None:
        self.api_key = api_key or os.getenv("OPENROUTER_API_KEY", "")
        self.model = model
        self.base_url = OPENROUTER_BASE
        
        # Validate API key is present
        if not self.api_key:
            logger.error("OPENROUTER_API_KEY not set in environment or constructor")
            raise ValueError("OPENROUTER_API_KEY is required. Set it in .env or pass api_key parameter.")
        
        self._client = httpx.AsyncClient(
            timeout=timeout,
        )
        
        logger.info(
            "LLMClient initialized | model=%s | endpoint=%s",
            self.model,
            OPENROUTER_CHAT_ENDPOINT,
        )

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=2, max=10),
        reraise=True,
    )
    async def chat(
        self,
        messages: list[dict],
        tools: list[dict] | None = None,
        temperature: float = 0.2,
        max_tokens: int = 2048,
    ) -> dict:
        """
        Send a chat request to OpenRouter.

        Returns the full response dict. Call `.extract_text()` or
        `.extract_tool_calls()` on the result helper.
        """
        payload: dict[str, Any] = {
            "model": self.model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
        }
        if tools:
            payload["tools"] = tools
            payload["tool_choice"] = "auto"

        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "HTTP-Referer": "http://localhost",
            "X-Title": "CrowdWisdomTradingAgent",
            "Content-Type": "application/json",
        }

        logger.info(
            "LLM request | endpoint=%s | model=%s | messages=%d | tools=%d",
            OPENROUTER_CHAT_ENDPOINT,
            self.model,
            len(messages),
            len(tools) if tools else 0,
        )
        logger.debug("LLM payload: %s", json.dumps(payload, default=str)[:200])

        try:
            resp = await self._client.post(
                OPENROUTER_CHAT_ENDPOINT,
                json=payload,
                headers=headers,
            )
            resp.raise_for_status()
            data = resp.json()
            
            logger.info(
                "LLM response | status=%d | tokens_used=%s | finish_reason=%s",
                resp.status_code,
                data.get("usage", {}).get("total_tokens", "?"),
                data.get("choices", [{}])[0].get("finish_reason", "?"),
            )
            logger.debug("LLM response object: %s", json.dumps(data, default=str)[:300])
            
            return data
        except httpx.HTTPStatusError as e:
            logger.error(
                "LLM HTTP error | status=%d | endpoint=%s | response=%s",
                e.response.status_code,
                OPENROUTER_CHAT_ENDPOINT,
                e.response.text[:500],
            )
            raise
        except Exception as e:
            logger.error(
                "LLM request failed | error=%s | model=%s | endpoint=%s",
                str(e),
                self.model,
                OPENROUTER_CHAT_ENDPOINT,
            )
            raise

    async def simple(self, prompt: str, system: str = "") -> str:
        """Convenience: single-turn text completion."""
        messages = []
        if system:
            messages.append({"role": "system", "content": system})
        messages.append({"role": "user", "content": prompt})
        resp = await self.chat(messages)
        return _extract_text(resp)

    async def close(self) -> None:
        await self._client.aclose()

    async def __aenter__(self):
        return self

    async def __aexit__(self, *_):
        await self.close()



def _extract_text(response: dict) -> str:
    try:
        return response["choices"][0]["message"]["content"] or ""
    except (KeyError, IndexError):
        return ""


def _extract_tool_calls(response: dict) -> list[dict]:
    try:
        return response["choices"][0]["message"].get("tool_calls") or []
    except (KeyError, IndexError):
        return []


def parse_json_response(text: str) -> Any:
    """Strip markdown fences and parse JSON."""
    text = text.strip()
    if text.startswith("```"):
        lines = text.splitlines()
        text = "\n".join(lines[1:-1] if lines[-1].strip() == "```" else lines[1:])
    return json.loads(text)
