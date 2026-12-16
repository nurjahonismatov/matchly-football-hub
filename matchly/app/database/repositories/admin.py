from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from ..models import AdminLog, Administrator, ApiRequestLog


class AdminRepository:
    def __init__(self, session: AsyncSession, environment_ids: set[int]) -> None:
        self.session = session
        self.environment_ids = environment_ids

    async def is_admin(self, user_id: int, permission: str | None = None) -> bool:
        if user_id in self.environment_ids:
            return True
        admin = await self.session.get(Administrator, user_id)
        if admin is None:
            return False
        return permission is None or permission in (admin.permissions or [])

    async def add(self, user_id: int, permissions: list[str], added_by: int) -> None:
        admin = await self.session.get(Administrator, user_id)
        if admin is None:
            admin = Administrator(user_id=user_id, added_by=added_by)
            self.session.add(admin)
        admin.permissions = permissions
        self.session.add(AdminLog(admin_user_id=added_by, action="admin.add", target=str(user_id), details={"permissions": permissions}))
        await self.session.commit()

    async def remove(self, user_id: int, removed_by: int) -> None:
        admin = await self.session.get(Administrator, user_id)
        if admin is not None:
            await self.session.delete(admin)
        self.session.add(AdminLog(admin_user_id=removed_by, action="admin.remove", target=str(user_id)))
        await self.session.commit()

    async def list(self) -> list[Administrator]:
        return list((await self.session.scalars(select(Administrator).order_by(Administrator.created_at))).all())

    async def audit(self, admin_id: int, action: str, target: str | None = None, details: dict | None = None) -> None:
        self.session.add(AdminLog(admin_user_id=admin_id, action=action, target=target, details=details or {}))
        await self.session.commit()

    async def latest_api_success(self) -> ApiRequestLog | None:
        query = select(ApiRequestLog).where(ApiRequestLog.status_code == 200).order_by(ApiRequestLog.created_at.desc()).limit(1)
        return await self.session.scalar(query)

    async def latest_api_request(self) -> ApiRequestLog | None:
        return await self.session.scalar(select(ApiRequestLog).order_by(ApiRequestLog.created_at.desc()).limit(1))

    async def api_error_count(self) -> int:
        return await self.session.scalar(select(func.count(ApiRequestLog.id)).where(ApiRequestLog.status_code >= 400)) or 0
