from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

from app.utils.localization import translate


def admin_menu(language: str) -> InlineKeyboardMarkup:
    t = lambda key: translate(language, key)
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=t("admin.dashboard"), callback_data="admin:dashboard"), InlineKeyboardButton(text=t("admin.users"), callback_data="admin:users")],
        [InlineKeyboardButton(text=t("admin.broadcast"), callback_data="admin:broadcast"), InlineKeyboardButton(text=t("admin.competitions"), callback_data="admin:competitions")],
        [InlineKeyboardButton(text=t("admin.notifications"), callback_data="admin:notifications"), InlineKeyboardButton(text=t("admin.api"), callback_data="admin:api")],
        [InlineKeyboardButton(text=t("admin.admins"), callback_data="admin:admins"), InlineKeyboardButton(text=t("admin.audit"), callback_data="admin:audit")],
        [InlineKeyboardButton(text=t("common.main_menu"), callback_data="menu:main")],
    ])
