import asyncio
import json

import httpx
import pytest

from parkur import providers, store


def _use(handler):
    old = providers.client
    providers.client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    return old


def test_list_models_rejects_non_json():
    old = _use(lambda req: httpx.Response(200, text="<html>login</html>"))
    try:
        with pytest.raises(providers.ProviderError):
            asyncio.run(providers.list_models("custom", base_url="http://localhost:9999/v1"))
    finally:
        providers.client = old


def test_stream_skips_empty_sse_and_drops_include_usage():
    store.run("INSERT OR REPLACE INTO providers VALUES('p_sse', 'Test', 'http://localhost:9999/v1', 0)")
    providers._dropped.pop(("p_sse", "m1"), None)
    seen = []

    def handler(req: httpx.Request):
        body = json.loads(req.content)
        seen.append(body)
        if "stream_options" in body:
            return httpx.Response(400, json={"error": {"message": "Unknown field: include_usage"}})
        chunk = json.dumps({"choices": [{"delta": {"content": "ok"}, "finish_reason": "stop"}]})
        return httpx.Response(200, text=f"data:\n\ndata: {chunk}\n\ndata: [DONE]\n\n")

    old = _use(handler)
    try:
        text, _ = asyncio.run(providers.ask("p_sse", "m1", [{"role": "user", "content": "hi"}]))
        assert text == "ok"
        assert len(seen) == 2 and "stream_options" not in seen[1]
    finally:
        providers.client = old
        store.run("DELETE FROM providers WHERE id='p_sse'")


def test_stream_malformed_json_raises_provider_error():
    store.run("INSERT OR REPLACE INTO providers VALUES('p_bad', 'Test', 'http://localhost:9999/v1', 0)")
    old = _use(lambda req: httpx.Response(200, text="data: {not-json\n\n"))
    try:
        with pytest.raises(providers.ProviderError):
            asyncio.run(providers.ask("p_bad", "m1", [{"role": "user", "content": "hi"}]))
    finally:
        providers.client = old
        store.run("DELETE FROM providers WHERE id='p_bad'")


def test_cost_ignores_negative_output_price():
    providers._prices[("p_neg", "m1")] = {"in": 0.0, "out": -1.0, "cur": "$"}
    try:
        assert providers._cost("p_neg", "m1", {"in": 10, "out": 20}) is None
    finally:
        providers._prices.pop(("p_neg", "m1"), None)
