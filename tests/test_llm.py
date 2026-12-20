import asyncio

import pytest

from linkup_agent.config import HAIKU, SONNET
from linkup_agent.llm import AnthropicModel, price
from tests.fakes import FakeModel


def test_haiku_price():
    assert price(HAIKU, input_tokens=4000, output_tokens=500) == pytest.approx(0.00065)


def test_sonnet_price_with_cache_read():
    assert price(SONNET, input_tokens=1000, output_tokens=100, cache_read_tokens=10_000) == pytest.approx(0.002 + 0.001 + 0.001)


def test_haiku_long_prompt_rate():
    short = price(HAIKU, input_tokens=100_000, output_tokens=0)
    long = price(HAIKU, input_tokens=100_001, output_tokens=0)
    assert short == pytest.approx(0.01)
    assert long == pytest.approx(100_001 * 0.50 / 1e6)


def test_unknown_model_raises():
    with pytest.raises(KeyError):
        price("claude-unknown", input_tokens=1, output_tokens=1)


def test_fake_model_replays_in_order_then_raises():
    model = FakeModel({"plan": [{"a": 1}, {"a": 2}]})
    first = asyncio.run(model.ask(step="plan", model=HAIKU, system="s", user="u" * 400, schema={}, max_tokens=100, effort="low"))
    second = asyncio.run(model.ask(step="plan", model=HAIKU, system="s", user="u", schema={}, max_tokens=100, effort="low"))
    assert first.data == {"a": 1} and second.data == {"a": 2}
    assert first.input_tokens >= 100 and first.cost > 0
    with pytest.raises(AssertionError):
        asyncio.run(model.ask(step="plan", model=HAIKU, system="s", user="u", schema={}, max_tokens=100, effort="low"))


def test_anthropic_model_ignores_stray_base_url(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_BASE_URL", "http://127.0.0.1:9")
    model = AnthropicModel(api_key="sk-test")
    assert str(model.client.base_url).rstrip("/") == "https://api.anthropic.com"
