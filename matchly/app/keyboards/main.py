from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

from app.utils.localization import SUPPORTED_LANGUAGES, translate


def main_menu(language: str) -> InlineKeyboardMarkup:
    t = lambda key: translate(language, key)
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text=t("menu.matches"), callback_data="menu:matches"), InlineKeyboardButton(text=t("menu.live"), callback_data="menu:live")],
            [InlineKeyboardButton(text=t("menu.favorites"), callback_data="menu:favorites"), InlineKeyboardButton(text=t("menu.leagues"), callback_data="menu:leagues")],
            [InlineKeyboardButton(text=t("menu.predictions"), callback_data="menu:predictions"), InlineKeyboardButton(text=t("menu.notifications"), callback_data="menu:notifications")],
            [InlineKeyboardButton(text=t("menu.search"), callback_data="menu:search"), InlineKeyboardButton(text=t("menu.settings"), callback_data="menu:settings")],
        ]
    )


def language_keyboard(prefix: str = "language") -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text=name, callback_data=f"{prefix}:{code}")]
            for code, name in SUPPORTED_LANGUAGES.items()
        ]
    )


def back_button(language: str, callback_data: str = "menu:main") -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[[InlineKeyboardButton(text=translate(language, "common.back"), callback_data=callback_data)]]
    )
