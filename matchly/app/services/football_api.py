import asyncio
import json
import time
from collections.abc import Callable
from datetime import date
from typing import Any

import httpx
from pydantic import BaseModel, Field, ValidationError
from redis.asyncio import Redis
from redis.exceptions import RedisError
from sqlalchemy.ext.asyncio import async_sessionmaker, AsyncSession

from app.database.models import ApiRequestLog


class FootballAPIError(Exception):
    """A safe, user-recoverable provider error."""


class APIEnvelope(BaseModel):
    response: list[dict[str, Any]]
    errors: dict[str, Any] | list[Any] = Field(default_factory=dict)
    results: int = 0
    paging: dict[str, Any] = Field(default_factory=dict)


class FootballAPI:
    """Central asynchronous API-Football client with caching and bounded retries."""

    def __init__(
        self,
        api_key: str,
        base_url: str,
        timeout: float,
        max_retries: int,
        live_ttl: int,
        fixture_ttl: int,
        reference_ttl: int,
        redis_url: str | None = None,
        session_factory: async_sessionmaker[AsyncSession] | None = None,
    ) -> None:
        self._client = httpx.AsyncClient(
            base_url=base_url,
            headers={"x-apisports-key": api_key, "Accept": "application/json"},
            timeout=httpx.Timeout(timeout),
            limits=httpx.Limits(max_connections=20, max_keepalive_connections=10),
        )
        self._max_retries = max_retries
        self._live_ttl = live_ttl
        self._fixture_ttl = fixture_ttl
        self._reference_ttl = reference_ttl
        self._memory_cache: dict[str, tuple[float, list[dict[str, Any]]]] = {}
        self._locks: dict[str, asyncio.Lock] = {}
        self._redis = Redis.from_url(redis_url, decode_responses=True) if redis_url else None
        self._session_factory = session_factory
        self.last_remaining: int | None = None
        self.last_success_at: float | None = None

    async def close(self) -> None:
        await self._client.aclose()
        if self._redis is not None:
            await self._redis.aclose()

    def _cache_key(self, endpoint: str, params: dict[str, Any]) -> str:
        return "matchly:" + endpoint.strip("/") + ":" + json.dumps(params, sort_keys=True, default=str)

    async def _cached(self, key: str) -> list[dict[str, Any]] | None:
        if self._redis is not None:
            try:
                raw = await self._redis.get(key)
                if raw:
                    value = json.loads(raw)
                    if isinstance(value, list):
                        return value
            except RedisError:
                pass
        cached = self._memory_cache.get(key)
        if cached and cached[0] > time.monotonic():
            return cached[1]
        return None

    async def _store(self, key: str, value: list[dict[str, Any]], ttl: int) -> None:
        self._memory_cache[key] = (time.monotonic() + ttl, value)
        if self._redis is not None:
            try:
                await self._redis.set(key, json.dumps(value), ex=ttl)
            except RedisError:
                pass

    async def _log_request(
        self, endpoint: str, status: int, elapsed_ms: float, remaining: int | None, error: str | None
    ) -> None:
        if self._session_factory is None:
            return
        try:
            async with self._session_factory() as session:
                session.add(
                    ApiRequestLog(
                        endpoint=endpoint,
                        status_code=status,
                        response_ms=elapsed_ms,
                        requests_remaining=remaining,
                        error=error,
                    )
                )
                await session.commit()
        except Exception:
            # Monitoring must never break the football response path.
            return

    async def _request(
        self, endpoint: str, params: dict[str, Any] | None = None, ttl: int | None = None
    ) -> list[dict[str, Any]]:
        clean_params = {key: value for key, value in (params or {}).items() if value is not None}
        key = self._cache_key(endpoint, clean_params)
        cached = await self._cached(key)
        if cached is not None:
            return cached
        lock = self._locks.setdefault(key, asyncio.Lock())
        async with lock:
            cached = await self._cached(key)
            if cached is not None:
                return cached
            started = time.monotonic()
            last_error: Exception | None = None
            for attempt in range(self._max_retries + 1):
                try:
                    response = await self._client.get(endpoint, params=clean_params)
                    elapsed_ms = (time.monotonic() - started) * 1000
                    remaining_header = response.headers.get("x-ratelimit-requests-remaining") or response.headers.get("x-ratelimit-remaining")
                    remaining = int(remaining_header) if remaining_header and remaining_header.isdigit() else None
                    self.last_remaining = remaining
                    if response.status_code == 429 or response.status_code >= 500:
                        raise httpx.HTTPStatusError("Provider temporarily unavailable", request=response.request, response=response)
                    response.raise_for_status()
                    envelope = APIEnvelope.model_validate(response.json())
                    if envelope.errors:
                        message = str(envelope.errors)
                        await self._log_request(endpoint, response.status_code, elapsed_ms, remaining, message)
                        raise FootballAPIError(f"Football provider error: {message}")
                    self.last_success_at = time.time()
                    await self._log_request(endpoint, response.status_code, elapsed_ms, remaining, None)
                    await self._store(key, envelope.response, ttl or self._fixture_ttl)
                    return envelope.response
                except (httpx.HTTPError, ValidationError, ValueError) as exc:
                    last_error = exc
                    status = exc.response.status_code if isinstance(exc, httpx.HTTPStatusError) else 0
                    await self._log_request(endpoint, status, (time.monotonic() - started) * 1000, self.last_remaining, str(exc)[:1000])
                    if attempt >= self._max_retries:
                        break
                    await asyncio.sleep(min(2**attempt, 8))
            raise FootballAPIError("The football data service is temporarily unavailable. Please try again shortly.") from last_error

    async def fixtures_by_date(self, day: date, league: int | None = None, team: int | None = None, timezone_name: str = "UTC") -> list[dict[str, Any]]:
        return await self._request("/fixtures", {"date": day.isoformat(), "league": league, "team": team, "timezone": timezone_name}, self._fixture_ttl)

    async def fixture(self, fixture_id: int) -> dict[str, Any] | None:
        rows = await self._request("/fixtures", {"id": fixture_id}, self._live_ttl)
        return rows[0] if rows else None

    async def live_fixtures(self) -> list[dict[str, Any]]:
        return await self._request("/fixtures", {"live": "all"}, self._live_ttl)

    async def team_fixtures(self, team_id: int, next_count: int | None = None, last_count: int | None = None) -> list[dict[str, Any]]:
        return await self._request("/fixtures", {"team": team_id, "next": next_count, "last": last_count}, self._fixture_ttl)

    async def events(self, fixture_id: int) -> list[dict[str, Any]]:
        return await self._request("/fixtures/events", {"fixture": fixture_id}, self._live_ttl)

    async def lineups(self, fixture_id: int) -> list[dict[str, Any]]:
        return await self._request("/fixtures/lineups", {"fixture": fixture_id}, self._fixture_ttl)

    async def statistics(self, fixture_id: int) -> list[dict[str, Any]]:
        return await self._request("/fixtures/statistics", {"fixture": fixture_id}, self._live_ttl)

    async def head_to_head(self, home_id: int, away_id: int, count: int = 10) -> list[dict[str, Any]]:
        return await self._request("/fixtures/headtohead", {"h2h": f"{home_id}-{away_id}", "last": count}, self._reference_ttl)

    async def league_fixtures(self, league_id: int, season: int, direction: str) -> list[dict[str, Any]]:
        params = {"league": league_id, "season": season, "next" if direction == "next" else "last": 20}
        return await self._request("/fixtures", params, self._fixture_ttl)

    async def predictions(self, fixture_id: int) -> dict[str, Any] | None:
        rows = await self._request("/predictions", {"fixture": fixture_id}, self._fixture_ttl)
        return rows[0] if rows else None

    async def search_teams(self, query: str) -> list[dict[str, Any]]:
        return await self._request("/teams", {"search": query}, self._reference_ttl)

    async def team(self, team_id: int) -> dict[str, Any] | None:
        rows = await self._request("/teams", {"id": team_id}, self._reference_ttl)
        return rows[0] if rows else None

    async def countries(self) -> list[dict[str, Any]]:
        return await self._request("/countries", ttl=self._reference_ttl)

    async def leagues(self, country: str | None = None, league_id: int | None = None) -> list[dict[str, Any]]:
        return await self._request("/leagues", {"country": country, "id": league_id}, self._reference_ttl)

    async def standings(self, league_id: int, season: int) -> list[dict[str, Any]]:
        return await self._request("/standings", {"league": league_id, "season": season}, self._fixture_ttl)

    async def top_scorers(self, league_id: int, season: int) -> list[dict[str, Any]]:
        return await self._request("/players/topscorers", {"league": league_id, "season": season}, self._reference_ttl)
