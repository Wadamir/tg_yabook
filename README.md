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
- Optional approved-group catalogue search: `/request_group`, `/approve_group`, `/revoke_group`, `/pending_groups`, and `/book`. It only retrieves public metadata, not audio files. The mode is off by default; turning `ENABLE_APPROVED_GROUPS` off does not disable revocation — removing or restricting the bot in a group is still recorded while the mode is off (when the table already exists), so the group needs a new approval after the mode is re-enabled. See [Approved Groups and Open Catalogue](#approved-groups-and-open-catalogue) and the [manual acceptance checklist](#manual-acceptance-on-a-test-server).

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
| `ENABLE_APPROVED_GROUPS`         |                                        No; defaults to `false` | Enables approved-group public catalogue search; see [the group mode section](#approved-groups-and-open-catalogue)              |
| `APP_ENV`                        |                                          No; defaults to `dev` | Application environment: `dev`, `test`, or `prod`                                                                              |
| `APP_DEBUG`                      |                                        No; defaults to `false` | Enables debug logging                                                                                                          |
| `WORKER_MAX_ATTEMPTS`            |                                            No; defaults to `3` | Maximum recovery attempts for a job left processing after a bot failure or restart                                             |

`ENABLE_APPROVED_GROUPS` only enables the group catalogue search. Revocation driven by the `my_chat_member` event (bot removed, restricted, or banned in a group, and also re-adding the bot after a lost removal event) keeps working while the mode is off, provided the `approved_groups` table already exists: on a first run without the mode the table is not created and those events are ignored. An approval granted before the mode was switched off therefore does not come back when the mode is switched on again after the bot was removed from the group. If the removal event was lost, the next add of the bot invalidates the `approved` status and a new `/request_group` approval is required.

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

## Approved Groups and Open Catalogue

The optional group mode works exclusively with public Yandex Books cards, never starts a download itself, and is **off by default**. It does not change the downloader service, HTTP client, queue, limits, or the regular private-chat scenarios: the new group commands used in a private chat simply explain where they belong. Rights to transferred files and the service's terms remain a separate condition of their processing.

### Group mode scenario

1. The server administrator keeps `BOT_TOKEN` on the server and sets `ENABLE_APPROVED_GROUPS=true` in `.env`; the existing `YABOOK_API_URL`, `ALLOWED_USER_IDS`, `BOT_ADMIN_ID`, and limits stay unchanged. If `BOT_ADMIN_ID` is not set, a registered server administrator can approve a request manually by the ID the bot shows in the group.
2. Allow adding the bot to groups in BotFather; Privacy Mode can stay enabled. There is no need to disable privacy or expose the download API to the internet. Use explicit `/book@bot_name` commands when several bots share a group. Do not run two polling processes with the same token. With a separate token and a shared server-side service, agree on the combined server limits so they are not applied twice.
3. A registered user who is a Telegram group administrator sends `/request_group@bot_name`. The bot checks the role, stores the request in SQLite, and reports the ID to the server administrator. If the Telegram role cannot be verified, the request is rejected.
4. The server administrator sends `/approve_group -100…` in a private chat with the bot. Approval is only possible for a previously submitted request. If the notification was lost, `/pending_groups` lists pending request IDs (up to 25 per page, continued with the supplied command); server administrator only, in a private chat. `/revoke_group -100…` revokes access; access is also revoked when the bot is removed from or restricted in a group. A new ID after a migration requires a new approval.
5. In an approved group a registered user sends `/book@bot_name Завет воды Вергезе` or a direct card link `/book@bot_name https://books.yandex.ru/audiobooks/…`. The group bot replies with short results and marks a human narrator, a virtual voice, and an unconfirmed type. Direct `/books/…`, `/audiobooks/…`, and `/comicbooks/…` cards are supported: comics are handled as a text card (not audio), and `/audio/…` is marked separately as a synthetic narrator. Only the official card URL is passed for details. ISBN and long numeric identifier searches are intentionally disabled so that random personal identifiers are not sent to the catalogue; an ISBN may still appear in card metadata. Limits: one user request per 5 seconds and one group request per 3 seconds; the bot stays silent when they are exceeded.

Administrative commands `/approve_group`, `/revoke_group`, and `/pending_groups` from an unknown user are silently ignored (no reply, so the existence of the commands is not confirmed). An unauthorized user in a private chat gets a generic access denial for `/book` and `/request_group`. The `/request_group` request itself is additionally rate-limited in a group: at most once per 30 seconds per group (one Telegram `get_chat_member` call per interval) so the command cannot become a role-query generator.

### Open metadata

Search: `https://books.yandex.ru/search/all/<URL-encoded query>`. Cards `/books/…`, `/comicbooks/…`, and `/audiobooks/…`: public HTML and `schema.org` JSON-LD (`Book`, `Audiobook`). Used fields: title, author, type, URL, cover URL, narrator, duration, page count, publisher, genre, language, age, description, translator, rights holder; the first-publication year and ISBN are returned only when explicitly present in the metadata. Extra fields from public `CONTENT_INFO_ITEM` HTML blocks (including ISBN, year, translator, rights holder, and a fallback page-count source) are extracted on a best-effort basis, are not guaranteed, and may be missing: only the labels `Чтец`, `Переводчик`, `Правообладатель`, `Год первого издания`, `ISBN`, `Бумажных страниц` are recognized (case-insensitive). Other wording in the markup is not picked up. The visible `Чтец` field is a **fallback** narrator source used only when JSON-LD has no `readBy`; JSON-LD keeps priority, and a virtual voice still outranks either of them. `@type` is accepted as a string or a list (`["Book","Audiobook"]`); unknown and composite types are skipped instead of raising a parse error. There is no login, OAuth, or audio upload. `PT30H50M33S` is converted for display into hours, minutes, and seconds. `/audio/…` and a synthetic narrator are not treated as full audio; an unknown narrator is marked separately. User reviews, the account list, full text, and audio streams are not extracted.

**Limitation:** this is publicly available HTML, not a guaranteed documented API, so the markup may change. Requests are limited (at most two concurrent), search results are cached for 5 minutes (TTL) in an LRU cache capped at 100 entries, and on 403/429 or another error the fetch stops without circumvention. Automatic use of proxy environment variables is disabled; public requests go out directly, without cookies or `.netrc`. The server administrator must comply with the service terms and verify direct catalogue availability from their network.

**Why not plain @inline:** a Telegram InlineQuery carries the chat type but not the specific group ID. A strict allow-list of approved groups is therefore enforced by a regular command with an inline button rather than by global inline mode (see https://core.telegram.org/bots/api#inlinequery).

### Checks and tests

Run `pytest` without `.env`: the test conftest supplies a fake `BOT_TOKEN` when it is missing, and working settings are not changed. Do not publish or run anything on a server before checking the configuration and getting its administrator's consent. The repository contains no real tokens.

**Token in tests.** The same fake token `123456789:AAaa…IIi` (it matches `^\d{5,}:[\w-]{35}$`, so it passes aiogram's `Bot(token=...)` validation) is used in `tests/conftest.py` and in the `FAKE_TOKEN` constant of the dispatcher test. A shorter placeholder does not work: aiogram rejects it as malformed (digits, a colon, and 35 characters are expected). In `.github/workflows/ci.yml` the `BOT_TOKEN` of the `pytest` step is set to the same fake value, so the format matches `tests/conftest.py` and the dispatcher test passes both locally and in CI. The real `BOT_TOKEN` lives only in `.env` on the server and never enters the repository.

Local development checks: `pytest -q -W error` — 40 tests in two runs (without `.env`, with conftest supplying the fake token, and with an explicit fake `BOT_TOKEN` in the environment); `ruff check` over the group modules (`bot/handlers/groups.py`, `bot/services/public_catalog.py`, `bot/db/group_access.py`, `tests/`) reports no issues, and `execute_write` is covered by an atomicity test. A full `ruff check bot tests` reports 80 findings, all in files unrelated to the group mode (`bot/workers/download_worker.py`, `bot/handlers/messages.py`, `bot/utils/*`, `bot/services/yabooks_client.py`, and others), that is, they predate it.

Covered scenarios: group statuses persisting across restarts, unknown groups and users being denied, unapproved requests being denied, access revoked mid-request, virtual voice versus a real audiobook, exact card domain validation, author and narrator in public results, the exact card in JSON-LD, missing `BOT_ADMIN_ID`, disabled mode without creating a table, bot restriction, catalogue unavailability (403/429), access revoked on a request error, private-chat commands through the dispatcher, restoring the pending list, chat rate limits, the virtual-voice HTML badge, extra field parsing, access denial for an unknown private-chat user, word-boundary description truncation, `execute_write` atomicity, revocation while the mode is off for an existing table, no table and no events on a first run without the mode, mandatory re-approval after a lost removal event, `@type` as a string and as a list with unknown types skipped, and the fallback narrator from the visible `Чтец` field with JSON-LD and virtual voice taking priority.

An actual public catalogue check on the "Завет воды" example without an account: text — 875 pages on the Yandex Books card; audio — Алексей Багдасаров, 30 h 50 min 33 s, ВИМБО; both direct links available; the first-publication year and ISBN were absent from these cards. That check of public data was performed before the proxy was disabled in the environment; a direct connection from the development environment is unavailable for versions 2–3. Verify direct access on the server before enabling the mode (see below). The group mode has not been deployed on a live Telegram server yet: the manual acceptance checklist below has not been executed.

### Manual acceptance on a test server

Performed by the administrator of the test instance. Use a **separate** test bot so it does not collide with production polling or consume the shared server limit. All steps use test data only; the real token lives in `.env` on the server and never enters the repository.

The expected message wording and conditions below are verified against the current code (`bot/handlers/groups.py`, `bot/services/public_catalog.py`, `bot/db/group_access.py`, `bot/main.py`) so that the acceptance run does not diverge from the actual behavior.

1. **Configuration.** In the test instance `.env`: the `BOT_TOKEN` of a separate test bot and `ENABLE_APPROVED_GROUPS=true`; the existing `YABOOK_API_URL`, `ALLOWED_USER_IDS`, `BOT_ADMIN_ID`, and limits stay unchanged. `BOT_ADMIN_ID` is needed for step 4: without it no request notification is sent and approval must use the ID the bot showed in the group. After startup the log must contain `Telegram startup check: direct getMe OK (bot=@<username>, id=…, name=…, duration_ms=…) [success]`, which confirms the token is valid and polling is possible; on failure `[telegram-startup] getMe failed` appears nearby. The `approved_groups` table is created only while the mode is enabled: with the mode off no new records are created and command search is unavailable, but an existing table is still read, so access revocation through `my_chat_member` events works even with the mode off (see step 5).
2. **The old flow still works.** `/start` in a private chat with a registered user opens the usual menu and language selection; downloads and limits behave as before.
3. **Private-chat commands.** `/book` from a registered user in a private chat → the hint "The command works in an approved group…". `/book` and `/request_group` from a user outside `ALLOWED_USER_IDS` → the localized `access_denied` refusal (`ru`: "🚫 Вам запрещено использовать этого бота."), exactly one reply. `/approve_group`, `/revoke_group`, `/pending_groups` from an unknown user → complete silence (no reply).
4. **Full approval cycle.** In the test group the group administrator (registered) sends `/request_group` → the bot confirms the request and shows the group ID in the `-100…` form; the server administrator receives a notification in a private chat. Then `/pending_groups` → the ID is listed → `/approve_group -100…` → "Group … approved". After that `/book Завет воды Вергезе` in the group returns cards, and `/book <direct link>` returns the detailed card. A second `/request_group` in the same group within 30 seconds is silently ignored; the cooldown is **per group**, so it also applies to another member's request (at most one `get_chat_member` call per interval).
5. **Revocation on removal.** Remove the bot from the group (or restrict/ban it) → the `my_chat_member` event sets the status to `revoked` → `/book` in the group is silent again (no messages) and no catalogue requests are made. Also check the "disabled" scenario: approve the group → set `ENABLE_APPROVED_GROUPS=false` in `.env` and restart → remove the bot from the group → set `true` and restart → the status in the database stays `revoked`, `/book` stays silent, and `/request_group` submits a new request. If the removal event was lost (the bot was down when it was removed), the next add of the bot invalidates the `approved` status: the re-added bot requires a new approval.
6. **Direct catalogue access from the server network.** Before enabling the mode, verify that the catalogue is reachable directly, without a proxy:

```sh
env | grep -iE '^(https?|all|no)_proxy=' || echo "no proxy variables"
curl -sS --noproxy '*' -o /dev/null -w '%{http_code}\n' \
  -A 'YabookGroupCatalogue/1.0' -H 'Accept: text/html' \
  'https://books.yandex.ru/search/all/%D0%97%D0%B0%D0%B2%D0%B5%D1%82%20%D0%B2%D0%BE%D0%B4%D1%8B'
```

`200` is expected. The `-A`/`-H` headers mirror what the bot sends; otherwise the response may differ from the real code behavior. A `403` or `429` means the mode must not be enabled on that server: the bot reports "The open catalogue is currently unavailable" and does not circumvent the restriction. The code bypasses proxies (`trust_env=False`, no cookies, no `.netrc`) and **does not follow redirects** (`allow_redirects=False`), so `301`/`302` also mean "unavailable" for the bot — such a response fails the check, as does any value other than `200` with `Content-Type: text/html`.

Optional database state check:

```sh
sqlite3 storage/db/bot.sqlite3 "SELECT chat_id, status FROM approved_groups;"
```

Expected statuses: `pending` → `approved` → `revoked`. After a group migrates to a new ID a new approval is required. Record the acceptance result in the server's task or note; if any step fails, disable the mode (`ENABLE_APPROVED_GROUPS=false`) — private chat and downloads keep working.
