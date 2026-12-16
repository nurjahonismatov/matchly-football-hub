import calendar
from datetime import date
from typing import Any

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

from app.utils.localization import translate


def date_menu(language: str, today: date) -> InlineKeyboardMarkup:
    t = lambda key: translate(language, key)
    tomorrow = today.fromordinal(today.toordinal() + 1)
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text=t("matches.today"), callback_data=f"matches:date:{today}"), InlineKeyboardButton(text=t("matches.tomorrow"), callback_data=f"matches:date:{tomorrow}")],
            [InlineKeyboardButton(text=t("matches.calendar"), callback_data=f"matches:calendar:{today:%Y-%m}")],
            [InlineKeyboardButton(text=t("common.back"), callback_data="menu:main")],
        ]
    )


def calendar_keyboard(year: int, month: int, language: str) -> InlineKeyboardMarkup:
    previous = date(year, month, 1)
    previous = date(previous.year - 1, 12, 1) if month == 1 else date(year, month - 1, 1)
    following = date(year + 1, 1, 1) if month == 12 else date(year, month + 1, 1)
    rows: list[list[InlineKeyboardButton]] = [[
        InlineKeyboardButton(text="‹", callback_data=f"matches:calendar:{previous:%Y-%m}"),
        InlineKeyboardButton(text=f"{calendar.month_name[month]} {year}", callback_data="matches:noop"),
        InlineKeyboardButton(text="›", callback_data=f"matches:calendar:{following:%Y-%m}"),
    ]]
    rows.append([InlineKeyboardButton(text=day, callback_data="matches:noop") for day in ("Mo", "Tu", "We", "Th", "Fr", "Sa", "Su")])
    for week in calendar.Calendar(firstweekday=0).monthdayscalendar(year, month):
        rows.append([
            InlineKeyboardButton(text=str(day) if day else " ", callback_data=f"matches:date:{year:04d}-{month:02d}-{day:02d}" if day else "matches:noop")
            for day in week
        ])
    rows.append([InlineKeyboardButton(text=translate(language, "common.back"), callback_data="menu:matches")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def fixture_list(fixtures: list[dict[str, Any]], day: date, page: int, language: str, per_page: int = 6) -> InlineKeyboardMarkup:
    rows: list[list[InlineKeyboardButton]] = [[
        InlineKeyboardButton(text="Filter by league", callback_data=f"matches:leagues:{day}"),
        InlineKeyboardButton(text="Filter by club", callback_data=f"matches:clubs:{day}"),
    ], [InlineKeyboardButton(text=translate(language, "matches.other_date"), callback_data="menu:matches")]]
    start = page * per_page
    for fixture in fixtures[start : start + per_page]:
        fixture_id = fixture.get("fixture", {}).get("id")
        teams = fixture.get("teams", {})
        goals = fixture.get("goals", {})
        home = str(teams.get("home", {}).get("name", "Home"))
        away = str(teams.get("away", {}).get("name", "Away"))
        details = fixture.get("fixture", {})
        elapsed = details.get("elapsed")
        short_status = details.get("status", {}).get("short")
        live_suffix = f" · {elapsed}′" if elapsed is not None and short_status in {"1H", "2H", "ET", "P"} else ""
        if goals.get("home") is not None and goals.get("away") is not None:
            text = f"{home} {goals['home']}–{goals['away']} {away}{live_suffix}"
        else:
            text = f"{home} vs {away}{live_suffix}"
        rows.append([InlineKeyboardButton(text=text[:64], callback_data=f"match:view:{fixture_id}:{day}")])
    navigation: list[InlineKeyboardButton] = []
    if page > 0:
        navigation.append(InlineKeyboardButton(text="‹ Previous", callback_data=f"matches:page:{day}:{page - 1}"))
    if start + per_page < len(fixtures):
        navigation.append(InlineKeyboardButton(text="Next ›", callback_data=f"matches:page:{day}:{page + 1}"))
    if navigation:
        rows.append(navigation)
    rows.append([InlineKeyboardButton(text=translate(language, "common.main_menu"), callback_data="menu:main")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def filter_keyboard(fixtures: list[dict[str, Any]], day: date, kind: str, language: str) -> InlineKeyboardMarkup:
    options: dict[int, str] = {}
    for fixture in fixtures:
        if kind == "league":
            league = fixture.get("league", {})
            if league.get("id"):
                options[int(league["id"])] = str(league.get("name"))
        else:
            for side in ("home", "away"):
                club = fixture.get("teams", {}).get(side, {})
                if club.get("id"):
                    options[int(club["id"])] = str(club.get("name"))
    rows = [[InlineKeyboardButton(text=name[:60], callback_data=f"matches:{kind}:{day}:{identifier}")] for identifier, name in sorted(options.items(), key=lambda item: item[1])[:30]]
    rows.append([InlineKeyboardButton(text="All competitions", callback_data=f"matches:date:{day}")])
    rows.append([InlineKeyboardButton(text=translate(language, "common.back"), callback_data=f"matches:date:{day}")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def match_details(match_id: int, day: str, language: str) -> InlineKeyboardMarkup:
    t = lambda key: translate(language, key)
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text=t("matches.events"), callback_data=f"match:events:{match_id}:{day}"), InlineKeyboardButton(text=t("matches.lineups"), callback_data=f"match:lineups:{match_id}:{day}")],
            [InlineKeyboardButton(text=t("matches.statistics"), callback_data=f"match:stats:{match_id}:{day}"), InlineKeyboardButton(text=t("matches.h2h"), callback_data=f"match:h2h:{match_id}:{day}")],
            [InlineKeyboardButton(text=t("matches.vote"), callback_data=f"vote:open:{match_id}:{day}"), InlineKeyboardButton(text=t("matches.prediction"), callback_data=f"prediction:view:{match_id}:{day}")],
            [InlineKeyboardButton(text=t("common.back"), callback_data=f"matches:date:{day}")],
        ]
    )


def vote_keyboard(match_id: int, day: str, home: str, away: str, language: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text=home[:60], callback_data=f"vote:cast:{match_id}:home:{day}")],
            [InlineKeyboardButton(text=translate(language, "matches.draw"), callback_data=f"vote:cast:{match_id}:draw:{day}")],
            [InlineKeyboardButton(text=away[:60], callback_data=f"vote:cast:{match_id}:away:{day}")],
            [InlineKeyboardButton(text=translate(language, "common.back"), callback_data=f"match:view:{match_id}:{day}")],
        ]
    )
