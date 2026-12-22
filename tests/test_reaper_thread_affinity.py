"""WP-2 (OHB2-QW-P3) — behavioural proof that the AttachmentReaper keeps SQLite
on the event-loop thread and offloads only the filesystem tail.

The companion static guard (``tests/test_db_thread_affinity.py``) proves the code
*shape*; these tests prove the *runtime* thread affinity with no sleeps:

  * ``sweep_async``: every ``Database`` access happens on the event-loop thread,
    while byte deletion (``_remove_file``) happens on a worker thread;
  * ``sweep`` (sync): both database and filesystem work stay on the calling
    thread (historical behaviour preserved);
  * a real filesystem permission error surfaces as a retryable failure (bytes
    remain, item is already ``reaped``), never a false success;
  * the filesystem tail and the finalize step never touch ``self._db`` at all
    (proven with a tripwire that records any attribute access).

Thread observation uses ``threading.get_ident()``; synchronisation is inherent to
``anyio.to_thread.run_sync`` — no timing sleeps.
"""

import asyncio
import functools
import os
import threading
from datetime import datetime, timezone

import pytest
from anyio import to_thread

from bot.attachments import AttachmentReaper, StagingStore
from bot.db import (
    ATTACHMENT_BATCH_DELIVERED,
    ATTACHMENT_ITEM_REAPED,
    Database,
)

OWNER_ID = 111
CID = "11111111222233334444555566667777"
T0 = "2026-11-11T00:00:00+00:00"
NOW = "2026-11-19T00:00:00+00:00"
_TEST_NOW = datetime(2026, 11, 11, 0, 5, tzinfo=timezone.utc)


class RecordingDB:
    """Proxy that records ``(attribute, thread_id)`` for every DB access."""

    def __init__(self, real: Database) -> None:
        self._real = real
        self.calls: list[tuple[str, int]] = []

    def __getattr__(self, name: str):
        attr = getattr(self._real, name)
        if callable(attr):
            def _wrapper(*args, **kwargs):
                self.calls.append((name, threading.get_ident()))
                return attr(*args, **kwargs)

            return _wrapper
        self.calls.append((name, threading.get_ident()))
        return attr


class DBTripwire:
    """Records (and rejects) any attribute access; used to prove DB-freedom."""

    def __init__(self) -> None:
        self.accessed: list[str] = []

    def __getattr__(self, name: str):
        self.accessed.append(name)
        raise AssertionError(f"_db.{name} accessed from a filesystem-only step")


def _now() -> datetime:
    return datetime.fromisoformat(NOW)


def make_reaper(tmp_path, *, items: int = 1):
    """Build a terminal (``delivered``) batch with real bytes on disk."""
    db_path = str(tmp_path / "state.sqlite3")
    db = Database(db_path)
    store = StagingStore(db, db_path, clock=lambda: _TEST_NOW)
    db.create_attachment_batch("b1", OWNER_ID, CID, T0)
    store.ensure_root()

    async def fill() -> None:
        for n in range(items):
            await store.store_async(
                telegram_id=OWNER_ID,
                batch_id="b1",
                item_id=f"i{n}",
                display_name=f"f{n}.txt",
                chunks=[b"hello"],
            )

    asyncio.run(fill())
    db.mark_attachment_batch_status("b1", ATTACHMENT_BATCH_DELIVERED, now=NOW)
    return db, store, AttachmentReaper(db, store.root)


def test_async_sweep_keeps_db_on_event_loop_and_offloads_fs(tmp_path) -> None:
    db, _store, reaper = make_reaper(tmp_path, items=2)
    recording = RecordingDB(db)
    reaper._attachment_store = recording

    fs_threads: list[int] = []
    real_remove = reaper._remove_file

    def spy_remove(token):
        fs_threads.append(threading.get_ident())
        return real_remove(token)

    reaper._remove_file = spy_remove

    loop_thread: list[int] = []

    async def run():
        loop_thread.append(threading.get_ident())
        return await reaper.sweep_async(now=_now())

    report = asyncio.run(run())
    db.close()

    assert report.files_deleted == 2
    assert recording.calls, "no Database access recorded; the test would be vacuous"
    loop_id = loop_thread[0]
    assert all(tid == loop_id for _name, tid in recording.calls), (
        "SQLite accessed off the event-loop thread: "
        f"{sorted({tid for _n, tid in recording.calls})} != {loop_id}"
    )
    assert fs_threads, "filesystem deletion was never exercised"
    assert all(tid != loop_id for tid in fs_threads), (
        f"byte deletion ran on the event-loop thread: {fs_threads}"
    )


def test_sync_sweep_runs_db_and_fs_on_calling_thread(tmp_path) -> None:
    db, _store, reaper = make_reaper(tmp_path, items=2)
    recording = RecordingDB(db)
    reaper._attachment_store = recording

    fs_threads: list[int] = []
    real_remove = reaper._remove_file

    def spy_remove(token):
        fs_threads.append(threading.get_ident())
        return real_remove(token)

    reaper._remove_file = spy_remove

    caller = threading.get_ident()
    report = reaper.sweep(now=_now())
    db.close()

    assert report.files_deleted == 2
    assert recording.calls
    assert all(tid == caller for _n, tid in recording.calls)
    assert fs_threads and all(tid == caller for tid in fs_threads)


def test_filesystem_tail_and_finalize_never_touch_db(tmp_path) -> None:
    db, _store, reaper = make_reaper(tmp_path, items=1)
    report, known_tokens, plan = reaper._new_sweep_report()
    assert reaper._sweep_db_phase(_now().isoformat(), report, known_tokens, plan)

    tripwire = DBTripwire()
    reaper._attachment_store = tripwire

    asyncio.run(
        to_thread.run_sync(
            functools.partial(reaper._sweep_fs_tail, known_tokens, report, plan)
        )
    )
    reaper._finalize(plan, report)
    db.close()

    assert tripwire.accessed == [], (
        f"filesystem tail/finalize touched the database: {tripwire.accessed}"
    )
    assert report["files_deleted"] == 1
    assert report["errors"] == 0


@pytest.mark.skipif(
    os.geteuid() == 0, reason="root ignores directory permission bits (EACCES unreachable)"
)
def test_permission_error_is_retryable_and_keeps_db_on_loop(tmp_path) -> None:
    db, _store, reaper = make_reaper(tmp_path, items=1)
    recording = RecordingDB(db)
    reaper._attachment_store = recording
    root = reaper.root

    loop_thread: list[int] = []

    os.chmod(root, 0o500)  # r-x: listable, but unlink -> PermissionError
    try:
        async def run_blocked():
            loop_thread.append(threading.get_ident())
            return await reaper.sweep_async(now=_now())

        blocked = asyncio.run(run_blocked())
    finally:
        os.chmod(root, 0o700)

    # Honest failure: nothing deleted, a retry is recorded, bytes remain.
    assert blocked.files_deleted == 0
    assert blocked.retry >= 1
    remaining = [p for p in root.iterdir() if p.is_file()]
    assert remaining, "file must remain for a retry (no false success)"

    # DB decision committed before the failed unlink, and only on the loop thread.
    items = db.list_attachment_items("b1")
    assert len(items) == 1 and items[0].status == ATTACHMENT_ITEM_REAPED
    loop_id = loop_thread[0]
    assert all(tid == loop_id for _n, tid in recording.calls), (
        f"SQLite accessed off the event-loop thread: {recording.calls}"
    )

    # After restoring permissions the next sweep completes the deferred deletion.
    async def run_retry():
        return await reaper.sweep_async(now=_now())

    retried = asyncio.run(run_retry())
    db.close()
    assert retried.files_deleted == 1
    assert not [p for p in root.iterdir() if p.is_file()]
