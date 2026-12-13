# Yandex Books Downloader Telegram Bot

**Languages:** English | [Русский](README_RU.md)

A Python 3.11 Telegram bot for downloading Yandex Books through a remote Docker host.

The project uses Aiogram 3, Pydantic Settings, and Paramiko.

## Current Status

> The implementation is in an early stage. The module structure is prepared, but the bot entry point and the main handlers do not contain working code yet.

In particular:

- `bot/main.py` does not start the Telegram bot.
- `bot/setup.py` does not create the bot or dispatcher.
- The `bot/handlers` directory does not contain a working handler.
- Docker Compose starts only the bot container.
- The remote HTTP server used to serve downloaded `.m4b` files is not described or created by this project.

The downloader in `bot/services/downloader.py` connects to the server over SSH and runs the `yabook_img` image. The image must be built and available on the remote host beforehand.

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
- SSH access to a remote Linux server
- The `yabook_img` Docker image built on the remote server
- A shared `/opt/yabook` directory on the remote server

## Configuration

Create `.env` in the project root:

```dotenv
BOT_TOKEN=1234567890:ABCdefGhIJKlmNoPQRsTUVwXyZ
SERVER_IP=192.168.1.50
WEB_PORT=8080
SSH_PASSWORD=secure_password
```

The fields are loaded in `bot/config/settings.py`:

| Variable | Required | Purpose |
|---|---:|---|
| `BOT_TOKEN` | Yes | Telegram bot token |
| `SERVER_IP` | Yes | IP address of the remote Linux server |
| `WEB_PORT` | No; defaults to `8080` | HTTP server port used to serve files |
| `SSH_PASSWORD` | Yes | Password for the remote `root` SSH user |

Additional variables in `.env.example` are not used by the current `Settings` implementation.

Do not commit `.env` or publish SSH credentials.

## Local Development

```bash
python3.11 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python -m bot.main
```

At present, the final command does not start the bot until an entry point is implemented in `bot/main.py`.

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

## Remote Server Setup

The downloader expects the following structure on the remote host:

- `/opt/yabook`, mounted into the downloader container as `/app`
- The local Docker image `yabook_img`
- `.m4b` files in `/opt/yabook/MyBooks`
- An HTTP-accessible public or local URL in this format:

```text
http://SERVER_IP:WEB_PORT/encoded_file_name.m4b
```

The HTTP server must serve the contents of `/opt/yabook/MyBooks`. This project does not include HTTP server configuration in Docker Compose and must be set up separately.
