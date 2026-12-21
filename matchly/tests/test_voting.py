from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from sqlalchemy.dialects import postgresql

from app.database.repositories.votes import VoteRepository, VotingClosedError


@pytest.mark.parametrize("status,offset", [("1H", 10), ("NS", -1), ("NS", 0)])
async def test_votes_close_at_kickoff(status, offset):
    session = AsyncMock()
    session.get.return_value = SimpleNamespace(status=status, kickoff_utc=
        datetime.now(timezone.utc) + timedelta(minutes=offset))
    with pytest.raises(VotingClosedError):
        await VoteRepository(session).vote(7, 1, "home")
    session.execute.assert_not_awaited()


async def test_one_vote_can_be_changed_before_kickoff():
    session = AsyncMock()
    session.get.return_value = SimpleNamespace(status="NS", kickoff_utc=
        datetime.now(timezone.utc) + timedelta(hours=1))
    repository = VoteRepository(session)
    await repository.vote(7, 1, "home")
    await repository.vote(7, 1, "away")
    statements = [call.args[0].compile(dialect=postgresql.dialect())
                  for call in session.execute.await_args_list]
    assert all("ON CONFLICT ON CONSTRAINT uq_one_vote_per_match DO UPDATE" in str(sql)
               for sql in statements)
    assert [sql.params["choice"] for sql in statements] == ["home", "away"]