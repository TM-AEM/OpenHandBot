"""Fresh full-bot audit regressions: cleanup, creation completion, lease ownership."""
from __future__ import annotations

import asyncio
from datetime import datetime, timedelta

from telegram.error import Forbidden

from bot import outbox
from bot.db import (
    CLEANUP_CONFIRMATION_HANDLED_INLINE,
    CLEANUP_FAILED,
    OUTBOX_SENT,
    Database,
)

CID = "conv-audit"
OWNER = 4242
TEXT = "برومت"
EXACT = "تم الإرسال بنجاح"


class FakeMessage:
    def __init__(self, message_id: int):
        self.message_id = message_id


class RecordingBot:
    def __init__(self, *, send_gate=None, delete_error=None):
        self.send_gate = send_gate
        self.delete_error = delete_error
        self.sent: list[tuple[int, str]] = []
        self.send_calls: list[tuple[int, str]] = []
        self.deleted: list[tuple[int, int]] = []
        self.next_message_id = 500

    async def send_message(self, chat_id=None, text=None, **kw):
        self.send_calls.append((chat_id, text))
        if self.send_gate is not None:
            await self.send_gate.wait()
        self.sent.append((chat_id, text))
        message = FakeMessage(self.next_message_id)
        self.next_message_id += 1
        return message

    async def delete_message(self, chat_id=None, message_id=None, **kw):
        if self.delete_error is not None:
            raise self.delete_error
        self.deleted.append((chat_id, message_id))


class NoSleep:
    async def __call__(self, _delay):
        return None


def _db(tmp_path):
    return Database(str(tmp_path / "audit.sqlite3"))


def _future(seconds: int = 30) -> str:
    return (datetime.fromisoformat(outbox.now_iso()) + timedelta(seconds=seconds)).isoformat()


def test_cleanup_forbidden_chat_not_found_is_not_success(tmp_path):
    db = _db(tmp_path)
    try:
        oid = db.add_outbox(CID, OWNER, TEXT, outbox.now_iso(), telegram_message_id=11)
        db.set_outbox_status(oid, OUTBOX_SENT, outbox.now_iso())
        assert db.begin_outbox_cleanup(
            oid,
            CLEANUP_CONFIRMATION_HANDLED_INLINE,
            outbox.now_iso(),
            delay_seconds=0,
            confirmation_already_deleted=True,
        )
        bot = RecordingBot(delete_error=Forbidden("chat not found"))
        asyncio.run(outbox._run_persisted_cleanup(db, bot, oid, sleep=NoSleep()))
        item = db.get_outbox(oid)
        assert item.cleanup_state == CLEANUP_FAILED
        assert item.cleanup_attempts == outbox.MAX_CLEANUP_ATTEMPTS
    finally:
        db.close()


def test_legacy_creation_notice_is_normalized(tmp_path):
    db = _db(tmp_path)
    try:
        db.add_completion_pending(
            outbox.COMPLETION_KIND_CREATION,
            7,
            OWNER,
            CID,
            outbox.now_iso(),
            title="شات",
            notice_text="اتبعت ✅",
        )
        item = db.get_completion_pending(outbox.COMPLETION_KIND_CREATION, 7)
        bot = RecordingBot()
        asyncio.run(outbox._complete_creation(db, bot, item))
        assert bot.sent == [(OWNER, EXACT)]
    finally:
        db.close()


def test_concurrent_creation_completion_sends_one_notice(tmp_path):
    db = _db(tmp_path)
    try:
        db.add_completion_pending(
            outbox.COMPLETION_KIND_CREATION,
            8,
            OWNER,
            CID,
            outbox.now_iso(),
            title="شات",
            notice_text="بدأ الشات",
        )
        item = db.get_completion_pending(outbox.COMPLETION_KIND_CREATION, 8)

        async def scenario():
            release = asyncio.Event()
            bot = RecordingBot(send_gate=release)
            second_started = asyncio.Event()

            async def second_path():
                second_started.set()
                await outbox._complete_creation(db, bot, item)

            first = asyncio.create_task(outbox._complete_creation(db, bot, item))
            while not bot.send_calls:
                await asyncio.sleep(0)
            second = asyncio.create_task(second_path())
            await second_started.wait()
            await asyncio.sleep(0)
            assert bot.send_calls == [(OWNER, "بدأ الشات")]
            release.set()
            await asyncio.gather(first, second)
            return bot

        bot = asyncio.run(scenario())
        assert bot.sent == [(OWNER, "بدأ الشات")]
        assert db.get_completion_pending(outbox.COMPLETION_KIND_CREATION, 8) is None
    finally:
        db.close()


def test_stale_completion_owner_cannot_clear_newer_lease(tmp_path):
    db = _db(tmp_path)
    try:
        db.add_completion_pending(
            outbox.COMPLETION_KIND_OUTBOX, 9, OWNER, CID, outbox.now_iso(),
            title="شات", notice_text=EXACT,
        )
        first = db.claim_completion_by_id(
            outbox.COMPLETION_KIND_OUTBOX, 9, outbox.now_iso(), _future(30)
        )
        assert first is not None
        db._conn.execute(
            "UPDATE completion_pending SET next_attempt_at=? WHERE ref_kind=? AND ref_id=?",
            ("2000-01-01T00:00:00+00:00", outbox.COMPLETION_KIND_OUTBOX, 9),
        )
        db._conn.commit()
        second = db.claim_completion_by_id(
            outbox.COMPLETION_KIND_OUTBOX, 9, outbox.now_iso(), _future(60)
        )
        assert second is not None and second.next_attempt_at != first.next_attempt_at
        assert db.clear_completion_pending(
            outbox.COMPLETION_KIND_OUTBOX, 9, lease_until=first.next_attempt_at
        ) is False
        row = db.get_completion_pending(outbox.COMPLETION_KIND_OUTBOX, 9)
        assert row is not None and row.next_attempt_at == second.next_attempt_at
    finally:
        db.close()


def test_completion_lease_renewal_requires_current_owner(tmp_path):
    db = _db(tmp_path)
    try:
        db.add_completion_pending(
            outbox.COMPLETION_KIND_OUTBOX, 11, OWNER, CID, outbox.now_iso(),
            title="شات", notice_text=EXACT,
        )
        first = db.claim_completion_by_id(
            outbox.COMPLETION_KIND_OUTBOX, 11, outbox.now_iso(), _future(30)
        )
        assert first is not None
        new_lease = _future(90)
        assert db.renew_completion_claim(
            outbox.COMPLETION_KIND_OUTBOX,
            11,
            first.next_attempt_at,
            outbox.now_iso(),
            new_lease,
        )
        assert db.completion_claim_is_current(
            outbox.COMPLETION_KIND_OUTBOX, 11, new_lease, outbox.now_iso()
        )
        assert not db.renew_completion_claim(
            outbox.COMPLETION_KIND_OUTBOX,
            11,
            first.next_attempt_at,
            outbox.now_iso(),
            _future(120),
        )
    finally:
        db.close()


def test_stale_completion_owner_cannot_bump_newer_lease(tmp_path):
    db = _db(tmp_path)
    try:
        db.add_completion_pending(
            outbox.COMPLETION_KIND_OUTBOX, 10, OWNER, CID, outbox.now_iso(),
            title="شات", notice_text=EXACT,
        )
        first = db.claim_completion_by_id(
            outbox.COMPLETION_KIND_OUTBOX, 10, outbox.now_iso(), _future(30)
        )
        assert first is not None
        db._conn.execute(
            "UPDATE completion_pending SET next_attempt_at=? WHERE ref_kind=? AND ref_id=?",
            ("2000-01-01T00:00:00+00:00", outbox.COMPLETION_KIND_OUTBOX, 10),
        )
        db._conn.commit()
        second = db.claim_completion_by_id(
            outbox.COMPLETION_KIND_OUTBOX, 10, outbox.now_iso(), _future(60)
        )
        assert second is not None
        assert db.bump_completion_attempt(
            outbox.COMPLETION_KIND_OUTBOX,
            10,
            outbox.now_iso(),
            error="stale",
            next_attempt_at=_future(120),
            max_attempts=5,
            lease_until=first.next_attempt_at,
        ) == 0
        row = db.get_completion_pending(outbox.COMPLETION_KIND_OUTBOX, 10)
        assert row is not None and row.next_attempt_at == second.next_attempt_at
        assert row.attempts == 0
    finally:
        db.close()
