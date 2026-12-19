"""OHB2-R3: دورة حياة دفعة البرومت.

- نافذة تجميع **ثابتة 2s** مثبّتة على أول رسالة؛ الانضمام لا يمدّد المهلة.
- رسائل المالك بتتحذف **بعد** تأكيد قبول OpenHands للدفعة فقط (مش بعد الطابور/التجميع).
- تأكيد نجاح واحد عابر بنص ثابت "تم الإرسال بنجاح"، بيتحذف فورًا بمعرّفه المرتجع.
- مفيش إقرار/تقدّم لكل رسالة أو جزء.
"""
import asyncio
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

from telegram.error import BadRequest, Forbidden

import bot.handlers as h
import bot.outbox as outbox
from bot.db import (
    CLEANUP_CONFIRMATION_HANDLED_INLINE,
    CLEANUP_DONE,
    CLEANUP_FAILED,
    GROUP_WINDOW,
    OUTBOX_FAILED,
    OUTBOX_PENDING,
    OUTBOX_SENT,
    OUTBOX_UNKNOWN,
    Database,
)
from bot.errors import ApiError
from bot.outbox import _post_claimed, _run_persisted_cleanup, outbox_recover
from tests.test_handlers import make_context, make_update

T0 = datetime(2026, 12, 1, 9, 0, 0, tzinfo=timezone.utc)
CHAT = 99
CID = "c1"
EXACT = "تم الإرسال بنجاح"


def _iso(dt: datetime) -> str:
    return dt.isoformat()


async def _no_sleep(*_args, **_kwargs) -> None:
    return None


class RecordingClient:
    """عميل OpenHands وهمي: بيسجّل كل نداء إرسال (العدد مهم لاختبارات عدم التكرار)."""

    def __init__(self, *, send_error=None):
        self.calls = []
        self._send_error = send_error

    async def get_conversations(self, ids):
        return [{"id": CID, "title": "شات", "sandbox_status": "RUNNING",
                 "execution_status": "running"}]

    async def resume_sandbox(self, sandbox_id):
        pass

    async def send_message(self, conversation_id, text):
        if self._send_error is not None:
            raise self._send_error
        self.calls.append((conversation_id, text))


class RecordingBot:
    """بوت تيليجرام وهمي: بيسجّل الإرسال/الحذف، وبيقدر يفشل عند الطلب."""

    def __init__(
        self, *, message_id=700, send_error=None, delete_error=None, delete_errors=None
    ):
        self.sent = []
        self.deleted = []
        self._message_id = message_id
        self._send_error = send_error
        self._delete_error = delete_error
        self.delete_errors = dict(delete_errors or {})

    async def send_message(self, chat_id=None, text=None, **kw):
        if self._send_error is not None:
            raise self._send_error
        self.sent.append((chat_id, text))
        return SimpleNamespace(message_id=self._message_id)

    async def delete_message(self, chat_id=None, message_id=None, **kw):
        self.deleted.append((chat_id, message_id))
        err = self.delete_errors.get(message_id, self._delete_error)
        if err is not None:
            raise err
        return True


def _pending_row(db, *, ids=(11, 12, 13), start=T0):
    first = db.add_or_group_outbox(
        CID, CHAT, "أ", _iso(start), telegram_message_id=ids[0]
    )
    for offset, message_id in enumerate(ids[1:], start=1):
        assert db.add_or_group_outbox(
            CID, CHAT, f"جزء{offset}", _iso(start + timedelta(seconds=offset)),
            telegram_message_id=message_id,
        ) == first
    return first


def _submit(db, bot, oid, client):
    item = db.claim_outbox_by_id(oid, outbox.now_iso())
    assert item is not None
    asyncio.run(_post_claimed(client, db, bot, item))


async def _post_and_drain_real_cleanup(db, bot, oid, client):
    """Run the real inline submission and wait for the real scheduled cleanup task."""
    outbox._cleanup_keys.clear()
    item = db.claim_outbox_by_id(oid, outbox.now_iso())
    assert item is not None
    await _post_claimed(client, db, bot, item)
    for _ in range(100):
        tasks = tuple(outbox._cleanup_tasks)
        if not tasks:
            await asyncio.sleep(0)
            tasks = tuple(outbox._cleanup_tasks)
        if not tasks:
            return
        await asyncio.gather(*tasks, return_exceptions=True)
    raise AssertionError("cleanup tasks did not finish")


def _sent_completion(db, *, ids=(11,), notice_text=EXACT):
    oid = _pending_row(db, ids=ids)
    now = outbox.now_iso()
    assert db.set_outbox_status_if_in(oid, "sending", now, {OUTBOX_PENDING})
    assert db.complete_outbox_sent(
        oid, now, chat_id=CHAT, conversation_id=CID, title="شات",
        last_state="running", submitted_at=now, notice_text=notice_text,
    )
    return oid


# ---------------------------------------------------------------- window rules
def test_window_is_fixed_two_seconds_from_the_first_part():
    db = Database(":memory:")
    try:
        first = db.add_or_group_outbox(CID, CHAT, "أ", _iso(T0), telegram_message_id=1)
        assert db.add_or_group_outbox(
            CID, CHAT, "ب", _iso(T0 + timedelta(seconds=1.0)), telegram_message_id=2
        ) == first
        assert db.add_or_group_outbox(
            CID, CHAT, "ج", _iso(T0 + timedelta(seconds=1.9)), telegram_message_id=3
        ) == first
        late = db.add_or_group_outbox(
            CID, CHAT, "د", _iso(T0 + timedelta(seconds=2.1)), telegram_message_id=4
        )
        assert late != first
        assert GROUP_WINDOW == timedelta(seconds=2)
        assert db.get_outbox(first).created_at == _iso(T0)
        assert db.get_outbox(first).text == "أ\nب\nج"
    finally:
        db.close()


def test_deadline_is_not_extended_by_later_parts():
    db = Database(":memory:")
    try:
        first = db.add_or_group_outbox(CID, CHAT, "أ", _iso(T0), telegram_message_id=1)
        db.add_or_group_outbox(
            CID, CHAT, "ب", _iso(T0 + timedelta(seconds=1.9)), telegram_message_id=2
        )
        claimed = db.claim_outbox(
            _iso(T0 + timedelta(seconds=2)), mature_before=_iso(T0 + timedelta(seconds=2))
        )
        assert claimed is not None and claimed.id == first
    finally:
        db.close()


def test_message_after_the_deadline_enters_the_next_batch(tmp_path):
    db = Database(str(tmp_path / "w.sqlite3"))
    try:
        first = db.add_or_group_outbox(CID, CHAT, "أ", _iso(T0), telegram_message_id=1)
        second = db.add_or_group_outbox(
            CID, CHAT, "ب", _iso(T0 + timedelta(seconds=2.5)), telegram_message_id=2
        )
        assert second != first
        assert db.get_outbox(first).telegram_message_ids == (1,)
        assert db.get_outbox(second).telegram_message_ids == (2,)
    finally:
        db.close()


# --------------------------------------------------- owner message deletion
def test_successful_submission_deletes_every_included_owner_message(tmp_path):
    db = Database(str(tmp_path / "t.sqlite3"))
    try:
        oid = _pending_row(db)
        bot = RecordingBot()
        _submit(db, bot, oid, RecordingClient())

        assert bot.sent == [(CHAT, EXACT)]  # تأكيد واحد فقط
        assert bot.deleted == [(CHAT, 700), (CHAT, 11), (CHAT, 12), (CHAT, 13)]
        item = db.get_outbox(oid)
        assert item.status == OUTBOX_SENT
        assert item.cleanup_state == CLEANUP_DONE
    finally:
        db.close()


def test_failed_submission_does_not_delete_owner_messages(tmp_path):
    db = Database(str(tmp_path / "t.sqlite3"))
    try:
        oid = _pending_row(db)
        bot = RecordingBot()
        _submit(db, bot, oid, RecordingClient(send_error=ApiError("bad", 400)))

        assert db.get_outbox(oid).status == OUTBOX_FAILED
        assert bot.deleted == []
        assert db.get_outbox(oid).cleanup_state in ("", None)
    finally:
        db.close()


def test_uncertain_submission_does_not_delete_owner_messages(tmp_path):
    db = Database(str(tmp_path / "t.sqlite3"))
    try:
        oid = _pending_row(db)
        bot = RecordingBot()
        _submit(db, bot, oid, RecordingClient(send_error=ApiError("timeout", 503)))

        assert db.get_outbox(oid).status == OUTBOX_UNKNOWN
        assert bot.deleted == []
        assert db.get_outbox(oid).cleanup_state in ("", None)
    finally:
        db.close()


def test_queued_but_not_submitted_is_not_deleted(tmp_path):
    db = Database(str(tmp_path / "t.sqlite3"))
    try:
        oid = _pending_row(db, start=datetime.now(timezone.utc))
        bot = RecordingBot()
        worker = outbox.OutboxWorker(RecordingClient(), db, bot)

        assert asyncio.run(worker._tick()) is False  # جوّه النافذة ⇒ مفيش إرسال
        assert db.get_outbox(oid).status == OUTBOX_PENDING
        assert bot.deleted == []
        assert bot.sent == []
    finally:
        db.close()


def test_telegram_delete_failure_does_not_resubmit(tmp_path, monkeypatch):
    db = Database(str(tmp_path / "t.sqlite3"))
    try:
        oid = _pending_row(db, ids=(11,))
        monkeypatch.setattr(outbox, "schedule_delivery_cleanup", lambda *a, **k: None)
        client = RecordingClient()
        bot = RecordingBot(delete_error=Forbidden("bot was blocked by the user"))
        _submit(db, bot, oid, client)

        # نفّذ خطة التنظيف لمحاولاتها المحدودة (كل محاولة بتفشل، مفيش حلقة لا نهائية).
        for _ in range(outbox.MAX_CLEANUP_ATTEMPTS):
            db._conn.execute("UPDATE outbox SET cleanup_next_at=NULL WHERE id=?", (oid,))
            db._conn.commit()
            asyncio.run(_run_persisted_cleanup(db, bot, oid, sleep=_no_sleep))

        assert len(client.calls) == 1  # مفيش إعادة POST بسبب فشل الحذف
        item = db.get_outbox(oid)
        assert item.status == OUTBOX_SENT
        assert item.cleanup_state == CLEANUP_FAILED
        assert item.cleanup_last_error
        assert item.cleanup_attempts == outbox.MAX_CLEANUP_ATTEMPTS

        # تشغيل تاني للـ worker ما بيعيدش الإرسال.
        worker = outbox.OutboxWorker(client, db, bot)
        asyncio.run(worker._tick())
        assert len(client.calls) == 1
    finally:
        db.close()


def test_restart_recovery_does_not_duplicate_submission_or_cleanup(tmp_path):
    db = Database(str(tmp_path / "t.sqlite3"))
    try:
        oid = _pending_row(db)
        client, bot = RecordingClient(), RecordingBot()
        _submit(db, bot, oid, client)
        deleted_once = list(bot.deleted)

        app = SimpleNamespace(bot_data={"db": db}, bot=bot)
        asyncio.run(outbox_recover(app))
        asyncio.run(_run_persisted_cleanup(db, bot, oid, sleep=_no_sleep))

        assert len(client.calls) == 1  # مفيش إعادة إرسال بعد restart
        assert bot.deleted == deleted_once  # مفيش حذف مكرّر
        assert db.get_outbox(oid).status == OUTBOX_SENT
    finally:
        db.close()


def test_duplicate_update_does_not_duplicate_submission_or_cleanup(tmp_path):
    db = Database(str(tmp_path / "t.sqlite3"))
    try:
        first = db.add_or_group_outbox(
            CID, CHAT, "أ", _iso(T0), telegram_message_id=11, update_id=555
        )
        # نفس update_id ⇒ الحاجز بيرفض الكتابة (0) ⇒ مفيش سجل تاني.
        assert db.add_or_group_outbox(
            CID, CHAT, "أ", _iso(T0), telegram_message_id=11, update_id=555
        ) == 0
        assert db.count_outbox(OUTBOX_PENDING) == 1

        client, bot = RecordingClient(), RecordingBot()
        _submit(db, bot, first, client)
        assert len(client.calls) == 1
        assert bot.deleted == [(CHAT, 700), (CHAT, 11)]
    finally:
        db.close()


def test_locally_handled_command_is_not_deleted(tmp_path):
    ctx = make_context(1, tmp_path)
    update = make_update(1, "/help")
    asyncio.run(h.help_command(update, ctx))

    db = ctx.bot_data["db"]
    assert update.message.replies  # رد محلي
    assert db.count_outbox(OUTBOX_PENDING) == 0


def test_attachment_batch_caption_message_is_deleted_after_acceptance(tmp_path):
    db = Database(str(tmp_path / "t.sqlite3"))
    try:
        now = outbox.now_iso()
        db.create_attachment_batch("batch_1", 1, CID, now, status="pending", now=now)
        db.add_attachment_item(
            "item_1", "batch_1", staging_token="tok", display_name="a.txt",
            size_bytes=3, content_sha256="a" * 64, status="stored", now=now,
        )
        oid = db.add_or_group_outbox(
            CID, CHAT, "برومت مع مرفق", now, reengage=True,
            block_on_attachment_state=1, attachment_batch_id="batch_1",
            telegram_message_id=41,
        )
        assert oid > 0
        # قبول مؤكّد من OpenHands ⇒ 'sent' + نيّة إكمال، بعدها التنظيف.
        assert db.set_outbox_status_if_in(oid, "sending", now, {"pending"})
        assert db.complete_outbox_sent(
            oid, now, chat_id=CHAT, conversation_id=CID, title="شات",
            last_state="running", submitted_at=now, notice_text=EXACT,
        )
        bot = RecordingBot()
        asyncio.run(outbox._complete_outbox(
            db, bot, db.get_completion_pending("outbox", oid)
        ))
        assert bot.deleted == [(CHAT, 700), (CHAT, 41)]
        assert db.get_outbox(oid).status == OUTBOX_SENT
    finally:
        db.close()


# ------------------------------------------------------ confirmation lifecycle
def test_success_text_is_exact():
    assert outbox._OUTBOX_SENT_NOTICE == "تم الإرسال بنجاح"


def test_exactly_one_confirmation_per_grouped_batch(tmp_path):
    db = Database(str(tmp_path / "t.sqlite3"))
    try:
        oid = _pending_row(db)  # 3 أجزاء في دفعة واحدة
        bot = RecordingBot()
        _submit(db, bot, oid, RecordingClient())
        assert [text for _, text in bot.sent] == [EXACT]
    finally:
        db.close()


def test_no_progress_or_per_part_messages(tmp_path):
    db = Database(str(tmp_path / "t.sqlite3"))
    try:
        oid = _pending_row(db)
        bot = RecordingBot()
        client = RecordingClient()
        _submit(db, bot, oid, client)
        # الرسائل الوحيدة على تيليجرام: التأكيد العابر. مفيش "تم الحفظ/جاري الإرسال".
        assert bot.sent == [(CHAT, EXACT)]
        assert len(client.calls) == 1
    finally:
        db.close()


def test_confirmation_is_deleted_immediately_with_the_returned_id(tmp_path, monkeypatch):
    db = Database(str(tmp_path / "t.sqlite3"))
    try:
        oid = _pending_row(db, ids=(11,))
        scheduled = []
        monkeypatch.setattr(
            outbox, "schedule_delivery_cleanup", lambda *a, **k: scheduled.append((a, k))
        )
        bot = RecordingBot(message_id=700)

        _submit(db, bot, oid, RecordingClient())

        item = db.get_outbox(oid)
        assert item.status == OUTBOX_SENT
        assert bot.sent == [(CHAT, EXACT)]
        assert bot.deleted == [(CHAT, 700)]
        assert item.cleanup_confirmation_message_id == CLEANUP_CONFIRMATION_HANDLED_INLINE
        assert item.cleanup_last_error is None
        assert scheduled and scheduled[0][0][3] is None
    finally:
        db.close()


def test_permanent_delete_failure_is_recorded_once_without_retry(tmp_path, monkeypatch):
    db = Database(str(tmp_path / "t.sqlite3"))
    try:
        oid = _pending_row(db, ids=(11,))
        monkeypatch.setattr(outbox, "schedule_delivery_cleanup", lambda *a, **k: None)
        bot = RecordingBot(delete_error=Forbidden("bot was blocked by the user"))

        _submit(db, bot, oid, RecordingClient())

        item = db.get_outbox(oid)
        assert item.status == OUTBOX_SENT
        assert bot.deleted == [(CHAT, 700)]
        assert item.cleanup_last_error == "confirmation_delete=permanent"
        assert item.cleanup_attempts == 0
    finally:
        db.close()


def test_transient_delete_failure_is_also_not_retried(tmp_path, monkeypatch):
    db = Database(str(tmp_path / "t.sqlite3"))
    try:
        oid = _pending_row(db, ids=(11,))
        monkeypatch.setattr(outbox, "schedule_delivery_cleanup", lambda *a, **k: None)
        bot = RecordingBot(delete_error=BadRequest("random transient problem"))

        _submit(db, bot, oid, RecordingClient())

        assert bot.deleted == [(CHAT, 700)]
        assert db.get_outbox(oid).cleanup_last_error == "confirmation_delete=transient"
    finally:
        db.close()


def test_confirmation_delete_failure_does_not_resubmit(tmp_path):
    db = Database(str(tmp_path / "t.sqlite3"))
    try:
        oid = _pending_row(db, ids=(11,))
        client = RecordingClient()
        bot = RecordingBot(delete_error=BadRequest("message can't be deleted"))
        _submit(db, bot, oid, client)
        assert len(client.calls) == 1
        assert db.get_outbox(oid).status == OUTBOX_SENT
    finally:
        db.close()


def test_confirmation_send_failure_keeps_completion_pending_and_cleans_owner_messages(
    tmp_path,
):
    from bot.db import COMPLETION_KIND_OUTBOX

    db = Database(str(tmp_path / "t.sqlite3"))
    try:
        oid = _pending_row(db, ids=(11,))
        bot = RecordingBot(send_error=BadRequest("chat not found"))
        _submit(db, bot, oid, RecordingClient())

        # الإشعار فشل ⇒ مفيش رسالة تأكيد اتحذفت، والنية باقية للتعافي.
        assert bot.sent == []
        assert db.get_completion_pending(COMPLETION_KIND_OUTBOX, oid) is not None
        # لكن التسليم اتأكد ⇒ رسائل المالك اتخطّط حذفها واتحذفت.
        item = db.get_outbox(oid)
        assert item.status == OUTBOX_SENT
        assert item.cleanup_state == CLEANUP_DONE
        assert (CHAT, 11) in bot.deleted
    finally:
        db.close()


def test_durable_plan_never_deletes_the_confirmation_twice(tmp_path):
    db = Database(str(tmp_path / "t.sqlite3"))
    try:
        oid = _pending_row(db, ids=(11,))
        bot = RecordingBot(message_id=700)
        _submit(db, bot, oid, RecordingClient())
        assert bot.deleted == [(CHAT, 700), (CHAT, 11)]

        asyncio.run(_run_persisted_cleanup(db, bot, oid, sleep=_no_sleep))

        assert bot.deleted == [(CHAT, 700), (CHAT, 11)]
        assert db.get_outbox(oid).cleanup_state == CLEANUP_DONE
    finally:
        db.close()


def test_missing_confirmation_id_is_not_claimed_as_clean(tmp_path, monkeypatch):
    db = Database(str(tmp_path / "t.sqlite3"))
    try:
        oid = _pending_row(db, ids=(11,))
        monkeypatch.setattr(outbox, "schedule_delivery_cleanup", lambda *a, **k: None)

        class NoIdBot(RecordingBot):
            async def send_message(self, chat_id=None, text=None, **kw):
                self.sent.append((chat_id, text))
                return None

        bot = NoIdBot()
        _submit(db, bot, oid, RecordingClient())

        item = db.get_outbox(oid)
        assert item.status == OUTBOX_SENT
        assert bot.deleted == []
        assert item.cleanup_confirmation_message_id is None
        asyncio.run(_run_persisted_cleanup(db, bot, oid, sleep=_no_sleep))
        assert db.get_outbox(oid).cleanup_state == CLEANUP_FAILED
    finally:
        db.close()


# --------------------------------------------------------- safety / isolation
def test_concurrent_workers_submit_the_batch_once(tmp_path):
    db = Database(str(tmp_path / "t.sqlite3"))
    try:
        _pending_row(db)
        client, bot = RecordingClient(), RecordingBot()
        w1 = outbox.OutboxWorker(client, db, bot)
        w2 = outbox.OutboxWorker(client, db, bot)

        async def race():
            return await asyncio.gather(w1._tick(), w2._tick())

        results = asyncio.run(race())
        assert results.count(True) == 1
        assert len(client.calls) == 1
        assert [text for _, text in bot.sent] == [EXACT]
    finally:
        db.close()


def test_repeated_cleanup_work_is_idempotent_and_never_touches_submission_state(
    tmp_path, monkeypatch
):
    db = Database(str(tmp_path / "t.sqlite3"))
    try:
        oid = _pending_row(db, ids=(11, 12))
        monkeypatch.setattr(outbox, "schedule_delivery_cleanup", lambda *a, **k: None)
        bot = RecordingBot()
        _submit(db, bot, oid, RecordingClient())
        asyncio.run(_run_persisted_cleanup(db, bot, oid, sleep=_no_sleep))
        assert sorted(bot.deleted) == sorted([(CHAT, 700), (CHAT, 11), (CHAT, 12)])
        bot.deleted.clear()

        # تشغيل تاني لنفس خطة التنظيف: مفيش حذف مكرّر ومفيش تغيير لحالة التسليم.
        asyncio.run(_run_persisted_cleanup(db, bot, oid, sleep=_no_sleep))
        assert bot.deleted == []
        assert db.get_outbox(oid).status == OUTBOX_SENT
        assert db.get_outbox(oid).cleanup_state == CLEANUP_DONE
    finally:
        db.close()


def test_cleanup_scheduling_is_single_flight_per_outbox_row(tmp_path):
    # مالك واحد لعمل الحذف داخل العملية: نفس `key` (معرّف السجل) ⇒ مهمة واحدة بس،
    # فمستحيل اتنين runners يكرّروا نفس الحذف.
    db = Database(str(tmp_path / "t.sqlite3"))
    try:
        oid = _pending_row(db, ids=(11,))
        bot = RecordingBot()

        async def scenario():
            outbox.schedule_delivery_cleanup(
                bot, CHAT, (11,), None, key=oid, db=db, outbox_id=oid
            )
            outbox.schedule_delivery_cleanup(
                bot, CHAT, (11,), None, key=oid, db=db, outbox_id=oid
            )
            assert oid in outbox._cleanup_keys
            for _ in range(50):
                if not outbox._cleanup_tasks:
                    break
                await asyncio.sleep(0.01)

        asyncio.run(scenario())
        assert db.get_outbox(oid).status == OUTBOX_PENDING  # التنظيف ما بيلمسش التسليم
    finally:
        db.close()


def test_legacy_persisted_notice_text_is_ignored_after_upgrade(tmp_path):
    path = str(tmp_path / "legacy.sqlite3")
    db = Database(path)
    try:
        oid = _sent_completion(db, notice_text="اتبعت ✅")
        assert db.get_completion_pending("outbox", oid).notice_text == "اتبعت ✅"
        db.close()
        upgraded = Database(path)
        bot = RecordingBot(message_id=700)
        did = asyncio.run(
            outbox.CompletionWorker(None, upgraded, bot)._tick()
        )
        assert did is True
        assert bot.sent == [(CHAT, EXACT)]
        assert upgraded.get_completion_pending("outbox", oid) is None
        assert upgraded.get_outbox(oid).status == OUTBOX_SENT
        upgraded.close()
    finally:
        if db._conn:
            try:
                db.close()
            except Exception:
                pass


def test_real_cleanup_keeps_forbidden_confirmation_delete_visible(tmp_path):
    db = Database(str(tmp_path / "t.sqlite3"))
    try:
        oid = _pending_row(db, ids=(11, 12))
        client = RecordingClient()
        bot = RecordingBot(
            message_id=700,
            delete_errors={700: Forbidden("bot was blocked by the user")},
        )
        asyncio.run(_post_and_drain_real_cleanup(db, bot, oid, client))
        item = db.get_outbox(oid)
        assert len(client.calls) == 1
        assert bot.sent == [(CHAT, EXACT)]
        assert item.status == OUTBOX_SENT
        assert item.cleanup_state == CLEANUP_FAILED
        assert item.cleanup_last_error == "confirmation_delete=permanent"
        assert item.cleanup_attempts == 0  # inline failure is not retried
        assert (CHAT, 700) in bot.deleted
        assert (CHAT, 11) in bot.deleted and (CHAT, 12) in bot.deleted
        assert item.cleanup_confirmation_message_id == 700
    finally:
        db.close()


def test_real_cleanup_keeps_transient_confirmation_delete_visible(tmp_path):
    db = Database(str(tmp_path / "t.sqlite3"))
    try:
        oid = _pending_row(db, ids=(11,))
        client = RecordingClient()
        bot = RecordingBot(
            message_id=700,
            delete_errors={700: BadRequest("random transient problem")},
        )
        asyncio.run(_post_and_drain_real_cleanup(db, bot, oid, client))
        item = db.get_outbox(oid)
        assert len(client.calls) == 1
        assert item.cleanup_state == CLEANUP_FAILED
        assert item.cleanup_last_error == "confirmation_delete=transient"
        assert item.cleanup_attempts == 0
        assert (CHAT, 11) in bot.deleted
    finally:
        db.close()


def test_real_cleanup_accepts_already_gone_confirmation(tmp_path):
    db = Database(str(tmp_path / "t.sqlite3"))
    try:
        oid = _pending_row(db, ids=(11,))
        client = RecordingClient()
        bot = RecordingBot(
            message_id=700,
            delete_errors={700: BadRequest("Message to delete not found")},
        )
        asyncio.run(_post_and_drain_real_cleanup(db, bot, oid, client))
        item = db.get_outbox(oid)
        assert len(client.calls) == 1
        assert bot.sent == [(CHAT, EXACT)]
        assert item.cleanup_state == CLEANUP_DONE
        assert item.cleanup_last_error is None
        assert item.cleanup_confirmation_message_id == CLEANUP_CONFIRMATION_HANDLED_INLINE
        assert (CHAT, 11) in bot.deleted
    finally:
        db.close()


def test_real_cleanup_missing_confirmation_id_with_owner_ids(tmp_path):
    db = Database(str(tmp_path / "t.sqlite3"))
    try:
        oid = _pending_row(db, ids=(11,))

        class NoIdBot(RecordingBot):
            async def send_message(self, chat_id=None, text=None, **kw):
                self.sent.append((chat_id, text))
                return None

        client = RecordingClient()
        bot = NoIdBot()
        asyncio.run(_post_and_drain_real_cleanup(db, bot, oid, client))
        item = db.get_outbox(oid)
        assert len(client.calls) == 1
        assert bot.sent == [(CHAT, EXACT)]
        assert item.cleanup_state == CLEANUP_FAILED
        assert item.cleanup_last_error == "confirmation_delete=missing_id"
        assert item.cleanup_confirmation_message_id is None
        assert (CHAT, 11) in bot.deleted
    finally:
        db.close()


def test_real_cleanup_missing_confirmation_id_with_zero_owner_ids(tmp_path):
    db = Database(str(tmp_path / "t.sqlite3"))
    try:
        oid = db.add_or_group_outbox(CID, CHAT, "أ", _iso(T0))  # no owner ids

        class NoIdBot(RecordingBot):
            async def send_message(self, chat_id=None, text=None, **kw):
                self.sent.append((chat_id, text))
                return None

        client = RecordingClient()
        bot = NoIdBot()
        asyncio.run(_post_and_drain_real_cleanup(db, bot, oid, client))
        item = db.get_outbox(oid)
        assert len(client.calls) == 1
        assert bot.sent == [(CHAT, EXACT)]
        assert bot.deleted == []
        assert item.cleanup_state == CLEANUP_FAILED
        assert item.cleanup_last_error == "confirmation_delete=missing_id"
        assert item.cleanup_confirmation_message_id is None
    finally:
        db.close()


def test_real_cleanup_forbidden_original_deletion_exhausts_without_resubmit(
    tmp_path, monkeypatch
):
    db = Database(str(tmp_path / "t.sqlite3"))
    try:
        monkeypatch.setattr(outbox, "CLEANUP_RETRY_DELAY_SECONDS", 0.0)
        oid = _pending_row(db, ids=(11,))
        client = RecordingClient()
        bot = RecordingBot(
            message_id=700, delete_error=Forbidden("bot was blocked by the user")
        )
        asyncio.run(_post_and_drain_real_cleanup(db, bot, oid, client))
        item = db.get_outbox(oid)
        assert len(client.calls) == 1  # accepted prompt is never resubmitted
        assert item.status == OUTBOX_SENT
        assert item.cleanup_state == CLEANUP_FAILED
        assert item.cleanup_attempts == outbox.MAX_CLEANUP_ATTEMPTS
        assert item.cleanup_last_error == "confirmation_delete=permanent"
    finally:
        db.close()


def test_real_cleanup_restart_preserves_confirmation_failure(tmp_path):
    path = str(tmp_path / "restart.sqlite3")
    db = Database(path)
    oid = _pending_row(db, ids=(11,))
    client = RecordingClient()
    bot = RecordingBot(
        message_id=700,
        delete_errors={700: Forbidden("bot was blocked by the user")},
    )

    async def submit_without_running_cleanup():
        outbox._cleanup_keys.clear()
        item = db.claim_outbox_by_id(oid, outbox.now_iso())
        assert item is not None
        await _post_claimed(client, db, bot, item)
        # Cancel the scheduled task before it runs: simulate a restart at that point.
        tasks = tuple(outbox._cleanup_tasks)
        for task in tasks:
            task.cancel()
        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)
        await asyncio.sleep(0)

    asyncio.run(submit_without_running_cleanup())
    assert db.get_outbox(oid).cleanup_state == "originals_pending"
    assert db.get_outbox(oid).cleanup_last_error == "confirmation_delete=permanent"
    db.close()

    reopened = Database(path)
    try:
        restarted_bot = RecordingBot(
            message_id=700,
            delete_errors={700: Forbidden("bot was blocked by the user")},
        )
        asyncio.run(_run_persisted_cleanup(reopened, restarted_bot, oid, sleep=_no_sleep))
        item = reopened.get_outbox(oid)
        assert item.status == OUTBOX_SENT
        assert item.cleanup_state == CLEANUP_FAILED
        assert item.cleanup_last_error == "confirmation_delete=permanent"
        assert restarted_bot.deleted == [(CHAT, 11)]  # confirmation not retried
        assert len(client.calls) == 1
        assert reopened.get_completion_pending("outbox", oid) is None
    finally:
        reopened.close()


# ------------------------------------------- R3-03 atomic completion ownership
def test_inline_completion_holds_lease_while_worker_tries_to_deliver(tmp_path):
    db = Database(str(tmp_path / "t.sqlite3"))
    try:
        oid = _pending_row(db, ids=(11,))
        client = RecordingClient()

        async def scenario():
            started = asyncio.Event()
            release = asyncio.Event()

            class GateBot(RecordingBot):
                async def send_message(self, chat_id=None, text=None, **kw):
                    started.set()
                    await release.wait()
                    return await super().send_message(chat_id, text, **kw)

            bot = GateBot()
            worker = outbox.CompletionWorker(None, db, bot)
            item = db.claim_outbox_by_id(oid, outbox.now_iso())
            assert item is not None
            inline = asyncio.create_task(_post_claimed(client, db, bot, item))
            await started.wait()
            # Inline path owns the completion lease; worker and a duplicate callback
            # must not claim or send while the sender is in flight.
            assert await worker._tick() is False
            pending = db.get_completion_pending("outbox", oid)
            assert pending is not None
            await outbox._complete_outbox(db, bot, pending)
            assert bot.sent == []
            release.set()
            await inline
            for _ in range(100):
                tasks = tuple(outbox._cleanup_tasks)
                if not tasks:
                    break
                await asyncio.gather(*tasks, return_exceptions=True)
            return bot

        bot = asyncio.run(scenario())
        assert len(client.calls) == 1
        assert bot.sent == [(CHAT, EXACT)]
        assert db.get_completion_pending("outbox", oid) is None
    finally:
        db.close()


def test_worker_completion_holds_lease_while_inline_path_tries_to_deliver(tmp_path):
    db = Database(str(tmp_path / "t.sqlite3"))
    try:
        oid = _sent_completion(db, ids=(11,))
        pending = db.get_completion_pending("outbox", oid)
        assert pending is not None

        async def scenario():
            started = asyncio.Event()
            release = asyncio.Event()

            class GateBot(RecordingBot):
                async def send_message(self, chat_id=None, text=None, **kw):
                    started.set()
                    await release.wait()
                    return await super().send_message(chat_id, text, **kw)

            bot = GateBot()
            worker = outbox.CompletionWorker(None, db, bot)
            worker_tick = asyncio.create_task(worker._tick())
            await started.wait()
            # Worker owns the lease; an inline/direct completion attempt cannot send.
            await outbox._complete_outbox(db, bot, pending)
            assert bot.sent == []
            release.set()
            await worker_tick
            return bot

        bot = asyncio.run(scenario())
        assert bot.sent == [(CHAT, EXACT)]
        assert db.get_completion_pending("outbox", oid) is None
    finally:
        db.close()


def test_duplicate_worker_wakeups_send_one_confirmation(tmp_path):
    db = Database(str(tmp_path / "t.sqlite3"))
    try:
        oid = _sent_completion(db, ids=(11,))

        async def scenario():
            started = asyncio.Event()
            release = asyncio.Event()

            class GateBot(RecordingBot):
                async def send_message(self, chat_id=None, text=None, **kw):
                    started.set()
                    await release.wait()
                    return await super().send_message(chat_id, text, **kw)

            bot = GateBot()
            w1 = outbox.CompletionWorker(None, db, bot)
            w2 = outbox.CompletionWorker(None, db, bot)
            first = asyncio.create_task(w1._tick())
            await started.wait()
            assert await w2._tick() is False
            release.set()
            assert await first is True
            return bot

        bot = asyncio.run(scenario())
        assert bot.sent == [(CHAT, EXACT)]
        assert db.get_completion_pending("outbox", oid) is None
    finally:
        db.close()


def test_completion_lease_recovers_after_restart_and_does_not_strand(tmp_path):
    path = str(tmp_path / "restart.sqlite3")
    db = Database(path)
    oid = _sent_completion(db, ids=(11,))
    now = outbox.now_iso()
    lease_until = (
        datetime.fromisoformat(now) + timedelta(seconds=30)
    ).isoformat()
    claimed = db.claim_completion_by_id("outbox", oid, now, lease_until)
    assert claimed is not None
    db.close()

    reopened = Database(path)
    try:
        bot = RecordingBot()
        worker = outbox.CompletionWorker(None, reopened, bot)
        assert worker._claim() is None  # deferred while the lease is valid
        reopened._conn.execute(
            "UPDATE completion_pending SET next_attempt_at=? WHERE ref_kind=? AND ref_id=?",
            ("2000-01-01T00:00:00+00:00", "outbox", oid),
        )
        reopened._conn.commit()
        assert asyncio.run(worker._tick()) is True
        assert bot.sent == [(CHAT, EXACT)]
        assert reopened.get_completion_pending("outbox", oid) is None
        reopened.close()

        after_restart = Database(path)
        later_bot = RecordingBot()
        assert asyncio.run(
            outbox.CompletionWorker(None, after_restart, later_bot)._tick()
        ) is False
        assert later_bot.sent == []
        after_restart.close()
    finally:
        try:
            reopened.close()
        except Exception:
            pass


def test_deletion_targets_do_not_cross_between_owner_response_and_confirmation(
    tmp_path, monkeypatch
):
    db = Database(str(tmp_path / "t.sqlite3"))
    try:
        oid = _pending_row(db, ids=(11, 12))
        monkeypatch.setattr(outbox, "schedule_delivery_cleanup", lambda *a, **k: None)

        # R2: عرض سابق متتبَّع للشات (رسالة 300) — ممنوع يتأثر بتنظيف دفعة المالك.
        generation, _ = db.begin_response_input(CHAT, None, outbox.now_iso())
        assert db.record_response_message(CHAT, generation, 300, outbox.now_iso())

        bot = RecordingBot(message_id=700)
        _submit(db, bot, oid, RecordingClient())
        asyncio.run(_run_persisted_cleanup(db, bot, oid, sleep=_no_sleep))

        deleted_ids = {message_id for _, message_id in bot.deleted}
        assert deleted_ids == {700, 11, 12}
        assert 300 not in deleted_ids  # رسالة العرض (R2) مااتلمستش

        item = db.get_outbox(oid)
        assert item.telegram_message_ids == (11, 12)  # التأكيد مش جزء من رسائل المالك
        assert item.ack_message_ids == ()
    finally:
        db.close()
