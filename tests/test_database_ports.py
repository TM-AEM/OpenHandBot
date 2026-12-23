"""OHB2-SOLID-R1 Phase 5 — narrow Database ports (ISP-01).

Only the two consumer surfaces that are both single-cluster and exclusively
consumed outside ``bot/db.py`` get a protocol here:

- ``ControlMessageStore`` — the seven operations ``ControlMessageLifecycle``
  calls, and no other production module calls.
- ``ResponseDisplayStore`` — the three operations ``bot/response_display.py``
  calls, and no other production module calls.

``Database`` satisfies both structurally (no adapter, no subclassing).
The doubles below drive the real consumers in memory — no SQLite — proving
the declared boundaries are complete for the paths exercised. Wider or
shared consumers (Notifier, outbox helpers, polling, refresh, deletion,
handlers, the composition root) are deliberately out of scope; see the
Phase 5 report.
"""

from __future__ import annotations

import asyncio
import inspect
from types import SimpleNamespace

import pytest
from telegram.error import BadRequest

from bot import response_display
from bot.control_message import ControlMessageError, ControlMessageLifecycle
from bot.database_ports import ControlMessageStore, ResponseDisplayStore
from bot.db import Database

CHAT = 4242


# --------------------------------------------------------------------------- #
# Protocol contract
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize(
    ("protocol", "methods"),
    [
        (
            ControlMessageStore,
            {
                "begin_control_message_replacement",
                "clear_active_control_message",
                "clear_control_message_replacement",
                "get_active_control_message",
                "get_control_message_replacement",
                "record_control_message_diagnostic",
                "set_active_control_message",
            },
        ),
        (
            ResponseDisplayStore,
            {
                "begin_response_input",
                "note_response_delete_error",
                "record_response_message",
            },
        ),
    ],
)
def test_protocol_signatures_match_database(protocol, methods) -> None:
    declared = {
        name for name, value in vars(protocol).items()
        if callable(value) and not name.startswith("_")
    }
    assert declared == methods
    for name in methods:
        assert inspect.signature(getattr(protocol, name)) == inspect.signature(
            getattr(Database, name)
        ), name


def test_database_satisfies_both_ports(tmp_path) -> None:
    db = Database(str(tmp_path / "t.sqlite3"))
    try:
        assert isinstance(db, ControlMessageStore)
        assert isinstance(db, ResponseDisplayStore)
    finally:
        db.close()


# --------------------------------------------------------------------------- #
# ControlMessageLifecycle over an in-memory store double
# --------------------------------------------------------------------------- #
class FakeControlStore:
    """Dict-backed double implementing exactly ``ControlMessageStore``."""

    def __init__(self, *, active=None, replacement=None, fail_set=False):
        self.active = active
        self.replacement = replacement
        self.fail_set = fail_set
        self.diagnostics: list[tuple] = []

    def get_active_control_message(self, chat_id):
        return dict(self.active) if self.active is not None else None

    def get_control_message_replacement(self, chat_id):
        return dict(self.replacement) if self.replacement is not None else None

    def begin_control_message_replacement(self, chat_id, previous_message_id, command):
        self.replacement = {
            "previous_message_id": previous_message_id,
            "command": command,
        }

    def set_active_control_message(self, chat_id, message_id, command):
        if self.fail_set:
            raise RuntimeError("set failed")
        self.active = {"message_id": message_id, "command": command}

    def clear_active_control_message(self, chat_id):
        self.active = None

    def clear_control_message_replacement(self, chat_id):
        self.replacement = None

    def record_control_message_diagnostic(
        self, chat_id, code, *, command=None, message_id=None, error_type=None
    ):
        self.diagnostics.append((code, command, message_id, error_type))


class FakeControlBot:
    def __init__(self):
        self.deleted: list[tuple] = []

    async def delete_message(self, chat_id, message_id):
        self.deleted.append((chat_id, message_id))
        return True


def _send_ok(calls: list):
    async def send():
        calls.append(True)
        return SimpleNamespace(message_id=99, reply_markup=object())

    return send


def test_control_lifecycle_happy_path_over_double() -> None:
    store = FakeControlStore(active={"message_id": 7})
    bot = FakeControlBot()
    lifecycle = ControlMessageLifecycle(store, bot)
    calls: list = []

    result = asyncio.run(
        lifecycle.replace(CHAT, command="start", send=_send_ok(calls))
    )

    assert result.stored is True
    assert result.previous_message_id == 7
    assert result.deleted_previous is True
    assert calls == [True]
    assert bot.deleted == [(CHAT, 7)]
    assert store.active == {"message_id": 99, "command": "start"}


def test_control_lifecycle_uncertain_replacement_fails_closed_over_double() -> None:
    store = FakeControlStore(replacement={"previous_message_id": 7})
    bot = FakeControlBot()
    lifecycle = ControlMessageLifecycle(store, bot)
    calls: list = []

    with pytest.raises(ControlMessageError) as excinfo:
        asyncio.run(lifecycle.replace(CHAT, command="start", send=_send_ok(calls)))

    assert excinfo.value.code == "uncertain_replacement"
    assert calls == []  # nothing sent while the previous outcome is uncertain
    assert bot.deleted == []
    assert any(code == "uncertain_replacement" for code, *_ in store.diagnostics)


def test_control_lifecycle_persist_failure_rolls_back_over_double() -> None:
    store = FakeControlStore(fail_set=True)
    bot = FakeControlBot()
    lifecycle = ControlMessageLifecycle(store, bot)

    with pytest.raises(ControlMessageError) as excinfo:
        asyncio.run(
            lifecycle.replace(CHAT, command="chat", send=_send_ok([]))
        )

    assert excinfo.value.code == "persist_failed"
    # The just-sent message (99) is rolled back and the marker cleared.
    assert bot.deleted == [(CHAT, 99)]
    assert store.replacement is None
    assert store.active is None
    assert any(code == "persist_failed" for code, *_ in store.diagnostics)


def test_control_double_satisfies_protocol() -> None:
    assert isinstance(FakeControlStore(), ControlMessageStore)


# --------------------------------------------------------------------------- #
# response_display over an in-memory store double
# --------------------------------------------------------------------------- #
class FakeResponseDisplayStore:
    """Scripted double implementing exactly ``ResponseDisplayStore``."""

    def __init__(self, *, begin_result=None, record_result=True):
        self.begin_result = begin_result
        self.record_result = record_result
        self.recorded: list[tuple] = []
        self.notes: list[tuple] = []

    def begin_response_input(self, chat_id, update_id, now):
        return self.begin_result

    def record_response_message(self, chat_id, generation, message_id, now):
        self.recorded.append((chat_id, generation, message_id))
        return self.record_result

    def note_response_delete_error(self, chat_id, note, now):
        self.notes.append((chat_id, note))


class FakeDisplayBot:
    def __init__(self, *, delete_errors=None):
        self.deleted: list[tuple] = []
        self.delete_errors = delete_errors or {}

    async def delete_message(self, chat_id=None, message_id=None):
        if message_id in self.delete_errors:
            raise self.delete_errors[message_id]
        self.deleted.append((chat_id, message_id))
        return True


def test_response_display_double_satisfies_protocol() -> None:
    assert isinstance(FakeResponseDisplayStore(), ResponseDisplayStore)


def test_track_part_current_generation_kept() -> None:
    store = FakeResponseDisplayStore(record_result=True)
    bot = FakeDisplayBot()
    kept = asyncio.run(
        response_display.track_response_part(store, bot, CHAT, 3, 55, "now")
    )
    assert kept is True
    assert bot.deleted == []
    assert store.recorded == [(CHAT, 3, 55)]


def test_track_part_stale_generation_deleted() -> None:
    store = FakeResponseDisplayStore(record_result=False)
    bot = FakeDisplayBot()
    kept = asyncio.run(
        response_display.track_response_part(store, bot, CHAT, 3, 55, "now")
    )
    assert kept is False
    assert bot.deleted == [(CHAT, 55)]


def test_invalidate_duplicate_update_is_noop() -> None:
    store = FakeResponseDisplayStore(begin_result=None)
    bot = FakeDisplayBot()
    generation = asyncio.run(
        response_display.invalidate_previous_response(
            store, bot, CHAT, update_id=10, now="now"
        )
    )
    assert generation is None
    assert bot.deleted == []


def test_invalidate_deletes_previous_display_parts() -> None:
    store = FakeResponseDisplayStore(begin_result=(3, (11, 12)))
    bot = FakeDisplayBot()
    generation = asyncio.run(
        response_display.invalidate_previous_response(
            store, bot, CHAT, update_id=10, now="now"
        )
    )
    assert generation == 3
    assert bot.deleted == [(CHAT, 11), (CHAT, 12)]


def test_invalidate_partial_deletion_failure_is_noted_over_double() -> None:
    store = FakeResponseDisplayStore(begin_result=(3, (11, 12)))
    bot = FakeDisplayBot(
        delete_errors={12: BadRequest("Message can't be deleted")}
    )

    generation = asyncio.run(
        response_display.invalidate_previous_response(
            store, bot, CHAT, update_id=10, now="now"
        )
    )

    assert generation == 3
    assert bot.deleted == [(CHAT, 11)]
    assert store.notes == [(CHAT, "failed=1/2")]
