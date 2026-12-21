from __future__ import annotations

from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload

from ..models import Club, FavoriteClub


class FavoriteRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def upsert_club(self, data: dict) -> Club:
        club = await self.session.get(Club, int(data["id"]))
        if club is None:
            club = Club(id=int(data["id"]), name=str(data["name"]))
            self.session.add(club)
        club.name = str(data["name"])
        club.code = data.get("code")
        club.country = data.get("country")
        club.logo_url = data.get("logo")
        await self.session.flush()
        return club

    async def add(self, user_id: int, club_data: dict) -> Club:
        club = await self.upsert_club(club_data)
        statement = insert(FavoriteClub).values(user_id=user_id, club_id=club.id).on_conflict_do_nothing()
        await self.session.execute(statement)
        await self.session.commit()
        return club

    async def remove(self, user_id: int, club_id: int) -> None:
        await self.session.execute(
            delete(FavoriteClub).where(FavoriteClub.user_id == user_id, FavoriteClub.club_id == club_id)
        )
        await self.session.commit()

    async def list(self, user_id: int) -> list[FavoriteClub]:
        query = (
            select(FavoriteClub)
            .options(joinedload(FavoriteClub.club))
            .where(FavoriteClub.user_id == user_id)
            .order_by(FavoriteClub.created_at)
        )
        return list((await self.session.scalars(query)).unique().all())

    async def club_ids(self, user_id: int) -> list[int]:
        return list(
            (await self.session.scalars(select(FavoriteClub.club_id).where(FavoriteClub.user_id == user_id))).all()
        )

    async def followers(self, club_ids: set[int]) -> list[int]:
        if not club_ids:
            return []
        query = select(FavoriteClub.user_id).where(FavoriteClub.club_id.in_(club_ids))
        return list((await self.session.scalars(query)).all())

    async def distinct_club_ids(self) -> list[int]:
        return list((await self.session.scalars(select(FavoriteClub.club_id).distinct())).all())

    async def total(self) -> int:
        return await self.session.scalar(select(func.count(FavoriteClub.id))) or 0
