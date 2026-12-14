# Yandex Books Downloader Telegram Bot

**Языки:** [English](README.md) | Русский

Telegram-бот на Python 3.11 для загрузки книг с Yandex Books через удалённый Docker-хост.

Проект использует Aiogram 3, Pydantic Settings и Docker SDK.

## Текущий статус

> Реализация находится на ранней стадии. Реализованы точка входа бота, команда `/start` и обработчик ссылок Yandex Books. Загрузчик запускается локально на сервере через Docker.

В частности:

- Команда `/start` показывает краткую инструкцию по использованию.
- Сообщения со ссылкой на `books.yandex.ru` запускают загрузчик.
- Загрузка выполняется в отдельном потоке и не блокирует цикл polling.
- Docker Compose запускает только контейнер с ботом.
- Загрузчик запускается локально на сервере через Docker socket.
- SSH-подключение и внешний HTTP-сервис выдачи файлов не используются.

Сервис загрузки в `bot/services/downloader.py` запускает локальный образ `yabook-downloader`. Выполните `make build-downloader` или соберите образ из форка с поддержкой NDJSON перед запуском бота.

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
- Linux-сервер с Docker Engine
- Собранный Docker-образ `yabook-downloader` на сервере
- Общая папка `/opt/yabook` на сервере

## Конфигурация

Создайте `.env` в корне проекта:

```dotenv
BOT_TOKEN=1234567890:ABCdefGhIJKlmNoPQRsTUVwXyZ
YABOOK_DIR=/opt/yabook
YABOOK_IMAGE=yabook-downloader
DOWNLOAD_TIMEOUT=3600
DOWNLOADER_LOG_ENABLED=true
# Необязательный переопределяющий путь; по умолчанию YABOOK_DIR/logs/downloader
DOWNLOADER_LOG_DIR=
```

Поля загружаются в `bot/config/settings.py`:

| Переменная | Обязательная | Назначение |
|---|---:|---|
| `BOT_TOKEN` | Да | Токен Telegram-бота |
| `YABOOK_DIR` | Нет; по умолчанию `/opt/yabook` | Общая папка с каталогом `MyBooks` |
| `YABOOK_IMAGE` | Нет; по умолчанию `yabook-downloader` | Локальный Docker-образ загрузчика |
| `DOWNLOAD_TIMEOUT` | Нет; по умолчанию `3600` | Максимальное время загрузки в секундах |
| `DOWNLOADER_LOG_ENABLED` | Нет; по умолчанию `true` | Сохранять stdout/stderr лог загрузчика на диске |
| `DOWNLOADER_LOG_DIR` | Нет | Необязательный переопределяющий путь к логам. По умолчанию используется `YABOOK_DIR/logs/downloader` |
| `FILE_RETENTION_SECONDS` | Нет; по умолчанию `86400` | Время хранения скачанного файла на сервере |
| `PUBLIC_FILES_BASE_URL` | Нет; по умолчанию `http://127.0.0.1:8080` | Публичный или локальный базовый адрес ссылок на `.m4b` |
| `MIN_DOWNLOAD_PARAMETER_PERCENT` | Нет; по умолчанию `20` | Минимальная случайная доля загрузок со сохранённым параметром URL |
| `MAX_DOWNLOAD_PARAMETER_PERCENT` | Нет; по умолчанию `40` | Максимальная случайная доля загрузок со сохранённым параметром URL |
| `ALLOWED_USER_IDS` | Да | Telegram ID пользователей через запятую |
| `DAILY_DOWNLOAD_LIMIT` | Нет; по умолчанию `3` | Максимум принятых задач на пользователя за скользящие 24 часа |
| `DOWNLOAD_INTERVAL_MIN_SECONDS` | Нет; по умолчанию `3600` | Минимальный случайный разрыв между загрузками одного пользователя |
| `DOWNLOAD_INTERVAL_MAX_SECONDS` | Нет; по умолчанию `7200` | Максимальный случайный разрыв между загрузками одного пользователя |
| `DB_PATH` | Нет; по умолчанию `storage/db/bot.sqlite3` | SQLite-база очереди и задач |
| `BOT_ADMIN_ID` | Нет | Telegram ID администратора |
| `BOT_MODERATOR_IDS` | Нет | Зарезервированные Telegram ID модераторов через запятую |
| `APP_ENV` | Нет; по умолчанию `dev` | Окружение приложения: `dev`, `test` или `prod` |
| `APP_DEBUG` | Нет; по умолчанию `true` | Включает отладочное логирование |
| `HTTP_PROXY` | Нет | Зарезервированный HTTP-прокси |
| `HTTPS_PROXY` | Нет | Зарезервированный HTTPS-прокси |

## Язык и меню

При первом `/start` бот предлагает выбрать английский или русский язык и сохраняет выбор в SQLite.
Главное меню содержит:

- Смену языка
- Помощь и ответы на частые вопросы
- Поддержку через Telegram Stars
- Меню администратора с очередью и состоянием системы

Бот проверяет pre-checkout-запрос и успешную оплату Stars перед сохранением пожертвования.

`BOT_MODERATOR_IDS`, `HTTP_PROXY` и `HTTPS_PROXY` загружаются для будущего использования, но пока не применяются.

Не коммитьте `.env` и не публикуйте токен Telegram-бота.

## Локальная разработка

```bash
python3.11 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python -m bot.main
```

После настройки обязательных переменных в `.env` последняя команда запускает polling.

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

В репозитории также доступны Make-команды:

```bash
make up
make restart
make logs
make status
make dev
make db-reset
make full-reset
```

## Настройка сервера

Контейнер бота монтирует Docker socket и каталог `/opt/yabook` с хоста:

- `/opt/yabook` монтируется в бот по адресу `/opt/yabook`
- `/var/run/docker.sock` монтируется в контейнер бота
- `/opt/yabook` монтируется в `yabook_img` как `/app`
- Скачанные `.m4b` отправляются прямо в Telegram
- Docker Compose не публикует HTTP-порт и не содержит SSH-пароль

Telegram-соединение бота всё равно работает через Bot API. Сам загрузчик выполняется только на сервере.
