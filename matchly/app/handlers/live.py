from aiogram import F, Router
from aiogram.types import CallbackQuery

from app.handlers.helpers import render
from app.keyboards.matches import fixture_list
from app.services.football_api import FootballAPI
from app.services.match_service import MatchService
from app.utils.localization import translate

router = Router(name="live")


@router.callback_query(F.data == "menu:live")
async def live_scores(callback: CallbackQuery, api: FootballAPI, matches: MatchService, language: str, timezone_name: str) -> None:
    fixtures = await api.live_fixtures()
    await matches.save_fixtures(fixtures)
    text = translate(language, "live.title")
    if not fixtures:
        text += "\n\n" + translate(language, "live.none")
    await callback.answer()
    from datetime import date

    await render(callback, text, fixture_list(fixtures, date.today(), 0, language, per_page=10))
