"""OHB2-CHAT-COMMAND-LATENCY-REMEDIATION: تغذية فورية لـ /chat + اكتمال نهائي آمن.

القياس الأساسي (قبل الإصلاح، بدوبلز حتمية): بحث SQLite ~0.004ms وتنسيق العرض
~0.005ms — مهملان؛ التأخير كله انتظار مرحلتين متسلسلتين قبل أي رد مرئي:
تفويض الملكية (`get_conversations` ثم `/users/me` أول مرة فقط) ثم
`get_last_exchange`، وأول رسالة تيليجرام كانت عند نهاية الكل. الإصلاح يرسل
رسالة «جارٍ فتح آخر شات…» فورًا (بعد التأكد أن فيه آخر شات) ثم يعدّل **نفس
الرسالة** لتصبح العرض/الرفض/الخطأ النهائي، مع مسحها كاحتياطي عند فشل التعديل.
"""
from __future__ import annotations

import asyncio
import itertools
import time

import pytest
from telegram.error import BadRequest

import bot.handlers as h
from bot.errors import ApiError, OperationalApiFailure
from tests.test_4b import OpenClient
from tests.test_handlers import make_context, make_update

OWNER = 1
OWNER_UUID = "owner-uuid-123"
_ids = itertools.count(5000)


class StatusMessage:
    """رسالة حالة قابلة للتعديل (تحاكي telegram.Message بالقدر اللازم)."""

    def __init__(self, message_id):
        self.chat_id = 99
        self.message_id = message_id
        self.edits = []
        self.edit_exc = None
        self.reply_markup = None

    async def edit_text(self, text, **kw):
        if self.edit_exc is not None:
            raise self.edit_exc
        self.edits.append((text, kw))
        self.reply_markup = kw.get("reply_markup")
        return self


class ChatMessage:
    """بديل update.message: يسجّل كل reply_text مع طابعه الزمني والرسائل المرسلة."""

    def __init__(self, *, fail_status_send=False):
        self.replies = []
        self.sent_messages = []
        self.reply_times = []
        self.fail_status_send = fail_status_send

    async def reply_text(self, text, **kw):
        if self.fail_status_send and text == h._CHAT_PROCESSING_TEXT:
            raise BadRequest("status send failed")
        self.reply_times.append(time.monotonic())
        self.replies.append(text)
        msg = StatusMessage(next(_ids))
        msg.reply_markup = kw.get("reply_markup")
        self.sent_messages.append(msg)
        return msg


class LatencyClient:
    """OpenHands وهمي بعدّادات وبداية/نهاية مسجّلة وبوابة تحكم حتمية."""

    def __init__(
        self,
        *,
        exists=True,
        title="شات تجريبي",
        created_by=OWNER_UUID,
        identity=OWNER_UUID,
        exchange=("سؤال المستخدم", "رد الوكيل"),
        exchange_exc=None,
        gate=None,
    ):
        self.exists = exists
        self.title = title
        self.created_by = created_by
        self.identity = identity
        self.exchange = exchange
        self.exchange_exc = exchange_exc
        self.gate = gate
        self.counts = {}
        self.exchange_started_at = None
        self.exchange_ended_at = None

    def _count(self, name):
        self.counts[name] = self.counts.get(name, 0) + 1

    async def get_conversations(self, ids):
        self._count("get_conversations")
        if not self.exists:
            return []
        return [{
            "id": ids[0],
            "title": self.title,
            "execution_status": "finished",
            "created_by_user_id": self.created_by,
        }]

    async def get_current_user(self):
        self._count("get_current_user")
        return {"id": self.identity}

    async def get_last_exchange(self, cid):
        self._count("get_last_exchange")
        self.exchange_started_at = time.monotonic()
        if self.gate is not None:
            await self.gate.wait()
        if self.exchange_exc is not None:
            raise self.exchange_exc
        self.exchange_ended_at = time.monotonic()
        return self.exchange

    async def start_conversation(self, *args, **kwargs):
        self._count("start_conversation")
        raise AssertionError("/chat must never create a conversation")

    async def send_message(self, *args, **kwargs):
        self._count("send_message")
        raise AssertionError("/chat must never send a prompt")


def _ctx(tmp_path, client):
    ctx = make_context(OWNER, tmp_path)
    ctx.bot_data["client"] = client
    return ctx


def _chat_update(message=None):
    update = make_update(OWNER, "/chat")
    update.message = message or ChatMessage()
    return update


def _set_last(ctx, conversation_id="A"):
    ctx.bot_data["db"].set_last_accessed_conversation(OWNER, conversation_id)


def test_chat_immediate_feedback_before_delayed_exchange(tmp_path):
    """(1)+(2): status فوري قبل اكتمال الـAPI المتأخر، ونفس الرسالة تُعدَّل للعرض."""
    async def scenario():
        gate = asyncio.Event()
        client = LatencyClient(gate=gate)
        ctx = _ctx(tmp_path, client)
        _set_last(ctx)
        update = _chat_update()

        task = asyncio.create_task(h.chat(update, ctx))
        await asyncio.sleep(0.05)

        assert not task.done()
        assert update.message.replies == [h._CHAT_PROCESSING_TEXT]
        status = update.message.sent_messages[0]
        status_at = update.message.reply_times[0]
        assert status.edits == []

        gate.set()
        await asyncio.wait_for(task, timeout=5)

        assert status_at < (client.exchange_ended_at or status_at + 1)
        assert len(status.edits) == 1
        edited_text, edited_kw = status.edits[0]
        assert "شات تجريبي" in edited_text
        assert edited_kw.get("reply_markup") is not None
        # مفيش رسالة نهائية منفصلة: الـreply_text الوحيد كان رسالة الحالة نفسها.
        assert update.message.replies == [h._CHAT_PROCESSING_TEXT]
        assert client.counts == {
            "get_conversations": 1,
            "get_current_user": 1,
            "get_last_exchange": 1,
        }
        assert ctx.bot_data["db"].get_last_accessed_conversation(OWNER) == "A"
        assert ctx.bot_data["db"].count_outbox() == 0

    asyncio.run(scenario())


def test_chat_success_without_gate_edits_same_message(tmp_path):
    """(2) مسار ناجح فوري: تعديل واحد على نفس الرسالة وبلا حذف للحالة."""
    client = LatencyClient()
    ctx = _ctx(tmp_path, client)
    _set_last(ctx)
    update = _chat_update()

    asyncio.run(h.chat(update, ctx))

    status = update.message.sent_messages[0]
    assert len(update.message.sent_messages) == 1
    assert len(status.edits) == 1
    assert "شات تجريبي" in status.edits[0][0]
    assert (99, status.message_id) not in ctx.bot.deleted
    assert ctx.bot_data["db"].get_last_accessed_conversation(OWNER) == "A"


def test_chat_missing_last_selected_sends_no_status(tmp_path):
    """(3): بلا آخر شات — رد «استخدم /start» مباشرة وبلا أي نداء بعيد أو حالة."""
    client = LatencyClient()
    ctx = _ctx(tmp_path, client)
    update = _chat_update()

    asyncio.run(h.chat(update, ctx))

    assert client.counts == {}
    assert update.message.replies == ["مفيش شات سابق متاح. استخدم /start لاختيار شات."]
    assert h._CHAT_PROCESSING_TEXT not in update.message.replies


def test_chat_conversation_no_longer_exists_edits_status_and_clears(tmp_path):
    """(4): الشات مختفٍ — رسالة الرفض تعدّل الحالة نفسها، والاختيار يُمسح."""
    client = LatencyClient(exists=False)
    ctx = _ctx(tmp_path, client)
    _set_last(ctx)
    update = _chat_update()

    asyncio.run(h.chat(update, ctx))

    status = update.message.sent_messages[0]
    assert len(status.edits) == 1
    assert "الشات مش موجود" in status.edits[0][0]
    assert update.message.replies == [h._CHAT_PROCESSING_TEXT]
    assert client.counts.get("get_last_exchange", 0) == 0
    assert ctx.bot_data["db"].get_last_accessed_conversation(OWNER) is None


def test_chat_ownership_mismatch_edits_status_and_never_fetches_exchange(tmp_path):
    """(5): عدم تطابق الملكية — رفض معروض في الحالة وبلا أي جلب للمحتوى المحمي."""
    client = LatencyClient(created_by="someone-else-uuid")
    ctx = _ctx(tmp_path, client)
    _set_last(ctx)
    update = _chat_update()

    asyncio.run(h.chat(update, ctx))

    status = update.message.sent_messages[0]
    assert len(status.edits) == 1
    assert "مش مسموح لك بالوصول للشات ده" in status.edits[0][0]
    assert client.counts.get("get_last_exchange", 0) == 0
    assert ctx.bot_data["db"].get_last_accessed_conversation(OWNER) is None


def test_chat_exchange_timeout_surfaces_error_and_propagates_operational(tmp_path):
    """(6): مهلة الـAPI (ApiError بلا status، كما يلفّها العميل الحقيقي) — الخطأ
    يُعرض في نفس رسالة الحالة ثم ينتشر OperationalApiFailure كالمعتاد، والحالة
    النهائية (رسالة الخطأ) لا تُمسح."""
    client = LatencyClient(exchange_exc=ApiError("انتهت مهلة الاتصال بـ OpenHands"))
    ctx = _ctx(tmp_path, client)
    _set_last(ctx)
    update = _chat_update()

    with pytest.raises(OperationalApiFailure):
        asyncio.run(h.chat(update, ctx))

    status = update.message.sent_messages[0]
    assert len(status.edits) == 1
    assert "انتهت مهلة" in status.edits[0][0]
    assert (99, status.message_id) not in ctx.bot.deleted
    # فشل تشغيلي لا يمسح الاختيار (العرض لم ينجح كفتح).
    assert ctx.bot_data["db"].get_last_accessed_conversation(OWNER) == "A"


def test_chat_exchange_api_error_surfaces_and_propagates_operational(tmp_path):
    """(7): خطأ API ‏500 أثناء جلب التبادل — عرض الخطأ ثم انتشار تشغيلي."""
    client = LatencyClient(exchange_exc=ApiError("خطأ داخلي", 500))
    ctx = _ctx(tmp_path, client)
    _set_last(ctx)
    update = _chat_update()

    with pytest.raises(OperationalApiFailure):
        asyncio.run(h.chat(update, ctx))

    status = update.message.sent_messages[0]
    assert len(status.edits) == 1
    assert "خطأ داخلي" in status.edits[0][0]
    assert ctx.bot_data["db"].count_outbox() == 0


def test_chat_empty_history_still_opens_conversation(tmp_path):
    """(8): تاريخ فارغ (None, None) — العرض يظهر كفتح ناجح في نفس رسالة الحالة."""
    client = LatencyClient(exchange=(None, None))
    ctx = _ctx(tmp_path, client)
    _set_last(ctx)
    update = _chat_update()

    asyncio.run(h.chat(update, ctx))

    status = update.message.sent_messages[0]
    assert len(status.edits) == 1
    assert "شات تجريبي" in status.edits[0][0]
    assert ctx.bot_data["db"].get_last_accessed_conversation(OWNER) == "A"


def test_chat_status_send_failure_still_completes(tmp_path):
    """(9): فشل إرسال رسالة الحالة لا يوقف الأمر — العرض النهائي يُرسل كرسالة جديدة."""
    client = LatencyClient()
    ctx = _ctx(tmp_path, client)
    _set_last(ctx)
    update = _chat_update(ChatMessage(fail_status_send=True))

    asyncio.run(h.chat(update, ctx))

    assert h._CHAT_PROCESSING_TEXT not in update.message.replies
    assert any("شات تجريبي" in reply for reply in update.message.replies)
    assert client.counts.get("get_last_exchange") == 1
    assert ctx.bot_data["db"].get_last_accessed_conversation(OWNER) == "A"


def test_chat_edit_failure_after_retrieval_falls_back_and_cleans_status(tmp_path):
    """(10): فشل تعديل الحالة بعد نجاح الجلب — إرسال العرض من جديد ومسح الحالة."""
    client = LatencyClient()
    ctx = _ctx(tmp_path, client)
    _set_last(ctx)
    update = _chat_update()
    # اجعل تعديل رسالة الحالة يفشل (نفس الرسالة التي سيرسلها reply_text لاحقًا
    # تُنشأ جديدة من ChatMessage بلا edit_exc، فينجح مسار الإرسال الاحتياطي).
    original_reply_text = update.message.reply_text

    async def reply_text_with_failing_status(text, **kw):
        sent = await original_reply_text(text, **kw)
        if text == h._CHAT_PROCESSING_TEXT:
            sent.edit_exc = BadRequest("message can't be edited")
        return sent

    update.message.reply_text = reply_text_with_failing_status

    asyncio.run(h.chat(update, ctx))

    status = update.message.sent_messages[0]
    assert status.edits == []
    assert any("شات تجريبي" in reply for reply in update.message.replies[1:])
    assert (99, status.message_id) in ctx.bot.deleted
    assert ctx.bot_data["db"].get_last_accessed_conversation(OWNER) == "A"


def test_repeated_chat_commands_replace_previous_status(tmp_path):
    """(11): /chat متكرر — كل مرة حالة جديدة تُعدَّل، والتحكم السابق يُستبدل."""
    client = LatencyClient()
    ctx = _ctx(tmp_path, client)
    _set_last(ctx)

    first = _chat_update()
    asyncio.run(h.chat(first, ctx))
    second = _chat_update()
    asyncio.run(h.chat(second, ctx))

    first_status = first.message.sent_messages[0]
    second_status = second.message.sent_messages[0]
    assert len(first_status.edits) == 1
    assert len(second_status.edits) == 1
    # الاستبدال: رسالة التحكم الأولى (الحالة المُعدَّلة سابقًا) حُذفت بالدورة العادية.
    assert (99, first_status.message_id) in ctx.bot.deleted
    assert client.counts.get("get_conversations") == 2
    assert client.counts.get("get_last_exchange") == 2
    assert client.counts.get("get_current_user") == 1  # هوية مخزّنة بأمان بعد أول مرة
    assert ctx.bot_data["db"].count_outbox() == 0


def test_concurrent_chat_commands_both_complete_safely(tmp_path):
    """(12): طلبا /chat متزامنان — كلٌّ بحالته، بلا استثناءات وبلا فقدان مهام."""
    async def scenario():
        gate = asyncio.Event()
        client = LatencyClient(gate=gate)
        ctx = _ctx(tmp_path, client)
        _set_last(ctx)
        update1, update2 = _chat_update(), _chat_update()

        task1 = asyncio.create_task(h.chat(update1, ctx))
        task2 = asyncio.create_task(h.chat(update2, ctx))
        await asyncio.sleep(0.05)

        assert update1.message.replies == [h._CHAT_PROCESSING_TEXT]
        assert update2.message.replies == [h._CHAT_PROCESSING_TEXT]

        gate.set()
        await asyncio.wait_for(asyncio.gather(task1, task2), timeout=5)

        for update in (update1, update2):
            status = update.message.sent_messages[0]
            assert len(status.edits) == 1
            assert "شات تجريبي" in status.edits[0][0]
        # طلب واحد لكل أمر (لا مضاعفة داخل الأمر الواحد) والهوية مرة واحدة.
        assert client.counts.get("get_conversations") == 2
        assert client.counts.get("get_last_exchange") == 2
        assert client.counts.get("get_current_user") == 1
        assert ctx.bot_data["db"].get_last_accessed_conversation(OWNER) == "A"
        assert ctx.bot_data["db"].count_outbox() == 0

    asyncio.run(scenario())


def test_chat_cancellation_cleans_status_and_propagates(tmp_path):
    """(13): إلغاء أثناء انتظار الـAPI — CancelledError ينتشر والحالة تُمسح."""
    async def scenario():
        gate = asyncio.Event()
        client = LatencyClient(gate=gate)
        ctx = _ctx(tmp_path, client)
        _set_last(ctx)
        update = _chat_update()

        task = asyncio.create_task(h.chat(update, ctx))
        await asyncio.sleep(0.05)
        status = update.message.sent_messages[0]

        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task

        assert (99, status.message_id) in ctx.bot.deleted
        assert status.edits == []
        assert ctx.bot_data["db"].count_outbox() == 0
        assert ctx.bot_data["db"].get_last_accessed_conversation(OWNER) == "A"

    asyncio.run(scenario())


def test_chat_never_creates_conversation_or_sends_prompt(tmp_path):
    """(14)+(15): لا إنشاء محادثة ولا برومت ولا إدراج outbox في مسار /chat."""
    client = LatencyClient()
    ctx = _ctx(tmp_path, client)
    _set_last(ctx)

    asyncio.run(h.chat(_chat_update(), ctx))

    assert client.counts.get("start_conversation", 0) == 0
    assert client.counts.get("send_message", 0) == 0
    assert ctx.bot_data["db"].count_outbox() == 0


def test_routing_after_chat_targets_opened_conversation(tmp_path):
    """(16): بعد فتح /chat لأخرى، النصوص التالية تصل لنفس المحادثة (routing سليم)."""
    client = LatencyClient()
    ctx = _ctx(tmp_path, client)
    _set_last(ctx, "A")

    asyncio.run(h.chat(_chat_update(), ctx))
    asyncio.run(h.handle_text(make_update(OWNER, "رسالة بعد /chat"), ctx))

    pending = ctx.bot_data["db"].list_outbox_by_status("pending")
    assert [item.conversation_id for item in pending] == ["A"]


def test_start_behavior_unchanged_no_processing_status(tmp_path):
    """(17): /start لا يرسل رسالة «جارٍ فتح» ولا يتغير سلوكه الحالي."""
    ctx = make_context(OWNER, tmp_path)
    client = OpenClient({"id": "A", "title": "شات A", "execution_status": "finished"})
    ctx.bot_data["client"] = client
    ctx.bot_data["db"].set_last_accessed_conversation(OWNER, "A")
    update = make_update(OWNER, "/start")
    update.update_id = 9201

    asyncio.run(h.start(update, ctx))

    assert update.message.replies
    assert h._CHAT_PROCESSING_TEXT not in update.message.replies
    assert ctx.bot_data["db"].get_awaiting(OWNER) == (None, None)
