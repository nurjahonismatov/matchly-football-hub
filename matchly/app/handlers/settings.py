from aiogram import F, Router
from aiogram.filters import Command
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.database.repositories.users import UserRepository
from app.handlers.helpers import render
from app.keyboards.main import language_keyboard, main_menu
from app.utils.localization import SUPPORTED_LANGUAGES, translate
from app.utils.timezone import SUPPORTED_TIMEZONES, valid_timezone

router = Router(name="settings")


def settings_keyboard(language: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=translate(language, "settings.language"), callback_data="settings:language")],
        [InlineKeyboardButton(text=translate(language, "settings.timezone"), callback_data="settings:timezone")],
        [InlineKeyboardButton(text=translate(language, "common.back"), callback_data="menu:main")],
    ])


@router.callback_query(F.data == "menu:settings")
async def settings_home(callback: CallbackQuery, language: str, timezone_name: str) -> None:
    await callback.answer()
    await render(callback, translate(language, "settings.title", language=SUPPORTED_LANGUAGES[language], timezone=timezone_name), settings_keyboard(language))


@router.callback_query(F.data == "settings:language")
async def select_language(callback: CallbackQuery, language: str) -> None:
    await callback.answer()
    await render(callback, translate(language, "start.choose_language"), language_keyboard("settings_language"))


@router.callback_query(F.data.startswith("settings_language:"))
async def save_language(callback: CallbackQuery, session_factory: async_sessionmaker[AsyncSession]) -> None:
    selected = (callback.data or "").rsplit(":", 1)[-1]
    if selected not in SUPPORTED_LANGUAGES:
        await callback.answer("Invalid language", show_alert=True)
        return
    async with session_factory() as session:
        await UserRepository(session).set_language(callback.from_user.id, selected)
    await callback.answer(translate(selected, "start.language_saved"))
    await render(callback, translate(selected, "start.welcome"), main_menu(selected))


@router.callback_query(F.data == "settings:timezone")
async def select_timezone(callback: CallbackQuery, language: str) -> None:
    rows = [[InlineKeyboardButton(text=zone, callback_data=f"settings:zone:{zone}")] for zone in SUPPORTED_TIMEZONES]
    rows.append([InlineKeyboardButton(text=translate(language, "common.back"), callback_data="menu:settings")])
    await callback.answer()
    await render(callback, translate(language, "settings.choose_timezone") + "\n\n" + translate(language, "settings.custom_timezone"), InlineKeyboardMarkup(inline_keyboard=rows))


@router.callback_query(F.data.startswith("settings:zone:"))
async def save_timezone(callback: CallbackQuery, session_factory: async_sessionmaker[AsyncSession], language: str) -> None:
    zone = (callback.data or "").removeprefix("settings:zone:")
    if not valid_timezone(zone):
        await callback.answer("Invalid timezone", show_alert=True)
        return
    async with session_factory() as session:
        await UserRepository(session).set_timezone(callback.from_user.id, zone)
    await callback.answer(translate(language, "settings.timezone_saved", timezone=zone))
    await render(callback, translate(language, "settings.title", language=SUPPORTED_LANGUAGES[language], timezone=zone), settings_keyboard(language))


@router.message(Command("timezone"))
async def custom_timezone(message: Message, session_factory: async_sessionmaker[AsyncSession], language: str, timezone_name: str) -> None:
    values = (message.text or "").split(maxsplit=1)
    if len(values) != 2 or not valid_timezone(values[1].strip()):
        await message.answer(translate(language, "settings.custom_timezone"))
        return
    zone = values[1].strip()
    async with session_factory() as session:
        await UserRepository(session).set_timezone(message.from_user.id, zone)
    await message.answer(translate(language, "settings.timezone_saved", timezone=zone), reply_markup=main_menu(language))
