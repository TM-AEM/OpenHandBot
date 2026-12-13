"""OHB2-REMOVE-REPLY-BUTTON: التوجيه التلقائي لآخر شات مفتوح بدل زر «رد».

الزر اتشال نهائيًا: مفيش callback `reply:`، مفيش handler، ومفيش حالة انتظار تُفتح بالزر.
المسار المدعوم: فتح شات (`open_conversation`) يحفظ `last_accessed` بعد نجاح العرض فقط،
وأي نص عادي بعد كده بيتوجّه ليه تلقائيًا (`handle_text`).
"""
from __future__ import annotations

import asyncio

from bot import keyboards as kb
import bot.handlers as h
from bot.errors import ApiError

from tests.test_4b import OpenClient, Q, cb_update
from tests.test_handlers import make_context, make_update

OWNER = 1
OTHER = 2


def _open(ctx, conversation_id: str, *, title: str = "شات") -> None:
    ctx.bot_data["client"] = OpenClient(
        {"id": conversation_id, "title": title, "execution_status": "finished"}
    )
    asyncio.run(h.open_conversation(cb_update(Q(f"open:{conversation_id}")), ctx))


def _send(ctx, text: str, user_id: int = OWNER):
    update = make_update(user_id, text)
    asyncio.run(h.handle_text(update, ctx))
    return update


def _pending(ctx):
    return ctx.bot_data["db"].list_outbox_by_status("pending")


def _callbacks(markup) -> list[str]:
    return [b.callback_data for row in markup.inline_keyboard for b in row if b.callback_data]


class _MissingClient(OpenClient):
    async def get_conversations(self, ids):
        raise ApiError("not found", 404)


class _ForeignClient(OpenClient):
    async def get_conversations(self, ids):
        return [{**self._conv, "created_by_user_id": "someone-else"}]


# --------------------------------------------------------------- الزر اتشال
def test_conversation_keyboard_has_no_reply_button():
    callbacks = _callbacks(kb.conversation_actions("c1", has_reply=True, reply_cut=True))
    assert not any(cb.startswith("reply:") for cb in callbacks)
    labels = [b.text for row in kb.conversation_actions("c1").inline_keyboard for b in row]
    assert "رد" not in labels


def test_app_does_not_register_reply_callback(tmp_path):
    from bot.app import build_application
    from tests.test_features_hidden import _make_config, _patterns

    assert r"^reply:" not in _patterns(build_application(_make_config(tmp_path)))


def test_reply_prompt_handler_removed():
    assert not hasattr(h, "reply_prompt")


# ------------------------------------------------------------ التوجيه التلقائي
def test_open_a_then_plain_text_routes_to_a(tmp_path):
    ctx = make_context(OWNER, tmp_path)
    _open(ctx, "A")

    _send(ctx, "نص عادي لـ A")

    assert [i.conversation_id for i in _pending(ctx)] == ["A"]


def test_open_b_then_plain_text_routes_to_b(tmp_path):
    ctx = make_context(OWNER, tmp_path)
    _open(ctx, "A")
    _open(ctx, "B")

    _send(ctx, "نص عادي لـ B")

    assert ctx.bot_data["db"].get_last_accessed_conversation(OWNER) == "B"
    assert [i.conversation_id for i in _pending(ctx)] == ["B"]


def test_consecutive_texts_keep_routing_to_selected(tmp_path):
    ctx = make_context(OWNER, tmp_path)
    _open(ctx, "A")

    for n, text in enumerate(("أول", "تاني", "تالت"), start=1):
        update = make_update(OWNER, text)
        update.update_id = 900 + n
        update.message.message_id = 800 + n
        asyncio.run(h.handle_text(update, ctx))

    items = _pending(ctx)
    assert {i.conversation_id for i in items} == {"A"}
    # كل الرسائل اتجمّعت في سجل واحد بنفس الوجهة (نفس سلوك التجميع الموجود).
    assert "تالت" in items[0].text


def test_text_without_selection_is_safely_rejected(tmp_path):
    ctx = make_context(OWNER, tmp_path)

    update = _send(ctx, "بدون شات")

    assert _pending(ctx) == []
    assert any("مفيش شات محدد" in r for r in update.message.replies)


def test_failed_open_keeps_previous_destination(tmp_path):
    ctx = make_context(OWNER, tmp_path)
    _open(ctx, "A")
    ctx.bot_data["client"] = _MissingClient({"id": "B", "title": "B"})

    asyncio.run(h.open_conversation(cb_update(Q("open:B")), ctx))
    _send(ctx, "بعد فشل الفتح")

    assert ctx.bot_data["db"].get_last_accessed_conversation(OWNER) == "A"
    assert [i.conversation_id for i in _pending(ctx)] == ["A"]


def test_foreign_owner_open_does_not_set_destination(tmp_path):
    ctx = make_context(OWNER, tmp_path)
    ctx.bot_data["client"] = _ForeignClient({"id": "B", "title": "B"})

    asyncio.run(h.open_conversation(cb_update(Q("open:B")), ctx))
    _send(ctx, "مش مسموح")

    assert ctx.bot_data["db"].get_last_accessed_conversation(OWNER) is None
    assert _pending(ctx) == []


def test_unauthorized_user_cannot_route(tmp_path):
    ctx = make_context(OWNER, tmp_path)
    _open(ctx, "A")

    _send(ctx, "من مستخدم تاني", user_id=OTHER)

    assert _pending(ctx) == []


def test_unauthorized_user_cannot_open_or_route(tmp_path):
    """مستخدم غير مصرّح: ضغط «فتح» مرفوض ⇒ مفيش هدف توجيه يتحفظ له."""
    from tests.test_handlers import _cb_update

    ctx = make_context(OWNER, tmp_path)
    ctx.bot_data["client"] = OpenClient(
        {"id": "A", "title": "A", "execution_status": "finished"}
    )

    asyncio.run(h.open_conversation(_cb_update(OTHER, "open:A"), ctx))

    assert ctx.bot_data["db"].get_last_accessed_conversation(OTHER) is None
    assert ctx.bot_data["db"].get_last_accessed_conversation(OWNER) is None


def test_legacy_reply_awaiting_state_still_routes_to_persisted_target(tmp_path):
    """حالة `reply` القديمة (صفوف DB سابقة) لسه بتتوجّه لآخر شات محفوظ."""
    ctx = make_context(OWNER, tmp_path)
    db = ctx.bot_data["db"]
    db.set_last_accessed_conversation(OWNER, "A")
    db.set_awaiting(OWNER, "A", "reply")

    _send(ctx, "رد قديم")

    assert [i.conversation_id for i in _pending(ctx)] == ["A"]


# ------------------------------------------------ الأوامر والأزرار التانية
def test_chat_command_still_opens_last_accessed(tmp_path):
    ctx = make_context(OWNER, tmp_path)
    _open(ctx, "A")

    update = make_update(OWNER, "/chat")
    asyncio.run(h.chat(update, ctx))

    assert update.message.replies
    assert ctx.bot_data["db"].get_last_accessed_conversation(OWNER) == "A"


def test_other_conversation_buttons_unaffected():
    callbacks = _callbacks(kb.conversation_actions("c1", has_reply=True, reply_cut=True))
    for expected in ("copy:c1", "full:c1", "txt:c1", "list:0"):
        assert expected in callbacks
    assert not any(cb.startswith("status:") for cb in callbacks)
    assert "open:c1" not in callbacks
    assert "cancelroute" not in callbacks
