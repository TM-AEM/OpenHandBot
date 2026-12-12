"""OHB2-DEF001-FINAL — independent `AttachmentReaper` verification.

Proves, with deterministic local files/SQLite and no network, that the reaper:
- never reaps or deletes evidence for `intent_recorded`/`dispatching`/`uncertain`
  (or `cancelled`), and never touches a live `pending` batch;
- still reaps ordinary expired/terminal batches correctly;
- is idempotent/restart-safe and DB-first (a filesystem failure leaves a visible,
  retryable state, never a false success);
- cannot corrupt batch state or audit evidence when racing a cancellation.
"""
from __future__ import annotations

import asyncio
import threading
from datetime import datetime, timedelta, timezone

import pytest

from bot.attachments import (
    ATTACHMENT_BATCH_TTL,
    AttachmentReaper,
    AttachmentService,
    StagingStore,
    staging_root_for,
)
from bot.db import (
    ATTACHMENT_BATCH_CANCELLED,
    ATTACHMENT_BATCH_DELIVERED,
    ATTACHMENT_BATCH_DISPATCHING,
    ATTACHMENT_BATCH_EXPIRED,
    ATTACHMENT_BATCH_FAILED,
    ATTACHMENT_BATCH_INTENT_RECORDED,
    ATTACHMENT_BATCH_PENDING,
    ATTACHMENT_BATCH_REJECTED,
    ATTACHMENT_BATCH_UNCERTAIN,
    ATTACHMENT_ITEM_REAPED,
    ATTACHMENT_ITEM_STORED,
    Database,
)

from tests.test_duplicate_update_dispatch import CHAT_ID, CID_A, OWNER_ID

CID_B = "22222222333344445555666677778888"


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _iso(dt: datetime) -> str:
    return dt.isoformat()


def _live_t0() -> str:
    return _iso(_now() - timedelta(minutes=1))


def _expired_t0() -> str:
    return _iso(_now() - timedelta(minutes=20))


def _db(tmp_path) -> Database:
    return Database(str(tmp_path / "t.sqlite3"))


def _reaper(db: Database, tmp_path) -> AttachmentReaper:
    return AttachmentReaper(db, str(tmp_path / "t.sqlite3"), batch_ttl=ATTACHMENT_BATCH_TTL)


def _batch_item(
    db: Database,
    tmp_path,
    batch_id: str,
    status: str,
    *,
    cid: str = CID_A,
    t0: str | None = None,
) -> tuple[str, object]:
    token = f"tok-{batch_id}"
    db.create_attachment_batch(batch_id, OWNER_ID, cid, t0 or _live_t0(), status=status)
    db.add_attachment_item(
        f"it-{batch_id}",
        batch_id,
        staging_token=token,
        display_name="a.txt",
        size_bytes=4,
        status=ATTACHMENT_ITEM_STORED,
        now=_iso(_now()),
    )
    root = staging_root_for(str(tmp_path / "t.sqlite3"))
    root.mkdir(parents=True, exist_ok=True)
    path = root / token
    path.write_bytes(b"data")
    return token, path


def _item(db: Database, batch_id: str):
    items = db.list_attachment_items(batch_id)
    assert len(items) == 1
    return items[0]


def _audit(db: Database, batch_id: str):
    row = db._conn.execute(
        "SELECT value FROM settings WHERE key=?",
        (f"attachment_cancellation_audit:{batch_id}",),
    ).fetchone()
    return None if row is None else row[0]


# ---------------------------------------------------------------------------
# Evidence retention: unresolved / cancelled / live states
# ---------------------------------------------------------------------------
@pytest.mark.parametrize(
    "status",
    [ATTACHMENT_BATCH_INTENT_RECORDED, ATTACHMENT_BATCH_DISPATCHING, ATTACHMENT_BATCH_UNCERTAIN],
)
def test_unresolved_states_are_never_reaped(tmp_path, status):
    db = _db(tmp_path)
    _, path = _batch_item(db, tmp_path, "b1", status, t0=_expired_t0())
    report = _reaper(db, tmp_path).sweep(now=_now())
    assert db.get_attachment_batch("b1").status == status
    assert _item(db, "b1").status == ATTACHMENT_ITEM_STORED
    assert path.exists() and path.read_bytes() == b"data"
    assert report.skipped >= 1 and report.files_deleted == 0 and report.errors == 0


def test_cancelled_and_live_pending_are_not_reaped(tmp_path):
    db = _db(tmp_path)
    _, cancelled_path = _batch_item(db, tmp_path, "c1", ATTACHMENT_BATCH_CANCELLED)
    _, live_path = _batch_item(db, tmp_path, "p1", ATTACHMENT_BATCH_PENDING)
    report = _reaper(db, tmp_path).sweep(now=_now())
    assert db.get_attachment_batch("c1").status == ATTACHMENT_BATCH_CANCELLED
    assert db.get_attachment_batch("p1").status == ATTACHMENT_BATCH_PENDING
    assert _item(db, "c1").status == ATTACHMENT_ITEM_STORED
    assert _item(db, "p1").status == ATTACHMENT_ITEM_STORED
    assert cancelled_path.exists() and live_path.exists()
    assert report.skipped >= 1 and report.files_deleted == 0


def test_reaper_does_not_delete_intent_text_or_identity(tmp_path):
    db = _db(tmp_path)
    _batch_item(db, tmp_path, "b1", ATTACHMENT_BATCH_INTENT_RECORDED)
    db._conn.execute(
        "INSERT INTO attachment_message_identity "
        "(telegram_id, chat_id, message_id, batch_id, conversation_id, created_at) "
        "VALUES (?, ?, ?, ?, ?, ?)",
        (OWNER_ID, CHAT_ID, 501, "b1", CID_A, _iso(_now())),
    )
    db._conn.execute(
        "UPDATE attachment_batches SET intent_text=? WHERE batch_id=?", ("نيّة محفوظة", "b1")
    )
    db._conn.commit()
    _reaper(db, tmp_path).sweep(now=_now())
    assert db.get_attachment_batch("b1").intent_text == "نيّة محفوظة"
    rows = db._conn.execute(
        "SELECT batch_id, conversation_id FROM attachment_message_identity WHERE batch_id=?",
        ("b1",),
    ).fetchall()
    assert [tuple(r) for r in rows] == [("b1", CID_A)]


# ---------------------------------------------------------------------------
# Ordinary reaping still works, per state and per conversation
# ---------------------------------------------------------------------------
@pytest.mark.parametrize(
    "status",
    [ATTACHMENT_BATCH_EXPIRED, ATTACHMENT_BATCH_REJECTED,
     ATTACHMENT_BATCH_DELIVERED, ATTACHMENT_BATCH_FAILED],
)
def test_terminal_states_are_reaped(tmp_path, status):
    db = _db(tmp_path)
    _, path = _batch_item(db, tmp_path, "b1", status, t0=_expired_t0())
    report = _reaper(db, tmp_path).sweep(now=_now())
    assert db.get_attachment_batch("b1").status == status
    assert _item(db, "b1").status == ATTACHMENT_ITEM_REAPED
    assert not path.exists()
    assert report.files_deleted == 1 and report.errors == 0


def test_expired_pending_is_marked_and_reaped(tmp_path):
    db = _db(tmp_path)
    _, path = _batch_item(db, tmp_path, "b1", ATTACHMENT_BATCH_PENDING, t0=_expired_t0())
    report = _reaper(db, tmp_path).sweep(now=_now())
    assert db.get_attachment_batch("b1").status == ATTACHMENT_BATCH_EXPIRED
    assert _item(db, "b1").status == ATTACHMENT_ITEM_REAPED
    assert not path.exists()
    assert report.files_deleted == 1


@pytest.mark.parametrize("expired_cid", [CID_A, CID_B])
def test_conversation_isolation_during_reaping(tmp_path, expired_cid):
    # One conversation's expired batch is reaped; the other conversation's intent batch
    # (and its bytes/evidence) must be untouched in either direction.
    other_cid = CID_B if expired_cid == CID_A else CID_A
    db = _db(tmp_path)
    _, expired_path = _batch_item(
        db, tmp_path, "exp", ATTACHMENT_BATCH_PENDING, cid=expired_cid, t0=_expired_t0()
    )
    _, intent_path = _batch_item(
        db, tmp_path, "int", ATTACHMENT_BATCH_INTENT_RECORDED, cid=other_cid
    )
    _reaper(db, tmp_path).sweep(now=_now())
    assert db.get_attachment_batch("exp").status == ATTACHMENT_BATCH_EXPIRED
    assert _item(db, "exp").status == ATTACHMENT_ITEM_REAPED
    assert not expired_path.exists()
    assert db.get_attachment_batch("int").status == ATTACHMENT_BATCH_INTENT_RECORDED
    assert _item(db, "int").status == ATTACHMENT_ITEM_STORED
    assert intent_path.exists()


# ---------------------------------------------------------------------------
# Idempotency / restart safety / failure handling
# ---------------------------------------------------------------------------
def test_reaper_is_idempotent_and_restart_safe(tmp_path):
    db = _db(tmp_path)
    _, path = _batch_item(db, tmp_path, "b1", ATTACHMENT_BATCH_PENDING, t0=_expired_t0())
    first = _reaper(db, tmp_path).sweep(now=_now())
    second = _reaper(db, tmp_path).sweep(now=_now())  # fresh instance = restart
    assert first.files_deleted == 1 and second.files_deleted == 0
    assert second.errors == 0
    assert db.get_attachment_batch("b1").status == ATTACHMENT_BATCH_EXPIRED
    assert _item(db, "b1").status == ATTACHMENT_ITEM_REAPED
    assert not path.exists()


def test_filesystem_failure_is_reported_then_retried(tmp_path, monkeypatch):
    db = _db(tmp_path)
    _, path = _batch_item(db, tmp_path, "b1", ATTACHMENT_BATCH_PENDING, t0=_expired_t0())
    reaper = _reaper(db, tmp_path)

    def boom(_plan):
        raise OSError("simulated fs failure")

    monkeypatch.setattr(reaper, "_apply_cleanups", boom)
    first = reaper.sweep(now=_now())
    # DB-first: the item is marked reaped, the bytes remain, and the failure is visible.
    assert first.errors >= 1
    assert _item(db, "b1").status == ATTACHMENT_ITEM_REAPED
    assert path.exists()

    monkeypatch.undo()
    second = _reaper(db, tmp_path).sweep(now=_now())
    assert second.errors == 0 and second.files_deleted == 1
    assert not path.exists()


def test_database_failure_marks_retry_and_keeps_bytes(tmp_path, monkeypatch):
    db = _db(tmp_path)
    _, path = _batch_item(db, tmp_path, "b1", ATTACHMENT_BATCH_PENDING, t0=_expired_t0())

    def boom(_item_id):
        raise RuntimeError("simulated db failure")

    monkeypatch.setattr(db, "mark_attachment_item_reaped", boom)
    first = _reaper(db, tmp_path).sweep(now=_now())
    assert first.retry >= 1
    assert _item(db, "b1").status == ATTACHMENT_ITEM_STORED
    assert path.exists()

    monkeypatch.undo()
    second = _reaper(db, tmp_path).sweep(now=_now())
    assert second.files_deleted == 1
    assert not path.exists()


# ---------------------------------------------------------------------------
# Reaper vs cancellation race — deterministic orderings
# ---------------------------------------------------------------------------
def _race_setup(tmp_path, *, message_id: int = 900):
    path = str(tmp_path / "t.sqlite3")
    db = Database(path)
    db.create_attachment_batch("b1", OWNER_ID, CID_A, _expired_t0())
    db.add_attachment_item(
        "it1", "b1", staging_token="tok-race", display_name="a.txt",
        size_bytes=4, status=ATTACHMENT_ITEM_STORED, now=_iso(_now()),
    )
    db._conn.execute(
        "INSERT INTO attachment_message_identity "
        "(telegram_id, chat_id, message_id, batch_id, conversation_id, created_at) "
        "VALUES (?, ?, ?, ?, ?, ?)",
        (OWNER_ID, CHAT_ID, message_id, "b1", CID_A, _iso(_now())),
    )
    db._conn.commit()
    root = staging_root_for(path)
    root.mkdir(parents=True, exist_ok=True)
    staged = root / "tok-race"
    staged.write_bytes(b"data")
    return path, db, staged


def _check_identity_preserved(path):
    check = Database(path)
    rows = check._conn.execute(
        "SELECT conversation_id FROM attachment_message_identity WHERE batch_id=?",
        ("b1",),
    ).fetchall()
    assert [tuple(r) for r in rows] == [(CID_A,)]
    return check


def test_race_cancel_wins_when_reaper_is_paused(tmp_path, monkeypatch):
    # Controlled interleaving: pause the reaper *before* its pending→expired CAS, let
    # cancel commit, then release the reaper. The reaper must observe `cancelled`, skip,
    # and leave every piece of evidence intact.
    path, db, staged = _race_setup(tmp_path)
    reaper = AttachmentReaper(db, path)
    reaper_paused = threading.Event()
    release_reaper = threading.Event()
    orig_mark = reaper._mark_expired

    def paused_mark(batch, now_iso, report):
        reaper_paused.set()
        assert release_reaper.wait(timeout=10), "reaper was not released"
        return orig_mark(batch, now_iso, report)

    monkeypatch.setattr(reaper, "_mark_expired", paused_mark)
    errors: list[BaseException] = []

    def do_reap():
        try:
            reaper.sweep(now=_now())
        except BaseException as exc:  # noqa: BLE001 - surfaced below
            errors.append(exc)

    t = threading.Thread(target=do_reap)
    t.start()
    try:
        assert reaper_paused.wait(timeout=10), "reaper did not reach the paused point"
        cancel_db = Database(path)
        store = StagingStore(cancel_db, path)
        result = asyncio.run(
            AttachmentService(cancel_db, store, None, None).cancel_pending_batch(
                telegram_id=OWNER_ID, batch_id="b1", now=_iso(_now())
            )
        )
        assert result == "cancelled"
    finally:
        release_reaper.set()
        t.join(timeout=10)
    assert not t.is_alive()
    assert errors == []

    check = _check_identity_preserved(path)
    assert check.get_attachment_batch("b1").status == ATTACHMENT_BATCH_CANCELLED
    assert _audit(check, "b1") is not None
    assert _item(check, "b1").status == ATTACHMENT_ITEM_STORED
    assert staged.exists() and staged.read_bytes() == b"data"


def test_race_reaper_wins_when_cancel_is_paused(tmp_path, monkeypatch):
    # Controlled interleaving: pause cancel *before* its CAS; let the reaper mark the
    # batch expired and reap its bytes; then release cancel. Cancel must return
    # `not_eligible` with no audit row and no state change.
    path, _db, staged = _race_setup(tmp_path, message_id=901)
    cancel_db = Database(path)
    store = StagingStore(cancel_db, path)
    service = AttachmentService(cancel_db, store, None, None)
    cancel_paused = threading.Event()
    release_cancel = threading.Event()
    orig_cancel = cancel_db.cancel_pending_attachment_batch

    def paused_cancel(*args, **kwargs):
        cancel_paused.set()
        assert release_cancel.wait(timeout=10), "cancel was not released"
        return orig_cancel(*args, **kwargs)

    monkeypatch.setattr(cancel_db, "cancel_pending_attachment_batch", paused_cancel)
    out: dict[str, object] = {}
    errors: list[BaseException] = []

    def do_cancel():
        try:
            out["cancel"] = asyncio.run(
                service.cancel_pending_batch(
                    telegram_id=OWNER_ID, batch_id="b1", now=_iso(_now())
                )
            )
        except BaseException as exc:  # noqa: BLE001 - surfaced below
            errors.append(exc)

    t = threading.Thread(target=do_cancel)
    t.start()
    try:
        assert cancel_paused.wait(timeout=10), "cancel did not reach the paused point"
        report = AttachmentReaper(Database(path), path).sweep(now=_now())
        assert report.files_deleted == 1
    finally:
        release_cancel.set()
        t.join(timeout=10)
    assert not t.is_alive()
    assert errors == []
    assert out["cancel"] == "not_eligible"

    check = _check_identity_preserved(path)
    assert check.get_attachment_batch("b1").status == ATTACHMENT_BATCH_EXPIRED
    assert _audit(check, "b1") is None
    assert _item(check, "b1").status == ATTACHMENT_ITEM_REAPED
    assert not staged.exists()
