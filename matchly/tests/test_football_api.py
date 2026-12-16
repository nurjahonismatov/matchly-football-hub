import httpx
import pytest

from app.services.football_api import FootballAPI, FootballAPIError


@pytest.mark.asyncio
async def test_cached_fixture_request_hits_provider_once() -> None:
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        assert request.headers["x-apisports-key"] == "secret"
        return httpx.Response(200, json={"response": [{"fixture": {"id": 1}}], "errors": {}, "results": 1, "paging": {}})

    api = FootballAPI("secret", "https://api.test", 2, 0, 30, 300, 3600)
    await api._client.aclose()
    api._client = httpx.AsyncClient(base_url="https://api.test", headers={"x-apisports-key": "secret"}, transport=httpx.MockTransport(handler))
    first = await api.fixtures_by_date(__import__("datetime").date(2026, 12, 16))
    second = await api.fixtures_by_date(__import__("datetime").date(2026, 12, 16))
    assert first == second
    assert calls == 1
    await api.close()


@pytest.mark.asyncio
async def test_provider_errors_are_not_silently_converted_to_fixtures() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"response": [], "errors": {"key": "Invalid key"}, "results": 0, "paging": {}})

    api = FootballAPI("bad", "https://api.test", 2, 0, 30, 300, 3600)
    await api._client.aclose()
    api._client = httpx.AsyncClient(base_url="https://api.test", headers={"x-apisports-key": "secret"}, transport=httpx.MockTransport(handler))
    with pytest.raises(FootballAPIError):
        await api.live_fixtures()
    await api.close()
