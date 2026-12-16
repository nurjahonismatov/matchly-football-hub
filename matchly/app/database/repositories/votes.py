from datetime import datetime, timezone

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from ..models import Match, MatchVote


class VotingClosedError(Exception):
    pass


class VoteRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def vote(self, user_id: int, match_id: int, choice: str) -> None:
        if choice not in {"home", "draw", "away"}:
            raise ValueError("Invalid vote choice")
        match = await self.session.get(Match, match_id)
        if match is None:
            raise ValueError("Match not found")
        if match.status != "NS" or match.kickoff_utc <= datetime.now(timezone.utc):
            raise VotingClosedError("Voting closes at kickoff")
        statement = insert(MatchVote).values(user_id=user_id, match_id=match_id, choice=choice)
        statement = statement.on_conflict_do_update(
            constraint="uq_one_vote_per_match",
            set_={"choice": choice, "updated_at": datetime.now(timezone.utc)},
        )
        await self.session.execute(statement)
        await self.session.commit()

    async def summary(self, match_id: int) -> dict[str, float | int]:
        rows = (
            await self.session.execute(
                select(MatchVote.choice, func.count(MatchVote.id))
                .where(MatchVote.match_id == match_id)
                .group_by(MatchVote.choice)
            )
        ).all()
        counts = {choice: count for choice, count in rows}
        total = sum(counts.values())
        result: dict[str, float | int] = {"total": total}
        for choice in ("home", "draw", "away"):
            count = counts.get(choice, 0)
            result[f"{choice}_count"] = count
            result[choice] = round(count * 100 / total) if total else 0
        return result

    async def total(self) -> int:
        return await self.session.scalar(select(func.count(MatchVote.id))) or 0
