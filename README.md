# Yandex Books Downloader Telegram Bot

**Languages:** English | [Русский](README_RU.md)

A Python 3.11 Telegram bot for downloading Yandex Books through a remote Docker host.

The project uses Aiogram 3, Pydantic Settings, and Docker SDK.

## Current Status

> The implementation is in an early stage. The bot entry point, `/start` command, and Yandex Books link handler are implemented. The downloader runs locally on the server through Docker.

In particular:

- `/start` responds with a short usage instruction.
- Messages containing a `books.yandex.ru` link trigger the downloader.
- Downloading runs in a background thread and does not block the polling loop.
- Docker Compose starts only the bot container.
- The downloader runs locally on the host through the Docker socket.
- There is no SSH connection or exposed HTTP download server.

The downloader in `bot/services/downloader.py` runs the local `yabook-downloader` container. Run `make build-downloader` or build the image from the NDJSON-enabled fork before starting the bot.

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
    ├── pipeline/
    ├── repositories/
    ├── services/
    │   └── downloader.py
    ├── utils/
    └── workers/
```

## Requirements

- Python 3.11
- Docker and Docker Compose
- A Telegram bot token from `@BotFather`
- A Linux server with Docker Engine
- The `yabook-downloader` Docker image built on the server
- A shared `/opt/yabook` directory on the server

## Configuration

Create `.env` in the project root:

```dotenv
BOT_TOKEN=1234567890:ABCdefGhIJKlmNoPQRsTUVwXyZ
YABOOK_DIR=/opt/yabook
YABOOK_IMAGE=yabook-downloader
DOWNLOAD_TIMEOUT=3600
DOWNLOADER_LOG_ENABLED=true
# Optional override; default: YABOOK_DIR/logs/downloader
DOWNLOADER_LOG_DIR=
```

The fields are loaded in `bot/config/settings.py`:

| Variable | Required | Purpose |
|---|---:|---|
| `BOT_TOKEN` | Yes | Telegram bot token |
| `YABOOK_DIR` | No; defaults to `/opt/yabook` | Shared directory containing `MyBooks` |
| `YABOOK_IMAGE` | No; defaults to `yabook-downloader` | Local downloader Docker image |
| `DOWNLOAD_TIMEOUT` | No; defaults to `3600` | Maximum download time in seconds |
| `DOWNLOADER_LOG_ENABLED` | No; defaults to `true` | Store downloader stdout/stderr logs on disk |
| `DOWNLOADER_LOG_DIR` | No | Optional override for the log directory. By default, logs are stored in `YABOOK_DIR/logs/downloader` |
| `FILE_RETENTION_SECONDS` | No; defaults to `86400` | Server retention time for downloaded files |
| `PUBLIC_FILES_BASE_URL` | No; defaults to `http://127.0.0.1:8080` | Public or LAN base URL for downloadable `.m4b` links |
| `MIN_DOWNLOAD_PARAMETER_PERCENT` | No; defaults to `20` | Minimum random share of downloads sent with a stored URL parameter |
| `MAX_DOWNLOAD_PARAMETER_PERCENT` | No; defaults to `40` | Maximum random share of downloads sent with a stored URL parameter |
| `ALLOWED_USER_IDS` | Yes | Comma-separated Telegram user IDs |
| `DAILY_DOWNLOAD_LIMIT` | No; defaults to `3` | Maximum accepted jobs per user in a rolling 24-hour window |
| `DOWNLOAD_INTERVAL_MIN_SECONDS` | No; defaults to `3600` | Minimum random interval between user downloads |
| `DOWNLOAD_INTERVAL_MAX_SECONDS` | No; defaults to `7200` | Maximum random interval between user downloads |
| `DB_PATH` | No; defaults to `storage/db/bot.sqlite3` | SQLite queue and job database |
| `BOT_ADMIN_ID` | No | Administrator Telegram ID |
| `BOT_MODERATOR_IDS` | No | Reserved comma-separated moderator Telegram IDs |
| `APP_ENV` | No; defaults to `dev` | Application environment: `dev`, `test`, or `prod` |
| `APP_DEBUG` | No; defaults to `true` | Enables debug logging |
| `HTTP_PROXY` | No | Reserved HTTP proxy URL |
| `HTTPS_PROXY` | No | Reserved HTTPS proxy URL |

## Language and Menu

On first `/start`, the bot asks the user to choose English or Russian and stores the choice in SQLite.
The main keyboard provides:

- Language selection
- Help and FAQ
- Telegram Stars donations
- Administrator menu with queue and system status

The bot implements pre-checkout validation and verifies successful Star payments before recording them.

`BOT_MODERATOR_IDS`, `HTTP_PROXY`, and `HTTPS_PROXY` are loaded for future use but are not currently enforced.

Do not commit `.env` or publish the Telegram bot token.

## Local Development

```bash
python3.11 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python -m bot.main
```

The final command starts polling after the required variables are set in `.env`.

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
make db-reset
make full-reset
```

## Server Setup

The bot container mounts the Docker socket and `/opt/yabook` from the host:

- `/opt/yabook` is mounted into the bot at `/opt/yabook`
- `/var/run/docker.sock` is mounted into the bot
- `/opt/yabook` is mounted into `yabook-downloader` at `/app`
- Downloaded `.m4b` files are sent directly to Telegram
- Docker Compose does not publish an HTTP port or expose SSH credentials

The bot communicates with the Telegram Bot API over the network. The Docker downloader itself runs only on the server.
