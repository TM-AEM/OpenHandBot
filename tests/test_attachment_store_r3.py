"""OHB2-SOLID-R1 Phase 3 — delivery read boundary and outbox atomicity.

1. ``_upload_attachment_batch`` needs only ``AttachmentDeliveryStore`` (two
   reads) and ``StagedAttachmentReader`` (one read). Its local reject branches
   are driven with in-memory doubles: no SQLite, no network, nothing uploaded.
2. ``Database.add_or_group_outbox`` stays the single owner of the
   "batch -> dispatching + outbox row" transaction. These tests pin rollback on
   injected failure and single-winner behaviour across two real connections.
"""

from __future__ import annotations

import asyncio
import hashlib
import inspect
import sqlite3
import threading
from datetime import datetime, timezone

import pytest

from bot import agent_files, outbox
from bot.attachment_store import AttachmentDeliveryStore, StagedAttachmentReader
from bot.attachments import StagingStore
from bot.db import AttachmentBatch, AttachmentItem, Database

CID = "conv-a"
OWNER = 111
NOW_ISO = datetime(2026, 1, 1, tzinfo=timezone.utc).isoformat()
DATA = b"abc"
SHA = hashlib.sha256(DATA).hexdigest()


# --------------------------------------------------------------------------- #
# Protocol contract
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize(
    ("protocol", "implementation", "methods"),
    [
        (AttachmentDeliveryStore, Database, {"get_attachment_batch", "list_attachment_items"}),
        (StagedAttachmentReader, StagingStore, {"read"}),
    ],
)
def test_protocol_signatures_match_production(protocol, implementation, methods) -> None:
    declared = {
        name for name, value in vars(protocol).items()
        if callable(value) and not name.startswith("_")
    }
    assert declared == methods
    for name in methods:
        assert inspect.signature(getattr(protocol, name)) == inspect.signature(
            getattr(implementation, name)
        ), name


# --------------------------------------------------------------------------- #
# Delivery reads over in-memory doubles
# --------------------------------------------------------------------------- #
def _batch(**overrides) -> AttachmentBatch:
    values = dict(
        batch_id="b1", telegram_id=OWNER, conversation_id=CID, t0=NOW_ISO,
        status="dispatching", created_at=NOW_ISO, updated_at=NOW_ISO,
    )
    values.update(overrides)
    return AttachmentBatch(**values)


def _item(**overrides) -> AttachmentItem:
    values = dict(
        item_id="i1", batch_id="b1", staging_token="token_1", display_name="a.txt",
        size_bytes=len(DATA), content_sha256=SHA, status="stored",
        created_at=NOW_ISO, updated_at=NOW_ISO,
    )
    values.update(overrides)
    return AttachmentItem(**values)


class FakeDeliveryStore:
    def __init__(self, batch, items):
        self.batch, self.items = batch, items

    def get_attachment_batch(self, batch_id, *, telegram_id=None):
        batch = self.batch
        if batch is None or batch.batch_id != batch_id:
            return None
        if telegram_id is not None and batch.telegram_id != telegram_id:
            return None
        return batch

    def list_attachment_items(self, batch_id):
        return [item for item in self.items if item.batch_id == batch_id]


class FakeReader:
    def __init__(self, error: Exception | None = None):
        self.error = error
        self.calls: list[tuple] = []

    def read(self, token, expected_size, *, expected_sha256=None):
        self.calls.append((token, expected_size, expected_sha256))
        if self.error is not None:
            raise self.error
        return DATA


class _Outbox:
    attachment_batch_id = "b1"
    chat_id = OWNER
    conversation_id = CID


def _upload(monkeypatch, store, reader) -> list[bytes]:
    uploaded: list[bytes] = []

    async def fake_upload(access, remote_path, data, **kwargs):
        uploaded.append(data)

    monkeypatch.setattr(agent_files, "discover_agent_access", lambda *a, **k: object())
    monkeypatch.setattr(agent_files, "upload_file", fake_upload)
    asyncio.run(
        outbox._upload_attachment_batch(
            store, reader, _Outbox(), {}, allowed_hosts=("x.example",), resolver=None
        )
    )
    return uploaded


def test_doubles_satisfy_protocols() -> None:
    assert isinstance(FakeDeliveryStore(None, []), AttachmentDeliveryStore)
    assert isinstance(FakeReader(), StagedAttachmentReader)


def test_delivery_reads_and_uploads_through_narrow_doubles(monkeypatch) -> None:
    reader = FakeReader()
    assert _upload(monkeypatch, FakeDeliveryStore(_batch(), [_item()]), reader) == [DATA]
    assert reader.calls == [("token_1", len(DATA), SHA)]


@pytest.mark.parametrize(
    ("batch", "items"),
    [
        pytest.param(None, [_item()], id="missing-batch"),
        pytest.param(_batch(telegram_id=999), [_item()], id="other-owner"),
        pytest.param(_batch(conversation_id="other"), [_item()], id="other-conversation"),
        pytest.param(_batch(status="pending"), [_item()], id="not-dispatching"),
        pytest.param(_batch(), [], id="no-items"),
        pytest.param(_batch(), [_item(status="pending")], id="item-not-stored"),
        pytest.param(_batch(), [_item(staging_token=None)], id="no-token"),
        pytest.param(_batch(), [_item(content_sha256="nope")], id="bad-digest"),
        pytest.param(_batch(), [_item(size_bytes=0)], id="empty-size"),
        pytest.param(_batch(), [_item(size_bytes=True)], id="bool-size"),
        pytest.param(
            _batch(), [_item(size_bytes=agent_files.MAX_REMOTE_FILE_BYTES + 1)], id="oversize"
        ),
    ],
)
def test_delivery_rejects_locally_without_reading_or_uploading(monkeypatch, batch, items) -> None:
    reader = FakeReader()
    with pytest.raises(agent_files.AgentUploadError) as caught:
        _upload(monkeypatch, FakeDeliveryStore(batch, items), reader)
    assert caught.value.transient is False
    assert reader.calls == []


def test_delivery_staging_read_failure_is_permanent(monkeypatch) -> None:
    with pytest.raises(agent_files.AgentUploadError) as caught:
        _upload(monkeypatch, FakeDeliveryStore(_batch(), [_item()]), FakeReader(OSError("gone")))
    assert caught.value.transient is False


# --------------------------------------------------------------------------- #
# add_or_group_outbox: atomicity and concurrency on real SQLite
# --------------------------------------------------------------------------- #
def _seed(db: Database) -> None:
    db.create_attachment_batch("b1", OWNER, CID, NOW_ISO, now=NOW_ISO)
    db.add_attachment_item(
        "i1", "b1", staging_token="token_1", size_bytes=len(DATA),
        content_sha256=SHA, status="stored", now=NOW_ISO,
    )


def _accept(db: Database, **kwargs) -> int:
    return db.add_or_group_outbox(
        CID, OWNER, "hello", NOW_ISO, reengage=True,
        block_on_attachment_state=OWNER, attachment_batch_id="b1", **kwargs,
    )


def _assert_nothing_committed(db: Database) -> None:
    assert db.get_attachment_batch("b1").status == "pending"
    assert db.list_outbox_by_status("pending") == []
    assert not db.update_is_processed(7)
    assert not db._conn.in_transaction


def test_insert_failure_rolls_back_batch_transition(tmp_path) -> None:
    db = Database(str(tmp_path / "state.sqlite3"))
    _seed(db)
    db._conn.execute(
        "CREATE TEMP TRIGGER fail_insert BEFORE INSERT ON outbox "
        "BEGIN SELECT RAISE(ABORT, 'injected'); END"
    )
    with pytest.raises(sqlite3.IntegrityError, match="injected"):
        _accept(db, update_id=7)
    _assert_nothing_committed(db)

    db._conn.execute("DROP TRIGGER fail_insert")
    assert _accept(db, update_id=7) > 0  # the same request is retryable


def test_late_failure_rolls_back_row_and_batch(tmp_path, monkeypatch) -> None:
    db = Database(str(tmp_path / "state.sqlite3"))
    _seed(db)

    def boom(*args, **kwargs):
        raise RuntimeError("injected")

    monkeypatch.setattr(db, "_mark_processed_nocommit", boom)
    with pytest.raises(RuntimeError, match="injected"):
        _accept(db, update_id=7)
    _assert_nothing_committed(db)


def test_two_connections_accept_one_batch_exactly_once(tmp_path) -> None:
    path = str(tmp_path / "state.sqlite3")
    setup = Database(path)
    _seed(setup)
    connections = [Database(path), Database(path)]
    barrier = threading.Barrier(len(connections))
    results: list[int] = []
    errors: list[BaseException] = []

    def worker(db: Database) -> None:
        try:
            barrier.wait(timeout=10)
            # No attachment guard: both callers reach the batch checks, so the
            # loser is stopped by the in-transaction state re-read.
            results.append(_accept(db))
        except BaseException as exc:  # noqa: BLE001 — surfaced by the assert below
            errors.append(exc)

    threads = [threading.Thread(target=worker, args=(db,)) for db in connections]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=30)

    assert errors == []
    assert len(results) == 2
    assert sorted(result > 0 for result in results) == [False, True]
    assert len(setup.list_outbox_by_status("pending")) == 1
    assert setup.get_attachment_batch("b1").status == "dispatching"
