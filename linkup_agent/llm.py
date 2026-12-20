"""Claude calls with a fixed JSON reply shape, and their cost at list price."""

from __future__ import annotations

import json
import time
from dataclasses import dataclass
from typing import Protocol

from .config import ANTHROPIC_BASE_URL, HAIKU, HAIKU_LONG_PRICES, HAIKU_LONG_PROMPT, MODEL_PRICES


@dataclass
class ModelReply:
    data: dict
    input_tokens: int
    output_tokens: int
    cache_read_tokens: int
    cost: float
    seconds: float
    model: str


class ModelError(RuntimeError):
    """The model returned no usable JSON (refusal, truncation or invalid output). The call is still billed."""

    def __init__(self, message: str, cost: float = 0.0, input_tokens: int = 0, output_tokens: int = 0) -> None:
        super().__init__(message)
        self.cost = cost
        self.input_tokens = input_tokens
        self.output_tokens = output_tokens


class ModelClient(Protocol):
    async def ask(self, *, step: str, model: str, system: str, user: str, schema: dict, max_tokens: int, effort: str) -> ModelReply: ...


def price(model: str, *, input_tokens: int, output_tokens: int, cache_read_tokens: int = 0, cache_write_tokens: int = 0) -> float:
    """List price in dollars. Haiku 5.5 prompts over 100k tokens pay the higher rate."""
    rate_in, rate_out, rate_cache = MODEL_PRICES[model]
    prompt = input_tokens + cache_read_tokens + cache_write_tokens
    if model == HAIKU and prompt > HAIKU_LONG_PROMPT:
        rate_in, rate_out, rate_cache = HAIKU_LONG_PRICES
    total = input_tokens * rate_in + cache_read_tokens * rate_cache + cache_write_tokens * rate_in * 1.25 + output_tokens * rate_out
    return total / 1_000_000


class AnthropicModel:
    """Claude through the official SDK. The base URL is pinned so a stray ANTHROPIC_BASE_URL cannot redirect calls."""

    def __init__(self, api_key: str | None = None, base_url: str = ANTHROPIC_BASE_URL) -> None:
        import anthropic

        kwargs = {"base_url": base_url}
        if api_key:
            kwargs["api_key"] = api_key
        self.client = anthropic.AsyncAnthropic(**kwargs)

    async def ask(self, *, step: str, model: str, system: str, user: str, schema: dict, max_tokens: int, effort: str) -> ModelReply:
        start = time.monotonic()
        response = await self.client.messages.create(
            model=model,
            max_tokens=max_tokens,
            system=system,
            messages=[{"role": "user", "content": user}],
            output_config={"effort": effort, "format": {"type": "json_schema", "schema": schema}},
        )
        usage = response.usage
        cache_read = getattr(usage, "cache_read_input_tokens", 0) or 0
        cache_write = getattr(usage, "cache_creation_input_tokens", 0) or 0
        cost = price(
            model,
            input_tokens=usage.input_tokens,
            output_tokens=usage.output_tokens,
            cache_read_tokens=cache_read,
            cache_write_tokens=cache_write,
        )
        if response.stop_reason in ("refusal", "max_tokens"):
            raise ModelError(f"{step}: stop_reason={response.stop_reason}", cost, usage.input_tokens, usage.output_tokens)
        text = next((block.text for block in response.content if block.type == "text"), "")
        try:
            data = json.loads(text)
        except json.JSONDecodeError as exc:
            raise ModelError(f"{step}: invalid JSON ({exc})", cost, usage.input_tokens, usage.output_tokens) from exc
        return ModelReply(data, usage.input_tokens, usage.output_tokens, cache_read, cost, time.monotonic() - start, model)
