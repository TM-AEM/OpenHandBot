"""F1-F4 regressions: owner-delivery must not cross a watch lifecycle boundary."""
from __future__ import annotations

import asyncio
import sqlite3

from bot.db import Database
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


def _pending_event(db: Database, seq: int, *, event_key: str = "evt") -> object:
    event_id = db.add_inbox_event(
        CID, "عنوان", "terminal", "نص", "t",
        event_key=event_key, chat_id=1,
        transition_status="finished", transition_seq=seq,
    )
    assert event_id is not None
    return db.list_inbox()[0]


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
