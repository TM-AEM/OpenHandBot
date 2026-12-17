"""Regression coverage for the `_ACTIVE_ATTEMPTS` cleanup contract.

The registry only exists to distinguish a live in-process deletion attempt from
a stale ``deleting`` row left by a restart. These tests exercise every cleanup
path without changing production code.
"""
from __future__ import annotations

import asyncio
import os

import pytest

from bot import deletion, outbox
from bot.db import Database
from bot.errors import ApiError

CID = "c1"


@pytest.fixture(autouse=True)
def _clean_active_attempts():
    deletion._ACTIVE_ATTEMPTS.clear()
    assert deletion._ACTIVE_ATTEMPTS == set()
    yield
    deletion._ACTIVE_ATTEMPTS.clear()


def _db(tmp_path) -> Database:
    return Database(os.path.join(str(tmp_path), "active_attempts.sqlite3"))


class _BlockingDeleteClient:
    def __init__(self):
        self.started = asyncio.Event()
        self.release = asyncio.Event()

    async def delete_conversation(self, conversation_id):
        self.started.set()
        await self.release.wait()
        return True

    async def conversation_exists(self, conversation_id):
        raise AssertionError("unexpected existence check")


class _BlockingExistsClient:
    def __init__(self):
        self.started = asyncio.Event()
        self.release = asyncio.Event()

    async def conversation_exists(self, conversation_id):
        self.started.set()
        await self.release.wait()
        return False

    async def delete_conversation(self, conversation_id):
        raise AssertionError("unexpected delete call")


class _ResultClient:
    def __init__(self, *, delete_error=None, exists=False):
        self.delete_error = delete_error
        self.exists = exists

    async def delete_conversation(self, conversation_id):
        if self.delete_error is not None:
            raise self.delete_error
        return True

    async def conversation_exists(self, conversation_id):
        return self.exists


def test_cancel_during_delete_cleans_active_attempt(tmp_path):
    db = _db(tmp_path)
    db.add_watched(CID, "chat", chat_id=1)
    client = _BlockingDeleteClient()

    async def scenario():
        task = asyncio.create_task(
            deletion.delete_conversation_remote(client, db, CID)
        )
        await client.started.wait()
        assert len(deletion._ACTIVE_ATTEMPTS) == 1

        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task

        assert deletion._ACTIVE_ATTEMPTS == set()
        assert db.remote_deletion_state(CID) == db.REMOTE_DELETING

    try:
        asyncio.run(scenario())
    finally:
        db.close()


def test_cancel_during_reconcile_cleans_active_attempt(tmp_path):
    db = _db(tmp_path)
    db.add_watched(CID, "chat", chat_id=1)
    db.begin_remote_deletion(CID, outbox.now_iso())
    client = _BlockingExistsClient()

    async def scenario():
        task = asyncio.create_task(
            deletion.reconcile_pending_deletion(client, db, CID)
        )
        await client.started.wait()
        assert len(deletion._ACTIVE_ATTEMPTS) == 1

        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task

        assert deletion._ACTIVE_ATTEMPTS == set()

    try:
        asyncio.run(scenario())
    finally:
        db.close()


def test_successful_delete_cleans_active_attempt(tmp_path):
    db = _db(tmp_path)
    db.add_watched(CID, "chat", chat_id=1)

    result = asyncio.run(
        deletion.delete_conversation_remote(_ResultClient(), db, CID)
    )

    try:
        assert result.status == deletion.STATUS_DELETED
        assert deletion._ACTIVE_ATTEMPTS == set()
    finally:
        db.close()


def test_definite_api_failure_cleans_active_attempt(tmp_path):
    db = _db(tmp_path)
    db.add_watched(CID, "chat", chat_id=1)

    result = asyncio.run(
        deletion.delete_conversation_remote(
            _ResultClient(delete_error=ApiError("forbidden", 403)), db, CID
        )
    )

    try:
        assert result.status == deletion.STATUS_FAILED
        assert deletion._ACTIVE_ATTEMPTS == set()
    finally:
        db.close()


def test_unexpected_delete_exception_cleans_active_attempt(tmp_path):
    db = _db(tmp_path)
    db.add_watched(CID, "chat", chat_id=1)

    async def scenario():
        with pytest.raises(RuntimeError, match="boom"):
            await deletion.delete_conversation_remote(
                _ResultClient(delete_error=RuntimeError("boom")), db, CID
            )
        assert deletion._ACTIVE_ATTEMPTS == set()

    try:
        asyncio.run(scenario())
    finally:
        db.close()


def test_present_reconcile_completion_cleans_active_attempt(tmp_path):
    db = _db(tmp_path)
    db.add_watched(CID, "chat", chat_id=1)
    db.begin_remote_deletion(CID, outbox.now_iso())

    result = asyncio.run(
        deletion.reconcile_pending_deletion(_ResultClient(exists=True), db, CID)
    )

    try:
        assert result.status == deletion.STATUS_FAILED
        assert deletion._ACTIVE_ATTEMPTS == set()
    finally:
        db.close()


def test_unexpected_reconcile_exception_cleans_active_attempt(tmp_path):
    db = _db(tmp_path)
    db.add_watched(CID, "chat", chat_id=1)
    db.begin_remote_deletion(CID, outbox.now_iso())

    class _BrokenExistsClient(_ResultClient):
        async def conversation_exists(self, conversation_id):
            raise RuntimeError("boom")

    async def scenario():
        with pytest.raises(RuntimeError, match="boom"):
            await deletion.reconcile_pending_deletion(_BrokenExistsClient(), db, CID)
        assert deletion._ACTIVE_ATTEMPTS == set()

    try:
        asyncio.run(scenario())
    finally:
        db.close()
