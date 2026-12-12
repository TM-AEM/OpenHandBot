"""OHB2-DEF001-FINAL — Handler-level `/attachments_cancel` for `intent_recorded`.

The database layer already cancels `intent_recorded` atomically with a permanent
audit row; this module exercises the **actual Telegram handler** (`handlers.
attachments_cancel`) so command syntax, authorization, user-visible replies, audit
evidence and failure/rollback behaviour are verified end to end (no Telegram network:
the update/context are real PTB objects, replies are captured).
"""
from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, timezone

import pytest

import bot.handlers as h
from bot.attachments import StagingStore, staging_root_for
from bot.db import (
    ATTACHMENT_BATCH_CANCELLED,
    ATTACHMENT_BATCH_DISPATCHING,
    ATTACHMENT_BATCH_EXPIRED,
    ATTACHMENT_BATCH_INTENT_RECORDED,
    ATTACHMENT_BATCH_UNCERTAIN,
    ATTACHMENT_ITEM_STORED,
    Database,
)

from tests.test_duplicate_update_dispatch import CHAT_ID, CID_A, OWNER_ID
from tests.test_handlers import make_context, make_update

CID_B = "22222222333344445555666677778888"
OWNER = OWNER_ID
OTHER = OWNER_ID + 1
U = iter(range(7_100_000, 7_200_000))

USAGE = "الاستخدام: /attachments_cancel"
CANCELLED_MSG = "اتلغت معالجة الدفعة"
ALREADY_MSG = "ملغاة بالفعل"
NOT_FOUND_MSG = "مفيش دفعة بالمعرّف"
NOT_ELIGIBLE_MSG = "الإلغاء مسموح فقط لدفعة pending أو intent_recorded"
DUPLICATE_MSG = "التحديث ده اتعالج قبل كده"


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _live_t0() -> str:
    return (datetime.now(timezone.utc) - timedelta(minutes=1)).isoformat()


def _ctx(tmp_path):
    ctx = make_context(OWNER, tmp_path)
    ctx.bot_data["attachment_store"] = StagingStore(
        ctx.bot_data["db"], str(tmp_path / "t.sqlite3")
    )
    return ctx


def _intent(db: Database, batch_id: str = "b1", *, owner: int = OWNER,
            cid: str = CID_A, message_id: int = 77) -> None:
    db.create_attachment_batch(batch_id, owner, cid, _live_t0())
    got = db.record_attachment_intent(
        batch_id,
        telegram_id=owner,
        conversation_id=cid,
        intent_text=f"نيّة {batch_id}",
        now=_now(),
        update_id=next(U),
        chat_id=CHAT_ID,
        message_id=message_id,
    )
    assert got == batch_id
    assert db.get_attachment_batch(batch_id).status == ATTACHMENT_BATCH_INTENT_RECORDED


def _audit(db: Database, batch_id: str):
    row = db._conn.execute(
        "SELECT value FROM settings WHERE key=?",
        (f"attachment_cancellation_audit:{batch_id}",),
    ).fetchone()
    return None if row is None else row[0]


def _identities(db: Database, batch_id: str) -> list[tuple]:
    return [
        tuple(r)
        for r in db._conn.execute(
            "SELECT telegram_id, chat_id, message_id, conversation_id "
            "FROM attachment_message_identity WHERE batch_id=? ORDER BY message_id",
            (batch_id,),
        ).fetchall()
    ]


def _call(ctx, args, *, user: int = OWNER, uid: int | None = None):
    update = make_update(user, "/attachments_cancel")
    update.update_id = next(U) if uid is None else uid
    update.args = list(args)
    ctx.args = list(args)
    asyncio.run(h.attachments_cancel(update, ctx))
    return update


# ---------------------------------------------------------------------------
# Happy path, audit evidence, and user-visible response
# ---------------------------------------------------------------------------
def test_intent_recorded_cancel_succeeds_with_audit_and_keeps_evidence(tmp_path):
    ctx = _ctx(tmp_path)
    db = ctx.bot_data["db"]
    _intent(db, "b1")
    token = "tok-cancel-1"
    db.add_attachment_item(
        "it1", "b1", staging_token=token, display_name="a.txt",
        size_bytes=3, status=ATTACHMENT_ITEM_STORED, now=_now(),
    )
    root = staging_root_for(str(tmp_path / "t.sqlite3"))
    root.mkdir(parents=True, exist_ok=True)
    staged = root / token
    staged.write_bytes(b"abc")
    intent_before = db.get_attachment_batch("b1").intent_text
    ident_before = _identities(db, "b1")
    assert intent_before and ident_before

    update = _call(ctx, ["b1", "confirm"])

    assert db.get_attachment_batch("b1").status == ATTACHMENT_BATCH_CANCELLED
    assert len(update.message.replies) == 1
    reply = update.message.replies[0]
    assert CANCELLED_MSG in reply
    # Must not claim a remote upload was cancelled (none happened at intent_recorded).
    assert "رفع" not in reply and "تم الإرسال" not in reply and "اتبعت" not in reply
    audit = _audit(db, "b1")
    assert audit is not None
    assert audit.startswith(f"{OWNER}|") and audit.endswith("intent_recorded->cancelled")
    assert db.get_attachment_batch("b1").intent_text == intent_before
    assert _identities(db, "b1") == ident_before
    assert staged.read_bytes() == b"abc"  # bytes never deleted
    assert db.list_attachment_items("b1")[0].status == ATTACHMENT_ITEM_STORED


def test_pending_cancel_via_handler_still_works(tmp_path):
    ctx = _ctx(tmp_path)
    db = ctx.bot_data["db"]
    db.create_attachment_batch("p1", OWNER, CID_A, _live_t0())
    update = _call(ctx, ["p1", "confirm"])
    assert db.get_attachment_batch("p1").status == ATTACHMENT_BATCH_CANCELLED
    assert CANCELLED_MSG in update.message.replies[0]
    assert _audit(db, "p1").endswith("pending->cancelled")


# ---------------------------------------------------------------------------
# Syntax and confirmation
# ---------------------------------------------------------------------------
@pytest.mark.parametrize(
    "args",
    [[], ["b1"], ["b1", "yes"], ["b1", "confirm", "extra"], ["", "confirm"]],
)
def test_bad_syntax_or_missing_confirm_is_rejected(tmp_path, args):
    ctx = _ctx(tmp_path)
    db = ctx.bot_data["db"]
    _intent(db, "b1")
    update = _call(ctx, args)
    assert db.get_attachment_batch("b1").status == ATTACHMENT_BATCH_INTENT_RECORDED
    assert len(update.message.replies) == 1
    assert USAGE in update.message.replies[0]
    assert _audit(db, "b1") is None


def test_confirm_token_is_case_insensitive(tmp_path):
    ctx = _ctx(tmp_path)
    db = ctx.bot_data["db"]
    _intent(db, "b1")
    _call(ctx, ["b1", "CoNfIrM"])
    assert db.get_attachment_batch("b1").status == ATTACHMENT_BATCH_CANCELLED


# ---------------------------------------------------------------------------
# Authorization and ownership
# ---------------------------------------------------------------------------
def test_unauthorized_user_is_rejected_without_state_change(tmp_path):
    ctx = _ctx(tmp_path)
    db = ctx.bot_data["db"]
    _intent(db, "b1")
    update = _call(ctx, ["b1", "confirm"], user=OTHER)
    assert db.get_attachment_batch("b1").status == ATTACHMENT_BATCH_INTENT_RECORDED
    assert update.message.replies == []  # no data leaked to an unauthorized user
    assert _audit(db, "b1") is None


def test_unknown_batch_id_reports_not_found(tmp_path):
    ctx = _ctx(tmp_path)
    db = ctx.bot_data["db"]
    update = _call(ctx, ["does-not-exist", "confirm"])
    assert NOT_FOUND_MSG in update.message.replies[0]
    assert _audit(db, "does-not-exist") is None


def test_batch_of_another_owner_reports_not_found(tmp_path):
    ctx = _ctx(tmp_path)
    db = ctx.bot_data["db"]
    _intent(db, "b1", owner=OTHER)
    update = _call(ctx, ["b1", "confirm"], user=OWNER)
    assert NOT_FOUND_MSG in update.message.replies[0]
    assert db.get_attachment_batch("b1").status == ATTACHMENT_BATCH_INTENT_RECORDED
    assert _audit(db, "b1") is None


def test_mismatched_identity_evidence_is_preserved_and_cancel_proceeds(tmp_path):
    ctx = _ctx(tmp_path)
    db = ctx.bot_data["db"]
    _intent(db, "b1")
    db._conn.execute(
        "INSERT INTO attachment_message_identity "
        "(telegram_id, chat_id, message_id, batch_id, conversation_id, created_at) "
        "VALUES (?, ?, ?, ?, ?, ?)",
        (OWNER, CHAT_ID, 78, "b1", CID_B, _now()),
    )
    db._conn.commit()
    before = _identities(db, "b1")
    assert len(before) == 2 and {r[3] for r in before} == {CID_A, CID_B}

    update = _call(ctx, ["b1", "confirm"])

    assert db.get_attachment_batch("b1").status == ATTACHMENT_BATCH_CANCELLED
    assert CANCELLED_MSG in update.message.replies[0]
    assert _identities(db, "b1") == before  # mismatched evidence is not rewritten
    assert _audit(db, "b1") is not None


# ---------------------------------------------------------------------------
# Idempotency and duplicate delivery
# ---------------------------------------------------------------------------
def test_repeated_command_is_idempotent_and_audit_is_stable(tmp_path):
    ctx = _ctx(tmp_path)
    db = ctx.bot_data["db"]
    _intent(db, "b1")
    _call(ctx, ["b1", "confirm"])
    first_audit = _audit(db, "b1")
    second = _call(ctx, ["b1", "confirm"])
    assert ALREADY_MSG in second.message.replies[0]
    assert db.get_attachment_batch("b1").status == ATTACHMENT_BATCH_CANCELLED
    assert _audit(db, "b1") == first_audit


def test_duplicate_update_id_is_ignored_without_second_audit(tmp_path):
    ctx = _ctx(tmp_path)
    db = ctx.bot_data["db"]
    _intent(db, "b1")
    uid = next(U)
    _call(ctx, ["b1", "confirm"], uid=uid)
    first_audit = _audit(db, "b1")
    second = _call(ctx, ["b1", "confirm"], uid=uid)
    assert DUPLICATE_MSG in second.message.replies[0]
    assert _audit(db, "b1") == first_audit


# ---------------------------------------------------------------------------
# Failure / rollback
# ---------------------------------------------------------------------------
def test_database_failure_rolls_back_and_never_reports_success(tmp_path, monkeypatch):
    ctx = _ctx(tmp_path)
    db = ctx.bot_data["db"]
    _intent(db, "b1")
    intent_before = db.get_attachment_batch("b1").intent_text

    def boom(*_a, **_k):
        raise RuntimeError("simulated db failure after audit insert")

    monkeypatch.setattr(db, "mark_update_outcome", boom)
    update = make_update(OWNER, "/attachments_cancel")
    update.update_id = next(U)
    ctx.args = ["b1", "confirm"]

    with pytest.raises(RuntimeError):
        asyncio.run(h.attachments_cancel(update, ctx))

    assert update.message.replies == []  # no success reply on failure
    assert db.get_attachment_batch("b1").status == ATTACHMENT_BATCH_INTENT_RECORDED
    assert db.get_attachment_batch("b1").intent_text == intent_before
    assert _audit(db, "b1") is None


@pytest.mark.parametrize(
    "status", [ATTACHMENT_BATCH_DISPATCHING, ATTACHMENT_BATCH_UNCERTAIN,
               ATTACHMENT_BATCH_EXPIRED]
)
def test_non_cancellable_states_are_rejected(tmp_path, status):
    ctx = _ctx(tmp_path)
    db = ctx.bot_data["db"]
    db.create_attachment_batch("x1", OWNER, CID_A, _live_t0(), status=status)
    update = _call(ctx, ["x1", "confirm"])
    assert NOT_ELIGIBLE_MSG in update.message.replies[0]
    assert db.get_attachment_batch("x1").status == status
    assert _audit(db, "x1") is None
