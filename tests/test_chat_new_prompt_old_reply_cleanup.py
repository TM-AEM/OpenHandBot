"""OHB2-CHAT-NEW-PROMPT-ASYNC-OLD-REPLY-CLEANUP: حذف الرد القديم بعد برومبت جديد.

عند قبول برومبت `/chat` جديد بثبات (outbox)، رسالة الداشبورد السابقة (آخر رد
معروض) وأي رسائل «عرض كامل» لنفس الشات/المحادثة بتتجدول للحذف كمهمة غير حاجبة
best-effort. الإثبات هنا حتمي (asyncio events/مهام منتظَرة) لا توقيتات: القبول
بيكمل أثناء حذف محجوب، أخطاء/مهلات الحذف ما بتمسّش القبول، والتنظيف ما بيحذفش
أبدًا رسالة البرومبت الجديد ولا رسالة التحكم الحية ولا داشبورد أحدث.
"""
from __future__ import annotations

import asyncio
from types import SimpleNamespace

from telegram.error import BadRequest

import bot.handlers as h
from tests import cb_refs
from tests.test_handlers import (
    CONV55,
    CQ,
    ExchangeClient,
    _t55_cb_update,
    make_context,
    make_update,
)

OWNER = 1
CHAT_ID = 99
CONV = "A"


class PromptMessage:
    """رسالة برومبت المستخدم: ليها message_id ثابت معروف لكل اختبار."""

    def __init__(self, message_id, chat_id=CHAT_ID):
        self.message_id = message_id
        self.chat_id = chat_id
        self.text = "برومبت جديد"

    async def reply_text(self, text, **kw):
        return SimpleNamespace(chat_id=self.chat_id, message_id=self.message_id)


def _prompt_update(message_id):
    update = make_update(OWNER, "برومبت جديد")
    update.message = PromptMessage(message_id)
    return update


def _seed_dashboard(ctx, message_id, conversation_id=CONV):
    """يسجّل رسالة داشبورد حالية عبر المسار الحقيقي (بلا refresh_service)."""
    h._register_conversation_view(
        ctx,
        telegram_id=OWNER,
        conversation_id=conversation_id,
        message=SimpleNamespace(chat_id=CHAT_ID, message_id=message_id),
        text="داشبورد قديم",
        markup=None,
        conv={},
        fingerprint=None,
    )


def _seed_full_ids(ctx, message_ids, conversation_id=CONV):
    h._full_reply_message_registry(ctx)[(CHAT_ID, conversation_id)] = list(message_ids)


async def _drain_cleanups(ctx):
    """ينتظر كل مهام التنظيف المجدولة حتى الانتهاء (حتمي، لا sleep)."""
    for task in list(ctx.bot_data.get(h._OLD_REPLY_CLEANUP_TASKS_KEY, ())):
        await task


def _deleted_ids(ctx):
    return [message_id for _chat_id, message_id in ctx.bot.deleted]


def _ctx_with_last(tmp_path, client=None):
    ctx = make_context(OWNER, tmp_path, client=client)
    ctx.bot_data["db"].set_last_accessed_conversation(OWNER, CONV)
    return ctx


def test_new_prompt_schedules_previous_dashboard_and_full_reply_deletion(tmp_path):
    """(1)+(2): قبول برومبت جديد يجدول حذف الداشبورد القديم ورسايل «عرض كامل»."""
    ctx = _ctx_with_last(tmp_path)
    _seed_dashboard(ctx, 111)
    _seed_full_ids(ctx, [112, 113])
    assert h._dashboard_message_registry(ctx)[(CHAT_ID, CONV)] == 111

    async def scenario():
        accepted = await h._send_prompt(
            _prompt_update(900), ctx, CONV, "برومبت جديد"
        )
        assert accepted is True
        assert ctx.bot_data["db"].count_outbox("pending") == 1
        await _drain_cleanups(ctx)

    asyncio.run(scenario())

    assert sorted(_deleted_ids(ctx)) == [111, 112, 113]
    assert 900 not in _deleted_ids(ctx)  # رسالة البرومبت الجديد ما تتحذفش أبدًا
    assert (CHAT_ID, CONV) not in h._dashboard_message_registry(ctx)
    assert (CHAT_ID, CONV) not in h._full_reply_message_registry(ctx)


def test_submission_completes_without_waiting_for_blocked_deletion(tmp_path):
    """(3)+(4): حذف محجوب بـ Event لا يمنع/يؤخر اكتمال قبول البرومبت."""
    ctx = _ctx_with_last(tmp_path)
    _seed_dashboard(ctx, 111)
    delete_started = asyncio.Event()
    release_delete = asyncio.Event()
    attempts = []

    async def gated_delete(chat_id, message_id):
        attempts.append(message_id)
        delete_started.set()
        await release_delete.wait()
        ctx.bot.deleted.append((chat_id, message_id))
        return True

    ctx.bot.delete_message = gated_delete

    async def scenario():
        submission = asyncio.create_task(
            h._send_prompt(_prompt_update(900), ctx, CONV, "برومبت جديد")
        )
        # الحذف بدأ فعلًا (واقعيًا: المهمة اتخلقت واشتغلت) لكنه محجوب بالبوابة...
        await asyncio.wait_for(delete_started.wait(), timeout=5)
        # ...ومع ذلك القبول اكتمل خلاص والقبول توصّل للـ outbox.
        assert submission.done()
        assert submission.result() is True
        assert ctx.bot_data["db"].count_outbox("pending") == 1
        assert ctx.bot.deleted == []
        release_delete.set()
        await _drain_cleanups(ctx)

    asyncio.run(scenario())
    assert attempts == [111]
    assert _deleted_ids(ctx) == [111]


def test_blocked_deletion_times_out_safely(tmp_path, monkeypatch):
    """(6): مهلة الحذف بتحوّل التعليق الأبدي لفشل مسجَّل لا يمسّ القبول."""
    monkeypatch.setattr(h, "_OLD_REPLY_DELETE_TIMEOUT_SECONDS", 0.05)
    ctx = _ctx_with_last(tmp_path)
    _seed_dashboard(ctx, 111)
    attempts = []

    async def hanging_delete(chat_id, message_id):
        attempts.append(message_id)
        await asyncio.Event().wait()  # لا تُضبط أبدًا ⇒ مهلة wait_for

    ctx.bot.delete_message = hanging_delete

    async def scenario():
        assert await h._send_prompt(_prompt_update(900), ctx, CONV, "برومبت جديد") is True
        await _drain_cleanups(ctx)  # ينتهي رغم التعليق بفضل المهلة

    asyncio.run(scenario())
    assert attempts == [111]
    assert ctx.bot_data["db"].count_outbox("pending") == 1
    assert ctx.bot_data[h._OLD_REPLY_CLEANUP_TASKS_KEY] == set()


def test_deletion_failures_swallowed_and_remaining_ids_attempted(tmp_path):
    """(5)+(6): محذوفة أصلًا/ممنوعة ⇒ تتلوج وتكمل؛ القبول سليم من الأساس."""
    ctx = _ctx_with_last(tmp_path)
    _seed_dashboard(ctx, 111)
    _seed_full_ids(ctx, [112])
    attempts = []

    async def flaky_delete(chat_id, message_id):
        attempts.append(message_id)
        if message_id == 111:
            raise BadRequest("message to delete not found")
        ctx.bot.deleted.append((chat_id, message_id))
        return True

    ctx.bot.delete_message = flaky_delete

    async def scenario():
        assert await h._send_prompt(_prompt_update(900), ctx, CONV, "برومبت جديد") is True
        await _drain_cleanups(ctx)

    asyncio.run(scenario())
    assert attempts == [111, 112]  # الفشل على الأولى ما وقّفش الثانية
    assert _deleted_ids(ctx) == [112]


def test_cleanup_skips_active_control_message(tmp_path):
    """(7): رسالة التحكم الحية مستثناة حتى لو تطابقت مع معرف قديم مسجَّل."""
    ctx = _ctx_with_last(tmp_path)
    _seed_dashboard(ctx, 111)
    _seed_full_ids(ctx, [112])
    ctx.bot_data["db"].set_active_control_message(CHAT_ID, 111, "chat")

    async def scenario():
        assert await h._send_prompt(_prompt_update(900), ctx, CONV, "برومبت جديد") is True
        await _drain_cleanups(ctx)

    asyncio.run(scenario())
    assert _deleted_ids(ctx) == [112]  # 111 محمية كرسالة تحكم حية


def test_cleanup_snapshot_cannot_delete_later_dashboard_message(tmp_path):
    """(7)+(8): لقطة القبول مثبّتة؛ داشبورد أحدث يُعرض بعدها لا يُلمس أبدًا."""
    ctx = _ctx_with_last(tmp_path)
    _seed_dashboard(ctx, 111)

    async def scenario():
        assert await h._send_prompt(_prompt_update(900), ctx, CONV, "برومبت جديد") is True
        # رد أحدث اتعرض على رسالة جديدة قبل ما مهمة التنظيف تنفّذ الحذف فعليًا.
        _seed_dashboard(ctx, 222)
        await _drain_cleanups(ctx)

    asyncio.run(scenario())
    assert _deleted_ids(ctx) == [111]
    assert 222 not in _deleted_ids(ctx)


def test_delete_helper_skips_message_that_is_now_current_dashboard(tmp_path):
    """(8) طبقة الحارس عند التنفيذ: لو المعرف بقى هو الداشبورد الحالي يُتخطى."""
    ctx = _ctx_with_last(tmp_path)
    _seed_dashboard(ctx, 222)

    async def scenario():
        await h._delete_old_reply_messages(ctx.bot, ctx, CHAT_ID, CONV, (222, 223))

    asyncio.run(scenario())
    assert _deleted_ids(ctx) == [223]


def test_new_prompt_message_id_is_never_a_cleanup_target(tmp_path):
    """(7): حتى لو تطابق معرف مسجل مع رسالة البرومبت الحالي يُستثنى صراحةً."""
    ctx = _ctx_with_last(tmp_path)
    _seed_dashboard(ctx, 900)
    _seed_full_ids(ctx, [901])

    async def scenario():
        assert await h._send_prompt(_prompt_update(900), ctx, CONV, "برومبت جديد") is True
        await _drain_cleanups(ctx)

    asyncio.run(scenario())
    assert _deleted_ids(ctx) == [901]


def test_repeated_submissions_overlapping_cleanups_are_safe(tmp_path):
    """(9): برومبتان متتاليان ⇒ مهمتا تنظيف متداخلتان، حذف مرة واحدة لكل قديم."""
    ctx = _ctx_with_last(tmp_path)
    _seed_dashboard(ctx, 111)
    _seed_full_ids(ctx, [112])
    release_delete = asyncio.Event()
    attempts = []

    async def gated_delete(chat_id, message_id):
        attempts.append(message_id)
        await release_delete.wait()
        ctx.bot.deleted.append((chat_id, message_id))
        return True

    ctx.bot.delete_message = gated_delete

    async def scenario():
        assert await h._send_prompt(_prompt_update(901), ctx, CONV, "أول جديد") is True
        _seed_dashboard(ctx, 222)  # رد أول برومبت جديد ظهر في داشبورد جديدة
        assert await h._send_prompt(_prompt_update(902), ctx, CONV, "ثاني جديد") is True
        # المهمتين لسه محجوبتين بالبوابة؛ تحريرهما معًا آمن وبلا تكرار.
        release_delete.set()
        await _drain_cleanups(ctx)

    asyncio.run(scenario())
    assert sorted(_deleted_ids(ctx)) == [111, 112, 222]
    assert len(_deleted_ids(ctx)) == len(set(_deleted_ids(ctx)))  # بلا حذف مكرر
    # التجميع (NEW-04) قد يدمج البرومبتين في سجل pending واحد داخل النافذة.
    assert ctx.bot_data["db"].count_outbox("pending") >= 1


def test_no_previous_reply_schedules_nothing(tmp_path):
    """أول برومبت بلا رد سابق: قبول عادي وبلا أي مهمة/حذف."""
    ctx = _ctx_with_last(tmp_path)

    async def scenario():
        assert await h._send_prompt(_prompt_update(900), ctx, CONV, "برومبت جديد") is True
        await _drain_cleanups(ctx)

    asyncio.run(scenario())
    assert _deleted_ids(ctx) == []
    assert not ctx.bot_data.get(h._OLD_REPLY_CLEANUP_TASKS_KEY)


class _FullReplyBot:
    """بوت «عرض كامل»: send_message بترجّع كائنات بمعرفات حقيقية قابلة للتتبع."""

    def __init__(self, first_id=7001):
        self._ids = iter(range(first_id, first_id + 100))
        self.sent = []
        self.deleted = []

    async def send_message(self, chat_id=None, text=None, **kw):
        message_id = next(self._ids)
        self.sent.append((chat_id, message_id))
        return SimpleNamespace(message_id=message_id, chat_id=chat_id)

    async def delete_message(self, chat_id, message_id):
        self.deleted.append((chat_id, message_id))
        return True


def test_full_reply_ids_are_tracked_and_cleaned_on_new_prompt(tmp_path):
    """(2) مسار حقيقي: «عرض كامل» يُسجّل أجزاءه ثم البرومبت الجديد يحذفها."""
    client = ExchangeClient(CONV55, "ب", "ب" * 5000)  # جزءان في send_long
    ctx = _ctx_with_last(tmp_path, client=client)
    ctx.bot = _FullReplyBot()
    query = CQ(cb_refs.full_payload(ctx.bot_data["db"], CONV, OWNER))
    _seed_dashboard(ctx, 111)

    async def scenario():
        await h.full_reply(_t55_cb_update(query), ctx)
        tracked = h._full_reply_message_registry(ctx)[(CHAT_ID, CONV)]
        assert tracked == [7001, 7002]
        assert await h._send_prompt(_prompt_update(900), ctx, CONV, "برومبت جديد") is True
        await _drain_cleanups(ctx)

    asyncio.run(scenario())
    deleted_ids = sorted(message_id for _c, message_id in ctx.bot.deleted)
    assert deleted_ids == [111, 7001, 7002]


def test_scheduler_failure_never_blocks_submission(tmp_path, monkeypatch):
    """(11): فشل create_task نفسه يُبتلع — القبول يكمل والـ outbox يثبت."""

    def raising_create_task(coro, **kw):
        coro.close()
        raise RuntimeError("loop جدولة معطّلة")

    monkeypatch.setattr(asyncio, "create_task", raising_create_task)
    ctx = _ctx_with_last(tmp_path)
    _seed_dashboard(ctx, 111)

    async def scenario():
        assert await h._send_prompt(_prompt_update(900), ctx, CONV, "برومبت جديد") is True

    asyncio.run(scenario())
    assert ctx.bot_data["db"].count_outbox("pending") == 1
    assert _deleted_ids(ctx) == []
