import asyncio
from collections.abc import Awaitable, Callable
from datetime import datetime
from typing import Any

from aiogram import BaseMiddleware, F, Router
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message, TelegramObject
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.database.models import AdminLog, Broadcast, BroadcastDelivery, Competition, SystemSetting
from app.database.repositories.admin import AdminRepository
from app.database.repositories.favorites import FavoriteRepository
from app.database.repositories.notifications import NotificationRepository
from app.database.repositories.users import UserRepository
from app.database.repositories.votes import VoteRepository
from app.handlers.helpers import render
from app.keyboards.admin import admin_menu
from app.services.broadcast_service import BroadcastService
from app.utils.localization import translate

router = Router(name="admin")


class AdminAccessMiddleware(BaseMiddleware):
    def __init__(self, session_factory: async_sessionmaker[AsyncSession], environment_ids: set[int]) -> None:
        self.session_factory = session_factory
        self.environment_ids = environment_ids

    async def __call__(self, handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]], event: TelegramObject, data: dict[str, Any]) -> Any:
        user = data.get("event_from_user")
        language = data.get("language", "en")
        if user is None:
            return None
        permission = "dashboard"
        if isinstance(event, CallbackQuery):
            data_value = event.data or ""
            if data_value.startswith("admin:users"):
                permission = "users"
            elif data_value.startswith("admin:broadcast"):
                permission = "broadcast"
            elif data_value.startswith("admin:competition"):
                permission = "competitions"
            elif data_value.startswith("admin:notification") or data_value.startswith("admin:global"):
                permission = "notifications"
            elif data_value.startswith("admin:api"):
                permission = "api"
            elif data_value.startswith("admin:admins") or data_value.startswith("admin:audit"):
                permission = "admins"
        elif isinstance(event, Message):
            command = (event.text or "").split(maxsplit=1)[0].split("@")[0]
            permission = {
                "/admin_user": "users", "/block": "users", "/unblock": "users",
                "/admin_add": "admins", "/admin_remove": "admins",
            }.get(command, "dashboard")
            if command and not command.startswith("/"):
                permission = "broadcast"
        async with self.session_factory() as session:
            allowed = await AdminRepository(session, self.environment_ids).is_admin(user.id, permission)
        if not allowed:
            text = translate(language, "admin.denied")
            if isinstance(event, Message):
                await event.answer(text)
            elif isinstance(event, CallbackQuery):
                await event.answer(text, show_alert=True)
            return None
        return await handler(event, data)


class BroadcastState(StatesGroup):
    audience = State()
    text = State()
    image = State()
    button = State()
    confirm = State()


@router.message(Command("admin"))
async def admin_home(message: Message, language: str) -> None:
    await message.answer(translate(language, "admin.title"), parse_mode="HTML", reply_markup=admin_menu(language))


@router.callback_query(F.data == "admin:dashboard")
async def dashboard(callback: CallbackQuery, session_factory: async_sessionmaker[AsyncSession], language: str) -> None:
    async with session_factory() as session:
        counts = await UserRepository(session).counts()
        favorites = await FavoriteRepository(session).total()
        votes = await VoteRepository(session).total()
        sent = await NotificationRepository(session).sent_count()
        errors = await AdminRepository(session, set()).api_error_count()
    await callback.answer()
    await render(callback, translate(language, "admin.stats", users=counts["total"], active=counts["active"], new_today=counts["new_today"], favorites=favorites, votes=votes, notifications=sent, api_errors=errors), admin_menu(language))


@router.callback_query(F.data == "admin:users")
async def users_panel(callback: CallbackQuery, session_factory: async_sessionmaker[AsyncSession], language: str) -> None:
    async with session_factory() as session:
        users = await UserRepository(session).recent()
    lines = ["<b>Latest users</b>"]
    lines.extend(f"<code>{user.id}</code> · {user.first_name} · {user.language_code} · {user.created_at:%Y-%m-%d}{' · BLOCKED' if user.is_blocked else ''}" for user in users)
    lines.append("\nSearch: /admin_user TELEGRAM_ID\nBlock: /block TELEGRAM_ID\nUnblock: /unblock TELEGRAM_ID")
    await callback.answer()
    await render(callback, "\n".join(lines), admin_menu(language))


@router.message(Command("admin_user"))
async def user_lookup(message: Message, session_factory: async_sessionmaker[AsyncSession], language: str) -> None:
    values = (message.text or "").split()
    if len(values) != 2 or not values[1].isdigit():
        await message.answer("Usage: /admin_user TELEGRAM_ID")
        return
    async with session_factory() as session:
        user = await UserRepository(session).find(int(values[1]))
        preferences = await NotificationRepository(session).preferences(user.id) if user else None
    if user is None:
        await message.answer(translate(language, "admin.user_not_found"))
        return
    await message.answer(f"<b>{user.first_name}</b>\nID: <code>{user.id}</code>\nUsername: @{user.username or '—'}\nLanguage: {user.language_code}\nTimezone: {user.timezone}\nRegistered: {user.created_at:%Y-%m-%d %H:%M UTC}\nBlocked: {user.is_blocked}\nNotifications: {preferences.goals if preferences else '—'}", parse_mode="HTML", reply_markup=admin_menu(language))


async def change_block(message: Message, session_factory: async_sessionmaker[AsyncSession], language: str, blocked: bool) -> None:
    values = (message.text or "").split()
    if len(values) != 2 or not values[1].isdigit():
        await message.answer(f"Usage: /{'block' if blocked else 'unblock'} TELEGRAM_ID")
        return
    user_id = int(values[1])
    async with session_factory() as session:
        updated = await UserRepository(session).set_blocked(user_id, blocked)
        await AdminRepository(session, set()).audit(message.from_user.id, "user.block" if blocked else "user.unblock", str(user_id))
    await message.answer(translate(language, "admin.blocked" if updated else "admin.user_not_found"))


@router.message(Command("block"))
async def block_user(message: Message, session_factory: async_sessionmaker[AsyncSession], language: str) -> None:
    await change_block(message, session_factory, language, True)


@router.message(Command("unblock"))
async def unblock_user(message: Message, session_factory: async_sessionmaker[AsyncSession], language: str) -> None:
    await change_block(message, session_factory, language, False)


@router.callback_query(F.data == "admin:broadcast")
async def broadcast_start(callback: CallbackQuery, state: FSMContext, language: str) -> None:
    await state.set_state(BroadcastState.audience)
    await callback.answer()
    await render(callback, "Send <b>all</b> or comma-separated Telegram IDs for a selected audience.")


@router.message(BroadcastState.audience)
async def broadcast_audience(message: Message, state: FSMContext) -> None:
    audience = (message.text or "").strip()
    if audience != "all" and (not audience or any(not value.strip().isdigit() for value in audience.split(","))):
        await message.answer("Send all or comma-separated numeric Telegram IDs.")
        return
    await state.update_data(audience=audience)
    await state.set_state(BroadcastState.text)
    await message.answer("Send the announcement text. Basic Telegram HTML is supported.")


@router.message(BroadcastState.text)
async def broadcast_text(message: Message, state: FSMContext) -> None:
    text = (message.text or "").strip()
    if not text or len(text) > 3500:
        await message.answer("Text must contain 1–3500 characters.")
        return
    await state.update_data(text=text)
    await state.set_state(BroadcastState.image)
    await message.answer("Send a public HTTPS image URL, or /skip.")


@router.message(BroadcastState.image)
async def broadcast_image(message: Message, state: FSMContext) -> None:
    image = (message.text or "").strip()
    if image != "/skip" and not image.startswith("https://"):
        await message.answer("Send a valid HTTPS image URL or /skip.")
        return
    await state.update_data(image_url=None if image == "/skip" else image)
    await state.set_state(BroadcastState.button)
    await message.answer("Send one inline button as Label|https://example.com, or /skip.")


@router.message(BroadcastState.button)
async def broadcast_button(message: Message, state: FSMContext, session_factory: async_sessionmaker[AsyncSession], language: str) -> None:
    button = (message.text or "").strip()
    button_text = button_url = None
    if button != "/skip":
        values = button.split("|", 1)
        if len(values) != 2 or not values[0].strip() or not values[1].startswith("https://"):
            await message.answer("Use Label|https://example.com or /skip.")
            return
        button_text, button_url = values[0].strip()[:80], values[1].strip()
    await state.update_data(button_text=button_text, button_url=button_url)
    data = await state.get_data()
    async with session_factory() as session:
        if data["audience"] == "all":
            ids = await UserRepository(session).all_ids()
        else:
            ids = [int(value) for value in data["audience"].split(",")]
    await state.update_data(user_ids=ids)
    await state.set_state(BroadcastState.confirm)
    keyboard = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="Confirm", callback_data="admin:broadcast:confirm"), InlineKeyboardButton(text="Cancel", callback_data="admin:broadcast:cancel")]])
    await message.answer(translate(language, "admin.broadcast_confirm", users=len(ids), text=data["text"]), parse_mode="HTML", reply_markup=keyboard)


@router.callback_query(F.data == "admin:broadcast:cancel")
async def broadcast_cancel(callback: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    await callback.answer("Cancelled")
    await render(callback, "Broadcast cancelled.", admin_menu("en"))


@router.callback_query(F.data == "admin:broadcast:confirm", BroadcastState.confirm)
async def broadcast_confirm(callback: CallbackQuery, state: FSMContext, session_factory: async_sessionmaker[AsyncSession], broadcasts: BroadcastService, language: str) -> None:
    data = await state.get_data()
    ids = data.get("user_ids", [])
    async with session_factory() as session:
        broadcast = Broadcast(admin_user_id=callback.from_user.id, text=data["text"], image_url=data.get("image_url"), button_text=data.get("button_text"), button_url=data.get("button_url"), total=len(ids))
        session.add(broadcast)
        await session.flush()
        for user_id in ids:
            session.add(BroadcastDelivery(broadcast_id=broadcast.id, user_id=user_id))
        await session.commit()
        broadcast_id = broadcast.id
        await AdminRepository(session, set()).audit(callback.from_user.id, "broadcast.create", str(broadcast_id), {"audience": len(ids)})
    await state.clear()
    asyncio.create_task(broadcasts.deliver(broadcast_id))
    await callback.answer()
    await render(callback, translate(language, "admin.broadcast_queued", id=broadcast_id, users=len(ids)), admin_menu(language))


@router.callback_query(F.data == "admin:competitions")
async def competitions_panel(callback: CallbackQuery, session_factory: async_sessionmaker[AsyncSession], language: str) -> None:
    async with session_factory() as session:
        rows = list((await session.scalars(select(Competition).order_by(Competition.featured.desc(), Competition.name).limit(30))).all())
    buttons = []
    for row in rows:
        buttons.append([InlineKeyboardButton(text=f"{'✓' if row.enabled else '×'} {row.name}"[:60], callback_data=f"admin:competition:{row.id}")])
    buttons.append([InlineKeyboardButton(text=translate(language, "common.back"), callback_data="admin:dashboard")])
    await callback.answer()
    await render(callback, "<b>Competition management</b>\nSelect a competition to toggle availability or featured status.", InlineKeyboardMarkup(inline_keyboard=buttons))


@router.callback_query(F.data.startswith("admin:competition:"))
async def competition_manage(callback: CallbackQuery, session_factory: async_sessionmaker[AsyncSession], language: str) -> None:
    raw = (callback.data or "").rsplit(":", 1)[-1]
    competition_id = int(raw) if raw.isdigit() else 0
    async with session_factory() as session:
        competition = await session.get(Competition, competition_id)
        if competition is None:
            await callback.answer("Competition not found", show_alert=True)
            return
        keyboard = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text=f"Enabled: {competition.enabled}", callback_data=f"admin:competition_toggle:{competition_id}")],
            [InlineKeyboardButton(text=f"Featured: {competition.featured}", callback_data=f"admin:competition_feature:{competition_id}")],
            [InlineKeyboardButton(text=translate(language, "common.back"), callback_data="admin:competitions")],
        ])
        name = competition.name
    await callback.answer()
    await render(callback, f"<b>{name}</b>", keyboard)


async def toggle_competition(callback: CallbackQuery, session_factory: async_sessionmaker[AsyncSession], field: str) -> None:
    raw = (callback.data or "").rsplit(":", 1)[-1]
    competition_id = int(raw) if raw.isdigit() else 0
    async with session_factory() as session:
        competition = await session.get(Competition, competition_id)
        if competition:
            setattr(competition, field, not getattr(competition, field))
            await AdminRepository(session, set()).audit(callback.from_user.id, f"competition.{field}", str(competition_id), {"value": getattr(competition, field)})
    await callback.answer("Updated")


@router.callback_query(F.data.startswith("admin:competition_toggle:"))
async def competition_toggle(callback: CallbackQuery, session_factory: async_sessionmaker[AsyncSession]) -> None:
    await toggle_competition(callback, session_factory, "enabled")


@router.callback_query(F.data.startswith("admin:competition_feature:"))
async def competition_feature(callback: CallbackQuery, session_factory: async_sessionmaker[AsyncSession]) -> None:
    await toggle_competition(callback, session_factory, "featured")


@router.callback_query(F.data == "admin:notifications")
async def notification_panel(callback: CallbackQuery, session_factory: async_sessionmaker[AsyncSession], language: str) -> None:
    async with session_factory() as session:
        failures = await NotificationRepository(session).recent_failures()
        setting = await session.get(SystemSetting, "notifications")
        enabled = True if setting is None else bool(setting.value.get("enabled", True))
    keyboard = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text=f"Global notifications: {enabled}", callback_data="admin:global_notifications")], [InlineKeyboardButton(text=translate(language, "common.back"), callback_data="admin:dashboard")]])
    lines = [f"<b>Notification history</b>\nGlobal delivery: {enabled}"]
    lines.extend(f"{item.created_at:%Y-%m-%d %H:%M} · {item.user_id} · {item.notification_type}: {item.error_message or 'Failed'}" for item in failures)
    if not failures:
        lines.append("No recent delivery failures.")
    await callback.answer()
    await render(callback, "\n".join(lines), keyboard)


@router.callback_query(F.data == "admin:global_notifications")
async def global_notifications(callback: CallbackQuery, session_factory: async_sessionmaker[AsyncSession], language: str) -> None:
    async with session_factory() as session:
        setting = await session.get(SystemSetting, "notifications")
        if setting is None:
            setting = SystemSetting(key="notifications", value={"enabled": True})
            session.add(setting)
        setting.value = {"enabled": not setting.value.get("enabled", True)}
        await AdminRepository(session, set()).audit(callback.from_user.id, "notifications.global", details=setting.value)
    await callback.answer("Updated")
    await notification_panel(callback, session_factory, language)


@router.callback_query(F.data == "admin:api")
async def api_panel(callback: CallbackQuery, session_factory: async_sessionmaker[AsyncSession], language: str) -> None:
    async with session_factory() as session:
        repository = AdminRepository(session, set())
        latest = await repository.latest_api_request()
        success = await repository.latest_api_success()
        errors = await repository.api_error_count()
    await callback.answer()
    await render(callback, translate(language, "admin.api_status", status=latest.status_code if latest else "No requests yet", success=f"{success.created_at:%Y-%m-%d %H:%M UTC}" if success else "—", remaining=latest.requests_remaining if latest and latest.requests_remaining is not None else "Not supplied", errors=errors), admin_menu(language))


@router.callback_query(F.data == "admin:admins")
async def admins_panel(callback: CallbackQuery, session_factory: async_sessionmaker[AsyncSession], language: str) -> None:
    async with session_factory() as session:
        admins = await AdminRepository(session, set()).list()
    lines = [translate(language, "admin.admin_prompt")]
    lines.extend(f"<code>{admin.user_id}</code> · {', '.join(admin.permissions or [])}" for admin in admins)
    await callback.answer()
    await render(callback, "\n".join(lines), admin_menu(language))


@router.message(Command("admin_add"))
async def admin_add(message: Message, session_factory: async_sessionmaker[AsyncSession]) -> None:
    values = (message.text or "").split(maxsplit=2)
    if len(values) < 2 or not values[1].isdigit():
        await message.answer("Usage: /admin_add TELEGRAM_ID dashboard,users,broadcast,competitions,notifications,api,admins")
        return
    permissions = values[2].split(",") if len(values) == 3 else ["dashboard"]
    async with session_factory() as session:
        user = await UserRepository(session).find(int(values[1]))
        if user is None:
            await message.answer("That Telegram user must start the bot before becoming an administrator.")
            return
        await AdminRepository(session, set()).add(int(values[1]), permissions, message.from_user.id)
    await message.answer("Administrator saved.")


@router.message(Command("admin_remove"))
async def admin_remove(message: Message, session_factory: async_sessionmaker[AsyncSession]) -> None:
    values = (message.text or "").split()
    if len(values) != 2 or not values[1].isdigit():
        await message.answer("Usage: /admin_remove TELEGRAM_ID")
        return
    async with session_factory() as session:
        await AdminRepository(session, set()).remove(int(values[1]), message.from_user.id)
    await message.answer("Administrator removed.")


@router.callback_query(F.data == "admin:audit")
async def audit_panel(callback: CallbackQuery, session_factory: async_sessionmaker[AsyncSession], language: str) -> None:
    async with session_factory() as session:
        rows = list((await session.scalars(select(AdminLog).order_by(AdminLog.created_at.desc()).limit(25))).all())
    lines = ["<b>Administrative audit log</b>"]
    lines.extend(f"{row.created_at:%Y-%m-%d %H:%M} · {row.admin_user_id} · {row.action} {row.target or ''}" for row in rows)
    if not rows:
        lines.append("No actions recorded yet.")
    await callback.answer()
    await render(callback, "\n".join(lines), admin_menu(language))
