from datetime import datetime
from typing import Any

from sqlalchemy import delete
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.database.models import Club, Competition, Match, MatchEvent, MatchLineup, MatchStatistic
from app.services.football_api import FootballAPI


class MatchService:
    def __init__(self, api: FootballAPI, session_factory: async_sessionmaker[AsyncSession]) -> None:
        self.api = api
        self.session_factory = session_factory

    @staticmethod
    def _kickoff(value: str) -> datetime:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))

    async def save_fixture(self, fixture: dict[str, Any], session: AsyncSession | None = None) -> int:
        owns_session = session is None
        if owns_session:
            session = self.session_factory()
        assert session is not None
        try:
            fixture_data = fixture["fixture"]
            league_data = fixture["league"]
            teams = fixture["teams"]
            goals = fixture.get("goals", {})
            score = fixture.get("score", {}).get("halftime", {})
            competition_id = int(league_data["id"])
            competition = await session.get(Competition, competition_id)
            if competition is None:
                competition = Competition(id=competition_id, name=league_data.get("name", "Competition"))
                session.add(competition)
            competition.name = league_data.get("name", competition.name)
            competition.country_name = league_data.get("country") or competition.country_name
            competition.logo_url = league_data.get("logo")
            competition.current_season = league_data.get("season")
            competition.type = league_data.get("type")
            await session.flush()
            club_ids: dict[str, int] = {}
            for side in ("home", "away"):
                data = teams[side]
                club_id = int(data["id"])
                club_ids[side] = club_id
                club = await session.get(Club, club_id)
                if club is None:
                    club = Club(id=club_id, name=data.get("name", "Club"))
                    session.add(club)
                club.name = data.get("name", club.name)
                club.logo_url = data.get("logo")
            await session.flush()
            match_id = int(fixture_data["id"])
            match = await session.get(Match, match_id)
            if match is None:
                match = Match(
                    id=match_id,
                    home_club_id=club_ids["home"],
                    away_club_id=club_ids["away"],
                    kickoff_utc=self._kickoff(fixture_data["date"]),
                )
                session.add(match)
            match.competition_id = competition_id
            match.home_club_id = club_ids["home"]
            match.away_club_id = club_ids["away"]
            match.kickoff_utc = self._kickoff(fixture_data["date"])
            status = fixture_data.get("status", {})
            match.status = status.get("short") or "NS"
            match.minute = status.get("elapsed")
            match.home_score = goals.get("home")
            match.away_score = goals.get("away")
            match.halftime_home = score.get("home")
            match.halftime_away = score.get("away")
            match.venue = fixture_data.get("venue", {}).get("name")
            match.round = league_data.get("round")
            if owns_session:
                await session.commit()
            return match_id
        finally:
            if owns_session:
                await session.close()

    async def save_fixtures(self, fixtures: list[dict[str, Any]]) -> None:
        for fixture in fixtures:
            await self.save_fixture(fixture)

    async def save_events(self, match_id: int, events: list[dict[str, Any]]) -> None:
        async with self.session_factory() as session:
            for event in events:
                time_data = event.get("time", {})
                player = event.get("player", {})
                team = event.get("team", {})
                key = ":".join(str(value) for value in [time_data.get("elapsed"), time_data.get("extra"), event.get("type"), event.get("detail"), team.get("id"), player.get("id"), player.get("name")])
                statement = insert(MatchEvent).values(
                    match_id=match_id,
                    event_key=key,
                    type=event.get("type", "Event"),
                    detail=event.get("detail"),
                    minute=time_data.get("elapsed"),
                    extra_minute=time_data.get("extra"),
                    club_id=team.get("id"),
                    player_name=player.get("name"),
                    assist_name=event.get("assist", {}).get("name"),
                ).on_conflict_do_nothing()
                await session.execute(statement)
            await session.commit()

    async def save_lineups(self, match_id: int, lineups: list[dict[str, Any]]) -> None:
        async with self.session_factory() as session:
            await session.execute(delete(MatchLineup).where(MatchLineup.match_id == match_id))
            for lineup in lineups:
                club_id = lineup.get("team", {}).get("id")
                if not club_id:
                    continue
                for is_starter, key in ((True, "startXI"), (False, "substitutes")):
                    for item in lineup.get(key, []):
                        player = item.get("player", {})
                        identity = player.get("id") or player.get("name")
                        session.add(MatchLineup(
                            match_id=match_id,
                            club_id=club_id,
                            entry_key=f"{club_id}:{identity}:{is_starter}",
                            formation=lineup.get("formation"),
                            player_api_id=player.get("id"),
                            player_name=player.get("name", "Unknown"),
                            number=player.get("number"),
                            position=player.get("pos"),
                            grid=player.get("grid"),
                            is_starter=is_starter,
                            is_captain=bool(player.get("captain")),
                        ))
            match = await session.get(Match, match_id)
            if match:
                match.lineup_announced = bool(lineups)
            await session.commit()

    async def save_statistics(self, match_id: int, statistics: list[dict[str, Any]]) -> None:
        async with self.session_factory() as session:
            for team_stats in statistics:
                club_id = team_stats.get("team", {}).get("id")
                if not club_id:
                    continue
                for stat in team_stats.get("statistics", []):
                    if stat.get("value") is None:
                        continue
                    statement = insert(MatchStatistic).values(
                        match_id=match_id, club_id=club_id, type=stat.get("type", "Statistic"), value=str(stat.get("value"))
                    )
                    statement = statement.on_conflict_do_update(
                        constraint="uq_match_statistic", set_={"value": str(stat.get("value"))}
                    )
                    await session.execute(statement)
            await session.commit()
