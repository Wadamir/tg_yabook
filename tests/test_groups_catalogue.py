from __future__ import annotations

import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import pytest

from bot.db.db import Database
from bot.db.group_access import GroupAccess
from bot.handlers import groups
from bot.services.public_catalog import Card, classify, official_card, parse_detail, parse_search

BASE = "https://books.yandex.ru"
# Dummy token that passes aiogram's Bot token format validation: no real secret.
FAKE_TOKEN = "123456789:AAaaBBbbCCccDDddEEeeFFffGGggHHhhIIi"


@pytest.fixture(autouse=True)
def reset_chat_rate_limit(monkeypatch):
    monkeypatch.setattr(groups, "last_chat_request", {})


def test_persistent_group_gate(tmp_path):
    p = tmp_path / "db.sqlite3"
    db = Database(str(p))
    gate = GroupAccess(db)
    cid = -1001234567890
    assert gate.status(cid) == "unknown"
    assert not gate.approve(cid, 99)
    assert not gate.request(100, 1)
    assert gate.request(cid, 8)
    assert not gate.request(cid, 8)
    assert gate.status(cid) == "pending"
    assert gate.approve(cid, 99)
    assert gate.status(cid) == "approved"
    db.close()
    db = Database(str(p))
    gate = GroupAccess(db)
    assert gate.status(cid) == "approved"
    assert gate.revoke(cid)
    assert gate.status(cid) == "revoked"
    assert not gate.approve(cid, 99)
    assert gate.request(cid, 8)
    db.close()


def test_exact_host_and_virtual_narrator():
    assert (
        official_card(BASE + "/audiobooks/title-A1bc?utm_source=x")
        == BASE + "/audiobooks/title-A1bc"
    )
    for url in [
        "https://books.yandex.ru.evil.invalid/audiobooks/a",
        "https://books.yandex.ru@evil.invalid/audiobooks/a",
        BASE + "/audiobooks/a/listen",
        BASE + "/api/download/a",
        "https://evil.invalid/books/a",
    ]:
        assert official_card(url) is None
    assert classify(BASE + "/audio/a", "") == "virtual"
    assert classify(BASE + "/books/a", "", "Виртуальный рассказчик") == "text"
    assert classify(BASE + "/audiobooks/a", "Виртуальный рассказчик") == "virtual"
    assert classify(BASE + "/audiobooks/a", "") == "audio_unverified"
    assert classify(BASE + "/audiobooks/a", "Иван Иванов") == "audio"


def snippet(path, title, author="", narrator=""):
    return f'''<div data-test-id="SNIPPET"><div data-test-id="SNIPPET_TITLE"><a href="{path}">{title}</a></div><div data-test-id="SNIPPET_AUTHORS"><a href="/authors/test">{author}</a></div><div data-test-id="SNIPPET_NARRATORS"><div data-test-id="SNIPPET_AUTHORS"><a href="/authors/narrator">{narrator}</a></div></div></div>'''


def test_public_search_cards_ignore_profiles_and_distinguish_tts():
    html = (
        snippet("/books/test", "Тест", "Автор")
        + snippet("/audiobooks/test-audio", "Тест", "Автор", "Чтец")
        + snippet("/audio/test", "Тест", "Автор", "Виртуальный рассказчик")
        + snippet("/@user", "Человек")
    )
    cards = parse_search(html)
    assert [r.kind for r in cards] == ["text", "audio", "virtual"]
    assert cards[1].author == "Автор" and cards[1].narrator == "Чтец"


def test_jsonld_requires_matching_card_and_marks_virtual():
    template = """<script type="application/ld+json">{"@type":"Audiobook","url":"https://books.yandex.ru/audiobooks/test","name":"Тест","author":[{"name":"Автор"}],"readBy":[{"name":"Чтец"}],"duration":"PT3H4M","publisher":[{"name":"Издатель"}]}</script>"""
    card = parse_detail(template, BASE + "/audiobooks/test")
    assert card.kind == "audio" and card.narrator == "Чтец" and card.duration == "PT3H4M"
    assert parse_detail(template, BASE + "/audiobooks/other") is None
    assert (
        parse_detail(
            template.replace("Чтец", "Виртуальный рассказчик"), BASE + "/audiobooks/test"
        ).kind
        == "virtual"
    )
    assert "3 ч 4 мин" in groups.format_card(card, full=True)


def mock_message(cid=-10042, user_id=7):
    return SimpleNamespace(
        chat=SimpleNamespace(id=cid),
        from_user=SimpleNamespace(id=user_id, is_bot=False),
        sender_chat=None,
        reply_to_message=None,
        answer=AsyncMock(),
        bot=None,
    )


def test_unknown_group_and_user_do_not_search(tmp_path):
    db = Database(str(tmp_path / "db"))
    gate = GroupAccess(db)
    message = mock_message()
    command = SimpleNamespace(args="Тест")
    with (
        patch.object(groups, "gate", gate),
        patch.object(groups, "enabled", return_value=True),
        patch.object(groups, "is_allowed_user", return_value=True),
        patch.object(groups, "search", new_callable=AsyncMock) as fetch,
    ):
        asyncio.run(groups.book(message, command))
        fetch.assert_not_awaited()
        message.answer.assert_not_awaited()
    gate.request(-10042, 7)
    gate.approve(-10042, 1)
    with (
        patch.object(groups, "gate", gate),
        patch.object(groups, "enabled", return_value=True),
        patch.object(groups, "is_allowed_user", return_value=False),
        patch.object(groups, "search", new_callable=AsyncMock) as fetch,
    ):
        asyncio.run(groups.book(message, command))
        fetch.assert_not_awaited()
        message.answer.assert_not_awaited()
    db.close()


def test_approved_group_uses_public_search_only(tmp_path):
    db = Database(str(tmp_path / "db"))
    gate = GroupAccess(db)
    gate.request(-10042, 7)
    gate.approve(-10042, 1)
    msg = mock_message()
    cmd = SimpleNamespace(args="Тест")
    cards = [Card("Тест", "Автор", BASE + "/audiobooks/test", "audio", "Чтец")]
    with (
        patch.object(groups, "gate", gate),
        patch.object(groups, "enabled", return_value=True),
        patch.object(groups, "is_allowed_user", return_value=True),
        patch.object(groups, "last_request", {}),
        patch.object(groups, "search", new_callable=AsyncMock, return_value=cards) as fetch,
    ):
        asyncio.run(groups.book(msg, cmd))
        fetch.assert_awaited_once_with("Тест")
        msg.answer.assert_awaited_once()
        assert "Чтец" in msg.answer.call_args.args[0]
    db.close()


def test_revoke_during_search_discards_result(tmp_path):
    db = Database(str(tmp_path / "db"))
    gate = GroupAccess(db)
    gate.request(-10042, 7)
    gate.approve(-10042, 1)
    msg = mock_message()
    cmd = SimpleNamespace(args="Тест")

    async def revoke_and_return(_):
        gate.revoke(-10042)
        return [Card("Тест", "Автор", BASE + "/audiobooks/test", "audio", "Чтец")]

    with (
        patch.object(groups, "gate", gate),
        patch.object(groups, "enabled", return_value=True),
        patch.object(groups, "is_allowed_user", return_value=True),
        patch.object(groups, "last_request", {}),
        patch.object(groups, "search", side_effect=revoke_and_return),
    ):
        asyncio.run(groups.book(msg, cmd))
        msg.answer.assert_not_awaited()
    db.close()


def test_nonadmin_cannot_approve_pending_group(tmp_path):
    db = Database(str(tmp_path / "db"))
    gate = GroupAccess(db)
    gate.request(-10042, 7)
    msg = mock_message(cid=7, user_id=7)
    cmd = SimpleNamespace(args="-10042")
    with (
        patch.object(groups, "gate", gate),
        patch.object(groups, "enabled", return_value=True),
        patch.object(groups, "is_admin_user", return_value=False),
    ):
        asyncio.run(groups.approve_group(msg, cmd))
        assert gate.status(-10042) == "pending"
        msg.answer.assert_not_awaited()
    with (
        patch.object(groups, "gate", gate),
        patch.object(groups, "enabled", return_value=True),
        patch.object(groups, "is_admin_user", return_value=True),
    ):
        asyncio.run(groups.approve_group(msg, cmd))
        assert gate.status(-10042) == "approved"
        msg.answer.assert_awaited_once()
    db.close()


def test_request_group_without_configured_admin(tmp_path):
    from bot.utils.access import parse_user_ids

    # Omitted env variable is the empty string in Settings; None is accepted too.
    assert parse_user_ids(None) == set()
    assert parse_user_ids("") == set()
    db = Database(str(tmp_path / "db"))
    gate = GroupAccess(db)
    for cid, value in [(-10042, ""), (-10043, None)]:
        msg = mock_message(cid)
        msg.bot = SimpleNamespace(send_message=AsyncMock())
        with (
            patch.object(groups, "gate", gate),
            patch.object(groups, "enabled", return_value=True),
            patch.object(groups, "settings", SimpleNamespace(bot_admin_id=value)),
            patch.object(groups, "is_allowed_user", return_value=True),
            patch.object(groups, "group_admin", new_callable=AsyncMock, return_value=True),
        ):
            asyncio.run(groups.request_group(msg))
            assert gate.status(cid) == "pending"
            msg.bot.send_message.assert_not_awaited()
            assert str(cid) in msg.answer.call_args.args[0]
            assert "одобрения" in msg.answer.call_args.args[0]
    db.close()


def test_request_group_cooldown_skips_telegram_role_check(tmp_path):
    db = Database(str(tmp_path / "db"))
    gate = GroupAccess(db)
    msg = mock_message(-10050)
    msg.bot = SimpleNamespace(send_message=AsyncMock())
    clock = [20.0]
    with (
        patch.object(groups, "time", SimpleNamespace(monotonic=lambda: clock[0])),
        patch.object(groups, "gate", gate),
        patch.object(groups, "enabled", return_value=True),
        patch.object(groups, "settings", SimpleNamespace(bot_admin_id="")),
        patch.object(groups, "is_allowed_user", return_value=True),
        patch.object(groups, "group_admin", new_callable=AsyncMock, return_value=True) as role,
    ):
        asyncio.run(groups.request_group(msg))
        assert role.await_count == 1
        assert gate.status(-10050) == "pending"
        # Repeats inside the 30 s window must not spend another get_chat_member.
        msg.answer.reset_mock()
        for _ in range(3):
            clock[0] += 9
            asyncio.run(groups.request_group(msg))
        assert role.await_count == 1
        msg.answer.assert_not_awaited()
        clock[0] += 3
        asyncio.run(groups.request_group(msg))
        assert role.await_count == 2
    db.close()


def test_disabled_mode_does_not_create_group_table(tmp_path):
    db = Database(str(tmp_path / "db"))
    with (
        patch.object(groups, "settings", SimpleNamespace(enable_approved_groups=False)),
        patch.object(groups, "gate", None),
    ):
        groups.configure_groups(db)
        assert not groups.enabled()
        assert db.fetch_one("SELECT name FROM sqlite_master WHERE name='approved_groups'") is None
    db.close()


def test_restricted_membership_revokes_access(tmp_path):
    from aiogram.enums import ChatMemberStatus

    db = Database(str(tmp_path / "db"))
    gate = GroupAccess(db)
    gate.request(-10042, 7)
    gate.approve(-10042, 1)
    event = SimpleNamespace(
        chat=SimpleNamespace(id=-10042),
        new_chat_member=SimpleNamespace(status=ChatMemberStatus.RESTRICTED),
    )
    with patch.object(groups, "gate", gate), patch.object(groups, "enabled", return_value=True):
        asyncio.run(groups.on_bot_membership(event))
        assert gate.status(-10042) == "revoked"
    db.close()


def test_duration_and_description_formatting():
    assert groups.display_duration("PT1M30S") == "1 мин 30 с"
    assert groups.display_duration("PT1H0M30S") == "1 ч 30 с"
    assert groups.display_duration("PT0S") == "0 с"
    card = Card("Тест", "Автор", BASE + "/books/test", "text", description="  короткое   описание ")
    assert "короткое описание\n" in groups.format_card(card, full=True)
    assert "описание…" not in groups.format_card(card, full=True)


def test_catalogue_http_403_429_fail_closed_and_notify(tmp_path):
    from unittest.mock import MagicMock

    from bot.services import public_catalog

    db = Database(str(tmp_path / "db"))
    gate = GroupAccess(db)
    gate.request(-10042, 7)
    gate.approve(-10042, 1)
    for status in (403, 429):
        msg = mock_message()
        session_context = MagicMock()
        session = MagicMock()
        session_context.__aenter__.return_value = session
        response = session.get.return_value.__aenter__.return_value
        response.status = status
        response.headers = {"Content-Type": "text/html"}
        with (
            patch.object(
                public_catalog.aiohttp, "ClientSession", return_value=session_context
            ) as client,
            patch.object(public_catalog, "_cache", {}),
            patch.object(groups, "gate", gate),
            patch.object(groups, "enabled", return_value=True),
            patch.object(groups, "is_allowed_user", return_value=True),
            patch.object(groups, "last_request", {}),
            patch.object(groups, "last_chat_request", {}),
        ):
            asyncio.run(groups.book(msg, SimpleNamespace(args="Тест")))
            msg.answer.assert_awaited_once()
            assert "недоступен" in msg.answer.call_args.args[0]
            assert client.call_args.kwargs["trust_env"] is False
            assert session.get.call_args.kwargs["allow_redirects"] is False
    db.close()


def test_revoked_during_failed_request_suppresses_reply(tmp_path):
    from bot.services.public_catalog import CatalogueUnavailable

    db = Database(str(tmp_path / "db"))
    gate = GroupAccess(db)
    gate.request(-10042, 7)
    gate.approve(-10042, 1)
    msg = mock_message()

    async def revoke_and_fail(_):
        gate.revoke(-10042)
        raise CatalogueUnavailable("429")

    with (
        patch.object(groups, "gate", gate),
        patch.object(groups, "enabled", return_value=True),
        patch.object(groups, "is_allowed_user", return_value=True),
        patch.object(groups, "last_request", {}),
        patch.object(groups, "search", side_effect=revoke_and_fail),
    ):
        asyncio.run(groups.book(msg, SimpleNamespace(args="Тест")))
        msg.answer.assert_not_awaited()
    db.close()


def test_rate_limit_evicts_least_recently_used_not_first_inserted(tmp_path):
    db = Database(str(tmp_path / "db"))
    gate = GroupAccess(db)
    gate.request(-10042, 7)
    gate.approve(-10042, 1)
    cmd = SimpleNamespace(args="Тест")
    gate.request(-10043, 7)
    gate.approve(-10043, 1)
    recent = dict.fromkeys(range(1, 501), 10.0)
    with (
        patch.object(groups, "gate", gate),
        patch.object(groups, "enabled", return_value=True),
        patch.object(groups, "is_allowed_user", return_value=True),
        patch.object(groups, "last_request", recent),
        patch.object(groups, "time", SimpleNamespace(monotonic=lambda: 20.0)),
        patch.object(groups, "search", new_callable=AsyncMock, return_value=[]),
    ):
        asyncio.run(groups.book(mock_message(user_id=1), cmd))
        asyncio.run(groups.book(mock_message(cid=-10043, user_id=501), cmd))
    assert 1 in recent
    assert 2 not in recent
    assert len(recent) == 500
    db.close()


def test_revoked_during_missing_detail_suppresses_reply(tmp_path):
    db = Database(str(tmp_path / "db"))
    gate = GroupAccess(db)
    gate.request(-10042, 7)
    gate.approve(-10042, 1)
    msg = mock_message()

    async def revoke_and_return(_):
        gate.revoke(-10042)

    with (
        patch.object(groups, "gate", gate),
        patch.object(groups, "enabled", return_value=True),
        patch.object(groups, "is_allowed_user", return_value=True),
        patch.object(groups, "last_request", {}),
        patch.object(groups, "detail", side_effect=revoke_and_return),
    ):
        asyncio.run(groups.book(msg, SimpleNamespace(args=BASE + "/audiobooks/test")))
        msg.answer.assert_not_awaited()
    db.close()


def test_pending_groups_admin_pagination(tmp_path):
    db = Database(str(tmp_path / "db"))
    gate = GroupAccess(db)
    for cid in range(-10026, -10000):
        assert gate.request(cid, 7)
    gate.request(-10000, 7)
    gate.approve(-10000, 1)
    gate.request(-10027, 7)
    gate.revoke(-10027)
    message = mock_message(cid=99, user_id=99)
    with (
        patch.object(groups, "gate", gate),
        patch.object(groups, "enabled", return_value=True),
        patch.object(groups, "is_admin_user", return_value=False),
    ):
        asyncio.run(groups.pending_groups(message, SimpleNamespace(args=None)))
        message.answer.assert_not_awaited()
    with (
        patch.object(groups, "gate", gate),
        patch.object(groups, "enabled", return_value=True),
        patch.object(groups, "is_admin_user", return_value=True),
    ):
        asyncio.run(groups.pending_groups(message, SimpleNamespace(args=None)))
        response = message.answer.call_args.args[0]
        assert "-10001" in response
        assert "/pending_groups -10025" in response
        assert "-10026" not in response
        assert "-10000" not in response
        message.answer.reset_mock()
        asyncio.run(groups.pending_groups(message, SimpleNamespace(args="-10025")))
        response = message.answer.call_args.args[0]
        assert "-10026" in response
        assert "-10027" not in response
    db.close()


def test_private_group_commands_through_dispatcher():
    from aiogram.types import Message, Update

    from bot.setup import setup_bot

    async def run():
        with (
            patch("bot.setup.settings", SimpleNamespace(bot_token=FAKE_TOKEN)),
            patch.object(groups, "enabled", return_value=False),
            patch.object(groups, "is_allowed_user", return_value=True),
            patch.object(groups, "detail", new_callable=AsyncMock) as detail,
            patch.object(Message, "answer", new_callable=AsyncMock) as answer,
        ):
            bot, dispatcher = setup_bot()
            try:
                for update_id, text in enumerate(
                    ("/book " + BASE + "/audiobooks/test", "/request_group"), 1
                ):
                    update = Update.model_validate(
                        {
                            "update_id": update_id,
                            "message": {
                                "message_id": update_id,
                                "date": 1700000000,
                                "chat": {"id": 7, "type": "private"},
                                "from": {"id": 7, "is_bot": False, "first_name": "Test"},
                                "text": text,
                            },
                        }
                    )
                    await dispatcher.feed_update(bot, update)
                    assert "ENABLE_APPROVED_GROUPS" in answer.call_args.args[0]
                assert answer.await_count == 2
                detail.assert_not_awaited()
            finally:
                await bot.session.close()

    asyncio.run(run())


def test_chat_rate_limit_blocks_distinct_users(tmp_path):
    db = Database(str(tmp_path / "db"))
    gate = GroupAccess(db)
    gate.request(-10042, 7)
    gate.approve(-10042, 1)
    t = [20.0]
    with (
        patch.object(groups, "gate", gate),
        patch.object(groups, "enabled", return_value=True),
        patch.object(groups, "is_allowed_user", return_value=True),
        patch.object(groups, "last_request", {}),
        patch.object(groups, "time", SimpleNamespace(monotonic=lambda: t[0])),
        patch.object(groups, "search", new_callable=AsyncMock, return_value=[]) as search,
    ):
        first = mock_message(user_id=7)
        second = mock_message(user_id=8)
        cmd = SimpleNamespace(args="Тест")
        asyncio.run(groups.book(first, cmd))
        asyncio.run(groups.book(second, cmd))
        second.answer.assert_not_awaited()
        assert search.await_count == 1
        t[0] += 3
        asyncio.run(groups.book(second, cmd))
        assert search.await_count == 2
        t[0] += 3
        asyncio.run(groups.book(second, cmd))
        assert search.await_count == 2
    db.close()


def test_detail_visible_virtual_and_optional_info_fields():
    html = """<script type="application/ld+json">
    {"@type":"Audiobook","url":"https://books.yandex.ru/audiobooks/test",
    "name":"Тест","readBy":[{"name":"Иван Иванов"}]}
    </script>
    <div data-test-id="CONTENT_INFO_ITEM"><span>Чтец:</span><span>Виртуальный</span><span>рассказчик</span></div>
    <div data-test-id="CONTENT_INFO_ITEM"><span>Переводчик:</span><span>Тест Тестов</span></div>
    <div data-test-id="CONTENT_INFO_ITEM"><span>Правообладатель:</span><span>Издатель</span></div>
    <div data-test-id="CONTENT_INFO_ITEM"><span>Год первого издания:</span><span>1999</span></div>
    <div data-test-id="CONTENT_INFO_ITEM"><span>ISBN:</span><span>9780000000000</span></div>
    <div data-test-id="CONTENT_INFO_ITEM"><span>Бумажных страниц:</span><span>250</span></div>"""
    card = parse_detail(html, BASE + "/audiobooks/test")
    assert card.kind == "virtual"
    assert card.translator == "Тест Тестов"
    assert card.rights_holder == "Издатель"
    assert card.first_publication_year == "1999"
    assert card.isbn == "9780000000000"
    assert card.pages == "250"
    # Hidden script text must not be interpreted as a visible badge.
    hidden = (
        html.replace("Виртуальный</span><span>рассказчик", "Иван Иванов")
        + "<script>Виртуальный рассказчик</script>"
    )
    assert parse_detail(hidden, BASE + "/audiobooks/test").kind == "audio"


def test_invalid_search_queries_are_not_forwarded():
    from bot.services import public_catalog

    with patch.object(public_catalog, "fetch_public", new_callable=AsyncMock) as fetch:
        for query in (
            "ftp://example.com/book",
            "ISBN 9781234567890",
            "Автор\nприватное",
            "www@example.com",
        ):
            assert asyncio.run(public_catalog.search(query)) == []
        fetch.assert_not_awaited()


def test_description_length_and_unknown_type():
    import json

    card_data = {
        "@type": "Book",
        "url": BASE + "/books/test",
        "name": "Тест",
        "description": "а" * 1001,
    }
    html = '<script type="application/ld+json">' + json.dumps(card_data) + "</script>"
    card = parse_detail(html, BASE + "/books/test")
    assert card.description.endswith("…")
    assert "…" in groups.format_card(card, full=True)
    unknown = Card("Тест", "Автор", BASE + "/books/test", "unknown")
    assert "Тип не подтверждён" in groups.format_card(unknown)


def test_private_hint_denies_unknown_user():
    from bot.i18n import helpers as i18n_helpers

    msg = mock_message(cid=7, user_id=7)
    with (
        patch.object(groups, "enabled", return_value=True),
        patch.object(groups, "is_allowed_user", return_value=False),
        patch.object(i18n_helpers, "database", None),
    ):
        asyncio.run(groups.group_command_hint(msg))
        assert "not allowed" in msg.answer.call_args.args[0].lower()


def test_description_excerpt_truncates_by_words():
    card = Card(
        "Тест",
        "Автор",
        BASE + "/books/test",
        "text",
        description=" ".join(["слово"] * 20),
    )
    text = groups.format_card(card, full=True)
    assert "слово…" in text
    assert text.count("слово") == 16


def test_setup_bot_accepts_dummy_token():
    from aiogram import Dispatcher

    from bot.setup import setup_bot

    async def run():
        # Routers are module-level singletons, so a second include_router() would
        # raise; only the Bot token construction is under test here.
        with (
            patch("bot.setup.settings", SimpleNamespace(bot_token=FAKE_TOKEN)),
            patch.object(Dispatcher, "include_router"),
        ):
            bot, dispatcher = setup_bot()
            try:
                assert bot.token == FAKE_TOKEN
                assert isinstance(dispatcher, Dispatcher)
            finally:
                await bot.session.close()

    asyncio.run(run())


def test_execute_write_commits_and_rolls_back(tmp_path):
    import sqlite3

    db = Database(str(tmp_path / "db"))
    # DDL has no affected rows: sqlite3 reports -1, so only the insert counts.
    db.execute_write("CREATE TABLE t(x INTEGER PRIMARY KEY)")
    assert db.execute_write("INSERT INTO t(x) VALUES (1)") == 1
    with pytest.raises(sqlite3.IntegrityError):
        db.execute_write("INSERT INTO t(x) VALUES (1)")
    assert db.fetch_one("SELECT COUNT(*) FROM t")[0] == 1
    # A separate connection sees only committed data: the successful insert is
    # durable and the failed one was rolled back, not left pending.
    other = sqlite3.connect(str(tmp_path / "db"), timeout=30)
    try:
        assert other.execute("SELECT x FROM t").fetchall() == [(1,)]
    finally:
        other.close()
    db.close()


def test_comicbook_cards_supported_like_other_public_cards():
    url = BASE + "/comicbooks/test-comic"
    assert official_card(url + "?utm_source=x") == url
    assert classify(url, "") == "text"
    # Comics are not treated as virtual narration and not as audio.
    assert classify(url, "Виртуальный рассказчик") == "text"


def test_book_comicbook_link_goes_to_detail_not_search(tmp_path):
    db = Database(str(tmp_path / "db"))
    gate = GroupAccess(db)
    gate.request(-10042, 7)
    gate.approve(-10042, 1)
    msg = mock_message()
    comic = BASE + "/comicbooks/test-comic"
    card = Card("Комикс", "Автор", comic, "text")
    with (
        patch.object(groups, "gate", gate),
        patch.object(groups, "enabled", return_value=True),
        patch.object(groups, "is_allowed_user", return_value=True),
        patch.object(groups, "last_request", {}),
        patch.object(groups, "detail", new_callable=AsyncMock, return_value=card) as detail,
        patch.object(groups, "search", new_callable=AsyncMock) as fetch,
    ):
        asyncio.run(groups.book(msg, SimpleNamespace(args=comic)))
        detail.assert_awaited_once_with(comic)
        fetch.assert_not_awaited()
        assert "Текстовая книга" in msg.answer.call_args.args[0]
    db.close()


def test_fetch_public_semaphore_is_bound_to_current_loop():
    from bot.services import public_catalog

    async def run(label):
        sem = public_catalog._semaphore()
        assert public_catalog._semaphore() is sem

    asyncio.run(run("first"))
    first = public_catalog._sem
    # A new asyncio.run() creates a new loop; the semaphore must be recreated,
    # otherwise two concurrent requests raise RuntimeError.
    asyncio.run(run("second"))
    assert public_catalog._sem is not None
    assert public_catalog._sem[0] is not first[0]


def test_membership_revokes_existing_approval_while_mode_is_disabled(tmp_path):
    """Approve -> disable -> LEFT -> enable must not resurrect the approval."""
    from aiogram.enums import ChatMemberStatus

    db = Database(str(tmp_path / "db"))
    gate = GroupAccess(db)
    gate.request(-10042, 7)
    gate.approve(-10042, 1)
    # Mode off: the table already exists, so revocation must still be applied.
    with (
        patch.object(groups, "settings", SimpleNamespace(enable_approved_groups=False)),
        patch.object(groups, "gate", gate),
    ):
        groups.configure_groups(db)
        assert not groups.enabled()
        assert groups.gate.available
        asyncio.run(
            groups.on_bot_membership(
                SimpleNamespace(
                    chat=SimpleNamespace(id=-10042),
                    old_chat_member=SimpleNamespace(status=ChatMemberStatus.MEMBER),
                    new_chat_member=SimpleNamespace(status=ChatMemberStatus.LEFT),
                )
            )
        )
        assert gate.status(-10042) == "revoked"
    with (
        patch.object(groups, "settings", SimpleNamespace(enable_approved_groups=True)),
        patch.object(groups, "gate", gate),
    ):
        groups.configure_groups(db)
        assert groups.enabled()
    assert gate.status(-10042) == "revoked"
    assert not gate.approve(-10042, 1)
    assert gate.request(-10042, 7)
    db.close()


def test_disabled_mode_ignores_events_without_table(tmp_path):
    """No approval table on a first run: events must not create it or crash."""
    from aiogram.enums import ChatMemberStatus

    db = Database(str(tmp_path / "db"))
    with patch.object(groups, "settings", SimpleNamespace(enable_approved_groups=False)):
        groups.configure_groups(db)
        assert not groups.enabled()
        assert not groups.gate.available
        asyncio.run(
            groups.on_bot_membership(
                SimpleNamespace(
                    chat=SimpleNamespace(id=-10042),
                    old_chat_member=SimpleNamespace(status=ChatMemberStatus.MEMBER),
                    new_chat_member=SimpleNamespace(status=ChatMemberStatus.LEFT),
                )
            )
        )
    assert db.fetch_one("SELECT name FROM sqlite_master WHERE name='approved_groups'") is None
    db.close()


def test_lost_left_event_requires_new_approval_on_next_add(tmp_path):
    """A missed LEFT/KICKED event must not keep the approval after re-adding."""
    from aiogram.enums import ChatMemberStatus

    db = Database(str(tmp_path / "db"))
    gate = GroupAccess(db)
    gate.request(-10042, 7)
    gate.approve(-10042, 1)
    with patch.object(groups, "gate", gate), patch.object(groups, "enabled", return_value=True):
        # Missed removal: Telegram reports the add with an unknown previous state.
        asyncio.run(
            groups.on_bot_membership(
                SimpleNamespace(
                    chat=SimpleNamespace(id=-10042),
                    old_chat_member=SimpleNamespace(status=ChatMemberStatus.LEFT),
                    new_chat_member=SimpleNamespace(status=ChatMemberStatus.MEMBER),
                )
            )
        )
        assert gate.status(-10042) == "revoked"
        # A plain status change inside the group is not a re-add.
        gate.request(-10042, 7)
        gate.approve(-10042, 1)
        asyncio.run(
            groups.on_bot_membership(
                SimpleNamespace(
                    chat=SimpleNamespace(id=-10042),
                    old_chat_member=SimpleNamespace(status=ChatMemberStatus.MEMBER),
                    new_chat_member=SimpleNamespace(status=ChatMemberStatus.ADMINISTRATOR),
                )
            )
        )
        assert gate.status(-10042) == "approved"
    db.close()


def test_jsonld_type_list_and_unknown_types_do_not_crash():
    import json

    def doc(value):
        return (
            '<script type="application/ld+json">'
            + json.dumps(
                {
                    "@type": value,
                    "url": BASE + "/audiobooks/test",
                    "name": "Тест",
                    "readBy": [{"name": "Чтец"}],
                }
            )
            + "</script>"
        )

    for value in (["Book", "Audiobook"], ["Audiobook"], "Audiobook"):
        card = parse_detail(doc(value), BASE + "/audiobooks/test")
        assert card is not None and card.narrator == "Чтец"
    assert parse_detail(doc(["WebPage", 42, None]), BASE + "/audiobooks/test") is None
    assert parse_detail(doc(123), BASE + "/audiobooks/test") is None
    assert parse_detail(doc([]), BASE + "/audiobooks/test") is None


def test_visible_narrator_is_used_when_jsonld_has_no_read_by():
    html = """<script type="application/ld+json">
    {"@type":"Audiobook","url":"https://books.yandex.ru/audiobooks/test","name":"Тест"}
    </script>
    <div data-test-id="CONTENT_INFO_ITEM"><span>Чтец:</span><span>Алексей Багдасаров</span></div>"""
    card = parse_detail(html, BASE + "/audiobooks/test")
    assert card.narrator == "Алексей Багдасаров" and card.kind == "audio"
    assert "Чтец: Алексей Багдасаров" in groups.format_card(card, full=True)
    # Virtual narration still wins over the visible field.
    virtual = html.replace(
        "<span>Алексей Багдасаров</span>",
        "<span>Виртуальный</span><span>рассказчик</span>",
    )
    assert parse_detail(virtual, BASE + "/audiobooks/test").kind == "virtual"
    # JSON-LD readBy keeps priority over the visible field.
    preferred = html.replace('"name":"Тест"', '"name":"Тест","readBy":[{"name":"Иван Иванов"}]')
    assert parse_detail(preferred, BASE + "/audiobooks/test").narrator == "Иван Иванов"
