from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

from app.database.models import FavoriteClub
from app.utils.localization import translate


def favorites_menu(language: str) -> InlineKeyboardMarkup:
    t = lambda key: translate(language, key)
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=t("favorites.add"), callback_data="favorites:search")],
        [InlineKeyboardButton(text=t("favorites.upcoming"), callback_data="favorites:upcoming:0"), InlineKeyboardButton(text=t("favorites.recent"), callback_data="favorites:recent:0")],
        [InlineKeyboardButton(text=t("common.back"), callback_data="menu:main")],
    ])


def favorite_rows(favorites: list[FavoriteClub], language: str) -> InlineKeyboardMarkup:
    rows = [[InlineKeyboardButton(text=f"⭐ {item.club.name} · Remove", callback_data=f"favorites:remove:{item.club_id}")] for item in favorites]
    rows.extend([
        [InlineKeyboardButton(text=translate(language, "favorites.add"), callback_data="favorites:search")],
        [InlineKeyboardButton(text=translate(language, "common.back"), callback_data="menu:favorites")],
    ])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def search_results(results: list[dict], language: str) -> InlineKeyboardMarkup:
    rows = []
    for result in results[:10]:
        team = result.get("team", {})
        rows.append([InlineKeyboardButton(text=f"⭐ {team.get('name', 'Club')}"[:64], callback_data=f"favorites:add:{team.get('id')}")])
    rows.append([InlineKeyboardButton(text=translate(language, "common.back"), callback_data="menu:favorites")])
    return InlineKeyboardMarkup(inline_keyboard=rows)
