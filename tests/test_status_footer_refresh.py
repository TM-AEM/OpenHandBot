import asyncio

import pytest

from bot import keyboards as kb
from bot.db import Database
from bot.messages import format_conversation_view, format_status_lines
from bot.refresh import (
    LIST_STATUS_INTERVAL_SECONDS,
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


@pytest.fixture
def db(tmp_path):
    database = Database(str(tmp_path / "status.sqlite3"))
    yield database
    database.close()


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
    assert service.invalidate_message(chat_id=CHAT_ID, message_id=MESSAGE_ID) is True
    assert service.has_target() is False


def test_conversation_status_footer_is_last_even_with_reply():
    conv = {"title": "t", "selected_repository": "o/r", "execution_status": "running"}
    text, _ = format_conversation_view(conv, "برومت", "رد")
    assert text.rstrip().endswith("الحالة: شغال 🟢")
