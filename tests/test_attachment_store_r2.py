"""OHB2-SOLID-R1 Phase 2 — staging/intake boundary contract tests.

Phase 1 narrowed the reaper's surface to ``AttachmentStore`` (9 operations).
Phase 2 completes the same pattern for the two remaining attachment
consumers in ``bot/attachments.py``:

1. ``StagingStore`` — depends only on ``AttachmentStagingStore`` (4 ops:
   ownership-filtered batch read, item listing, row-first insert, and the
   conditional ``pending -> stored`` CAS mark). Proven by driving the real
   ``StagingStore`` over a dict-backed fake (no SQLite) through its
   row-first store flow: happy path, ownership/non-pending rejection
   (no item row, no file), and finalize-CAS rejection (file unlinked).
2. ``AttachmentService`` — depends only on ``AttachmentIntakeStore`` (8 ops:
   the 6 it calls directly plus ``is_deleted`` / ``latest_pending_*`` which
   it reaches transitively via the conversation authorizer and batch
   classification). Proven structurally: a stub implementing exactly that
   surface is accepted by the service constructor; behavioral accept flows
   remain covered against the real ``Database`` by the existing suites.
3. ``AttachmentReaper`` with an injected staging store uses only
   ``store.root`` from it — no staging-database operations are required on
   that path (the default construction path is unchanged; see the reaper
   constructor comment).

Signature parity is pinned against ``Database`` for every operation
(parameter names/kinds, defaults, return annotation) because
``@runtime_checkable`` verifies method presence only.

``FakeStagingStore`` fidelity scope: ownership-filtered reads, insertion-
ordered per-batch listing, duplicate/unknown-batch insert rejection, and
the stored-mark CAS conditions (item ``pending`` + parent ``pending`` +
batch deadline, fail-closed) for the paths exercised here. It is a
single-threaded dict double — transaction atomicity itself stays covered
by the real-``Database`` suites, not by this fake.
"""

from __future__ import annotations

import hashlib
import inspect
import sqlite3
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path

from bot.attachment_store import AttachmentIntakeStore, AttachmentStagingStore
from bot.attachments import AttachmentReaper, AttachmentService, StagingStore, StageStatus
from bot.db import (
    ATTACHMENT_BATCH_CANCELLED,
    ATTACHMENT_BATCH_PENDING,
    ATTACHMENT_BATCH_TTL,
    ATTACHMENT_ITEM_STORED,
    AttachmentBatch,
    AttachmentItem,
    Database,
)

CID = "conv-a"
TID = 111
NOW = datetime(2026, 1, 1, tzinfo=timezone.utc)
NOW_ISO = NOW.isoformat()


# --------------------------------------------------------------------------- #
# Signature-parity helpers (mirror the R1 contract style)
# --------------------------------------------------------------------------- #
def _param_shape(signature):
    return [(name, param.kind) for name, param in signature.parameters.items()]


def _default_shape(signature):
    return [(name, param.default) for name, param in signature.parameters.items()]


def _return_shape(signature):
    annotation = signature.return_annotation
    if isinstance(annotation, str):
        return annotation.strip("'\"")
    return annotation


def _assert_protocol_matches_database(protocol, expected_methods):
    declared = {
        name
        for name, value in vars(protocol).items()
        if callable(value) and not name.startswith("_")
    }
    assert declared == expected_methods, f"{protocol.__name__} surface drift: {declared}"
    for name in sorted(expected_methods):
        proto_sig = inspect.signature(getattr(protocol, name))
        impl_sig = inspect.signature(getattr(Database, name))
        assert _param_shape(proto_sig) == _param_shape(impl_sig), (
            f"{protocol.__name__}.{name} parameter drift: "
            f"{_param_shape(proto_sig)} != {_param_shape(impl_sig)}"
        )
        assert _default_shape(proto_sig) == _default_shape(impl_sig), (
            f"{protocol.__name__}.{name} required/optional drift"
        )
        assert _return_shape(proto_sig) == _return_shape(impl_sig), (
            f"{protocol.__name__}.{name} return drift: "
            f"{_return_shape(proto_sig)!r} != {_return_shape(impl_sig)!r}"
        )


# --------------------------------------------------------------------------- #
# Dict-backed staging double (no SQLite)
# --------------------------------------------------------------------------- #
def _parse_iso(value):
    dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)


class FakeStagingStore:
    """In-memory ``AttachmentStagingStore`` — see module docstring for scope."""

    def __init__(self):
        self._batches: dict[str, AttachmentBatch] = {}
        self._items: dict[str, AttachmentItem] = {}

    def seed_batch(self, batch: AttachmentBatch) -> None:
        self._batches[batch.batch_id] = batch

    def get_attachment_batch(self, batch_id: str, *, telegram_id: int | None = None):
        batch = self._batches.get(batch_id)
        if batch is None:
            return None
        if telegram_id is not None and batch.telegram_id != telegram_id:
            return None
        return replace(batch)

    def list_attachment_items(self, batch_id: str):
        return [replace(i) for i in self._items.values() if i.batch_id == batch_id]

    def add_attachment_item(
        self, item_id, batch_id, staging_token=None, display_name=None,
        size_bytes=None, content_sha256=None, status=ATTACHMENT_BATCH_PENDING, now=None,
    ) -> None:
        if item_id in self._items:
            raise sqlite3.IntegrityError(f"duplicate attachment item: {item_id}")
        if batch_id not in self._batches:
            raise sqlite3.IntegrityError(f"unknown attachment batch (FK): {batch_id}")
        stamp = now if now is not None else datetime.now(timezone.utc).isoformat()
        self._items[item_id] = AttachmentItem(
            item_id=item_id,
            batch_id=batch_id,
            staging_token=staging_token,
            display_name=display_name,
            size_bytes=size_bytes,
            content_sha256=content_sha256,
            status=status,
            created_at=stamp,
            updated_at=stamp,
        )

    def try_mark_attachment_item_stored(
        self, item_id, *, size_bytes, staging_token=None, content_sha256=None, now=None
    ) -> bool:
        item = self._items.get(item_id)
        if item is None or item.status != ATTACHMENT_BATCH_PENDING:
            return False
        batch = self._batches.get(item.batch_id)
        if batch is None or batch.status != ATTACHMENT_BATCH_PENDING:
            return False
        try:
            now_dt = _parse_iso(now) if now is not None else datetime.now(timezone.utc)
            deadline = _parse_iso(batch.t0) + ATTACHMENT_BATCH_TTL
        except (TypeError, ValueError):
            return False  # fail-closed, like Database
        if now_dt >= deadline:
            return False
        self._items[item_id] = replace(
            item,
            status=ATTACHMENT_ITEM_STORED,
            size_bytes=size_bytes,
            content_sha256=(
                content_sha256 if content_sha256 is not None else item.content_sha256
            ),
            staging_token=(
                staging_token if staging_token is not None else item.staging_token
            ),
            updated_at=now,
        )
        return True


def _batch(status=ATTACHMENT_BATCH_PENDING, telegram_id=TID, t0=NOW_ISO):
    return AttachmentBatch(
        batch_id="b1", telegram_id=telegram_id, conversation_id=CID, t0=t0, status=status
    )


def _make_staging(tmp_path, fake: FakeStagingStore) -> StagingStore:
    return StagingStore(fake, str(tmp_path / "state.sqlite3"), clock=lambda: NOW)


def _staged_files(store: StagingStore):
    return sorted(p.name for p in store.root.iterdir()) if store.root.exists() else []


# --------------------------------------------------------------------------- #
# 1. Protocol <-> Database signature parity (exact; no narrowing in Phase 2)
# --------------------------------------------------------------------------- #
def test_staging_protocol_signatures_match_database():
    _assert_protocol_matches_database(
        AttachmentStagingStore,
        {
            "get_attachment_batch",
            "list_attachment_items",
            "add_attachment_item",
            "try_mark_attachment_item_stored",
        },
    )


def test_intake_protocol_signatures_match_database():
    _assert_protocol_matches_database(
        AttachmentIntakeStore,
        {
            "awaiting_state",
            "is_deleted",
            "latest_pending_attachment_batch",
            "get_attachment_batch",
            "try_transition_attachment_batch_status",
            "accept_attachment_item",
            "accept_attachment_item_into_new_batch",
            "cancel_pending_attachment_batch",
        },
    )


def test_database_and_fake_satisfy_phase2_protocols(tmp_path):
    db = Database(str(tmp_path / "real.sqlite3"))
    try:
        assert isinstance(db, AttachmentStagingStore)
        assert isinstance(db, AttachmentIntakeStore)
    finally:
        db.close()
    assert isinstance(FakeStagingStore(), AttachmentStagingStore)


# --------------------------------------------------------------------------- #
# 2. StagingStore driven over the fake (row-first flow, no SQLite)
# --------------------------------------------------------------------------- #
def test_staging_store_over_fake_stores_file_and_marks_item(tmp_path):
    fake = FakeStagingStore()
    fake.seed_batch(_batch())
    store = _make_staging(tmp_path, fake)

    payload = b"hello phase2"
    res = store.store(
        telegram_id=TID, batch_id="b1", item_id="i1",
        display_name="note.txt", chunks=[payload],
    )

    assert res.status is StageStatus.STORED
    assert res.size_bytes == len(payload)
    assert _staged_files(store) == [res.staging_token]
    assert (store.root / res.staging_token).read_bytes() == payload
    items = fake.list_attachment_items("b1")
    assert len(items) == 1
    assert items[0].status == ATTACHMENT_ITEM_STORED
    assert items[0].size_bytes == len(payload)
    assert items[0].staging_token == res.staging_token
    assert items[0].content_sha256 == hashlib.sha256(payload).hexdigest()


def test_staging_store_rejects_non_pending_batch_without_writes(tmp_path):
    fake = FakeStagingStore()
    fake.seed_batch(_batch(status=ATTACHMENT_BATCH_CANCELLED))
    store = _make_staging(tmp_path, fake)

    res = store.store(
        telegram_id=TID, batch_id="b1", item_id="i1",
        display_name="note.txt", chunks=[b"x"],
    )

    assert res.status is StageStatus.REJECTED_BATCH
    assert fake.list_attachment_items("b1") == []
    assert _staged_files(store) == []


def test_staging_store_rejects_wrong_owner_without_writes(tmp_path):
    fake = FakeStagingStore()
    fake.seed_batch(_batch(telegram_id=999))
    store = _make_staging(tmp_path, fake)

    res = store.store(
        telegram_id=TID, batch_id="b1", item_id="i1",
        display_name="note.txt", chunks=[b"x"],
    )

    assert res.status is StageStatus.REJECTED_BATCH
    assert fake.list_attachment_items("b1") == []
    assert _staged_files(store) == []


def test_staging_store_finalize_cas_rejection_unlinks_file(tmp_path):
    fake = FakeStagingStore()
    fake.seed_batch(_batch())
    # Row already exists but is NOT pending (e.g. stored by a racing writer):
    # prepare (row_created) proceeds, the finalize CAS must refuse, and the
    # just-written bytes must be unlinked rather than announced as stored.
    fake._items["i1"] = AttachmentItem(
        item_id="i1", batch_id="b1", staging_token="tok-seed",
        display_name="note.txt", status=ATTACHMENT_ITEM_STORED,
    )
    store = _make_staging(tmp_path, fake)

    res = store.store(
        telegram_id=TID, batch_id="b1", item_id="i1",
        display_name="note.txt", chunks=[b"x"],
        row_created=True, staging_token="tok-seed",
    )

    assert res.status is StageStatus.DB_FAILED
    assert not (store.root / "tok-seed").exists()
    assert fake._items["i1"].status == ATTACHMENT_ITEM_STORED
    assert fake._items["i1"].size_bytes is None


# --------------------------------------------------------------------------- #
# 3. AttachmentService accepts a purely structural intake store
# --------------------------------------------------------------------------- #
class _StubIntakeStore:
    """Implements the intake surface only to prove constructor acceptance.

    Bodies raise if called: behavioral accept flows are exercised against
    the real ``Database`` by the existing attachment suites; this stub's
    job is to prove the service no longer requires the concrete type.
    """

    def awaiting_state(self, telegram_id: int):
        raise AssertionError("stub must not be called")

    def is_deleted(self, conversation_id: str):
        raise AssertionError("stub must not be called")

    def latest_pending_attachment_batch(self, telegram_id: int, conversation_id: str):
        raise AssertionError("stub must not be called")

    def get_attachment_batch(self, batch_id: str, *, telegram_id: int | None = None):
        raise AssertionError("stub must not be called")

    def try_transition_attachment_batch_status(
        self, batch_id: str, *, expected_status: str, new_status: str, now: str
    ):
        raise AssertionError("stub must not be called")

    def accept_attachment_item(self, batch, *, item_id, display_name, now, update_id=None, staging_token=None):
        raise AssertionError("stub must not be called")

    def accept_attachment_item_into_new_batch(
        self, *, telegram_id, conversation_id, batch_id, item_id, t0,
        display_name, now, update_id=None, staging_token=None,
    ):
        raise AssertionError("stub must not be called")

    def cancel_pending_attachment_batch(self, telegram_id: int, batch_id: str, *, now: str, update_id: int | None = None):
        raise AssertionError("stub must not be called")


def test_service_accepts_structural_intake_store(tmp_path):
    stub = _StubIntakeStore()
    assert isinstance(stub, AttachmentIntakeStore)

    staging = _make_staging(tmp_path, FakeStagingStore())
    service = AttachmentService(stub, staging, None, None)

    assert service._intake_store is stub
    assert service.store is staging


# --------------------------------------------------------------------------- #
# 4. Reaper with an injected store needs only ``store.root`` from it
# --------------------------------------------------------------------------- #
class _RootOnlyStore:
    """Minimal staging collaborator: the reaper reads only ``.root``."""

    def __init__(self, root: Path):
        self.root = root


def test_reaper_uses_injected_store_root_without_staging_db(tmp_path):
    db = Database(str(tmp_path / "state.sqlite3"))
    try:
        root = tmp_path / "staging"
        root.mkdir()
        stub = _RootOnlyStore(root)
        reaper = AttachmentReaper(db, store=stub)

        assert reaper.root == root
        assert reaper._store is stub
        report = reaper.sweep(now=NOW)
        assert report.errors == 0
    finally:
        db.close()
