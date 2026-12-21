# MATCHLY — Professional Football Telegram Bot

A production-oriented Python 3.12+ football bot using aiogram 3, API-Football, PostgreSQL, SQLAlchemy 2, Alembic, Redis (optional), and APScheduler. Fixtures, results, lineups, events, standings, probabilities, and scorer data are always fetched from the configured provider. The project contains no fabricated football records.

## Features

- English, O‘zbekcha, and Русский across menus, settings, alerts, errors, and admin tools.
- Date calendar, today/tomorrow fixtures, competition and club filters, pagination, club logos, local kickoff times, and detailed match cards.
- Live scores, match minute, goals, cards, substitutions, HT/FT scores, actual-provider statistics, lineups, substitutes, and formation grids.
- Personal club favorites, upcoming fixtures, recent results, and one-changeable-vote-per-user community voting.
- Countries, competitions, standings, recent/upcoming competition fixtures, and top scorers without player profile pages.
- API-Football predictions only when the provider returns them, with clear uncertainty language.
- Personal 15/30/60-minute reminders, kickoff, goal, HT, FT, final-score, and lineup alerts with deduplication and bounded retries.
- Environment- and permission-protected admin dashboard, user blocking, broadcasts, competition switches, notification monitoring, API health, admin management, and audit logs.

## 1. Create the Telegram bot

1. Open the verified **@BotFather** account in Telegram.
2. Send `/newbot`, choose a name and a unique username ending in `bot`.
3. Copy the token BotFather issues. It is a secret: do not commit or send it to other users.
4. Optional: use `/setdescription` and `/setcommands` in BotFather. Recommended commands are `start`, `timezone`, and `admin`.

## 2. Create an API-Football account

Create an API-Sports/API-Football subscription and copy its API key from the provider dashboard. Confirm that your plan includes the endpoints and seasons you need. Predictions, lineups, statistics, top scorers, historical head-to-head, and some leagues depend on provider coverage and subscription level. MATCHLY shows a helpful empty state when the provider returns no data; it never fills gaps with invented values.

## 3. Configure environment variables

Copy `.env.example` to `.env` and set:

| Variable | Required | Meaning |
| --- | --- | --- |
| `BOT_TOKEN` | Yes | Secret token issued by BotFather. |
| `API_FOOTBALL_KEY` | Yes | Secret API-Sports key sent only from the server. |
| `DATABASE_URL` | Yes | Async PostgreSQL URL in `postgresql+asyncpg://user:password@host:5432/database` form. |
| `POSTGRES_PASSWORD` | Docker | Strong password used by the Compose PostgreSQL service. |
| `ADMIN_IDS` | Recommended | Comma-separated numeric Telegram IDs with full administrator access. Find your ID with Telegram's user info tools; it is not a username. |
| `REDIS_URL` | No | Shared response cache and FSM storage, such as `redis://localhost:6379/0`. Without it, local memory is used and one bot process is recommended. |
| `DEFAULT_TIMEZONE` | No | Initial IANA timezone, default `Asia/Tashkent`. Users can change it. |
| `DEFAULT_LANGUAGE` | No | Initial language: `en`, `uz`, or `ru`. |
| `API_FOOTBALL_BASE_URL` | No | Provider base URL; defaults to API-Football v3. |
| `API_TIMEOUT_SECONDS` | No | Timeout for each provider request, default 15. |
| `API_MAX_RETRIES` | No | Bounded retries for network, 429, and 5xx failures, default 3. |
| `CACHE_LIVE_SECONDS` | No | Live-response cache TTL, default 30 and minimum 15. |
| `CACHE_FIXTURE_SECONDS` | No | Fixture-response cache TTL, default 300. |
| `CACHE_REFERENCE_SECONDS` | No | Country/team/scorer cache TTL, default 86400. |
| `TELEGRAM_MESSAGES_PER_SECOND` | No | Outgoing alert pacing, default 25 and capped at 30. Telegram `retry_after` always wins. |
| `LOG_LEVEL` | No | Python logging level, default `INFO`. |
| `ENVIRONMENT` | No | Deployment label, default `production`. |

## 4. Run with Docker (recommended)

```bash
cp .env.example .env
# Edit .env and replace every credential/password.
docker compose up --build -d
docker compose logs -f bot
```

Compose starts PostgreSQL 16, Redis 7, runs Alembic migrations, and then starts polling plus all scheduled jobs. Data survives restarts in named volumes. Stop with `docker compose down`; do not add `-v` unless you intentionally want to delete the database.

Run the read-only connection check inside the running bot container:

```bash
docker compose exec bot python verify.py
```

It verifies Telegram identity and polling compatibility, API-Football access (one provider
request), PostgreSQL migrations, and Redis when configured. It never sends a Telegram
message or prints keys. Exit code 0 means these connection checks passed; exit code 1
means configuration or connectivity needs attention. On a local Python install use
`python verify.py`; `python verify.py --offline` checks configuration only, not connections.

Your computer must remain running and online. Publishing the web companion does not
start the Telegram bot, and its interactive preview does not save settings to the bot.

After the connection check, open your bot in Telegram, send `/start`, select each language,
check real fixtures, add a favorite club, and test a reminder and a final-score alert.
These manual checks require your actual credentials and computer; automated unit tests
are not evidence of live Telegram delivery.

## 5. Local Windows or Linux development

Install Python 3.12+, PostgreSQL 16, and optionally Redis 7. Create a database and user, then:

**Windows PowerShell**

```powershell
py -3.12 -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
Copy-Item .env.example .env
# Edit .env
alembic upgrade head
python bot.py
```

**Linux/macOS**

```bash
python3.12 -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt
cp .env.example .env
# Edit .env
alembic upgrade head
python bot.py
```

The scheduler runs in the same asynchronous process as polling; no separate worker command is required. For multiple bot replicas, use a shared Redis cache and add a distributed job lock before enabling more than one scheduler. The included configuration intentionally runs one bot/scheduler process to prevent duplicate jobs.

## Tests and quality checks

```bash
pytest
ruff check .
```

Tests cover cache behavior, provider errors, callback validation, timezones, localization completeness, empty provider responses, personal voting, notification preferences, reminders, final-score delivery, and safe diagnostics. Add a staging bot and a provider test plan for end-to-end Telegram checks; never use production user IDs for automated broadcasts.

## Production deployment on a Linux VPS

1. Install Docker Engine and the Docker Compose plugin.
2. Clone the repository into a non-root deployment directory.
3. Copy and secure `.env` with `chmod 600 .env`.
4. Run `docker compose up --build -d` and inspect logs.
5. Keep PostgreSQL ports private. Use a firewall and regular security updates.
6. Put the host behind appropriate monitoring; alert on container restarts, API errors, and notification failures.
7. Run one scheduler instance. Back up before each migration and test restoration.

## Backup and restore

```bash
docker compose exec postgres pg_dump -U matchly -Fc matchly > matchly-$(date +%F).dump
docker compose exec -T postgres pg_restore -U matchly --clean --if-exists -d matchly < matchly-YYYY-MM-DD.dump
```

Store encrypted backups off-host and rehearse restoration. Redis is only a cache/FSM store; PostgreSQL is the source of truth.

## Security model

- Bot and provider secrets exist only in environment variables and are never rendered in Telegram.
- Every admin update passes an allowlist/permission middleware. Primary admin IDs come from `ADMIN_IDS`; delegated admins have explicit permissions.
- Callback identifiers, dates, vote choices, timezone names, URLs, and broadcast audiences are validated.
- Unique database constraints prevent duplicate favorites and votes. Notification dedupe keys prevent repeat alerts; failed deliveries retry at most three times.
- Provider requests are asynchronous, cached, retried with limits, and logged without keys. API quota headers are displayed when supplied.
- The bot uses authorized API-Football endpoints only and never scrapes websites.

## Project layout

```text
bot.py                  Process startup, polling, middleware, graceful shutdown
config.py               Validated environment configuration
app/handlers/           Localized Telegram flows
app/keyboards/          Inline navigation
app/services/           Provider, persistence, voting, predictions, alerts, broadcasts
app/database/           SQLAlchemy models and repositories
app/middlewares/        User localization and anti-flood guard
app/utils/              Formatting, callback validation, timezones, translations
alembic/                Versioned database migrations
locales/                en.json, uz.json, ru.json
scheduler/tasks.py      Coalesced scheduled jobs with overlap protection
tests/                  Automated tests
```

The TanStack files outside this directory are the optional MATCHLY web companion. They are not required to run the Telegram bot.
