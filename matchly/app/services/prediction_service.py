from typing import Any

from app.services.football_api import FootballAPI
from app.utils.formatting import esc


class PredictionService:
    """Only displays probabilities supplied by API-Football; never invents a model."""

    def __init__(self, api: FootballAPI) -> None:
        self.api = api

    async def prediction_text(self, fixture_id: int) -> str:
        data = await self.api.predictions(fixture_id)
        if not data:
            return "No reliable prediction is available for this match from the data provider."
        predictions = data.get("predictions", {})
        percent = predictions.get("percent", {})
        winner = predictions.get("winner", {})
        comparison = data.get("comparison", {})
        lines = ["<b>Provider prediction</b>"]
        if winner.get("name"):
            lines.append(f"Lean: <b>{esc(winner.get('name'))}</b> ({esc(predictions.get('advice'))})")
        if any(percent.get(key) for key in ("home", "draw", "away")):
            lines.extend([
                f"Home: <b>{esc(percent.get('home'))}</b>",
                f"Draw: <b>{esc(percent.get('draw'))}</b>",
                f"Away: <b>{esc(percent.get('away'))}</b>",
            ])
        if predictions.get("under_over"):
            lines.append(f"Goals: {esc(predictions.get('under_over'))}")
        if comparison:
            lines.append("\n<b>Provider comparison</b>")
            for label, values in comparison.items():
                if isinstance(values, dict) and any(values.values()):
                    lines.append(f"{esc(label.replace('_', ' ').title())}: {esc(values.get('home'))} / {esc(values.get('away'))}")
        lines.append("\n<i>Probabilities are estimates, not guaranteed outcomes. Community votes are shown separately.</i>")
        return "\n".join(lines)
