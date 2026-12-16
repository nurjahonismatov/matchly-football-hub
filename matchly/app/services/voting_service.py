from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.database.repositories.votes import VoteRepository


class VotingService:
    def __init__(self, session_factory: async_sessionmaker[AsyncSession]) -> None:
        self.session_factory = session_factory

    async def cast(self, user_id: int, match_id: int, choice: str) -> dict[str, float | int]:
        async with self.session_factory() as session:
            repository = VoteRepository(session)
            await repository.vote(user_id, match_id, choice)
            return await repository.summary(match_id)

    async def summary(self, match_id: int) -> dict[str, float | int]:
        async with self.session_factory() as session:
            return await VoteRepository(session).summary(match_id)
