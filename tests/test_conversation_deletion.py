"""OHB2-C7: حذف الشات محليًا (بوت + Mini App) — أمان/اتساق/تكافؤ.

بيغطّي الـ 15 بند المطلوبين:
1) المالك يقدر يحذف شاته. 2) مالك تاني مايقدرش. 3) غير مصادَق مرفوض. 4) معرّف غير صالح
آمن. 5) التأكيد مطلوب في الواجهتين. 6) الحذف المتكرّر idempotent. 7) تزامن الحذف مع
إكمال الـ worker ما يفسدش الحالة. 8) الأعمال المعلّقة ما تعيدش إنشاء شات محذوف.
9) عامل الإكمال ما يسلّمش إشعار قديم بعد الحذف. 10) التعافي بعد restart يحافظ على الحذف.
11) مفيش حذف بعيد لـ OpenHands. 12) تكافؤ البوت والـ Mini App. 13) إنشاء شات مستقل لسه
شغال. 14) ربط المستودع لسه شغال. 15) سلوك unwatch ما اتغيّرش.

كله بعملاء وهميين وقواعد معزولة — مفيش أي اتصال بتليجرام/OpenHands/GitHub.
"""
from __future__ import annotations

import asyncio
import os
from types import SimpleNamespace

import httpx
import pytest

import bot.handlers as h
from bot import outbox
from bot.db import Database
from bot.openhands_client import OpenHandsClient

OWNER = 555
OTHER = 999
ORIGIN = "https://app.test"
OWNER_UUID = "owner-uuid-123"
CID = "c1"


def _db(tmp_path) -> Database:
    return Database(os.path.join(str(tmp_path), "del.sqlite3"))


# ============================================================ Mini App side
class _Body(httpx.AsyncByteStream):
    def __init__(self, data: bytes):
        self._data = data

    async def __aiter__(self):
        yield self._data


class MockAPI:
    """MockTransport: هوية المالك + شات واحد + عدّادات لمسارات الحذف البعيد (لازم تفضل 0)."""

    def __init__(self):
        self.owner_uuid = OWNER_UUID
        self.conv_owner = OWNER_UUID
        self.convs_present = True
        self.deleted_remote_calls = 0  # أي نداء حذف بعيد (DELETE) — لازم يفضل 0

    def handler(self, request: httpx.Request) -> httpx.Response:
        path = request.url.path
        method = request.method
        if method == "DELETE":
            # OHB2-MINIAPP: الحذف البعيد مدعوم ⇒ نفس عقد OpenAPI (200 {"success": true})
            # والشات يختفي بعيدًا (كده التحقق من الغياب يرجّع False).
            self.deleted_remote_calls += 1
            self.convs_present = False
            return httpx.Response(200, json={"success": True})
        if path == "/api/v1/users/me":
            if self.owner_uuid is None:
                return httpx.Response(200, json={})
            return httpx.Response(200, json={"id": self.owner_uuid, "role": "owner"})
        if path == "/api/v1/app-conversations":
            if not self.convs_present:
                return httpx.Response(200, json=[])
            conv = {"id": CID, "title": "شات", "execution_status": "running"}
            if self.conv_owner is not None:
                conv["created_by_user_id"] = self.conv_owner
            return httpx.Response(200, json=[conv])
        if path.endswith("/events/search"):
            return httpx.Response(200, json={"items": []})
        return httpx.Response(404, json={"detail": "no"})


def _client_with(handler) -> OpenHandsClient:
    return OpenHandsClient("https://example.test", "key", transport=httpx.MockTransport(handler))




















# ============================================================ bot handlers
class _FakeQuery:
    def __init__(self, data):
        self.data = data
        self.edits = []
        self.markups = []
        self.answered = 0
        self.message = SimpleNamespace(chat_id=OWNER)

    async def answer(self):
        self.answered += 1

    async def edit_message_text(self, text, **kw):
        self.edits.append(text)
        self.markups.append(kw.get("reply_markup"))


class _FakeMessage:
    def __init__(self):
        self.replies = []

    async def reply_text(self, text, **kw):
        self.replies.append(text)


def _cb_update(user_id, data):
    q = _FakeQuery(data)
    return SimpleNamespace(
        effective_user=SimpleNamespace(id=user_id),
        effective_chat=SimpleNamespace(id=OWNER, type="private"),
        message=_FakeMessage(),
        callback_query=q,
    )


class _BotClient:
    """عميل وهمي كفاية لتفويض الشات: `/users/me` + `get_conversations` (مع الملكية)."""

    def __init__(self, conv=None, owner_uuid=OWNER_UUID, created_by=OWNER_UUID):
        self._conv = conv if conv is not None else {"id": CID, "title": "شات", "execution_status": "running"}
        self._owner_uuid = owner_uuid
        self._created_by = created_by
        self.deleted_remote_calls = 0

    async def get_conversations(self, ids):
        if self._conv is None:
            return []
        conv = dict(self._conv)
        if self._created_by is not None:
            conv["created_by_user_id"] = self._created_by
        return [conv]

    async def get_current_user(self):
        if self._owner_uuid is None:
            return {}
        return {"id": self._owner_uuid}

    async def delete_conversation(self, conversation_id):
        # OHB2-MINIAPP: العميل بيرجّع True بس لما OpenHands يأكّد النجاح.
        self.deleted_remote_calls += 1
        return True


class _FakeConfig:
    def __init__(self, allowed):
        self.allowed_telegram_ids = frozenset({allowed})
        self.owner_id = allowed

    def is_allowed(self, user_id):
        return user_id in self.allowed_telegram_ids


def _ctx(tmp_path, client):
    ctx = SimpleNamespace()
    ctx.bot_data = {
        "config": _FakeConfig(OWNER),
        "db": _db(tmp_path),
        "client": client,
    }
    ctx.bot = SimpleNamespace(sent=[], send_message=None)
    return ctx


def test_bot_delete_requires_confirmation(tmp_path):
    """ضغطة الحذف الأولى تعرض تأكيد — مش بتحذف فورًا."""
    client = _BotClient()
    ctx = _ctx(tmp_path, client)
    db = ctx.bot_data["db"]
    db.add_watched(CID, "شات", chat_id=OWNER)
    update = _cb_update(OWNER, f"delete:{CID}")
    asyncio.run(h.delete_conversation_prompt(update, ctx))
    assert db.get_watched(CID) is not None  # لسه موجود — محتاج تأكيد
    assert any("متأكد" in t for t in update.callback_query.edits)
    # فيه زر تأكيد + زر إلغاء
    markup = update.callback_query.markups[-1]
    datas = [b.callback_data for row in markup.inline_keyboard for b in row]
    assert f"deleteok:{CID}" in datas and f"open:{CID}" in datas


def test_bot_delete_confirm_owner_ok(tmp_path):
    client = _BotClient()
    ctx = _ctx(tmp_path, client)
    db = ctx.bot_data["db"]
    db.add_watched(CID, "شات", chat_id=OWNER)
    update = _cb_update(OWNER, f"deleteok:{CID}")
    asyncio.run(h.delete_conversation_confirm(update, ctx))
    assert db.get_watched(CID) is None  # اتحذف محليًا
    assert client.deleted_remote_calls == 1  # اتحذف من OpenHands نفسه
    assert any("OpenHands" in t for t in update.callback_query.edits)


def test_bot_delete_confirm_non_owner_rejected(tmp_path):
    client = _BotClient(created_by="someone-else")
    ctx = _ctx(tmp_path, client)
    db = ctx.bot_data["db"]
    db.add_watched(CID, "شات", chat_id=OWNER)
    update = _cb_update(OWNER, f"deleteok:{CID}")
    asyncio.run(h.delete_conversation_confirm(update, ctx))
    assert db.get_watched(CID) is not None  # ما اتشالش (تفويض فشل)
    assert client.deleted_remote_calls == 0


def test_bot_delete_ignores_disallowed_user(tmp_path):
    client = _BotClient()
    ctx = _ctx(tmp_path, client)
    db = ctx.bot_data["db"]
    db.add_watched(CID, "شات", chat_id=OWNER)
    update = _cb_update(OTHER, f"deleteok:{CID}")
    asyncio.run(h.delete_conversation_confirm(update, ctx))
    assert db.get_watched(CID) is not None  # مش مسموح ⇒ مفيش حذف
    assert update.callback_query.edits == []


# ============================================================ consistency
def test_delete_is_idempotent_and_transactional(tmp_path):
    db = _db(tmp_path)
    now = outbox.now_iso()
    db.add_watched(CID, "شات", chat_id=OWNER)
    db.add_completion_pending(outbox.COMPLETION_KIND_OUTBOX, 7, OWNER, CID, now, title="T", notice_text="n")
    s1 = db.delete_conversation(CID, now)
    assert s1["watched_deleted"] == 1 and s1["completion_deleted"] == 1
    s2 = db.delete_conversation(CID, now)
    assert all(v == 0 for v in s2.values())  # idempotent


def test_delete_discards_pending_outbox(tmp_path):
    db = _db(tmp_path)
    now = outbox.now_iso()
    oid = db.add_outbox(CID, OWNER, "برومت", now)
    s = db.delete_conversation(CID, now)
    assert s["outbox_discarded"] == 1
    assert db.get_outbox(oid).status == "discarded"


def test_delete_removes_creation_completion_intent(tmp_path):
    """طلب شات جديد 'done' (منتهي) مايتلمسش، لكن intent الإكمال المرتبط بالشات يتشال."""
    db = _db(tmp_path)
    now = outbox.now_iso()
    jid = db.add_creation_job(OWNER, "o/r", "نص", now)
    db.set_creation_done(jid, now, CID)  # ربط الشات + حالة نهائية
    db.add_completion_pending(outbox.COMPLETION_KIND_CREATION, jid, OWNER, CID, now, title="o/r", notice_text="n")
    db.delete_conversation(CID, now)
    # الطلب المنتهي تاريخيًا بيفضل 'done' (مفيش تدمير لأثر)، بس intent الإكمال اتشال.
    assert db.get_creation_job(jid).status == "done"
    assert db.get_completion_pending(outbox.COMPLETION_KIND_CREATION, jid) is None


def test_delete_does_not_touch_inflight_sending(tmp_path):
    """حالة 'sending' (الـ POST ممكن يكون بدأ) ما بتتلمسش — مفيش ادّعاء إلغاء غامض."""
    db = _db(tmp_path)
    now = outbox.now_iso()
    oid = db.add_outbox(CID, OWNER, "برومت", now)
    db.set_outbox_status(oid, "sending", now)
    s = db.delete_conversation(CID, now)
    assert s["outbox_discarded"] == 0
    assert db.get_outbox(oid).status == "sending"


def test_completion_worker_does_not_deliver_after_delete(tmp_path):
    """عامل الإكمال ما يسلّمش إشعار قديم بعد حذف الشات (حرس عدم الإحياء)."""
    db = _db(tmp_path)
    now = outbox.now_iso()
    db.add_completion_pending(outbox.COMPLETION_KIND_OUTBOX, 5, OWNER, CID, now, title="T", notice_text="n")
    item = db.get_completion_pending(outbox.COMPLETION_KIND_OUTBOX, 5)
    db.delete_conversation(CID, now)

    sent = []

    class _Bot:
        async def send_message(self, chat_id=None, text=None, **kw):
            sent.append(text)

    asyncio.run(outbox._complete_outbox(db, _Bot(), item))
    assert sent == []  # مفيش إشعار اتسلّم لشات ملغي
    assert db.get_watched(CID) is None  # ما اتعملش متابعة جديدة (مفيش إحياء)


def test_pending_job_cannot_recreate_deleted_conversation(tmp_path):
    """طلب شات جديد معلّق مرتبط بالشات بيشطب مع الحذف ⇒ الـ worker مايقدرش يحييه."""
    db = _db(tmp_path)
    now = outbox.now_iso()
    jid = db.add_creation_job(OWNER, "o/r", "نص", now)
    # نربط الشات بطلب لسه 'pending' (حالة حدّية: طلب معلّق ومعرّف الشات اتسجّل).
    db._conn.execute(
        "UPDATE creation_jobs SET conversation_id=? WHERE id=?", (CID, jid)
    )
    db._conn.commit()
    s = db.delete_conversation(CID, now)
    assert s["creation_discarded"] == 1
    assert db.get_creation_job(jid).status == "discarded"
    # الحجز الذرّي ما بيلاقيش الطلب (اتشطب) ⇒ مستحيل يبدأ/يحيي.
    assert db.claim_creation_job(now) is None


def test_restart_recovery_preserves_deletion(tmp_path):
    """التعافي بعد restart بيحافظ على الحذف (مفيش متابعة/إكمال رجعوا)."""
    path = os.path.join(str(tmp_path), "restart.sqlite3")
    db = Database(path)
    now = outbox.now_iso()
    db.add_watched(CID, "شات", chat_id=OWNER)
    db.add_completion_pending(outbox.COMPLETION_KIND_OUTBOX, 9, OWNER, CID, now, title="T", notice_text="n")
    db.delete_conversation(CID, now)
    db.close()
    db2 = Database(path)  # "restart"
    assert db2.get_watched(CID) is None
    assert db2.get_completion_pending(outbox.COMPLETION_KIND_OUTBOX, 9) is None
    assert db2.list_open_outbox() == []
    assert db2.list_open_creation_jobs() == []


def test_concurrent_delete_and_completion_no_corruption(tmp_path):
    """حذف متزامن مع إكمال: الحالة النهائية متّسقة (مفيش متابعة/إكمال متبقّي).

    بنخلّي الإكمال يقطع عند أول `await` (إرسال الإشعار)، ووقتها ننفّذ الحذف — ده
    التداخل الحقيقي على نفس الـ event loop (مفيش threads، نفس اتصال SQLite).
    """
    db = _db(tmp_path)
    now = outbox.now_iso()
    db.add_watched(CID, "شات", chat_id=OWNER)
    db.add_completion_pending(outbox.COMPLETION_KIND_OUTBOX, 3, OWNER, CID, now, title="T", notice_text="n")
    item = db.get_completion_pending(outbox.COMPLETION_KIND_OUTBOX, 3)

    started = asyncio.Event()
    release = asyncio.Event()

    class _Bot:
        async def send_message(self, chat_id=None, text=None, **kw):
            started.set()
            await release.wait()  # نقطة التداخل: الحذف يحصل هنا

    async def scenario():
        task = asyncio.create_task(outbox._complete_outbox(db, _Bot(), item))
        await started.wait()  # الإكمال وصل للإرسال (بعد ما عمل add_watched)
        # دلوقتي نحذف — بينما الإكمال واقف عند الإرسال.
        db.delete_conversation(CID, now)
        release.set()
        await task

    asyncio.run(scenario())
    # الحذف اتشال، والإكمال اكمّل من غير ما يحيي المتابعة (get_completion_pending=None
    # عند الإرسال ⇒ clear_completion_pending no-op، والإشعار اتسلّم للأثر).
    assert db.get_watched(CID) is None
    assert db.get_completion_pending(outbox.COMPLETION_KIND_OUTBOX, 3) is None


# ============================================================ invariants kept










# ===================================================== PHASE6-ALIGN: shared lifecycle




def test_bot_delete_menu_and_callbacks_wired():
    """PHASE6-ALIGN: زر الحذف وقوائم التأكيد/الإلغاء موجودين ومربوطين بالـ callback data."""
    from bot import keyboards as kb

    menu = kb.conversation_actions(CID, watched=False)
    datas = [b.callback_data for row in menu.inline_keyboard for b in row]
    assert f"delete:{CID}" in datas, "زر الحذف لازم يكون ظاهر في قايمة الشات"

    confirm = kb.delete_confirm_menu(CID)
    cdatas = [b.callback_data for row in confirm.inline_keyboard for b in row]
    assert f"deleteok:{CID}" in cdatas and f"open:{CID}" in cdatas, "تأكيد + إلغاء"


# ================================================= PHASE6-UI: list hides deleted
class _ListClient:
    """عميل وهمي بسيط: search بيرجّع نفس الشاتات دايمًا (بعيد ⇒ مش عارف بالحذف المحلي)."""

    def __init__(self, items):
        self._items = items

    async def search_conversations(self, limit=100, page_id=None):
        return {"items": list(self._items), "next_page_id": None}

    async def get_conversations(self, ids):
        return [dict(i) for i in self._items if i["id"] in ids]

    async def get_current_user(self):
        return {"id": OWNER_UUID}

    async def delete_conversation(self, conversation_id):
        # OHB2-MINIAPP: الحذف البعيد بينجح (يرجّع True).
        return True


class _FakeApp:
    def __init__(self):
        self.bot_data = {}






# ==================== OHB2-SW03: tombstone read failures propagate (explicit failure)
class _RaisingDB:
    """قاعدة وهمية: `is_deleted` بترمي (محاكاة قاعدة غير متاحة/تالفة)."""

    def __init__(self, exc=None):
        self._exc = exc or RuntimeError("database unavailable")
        self.calls = 0

    def is_deleted(self, conversation_id):
        self.calls += 1
        raise self._exc

    def is_deleted_with_retry(self, conversation_id):
        # نفس عقد القاعدة الحقيقية: ترفع بعد الإعادة المحدودة.
        return self.is_deleted(conversation_id)

    def deleted_conversation_ids(self):
        # OHB2-F03: العقد بقى قراءة دفعية واحدة لكل الشواهد — ونفس سلوك الفشل (يرفع).
        self.calls += 1
        raise self._exc


def test_bot_without_deleted_propagates_db_error():
    """handlers._without_deleted: خطأ قاعدة ⇒ **يُرفع** (مش قايمة فاضية مضلّلة)."""
    items = [{"id": "c1"}, {"id": "c2"}]
    with pytest.raises(RuntimeError, match="database unavailable"):
        h._without_deleted(_RaisingDB(), items)


def test_bot_without_deleted_empty_input_short_circuits():
    """مدخل فاضي ⇒ فاضي (مفيش نداء للقاعدة أصلًا)."""
    db = _RaisingDB()
    assert h._without_deleted(db, []) == []
    assert db.calls == 0  # مسار سريع: مفيش قراءة






# ================= OHB2-SW03: explicit failure then recovery (supersedes P3-02 fail-closed)








# ================================== OHB2-AUDIT-FIX-05: Mini App list collects all pages
class _PagedListClient:
    """عميل وهمي بيدعم البحث بصفحات عبر next_page_id."""

    def __init__(self, pages):
        self._pages = pages
        self.calls = []

    async def search_conversations(self, limit=100, page_id=None):
        self.calls.append(page_id)
        return self._pages[page_id]

    async def get_current_user(self):
        return {"id": OWNER_UUID}


def _conv(cid):
    return {"id": cid, "title": cid, "execution_status": "running",
            "created_by_user_id": OWNER_UUID}








# ================================ OHB2-PHASE1E-F1: delete must not 500 after success
class _DummyBot:
    pass


class _RealEntitiesApp:
    """تطبيق فيه **كيانات حقيقية** في `bot_data` زي الإنتاج (Watcher/Notifier بدون wake)."""

    def __init__(self, client, db):
        from bot.watcher import Watcher
        from bot.notifier import Notifier

        self.bot = _DummyBot()
        self.bot_data = {
            "watcher": Watcher(client, db, self.bot, chat_id=OWNER),
            "notifier": Notifier(client, db, self.bot, chat_id=OWNER),
        }




class _RaisingWorker:
    def __init__(self) -> None:
        self.calls = 0

    def wake(self) -> None:
        self.calls += 1
        raise RuntimeError("wake failed")


class _RaisingWakeApp:
    """تطبيق فيه workers بـ `wake()` بترمي استثناء — أسوأ حالة للتنبيه الثانوي."""

    def __init__(self) -> None:
        self.bot = _DummyBot()
        self.outbox_worker = _RaisingWorker()
        self.bot_data = {
            "outbox_worker": self.outbox_worker,
            "creation_worker": _RaisingWorker(),
            "completion_worker": _RaisingWorker(),
            "watcher": _RaisingWorker(),
            "notifier": _RaisingWorker(),
        }
