from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from ..models import NotificationPreferences, User, UserSettings


class UserRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get_or_create(
        self,
        telegram_id: int,
        username: str | None,
        first_name: str,
        language: str,
        timezone_name: str,
    ) -> tuple[User, bool]:
        user = await self.session.get(User, telegram_id)
        created = user is None
        if user is None:
            user = User(
                id=telegram_id,
                username=username,
                first_name=first_name,
                language_code=language,
                timezone=timezone_name,
            )
            self.session.add(user)
            self.session.add(UserSettings(user_id=telegram_id))
            self.session.add(NotificationPreferences(user_id=telegram_id))
        else:
            user.username = username
            user.first_name = first_name
            user.last_active_at = datetime.now(timezone.utc)
        await self.session.commit()
        return user, created

    async def set_language(self, user_id: int, language: str) -> None:
        user = await self.session.get(User, user_id)
        if user is None:
            raise ValueError("User not found")
        user.language_code = language
        await self.session.commit()

    async def set_timezone(self, user_id: int, timezone_name: str) -> None:
        user = await self.session.get(User, user_id)
        if user is None:
            raise ValueError("User not found")
        user.timezone = timezone_name
        await self.session.commit()

    async def set_blocked(self, user_id: int, blocked: bool) -> bool:
        user = await self.session.get(User, user_id)
        if user is None:
            return False
        user.is_blocked = blocked
        await self.session.commit()
        return True

    async def find(self, telegram_id: int) -> User | None:
        return await self.session.get(User, telegram_id)

    async def counts(self) -> dict[str, int]:
        today = datetime.now(timezone.utc).date()
        active_since = datetime.now(timezone.utc) - timedelta(days=7)
        total = await self.session.scalar(select(func.count(User.id))) or 0
        blocked = await self.session.scalar(select(func.count(User.id)).where(User.is_blocked)) or 0
        new_today = await self.session.scalar(
            select(func.count(User.id)).where(func.date(User.created_at) == today)
        ) or 0
        active = await self.session.scalar(
            select(func.count(User.id)).where(User.last_active_at >= active_since, ~User.is_blocked)
        ) or 0
        return {"total": total, "active": active, "new_today": new_today, "blocked": blocked}

    async def all_ids(self, only_unblocked: bool = True) -> list[int]:
        query = select(User.id)
        if only_unblocked:
            query = query.where(~User.is_blocked)
        return list((await self.session.scalars(query)).all())

    async def recent(self, limit: int = 50) -> list[User]:
        return list((await self.session.scalars(select(User).order_by(User.created_at.desc()).limit(limit))).all())
