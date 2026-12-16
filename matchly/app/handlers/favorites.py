from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, Message
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.database.repositories.favorites import FavoriteRepository
from app.handlers.helpers import answer_message, render
from app.keyboards.favorites import favorite_rows, favorites_menu, search_results
from app.keyboards.matches import fixture_list
from app.services.football_api import FootballAPI
from app.services.match_service import MatchService
from app.utils.callbacks import integer
from app.utils.localization import translate

router = Router(name="favorites")


class ClubSearch(StatesGroup):
    query = State()


async def show_favorites(callback: CallbackQuery, session_factory: async_sessionmaker[AsyncSession], language: str) -> None:
    async with session_factory() as session:
        favorites = await FavoriteRepository(session).list(callback.from_user.id)
    text = translate(language, "favorites.title")
    if not favorites:
        text += "\n\n" + translate(language, "favorites.none")
    await render(callback, text, favorite_rows(favorites, language))


@router.callback_query(F.data == "menu:favorites")
async def favorites_home(callback: CallbackQuery, session_factory: async_sessionmaker[AsyncSession], language: str) -> None:
    await callback.answer()
    await show_favorites(callback, session_factory, language)


@router.callback_query(F.data.in_({"favorites:search", "menu:search"}))
async def search_prompt(callback: CallbackQuery, state: FSMContext, language: str) -> None:
    await state.set_state(ClubSearch.query)
    await callback.answer()
    key = "search.prompt" if callback.data == "menu:search" else "favorites.search_prompt"
    await render(callback, translate(language, key))


@router.message(ClubSearch.query)
async def search_club(message: Message, state: FSMContext, api: FootballAPI, language: str) -> None:
    query = (message.text or "").strip()
    if not 2 <= len(query) <= 80:
        await message.answer(translate(language, "favorites.not_found"))
        return
    results = await api.search_teams(query)
    await state.clear()
    if not results:
        await message.answer(translate(language, "favorites.not_found"))
        return
    await message.answer(f"<b>{query}</b>", parse_mode="HTML", reply_markup=search_results(results, language))


@router.callback_query(F.data.startswith("favorites:add:"))
async def add_favorite(callback: CallbackQuery, api: FootballAPI, session_factory: async_sessionmaker[AsyncSession], language: str) -> None:
    club_id = integer((callback.data or "").rsplit(":", 1)[-1])
    result = await api.team(club_id)
    if result is None or not result.get("team", {}).get("id"):
        await callback.answer(translate(language, "favorites.not_found"), show_alert=True)
        return
    team = result["team"]
    async with session_factory() as session:
        await FavoriteRepository(session).add(callback.from_user.id, team)
    await callback.answer(translate(language, "favorites.added", club=team["name"]))
    await show_favorites(callback, session_factory, language)


@router.callback_query(F.data.startswith("favorites:remove:"))
async def remove_favorite(callback: CallbackQuery, session_factory: async_sessionmaker[AsyncSession], language: str) -> None:
    club_id = integer((callback.data or "").rsplit(":", 1)[-1])
    async with session_factory() as session:
        await FavoriteRepository(session).remove(callback.from_user.id, club_id)
    await callback.answer(translate(language, "favorites.removed"))
    await show_favorites(callback, session_factory, language)


@router.callback_query(F.data.startswith("favorites:upcoming:") | F.data.startswith("favorites:recent:"))
async def favorite_fixtures(callback: CallbackQuery, session_factory: async_sessionmaker[AsyncSession], api: FootballAPI, matches: MatchService, language: str, timezone_name: str) -> None:
    values = (callback.data or "").split(":")
    recent = values[1] == "recent"
    page = max(0, int(values[2])) if values[2].isdigit() else 0
    async with session_factory() as session:
        club_ids = await FavoriteRepository(session).club_ids(callback.from_user.id)
    fixtures = []
    for club_id in club_ids:
        rows = await api.team_fixtures(club_id, last_count=5 if recent else None, next_count=None if recent else 5)
        fixtures.extend(rows)
    unique = {item.get("fixture", {}).get("id"): item for item in fixtures if item.get("fixture", {}).get("id")}
    ordered = sorted(unique.values(), key=lambda item: item.get("fixture", {}).get("date", ""), reverse=recent)
    await matches.save_fixtures(ordered)
    await callback.answer()
    from datetime import date

    text = translate(language, "favorites.recent" if recent else "favorites.upcoming")
    if not ordered:
        text += "\n\n" + translate(language, "favorites.no_matches")
    await render(callback, f"<b>{text}</b>", fixture_list(ordered, date.today(), page, language, per_page=6))
