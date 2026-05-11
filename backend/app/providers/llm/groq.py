"""Groq provider — free-tier hosted (30 req/min, fast inference)."""

from __future__ import annotations

from typing import Any, AsyncIterator

from groq import AsyncGroq

from app.providers.llm.base import LLMProvider, LLMResponse, Message

# Approximate cost per 1k tokens (Groq free tier = $0 up to limits)
_COST_PER_1K: dict[str, tuple[float, float]] = {
    "llama-3.3-70b-versatile": (0.0, 0.0),
    "llama-3.1-8b-instant": (0.0, 0.0),
}


class GroqProvider(LLMProvider):
    def __init__(self, api_key: str, model: str = "llama-3.3-70b-versatile") -> None:
        self._client = AsyncGroq(api_key=api_key)
        self._model = model

    @property
    def name(self) -> str:
        return "groq"

    @property
    def model(self) -> str:
        return self._model

    async def health_check(self) -> bool:
        try:
            models = await self._client.models.list()
            return len(models.data) > 0
        except Exception:
            return False

    def _msgs(self, messages: list[Message]) -> list[dict[str, Any]]:
        out = []
        for m in messages:
            d: dict[str, Any] = {"role": m.role, "content": m.content}
            if m.tool_calls:
                d["tool_calls"] = m.tool_calls
            if m.tool_call_id:
                d["tool_call_id"] = m.tool_call_id
            out.append(d)
        return out

    async def complete(
        self,
        messages: list[Message],
        *,
        system: str | None = None,
        tools: list[dict[str, Any]] | None = None,
        temperature: float = 0.0,
        max_tokens: int = 4096,
    ) -> LLMResponse:
        msgs = self._msgs(messages)
        if system:
            msgs = [{"role": "system", "content": system}] + msgs
        kwargs: dict[str, Any] = dict(
            model=self._model,
            messages=msgs,
            temperature=temperature,
            max_tokens=max_tokens,
        )
        if tools:
            kwargs["tools"] = tools
            kwargs["tool_choice"] = "auto"

        r = await self._client.chat.completions.create(**kwargs)
        choice = r.choices[0]
        usage = r.usage or type("u", (), {"prompt_tokens": 0, "completion_tokens": 0})()
        in_tok, out_tok = usage.prompt_tokens, usage.completion_tokens
        cost_in, cost_out = _COST_PER_1K.get(self._model, (0.0, 0.0))
        cost = (in_tok * cost_in + out_tok * cost_out) / 1000

        tool_calls = []
        if choice.message.tool_calls:
            tool_calls = [tc.model_dump() for tc in choice.message.tool_calls]

        return LLMResponse(
            content=choice.message.content or "",
            model=self._model,
            tokens_input=in_tok,
            tokens_output=out_tok,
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
        stream = await self._client.chat.completions.create(
            model=self._model,
            messages=self._msgs(messages),
            temperature=temperature,
            max_tokens=max_tokens,
            stream=True,
        )
        async for chunk in stream:
            delta = chunk.choices[0].delta.content
            if delta:
                yield delta
