"""Coverage-ratchet recovery tests for meaningful uncovered branches.

These tests target existing persisted-state and delivery-boundary behavior. They do
not change production behavior, coverage baselines, or CI configuration.
"""
from __future__ import annotations

import asyncio
import sqlite3
from datetime import datetime, timedelta

import pytest

from bot import outbox
from bot.db import (
    ATTACHMENT_BATCH_PENDING,
    ATTACHMENT_ITEM_STORED,
    Database,
    INBOX_DELETE_DELETED,
    INBOX_DELETE_MISSING,
    INBOX_DELETE_PROTECTED,
)
from bot.notifier import Notifier

NOW = "2026-01-01T00:00:00+00:00"


class _SearchClient:
    async def search_conversations(self, limit=20, page_id=None):
        return {"items": [], "next_page_id": None}


class _Bot:
    def __init__(self):
        self.sent = []

    async def send_message(self, chat_id=None, text=None, **kwargs):
        self.sent.append((chat_id, text))


class _FakeLeaseDb:
    def __init__(self, outcomes):
        self._outcomes = list(outcomes)
        self.calls = []

    def renew_completion_claim(self, ref_kind, ref_id, lease_until, now, new_lease_until):
        self.calls.append((ref_kind, ref_id, lease_until, now, new_lease_until))
        outcome = self._outcomes.pop(0) if self._outcomes else False
        if isinstance(outcome, Exception):
            raise outcome
        return outcome


def test_response_input_seen_covers_durable_boundary_and_last_input(tmp_path):
    db = Database(str(tmp_path / "seen.sqlite3"))
    try:
        assert db.response_input_seen(1, None) is False
        assert db.response_input_seen(1, True) is False

        db.mark_update_processed(101, NOW)
        assert db.response_input_seen(1, 101) is True

        db.mark_update_outcome(102, NOW, "failed_permanent")
        assert db.response_input_seen(1, 102) is True

        db.mark_update_processed(103, NOW)
        assert db.reset_polling_lifecycle(NOW) is True
        assert db.response_input_seen(1, 103) is True  # previous-lifecycle evidence
    finally:
        db.close()


def test_response_input_seen_covers_boundary_and_last_input(tmp_path):
    db = Database(str(tmp_path / "seen-boundary.sqlite3"))
    try:
        db.commit_batch_outcomes([(104, "durable_completed")], NOW)
        assert db.response_input_seen(1, 99) is True  # current acknowledgment boundary

        assert db.begin_response_input(1, 105, NOW) is not None
        assert db.response_input_seen(1, 105) is True  # per-chat last input
        assert db.response_input_seen(1, 999) is False
    finally:
        db.close()


def test_record_notification_sent_if_current_rejects_stale_and_rolls_back(
    tmp_path, monkeypatch
):
    db = Database(str(tmp_path / "notification.sqlite3"))
    try:
        db.upsert_notification_state(
            "c1",
            status="finished",
            notified_status="running",
            transition_seq=2,
            updated_at=NOW,
        )
        assert db.record_notification_sent_if_current("c1", "finished", NOW) is False
        assert db.record_notification_sent_if_current("c1", "finished", NOW, 1) is False
        assert db.get_notification_state("c1").notified_status == "running"

        assert db.record_notification_sent_if_current("c1", "finished", NOW, 2) is True
        assert db.get_notification_state("c1").notified_status == "finished"

        db.upsert_notification_state("c1", notified_status="running", updated_at=NOW)

        def fail_write(*args, **kwargs):
            raise RuntimeError("write failed")

        monkeypatch.setattr(db, "record_notification_sent", fail_write)
        with pytest.raises(RuntimeError):
            db.record_notification_sent_if_current("c1", "finished", NOW, 2)
        assert db.get_notification_state("c1").notified_status == "running"
    finally:
        db.close()


def test_inbox_delete_eligibility_protects_evidence_and_allows_clean_row(tmp_path):
    db = Database(str(tmp_path / "inbox.sqlite3"))
    try:
        assert db.inbox_item_delete_eligibility(9999) == INBOX_DELETE_MISSING

        clean = db.add_inbox_item("clean", "t", "terminal", "m", NOW)
        db.mark_inbox_read(clean, NOW)
        assert db.inbox_item_delete_eligibility(clean) == INBOX_DELETE_DELETED

        unknown = db.add_inbox_item("unknown", "t", "weird", "m", NOW)
        db.mark_inbox_read(unknown, NOW)
        assert db.inbox_item_delete_eligibility(unknown) == INBOX_DELETE_PROTECTED

        pending = db.add_inbox_event("pending", "t", "terminal", "m", NOW)
        db.mark_inbox_read(pending, NOW)
        assert db.inbox_item_delete_eligibility(pending) == INBOX_DELETE_PROTECTED

        unread = db.add_inbox_item("unread", "t", "terminal", "m", NOW)
        assert db.inbox_item_delete_eligibility(unread) == INBOX_DELETE_PROTECTED

        event_ref = db.add_inbox_item("event-ref", "t", "terminal", "m", NOW)
        db.mark_inbox_read(event_ref, NOW)
        db.set_notifier_pending("event-ref", "finished", NOW, event_id=event_ref)
        assert db.inbox_item_delete_eligibility(event_ref) == INBOX_DELETE_PROTECTED

        conversation_ref = db.add_inbox_item("conversation-ref", "t", "terminal", "m", NOW)
        db.mark_inbox_read(conversation_ref, NOW)
        db.set_notifier_pending("conversation-ref", "finished", NOW)
        assert db.inbox_item_delete_eligibility(conversation_ref) == INBOX_DELETE_PROTECTED

        open_outbox = db.add_inbox_item("open-outbox", "t", "terminal", "m", NOW)
        db.mark_inbox_read(open_outbox, NOW)
        db.add_outbox("open-outbox", 99, "prompt", NOW)
        assert db.inbox_item_delete_eligibility(open_outbox) == INBOX_DELETE_PROTECTED
    finally:
        db.close()


def test_delete_inbox_item_is_atomic_for_protected_and_eligible_rows(tmp_path):
    db = Database(str(tmp_path / "delete-inbox.sqlite3"))
    try:
        assert db.delete_inbox_item(9999) == INBOX_DELETE_MISSING

        protected = db.add_inbox_item("protected", "t", "terminal", "m", NOW)
        assert db.delete_inbox_item(protected) == INBOX_DELETE_PROTECTED
        assert db.get_inbox_item(protected) is not None

        eligible = db.add_inbox_item("eligible", "t", "terminal", "m", NOW)
        db.mark_inbox_read(eligible, NOW)
        assert db.delete_inbox_item(eligible) == INBOX_DELETE_DELETED
        assert db.get_inbox_item(eligible) is None
    finally:
        db.close()


def test_add_creation_job_rejects_processed_and_stale_awaiting(tmp_path):
    db = Database(str(tmp_path / "creation.sqlite3"))
    try:
        db.mark_update_processed(500, NOW)
        assert db.add_creation_job(99, "o/r", "x", NOW, update_id=500) == 0

        assert db.add_creation_job(
            99, "o/r", "x", NOW, consume_awaiting=(123, "newchat")
        ) == 0

        db.set_awaiting(
            124,
            "o/r",
            "newchat",
            now=datetime.fromisoformat(NOW) - timedelta(minutes=30),
        )
        assert db.add_creation_job(
            99, "o/r", "x", NOW, consume_awaiting=(124, "newchat")
        ) == 0
        assert db.get_awaiting(124) == (None, None)

        job_id = db.add_creation_job(99, "o/r", "x", NOW, client_ref="ref")
        duplicate = db.add_creation_job(
            99, "o/r", "x", NOW, client_ref="ref", update_id=501
        )
        assert duplicate == job_id
        assert db.update_is_processed(501) is True
    finally:
        db.close()


def test_add_or_group_outbox_rejects_invalid_attachment_batch_reference(tmp_path):
    db = Database(str(tmp_path / "group.sqlite3"))
    try:
        malformed = "malformed batch id"
        db.create_attachment_batch(malformed, 1, "A", NOW, now=NOW)
        db.add_attachment_item(
            "malformed-item",
            malformed,
            staging_token="tok",
            display_name="a.txt",
            size_bytes=1,
            status=ATTACHMENT_ITEM_STORED,
            now=NOW,
        )

        # The row exists, so only the format guard can reject this identifier.
        assert db.add_or_group_outbox(
            "A",
            99,
            "x",
            NOW,
            block_on_attachment_state=1,
            attachment_batch_id=malformed,
        ) == 0
        assert db.count_outbox() == 0
        assert db.get_attachment_batch(malformed).status == ATTACHMENT_BATCH_PENDING
    finally:
        db.close()


def test_add_or_group_outbox_rejects_nonexistent_attachment_batch(tmp_path):
    db = Database(str(tmp_path / "group-missing.sqlite3"))
    try:
        # This identifier passes the format guard but has no batch row.
        try:
            result = db.add_or_group_outbox(
                "A",
                99,
                "x",
                NOW,
                block_on_attachment_state=1,
                attachment_batch_id="missing_batch",
            )
        except Exception as exc:  # pragma: no cover - mutation diagnostic
            pytest.fail(
                "nonexistent batch must be rejected without an exception, "
                f"got {type(exc).__name__}"
            )
        assert result == 0
        assert db.count_outbox() == 0
    finally:
        db.close()


def test_renew_completion_lease_extends_then_stops_on_loss_or_error(monkeypatch):
    monkeypatch.setattr(outbox, "COMPLETION_LEASE_RENEW_SECONDS", 0.0)

    async def run(outcomes):
        lease_state = ["lease-0"]
        lease_lost = asyncio.Event()
        db = _FakeLeaseDb(outcomes)
        task = asyncio.create_task(
            outbox._renew_completion_lease(
                db, "outbox", 1, lease_state, lease_lost
            )
        )
        await asyncio.wait_for(lease_lost.wait(), timeout=1.0)
        await task
        return db, lease_state

    db, lease_state = asyncio.run(run([True, False]))
    assert len(db.calls) == 2
    assert lease_state[0] != "lease-0"

    db, lease_state = asyncio.run(run([RuntimeError("db unavailable")]))
    assert len(db.calls) == 1
    assert lease_state == ["lease-0"]


def test_recover_pending_events_marks_exhausted_event_failed(tmp_path):
    db = Database(str(tmp_path / "recover.sqlite3"))
    try:
        event_id = db.add_inbox_event(
            "c1",
            "t",
            "proactive",
            "msg",
            NOW,
            event_key="recover-exhausted",
            chat_id=1,
            transition_status="finished",
            transition_seq=1,
        )
        db._conn.execute(
            "UPDATE notification_inbox SET delivery_attempts=5 WHERE id=?",
            (event_id,),
        )
        db._conn.commit()
        bot = _Bot()
        notifier = Notifier(_SearchClient(), db, bot, chat_id=1)

        asyncio.run(notifier._recover_pending_events())

        assert db.get_inbox_item(event_id).delivery_status == "failed"
        assert bot.sent == []
    finally:
        db.close()


def test_recover_pending_events_listing_failure_is_non_fatal(tmp_path, monkeypatch):
    db = Database(str(tmp_path / "recover-failure.sqlite3"))
    try:
        bot = _Bot()
        notifier = Notifier(_SearchClient(), db, bot, chat_id=1)

        def fail_listing(*args, **kwargs):
            raise sqlite3.OperationalError("database unavailable")

        monkeypatch.setattr(db, "list_due_pending_inbox", fail_listing)
        asyncio.run(notifier._recover_pending_events())

        assert bot.sent == []
    finally:
        db.close()
