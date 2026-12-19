"""OHB2-F01: durable poller lease and per-update claim concurrency tests."""
from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest

from bot import outbox
from bot import update_outcomes as uo
from bot.db import Database
from bot.polling import PollingOwnershipError, TelegramPoller

NOW = datetime(2026, 1, 1, tzinfo=timezone.utc).isoformat()
LATER = (datetime(2026, 1, 1, tzinfo=timezone.utc) + timedelta(seconds=2)).isoformat()


class FakeBot:
    async def delete_webhook(self, drop_pending_updates=False):
        return True

    async def get_updates(self, offset=None, timeout=None, allowed_updates=None):
        return []


class CountingQueue:
    def __init__(self, db):
        self.db = db
        self.calls = 0

    async def put(self, update):
        self.calls += 1
        self.db.mark_update_outcome(update.update_id, outbox.now_iso(), uo.DURABLE_COMPLETED)

    async def join(self):
        return None


class FakeApp:
    def __init__(self, db):
        self.bot = FakeBot()
        self.update_queue = CountingQueue(db)


def _update(update_id: int):
    chat = SimpleNamespace(id=99)
    return SimpleNamespace(
        update_id=update_id,
        message=SimpleNamespace(message_id=update_id, chat=chat),
        effective_chat=chat,
    )


def test_lease_is_exclusive_and_expired_lease_is_recoverable(tmp_path):
    path = str(tmp_path / "state.sqlite3")
    a = Database(path)
    b = Database(path)
    try:
        assert a.acquire_polling_lease("A", NOW, 60) is True
        assert b.acquire_polling_lease("B", NOW, 60) is False
        assert a.renew_polling_lease("A", NOW, 60) is True
        assert b.renew_polling_lease("B", NOW, 60) is False
        assert b.release_polling_lease("B") is False
        assert a.release_polling_lease("A") is True

        assert a.acquire_polling_lease("A", NOW, 1) is True
        assert b.acquire_polling_lease("B", LATER, 60) is True
        assert a.renew_polling_lease("A", LATER, 60) is False
        assert a.release_polling_lease("A") is False
        assert b.get_polling_lease()["owner_id"] == "B"
    finally:
        a.close()
        b.close()


def test_second_poller_refuses_to_poll_when_lease_is_held(tmp_path):
    db = Database(str(tmp_path / "state.sqlite3"))
    try:
        first = TelegramPoller(FakeApp(db), db, owner_id="p1")
        second = TelegramPoller(FakeApp(db), db, owner_id="p2")
        asyncio.run(first.bootstrap())
        with pytest.raises(PollingOwnershipError):
            asyncio.run(second.bootstrap())
        assert db.get_polling_lease()["owner_id"] == "p1"
        assert first.db.release_polling_lease("p1") is True
    finally:
        db.close()


def test_two_connections_cannot_claim_the_same_update(tmp_path):
    path = str(tmp_path / "state.sqlite3")
    a = Database(path)
    b = Database(path)
    try:
        assert a.claim_update_processing(0, 13, "A", NOW, 60) == a.CLAIM_ACQUIRED
        assert b.claim_update_processing(0, 13, "B", NOW, 60) == b.CLAIM_BUSY
        # A claim is not a completion and does not acknowledge anything.
        assert a.update_is_processed(13) is False
        assert a.update_outcome(13) is None
        assert a.release_update_claim(0, 13, "A") is True
        assert b.claim_update_processing(0, 13, "B", NOW, 60) == b.CLAIM_ACQUIRED
        assert b.release_update_claim(0, 13, "B") is True
    finally:
        a.close()
        b.close()


def test_expired_claim_allows_recovery_and_owner_cas_is_safe(tmp_path):
    path = str(tmp_path / "state.sqlite3")
    a = Database(path)
    b = Database(path)
    try:
        assert a.claim_update_processing(0, 14, "A", NOW, 1) == a.CLAIM_ACQUIRED
        assert b.claim_update_processing(0, 14, "B", LATER, 60) == b.CLAIM_ACQUIRED
        # The old owner cannot release the new owner's claim.
        assert a.release_update_claim(0, 14, "A") is False
        assert b.get_update_claim(0, 14)["owner_id"] == "B"
        assert b.release_update_claim(0, 14, "B") is True
    finally:
        a.close()
        b.close()


def test_duplicate_worker_wakeup_does_not_execute_handler_twice(tmp_path):
    db = Database(str(tmp_path / "state.sqlite3"))
    try:
        app = FakeApp(db)
        first = TelegramPoller(app, db, owner_id="worker-1")
        second = TelegramPoller(app, db, owner_id="worker-2")
        update = _update(15)
        asyncio.run(first.process_updates([update]))
        asyncio.run(second.process_updates([update]))
        assert app.update_queue.calls == 1
        assert db.update_outcome(15) == uo.DURABLE_COMPLETED
    finally:
        db.close()
