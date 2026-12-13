"""OHB2-WATCH-CAS-ATOMIC-LIFECYCLE-SNAPSHOT regression tests.

The watched row and the durable ``watch_lifecycles`` generation are captured in
one SQLite snapshot before authorization and checked atomically with the watch
write. These tests exercise the real handler and database paths; no network or
production service is used.
"""
from __future__ import annotations

import asyncio
import sqlite3

import pytest

import bot.handlers as h
from bot import update_outcomes as uo
from bot.db import Database
from bot.watcher import Watcher
from tests.test_handlers import DetailClient, _cb_update, _ctx_with

CID = "c1"
OWNER = 1


def _run_watch(ctx, update_id: int):
    update = _cb_update(OWNER, f"watch:{CID}")
    update.update_id = update_id
    asyncio.run(h.watch_conversation(update, ctx))
    return update


class _LifecycleClient(DetailClient):
    def __init__(self, action):
        super().__init__(
            {"id": CID, "title": "chat", "execution_status": "running"}
        )
        self.db = None
        self.action = action
        self.ran = False

    async def get_current_user(self):
        if not self.ran:
            self.ran = True
            self.action(self.db)
        return {"id": self.OWNER_UUID}

    async def get_last_reply(self, conversation_id):
        return "done"


def test_no_initial_row_newer_state_during_auth_is_not_overwritten(tmp_path):
    def create_with_newer_state(db):
        db.add_watched(CID, "chat", chat_id=99)
        db.set_last_state(CID, "finished")

    client = _LifecycleClient(create_with_newer_state)
    ctx = _ctx_with(tmp_path, client)
    db = ctx.bot_data["db"]
    client.db = db

    update = _run_watch(ctx, 8101)

    watched = db.get_watched(CID)
    assert watched is not None
    assert watched.last_state == "finished"
    assert "تعذّر تسجيل المتابعة" in update.callback_query.edits[-1]
    assert "اتضاف للمتابعة" not in update.callback_query.edits[-1]
    assert db.update_outcome(8101) == uo.EXPLICITLY_IGNORED
    assert db.get_watch_generation(CID) == 1


def test_no_initial_row_create_then_delete_during_auth_is_not_recreated(tmp_path):
    def create_then_delete(db):
        db.add_watched(CID, "chat", chat_id=99)
        db.set_last_state(CID, "finished")
        db.remove_watched(CID)

    client = _LifecycleClient(create_then_delete)
    ctx = _ctx_with(tmp_path, client)
    db = ctx.bot_data["db"]
    client.db = db

    update = _run_watch(ctx, 8102)

    assert db.get_watched(CID) is None
    assert db.get_watch_generation(CID) == 2
    assert "تعذّر تسجيل المتابعة" in update.callback_query.edits[-1]
    assert db.update_outcome(8102) == uo.EXPLICITLY_IGNORED

    client._conv["execution_status"] = "finished"
    asyncio.run(Watcher(client, db, ctx.bot, chat_id=99).tick())
    assert ctx.bot.sent == []


def test_no_initial_row_without_lifecycle_change_still_creates_watch(tmp_path):
    client = DetailClient(
        {"id": CID, "title": "chat", "execution_status": "running"}
    )
    ctx = _ctx_with(tmp_path, client)
    db = ctx.bot_data["db"]

    update = _run_watch(ctx, 8103)

    watched = db.get_watched(CID)
    assert watched is not None
    assert watched.last_state == "running"
    assert db.get_watch_generation(CID) == 1
    assert "اتضاف للمتابعة" in update.callback_query.edits[-1]
    assert db.update_outcome(8103) == uo.DURABLE_COMPLETED


def test_existing_row_deleted_during_auth_remains_protected(tmp_path):
    def delete_watch(db):
        db.remove_watched(CID)

    client = _LifecycleClient(delete_watch)
    ctx = _ctx_with(tmp_path, client)
    db = ctx.bot_data["db"]
    client.db = db
    db.add_watched(CID, "chat", chat_id=99)
    db.set_last_state(CID, "running")

    update = _run_watch(ctx, 8104)

    assert db.get_watched(CID) is None
    assert db.get_watch_generation(CID) == 2
    assert "مفيش متابعة جديدة" in update.callback_query.edits[-1]
    assert db.update_outcome(8104) == uo.EXPLICITLY_IGNORED


def test_existing_row_replaced_during_auth_remains_protected(tmp_path):
    replacement_seq = {}

    def replace_watch(db):
        db.remove_watched(CID)
        db.add_watched(CID, "chat", chat_id=99)
        db.set_last_state(CID, "running")
        replacement_seq["seq"] = db.get_watched(CID).watch_seq

    client = _LifecycleClient(replace_watch)
    ctx = _ctx_with(tmp_path, client)
    db = ctx.bot_data["db"]
    client.db = db
    db.add_watched(CID, "chat", chat_id=99)
    db.set_last_state(CID, "running")

    update = _run_watch(ctx, 8105)

    watched = db.get_watched(CID)
    assert watched is not None
    assert watched.watch_seq == replacement_seq["seq"]
    assert watched.last_state == "running"
    assert db.get_watch_generation(CID) == 3
    assert "اتغيّرت" in update.callback_query.edits[-1]
    assert db.update_outcome(8105) == uo.EXPLICITLY_IGNORED


def test_existing_row_newer_last_state_is_preserved(tmp_path):
    def set_newer_state(db):
        db.set_last_state(CID, "finished")

    client = _LifecycleClient(set_newer_state)
    ctx = _ctx_with(tmp_path, client)
    db = ctx.bot_data["db"]
    client.db = db
    db.add_watched(CID, "chat", chat_id=99)
    db.set_last_state(CID, "running")

    update = _run_watch(ctx, 8106)

    watched = db.get_watched(CID)
    assert watched is not None
    assert watched.last_state == "finished"
    assert db.get_watch_generation(CID) == 2
    assert "اتضاف للمتابعة" in update.callback_query.edits[-1]
    assert db.update_outcome(8106) == uo.DURABLE_COMPLETED


class _ConcurrentClient(DetailClient):
    def __init__(self):
        super().__init__(
            {"id": CID, "title": "chat", "execution_status": "running"}
        )
        self.arrived = 0
        self.gate = asyncio.Event()

    async def get_conversations(self, ids):
        self.arrived += 1
        if self.arrived >= 2:
            self.gate.set()
        await self.gate.wait()
        return await super().get_conversations(ids)

    async def get_last_reply(self, conversation_id):
        return "done"


@pytest.mark.asyncio
async def test_concurrent_authorizations_do_not_duplicate_notifications(tmp_path):
    client = _ConcurrentClient()
    ctx = _ctx_with(tmp_path, client)
    db = ctx.bot_data["db"]
    first = _cb_update(OWNER, f"watch:{CID}")
    second = _cb_update(OWNER, f"watch:{CID}")
    first.update_id = 8107
    second.update_id = 8108

    await asyncio.gather(
        h.watch_conversation(first, ctx),
        h.watch_conversation(second, ctx),
    )

    assert db.is_watched(CID) is True
    assert db.get_watch_generation(CID) == 1
    texts = [first.callback_query.edits[-1], second.callback_query.edits[-1]]
    assert sum("اتضاف للمتابعة" in text for text in texts) == 1
    assert sum("تعذّر تسجيل المتابعة" in text for text in texts) == 1
    outcomes = {db.update_outcome(8107), db.update_outcome(8108)}
    assert outcomes == {uo.DURABLE_COMPLETED, uo.EXPLICITLY_IGNORED}

    client._conv["execution_status"] = "finished"
    await Watcher(client, db, ctx.bot, chat_id=99).tick()
    await Watcher(client, db, ctx.bot, chat_id=99).tick()
    assert len(ctx.bot.sent) == 1
    assert db.get_watch_generation(CID) == 2


def test_add_rollback_does_not_leave_generation_or_watch(tmp_path, monkeypatch):
    db = Database(str(tmp_path / "rollback-add.sqlite3"))

    def boom(*_a, **_k):
        raise RuntimeError("write failed")

    monkeypatch.setattr(db, "_set_last_state_nocommit", boom)
    with pytest.raises(RuntimeError):
        db.add_watched_and_record_outcome(
            CID, "chat", 99, "running", 8109, "now", uo.DURABLE_COMPLETED,
            expected_watch_generation=0,
        )

    assert db.get_watched(CID) is None
    assert db.get_watch_generation(CID) == 0


def test_remove_rollback_does_not_leave_partial_generation(tmp_path, monkeypatch):
    db = Database(str(tmp_path / "rollback-remove.sqlite3"))
    db.add_watched(CID, "chat", chat_id=99)

    def boom(*_a, **_k):
        raise RuntimeError("outcome write failed")

    monkeypatch.setattr(db, "mark_update_outcome", boom)
    with pytest.raises(RuntimeError):
        db.remove_watched(CID, update_id=8110, now="now", outcome=uo.DURABLE_COMPLETED)

    assert db.is_watched(CID) is True
    assert db.get_watch_generation(CID) == 1


def test_legacy_database_migration_preserves_watch_and_backfills_generation(tmp_path):
    path = str(tmp_path / "legacy.sqlite3")
    conn = sqlite3.connect(path)
    conn.executescript(
        "CREATE TABLE watched (conversation_id TEXT PRIMARY KEY, title TEXT NOT NULL DEFAULT '',"
        " last_state TEXT, chat_id INTEGER, added_at TEXT,"
        " retry_count INTEGER NOT NULL DEFAULT 0, pending_delivery_state TEXT);"
    )
    conn.execute(
        "INSERT INTO watched(conversation_id, title, added_at) VALUES('c1','legacy','2020')"
    )
    conn.commit()
    conn.close()

    db = Database(path)

    watched = db.get_watched(CID)
    assert watched is not None
    assert watched.title == "legacy"
    assert watched.watch_seq
    assert db.get_watch_generation(CID) == 1
    assert Database(path).get_watch_generation(CID) == 1


def test_repeated_watch_unwatch_rewatch_never_reuses_obsolete_generation(tmp_path):
    db = Database(str(tmp_path / "cycles.sqlite3"))

    db.add_watched(CID, "chat", chat_id=99)
    first_generation = db.get_watch_generation(CID)
    db.remove_watched(CID)
    second_generation = db.get_watch_generation(CID)
    db.add_watched(CID, "chat", chat_id=99)
    third_generation = db.get_watch_generation(CID)

    assert first_generation == 1
    assert second_generation == 2
    assert third_generation == 3
    assert len({first_generation, second_generation, third_generation}) == 3

    assert db.add_watched_and_record_outcome(
        CID, "chat", 99, "running", None, "now", uo.DURABLE_COMPLETED,
        expected_watch_generation=first_generation,
    ) is False
    assert db.get_watch_generation(CID) == third_generation
    assert db.get_watched(CID).last_state is None

    assert db.add_watched_and_record_outcome(
        CID, "chat", 99, "running", None, "now", uo.DURABLE_COMPLETED,
        expected_watch_generation=third_generation,
    ) is True
    assert db.get_watch_generation(CID) == third_generation + 1


def test_watch_snapshot_reads_watched_and_generation_in_one_select(tmp_path):
    db = Database(str(tmp_path / "snapshot.sqlite3"))
    db.add_watched(CID, "chat", chat_id=99)
    db.set_last_state(CID, "finished")

    statements = []
    db._conn.set_trace_callback(statements.append)
    try:
        watched, generation = db.get_watch_snapshot(CID)
    finally:
        db._conn.set_trace_callback(None)

    assert len(statements) == 1
    assert "watch_lifecycles" in statements[0]
    assert "watched" in statements[0]
    assert watched is not None
    assert watched.last_state == "finished"
    assert generation == 1


def test_handler_uses_snapshot_not_separate_watched_reads(tmp_path, monkeypatch):
    client = DetailClient(
        {"id": CID, "title": "chat", "execution_status": "running"}
    )
    ctx = _ctx_with(tmp_path, client)
    db = ctx.bot_data["db"]

    def forbidden(*_args, **_kwargs):
        raise AssertionError("handler must not take a separate watch read")

    monkeypatch.setattr(db, "get_watched", forbidden)
    monkeypatch.setattr(db, "get_watch_generation", forbidden)

    update = _run_watch(ctx, 8201)

    watched, generation = db.get_watch_snapshot(CID)
    assert watched is not None
    assert watched.last_state == "running"
    assert generation == 1
    assert "اتضاف للمتابعة" in update.callback_query.edits[-1]
    assert db.update_outcome(8201) == uo.DURABLE_COMPLETED


def test_watch_snapshot_handles_missing_lifecycle_row(tmp_path):
    db = Database(str(tmp_path / "missing-lifecycle.sqlite3"))
    assert db.get_watch_snapshot(CID) == (None, 0)

    db.add_watched(CID, "chat", chat_id=99)
    db._conn.execute(
        "DELETE FROM watch_lifecycles WHERE conversation_id=?", (CID,)
    )
    db._conn.commit()

    watched, generation = db.get_watch_snapshot(CID)
    assert watched is not None
    assert watched.last_state is None
    assert generation == 0


def test_create_delete_recreate_during_auth_is_not_revived(tmp_path):
    def action(db):
        db.add_watched(CID, "chat", chat_id=99)
        db.set_last_state(CID, "finished")
        db.remove_watched(CID)
        db.add_watched(CID, "chat", chat_id=99)
        db.set_last_state(CID, "finished")

    client = _LifecycleClient(action)
    ctx = _ctx_with(tmp_path, client)
    db = ctx.bot_data["db"]
    client.db = db

    update = _run_watch(ctx, 8202)

    watched, generation = db.get_watch_snapshot(CID)
    assert watched is not None
    assert watched.last_state == "finished"
    assert generation == 3
    assert "تعذّر تسجيل المتابعة" in update.callback_query.edits[-1]
    assert db.update_outcome(8202) == uo.EXPLICITLY_IGNORED

    client._conv["execution_status"] = "finished"
    asyncio.run(Watcher(client, db, ctx.bot, chat_id=99).tick())
    assert ctx.bot.sent == []


def test_delete_conversation_during_auth_is_not_resurrected(tmp_path):
    def action(db):
        db.delete_conversation(CID, "2026-12-11T00:00:00+00:00")

    client = _LifecycleClient(action)
    ctx = _ctx_with(tmp_path, client)
    db = ctx.bot_data["db"]
    client.db = db

    update = _run_watch(ctx, 8203)

    watched, generation = db.get_watch_snapshot(CID)
    assert watched is None
    assert generation == 1
    assert "تعذّر تسجيل المتابعة" in update.callback_query.edits[-1]
    assert db.update_outcome(8203) == uo.EXPLICITLY_IGNORED

    client._conv["execution_status"] = "finished"
    asyncio.run(Watcher(client, db, ctx.bot, chat_id=99).tick())
    assert ctx.bot.sent == []
