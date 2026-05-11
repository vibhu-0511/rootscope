"""OpenAI provider — GPT-5 / GPT-5-mini."""

from __future__ import annotations

from typing import Any, AsyncIterator

from openai import AsyncOpenAI

from app.providers.llm.base import LLMProvider, LLMResponse, Message

_COST: dict[str, tuple[float, float]] = {
    "gpt-4o": (5.0, 15.0),
    "gpt-4o-mini": (0.15, 0.60),
    "gpt-5": (10.0, 30.0),
    "gpt-5-mini": (0.30, 1.20),
}


class OpenAIProvider(LLMProvider):
    def __init__(self, api_key: str, model: str = "gpt-4o") -> None:
        self._client = AsyncOpenAI(api_key=api_key)
        self._model = model

    @property
    def name(self) -> str:
        return "openai"

    @property
    def model(self) -> str:
        return self._model

    async def health_check(self) -> bool:
        try:
            models = await self._client.models.list()
            return any(m.id == self._model for m in models.data)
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
        msgs = messages
        if system:
            msgs = [Message(role="system", content=system)] + list(messages)
        kwargs: dict[str, Any] = dict(
            model=self._model,
            messages=self._msgs(msgs),
            temperature=temperature,
            max_tokens=max_tokens,
        )
        if tools:
            kwargs["tools"] = tools
            kwargs["tool_choice"] = "auto"

        r = await self._client.chat.completions.create(**kwargs)
        choice = r.choices[0]
        usage = r.usage
        in_tok = usage.prompt_tokens if usage else 0
        out_tok = usage.completion_tokens if usage else 0
        c_in, c_out = _COST.get(self._model, (5.0, 15.0))
        cost = (in_tok * c_in + out_tok * c_out) / 1_000_000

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
