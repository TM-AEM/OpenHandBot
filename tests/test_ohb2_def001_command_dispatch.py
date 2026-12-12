"""OHB2-DEF001-POST-AUDIT (T-3) — real `/attachments_cancel` command dispatch.

These tests go through `Application.process_update` (the same dispatcher used in
production) instead of calling `handlers.attachments_cancel` directly. The only test
seam is the bot identity: `Application` is not initialized (no Telegram network), so the
tests set `app.bot._bot_user` to a synthetic `User` with a username. That is exactly what
`CommandHandler.check_update` needs; no live Telegram connection is used.
"""
from __future__ import annotations

from datetime import datetime, timezone

from telegram import Chat, Message, MessageEntity, Update, User
from telegram.ext import CommandHandler

import bot.handlers as h_mod
from bot import update_outcomes as uo
from bot.app import BOT_COMMANDS
from bot.db import (
    ATTACHMENT_BATCH_CANCELLED,
    ATTACHMENT_BATCH_INTENT_RECORDED,
    Database,
)

from tests.test_attachment_batch_state_routing_f1_1a import (
    _client,
    _harness,
    _live_t0,
)
from tests.test_duplicate_update_dispatch import CHAT_ID, CID_A, OWNER_ID

OTHER_OWNER = OWNER_ID + 1
_INTENT_UIDS = iter(range(7_200_000, 7_300_000))
_MSG_IDS = iter(range(10_000, 20_000))

CANCELLED_MSG = "اتلغت معالجة الدفعة"
USAGE_MSG = "الاستخدام: /attachments_cancel"
NOT_FOUND_MSG = "مفيش دفعة بالمعرّف"


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _intent(db: Database, batch_id: str = "b1") -> None:
    db.create_attachment_batch(batch_id, OWNER_ID, CID_A, _live_t0())
    got = db.record_attachment_intent(
        batch_id,
        telegram_id=OWNER_ID,
        conversation_id=CID_A,
        intent_text=f"نيّة {batch_id}",
        now=_now(),
        update_id=next(_INTENT_UIDS),
        chat_id=CHAT_ID,
        message_id=next(_MSG_IDS),
    )
    assert got == batch_id
    assert db.get_attachment_batch(batch_id).status == ATTACHMENT_BATCH_INTENT_RECORDED


def _audit(db: Database, batch_id: str):
    row = db._conn.execute(
        "SELECT value FROM settings WHERE key=?",
        (f"attachment_cancellation_audit:{batch_id}",),
    ).fetchone()
    return None if row is None else row[0]


def _command_update(
    app, update_id: int, text: str, *, user_id: int = OWNER_ID
) -> Update:
    command = text.split()[0]
    message = Message(
        message_id=next(_MSG_IDS),
        date=None,
        chat=Chat(id=CHAT_ID, type="private"),
        from_user=User(id=user_id, first_name="owner", is_bot=False),
        text=text,
        entities=[
            MessageEntity(
                type=MessageEntity.BOT_COMMAND, offset=0, length=len(command)
            )
        ],
    )
    message.set_bot(app.bot)
    update = Update(update_id=update_id, message=message)
    update.set_bot(app.bot)
    return update


def _ready(tmp_path, monkeypatch):
    a = _harness(tmp_path, monkeypatch, _client())
    a.h.app.bot._bot_user = User(
        id=999, first_name="bot", is_bot=True, username="test_bot"
    )
    return a


def test_command_is_registered_with_the_real_handler(tmp_path, monkeypatch):
    a = _ready(tmp_path, monkeypatch)
    assert "attachments_cancel" in {name for name, _ in BOT_COMMANDS}
    registered = [
        handler
        for group in a.h.app.handlers.values()
        for handler in group
        if isinstance(handler, CommandHandler)
        and "attachments_cancel" in handler.commands
    ]
    assert len(registered) == 1
    assert registered[0].callback is h_mod.attachments_cancel


def test_dispatch_cancels_intent_recorded_with_audit_and_response(tmp_path, monkeypatch):
    a = _ready(tmp_path, monkeypatch)
    _intent(a.db, "b1")
    intent_before = a.db.get_attachment_batch("b1").intent_text

    a.h.process(_command_update(a.h.app, 7_300_001, "/attachments_cancel b1 confirm"))

    assert a.db.get_attachment_batch("b1").status == ATTACHMENT_BATCH_CANCELLED
    audit = _audit(a.db, "b1")
    assert audit is not None
    assert audit.startswith(f"{OWNER_ID}|")
    assert audit.endswith("intent_recorded->cancelled")
    assert a.replies and CANCELLED_MSG in a.replies[0]
    assert a.db.get_attachment_batch("b1").intent_text == intent_before
    assert a.db.update_outcome(7_300_001) == uo.DURABLE_COMPLETED


def test_dispatch_parses_args_and_rejects_missing_confirm(tmp_path, monkeypatch):
    a = _ready(tmp_path, monkeypatch)
    _intent(a.db, "b1")

    a.h.process(_command_update(a.h.app, 7_300_002, "/attachments_cancel b1"))

    assert a.db.get_attachment_batch("b1").status == ATTACHMENT_BATCH_INTENT_RECORDED
    assert a.replies and USAGE_MSG in a.replies[0]
    assert _audit(a.db, "b1") is None


def test_dispatch_enforces_owner_authorization(tmp_path, monkeypatch):
    a = _ready(tmp_path, monkeypatch)
    _intent(a.db, "b1")

    a.h.process(
        _command_update(
            a.h.app, 7_300_003, "/attachments_cancel b1 confirm", user_id=OTHER_OWNER
        )
    )

    assert a.db.get_attachment_batch("b1").status == ATTACHMENT_BATCH_INTENT_RECORDED
    assert a.replies == []
    assert _audit(a.db, "b1") is None


def test_dispatch_reports_unknown_batch_without_state_change(tmp_path, monkeypatch):
    a = _ready(tmp_path, monkeypatch)
    _intent(a.db, "b1")

    a.h.process(
        _command_update(a.h.app, 7_300_004, "/attachments_cancel does-not-exist confirm")
    )

    assert a.db.get_attachment_batch("b1").status == ATTACHMENT_BATCH_INTENT_RECORDED
    assert a.replies and NOT_FOUND_MSG in a.replies[0]
    assert _audit(a.db, "does-not-exist") is None
