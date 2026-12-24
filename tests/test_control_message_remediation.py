"""Regression tests for the L1-L6 control-message review findings."""
from __future__ import annotations

import asyncio
from types import SimpleNamespace

import pytest
from telegram.error import BadRequest, Forbidden, NetworkError, RetryAfter, TimedOut

import bot.handlers as h
from bot import control_message
from tests.test_4b import OpenClient
from tests.test_single_active_control_message import (
    CHAT_ID,
    ControlBot,
    _context,
    _conversation_client,
    _run_chat,
    _run_start,
    _seed_previous,
    _update,
)


class _SimulatedCrash(BaseException):
    pass


def _message(message_id: int):
    return SimpleNamespace(message_id=message_id, reply_markup=object())


def _replace_send(message_id: int):
    async def send():
        return _message(message_id)

    return send


# ---------------------------------------------------------------------------
# L1: crash window observability and fail-closed restart
# ---------------------------------------------------------------------------


def test_replacement_marker_exists_before_send_and_clears_on_success(tmp_path):
    bot = ControlBot()
    ctx = _context(tmp_path, bot)
    db = ctx.bot_data["db"]
    _seed_previous(db, bot)
    seen = {}

    async def send():
        seen["marker"] = db.get_control_message_replacement(CHAT_ID)
        return _message(999)

    result = asyncio.run(
        control_message.ControlMessageLifecycle(db, bot).replace(
            CHAT_ID, command="start", send=send
        )
    )

    assert seen["marker"] is not None
    assert seen["marker"]["previous_message_id"] == 700
    assert db.get_control_message_replacement(CHAT_ID) is None
    assert db.get_active_control_message(CHAT_ID)["message_id"] == result.message.message_id


def test_crash_after_send_before_persist_is_observable_and_blocks_restart(
    tmp_path, monkeypatch
):
    bot = ControlBot()
    ctx = _context(tmp_path, bot)
    db = ctx.bot_data["db"]
    _seed_previous(db, bot)
    original = db.set_active_control_message
    fail = {"on": True}

    def maybe_fail(*args, **kwargs):
        if fail["on"]:
            raise _SimulatedCrash()
        return original(*args, **kwargs)

    monkeypatch.setattr(db, "set_active_control_message", maybe_fail)

    with pytest.raises(_SimulatedCrash):
        _run_start(ctx, bot)

    new_id = bot.sent[-1].message_id
    assert bot.live == {new_id: bot.sent[-1].text}
    assert db.get_active_control_message(CHAT_ID) is None
    assert db.get_control_message_replacement(CHAT_ID) is not None

    fail["on"] = False
    lifecycle = control_message.ControlMessageLifecycle(db, bot)
    with pytest.raises(control_message.ControlMessageError) as info:
        asyncio.run(lifecycle.replace(CHAT_ID, command="start", send=_replace_send(1001)))

    assert info.value.code == "uncertain_replacement"
    assert len(bot.sent) == 1
    assert db.get_active_control_message(CHAT_ID) is None
    assert db.get_control_message_diagnostic(CHAT_ID)["code"] == "uncertain_replacement"

    # Operator recovery: remove the orphan in Telegram, then clear the marker.
    db.clear_control_message_replacement(CHAT_ID)
    result = asyncio.run(lifecycle.replace(CHAT_ID, command="start", send=_replace_send(1001)))
    assert db.get_active_control_message(CHAT_ID)["message_id"] == result.message.message_id
    assert db.get_control_message_replacement(CHAT_ID) is None


def test_persist_rollback_failure_keeps_uncertainty_marker(tmp_path, monkeypatch):
    bot = ControlBot()
    ctx = _context(tmp_path, bot)
    db = ctx.bot_data["db"]
    _seed_previous(db, bot)

    def fail(*_a, **_k):
        raise RuntimeError("settings write failed")

    monkeypatch.setattr(db, "set_active_control_message", fail)
    bot.delete_errors[999] = Forbidden("Forbidden: bot is not a member")

    with pytest.raises(control_message.ControlMessageError) as info:
        asyncio.run(
            control_message.ControlMessageLifecycle(db, bot).replace(
                CHAT_ID, command="start", send=_replace_send(999)
            )
        )

    assert info.value.code == "persist_failed"
    assert db.get_control_message_replacement(CHAT_ID) is not None
    assert db.get_control_message_diagnostic(CHAT_ID)["code"] == "rollback_delete_failed"
    assert any(
        event[0] == "delete" and event[1] == 999 for event in bot.events
    )


# ---------------------------------------------------------------------------
# L2: single-writer process lock
# ---------------------------------------------------------------------------


def test_writer_lock_excludes_second_holder_and_releases(tmp_path):
    from bot.runtime_lock import WriterLockError, acquire_writer_lock

    db_path = tmp_path / "bot.sqlite3"
    first = acquire_writer_lock(db_path)
    try:
        with pytest.raises(WriterLockError):
            acquire_writer_lock(db_path)
    finally:
        first.release()

    second = acquire_writer_lock(db_path)
    second.release()


# ---------------------------------------------------------------------------
# L3: bounded lock lifecycle
# ---------------------------------------------------------------------------


def test_lock_registry_is_empty_after_success_and_failure(tmp_path):
    bot = ControlBot()
    ctx = _context(tmp_path, bot)
    db = ctx.bot_data["db"]
    lifecycle = control_message.ControlMessageLifecycle(db, bot)

    asyncio.run(lifecycle.replace(CHAT_ID, command="start", send=_replace_send(1000)))
    assert lifecycle._locks == {}

    async def fail():
        raise RuntimeError("send failed")

    with pytest.raises(RuntimeError):
        asyncio.run(lifecycle.replace(CHAT_ID, command="start", send=fail))
    assert lifecycle._locks == {}


def test_same_chat_waits_for_holder_and_cleans_up(tmp_path):
    bot = ControlBot()
    ctx = _context(tmp_path, bot)
    db = ctx.bot_data["db"]
    lifecycle = control_message.ControlMessageLifecycle(db, bot)
    order = []

    async def go():
        entered = asyncio.Event()
        release = asyncio.Event()

        async def first():
            order.append("first")
            entered.set()
            await release.wait()
            return _message(1001)

        async def second():
            order.append("second")
            return _message(1002)

        t1 = asyncio.create_task(lifecycle.replace(CHAT_ID, command="start", send=first))
        await entered.wait()
        t2 = asyncio.create_task(lifecycle.replace(CHAT_ID, command="start", send=second))
        await asyncio.sleep(0)
        assert order == ["first"]
        assert lifecycle._locks[CHAT_ID].users == 2
        release.set()
        await asyncio.gather(t1, t2)

    asyncio.run(go())
    assert order == ["first", "second"]
    assert db.get_active_control_message(CHAT_ID)["message_id"] == 1002
    assert lifecycle._locks == {}


def test_cancelled_waiter_does_not_leak_or_evict_held_lock(tmp_path):
    bot = ControlBot()
    ctx = _context(tmp_path, bot)
    db = ctx.bot_data["db"]
    lifecycle = control_message.ControlMessageLifecycle(db, bot)

    async def go():
        entered = asyncio.Event()
        release = asyncio.Event()

        async def first():
            entered.set()
            await release.wait()
            return _message(1001)

        async def second():
            return _message(1002)

        t1 = asyncio.create_task(lifecycle.replace(CHAT_ID, command="start", send=first))
        await entered.wait()
        t2 = asyncio.create_task(lifecycle.replace(CHAT_ID, command="start", send=second))
        await asyncio.sleep(0)
        t2.cancel()
        with pytest.raises(asyncio.CancelledError):
            await t2
        assert CHAT_ID in lifecycle._locks
        release.set()
        await t1

    asyncio.run(go())
    assert lifecycle._locks == {}


def test_unrelated_chats_are_not_serialized(tmp_path):
    bot = ControlBot()
    ctx = _context(tmp_path, bot)
    db = ctx.bot_data["db"]
    lifecycle = control_message.ControlMessageLifecycle(db, bot)
    entered = set()

    async def go():
        release = asyncio.Event()

        async def send(chat_id, message_id):
            entered.add(chat_id)
            await release.wait()
            return _message(message_id)

        t1 = asyncio.create_task(
            lifecycle.replace(201, command="start", send=lambda: send(201, 1201))
        )
        t2 = asyncio.create_task(
            lifecycle.replace(202, command="start", send=lambda: send(202, 1202))
        )
        for _ in range(50):
            if len(entered) == 2:
                break
            await asyncio.sleep(0)
        assert entered == {201, 202}
        release.set()
        await asyncio.gather(t1, t2)

    asyncio.run(go())
    assert lifecycle._locks == {}
    assert db.get_active_control_message(201)["message_id"] == 1201
    assert db.get_active_control_message(202)["message_id"] == 1202


# ---------------------------------------------------------------------------
# L4: structured delete-error classification
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "error, expected",
    [
        (Forbidden("Forbidden: bot is not a member of the chat"), "delete_forbidden"),
        (BadRequest("Message can't be deleted"), "delete_restricted"),
        (TimedOut(), "delete_transient"),
        (RetryAfter(3), "delete_transient"),
        (BadRequest("Message is not a valid message"), "delete_rejected"),
        (RuntimeError("unexpected delete failure"), "delete_unknown"),
    ],
)
def test_delete_error_classification_aborts_with_stable_code(
    tmp_path, error, expected
):
    bot = ControlBot()
    ctx = _context(tmp_path, bot)
    db = ctx.bot_data["db"]
    _seed_previous(db, bot)
    bot.delete_errors[700] = error

    with pytest.raises(control_message.ControlMessageError) as info:
        _run_start(ctx, bot)

    assert info.value.code == expected
    assert bot.sent == []
    assert db.get_active_control_message(CHAT_ID)["message_id"] == 700
    assert db.get_control_message_diagnostic(CHAT_ID)["code"] == expected


def test_delete_already_gone_is_reconciled_and_replacement_proceeds(tmp_path):
    bot = ControlBot()
    ctx = _context(tmp_path, bot)
    db = ctx.bot_data["db"]
    _seed_previous(db, bot)
    bot.live.pop(700)
    bot.delete_errors[700] = BadRequest("Message to delete not found")

    update = _run_start(ctx, bot)

    active = db.get_active_control_message(CHAT_ID)
    assert active["message_id"] == update.message.reply_messages[0].message_id
    assert db.get_control_message_replacement(CHAT_ID) is None
    assert len(bot.live) == 1


# ---------------------------------------------------------------------------
# L5: long-content fallback keeps a control message
# ---------------------------------------------------------------------------


def _chat_update_with_too_long_once(bot, *, control_error=None):
    update = _update(bot, "/chat")
    original = update.message.reply_text
    calls = {"n": 0}

    async def reply_text(text, **kwargs):
        # OHB2-CHAT-COMMAND-LATENCY-REMEDIATION: رسالة «جارٍ فتح آخر شات…» هي أول
        # reply_text الآن ولا تدخل في عدّاد محاولات العرض — «too long» يفجّر إرسال
        # العرض نفسه كما كان القصد الأصلي لهذا المساعد.
        if text == h._CHAT_PROCESSING_TEXT:
            return await original(text, **kwargs)
        calls["n"] += 1
        if calls["n"] == 1:
            raise BadRequest("Message is too long")
        if control_error is not None and calls["n"] == 2:
            raise control_error
        return await original(text, **kwargs)

    update.message.reply_text = reply_text
    return update, calls


def test_chat_long_fallback_sends_and_persists_replacement_control(tmp_path):
    bot = ControlBot()
    ctx = _context(tmp_path, bot, client=_conversation_client())
    db = ctx.bot_data["db"]
    _seed_previous(db, bot)
    update, calls = _chat_update_with_too_long_once(bot)

    asyncio.run(h.chat(update, ctx))

    active = db.get_active_control_message(CHAT_ID)
    controls = [m for m in bot.sent if m.reply_markup is not None]
    assert calls["n"] == 2
    assert len(controls) == 1
    assert active["message_id"] == controls[0].message_id
    assert active["command"] == "chat"
    assert controls[0].message_id in bot.live
    assert 700 not in bot.live
    assert db.get_control_message_replacement(CHAT_ID) is None


def test_chat_long_content_failure_is_fail_closed(tmp_path, monkeypatch):
    bot = ControlBot()
    ctx = _context(tmp_path, bot, client=_conversation_client())
    db = ctx.bot_data["db"]
    _seed_previous(db, bot)
    update, _calls = _chat_update_with_too_long_once(bot)

    async def fail_long(*_a, **_k):
        raise RuntimeError("long content failed")

    monkeypatch.setattr(h, "send_long", fail_long)
    asyncio.run(h.chat(update, ctx))

    assert db.get_active_control_message(CHAT_ID) is None
    assert db.get_control_message_replacement(CHAT_ID) is None
    assert db.get_control_message_diagnostic(CHAT_ID)["code"] == "long_content_failed"
    assert [m for m in bot.sent if m.reply_markup is not None] == []
    assert 700 not in bot.live


def test_chat_control_replacement_failure_is_fail_closed(tmp_path):
    bot = ControlBot()
    ctx = _context(tmp_path, bot, client=_conversation_client())
    db = ctx.bot_data["db"]
    _seed_previous(db, bot)
    update, _calls = _chat_update_with_too_long_once(
        bot, control_error=BadRequest("control send failed")
    )

    asyncio.run(h.chat(update, ctx))

    assert db.get_active_control_message(CHAT_ID) is None
    assert db.get_control_message_replacement(CHAT_ID) is None
    assert db.get_control_message_diagnostic(CHAT_ID)["code"] == "control_replacement_failed"
    assert [m for m in bot.sent if m.reply_markup is not None] == []
    assert 700 not in bot.live


@pytest.mark.parametrize(
    "control_error",
    [
        NetworkError("network down"),
        TimedOut("timed out"),
        RetryAfter(1),
        RuntimeError("unknown send failure"),
    ],
    ids=["network", "timed-out", "retry-after", "unknown"],
)
def test_chat_long_fallback_ambiguous_control_failure_retains_marker(
    tmp_path, control_error
):
    bot = ControlBot()
    ctx = _context(tmp_path, bot, client=_conversation_client())
    db = ctx.bot_data["db"]
    _seed_previous(db, bot)
    bot.live[9000] = "unrelated message"
    update, _calls = _chat_update_with_too_long_once(
        bot, control_error=control_error
    )

    asyncio.run(h.chat(update, ctx))

    assert db.get_active_control_message(CHAT_ID) is None
    assert db.get_control_message_replacement(CHAT_ID) is not None
    assert db.get_control_message_diagnostic(CHAT_ID)["code"] == "control_replacement_failed"
    assert [m for m in bot.sent if m.reply_markup is not None] == []
    assert 700 not in bot.live
    assert 9000 in bot.live

    # Both subsequent commands must fail closed while the uncertainty marker exists.
    with pytest.raises(control_message.ControlMessageError) as info:
        _run_start(ctx, bot)
    assert info.value.code == "uncertain_replacement"
    assert db.get_control_message_replacement(CHAT_ID) is not None
    assert [m for m in bot.sent if m.reply_markup is not None] == []
    assert 9000 in bot.live

    chat_update = _update(bot, "/chat")
    assert asyncio.run(h.chat(chat_update, ctx)) is None
    assert db.get_control_message_replacement(CHAT_ID) is not None
    assert [m for m in bot.sent if m.reply_markup is not None] == []
    assert 9000 in bot.live


@pytest.mark.parametrize(
    "control_error",
    [BadRequest("control rejected"), Forbidden("bot was blocked")],
    ids=["bad-request", "forbidden"],
)
def test_chat_long_fallback_definitive_control_rejection_clears_marker(
    tmp_path, control_error
):
    bot = ControlBot()
    ctx = _context(tmp_path, bot, client=_conversation_client())
    db = ctx.bot_data["db"]
    _seed_previous(db, bot)
    update, _calls = _chat_update_with_too_long_once(
        bot, control_error=control_error
    )

    asyncio.run(h.chat(update, ctx))

    assert db.get_active_control_message(CHAT_ID) is None
    assert db.get_control_message_replacement(CHAT_ID) is None
    assert db.get_control_message_diagnostic(CHAT_ID)["code"] == "control_replacement_failed"
    assert [m for m in bot.sent if m.reply_markup is not None] == []
    assert 700 not in bot.live


def test_chat_long_fallback_persist_failure_with_failed_rollback_retains_marker(
    tmp_path, monkeypatch
):
    bot = ControlBot()
    ctx = _context(tmp_path, bot, client=_conversation_client())
    db = ctx.bot_data["db"]
    _seed_previous(db, bot)
    bot.live[9000] = "unrelated message"
    update, _calls = _chat_update_with_too_long_once(bot)

    def fail_persist(*_a, **_k):
        raise RuntimeError("settings write failed")

    monkeypatch.setattr(db, "set_active_control_message", fail_persist)
    # OHB2-CHAT-COMMAND-LATENCY-REMEDIATION: status=5000, content fragment=5001,
    # fallback control message=5002. Rollback must fail.
    bot.delete_errors[5002] = Forbidden("Forbidden: bot is not a member")

    asyncio.run(h.chat(update, ctx))

    assert db.get_active_control_message(CHAT_ID) is None
    assert db.get_control_message_replacement(CHAT_ID) is not None
    assert db.get_control_message_diagnostic(CHAT_ID)["code"] == "rollback_delete_failed"
    assert 5002 in bot.live
    assert 9000 in bot.live


# ---------------------------------------------------------------------------
# L6: missing acceptance and failure-branch regressions
# ---------------------------------------------------------------------------


def test_chat_without_target_keeps_previous_control_message(tmp_path):
    bot = ControlBot()
    ctx = _context(tmp_path, bot)
    db = ctx.bot_data["db"]
    _seed_previous(db, bot)

    _run_chat(ctx, bot)

    assert db.get_active_control_message(CHAT_ID)["message_id"] == 700
    assert 700 in bot.live
    assert bot.deleted == []


def test_chat_rejection_keeps_previous_control_message(tmp_path):
    bot = ControlBot()
    ctx = _context(tmp_path, bot, client=OpenClient(None))
    db = ctx.bot_data["db"]
    _seed_previous(db, bot)

    update = _run_chat(ctx, bot)

    assert db.get_active_control_message(CHAT_ID)["message_id"] == 700
    assert 700 in bot.live
    # OHB2-CHAT-COMMAND-LATENCY-REMEDIATION: الحذف الوحيد المسموح هو مسح رسالة
    # الحالة المؤقتة الأولى — رسالة التحكم السابقة (700) لا تُمَسّ في الرفض.
    status_id = update.message.reply_messages[0].message_id
    assert bot.deleted == [(CHAT_ID, status_id)]
    assert 700 not in {message_id for _chat_id, message_id in bot.deleted}


def test_delete_not_confirmed_is_fail_closed(tmp_path):
    bot = ControlBot()
    ctx = _context(tmp_path, bot)
    db = ctx.bot_data["db"]
    _seed_previous(db, bot)
    bot.delete_returns_false.add(700)

    with pytest.raises(control_message.ControlMessageError) as info:
        _run_start(ctx, bot)

    assert info.value.code == "delete_not_confirmed"
    assert bot.sent == []
    assert 700 in bot.live
    assert db.get_active_control_message(CHAT_ID)["message_id"] == 700
    assert db.get_control_message_diagnostic(CHAT_ID)["code"] == "delete_not_confirmed"


def test_delete_state_clear_failed_is_fail_closed(tmp_path, monkeypatch):
    bot = ControlBot()
    ctx = _context(tmp_path, bot)
    db = ctx.bot_data["db"]
    _seed_previous(db, bot)

    def fail(*_a, **_k):
        raise RuntimeError("clear failed")

    monkeypatch.setattr(db, "clear_active_control_message", fail)

    with pytest.raises(control_message.ControlMessageError) as info:
        _run_start(ctx, bot)

    assert info.value.code == "delete_state_clear_failed"
    assert bot.sent == []
    assert 700 not in bot.live
    assert db.get_active_control_message(CHAT_ID)["message_id"] == 700
    assert db.get_control_message_diagnostic(CHAT_ID)["code"] == "delete_state_clear_failed"


def test_state_read_failed_is_fail_closed(tmp_path, monkeypatch):
    bot = ControlBot()
    ctx = _context(tmp_path, bot)
    db = ctx.bot_data["db"]
    _seed_previous(db, bot)

    def fail(*_a, **_k):
        raise RuntimeError("read failed")

    monkeypatch.setattr(db, "get_active_control_message", fail)

    with pytest.raises(control_message.ControlMessageError) as info:
        _run_start(ctx, bot)

    assert info.value.code == "state_read_failed"
    assert bot.sent == []
    assert bot.deleted == []
    assert db.get_control_message_diagnostic(CHAT_ID)["code"] == "state_read_failed"


def test_forbidden_delete_keeps_old_message_and_does_not_send(tmp_path):
    bot = ControlBot()
    ctx = _context(tmp_path, bot)
    db = ctx.bot_data["db"]
    _seed_previous(db, bot)
    bot.delete_errors[700] = Forbidden("Forbidden: bot was blocked by the user")

    with pytest.raises(control_message.ControlMessageError) as info:
        _run_start(ctx, bot)

    assert info.value.code == "delete_forbidden"
    assert bot.sent == []
    assert 700 in bot.live
    assert db.get_active_control_message(CHAT_ID)["message_id"] == 700


def test_multi_chat_isolation(tmp_path):
    bot = ControlBot()
    ctx = _context(tmp_path, bot)
    db = ctx.bot_data["db"]
    _seed_previous(db, bot, message_id=701, chat_id=201)
    _seed_previous(db, bot, message_id=702, chat_id=202)
    lifecycle = control_message.ControlMessageLifecycle(db, bot)

    async def go():
        await asyncio.gather(
            lifecycle.replace(201, command="start", send=_replace_send(801)),
            lifecycle.replace(202, command="start", send=_replace_send(802)),
        )

    asyncio.run(go())

    assert db.get_active_control_message(201)["message_id"] == 801
    assert db.get_active_control_message(202)["message_id"] == 802
    assert sorted(bot.deleted) == [(201, 701), (202, 702)]
    assert 701 not in bot.live and 702 not in bot.live
    assert lifecycle._locks == {}
