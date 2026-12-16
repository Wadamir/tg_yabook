# Yandex Books Downloader Telegram Bot

**Языки:** [English](README.md) | Русский

Telegram-бот на Python 3.11, который отправляет запросы на скачивание Yandex Books в HTTP API загрузчика.

Проект использует Aiogram 3 и Pydantic Settings. Docker Compose подключает бота к API загрузчика.

## Как работает бот

В частности:

- Команда `/start` показывает краткую инструкцию по использованию.
- Бот проверяет личные сообщения со ссылками на аудиокниги `books.yandex.ru` и ставит доступные задачи в очередь. Обычная книга без аудиоверсии отклоняется с пояснением.
- Запросы сохраняются в SQLite и выполняются фоновым worker после назначенной задержки.
- Worker создает задачу в постоянно работающем HTTP API загрузчика и получает прогресс через SSE.
- `DAILY_DOWNLOAD_LIMIT` и интервал `DOWNLOAD_INTERVAL_MIN_SECONDS`–`DOWNLOAD_INTERVAL_MAX_SECONDS` применяются на стороне бота.
- Идентификатор задачи загрузчика сохраняется в SQLite для восстановления после перезапуска бота.

Бот интегрируется с отдельным сервисом [Wadamir/YaBooks_downloader](https://github.com/Wadamir/YaBooks_downloader), который запускается и управляется независимо от бота.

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
    ├── services/
    │   ├── file_server.py
    │   └── yabooks_client.py
    ├── utils/
    └── workers/
```

## Требования

- Python 3.11
- Docker и Docker Compose
- Токен Telegram-бота от `@BotFather`
- Linux-сервер с Docker Engine
- Запущенный HTTP API загрузчика в Docker
- Общая Docker-сеть `yabooks-net`, к которой подключен загрузчик и будет подключен бот
- Каталог `/opt/yabook` на сервере для копий файлов бота, если API загрузчика использует локальное хранилище

## Конфигурация

Создайте `.env` в корне проекта:

```dotenv
BOT_TOKEN=1234567890:ABCdefGhIJKlmNoPQRsTUVwXyZ
ALLOWED_USER_IDS=123456789
# Необязательно: ID администратора; администратор также получает доступ к боту
# BOT_ADMIN_ID=123456789
FILE_SERVER_SECRET=replace-with-a-long-random-secret
YABOOK_API_URL=http://yabooks:8000
PUBLIC_FILES_BASE_URL=http://YOUR_SERVER_IP:8080
DAILY_DOWNLOAD_LIMIT=3
DOWNLOAD_INTERVAL_MIN_SECONDS=3600
DOWNLOAD_INTERVAL_MAX_SECONDS=7200
```

Поля загружаются в `bot/config/settings.py`. Остальные параметры ниже можно не указывать: будут использованы значения по умолчанию. Если `ALLOWED_USER_IDS` пуст и `BOT_ADMIN_ID` не задан, отправлять запросы будет некому. Для локального хранения укажите в `PUBLIC_FILES_BASE_URL` адрес, доступный пользователям: значение по умолчанию `127.0.0.1` доступно только с сервера бота.

Сгенерируйте секрет для подписи ссылок командой Python и вставьте результат в `.env` в строку `FILE_SERVER_SECRET`:

```bash
python3 -c 'import secrets; print(secrets.token_urlsafe(32))'
```

Храните значение в секрете и не коммитьте `.env`. При смене секрета ранее выданные локальные ссылки перестанут работать.

| Переменная | Обязательная | Назначение |
|---|---:|---|
| `BOT_TOKEN` | Да | Токен Telegram-бота |
| `YABOOK_DIR` | Нет; по умолчанию `/opt/yabook` | Папка бота для раздачи файлов, если API использует локальное хранилище |
| `YABOOK_BOOKS_DIR_NAME` | Нет; по умолчанию `MyBooks` | Подкаталог для локальных файлов бота |
| `YABOOK_API_URL` | Нет; по умолчанию `http://yabooks:8000` | URL API загрузчика в общей Docker-сети |
| `DOWNLOAD_TIMEOUT` | Нет; по умолчанию `3600` | Максимальное время загрузки в секундах |
| `FILE_RETENTION_SECONDS` | Нет; по умолчанию `86400` | Время хранения локальных файлов и ссылок бота |
| `FILE_SERVER_SECRET` | Обязательно вне `APP_ENV=test` | Секрет для подписи ссылок на локальные файлы |
| `PUBLIC_FILES_BASE_URL` | Нет; по умолчанию `http://127.0.0.1:8080` | Публичный или локальный базовый адрес ссылок на `.m4b` |
| `MIN_DOWNLOAD_PARAMETER_PERCENT` | Нет; по умолчанию `20` | Минимальная случайная доля загрузок со сохранённым параметром URL |
| `MAX_DOWNLOAD_PARAMETER_PERCENT` | Нет; по умолчанию `40` | Максимальная случайная доля загрузок со сохранённым параметром URL |
| `DOWNLOAD_PARAMETER_KEYS` | Нет | Имена URL-параметров для случайного использования, через запятую |
| `ALLOWED_USER_IDS` | Нет; по умолчанию пусто | Telegram ID пользователей, которым разрешено пользоваться ботом |
| `DAILY_DOWNLOAD_LIMIT` | Нет; по умолчанию `3` | Максимум задач в очереди, обработке и со статусом «готово» за скользящие 24 часа; ошибки и недоступные ссылки не учитываются |
| `DOWNLOAD_INTERVAL_MIN_SECONDS` | Нет; по умолчанию `3600` | Минимальный случайный разрыв между загрузками одного пользователя |
| `DOWNLOAD_INTERVAL_MAX_SECONDS` | Нет; по умолчанию `7200` | Максимальный случайный разрыв между загрузками одного пользователя |
| `DB_PATH` | Нет; по умолчанию `storage/db/bot.sqlite3` | SQLite-база очереди и задач |
| `BOT_ADMIN_ID` | Нет | Telegram ID администратора; даёт права администратора и доступ, даже если ID отсутствует в `ALLOWED_USER_IDS` |
| `APP_ENV` | Нет; по умолчанию `dev` | Окружение приложения: `dev`, `test` или `prod` |
| `APP_DEBUG` | Нет; по умолчанию `false` | Включает отладочное логирование |
| `WORKER_MAX_ATTEMPTS` | Нет; по умолчанию `3` | Максимум попыток worker перед пометкой задачи как ошибочной |

## Язык и меню

При первом `/start` бот предлагает выбрать башкирский, английский или русский язык и сохраняет выбор в SQLite.
Главное меню содержит:

- Смену языка
- Помощь и ответы на частые вопросы
- Поддержку через Telegram Stars
- Меню администратора с очередью и состоянием системы

Бот проверяет pre-checkout-запрос и успешную оплату Stars перед сохранением пожертвования.

Не коммитьте `.env` и не публикуйте токен Telegram-бота.

## Локальная разработка

```bash
python3.11 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python -m bot.main
```

После настройки обязательных переменных в `.env` последняя команда запускает polling. Если запускать бота напрямую на том же сервере, где работает API, укажите `YABOOK_API_URL=http://127.0.0.1:8000`; адрес `http://yabooks:8000` доступен из Docker-сети.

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
make restart-bot
make update
make db-reset
make full-reset
```

## Настройка общей сети

Compose загрузчика подключает сервис `yabooks` к сети с фиксированным именем `yabooks-net` и создает ее при запуске. Compose бота подключается к этой же сети как к внешней; сеть отдельно вручную создавать не нужно.

Из контейнера бота API доступен по адресу `http://yabooks:8000`. Публикация порта загрузчика на `127.0.0.1:${YABOOK_API_PORT:-8000}:8000` предназначена для запросов с самого сервера и не используется ботом.

Запустите compose загрузчика первым, затем compose бота. Не останавливайте compose загрузчика командой `docker compose down`, пока контейнер бота подключен к его сети.

После перезапуска сервиса загрузчика перезапустите и бота, чтобы он заново подключился к API:

```bash
make restart-bot
```

Эта команда пересоздаёт только контейнер бота и не останавливает загрузчик.
