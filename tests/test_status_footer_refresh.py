import asyncio
import json

import pytest
from telegram.error import TelegramError

from bot import keyboards as kb
from bot.db import Database
from bot.errors import ApiError
from bot.messages import format_conversation_view, format_status_lines
from bot.refresh import (
    LIST_STATUS_INTERVAL_SECONDS,
    LIST_STATUS_KEY_PREFIX,
    REFRESH_INTERVAL_SECONDS,
    ConversationListStatusService,
    ConversationListStatusWorker,
)

OWNER_ID = 7
CHAT_ID = 7
MESSAGE_ID = 100


class FakeClient:
    def __init__(self, conversations):
        self.conversations = conversations
        self.calls = 0

    async def get_conversations(self, ids):
        self.calls += 1
        wanted = set(ids)
        return [c for c in self.conversations if c.get("id") in wanted]


class FakeBot:
    def __init__(self):
        self.edits = []

    async def edit_message_text(self, **kwargs):
        self.edits.append(kwargs)


class FailingClient(FakeClient):
    async def get_conversations(self, ids):
        self.calls += 1
        raise ApiError("temporary", 503)


class RaisingBot(FakeBot):
    def __init__(self, error):
        super().__init__()
        self.error = error

    async def edit_message_text(self, **kwargs):
        self.edits.append(kwargs)
        raise self.error


@pytest.fixture
def db(tmp_path):
    database = Database(str(tmp_path / "status.sqlite3"))
    yield database
    database.close()


def _stored_key():
    return f"{LIST_STATUS_KEY_PREFIX}{OWNER_ID}"


def _record(service, items):
    base = "آخر الشاتات (صفحة 1):"
    text = base
    block = format_status_lines(items)
    if block:
        text += "\n\nالحالات:\n" + block
    markup = kb.conversations_menu(items, 0, False)
    service.record_view(
        telegram_id=OWNER_ID,
        chat_id=CHAT_ID,
        message_id=MESSAGE_ID,
        base_text=base,
        items=items,
        page=0,
        has_more=False,
        text=text,
        markup=markup,
    )
    return text, markup


def test_collect_status_changes_preserves_order_without_side_effects(db, monkeypatch):
    client = FakeClient(
        [
            {"id": "c2", "title": "شات 2", "execution_status": "finished"},
            {"id": "c1", "title": "شات 1", "execution_status": "finished"},
        ]
    )
    bot = FakeBot()
    service = ConversationListStatusService(client, db, bot, owner_id=OWNER_ID)
    items = [
        {"id": "c1", "title": "شات 1", "execution_status": "running"},
        {"id": "c2", "title": "شات 2", "execution_status": "running"},
    ]
    _record(service, items)
    before = db.get_setting(_stored_key())
    writes = []
    original_set_setting = db.set_setting

    def set_setting(*args, **kwargs):
        writes.append((args, kwargs))
        return original_set_setting(*args, **kwargs)

    monkeypatch.setattr(db, "set_setting", set_setting)

    collected = asyncio.run(service._collect_status_changes())

    assert collected is not None
    _payload, collected_items, statuses = collected
    assert [item["id"] for item in collected_items] == ["c1", "c2"]
    assert list(statuses.items()) == [("c1", "finished"), ("c2", "finished")]
    assert writes == []
    assert db.get_setting(_stored_key()) == before
    assert bot.edits == []


def test_collect_status_changes_returns_none_without_side_effects(db):
    client = FakeClient(
        [{"id": "c1", "title": "شات", "execution_status": "running"}]
    )
    bot = FakeBot()
    service = ConversationListStatusService(client, db, bot, owner_id=OWNER_ID)
    _record(service, [{"id": "c1", "title": "شات", "execution_status": "running"}])
    before = db.get_setting(_stored_key())

    assert asyncio.run(service._collect_status_changes()) is None
    assert db.get_setting(_stored_key()) == before
    assert bot.edits == []


def test_list_status_footer_updates_every_three_seconds(db):
    client = FakeClient(
        [{"id": "c1", "title": "شات", "execution_status": "running"}]
    )
    bot = FakeBot()
    service = ConversationListStatusService(client, db, bot, owner_id=OWNER_ID)
    items = [{"id": "c1", "title": "شات", "execution_status": "running"}]
    _record(service, items)

    assert REFRESH_INTERVAL_SECONDS == 3
    assert LIST_STATUS_INTERVAL_SECONDS == 3
    worker = ConversationListStatusWorker(service)
    assert worker._idle_delay() == 3

    client.conversations[0]["execution_status"] = "finished"
    assert asyncio.run(service.refresh()) is True
    assert bot.edits[-1]["text"].rstrip().endswith("• شات: منتهي بنجاح ✅️")


def test_list_status_keeps_last_known_status_when_update_is_missing(db):
    client = FakeClient(
        [{"id": "c1", "title": "شات", "execution_status": "running"}]
    )
    bot = FakeBot()
    service = ConversationListStatusService(client, db, bot, owner_id=OWNER_ID)
    items = [{"id": "c1", "title": "شات", "execution_status": "running"}]
    _record(service, items)

    client.conversations[0].pop("execution_status")
    before = len(bot.edits)
    assert asyncio.run(service.refresh()) is False
    assert len(bot.edits) == before
    assert service.has_target() is True


def test_list_status_target_is_cleared_when_message_is_reused(db):
    client = FakeClient([{"id": "c1", "title": "شات", "execution_status": "running"}])
    service = ConversationListStatusService(client, db, FakeBot(), owner_id=OWNER_ID)
    _record(service, [{"id": "c1", "title": "شات", "execution_status": "running"}])

    assert service.has_target() is True
    assert service.invalidate_message(chat_id=CHAT_ID, message_id=MESSAGE_ID + 1) is False
    assert service.has_target() is True
    assert service.invalidate_message(chat_id=CHAT_ID, message_id=MESSAGE_ID) is True
    assert service.has_target() is False


@pytest.mark.parametrize(
    "raw",
    [
        "{not-json",
        "[]",
        '{"items": {}}',
    ],
)
def test_list_status_ignores_invalid_persisted_payloads(db, raw):
    client = FakeClient([])
    service = ConversationListStatusService(client, db, FakeBot(), owner_id=OWNER_ID)
    db.set_setting(_stored_key(), raw)

    assert service.has_target() is False
    assert asyncio.run(service.refresh()) is False
    assert client.calls == 0


def test_list_status_record_view_rejects_invalid_ids_without_clobbering(db):
    service = ConversationListStatusService(FakeClient([]), db, FakeBot(), owner_id=OWNER_ID)
    _record(service, [{"id": "c1", "title": "شات", "execution_status": "running"}])
    before = db.get_setting(_stored_key())

    service.record_view(
        telegram_id=0,
        chat_id=CHAT_ID,
        message_id=MESSAGE_ID,
        base_text="bad",
        items=[{"id": "c2", "title": "بديل"}],
        page=0,
        has_more=False,
        text="bad",
        markup=kb.conversations_menu([], 0, False),
    )

    assert db.get_setting(_stored_key()) == before
    assert service.has_target() is True


def test_list_status_record_view_skips_invalid_items_and_defaults_title(db):
    service = ConversationListStatusService(FakeClient([]), db, FakeBot(), owner_id=OWNER_ID)
    _record(
        service,
        [
            {"id": "c1"},
            {"id": "c2", "title": None, "execution_status": "running"},
            {"id": ""},
            {"title": "بدون معرّف"},
        ],
    )

    payload = json.loads(db.get_setting(_stored_key()))
    assert payload["items"] == [
        {"id": "c1", "title": "بدون عنوان"},
        {"id": "c2", "title": "بدون عنوان"},
    ]
    assert payload["statuses"] == {"c2": "running"}


def test_list_status_record_view_clears_target_when_no_valid_items(db):
    service = ConversationListStatusService(FakeClient([]), db, FakeBot(), owner_id=OWNER_ID)
    _record(service, [{"id": "c1", "title": "شات", "execution_status": "running"}])

    service.record_view(
        telegram_id=OWNER_ID,
        chat_id=CHAT_ID,
        message_id=MESSAGE_ID,
        base_text="قائمة",
        items=[{"id": ""}, {"title": "بدون معرّف"}],
        page=0,
        has_more=False,
        text="قائمة",
        markup=kb.conversations_menu([], 0, False),
    )

    assert service.has_target() is False


def test_list_status_refresh_handles_missing_target_and_api_error(db):
    client = FakeClient([])
    service = ConversationListStatusService(client, db, FakeBot(), owner_id=OWNER_ID)
    assert asyncio.run(service.refresh()) is False
    assert client.calls == 0

    failing = FailingClient([])
    service = ConversationListStatusService(failing, db, FakeBot(), owner_id=OWNER_ID)
    _record(service, [{"id": "c1", "title": "شات", "execution_status": "running"}])
    assert asyncio.run(service.refresh()) is False
    assert failing.calls == 1
    assert service.has_target() is True


def test_list_status_refresh_handles_empty_ids_and_missing_conversation(db):
    client = FakeClient([])
    service = ConversationListStatusService(client, db, FakeBot(), owner_id=OWNER_ID)
    db.set_setting(_stored_key(), json.dumps({"items": []}))
    assert service.has_target() is True
    assert asyncio.run(service.refresh()) is False
    assert client.calls == 0

    _record(service, [{"id": "c1", "title": "شات", "execution_status": "running"}])
    assert asyncio.run(service.refresh()) is False
    assert client.calls == 1
    assert service.has_target() is True


@pytest.mark.parametrize(
    ("error", "target_survives"),
    [
        (TelegramError("message is not modified"), True),
        (TelegramError("message to edit not found"), False),
        (TelegramError("timed out"), True),
    ],
)
def test_list_status_edit_failures_are_classified(db, error, target_survives):
    client = FakeClient([{"id": "c1", "title": "شات", "execution_status": "running"}])
    bot = RaisingBot(error)
    service = ConversationListStatusService(client, db, bot, owner_id=OWNER_ID)
    _record(service, [{"id": "c1", "title": "شات", "execution_status": "running"}])

    client.conversations[0]["execution_status"] = "finished"
    assert asyncio.run(service.refresh()) is False
    assert len(bot.edits) == 1
    assert service.has_target() is target_survives


def test_list_status_worker_claims_only_with_target_and_processes_refresh(db):
    client = FakeClient([{"id": "c1", "title": "شات", "execution_status": "running"}])
    bot = FakeBot()
    service = ConversationListStatusService(client, db, bot, owner_id=OWNER_ID)
    worker = ConversationListStatusWorker(service)

    assert worker._claim() is None
    _record(service, [{"id": "c1", "title": "شات", "execution_status": "running"}])
    assert worker._claim() is not None

    client.conversations[0]["execution_status"] = "finished"
    asyncio.run(worker._process(None))
    assert len(bot.edits) == 1
    assert worker._is_retry_pending(None) is False
    assert worker._next_delay() == 3


def test_conversation_status_footer_is_last_even_with_reply():
    conv = {"title": "t", "selected_repository": "o/r", "execution_status": "running"}
    text, _ = format_conversation_view(conv, "برومت", "رد")
    assert text.rstrip().endswith("الحالة: شغال 🟢")
