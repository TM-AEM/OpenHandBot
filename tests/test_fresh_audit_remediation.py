"""Fresh full-bot audit regressions: cleanup, creation completion, lease ownership."""
from __future__ import annotations

import asyncio
from datetime import datetime, timedelta

from telegram.error import Forbidden

from bot import outbox
from bot.db import (
    CLEANUP_CONFIRMATION_HANDLED_INLINE,
    CLEANUP_FAILED,
    OUTBOX_SENT,
    Database,
)

CID = "conv-audit"
OWNER = 4242
TEXT = "برومت"
EXACT = "تم الإرسال بنجاح"


class FakeMessage:
    def __init__(self, message_id: int):
        self.message_id = message_id


class RecordingBot:
    def __init__(self, *, send_gate=None, delete_error=None, on_send_start=None):
        self.send_gate = send_gate
        self.delete_error = delete_error
        self.on_send_start = on_send_start
        self.sent: list[tuple[int, str]] = []
        self.send_calls: list[tuple[int, str]] = []
        self.deleted: list[tuple[int, int]] = []
        self.next_message_id = 500

    async def send_message(self, chat_id=None, text=None, **kw):
        self.send_calls.append((chat_id, text))
        if self.on_send_start is not None:
            self.on_send_start()
        if self.send_gate is not None:
            await self.send_gate.wait()
        self.sent.append((chat_id, text))
        message = FakeMessage(self.next_message_id)
        self.next_message_id += 1
        return message

    async def delete_message(self, chat_id=None, message_id=None, **kw):
        if self.delete_error is not None:
            raise self.delete_error
        self.deleted.append((chat_id, message_id))


class NoSleep:
    async def __call__(self, _delay):
        return None


def _db(tmp_path):
    return Database(str(tmp_path / "audit.sqlite3"))


def _future(seconds: int = 30) -> str:
    return (datetime.fromisoformat(outbox.now_iso()) + timedelta(seconds=seconds)).isoformat()


async def _wait_with_diagnostics(
    awaitable,
    label: str,
    *,
    timeout: float,
    send_calls: list[tuple[int, str]],
    task: asyncio.Task | None = None,
):
    """Await with a bounded timeout and a failure that identifies the stuck path."""
    try:
        return await asyncio.wait_for(awaitable, timeout=timeout)
    except asyncio.TimeoutError:
        state = (
            f"task_done={task.done()}, task_cancelled={task.cancelled()}"
            if task is not None
            else "task=not_applicable"
        )
        raise AssertionError(
            f"{label} timed out after {timeout}s; {state}; send_calls={send_calls}"
        ) from None


def test_cleanup_forbidden_chat_not_found_is_not_success(tmp_path):
    db = _db(tmp_path)
    try:
        oid = db.add_outbox(CID, OWNER, TEXT, outbox.now_iso(), telegram_message_id=11)
        db.set_outbox_status(oid, OUTBOX_SENT, outbox.now_iso())
        assert db.begin_outbox_cleanup(
            oid,
            CLEANUP_CONFIRMATION_HANDLED_INLINE,
            outbox.now_iso(),
            delay_seconds=0,
            confirmation_already_deleted=True,
        )
        bot = RecordingBot(delete_error=Forbidden("chat not found"))
        asyncio.run(outbox._run_persisted_cleanup(db, bot, oid, sleep=NoSleep()))
        item = db.get_outbox(oid)
        assert item.cleanup_state == CLEANUP_FAILED
        assert item.cleanup_attempts == outbox.MAX_CLEANUP_ATTEMPTS
    finally:
        db.close()


def test_legacy_creation_notice_is_normalized(tmp_path):
    db = _db(tmp_path)
    try:
        db.add_completion_pending(
            outbox.COMPLETION_KIND_CREATION,
            7,
            OWNER,
            CID,
            outbox.now_iso(),
            title="شات",
            notice_text="اتبعت ✅",
        )
        item = db.get_completion_pending(outbox.COMPLETION_KIND_CREATION, 7)
        bot = RecordingBot()
        asyncio.run(outbox._complete_creation(db, bot, item))
        assert bot.sent == [(OWNER, EXACT)]
    finally:
        db.close()


def test_concurrent_creation_completion_sends_one_notice(tmp_path):
    """R-03: bounded, assertion-based concurrency check for creation completion.

    The waits are explicit and short: if the first path never reaches a send, the test
    fails with a diagnostic `AssertionError` (for example when the claim mechanism is
    removed) instead of hanging until the global pytest timeout.
    """
    db = _db(tmp_path)
    try:
        db.add_completion_pending(
            outbox.COMPLETION_KIND_CREATION,
            8,
            OWNER,
            CID,
            outbox.now_iso(),
            title="شات",
            notice_text="بدأ الشات",
        )
        item = db.get_completion_pending(outbox.COMPLETION_KIND_CREATION, 8)

        async def scenario():
            release = asyncio.Event()
            send_started = asyncio.Event()
            bot = RecordingBot(send_gate=release, on_send_start=send_started.set)
            first = asyncio.create_task(outbox._complete_creation(db, bot, item))
            second = None
            try:
                await _wait_with_diagnostics(
                    send_started.wait(),
                    "creation completion did not claim the row before sending",
                    timeout=2.0,
                    send_calls=bot.send_calls,
                    task=first,
                )
                second = asyncio.create_task(outbox._complete_creation(db, bot, item))
                await _wait_with_diagnostics(
                    second,
                    "second completion path did not finish",
                    timeout=2.0,
                    send_calls=bot.send_calls,
                    task=second,
                )
                # The second path must not send while the first path owns the lease.
                assert bot.send_calls == [(OWNER, "بدأ الشات")]
                release.set()
                await _wait_with_diagnostics(
                    first,
                    "first completion path did not finish after release",
                    timeout=2.0,
                    send_calls=bot.send_calls,
                    task=first,
                )
            finally:
                release.set()
                pending = [t for t in (first, second) if t is not None and not t.done()]
                for task in pending:
                    task.cancel()
                if pending:
                    await asyncio.gather(*pending, return_exceptions=True)
            return bot

        bot = asyncio.run(scenario())
        assert bot.sent == [(OWNER, "بدأ الشات")]
        assert db.get_completion_pending(outbox.COMPLETION_KIND_CREATION, 8) is None
    finally:
        db.close()


def test_wait_diagnostics_include_task_state_and_send_calls():
    """F-01: a bounded wait failure must identify the path and its observed state."""

    async def scenario():
        task = asyncio.create_task(asyncio.sleep(10))
        try:
            try:
                await _wait_with_diagnostics(
                    task,
                    "second completion path did not finish",
                    timeout=0.01,
                    send_calls=[(OWNER, "observed")],
                    task=task,
                )
            except AssertionError as exc:
                message = str(exc)
                assert "second completion path did not finish timed out" in message
                assert "task_done=True" in message
                assert "send_calls=[(4242, 'observed')]" in message
            else:
                raise AssertionError("expected a diagnostic timeout")
        finally:
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)

    asyncio.run(scenario())


def test_stale_completion_owner_cannot_clear_newer_lease(tmp_path):
    db = _db(tmp_path)
    try:
        db.add_completion_pending(
            outbox.COMPLETION_KIND_OUTBOX, 9, OWNER, CID, outbox.now_iso(),
            title="شات", notice_text=EXACT,
        )
        first = db.claim_completion_by_id(
            outbox.COMPLETION_KIND_OUTBOX, 9, outbox.now_iso(), _future(30)
        )
        assert first is not None
        db._conn.execute(
            "UPDATE completion_pending SET next_attempt_at=? WHERE ref_kind=? AND ref_id=?",
            ("2000-01-01T00:00:00+00:00", outbox.COMPLETION_KIND_OUTBOX, 9),
        )
        db._conn.commit()
        second = db.claim_completion_by_id(
            outbox.COMPLETION_KIND_OUTBOX, 9, outbox.now_iso(), _future(60)
        )
        assert second is not None and second.next_attempt_at != first.next_attempt_at
        assert db.clear_completion_pending(
            outbox.COMPLETION_KIND_OUTBOX, 9, lease_until=first.next_attempt_at
        ) is False
        row = db.get_completion_pending(outbox.COMPLETION_KIND_OUTBOX, 9)
        assert row is not None and row.next_attempt_at == second.next_attempt_at
    finally:
        db.close()


def test_completion_lease_renewal_requires_current_owner(tmp_path):
    db = _db(tmp_path)
    try:
        db.add_completion_pending(
            outbox.COMPLETION_KIND_OUTBOX, 11, OWNER, CID, outbox.now_iso(),
            title="شات", notice_text=EXACT,
        )
        first = db.claim_completion_by_id(
            outbox.COMPLETION_KIND_OUTBOX, 11, outbox.now_iso(), _future(30)
        )
        assert first is not None
        new_lease = _future(90)
        assert db.renew_completion_claim(
            outbox.COMPLETION_KIND_OUTBOX,
            11,
            first.next_attempt_at,
            outbox.now_iso(),
            new_lease,
        )
        assert db.completion_claim_is_current(
            outbox.COMPLETION_KIND_OUTBOX, 11, new_lease, outbox.now_iso()
        )
        assert not db.renew_completion_claim(
            outbox.COMPLETION_KIND_OUTBOX,
            11,
            first.next_attempt_at,
            outbox.now_iso(),
            _future(120),
        )
    finally:
        db.close()


def test_stale_completion_owner_cannot_bump_newer_lease(tmp_path):
    db = _db(tmp_path)
    try:
        db.add_completion_pending(
            outbox.COMPLETION_KIND_OUTBOX, 10, OWNER, CID, outbox.now_iso(),
            title="شات", notice_text=EXACT,
        )
        first = db.claim_completion_by_id(
            outbox.COMPLETION_KIND_OUTBOX, 10, outbox.now_iso(), _future(30)
        )
        assert first is not None
        db._conn.execute(
            "UPDATE completion_pending SET next_attempt_at=? WHERE ref_kind=? AND ref_id=?",
            ("2000-01-01T00:00:00+00:00", outbox.COMPLETION_KIND_OUTBOX, 10),
        )
        db._conn.commit()
        second = db.claim_completion_by_id(
            outbox.COMPLETION_KIND_OUTBOX, 10, outbox.now_iso(), _future(60)
        )
        assert second is not None
        assert db.bump_completion_attempt(
            outbox.COMPLETION_KIND_OUTBOX,
            10,
            outbox.now_iso(),
            error="stale",
            next_attempt_at=_future(120),
            max_attempts=5,
            lease_until=first.next_attempt_at,
        ) == 0
        row = db.get_completion_pending(outbox.COMPLETION_KIND_OUTBOX, 10)
        assert row is not None and row.next_attempt_at == second.next_attempt_at
        assert row.attempts == 0
    finally:
        db.close()


def test_completion_renewal_rejects_caller_own_expired_lease(tmp_path):
    """R-01: renewal is fenced by `next_attempt_at > now`, not only by lease equality.

    The existing renewal test hands in a value that no longer matches the row, so the
    equality predicate alone already rejects it. Here the caller presents the exact
    value stored in the row, but that lease has expired: renewing it would extend a
    claim that another worker is already eligible to take.
    """
    db = _db(tmp_path)
    try:
        db.add_completion_pending(
            outbox.COMPLETION_KIND_OUTBOX, 12, OWNER, CID, outbox.now_iso(),
            title="شات", notice_text=EXACT,
        )
        claim = db.claim_completion_by_id(
            outbox.COMPLETION_KIND_OUTBOX, 12, outbox.now_iso(), _future(30)
        )
        assert claim is not None
        expired_at = "2000-01-01T00:00:00+00:00"
        db._conn.execute(
            "UPDATE completion_pending SET next_attempt_at=? WHERE ref_kind=? AND ref_id=?",
            (expired_at, outbox.COMPLETION_KIND_OUTBOX, 12),
        )
        db._conn.commit()
        expired_claim = db.get_completion_pending(outbox.COMPLETION_KIND_OUTBOX, 12)
        assert expired_claim is not None
        # The caller owns the stored value, yet the lease is expired: renewal must fail.
        assert db.renew_completion_claim(
            outbox.COMPLETION_KIND_OUTBOX,
            12,
            expired_claim.next_attempt_at,
            outbox.now_iso(),
            _future(300),
        ) is False
        assert db.completion_claim_is_current(
            outbox.COMPLETION_KIND_OUTBOX, 12, expired_claim.next_attempt_at, outbox.now_iso()
        ) is False
        row = db.get_completion_pending(outbox.COMPLETION_KIND_OUTBOX, 12)
        assert row is not None and row.next_attempt_at == expired_at

        # Boundary: a lease that expires exactly at `now` is already not renewable.
        boundary = outbox.now_iso()
        db._conn.execute(
            "UPDATE completion_pending SET next_attempt_at=? WHERE ref_kind=? AND ref_id=?",
            (boundary, outbox.COMPLETION_KIND_OUTBOX, 12),
        )
        db._conn.commit()
        assert db.renew_completion_claim(
            outbox.COMPLETION_KIND_OUTBOX, 12, boundary, boundary, _future(300)
        ) is False
        row = db.get_completion_pending(outbox.COMPLETION_KIND_OUTBOX, 12)
        assert row is not None and row.next_attempt_at == boundary
    finally:
        db.close()


def test_completion_renewal_rejects_exhausted_row_with_unexpired_lease(tmp_path):
    """F-04: exhaustion is a separate renewal fence from lease expiry."""
    db = _db(tmp_path)
    try:
        db.add_completion_pending(
            outbox.COMPLETION_KIND_OUTBOX, 13, OWNER, CID, outbox.now_iso(),
            title="شات", notice_text=EXACT,
        )
        claim = db.claim_completion_by_id(
            outbox.COMPLETION_KIND_OUTBOX, 13, outbox.now_iso(), _future(30)
        )
        assert claim is not None
        db._conn.execute(
            "UPDATE completion_pending SET exhausted=1 WHERE ref_kind=? AND ref_id=?",
            (outbox.COMPLETION_KIND_OUTBOX, 13),
        )
        db._conn.commit()
        exhausted = db.get_completion_pending(outbox.COMPLETION_KIND_OUTBOX, 13)
        assert exhausted is not None
        assert exhausted.exhausted == 1
        assert exhausted.next_attempt_at == claim.next_attempt_at

        assert db.renew_completion_claim(
            outbox.COMPLETION_KIND_OUTBOX,
            13,
            exhausted.next_attempt_at,
            outbox.now_iso(),
            _future(300),
        ) is False
        assert db.completion_claim_is_current(
            outbox.COMPLETION_KIND_OUTBOX,
            13,
            exhausted.next_attempt_at,
            outbox.now_iso(),
        ) is False
        row = db.get_completion_pending(outbox.COMPLETION_KIND_OUTBOX, 13)
        assert row is not None
        assert row.next_attempt_at == exhausted.next_attempt_at
        assert row.exhausted == 1
    finally:
        db.close()


def test_unknown_completion_kind_fails_closed(tmp_path, monkeypatch):
    """F-02: an unknown ref_kind must never be dispatched as creation work."""
    db = _db(tmp_path)
    try:
        db.add_completion_pending(
            "unsupported", 31, OWNER, CID, outbox.now_iso(),
            title="شات", notice_text="نص",
        )
        item = db.get_completion_pending("unsupported", 31)
        assert item is not None
        called: list[str] = []

        async def fake_outbox(*args, **kwargs):
            called.append("outbox")

        async def fake_creation(*args, **kwargs):
            called.append("creation")

        monkeypatch.setattr(outbox, "_complete_outbox", fake_outbox)
        monkeypatch.setattr(outbox, "_complete_creation", fake_creation)
        bot = RecordingBot()
        worker = outbox.CompletionWorker(None, db, bot)
        asyncio.run(worker._process(item))

        assert called == []
        assert bot.send_calls == []
        row = db.get_completion_pending("unsupported", 31)
        assert row is not None
        assert row.attempts == 1
        assert row.last_error == "UnsupportedCompletionKindError"
    finally:
        db.close()


def _creation_pending(db, ref_id: int, notice: str = "بدأ الشات"):
    db.add_completion_pending(
        outbox.COMPLETION_KIND_CREATION, ref_id, OWNER, CID, outbox.now_iso(),
        title="شات", notice_text=notice,
    )
    return db.get_completion_pending(outbox.COMPLETION_KIND_CREATION, ref_id)


def _expire_creation_claim(db, ref_id: int) -> None:
    db._conn.execute(
        "UPDATE completion_pending SET next_attempt_at=? WHERE ref_kind=? AND ref_id=?",
        ("2000-01-01T00:00:00+00:00", outbox.COMPLETION_KIND_CREATION, ref_id),
    )
    db._conn.commit()


def test_creation_delivery_allowed_for_current_claim(tmp_path):
    """R-02: a valid, current claim still authorizes exactly one delivery."""
    db = _db(tmp_path)
    try:
        _creation_pending(db, 20)
        claim = db.claim_completion_by_id(
            outbox.COMPLETION_KIND_CREATION, 20, outbox.now_iso(), _future(30)
        )
        assert claim is not None
        bot = RecordingBot()
        asyncio.run(outbox._complete_creation(db, bot, claim, claimed=True))
        assert bot.sent == [(OWNER, "بدأ الشات")]
        assert db.get_completion_pending(outbox.COMPLETION_KIND_CREATION, 20) is None
    finally:
        db.close()


def test_creation_delivery_rejected_for_expired_claim(tmp_path):
    """R-02: an expired claim must not authorize a Telegram send."""
    db = _db(tmp_path)
    try:
        _creation_pending(db, 21)
        assert db.claim_completion_by_id(
            outbox.COMPLETION_KIND_CREATION, 21, outbox.now_iso(), _future(30)
        ) is not None
        _expire_creation_claim(db, 21)
        stale = db.get_completion_pending(outbox.COMPLETION_KIND_CREATION, 21)
        bot = RecordingBot()
        asyncio.run(outbox._complete_creation(db, bot, stale, claimed=True))
        assert bot.send_calls == []
        assert bot.sent == []
        row = db.get_completion_pending(outbox.COMPLETION_KIND_CREATION, 21)
        assert row is not None and row.next_attempt_at == "2000-01-01T00:00:00+00:00"
        assert row.attempts == 0 and row.exhausted == 0
    finally:
        db.close()


def test_creation_delivery_rejected_for_superseded_claim(tmp_path):
    """R-02: after a takeover, the previous owner cannot deliver."""
    db = _db(tmp_path)
    try:
        _creation_pending(db, 22)
        stale_claim = db.claim_completion_by_id(
            outbox.COMPLETION_KIND_CREATION, 22, outbox.now_iso(), _future(30)
        )
        assert stale_claim is not None
        _expire_creation_claim(db, 22)
        new_owner = db.claim_completion_by_id(
            outbox.COMPLETION_KIND_CREATION, 22, outbox.now_iso(), _future(60)
        )
        assert new_owner is not None
        bot = RecordingBot()
        asyncio.run(outbox._complete_creation(db, bot, stale_claim, claimed=True))
        assert bot.send_calls == []
        row = db.get_completion_pending(outbox.COMPLETION_KIND_CREATION, 22)
        assert row is not None and row.next_attempt_at == new_owner.next_attempt_at
    finally:
        db.close()


def test_creation_delivery_rejected_when_claim_disappears_before_send(tmp_path):
    """R-02: a claim removed from the store before the send cannot authorize it."""
    db = _db(tmp_path)
    try:
        _creation_pending(db, 23)
        claim = db.claim_completion_by_id(
            outbox.COMPLETION_KIND_CREATION, 23, outbox.now_iso(), _future(30)
        )
        assert claim is not None
        assert db.clear_completion_pending(
            outbox.COMPLETION_KIND_CREATION, 23, lease_until=claim.next_attempt_at
        ) is True
        bot = RecordingBot()
        asyncio.run(outbox._complete_creation(db, bot, claim, claimed=True))
        assert bot.send_calls == []
        assert db.get_completion_pending(outbox.COMPLETION_KIND_CREATION, 23) is None
    finally:
        db.close()


def test_unclaimed_creation_caller_still_claims_and_delivers(tmp_path):
    """R-02: legitimate unclaimed callers keep working (claim taken inside)."""
    db = _db(tmp_path)
    try:
        item = _creation_pending(db, 24)
        bot = RecordingBot()
        asyncio.run(outbox._complete_creation(db, bot, item))
        assert bot.sent == [(OWNER, "بدأ الشات")]
        assert db.get_completion_pending(outbox.COMPLETION_KIND_CREATION, 24) is None
    finally:
        db.close()
