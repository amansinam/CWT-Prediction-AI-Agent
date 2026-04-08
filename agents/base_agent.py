"""
agents/base_agent.py
Base Hermes-style ReAct agent with tool-calling loop.
Inspired by NousResearch/hermes-agent's skill / tool architecture.

The agent:
  1. Receives a task
  2. Calls the LLM with its system prompt + tool definitions
  3. Executes any requested tool calls
  4. Feeds results back and repeats until the LLM produces a final answer
  5. Returns the final text response
"""
from __future__ import annotations

import json
import logging
from typing import Any, Callable, Coroutine

from tools.llm_client import LLMClient, _extract_text, _extract_tool_calls

logger = logging.getLogger(__name__)

# Maximum tool-call rounds before we force a final answer
MAX_ROUNDS = 6

ToolFn = Callable[..., Coroutine[Any, Any, Any]]


class Tool:
    """Descriptor for an agent tool (function + OpenAI schema)."""

    def __init__(self, name: str, description: str, parameters: dict, fn: ToolFn) -> None:
        self.name = name
        self.description = description
        self.parameters = parameters
        self.fn = fn

    def to_schema(self) -> dict:
        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": self.parameters,
            },
        }


class BaseAgent:
    """
    Hermes-style tool-calling agent base class.
    Subclasses register tools and define their system prompt.
    """

    name: str = "BaseAgent"
    system_prompt: str = "You are a helpful assistant."

    def __init__(self, llm: LLMClient) -> None:
        self.llm = llm
        self._tools: dict[str, Tool] = {}

    def register_tool(self, tool: Tool) -> None:
        self._tools[tool.name] = tool
        logger.debug("[%s] registered tool: %s", self.name, tool.name)

    @property
    def tool_schemas(self) -> list[dict]:
        return [t.to_schema() for t in self._tools.values()]

    async def run(self, task: str, context: dict | None = None) -> str:
        """
        Execute the agent ReAct loop for the given task.
        Returns final text answer.
        """
        logger.info("[%s] Starting task: %.80s...", self.name, task)
        messages: list[dict] = [
            {"role": "system", "content": self._build_system(context)},
            {"role": "user", "content": task},
        ]

        for round_num in range(MAX_ROUNDS):
            response = await self.llm.chat(
                messages=messages,
                tools=self.tool_schemas if self._tools else None,
            )

            tool_calls = _extract_tool_calls(response)
            text = _extract_text(response)

            # Append assistant message
            assistant_msg: dict[str, Any] = {
                "role": "assistant",
                "content": text or "",
            }
            if tool_calls:
                assistant_msg["tool_calls"] = tool_calls
            messages.append(assistant_msg)

            if not tool_calls:
                # No more tool calls → agent is done
                logger.info("[%s] Completed in %d round(s)", self.name, round_num + 1)
                return text

            # Execute each tool call and feed results back
            for call in tool_calls:
                fn_name = call["function"]["name"]
                raw_args = call["function"].get("arguments", "{}")
                args = json.loads(raw_args) if isinstance(raw_args, str) else raw_args
                call_id = call.get("id", fn_name)

                logger.debug("[%s] Calling tool: %s(%s)", self.name, fn_name, args)
                try:
                    result = await self._dispatch(fn_name, args)
                except Exception as exc:
                    result = {"error": str(exc)}
                    logger.warning("[%s] Tool %s failed: %s", self.name, fn_name, exc)

                messages.append(
                    {
                        "role": "tool",
                        "tool_call_id": call_id,
                        "name": fn_name,
                        "content": json.dumps(result, default=str),
                    }
                )

        # If we exceeded max rounds, ask for a final summary
        logger.warning("[%s] Max rounds reached, forcing final answer", self.name)
        messages.append(
            {"role": "user", "content": "Please provide your final answer now."}
        )
        final = await self.llm.chat(messages=messages)
        return _extract_text(final)

    async def _dispatch(self, name: str, args: dict) -> Any:
        tool = self._tools.get(name)
        if not tool:
            raise ValueError(f"Unknown tool: {name}")
        return await tool.fn(**args)

    def _build_system(self, context: dict | None) -> str:
        base = self.system_prompt
        if context:
            ctx_str = json.dumps(context, indent=2, default=str)
            base += f"\n\n## Context\n```json\n{ctx_str}\n```"
        return base
