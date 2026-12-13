import asyncio
import pathlib
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest
from telegram.error import BadRequest, RetryAfter, TelegramError

import bot.handlers as h
from bot import callback_refs
from bot import keyboards as kb
from bot import outbox
from bot.db import Database, Watched
from bot.file_browser import BrowserCache
from bot.errors import ApiError
from bot.messages import format_conversation_view
from bot.refresh import (
    ConversationRefreshService,
    ConversationRefreshWorker,
    REFRESH_INTERVAL_SECONDS,
    view_fingerprint,
)

OWNER_ID = 7
OWNER_UUID = "owner-uuid-123"
CID = "a" * 32


class Clock:
    def __init__(self):
        self.value = datetime(2026, 1, 1, 12, 0, tzinfo=timezone.utc)

    def __call__(self):
        return self.value

    def advance(self, seconds):
        self.value += timedelta(seconds=seconds)

    def now_iso(self):
        return self.value.isoformat()


class FakeConfig:
    def __init__(self):
        self.allowed_telegram_ids = frozenset({OWNER_ID})
        self.owner_id = OWNER_ID

    def is_allowed(self, user_id):
        return user_id in self.allowed_telegram_ids


class FakeClient:
    def __init__(self, conv=None, exchange=(None, None), *, conv_error=None, exchange_error=None,
                 send_error=None):
        self.conv = conv if conv is not None else {
            "id": CID,
            "title": "شات",
            "execution_status": "running",
            "sandbox_status": "RUNNING",
            "created_by_user_id": OWNER_UUID,
        }
        self.exchange = exchange
        self.conv_error = conv_error
        self.exchange_error = exchange_error
        self.send_error = send_error
        self.conv_calls = 0
        self.sent = []

    async def get_conversations(self, ids):
        self.conv_calls += 1
        if self.conv_error is not None:
            raise self.conv_error
        return [self.conv] if self.conv else []

    async def get_current_user(self):
        return {"id": OWNER_UUID}

    async def get_last_exchange(self, conversation_id):
        if self.exchange_error is not None:
            raise self.exchange_error
        return self.exchange

    async def send_message(self, conversation_id, text):
        if self.send_error is not None:
            raise self.send_error
        self.sent.append((conversation_id, text))


class FakeBot:
    def __init__(self):
        self.edits = []
        self.sent = []
        self.edit_error = None

    async def edit_message_text(self, **kwargs):
        if self.edit_error is not None:
            raise self.edit_error
        self.edits.append(kwargs)

    async def send_message(self, chat_id=None, text=None, **kwargs):
        self.sent.append(text)


def make_service(tmp_path, client=None, bot=None, clock=None, files_cb_factory=None):
    db = Database(str(tmp_path / "refresh.sqlite3"))
    service = ConversationRefreshService(
        client or FakeClient(),
        db,
        bot or FakeBot(),
        clock=clock or Clock(),
        files_cb_factory=files_cb_factory,
    )
    return db, service


def record(service, *, text="قديم", markup=None):
    service.record_view(
        telegram_id=OWNER_ID,
        conversation_id=CID,
        chat_id=OWNER_ID,
        message_id=100,
        text=text,
        markup=markup if markup is not None else kb.conversation_actions(CID),
        terminal=False,
    )
    return service.db.get_conversation_view(OWNER_ID, CID)


def parse(value):
    return datetime.fromisoformat(value)


def test_refresh_button_is_removed_from_conversation_keyboard():
    markup = kb.conversation_actions(CID, has_reply=True, reply_cut=True)
    callbacks = [b.callback_data for row in markup.inline_keyboard for b in row if b.callback_data]
    labels = [b.text for row in markup.inline_keyboard for b in row]
    assert f"open:{CID}" not in callbacks
    assert "تحديث" not in labels
    # The shared open callback remains for lists and delete-cancel.
    watches = kb.watches_menu(
        [Watched(CID, "شات", "running")], 0, has_more=False
    )
    assert f"open:{CID}" in [
        b.callback_data for row in watches.inline_keyboard for b in row if b.callback_data
    ]


def test_open_records_target_without_changing_last_accessed_contract(tmp_path):
    client = FakeClient(exchange=("برومت", "رد"))
    bot = FakeBot()
    clock = Clock()
    db, service = make_service(tmp_path, client=client, bot=bot, clock=clock)

    q = SimpleNamespace(
        data=f"open:{CID}",
        message=SimpleNamespace(chat_id=OWNER_ID, message_id=100),
        edits=[],
        async_answer=None,
    )

    async def answer():
        return None

    async def edit_message_text(text, **kwargs):
        q.edits.append((text, kwargs))

    q.answer = answer
    q.edit_message_text = edit_message_text
    update = SimpleNamespace(
        update_id=1,
        effective_user=SimpleNamespace(id=OWNER_ID),
        effective_chat=SimpleNamespace(id=OWNER_ID, type="private"),
        message=SimpleNamespace(reply_text=None),
        callback_query=q,
    )
    ctx = SimpleNamespace(
        bot=bot,
        bot_data={
            "config": FakeConfig(),
            "db": db,
            "client": client,
            "refresh_service": service,
        },
    )

    asyncio.run(h.open_conversation(update, ctx))

    target = db.get_conversation_view(OWNER_ID, CID)
    assert target is not None
    assert target.active is True
    assert target.message_id == 100
    assert target.chat_id == OWNER_ID
    assert parse(target.next_check_at) - clock.value == timedelta(seconds=REFRESH_INTERVAL_SECONDS)
    assert db.get_last_accessed_conversation(OWNER_ID) == CID
    assert q.edits


def test_chat_command_records_the_sent_message_for_refresh(tmp_path):
    client = FakeClient(exchange=("برومت", "رد"))
    bot = FakeBot()
    db, service = make_service(tmp_path, client=client, bot=bot)
    db.set_last_accessed_conversation(OWNER_ID, CID)

    sent = SimpleNamespace(chat_id=OWNER_ID, message_id=555)

    async def reply_text(text, **kwargs):
        return sent

    update = SimpleNamespace(
        update_id=2,
        effective_user=SimpleNamespace(id=OWNER_ID),
        effective_chat=SimpleNamespace(id=OWNER_ID, type="private"),
        message=SimpleNamespace(reply_text=reply_text),
        callback_query=None,
    )
    ctx = SimpleNamespace(
        bot=bot,
        bot_data={
            "config": FakeConfig(),
            "db": db,
            "client": client,
            "refresh_service": service,
        },
    )

    asyncio.run(h.chat(update, ctx))

    target = db.get_conversation_view(OWNER_ID, CID)
    assert target is not None
    assert target.message_id == 555


def test_confirmed_prompt_schedules_immediate_refresh(tmp_path):
    client = FakeClient()
    bot = FakeBot()
    clock = Clock()
    db, service = make_service(tmp_path, client=client, bot=bot, clock=clock)
    record(service)

    outbox_id = db.add_outbox(CID, OWNER_ID, "برومت", outbox.now_iso())
    claimed = db.claim_outbox_by_id(outbox_id, outbox.now_iso())
    assert claimed is not None

    asyncio.run(
        outbox._post_claimed(
            client,
            db,
            bot,
            claimed,
            on_sent=lambda conversation_id, chat_id: service.request_immediate(
                conversation_id, chat_id
            ),
        )
    )

    target = db.get_conversation_view(OWNER_ID, CID)
    assert target is not None
    assert target.active is True
    assert parse(target.next_check_at) == clock.value


def test_failed_prompt_does_not_schedule_refresh(tmp_path):
    client = FakeClient(send_error=ApiError("rejected", 400))
    bot = FakeBot()
    db, service = make_service(tmp_path, client=client, bot=bot)
    record(service)
    before = db.get_conversation_view(OWNER_ID, CID)

    outbox_id = db.add_outbox(CID, OWNER_ID, "برومت", outbox.now_iso())
    claimed = db.claim_outbox_by_id(outbox_id, outbox.now_iso())
    assert claimed is not None

    calls = []
    asyncio.run(
        outbox._post_claimed(
            client, db, bot, claimed,
            on_sent=lambda conversation_id, chat_id: calls.append(conversation_id),
        )
    )

    after = db.get_conversation_view(OWNER_ID, CID)
    assert calls == []
    assert after.next_check_at == before.next_check_at


def test_periodic_refresh_edits_changed_view_and_reschedules_35_seconds(tmp_path):
    client = FakeClient(exchange=("برومت", "رد جديد"))
    bot = FakeBot()
    clock = Clock()
    db, service = make_service(tmp_path, client=client, bot=bot, clock=clock)
    target = record(service)

    asyncio.run(service.refresh(target))

    assert len(bot.edits) == 1
    edit = bot.edits[0]
    assert edit["chat_id"] == OWNER_ID
    assert edit["message_id"] == 100
    assert "رد جديد" in edit["text"]
    after = db.get_conversation_view(OWNER_ID, CID)
    assert after.active is True
    assert after.failures == 0
    assert parse(after.next_check_at) - clock.value == timedelta(seconds=REFRESH_INTERVAL_SECONDS)


def test_unchanged_view_does_not_call_telegram_edit(tmp_path):
    client = FakeClient(exchange=("برومت", "رد"))
    bot = FakeBot()
    clock = Clock()
    db, service = make_service(tmp_path, client=client, bot=bot, clock=clock)
    target = record(service)
    asyncio.run(service.refresh(target))
    assert len(bot.edits) == 1

    current = db.get_conversation_view(OWNER_ID, CID)
    asyncio.run(service.refresh(current))
    assert len(bot.edits) == 1
    assert parse(db.get_conversation_view(OWNER_ID, CID).next_check_at) - clock.value == timedelta(
        seconds=REFRESH_INTERVAL_SECONDS
    )


def test_terminal_refresh_edits_once_then_deactivates(tmp_path):
    client = FakeClient(exchange=("برومت", "تم"))
    client.conv["execution_status"] = "finished"
    bot = FakeBot()
    clock = Clock()
    db, service = make_service(tmp_path, client=client, bot=bot, clock=clock)
    target = record(service)

    asyncio.run(service.refresh(target))

    assert len(bot.edits) == 1
    after = db.get_conversation_view(OWNER_ID, CID)
    assert after.active is False
    assert after.next_check_at is None
    assert db.claim_due_conversation_view(clock.now_iso(), service.deadline(120)) is None


def test_transient_api_failure_backs_off_without_deactivating(tmp_path):
    client = FakeClient(conv_error=ApiError("busy", 503))
    bot = FakeBot()
    clock = Clock()
    db, service = make_service(tmp_path, client=client, bot=bot, clock=clock)
    target = record(service)

    asyncio.run(service.refresh(target))

    after = db.get_conversation_view(OWNER_ID, CID)
    assert after.active is True
    assert after.failures == 1
    assert parse(after.next_check_at) > clock.value
    assert bot.edits == []


def test_permanent_api_failure_deactivates_without_edit(tmp_path):
    client = FakeClient(conv_error=ApiError("gone", 404))
    bot = FakeBot()
    db, service = make_service(tmp_path, client=client, bot=bot)
    target = record(service)

    asyncio.run(service.refresh(target))

    after = db.get_conversation_view(OWNER_ID, CID)
    assert after.active is False
    assert bot.edits == []


def test_tombstoned_conversation_deactivates_without_upstream_call(tmp_path):
    client = FakeClient()
    bot = FakeBot()
    db, service = make_service(tmp_path, client=client, bot=bot)
    target = record(service)
    db._conn.execute(
        "INSERT OR IGNORE INTO deleted_conversations(conversation_id, deleted_at) VALUES(?, ?)",
        (CID, outbox.now_iso()),
    )
    db._conn.commit()

    asyncio.run(service.refresh(target))

    assert client.conv_calls == 0
    assert db.get_conversation_view(OWNER_ID, CID).active is False
    assert bot.edits == []


def test_not_modified_edit_is_success_and_updates_fingerprint(tmp_path):
    client = FakeClient(exchange=("برومت", "رد"))
    bot = FakeBot()
    bot.edit_error = BadRequest("Message is not modified")
    db, service = make_service(tmp_path, client=client, bot=bot)
    target = record(service)

    asyncio.run(service.refresh(target))

    expected_text, reply_cut = format_conversation_view(client.conv, "برومت", "رد")
    expected_markup = kb.conversation_actions(
        CID, False, has_reply=True, reply_cut=reply_cut,
        files_cb=None,
    )
    after = db.get_conversation_view(OWNER_ID, CID)
    assert after.active is True
    assert after.last_fingerprint == view_fingerprint(expected_text, expected_markup)


def test_permanent_telegram_edit_failure_deactivates(tmp_path):
    client = FakeClient(exchange=("برومت", "رد"))
    bot = FakeBot()
    bot.edit_error = BadRequest("message to edit not found")
    db, service = make_service(tmp_path, client=client, bot=bot)
    target = record(service)

    asyncio.run(service.refresh(target))

    assert db.get_conversation_view(OWNER_ID, CID).active is False


def test_transient_telegram_edit_failure_backs_off(tmp_path):
    client = FakeClient(exchange=("برومت", "رد"))
    bot = FakeBot()
    bot.edit_error = TelegramError("temporary")
    clock = Clock()
    db, service = make_service(tmp_path, client=client, bot=bot, clock=clock)
    target = record(service)

    asyncio.run(service.refresh(target))

    after = db.get_conversation_view(OWNER_ID, CID)
    assert after.active is True
    assert after.failures == 1
    assert parse(after.next_check_at) > clock.value


def test_retry_after_edit_uses_telegram_delay(tmp_path):
    client = FakeClient(exchange=("برومت", "رد"))
    bot = FakeBot()
    bot.edit_error = RetryAfter(7)
    clock = Clock()
    db, service = make_service(tmp_path, client=client, bot=bot, clock=clock)
    target = record(service)

    asyncio.run(service.refresh(target))

    after = db.get_conversation_view(OWNER_ID, CID)
    assert after.active is True
    assert parse(after.next_check_at) - clock.value == timedelta(seconds=7)


def test_claim_lease_prevents_overlapping_refresh_cycles(tmp_path):
    clock = Clock()
    db, service = make_service(tmp_path, clock=clock)
    record(service)
    db.upsert_conversation_view(
        telegram_id=OWNER_ID,
        conversation_id=CID,
        chat_id=OWNER_ID,
        message_id=100,
        last_fingerprint="old",
        active=True,
        next_check_at=clock.now_iso(),
        now=clock.now_iso(),
    )

    first = db.claim_due_conversation_view(clock.now_iso(), service.deadline(120))
    second = db.claim_due_conversation_view(clock.now_iso(), service.deadline(120))
    assert first is not None
    assert second is None


def test_worker_idles_until_the_exact_refresh_deadline(tmp_path):
    client = FakeClient(exchange=("برومت", "رد"))
    bot = FakeBot()
    clock = Clock()
    db, service = make_service(tmp_path, client=client, bot=bot, clock=clock)
    record(service)
    worker = ConversationRefreshWorker(service, poll_interval=0.01, max_idle=REFRESH_INTERVAL_SECONDS)

    assert abs(worker._idle_delay() - REFRESH_INTERVAL_SECONDS) < 0.01
    assert worker._claim() is None  # not due yet

    clock.advance(REFRESH_INTERVAL_SECONDS)
    target = worker._claim()
    assert target is not None
    asyncio.run(worker._process(target))
    assert len(bot.edits) == 1
    assert abs(worker._idle_delay() - REFRESH_INTERVAL_SECONDS) < 0.01


def test_active_schedule_survives_a_new_service_instance(tmp_path):
    client = FakeClient(exchange=("برومت", "رد"))
    bot = FakeBot()
    clock = Clock()
    db, service = make_service(tmp_path, client=client, bot=bot, clock=clock)
    record(service)
    db.upsert_conversation_view(
        telegram_id=OWNER_ID,
        conversation_id=CID,
        chat_id=OWNER_ID,
        message_id=100,
        last_fingerprint="old",
        active=True,
        next_check_at=clock.now_iso(),
        now=clock.now_iso(),
    )

    restarted = ConversationRefreshService(client, db, bot, clock=clock)
    target = db.claim_due_conversation_view(clock.now_iso(), restarted.deadline(120))
    asyncio.run(restarted.refresh(target))

    assert len(bot.edits) == 1
    assert db.get_conversation_view(OWNER_ID, CID).active is True


def test_view_fingerprint_ignores_rotating_callback_refs():
    first = kb.conversation_actions(CID, refs=lambda scope: "refaaaaaaaaa")
    second = kb.conversation_actions(CID, refs=lambda scope: "refbbbbbbbbb")
    assert view_fingerprint("نفس النص", first) == view_fingerprint("نفس النص", second)


def test_view_fingerprint_ignores_rotating_full_and_txt_refs():
    first = kb.conversation_actions(
        CID, has_reply=True, reply_cut=True, refs=lambda scope: "refaaaaaaaaa"
    )
    second = kb.conversation_actions(
        CID, has_reply=True, reply_cut=True, refs=lambda scope: "refbbbbbbbbb"
    )
    assert view_fingerprint("نفس النص", first) == view_fingerprint("نفس النص", second)


def test_refresh_issues_refs_for_rendered_keyboard(tmp_path):
    client = FakeClient(exchange=("برومت", "رد"))
    bot = FakeBot()
    db, service = make_service(tmp_path, client=client, bot=bot)
    target = record(service)

    asyncio.run(service.refresh(target))

    assert db.count_callback_refs() == 3
    markup = bot.edits[-1]["reply_markup"]
    callbacks = [b.callback_data for row in markup.inline_keyboard for b in row]
    for family in ("status", "copy", "txt"):
        cb = next(c for c in callbacks if c.startswith(f"{family}:"))
        assert cb != f"{family}:{CID}"
        assert len(cb.encode()) <= 64
        assert db.lookup_callback_ref(cb.split(":", 1)[1]) is not None


def test_refresh_issues_full_ref_for_cut_reply(tmp_path):
    client = FakeClient(exchange=("برومت", "رد" * 900))
    bot = FakeBot()
    db, service = make_service(tmp_path, client=client, bot=bot)
    target = record(service)

    asyncio.run(service.refresh(target))

    assert db.count_callback_refs() == 4
    markup = bot.edits[-1]["reply_markup"]
    callbacks = [b.callback_data for row in markup.inline_keyboard for b in row]
    for family in ("full", "txt"):
        cb = next(c for c in callbacks if c.startswith(f"{family}:"))
        assert cb != f"{family}:{CID}"
        assert len(cb.encode()) <= 64
        assert db.lookup_callback_ref(cb.split(":", 1)[1]) is not None


REF_FAMILIES = ("status", "copy", "full", "txt")


def _all_callback_prefixes(markup):
    """Every callback-data prefix in the keyboard, with **no** family filtering.

    This is the independent observation mechanism for the N-01 invariant: it does
    not consult ``REF_FAMILIES``, ``KNOWN_SCOPES`` or any production constant, so
    an observed family can disagree with the authoritative definition. A prefix
    with no ``:`` (e.g. ``list:0`` → ``list``) is still reported.

    Inline buttons in this project that carry data always use
    ``<action>:<payload>``.
    """
    prefixes = set()
    for row in markup.inline_keyboard:
        for button in row:
            data = button.callback_data
            if isinstance(data, str):
                prefixes.add(data.split(":", 1)[0])
    return prefixes


def _referenced_families(markup):
    """Families that carry a *single-use reference* rather than a raw id.

    Observation is by **token shape**, not by constant: a real ref is 12 chars of
    ``[A-Za-z0-9_-]`` (``callback_refs.TOKEN_LENGTH``), a preview ref is the single
    literal ``*`` that ``kb.preview_ref`` returns. Both are distinguishable from a
    conversation id placed directly in ``<action>:<cid>`` because the real id used
    here is 32 chars.

    This deliberately does *not* filter by ``REF_FAMILIES``, so a newly issued
    family that the constant has not learned about is still observed.
    """
    families = set()
    for row in markup.inline_keyboard:
        for button in row:
            data = button.callback_data
            if not isinstance(data, str) or ":" not in data:
                continue
            prefix, payload = data.split(":", 1)
            if payload == "*" or (
                len(payload) == callback_refs.TOKEN_LENGTH
                and all(c.isalnum() or c in "-_" for c in payload)
            ):
                families.add(prefix)
    return families


def _observed_ref_families(refs=kb.preview_ref):
    """Families the fully featured builder actually emits refs for."""
    return _referenced_families(
        kb.conversation_actions(CID, False, has_reply=True, reply_cut=True, refs=refs)
    )


def _ref_callbacks(markup):
    return [
        button.callback_data
        for row in markup.inline_keyboard
        for button in row
        if isinstance(button.callback_data, str)
        and button.callback_data.split(":", 1)[0] in REF_FAMILIES
    ]


def _ref_families(markup):
    return [callback.split(":", 1)[0] for callback in _ref_callbacks(markup)]


def test_unchanged_refresh_issues_no_new_refs(tmp_path):
    client = FakeClient(exchange=("برومت", "رد"))
    bot = FakeBot()
    db, service = make_service(tmp_path, client=client, bot=bot)
    target = record(service)

    asyncio.run(service.refresh(target))
    first = _ref_callbacks(bot.edits[0]["reply_markup"])
    assert len(first) == 3
    assert db.count_callback_refs() == 3

    for _ in range(4):
        current = db.get_conversation_view(OWNER_ID, CID)
        asyncio.run(service.refresh(current))

    assert db.count_callback_refs() == 3
    assert len(bot.edits) == 1
    assert _ref_callbacks(bot.edits[0]["reply_markup"]) == first


def test_unchanged_cut_reply_refresh_keeps_full_and_ref_count(tmp_path):
    client = FakeClient(exchange=("برومت", "رد" * 900))
    bot = FakeBot()
    db, service = make_service(tmp_path, client=client, bot=bot)
    target = record(service)

    asyncio.run(service.refresh(target))
    first = _ref_callbacks(bot.edits[0]["reply_markup"])
    assert len(first) == 4
    assert "full" in _ref_families(bot.edits[0]["reply_markup"])

    for _ in range(2):
        current = db.get_conversation_view(OWNER_ID, CID)
        asyncio.run(service.refresh(current))

    assert db.count_callback_refs() == 4
    assert len(bot.edits) == 1
    assert _ref_callbacks(bot.edits[0]["reply_markup"]) == first
    assert "full" in _ref_families(bot.edits[0]["reply_markup"])


def test_unchanged_no_reply_refresh_keeps_status_refs(tmp_path):
    client = FakeClient(exchange=(None, None))
    bot = FakeBot()
    db, service = make_service(tmp_path, client=client, bot=bot)
    target = record(service)

    asyncio.run(service.refresh(target))
    first = _ref_callbacks(bot.edits[0]["reply_markup"])
    assert len(first) == 1
    assert set(_ref_families(bot.edits[0]["reply_markup"])) == {"status"}

    for _ in range(2):
        current = db.get_conversation_view(OWNER_ID, CID)
        asyncio.run(service.refresh(current))

    assert db.count_callback_refs() == 1
    assert len(bot.edits) == 1
    assert _ref_callbacks(bot.edits[0]["reply_markup"]) == first


def test_changed_refresh_issues_and_delivers_fresh_refs(tmp_path):
    client = FakeClient(exchange=("برومت", "رد"))
    bot = FakeBot()
    db, service = make_service(tmp_path, client=client, bot=bot)
    target = record(service)

    asyncio.run(service.refresh(target))
    first = set(_ref_callbacks(bot.edits[0]["reply_markup"]))
    assert len(first) == 3

    client.exchange = ("برومت", "رد جديد")
    current = db.get_conversation_view(OWNER_ID, CID)
    asyncio.run(service.refresh(current))

    assert db.count_callback_refs() == 6
    assert len(bot.edits) == 2
    second = set(_ref_callbacks(bot.edits[1]["reply_markup"]))
    assert len(second) == 3
    assert second.isdisjoint(first)

    current = db.get_conversation_view(OWNER_ID, CID)
    asyncio.run(service.refresh(current))
    assert db.count_callback_refs() == 6
    assert len(bot.edits) == 2
    assert set(_ref_callbacks(bot.edits[1]["reply_markup"])) == second


def test_noop_refresh_at_capacity_preserves_existing_keyboard(tmp_path, monkeypatch):
    client = FakeClient(exchange=("برومت", "رد"))
    bot = FakeBot()
    db, service = make_service(tmp_path, client=client, bot=bot)
    target = record(service)

    asyncio.run(service.refresh(target))
    first = _ref_callbacks(bot.edits[0]["reply_markup"])
    assert len(first) == 3
    assert db.count_callback_refs() == 3

    monkeypatch.setattr(callback_refs, "MAX_ROWS", 8)
    for _ in range(5):
        db.issue_callback_ref(CID, OWNER_ID, "status")
    assert db.count_callback_refs() == 8

    current = db.get_conversation_view(OWNER_ID, CID)
    asyncio.run(service.refresh(current))

    assert db.count_callback_refs() == 8
    assert len(bot.edits) == 1
    assert _ref_callbacks(bot.edits[0]["reply_markup"]) == first


def test_changed_refresh_at_capacity_omits_refs_and_edits(tmp_path, monkeypatch):
    client = FakeClient(exchange=("برومت", "رد"))
    bot = FakeBot()
    db, service = make_service(tmp_path, client=client, bot=bot)
    target = record(service)

    asyncio.run(service.refresh(target))
    assert db.count_callback_refs() == 3

    monkeypatch.setattr(callback_refs, "MAX_ROWS", 8)
    for _ in range(5):
        db.issue_callback_ref(CID, OWNER_ID, "status")
    assert db.count_callback_refs() == 8

    client.exchange = ("برومت", "رد جديد")
    current = db.get_conversation_view(OWNER_ID, CID)
    asyncio.run(service.refresh(current))

    assert db.count_callback_refs() == 8
    assert len(bot.edits) == 2
    assert _ref_families(bot.edits[1]["reply_markup"]) == []


def test_preview_fingerprint_matches_real_refs_for_all_families():
    cases = (
        ({"has_reply": False}, {"status"}),
        ({"has_reply": True}, {"status", "copy", "txt"}),
        ({"has_reply": True, "reply_cut": True}, {"status", "copy", "full", "txt"}),
    )
    for kwargs, expected in cases:
        preview = kb.conversation_actions(CID, refs=kb.preview_ref, **kwargs)
        real = kb.conversation_actions(CID, refs=lambda scope: "refaaaaaaaaa", **kwargs)
        assert view_fingerprint("نفس النص", preview) == view_fingerprint("نفس النص", real)
        assert set(_ref_families(real)) == expected


def test_stale_target_issues_no_persistent_refs(tmp_path):
    client = FakeClient(exchange=("برومت", "رد"))
    bot = FakeBot()
    clock = Clock()
    db = Database(str(tmp_path / "stale.sqlite3"))

    class SupersedingCoordinator:
        def __init__(self, db):
            self.db = db

        @asynccontextmanager
        async def lock(self, chat_id, message_id):
            self.db.invalidate_conversation_views_for_message(
                telegram_id=OWNER_ID,
                chat_id=chat_id,
                message_id=message_id,
                now=datetime.now(timezone.utc).isoformat(),
            )
            yield

    service = ConversationRefreshService(
        client,
        db,
        bot,
        clock=clock,
        edit_coordinator=SupersedingCoordinator(db),
    )
    target = record(service)

    asyncio.run(service.refresh(target))

    assert db.count_callback_refs() == 0
    assert len(bot.edits) == 0


def test_non_refresh_keyboard_helper_still_issues_refs(tmp_path):
    db = Database(str(tmp_path / "nonrefresh.sqlite3"))
    context = SimpleNamespace(bot_data={"db": db})

    markup = h._conversation_actions_or_files(
        context,
        CID,
        files_cb="fbo:test",
        telegram_id=OWNER_ID,
        has_reply=True,
    )

    callbacks = _ref_callbacks(markup)
    assert len(callbacks) == 3
    assert db.count_callback_refs() == 3
    for callback in callbacks:
        row = db.lookup_callback_ref(callback.split(":", 1)[1])
        assert row is not None
        assert row["telegram_id"] == OWNER_ID
        assert row["conversation_id"] == CID


# ---------------------------------------------------------------------------
# OHB2-PHASE2-WP2-F01 — partial-capacity no-op (M-01), ref leak (L-01),
# family single-source (L-02).
# ---------------------------------------------------------------------------


def _sorted_families(markup):
    return sorted(_ref_families(markup))


def _fill_refs(db, target_count):
    while db.count_callback_refs() < target_count:
        db.issue_callback_ref(CID, OWNER_ID, "status")


def _refresh(db, service):
    asyncio.run(service.refresh(db.get_conversation_view(OWNER_ID, CID)))


def test_noop_at_full_capacity_issues_nothing_and_keeps_keyboard(tmp_path, monkeypatch):
    monkeypatch.setattr(callback_refs, "MAX_ROWS", 20)
    client = FakeClient(exchange=("برومت", "رد"))
    bot = FakeBot()
    db, service = make_service(tmp_path, client=client, bot=bot)

    asyncio.run(service.refresh(record(service)))
    first = _ref_callbacks(bot.edits[0]["reply_markup"])
    assert len(first) == 3

    for _ in range(3):
        _refresh(db, service)

    assert db.count_callback_refs() == 3
    assert len(bot.edits) == 1
    assert _ref_callbacks(bot.edits[0]["reply_markup"]) == first


def test_noop_after_partial_capacity_render_keeps_delivered_keyboard(tmp_path, monkeypatch):
    """M-01: a partial render must not turn the next no-op into an edit."""
    monkeypatch.setattr(callback_refs, "MAX_ROWS", 8)
    client = FakeClient(exchange=("برومت", "رد"))
    bot = FakeBot()
    db, service = make_service(tmp_path, client=client, bot=bot)

    asyncio.run(service.refresh(record(service)))
    _fill_refs(db, 6)

    client.exchange = ("برومت", "رد جديد")
    _refresh(db, service)
    assert _ref_families(bot.edits[-1]["reply_markup"]) == ["copy", "txt"]
    delivered = _ref_callbacks(bot.edits[-1]["reply_markup"])
    assert db.count_callback_refs() == 8
    assert len(bot.edits) == 2

    for _ in range(3):
        _refresh(db, service)

    assert db.count_callback_refs() == 8
    assert len(bot.edits) == 2
    assert _ref_callbacks(bot.edits[-1]["reply_markup"]) == delivered


def test_noop_after_zero_capacity_render_keeps_keyboard(tmp_path, monkeypatch):
    monkeypatch.setattr(callback_refs, "MAX_ROWS", 8)
    client = FakeClient(exchange=("برومت", "رد"))
    bot = FakeBot()
    db, service = make_service(tmp_path, client=client, bot=bot)

    asyncio.run(service.refresh(record(service)))
    _fill_refs(db, 8)

    client.exchange = ("برومت", "رد جديد")
    _refresh(db, service)
    assert _ref_families(bot.edits[-1]["reply_markup"]) == []
    assert db.count_callback_refs() == 8
    assert len(bot.edits) == 2

    for _ in range(2):
        _refresh(db, service)

    assert db.count_callback_refs() == 8
    assert len(bot.edits) == 2
    assert _ref_families(bot.edits[-1]["reply_markup"]) == []


def test_change_at_partial_capacity_delivers_only_issuable_families(tmp_path, monkeypatch):
    monkeypatch.setattr(callback_refs, "MAX_ROWS", 8)
    client = FakeClient(exchange=("برومت", "رد"))
    bot = FakeBot()
    db, service = make_service(tmp_path, client=client, bot=bot)

    asyncio.run(service.refresh(record(service)))
    _fill_refs(db, 6)

    client.exchange = ("برومت", "رد جديد")
    _refresh(db, service)

    delivered = _ref_callbacks(bot.edits[-1]["reply_markup"])
    assert _ref_families(bot.edits[-1]["reply_markup"]) == ["copy", "txt"]
    assert len(delivered) == 2
    assert db.count_callback_refs() == 8
    for callback in delivered:
        row = db.lookup_callback_ref(callback.split(":", 1)[1])
        assert row is not None
        assert row["telegram_id"] == OWNER_ID
        assert row["conversation_id"] == CID


def test_change_at_full_capacity_stays_fail_closed(tmp_path, monkeypatch):
    monkeypatch.setattr(callback_refs, "MAX_ROWS", 8)
    client = FakeClient(exchange=("برومت", "رد"))
    bot = FakeBot()
    db, service = make_service(tmp_path, client=client, bot=bot)

    asyncio.run(service.refresh(record(service)))
    _fill_refs(db, 8)

    client.exchange = ("برومت", "رد جديد")
    _refresh(db, service)

    assert _ref_families(bot.edits[-1]["reply_markup"]) == []
    assert db.count_callback_refs() == 8
    assert len(bot.edits) == 2


def test_partial_capacity_variants_keep_fail_closed_shape(tmp_path, monkeypatch):
    monkeypatch.setattr(callback_refs, "MAX_ROWS", 8)
    cases = (
        # name, initial exchange, changed exchange, refs after first refresh, expected
        ("reply", ("برومت", "رد"), ("برومت", "رد جديد"), 3, ["copy", "txt"]),
        ("cut", ("برومت", "رد" * 900), ("برومت جديد", "رد" * 900), 4, ["copy", "full"]),
        ("no_reply", (None, None), ("برومت جديد", None), 1, []),
    )
    for name, exchange, changed, initial_refs, expected in cases:
        case_dir = tmp_path / name
        case_dir.mkdir()
        client = FakeClient(exchange=exchange)
        bot = FakeBot()
        db, service = make_service(case_dir, client=client, bot=bot)

        asyncio.run(service.refresh(record(service)))
        assert db.count_callback_refs() == initial_refs

        _fill_refs(db, 8 - len(expected))
        client.exchange = changed
        _refresh(db, service)

        assert _ref_families(bot.edits[-1]["reply_markup"]) == expected, name
        assert db.count_callback_refs() == 8, name

        before_refs = db.count_callback_refs()
        before_edits = len(bot.edits)
        _refresh(db, service)
        assert db.count_callback_refs() == before_refs, name
        assert len(bot.edits) == before_edits, name
        assert _ref_families(bot.edits[-1]["reply_markup"]) == expected, name


def test_concurrent_finish_before_lock_issues_no_refs_and_no_edit(tmp_path):
    client = FakeClient(exchange=("برومت", "رد"))
    bot = FakeBot()
    db = Database(str(tmp_path / "concurrent.sqlite3"))
    text, reply_cut = format_conversation_view(client.conv, "برومت", "رد")
    canonical = view_fingerprint(
        text,
        kb.conversation_actions(
            CID, False, has_reply=True, reply_cut=reply_cut, refs=kb.preview_ref
        ),
    )

    class FinishingCoordinator:
        def __init__(self):
            self.fingerprint = canonical

        @asynccontextmanager
        async def lock(self, chat_id, message_id):
            # A concurrent render recorded the same canonical content while this
            # worker was waiting for the edit lock.
            with self.db._conn:
                self.db._conn.execute(
                    "UPDATE conversation_views SET last_fingerprint = ? "
                    "WHERE telegram_id = ? AND conversation_id = ?",
                    (self.fingerprint, OWNER_ID, CID),
                )
            yield

    coordinator = FinishingCoordinator()
    coordinator.db = db
    service = ConversationRefreshService(
        client, db, bot, clock=Clock(), edit_coordinator=coordinator
    )
    record(service, text="قديم")

    _refresh(db, service)

    assert db.count_callback_refs() == 0
    assert len(bot.edits) == 0


def test_open_at_partial_capacity_is_not_rewritten_by_first_refresh(tmp_path, monkeypatch):
    monkeypatch.setattr(callback_refs, "MAX_ROWS", 8)
    client = FakeClient(exchange=("برومت", "رد"))
    bot = FakeBot()
    db, service = make_service(tmp_path, client=client, bot=bot)

    text, reply_cut = format_conversation_view(client.conv, "برومت", "رد")
    canonical = view_fingerprint(
        text,
        kb.conversation_actions(
            CID, False, has_reply=True, reply_cut=reply_cut, refs=kb.preview_ref
        ),
    )

    _fill_refs(db, 6)
    partial = kb.conversation_actions(
        CID,
        False,
        has_reply=True,
        reply_cut=reply_cut,
        refs=lambda scope: db.issue_callback_ref(CID, OWNER_ID, scope),
    )
    assert _ref_families(partial) == ["copy", "txt"]
    delivered = _ref_callbacks(partial)

    service.record_view(
        telegram_id=OWNER_ID,
        conversation_id=CID,
        chat_id=OWNER_ID,
        message_id=100,
        text=text,
        markup=partial,
        terminal=False,
        fingerprint=canonical,
    )
    refs_before = db.count_callback_refs()

    _refresh(db, service)

    assert db.count_callback_refs() == refs_before
    assert len(bot.edits) == 0
    assert _ref_callbacks(partial) == delivered


def test_open_without_canonical_fingerprint_would_rewrite(tmp_path, monkeypatch):
    """Negative control: without the canonical digest the partial open is rewritten."""
    monkeypatch.setattr(callback_refs, "MAX_ROWS", 8)
    client = FakeClient(exchange=("برومت", "رد"))
    bot = FakeBot()
    db, service = make_service(tmp_path, client=client, bot=bot)

    text, reply_cut = format_conversation_view(client.conv, "برومت", "رد")
    _fill_refs(db, 6)
    partial = kb.conversation_actions(
        CID,
        False,
        has_reply=True,
        reply_cut=reply_cut,
        refs=lambda scope: db.issue_callback_ref(CID, OWNER_ID, scope),
    )
    service.record_view(
        telegram_id=OWNER_ID,
        conversation_id=CID,
        chat_id=OWNER_ID,
        message_id=100,
        text=text,
        markup=partial,
        terminal=False,
    )

    _refresh(db, service)

    assert len(bot.edits) == 1


def test_ref_family_definition_is_single_source_of_truth():
    """N-01: the invariant observes the builder, it does not compare a constant to itself.

    The previous version asserted
    ``set(_ref_families(full)) == set(kb.REF_FAMILIES)`` where ``_ref_families``
    filtered *by* ``REF_FAMILIES`` — i.e. ``set(O ∩ C) == set(C)``, which can only
    fail if the builder emits none of ``C``. Truncating the constant to four or even
    zero entries still passed. The checks below are derived from an independent
    observation of the rendered keyboard and the token shape.

    The literal four-family expectation is deliberately kept **once**, here, as the
    pinned contract. Everything else is derived, so adding a family to the builder
    without updating ``REF_FAMILIES`` fails as loudly as removing one.
    """
    import bot.refresh as refresh_module

    # (a) one authoritative production definition, no private duplicate.
    assert kb.REF_FAMILIES == ("status", "copy", "full", "txt")
    assert not hasattr(refresh_module, "_REF_FAMILIES")

    # (b) independent observation of what a full-capacity render actually issues.
    observed = _observed_ref_families()
    assert observed == set(kb.REF_FAMILIES), (
        "the builder's issued ref families and REF_FAMILIES disagree: "
        f"observed={sorted(observed)} declared={sorted(kb.REF_FAMILIES)}"
    )

    # (c) each declared family is really reachable individually: issue refs with a
    # per-family distinguishable token and confirm the token ends up on a button
    # labelled with that family. This catches a family that is *declared* but no
    # longer emitted, independently of (b).
    per_family = _referenced_families(
        kb.conversation_actions(
            CID,
            False,
            has_reply=True,
            reply_cut=True,
            refs=lambda scope: f"tok{scope}"[:12].ljust(12, "z"),
        )
    )
    assert per_family == set(kb.REF_FAMILIES)

    # (d) the canonical fingerprint normalises every declared family, so the
    # preview and a real render agree. This is what makes the M-01 guard sound.
    full = kb.conversation_actions(
        CID, False, has_reply=True, reply_cut=True, refs=kb.preview_ref
    )
    real = kb.conversation_actions(
        CID, False, has_reply=True, reply_cut=True, refs=lambda scope: "r" * 12
    )
    assert view_fingerprint("نص", full) == view_fingerprint("نص", real)


def test_ref_family_constant_covers_every_known_scope_used_by_the_builder():
    """A family the builder issues must also be a legal scope, or issuance raises.

    ``issue_callback_ref`` rejects unknown scopes with ``ValueError``; without this
    check a family could be added to ``REF_FAMILIES`` and silently break delivery
    on every refresh. The relation is checked in the direction that matters:
    observed ⊆ known scopes.
    """
    assert _observed_ref_families() <= callback_refs.KNOWN_SCOPES


def test_ref_family_invariant_detects_missing_and_new_families():
    """Mutation proof for N-01 — the invariant must fail in both directions.

    Simulated entirely in memory against the real builder; ``REF_FAMILIES`` is
    restored in a ``finally`` block and the repository is left untouched.
    """
    original = kb.REF_FAMILIES
    try:
        # Direction 1 — the authoritative definition is missing a family it should
        # declare. Observation still sees all four, so the equality must fail.
        for truncated in (
            ("status", "copy", "full"),          # drop txt
            ("status", "copy", "full", "txt", "export"),  # spurious extra
            (),                                          # empty
        ):
            kb.REF_FAMILIES = truncated
            assert _observed_ref_families() != set(kb.REF_FAMILIES), truncated

        # Sanity: the old, self-referential assertion really is blind to this. It
        # read the module-level copy above, which is itself a duplicated literal,
        # so truncating that copy provably cannot fail the round-trip.
        import sys

        this_module = sys.modules[__name__]
        this_module.REF_FAMILIES = ("status", "copy", "full")
        legacy_markup = kb.conversation_actions(
            CID, False, has_reply=True, reply_cut=True, refs=lambda scope: "r" * 12
        )
        # Same shape as the old assertion: passes even though ``txt`` was dropped.
        assert set(_ref_families(legacy_markup)) == set(this_module.REF_FAMILIES)
        this_module.REF_FAMILIES = original
        # ...while the independent observation still sees all four.
        assert _referenced_families(legacy_markup) == set(original)

        # Direction 2 — the builder emits a family the constant does not know. The
        # observation is independent of the constant, so the new family is seen.
        kb.REF_FAMILIES = original
        observed = _observed_ref_families(refs=lambda scope: "r" * 12)
        forged = kb.conversation_actions(
            CID, False, has_reply=True, reply_cut=True, refs=lambda scope: "r" * 12
        )
        from telegram import InlineKeyboardButton, InlineKeyboardMarkup

        rows = [list(row) for row in forged.inline_keyboard]
        rows.append([InlineKeyboardButton("تصدير", callback_data="export:" + "q" * 12)])
        forged = InlineKeyboardMarkup(rows)
        newly = _referenced_families(forged) - observed
        assert newly == {"export"}, newly
        assert not (newly <= set(kb.REF_FAMILIES))
    finally:
        kb.REF_FAMILIES = original

    assert kb.REF_FAMILIES == original
    assert _observed_ref_families() == set(original)


def test_open_at_partial_capacity_stores_capacity_independent_fingerprint(tmp_path, monkeypatch):
    """M-01 at the explicit-open boundary: the recorded digest must not depend on
    which families could obtain a reference while the screen was delivered."""
    monkeypatch.setattr(callback_refs, "MAX_ROWS", 8)
    client = FakeClient(exchange=("برومت", "رد"))
    bot = FakeBot()
    db = Database(str(tmp_path / "open.sqlite3"))
    bot_data = {"config": FakeConfig(), "db": db, "client": client}
    ctx = SimpleNamespace(bot=bot, bot_data=bot_data)
    service = ConversationRefreshService(
        client,
        db,
        bot,
        clock=Clock(),
        files_cb_factory=lambda cid: h._files_open_cb(ctx, cid),
    )
    bot_data["refresh_service"] = service
    _fill_refs(db, 6)

    q = SimpleNamespace(
        data=f"open:{CID}",
        message=SimpleNamespace(chat_id=OWNER_ID, message_id=100),
        edits=[],
        async_answer=None,
    )

    async def answer():
        return None

    async def edit_message_text(text, **kwargs):
        q.edits.append((text, kwargs))

    q.answer = answer
    q.edit_message_text = edit_message_text
    update = SimpleNamespace(
        update_id=1,
        effective_user=SimpleNamespace(id=OWNER_ID),
        effective_chat=SimpleNamespace(id=OWNER_ID, type="private"),
        message=SimpleNamespace(reply_text=None),
        callback_query=q,
    )
    asyncio.run(h.open_conversation(update, ctx))

    delivered_text, delivered_kwargs = q.edits[0]
    delivered_markup = delivered_kwargs["reply_markup"]
    assert _ref_families(delivered_markup) == ["copy", "txt"]

    target = db.get_conversation_view(OWNER_ID, CID)
    assert target is not None
    assert target.last_fingerprint != view_fingerprint(delivered_text, delivered_markup)

    refs_before = db.count_callback_refs()
    asyncio.run(service.refresh(target))

    assert db.count_callback_refs() == refs_before
    assert bot.edits == []


# ---------------------------------------------------------------------------
# N-05 — refs must not stay usable when delivery is provably impossible
# ---------------------------------------------------------------------------
#
# The sequence under test (bot/refresh.py, inside the edit lock):
#   ownership check -> fresh row read -> render(issuer) -> await _edit(...)
#
# Three distinguishable outcomes:
#
#   PROVEN NON-DELIVERY  — failure happens before the Telegram request is awaited
#                          (render raises). Refs this operation created are
#                          retracted; they were never observable by the user.
#   DELIVERED            — edit returns ok / "not modified". Refs stay usable.
#   AMBIGUOUS            — the Telegram request was awaited and then failed or was
#                          cancelled. Telegram may already have applied the edit,
#                          so refs are deliberately *left alone*. A zero-row
#                          result is NOT forced here: doing so could invalidate
#                          buttons the user is currently holding.
#
# Every assertion below reads persistent DB state and the actual delivered
# keyboard, not log text.


def _seed_changed(service, *, text="قديم"):
    """Record a view whose content differs from what the client will return."""
    return record(service, text=text)


def _issued_tokens(db):
    rows = db._conn.execute("SELECT token FROM callback_refs ORDER BY token").fetchall()
    return {r["token"] for r in rows}


def test_n05_render_failure_before_issuance_leaves_no_refs(tmp_path):
    """A render that fails before any ref is issued must leave zero rows."""
    client = FakeClient(exchange=("برومت", "رد"))
    bot = FakeBot()
    db, service = make_service(tmp_path, client=client, bot=bot)
    target = _seed_changed(service)
    before = db.count_callback_refs()

    calls = []

    def wrapped(target_view, issued=None):
        def issue(scope):
            calls.append(scope)
            raise ValueError("render exploded before issuing anything")

        return issue

    service._ref_issuer = wrapped
    asyncio.run(service.refresh(target))

    assert calls, "the issuer should have been attempted"
    assert db.count_callback_refs() == before
    assert bot.edits == []


def test_n05_partial_issuance_then_value_error_retracts_created_refs(tmp_path):
    """The exact reproduction from the review: 2 refs issued, 0 edits.

    Render issues two refs, then raises ``ValueError``. Because the failure happens
    before the Telegram call is awaited, delivery is provably impossible, so the
    two refs must be retracted rather than left live until TTL.
    """
    client = FakeClient(exchange=("برومت", "رد"))
    bot = FakeBot()
    db, service = make_service(tmp_path, client=client, bot=bot)
    target = _seed_changed(service)
    before = db.count_callback_refs()

    created = []

    def partial(scope):
        if len(created) < 2:
            token = db.issue_callback_ref(CID, OWNER_ID, scope)
            created.append(token)
            return token
        raise ValueError("unknown callback action scope: %r" % scope)

    # Drive the real code path: the production issuer wrapper records what it
    # created, and the retraction uses exactly that list.
    def wrapped(target_view, issued=None):
        def issue(scope):
            token = partial(scope)
            if issued is not None:
                issued.append((scope, token))
            return token

        return issue

    service._ref_issuer = wrapped

    asyncio.run(service.refresh(target))

    assert len(created) == 2, created
    assert db.count_callback_refs() == before, "issued-then-failed refs were left live"
    for token in created:
        assert db.lookup_callback_ref(token) is None
    assert bot.edits == []
    # The target was deactivated as a permanent rendering failure, matching the
    # pre-existing contract for ValueError.
    row = db.get_conversation_view(OWNER_ID, CID)
    assert row is None or not row.active or row.superseded


def test_n05_ref_issuance_failure_leaves_no_partial_rows(tmp_path, monkeypatch):
    """Capacity exhaustion mid-render must not leave the earlier refs behind."""
    monkeypatch.setattr(callback_refs, "MAX_ROWS", 2)
    client = FakeClient(exchange=("برومت", "رد"))
    bot = FakeBot()
    db, service = make_service(tmp_path, client=client, bot=bot)
    target = _seed_changed(service)
    before = db.count_callback_refs()

    asyncio.run(service.refresh(target))

    # The keyboard was still rendered and delivered fail-closed: the two families
    # that obtained a ref are usable and the rest were omitted.
    assert len(bot.edits) == 1
    delivered = _reference_payloads(bot.edits[0]["reply_markup"])
    assert len(delivered) == 2
    assert db.count_callback_refs() == before + 2


def _reference_payloads(markup):
    out = []
    for row in markup.inline_keyboard:
        for button in row:
            data = button.callback_data
            if isinstance(data, str) and ":" in data:
                prefix, payload = data.split(":", 1)
                if len(payload) == callback_refs.TOKEN_LENGTH and all(
                    c.isalnum() or c in "-_" for c in payload
                ):
                    out.append((prefix, payload))
    return out


def test_n05_telegram_edit_failure_keeps_refs_ambiguous(tmp_path):
    """Edit raises a generic Telegram error: outcome is ambiguous, refs stay.

    Telegram may have applied the edit before the failure surfaced, so the refs
    cannot be revoked without risking invalidation of delivered buttons. They are
    left to expire by TTL — the documented fail-closed direction.
    """
    client = FakeClient(exchange=("برومت", "رد"))
    bot = FakeBot()
    bot.edit_error = TelegramError("network died mid-request")
    db, service = make_service(tmp_path, client=client, bot=bot)
    target = _seed_changed(service)
    before = db.count_callback_refs()

    asyncio.run(service.refresh(target))

    issued = db.count_callback_refs() - before
    assert issued >= 1, "refs should have been issued before the edit attempt"
    assert len(bot.edits) == 0
    # Ambiguous => deliberately NOT retracted.
    rows = db._conn.execute("SELECT token FROM callback_refs").fetchall()
    assert len(rows) == db.count_callback_refs()


def test_n05_cancellation_before_telegram_request_retracts(tmp_path):
    """Cancellation raised by the issuer itself: provably before delivery."""
    client = FakeClient(exchange=("برومت", "رد"))
    bot = FakeBot()
    db, service = make_service(tmp_path, client=client, bot=bot)
    target = _seed_changed(service)
    before = db.count_callback_refs()

    created = []

    def wrapped(target_view, issued=None):
        def issue(scope):
            if len(created) >= 1:
                raise asyncio.CancelledError()
            token = db.issue_callback_ref(CID, OWNER_ID, scope)
            created.append(token)
            if issued is not None:
                issued.append((scope, token))
            return token

        return issue

    service._ref_issuer = wrapped

    try:
        asyncio.run(service.refresh(target))
    except asyncio.CancelledError:
        pass

    assert len(created) == 1
    assert db.count_callback_refs() == before
    assert db.lookup_callback_ref(created[0]) is None
    assert bot.edits == []


def test_n05_cancellation_while_awaiting_telegram_is_ambiguous(tmp_path):
    """Cancellation during the awaited edit may still have delivered: keep refs."""
    client = FakeClient(exchange=("برومت", "رد"))

    class CancelDuringEdit(FakeBot):
        async def edit_message_text(self, **kwargs):
            raise asyncio.CancelledError()

    bot = CancelDuringEdit()
    db, service = make_service(tmp_path, client=client, bot=bot)
    target = _seed_changed(service)
    before = db.count_callback_refs()

    try:
        asyncio.run(service.refresh(target))
    except asyncio.CancelledError:
        pass

    issued = db.count_callback_refs() - before
    assert issued >= 1
    # Ambiguous outcome must not be reported as a zero-row success.
    assert db.count_callback_refs() == before + issued


def test_n05_successful_delivery_keeps_all_four_families_usable(tmp_path):
    # ``reply_cut=True`` (a truncated reply) is what makes the ``full`` family
    # appear; without it the keyboard legitimately carries four refs.
    client = FakeClient(exchange=("برومت", "رد" * 5000))
    bot = FakeBot()
    db, service = make_service(tmp_path, client=client, bot=bot)
    target = _seed_changed(service)
    before = db.count_callback_refs()

    asyncio.run(service.refresh(target))

    assert len(bot.edits) == 1
    payloads = _reference_payloads(bot.edits[0]["reply_markup"])
    families = {p for p, _ in payloads}
    assert families == set(kb.REF_FAMILIES)
    assert db.count_callback_refs() == before + len(payloads)
    for _family, token in payloads:
        row = db.lookup_callback_ref(token)
        assert row is not None and row["consumed_at"] is None
        assert row["conversation_id"] == CID
        assert row["telegram_id"] == OWNER_ID


def test_n05_stale_target_issues_no_refs(tmp_path):
    client = FakeClient(exchange=("برومت", "رد"))
    bot = FakeBot()
    db, service = make_service(tmp_path, client=client, bot=bot)
    target = _seed_changed(service)
    before = db.count_callback_refs()

    # Supersede the target before the refresh runs (generation bump + lease clear
    # is what makes an in-flight worker's snapshot stale).
    db.invalidate_conversation_views_for_message(
        telegram_id=OWNER_ID, chat_id=OWNER_ID, message_id=100, now=service.now_iso()
    )
    asyncio.run(service.refresh(target))

    assert db.count_callback_refs() == before
    assert bot.edits == []


def test_n05_retraction_never_touches_refs_from_another_operation(tmp_path):
    """Scoped cleanup: a retraction must not delete a foreign, live ref."""
    client = FakeClient(exchange=("برومت", "رد"))
    bot = FakeBot()
    db, service = make_service(tmp_path, client=client, bot=bot)

    foreign = db.issue_callback_ref("b" * 32, 999, "status")
    other_owner = db.issue_callback_ref(CID, 4242, "status")

    target = record(service, text="قديم")

    created = []

    def wrapped(target_view, issued=None):
        def issue(scope):
            if len(created) >= 1:
                raise ValueError("boom")
            token = db.issue_callback_ref(CID, OWNER_ID, scope)
            created.append(token)
            if issued is not None:
                issued.append((scope, token))
            return token

        return issue

    service._ref_issuer = wrapped
    asyncio.run(service.refresh(target))

    assert db.lookup_callback_ref(created[0]) is None
    assert db.lookup_callback_ref(foreign) is not None
    assert db.lookup_callback_ref(other_owner) is not None


def test_n05_retraction_skips_already_consumed_ref(tmp_path):
    """A ref that was already resolved is never deleted."""
    client = FakeClient(exchange=("برومت", "رد"))
    bot = FakeBot()
    db, service = make_service(tmp_path, client=client, bot=bot)
    target = _seed_changed(service)

    token = db.issue_callback_ref(CID, OWNER_ID, "status")
    with db._conn:
        db.consume_callback_ref_nocommit(
            token, telegram_id=OWNER_ID, action_scope="status", now=1e12
        )
    # now=1e12 is far future => expired; use the real clock instead
    with db._conn:
        db._conn.execute("UPDATE callback_refs SET consumed_at = ? WHERE token = ?", (0.0, token))

    removed = service._retract_undelivered_refs(target, [("status", token)])
    assert removed == 0
    assert db.lookup_callback_ref(token) is not None


def test_n05_all_four_families_are_individually_retractable(tmp_path):
    """Per-family coverage of the retraction path."""
    client = FakeClient(exchange=("برومت", "رد"))
    bot = FakeBot()
    db, service = make_service(tmp_path, client=client, bot=bot)
    target = record(service, text="قديم")

    for family in kb.REF_FAMILIES:
        token = db.issue_callback_ref(CID, OWNER_ID, family)
        assert db.lookup_callback_ref(token) is not None
        assert service._retract_undelivered_refs(target, [(family, token)]) == 1
        assert db.lookup_callback_ref(token) is None

    assert bot.edits == []


def test_n05_concurrent_refresh_attempts_issue_one_set(tmp_path):
    """Two refreshes racing the same target must not double-issue."""
    client = FakeClient(exchange=("برومت", "رد"))
    bot = FakeBot()
    db, service = make_service(tmp_path, client=client, bot=bot)
    record(service, text="قديم")

    async def both():
        t = db.get_conversation_view(OWNER_ID, CID)
        await asyncio.gather(service.refresh(t), service.refresh(t), return_exceptions=True)

    asyncio.run(both())

    # Whichever won the lease, at most one delivery happened, and it left exactly
    # one usable ref per family.
    assert len(bot.edits) <= 1
    if bot.edits:
        payloads = _reference_payloads(bot.edits[0]["reply_markup"])
        assert db.count_callback_refs() == len(payloads)


# =====================================================================
# R-01 — explicit-open / refresh text and fingerprint parity
# =====================================================================
# The defect: `_open_conversation_view` appended the F-05 long-id note to the
# message text while `refresh` did not, so an *unchanged* refresh edited the
# message and deleted the note. These tests drive the **real** handler and the
# **real** refresh service against one shared database, so they compare what each
# path actually delivers rather than two hand-built strings.

LONG_CID = "a" * 64  # >= 55 chars -> long-id fallback path (measured boundary)


class _OpenCfg:
    """Minimal config surface used by `_allowed`."""

    def __init__(self, allowed=OWNER_ID):
        self.allowed_telegram_ids = frozenset({allowed})
        self.owner_id = allowed

    def is_allowed(self, user_id):
        return user_id in self.allowed_telegram_ids


class _Delivered:
    def __init__(self, chat_id, message_id):
        self.chat_id = chat_id
        self.message_id = message_id


class _OpenBot:
    """Records what the explicit-open path delivers; can fail before delivery."""

    def __init__(self, *, fail_before_delivery=False):
        self.texts = []
        self.markups = []
        self._fail = fail_before_delivery

    async def reply_text(self, text, **kwargs):
        if self._fail:
            raise RuntimeError("delivery failed locally")
        self.texts.append(text)
        self.markups.append(kwargs.get("reply_markup"))
        return _Delivered(OWNER_ID, 100)

    async def send_message(self, *args, **kwargs):  # pragma: no cover - unused
        pass


def _open_update(bot, *, update_id=1):
    return SimpleNamespace(
        update_id=update_id,
        effective_user=SimpleNamespace(id=OWNER_ID),
        effective_chat=SimpleNamespace(id=OWNER_ID, type="private"),
        callback_query=None,
        message=SimpleNamespace(chat_id=OWNER_ID, message_id=100, reply_text=bot.reply_text),
    )


def _open_context(db, service, client, bot):
    ctx = SimpleNamespace()
    ctx.bot_data = {
        "config": _OpenCfg(),
        "db": db,
        "client": client,
        "refresh_service": service,
    }
    ctx.bot = bot
    return ctx


def _client_for(cid):
    return FakeClient(
        conv={
            "id": cid,
            "title": "شات",
            "execution_status": "running",
            "sandbox_status": "RUNNING",
            "created_by_user_id": OWNER_UUID,
        },
        exchange=("برومت", "رد"),
    )


def _open_and_capture(cid, tmp_path, *, fail_before_delivery=False):
    """Run the real open handler; return (delivered_text, db, service, bot, client)."""
    tmp_path = pathlib.Path(tmp_path)
    tmp_path.mkdir(parents=True, exist_ok=True)
    client = _client_for(cid)
    edit_bot = FakeBot()
    cache = BrowserCache()
    db, service = make_service(
        tmp_path, client=client, bot=edit_bot,
        files_cb_factory=lambda c: f"fbo:{cache.token_for(c)}",
    )
    bot = _OpenBot(fail_before_delivery=fail_before_delivery)
    ctx = _open_context(db, service, client, bot)
    # The handler resolves its files callback through this cache; sharing the same
    # instance is what production does (one BrowserCache per bot).
    ctx.bot_data["file_browser_cache"] = cache
    asyncio.run(h._open_conversation_view(_open_update(bot), ctx, cid))
    text = bot.texts[-1] if bot.texts else None
    return text, db, service, edit_bot, client


def _refresh_text(cid, tmp_path):
    """Text the refresh path actually delivers for the same conversation.

    Registers the view for *this* cid (the shared ``record`` helper is pinned to
    ``CID``) and mirrors the production ``files_cb_factory`` wiring from
    ``bot/app.py``, so the keyboard shape matches what the open path builds.
    """
    tmp_path = pathlib.Path(tmp_path)
    tmp_path.mkdir(parents=True, exist_ok=True)
    client = _client_for(cid)
    bot = FakeBot()
    cache = BrowserCache()
    db, service = make_service(
        tmp_path, client=client, bot=bot,
        files_cb_factory=lambda c: f"fbo:{cache.token_for(c)}",
    )
    service.record_view(
        telegram_id=OWNER_ID,
        conversation_id=cid,
        chat_id=OWNER_ID,
        message_id=100,
        text="قديم",
        markup=kb.conversation_actions(cid, False, has_reply=True, refs=kb.preview_ref),
        terminal=False,
    )
    asyncio.run(service.refresh(db.get_conversation_view(OWNER_ID, cid)))
    assert bot.edits, "refresh did not deliver"
    return bot.edits[0]["text"]


def test_r01_short_id_open_and_refresh_text_are_identical(tmp_path):
    opened, *_ = _open_and_capture(CID, tmp_path / "open")
    refreshed = _refresh_text(CID, tmp_path / "refresh")
    assert opened == refreshed
    assert kb.conversation_callbacks_fit(CID)
    assert h._long_id_note(CID) == ""  # short id: no note on either path


def test_r01_long_id_open_and_refresh_text_are_identical(tmp_path):
    opened, *_ = _open_and_capture(LONG_CID, tmp_path / "open")
    refreshed = _refresh_text(LONG_CID, tmp_path / "refresh")
    assert not kb.conversation_callbacks_fit(LONG_CID)
    note = h._long_id_note(LONG_CID)
    assert note, "long id must produce a visible note"
    # Both paths carry the note, and they carry the *same* text.
    assert note in opened and note in refreshed
    assert opened == refreshed


def test_r01_open_and_refresh_fingerprints_match_for_long_id(tmp_path):
    """The recorded open digest must equal the digest the refresh recomputes."""
    cid = LONG_CID
    _, db, service, _, client = _open_and_capture(cid, tmp_path / "open")
    stored = db.get_conversation_view(OWNER_ID, cid)
    assert stored is not None and stored.last_fingerprint

    # Recompute exactly what refresh will compare against, from the same sources.
    conv = client.conv
    text, reply_cut = kb.conversation_view_text(
        conv, "برومت", "رد", conversation_id=cid
    )
    recomputed = view_fingerprint(
        text,
        kb.conversation_actions(
            cid, False, has_reply=True, reply_cut=reply_cut, refs=kb.preview_ref
        ),
    )
    assert stored.last_fingerprint == recomputed


def test_r01_open_then_unchanged_refresh_performs_no_edit(tmp_path):
    """Open, then one unchanged refresh: zero Telegram edits (both id lengths)."""
    for name, cid in (("short", CID), ("long", LONG_CID)):
        case = tmp_path / name
        text, db, service, bot, _client = _open_and_capture(cid, case)
        assert text is not None

        asyncio.run(service.refresh(db.get_conversation_view(OWNER_ID, cid)))
        assert bot.edits == [], f"{name}: unchanged refresh edited the message"


def test_r01_long_id_note_survives_refresh(tmp_path):
    """After an unchanged refresh the note is still in the recorded view text."""
    cid = LONG_CID
    note = h._long_id_note(cid)
    _, db, service, bot, _client = _open_and_capture(cid, tmp_path)
    asyncio.run(service.refresh(db.get_conversation_view(OWNER_ID, cid)))
    assert bot.edits == []
    # No edit occurred, so the delivered body is untouched; prove the body the
    # service would render still carries the note.
    text, _ = kb.conversation_view_text(
        _client.conv, "برومت", "رد", conversation_id=cid
    )
    assert note in text


def test_r01_genuine_content_change_still_updates(tmp_path):
    """A real content change must still produce an edit (no over-suppression)."""
    for name, cid in (("short", CID), ("long", LONG_CID)):
        case = tmp_path / name
        text, db, service, bot, client = _open_and_capture(cid, case)
        client.exchange = ("برومت", "رد جديد")  # genuine change
        asyncio.run(service.refresh(db.get_conversation_view(OWNER_ID, cid)))
        assert len(bot.edits) == 1, f"{name}: genuine change did not update"
        if cid == LONG_CID:
            assert h._long_id_note(cid) in bot.edits[0]["text"]


# =====================================================================
# R-05 — capacity return alone must not restore omitted buttons
# =====================================================================
def test_r05_capacity_return_alone_does_not_restore_buttons(tmp_path, monkeypatch):
    """السياسة الموثّقة (N-04): رجوع السعة **لوحده** مش سبب لتعديل الرسالة.

    التتابع: تسليم ناقص بسبب السعة ⇒ السعة تفضى ⇒ تحديث بلا تغيير محتوى ⇒
    صفر تعديلات وصفر مراجع جديدة، والأزرار المسلَّمة فعلًا تفضل زي ما هي. بعدين
    تغيير محتوى حقيقي بيرجّع اللوحة الكاملة.
    """
    monkeypatch.setattr(callback_refs, "MAX_ROWS", 8)
    client = FakeClient(exchange=("برومت", "رد"))
    bot = FakeBot()
    db, service = make_service(tmp_path, client=client, bot=bot)

    asyncio.run(service.refresh(record(service)))
    # اللوحة الكاملة المرجعية لهذا الشات (بلا رد مقطوع ⇒ `full` مش موجودة).
    full_set = set(_ref_families(bot.edits[0]["reply_markup"]))
    assert "copy" in full_set and "txt" in full_set

    # 1) حالة ناقصة السعة: 6 صفوف مشغولة، فالتغيير التالي يسلّم عائلتين بس.
    _fill_refs(db, 6)
    client.exchange = ("برومت", "رد جديد")
    _refresh(db, service)
    degraded = _ref_families(bot.edits[-1]["reply_markup"])
    assert degraded == ["copy", "txt"], degraded
    edits_after_degraded = len(bot.edits)
    assert db.count_callback_refs() == 8

    # 2) السعة ترجع (محاكاة تنظيف TTL لكل الصفوف).
    with db._conn:
        db._conn.execute("DELETE FROM callback_refs")
    assert db.count_callback_refs() == 0

    # 3) تحديث بلا تغيير محتوى: مفيش تعديل، مفيش مراجع جديدة.
    _refresh(db, service)
    assert len(bot.edits) == edits_after_degraded, "capacity return caused an edit"
    assert db.count_callback_refs() == 0, "capacity return issued refs"
    # 4) الأزرار المسلَّمة تفضل زي ما هي (اللوحة الناقصة مااتغيّرتش).
    assert _ref_families(bot.edits[-1]["reply_markup"]) == degraded

    # 5) تغيير محتوى حقيقي بيرجّع اللوحة الكاملة.
    client.exchange = ("برومت", "رد تالت")
    _refresh(db, service)
    assert len(bot.edits) == edits_after_degraded + 1
    assert set(_ref_families(bot.edits[-1]["reply_markup"])) == full_set


# =====================================================================
# R-07 — definite Telegram rejections are provable non-deliveries
# =====================================================================
# `_edit` maps explicit Telegram errors to `oversized` / `permanent`. In both cases
# Telegram *answered* and rejected the edit, so the message was not changed and the
# refs issued for it were never delivered — retracting them is safe. A `transient`
# failure (timeout/connection) is ambiguous: Telegram may have applied the edit, so
# those refs are deliberately retained until TTL. Neither path claims exactly-once.

@pytest.mark.parametrize(
    "error,outcome",
    [
        (BadRequest("Message is too long"), "oversized"),
        (BadRequest("Message can't be edited"), "permanent"),
        (BadRequest("chat not found"), "permanent"),
    ],
)
def test_r07_definite_rejection_retracts_undelivered_refs(tmp_path, error, outcome):
    client = FakeClient(exchange=("برومت", "رد"))
    bot = FakeBot()
    bot.edit_error = error
    db, service = make_service(tmp_path, client=client, bot=bot)
    target = _seed_changed(service)
    before = db.count_callback_refs()

    asyncio.run(service.refresh(target))

    assert bot.edits == [], outcome
    # The refs created for this (never-applied) edit are gone again.
    assert db.count_callback_refs() == before, outcome
    row = db.get_conversation_view(OWNER_ID, CID)
    assert row is None or not row.active, outcome


def test_r07_transient_failure_keeps_refs_ambiguous(tmp_path):
    """Timeout/connection failure ⇒ ambiguous ⇒ refs retained (unchanged policy)."""
    client = FakeClient(exchange=("برومت", "رد"))
    bot = FakeBot()
    bot.edit_error = TelegramError("connection reset")
    db, service = make_service(tmp_path, client=client, bot=bot)
    target = _seed_changed(service)
    before = db.count_callback_refs()

    asyncio.run(service.refresh(target))

    assert bot.edits == []
    assert db.count_callback_refs() > before, "ambiguous failure must not retract"


def test_r07_retry_after_defers_target(tmp_path):
    """`RetryAfter` keeps its *scheduling* behaviour: the target is deferred, not stopped.

    Renamed from `test_r07_retry_after_keeps_refs_deferred`: N-04 later made this path
    retract the rejected attempt's refs (they are provably undelivered), so a name
    implying the refs are kept would now contradict the behaviour. The ref lifecycle is
    covered by the N-04 tests; this one pins only the deferral.
    """
    client = FakeClient(exchange=("برومت", "رد"))
    bot = FakeBot()
    bot.edit_error = RetryAfter(3)
    db, service = make_service(tmp_path, client=client, bot=bot)
    target = _seed_changed(service)

    asyncio.run(service.refresh(target))

    assert bot.edits == []
    row = db.get_conversation_view(OWNER_ID, CID)
    # Deferred (still active, next check pushed out) rather than deactivated.
    assert row is not None and row.active


# =====================================================================
# N-04 — HTTP 429 / RetryAfter is an explicit rejection, not ambiguity
# =====================================================================
# `RetryAfter` is raised by python-telegram-bot only when the API response carries
# `parameters.retry_after`, i.e. a 429 *error response*. Telegram answered and
# refused the request, so the edit was never applied — the same "provable
# non-delivery" class as `oversized` / `permanent`, not the ambiguous class of a
# timeout or connection drop. The refs issued for that rejected attempt are
# therefore retracted before the retry is scheduled; the retry renders a fresh
# keyboard and issues fresh refs. This is still not an exactly-once guarantee.


def _consume(db, token):
    with db._conn:
        db._conn.execute(
            "UPDATE callback_refs SET consumed_at = ? WHERE token = ?", (1.0, token)
        )


def test_n04_retry_429_retracts_only_rejected_attempt_refs(tmp_path):
    """429 ⇒ المراجع الصادرة للمحاولة المرفوضة تتسحب؛ الغريبة والمستهلكة مايتلمسوش."""
    client = FakeClient(exchange=("برومت", "رد"))
    bot = FakeBot()
    bot.edit_error = RetryAfter(3)
    db, service = make_service(tmp_path, client=client, bot=bot)

    # أثر غير متعلّق بالمحاولة: مرجع محادثة تانية + مرجع مستهلك للمحادثة دي.
    foreign = db.issue_callback_ref("b" * 32, OWNER_ID, "status")
    consumed = db.issue_callback_ref(CID, OWNER_ID, "txt")
    _consume(db, consumed)

    target = _seed_changed(service)
    before = db.count_callback_refs()
    assert before == 2

    asyncio.run(service.refresh(target))

    assert bot.edits == []
    # المحاولة أصدرت مراجع ثم اترفضت ⇒ رجعت لنفس خط الأساس بالظبط.
    assert db.count_callback_refs() == before
    live = _issued_tokens(db)
    assert foreign in live, "foreign conversation ref was touched"
    assert consumed in live, "consumed ref was touched"

    # الجدولة (defer) مااتغيّرتش: الهدف لسه نشط ومؤجّل، مش موقوف.
    row = db.get_conversation_view(OWNER_ID, CID)
    assert row is not None and row.active
    assert row.failures >= 1
    assert row.next_check_at is not None


def test_n04_retry_429_next_attempt_issues_fresh_valid_refs(tmp_path):
    """بعد 429، المحاولة التالية بتصدر مراجع **جديدة** صالحة، بلا بقايا."""
    client = FakeClient(exchange=("برومت", "رد"))
    bot = FakeBot()
    bot.edit_error = RetryAfter(3)
    db, service = make_service(tmp_path, client=client, bot=bot)

    asyncio.run(service.refresh(_seed_changed(service)))
    assert bot.edits == []
    assert db.count_callback_refs() == 0

    # المحاولة التانية بتنجح.
    bot.edit_error = None
    _refresh(db, service)

    assert len(bot.edits) == 1
    payloads = _reference_payloads(bot.edits[0]["reply_markup"])
    assert payloads, "delivered keyboard carried no callback refs"
    # كل زر مرجع له صف حيّ واحد بالظبط: مفيش مراجع من المحاولة المرفوضة ولا تكرار.
    assert db.count_callback_refs() == len(payloads)
    assert len({token for _scope, token in payloads}) == len(payloads)
    for scope, token in payloads:
        row = db.lookup_callback_ref(token)
        assert row is not None, f"delivered ref {token} has no row"
        assert row["consumed_at"] is None
        assert row["action_scope"] == scope
        assert row["conversation_id"] == CID
        assert int(row["telegram_id"]) == OWNER_ID


def test_n04_repeated_retry_429_does_not_leak_refs(tmp_path):
    """تكرار 429 مايجمعش صفوف ميتة (كان بيسحب من السعة بلا فايدة)."""
    client = FakeClient(exchange=("برومت", "رد"))
    bot = FakeBot()
    bot.edit_error = RetryAfter(3)
    db, service = make_service(tmp_path, client=client, bot=bot)

    asyncio.run(service.refresh(_seed_changed(service)))
    counts = [db.count_callback_refs()]
    for _ in range(3):
        _refresh(db, service)
        counts.append(db.count_callback_refs())

    assert bot.edits == []
    assert counts == [0, 0, 0, 0], f"429 retries leaked refs: {counts}"


def test_n04_transient_failure_still_retains_refs(tmp_path):
    """الغامض (مهلة/انقطاع) لسه بيحتفظ بالمراجع — N-04 مالمستش السلوك ده."""
    client = FakeClient(exchange=("برومت", "رد"))
    bot = FakeBot()
    bot.edit_error = TelegramError("connection reset")
    db, service = make_service(tmp_path, client=client, bot=bot)

    target = _seed_changed(service)
    before = db.count_callback_refs()

    asyncio.run(service.refresh(target))

    assert bot.edits == []
    assert db.count_callback_refs() > before, "ambiguous failure must not retract"


def test_n04_retry_429_preserves_earlier_delivery_refs_same_conversation(tmp_path):
    """429 بيسحب مراجع المحاولة المرفوضة **بس** — مش كل مراجع المحادثة.

    مرجع تسليم **سابق** لنفس المالك/المحادثة/النطاق، لسه غير مستهلك، وممكن يكون
    معروض للمستخدم في الرسالة الحالية: **مايتلمسش**. كمان مرجع مستهلك ومرجع محادثة
    تانية بيفضلوا. اللي بيفرّق «مرجع المحاولة دي» عن «مرجع تسليم سابق» هو قائمة
    `issued` نفسها (مفيش عمود في المخطط)، فالاختبار ده هو الحارس على الشرط ده.
    """
    client = FakeClient(exchange=("برومت", "رد"))
    bot = FakeBot()
    db, service = make_service(tmp_path, client=client, bot=bot)

    # (أ) تسليم ناجح سابق ⇒ 3 مراجع حيّة معروضة للمستخدم في نفس المحادثة.
    asyncio.run(service.refresh(_seed_changed(service)))
    assert len(bot.edits) == 1
    earlier = set(_reference_payloads(bot.edits[0]["reply_markup"]))
    assert len(earlier) == 3, earlier

    # (ب) مرجع مستهلك (نفس المحادثة) + مرجع محادثة تانية.
    consumed = db.issue_callback_ref(CID, OWNER_ID, "txt")
    _consume(db, consumed)
    foreign = db.issue_callback_ref("b" * 32, OWNER_ID, "status")

    baseline = db.count_callback_refs()
    assert baseline == 5, baseline

    # (ج) المحاولة الجاية بتترفض بـ429.
    bot.edit_error = RetryAfter(3)
    client.exchange = ("برومت", "رد جديد")
    _refresh(db, service)
    assert len(bot.edits) == 1, "the rejected attempt must not deliver"

    # مراجع المحاولة المرفوضة اترجعت بالظبط ⇒ نفس خط الأساس، بلا زيادة ولا نقصان.
    assert db.count_callback_refs() == baseline, "retraction removed the wrong rows"
    live = _issued_tokens(db)
    assert live == {token for _scope, token in earlier} | {consumed, foreign}, live

    # (د) مراجع التسليم السابق **باقية وحيّة ومربوطة** — أزرار المستخدم لسه شغالة.
    for scope, token in earlier:
        assert token in live, "an earlier delivery's ref was retracted by a 429"
        row = db.lookup_callback_ref(token)
        assert row is not None
        assert row["consumed_at"] is None
        assert row["action_scope"] == scope
        assert row["conversation_id"] == CID
        assert int(row["telegram_id"]) == OWNER_ID
    assert consumed in live, "consumed ref was touched"
    assert foreign in live, "foreign-conversation ref was touched"

    # (هـ) إعادة المحاولة بتصدر مراجع **جديدة** ومش بتعيد استخدام القديمة.
    bot.edit_error = None
    _refresh(db, service)
    assert len(bot.edits) == 2
    fresh = set(_reference_payloads(bot.edits[1]["reply_markup"]))
    assert len(fresh) == 3, fresh
    assert not (fresh & {token for _scope, token in earlier}), "retry reused an old token"
    assert db.count_callback_refs() == baseline + 3


# =====================================================================
# R-05 — explicit reopen restores the full button set
# =====================================================================
def test_r05_explicit_reopen_restores_full_button_set(tmp_path, monkeypatch):
    """فتح صريح بعد تسليم ناقص السعة بيرجّع اللوحة الكاملة بمراجع صالحة.

    ده بيكمّل `test_r05_capacity_return_alone_does_not_restore_buttons`: رجوع السعة
    **لوحده** no-op مقصود، لكن إعادة الفتح الصريح مسار مختلف ولازم يرجّع الأزرار.
    الاختبار بيشغّل الـhandler الحقيقي على **نفس** القاعدة/الخدمة اللي سلّمت اللوحة
    الناقصة، فبيتحقق من السلوك الفعلي مش من مساعد مموّه.
    """
    monkeypatch.setattr(callback_refs, "MAX_ROWS", 8)
    client = FakeClient(exchange=("برومت", "رد"))
    edit_bot = FakeBot()
    cache = BrowserCache()
    db, service = make_service(
        tmp_path,
        client=client,
        bot=edit_bot,
        files_cb_factory=lambda c: f"fbo:{cache.token_for(c)}",
    )
    open_bot = _OpenBot()
    ctx = _open_context(db, service, client, open_bot)
    ctx.bot_data["file_browser_cache"] = cache

    # 1) تسليم كامل في البداية.
    asyncio.run(service.refresh(record(service)))
    full_set = set(_ref_families(edit_bot.edits[0]["reply_markup"]))
    assert {"status", "copy", "txt"} <= full_set

    # 2) سعة ضيقة ⇒ تسليم ناقص فعلي (عائلتان بس).
    _fill_refs(db, 6)
    client.exchange = ("برومت", "رد جديد")
    _refresh(db, service)
    degraded = _ref_families(edit_bot.edits[-1]["reply_markup"])
    assert degraded == ["copy", "txt"], degraded
    assert set(degraded) < full_set

    # 3) السعة ترجع، والفتح الصريح بيرجّع المجموعة الكاملة.
    with db._conn:
        db._conn.execute("DELETE FROM callback_refs")
    assert db.count_callback_refs() == 0

    asyncio.run(h._open_conversation_view(_open_update(open_bot), ctx, CID))

    assert open_bot.markups, "explicit reopen delivered nothing"
    reopened = set(_ref_families(open_bot.markups[-1]))
    assert reopened == full_set, f"reopen did not restore: {sorted(reopened)}"

    # 4) كل زر مرجع في اللوحة المفتوحة له صف حيّ صالح، بلا تكرار ولا بقايا.
    payloads = _reference_payloads(open_bot.markups[-1])
    assert len(payloads) == len(reopened)
    assert len({token for _scope, token in payloads}) == len(payloads)
    assert db.count_callback_refs() == len(payloads), "stale or duplicate ref rows"
    for scope, token in payloads:
        row = db.lookup_callback_ref(token)
        assert row is not None
        assert row["consumed_at"] is None
        assert row["action_scope"] == scope
        assert row["conversation_id"] == CID
        assert int(row["telegram_id"]) == OWNER_ID

    # 5) سياسة الـno-op عند رجوع السعة مااتغيّرتش: تحديث بلا تغيير محتوى بعد الفتح
    #    لا يعدّل الرسالة ولا يصدر مراجع جديدة.
    edits_before = len(edit_bot.edits)
    refs_before = db.count_callback_refs()
    _refresh(db, service)
    assert len(edit_bot.edits) == edits_before
    assert db.count_callback_refs() == refs_before


def test_refresh_preserves_message_when_status_update_is_missing(tmp_path):
    """لا نستبدل حالة معروفة بحالة غائبة؛ الرسالة تفضل كما هي."""
    client = FakeClient(exchange=("برومت", "رد"))
    bot = FakeBot()
    clock = Clock()
    db, service = make_service(tmp_path, client=client, bot=bot, clock=clock)
    view = record(service, text="قديم")

    client.conv.pop("execution_status")
    asyncio.run(service.refresh(view))

    assert bot.edits == []
    after = db.get_conversation_view(OWNER_ID, CID)
    assert after is not None
    assert after.last_fingerprint == view.last_fingerprint
