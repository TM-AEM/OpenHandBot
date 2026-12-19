"""OHB2-R2-F01: seven-day lower update_id reset — end-to-end regression tests.

The tests drive the real `TelegramPoller` and the real `Database`: bootstrap,
`get_updates` offset, `begin_response_input`, durable outcomes, boundary commit,
offset advance and restart. Telegram is faked only at the transport boundary.
"""
from __future__ import annotations

import asyncio
import json
import os
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest

from bot import outbox
from bot import update_outcomes as uo
from bot.db import Database
from bot.polling import TelegramPoller

CHAT = 4242
OLD = (datetime.now(timezone.utc) - timedelta(days=8)).isoformat()


class FakeTelegramBot:
    """Transport fake: implements Telegram's offset rule (id >= offset)."""

    def __init__(self, pending=None):
        self.pending = list(pending or [])
        self.get_calls: list[dict] = []
        self.deleted: list[tuple[int, int]] = []

    async def delete_webhook(self, drop_pending_updates=False):
        return True

    async def get_updates(self, offset=None, timeout=None, allowed_updates=None):
        self.get_calls.append({"offset": offset})
        if offset is None:
            return list(self.pending)
        return [u for u in self.pending if u.update_id >= offset]

    async def delete_message(self, chat_id=None, message_id=None):
        self.deleted.append((chat_id, message_id))
        return True


class RecordingQueue:
    """Stands in for PTB's update queue: records a durable outcome per update."""

    def __init__(self, db: Database):
        self.db = db
        self.items = []

    async def put(self, update):
        self.items.append(update)
        uid = update.update_id
        if self.db.update_is_processed(uid):
            return
        if self.db.update_seen_in_previous_lifecycle(uid):
            return
        self.db.mark_update_outcome(uid, outbox.now_iso(), uo.DURABLE_COMPLETED)

    async def join(self):
        return None


class FakeApplication:
    def __init__(self, db: Database, bot: FakeTelegramBot):
        self.bot = bot
        self.update_queue = RecordingQueue(db)


def _update(update_id: int):
    chat = SimpleNamespace(id=CHAT)
    message = SimpleNamespace(message_id=update_id, chat=chat)
    return SimpleNamespace(update_id=update_id, message=message, effective_chat=chat)


def _seed_boundary_12(db: Database, activity: str = OLD):
    assert db.begin_response_input(CHAT, 12, activity) == (1, ())
    assert db.record_response_message(CHAT, 1, 100, activity) is True
    assert db.commit_batch_outcomes([(12, uo.DURABLE_COMPLETED)], activity) == 12
    db.set_setting("polling_last_activity_at", activity)
    assert db.get_acknowledgment_boundary() == 12


def _start_poller(db: Database, pending=None):
    bot = FakeTelegramBot(pending)
    app = FakeApplication(db, bot)
    poller = TelegramPoller(app, db)
    asyncio.run(poller.bootstrap())
    return poller, bot


def _process(poller: TelegramPoller, updates):
    return asyncio.run(poller.process_updates(updates))


def test_seven_day_lower_update_id_is_fetched_accepted_and_acknowledged(tmp_path):
    db = Database(str(tmp_path / "state.sqlite3"))
    try:
        _seed_boundary_12(db)
        poller, bot = _start_poller(db, [_update(5)])
        assert poller._next_offset is None

        fetched = asyncio.run(poller.fetch())
        assert [u.update_id for u in fetched] == [5], (
            f"lower update was not fetched; offset={poller._next_offset}"
        )

        boundary = _process(poller, fetched)
        assert boundary == 5
        assert db.get_acknowledgment_boundary() == 5
        assert poller._next_offset == 6
        assert db.update_outcome(5) == uo.DURABLE_COMPLETED
        # The new lifecycle starts after the reset, and the old display is gone.
        assert db.get_polling_lifecycle() == 1
        assert db.get_response_display(CHAT)[1] == ()
        assert bot.deleted == [(CHAT, 100)]
        # Automatic idle reset keeps old ids as a durable seen-blocklist.
        assert db.update_seen_in_previous_lifecycle(12) is True
    finally:
        db.close()


def test_restart_after_new_lifecycle_does_not_reset_again(tmp_path):
    path = str(tmp_path / "state.sqlite3")
    db = Database(path)
    try:
        _seed_boundary_12(db)
        poller, _ = _start_poller(db, [_update(5)])
        _process(poller, asyncio.run(poller.fetch()))
        assert db.get_polling_lifecycle() == 1
    finally:
        db.close()

    reopened = Database(path)
    try:
        assert reopened.get_polling_lifecycle() == 1
        assert reopened.get_acknowledgment_boundary() == 5
        assert reopened.maybe_reset_polling_lifecycle(outbox.now_iso()) is False
        poller, _ = _start_poller(reopened)
        assert poller._next_offset == 6
        assert reopened.get_polling_lifecycle() == 1
    finally:
        reopened.close()


def test_lower_update_before_seven_days_is_still_rejected(tmp_path):
    db = Database(str(tmp_path / "state.sqlite3"))
    try:
        recent = (datetime.now(timezone.utc) - timedelta(days=1)).isoformat()
        _seed_boundary_12(db, activity=recent)
        poller, _ = _start_poller(db, [_update(5)])
        assert poller._next_offset == 13
        assert asyncio.run(poller.fetch()) == []
        assert db.begin_response_input(CHAT, 5, outbox.now_iso()) is None
        assert db.get_polling_lifecycle() == 0
        assert db.get_acknowledgment_boundary() == 12
    finally:
        db.close()


def test_duplicate_update_in_new_lifecycle_is_rejected(tmp_path):
    db = Database(str(tmp_path / "state.sqlite3"))
    try:
        _seed_boundary_12(db)
        poller, bot = _start_poller(db, [_update(5)])
        _process(poller, asyncio.run(poller.fetch()))
        generation = db.get_response_display(CHAT)[0]
        assert db.record_response_message(CHAT, generation, 200, outbox.now_iso())
        deleted_before = list(bot.deleted)

        assert _process(poller, [_update(5)]) == 5
        assert db.get_response_display(CHAT)[0] == generation
        assert db.get_response_display(CHAT)[1] == (200,)
        assert bot.deleted == deleted_before
    finally:
        db.close()


def test_stale_redelivered_update_cannot_invalidate_newer_response(tmp_path):
    db = Database(str(tmp_path / "state.sqlite3"))
    try:
        _seed_boundary_12(db)
        poller, bot = _start_poller(db, [_update(5), _update(6)])
        _process(poller, asyncio.run(poller.fetch()))
        assert db.get_acknowledgment_boundary() == 6
        generation = db.get_response_display(CHAT)[0]
        assert db.record_response_message(CHAT, generation, 200, outbox.now_iso())
        deleted_before = list(bot.deleted)

        assert _process(poller, [_update(5)]) == 6
        assert db.get_response_display(CHAT)[0] == generation
        assert db.get_response_display(CHAT)[1] == (200,)
        assert bot.deleted == deleted_before
        assert db.begin_response_input(CHAT, 5, outbox.now_iso()) is None
    finally:
        db.close()


def test_newer_normal_update_works_without_reset(tmp_path):
    db = Database(str(tmp_path / "state.sqlite3"))
    try:
        _seed_boundary_12(db, activity=outbox.now_iso())
        poller, bot = _start_poller(db, [_update(13)])
        assert poller._next_offset == 13
        assert _process(poller, asyncio.run(poller.fetch())) == 13
        assert db.get_polling_lifecycle() == 0
        assert db.get_acknowledgment_boundary() == 13
        assert poller._next_offset == 14
        assert bot.deleted == [(CHAT, 100)]
    finally:
        db.close()


def test_missing_activity_timestamp_fails_safe(tmp_path):
    db = Database(str(tmp_path / "state.sqlite3"))
    try:
        db.set_setting(Database.ACK_BOUNDARY_KEY, "12")
        assert db.maybe_reset_polling_lifecycle(outbox.now_iso()) is False
        poller, _ = _start_poller(db)
        assert poller._next_offset == 13
        assert db.get_polling_lifecycle() == 0
    finally:
        db.close()


def test_malformed_activity_timestamp_fails_safe(tmp_path):
    db = Database(str(tmp_path / "state.sqlite3"))
    try:
        db.set_setting(Database.ACK_BOUNDARY_KEY, "12")
        db.set_setting(Database.POLLING_LAST_ACTIVITY_AT_KEY, "not-a-date")
        assert db.maybe_reset_polling_lifecycle(outbox.now_iso()) is False
        poller, _ = _start_poller(db)
        assert poller._next_offset == 13
        assert db.get_polling_lifecycle() == 0
    finally:
        db.close()


def test_batch_from_old_lifecycle_cannot_commit_after_reset(tmp_path):
    db = Database(str(tmp_path / "state.sqlite3"))
    try:
        _seed_boundary_12(db)
        assert db.get_polling_lifecycle() == 0
        assert db.reset_polling_lifecycle(outbox.now_iso(), force=True) is True
        assert db.get_polling_lifecycle() == 1
        assert db.get_acknowledgment_boundary() is None

        assert (
            db.commit_batch_outcomes(
                [(13, uo.DURABLE_COMPLETED)], outbox.now_iso(), lifecycle=0
            )
            is None
        )
        assert db.get_acknowledgment_boundary() is None
        assert db.update_outcome(13) is None
    finally:
        db.close()


def test_active_input_refreshes_activity_and_blocks_reset_race(tmp_path):
    db = Database(str(tmp_path / "state.sqlite3"))
    try:
        _seed_boundary_12(db)
        # A genuine new input is admitted and refreshes the authoritative activity
        # anchor inside the same transaction, so the idle reset cannot fire afterwards.
        assert db.begin_response_input(CHAT, 13, outbox.now_iso()) == (2, (100,))
        assert db.maybe_reset_polling_lifecycle(outbox.now_iso()) is False
        assert db.get_polling_lifecycle() == 0
        assert db.get_acknowledgment_boundary() == 12
    finally:
        db.close()


def test_interrupted_reset_rolls_back_and_restart_recovers(tmp_path, monkeypatch):
    path = str(tmp_path / "state.sqlite3")
    db = Database(path)
    try:
        _seed_boundary_12(db)
        original = db._delete_setting_nocommit

        def boom(key):
            if key == Database.ACK_BOUNDARY_KEY:
                raise RuntimeError("crash during reset")
            return original(key)

        monkeypatch.setattr(db, "_delete_setting_nocommit", boom)
        with pytest.raises(RuntimeError):
            db.reset_polling_lifecycle(outbox.now_iso(), force=True)
        monkeypatch.setattr(db, "_delete_setting_nocommit", original)

        assert db.get_polling_lifecycle() == 0
        assert db.get_acknowledgment_boundary() == 12
        assert db.maybe_reset_polling_lifecycle(outbox.now_iso()) is True
        assert db.get_polling_lifecycle() == 1
        assert db.get_acknowledgment_boundary() is None
    finally:
        db.close()

    reopened = Database(path)
    try:
        poller, _ = _start_poller(reopened, [_update(5)])
        assert poller._next_offset is None
        assert _process(poller, asyncio.run(poller.fetch())) == 5
        assert reopened.get_acknowledgment_boundary() == 5
    finally:
        reopened.close()


def test_token_rotation_reset_clears_boundary_and_blocks_old_ids(tmp_path):
    db = Database(str(tmp_path / "state.sqlite3"))
    try:
        _seed_boundary_12(db, activity=outbox.now_iso())
        assert db.reset_polling_lifecycle(
            outbox.now_iso(), force=True, reason="token_rotation"
        ) is True
        assert db.get_polling_lifecycle() == 1
        assert db.get_acknowledgment_boundary() is None
        assert db.update_seen_in_previous_lifecycle(12) is True
        assert db.begin_response_input(CHAT, 12, outbox.now_iso()) is None
        assert db.begin_response_input(CHAT, 5, outbox.now_iso()) == (2, (100,))
    finally:
        db.close()


def test_previous_lifecycle_failure_is_blocked_not_reprocessed(tmp_path, caplog):
    db = Database(str(tmp_path / "state.sqlite3"))
    try:
        db.mark_update_outcome(7, OLD, uo.FAILED_PERMANENT, reason="old")
        _seed_boundary_12(db)
        assert db.reset_polling_lifecycle(outbox.now_iso(), force=True) is True

        poller, bot = _start_poller(db, [_update(7)])
        with caplog.at_level("WARNING"):
            assert _process(poller, asyncio.run(poller.fetch())) is None
        assert db.update_outcome(7) == uo.PREVIOUS_LIFECYCLE_UNRESOLVED
        assert db.update_failure(7) == uo.FAILED_PERMANENT
        assert db.update_is_processed(7) is False
        assert bot.deleted == []
        assert any("دورة سابقة" in rec.message for rec in caplog.records)
    finally:
        db.close()


def test_previous_lifecycle_processed_collision_is_blocked(tmp_path):
    db = Database(str(tmp_path / "state.sqlite3"))
    try:
        _seed_boundary_12(db)
        assert db.reset_polling_lifecycle(outbox.now_iso(), force=True) is True
        assert db.begin_response_input(CHAT, 5, outbox.now_iso()) == (2, (100,))
        generation = db.get_response_display(CHAT)[0]
        assert db.record_response_message(CHAT, generation, 300, outbox.now_iso())

        poller, bot = _start_poller(db, [_update(12)])
        assert _process(poller, asyncio.run(poller.fetch())) is None
        assert db.update_outcome(12) == uo.PREVIOUS_LIFECYCLE_RESOLVED
        assert db.update_outcome(12) != uo.DUPLICATE_COMPLETED
        assert db.get_response_display(CHAT)[0] == generation
        assert db.get_response_display(CHAT)[1] == (300,)
        assert bot.deleted == []
    finally:
        db.close()


def test_old_high_id_does_not_advance_boundary_or_lose_new_lower_ids(tmp_path):
    """Regression: old 12 + new 5 must commit 5 (not 12), then new 6 must be fetched."""
    db = Database(str(tmp_path / "state.sqlite3"))
    try:
        _seed_boundary_12(db)
        assert db.reset_polling_lifecycle(outbox.now_iso(), force=True) is True
        poller, bot = _start_poller(db, [_update(12), _update(5)])
        assert poller._next_offset is None

        first = asyncio.run(poller.fetch())
        assert [u.update_id for u in first] == [12, 5]
        assert _process(poller, first) == 5
        assert db.get_acknowledgment_boundary() == 5
        assert poller._next_offset == 6
        assert db.update_outcome(5) == uo.DURABLE_COMPLETED
        assert db.update_outcome(12) == uo.PREVIOUS_LIFECYCLE_RESOLVED

        # The old 12 is still pending at Telegram and appears again; it must not
        # hide the new 6 or advance the boundary to 12.
        bot.pending.append(_update(6))
        second = asyncio.run(poller.fetch())
        assert [u.update_id for u in second] == [12, 6]
        assert _process(poller, second) == 6
        assert db.get_acknowledgment_boundary() == 6
        assert poller._next_offset == 7
        assert db.update_outcome(6) == uo.DURABLE_COMPLETED
    finally:
        db.close()


def test_unresolved_previous_failure_blocks_boundary_at_collision(tmp_path):
    """Old unresolved 7 must block ack once the new boundary would pass it."""
    db = Database(str(tmp_path / "state.sqlite3"))
    try:
        db.mark_update_outcome(7, OLD, uo.FAILED_PERMANENT, reason="old")
        _seed_boundary_12(db)
        assert db.reset_polling_lifecycle(outbox.now_iso(), force=True) is True
        poller, bot = _start_poller(db, [_update(5)])

        assert _process(poller, asyncio.run(poller.fetch())) == 5
        assert poller._next_offset == 6
        bot.pending.append(_update(6))
        assert _process(poller, asyncio.run(poller.fetch())) == 6
        assert poller._next_offset == 7

        # 8 is durable, but acking it would pass unresolved old 7.
        bot.pending.append(_update(8))
        assert _process(poller, asyncio.run(poller.fetch())) is None
        assert db.update_outcome(8) == uo.DURABLE_COMPLETED
        assert db.get_acknowledgment_boundary() == 6
        assert poller._next_offset == 7
        diagnostics = db.list_polling_diagnostics(5)
        assert any(d["kind"] == "previous_unresolved_collision" for d in diagnostics)

        # Operator skip of the old failure makes it resolved and unblocks the next cycle.
        assert db.record_operator_skip(
            7, reason="old failed", actor_id=1, now=outbox.now_iso()
        ) == db.SKIP_OK
        assert db.update_outcome(7) == uo.PREVIOUS_LIFECYCLE_RESOLVED
        assert _process(poller, asyncio.run(poller.fetch())) == 8
        assert db.get_acknowledgment_boundary() == 8
    finally:
        db.close()


def test_previous_legacy_null_operator_resolution_is_scoped_to_old_lifecycle(tmp_path):
    db = Database(str(tmp_path / "state.sqlite3"))
    try:
        db._conn.execute(
            "INSERT INTO processed_updates(update_id, processed_at, lifecycle) "
            "VALUES(9, ?, 0)",
            (OLD,),
        )
        db._conn.commit()
        _seed_boundary_12(db)
        assert db.reset_polling_lifecycle(outbox.now_iso(), force=True) is True
        assert db.update_outcome(9) == uo.PREVIOUS_LIFECYCLE_UNRESOLVED
        assert db.record_legacy_null_resolution(
            9, reason="old legacy", actor_id=1, now=outbox.now_iso()
        ) == db.LEGACY_SKIP_OK
        assert db.update_outcome(9) == uo.PREVIOUS_LIFECYCLE_RESOLVED
        assert db.update_is_processed(9) is False
        assert db.update_outcome(9) != uo.DUPLICATE_COMPLETED
    finally:
        db.close()


def test_token_rotation_clear_seen_removes_stale_dedupe(tmp_path):
    db = Database(str(tmp_path / "state.sqlite3"))
    try:
        _seed_boundary_12(db, activity=outbox.now_iso())
        db.record_token_fingerprint("old-token")
        before = db.get_token_fingerprint()
        after = Database.fingerprint_token("new-token")
        assert before and after and before != after
        assert db.reset_polling_lifecycle(
            outbox.now_iso(),
            force=True,
            reason="token_rotation",
            clear_seen=True,
            confirm_token_change=True,
            token_fingerprint_before=before,
            token_fingerprint_after=after,
            evidence="test-token-change",
        ) is True
        assert db.get_polling_lifecycle() == 1
        assert db.update_seen_in_previous_lifecycle(12) is False
        assert db.update_outcome(12) is None
        assert db.get_token_fingerprint() == after
        # The old display row is still invalidated by the first new owner message.
        assert db.begin_response_input(CHAT, 5, outbox.now_iso()) == (2, (100,))
        assert db.get_token_fingerprint() == after
    finally:
        db.close()


def test_clear_seen_rejects_same_token_and_unverified_requests(tmp_path):
    db = Database(str(tmp_path / "state.sqlite3"))
    try:
        _seed_boundary_12(db, activity=outbox.now_iso())
        db.record_token_fingerprint("same-token")
        fingerprint = db.get_token_fingerprint()
        assert fingerprint is not None

        # Same-token request: no deletion, no lifecycle bump.
        assert db.reset_polling_lifecycle(
            outbox.now_iso(),
            force=True,
            reason="token_rotation",
            clear_seen=True,
            confirm_token_change=True,
            token_fingerprint_before=fingerprint,
            token_fingerprint_after=fingerprint,
        ) is False
        assert db.get_polling_lifecycle() == 0
        assert db.update_seen_in_previous_lifecycle(12) is False  # current row still there
        assert db.update_outcome(12) == uo.DURABLE_COMPLETED

        # Missing confirmation: no deletion.
        assert db.reset_polling_lifecycle(
            outbox.now_iso(),
            force=True,
            reason="token_rotation",
            clear_seen=True,
            token_fingerprint_before=fingerprint,
            token_fingerprint_after=Database.fingerprint_token("different"),
        ) is False
        assert db.update_outcome(12) == uo.DURABLE_COMPLETED
    finally:
        db.close()


def test_token_rotation_tool_is_executable_and_atomic(tmp_path):
    repo = Path(__file__).resolve().parents[1]
    path = str(tmp_path / "state.sqlite3")
    db = Database(path)
    try:
        _seed_boundary_12(db, activity=outbox.now_iso())
        db.record_token_fingerprint("old-token")
        assert db.acquire_polling_lease("old-process", outbox.now_iso(), 60) is True
    finally:
        db.close()

    proc = subprocess.run(
        [
            sys.executable,
            str(repo / "tools" / "reset_polling_lifecycle.py"),
            "--db",
            path,
            "--reason",
            "token_rotation",
        ],
        cwd=str(repo),
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert proc.returncode == 0, proc.stderr
    payload = json.loads(proc.stdout)
    assert payload["reset"] is True
    assert payload["lifecycle_before"] == 0
    assert payload["lifecycle_after"] == 1
    assert payload["acknowledgment_boundary"] is None

    reopened = Database(path)
    try:
        assert reopened.get_polling_lifecycle() == 1
        assert reopened.get_acknowledgment_boundary() is None
        assert reopened.update_seen_in_previous_lifecycle(12) is True
        assert reopened.get_polling_lease() is None
    finally:
        reopened.close()

    rotated = subprocess.run(
        [
            sys.executable,
            str(repo / "tools" / "reset_polling_lifecycle.py"),
            "--db",
            path,
            "--reason",
            "token_rotation",
            "--clear-seen",
            "--confirm-token-change",
        ],
        cwd=str(repo),
        capture_output=True,
        text=True,
        timeout=60,
        env={**os.environ, "TELEGRAM_BOT_TOKEN": "new-token"},
    )
    assert rotated.returncode == 0, rotated.stderr
    payload = json.loads(rotated.stdout)
    assert payload["lifecycle_after"] == 2
    assert payload["token_change_verified"] is True
    final = Database(path)
    try:
        assert final.update_seen_in_previous_lifecycle(12) is False
        assert final.update_outcome(12) is None
        assert final.get_token_fingerprint() == Database.fingerprint_token("new-token")
    finally:
        final.close()

    # Same token must be refused and must not delete the current rows.
    refused = subprocess.run(
        [
            sys.executable,
            str(repo / "tools" / "reset_polling_lifecycle.py"),
            "--db",
            path,
            "--reason",
            "token_rotation",
            "--clear-seen",
            "--confirm-token-change",
        ],
        cwd=str(repo),
        capture_output=True,
        text=True,
        timeout=60,
        env={**os.environ, "TELEGRAM_BOT_TOKEN": "new-token"},
    )
    assert refused.returncode == 2
    assert "identical" in refused.stderr
    check = Database(path)
    try:
        assert check.get_polling_lifecycle() == 2
        assert check.update_outcome(12) is None
    finally:
        check.close()

    # Missing confirmation is refused before any deletion.
    unconfirmed = subprocess.run(
        [
            sys.executable,
            str(repo / "tools" / "reset_polling_lifecycle.py"),
            "--db",
            path,
            "--reason",
            "token_rotation",
            "--clear-seen",
        ],
        cwd=str(repo),
        capture_output=True,
        text=True,
        timeout=60,
        env={**os.environ, "TELEGRAM_BOT_TOKEN": "another-token"},
    )
    assert unconfirmed.returncode == 2
    assert "confirm-token-change" in unconfirmed.stderr

    # Missing token in the environment is refused before any deletion.
    no_token_env = {k: v for k, v in os.environ.items() if k != "TELEGRAM_BOT_TOKEN"}
    missing_env = subprocess.run(
        [
            sys.executable,
            str(repo / "tools" / "reset_polling_lifecycle.py"),
            "--db",
            path,
            "--reason",
            "token_rotation",
            "--clear-seen",
            "--confirm-token-change",
        ],
        cwd=str(repo),
        capture_output=True,
        text=True,
        timeout=60,
        env=no_token_env,
    )
    assert missing_env.returncode == 2
    assert "TELEGRAM_BOT_TOKEN" in missing_env.stderr


def test_poll_loop_resets_offset_before_fetch(tmp_path):
    db = Database(str(tmp_path / "state.sqlite3"))
    try:
        _seed_boundary_12(db)
        bot = FakeTelegramBot([])
        app = FakeApplication(db, bot)
        poller = TelegramPoller(app, db)
        offsets: list = []

        async def fake_bootstrap():
            # Simulate a process that resumed with the stale boundary+1 offset.
            poller._next_offset = 13

        async def fake_fetch():
            offsets.append(poller._next_offset)
            poller.stop()
            return []

        poller.bootstrap = fake_bootstrap  # type: ignore[assignment]
        poller.fetch = fake_fetch  # type: ignore[assignment]
        asyncio.run(poller.run())
        assert offsets == [None]
        assert db.get_polling_lifecycle() == 1
        assert db.get_polling_lease() is None
    finally:
        db.close()


def test_response_display_timestamp_does_not_keep_polling_alive(tmp_path):
    db = Database(str(tmp_path / "state.sqlite3"))
    try:
        _seed_boundary_12(db)
        generation = db.get_response_display(CHAT)[0]
        # A display-only write is not owner input and must not move the idle anchor.
        assert db.record_response_message(CHAT, generation, 101, outbox.now_iso())
        assert db.get_polling_last_activity_at() == OLD
        assert db.maybe_reset_polling_lifecycle(outbox.now_iso()) is True
        assert db.get_polling_lifecycle() == 1
        assert db.get_acknowledgment_boundary() is None
    finally:
        db.close()


def test_commit_rejects_batch_from_old_lifecycle_after_reset(tmp_path):
    db = Database(str(tmp_path / "state.sqlite3"))
    try:
        _seed_boundary_12(db)
        old_lifecycle = db.get_polling_lifecycle()
        assert db.reset_polling_lifecycle(outbox.now_iso(), force=True) is True
        assert db.commit_batch_outcomes(
            [(5, uo.DURABLE_COMPLETED)],
            outbox.now_iso(),
            lifecycle=old_lifecycle,
        ) is None
        assert db.update_outcome(5) is None
        assert db.get_acknowledgment_boundary() is None
        assert db.update_is_processed(5) is False
    finally:
        db.close()
