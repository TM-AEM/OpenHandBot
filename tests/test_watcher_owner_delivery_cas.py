"""F1-F4 regressions: owner-delivery must not cross a watch lifecycle boundary."""
from __future__ import annotations

import asyncio
import sqlite3
import threading

import pytest

from bot.db import Database, NotifierReconcileOutcome
from bot.notifier import Notifier
from bot.watcher import MISSING_LIMIT, Watcher

CID = "c1"


class _Bot:
    def __init__(self, on_send=None):
        self.sent: list[str] = []
        self._on_send = on_send

    async def send_message(self, chat_id=None, text=None, parse_mode=None, **kw):
        self.sent.append(text or "")
        if self._on_send is not None:
            self._on_send()

    async def send_document(self, chat_id=None, document=None, **kw):
        self.sent.append("DOC")


class _Client:
    async def get_last_reply(self, conversation_id):
        return "تم"


def _wire(watcher: Watcher, notifier: Notifier) -> None:
    """نفس ربط الإنتاج: الـhook بياخد الهوية ويطبّق الـCAS عند كتابة القاعدة."""
    watcher.set_owner_delivery(
        lambda cid, status, now, expected_watch_seq, expected_generation,
        expected_transition_seq=None: (
            notifier.record_notification_sent_if_current(
                cid, status, now, expected_watch_seq, expected_generation,
                expected_transition_seq,
            )
        )
    )


def _pending_event(
    db: Database,
    seq: int,
    *,
    event_key: str = "evt",
    origin_watch_seq: str | None = None,
    origin_watch_generation: int | None = 0,
) -> object:
    event_id = db.add_inbox_event(
        CID, "عنوان", "terminal", "نص", "t",
        event_key=event_key, chat_id=1,
        transition_status="finished", transition_seq=seq,
        origin_watch_seq=origin_watch_seq,
        origin_watch_generation=origin_watch_generation,
    )
    assert event_id is not None
    item = db.find_inbox_by_event_key(event_key)
    assert item is not None
    return item


# ---------------------------------------------------------------- F1
def test_current_lifecycle_records_owner_delivery(tmp_path):
    db = Database(str(tmp_path / "f1.sqlite3"))
    db.add_watched(CID, "chat", chat_id=1)
    w = db.get_watched(CID)
    assert w is not None
    watcher = Watcher(_Client(), db, _Bot(), chat_id=1)
    _wire(watcher, Notifier(_Client(), db, _Bot(), chat_id=1))

    assert watcher._persist_delivery(w, "finished") is True
    assert db.get_notification_state(CID).notified_status == "finished"


def test_lifecycle_change_after_precheck_is_rejected(tmp_path):
    db = Database(str(tmp_path / "f1.sqlite3"))
    db.add_watched(CID, "chat", chat_id=1)
    w = db.get_watched(CID)
    assert w is not None
    old_generation = w.generation

    notifier = Notifier(_Client(), db, _Bot(), chat_id=1)

    def owner_hook(cid, status, now, expected_watch_seq, expected_generation):
        # التغيّر يحدث بعد ما المراقب التقط الهوية وقبل كتابة القاعدة.
        db.add_watched(cid, "chat", chat_id=1, new_lifecycle=False)
        return notifier.record_notification_sent_if_current(
            cid, status, now, expected_watch_seq, expected_generation
        )

    watcher = Watcher(_Client(), db, _Bot(), chat_id=1)
    watcher.set_owner_delivery(owner_hook)

    assert watcher._persist_delivery(w, "finished") is False
    assert db.get_watch_generation(CID) > old_generation
    state = db.get_notification_state(CID)
    assert state is None or state.notified_status is None


def test_same_watch_seq_newer_generation_is_rejected(tmp_path):
    db = Database(str(tmp_path / "f1.sqlite3"))
    db.add_watched(CID, "chat", chat_id=1)
    w = db.get_watched(CID)
    assert w is not None
    old_generation = w.generation
    old_seq = w.watch_seq

    notifier = Notifier(_Client(), db, _Bot(), chat_id=1)

    def owner_hook(cid, status, now, expected_watch_seq, expected_generation):
        db.add_watched(cid, "chat", chat_id=1, new_lifecycle=False)
        return notifier.record_notification_sent_if_current(
            cid, status, now, expected_watch_seq, expected_generation
        )

    watcher = Watcher(_Client(), db, _Bot(), chat_id=1)
    watcher.set_owner_delivery(owner_hook)

    assert watcher._persist_delivery(w, "finished") is False
    current = db.get_watched(CID)
    assert current is not None
    assert current.watch_seq == old_seq
    assert current.generation > old_generation
    state = db.get_notification_state(CID)
    assert state is None or state.notified_status is None


def test_different_watch_seq_is_rejected(tmp_path):
    db = Database(str(tmp_path / "f1.sqlite3"))
    db.add_watched(CID, "chat", chat_id=1)
    w = db.get_watched(CID)
    assert w is not None
    old_seq = w.watch_seq

    notifier = Notifier(_Client(), db, _Bot(), chat_id=1)

    def owner_hook(cid, status, now, expected_watch_seq, expected_generation):
        db.add_watched(cid, "chat", chat_id=1, new_lifecycle=True)
        return notifier.record_notification_sent_if_current(
            cid, status, now, expected_watch_seq, expected_generation
        )

    watcher = Watcher(_Client(), db, _Bot(), chat_id=1)
    watcher.set_owner_delivery(owner_hook)

    assert watcher._persist_delivery(w, "finished") is False
    current = db.get_watched(CID)
    assert current is not None
    assert current.watch_seq != old_seq
    state = db.get_notification_state(CID)
    assert state is None or state.notified_status is None


def test_removed_and_recreated_lifecycle_is_rejected(tmp_path):
    db = Database(str(tmp_path / "f1.sqlite3"))
    db.add_watched(CID, "chat", chat_id=1)
    w = db.get_watched(CID)
    assert w is not None

    notifier = Notifier(_Client(), db, _Bot(), chat_id=1)

    def owner_hook(cid, status, now, expected_watch_seq, expected_generation):
        db.remove_watched(cid)
        db.add_watched(cid, "chat", chat_id=1)
        return notifier.record_notification_sent_if_current(
            cid, status, now, expected_watch_seq, expected_generation
        )

    watcher = Watcher(_Client(), db, _Bot(), chat_id=1)
    watcher.set_owner_delivery(owner_hook)

    assert watcher._persist_delivery(w, "finished") is False
    assert db.get_watched(CID) is not None
    state = db.get_notification_state(CID)
    assert state is None or state.notified_status is None


def test_stale_delivery_does_not_overwrite_new_lifecycle_state(tmp_path):
    db = Database(str(tmp_path / "f1.sqlite3"))
    db.add_watched(CID, "chat", chat_id=1)
    w = db.get_watched(CID)
    assert w is not None
    db.add_watched(CID, "chat", chat_id=1, new_lifecycle=False)
    db.upsert_notification_state(
        CID, status="running", notified_status="running", updated_at="new-lifecycle"
    )

    watcher = Watcher(_Client(), db, _Bot(), chat_id=1)
    _wire(watcher, Notifier(_Client(), db, _Bot(), chat_id=1))

    assert watcher._persist_delivery(w, "finished") is False
    state = db.get_notification_state(CID)
    assert state.notified_status == "running"
    assert state.updated_at == "new-lifecycle"


def test_generation_check_failure_rolls_back_notification_state(tmp_path):
    class _FailingDb(Database):
        def record_notification_sent(self, conversation_id, status, now, *, _commit=True):
            raise sqlite3.OperationalError("write failed")

    db = _FailingDb(str(tmp_path / "f1.sqlite3"))
    db.add_watched(CID, "chat", chat_id=1)
    w = db.get_watched(CID)
    assert w is not None

    try:
        db.record_notification_sent_if_current(
            CID, "finished", "t", w.watch_seq, w.generation
        )
    except sqlite3.OperationalError:
        pass
    else:
        raise AssertionError("expected persistence failure")

    assert db.get_notification_state(CID) is None


def test_duplicate_current_delivery_is_idempotent(tmp_path):
    db = Database(str(tmp_path / "f1.sqlite3"))
    db.add_watched(CID, "chat", chat_id=1)
    w = db.get_watched(CID)
    assert w is not None
    watcher = Watcher(_Client(), db, _Bot(), chat_id=1)
    _wire(watcher, Notifier(_Client(), db, _Bot(), chat_id=1))

    assert watcher._persist_delivery(w, "finished") is True
    assert watcher._persist_delivery(w, "finished") is True
    assert db.get_notification_state(CID).notified_status == "finished"


def test_owner_hook_receives_captured_lifecycle_identity(tmp_path):
    db = Database(str(tmp_path / "f1.sqlite3"))
    db.add_watched(CID, "chat", chat_id=1)
    w = db.get_watched(CID)
    assert w is not None
    calls: list[tuple] = []

    def owner_hook(*args):
        calls.append(args)
        return True

    watcher = Watcher(_Client(), db, _Bot(), chat_id=1)
    watcher.set_owner_delivery(owner_hook)

    assert watcher._persist_delivery(w, "finished") is True
    assert len(calls) == 1
    assert calls[0][:2] == (CID, "finished")
    assert calls[0][3:] == (w.watch_seq, w.generation)


def test_direct_persist_without_hook_uses_cas(tmp_path):
    db = Database(str(tmp_path / "f1-direct.sqlite3"))
    db.add_watched(CID, "chat", chat_id=1)
    w = db.get_watched(CID)
    assert w is not None
    watcher = Watcher(_Client(), db, _Bot(), chat_id=1)

    assert watcher._persist_delivery(w, "finished") is True
    db.add_watched(CID, "chat", chat_id=1, new_lifecycle=False)
    assert watcher._persist_delivery(w, "running") is False
    assert db.get_notification_state(CID).notified_status == "finished"


# ---------------------------------------------------------------- F2
def test_notify_success_returns_true_and_records(tmp_path):
    db = Database(str(tmp_path / "f2.sqlite3"))
    db.add_watched(CID, "chat", chat_id=1)
    w = db.get_watched(CID)
    assert w is not None
    bot = _Bot()
    watcher = Watcher(_Client(), db, bot, chat_id=1)
    _wire(watcher, Notifier(_Client(), db, _Bot(), chat_id=1))

    assert asyncio.run(
        watcher._notify(w, {"title": "chat"}, "finished", report="تم", fresh_only=True)
    ) is True
    assert len(bot.sent) == 1
    assert db.get_notification_state(CID).notified_status == "finished"


def test_notify_rejected_persistence_returns_false_but_message_was_sent(tmp_path):
    db = Database(str(tmp_path / "f2.sqlite3"))
    db.add_watched(CID, "chat", chat_id=1)
    w = db.get_watched(CID)
    assert w is not None
    bot = _Bot(on_send=lambda: db.add_watched(CID, "chat", chat_id=1, new_lifecycle=False))
    watcher = Watcher(_Client(), db, bot, chat_id=1)
    _wire(watcher, Notifier(_Client(), db, _Bot(), chat_id=1))

    assert asyncio.run(
        watcher._notify(w, {"title": "chat"}, "finished", report="تم", fresh_only=True)
    ) is False
    assert len(bot.sent) == 1  # الرسالة اتّبعت فعلًا؛ الفشل في التسجيل فقط
    assert db.get_notification_state(CID).notified_status is None


# ---------------------------------------------------------------- F3
def test_stale_deliver_does_not_send(tmp_path):
    db = Database(str(tmp_path / "f3.sqlite3"))
    db.add_watched(CID, "chat", chat_id=1)
    w = db.get_watched(CID)
    assert w is not None
    db.add_watched(CID, "chat", chat_id=1, new_lifecycle=False)
    bot = _Bot()
    watcher = Watcher(_Client(), db, bot, chat_id=1)

    assert asyncio.run(watcher._deliver(w, "قديم", kind="missing")) is False
    assert bot.sent == []
    assert db.count_inbox() == 0


def test_stale_timeout_does_not_send(tmp_path):
    db = Database(str(tmp_path / "f3.sqlite3"))
    db.add_watched(CID, "chat", chat_id=1)
    w = db.get_watched(CID)
    assert w is not None
    db.add_watched(CID, "chat", chat_id=1, new_lifecycle=False)
    bot = _Bot()
    watcher = Watcher(_Client(), db, bot, chat_id=1)

    assert asyncio.run(watcher._notify_timeout(w, {"title": "chat"}, "running")) is False
    assert bot.sent == []


def test_stale_terminal_timeout_does_not_send(tmp_path):
    db = Database(str(tmp_path / "f3.sqlite3"))
    db.add_watched(CID, "chat", chat_id=1)
    w = db.get_watched(CID)
    assert w is not None
    db.add_watched(CID, "chat", chat_id=1, new_lifecycle=False)
    bot = _Bot()
    watcher = Watcher(_Client(), db, bot, chat_id=1)

    assert asyncio.run(
        watcher._notify_terminal_timeout(w, {"title": "chat"}, "finished")
    ) is False
    assert bot.sent == []


def test_stale_missing_path_does_not_send(tmp_path):
    db = Database(str(tmp_path / "f3.sqlite3"))
    db.add_watched(CID, "chat", chat_id=1)
    w = db.get_watched(CID)
    assert w is not None
    db.add_watched(CID, "chat", chat_id=1, new_lifecycle=False)
    bot = _Bot()
    watcher = Watcher(_Client(), db, bot, chat_id=1)

    for _ in range(MISSING_LIMIT):
        asyncio.run(watcher._handle_missing(w))
    assert bot.sent == []


# ---------------------------------------------------------------- F4
def test_valid_pending_event_records_current_transition(tmp_path):
    db = Database(str(tmp_path / "f4.sqlite3"))
    seq = db.note_transition(CID, "finished", terminal=True, now="t")
    item = _pending_event(db, seq)
    bot = _Bot()
    watcher = Watcher(_Client(), db, bot, chat_id=1)
    _wire(watcher, Notifier(_Client(), db, _Bot(), chat_id=1))

    asyncio.run(watcher._deliver_pending_event(item))

    assert len(bot.sent) == 1
    assert db.list_inbox()[0].delivery_status == "delivered"
    assert db.get_notification_state(CID).notified_status == "finished"


def test_stale_pending_event_does_not_update_new_lifecycle(tmp_path):
    db = Database(str(tmp_path / "f4.sqlite3"))
    seq = db.note_transition(CID, "finished", terminal=True, now="t")
    item = _pending_event(db, seq)
    bot = _Bot(on_send=lambda: db.add_watched(CID, "chat", chat_id=1))
    watcher = Watcher(_Client(), db, bot, chat_id=1)
    _wire(watcher, Notifier(_Client(), db, _Bot(), chat_id=1))

    asyncio.run(watcher._deliver_pending_event(item))

    assert len(bot.sent) == 1
    assert db.list_inbox()[0].delivery_status == "delivered"
    assert db.get_notification_state(CID).notified_status is None


def test_stale_transition_sequence_does_not_update_state(tmp_path):
    db = Database(str(tmp_path / "f4.sqlite3"))
    old_seq = db.note_transition(CID, "finished", terminal=True, now="t")
    item = _pending_event(db, old_seq)
    db.note_transition(CID, "running", terminal=False, now="t2")
    new_seq = db.note_transition(CID, "finished", terminal=True, now="t3")
    assert new_seq != old_seq
    bot = _Bot()
    watcher = Watcher(_Client(), db, bot, chat_id=1)
    _wire(watcher, Notifier(_Client(), db, _Bot(), chat_id=1))

    asyncio.run(watcher._deliver_pending_event(item))

    assert len(bot.sent) == 1
    assert db.get_notification_state(CID).notified_status is None


def test_transition_change_before_hook_write_is_rejected(tmp_path):
    db = Database(str(tmp_path / "f4-race.sqlite3"))
    seq = db.note_transition(CID, "finished", terminal=True, now="t")
    item = _pending_event(db, seq, event_key="race-evt")
    notifier = Notifier(_Client(), db, _Bot(), chat_id=1)

    def owner_hook(cid, status, now, expected_watch_seq, expected_generation,
                   expected_transition_seq=None):
        db.note_transition(cid, "running", terminal=False, now="t2")
        db.note_transition(cid, "finished", terminal=True, now="t3")
        return notifier.record_notification_sent_if_current(
            cid, status, now, expected_watch_seq, expected_generation,
            expected_transition_seq,
        )

    bot = _Bot()
    watcher = Watcher(_Client(), db, bot, chat_id=1)
    watcher.set_owner_delivery(owner_hook)

    asyncio.run(watcher._deliver_pending_event(item))

    assert len(bot.sent) == 1
    assert db.get_notification_state(CID).notified_status is None


def test_pending_event_duplicate_delivery_is_claimed_once(tmp_path):
    db = Database(str(tmp_path / "f4.sqlite3"))
    seq = db.note_transition(CID, "finished", terminal=True, now="t")
    item = _pending_event(db, seq)
    bot = _Bot()
    watcher = Watcher(_Client(), db, bot, chat_id=1)
    _wire(watcher, Notifier(_Client(), db, _Bot(), chat_id=1))

    asyncio.run(watcher._deliver_pending_event(item))
    asyncio.run(watcher._deliver_pending_event(item))

    assert len(bot.sent) == 1
    assert db.list_inbox()[0].delivery_status == "delivered"
    assert db.get_notification_state(CID).notified_status == "finished"


def test_notifier_pending_event_does_not_update_new_lifecycle(tmp_path):
    db = Database(str(tmp_path / "f4-notifier.sqlite3"))
    seq = db.note_transition(CID, "finished", terminal=True, now="t")
    item = _pending_event(db, seq, event_key="notifier-evt")
    bot = _Bot(on_send=lambda: db.add_watched(CID, "chat", chat_id=1))
    notifier = Notifier(_Client(), db, bot, chat_id=1)

    asyncio.run(notifier._deliver_pending_event(item))

    assert len(bot.sent) == 1
    assert db.get_notification_state(CID).notified_status is None


# ---------------------------------------------------------------- F4 original lifecycle
def test_pending_event_from_a_cannot_mutate_b_after_remove_recreate(tmp_path):
    db = Database(str(tmp_path / "f4-origin.sqlite3"))
    db.add_watched(CID, "chat", chat_id=1)
    lifecycle_a = db.get_watched(CID)
    assert lifecycle_a is not None
    seq = db.note_transition(CID, "finished", terminal=True, now="t")
    item = _pending_event(
        db, seq, event_key="origin-a",
        origin_watch_seq=lifecycle_a.watch_seq,
        origin_watch_generation=lifecycle_a.generation,
    )
    assert item.origin_watch_seq == lifecycle_a.watch_seq
    assert item.origin_watch_generation == lifecycle_a.generation

    db.remove_watched(CID)
    db.add_watched(CID, "chat", chat_id=1)
    lifecycle_b = db.get_watched(CID)
    assert lifecycle_b is not None
    db.upsert_notification_state(
        CID, status="running", notified_status="running", updated_at="B-state"
    )

    bot = _Bot()
    watcher = Watcher(_Client(), db, bot, chat_id=1)
    _wire(watcher, Notifier(_Client(), db, _Bot(), chat_id=1))
    asyncio.run(watcher._deliver_pending_event(item))

    state = db.get_notification_state(CID)
    assert len(bot.sent) == 1
    assert db.list_inbox()[0].delivery_status == "delivered"
    assert state.notified_status == "running"
    assert state.updated_at == "B-state"
    current = db.get_watched(CID)
    assert current.watch_seq == lifecycle_b.watch_seq
    assert current.pending_delivery_state is None


def test_notifier_pending_event_from_a_cannot_mutate_b_after_remove_recreate(tmp_path):
    db = Database(str(tmp_path / "f4-notifier-origin.sqlite3"))
    db.add_watched(CID, "chat", chat_id=1)
    lifecycle_a = db.get_watched(CID)
    assert lifecycle_a is not None
    seq = db.note_transition(CID, "finished", terminal=True, now="t")
    item = _pending_event(
        db, seq, event_key="notifier-origin-a",
        origin_watch_seq=lifecycle_a.watch_seq,
        origin_watch_generation=lifecycle_a.generation,
    )

    db.remove_watched(CID)
    db.add_watched(CID, "chat", chat_id=1)
    db.upsert_notification_state(
        CID, status="running", notified_status="running", updated_at="B-state"
    )

    bot = _Bot()
    asyncio.run(Notifier(_Client(), db, bot, chat_id=1)._deliver_pending_event(item))

    state = db.get_notification_state(CID)
    assert len(bot.sent) == 1
    assert state.notified_status == "running"
    assert state.updated_at == "B-state"


def test_pending_event_same_watch_seq_newer_generation_is_rejected(tmp_path):
    db = Database(str(tmp_path / "f4-same-seq.sqlite3"))
    db.add_watched(CID, "chat", chat_id=1)
    lifecycle_a = db.get_watched(CID)
    assert lifecycle_a is not None
    seq = db.note_transition(CID, "finished", terminal=True, now="t")
    item = _pending_event(
        db, seq, event_key="same-seq",
        origin_watch_seq=lifecycle_a.watch_seq,
        origin_watch_generation=lifecycle_a.generation,
    )
    db.add_watched(CID, "chat", chat_id=1, new_lifecycle=False)
    db.upsert_notification_state(
        CID, status="running", notified_status="running", updated_at="B-state"
    )

    bot = _Bot()
    watcher = Watcher(_Client(), db, bot, chat_id=1)
    _wire(watcher, Notifier(_Client(), db, _Bot(), chat_id=1))
    asyncio.run(watcher._deliver_pending_event(item))

    current = db.get_watched(CID)
    assert current is not None
    assert current.watch_seq == lifecycle_a.watch_seq
    assert current.generation > lifecycle_a.generation
    assert db.get_notification_state(CID).notified_status == "running"


def test_pending_event_different_watch_seq_is_rejected(tmp_path):
    db = Database(str(tmp_path / "f4-different-seq.sqlite3"))
    db.add_watched(CID, "chat", chat_id=1)
    lifecycle_a = db.get_watched(CID)
    assert lifecycle_a is not None
    seq = db.note_transition(CID, "finished", terminal=True, now="t")
    item = _pending_event(
        db, seq, event_key="different-seq",
        origin_watch_seq=lifecycle_a.watch_seq,
        origin_watch_generation=lifecycle_a.generation,
    )
    db.add_watched(CID, "chat", chat_id=1, new_lifecycle=True)
    db.upsert_notification_state(
        CID, status="running", notified_status="running", updated_at="B-state"
    )

    bot = _Bot()
    watcher = Watcher(_Client(), db, bot, chat_id=1)
    _wire(watcher, Notifier(_Client(), db, _Bot(), chat_id=1))
    asyncio.run(watcher._deliver_pending_event(item))

    current = db.get_watched(CID)
    assert current is not None
    assert current.watch_seq != lifecycle_a.watch_seq
    assert db.get_notification_state(CID).notified_status == "running"


def test_pending_event_current_lifecycle_is_accepted(tmp_path):
    db = Database(str(tmp_path / "f4-current.sqlite3"))
    db.add_watched(CID, "chat", chat_id=1)
    lifecycle_a = db.get_watched(CID)
    assert lifecycle_a is not None
    seq = db.note_transition(CID, "finished", terminal=True, now="t")
    item = _pending_event(
        db, seq, event_key="current-a",
        origin_watch_seq=lifecycle_a.watch_seq,
        origin_watch_generation=lifecycle_a.generation,
    )

    bot = _Bot()
    watcher = Watcher(_Client(), db, bot, chat_id=1)
    _wire(watcher, Notifier(_Client(), db, _Bot(), chat_id=1))
    asyncio.run(watcher._deliver_pending_event(item))

    assert len(bot.sent) == 1
    assert db.get_notification_state(CID).notified_status == "finished"


def test_pending_event_retry_preserves_original_identity(tmp_path):
    db = Database(str(tmp_path / "f4-retry.sqlite3"))
    db.add_watched(CID, "chat", chat_id=1)
    lifecycle_a = db.get_watched(CID)
    assert lifecycle_a is not None
    seq = db.note_transition(CID, "finished", terminal=True, now="t")
    item = _pending_event(
        db, seq, event_key="retry-a",
        origin_watch_seq=lifecycle_a.watch_seq,
        origin_watch_generation=lifecycle_a.generation,
    )
    db.record_inbox_attempt(item.id, "t1", error="temporary")
    retried = db.get_inbox_item(item.id)
    assert retried is not None
    assert retried.origin_watch_seq == lifecycle_a.watch_seq
    assert retried.origin_watch_generation == lifecycle_a.generation

    db.add_watched(CID, "chat", chat_id=1, new_lifecycle=True)
    db.upsert_notification_state(
        CID, status="running", notified_status="running", updated_at="B-state"
    )

    bot = _Bot()
    watcher = Watcher(_Client(), db, bot, chat_id=1)
    _wire(watcher, Notifier(_Client(), db, _Bot(), chat_id=1))
    asyncio.run(watcher._deliver_pending_event(retried))

    assert len(bot.sent) == 1
    assert db.get_notification_state(CID).notified_status == "running"


def test_pending_events_from_different_lifecycles_do_not_overwrite(tmp_path):
    db = Database(str(tmp_path / "f4-two-events.sqlite3"))
    db.add_watched(CID, "chat", chat_id=1)
    lifecycle_a = db.get_watched(CID)
    assert lifecycle_a is not None
    seq_a = db.note_transition(CID, "finished", terminal=True, now="t")
    event_a = _pending_event(
        db, seq_a, event_key="two-events-a",
        origin_watch_seq=lifecycle_a.watch_seq,
        origin_watch_generation=lifecycle_a.generation,
    )

    db.add_watched(CID, "chat", chat_id=1, new_lifecycle=True)
    lifecycle_b = db.get_watched(CID)
    assert lifecycle_b is not None
    db.note_transition(CID, "running", terminal=False, now="t2")
    seq_b = db.note_transition(CID, "finished", terminal=True, now="t3")
    event_b = _pending_event(
        db, seq_b, event_key="two-events-b",
        origin_watch_seq=lifecycle_b.watch_seq,
        origin_watch_generation=lifecycle_b.generation,
    )
    db.upsert_notification_state(
        CID, status="running", notified_status=None, updated_at="B-state"
    )

    bot = _Bot()
    watcher = Watcher(_Client(), db, bot, chat_id=1)
    _wire(watcher, Notifier(_Client(), db, _Bot(), chat_id=1))
    asyncio.run(watcher._deliver_pending_event(event_b))
    before = db.get_notification_state(CID)
    assert before.notified_status == "finished"

    asyncio.run(watcher._deliver_pending_event(event_a))
    state = db.get_notification_state(CID)
    assert state.notified_status == "finished"
    assert state.updated_at == before.updated_at


def test_pending_event_without_origin_generation_fails_safe(tmp_path):
    db = Database(str(tmp_path / "f4-legacy-row.sqlite3"))
    seq = db.note_transition(CID, "finished", terminal=True, now="t")
    item = _pending_event(
        db, seq, event_key="legacy-row",
        origin_watch_seq=None,
        origin_watch_generation=None,
    )
    assert item.origin_watch_generation is None

    bot = _Bot()
    watcher = Watcher(_Client(), db, bot, chat_id=1)
    _wire(watcher, Notifier(_Client(), db, _Bot(), chat_id=1))
    asyncio.run(watcher._deliver_pending_event(item))

    assert len(bot.sent) == 1
    state = db.get_notification_state(CID)
    assert state is None or state.notified_status is None


def test_legacy_inbox_schema_migrates_and_fails_safe(tmp_path):
    path = tmp_path / "legacy-schema.sqlite3"
    conn = sqlite3.connect(path)
    conn.execute(
        """
        CREATE TABLE notification_inbox (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            conversation_id TEXT NOT NULL,
            title TEXT NOT NULL DEFAULT '',
            kind TEXT NOT NULL DEFAULT '',
            message TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL,
            read_at TEXT,
            event_key TEXT,
            delivery_status TEXT NOT NULL DEFAULT 'delivered',
            delivery_attempts INTEGER NOT NULL DEFAULT 0,
            last_attempt_at TEXT,
            delivered_at TEXT,
            last_error TEXT,
            next_retry_at TEXT,
            chat_id INTEGER,
            transition_status TEXT,
            transition_seq INTEGER,
            claim_token TEXT,
            claim_at TEXT,
            archived_at TEXT
        )
        """
    )
    conn.execute(
        "INSERT INTO notification_inbox"
        "(conversation_id, title, kind, message, created_at, event_key, "
        " delivery_status, chat_id, transition_status, transition_seq) "
        "VALUES(?, ?, ?, ?, ?, ?, 'pending', ?, ?, ?)",
        (CID, "عنوان", "terminal", "قديم", "t", "legacy-schema", 1, "finished", 1),
    )
    conn.commit()
    conn.close()

    db = Database(str(path))
    columns = {
        row["name"] for row in db._conn.execute("PRAGMA table_info(notification_inbox)")
    }
    assert "origin_watch_seq" in columns
    assert "origin_watch_generation" in columns
    item = db.get_inbox_item(1)
    assert item is not None
    assert item.origin_watch_seq is None
    assert item.origin_watch_generation is None
    db.upsert_notification_state(
        CID, status="finished", transition_seq=item.transition_seq, updated_at="t"
    )

    bot = _Bot()
    watcher = Watcher(_Client(), db, bot, chat_id=1)
    _wire(watcher, Notifier(_Client(), db, _Bot(), chat_id=1))
    asyncio.run(watcher._deliver_pending_event(item))

    assert len(bot.sent) == 1
    state = db.get_notification_state(CID)
    assert state is not None
    assert state.notified_status is None


def test_pending_event_from_just_ended_lifecycle_can_settle(tmp_path):
    db = Database(str(tmp_path / "f4-just-ended.sqlite3"))
    db.add_watched(CID, "chat", chat_id=1)
    lifecycle_a = db.get_watched(CID)
    assert lifecycle_a is not None
    seq = db.note_transition(CID, "finished", terminal=True, now="t")
    item = _pending_event(
        db, seq, event_key="just-ended-a",
        origin_watch_seq=lifecycle_a.watch_seq,
        origin_watch_generation=lifecycle_a.generation,
    )
    db.remove_watched(CID)
    db.upsert_notification_state(
        CID, status="running", notified_status="running", updated_at="A-ended"
    )

    bot = _Bot()
    watcher = Watcher(_Client(), db, bot, chat_id=1)
    _wire(watcher, Notifier(_Client(), db, _Bot(), chat_id=1))
    asyncio.run(watcher._deliver_pending_event(item))

    assert len(bot.sent) == 1
    assert db.get_notification_state(CID).notified_status == "finished"


def test_pending_event_from_a_is_rejected_after_b_was_also_removed(tmp_path):
    db = Database(str(tmp_path / "f4-b-removed.sqlite3"))
    db.add_watched(CID, "chat", chat_id=1)
    lifecycle_a = db.get_watched(CID)
    assert lifecycle_a is not None
    seq = db.note_transition(CID, "finished", terminal=True, now="t")
    item = _pending_event(
        db, seq, event_key="b-removed-a",
        origin_watch_seq=lifecycle_a.watch_seq,
        origin_watch_generation=lifecycle_a.generation,
    )
    db.remove_watched(CID)
    db.add_watched(CID, "chat", chat_id=1)
    db.remove_watched(CID)
    db.upsert_notification_state(
        CID, status="running", notified_status="running", updated_at="B-removed"
    )

    bot = _Bot()
    watcher = Watcher(_Client(), db, bot, chat_id=1)
    _wire(watcher, Notifier(_Client(), db, _Bot(), chat_id=1))
    asyncio.run(watcher._deliver_pending_event(item))

    assert len(bot.sent) == 1
    state = db.get_notification_state(CID)
    assert state.notified_status == "running"
    assert state.updated_at == "B-removed"
    assert db.list_inbox()[0].delivery_status == "delivered"


# ---------------------------------------------------------------- F4-01 Notifier primary path
def test_notifier_primary_send_does_not_overwrite_watch_created_during_send(tmp_path):
    """F4-01: watch created while send_long is awaiting must keep its own state."""
    db = Database(str(tmp_path / "f4-notifier-primary.sqlite3"))

    def during_send():
        db.add_watched(CID, "chat", chat_id=1)
        db.upsert_notification_state(
            CID, status="running", notified_status="running", updated_at="B-state"
        )

    bot = _Bot(on_send=during_send)
    notifier = Notifier(_Client(), db, bot, chat_id=1)
    asyncio.run(
        notifier._process(
            {"id": CID, "title": "T", "execution_status": "finished"},
            first_run=False,
            enabled=True,
            now="t",
        )
    )

    assert len(bot.sent) == 1
    state = db.get_notification_state(CID)
    assert state.status == "running"
    assert state.notified_status == "running"
    assert state.updated_at == "B-state"
    item = db.list_inbox()[0]
    assert item.delivery_status == "delivered"
    assert item.origin_watch_seq is None
    assert item.origin_watch_generation == 0
    assert db.get_notifier_pending(CID) is None

    # Reconciliation retry after the marker was cleared must not overwrite B either.
    assert db.reconcile_notifier_pending(CID, "t2") is None
    state = db.get_notification_state(CID)
    assert state.notified_status == "running"
    assert state.updated_at == "B-state"


def test_notifier_primary_legitimate_event_reconciles_and_stores_origin(tmp_path):
    """No newer watch: proactive delivery persists state and stores origin (None, 0)."""
    db = Database(str(tmp_path / "f4-notifier-legit.sqlite3"))
    bot = _Bot()
    notifier = Notifier(_Client(), db, bot, chat_id=1)
    asyncio.run(
        notifier._process(
            {"id": CID, "title": "T", "execution_status": "finished"},
            first_run=False,
            enabled=True,
            now="t",
        )
    )

    assert len(bot.sent) == 1
    state = db.get_notification_state(CID)
    assert state.notified_status == "finished"
    item = db.list_inbox()[0]
    assert item.delivery_status == "delivered"
    assert item.origin_watch_seq is None
    assert item.origin_watch_generation == 0
    assert db.get_notifier_pending(CID) is None


def test_watcher_record_event_stores_originating_watch_identity(tmp_path):
    """The Watcher producer, not only the DB helper, persists the origin identity."""
    db = Database(str(tmp_path / "f4-watcher-origin.sqlite3"))
    db.add_watched(CID, "chat", chat_id=1)
    lifecycle = db.get_watched(CID)
    assert lifecycle is not None
    watcher = Watcher(_Client(), db, _Bot(), chat_id=1)

    event_id = watcher._record_event(lifecycle, "T", "missing", "text")
    assert event_id is not None
    item = db.get_inbox_item(event_id)
    assert item is not None
    assert item.origin_watch_seq == lifecycle.watch_seq
    assert item.origin_watch_generation == lifecycle.generation


def test_notifier_reconcile_rejects_stale_transition_sequence(tmp_path):
    db = Database(str(tmp_path / "f4-notifier-stale-transition.sqlite3"))
    old_seq = db.note_transition(CID, "finished", terminal=True, now="t1")
    item = _pending_event(
        db, old_seq, event_key="notifier-stale-transition",
        origin_watch_seq=None,
        origin_watch_generation=0,
    )
    db.set_notifier_pending(
        CID, "finished", "t2", event_id=item.id, transition_seq=old_seq
    )

    db.note_transition(CID, "running", terminal=False, now="t3")
    new_seq = db.note_transition(CID, "finished", terminal=True, now="t4")
    assert new_seq != old_seq

    assert db.reconcile_notifier_pending(CID, "t5") is None
    state = db.get_notification_state(CID)
    assert state.transition_seq == new_seq
    assert state.notified_status is None
    assert db.get_inbox_item(item.id).delivery_status == "delivered"
    assert db.get_notifier_pending(CID) is None


def test_notifier_reconcile_rejects_newer_watch_sequence(tmp_path):
    db = Database(str(tmp_path / "f4-notifier-stale-seq.sqlite3"))
    db.add_watched(CID, "chat", chat_id=1)
    lifecycle_a = db.get_watched(CID)
    assert lifecycle_a is not None
    seq = db.note_transition(CID, "finished", terminal=True, now="t")
    item = _pending_event(
        db, seq, event_key="notifier-stale-seq",
        origin_watch_seq=lifecycle_a.watch_seq,
        origin_watch_generation=lifecycle_a.generation,
    )
    db.set_notifier_pending(CID, "finished", "t2", event_id=item.id, transition_seq=seq)

    db.add_watched(CID, "chat", chat_id=1, new_lifecycle=True)
    db.upsert_notification_state(
        CID, status="running", notified_status="running", updated_at="B-state"
    )

    assert db.reconcile_notifier_pending(CID, "t3") is None
    state = db.get_notification_state(CID)
    assert state.notified_status == "running"
    assert state.updated_at == "B-state"
    assert db.get_inbox_item(item.id).delivery_status == "delivered"
    assert db.get_notifier_pending(CID) is None


def test_notifier_reconcile_rejects_newer_generation_same_watch(tmp_path):
    db = Database(str(tmp_path / "f4-notifier-stale-gen.sqlite3"))
    db.add_watched(CID, "chat", chat_id=1)
    lifecycle_a = db.get_watched(CID)
    assert lifecycle_a is not None
    seq = db.note_transition(CID, "finished", terminal=True, now="t")
    item = _pending_event(
        db, seq, event_key="notifier-stale-gen",
        origin_watch_seq=lifecycle_a.watch_seq,
        origin_watch_generation=lifecycle_a.generation,
    )
    db.set_notifier_pending(CID, "finished", "t2", event_id=item.id, transition_seq=seq)

    db.add_watched(CID, "chat", chat_id=1, new_lifecycle=False)
    db.upsert_notification_state(
        CID, status="running", notified_status="running", updated_at="B-state"
    )

    assert db.reconcile_notifier_pending(CID, "t3") is None
    state = db.get_notification_state(CID)
    assert state.notified_status == "running"
    assert state.updated_at == "B-state"
    assert db.get_inbox_item(item.id).delivery_status == "delivered"
    assert db.get_notifier_pending(CID) is None


def test_legacy_notifier_marker_without_event_cannot_write_after_watch(tmp_path):
    db = Database(str(tmp_path / "f4-notifier-legacy-marker.sqlite3"))
    db.set_notifier_pending(CID, "finished", "t1")
    db.add_watched(CID, "chat", chat_id=1)
    db.upsert_notification_state(
        CID, status="running", notified_status="running", updated_at="B-state"
    )

    assert db.reconcile_notifier_pending(CID, "t2") is None
    state = db.get_notification_state(CID)
    assert state.notified_status == "running"
    assert state.updated_at == "B-state"
    assert db.get_notifier_pending(CID) is None


def test_notifier_rejected_pending_reconciliation_stops_before_watched_snapshot(tmp_path):
    """F4-01 caller bypass: a rejected durable marker must stop _process immediately."""
    db = Database(str(tmp_path / "f4-notifier-rejected-marker.sqlite3"))
    seq = db.note_transition(CID, "finished", terminal=True, now="t1")
    item = _pending_event(
        db, seq, event_key="notifier-rejected-marker",
        origin_watch_seq=None,
        origin_watch_generation=0,
    )
    db.set_notifier_pending(
        CID, "finished", "t1", event_id=item.id, transition_seq=seq
    )

    db.add_watched(CID, "chat", chat_id=1)
    watch_before = db.get_watched(CID)
    assert watch_before is not None
    db.upsert_notification_state(
        CID, status="running", notified_status="running", updated_at="B-state"
    )
    state_before = db.get_notification_state(CID)

    bot = _Bot()
    notifier = Notifier(_Client(), db, bot, chat_id=1)
    asyncio.run(
        notifier._process(
            {"id": CID, "title": "T", "execution_status": "finished"},
            first_run=False,
            enabled=True,
            now="t2",
        )
    )

    assert len(bot.sent) == 0
    watch_after = db.get_watched(CID)
    assert watch_after is not None
    assert watch_after.watch_seq == watch_before.watch_seq
    assert watch_after.generation == watch_before.generation
    state_after = db.get_notification_state(CID)
    assert state_after.status == state_before.status == "running"
    assert state_after.notified_status == state_before.notified_status == "running"
    assert state_after.updated_at == state_before.updated_at == "B-state"
    assert state_after.transition_seq == state_before.transition_seq
    assert db.get_inbox_item(item.id).delivery_status == "delivered"
    assert db.get_notifier_pending(CID) is None


def test_notifier_reconcile_outcome_distinguishes_no_marker_success_and_rejection(tmp_path):
    db = Database(str(tmp_path / "f4-notifier-outcome.sqlite3"))
    no_marker = db.reconcile_notifier_pending_outcome(CID, "t0")
    assert (no_marker.had_marker, no_marker.persisted, no_marker.recorded_state) == (
        False, False, None
    )

    seq = db.note_transition(CID, "finished", terminal=True, now="t1")
    item = _pending_event(
        db, seq, event_key="notifier-outcome",
        origin_watch_seq=None,
        origin_watch_generation=0,
    )
    db.set_notifier_pending(CID, "finished", "t2", event_id=item.id, transition_seq=seq)
    success = db.reconcile_notifier_pending_outcome(CID, "t3")
    assert (success.had_marker, success.persisted, success.recorded_state) == (
        True, True, "finished"
    )

    db.add_watched(CID, "chat", chat_id=1)
    db.upsert_notification_state(
        CID, status="running", notified_status="running", updated_at="B-state"
    )
    db.set_notifier_pending(CID, "finished", "t4", event_id=item.id, transition_seq=seq)
    rejected = db.reconcile_notifier_pending_outcome(CID, "t5")
    assert (rejected.had_marker, rejected.persisted, rejected.recorded_state) == (
        True, False, None
    )
    state = db.get_notification_state(CID)
    assert (state.status, state.notified_status, state.updated_at) == (
        "running", "running", "B-state"
    )
    assert db.get_notifier_pending(CID) is None


def test_notifier_reconcile_outcome_holds_transaction_against_marker_insert(tmp_path):
    """M-01: marker existence and reconciliation are one locked transaction."""
    path = str(tmp_path / "f4-notifier-outcome-atomic.sqlite3")

    class PausingDb(Database):
        def __init__(self, db_path):
            self.entered = threading.Event()
            self.release = threading.Event()
            super().__init__(db_path)

        def _notification_state_write_is_current_nocommit(self, *args, **kwargs):
            self.entered.set()
            assert self.release.wait(5), "test did not release reconciliation"
            return super()._notification_state_write_is_current_nocommit(*args, **kwargs)

    db = PausingDb(path)
    seq = db.note_transition(CID, "finished", terminal=True, now="t1")
    item = _pending_event(
        db, seq, event_key="notifier-outcome-atomic",
        origin_watch_seq=None,
        origin_watch_generation=0,
    )
    db.set_notifier_pending(CID, "finished", "t2", event_id=item.id, transition_seq=seq)

    result = {}

    def run_reconcile():
        try:
            result["outcome"] = db.reconcile_notifier_pending_outcome(CID, "t3")
        except BaseException as exc:  # noqa: BLE001 - surfaced below
            result["error"] = exc

    worker = threading.Thread(target=run_reconcile)
    worker.start()
    try:
        assert db.entered.wait(5), "reconciliation did not enter its transaction"
        other = sqlite3.connect(path, timeout=0.01)
        try:
            with pytest.raises(sqlite3.OperationalError):
                other.execute(
                    "INSERT OR REPLACE INTO notifier_pending"
                    "(conversation_id, state, updated_at) VALUES(?,?,?)",
                    (CID, "running", "insert-during-reconcile"),
                )
                other.commit()
        finally:
            other.close()
    finally:
        db.release.set()
        worker.join(5)
    assert not worker.is_alive()
    assert "error" not in result
    assert result["outcome"] == NotifierReconcileOutcome(
        had_marker=True, persisted=True, recorded_state="finished"
    )
    assert db.get_notifier_pending(CID) is None
    db.close()


def test_notifier_reconcile_outcome_does_not_pre_read_marker(tmp_path):
    """M-01: the outcome must not check the marker outside the transaction."""
    db = Database(str(tmp_path / "f4-notifier-outcome-no-preread.sqlite3"))
    seq = db.note_transition(CID, "finished", terminal=True, now="t1")
    item = _pending_event(
        db, seq, event_key="notifier-outcome-no-preread",
        origin_watch_seq=None,
        origin_watch_generation=0,
    )
    db.set_notifier_pending(CID, "finished", "t2", event_id=item.id, transition_seq=seq)
    calls = []
    original = db.get_notifier_pending

    def observed_get(cid):
        calls.append(cid)
        return original(cid)

    db.get_notifier_pending = observed_get
    outcome = db.reconcile_notifier_pending_outcome(CID, "t3")
    assert calls == []
    assert outcome == NotifierReconcileOutcome(
        had_marker=True, persisted=True, recorded_state="finished"
    )
    db.close()


def test_notifier_reconcile_outcome_rolls_back_on_persistence_failure(tmp_path):
    """M-01: a persistence exception leaves the marker retryable and state untouched."""
    path = str(tmp_path / "f4-notifier-outcome-rollback.sqlite3")

    class FailingRecordDb(Database):
        def record_notification_sent(self, cid, status, now, *, _commit=True):
            raise sqlite3.OperationalError("disk I/O error (record)")

    db = FailingRecordDb(path)
    seq = db.note_transition(CID, "finished", terminal=True, now="t1")
    item = _pending_event(
        db, seq, event_key="notifier-outcome-rollback",
        origin_watch_seq=None,
        origin_watch_generation=0,
    )
    db.upsert_notification_state(
        CID, status="running", notified_status="running", updated_at="B-state"
    )
    db.set_notifier_pending(CID, "finished", "t2", event_id=item.id, transition_seq=seq)

    with pytest.raises(sqlite3.OperationalError):
        db.reconcile_notifier_pending_outcome(CID, "t3")

    state = db.get_notification_state(CID)
    assert (state.status, state.notified_status, state.updated_at) == (
        "running", "running", "B-state"
    )
    assert db.get_notifier_pending(CID) == "finished"
    assert db.get_inbox_item(item.id).delivery_status == "pending"
    db.close()

    db2 = Database(path)
    recovered = db2.reconcile_notifier_pending_outcome(CID, "t4")
    assert recovered == NotifierReconcileOutcome(
        had_marker=True, persisted=True, recorded_state="finished"
    )
    assert db2.get_notifier_pending(CID) is None
    assert db2.get_inbox_item(item.id).delivery_status == "delivered"
    db2.close()
