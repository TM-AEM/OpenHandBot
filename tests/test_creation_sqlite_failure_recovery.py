"""OHB2-F01: creation worker recovery after transient SQLite failures.

Each test injects ``sqlite3.OperationalError`` at one exact persistence boundary
and asserts the job never becomes a duplicate-POST or permanently stuck row.
"""
import asyncio
import sqlite3
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest
from telegram.error import TelegramError

import bot.outbox as outbox_module
from bot.db import Database
from bot.outbox import (
    CREATION_CLAIM_STALE_SECONDS,
    CREATION_STARTING_STALE_SECONDS,
    MAX_CREATION_ATTEMPTS,
    CreationWorker,
    _creation_job_is_stale,
    creation_recover,
    now_iso,
)


class Bot:
    def __init__(self):
        self.sent = []

    async def send_message(self, chat_id=None, text=None, **kwargs):
        self.sent.append(text)


class CreationClient:
    def __init__(self, task_id="task-1", conv="conv-1"):
        self._task_id = task_id
        self._conv = conv
        self.start_calls = 0
        self.poll_calls = 0

    async def start_conversation(self, text, repo, branch=None):
        self.start_calls += 1
        return self._task_id

    async def wait_for_start(self, task_id, timeout=180.0, interval=3.0):
        self.poll_calls += 1
        return self._conv


def make_db(tmp_path):
    return Database(str(tmp_path / "t.sqlite3"))


def add_job(db, chat_id=99, repo="o/r", text="برومت"):
    return db.add_creation_job(chat_id, repo, text, "2026-01-01T00:00:00+00:00")


def make_worker(db, client=None, bot=None):
    return CreationWorker(
        client or CreationClient(), db, bot or Bot(), "https://app.all-hands.dev"
    )


def app_for(db, bot=None):
    return SimpleNamespace(bot_data={"db": db}, bot=bot or Bot())


def _fail_once(original, exc):
    calls = {"n": 0}

    def flaky(*args, **kwargs):
        calls["n"] += 1
        if calls["n"] == 1:
            raise exc
        return original(*args, **kwargs)

    return flaky, calls


# --------------------------------------------------------------------------- claim
def test_claim_starting_db_failure_returns_pending_then_retries(tmp_path, monkeypatch):
    """Pre-POST failure: claimed is safely returned to pending, then one retry."""
    db = make_db(tmp_path)
    jid = add_job(db)
    client = CreationClient()
    worker = make_worker(db, client)
    flaky, calls = _fail_once(
        db.claim_creation_starting, sqlite3.OperationalError("database is locked")
    )
    monkeypatch.setattr(db, "claim_creation_starting", flaky)

    asyncio.run(worker._tick())

    job = db.get_creation_job(jid)
    assert job.status == "pending"
    assert client.start_calls == 0  # no POST before the failed CAS
    assert calls["n"] == 1

    asyncio.run(worker._tick())

    job = db.get_creation_job(jid)
    assert job.status == "done"
    assert client.start_calls == 1  # bounded retry succeeds once
    assert calls["n"] == 2


def test_claim_starting_recovery_cas_does_not_clobber_newer_state(tmp_path, monkeypatch):
    """The recovery write is CAS-only; a concurrent discard must win."""
    db = make_db(tmp_path)
    jid = add_job(db)
    client = CreationClient()
    worker = make_worker(db, client)

    def fail_and_discard(*args, **kwargs):
        db.set_creation_status(jid, "discarded", "t", "user discarded")
        raise sqlite3.OperationalError("database is locked")

    monkeypatch.setattr(db, "claim_creation_starting", fail_and_discard)

    asyncio.run(worker._tick())

    assert db.get_creation_job(jid).status == "discarded"
    assert client.start_calls == 0

    asyncio.run(worker._tick())
    assert client.start_calls == 0  # no resurrection/no POST


# ---------------------------------------------------------------------- post/POST
def test_set_starting_db_failure_after_post_is_unknown_and_never_reposted(
    tmp_path, monkeypatch
):
    """Post-POST failure: task_id was not persisted, so the POST must not repeat."""
    db = make_db(tmp_path)
    jid = add_job(db)
    client = CreationClient()
    bot = Bot()
    worker = make_worker(db, client, bot)
    flaky, calls = _fail_once(
        db.set_creation_starting, sqlite3.OperationalError("database is locked")
    )
    monkeypatch.setattr(db, "set_creation_starting", flaky)

    asyncio.run(worker._tick())

    job = db.get_creation_job(jid)
    assert job.status == "unknown"
    assert job.task_id == "task-1"  # remote task_id preserved as evidence
    assert client.start_calls == 1
    assert calls["n"] == 1
    assert bot.sent  # explicit uncertainty notice

    asyncio.run(worker._tick())
    asyncio.run(creation_recover(app_for(db, bot)))
    asyncio.run(worker._tick())

    assert db.get_creation_job(jid).status == "unknown"
    assert client.start_calls == 1  # never blindly repeated


# ------------------------------------------------------------------------- finish
def test_complete_done_db_failure_returns_pending_and_retries_poll_only(
    tmp_path, monkeypatch
):
    """Completion failure: remote creation succeeded; retry must poll, not POST."""
    db = make_db(tmp_path)
    jid = add_job(db)
    client = CreationClient()
    worker = make_worker(db, client)
    flaky, calls = _fail_once(
        db.complete_creation_done, sqlite3.OperationalError("database is locked")
    )
    monkeypatch.setattr(db, "complete_creation_done", flaky)

    asyncio.run(worker._tick())

    job = db.get_creation_job(jid)
    assert job.status == "pending"  # not failed; remote creation succeeded
    assert job.task_id == "task-1"
    assert client.start_calls == 1
    assert client.poll_calls == 1
    assert calls["n"] == 1

    asyncio.run(worker._tick())

    job = db.get_creation_job(jid)
    assert job.status == "done"
    assert client.start_calls == 1  # no duplicate POST
    assert client.poll_calls == 2  # resumed via the persisted task_id


def test_complete_done_failure_with_failed_recovery_cas_recovers_after_restart(
    tmp_path, monkeypatch
):
    """If the recovery CAS also fails, restart recovery must still avoid a POST."""
    db = make_db(tmp_path)
    jid = add_job(db)
    client = CreationClient()
    worker = make_worker(db, client)
    complete_flaky, complete_calls = _fail_once(
        db.complete_creation_done, sqlite3.OperationalError("database is locked")
    )
    cas_flaky, cas_calls = _fail_once(
        db.set_creation_status_if_in, sqlite3.OperationalError("database is locked")
    )
    monkeypatch.setattr(db, "complete_creation_done", complete_flaky)
    monkeypatch.setattr(db, "set_creation_status_if_in", cas_flaky)

    asyncio.run(worker._tick())

    job = db.get_creation_job(jid)
    assert job.status == "starting"  # preserved, not failed
    assert job.task_id == "task-1"
    assert client.start_calls == 1
    assert complete_calls["n"] == 1
    assert cas_calls["n"] == 1

    # Simulate a process restart; startup recovery returns it to poll-only pending.
    asyncio.run(creation_recover(app_for(db)))
    assert db.get_creation_job(jid).status == "pending"

    asyncio.run(worker._tick())

    job = db.get_creation_job(jid)
    assert job.status == "done"
    assert client.start_calls == 1  # no duplicate POST
    assert client.poll_calls == 2


# --------------------------------------------------------------- stale ownership
def test_stale_claimed_job_is_recovered_without_duplicate_post(tmp_path):
    """A claimed row stranded before the POST is reclaimed on an idle worker tick."""
    db = make_db(tmp_path)
    jid = add_job(db)
    assert db.claim_creation_job("t") is not None
    db._conn.execute(
        "UPDATE creation_jobs SET updated_at=? WHERE id=?",
        ("2000-01-01T00:00:00+00:00", jid),
    )
    db._conn.commit()
    client = CreationClient()
    worker = make_worker(db, client)

    asyncio.run(worker._tick())

    job = db.get_creation_job(jid)
    assert job.status == "done"
    assert client.start_calls == 1


def test_stale_starting_without_task_id_becomes_unknown_without_post(tmp_path):
    """A stale starting row without task_id is ambiguous and must never be POSTed."""
    db = make_db(tmp_path)
    jid = add_job(db)
    db.set_creation_starting(jid, "t")
    db._conn.execute(
        "UPDATE creation_jobs SET updated_at=? WHERE id=?",
        ("2000-01-01T00:00:00+00:00", jid),
    )
    db._conn.commit()
    client = CreationClient()
    worker = make_worker(db, client)

    asyncio.run(worker._tick())

    job = db.get_creation_job(jid)
    assert job.status == "unknown"
    assert client.start_calls == 0


def test_stale_starting_with_task_id_polls_without_post(tmp_path):
    """A stale starting row with task_id is safe to resume as poll-only."""
    db = make_db(tmp_path)
    jid = add_job(db)
    db.set_creation_starting(jid, "t", task_id="task-1")
    db._conn.execute(
        "UPDATE creation_jobs SET updated_at=? WHERE id=?",
        ("2000-01-01T00:00:00+00:00", jid),
    )
    db._conn.commit()
    client = CreationClient(conv="conv-9")
    worker = make_worker(db, client)

    asyncio.run(worker._tick())

    job = db.get_creation_job(jid)
    assert job.status == "done"
    assert job.conversation_id == "conv-9"
    assert client.start_calls == 0  # task_id existed: never re-POST
    assert client.poll_calls == 1


def test_fresh_claimed_job_is_not_stolen_by_idle_recovery(tmp_path):
    """The stale threshold must not reset a claim that may still be active."""
    db = make_db(tmp_path)
    jid = add_job(db)
    assert db.claim_creation_job(now_iso()) is not None
    client = CreationClient()
    worker = make_worker(db, client)

    asyncio.run(worker._tick())

    assert db.get_creation_job(jid).status == "claimed"
    assert client.start_calls == 0


# ---------------------------------------------------------------- F01-REV-01
def test_repeated_pre_post_db_failures_increment_attempts_and_backoff(tmp_path, monkeypatch):
    """Each pre-POST DB failure counts as one attempt and drives bounded backoff."""
    db = make_db(tmp_path)
    jid = add_job(db)
    client = CreationClient()
    worker = make_worker(db, client)

    def always_locked(*args, **kwargs):
        raise sqlite3.OperationalError("database is locked")

    monkeypatch.setattr(db, "claim_creation_starting", always_locked)
    for attempt in range(1, 4):
        asyncio.run(worker._tick())
        job = db.get_creation_job(jid)
        assert job.status == "pending"
        assert job.attempts == attempt
        assert worker._consecutive_failures == attempt
        assert client.start_calls == 0

    assert worker._next_delay() <= worker._max_idle


# ---------------------------------------------------------------- F01-REV-02
class FailingBot(Bot):
    def __init__(self):
        super().__init__()
        self.calls = 0

    async def send_message(self, chat_id=None, text=None, **kwargs):
        self.calls += 1
        raise TelegramError("telegram down")


def _make_stale_starting_without_task(db, monkeypatch, *, deleted=False):
    jid = add_job(db)
    db.set_creation_starting(jid, "t")
    db._conn.execute(
        "UPDATE creation_jobs SET updated_at=? WHERE id=?",
        ("2000-01-01T00:00:00+00:00", jid),
    )
    db._conn.commit()
    if deleted:
        monkeypatch.setattr(db, "is_deleted", lambda _cid: True)
    return jid


def test_runtime_stale_unknown_notifies_once_and_retry_does_not_duplicate(tmp_path, monkeypatch):
    db = make_db(tmp_path)
    jid = _make_stale_starting_without_task(db, monkeypatch)
    bot = Bot()
    client = CreationClient()
    worker = make_worker(db, client, bot)

    asyncio.run(worker._tick())

    assert db.get_creation_job(jid).status == "unknown"
    assert client.start_calls == 0
    assert len(bot.sent) == 1  # owner notified on runtime recovery

    asyncio.run(worker._tick())
    assert len(bot.sent) == 1  # retry/recovery does not duplicate notice


def test_runtime_stale_unknown_notification_failure_does_not_stick_or_repeat(tmp_path, monkeypatch):
    db = make_db(tmp_path)
    jid = _make_stale_starting_without_task(db, monkeypatch)
    bot = FailingBot()
    worker = make_worker(db, CreationClient(), bot)

    asyncio.run(worker._tick())  # must not raise on Telegram failure
    assert db.get_creation_job(jid).status == "unknown"
    assert bot.calls == 1

    asyncio.run(worker._tick())
    assert bot.calls == 1  # no retry loop on a terminal unknown row


def test_runtime_stale_unknown_notification_suppressed_for_deleted(tmp_path, monkeypatch):
    db = make_db(tmp_path)
    jid = _make_stale_starting_without_task(db, monkeypatch, deleted=True)
    bot = Bot()
    worker = make_worker(db, CreationClient(), bot)

    asyncio.run(worker._tick())

    assert db.get_creation_job(jid).status == "unknown"
    assert bot.sent == []  # deletion witness suppresses notification


def test_runtime_stale_claimed_does_not_overwrite_concurrent_discard(tmp_path, monkeypatch):
    db = make_db(tmp_path)
    jid = add_job(db)
    db.claim_creation_job("t")
    db._conn.execute(
        "UPDATE creation_jobs SET updated_at=? WHERE id=?",
        ("2000-01-01T00:00:00+00:00", jid),
    )
    db._conn.commit()
    original_list = db.list_creation_jobs_by_status
    raced = {"done": False}

    def list_then_discard(status):
        rows = original_list(status)
        if status == "claimed" and not raced["done"]:
            raced["done"] = True
            db.discard_creation_job(jid, "t", "cancelled")
        return rows

    monkeypatch.setattr(db, "list_creation_jobs_by_status", list_then_discard)
    client = CreationClient()
    bot = Bot()
    worker = make_worker(db, client, bot)
    asyncio.run(worker._tick())

    assert db.get_creation_job(jid).status == "discarded"  # newer cancel wins
    assert client.start_calls == 0
    assert bot.sent == []


# ---------------------------------------------------------------- F01-REV-04
def test_startup_recovery_cas_does_not_overwrite_concurrent_discard(tmp_path, monkeypatch):
    """Regression for the reported discarded -> pending startup overwrite."""
    db = make_db(tmp_path)
    jid = add_job(db)
    db.claim_creation_job("t")
    original_list = db.list_creation_jobs_by_status
    raced = {"done": False}

    def list_then_discard(status):
        rows = original_list(status)
        if status == "claimed" and not raced["done"]:
            raced["done"] = True
            db.set_creation_status(jid, "discarded", "t", "user discarded")
        return rows

    monkeypatch.setattr(db, "list_creation_jobs_by_status", list_then_discard)
    bot = Bot()
    asyncio.run(creation_recover(app_for(db, bot)))

    assert db.get_creation_job(jid).status == "discarded"
    assert bot.sent == []


# ---------------------------------------------------------------- F01-REV-05
@pytest.mark.parametrize(
    "bad_ts", ["not-a-date", "2999-01-01T00:00:00+00:00"]
)
def test_corrupt_or_future_timestamp_starting_without_task_id_is_unknown_never_post(
    tmp_path, bad_ts
):
    db = make_db(tmp_path)
    jid = add_job(db)
    db.set_creation_starting(jid, "t")
    db._conn.execute(
        "UPDATE creation_jobs SET updated_at=? WHERE id=?", (bad_ts, jid)
    )
    db._conn.commit()
    client = CreationClient()
    bot = Bot()
    worker = make_worker(db, client, bot)

    asyncio.run(worker._tick())

    assert db.get_creation_job(jid).status == "unknown"
    assert client.start_calls == 0  # never POST-eligible from corrupt timestamp
    assert bot.sent  # manual reconciliation notice


def test_corrupt_or_future_timestamp_starting_with_task_id_polls_only(tmp_path):
    for index, bad_ts in enumerate(("not-a-date", "2999-01-01T00:00:00+00:00")):
        case_dir = tmp_path / f"case-{index}"
        case_dir.mkdir()
        db = make_db(case_dir)
        jid = add_job(db)
        db.set_creation_starting(jid, "t", task_id="task-1")
        db._conn.execute(
            "UPDATE creation_jobs SET updated_at=? WHERE id=?", (bad_ts, jid)
        )
        db._conn.commit()
        client = CreationClient(conv="conv-7")
        worker = make_worker(db, client)

        asyncio.run(worker._tick())

        job = db.get_creation_job(jid)
        assert job.status == "done"
        assert job.conversation_id == "conv-7"
        assert client.start_calls == 0  # persisted task_id means GET only
        assert client.poll_calls == 1


def test_corrupt_timestamp_claimed_job_is_recovered_pre_post_only(tmp_path):
    db = make_db(tmp_path)
    jid = add_job(db)
    db.claim_creation_job("t")
    db._conn.execute(
        "UPDATE creation_jobs SET updated_at=? WHERE id=?", ("bad", jid)
    )
    db._conn.commit()
    client = CreationClient()
    worker = make_worker(db, client)

    asyncio.run(worker._tick())

    job = db.get_creation_job(jid)
    assert job.status == "done"
    assert job.attempts == 1  # recovery counted as a retry attempt
    assert client.start_calls == 1


def test_stale_helper_normal_fresh_and_missing_timestamps():
    now = datetime(2026, 12, 18, 12, 0, tzinfo=timezone.utc)
    cutoff = now - timedelta(seconds=CREATION_CLAIM_STALE_SECONDS)
    fresh = SimpleNamespace(updated_at=(now - timedelta(seconds=1)).isoformat())
    old = SimpleNamespace(updated_at=(now - timedelta(seconds=31)).isoformat())
    future = SimpleNamespace(updated_at=(now + timedelta(seconds=10)).isoformat())
    invalid = SimpleNamespace(updated_at="not-a-date")
    missing = SimpleNamespace(updated_at=None)
    assert _creation_job_is_stale(fresh, cutoff, now) is False
    assert _creation_job_is_stale(old, cutoff, now) is True
    assert _creation_job_is_stale(future, cutoff, now) is True
    assert _creation_job_is_stale(invalid, cutoff, now) is True
    assert _creation_job_is_stale(missing, cutoff, now) is True
    assert CREATION_STARTING_STALE_SECONDS > 180.0


# ---------------------------------------------------------------- F01-REV-06
def test_successful_completion_clears_previous_error_after_db_failure(tmp_path, monkeypatch):
    db = make_db(tmp_path)
    jid = add_job(db)
    client = CreationClient()
    worker = make_worker(db, client)
    flaky, _ = _fail_once(
        db.complete_creation_done, sqlite3.OperationalError("database is locked")
    )
    monkeypatch.setattr(db, "complete_creation_done", flaky)

    asyncio.run(worker._tick())
    assert db.get_creation_job(jid).status == "pending"
    assert db.get_creation_job(jid).error

    asyncio.run(worker._tick())
    job = db.get_creation_job(jid)
    assert job.status == "done"
    assert job.error is None  # no misleading stale error on successful completion
    assert client.start_calls == 1


# ---------------------------------------------------------------- F01-REV-07
def test_stale_recovery_runs_while_pending_queue_is_non_empty(tmp_path):
    db = make_db(tmp_path)
    stale = add_job(db)
    db.set_creation_starting(stale, "t")
    db._conn.execute(
        "UPDATE creation_jobs SET updated_at=? WHERE id=?",
        ("2000-01-01T00:00:00+00:00", stale),
    )
    db._conn.commit()
    pending = add_job(db)
    client = CreationClient()
    bot = Bot()
    worker = make_worker(db, client, bot)

    asyncio.run(worker._tick())

    assert db.get_creation_job(stale).status == "unknown"
    assert db.get_creation_job(pending).status == "done"
    assert client.start_calls == 1  # only the pending job POSTed; stale row never
    assert sum("مش قادرين نتأكد" in text for text in bot.sent) == 1
    assert sum("بدأ الشات" in text for text in bot.sent) == 1


def test_stale_recovery_repeats_per_interval_with_continuous_pending(tmp_path, monkeypatch):
    monkeypatch.setattr(outbox_module, "CREATION_STALE_SCAN_INTERVAL_SECONDS", 0.0)
    db = make_db(tmp_path)
    stale_ids = []
    for index in range(2):
        stale = add_job(db)
        db.set_creation_starting(stale, "t")
        db._conn.execute(
            "UPDATE creation_jobs SET updated_at=? WHERE id=?",
            ("2000-01-01T00:00:00+00:00", stale),
        )
        db._conn.commit()
        stale_ids.append(stale)
        add_job(db)  # keep at least one pending job in the queue
    client = CreationClient()
    bot = Bot()
    worker = make_worker(db, client, bot)

    asyncio.run(worker._tick())
    asyncio.run(worker._tick())

    for stale in stale_ids:
        assert db.get_creation_job(stale).status == "unknown"
    assert client.start_calls == 2  # only the two pending jobs POSTed
    assert sum("مش قادرين نتأكد" in text for text in bot.sent) == 2


# ---------------------------------------------------------------- F01-REV-08
def test_conditional_post_post_write_does_not_overwrite_newer_state(tmp_path):
    db = make_db(tmp_path)
    jid = add_job(db)

    class RacingClient(CreationClient):
        async def start_conversation(self, text, repo, branch=None):
            db.set_creation_status(jid, "unknown", "t", "concurrent stale recovery")
            return await super().start_conversation(text, repo, branch)

    client = RacingClient()
    worker = make_worker(db, client)
    asyncio.run(worker._tick())

    job = db.get_creation_job(jid)
    assert job.status == "unknown"  # newer state preserved
    assert job.task_id == "task-1"  # remote evidence preserved
    assert client.start_calls == 1

    asyncio.run(worker._tick())
    assert client.start_calls == 1  # never a second POST


def test_conditional_post_post_write_preserves_terminal_discarded_state(tmp_path):
    db = make_db(tmp_path)
    jid = add_job(db)

    class RacingClient(CreationClient):
        async def start_conversation(self, text, repo, branch=None):
            db.set_creation_status(jid, "discarded", "t", "concurrent terminal")
            return await super().start_conversation(text, repo, branch)

    client = RacingClient()
    worker = make_worker(db, client)
    asyncio.run(worker._tick())

    job = db.get_creation_job(jid)
    assert job.status == "discarded"
    assert job.task_id == "task-1"
    assert client.start_calls == 1


def test_set_creation_starting_conditional_only_updates_matching_status(tmp_path):
    db = make_db(tmp_path)
    jid = add_job(db)
    db.set_creation_status(jid, "unknown", "t", "terminal")
    assert db.set_creation_starting(
        jid, "t2", task_id="task-9", allowed_statuses={"starting"}
    ) is False
    job = db.get_creation_job(jid)
    assert job.status == "unknown"
    assert job.task_id is None

    assert db.record_creation_task_id(jid, "task-9") is True
    job = db.get_creation_job(jid)
    assert job.status == "unknown"
    assert job.task_id == "task-9"


# ===========================================================================
# OHB2-F01-RETRY-CAP: MAX_CREATION_ATTEMPTS counts pre-POST recovery only.
# ===========================================================================
def _set_attempts(db, jid, value):
    db._conn.execute("UPDATE creation_jobs SET attempts=? WHERE id=?", (value, jid))
    db._conn.commit()


def _lock_claim_starting(monkeypatch, db):
    def always_locked(*args, **kwargs):
        raise sqlite3.OperationalError("database is locked")

    monkeypatch.setattr(db, "claim_creation_starting", always_locked)


def _claimed_with_task_id(db, jid, task_id="task-A"):
    """Build the real poll-resume shape: starting(+task_id) -> pending -> claimed."""
    db.set_creation_starting(jid, "t", task_id=task_id)
    assert db.set_creation_status_if_in(jid, "pending", "t", {"starting"}, "resume poll")
    claimed = db.claim_creation_job("t")
    assert claimed is not None and claimed.id == jid
    return claimed


# ------------------------------------------------------------------ T1 / T2
def test_t1_ten_pre_post_failures_fail_job_with_one_notice_and_no_post(tmp_path, monkeypatch):
    db = make_db(tmp_path)
    jid = add_job(db)
    client = CreationClient()
    bot = Bot()
    worker = make_worker(db, client, bot)
    _lock_claim_starting(monkeypatch, db)

    for attempt in range(1, MAX_CREATION_ATTEMPTS):
        asyncio.run(worker._tick())
        job = db.get_creation_job(jid)
        assert job.status == "pending"
        assert job.attempts == attempt
        assert bot.sent == []

    asyncio.run(worker._tick())  # the tenth attempt reaches the cap

    job = db.get_creation_job(jid)
    assert job.status == "failed"
    assert job.attempts == MAX_CREATION_ATTEMPTS
    assert client.start_calls == 0
    assert len(bot.sent) == 1
    assert f"creation:{jid}" in bot.sent[0]
    assert "استنفد" in (job.error or "")


def test_t2_failed_row_is_stable_and_never_reposts_or_renotifies(tmp_path, monkeypatch):
    db = make_db(tmp_path)
    jid = add_job(db)
    client = CreationClient()
    bot = Bot()
    worker = make_worker(db, client, bot)
    _lock_claim_starting(monkeypatch, db)
    for _ in range(MAX_CREATION_ATTEMPTS):
        asyncio.run(worker._tick())
    assert db.get_creation_job(jid).status == "failed"
    assert len(bot.sent) == 1

    for _ in range(3):
        asyncio.run(worker._tick())
    asyncio.run(creation_recover(app_for(db, bot)))

    job = db.get_creation_job(jid)
    assert job.status == "failed"
    assert job.attempts == MAX_CREATION_ATTEMPTS
    assert client.start_calls == 0
    assert len(bot.sent) == 1  # no duplicate notification


# ------------------------------------------------------------------------ T3
def test_t3_runtime_stale_recovery_enforces_the_cap(tmp_path):
    db = make_db(tmp_path)
    jid = add_job(db)
    db.claim_creation_job("t")
    _set_attempts(db, jid, MAX_CREATION_ATTEMPTS - 1)
    db._conn.execute(
        "UPDATE creation_jobs SET updated_at=? WHERE id=?",
        ("2000-01-01T00:00:00+00:00", jid),
    )
    db._conn.commit()
    client = CreationClient()
    bot = Bot()
    worker = make_worker(db, client, bot)

    asyncio.run(worker._tick())

    job = db.get_creation_job(jid)
    assert job.status == "failed"
    assert job.attempts == MAX_CREATION_ATTEMPTS
    assert client.start_calls == 0
    assert len(bot.sent) == 1
    assert f"creation:{jid}" in bot.sent[0]


def test_t3b_runtime_stale_recovery_below_cap_returns_pending(tmp_path):
    db = make_db(tmp_path)
    jid = add_job(db)
    db.claim_creation_job("t")
    _set_attempts(db, jid, MAX_CREATION_ATTEMPTS - 2)
    db._conn.execute(
        "UPDATE creation_jobs SET updated_at=? WHERE id=?",
        ("2000-01-01T00:00:00+00:00", jid),
    )
    db._conn.commit()
    bot = Bot()
    client = CreationClient()
    worker = make_worker(db, client, bot)

    asyncio.run(worker._tick())

    job = db.get_creation_job(jid)
    assert job.attempts == MAX_CREATION_ATTEMPTS - 1
    assert job.status in {"pending", "claimed", "done"}
    assert client.start_calls <= 1
    assert bot.sent == [] or all("استنفد" not in text for text in bot.sent)


# ------------------------------------------------------------------------ T4
def test_t4_startup_recovery_enforces_the_cap_and_notifies_once(tmp_path):
    db = make_db(tmp_path)
    jid = add_job(db)
    db.claim_creation_job("t")
    _set_attempts(db, jid, MAX_CREATION_ATTEMPTS - 1)
    bot = Bot()

    asyncio.run(creation_recover(app_for(db, bot)))

    job = db.get_creation_job(jid)
    assert job.status == "failed"
    assert job.attempts == MAX_CREATION_ATTEMPTS
    assert len(bot.sent) == 1
    assert f"creation:{jid}" in bot.sent[0]

    # idempotent: a second startup pass neither re-notifies nor changes the row
    asyncio.run(creation_recover(app_for(db, bot)))
    assert len(bot.sent) == 1
    assert db.get_creation_job(jid).attempts == MAX_CREATION_ATTEMPTS


def test_t4b_startup_recovery_increments_attempts_below_cap(tmp_path):
    db = make_db(tmp_path)
    jid = add_job(db)
    db.claim_creation_job("t")
    bot = Bot()

    asyncio.run(creation_recover(app_for(db, bot)))

    job = db.get_creation_job(jid)
    assert job.status == "pending"
    assert job.attempts == 1  # startup recovery counts as one pre-POST attempt
    assert bot.sent == []


# ------------------------------------------------------------------------ T5
def test_t5_starting_rows_are_never_subject_to_the_cap(tmp_path):
    db = make_db(tmp_path)
    jid = add_job(db)
    db.set_creation_starting(jid, "t")
    _set_attempts(db, jid, 99)
    db._conn.execute(
        "UPDATE creation_jobs SET updated_at=? WHERE id=?",
        ("2000-01-01T00:00:00+00:00", jid),
    )
    db._conn.commit()
    client = CreationClient()
    bot = Bot()
    worker = make_worker(db, client, bot)

    asyncio.run(worker._tick())
    asyncio.run(creation_recover(app_for(db, bot)))

    job = db.get_creation_job(jid)
    assert job.status == "unknown"  # ambiguous, not exhausted
    assert job.attempts == 99  # the cap never touches starting rows
    assert client.start_calls == 0


# ------------------------------------------------------------------------ T6
def test_t6_claimed_with_task_id_resumes_polling_without_counting(tmp_path):
    db = make_db(tmp_path)
    jid = add_job(db)
    _claimed_with_task_id(db, jid)
    db._conn.execute(
        "UPDATE creation_jobs SET updated_at=? WHERE id=?",
        ("2000-01-01T00:00:00+00:00", jid),
    )
    db._conn.commit()
    client = CreationClient(conv="conv-77")
    bot = Bot()
    worker = make_worker(db, client, bot)

    asyncio.run(worker._tick())

    job = db.get_creation_job(jid)
    assert job.status == "done"
    assert job.conversation_id == "conv-77"
    assert job.attempts == 0  # a persisted task_id never counts as an attempt
    assert client.start_calls == 0  # GET only, never a second POST
    assert client.poll_calls == 1
    assert not any("تعذّر بدء الشات" in text for text in bot.sent)


# ------------------------------------------------------------------------ T7
def test_t7_unknown_with_task_id_never_becomes_post_eligible(tmp_path):
    db = make_db(tmp_path)
    jid = add_job(db)
    db.set_creation_starting(jid, "t", task_id="task-9")
    db.set_creation_status(jid, "unknown", "t", "ambiguous outcome")
    client = CreationClient()
    bot = Bot()
    worker = make_worker(db, client, bot)

    for _ in range(3):
        asyncio.run(worker._tick())
    asyncio.run(creation_recover(app_for(db, bot)))
    asyncio.run(worker._tick())

    job = db.get_creation_job(jid)
    assert job.status == "unknown"
    assert job.attempts == 0
    assert client.start_calls == 0
    assert db.requeue_failed_creation_job(jid, "t", "manual") is False


# ----------------------------------------------------------------------- T10
def test_t10_telegram_failure_at_exhaustion_does_not_escape_or_repeat(tmp_path, monkeypatch):
    db = make_db(tmp_path)
    jid = add_job(db)
    client = CreationClient()
    bot = FailingBot()
    worker = make_worker(db, client, bot)
    _lock_claim_starting(monkeypatch, db)

    for _ in range(MAX_CREATION_ATTEMPTS):
        asyncio.run(worker._tick())  # must not raise

    assert db.get_creation_job(jid).status == "failed"
    assert bot.calls == 1

    for _ in range(2):
        asyncio.run(worker._tick())
    assert bot.calls == 1  # no retry loop on a terminal row


# ----------------------------------------------------------------------- T11
def test_t11_deletion_tombstone_suppresses_exhaustion_notice(tmp_path, monkeypatch):
    db = make_db(tmp_path)
    jid = add_job(db)
    monkeypatch.setattr(db, "is_deleted", lambda _cid: True)
    bot = Bot()
    worker = make_worker(db, CreationClient(), bot)
    _lock_claim_starting(monkeypatch, db)

    for _ in range(MAX_CREATION_ATTEMPTS):
        asyncio.run(worker._tick())

    assert db.get_creation_job(jid).status == "failed"
    assert bot.sent == []


def test_t11b_deletion_tombstone_suppresses_startup_exhaustion_notice(tmp_path, monkeypatch):
    db = make_db(tmp_path)
    jid = add_job(db)
    db.claim_creation_job("t")
    _set_attempts(db, jid, MAX_CREATION_ATTEMPTS - 1)
    monkeypatch.setattr(db, "is_deleted", lambda _cid: True)
    bot = Bot()

    asyncio.run(creation_recover(app_for(db, bot)))

    assert db.get_creation_job(jid).status == "failed"
    assert bot.sent == []


# ----------------------------------------------------------------------- T12
def test_t12_concurrent_workers_emit_exactly_one_exhaustion_notice(tmp_path):
    db = make_db(tmp_path)
    jid = add_job(db)
    db.claim_creation_job("t")
    _set_attempts(db, jid, MAX_CREATION_ATTEMPTS - 1)
    db._conn.execute(
        "UPDATE creation_jobs SET updated_at=? WHERE id=?",
        ("2000-01-01T00:00:00+00:00", jid),
    )
    db._conn.commit()
    bot1, bot2 = Bot(), Bot()
    w1 = make_worker(db, CreationClient(), bot1)
    w2 = make_worker(db, CreationClient(), bot2)

    async def run_both():
        await asyncio.gather(w1._tick(), w2._tick())

    asyncio.run(run_both())

    job = db.get_creation_job(jid)
    assert job.status == "failed"
    assert job.attempts == MAX_CREATION_ATTEMPTS  # counted exactly once
    assert len(bot1.sent) + len(bot2.sent) == 1


# ----------------------------------------------------------------------- T13
def test_t13_failed_is_not_retry_pending_and_resets_backoff(tmp_path, monkeypatch):
    db = make_db(tmp_path)
    jid = add_job(db)
    client = CreationClient()
    worker = make_worker(db, client, Bot())
    _lock_claim_starting(monkeypatch, db)

    for _ in range(MAX_CREATION_ATTEMPTS - 1):
        asyncio.run(worker._tick())
    assert worker._consecutive_failures == MAX_CREATION_ATTEMPTS - 1

    asyncio.run(worker._tick())  # exhaustion tick

    job = db.get_creation_job(jid)
    assert job.status == "failed"
    assert worker._is_retry_pending(job) is False
    assert worker._consecutive_failures == 0
    assert worker._next_delay() == worker._poll_interval


# ------------------------------------------------- db-level transition unit tests
def test_retry_transition_requires_claimed_and_no_task_id(tmp_path):
    db = make_db(tmp_path)
    jid = add_job(db)
    # pending is not eligible
    assert db.retry_or_fail_creation_pre_post(jid, "t", 10, "x") == "skipped"
    assert db.get_creation_job(jid).attempts == 0
    # claimed with a task_id is not eligible (POST already happened)
    db.set_creation_starting(jid, "t", task_id="task-A")
    db.set_creation_status_if_in(jid, "pending", "t", {"starting"}, "resume")
    db.claim_creation_job("t")
    assert db.retry_or_fail_creation_pre_post(jid, "t", 10, "x") == "skipped"
    job = db.get_creation_job(jid)
    assert job.attempts == 0 and job.status == "claimed" and job.task_id == "task-A"
    # a non-positive cap is never applied
    assert db.retry_or_fail_creation_pre_post(jid, "t", 0, "x") == "skipped"


def test_retry_transition_is_atomic_and_never_exposes_intermediate_pending(tmp_path):
    db = make_db(tmp_path)
    jid = add_job(db)
    db.claim_creation_job("t")
    _set_attempts(db, jid, MAX_CREATION_ATTEMPTS - 1)

    assert db.retry_or_fail_creation_pre_post(
        jid, "t2", MAX_CREATION_ATTEMPTS, "locked"
    ) == "failed"

    job = db.get_creation_job(jid)
    assert job.status == "failed"
    assert job.attempts == MAX_CREATION_ATTEMPTS
    assert "استنفد" in (job.error or "")
    # the cap is reached once: the row is no longer eligible for a retry
    assert db.retry_or_fail_creation_pre_post(
        jid, "t3", MAX_CREATION_ATTEMPTS, "locked"
    ) == "skipped"
    assert db.get_creation_job(jid).attempts == MAX_CREATION_ATTEMPTS


def test_requeue_failed_creation_job_db_guards(tmp_path):
    db = make_db(tmp_path)
    jid = add_job(db)
    db.set_creation_status_if_in(jid, "failed", "t", {"pending"}, "exhausted")

    assert db.requeue_failed_creation_job(jid, "t2", "manual") is True
    job = db.get_creation_job(jid)
    assert job.status == "pending" and job.attempts == 0 and job.error == "manual"

    # not failed any more -> refused
    assert db.requeue_failed_creation_job(jid, "t3", "manual") is False

    # failed but with a task_id -> refused
    jid2 = add_job(db)
    db.set_creation_starting(jid2, "t", task_id="task-Z")
    db.set_creation_status(jid2, "failed", "t", "exhausted")
    assert db.requeue_failed_creation_job(jid2, "t4", "manual") is False
    assert db.get_creation_job(jid2).status == "failed"

    # unknown -> refused (never POST-eligible again)
    jid3 = add_job(db)
    db.set_creation_status(jid3, "unknown", "t", "ambiguous")
    assert db.requeue_failed_creation_job(jid3, "t5", "manual") is False
    assert db.get_creation_job(jid3).status == "unknown"
