from datetime import datetime
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

SUPPORTED_TIMEZONES = [
    "Asia/Tashkent",
    "Europe/London",
    "Europe/Madrid",
    "Europe/Berlin",
    "Europe/Moscow",
    "America/New_York",
    "America/Los_Angeles",
    "UTC",
]


def valid_timezone(value: str) -> bool:
    try:
        ZoneInfo(value)
        return True
    except ZoneInfoNotFoundError:
        return False


def local_datetime(iso_date: str, timezone_name: str) -> datetime:
    parsed = datetime.fromisoformat(iso_date.replace("Z", "+00:00"))
    return parsed.astimezone(ZoneInfo(timezone_name))


def kickoff_label(iso_date: str, timezone_name: str) -> str:
    local = local_datetime(iso_date, timezone_name)
    zone = local.tzname() or timezone_name
    return f"{local:%d %b %Y, %H:%M} ({zone})"
