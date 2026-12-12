"""OHB2-DEF001-POST-AUDIT (F-5) — pending-attachment race at prompt acceptance.

Deterministic interleaving: the early routing classification in
`_handle_accompanying_text` sees `NONE`; an attachment batch is then committed (on
another connection, exactly as a concurrent `AttachmentService.accept` would) before
`_send_prompt` reaches `add_or_group_outbox`. The acceptance guard must re-classify
inside the outbox transaction and refuse to queue the prompt.

The injection point is `handlers._is_deleted_with_retry`, which sits between the
non-atomic pre-check and the outbox transaction. It is patched only in these tests.
"""
from __future__ import annotations

import bot.handlers as h_mod
from bot import update_outcomes as uo
from bot.db import (
    ATTACHMENT_BATCH_CANCELLED,
    ATTACHMENT_BATCH_INTENT_RECORDED,
    ATTACHMENT_BATCH_PENDING,
    Database,
)

from tests.test_attachment_batch_state_routing_f1_1a import (
    _client,
    _harness,
    _live_t0,
)
from tests.test_duplicate_update_dispatch import CID_A, CID_B, OWNER_ID

U = iter(range(7_500_000, 7_600_000))
TEXT = "برومت عادي"


def _inject_batch_at_acceptance(
    monkeypatch, a, *, batch_id: str, cid: str, status: str = ATTACHMENT_BATCH_PENDING
) -> None:
    """Create a batch exactly after the early classification and before acceptance."""
    original = h_mod._is_deleted_with_retry
    db_path = a.h.app.bot_data["config"].db_path
    created = False

    async def _inject(db, conversation_id):
        nonlocal created
        if not created:
            Database(db_path).create_attachment_batch(
                batch_id, OWNER_ID, cid, _live_t0(), status=status
            )
            created = True
        return await original(db, conversation_id)

    monkeypatch.setattr(h_mod, "_is_deleted_with_retry", _inject)


def _audit(db: Database, batch_id: str):
    row = db._conn.execute(
        "SELECT value FROM settings WHERE key=?",
        (f"attachment_cancellation_audit:{batch_id}",),
    ).fetchone()
    return None if row is None else row[0]


def test_pending_batch_created_before_acceptance_blocks_dispatch(tmp_path, monkeypatch):
    a = _harness(tmp_path, monkeypatch, _client())
    a.route(CID_A)
    _inject_batch_at_acceptance(
        monkeypatch, a, batch_id="race-pending", cid=CID_A
    )

    uid = next(U)
    a.process(uid, TEXT)
    a.h.deliver_pending()

    assert a.db.get_attachment_batch("race-pending").status == ATTACHMENT_BATCH_PENDING
    assert a.db.update_outcome(uid) == uo.REJECTED_INELIGIBLE
    assert a.replies == [h_mod.ATTACHMENT_TEXT_UNRESOLVED_TEXT]
    assert a.db.count_outbox() == 0
    assert a.h.client.sends == []


def test_pending_batch_in_other_conversation_does_not_block_target(tmp_path, monkeypatch):
    a = _harness(tmp_path, monkeypatch, _client())
    a.route(CID_A)
    _inject_batch_at_acceptance(
        monkeypatch, a, batch_id="race-other", cid=CID_B
    )

    a.process(next(U), TEXT)
    a.h.deliver_pending()

    assert a.db.get_attachment_batch("race-other").status == ATTACHMENT_BATCH_PENDING
    assert a.h.client.sends == [(CID_A, TEXT)]


def test_intent_recorded_created_before_acceptance_blocks_dispatch(tmp_path, monkeypatch):
    a = _harness(tmp_path, monkeypatch, _client())
    a.route(CID_A)
    _inject_batch_at_acceptance(
        monkeypatch,
        a,
        batch_id="race-intent",
        cid=CID_A,
        status=ATTACHMENT_BATCH_INTENT_RECORDED,
    )

    uid = next(U)
    a.process(uid, TEXT)
    a.h.deliver_pending()

    assert (
        a.db.get_attachment_batch("race-intent").status
        == ATTACHMENT_BATCH_INTENT_RECORDED
    )
    assert a.db.update_outcome(uid) == uo.REJECTED_INELIGIBLE
    assert a.db.count_outbox() == 0
    assert a.h.client.sends == []


def test_cancelled_batch_created_before_acceptance_does_not_block(tmp_path, monkeypatch):
    a = _harness(tmp_path, monkeypatch, _client())
    a.route(CID_A)
    _inject_batch_at_acceptance(
        monkeypatch,
        a,
        batch_id="race-cancelled",
        cid=CID_A,
        status=ATTACHMENT_BATCH_CANCELLED,
    )

    a.process(next(U), TEXT)
    a.h.deliver_pending()

    assert (
        a.db.get_attachment_batch("race-cancelled").status
        == ATTACHMENT_BATCH_CANCELLED
    )
    assert a.h.client.sends == [(CID_A, TEXT)]
    assert _audit(a.db, "race-cancelled") is None
