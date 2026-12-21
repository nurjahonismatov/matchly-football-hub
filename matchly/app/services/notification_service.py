import asyncio
from datetime import datetime, timezone
from typing import Any

from aiogram import Bot
from aiogram.exceptions import TelegramForbiddenError, TelegramRetryAfter
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.database.models import SystemSetting, User
from app.database.repositories.favorites import FavoriteRepository
from app.database.repositories.matches import MatchRepository
from app.database.repositories.notifications import NotificationRepository
from app.services.football_api import FootballAPI, FootballAPIError
from app.services.match_service import MatchService
from app.utils.formatting import esc, fixture_title
from app.utils.localization import translate


class NotificationService:
    def __init__(
        self,
        bot: Bot,
        api: FootballAPI,
        matches: MatchService,
        session_factory: async_sessionmaker[AsyncSession],
        messages_per_second: int,
    ) -> None:
        self.bot = bot
        self.api = api
        self.matches = matches
        self.session_factory = session_factory
        self._send_lock = asyncio.Lock()
        self._min_interval = 1 / messages_per_second
        self._last_sent = 0.0

    async def _send(self, user_id: int, text: str) -> None:
        async with self._send_lock:
            elapsed = asyncio.get_running_loop().time() - self._last_sent
            if elapsed < self._min_interval:
                await asyncio.sleep(self._min_interval - elapsed)
            try:
                await self.bot.send_message(user_id, text, parse_mode="HTML")
            except TelegramRetryAfter as exc:
                await asyncio.sleep(exc.retry_after)
                await self.bot.send_message(user_id, text, parse_mode="HTML")
            finally:
                self._last_sent = asyncio.get_running_loop().time()

    async def _deliver(self, user: User, match_id: int, kind: str, event_key: str, text: str) -> None:
        async with self.session_factory() as session:
            repository = NotificationRepository(session)
            if not await repository.claim(user.id, match_id, kind, event_key):
                return
        error = None
        status = "sent"
        try:
            await self._send(user.id, text)
        except TelegramForbiddenError:
            status = "failed"
            error = "User blocked the bot"
        except Exception as exc:
            status = "failed"
            error = str(exc)[:1000]
        async with self.session_factory() as session:
            await NotificationRepository(session).mark(user.id, match_id, kind, event_key, status, error)

    async def globally_enabled(self) -> bool:
        async with self.session_factory() as session:
            setting = await session.get(SystemSetting, "notifications")
            return True if setting is None else bool(setting.value.get("enabled", True))

    async def sync_favorite_fixtures(self) -> None:
        """One cached request per followed club; postponements update kickoff_utc."""
        async with self.session_factory() as session:
            club_ids = await FavoriteRepository(session).distinct_club_ids()
        for club_id in club_ids:
            try:
                fixtures = await self.api.team_fixtures(club_id, next_count=10)
                await self.matches.save_fixtures(fixtures)
            except FootballAPIError:
                continue

    async def process_upcoming(self) -> None:
        if not await self.globally_enabled():
            return
        async with self.session_factory() as session:
            repository = MatchRepository(session)
            matches = await repository.upcoming_for_followers()
            recipients = {match.id: await repository.followers(match) for match in matches}
        now = datetime.now(timezone.utc)
        for match in matches:
            seconds = (match.kickoff_utc - now).total_seconds()
            for user, preferences, settings in recipients[match.id]:
                if not settings.notifications_enabled or not settings.favorite_notifications:
                    continue
                title = fixture_title({"teams": {"home": {"name": match.home_club.name}, "away": {"name": match.away_club.name}}})
                for minutes in preferences.reminders or []:
                    if minutes in {15, 30, 60} and 0 <= seconds <= minutes * 60 and seconds > minutes * 60 - 90:
                        text = translate(user.language_code, "notifications.reminder", minutes=minutes, match=title)
                        await self._deliver(user, match.id, f"reminder_{minutes}", str(minutes), text)

    async def process_live(self) -> None:
        if not await self.globally_enabled():
            return
        fixtures = await self.api.live_fixtures()
        live_ids = {int(fixture["fixture"]["id"]) for fixture in fixtures}
        async with self.session_factory() as session:
            tracked = await MatchRepository(session).recently_started_for_followers()
        for match in tracked:
            if match.id not in live_ids:
                try:
                    fixture = await self.api.fixture(match.id)
                except FootballAPIError:
                    continue
                if fixture is not None:
                    fixtures.append(fixture)
        await self.matches.save_fixtures(fixtures)
        for fixture in fixtures:
            match_id = int(fixture["fixture"]["id"])
            try:
                events = await self.api.events(match_id)
            except FootballAPIError:
                events = []
            await self.matches.save_events(match_id, events)
            async with self.session_factory() as session:
                repository = MatchRepository(session)
                match = await repository.get(match_id)
                if match is None:
                    continue
                recipients = await repository.followers(match)
            status = fixture.get("fixture", {}).get("status", {}).get("short")
            if status in {"1H", "2H", "ET", "P", "LIVE", "HT", "INT"}:
                for user, preferences, settings in recipients:
                    if settings.notifications_enabled and settings.favorite_notifications and preferences.match_start:
                        text = translate(user.language_code, "notifications.started", match=fixture_title(fixture))
                        await self._deliver(user, match_id, "match_start", "", text)
            for event in events:
                if event.get("type") != "Goal":
                    continue
                event_key = ":".join(str(value) for value in [event.get("time", {}).get("elapsed"), event.get("time", {}).get("extra"), event.get("player", {}).get("id"), event.get("team", {}).get("id")])
                for user, preferences, settings in recipients:
                    if settings.notifications_enabled and settings.favorite_notifications and preferences.goals:
                        score = fixture.get("goals", {})
                        text = translate(
                            user.language_code,
                            "notifications.goal",
                            match=fixture_title(fixture),
                            home=score.get("home") if score.get("home") is not None else "—",
                            away=score.get("away") if score.get("away") is not None else "—",
                            player=esc(event.get("player", {}).get("name")),
                            minute=event.get("time", {}).get("elapsed") or "—",
                        )
                        await self._deliver(user, match_id, "goal", event_key, text)
            kind = "halftime" if status == "HT" else "fulltime" if status in {"FT", "AET", "PEN"} else None
            if kind:
                for user, preferences, settings in recipients:
                    text = translate(user.language_code, f"notifications.{kind}", match=fixture_title(fixture), score=f"{fixture.get('goals', {}).get('home') if fixture.get('goals', {}).get('home') is not None else '—'}:{fixture.get('goals', {}).get('away') if fixture.get('goals', {}).get('away') is not None else '—'}")
                    enabled = preferences.halftime if kind == "halftime" else preferences.fulltime
                    if settings.notifications_enabled and settings.favorite_notifications and enabled:
                        await self._deliver(user, match_id, kind, "", text)
                    if kind == "fulltime" and settings.notifications_enabled and settings.favorite_notifications and preferences.final_score:
                        await self._deliver(user, match_id, "final_score", "", text)

    async def process_lineups(self) -> None:
        if not await self.globally_enabled():
            return
        async with self.session_factory() as session:
            matches = await MatchRepository(session).upcoming_for_followers(horizon_minutes=24 * 60)
            recipients = {match.id: await MatchRepository(session).followers(match) for match in matches}
        for match in matches:
            if match.lineup_announced:
                continue
            try:
                lineups = await self.api.lineups(match.id)
            except FootballAPIError:
                continue
            if not lineups:
                continue
            await self.matches.save_lineups(match.id, lineups)
            for user, preferences, settings in recipients[match.id]:
                if settings.notifications_enabled and settings.favorite_notifications and preferences.lineup:
                    title = f"{match.home_club.name} vs {match.away_club.name}"
                    await self._deliver(user, match.id, "lineup", "", translate(user.language_code, "notifications.lineup", match=title))
