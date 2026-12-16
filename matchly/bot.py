import asyncio
import logging

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.fsm.storage.redis import RedisStorage
from aiogram.types import ErrorEvent

from app.database.session import Database
from app.handlers import admin, favorites, leagues, live, matches, notifications, predictions, settings as settings_handler, start
from app.middlewares.language import LanguageMiddleware
from app.middlewares.throttling import ThrottlingMiddleware
from app.services.broadcast_service import BroadcastService
from app.services.football_api import FootballAPI, FootballAPIError
from app.services.match_cards import MatchCardRenderer
from app.services.match_service import MatchService
from app.services.notification_service import NotificationService
from app.services.prediction_service import PredictionService
from app.services.voting_service import VotingService
from app.utils.callbacks import CallbackError
from app.utils.localization import translate
from config import get_settings
from scheduler.tasks import create_scheduler


async def main() -> None:
    config = get_settings()
    logging.basicConfig(
        level=config.log_level,
        format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    )
    database = Database(config.database_url)
    bot = Bot(config.bot_token, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
    storage = RedisStorage.from_url(config.redis_url) if config.redis_url else MemoryStorage()
    dispatcher = Dispatcher(storage=storage)
    api = FootballAPI(
        api_key=config.api_football_key,
        base_url=config.api_football_base_url,
        timeout=config.api_timeout_seconds,
        max_retries=config.api_max_retries,
        live_ttl=config.cache_live_seconds,
        fixture_ttl=config.cache_fixture_seconds,
        reference_ttl=config.cache_reference_seconds,
        redis_url=config.redis_url,
        session_factory=database.session_factory,
    )
    match_service = MatchService(api, database.session_factory)
    match_cards = MatchCardRenderer()
    voting_service = VotingService(database.session_factory)
    prediction_service = PredictionService(api)
    notification_service = NotificationService(
        bot, api, match_service, database.session_factory, config.telegram_messages_per_second
    )
    broadcast_service = BroadcastService(bot, database.session_factory)
    dispatcher.workflow_data.update(
        api=api,
        matches=match_service,
        match_cards=match_cards,
        voting=voting_service,
        predictions=prediction_service,
        session_factory=database.session_factory,
        broadcasts=broadcast_service,
    )
    dispatcher.message.outer_middleware(
        LanguageMiddleware(database.session_factory, config.default_language, config.default_timezone)
    )
    dispatcher.callback_query.outer_middleware(
        LanguageMiddleware(database.session_factory, config.default_language, config.default_timezone)
    )
    dispatcher.message.outer_middleware(ThrottlingMiddleware())
    dispatcher.callback_query.outer_middleware(ThrottlingMiddleware())
    admin_middleware = admin.AdminAccessMiddleware(database.session_factory, config.administrator_ids)
    admin.router.message.middleware(admin_middleware)
    admin.router.callback_query.middleware(admin_middleware)
    for router in (
        start.router,
        matches.router,
        live.router,
        favorites.router,
        leagues.router,
        predictions.router,
        notifications.router,
        settings_handler.router,
        admin.router,
    ):
        dispatcher.include_router(router)

    @dispatcher.errors()
    async def handle_error(event: ErrorEvent) -> bool:
        exception = event.exception
        if not isinstance(exception, (FootballAPIError, CallbackError, ValueError)):
            logging.getLogger("matchly").exception("Unhandled bot update", exc_info=exception)
        language = "en"
        if event.update.message and event.update.message.from_user:
            language = event.update.message.from_user.language_code or "en"
        text_key = "common.invalid" if isinstance(exception, CallbackError) else "common.error"
        if event.update.callback_query:
            language = getattr(event.update.callback_query.from_user, "language_code", "en") or "en"
            await event.update.callback_query.answer(translate(language if language in {"en", "uz", "ru"} else "en", text_key), show_alert=True)
        elif event.update.message:
            await event.update.message.answer(translate(language if language in {"en", "uz", "ru"} else "en", text_key))
        return True

    scheduler = create_scheduler(notification_service)
    scheduler.start()
    logging.info("MATCHLY started with PostgreSQL persistence and scheduled notifications")
    try:
        await dispatcher.start_polling(bot, allowed_updates=dispatcher.resolve_used_update_types())
    finally:
        scheduler.shutdown(wait=False)
        await api.close()
        await match_cards.close()
        await database.close()
        await bot.session.close()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except (KeyboardInterrupt, SystemExit):
        pass
