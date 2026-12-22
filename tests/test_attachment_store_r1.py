"""OHB2-SOLID-R1 — Phase 1 attachment storage-boundary contract tests.

These tests lock in the *narrow* ``AttachmentStore`` boundary introduced in Phase 1:

1. Structural contract — ``Database`` (production) and ``FakeAttachmentStore``
   (dependency-free test double) both satisfy the 9-method
   :class:`bot.attachment_store.AttachmentStore` protocol.
2. Reaper isolation — :class:`bot.attachments.AttachmentReaper` depends ONLY on
   the 9 protocol methods. We prove this by driving the reaper with a *spy* fake
   and asserting every store call it makes is inside the protocol surface (it
   never reaches for the wider ``Database`` API).
3. Behavioural parity — given identical seed state, the reaper makes the *same*
   database-phase decisions against the Fake and against a real ``Database``.
4. Failure handling — the reaper degrades gracefully (fail-closed) when the
   store raises, and aborts the sweep cleanly when the expired-batch fetch fails.
5. Outbox/Attachment transaction invariant — ``add_or_group_outbox`` still moves
   a ``pending`` attachment batch to ``dispatching`` and creates exactly one
   outbox row **inside a single SQLite transaction** (regression guard; Phase 1
   must not disturb this).

The real ``Database`` is exercised for parity/invariant coverage; the Fake is a
pure in-memory stand-in (no SQLite, no inheritance from ``Database``) used for
fast, deterministic reaper isolation.

``list_attachment_batches_for_owner`` is deliberately NOT in this contract: the
reaper does not consume it, so it is out of the approved Phase 1 surface.
"""

from __future__ import annotations

import inspect
import sqlite3
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from bot import outbox as outbox_mod
from bot.attachment_store import AttachmentStore
from bot.attachments import AttachmentReaper
from bot.db import (
    ATTACHMENT_BATCH_CANCELLED,
    ATTACHMENT_BATCH_DELIVERED,
    ATTACHMENT_BATCH_EXPIRED,
    ATTACHMENT_BATCH_PENDING,
    ATTACHMENT_BATCH_REAPABLE_STATUSES,
    ATTACHMENT_ITEM_REAPED,
    ATTACHMENT_ITEM_STORED,
    OUTBOX_PENDING,
    AttachmentBatch,
    AttachmentItem,
    Database,
    _attachment_batch_deadline,
    _parse_iso,
)

# The exact surface the reaper is allowed to depend on.
PROTOCOL_METHODS = {
    "list_all_attachment_items",
    "list_all_attachment_batches",
    "list_attachment_batches_by_status",
    "list_expired_pending_attachment_batches",
    "try_transition_attachment_batch_status",
    "get_attachment_batch",
    "list_attachment_items",
    "list_attachment_items_by_status",
    "mark_attachment_item_reaped",
}

CHAT = 99
CID = "c1"


# --------------------------------------------------------------------------- #
# FakeAttachmentStore — dependency-free, deterministic, explicit state.
# --------------------------------------------------------------------------- #
class FakeAttachmentStore:
    """In-memory stand-in implementing exactly the 9-method protocol.

    No SQLite, no inheritance from ``Database``. State is held in plain dicts of
    real ``AttachmentBatch``/``AttachmentItem`` dataclasses so the object shape
    the reaper reads (``.status``, ``.batch_id``, ``.staging_token``, ...) is
    identical to production. ``_fail`` injects per-method failures; ``_calls``
    records the ordered method names the reaper invoked (for the boundary test).
    """

    def __init__(self):
        self._batches: dict[str, AttachmentBatch] = {}
        self._items: dict[str, AttachmentItem] = {}
        self._fail: set[str] = set()
        self._calls: list[str] = []

    # --- seeding helpers (test-only; NOT part of the protocol) -------------- #
    def seed_batch(
        self,
        batch_id: str,
        telegram_id: int,
        conversation_id: str,
        t0: str,
        *,
        status: str = ATTACHMENT_BATCH_PENDING,
    ) -> None:
        self._batches[batch_id] = AttachmentBatch(
            batch_id=batch_id,
            telegram_id=telegram_id,
            conversation_id=conversation_id,
            t0=t0,
            status=status,
        )

    def seed_item(
        self,
        item_id: str,
        batch_id: str,
        staging_token: str | None,
        *,
        status: str = ATTACHMENT_ITEM_STORED,
    ) -> None:
        self._items[item_id] = AttachmentItem(
            item_id=item_id,
            batch_id=batch_id,
            staging_token=staging_token,
            status=status,
        )

    # --- protocol implementation ------------------------------------------- #
    def _rec(self, name: str) -> None:
        self._calls.append(name)

    def _maybe_fail(self, name: str) -> None:
        if name in self._fail:
            raise RuntimeError(f"injected failure: {name}")

    def list_all_attachment_items(self) -> list[AttachmentItem]:
        self._rec("list_all_attachment_items")
        self._maybe_fail("list_all_attachment_items")
        return list(self._items.values())

    def list_all_attachment_batches(self) -> list[AttachmentBatch]:
        self._rec("list_all_attachment_batches")
        self._maybe_fail("list_all_attachment_batches")
        return list(self._batches.values())

    def list_attachment_batches_by_status(self, status: str) -> list[AttachmentBatch]:
        self._rec("list_attachment_batches_by_status")
        self._maybe_fail("list_attachment_batches_by_status")
        return [b for b in self._batches.values() if b.status == status]

    def list_expired_pending_attachment_batches(self, *, now_iso: str) -> list[AttachmentBatch]:
        self._rec("list_expired_pending_attachment_batches")
        self._maybe_fail("list_expired_pending_attachment_batches")
        # Mirror Database's fail-closed deadline semantics exactly.
        now_dt = _parse_iso(now_iso)
        expired: list[AttachmentBatch] = []
        for b in self._batches.values():
            if b.status != ATTACHMENT_BATCH_PENDING:
                continue
            deadline = _attachment_batch_deadline(b.t0)
            if deadline is None or now_dt is None or now_dt >= deadline:
                expired.append(b)
        return expired

    def try_transition_attachment_batch_status(
        self,
        batch_id: str,
        *,
        expected_status: str,
        new_status: str,
        now: str,
    ) -> bool:
        self._rec("try_transition_attachment_batch_status")
        self._maybe_fail("try_transition_attachment_batch_status")
        b = self._batches.get(batch_id)
        if b is None or b.status != expected_status:
            return False
        self._batches[batch_id] = replace(
            b, status=new_status, updated_at=now
        )
        return True

    def get_attachment_batch(self, batch_id: str) -> "AttachmentBatch | None":
        self._rec("get_attachment_batch")
        self._maybe_fail("get_attachment_batch")
        return self._batches.get(batch_id)

    def list_attachment_items(self, batch_id: str) -> list[AttachmentItem]:
        self._rec("list_attachment_items")
        self._maybe_fail("list_attachment_items")
        return [i for i in self._items.values() if i.batch_id == batch_id]

    def list_attachment_items_by_status(self, status: str) -> list[AttachmentItem]:
        self._rec("list_attachment_items_by_status")
        self._maybe_fail("list_attachment_items_by_status")
        return [i for i in self._items.values() if i.status == status]

    def mark_attachment_item_reaped(self, item_id: str) -> bool:
        self._rec("mark_attachment_item_reaped")
        self._maybe_fail("mark_attachment_item_reaped")
        i = self._items.get(item_id)
        if i is None or i.status not in (
            ATTACHMENT_BATCH_PENDING,
            ATTACHMENT_ITEM_STORED,
        ):
            return False
        batch = self._batches.get(i.batch_id)
        if batch is not None and batch.status not in ATTACHMENT_BATCH_REAPABLE_STATUSES:
            return False
        self._items[item_id] = replace(i, status=ATTACHMENT_ITEM_REAPED)
        return True


# --------------------------------------------------------------------------- #
# Shared seed data + reaper driver
# --------------------------------------------------------------------------- #
def _now() -> datetime:
    return datetime(2026, 12, 21, 12, 0, 0, tzinfo=timezone.utc)


def _seed_fake(fake: FakeAttachmentStore, now: datetime) -> None:
    t0_now = now.isoformat()
    t0_past = (now - timedelta(minutes=20)).isoformat()

    # b1: terminal (delivered) batch with 3 items (stored, pending, already reaped)
    fake.seed_batch("b1", 1, CID, t0_now, status=ATTACHMENT_BATCH_DELIVERED)
    fake.seed_item("tok1", "b1", "file_a", status=ATTACHMENT_ITEM_STORED)
    fake.seed_item("tok3", "b1", "file_c", status=ATTACHMENT_BATCH_PENDING)
    fake.seed_item("tok2", "b1", "file_b", status=ATTACHMENT_ITEM_REAPED)
    # b2: pending but already past its TTL -> should be marked expired
    fake.seed_batch("b2", 1, CID, t0_past, status=ATTACHMENT_BATCH_PENDING)
    # b3: cancelled -> skipped, never reaped
    fake.seed_batch("b3", 1, CID, t0_now, status=ATTACHMENT_BATCH_CANCELLED)
    # b4: delivered with NO items -> NOTHING outcome
    fake.seed_batch("b4", 1, CID, t0_now, status=ATTACHMENT_BATCH_DELIVERED)
    # orphan item (parent batch missing) -> reaped as orphan
    fake.seed_item("o1", "ghost", "file_o", status=ATTACHMENT_ITEM_STORED)


def _seed_db(db: Database, now: datetime) -> None:
    t0_now = now.isoformat()
    t0_past = (now - timedelta(minutes=20)).isoformat()

    db.create_attachment_batch("b1", 1, CID, t0_now, status=ATTACHMENT_BATCH_DELIVERED, now=t0_now)
    db.add_attachment_item("tok1", "b1", staging_token="file_a", display_name="a", size_bytes=3, content_sha256="a" * 64, status=ATTACHMENT_ITEM_STORED, now=t0_now)
    db.add_attachment_item("tok3", "b1", staging_token="file_c", display_name="c", size_bytes=3, content_sha256="c" * 64, status=ATTACHMENT_BATCH_PENDING, now=t0_now)
    db.add_attachment_item("tok2", "b1", staging_token="file_b", display_name="b", size_bytes=3, content_sha256="b" * 64, status=ATTACHMENT_ITEM_REAPED, now=t0_now)
    db.create_attachment_batch("b2", 1, CID, t0_past, status=ATTACHMENT_BATCH_PENDING, now=t0_past)
    db.create_attachment_batch("b3", 1, CID, t0_now, status=ATTACHMENT_BATCH_CANCELLED, now=t0_now)
    db.create_attachment_batch("b4", 1, CID, t0_now, status=ATTACHMENT_BATCH_DELIVERED, now=t0_now)
    db.add_attachment_item("o1", "ghost", staging_token="file_o", display_name="o", size_bytes=3, content_sha256="o" * 64, status=ATTACHMENT_ITEM_STORED, now=t0_now)


def _make_reaper(store, db_path: Path) -> AttachmentReaper:
    return AttachmentReaper(store, str(db_path), store=None)


def _db_state(db: Database) -> tuple[dict, dict]:
    batches = {b.batch_id: b.status for b in db.list_all_attachment_batches()}
    items = {i.item_id: i.status for i in db.list_all_attachment_items()}
    return batches, items


# --------------------------------------------------------------------------- #
# 1. Structural contract
# --------------------------------------------------------------------------- #
def test_database_satisfies_attachment_store_protocol(tmp_path):
    db = Database(str(tmp_path / "real.sqlite3"))
    try:
        assert isinstance(db, AttachmentStore)
    finally:
        db.close()


def test_fake_satisfies_attachment_store_protocol():
    assert isinstance(FakeAttachmentStore(), AttachmentStore)


def _param_shape(signature):
    """(name, kind) pairs — pins *how* each parameter may be passed."""
    return [(name, param.kind) for name, param in signature.parameters.items()]


def _default_shape(signature):
    """(name, default) pairs — pins required versus optional parameters."""
    return [(name, param.default) for name, param in signature.parameters.items()]


def _return_shape(signature):
    """Normalize PEP 563 string annotations for stable comparison."""
    annotation = signature.return_annotation
    if isinstance(annotation, str):
        return annotation.strip("'\"")
    return annotation


def test_protocol_signatures_match_database_implementation():
    """Protocol, Database, and Fake must agree on the nine-method contract.

    ``@runtime_checkable`` verifies method *presence* only, so a drifted
    declaration (e.g. ``from_statuses``/``to_status`` instead of the real
    keyword-only ``expected_status``/``new_status``/``now`` CAS) passes
    ``isinstance`` yet breaks typed callers — exactly the defect this guards.
    The sole sanctioned divergence is ``get_attachment_batch``: the Protocol
    declares only ``batch_id`` while ``Database`` adds an optional
    ``telegram_id`` keyword (default ``None``); the reaper calls it with
    ``batch_id`` alone, so the narrowing is valid.
    """
    expected_methods = {
        "list_all_attachment_items",
        "list_all_attachment_batches",
        "list_attachment_batches_by_status",
        "list_expired_pending_attachment_batches",
        "try_transition_attachment_batch_status",
        "get_attachment_batch",
        "list_attachment_items",
        "list_attachment_items_by_status",
        "mark_attachment_item_reaped",
    }
    declared = {
        name
        for name, value in vars(AttachmentStore).items()
        if callable(value) and not name.startswith("_")
    }
    assert declared == expected_methods, "Protocol surface changed — update the contract deliberately"

    for name in sorted(expected_methods):
        proto_sig = inspect.signature(getattr(AttachmentStore, name))
        impl_sig = inspect.signature(getattr(Database, name))
        fake_sig = inspect.signature(getattr(FakeAttachmentStore, name))
        proto_shape = _param_shape(proto_sig)
        impl_shape = _param_shape(impl_sig)

        assert _param_shape(fake_sig) == proto_shape, (
            f"Fake signature drift in {name}: {_param_shape(fake_sig)} != {proto_shape}"
        )
        assert _default_shape(fake_sig) == _default_shape(proto_sig), (
            f"Fake required/optional drift in {name}"
        )
        assert _return_shape(fake_sig) == _return_shape(proto_sig), (
            f"Fake return annotation drift in {name}"
        )

        if name == "get_attachment_batch":
            assert proto_shape == impl_shape[: len(proto_shape)]
            for param_name, _kind in proto_shape:
                assert (
                    impl_sig.parameters[param_name].default
                    == proto_sig.parameters[param_name].default
                )
            for param_name, _kind in impl_shape[len(proto_shape):]:
                extra = impl_sig.parameters[param_name]
                assert extra.kind is inspect.Parameter.KEYWORD_ONLY
                assert extra.default is not inspect.Parameter.empty
        else:
            assert proto_shape == impl_shape, f"signature drift in {name}: {proto_shape} != {impl_shape}"
            assert _default_shape(proto_sig) == _default_shape(impl_sig), (
                f"required/optional drift in {name}"
            )

        assert _return_shape(proto_sig) == _return_shape(impl_sig), (
            f"return annotation drift in {name}"
        )

    # The CAS contract pinned explicitly (names, keyword-only kind, return).
    cas = inspect.signature(AttachmentStore.try_transition_attachment_batch_status)
    assert list(cas.parameters) == ["self", "batch_id", "expected_status", "new_status", "now"]
    for param_name in ("expected_status", "new_status", "now"):
        assert cas.parameters[param_name].kind is inspect.Parameter.KEYWORD_ONLY
    assert cas.return_annotation in ("bool", bool)


def test_reaper_accepts_both_database_and_fake(tmp_path):
    db = Database(str(tmp_path / "real.sqlite3"))
    try:
        r_db = _make_reaper(db, tmp_path)
        assert r_db._attachment_store is db  # production wiring unchanged
    finally:
        db.close()
    fake = FakeAttachmentStore()
    r_fake = _make_reaper(fake, tmp_path)
    assert r_fake._attachment_store is fake  # decoupled: any protocol object works


# --------------------------------------------------------------------------- #
# 2. Reaper isolation — the reaper only touches the 9-method protocol surface
# --------------------------------------------------------------------------- #
def test_reaper_uses_only_protocol_methods(tmp_path):
    fake = FakeAttachmentStore()
    now = _now()
    _seed_fake(fake, now)
    reaper = _make_reaper(fake, tmp_path)
    reaper.sweep(now=now)

    assert fake._calls, "reaper made no store calls at all"
    extra = set(fake._calls) - PROTOCOL_METHODS
    assert not extra, f"reaper reached beyond the protocol: {sorted(extra)}"
    # Every protocol method the reaper is specified to consume must have been hit.
    assert "list_expired_pending_attachment_batches" in fake._calls
    assert "try_transition_attachment_batch_status" in fake._calls
    assert "mark_attachment_item_reaped" in fake._calls
    # get_attachment_batch is exercised only on a lost CAS race (see
    # test_reaper_lost_cas_race_reads_batch_and_skips); it is part of the
    # protocol surface even though a clean sweep need not call it.


def test_reaper_marks_expired_pending_batch(tmp_path):
    fake = FakeAttachmentStore()
    now = _now()
    _seed_fake(fake, now)
    reaper = _make_reaper(fake, tmp_path)
    reaper.sweep(now=now)

    assert fake._batches["b2"].status == ATTACHMENT_BATCH_EXPIRED


def test_reaper_reaps_terminal_batch_items(tmp_path):
    fake = FakeAttachmentStore()
    now = _now()
    _seed_fake(fake, now)
    reaper = _make_reaper(fake, tmp_path)
    reaper.sweep(now=now)

    # b1 is terminal -> its stored & pending items get CAS-marked reaped.
    assert fake._items["tok1"].status == ATTACHMENT_ITEM_REAPED
    assert fake._items["tok3"].status == ATTACHMENT_ITEM_REAPED
    # already-reaped item stays reaped (idempotent).
    assert fake._items["tok2"].status == ATTACHMENT_ITEM_REAPED
    # cancelled batch is never reaped.
    assert fake._items.get("tok1") is not None  # sanity
    assert fake._batches["b3"].status == ATTACHMENT_BATCH_CANCELLED


def test_reaper_reaps_orphan_item(tmp_path):
    fake = FakeAttachmentStore()
    now = _now()
    _seed_fake(fake, now)
    reaper = _make_reaper(fake, tmp_path)
    reaper.sweep(now=now)

    assert fake._items["o1"].status == ATTACHMENT_ITEM_REAPED


def test_reaper_lost_cas_race_reads_batch_and_skips(tmp_path):
    fake = FakeAttachmentStore()
    now = _now()
    _seed_fake(fake, now)
    # Simulate a lost CAS race: never apply the pending->expired transition.
    fake.try_transition_attachment_batch_status = lambda *a, **k: False  # type: ignore[method-assign]
    reaper = _make_reaper(fake, tmp_path)
    report = reaper.sweep(now=now)

    # After a lost race the reaper must re-read the batch and record a skip,
    # NOT plan any deletion for it.
    assert "get_attachment_batch" in fake._calls
    assert report.skipped >= 1
    # b2 was not actually transitioned (fake refused) and is untouched.
    assert fake._batches["b2"].status == ATTACHMENT_BATCH_PENDING


def test_reaper_aborts_cleanly_when_expired_fetch_fails(tmp_path):
    fake = FakeAttachmentStore()
    now = _now()
    _seed_fake(fake, now)
    fake._fail = {"list_expired_pending_attachment_batches"}
    reaper = _make_reaper(fake, tmp_path)
    report = reaper.sweep(now=now)

    # The sweep must stop (return early) without ever reaching terminal planning
    # or marking items.
    assert report.errors >= 1
    assert "mark_attachment_item_reaped" not in fake._calls
    assert "list_attachment_items" not in fake._calls
    # Nothing was reaped.
    assert fake._items["tok1"].status == ATTACHMENT_ITEM_STORED
    assert fake._items["tok3"].status == ATTACHMENT_BATCH_PENDING


def test_reaper_survives_non_aborting_store_failure(tmp_path):
    fake = FakeAttachmentStore()
    now = _now()
    _seed_fake(fake, now)
    # A per-call failure that is caught (not aborting): the sweep continues.
    fake._fail = {"list_all_attachment_items"}
    reaper = _make_reaper(fake, tmp_path)
    report = reaper.sweep(now=now)

    assert report.errors >= 1
    # Sweep still completed terminal planning for b1 (items got reaped).
    assert fake._items["tok1"].status == ATTACHMENT_ITEM_REAPED


# --------------------------------------------------------------------------- #
# 3. Behavioural parity — Fake vs real Database on identical seed state
# --------------------------------------------------------------------------- #
def test_reaper_parity_fake_vs_database(tmp_path):
    now = _now()

    db = Database(str(tmp_path / "real.sqlite3"))
    _seed_db(db, now)
    reaper_db = _make_reaper(db, tmp_path)
    reaper_db.sweep(now=now)
    db_batches, db_items = _db_state(db)
    db_report = reaper_db.sweep(now=now)  # second sweep is a no-op re-check
    db.close()

    fake = FakeAttachmentStore()
    _seed_fake(fake, now)
    reaper_fake = _make_reaper(fake, tmp_path)
    reaper_fake.sweep(now=now)
    fake_batches = {b.batch_id: b.status for b in fake._batches.values()}
    fake_items = {i.item_id: i.status for i in fake._items.values()}

    # The dependency boundary is genuinely narrower AND behaviour-preserving:
    # identical decisions against the broad Database and the narrow Fake.
    assert fake_batches == db_batches, (fake_batches, db_batches)
    assert fake_items == db_items, (fake_items, db_items)
    assert db_report.errors == 0


def _mark_reaped_parity(
    tmp_path: Path,
    *,
    batch_status: str | None,
    item_batch_id: str = "b1",
    item_exists: bool = True,
) -> tuple[bool, str | None]:
    """Run one reaping case through the real Database and the Fake."""
    now = _now().isoformat()
    db = Database(str(tmp_path / "reap.sqlite3"))
    try:
        if batch_status is not None:
            db.create_attachment_batch(
                "b1", 1, CID, now, status=batch_status, now=now
            )
        if item_exists:
            db.add_attachment_item(
                "item1", item_batch_id, staging_token="tok", display_name="x",
                size_bytes=1, content_sha256="a" * 64,
                status=ATTACHMENT_ITEM_STORED, now=now,
            )
        db_result = db.mark_attachment_item_reaped("item1")
        db_status = {
            item.item_id: item.status
            for item in db.list_attachment_items(item_batch_id)
        }.get("item1")
    finally:
        db.close()

    fake = FakeAttachmentStore()
    if batch_status is not None:
        fake.seed_batch("b1", 1, CID, now, status=batch_status)
    if item_exists:
        fake.seed_item("item1", item_batch_id, "tok", status=ATTACHMENT_ITEM_STORED)
    fake_result = fake.mark_attachment_item_reaped("item1")
    fake_status = fake._items["item1"].status if item_exists else None

    assert fake_result == db_result
    assert fake_status == db_status
    return db_result, db_status


def test_fake_mark_reaped_rejects_pending_parent_parity(tmp_path):
    result, status = _mark_reaped_parity(
        tmp_path, batch_status=ATTACHMENT_BATCH_PENDING
    )
    assert result is False
    assert status == ATTACHMENT_ITEM_STORED


@pytest.mark.parametrize("batch_status", sorted(ATTACHMENT_BATCH_REAPABLE_STATUSES))
def test_fake_mark_reaped_accepts_reapable_terminal_parent_parity(tmp_path, batch_status):
    result, status = _mark_reaped_parity(
        tmp_path, batch_status=batch_status
    )
    assert result is True
    assert status == ATTACHMENT_ITEM_REAPED


def test_fake_mark_reaped_accepts_missing_parent_parity(tmp_path):
    result, status = _mark_reaped_parity(
        tmp_path, batch_status=None, item_batch_id="ghost"
    )
    assert result is True
    assert status == ATTACHMENT_ITEM_REAPED


def test_fake_mark_reaped_rejects_missing_item_parity(tmp_path):
    result, status = _mark_reaped_parity(
        tmp_path, batch_status=ATTACHMENT_BATCH_DELIVERED, item_exists=False
    )
    assert result is False
    assert status is None


# --------------------------------------------------------------------------- #
# 4. Outbox/Attachment atomic transaction invariant (regression guard)
# --------------------------------------------------------------------------- #
def _setup_attachment_outbox(db: Database, now_iso: str) -> int:
    db.create_attachment_batch("batch_1", 1, CID, now_iso, status=ATTACHMENT_BATCH_PENDING, now=now_iso)
    db.add_attachment_item(
        "item_1", "batch_1", staging_token="tok", display_name="a.txt",
        size_bytes=3, content_sha256="a" * 64, status=ATTACHMENT_ITEM_STORED, now=now_iso,
    )
    return db.add_or_group_outbox(
        CID, CHAT, "برومت مع مرفق", now_iso, reengage=True,
        block_on_attachment_state=1, attachment_batch_id="batch_1",
        telegram_message_id=41,
    )


def test_outbox_moves_batch_to_dispatching_and_creates_single_outbox_row(tmp_path):
    db = Database(str(tmp_path / "t.sqlite3"))
    try:
        now_iso = outbox_mod.now_iso()
        oid = _setup_attachment_outbox(db, now_iso)
        assert oid > 0
        # Batch transitioned pending -> dispatching in the same call.
        assert db.get_attachment_batch("batch_1").status == "dispatching"
        rows = db._conn.execute(
            "SELECT id, attachment_batch_id, status FROM outbox "
            "WHERE attachment_batch_id=?", ("batch_1",)
        ).fetchall()
        assert len(rows) == 1
        assert rows[0]["status"] == OUTBOX_PENDING
        assert rows[0]["id"] == oid
    finally:
        db.close()


def test_outbox_rejects_already_dispatched_batch(tmp_path):
    db = Database(str(tmp_path / "t.sqlite3"))
    try:
        now_iso = outbox_mod.now_iso()
        oid = _setup_attachment_outbox(db, now_iso)
        assert oid > 0
        # A second call for the now-dispatching batch must not create another row.
        again = db.add_or_group_outbox(
            CID, CHAT, "برومت مع مرفق", now_iso, reengage=True,
            block_on_attachment_state=1, attachment_batch_id="batch_1",
            telegram_message_id=42,
        )
        assert again == 0
        rows = db._conn.execute(
            "SELECT COUNT(*) FROM outbox WHERE attachment_batch_id=?", ("batch_1",)
        ).fetchone()[0]
        assert rows == 1
        assert db.get_attachment_batch("batch_1").status == "dispatching"
    finally:
        db.close()


class _FailingCommitConnection(sqlite3.Connection):
    """sqlite3.Connection subclass whose commit always fails (for the atomicity test)."""

    def commit(self) -> None:  # noqa: D401 - override to simulate a crash at commit time
        raise sqlite3.OperationalError("simulated commit failure")


def _replace_conn_with_failing_commit(db: Database, path: Path) -> None:
    new_conn = sqlite3.connect(
        str(path), check_same_thread=False, factory=_FailingCommitConnection
    )
    new_conn.row_factory = sqlite3.Row
    new_conn.execute("PRAGMA journal_mode=WAL")
    new_conn.execute("PRAGMA busy_timeout=5000")
    new_conn.execute("PRAGMA foreign_keys=ON")
    db._conn = new_conn


def test_outbox_never_leaves_partial_state_on_commit_failure(tmp_path, monkeypatch):
    """The batch->dispatching move and the outbox insert share ONE transaction.

    If a future change split them into two commits, a crash between them would
    leave the batch `dispatching` with no outbox row. We force the single COMMIT
    to fail and assert the whole operation rolled back: the batch is still
    `pending` and no outbox row exists.
    """
    db = Database(str(tmp_path / "t.sqlite3"))
    try:
        now_iso = outbox_mod.now_iso()
        # Seed via a *separate* (committed) transaction, before patching commit.
        db.create_attachment_batch("batch_1", 1, CID, now_iso, status=ATTACHMENT_BATCH_PENDING, now=now_iso)
        db.add_attachment_item(
            "item_1", "batch_1", staging_token="tok", display_name="a.txt",
            size_bytes=3, content_sha256="a" * 64, status=ATTACHMENT_ITEM_STORED, now=now_iso,
        )

        _replace_conn_with_failing_commit(db, tmp_path / "t.sqlite3")
        with pytest.raises(sqlite3.OperationalError):
            db.add_or_group_outbox(
                CID, CHAT, "برومت مع مرفق", now_iso, reengage=True,
                block_on_attachment_state=1, attachment_batch_id="batch_1",
                telegram_message_id=41,
            )

        # Observe the *committed* (rolled-back) state via a fresh connection.
        db2 = Database(str(tmp_path / "t.sqlite3"))
        try:
            assert db2.get_attachment_batch("batch_1").status == ATTACHMENT_BATCH_PENDING
            cnt = db2._conn.execute(
                "SELECT COUNT(*) FROM outbox WHERE attachment_batch_id=?", ("batch_1",)
            ).fetchone()[0]
            assert cnt == 0
        finally:
            db2.close()
    finally:
        db.close()
