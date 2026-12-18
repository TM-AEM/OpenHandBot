"""OHB2-F01: creation worker recovery after transient SQLite failures.

Each test injects ``sqlite3.OperationalError`` at one exact persistence boundary
and asserts the job never becomes a duplicate-POST or permanently stuck row.
"""
import asyncio
import sqlite3
from types import SimpleNamespace

from bot.db import Database
from bot.outbox import CreationWorker, creation_recover, now_iso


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
    assert job.task_id is None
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
