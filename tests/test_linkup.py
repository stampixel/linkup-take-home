import asyncio
import json
import pathlib

import httpx

from linkup_agent.linkup import LinkupClient

PROBES = pathlib.Path(__file__).resolve().parents[1] / "research" / "probes" / "data"


def recorded(file: str, case_id: str) -> dict:
    for line in (PROBES / file).read_text().splitlines():
        row = json.loads(line)
        if row["id"] == case_id:
            return row["response"]
    raise KeyError(case_id)


def client_with(handler) -> LinkupClient:
    return LinkupClient(api_key="test-key", transport=httpx.MockTransport(handler))


def test_search_cost_and_parse():
    body = recorded("misses_linkup.jsonl", "stripe_cto_std")
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["body"] = json.loads(request.content)
        seen["auth"] = request.headers["authorization"]
        return httpx.Response(200, json=body)

    result = asyncio.run(client_with(handler).search("Who is the CTO of Stripe", depth="standard"))
    assert result.error is None
    assert len(result.hits) == 10
    assert result.cost == 0.005
    assert result.hits[3].published == "2024-08-27"
    assert seen["body"] == {"q": "Who is the CTO of Stripe", "depth": "standard", "outputType": "searchResults", "maxResults": 10}
    assert seen["auth"] == "Bearer test-key"


def test_search_deep_and_filters_cost():
    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        assert body["includeDomains"] == ["sec.gov"]
        assert body["fromDate"] == "2026-06-01"
        return httpx.Response(200, json={"results": []})

    result = asyncio.run(
        client_with(handler).search("x", depth="deep", include_domains=["sec.gov"], from_date="2026-06-01")
    )
    assert result.cost == 0.05
    assert result.hits == []


def test_fetch_schema_cost():
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/v1/fetch"
        assert "schema" in json.loads(request.content)
        return httpx.Response(200, json={"markdown": "# Page", "data": {"name": "Michael Mills"}})

    result = asyncio.run(client_with(handler).fetch("https://example.com", schema={"type": "object"}))
    assert result.cost == 0.002
    assert result.data == {"name": "Michael Mills"}
    assert result.markdown == "# Page"


def test_fetch_render_js_cost():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"markdown": "ok"})

    result = asyncio.run(client_with(handler).fetch("https://example.com", render_js=True))
    assert result.cost == 0.005


def test_http_error_returns_error_not_raise():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(500, text="boom")

    result = asyncio.run(client_with(handler).search("x", depth="fast"))
    assert result.cost == 0
    assert result.hits == []
    assert result.error.startswith("HTTP 500")


def test_network_error_returns_error_not_raise():
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("down")

    result = asyncio.run(client_with(handler).fetch("https://example.com"))
    assert result.cost == 0
    assert "ConnectError" in result.error


def test_key_never_in_raw():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"results": []})

    result = asyncio.run(client_with(handler).search("x", depth="fast"))
    assert "test-key" not in json.dumps(result.raw)
