"""OHB2-WATCH-WATCHER-SIDE-CAS regression tests.

WR-01: a submitted watch is replaced by a new prompt while the watcher is
awaiting the report or sending the previous report. WR-02: a re-watch during
the send keeps ``watch_seq`` (double-tap idempotency) but bumps the lifecycle
generation. In both cases the old watcher must not write to or remove the new
watch, while a delivery that already happened must still be recorded.

The tests use the real Database, Watcher, handler and outbox code with a
temporary SQLite database and fake clients. No network or production service.
"""
from __future__ import annotations

import asyncio
from datetime import datetime, timezone

from telegram.error import RetryAfter

import bot.handlers as h
from bot import outbox
from bot.db import COMPLETION_KIND_OUTBOX, OUTBOX_SENDING, Database
from bot.watcher import Watcher
from tests.test_handlers import DetailClient, _cb_update, _ctx_with

CID = "c1"
OWNER = 1
CHAT = 99


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


class _Client(DetailClient):
    def __init__(self):
        super().__init__({"id": CID, "title": "chat", "execution_status": "running"})
        self.report = "old report"
        self.on_reply_since = None

    async def get_reply_since(self, conversation_id, since):
        callback, self.on_reply_since = self.on_reply_since, None
        if callback is not None:
            await callback()
        return self.report

    async def get_last_reply(self, conversation_id):
        return self.report


class _Bot:
    def __init__(self):
        self.sent: list[str] = []
        self.on_send = None

    async def send_message(self, chat_id=None, text=None, **kwargs):
        callback, self.on_send = self.on_send, None
        if callback is not None:
            await callback()
        self.sent.append(text)

    async def send_document(self, chat_id=None, document=None, **kwargs):
        self.sent.append("DOC")


async def _new_prompt(db: Database, bot: _Bot, client: _Client) -> str:
    """Complete a real outbox item, then run the real completion path."""
    now = _now()
    outbox_id = db.add_outbox(CID, CHAT, "next prompt", now)
    db.set_outbox_status(outbox_id, OUTBOX_SENDING, now)
    assert db.complete_outbox_sent(
        outbox_id,
        now,
        chat_id=CHAT,
        conversation_id=CID,
        title="chat",
        last_state="running",
        submitted_at=now,
        notice_text="NEW WATCH",
    )
    client._conv["execution_status"] = "running"
    item = db.get_completion_pending(COMPLETION_KIND_OUTBOX, outbox_id)
    await outbox._complete_outbox(db, bot, item)
    watched = db.get_watched(CID)
    assert watched is not None
    return watched.watch_seq


def _seed_submitted(db: Database) -> None:
    db.add_watched(CID, "chat", chat_id=CHAT)
    db.set_last_state(CID, "running")
    db.mark_submitted(CID, _now())


def _reports(bot: _Bot) -> list[str]:
    return [text for text in bot.sent if "report" in text]


def _count_report(bot: _Bot, marker: str) -> int:
    return sum(marker in text for text in bot.sent)


# ---------------------------------------------------------------------------
# WR-01: new prompt lands while the watcher awaits get_reply_since
# ---------------------------------------------------------------------------
def test_wr01_new_prompt_during_get_reply_since_is_not_removed(tmp_path):
    db = Database(str(tmp_path / "wr01-fetch.sqlite3"))
    client = _Client()
    bot = _Bot()
    _seed_submitted(db)
    client._conv["execution_status"] = "finished"
    new_seq: dict[str, str] = {}

    async def during_fetch():
        new_seq["value"] = await _new_prompt(db, bot, client)

    client.on_reply_since = during_fetch
    watcher = Watcher(client, db, bot, chat_id=CHAT)

    asyncio.run(watcher.tick())

    watched = db.get_watched(CID)
    assert watched is not None, "old watcher removed the new lifecycle"
    assert watched.watch_seq == new_seq["value"]
    assert watched.report_state != "delivered", "old watcher marked the new lifecycle delivered"
    assert _count_report(bot, "old report") == 1
    assert _count_report(bot, "new report") == 0

    # The new prompt's own report must still be delivered exactly once.
    client._conv["execution_status"] = "finished"
    client.report = "new report"
    asyncio.run(watcher.tick())

    assert _count_report(bot, "old report") == 1
    assert _count_report(bot, "new report") == 1
    assert db.get_watched(CID) is None


# ---------------------------------------------------------------------------
# WR-01: new prompt lands while the watcher sends the previous report
# ---------------------------------------------------------------------------
def test_wr01_new_prompt_during_send_is_not_removed(tmp_path):
    db = Database(str(tmp_path / "wr01-send.sqlite3"))
    client = _Client()
    bot = _Bot()
    _seed_submitted(db)
    client._conv["execution_status"] = "finished"
    new_seq: dict[str, str] = {}

    async def during_send():
        new_seq["value"] = await _new_prompt(db, bot, client)

    bot.on_send = during_send
    watcher = Watcher(client, db, bot, chat_id=CHAT)

    asyncio.run(watcher.tick())

    watched = db.get_watched(CID)
    assert watched is not None, "old watcher removed the new lifecycle"
    assert watched.watch_seq == new_seq["value"]
    assert watched.report_state != "delivered", "old watcher marked the new lifecycle delivered"
    assert _count_report(bot, "old report") == 1
    assert _count_report(bot, "new report") == 0

    client._conv["execution_status"] = "finished"
    client.report = "new report"
    asyncio.run(watcher.tick())

    assert _count_report(bot, "old report") == 1
    assert _count_report(bot, "new report") == 1
    assert db.get_watched(CID) is None


# ---------------------------------------------------------------------------
# WR-02: double-tap re-watch during send keeps watch_seq but bumps generation
# ---------------------------------------------------------------------------
def test_wr02_rewatch_during_send_is_not_removed(tmp_path):
    client = _Client()
    ctx = _ctx_with(tmp_path, client)
    db = ctx.bot_data["db"]
    db.add_watched(CID, "chat", chat_id=CHAT)
    db.set_last_state(CID, "running")
    client._conv["execution_status"] = "finished"
    ctx.bot = _Bot()
    before = db.get_watched(CID)
    assert before is not None
    before_seq = before.watch_seq
    before_generation = db.get_watch_generation(CID)
    seen: dict[str, object] = {}

    async def during_send():
        client._conv["execution_status"] = "running"
        client.report = "new report"
        update = _cb_update(OWNER, f"watch:{CID}")
        update.update_id = 9_000_001
        await h.watch_conversation(update, ctx)
        after = db.get_watched(CID)
        seen["seq"] = after.watch_seq if after is not None else None
        seen["generation"] = db.get_watch_generation(CID)

    ctx.bot.on_send = during_send
    watcher = Watcher(client, db, ctx.bot, chat_id=CHAT)

    asyncio.run(watcher.tick())

    watched = db.get_watched(CID)
    assert watched is not None, "old watcher removed the re-watched lifecycle"
    assert watched.watch_seq == before_seq == seen["seq"]
    assert db.get_watch_generation(CID) == seen["generation"] > before_generation
    assert watched.report_state != "delivered", "old watcher marked the re-watched lifecycle delivered"
    assert _count_report(ctx.bot, "old report") == 1
    assert _count_report(ctx.bot, "new report") == 0

    client._conv["execution_status"] = "finished"
    asyncio.run(watcher.tick())

    assert _count_report(ctx.bot, "old report") == 1
    assert _count_report(ctx.bot, "new report") == 1
    assert db.get_watched(CID) is None


# ---------------------------------------------------------------------------
# Generation bump requirement for remove_watched_completing
# ---------------------------------------------------------------------------
def test_remove_watched_completing_bumps_generation(tmp_path):
    db = Database(str(tmp_path / "bump.sqlite3"))
    db.add_watched(CID, "chat", chat_id=CHAT)
    before = db.get_watch_generation(CID)

    assert db.remove_watched_completing(CID, "finished") is True

    assert db.get_watch_generation(CID) == before + 1


def test_retry_after_is_not_scheduled_on_stale_generation(tmp_path):
    db = Database(str(tmp_path / "retry.sqlite3"))
    db.add_watched(CID, "chat", chat_id=CHAT)
    stale = db.get_watched(CID)
    assert stale is not None
    db.add_watched(CID, "chat", new_lifecycle=False)  # double-tap bumps generation

    watcher = Watcher(_Client(), db, _Bot(), chat_id=CHAT)
    watcher._schedule_retry_after(stale, RetryAfter(30))

    assert db.get_retry_not_before(CID) is None


def test_owner_delivery_is_not_recorded_on_stale_generation(tmp_path):
    db = Database(str(tmp_path / "owner.sqlite3"))
    db.add_watched(CID, "chat", chat_id=CHAT)
    stale = db.get_watched(CID)
    assert stale is not None
    db.add_watched(CID, "chat", new_lifecycle=False)

    calls: list[tuple] = []

    def owner_hook(*args):
        calls.append(args)
        return False

    watcher = Watcher(_Client(), db, _Bot(), chat_id=CHAT)
    watcher.set_owner_delivery(owner_hook)

    assert watcher._persist_delivery(stale, "finished") is False
    assert len(calls) == 1
    assert calls[0][:2] == (CID, "finished")
    assert calls[0][3:] == (stale.watch_seq, stale.generation)


def test_pending_delivery_is_not_cleared_on_stale_generation(tmp_path):
    db = Database(str(tmp_path / "pending.sqlite3"))
    db.add_watched(CID, "chat", chat_id=CHAT)
    db.set_pending_delivery(CID, "finished")
    stale = db.get_watched(CID)
    assert stale is not None
    db.add_watched(CID, "chat", new_lifecycle=False)

    watcher = Watcher(_Client(), db, _Bot(), chat_id=CHAT)

    assert watcher._clear_pending_delivery(stale) is False
    current = db.get_watched(CID)
    assert current is not None
    assert current.pending_delivery_state == "finished"
