from datetime import date
from typing import Any

from aiogram import F, Router
from aiogram.types import BufferedInputFile, CallbackQuery
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.database.repositories.votes import VotingClosedError
from app.handlers.helpers import render
from app.keyboards.matches import calendar_keyboard, date_menu, filter_keyboard, fixture_list, match_details, vote_keyboard
from app.services.football_api import FootballAPI
from app.services.match_cards import MatchCardRenderer
from app.services.match_service import MatchService
from app.services.voting_service import VotingService
from app.utils.callbacks import integer
from app.utils.formatting import esc, event_lines, fixture_card, fixture_title, lineup_text, statistics_text, vote_text
from app.utils.localization import translate
from app.utils.timezone import local_datetime

router = Router(name="matches")


@router.callback_query(F.data == "menu:matches")
async def matches_menu(callback: CallbackQuery, language: str, timezone_name: str) -> None:
    today = date.today()
    await callback.answer()
    await render(callback, translate(language, "matches.title", timezone=timezone_name), date_menu(language, today))


@router.callback_query(F.data == "matches:noop")
async def calendar_noop(callback: CallbackQuery) -> None:
    await callback.answer()


@router.callback_query(F.data.startswith("matches:calendar:"))
async def show_calendar(callback: CallbackQuery, language: str) -> None:
    raw = (callback.data or "").rsplit(":", 1)[-1]
    try:
        year, month = (int(value) for value in raw.split("-"))
        date(year, month, 1)
    except (ValueError, TypeError):
        await callback.answer(translate(language, "common.invalid"), show_alert=True)
        return
    await callback.answer()
    await render(callback, translate(language, "matches.calendar"), calendar_keyboard(year, month, language))


async def show_fixtures(callback: CallbackQuery, selected_day: date, api: FootballAPI, matches: MatchService, timezone_name: str, language: str, page: int = 0, league: int | None = None, team: int | None = None) -> None:
    fixtures = await api.fixtures_by_date(selected_day, league=league, team=team, timezone_name=timezone_name)
    await matches.save_fixtures(fixtures)
    await callback.answer()
    body = translate(language, "matches.fixtures", date=selected_day.strftime("%d %b %Y"), timezone=timezone_name)
    if not fixtures:
        body += "\n\n" + translate(language, "matches.none")
    await render(callback, body, fixture_list(fixtures, selected_day, page, language, per_page=20 if league or team else 6))


@router.callback_query(F.data.startswith("matches:date:"))
async def fixtures_for_date(callback: CallbackQuery, api: FootballAPI, matches: MatchService, timezone_name: str, language: str) -> None:
    try:
        selected_day = date.fromisoformat((callback.data or "").rsplit(":", 1)[-1])
    except ValueError:
        await callback.answer(translate(language, "common.invalid"), show_alert=True)
        return
    await show_fixtures(callback, selected_day, api, matches, timezone_name, language)


@router.callback_query(F.data.startswith("matches:page:"))
async def fixtures_page(callback: CallbackQuery, api: FootballAPI, matches: MatchService, timezone_name: str, language: str) -> None:
    values = (callback.data or "").split(":")
    try:
        selected_day = date.fromisoformat(values[2])
        page = max(0, int(values[3]))
    except (ValueError, IndexError):
        await callback.answer(translate(language, "common.invalid"), show_alert=True)
        return
    await show_fixtures(callback, selected_day, api, matches, timezone_name, language, page)


@router.callback_query(F.data.startswith("matches:leagues:") | F.data.startswith("matches:clubs:"))
async def fixture_filters(callback: CallbackQuery, api: FootballAPI, timezone_name: str, language: str) -> None:
    values = (callback.data or "").split(":")
    kind = "league" if values[1] == "leagues" else "club"
    try:
        selected_day = date.fromisoformat(values[2])
    except (ValueError, IndexError):
        await callback.answer(translate(language, "common.invalid"), show_alert=True)
        return
    fixtures = await api.fixtures_by_date(selected_day, timezone_name=timezone_name)
    await callback.answer()
    await render(callback, f"<b>Filter by {kind}</b>", filter_keyboard(fixtures, selected_day, kind, language))


@router.callback_query(F.data.startswith("matches:league:") | F.data.startswith("matches:club:"))
async def filtered_fixtures(callback: CallbackQuery, api: FootballAPI, matches: MatchService, timezone_name: str, language: str) -> None:
    values = (callback.data or "").split(":")
    try:
        selected_day = date.fromisoformat(values[2])
        identifier = integer(values[3])
    except (ValueError, IndexError):
        await callback.answer(translate(language, "common.invalid"), show_alert=True)
        return
    await show_fixtures(callback, selected_day, api, matches, timezone_name, language, league=identifier if values[1] == "league" else None, team=identifier if values[1] == "club" else None)


async def get_fixture(api: FootballAPI, match_id: int) -> dict[str, Any] | None:
    return await api.fixture(match_id)


@router.callback_query(F.data.startswith("match:view:"))
async def view_match(callback: CallbackQuery, api: FootballAPI, matches: MatchService, match_cards: MatchCardRenderer, timezone_name: str, language: str) -> None:
    values = (callback.data or "").split(":")
    match_id = integer(values[2])
    day = values[3]
    date.fromisoformat(day)
    fixture = await get_fixture(api, match_id)
    if fixture is None:
        await callback.answer(translate(language, "common.empty"), show_alert=True)
        return
    await matches.save_fixture(fixture)
    await callback.answer()
    text = fixture_card(fixture, timezone_name)
    venue = fixture.get("fixture", {}).get("venue", {}).get("name")
    if venue:
        text += f"\n{translate(language, 'matches.venue')}: {esc(venue)}"
    halftime = fixture.get("score", {}).get("halftime", {})
    if halftime.get("home") is not None and halftime.get("away") is not None:
        text += f"\n{translate(language, 'matches.halftime')}: {halftime['home']}:{halftime['away']}"
    image = await match_cards.render(fixture, timezone_name)
    if callback.message:
        await callback.message.delete()
        await callback.message.answer_photo(
            BufferedInputFile(image, filename=f"match-{match_id}.png"),
            caption=text[:1000],
            parse_mode="HTML",
            reply_markup=match_details(match_id, day, language),
        )


@router.callback_query(F.data.startswith("match:events:"))
async def match_events(callback: CallbackQuery, api: FootballAPI, language: str) -> None:
    values = (callback.data or "").split(":")
    match_id, day = integer(values[2]), values[3]
    date.fromisoformat(day)
    events = await api.events(match_id)
    await callback.answer()
    await render(callback, f"<b>{translate(language, 'matches.events')}</b>\n\n{event_lines(events)}", match_details(match_id, day, language))


@router.callback_query(F.data.startswith("match:lineups:"))
async def match_lineups(callback: CallbackQuery, api: FootballAPI, matches: MatchService, language: str) -> None:
    values = (callback.data or "").split(":")
    match_id, day = integer(values[2]), values[3]
    date.fromisoformat(day)
    lineups = await api.lineups(match_id)
    await matches.save_lineups(match_id, lineups)
    await callback.answer()
    await render(callback, lineup_text(lineups), match_details(match_id, day, language))


@router.callback_query(F.data.startswith("match:stats:"))
async def match_statistics(callback: CallbackQuery, api: FootballAPI, matches: MatchService, language: str) -> None:
    values = (callback.data or "").split(":")
    match_id, day = integer(values[2]), values[3]
    date.fromisoformat(day)
    statistics = await api.statistics(match_id)
    await matches.save_statistics(match_id, statistics)
    await callback.answer()
    await render(callback, statistics_text(statistics), match_details(match_id, day, language))


@router.callback_query(F.data.startswith("match:h2h:"))
async def head_to_head(callback: CallbackQuery, api: FootballAPI, timezone_name: str, language: str) -> None:
    values = (callback.data or "").split(":")
    match_id, day = integer(values[2]), values[3]
    date.fromisoformat(day)
    fixture = await api.fixture(match_id)
    if fixture is None:
        await callback.answer(translate(language, "common.empty"), show_alert=True)
        return
    home_id = fixture["teams"]["home"]["id"]
    away_id = fixture["teams"]["away"]["id"]
    meetings = await api.head_to_head(home_id, away_id)
    await callback.answer()
    if not meetings:
        await render(callback, translate(language, "matches.no_h2h"), match_details(match_id, day, language))
        return
    home_wins = away_wins = draws = 0
    lines = ["<b>Head-to-head</b>"]
    for meeting in meetings:
        goals = meeting.get("goals", {})
        home, away = goals.get("home"), goals.get("away")
        if home is not None and away is not None:
            if home == away:
                draws += 1
            elif (home > away) == (meeting.get("teams", {}).get("home", {}).get("id") == home_id):
                home_wins += 1
            else:
                away_wins += 1
        lines.append(f"{fixture_card(meeting, timezone_name)}\n")
    lines.append(f"<b>{esc(fixture['teams']['home']['name'])} wins: {home_wins}\nDraws: {draws}\n{esc(fixture['teams']['away']['name'])} wins: {away_wins}</b>")
    await render(callback, "\n".join(lines), match_details(match_id, day, language))


@router.callback_query(F.data.startswith("vote:open:"))
async def open_vote(callback: CallbackQuery, api: FootballAPI, voting: VotingService, language: str) -> None:
    values = (callback.data or "").split(":")
    match_id, day = integer(values[2]), values[3]
    date.fromisoformat(day)
    fixture = await api.fixture(match_id)
    if fixture is None:
        await callback.answer(translate(language, "common.empty"), show_alert=True)
        return
    if fixture.get("fixture", {}).get("status", {}).get("short") != "NS":
        await callback.answer(translate(language, "matches.vote_closed"), show_alert=True)
        return
    home = fixture["teams"]["home"]["name"]
    away = fixture["teams"]["away"]["name"]
    summary = await voting.summary(match_id)
    text = translate(language, "matches.vote_open", match=fixture_title(fixture)) + "\n\n" + vote_text(language, home, away, summary)
    await callback.answer()
    await render(callback, text, vote_keyboard(match_id, day, home, away, language))


@router.callback_query(F.data.startswith("vote:cast:"))
async def cast_vote(callback: CallbackQuery, api: FootballAPI, voting: VotingService, language: str) -> None:
    values = (callback.data or "").split(":")
    match_id, choice, day = integer(values[2]), values[3], values[4]
    if choice not in {"home", "draw", "away"}:
        await callback.answer(translate(language, "common.invalid"), show_alert=True)
        return
    date.fromisoformat(day)
    fixture = await api.fixture(match_id)
    if fixture is None:
        await callback.answer(translate(language, "common.empty"), show_alert=True)
        return
    try:
        summary = await voting.cast(callback.from_user.id, match_id, choice)
    except VotingClosedError:
        await callback.answer(translate(language, "matches.vote_closed"), show_alert=True)
        return
    home = fixture["teams"]["home"]["name"]
    away = fixture["teams"]["away"]["name"]
    await callback.answer(translate(language, "matches.vote_saved"))
    await render(callback, vote_text(language, home, away, summary), vote_keyboard(match_id, day, home, away, language))
