"""OHB2-WATCH-TERMINAL-STATE-HANDLING regression tests.

Pressing «تابع» on an already-terminal conversation must return an immediate,
accurate result and must not create a watch row whose ``last_state`` is already
terminal.  Non-terminal watches keep the existing path.  No network, Telegram,
or production service is used.
"""
from __future__ import annotations

import asyncio

import pytest

import bot.handlers as h
from bot import update_outcomes as uo
from bot.errors import ApiError
from bot.messages import get_status, is_terminal
from bot.watcher import Watcher
from tests.test_handlers import DetailClient, _cb_update, _ctx_with

CID = "c1"
OWNER = 1


class FailingClient:
    async def get_conversations(self, ids):
        raise ApiError("temporary", 503)

    async def get_current_user(self):
        return {"id": "owner-uuid-123"}


class RaceClient(DetailClient):
    """Returns a running snapshot, then makes the next poll terminal."""

    def __init__(self):
        super().__init__(
            {"id": CID, "title": "شات", "execution_status": "running"}
        )
        self.calls = 0

    async def get_conversations(self, ids):
        result = await super().get_conversations(ids)
        self.calls += 1
        if self.calls == 1:
            self._conv["execution_status"] = "finished"
        return result

    async def get_last_reply(self, conversation_id):
        return "تم"


class ExistingWatchRaceClient:
    """Lets the watcher finish an existing watch during the auth await."""

    def __init__(self):
        self.state = "running"
        self.db = None
        self.bot = None
        self.ran_watcher = False

    async def get_conversations(self, ids):
        return [
            {
                "id": CID,
                "title": "شات",
                "execution_status": self.state,
                "created_by_user_id": "owner-uuid-123",
            }
        ]

    async def get_current_user(self):
        if not self.ran_watcher:
            self.ran_watcher = True
            self.state = "finished"
            await Watcher(self, self.db, self.bot, chat_id=99).tick()
        return {"id": "owner-uuid-123"}

    async def get_last_reply(self, conversation_id):
        return "تم"


class LifecycleChangedClient(ExistingWatchRaceClient):
    """Replaces the watch with a new lifecycle during the auth await."""

    async def get_current_user(self):
        if not self.ran_watcher:
            self.ran_watcher = True
            self.db.remove_watched(CID)
            self.db.add_watched(CID, "شات", chat_id=99)
            self.db.set_last_state(CID, "running")
        return {"id": "owner-uuid-123"}


class NewerStateClient(ExistingWatchRaceClient):
    """Writes a newer terminal last_state while keeping the same lifecycle."""

    async def get_current_user(self):
        if not self.ran_watcher:
            self.ran_watcher = True
            self.db.set_last_state(CID, "finished")
        return {"id": "owner-uuid-123"}


def _watch(tmp_path, client, update_id: int):
    ctx = _ctx_with(tmp_path, client)
    update = _cb_update(OWNER, f"watch:{CID}")
    update.update_id = update_id
    asyncio.run(h.watch_conversation(update, ctx))
    return ctx, update


@pytest.mark.parametrize(
    ("conv", "expected_label"),
    [
        ({"execution_status": "finished"}, "منتهي بنجاح"),
        ({"execution_status": "FINISHED"}, "منتهي بنجاح"),
        ({"execution_status": "error"}, "خطأ"),
        ({"execution_status": "stuck"}, "متعلق"),
        ({"execution_status": "cancelled"}, "اتلغى"),
        ({"execution_status": "canceled"}, "اتلغى"),
        ({"execution_status": "waiting_for_confirmation"}, "مستني تأكيد"),
        (
            {"execution_status": "running", "sandbox_status": "ERROR"},
            "خطأ في البيئة",
        ),
        (
            {"execution_status": "running", "sandbox_status": "MISSING"},
            "خطأ في البيئة",
        ),
    ],
)
def test_watch_on_terminal_conversation_returns_immediate_status(
    tmp_path, conv, expected_label
):
    conv = {"id": CID, "title": "شات", **conv}
    assert is_terminal(get_status(conv))
    ctx, update = _watch(tmp_path, DetailClient(conv), 9101)

    db = ctx.bot_data["db"]
    text = update.callback_query.edits[-1]

    assert db.is_watched(CID) is False
    assert db.list_watched() == []
    assert "مفيش متابعة جديدة اتسجلت" in text
    assert expected_label in text
    assert "اتضاف للمتابعة" not in text
    assert db.update_outcome(9101) == uo.EXPLICITLY_IGNORED


def test_watch_on_waiting_for_confirmation_mentions_site(tmp_path):
    ctx, update = _watch(
        tmp_path,
        DetailClient({"id": CID, "execution_status": "waiting_for_confirmation"}),
        9102,
    )

    assert "افتح الموقع للمتابعة" in update.callback_query.edits[-1]
    assert ctx.bot_data["db"].list_watched() == []


def test_watch_on_non_terminal_conversation_still_registers(tmp_path):
    ctx, update = _watch(
        tmp_path,
        DetailClient({"id": CID, "title": "شات", "execution_status": "running"}),
        9103,
    )

    db = ctx.bot_data["db"]
    assert db.is_watched(CID) is True
    assert db.list_watched()[0].last_state == "running"
    assert "اتضاف للمتابعة" in update.callback_query.edits[-1]
    assert db.update_outcome(9103) == uo.DURABLE_COMPLETED


def test_repeated_terminal_presses_do_not_create_or_duplicate_watch(tmp_path):
    client = DetailClient({"id": CID, "execution_status": "finished"})
    ctx, first = _watch(tmp_path, client, 9104)

    second = _cb_update(OWNER, f"watch:{CID}")
    second.update_id = 9105
    asyncio.run(h.watch_conversation(second, ctx))

    db = ctx.bot_data["db"]
    assert db.list_watched() == []
    assert "مفيش متابعة جديدة اتسجلت" in first.callback_query.edits[-1]
    assert "مفيش متابعة جديدة اتسجلت" in second.callback_query.edits[-1]
    assert ctx.bot.sent == []


def test_repeated_non_terminal_presses_keep_one_watch(tmp_path):
    client = DetailClient({"id": CID, "execution_status": "running"})
    ctx, _ = _watch(tmp_path, client, 9106)
    db = ctx.bot_data["db"]
    first_seq = db.get_watched(CID).watch_seq

    second = _cb_update(OWNER, f"watch:{CID}")
    second.update_id = 9107
    asyncio.run(h.watch_conversation(second, ctx))

    assert len(db.list_watched()) == 1
    assert db.get_watched(CID).watch_seq == first_seq


def test_watch_status_lookup_failure_does_not_register(tmp_path):
    ctx, update = _watch(tmp_path, FailingClient(), 9108)

    db = ctx.bot_data["db"]
    text = update.callback_query.edits[-1]
    assert db.list_watched() == []
    assert "اتضاف للمتابعة" not in text
    assert db.update_outcome(9108) == uo.FAILED_TRANSIENT


def test_watch_registration_false_does_not_claim_success(tmp_path, monkeypatch):
    client = DetailClient({"id": CID, "execution_status": "running"})
    ctx = _ctx_with(tmp_path, client)
    db = ctx.bot_data["db"]
    monkeypatch.setattr(db, "add_watched_and_record_outcome", lambda *a, **k: False)
    update = _cb_update(OWNER, f"watch:{CID}")
    update.update_id = 9110

    asyncio.run(h.watch_conversation(update, ctx))

    text = update.callback_query.edits[-1]
    assert db.list_watched() == []
    assert "تعذّر تسجيل المتابعة" in text
    assert "اتضاف للمتابعة" not in text
    assert db.update_outcome(9110) == uo.EXPLICITLY_IGNORED


def test_terminal_transition_during_registration_is_not_lost(tmp_path):
    client = RaceClient()
    ctx, _ = _watch(tmp_path, client, 9109)
    db = ctx.bot_data["db"]

    # The handler saw a running snapshot and persisted that baseline.
    assert db.is_watched(CID) is True
    assert db.get_watched(CID).last_state == "running"

    # The next poll observes the transition that happened during registration.
    bot = ctx.bot
    asyncio.run(Watcher(client, db, bot, chat_id=99).tick())

    assert len(bot.sent) == 1
    assert "انتهى الشات" in bot.sent[0]
    assert db.list_watched() == []

    # A second poll cannot duplicate the notification.
    asyncio.run(Watcher(client, db, bot, chat_id=99).tick())
    assert len(bot.sent) == 1


def test_existing_watch_removed_during_auth_is_not_recreated(tmp_path):
    client = ExistingWatchRaceClient()
    ctx = _ctx_with(tmp_path, client)
    db = ctx.bot_data["db"]
    client.db = db
    client.bot = ctx.bot
    db.add_watched(CID, "شات", chat_id=99)
    db.set_last_state(CID, "running")
    old_seq = db.get_watched(CID).watch_seq

    update = _cb_update(OWNER, f"watch:{CID}")
    update.update_id = 9111
    asyncio.run(h.watch_conversation(update, ctx))

    # The watcher completed the old lifecycle during auth. The stale handler
    # must not recreate it or claim a new registration.
    assert db.is_watched(CID) is False
    assert db.list_watched() == []
    assert len(ctx.bot.sent) == 1
    assert "اتضاف للمتابعة" not in update.callback_query.edits[-1]
    assert "مفيش متابعة جديدة" in update.callback_query.edits[-1]
    assert db.update_outcome(9111) == uo.EXPLICITLY_IGNORED

    # The already-delivered terminal transition must not be delivered again.
    asyncio.run(Watcher(client, db, ctx.bot, chat_id=99).tick())
    assert len(ctx.bot.sent) == 1
    assert db.get_watched(CID) is None
    assert old_seq is not None


def test_existing_watch_survives_when_auth_has_no_transition(tmp_path):
    client = DetailClient({"id": CID, "title": "شات", "execution_status": "running"})
    ctx = _ctx_with(tmp_path, client)
    db = ctx.bot_data["db"]
    db.add_watched(CID, "شات", chat_id=99)
    db.set_last_state(CID, "running")
    old_seq = db.get_watched(CID).watch_seq

    update = _cb_update(OWNER, f"watch:{CID}")
    update.update_id = 9112
    asyncio.run(h.watch_conversation(update, ctx))

    watched = db.get_watched(CID)
    assert watched is not None
    assert watched.watch_seq == old_seq
    assert watched.last_state == "running"
    assert len(db.list_watched()) == 1
    assert "اتضاف للمتابعة" in update.callback_query.edits[-1]
    assert db.update_outcome(9112) == uo.DURABLE_COMPLETED


def test_existing_watch_replaced_during_auth_is_not_overwritten(tmp_path):
    client = LifecycleChangedClient()
    ctx = _ctx_with(tmp_path, client)
    db = ctx.bot_data["db"]
    client.db = db
    client.bot = ctx.bot
    db.add_watched(CID, "شات", chat_id=99)
    db.set_last_state(CID, "running")
    old_seq = db.get_watched(CID).watch_seq

    update = _cb_update(OWNER, f"watch:{CID}")
    update.update_id = 9113
    asyncio.run(h.watch_conversation(update, ctx))

    watched = db.get_watched(CID)
    assert watched is not None
    assert watched.watch_seq != old_seq
    assert watched.last_state == "running"
    assert len(db.list_watched()) == 1
    assert "اتضاف للمتابعة" not in update.callback_query.edits[-1]
    assert "اتغيّرت" in update.callback_query.edits[-1]
    assert db.update_outcome(9113) == uo.EXPLICITLY_IGNORED


def test_stale_snapshot_does_not_overwrite_newer_last_state(tmp_path):
    client = NewerStateClient()
    ctx = _ctx_with(tmp_path, client)
    db = ctx.bot_data["db"]
    client.db = db
    client.bot = ctx.bot
    db.add_watched(CID, "شات", chat_id=99)
    db.set_last_state(CID, "running")

    update = _cb_update(OWNER, f"watch:{CID}")
    update.update_id = 9114
    asyncio.run(h.watch_conversation(update, ctx))

    watched = db.get_watched(CID)
    assert watched is not None
    assert watched.last_state == "finished"
    assert len(db.list_watched()) == 1
    assert "اتضاف للمتابعة" in update.callback_query.edits[-1]
    assert db.update_outcome(9114) == uo.DURABLE_COMPLETED


def test_watch_terminal_message_helper_distinguishes_states():
    assert "منتهي بنجاح" in h._terminal_watch_message(
        {"execution_status": "finished"}
    )
    assert "خطأ" in h._terminal_watch_message({"execution_status": "error"})
    assert "اتلغى" in h._terminal_watch_message({"execution_status": "cancelled"})
    assert "خطأ في البيئة" in h._terminal_watch_message(
        {"execution_status": "running", "sandbox_status": "ERROR"}
    )
