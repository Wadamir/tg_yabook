# Yandex Books Downloader Telegram Bot

**Languages:** English | [Русский](README_RU.md)

A Python 3.11 Telegram bot that submits Yandex Books requests to the downloader HTTP API.

The project uses Aiogram 3 and Pydantic Settings. Docker Compose connects the bot to the downloader API.

## How It Works

In particular:

- `/start` responds with a short usage instruction.
- Private messages with supported `books.yandex.ru` audiobook links are checked and queued; ordinary books without an audio version are rejected with an explanation.
- Requests are stored in SQLite and processed by a background worker after their scheduled delay.
- The worker creates a task in the always-running downloader HTTP API and receives progress over SSE.
- The Library button loads downloaded items from `GET /library?limit=5&offset=0`, with five-item pagination and numbered book cards.
- `DAILY_DOWNLOAD_LIMIT` and the `DOWNLOAD_INTERVAL_MIN_SECONDS`–`DOWNLOAD_INTERVAL_MAX_SECONDS` interval are enforced by the bot.
- The downloader task ID is stored in SQLite so the bot can resume watching after its own restart.
- Optional approved-group catalogue search: `/request_group`, `/approve_group`, `/revoke_group`, `/pending_groups`, and `/book`. It only retrieves public metadata, not audio files. See [group mode guide with the manual acceptance checklist (Russian)](README_GROUPS_RU.md#ручная-приёмка-на-тестовом-сервере).

The bot integrates with the separate [Wadamir/YaBooks_downloader](https://github.com/Wadamir/YaBooks_downloader) service. The downloader runs and is managed independently from the bot.

## Download Progress

The bot subscribes to downloader events over SSE and updates the Telegram progress message throughout the job:

- audiobook metadata and download stage;
- downloaded chapter count, byte count, transfer speed, and estimated remaining time;
- chapter-duration checks performed by `ffprobe`;
- `FFmpeg` merge progress and heartbeat updates;
- completed merge size;
- upload of the completed audiobook to configured storage.

The downloader heartbeat events keep long-running merge and probe operations visible instead of leaving the Telegram message unchanged. Configure `YABOOK_MAX_CONCURRENT_FFPROBES` in the downloader to control the number of simultaneous `ffprobe` checks.

## Project Structure

```text
.
├── .env.example
├── Dockerfile
├── docker-compose.yml
├── docker-compose.dev.yml
├── requirements.txt
├── README.md
├── README_RU.md
└── bot/
    ├── main.py
    ├── setup.py
    ├── admin/
    ├── config/
    │   └── settings.py
    ├── db/
    ├── handlers/
    ├── i18n/
    ├── keyboards/
    ├── services/
    │   └── yabooks_client.py
    ├── utils/
    └── workers/
```

## Requirements

- Python 3.11
- Docker and Docker Compose
- A Telegram bot token from `@BotFather`
- A Linux server with Docker Engine
- The downloader HTTP API running in Docker
- A shared Docker network named `yabooks-net`, joined by the downloader and bot

## Configuration

Create `.env` in the project root:

```dotenv
BOT_TOKEN=1234567890:ABCdefGhIJKlmNoPQRsTUVwXyZ
ALLOWED_USER_IDS=123456789,987654321
# Optional administrator ID; it also grants access to the bot
# BOT_ADMIN_ID=123456789
YABOOK_API_URL=http://yabooks:8000
DAILY_DOWNLOAD_LIMIT=3
DOWNLOAD_INTERVAL_MIN_SECONDS=3600
DOWNLOAD_INTERVAL_MAX_SECONDS=7200
```

The fields are loaded in `bot/config/settings.py`. Other settings below can be omitted and use their listed defaults. Set either `ALLOWED_USER_IDS` or `BOT_ADMIN_ID` so at least one person can use the bot. The downloader returns the public book link. Configure its `PUBLIC_SERVER` to an address Telegram users can reach; the bot does not need a public file-server URL or its own signing secret.

Compose mounts `./storage` into the bot container for its SQLite database. If you override `DB_PATH` outside `/app/storage`, update the Compose volume so database state persists across container recreation.

| Variable                         |                                                       Required | Purpose                                                                                                                        |
| -------------------------------- | -------------------------------------------------------------: | ------------------------------------------------------------------------------------------------------------------------------ |
| `BOT_TOKEN`                      |                                                            Yes | Telegram bot token                                                                                                             |
| `YABOOK_API_URL`                 |                          No; defaults to `http://yabooks:8000` | Downloader API URL on the shared Docker network                                                                                |
| `DOWNLOAD_TIMEOUT`               |                                         No; defaults to `3600` | Maximum download time in seconds                                                                                               |
| `MIN_DOWNLOAD_PARAMETER_PERCENT` |                                           No; defaults to `20` | Lower bound for the random chance of adding a stored URL parameter to a new request                                            |
| `MAX_DOWNLOAD_PARAMETER_PERCENT` |                                           No; defaults to `40` | Upper bound for the random chance of adding a stored URL parameter to a new request                                            |
| `DOWNLOAD_PARAMETER_KEYS`        | No; defaults to `utm_place,utm_source,utm_medium,utm_campaign` | Comma-separated URL parameter names considered for download requests                                                           |
| `ALLOWED_USER_IDS`               |                                          No; defaults to empty | Comma-separated Telegram user IDs allowed to use the bot                                                                       |
| `DAILY_DOWNLOAD_LIMIT`           |                                            No; defaults to `3` | Maximum queued, processing, and completed jobs per user in a rolling 24-hour window; failed and unavailable links do not count |
| `DOWNLOAD_INTERVAL_MIN_SECONDS`  |                                         No; defaults to `3600` | Minimum random interval between user downloads                                                                                 |
| `DOWNLOAD_INTERVAL_MAX_SECONDS`  |                                         No; defaults to `7200` | Maximum random interval between user downloads                                                                                 |
| `DB_PATH`                        |                       No; defaults to `storage/db/bot.sqlite3` | SQLite queue and job database                                                                                                  |
| `BOT_ADMIN_ID`                   |                                                             No | Administrator Telegram ID; grants admin features and access even if absent from `ALLOWED_USER_IDS`                             |
| `ENABLE_APPROVED_GROUPS`         |                                        No; defaults to `false` | Enables approved-group public catalogue search; see [group mode guide](README_GROUPS_RU.md)                                    |
| `APP_ENV`                        |                                          No; defaults to `dev` | Application environment: `dev`, `test`, or `prod`                                                                              |
| `APP_DEBUG`                      |                                        No; defaults to `false` | Enables debug logging                                                                                                          |
| `WORKER_MAX_ATTEMPTS`            |                                            No; defaults to `3` | Maximum recovery attempts for a job left processing after a bot failure or restart                                             |

The administrator menu includes separate actions for clearing the waiting queue and resetting download limits. Resetting limits applies to all users, starts a new rolling 24-hour accounting period, and does not delete queue or download history.

## Language and Menu

On first `/start`, the bot asks the user to choose Bashkir, English, or Russian and stores the choice in SQLite.
The main keyboard provides:

- Language selection
- Help and FAQ
- Telegram Stars donations
- Administrator menu with queue and system status

The bot implements pre-checkout validation and verifies successful Star payments before recording them.

Do not commit `.env` or publish the Telegram bot token.

## Local Development

```bash
python3.11 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python -m bot.main
```

The final command starts polling after the required variables are set in `.env`. When running the bot directly on the same host as the API, set `YABOOK_API_URL=http://127.0.0.1:8000` in `.env`; `http://yabooks:8000` is the Docker-network address.

To start the container in development mode:

```bash
docker compose -f docker-compose.dev.yml up --build
```

To start with the production Compose file:

```bash
docker compose up --build -d
docker compose logs -f bot
```

Stop the containers with:

```bash
docker compose down
```

The repository also provides Make targets:

```bash
make up
make restart
make logs
make status
make dev
make restart-bot
make update
make db-reset
make full-reset
```

## Shared Docker Network

The downloader compose file attaches its `yabooks` service to a fixed-name `yabooks-net` network and creates it when it starts. The bot compose file joins the same network as an external network; no separate manual network creation is needed.

From the bot container, the API is available at `http://yabooks:8000`. Publishing the downloader port as `127.0.0.1:${YABOOK_API_PORT:-8000}:8000` is for requests from the server itself and is not used by the bot.

Start the downloader compose project first, then the bot. Do not run `docker compose down` for the downloader while the bot container is attached to its network.

After restarting the downloader service, restart the bot as well so it reconnects to the API:

```bash
make restart-bot
```

This target recreates only the bot container; it leaves the downloader running.
