from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import pytest

from app.services.notification_service import NotificationService


@asynccontextmanager
async def session_factory():
    yield AsyncMock()


def recipient(language="uz", **overrides):
    preferences = SimpleNamespace(
        goals=False, halftime=False, fulltime=False, final_score=True,
        match_start=False, lineup=False, reminders=[15, 30, 60],
    )
    for key, value in overrides.items():
        setattr(preferences, key, value)
    return (SimpleNamespace(id=7, language_code=language), preferences,
            SimpleNamespace(notifications_enabled=True, favorite_notifications=True))


def service():
    result = NotificationService(AsyncMock(), AsyncMock(), AsyncMock(), session_factory, 25)
    result.globally_enabled = AsyncMock(return_value=True)
    result._deliver = AsyncMock()
    return result


def fixture(status):
    # Synthetic test-only provider response; never served as football records.
    return {"fixture": {"id": 1, "status": {"short": status}},
            "teams": {"home": {"name": "Home"}, "away": {"name": "Away"}},
            "goals": {"home": 0, "away": 0}}


@pytest.mark.parametrize("language", ["en", "uz", "ru"])
async def test_final_score_is_independent_of_fulltime_toggle(language):
    notifications = service()
    notifications.api.live_fixtures.return_value = [fixture("FT")]
    notifications.api.events.return_value = []
    repository = AsyncMock()
    repository.recently_started_for_followers.return_value = []
    repository.followers.return_value = [recipient(language)]
    with patch("app.services.notification_service.MatchRepository", return_value=repository):
        await notifications.process_live()
    notifications._deliver.assert_awaited_once()
    call = notifications._deliver.await_args.args
    assert call[2] == "final_score"
    assert "0:0" in call[4]


async def test_finished_fixture_missing_from_live_feed_is_refreshed():
    notifications = service()
    notifications.api.live_fixtures.return_value = []
    notifications.api.fixture.return_value = fixture("FT")
    notifications.api.events.return_value = []
    repository = AsyncMock()
    repository.recently_started_for_followers.return_value = [SimpleNamespace(id=1)]
    repository.followers.return_value = [recipient()]
    with patch("app.services.notification_service.MatchRepository", return_value=repository):
        await notifications.process_live()
    notifications.api.fixture.assert_awaited_once_with(1)
    assert notifications._deliver.await_args.args[2] == "final_score"


@pytest.mark.parametrize("status,expected", [("NS", False), ("1H", True)])
async def test_kickoff_alert_requires_provider_confirmation(status, expected):
    notifications = service()
    notifications.api.live_fixtures.return_value = [fixture(status)]
    notifications.api.events.return_value = []
    repository = AsyncMock()
    repository.recently_started_for_followers.return_value = []
    repository.followers.return_value = [recipient(match_start=True, final_score=False)]
    with patch("app.services.notification_service.MatchRepository", return_value=repository):
        await notifications.process_live()
    assert notifications._deliver.await_count == int(expected)


async def test_user_opt_out_stops_all_match_alerts():
    notifications = service()
    notifications.api.live_fixtures.return_value = [fixture("FT")]
    notifications.api.events.return_value = []
    user, preferences, settings = recipient(fulltime=True)
    settings.notifications_enabled = False
    repository = AsyncMock()
    repository.recently_started_for_followers.return_value = []
    repository.followers.return_value = [(user, preferences, settings)]
    with patch("app.services.notification_service.MatchRepository", return_value=repository):
        await notifications.process_live()
    notifications._deliver.assert_not_awaited()


@pytest.mark.parametrize("minutes", [15, 30, 60])
async def test_reminder_is_sent_in_selected_window_only(minutes):
    notifications = service()
    match = SimpleNamespace(id=1, kickoff_utc=datetime.now(timezone.utc) + timedelta(minutes=minutes),
                            home_club=SimpleNamespace(name="Home"), away_club=SimpleNamespace(name="Away"))
    repository = AsyncMock()
    repository.upcoming_for_followers.return_value = [match]
    repository.followers.return_value = [recipient()]
    with patch("app.services.notification_service.MatchRepository", return_value=repository):
        await notifications.process_upcoming()
    notifications._deliver.assert_awaited_once()
    assert notifications._deliver.await_args.args[2] == f"reminder_{minutes}"


async def test_duplicate_claim_does_not_send_a_second_message():
    notifications = service()
    repository = AsyncMock()
    repository.claim.return_value = False
    with patch("app.services.notification_service.NotificationRepository", return_value=repository):
        await NotificationService._deliver(notifications, recipient()[0], 1, "goal", "event", "text")
    notifications.bot.send_message.assert_not_awaited()


async def test_global_opt_out_skips_provider_polling():
    notifications = service()
    notifications.globally_enabled.return_value = False
    await notifications.process_live()
    notifications.api.live_fixtures.assert_not_awaited()