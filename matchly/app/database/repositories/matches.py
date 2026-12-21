from datetime import datetime, timedelta, timezone

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload

from ..models import FavoriteClub, Match, NotificationPreferences, User, UserSettings


class MatchRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get(self, match_id: int) -> Match | None:
        query = select(Match).options(joinedload(Match.home_club), joinedload(Match.away_club), joinedload(Match.competition)).where(Match.id == match_id)
        return await self.session.scalar(query)

    async def upcoming_for_followers(self, horizon_minutes: int = 65) -> list[Match]:
        now = datetime.now(timezone.utc)
        query = (
            select(Match)
            .options(joinedload(Match.home_club), joinedload(Match.away_club), joinedload(Match.competition))
            .where(Match.status.in_(["NS", "TBD"]), Match.kickoff_utc >= now - timedelta(minutes=5), Match.kickoff_utc <= now + timedelta(minutes=horizon_minutes))
        )
        return list((await self.session.scalars(query)).unique().all())

    async def followers(self, match: Match) -> list[tuple[User, NotificationPreferences, UserSettings]]:
        query = (
            select(User, NotificationPreferences, UserSettings)
            .join(FavoriteClub, FavoriteClub.user_id == User.id)
            .join(NotificationPreferences, NotificationPreferences.user_id == User.id)
            .join(UserSettings, UserSettings.user_id == User.id)
            .where(FavoriteClub.club_id.in_([match.home_club_id, match.away_club_id]), ~User.is_blocked)
            .distinct()
        )
        return list((await self.session.execute(query)).all())

    async def recently_started_for_followers(self) -> list[Match]:
        """Keep following fixtures even after they disappear from the live feed."""
        now = datetime.now(timezone.utc)
        query = (
            select(Match)
            .join(FavoriteClub, FavoriteClub.club_id.in_([Match.home_club_id, Match.away_club_id]))
            .where(
                Match.kickoff_utc.between(now - timedelta(hours=6), now),
                Match.status.not_in(["PST", "CANC", "ABD", "AWD", "WO"]),
            )
            .distinct()
        )
        return list((await self.session.scalars(query)).unique().all())

    async def recent_for_clubs(self, club_ids: list[int], limit: int = 20) -> list[Match]:
        if not club_ids:
            return []
        query = select(Match).where(or_(Match.home_club_id.in_(club_ids), Match.away_club_id.in_(club_ids))).order_by(Match.kickoff_utc.desc()).limit(limit)
        return list((await self.session.scalars(query)).all())
