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
- `DAILY_DOWNLOAD_LIMIT` and the `DOWNLOAD_INTERVAL_MIN_SECONDS`–`DOWNLOAD_INTERVAL_MAX_SECONDS` interval are enforced by the bot.
- The downloader task ID is stored in SQLite so the bot can resume watching after its own restart.

The bot integrates with the separate [Wadamir/YaBooks_downloader](https://github.com/Wadamir/YaBooks_downloader) service. The downloader runs and is managed independently from the bot.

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
    │   ├── file_server.py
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
- A server `/opt/yabook` directory for bot-side file copies when the downloader API uses local storage

## Configuration

Create `.env` in the project root:

```dotenv
BOT_TOKEN=1234567890:ABCdefGhIJKlmNoPQRsTUVwXyZ
ALLOWED_USER_IDS=123456789
# Optional admin ID; the admin is also allowed to use the bot
# BOT_ADMIN_ID=123456789
FILE_SERVER_SECRET=replace-with-a-long-random-secret
YABOOK_API_URL=http://yabooks:8000
PUBLIC_FILES_BASE_URL=http://YOUR_SERVER_IP:8080
DAILY_DOWNLOAD_LIMIT=3
DOWNLOAD_INTERVAL_MIN_SECONDS=3600
DOWNLOAD_INTERVAL_MAX_SECONDS=7200
```

The fields are loaded in `bot/config/settings.py`. Other settings below can be omitted and use their listed defaults. If `ALLOWED_USER_IDS` is empty and `BOT_ADMIN_ID` is unset, nobody can submit requests. For locally stored results, set `PUBLIC_FILES_BASE_URL` to an address users can reach; its default `127.0.0.1` is only reachable from the bot host.

Generate a signing secret with Python and put the output in `.env` as `FILE_SERVER_SECRET`:

```bash
python3 -c 'import secrets; print(secrets.token_urlsafe(32))'
```

Keep this value private and do not commit `.env`. Changing the secret invalidates previously issued local file links.

| Variable | Required | Purpose |
|---|---:|---|
| `BOT_TOKEN` | Yes | Telegram bot token |
| `YABOOK_DIR` | No; defaults to `/opt/yabook` | Bot-side directory used to serve files when the API uses local storage |
| `YABOOK_BOOKS_DIR_NAME` | No; defaults to `MyBooks` | Subdirectory used for bot-side local files |
| `YABOOK_API_URL` | No; defaults to `http://yabooks:8000` | Downloader API URL on the shared Docker network |
| `DOWNLOAD_TIMEOUT` | No; defaults to `3600` | Maximum download time in seconds |
| `FILE_RETENTION_SECONDS` | No; defaults to `86400` | Retention time for bot-side local files and links |
| `FILE_SERVER_SECRET` | Required outside `APP_ENV=test` | Secret used to sign local file links |
| `PUBLIC_FILES_BASE_URL` | No; defaults to `http://127.0.0.1:8080` | Public or LAN base URL for downloadable `.m4b` links |
| `MIN_DOWNLOAD_PARAMETER_PERCENT` | No; defaults to `20` | Minimum random share of downloads sent with a stored URL parameter |
| `MAX_DOWNLOAD_PARAMETER_PERCENT` | No; defaults to `40` | Maximum random share of downloads sent with a stored URL parameter |
| `DOWNLOAD_PARAMETER_KEYS` | No | Comma-separated URL parameter names considered for download requests |
| `ALLOWED_USER_IDS` | No; defaults to empty | Comma-separated Telegram user IDs allowed to use the bot |
| `DAILY_DOWNLOAD_LIMIT` | No; defaults to `3` | Maximum queued, processing, and completed jobs per user in a rolling 24-hour window; failed and unavailable links do not count |
| `DOWNLOAD_INTERVAL_MIN_SECONDS` | No; defaults to `3600` | Minimum random interval between user downloads |
| `DOWNLOAD_INTERVAL_MAX_SECONDS` | No; defaults to `7200` | Maximum random interval between user downloads |
| `DB_PATH` | No; defaults to `storage/db/bot.sqlite3` | SQLite queue and job database |
| `BOT_ADMIN_ID` | No | Administrator Telegram ID; grants admin features and access even if absent from `ALLOWED_USER_IDS` |
| `APP_ENV` | No; defaults to `dev` | Application environment: `dev`, `test`, or `prod` |
| `APP_DEBUG` | No; defaults to `false` | Enables debug logging |
| `WORKER_MAX_ATTEMPTS` | No; defaults to `3` | Maximum worker attempts before the bot marks a job failed |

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
