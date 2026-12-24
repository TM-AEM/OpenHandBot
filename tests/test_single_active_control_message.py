"""Focused tests for the single active /start and /chat control message."""
from __future__ import annotations

import asyncio
import itertools
from types import SimpleNamespace

import pytest
from telegram import InlineKeyboardMarkup
from telegram.error import BadRequest, Forbidden, TimedOut

import bot.handlers as h
from bot import control_message
from bot.db import Database
from tests.test_4b import OpenClient
from tests.test_handlers import make_context

OWNER = 1
CHAT_ID = 99


class ControlBot:
    def __init__(self):
        self.sent = []
        self.deleted = []
        self.live = {}
        self.events = []
        self.delete_errors = {}
        self.delete_returns_false = set()
        self.send_error = None
        self.no_message = False
        self._next_id = itertools.count(5000)

    async def send_message(self, chat_id, text, **kw):
        if self.send_error is not None:
            raise self.send_error
        if self.no_message:
            return None
        message_id = next(self._next_id)
        message = SimpleNamespace(
            chat_id=chat_id,
            message_id=message_id,
            text=text,
            reply_markup=kw.get("reply_markup"),
        )
        self.sent.append(message)
        self.live[message_id] = text
        self.events.append(("send", message_id))
        return message

    async def delete_message(self, chat_id, message_id):
        self.deleted.append((chat_id, message_id))
        self.events.append(("delete", message_id))
        error = self.delete_errors.get(message_id)
        if error is not None:
            raise error
        if message_id in self.delete_returns_false:
            return False
        if message_id not in self.live:
            raise BadRequest("Message to delete not found")
        del self.live[message_id]
        return True


class ControlMessage:
    def __init__(self, bot, *, chat_id=CHAT_ID, message_id=1):
        self.bot = bot
        self.chat_id = chat_id
        self.message_id = message_id
        self.replies = []
        self.reply_markups = []
        self.reply_messages = []

    async def reply_text(self, text, **kw):
        self.replies.append(text)
        self.reply_markups.append(kw.get("reply_markup"))
        message = await self.bot.send_message(self.chat_id, text, **kw)
        self.reply_messages.append(message)
        return message


def _update(bot, text, *, user_id=OWNER, update_id=None, message_id=1):
    return SimpleNamespace(
        effective_user=SimpleNamespace(id=user_id),
        effective_chat=SimpleNamespace(id=CHAT_ID, type="private"),
        message=ControlMessage(bot, message_id=message_id),
        callback_query=None,
        update_id=update_id,
    )


def _context(tmp_path, bot, *, client=None, db_path=None):
    ctx = make_context(OWNER, tmp_path, client=client)
    if db_path is not None:
        ctx.bot_data["db"].close()
        ctx.bot_data["db"] = Database(str(db_path))
    ctx.bot = bot
    if client is not None:
        ctx.bot_data["db"].set_last_accessed_conversation(OWNER, "A")
    return ctx


def _run_start(ctx, bot, *, update_id=None, message_id=1):
    update = _update(bot, "/start", update_id=update_id, message_id=message_id)
    asyncio.run(h.start(update, ctx))
    return update


def _run_chat(ctx, bot, *, update_id=None, message_id=1):
    update = _update(bot, "/chat", update_id=update_id, message_id=message_id)
    asyncio.run(h.chat(update, ctx))
    return update


def _conversation_client(conversation_id="A"):
    return OpenClient(
        {"id": conversation_id, "title": "شات", "execution_status": "finished"}
    )


def _seed_previous(db, bot, message_id=700, command="start", chat_id=CHAT_ID):
    db.set_active_control_message(chat_id, message_id, command)
    bot.live[message_id] = "old control message"


def test_start_without_previous_persists_active(tmp_path):
    bot = ControlBot()
    ctx = _context(tmp_path, bot)

    update = _run_start(ctx, bot)

    active = ctx.bot_data["db"].get_active_control_message(CHAT_ID)
    assert active == {
        "chat_id": CHAT_ID,
        "message_id": update.message.reply_messages[0].message_id,
        "command": "start",
    }
    assert bot.deleted == []
    assert len(bot.live) == 1


def test_chat_without_previous_persists_active(tmp_path):
    bot = ControlBot()
    ctx = _context(tmp_path, bot, client=_conversation_client())

    update = _run_chat(ctx, bot)

    active = ctx.bot_data["db"].get_active_control_message(CHAT_ID)
    # OHB2-CHAT-COMMAND-LATENCY-REMEDIATION: أول reply رسالة الحالة المؤقتة،
    # والرسالة الأخيرة هي عرض التحكم الفعلي (الدوبلز هنا بلا edit_text فتُرسل
    # من جديد وتُمسح الحالة) — الـactive يجب أن يشير للعرض النهائي وحده يتيمًا حيًّا.
    assert active == {
        "chat_id": CHAT_ID,
        "message_id": update.message.reply_messages[-1].message_id,
        "command": "chat",
    }
    assert bot.deleted == [(CHAT_ID, update.message.reply_messages[0].message_id)]
    assert len(bot.live) == 1


@pytest.mark.parametrize(
    "previous_command,next_command",
    [
        ("start", "start"),
        ("chat", "chat"),
        ("chat", "start"),
        ("start", "chat"),
    ],
)
def test_command_replaces_previous_control_message(
    tmp_path, previous_command, next_command
):
    bot = ControlBot()
    ctx = _context(tmp_path, bot, client=_conversation_client())
    _seed_previous(ctx.bot_data["db"], bot, command=previous_command)

    if next_command == "start":
        update = _run_start(ctx, bot)
    else:
        update = _run_chat(ctx, bot)

    # /chat: الأخيرة هي العرض الفعلي (الأولى رسالة الحالة المؤقتة المحذوفة).
    new_id = update.message.reply_messages[-1].message_id
    assert (CHAT_ID, 700) in bot.deleted
    assert 700 not in bot.live
    assert ctx.bot_data["db"].get_active_control_message(CHAT_ID)["message_id"] == new_id
    assert ctx.bot_data["db"].get_active_control_message(CHAT_ID)["command"] == next_command
    assert len(bot.live) == 1


def test_repeated_commands_do_not_accumulate(tmp_path):
    bot = ControlBot()
    ctx = _context(tmp_path, bot, client=_conversation_client())

    for index in range(4):
        _run_start(ctx, bot, message_id=10 + index)
        _run_chat(ctx, bot, message_id=20 + index)
        _run_start(ctx, bot, message_id=30 + index)

    active = ctx.bot_data["db"].get_active_control_message(CHAT_ID)
    assert active is not None
    assert active["message_id"] in bot.live
    assert len(bot.live) == 1
    # 11 استبدال تحكم (كل أمر بعد الأول) + 4 مسح رسائل حالة /chat المؤقتة.
    assert len(bot.deleted) == 15


def test_previous_delete_precedes_replacement_send(tmp_path):
    bot = ControlBot()
    ctx = _context(tmp_path, bot)
    _seed_previous(ctx.bot_data["db"], bot)

    _run_start(ctx, bot)

    delete_index = bot.events.index(("delete", 700))
    send_index = bot.events.index(("send", bot.sent[0].message_id))
    assert delete_index < send_index


def test_previous_already_deleted_is_reconciled(tmp_path):
    bot = ControlBot()
    ctx = _context(tmp_path, bot)
    ctx.bot_data["db"].set_active_control_message(CHAT_ID, 700, "start")
    # 700 is deliberately absent from bot.live: Telegram reports it as already gone.

    update = _run_start(ctx, bot)

    active = ctx.bot_data["db"].get_active_control_message(CHAT_ID)
    assert active["message_id"] == update.message.reply_messages[0].message_id
    assert (CHAT_ID, 700) in bot.deleted
    assert len(bot.live) == 1


def test_delete_permission_failure_aborts_and_keeps_old(tmp_path):
    bot = ControlBot()
    ctx = _context(tmp_path, bot)
    _seed_previous(ctx.bot_data["db"], bot)
    bot.delete_errors[700] = Forbidden("Forbidden: bot is not a member of the chat")

    with pytest.raises(control_message.ControlMessageError) as info:
        _run_start(ctx, bot)

    assert info.value.code == "delete_forbidden"
    assert bot.sent == []
    assert ctx.bot_data["db"].get_active_control_message(CHAT_ID)["message_id"] == 700
    assert ctx.bot_data["db"].get_control_message_diagnostic(CHAT_ID)["code"] == "delete_forbidden"
    assert 700 in bot.live


def test_transient_delete_failure_aborts_and_keeps_old(tmp_path):
    bot = ControlBot()
    ctx = _context(tmp_path, bot)
    _seed_previous(ctx.bot_data["db"], bot)
    bot.delete_errors[700] = TimedOut()

    with pytest.raises(control_message.ControlMessageError) as info:
        _run_start(ctx, bot)

    assert info.value.code == "delete_transient"
    assert bot.sent == []
    assert ctx.bot_data["db"].get_active_control_message(CHAT_ID)["message_id"] == 700


def test_send_without_message_id_is_not_persisted(tmp_path):
    bot = ControlBot()
    bot.no_message = True
    ctx = _context(tmp_path, bot)

    with pytest.raises(control_message.ControlMessageError) as info:
        _run_start(ctx, bot)

    assert info.value.code == "send_no_message_id"
    assert ctx.bot_data["db"].get_active_control_message(CHAT_ID) is None
    assert ctx.bot_data["db"].get_control_message_diagnostic(CHAT_ID)["code"] == "send_no_message_id"


def test_replacement_send_failure_does_not_persist(tmp_path):
    bot = ControlBot()
    ctx = _context(tmp_path, bot)
    _seed_previous(ctx.bot_data["db"], bot)
    bot.send_error = RuntimeError("telegram send failed")

    with pytest.raises(RuntimeError):
        _run_start(ctx, bot)

    assert ctx.bot_data["db"].get_active_control_message(CHAT_ID) is None
    assert ctx.bot_data["db"].get_control_message_diagnostic(CHAT_ID)["code"] == "send_failed"
    assert 700 not in bot.live
    assert bot.live == {}


def test_persistence_failure_rolls_back_new_message(tmp_path, monkeypatch):
    bot = ControlBot()
    ctx = _context(tmp_path, bot)
    _seed_previous(ctx.bot_data["db"], bot)
    db = ctx.bot_data["db"]

    def _fail(*_a, **_k):
        raise RuntimeError("settings write failed")

    monkeypatch.setattr(db, "set_active_control_message", _fail)

    with pytest.raises(control_message.ControlMessageError) as info:
        _run_start(ctx, bot)

    assert info.value.code == "persist_failed"
    assert db.get_active_control_message(CHAT_ID) is None
    assert db.get_control_message_diagnostic(CHAT_ID)["code"] == "persist_failed"
    assert bot.live == {}
    assert len(bot.deleted) == 2  # old + rolled-back replacement


def test_chat_non_control_fallback_is_not_stored(tmp_path):
    bot = ControlBot()
    ctx = _context(tmp_path, bot)
    db = ctx.bot_data["db"]
    _seed_previous(db, bot)

    async def send():
        return SimpleNamespace(message_id=999, reply_markup=None)

    result = asyncio.run(
        control_message.ControlMessageLifecycle(db, bot).replace(
            CHAT_ID,
            command="chat",
            send=send,
            allow_non_control=True,
        )
    )

    assert result.stored is False
    assert db.get_active_control_message(CHAT_ID) is None
    assert db.get_control_message_diagnostic(CHAT_ID)["code"] == "non_control_send"
    assert (CHAT_ID, 700) in bot.deleted


def test_concurrent_start_and_chat_leave_one_active(tmp_path):
    bot = ControlBot()
    ctx = _context(tmp_path, bot, client=_conversation_client())
    start_update = _update(bot, "/start", message_id=1)
    chat_update = _update(bot, "/chat", message_id=2)

    async def go():
        await asyncio.gather(
            h.start(start_update, ctx),
            h.chat(chat_update, ctx),
        )

    asyncio.run(go())

    active = ctx.bot_data["db"].get_active_control_message(CHAT_ID)
    assert active is not None
    assert active["message_id"] in bot.live
    assert len(bot.live) == 1
    # /start رسالة + /chat رسالة حالة مؤقتة + عرض /chat النهائي.
    assert len(bot.sent) == 3


def test_restart_restores_active_identity(tmp_path):
    db_path = tmp_path / "control-restart.sqlite3"
    bot = ControlBot()
    ctx = _context(tmp_path, bot, db_path=db_path)
    first = _run_start(ctx, bot)
    first_id = first.message.reply_messages[0].message_id
    ctx.bot_data["db"].close()

    reopened = Database(str(db_path))
    reopened.set_last_accessed_conversation(OWNER, "A")
    ctx2 = _context(tmp_path, bot, client=_conversation_client(), db_path=db_path)
    ctx2.bot_data["db"].close()
    ctx2.bot_data["db"] = reopened
    try:
        assert reopened.get_active_control_message(CHAT_ID)["message_id"] == first_id
        second = _run_chat(ctx2, bot)
        second_id = second.message.reply_messages[-1].message_id
        assert (CHAT_ID, first_id) in bot.deleted
        assert reopened.get_active_control_message(CHAT_ID)["message_id"] == second_id
        assert first_id not in bot.live
        assert len(bot.live) == 1
    finally:
        reopened.close()


def test_unrelated_messages_are_untouched(tmp_path):
    bot = ControlBot()
    ctx = _context(tmp_path, bot)
    bot.live[1] = "user message"
    bot.live[2] = "unrelated bot message"
    _seed_previous(ctx.bot_data["db"], bot)

    update = _run_start(ctx, bot)

    assert (CHAT_ID, 700) in bot.deleted
    assert 1 in bot.live and 2 in bot.live
    assert update.message.reply_messages[0].message_id in bot.live
    assert set(bot.live) == {1, 2, update.message.reply_messages[0].message_id}


def test_existing_inline_keyboard_callbacks_are_preserved(tmp_path):
    bot = ControlBot()
    ctx = _context(tmp_path, bot, client=_conversation_client())

    start_update = _run_start(ctx, bot)
    start_markup = start_update.message.reply_markups[-1]
    assert isinstance(start_markup, InlineKeyboardMarkup)
    start_callbacks = {
        button.callback_data
        for row in start_markup.inline_keyboard
        for button in row
        if button.callback_data
    }
    assert {"list:0", "newchat", "notif:menu"} <= start_callbacks

    chat_update = _run_chat(ctx, bot)
    chat_markup = chat_update.message.reply_markups[-1]
    assert isinstance(chat_markup, InlineKeyboardMarkup)
    chat_callbacks = {
        button.callback_data
        for row in chat_markup.inline_keyboard
        for button in row
        if button.callback_data
    }
    assert "list:0" in chat_callbacks


def test_corrupt_active_state_is_cleared_before_replacement(tmp_path):
    bot = ControlBot()
    ctx = _context(tmp_path, bot)
    db = ctx.bot_data["db"]
    db.set_setting(db._active_control_message_key(CHAT_ID), "not-json")

    update = _run_start(ctx, bot)

    assert db.get_active_control_message(CHAT_ID)["message_id"] == (
        update.message.reply_messages[0].message_id
    )
    assert len(bot.live) == 1
