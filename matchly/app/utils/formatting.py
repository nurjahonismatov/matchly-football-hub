from typing import Any

from app.utils.localization import translate
from app.utils.timezone import kickoff_label

LIVE_STATUSES = {"1H", "2H", "ET", "P", "LIVE", "HT", "INT"}
FINISHED_STATUSES = {"FT", "AET", "PEN"}
SCHEDULED_STATUSES = {"NS", "TBD"}


def esc(value: Any) -> str:
    return str(value if value is not None else "—").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def status_label(status: str, minute: int | None = None) -> str:
    labels = {
        "NS": "Scheduled",
        "TBD": "Time to be defined",
        "1H": "First half",
        "HT": "Half-time",
        "2H": "Second half",
        "ET": "Extra time",
        "P": "Penalty shootout",
        "FT": "Full-time",
        "AET": "After extra time",
        "PEN": "Finished on penalties",
        "PST": "Postponed",
        "CANC": "Cancelled",
        "ABD": "Abandoned",
        "AWD": "Awarded",
        "WO": "Walkover",
        "SUSP": "Suspended",
        "INT": "Interrupted",
    }
    label = labels.get(status, status)
    return f"{label} · {minute}′" if minute is not None and status in LIVE_STATUSES else label


def fixture_title(fixture: dict[str, Any]) -> str:
    teams = fixture.get("teams", {})
    return f"{esc(teams.get('home', {}).get('name'))} vs {esc(teams.get('away', {}).get('name'))}"


def fixture_card(fixture: dict[str, Any], timezone_name: str) -> str:
    league = fixture.get("league", {})
    teams = fixture.get("teams", {})
    goals = fixture.get("goals", {})
    details = fixture.get("fixture", {})
    status = details.get("status", {})
    score = "—"
    if goals.get("home") is not None and goals.get("away") is not None:
        score = f"{goals['home']} : {goals['away']}"
    date_iso = details.get("date")
    kickoff = kickoff_label(date_iso, timezone_name) if date_iso else "—"
    return (
        f"<b>🏆 {esc(league.get('name'))}</b>\n"
        f"{esc(league.get('round'))}\n\n"
        f"<b>{fixture_title(fixture)}</b>\n"
        f"<b>{score}</b>\n\n"
        f"🕒 {esc(kickoff)}\n"
        f"📌 {esc(status_label(status.get('short', 'NS'), details.get('elapsed')))}"
    )


def event_lines(events: list[dict[str, Any]]) -> str:
    if not events:
        return "No match events have been provided yet."
    icons = {"Goal": "⚽", "Card": "🟨", "subst": "🔄", "Var": "📺"}
    lines: list[str] = []
    for event in events:
        time_data = event.get("time", {})
        minute = time_data.get("elapsed")
        extra = time_data.get("extra")
        clock = f"{minute}+{extra}′" if minute is not None and extra else f"{minute}′" if minute is not None else ""
        kind = event.get("type", "Event")
        detail = event.get("detail", "")
        icon = "🟥" if kind == "Card" and "Red" in str(detail) else icons.get(kind, "•")
        player = event.get("player", {}).get("name") or "—"
        assist = event.get("assist", {}).get("name")
        assist_text = f" ({assist})" if assist and kind == "Goal" else ""
        lines.append(f"{clock} {icon} <b>{esc(player)}</b>{esc(assist_text)}\n{esc(detail)} · {esc(event.get('team', {}).get('name'))}")
    return "\n\n".join(lines)


def formation_diagram(lineup: dict[str, Any]) -> str:
    rows: dict[int, list[tuple[int, str]]] = {}
    for item in lineup.get("startXI", []):
        player = item.get("player", {})
        grid = str(player.get("grid") or "")
        if ":" not in grid:
            continue
        row, column = grid.split(":", 1)
        if not row.isdigit() or not column.isdigit():
            continue
        name = str(player.get("name") or "—").split()[-1]
        number = player.get("number")
        rows.setdefault(int(row), []).append((int(column), f"{number or '—'} {name}"))
    if not rows:
        return "Formation positions were not supplied."
    lines = []
    for row in sorted(rows, reverse=True):
        lines.append("  │  ".join(value for _, value in sorted(rows[row])))
    return "<pre>" + esc("\n\n".join(lines)) + "</pre>"


def lineup_text(lineups: list[dict[str, Any]]) -> str:
    if not lineups:
        return "Lineups have not been announced yet."
    sections: list[str] = []
    for lineup in lineups:
        team = lineup.get("team", {}).get("name", "Team")
        formation = lineup.get("formation") or "—"
        starters = lineup.get("startXI", [])
        substitutes = lineup.get("substitutes", [])
        sections.append(f"<b>{esc(team)} · {esc(formation)}</b>")
        sections.append(formation_diagram(lineup))
        sections.append("<b>Starting XI</b>")
        sections.extend(
            f"{item.get('player', {}).get('number') or '—'}. {esc(item.get('player', {}).get('name'))}{' (C)' if item.get('player', {}).get('captain') else ''}"
            for item in starters
        )
        sections.append("<b>Substitutes</b>")
        sections.extend(
            f"{item.get('player', {}).get('number') or '—'}. {esc(item.get('player', {}).get('name'))}"
            for item in substitutes
        )
        sections.append(f"Coach: {esc(lineup.get('coach', {}).get('name'))}")
    return "\n".join(sections)


def statistics_text(statistics: list[dict[str, Any]]) -> str:
    if not statistics:
        return "Match statistics have not been provided yet."
    sections: list[str] = []
    for team_stats in statistics:
        sections.append(f"<b>{esc(team_stats.get('team', {}).get('name'))}</b>")
        sections.extend(
            f"{esc(stat.get('type'))}: <b>{esc(stat.get('value'))}</b>"
            for stat in team_stats.get("statistics", [])
            if stat.get("value") is not None
        )
    return "\n".join(sections)


def vote_text(language: str, home: str, away: str, summary: dict[str, float | int]) -> str:
    return translate(
        language,
        "matches.vote_summary",
        home=home,
        home_pct=summary["home"],
        draw_pct=summary["draw"],
        away=away,
        away_pct=summary["away"],
        total=summary["total"],
    )
