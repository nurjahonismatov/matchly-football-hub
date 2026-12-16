from aiogram import F, Router
from aiogram.filters import CommandStart
from aiogram.types import CallbackQuery, Message
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.database.repositories.users import UserRepository
from app.handlers.helpers import render
from app.keyboards.main import language_keyboard, main_menu
from app.utils.localization import translate

router = Router(name="start")


@router.message(CommandStart())
async def start(message: Message, language: str, is_new_user: bool) -> None:
    if is_new_user:
        await message.answer(translate(language, "start.choose_language"), parse_mode="HTML", reply_markup=language_keyboard("start_language"))
        return
    await message.answer(translate(language, "start.welcome"), parse_mode="HTML", reply_markup=main_menu(language))


@router.callback_query(F.data == "menu:main")
async def open_main(callback: CallbackQuery, language: str) -> None:
    await callback.answer()
    await render(callback, translate(language, "start.welcome"), main_menu(language))


@router.callback_query(F.data.startswith("start_language:"))
async def choose_first_language(callback: CallbackQuery, session_factory: async_sessionmaker[AsyncSession]) -> None:
    selected = (callback.data or "").split(":")[-1]
    if selected not in {"en", "uz", "ru"}:
        await callback.answer("Invalid language", show_alert=True)
        return
    async with session_factory() as session:
        await UserRepository(session).set_language(callback.from_user.id, selected)
    await callback.answer(translate(selected, "start.language_saved"))
    await render(callback, translate(selected, "start.welcome"), main_menu(selected))
