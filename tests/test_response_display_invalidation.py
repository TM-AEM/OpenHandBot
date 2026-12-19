"""OHB2-AUTO-AGENT-REPLY-INVALIDATION-ON-OWNER-INPUT-R2.

عرض رد الـ agent عنصر **مؤقت**: أول مدخل مالك جديد (برومت/أمر/نص عادي/مرفق) بيحذف
كل رسائل العرض السابق قبل أي معالجة، وبيبدأ جيل جديد يمنع تسليم أي جزء قديم.

كل الاختبارات ببدائل (fakes): مفيش أي نداء Telegram/OpenHands إنتاجي.
"""
from __future__ import annotations

import asyncio
from types import SimpleNamespace

from telegram.error import BadRequest, Forbidden, TelegramError

from bot import response_display
from bot.db import Database
from bot.notifier import Notifier
from bot.polling import TelegramPoller

CHAT = 1


# ---------------------------------------------------------------- fakes
class FakeMessage:
    def __init__(self, message_id: int) -> None:
        self.message_id = message_id


class FakeBot:
    """بوت وهمي: كل إرسال بيرجّع معرّف جديد، وكل حذف بيتسجّل بالترتيب."""

    def __init__(
        self, *, next_id: int = 100, delete_errors=None, on_send=None, on_delete=None
    ) -> None:
        self._next_id = next_id
        self.sent: list[tuple[int, str]] = []
        self.documents: list[tuple[int, object]] = []
        self.deleted: list[tuple[int, int]] = []
        self.delete_errors = dict(delete_errors or {})
        self.on_send = on_send
        self.on_delete = on_delete
        self.events: list[tuple[str, int | None]] = []

    async def send_message(self, chat_id=None, text=None, parse_mode=None, **kw):
        message_id = self._next_id
        self._next_id += 1
        self.sent.append((chat_id, text))
        self.events.append(("send", message_id))
        if self.on_send is not None:
            self.on_send(chat_id, message_id)
        return FakeMessage(message_id)

    async def send_document(self, chat_id=None, document=None, **kw):
        message_id = self._next_id
        self._next_id += 1
        self.documents.append((chat_id, document))
        self.events.append(("document", message_id))
        return FakeMessage(message_id)

    async def delete_message(self, chat_id=None, message_id=None):
        self.events.append(("delete", message_id))
        if self.on_delete is not None:
            await self.on_delete(chat_id, message_id)
        exc = self.delete_errors.get(message_id)
        if exc is not None:
            raise exc
        self.deleted.append((chat_id, message_id))


class FakeQueue:
    def __init__(self, bot: FakeBot) -> None:
        self.items = []
        self._bot = bot

    async def put(self, update):
        self.items.append(update)
        self._bot.events.append(("put", getattr(update, "update_id", None)))

    async def join(self):
        return None


class FakeApplication:
    def __init__(self, bot: FakeBot) -> None:
        self.bot = bot
        self.update_queue = FakeQueue(bot)


class FakeClient:
    def __init__(self, items, replies=None) -> None:
        self.items = items
        self.replies = replies or {}

    async def search_conversations(self, limit=20, page_id=None):
        return {"items": self.items, "next_page_id": None}

    async def get_final_reply(self, conversation_id):
        return self.replies.get(conversation_id)


def _poller(db, bot) -> TelegramPoller:
    return TelegramPoller(FakeApplication(bot), db)


def _update(update_id: int, chat_id: int = CHAT, **message_attrs):
    message = SimpleNamespace(**message_attrs) if message_attrs else SimpleNamespace(text="أي نص")
    return SimpleNamespace(
        update_id=update_id, message=message, effective_chat=SimpleNamespace(id=chat_id)
    )


def _db(tmp_path, name="r2.sqlite3") -> Database:
    return Database(str(tmp_path / name))


def _deliver(tmp_path, bot, *, reply="التقرير النهائي", status="finished", chat_id=CHAT):
    """تسليم عرض اكتمال عبر المُبلّل الحقيقي (بنفس مسار الإنتاج)."""
    db = _db(tmp_path)
    db.upsert_notification_state("c1", status="running", notified_status="running", updated_at="t")
    client = FakeClient(
        [{"id": "c1", "title": "c1", "execution_status": status}], {"c1": reply}
    )
    notifier = Notifier(client, db, bot, chat_id=chat_id, base_url="https://app.test")
    asyncio.run(notifier.tick())
    return db


# ---------------------------------------------------------------- 1-4 ingress
def test_new_prompt_deletes_previous_final_response(tmp_path):
    bot = FakeBot()
    db = _deliver(tmp_path, bot)
    assert db.get_response_display(CHAT)[1] == (100,)

    asyncio.run(_poller(db, bot).dispatch_and_wait(_update(2, text="اعمل حاجة جديدة")))

    assert (CHAT, 100) in bot.deleted
    assert db.get_response_display(CHAT)[1] == ()
    db.close()


def test_ordinary_non_prompt_text_deletes_previous_response(tmp_path):
    bot = FakeBot()
    db = _deliver(tmp_path, bot)

    asyncio.run(_poller(db, bot).dispatch_and_wait(_update(3, text="كلام عادي مش برومت")))

    assert (CHAT, 100) in bot.deleted
    db.close()


def test_command_deletes_before_command_processing(tmp_path):
    bot = FakeBot()
    db = _deliver(tmp_path, bot)

    asyncio.run(_poller(db, bot).dispatch_and_wait(_update(4, text="/status")))

    # الحذف اتنفّذ **قبل** ما التحديث يوصل للطابور (أي handler).
    delete_at = bot.events.index(("delete", 100))
    put_at = bot.events.index(("put", 4))
    assert delete_at < put_at
    db.close()


def test_attachment_message_deletes_before_attachment_processing(tmp_path):
    bot = FakeBot()
    db = _deliver(tmp_path, bot)

    update = _update(5, document=SimpleNamespace(file_id="f1"), caption=None)
    asyncio.run(_poller(db, bot).dispatch_and_wait(update))

    assert (CHAT, 100) in bot.deleted
    delete_at = bot.events.index(("delete", 100))
    assert delete_at < bot.events.index(("put", 5))
    db.close()


def test_callback_query_does_not_invalidate(tmp_path):
    # القرار: الكولباك مش «رسالة مالك» ⇒ مش بيمسح العرض (الرسالة اللي قبله مسحت أصلًا).
    bot = FakeBot()
    db = _deliver(tmp_path, bot)
    update = SimpleNamespace(update_id=6, message=None, effective_chat=SimpleNamespace(id=CHAT))

    asyncio.run(_poller(db, bot).dispatch_and_wait(update))

    assert bot.deleted == []
    assert db.get_response_display(CHAT)[1] == (100,)
    db.close()


# ---------------------------------------------------------------- 5-6 parts
def test_multipart_response_all_parts_are_deleted(tmp_path):
    bot = FakeBot()
    db = _deliver(tmp_path, bot, reply="ا" * 5000)
    ids = db.get_response_display(CHAT)[1]
    assert len(ids) >= 2

    asyncio.run(_poller(db, bot).dispatch_and_wait(_update(7, text="جديد")))

    for message_id in ids:
        assert (CHAT, message_id) in bot.deleted
    assert db.get_response_display(CHAT)[1] == ()
    db.close()


def test_document_fallback_response_is_deleted(tmp_path):
    bot = FakeBot()
    db = _deliver(tmp_path, bot, reply="ب" * 20000)
    assert len(bot.documents) == 1
    ids = db.get_response_display(CHAT)[1]
    assert ids == (100,)

    asyncio.run(_poller(db, bot).dispatch_and_wait(_update(8, text="جديد")))

    assert (CHAT, 100) in bot.deleted
    db.close()


# ---------------------------------------------------------------- 7 isolation
def test_unrelated_notifications_are_not_deleted(tmp_path):
    bot = FakeBot()
    db = _deliver(tmp_path, bot, status="error", reply=None)
    assert db.get_response_display(CHAT) is None  # مش عرض رد ⇒ مش متتبَّع

    asyncio.run(_poller(db, bot).dispatch_and_wait(_update(9, text="جديد")))

    assert bot.deleted == []
    db.close()


def test_multiple_conversations_do_not_cross_delete(tmp_path):
    bot = FakeBot()
    db = _deliver(tmp_path, bot)
    other_generation = db.begin_response_input(2, 1, "t")[0]
    db.record_response_message(2, other_generation, 900, "t")

    asyncio.run(_poller(db, bot).dispatch_and_wait(_update(10, chat_id=CHAT, text="جديد")))

    assert (CHAT, 100) in bot.deleted
    assert (2, 900) not in bot.deleted
    assert db.get_response_display(2)[1] == (900,)

    asyncio.run(_poller(db, bot).dispatch_and_wait(_update(11, chat_id=2, text="جديد")))
    assert (2, 900) in bot.deleted
    db.close()


# ---------------------------------------------------------------- 8 duplicates
def test_duplicate_owner_update_is_idempotent(tmp_path):
    bot = FakeBot()
    db = _deliver(tmp_path, bot)
    poller = _poller(db, bot)
    update = _update(12, text="مرة واحدة")

    asyncio.run(poller.dispatch_and_wait(update))
    generation = db.get_response_display(CHAT)[0]
    asyncio.run(poller.dispatch_and_wait(update))

    assert bot.events.count(("delete", 100)) == 1
    assert db.get_response_display(CHAT)[0] == generation
    db.close()


# ---------------------------------------------------------------- 9-10 races
def test_input_during_delivery_invalidates_old_generation(tmp_path):
    db = _db(tmp_path)

    def on_send(chat_id, message_id):
        if message_id == 100:  # أول جزء اتبعت ⇒ المالك بعت حاجة جديدة
            db.begin_response_input(chat_id, 77, "t")

    bot = FakeBot(on_send=on_send)
    db.upsert_notification_state("c1", status="running", notified_status="running", updated_at="t")
    client = FakeClient([{"id": "c1", "execution_status": "finished"}], {"c1": "ا" * 5000})
    notifier = Notifier(client, db, bot, chat_id=CHAT, base_url="https://app.test")

    asyncio.run(notifier.tick())

    # الجزء الأول اتشال فورًا، والتاني ما اتبعتش خالص.
    assert len(bot.sent) == 1
    assert (CHAT, 100) in bot.deleted
    assert db.get_response_display(CHAT)[1] == ()
    db.close()


def test_stale_response_cannot_be_recorded_after_invalidation(tmp_path):
    bot = FakeBot()
    db = _db(tmp_path)
    stale_generation = db.response_generation(CHAT)
    db.begin_response_input(CHAT, 88, "t")

    kept = asyncio.run(
        response_display.track_response_part(db, bot, CHAT, stale_generation, 777, "t")
    )

    assert kept is False
    assert (CHAT, 777) in bot.deleted
    assert db.get_response_display(CHAT)[1] == ()
    db.close()


# ---------------------------------------------------------------- 11 restart
def test_restart_preserves_tracking(tmp_path):
    bot = FakeBot()
    db = _deliver(tmp_path, bot)
    db.close()
    path = str(tmp_path / "r2.sqlite3")

    reopened = Database(path)
    asyncio.run(_poller(reopened, bot).dispatch_and_wait(_update(13, text="بعد إعادة التشغيل")))

    assert (CHAT, 100) in bot.deleted
    assert reopened.get_response_display(CHAT)[1] == ()
    reopened.close()


# ---------------------------------------------------------------- 12-15 failures
def test_deletion_failure_does_not_block_new_message(tmp_path):
    bot = FakeBot(delete_errors={100: BadRequest("Message can't be deleted")})
    db = _deliver(tmp_path, bot)
    poller = _poller(db, bot)

    asyncio.run(poller.dispatch_and_wait(_update(14, text="رسالة جديدة")))

    # الرسالة الجديدة عدّت للطابور رغم فشل الحذف.
    assert [u.update_id for u in poller.application.update_queue.items] == [14]
    # الحذف فشل ⇒ بيتسجّل بصراحة، والرسالة الجديدة عدّت عادي.
    generation, ids, error = db.get_response_display(CHAT)
    assert ids == ()
    assert error and "failed=1/1" in error
    db.close()


def test_response_without_tracked_ids_is_safe(tmp_path):
    bot = FakeBot()
    db = _db(tmp_path)

    asyncio.run(_poller(db, bot).dispatch_and_wait(_update(15, text="جديد")))

    assert bot.deleted == []
    assert db.get_response_display(CHAT) == (1, (), None)
    db.close()


def test_48_hour_restriction_is_reported_and_not_retried(tmp_path):
    bot = FakeBot(delete_errors={100: BadRequest("Message can't be deleted")})
    db = _deliver(tmp_path, bot)

    asyncio.run(_poller(db, bot).dispatch_and_wait(_update(16, text="جديد")))

    assert bot.events.count(("delete", 100)) == 1  # محاولة واحدة، مفيش إعادة
    _, ids, error = db.get_response_display(CHAT)
    assert ids == ()
    assert error is not None
    db.close()


def test_already_deleted_message_is_idempotent_success(tmp_path):
    bot = FakeBot(delete_errors={100: BadRequest("Message to delete not found")})
    db = _deliver(tmp_path, bot)

    asyncio.run(_poller(db, bot).dispatch_and_wait(_update(17, text="جديد")))

    _, ids, error = db.get_response_display(CHAT)
    assert ids == ()
    assert error is None  # «مش موجودة» = نجاح فعلي، مش فشل
    db.close()


def test_delete_error_classification():
    assert response_display.classify_delete_error(
        BadRequest("Message to delete not found")
    ) == "already_gone"
    assert response_display.classify_delete_error(
        BadRequest("Message can't be deleted")
    ) == "permanent"
    assert response_display.classify_delete_error(Forbidden("bot is not a member")) == "permanent"
    assert response_display.classify_delete_error(TelegramError("boom")) == "transient"


def test_invalidation_failure_never_raises(tmp_path, monkeypatch):
    bot = FakeBot()
    db = _db(tmp_path)

    def boom(*args, **kwargs):
        raise RuntimeError("db down")

    monkeypatch.setattr(db, "begin_response_input", boom)
    poller = _poller(db, bot)

    asyncio.run(poller.dispatch_and_wait(_update(18, text="جديد")))

    assert [u.update_id for u in poller.application.update_queue.items] == [18]
    db.close()


# ------------------------------------------------ R2-01 stale / redelivery gate
def _seed_input_and_response(tmp_path, bot, update_id: int):
    """Record a durable processed input then deliver its tracked response."""
    seed = _db(tmp_path)
    now = "2026-12-19T08:00:00+00:00"
    assert seed.begin_response_input(CHAT, update_id, now) is not None
    assert seed.mark_update_processed(update_id, now) is True
    seed.close()
    return _deliver(tmp_path, bot)


def test_older_update_does_not_invalidate_newer_response(tmp_path):
    bot = FakeBot()
    db = _seed_input_and_response(tmp_path, bot, 12)
    assert db.get_response_display(CHAT)[1] == (100,)
    generation = db.get_response_display(CHAT)[0]

    asyncio.run(_poller(db, bot).dispatch_and_wait(_update(11, text="قديم")))

    assert bot.deleted == []
    assert db.get_response_display(CHAT)[0] == generation
    assert db.get_response_display(CHAT)[1] == (100,)
    db.close()


def test_processed_update_redelivered_while_ack_stalled(tmp_path):
    bot = FakeBot()
    db = _seed_input_and_response(tmp_path, bot, 12)
    now = "2026-12-19T08:00:00+00:00"
    db.mark_update_processed(11, now)
    db.set_setting(Database.ACK_BOUNDARY_KEY, "10")  # acknowledgment stalled below 11
    generation = db.get_response_display(CHAT)[0]

    asyncio.run(_poller(db, bot).dispatch_and_wait(_update(11, text="إعادة تسليم")))

    assert bot.deleted == []
    assert db.get_response_display(CHAT)[0] == generation
    assert db.get_response_display(CHAT)[1] == (100,)
    db.close()


def test_processed_update_is_rejected_even_above_last_input(tmp_path):
    bot = FakeBot()
    db = _seed_input_and_response(tmp_path, bot, 12)
    db.mark_update_processed(15, "2026-12-19T08:01:00+00:00")
    generation = db.get_response_display(CHAT)[0]

    asyncio.run(_poller(db, bot).dispatch_and_wait(_update(15, text="مكرر")))

    # 15 > 12 would pass an ordering-only check; durable processed_updates rejects it.
    assert bot.deleted == []
    assert db.get_response_display(CHAT)[0] == generation
    assert db.get_response_display(CHAT)[1] == (100,)
    db.close()


def test_duplicate_update_after_restart_does_not_invalidate(tmp_path):
    bot = FakeBot()
    db = _seed_input_and_response(tmp_path, bot, 12)
    generation = db.get_response_display(CHAT)[0]
    db.close()
    reopened = Database(str(tmp_path / "r2.sqlite3"))

    asyncio.run(_poller(reopened, bot).dispatch_and_wait(_update(12, text="مكرر")))

    assert bot.deleted == []
    assert reopened.get_response_display(CHAT)[0] == generation
    assert reopened.get_response_display(CHAT)[1] == (100,)
    reopened.close()


def test_genuinely_new_owner_update_invalidates_after_stale_rejection(tmp_path):
    bot = FakeBot()
    db = _seed_input_and_response(tmp_path, bot, 12)
    poller = _poller(db, bot)
    generation = db.get_response_display(CHAT)[0]

    asyncio.run(poller.dispatch_and_wait(_update(11, text="قديم")))
    assert bot.deleted == []

    asyncio.run(poller.dispatch_and_wait(_update(13, text="جديد")))

    assert bot.deleted == [(CHAT, 100)]
    assert db.get_response_display(CHAT)[0] == generation + 1
    assert db.get_response_display(CHAT)[1] == ()
    assert [u.update_id for u in poller.application.update_queue.items][-1] == 13
    db.close()


def test_lower_update_after_telegram_random_reset_gap_is_new(tmp_path):
    bot = FakeBot()
    seed = _db(tmp_path)
    seed.begin_response_input(CHAT, 12, "2000-01-01T00:00:00+00:00")
    seed.close()
    db = _deliver(tmp_path, bot)
    generation = db.get_response_display(CHAT)[0]

    # Telegram may choose the next update_id randomly after >= 7 days idle; treat a
    # lower id then as a new lifecycle instead of blocking new owner input forever.
    asyncio.run(_poller(db, bot).dispatch_and_wait(_update(5, text="جديد")))

    assert bot.deleted == [(CHAT, 100)]
    assert db.get_response_display(CHAT)[0] == generation + 1
    assert db.get_response_display(CHAT)[1] == ()
    db.close()


def test_concurrent_older_update_around_invalidation_boundary(tmp_path):
    started = asyncio.Event()
    release = asyncio.Event()

    async def gate(_chat_id, message_id):
        if message_id == 100:
            started.set()
            await release.wait()

    bot = FakeBot(on_delete=gate)
    seed = _db(tmp_path)
    now = "2026-12-19T08:00:00+00:00"
    seed.begin_response_input(CHAT, 12, now)
    seed.mark_update_processed(12, now)
    seed.close()
    db = _deliver(tmp_path, bot)
    generation = db.get_response_display(CHAT)[0]

    async def scenario():
        newer = asyncio.create_task(
            response_display.invalidate_previous_response(
                db, bot, CHAT, update_id=42, now=now
            )
        )
        await started.wait()
        older = await response_display.invalidate_previous_response(
            db, bot, CHAT, update_id=41, now=now
        )
        assert older is None  # rejected while the newer invalidation is in flight
        release.set()
        return await newer

    result = asyncio.run(scenario())
    assert result == generation + 1
    assert bot.deleted == [(CHAT, 100)]
    assert db.get_response_display(CHAT)[0] == generation + 1
    assert db.get_response_display(CHAT)[1] == ()
    last = db._conn.execute(
        "SELECT last_input_update_id FROM agent_response_display WHERE chat_id=?", (CHAT,)
    ).fetchone()
    assert last["last_input_update_id"] == 42
    db.close()


def test_concurrent_new_updates_advance_generation_without_double_delete(tmp_path):
    started = asyncio.Event()
    release = asyncio.Event()

    async def gate(_chat_id, message_id):
        if message_id == 100:
            started.set()
            await release.wait()

    bot = FakeBot(on_delete=gate)
    seed = _db(tmp_path)
    now = "2026-12-19T08:00:00+00:00"
    seed.begin_response_input(CHAT, 12, now)
    seed.close()
    db = _deliver(tmp_path, bot)
    generation = db.get_response_display(CHAT)[0]

    async def scenario():
        first = asyncio.create_task(
            response_display.invalidate_previous_response(
                db, bot, CHAT, update_id=51, now=now
            )
        )
        await started.wait()
        second = await response_display.invalidate_previous_response(
            db, bot, CHAT, update_id=52, now=now
        )
        assert second == generation + 2
        release.set()
        return await first

    first_result = asyncio.run(scenario())
    assert first_result == generation + 1
    assert bot.deleted == [(CHAT, 100)]  # old response deleted once
    assert db.get_response_display(CHAT)[0] == generation + 2
    assert db.get_response_display(CHAT)[1] == ()
    db.close()
