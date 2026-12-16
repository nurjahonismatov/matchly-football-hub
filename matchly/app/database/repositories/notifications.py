from datetime import datetime, timezone

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from ..models import NotificationLog, NotificationPreferences, UserSettings


class NotificationRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def preferences(self, user_id: int) -> NotificationPreferences:
        preferences = await self.session.get(NotificationPreferences, user_id)
        if preferences is None:
            preferences = NotificationPreferences(user_id=user_id)
            self.session.add(preferences)
            await self.session.commit()
        return preferences

    async def settings(self, user_id: int) -> UserSettings:
        settings = await self.session.get(UserSettings, user_id)
        if settings is None:
            settings = UserSettings(user_id=user_id)
            self.session.add(settings)
            await self.session.commit()
        return settings

    async def save_preferences(self, preferences: NotificationPreferences) -> None:
        await self.session.commit()

    async def claim(self, user_id: int, match_id: int | None, kind: str, event_key: str = "") -> bool:
        dedupe_key = f"{user_id}:{match_id or 0}:{kind}:{event_key}"
        statement = (
            insert(NotificationLog)
            .values(user_id=user_id, match_id=match_id, notification_type=kind, dedupe_key=dedupe_key)
            .on_conflict_do_update(
                index_elements=["dedupe_key"],
                set_={"status": "pending", "error_message": None, "attempts": NotificationLog.attempts + 1},
                where=(NotificationLog.status == "failed") & (NotificationLog.attempts < 3),
            )
            .returning(NotificationLog.id)
        )
        claimed = (await self.session.execute(statement)).scalar_one_or_none()
        await self.session.commit()
        return claimed is not None

    async def mark(self, user_id: int, match_id: int | None, kind: str, event_key: str, status: str, error: str | None = None) -> None:
        dedupe_key = f"{user_id}:{match_id or 0}:{kind}:{event_key}"
        log = await self.session.scalar(select(NotificationLog).where(NotificationLog.dedupe_key == dedupe_key))
        if log is not None:
            log.status = status
            log.error_message = error
            log.sent_at = datetime.now(timezone.utc) if status == "sent" else None
            await self.session.commit()

    async def sent_count(self) -> int:
        return await self.session.scalar(
            select(func.count(NotificationLog.id)).where(NotificationLog.status == "sent")
        ) or 0

    async def recent_failures(self, limit: int = 20) -> list[NotificationLog]:
        query = select(NotificationLog).where(NotificationLog.status == "failed").order_by(NotificationLog.created_at.desc()).limit(limit)
        return list((await self.session.scalars(query)).all())
