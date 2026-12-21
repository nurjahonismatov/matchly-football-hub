"""Read-only host diagnostics. Never prints credentials or sends Telegram messages."""
import argparse
import asyncio

from aiogram import Bot
from pydantic import ValidationError
from redis.asyncio import Redis
from sqlalchemy import text

from app.database.session import Database
from app.services.football_api import FootballAPI
from config import Settings


def configured(settings: Settings) -> bool:
    values = (settings.bot_token, settings.api_football_key, settings.database_url)
    return all(
        value.strip() and not any(marker in value.lower() for marker in (
            "replace_with", "change_this", "1234567890:"
        ))
        for value in values
    )


async def verify(offline: bool = False) -> int:
    try:
        settings = Settings()
    except ValidationError as error:
        fields = ", ".join(sorted({str(item["loc"][0]) for item in error.errors()}))
        print(f"XATO: .env sozlamalarini tekshiring: {fields}. Maxfiy qiymatlar chiqarilmadi.")
        return 1
    if not configured(settings):
        print("XATO: .env ichidagi namuna kalitlar va parollarni haqiqiy qiymatlarga almashtiring.")
        return 1
    print("OK: zarur sozlamalar kiritilgan (haqiqiyligi hali tekshirilmagan).")
    if offline:
        print("Faqat mahalliy tekshiruv. Telegram, API va PostgreSQL ulanishlari tekshirilmadi.")
        return 0
    failures = 0

    async def check(label, operation):
        nonlocal failures
        try:
            await asyncio.wait_for(operation(), timeout=30)
            print(f"OK: {label}")
        except Exception:
            failures += 1
            print(f"XATO: {label}. Sozlamalar, xizmat va internet ulanishini tekshiring.")

    async def telegram():
        async with Bot(settings.bot_token) as bot:
            await bot.get_me()
            webhook = await bot.get_webhook_info()
            if webhook.url:
                raise RuntimeError("Polling requires no webhook")

    async def football():
        api = FootballAPI(settings.api_football_key, settings.api_football_base_url,
                          settings.api_timeout_seconds, 0, 30, 300, 86400)
        try:
            await api.countries()
        finally:
            await api.close()

    async def postgres():
        database = Database(settings.database_url)
        try:
            async with database.engine.connect() as connection:
                await connection.execute(text("SELECT 1"))
                version = await connection.scalar(text("SELECT version_num FROM alembic_version"))
                if version != "20261216_0001":
                    raise RuntimeError("Migrations missing or outdated")
        finally:
            await database.close()

    async def redis():
        client = Redis.from_url(settings.redis_url)
        try:
            await client.ping()
        finally:
            await client.aclose()

    await check("Telegram tokeni va polling sozlamasi", telegram)
    await check("API-Football kaliti (bitta so‘rov sarflanadi)", football)
    await check("PostgreSQL va migratsiya", postgres)
    if settings.redis_url:
        await check("Redis", redis)
    print("Bu tekshiruv /start va haqiqiy xabarnoma sinovining o‘rnini bosmaydi.")
    return 1 if failures else 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="MATCHLY: xavfsiz ulanish tekshiruvi")
    parser.add_argument("--offline", action="store_true", help="Tashqi xizmatlarga ulanmaslik")
    arguments = parser.parse_args()
    raise SystemExit(asyncio.run(verify(arguments.offline)))