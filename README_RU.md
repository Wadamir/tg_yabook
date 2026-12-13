# Yandex Books Downloader Telegram Bot

**Языки:** [English](README.md) | Русский

Telegram-бот на Python 3.11 для загрузки книг с Yandex Books через удалённый Docker-хост.

Проект использует Aiogram 3, Pydantic Settings и Paramiko.

## Текущий статус

> Реализация находится на ранней стадии. Структура модулей подготовлена, но точка входа бота и основные обработчики пока не содержат рабочего кода.

В частности:

- `bot/main.py` не запускает Telegram-бота.
- `bot/setup.py` не создаёт бота и диспетчер.
- Каталог `bot/handlers` не содержит рабочего обработчика.
- Docker Compose запускает только контейнер с ботом.
- Удалённый HTTP-сервер для выдачи скачанных `.m4b`-файлов не описан и не создаётся этим проектом.

Сервис загрузки в `bot/services/downloader.py` подключается к серверу по SSH и запускает образ `yabook_img`. Образ должен быть заранее собран и доступен на удалённом хосте.

## Структура проекта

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

## Требования

- Python 3.11
- Docker и Docker Compose
- Токен Telegram-бота от `@BotFather`
- SSH-доступ к удалённому Linux-серверу
- Собранный Docker-образ `yabook_img` на удалённом сервере
- Общая папка `/opt/yabook` на удалённом сервере

## Конфигурация

Создайте `.env` в корне проекта:

```dotenv
BOT_TOKEN=1234567890:ABCdefGhIJKlmNoPQRsTUVwXyZ
SERVER_IP=192.168.1.50
WEB_PORT=8080
SSH_PASSWORD=secure_password
```

Поля загружаются в `bot/config/settings.py`:

| Переменная | Обязательная | Назначение |
|---|---:|---|
| `BOT_TOKEN` | Да | Токен Telegram-бота |
| `SERVER_IP` | Да | IP-адрес удалённого Linux-сервера |
| `WEB_PORT` | Нет; по умолчанию `8080` | Порт HTTP-сервера для выдачи файлов |
| `SSH_PASSWORD` | Да | Пароль удалённого SSH-пользователя `root` |

Дополнительные переменные из `.env.example` не используются текущей реализацией `Settings`.

Не коммитьте `.env` и не публикуйте пароль SSH.

## Локальная разработка

```bash
python3.11 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python -m bot.main
```

На данный момент последняя команда не запустит бота, пока точка входа не будет реализована в `bot/main.py`.

Запустить контейнер в режиме разработки:

```bash
docker compose -f docker-compose.dev.yml up --build
```

Запустить с основным Compose-файлом:

```bash
docker compose up --build -d
docker compose logs -f bot
```

Остановить контейнеры:

```bash
docker compose down
```

## Настройка удалённого сервера

Сервис загрузки ожидает следующую структуру на удалённом хосте:

- `/opt/yabook`, примонтированный в контейнер загрузчика как `/app`
- Локальный Docker-образ `yabook_img`
- Файлы `.m4b` в `/opt/yabook/MyBooks`
- Публичный или локальный HTTP-адрес в формате:

```text
http://SERVER_IP:WEB_PORT/encoded_file_name.m4b
```

HTTP-сервер должен выдавать содержимое каталога `/opt/yabook/MyBooks`. Конфигурация HTTP-сервера отсутствует в Docker Compose и должна быть настроена отдельно.
