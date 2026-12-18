"""OHB2-R3: دورة حياة دفعة البرومت.

- نافذة تجميع **ثابتة 2s** مثبّتة على أول رسالة؛ الانضمام لا يمدّد المهلة.
- تأكيد نجاح **عابر**: يُرسل مرة واحدة بعد تأكيد التسليم ويُحذف **فورًا** بالمعرّف
  المرتجع، بمحاولة واحدة بلا حلقة إعادة، ومايتسجّلش كعمل مستمر.
- مفيش إقرار لكل رسالة على مسار البرومت.
"""
import asyncio
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

from telegram.error import BadRequest, Forbidden

import bot.handlers as h
from bot import outbox
from bot.db import (
    CLEANUP_DONE,
    GROUP_WINDOW,
    OUTBOX_SENT,
    Database,
)
from tests.test_handlers import make_context, make_update
from tests.test_outbox import Client

T0 = datetime(2026, 12, 1, 9, 0, 0, tzinfo=timezone.utc)


def _iso(dt: datetime) -> str:
    return dt.isoformat()


class RecordingBot:
    """بوت تيليجرام وهمي: بيسجّل الإرسال/الحذف، وبيقدر يفشل عند الطلب."""

    def __init__(self, *, message_id=700, send_error=None, delete_error=None):
        self.sent = []
        self.deleted = []
        self._message_id = message_id
        self._send_error = send_error
        self._delete_error = delete_error

    async def send_message(self, chat_id=None, text=None, **kw):
        if self._send_error is not None:
            raise self._send_error
        self.sent.append((chat_id, text))
        return SimpleNamespace(message_id=self._message_id)

    async def delete_message(self, chat_id=None, message_id=None, **kw):
        self.deleted.append((chat_id, message_id))
        if self._delete_error is not None:
            raise self._delete_error
        return True


def _pending_row(db, *, telegram_message_id=11, text="برومت"):
    return db.add_or_group_outbox(
        "c1", 99, text, outbox.now_iso(), telegram_message_id=telegram_message_id
    )


# --------------------------------------------------------------- fixed window
def test_window_is_fixed_two_seconds_from_the_first_part():
    db = Database(":memory:")
    try:
        first = db.add_or_group_outbox("c1", 99, "أ", _iso(T0), telegram_message_id=1)
        assert db.add_or_group_outbox(
            "c1", 99, "ب", _iso(T0 + timedelta(seconds=1.0)), telegram_message_id=2
        ) == first
        assert db.add_or_group_outbox(
            "c1", 99, "ج", _iso(T0 + timedelta(seconds=1.9)), telegram_message_id=3
        ) == first
        late = db.add_or_group_outbox(
            "c1", 99, "د", _iso(T0 + timedelta(seconds=2.1)), telegram_message_id=4
        )
        assert late != first
        assert GROUP_WINDOW == timedelta(seconds=2)
        # الانضمام ما حرّكش المرساة.
        assert db.get_outbox(first).created_at == _iso(T0)
        assert db.get_outbox(first).text == "أ\nب\nج"
    finally:
        db.close()


def test_deadline_is_not_extended_by_later_parts():
    db = Database(":memory:")
    try:
        first = db.add_or_group_outbox("c1", 99, "أ", _iso(T0), telegram_message_id=1)
        db.add_or_group_outbox(
            "c1", 99, "ب", _iso(T0 + timedelta(seconds=1.9)), telegram_message_id=2
        )
        # المهلة من أول رسالة: عند T0+2 الدفعة ناضجة رغم إن آخر جزء وصل متأخر.
        claimed = db.claim_outbox(
            _iso(T0 + timedelta(seconds=2)), mature_before=_iso(T0 + timedelta(seconds=2))
        )
        assert claimed is not None and claimed.id == first
    finally:
        db.close()


# ------------------------------------------------------------- no per-msg ack
def test_prompt_path_sends_no_per_message_acknowledgement(tmp_path):
    ctx = make_context(1, tmp_path)
    ctx.bot_data["db"].set_last_accessed_conversation(1, "A")
    update = make_update(1, "برومت")
    asyncio.run(h.handle_text(update, ctx))

    assert update.message.replies == []
    assert ctx.bot_data["db"].count_outbox("pending") == 1


# ------------------------------------------------- transient confirmation flow
def test_confirmation_is_deleted_immediately_with_the_returned_id(tmp_path, monkeypatch):
    db = Database(str(tmp_path / "t.sqlite3"))
    try:
        oid = _pending_row(db)
        scheduled = []
        monkeypatch.setattr(
            outbox, "schedule_delivery_cleanup", lambda *a, **k: scheduled.append((a, k))
        )
        bot = RecordingBot(message_id=700)

        asyncio.run(outbox.deliver_outbox(Client(), db, bot, oid))

        item = db.get_outbox(oid)
        assert item.status == OUTBOX_SENT
        assert bot.sent == [(99, "اتبعت ✅")]  # مرة واحدة، نص عابر
        assert bot.deleted == [(99, 700)]  # فورًا وبالمعرّف المرتجع
        # التأكيد مش جزء من الخطة المستمرة (اتحاول حذفه inline).
        assert item.cleanup_confirmation_message_id == 0
        assert item.cleanup_last_error is None
        assert scheduled and scheduled[0][0][3] is None
    finally:
        db.close()


def test_permanent_delete_failure_is_recorded_once_without_retry(tmp_path, monkeypatch):
    db = Database(str(tmp_path / "t.sqlite3"))
    try:
        oid = _pending_row(db)
        monkeypatch.setattr(outbox, "schedule_delivery_cleanup", lambda *a, **k: None)
        bot = RecordingBot(delete_error=Forbidden("bot was blocked by the user"))

        asyncio.run(outbox.deliver_outbox(Client(), db, bot, oid))

        item = db.get_outbox(oid)
        assert item.status == OUTBOX_SENT  # التسليم نفسه نجح
        assert bot.deleted == [(99, 700)]  # محاولة واحدة بس — مفيش حلقة إعادة
        assert item.cleanup_last_error == "confirmation_delete=permanent"
        assert item.cleanup_attempts == 0
    finally:
        db.close()


def test_transient_delete_failure_is_also_not_retried(tmp_path, monkeypatch):
    db = Database(str(tmp_path / "t.sqlite3"))
    try:
        oid = _pending_row(db)
        monkeypatch.setattr(outbox, "schedule_delivery_cleanup", lambda *a, **k: None)
        bot = RecordingBot(delete_error=BadRequest("random transient problem"))

        asyncio.run(outbox.deliver_outbox(Client(), db, bot, oid))

        assert bot.deleted == [(99, 700)]
        assert db.get_outbox(oid).cleanup_last_error == "confirmation_delete=transient"
    finally:
        db.close()


def test_confirmation_send_failure_keeps_completion_pending_and_deletes_nothing(
    tmp_path,
):
    from bot.db import COMPLETION_KIND_OUTBOX

    db = Database(str(tmp_path / "t.sqlite3"))
    try:
        oid = _pending_row(db)
        bot = RecordingBot(send_error=BadRequest("chat not found"))

        asyncio.run(outbox.deliver_outbox(Client(), db, bot, oid))

        assert bot.sent == [] and bot.deleted == []
        assert db.get_completion_pending(COMPLETION_KIND_OUTBOX, oid) is not None
    finally:
        db.close()


def test_durable_plan_never_deletes_the_confirmation_twice(tmp_path, monkeypatch):
    db = Database(str(tmp_path / "t.sqlite3"))
    try:
        oid = _pending_row(db)
        monkeypatch.setattr(outbox, "schedule_delivery_cleanup", lambda *a, **k: None)
        bot = RecordingBot(message_id=700)
        asyncio.run(outbox.deliver_outbox(Client(), db, bot, oid))
        assert bot.deleted == [(99, 700)]

        asyncio.run(outbox._run_persisted_cleanup(db, bot, oid, sleep=lambda *_: None))

        assert bot.deleted == [(99, 700), (99, 11)]  # الأصلية بس — مفيش تكرار للتأكيد
        assert db.get_outbox(oid).cleanup_state == CLEANUP_DONE
    finally:
        db.close()


def test_missing_confirmation_id_is_not_claimed_as_clean(tmp_path, monkeypatch):
    db = Database(str(tmp_path / "t.sqlite3"))
    try:
        oid = _pending_row(db)
        monkeypatch.setattr(outbox, "schedule_delivery_cleanup", lambda *a, **k: None)

        class NoIdBot(RecordingBot):
            async def send_message(self, chat_id=None, text=None, **kw):
                self.sent.append((chat_id, text))
                return None

        bot = NoIdBot()
        asyncio.run(outbox.deliver_outbox(Client(), db, bot, oid))

        item = db.get_outbox(oid)
        assert item.status == OUTBOX_SENT
        assert bot.deleted == []
        assert item.cleanup_confirmation_message_id is None  # مش متاح — ما ندّعيش نجاح
        asyncio.run(outbox._run_persisted_cleanup(db, bot, oid, sleep=lambda *_: None))
        assert db.get_outbox(oid).cleanup_state == "failed"
    finally:
        db.close()
