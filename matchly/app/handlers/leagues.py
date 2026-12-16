import hashlib
from datetime import date
from typing import Any

from aiogram import F, Router
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup

from app.handlers.helpers import render
from app.keyboards.matches import fixture_list
from app.services.football_api import FootballAPI
from app.services.match_service import MatchService
from app.utils.callbacks import integer
from app.utils.formatting import esc
from app.utils.localization import translate

router = Router(name="leagues")


def country_key(name: str) -> str:
    return hashlib.sha1(name.encode()).hexdigest()[:12]


@router.callback_query(F.data == "menu:leagues")
async def countries(callback: CallbackQuery, api: FootballAPI, language: str) -> None:
    rows = await api.countries()
    names = sorted(str(item.get("name")) for item in rows if item.get("name"))
    keyboard = country_keyboard(names, 0, language)
    await callback.answer()
    await render(callback, translate(language, "leagues.title"), keyboard)


def country_keyboard(names: list[str], page: int, language: str) -> InlineKeyboardMarkup:
    start = page * 12
    buttons = [InlineKeyboardButton(text=name[:60], callback_data=f"leagues:country:{country_key(name)}") for name in names[start : start + 12]]
    rows = [buttons[index : index + 2] for index in range(0, len(buttons), 2)]
    navigation = []
    if page:
        navigation.append(InlineKeyboardButton(text="‹ Previous", callback_data=f"leagues:countries:{page - 1}"))
    if start + 12 < len(names):
        navigation.append(InlineKeyboardButton(text="Next ›", callback_data=f"leagues:countries:{page + 1}"))
    if navigation:
        rows.append(navigation)
    rows.append([InlineKeyboardButton(text=translate(language, "common.back"), callback_data="menu:main")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


@router.callback_query(F.data.startswith("leagues:countries:"))
async def countries_page(callback: CallbackQuery, api: FootballAPI, language: str) -> None:
    raw = (callback.data or "").rsplit(":", 1)[-1]
    page = max(0, int(raw)) if raw.isdigit() else 0
    rows = await api.countries()
    names = sorted(str(item.get("name")) for item in rows if item.get("name"))
    await callback.answer()
    await render(callback, translate(language, "leagues.title"), country_keyboard(names, page, language))


@router.callback_query(F.data.startswith("leagues:country:"))
async def competitions(callback: CallbackQuery, api: FootballAPI, language: str) -> None:
    key = (callback.data or "").rsplit(":", 1)[-1]
    countries_data = await api.countries()
    country = next((item.get("name") for item in countries_data if country_key(str(item.get("name"))) == key), None)
    if not country:
        await callback.answer(translate(language, "common.invalid"), show_alert=True)
        return
    rows = await api.leagues(country=country)
    buttons = []
    for item in rows:
        league = item.get("league", {})
        seasons = item.get("seasons", [])
        current = next((season.get("year") for season in seasons if season.get("current")), seasons[-1].get("year") if seasons else None)
        if league.get("id") and current:
            buttons.append([InlineKeyboardButton(text=str(league.get("name"))[:60], callback_data=f"league:open:{league['id']}:{current}")])
    buttons.append([InlineKeyboardButton(text=translate(language, "common.back"), callback_data="menu:leagues")])
    text = translate(language, "leagues.competitions", country=country)
    if not buttons[:-1]:
        text += "\n\n" + translate(language, "leagues.none")
    await callback.answer()
    await render(callback, text, InlineKeyboardMarkup(inline_keyboard=buttons))


def league_keyboard(league_id: int, season: int, language: str) -> InlineKeyboardMarkup:
    t = lambda key: translate(language, key)
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=t("leagues.standings"), callback_data=f"league:standings:{league_id}:{season}")],
        [InlineKeyboardButton(text=t("leagues.upcoming"), callback_data=f"league:fixtures:{league_id}:{season}:next"), InlineKeyboardButton(text=t("leagues.results"), callback_data=f"league:fixtures:{league_id}:{season}:last")],
        [InlineKeyboardButton(text=t("leagues.scorers"), callback_data=f"league:scorers:{league_id}:{season}")],
        [InlineKeyboardButton(text=t("common.back"), callback_data="menu:leagues")],
    ])


@router.callback_query(F.data.startswith("league:open:"))
async def league_home(callback: CallbackQuery, api: FootballAPI, language: str) -> None:
    values = (callback.data or "").split(":")
    league_id, season = integer(values[2]), integer(values[3])
    rows = await api.leagues(league_id=league_id)
    if not rows:
        await callback.answer(translate(language, "common.empty"), show_alert=True)
        return
    league = rows[0].get("league", {})
    text = f"<b>🏆 {esc(league.get('name'))}</b>\n{esc(rows[0].get('country', {}).get('name'))}\nSeason: {season}"
    await callback.answer()
    await render(callback, text, league_keyboard(league_id, season, language))


@router.callback_query(F.data.startswith("league:standings:"))
async def standings(callback: CallbackQuery, api: FootballAPI, language: str) -> None:
    values = (callback.data or "").split(":")
    league_id, season = integer(values[2]), integer(values[3])
    rows = await api.standings(league_id, season)
    await callback.answer()
    if not rows or not rows[0].get("league", {}).get("standings"):
        await render(callback, translate(language, "leagues.no_standings"), league_keyboard(league_id, season, language))
        return
    sections = []
    for table in rows[0]["league"]["standings"]:
        lines = ["<b>Pos Club · P W D L GF:GA GD Pts</b>"]
        for row in table:
            all_stats = row.get("all", {})
            goals = all_stats.get("goals", {})
            description = row.get("description")
            suffix = f" · {description}" if description else ""
            lines.append(f"{row.get('rank')}. {esc(row.get('team', {}).get('name'))} · {all_stats.get('played')} {all_stats.get('win')} {all_stats.get('draw')} {all_stats.get('lose')} {goals.get('for')}:{goals.get('against')} {row.get('goalsDiff')} <b>{row.get('points')}</b>{esc(suffix)}")
        sections.append("\n".join(lines))
    await render(callback, "\n\n".join(sections), league_keyboard(league_id, season, language))


@router.callback_query(F.data.startswith("league:fixtures:"))
async def league_fixtures(callback: CallbackQuery, api: FootballAPI, matches: MatchService, language: str, timezone_name: str) -> None:
    values = (callback.data or "").split(":")
    league_id, season, direction = integer(values[2]), integer(values[3]), values[4]
    if direction not in {"next", "last"}:
        await callback.answer(translate(language, "common.invalid"), show_alert=True)
        return
    rows = await api.league_fixtures(league_id, season, direction)
    await matches.save_fixtures(rows)
    await callback.answer()
    await render(callback, f"<b>{translate(language, 'leagues.upcoming' if direction == 'next' else 'leagues.results')}</b>", fixture_list(rows, date.today(), 0, language, per_page=10))


@router.callback_query(F.data.startswith("league:scorers:"))
async def scorers(callback: CallbackQuery, api: FootballAPI, language: str) -> None:
    values = (callback.data or "").split(":")
    league_id, season = integer(values[2]), integer(values[3])
    rows = await api.top_scorers(league_id, season)
    await callback.answer()
    if not rows:
        await render(callback, translate(language, "leagues.no_scorers"), league_keyboard(league_id, season, language))
        return
    lines = [f"<b>{translate(language, 'leagues.scorers')} · {season}</b>"]
    for index, row in enumerate(rows[:20], 1):
        stats = row.get("statistics", [{}])[0]
        goals = stats.get("goals", {})
        lines.append(f"{index}. {esc(row.get('player', {}).get('name'))} · {esc(stats.get('team', {}).get('name'))} — <b>{goals.get('total') or 0}</b> ({goals.get('assists') or 0} assists)")
    await render(callback, "\n".join(lines), league_keyboard(league_id, season, language))
