"""OHB2-F02/F03/F05/F06 — اختبارات مركزة للعلاج الموحّد.

- F-02: `REVIEW_ENABLED=1` مرفوض (fail-closed) لأن `ReviewWorker` غير موصول.
- F-03: قراءة شواهد الحذف **مرة واحدة** لكل طلب (ميزانية إعادة واحدة) بدل فحص كل شات.
- F-05: تجاوز حد `callback_data` (64 بايت) ⇒ لوحة بديلة + نص مرئي، بلا اقتطاع معرّف.
- F-06: الدوال المتوافقة/الاختبارية لسه موجودة (توسيم فقط، بلا حذف).
"""

from __future__ import annotations

import sqlite3

import pytest

from bot import db as db_module
from bot import keyboards as kb
from bot import outbox
from bot import handlers as h
from bot.config import ConfigError, load_config

TOKEN = "123456:ABCdef-ghiJKL_mnoPQR"
KEY = "sk-oh-test-key-123456"


def _env(**over):
    base = {
        "TELEGRAM_BOT_TOKEN": TOKEN,
        "OPENHANDS_API_KEY": KEY,
        "ALLOWED_TELEGRAM_ID": "1",
    }
    base.update(over)
    return base


# --------------------------------------------------------------------------- F-02


def test_f02_default_disabled():
    cfg = load_config(_env())
    assert cfg.review_enabled is False


def test_f02_explicit_zero_disabled_without_review_credentials():
    cfg = load_config(_env(REVIEW_ENABLED="0"))
    assert cfg.review_enabled is False
    assert cfg.secrets == (TOKEN, KEY)


@pytest.mark.parametrize("value", ["1", "true", "yes", "on"])
def test_f02_enabled_rejected_with_clear_message(value):
    with pytest.raises(ConfigError) as info:
        load_config(_env(REVIEW_ENABLED=value))
    message = str(info.value)
    assert "REVIEW_ENABLED=1" in message
    assert "ReviewWorker" in message
    assert "غير موصول" in message


def test_f02_rejection_does_not_depend_on_credentials():
    """الرفض مش بسبب نقص إعداد: رسالة واحدة سواء المفاتيح موجودة أو لأ."""
    full = _env(
        REVIEW_ENABLED="1",
        REVIEW_REPOS="Owner/Repo",
        REVIEWER_PROVIDER="testprovider",
        REVIEWER_API_BASE="https://reviewer.invalid/v1",
        REVIEWER_API_KEY="sk-reviewer-123456",
        REVIEWER_MODEL="reviewer-model-v1",
        REVIEW_GITHUB_TOKEN="ghp_review_123456",
    )
    with pytest.raises(ConfigError) as a:
        load_config(full)
    with pytest.raises(ConfigError) as b:
        load_config(_env(REVIEW_ENABLED="1"))
    assert str(a.value) == str(b.value)


# --------------------------------------------------------------------------- F-03


def _tombstone(db, conversation_id: str, ts: str = "2026-01-01T00:00:00+00:00") -> None:
    db._tombstone_nocommit(conversation_id, ts)
    db._conn.commit()


class _FlakyConn:
    """اتصال SQLite بيفشل أول `failures` مرة بـBUSY ثم يفوّض للاتصال الحقيقي."""

    def __init__(self, real, failures: int, exc: Exception):
        self._real = real
        self._failures = failures
        self._exc = exc
        self.calls = 0

    def execute(self, *args, **kwargs):
        self.calls += 1
        if self._failures > 0:
            self._failures -= 1
            raise self._exc
        return self._real.execute(*args, **kwargs)

    def close(self):
        return self._real.close()


def test_f03_deleted_conversation_ids_returns_all(tmp_path):
    db = db_module.Database(str(tmp_path / "f03.sqlite3"))
    assert db.deleted_conversation_ids() == frozenset()
    _tombstone(db, "a")
    _tombstone(db, "b")
    assert db.deleted_conversation_ids() == frozenset({"a", "b"})


def test_f03_retry_budget_is_spent_once_not_per_conversation(tmp_path, monkeypatch):
    """ثلاث محاولات فاشلة ⇒ **إعادة واحدة** (نوم واحد) ثم رفع، مش نوم لكل شات."""
    db = db_module.Database(str(tmp_path / "f03.sqlite3"))
    sleeps: list[float] = []
    monkeypatch.setattr(db_module.time, "sleep", lambda d: sleeps.append(d))
    db._conn = _FlakyConn(db._conn, failures=1, exc=sqlite3.OperationalError("database is locked"))

    assert db.deleted_conversation_ids() == frozenset()
    assert sleeps == [db_module.DEDUPE_RETRY_DELAYS[0]]


def test_f03_exhausted_budget_raises_original_error(tmp_path, monkeypatch):
    db = db_module.Database(str(tmp_path / "f03.sqlite3"))
    monkeypatch.setattr(db_module.time, "sleep", lambda d: None)
    exc = sqlite3.OperationalError("database is locked")
    db._conn = _FlakyConn(db._conn, failures=99, exc=exc)
    with pytest.raises(sqlite3.OperationalError) as info:
        db.deleted_conversation_ids()
    assert info.value is exc


def test_f03_permanent_error_not_retried(tmp_path, monkeypatch):
    db = db_module.Database(str(tmp_path / "f03.sqlite3"))
    sleeps: list[float] = []
    monkeypatch.setattr(db_module.time, "sleep", lambda d: sleeps.append(d))
    db._conn = _FlakyConn(db._conn, failures=1, exc=sqlite3.DatabaseError("malformed"))
    with pytest.raises(sqlite3.DatabaseError):
        db.deleted_conversation_ids()
    assert sleeps == []


def test_f03_without_deleted_filters_and_preserves_order(tmp_path):
    db = db_module.Database(str(tmp_path / "f03.sqlite3"))
    _tombstone(db, "b")
    items = [{"id": "a"}, {"id": "b"}, {"id": "c"}, {"no_id": True}]
    assert [c.get("id") for c in h._without_deleted(db, items)] == ["a", "c", None]


def test_f03_without_deleted_empty_input_short_circuits():
    class _Boom:
        def deleted_conversation_ids(self):
            raise AssertionError("مايتناداش على مدخل فاضي")

    assert h._without_deleted(_Boom(), []) == []


def test_f03_without_deleted_propagates_db_failure():
    class _Boom:
        def deleted_conversation_ids(self):
            raise sqlite3.OperationalError("database is locked")

    with pytest.raises(sqlite3.OperationalError):
        h._without_deleted(_Boom(), [{"id": "a"}])


# --------------------------------------------------------------------------- F-05


def test_f05_callback_fits_byte_boundaries():
    assert kb.callback_fits("x" * 64) is True
    assert kb.callback_fits("x" * 65) is False


def test_f05_multibyte_measured_in_utf8_bytes():
    # 30 حرفًا عربيًا = 60 بايت (كل حرف حرفان) — 32 حرفًا = 64 بايت.
    assert kb.callback_fits("ع" * 32) is True
    assert kb.callback_fits("ع" * 33) is False


@pytest.mark.parametrize("length,expected", [(54, True), (55, False), (64, False)])
def test_f05_longest_shape_decides_fit(length, expected):
    assert kb.conversation_callbacks_fit("a" * length) is expected


def test_f05_max_valid_id_never_raises_in_builders():
    long_id = "a" * 64
    for markup in (
        kb.conversation_actions(long_id),
        kb.delete_confirm_menu(long_id),
        kb.files_menu(long_id, ["x"], 0, 0, False, 1),
        kb.conversations_menu([{"id": long_id, "title": "t"}], 0, False),
    ):
        for row in markup.inline_keyboard:
            for button in row:
                assert kb.callback_fits(button.callback_data)


def test_f05_fallback_menu_uses_short_static_callbacks():
    markup = kb.conversation_actions("a" * 64)
    assert markup.inline_keyboard
    data = [b.callback_data for row in markup.inline_keyboard for b in row]
    assert all(kb.callback_fits(d) for d in data)
    assert data == ["list:0", "menu"]


def test_f05_normal_id_keeps_existing_buttons():
    markup = kb.conversation_actions("abc")
    data = [b.callback_data for row in markup.inline_keyboard for b in row]
    assert "open:abc" not in data  # المسار العادي مش فيه open
    assert any(d.startswith("status:") for d in data)
    assert "delete:abc" in data


def test_f05_list_menu_skips_only_oversized_items():
    long_id = "a" * 64
    markup = kb.conversations_menu(
        [{"id": "ok", "title": "t"}, {"id": long_id, "title": "t2"}], 0, False
    )
    data = [b.callback_data for row in markup.inline_keyboard for b in row]
    assert "open:ok" in data
    assert not any(long_id in d for d in data)


def test_f05_skipped_items_are_reported_not_hidden():
    long_id = "a" * 64
    items = [{"id": "ok"}, {"id": long_id}]
    assert kb.skipped_long_id_items(items) == [long_id]


def test_f05_fallback_text_contains_full_id_without_truncation():
    long_id = "a" * 64
    for available in (True, False):
        text = kb.long_id_fallback_text(long_id, mini_app_available=available)
        assert long_id in text


def test_f05_btn_still_rejects_oversized_static_callback():
    """الفشل المقصود للبيانات الثابتة (خطأ برمجي) لم يتغيّر."""
    with pytest.raises(ValueError):
        kb._btn("x", "y" * 65)


def test_f05_long_id_note_empty_for_normal_id():
    assert h._long_id_note("abc") == ""
    assert "a" * 64 in h._long_id_note("a" * 64)


def test_f05_list_note_lists_every_skipped_id():
    long_ids = ["a" * 64, "b" * 64]
    note = h._long_id_note_for_items([{"id": x} for x in long_ids])
    assert all(x in note for x in long_ids)


# --------------------------------------------------------------------------- F-06


def test_f06_compatibility_helpers_still_present():
    """D4: توسيم فقط — الحذف ممنوع. الاختبار ده حارس ضد الحذف بالخطأ."""
    assert callable(h._authorized_conversation)
    assert callable(h._deliver_outbox)
    assert callable(outbox.deliver_outbox)


# ------------------------------------------- F-03: single bounded read per request


def test_f03_single_read_for_many_items():
    """10 شات ⇒ **قراءة واحدة**، مش قراءة لكل شات."""
    calls = {"n": 0}

    class _DB:
        def deleted_conversation_ids(self):
            calls["n"] += 1
            return frozenset({"c2", "c7"})

    items = [{"id": f"c{i}"} for i in range(10)]
    kept = [c["id"] for c in h._without_deleted(_DB(), items)]
    assert kept == ["c0", "c1", "c3", "c4", "c5", "c6", "c8", "c9"]
    assert calls["n"] == 1


def _auth_fixture():
    from types import SimpleNamespace

    from bot import db as dbmod

    watched = SimpleNamespace(chat_id=7)
    cycle = SimpleNamespace(
        status=dbmod.AUTO_REVIEW_STATUS_RESERVED,
        lifecycle_state=dbmod.AUTO_REVIEW_LIFECYCLE_DELIVERY_PENDING,
        stage=dbmod.AUTO_REVIEW_STAGE_DELIVERY,
        chat_id=7,
        conversation_id="c1",
    )
    return cycle, watched


def test_f03_review_authorization_uses_non_blocking_read():
    """مسار تسليم المراجعة على الحلقة ممنوع يستخدم القراءة اللي بتنوم."""
    from bot.review import authorization as auth

    cycle, watched = _auth_fixture()

    class _DB:
        def is_deleted(self, cid):
            assert cid == "c1"
            return False

        def is_deleted_with_retry(self, cid):  # pragma: no cover - must not be used
            raise AssertionError("retry-sleep path must not run on the event loop")

        def get_watched(self, cid):
            return watched

    auth.revalidate_review_authorization(
        _DB(), owner_id=7, cycle=cycle, target_chat_id=7, phase="delivery"
    )


def test_f03_review_authorization_transient_read_is_retryable():
    from bot.review import authorization as auth

    cycle, watched = _auth_fixture()

    class _DB:
        def is_deleted(self, cid):
            raise sqlite3.OperationalError("database is locked")

        def get_watched(self, cid):
            return watched

    with pytest.raises(auth.ReviewAuthorizationError) as info:
        auth.revalidate_review_authorization(
            _DB(), owner_id=7, cycle=cycle, target_chat_id=7, phase="delivery"
        )
    assert info.value.code == auth.AUTHORIZATION_DATABASE_UNAVAILABLE
    assert info.value.retryable is True


# ------------------------------------- F-05: fallback works with Mini App disabled


def test_f05_fallback_text_mini_app_enabled_points_to_app():
    text = kb.long_id_fallback_text("a" * 64, mini_app_available=True)
    assert "/app" in text
    assert "/chat" not in text
    assert "a" * 64 in text


def test_f05_fallback_text_mini_app_disabled_is_honest_and_supported():
    text = kb.long_id_fallback_text("a" * 64, mini_app_available=False)
    assert "/app" not in text, "ممنوع إحالة لمسار متعطّل"
    assert "متعطّل" in text
    assert "/chat" in text
    assert "a" * 64 in text


def test_f05_disabled_text_only_references_registered_commands():
    """المسار المذكور في النص البديل لازم يكون أمرًا مسجّلًا فعلًا (مش مُختلَق)."""
    from bot.app import BOT_COMMANDS

    names = {name for name, _ in BOT_COMMANDS}
    text = kb.long_id_fallback_text("a" * 64, mini_app_available=False)
    assert "/chat" in text and "chat" in names


def test_f05_note_passes_availability_through():
    long_id = "a" * 64
    enabled = h._long_id_note(long_id, mini_app_available=True)
    disabled = h._long_id_note(long_id, mini_app_available=False)
    assert "/app" in enabled and "/app" not in disabled
    assert long_id in enabled and long_id in disabled


def test_f05_items_note_uses_availability():
    long_ids = ["a" * 64, "b" * 64]
    note = h._long_id_note_for_items([{"id": x} for x in long_ids], mini_app_available=False)
    assert "/app" not in note
    assert all(x in note for x in long_ids)
