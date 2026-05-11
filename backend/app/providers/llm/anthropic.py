"""Anthropic provider — Claude Sonnet 4.6 / Opus 4.7 / Haiku 4.5.

Enables prompt caching via cache_control on system prompt + retrieved docs.
"""

from __future__ import annotations

from typing import Any, AsyncIterator

import anthropic as sdk

from app.providers.llm.base import LLMProvider, LLMResponse, Message

# Cost per 1M tokens (input / output / cache-write / cache-read)
_COST: dict[str, tuple[float, float, float, float]] = {
    "claude-sonnet-4-6": (3.0, 15.0, 3.75, 0.30),
    "claude-haiku-4-5": (0.80, 4.0, 1.0, 0.08),
    "claude-opus-4-7": (15.0, 75.0, 18.75, 1.50),
}


def _to_anthropic(messages: list[Message]) -> list[dict[str, Any]]:
    out = []
    for m in messages:
        if m.role == "system":
            continue  # system handled separately
        d: dict[str, Any] = {"role": m.role, "content": m.content}
        if m.tool_calls:
            d["content"] = m.tool_calls  # tool_use blocks
        if m.tool_call_id:
            d["role"] = "user"
            d["content"] = [{"type": "tool_result", "tool_use_id": m.tool_call_id,
                              "content": m.content}]
        out.append(d)
    return out


class AnthropicProvider(LLMProvider):
    def __init__(self, api_key: str, model: str = "claude-sonnet-4-6") -> None:
        self._client = sdk.AsyncAnthropic(api_key=api_key)
        self._model = model

    @property
    def name(self) -> str:
        return "anthropic"

    @property
    def model(self) -> str:
        return self._model

    async def health_check(self) -> bool:
        try:
            r = await self._client.messages.create(
                model=self._model,
                max_tokens=1,
                messages=[{"role": "user", "content": "ping"}],
            )
            return r.stop_reason is not None
        except Exception:
            return False

    def _system(self, messages: list[Message]) -> list[dict[str, Any]] | str:
        sys_msgs = [m for m in messages if m.role == "system"]
        if not sys_msgs:
            return ""
        # Mark system prompt for prompt caching (ephemeral = 5-min TTL)
        return [
            {
                "type": "text",
                "text": "\n\n".join(m.content for m in sys_msgs),
                "cache_control": {"type": "ephemeral"},
            }
        ]

    async def complete(
        self,
        messages: list[Message],
        *,
        system: str | None = None,
        tools: list[dict[str, Any]] | None = None,
        temperature: float = 0.0,
        max_tokens: int = 4096,
    ) -> LLMResponse:
        msgs = messages
        if system:
            msgs = [Message(role="system", content=system)] + list(messages)
        kwargs: dict[str, Any] = dict(
            model=self._model,
            max_tokens=max_tokens,
            temperature=temperature,
            system=self._system(msgs),
            messages=_to_anthropic(msgs),
        )
        if tools:
            kwargs["tools"] = tools

        r = await self._client.messages.create(**kwargs)

        usage = r.usage
        in_tok = usage.input_tokens
        out_tok = usage.output_tokens
        cached = getattr(usage, "cache_read_input_tokens", 0) or 0
        cache_write = getattr(usage, "cache_creation_input_tokens", 0) or 0

        costs = _COST.get(self._model, (3.0, 15.0, 3.75, 0.30))
        cost = (
            (in_tok - cached) * costs[0]
            + out_tok * costs[1]
            + cache_write * costs[2]
            + cached * costs[3]
        ) / 1_000_000

        content = ""
        tool_calls = []
        for block in r.content:
            if block.type == "text":
                content = block.text
            elif block.type == "tool_use":
                tool_calls.append({"id": block.id, "name": block.name, "input": block.input})

        return LLMResponse(
            content=content,
            model=self._model,
            tokens_input=in_tok,
            tokens_output=out_tok,
            tokens_cached=cached,
            estimated_cost_usd=cost,
            tool_calls=tool_calls,
        )

    async def stream(
        self,
        messages: list[Message],
        *,
        temperature: float = 0.0,
        max_tokens: int = 4096,
    ) -> AsyncIterator[str]:
        async with self._client.messages.stream(
            model=self._model,
            max_tokens=max_tokens,
            temperature=temperature,
            system=self._system(messages),
            messages=_to_anthropic(messages),
        ) as stream:
            async for text in stream.text_stream:
                yield text
