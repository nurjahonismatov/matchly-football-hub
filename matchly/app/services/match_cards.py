import asyncio
import io
from typing import Any

import httpx
from PIL import Image, ImageDraw, ImageFont

from app.utils.formatting import status_label
from app.utils.timezone import kickoff_label


class MatchCardRenderer:
    """Renders provider club logos and fixture fields; initials are used only if a logo fails."""

    def __init__(self) -> None:
        self._client = httpx.AsyncClient(timeout=8, follow_redirects=True)

    async def close(self) -> None:
        await self._client.aclose()

    async def _logo(self, url: str | None) -> Image.Image | None:
        if not url:
            return None
        try:
            response = await self._client.get(url)
            response.raise_for_status()
            image = Image.open(io.BytesIO(response.content)).convert("RGBA")
            image.thumbnail((130, 130))
            return image
        except (httpx.HTTPError, OSError, ValueError):
            return None

    @staticmethod
    def _font(size: int, bold: bool = False) -> ImageFont.ImageFont:
        name = "DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf"
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            return ImageFont.load_default(size=size)

    @staticmethod
    def _centered(draw: ImageDraw.ImageDraw, text: str, y: int, font: ImageFont.ImageFont, fill: str, width: int = 900) -> None:
        box = draw.textbbox((0, 0), text, font=font)
        draw.text(((width - (box[2] - box[0])) / 2, y), text, font=font, fill=fill)

    async def render(self, fixture: dict[str, Any], timezone_name: str) -> bytes:
        teams = fixture.get("teams", {})
        home = teams.get("home", {})
        away = teams.get("away", {})
        home_logo, away_logo = await asyncio.gather(self._logo(home.get("logo")), self._logo(away.get("logo")))
        return await asyncio.to_thread(self._draw, fixture, home_logo, away_logo, timezone_name)

    def _draw(self, fixture: dict[str, Any], home_logo: Image.Image | None, away_logo: Image.Image | None, timezone_name: str) -> bytes:
        image = Image.new("RGB", (900, 500), "#0b1512")
        draw = ImageDraw.Draw(image)
        draw.rounded_rectangle((22, 22, 878, 478), radius=28, fill="#111f1a", outline="#2c473c", width=2)
        league = fixture.get("league", {})
        details = fixture.get("fixture", {})
        teams = fixture.get("teams", {})
        goals = fixture.get("goals", {})
        status = details.get("status", {})
        self._centered(draw, str(league.get("name", "Football")).upper(), 48, self._font(23, True), "#a9fbd1")
        for club, logo, center in ((teams.get("home", {}), home_logo, 225), (teams.get("away", {}), away_logo, 675)):
            if logo:
                image.paste(logo, (center - logo.width // 2, 122), logo)
            else:
                draw.ellipse((center - 65, 122, center + 65, 252), fill="#1e352b", outline="#4b7562", width=2)
                initials = "".join(word[0] for word in str(club.get("name", "FC")).split()[:2]).upper()
                draw.text((center - draw.textlength(initials, font=self._font(52, True)) / 2, 160), initials, font=self._font(52, True), fill="#d8ffea")
            name = str(club.get("name", "Club"))
            font = self._font(28, True)
            while draw.textlength(name, font=font) > 310 and len(name) > 5:
                name = name[:-2].rstrip() + "…"
            draw.text((center - draw.textlength(name, font=font) / 2, 276), name, font=font, fill="#f3f7f5")
        score = "VS"
        if goals.get("home") is not None and goals.get("away") is not None:
            score = f"{goals['home']}  :  {goals['away']}"
        self._centered(draw, score, 164, self._font(52, True), "#f3f7f5")
        self._centered(draw, status_label(status.get("short", "NS"), details.get("elapsed")), 345, self._font(22, True), "#a9fbd1")
        date_iso = details.get("date")
        kickoff = kickoff_label(date_iso, timezone_name) if date_iso else "Kickoff unavailable"
        self._centered(draw, kickoff, 405, self._font(22), "#b7c7bf")
        output = io.BytesIO()
        image.save(output, format="PNG", optimize=True)
        return output.getvalue()
