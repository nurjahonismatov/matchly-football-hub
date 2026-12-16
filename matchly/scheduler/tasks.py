import logging

from apscheduler.schedulers.asyncio import AsyncIOScheduler

from app.services.notification_service import NotificationService

logger = logging.getLogger(__name__)


def create_scheduler(notifications: NotificationService) -> AsyncIOScheduler:
    scheduler = AsyncIOScheduler(timezone="UTC")

    async def guarded(name: str, coroutine_factory) -> None:
        try:
            await coroutine_factory()
        except Exception:
            logger.exception("Scheduled task failed: %s", name)

    scheduler.add_job(
        guarded, "interval", args=["favorite fixture sync", notifications.sync_favorite_fixtures],
        minutes=15, id="favorite-fixture-sync", max_instances=1, coalesce=True,
    )
    scheduler.add_job(
        guarded, "interval", args=["upcoming notifications", notifications.process_upcoming],
        minutes=1, id="upcoming-notifications", max_instances=1, coalesce=True,
    )
    scheduler.add_job(
        guarded, "interval", args=["live notifications", notifications.process_live],
        minutes=1, id="live-notifications", max_instances=1, coalesce=True,
    )
    scheduler.add_job(
        guarded, "interval", args=["lineup notifications", notifications.process_lineups],
        minutes=5, id="lineup-notifications", max_instances=1, coalesce=True,
    )
    return scheduler
