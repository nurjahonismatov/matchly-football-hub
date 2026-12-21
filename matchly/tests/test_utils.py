from datetime import datetime, timezone

import pytest

from app.utils.callbacks import CallbackError, integer, parts
from app.utils.formatting import event_lines, fixture_card, lineup_text, statistics_text, status_label
from app.utils.timezone import kickoff_label, valid_timezone


def test_tashkent_is_default_five_hours_ahead() -> None:
    assert "20:30" in kickoff_label("2026-12-16T15:30:00+00:00", "Asia/Tashkent")


def test_invalid_timezone_is_rejected() -> None:
    assert valid_timezone("Europe/Paris")
    assert not valid_timezone("Mars/Stadium")


def test_callbacks_reject_tampering() -> None:
    assert integer("42") == 42
    with pytest.raises(CallbackError):
        integer("-1")
    with pytest.raises(CallbackError):
        parts("vote:delete:1", "vote", 2)


def test_empty_api_sections_do_not_invent_data() -> None:
    assert lineup_text([]) == "Lineups have not been announced yet."
    assert "not been provided" in statistics_text([])
    assert event_lines([]) == "No match events have been provided yet."
    assert status_label("1H", 67) == "First half · 67′"


def test_match_card_uses_provider_status_elapsed():
    card = fixture_card({"fixture": {"status": {"short": "1H", "elapsed": 23}}}, "UTC")
    assert "23′" in card
