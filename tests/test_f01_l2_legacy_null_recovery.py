"""OHB2-F01-L2 — استرجاع المشغّل لصفوف `processed_updates` القديمة (`outcome IS NULL`).

بيغطّي:
1. الرصد/العدّ: صفوف NULL بس، وغير المحسومة بس.
2. التصنيف عند الفتح (D5): `partial_or_unknown` → `legacy_null` مع حفظ السبب/التوقيت،
   idempotent، ومن غير توليد صف مفقود.
3. `/updates_status`: قسم legacy منفصل + إخراج محدود + توافق.
4. `/updates_skip_legacy`: تفويض + محادثة خاصة + `confirm-legacy` + سبب.
5. صف واحد لكل نداء؛ رفض غير القديم/المجهول/المحسوم؛ حتمية التكرار.
6. الذرّية/rollback + إعادة التشغيل + عزل البادئة.
7. `processed_updates.outcome` بيفضل **NULL** والدليل الأصلي مايتغيّرش.
8. مفيش replay ولا نداءات خارجية.
9. L1 ما اتغيّرش.
10. تحذير البدء + توافق الترقية.

مفيش شبكة ولا قاعدة حيّة: قاعدة معزولة في `tmp_path`.
"""
from __future__ import annotations

import asyncio
import logging
import sqlite3
from pathlib import Path
from types import SimpleNamespace

import pytest

import bot.handlers as h
from bot import update_outcomes as uo
from bot.db import Database

OWNER_ID = 7
CHAT_ID = 99
NOW = "2026-01-01T00:00:00+00:00"


# ------------------------------------------------------------------ أدوات
def _db(tmp_path, name="l2.sqlite3") -> Database:
    return Database(str(Path(tmp_path) / name))


def _seed_legacy(db, update_id: int, at: str = NOW) -> None:
    """يحاكي صفًا سابقًا لعمود `outcome` (الترقية بتسيب NULL)."""
    db._conn.execute(
        "INSERT INTO processed_updates(update_id, processed_at) VALUES(?, ?)",
        (int(update_id), at),
    )
    db._conn.commit()


def _row_outcome(db, update_id):
    row = db._conn.execute(
        "SELECT outcome FROM processed_updates WHERE update_id=?", (int(update_id),)
    ).fetchone()
    return None if row is None else row["outcome"]


class FakeMessage:
    def __init__(self):
        self.replies: list[str] = []

    async def reply_text(self, text, **kw):
        self.replies.append(text)


class FakeConfig:
    def __init__(self, allowed=(OWNER_ID,)):
        self.allowed_telegram_ids = frozenset(allowed)
        self.owner_id = OWNER_ID
        self.openhands_base_url = "https://app.all-hands.dev"
        self.mini_app_enabled = False
        self.mini_app_url = ""

    def is_allowed(self, user_id):
        return user_id in self.allowed_telegram_ids


def _update(user_id=OWNER_ID, *, chat_type="private", update_id=500):
    msg = FakeMessage()
    msg.text = "/updates_skip_legacy"
    return SimpleNamespace(
        update_id=update_id,
        effective_user=SimpleNamespace(id=user_id),
        effective_chat=SimpleNamespace(id=CHAT_ID, type=chat_type),
        message=msg,
        callback_query=None,
    )


def _ctx(db, *, allowed=(OWNER_ID,), args=None):
    return SimpleNamespace(
        bot_data={"db": db, "config": FakeConfig(allowed)},
        args=list(args or []),
        error=None,
    )


# ============================================================================
# 1) الرصد والعدّ
# ============================================================================
def test_counts_only_null_rows(tmp_path):
    db = _db(tmp_path)
    _seed_legacy(db, 11)
    _seed_legacy(db, 12)
    db.mark_update_outcome(13, NOW, uo.DURABLE_COMPLETED)
    assert db.count_legacy_null_rows(None) == 2


def test_list_excludes_non_null_and_bounded(tmp_path):
    db = _db(tmp_path)
    for uid in (11, 12, 13):
        _seed_legacy(db, uid)
    db.mark_update_outcome(14, NOW, uo.DURABLE_COMPLETED)
    rows = db.list_legacy_null_rows(None, limit=2)
    assert [r["update_id"] for r in rows] == [11, 12]
    assert db.count_legacy_null_rows(None) == 3


def test_legacy_class_is_ineligible(tmp_path):
    db = _db(tmp_path)
    _seed_legacy(db, 11)
    assert db.update_outcome(11) == uo.LEGACY_NULL
    assert uo.is_ack_eligible(uo.LEGACY_NULL) is False
    assert uo.LEGACY_NULL in uo._INELIGIBLE


# ============================================================================
# 2) التصنيف عند الفتح (D5)
# ============================================================================
def test_classification_on_open_reclassifies_derived_failure(tmp_path):
    db = _db(tmp_path)
    _seed_legacy(db, 11)
    db.mark_update_outcome(11, NOW, uo.PARTIAL_OR_UNKNOWN, reason="prev")
    assert db.update_failure(11) == uo.PARTIAL_OR_UNKNOWN
    db.close()
    reopened = _db(tmp_path)
    assert reopened.update_failure(11) == uo.LEGACY_NULL


def test_classification_preserves_reason_and_timestamp(tmp_path):
    db = _db(tmp_path)
    _seed_legacy(db, 11)
    db.mark_update_outcome(11, NOW, uo.PARTIAL_OR_UNKNOWN, reason="keep-me")
    db.close()
    reopened = _db(tmp_path)
    row = reopened._conn.execute(
        "SELECT reason, failed_at FROM update_failures WHERE update_id=11"
    ).fetchone()
    assert row["reason"] == "keep-me"
    assert row["failed_at"] == NOW


def test_classification_is_idempotent_across_reopens(tmp_path):
    db = _db(tmp_path)
    _seed_legacy(db, 11)
    db.mark_update_outcome(11, NOW, uo.PARTIAL_OR_UNKNOWN, reason="r")
    db.close()
    for _ in range(3):
        d = _db(tmp_path)
        assert d.update_failure(11) == uo.LEGACY_NULL
        assert len(d.list_recent_update_resolutions(5)) == 0
        d.close()


def test_classification_does_not_fabricate_missing_row(tmp_path):
    db = _db(tmp_path)
    _seed_legacy(db, 11)
    db.close()
    reopened = _db(tmp_path)
    assert reopened.update_failure(11) is None


def test_classification_leaves_real_failures_untouched(tmp_path):
    db = _db(tmp_path)
    db.mark_update_outcome(21, NOW, uo.FAILED_PERMANENT, reason="boom")
    db.close()
    reopened = _db(tmp_path)
    assert reopened.update_failure(21) == uo.FAILED_PERMANENT


# ============================================================================
# 3) القرار اليدوي
# ============================================================================
def test_resolution_writes_audit_and_keeps_null(tmp_path):
    db = _db(tmp_path)
    _seed_legacy(db, 11)
    assert (
        db.record_legacy_null_resolution(11, reason="pre-outcome", actor_id=OWNER_ID, now=NOW)
        == db.LEGACY_SKIP_OK
    )
    assert _row_outcome(db, 11) is None  # الدليل التاريخي محفوظ
    audit = db._conn.execute(
        "SELECT prior_outcome, reason, actor_id FROM update_resolutions"
    ).fetchall()
    assert len(audit) == 1
    assert audit[0]["prior_outcome"] == uo.LEGACY_NULL
    assert audit[0]["reason"] == "pre-outcome"
    assert audit[0]["actor_id"] == OWNER_ID
    assert db.update_outcome(11) == uo.OPERATOR_SKIPPED


def test_resolution_rejects_non_legacy(tmp_path):
    db = _db(tmp_path)
    db.mark_update_outcome(13, NOW, uo.DURABLE_COMPLETED)
    assert (
        db.record_legacy_null_resolution(13, reason="r", actor_id=OWNER_ID, now=NOW)
        == db.LEGACY_SKIP_NOT_LEGACY
    )
    assert len(db.list_recent_update_resolutions(5)) == 0


def test_resolution_rejects_unknown_update(tmp_path):
    db = _db(tmp_path)
    assert (
        db.record_legacy_null_resolution(999, reason="r", actor_id=OWNER_ID, now=NOW)
        == db.SKIP_UNKNOWN_UPDATE
    )


def test_resolution_rejects_row_below_boundary(tmp_path):
    db = _db(tmp_path)
    db.commit_batch_outcomes([(40, uo.DURABLE_COMPLETED)], NOW)
    _seed_legacy(db, 30)
    assert (
        db.record_legacy_null_resolution(30, reason="r", actor_id=OWNER_ID, now=NOW)
        == db.SKIP_ALREADY_ACKNOWLEDGED
    )
    assert _row_outcome(db, 30) is None


def test_resolution_is_idempotent(tmp_path):
    db = _db(tmp_path)
    _seed_legacy(db, 11)
    assert (
        db.record_legacy_null_resolution(11, reason="first", actor_id=OWNER_ID, now=NOW)
        == db.LEGACY_SKIP_OK
    )
    assert (
        db.record_legacy_null_resolution(11, reason="second", actor_id=OWNER_ID, now=NOW)
        == db.SKIP_ALREADY_RESOLVED
    )
    reasons = [
        r["reason"]
        for r in db._conn.execute("SELECT reason FROM update_resolutions").fetchall()
    ]
    assert reasons == ["first"]


def test_resolution_rolls_back_on_commit_failure(tmp_path, monkeypatch):
    db = _db(tmp_path)
    _seed_legacy(db, 11)
    real = db._conn
    monkeypatch.setattr(db, "_conn", _CommitFailsConn(real))
    with pytest.raises(sqlite3.OperationalError):
        db.record_legacy_null_resolution(11, reason="r", actor_id=OWNER_ID, now=NOW)
    monkeypatch.setattr(db, "_conn", real)
    assert len(db.list_recent_update_resolutions(5)) == 0
    assert _row_outcome(db, 11) is None
    assert db.update_outcome(11) == uo.LEGACY_NULL


class _CommitFailsConn:
    def __init__(self, real):
        self.real = real

    def execute(self, *a, **k):
        return self.real.execute(*a, **k)

    def executescript(self, *a, **k):
        return self.real.executescript(*a, **k)

    def commit(self):
        raise sqlite3.OperationalError("commit failed (simulated)")

    def rollback(self):
        return self.real.rollback()


# ============================================================================
# 4) الحدّ والعزل
# ============================================================================
def test_boundary_advances_through_resolved_legacy(tmp_path):
    db = _db(tmp_path)
    _seed_legacy(db, 11)
    db.record_legacy_null_resolution(11, reason="r", actor_id=OWNER_ID, now=NOW)
    boundary = db.commit_batch_outcomes(
        [(10, uo.DURABLE_COMPLETED), (11, db.update_outcome(11)), (13, uo.DURABLE_COMPLETED)],
        NOW,
    )
    assert boundary == 13
    assert _row_outcome(db, 11) is None  # ما اتكتبش operator_skipped على الصف


def test_boundary_does_not_advance_for_unresolved_legacy(tmp_path):
    db = _db(tmp_path)
    _seed_legacy(db, 11)
    boundary = db.commit_batch_outcomes(
        [(10, uo.DURABLE_COMPLETED), (11, db.update_outcome(11)), (12, uo.DURABLE_COMPLETED)],
        NOW,
    )
    assert boundary == 10


def test_earlier_failure_still_blocks_prefix(tmp_path):
    db = _db(tmp_path)
    _seed_legacy(db, 20)
    db.record_legacy_null_resolution(20, reason="r", actor_id=OWNER_ID, now=NOW)
    boundary = db.commit_batch_outcomes(
        [(19, uo.FAILED_PERMANENT), (20, db.update_outcome(20)), (21, uo.DURABLE_COMPLETED)],
        NOW,
    )
    assert boundary is None


def test_restart_preserves_resolution_and_null(tmp_path):
    db = _db(tmp_path)
    _seed_legacy(db, 11)
    db.record_legacy_null_resolution(11, reason="r", actor_id=OWNER_ID, now=NOW)
    db.close()
    reopened = _db(tmp_path)
    assert reopened.update_outcome(11) == uo.OPERATOR_SKIPPED
    assert _row_outcome(reopened, 11) is None


# ============================================================================
# 5) محلّل الأمر
# ============================================================================
def test_parse_legacy_args_valid():
    assert h._parse_updates_skip_legacy_args(["123", "confirm-legacy", "a", "b"]) == (123, "a b")
    assert h._parse_updates_skip_legacy_args(["1", "CONFIRM-LEGACY", "x"]) == (1, "x")


@pytest.mark.parametrize(
    "args",
    [
        [],
        ["123"],
        ["123", "confirm-legacy"],
        ["abc", "confirm-legacy", "x"],
        ["0", "confirm-legacy", "x"],
        ["-5", "confirm-legacy", "x"],
        ["123", "confirm", "x"],  # كلمة التأكيد العادية مرفوضة عمدًا
        ["123", "confirm-legacy", "   "],
        ["123", "confirm-legacy", "a" * 201],
        ["123", "confirm-legacy", "bad\x00null"],
    ],
)
def test_parse_legacy_args_invalid(args):
    assert h._parse_updates_skip_legacy_args(args) is None


# ============================================================================
# 6) الأمر
# ============================================================================
def test_handler_rejects_non_owner(tmp_path):
    db = _db(tmp_path)
    _seed_legacy(db, 11)
    ctx = _ctx(db, allowed=(OWNER_ID,), args=["11", "confirm-legacy", "x"])
    update = _update(user_id=999)
    asyncio.run(h.updates_skip_legacy(update, ctx))
    assert update.message.replies == []
    assert len(db.list_recent_update_resolutions(5)) == 0


def test_handler_rejects_group_chat(tmp_path):
    db = _db(tmp_path)
    _seed_legacy(db, 11)
    ctx = _ctx(db, args=["11", "confirm-legacy", "x"])
    update = _update(chat_type="group")
    asyncio.run(h.updates_skip_legacy(update, ctx))
    assert update.message.replies == []
    assert len(db.list_recent_update_resolutions(5)) == 0


def test_handler_usage_on_plain_confirm(tmp_path):
    db = _db(tmp_path)
    _seed_legacy(db, 11)
    ctx = _ctx(db, args=["11", "confirm", "x"])
    update = _update()
    asyncio.run(h.updates_skip_legacy(update, ctx))
    assert "استخدام" in update.message.replies[0]
    assert len(db.list_recent_update_resolutions(5)) == 0


def test_handler_success_warning_and_null_preserved(tmp_path):
    db = _db(tmp_path)
    _seed_legacy(db, 11)
    ctx = _ctx(db, args=["11", "confirm-legacy", "pre-outcome"])
    update = _update()
    asyncio.run(h.updates_skip_legacy(update, ctx))
    text = update.message.replies[0]
    assert "تم حسم" in text
    assert "نجح" in text and "فشل" in text and "ضاع" in text
    assert "مفيش إعادة تنفيذ" in text
    assert _row_outcome(db, 11) is None
    assert db.update_outcome(11) == uo.OPERATOR_SKIPPED


def test_handler_duplicate_is_deterministic(tmp_path):
    db = _db(tmp_path)
    _seed_legacy(db, 11)
    first = _update()
    asyncio.run(h.updates_skip_legacy(first, _ctx(db, args=["11", "confirm-legacy", "r"])))
    second = _update(update_id=501)
    asyncio.run(h.updates_skip_legacy(second, _ctx(db, args=["11", "confirm-legacy", "r2"])))
    assert "تم حسم" in first.message.replies[0]
    assert "محسوم بالفعل" in second.message.replies[0]
    assert len(db.list_recent_update_resolutions(5)) == 1


def test_handler_non_legacy_points_to_skip(tmp_path):
    db = _db(tmp_path)
    # النتيجة المؤهّلة هي اللي بتتكتب في `processed_updates`؛ النتائج غير المؤهّلة
    # (`failed_*`) بتتكتب في `update_failures` بس (bot/db.py: mark_update_outcome).
    db.mark_update_outcome(13, NOW, uo.DURABLE_COMPLETED, reason="x")
    update = _update()
    asyncio.run(
        h.updates_skip_legacy(update, _ctx(db, args=["13", "confirm-legacy", "r"]))
    )
    assert "/updates_skip" in update.message.replies[0]


def test_handler_unknown_update(tmp_path):
    db = _db(tmp_path)
    update = _update()
    asyncio.run(h.updates_skip_legacy(update, _ctx(db, args=["999", "confirm-legacy", "r"])))
    assert "مفيش تحديث مسجّل" in update.message.replies[0]


def test_no_handler_replay(tmp_path):
    """الصف القديم يفضل «معالَج» ⇒ الديدَب مايعيدش تنفيذ أي handler."""
    db = _db(tmp_path)
    _seed_legacy(db, 11)
    assert db.update_is_processed(11) is True
    db.record_legacy_null_resolution(11, reason="r", actor_id=OWNER_ID, now=NOW)
    assert db.update_is_processed(11) is True


# ============================================================================
# 7) /updates_status
# ============================================================================
def test_status_shows_legacy_section(tmp_path):
    db = _db(tmp_path)
    _seed_legacy(db, 11, at="2026-01-01T00:00:00+00:00")
    db.mark_update_outcome(11, NOW, uo.PARTIAL_OR_UNKNOWN)
    db.close()
    db = _db(tmp_path)  # التصنيف عند الفتح
    text = h._updates_status_text(db)
    assert "legacy NULL" in text
    assert "11" in text
    assert "legacy_null" in text
    assert "/updates_skip_legacy" in text


def test_status_hides_resolved_legacy(tmp_path):
    db = _db(tmp_path)
    _seed_legacy(db, 11)
    db.record_legacy_null_resolution(11, reason="r", actor_id=OWNER_ID, now=NOW)
    text = h._updates_status_text(db)
    assert "legacy NULL" not in text


def test_status_compatible_without_legacy(tmp_path):
    db = _db(tmp_path)
    db.mark_update_outcome(21, NOW, uo.FAILED_PERMANENT, reason="boom")
    text = h._updates_status_text(db)
    assert "boom" in text
    assert "legacy NULL" not in text


def test_status_output_is_bounded(tmp_path):
    db = _db(tmp_path)
    for uid in range(100, 130):
        _seed_legacy(db, uid)
    text = h._updates_status_text(db)
    assert "30" in text  # العدد
    assert text.count("\n  - ") <= 10  # حدّ العرض
    assert "معروض أول" in text


def test_status_is_read_only(tmp_path):
    db = _db(tmp_path)
    _seed_legacy(db, 11)
    db.mark_update_outcome(11, NOW, uo.PARTIAL_OR_UNKNOWN, reason="keep")
    before = db._conn.execute(
        "SELECT outcome, reason, failed_at FROM update_failures WHERE update_id=11"
    ).fetchone()
    boundary_before = db.get_acknowledgment_boundary()
    h._updates_status_text(db)
    after = db._conn.execute(
        "SELECT outcome, reason, failed_at FROM update_failures WHERE update_id=11"
    ).fetchone()
    assert tuple(before) == tuple(after)
    assert db.get_acknowledgment_boundary() == boundary_before
    assert len(db.list_recent_update_resolutions(5)) == 0
    assert _row_outcome(db, 11) is None


# ============================================================================
# 8) تحذير البدء
# ============================================================================
def test_startup_warning_reports_count_without_payload(tmp_path, caplog):
    db = _db(tmp_path)
    _seed_legacy(db, 11)
    _seed_legacy(db, 12)
    with caplog.at_level(logging.WARNING, logger="bot.db"):
        count = db.log_legacy_null_summary()
    assert count == 2
    messages = [r.getMessage() for r in caplog.records if r.levelno == logging.WARNING]
    assert any("legacy NULL" in m and "2" in m for m in messages)
    assert not any("reason" in m.lower() or "text" in m.lower() for m in messages)


def test_startup_warning_silent_when_none(tmp_path, caplog):
    db = _db(tmp_path)
    with caplog.at_level(logging.WARNING, logger="bot.db"):
        assert db.log_legacy_null_summary() == 0
    assert [r for r in caplog.records if r.levelno == logging.WARNING] == []


# ============================================================================
# 9) توافق الترقية + عدم تأثّر L1
# ============================================================================
def test_migration_backward_compatibility(tmp_path):
    """قاعدة بُنيت قبل عمود `outcome` ⇒ الترقية بتضيفه والصفوف تبقى NULL."""
    path = Path(tmp_path) / "old.sqlite3"
    conn = sqlite3.connect(path)
    conn.execute(
        "CREATE TABLE processed_updates ("
        "update_id INTEGER PRIMARY KEY, processed_at TEXT NOT NULL)"
    )
    conn.execute("INSERT INTO processed_updates VALUES(11, ?)", (NOW,))
    conn.commit()
    conn.close()

    db = Database(str(path))
    assert _row_outcome(db, 11) is None
    assert db.update_outcome(11) == uo.LEGACY_NULL
    assert (
        db.record_legacy_null_resolution(11, reason="r", actor_id=OWNER_ID, now=NOW)
        == db.LEGACY_SKIP_OK
    )
    assert _row_outcome(db, 11) is None


def test_l1_skip_path_unchanged(tmp_path):
    """L1: التخطّي العادي لسه بيكتب `operator_skipped` على الصف."""
    db = _db(tmp_path)
    db.mark_update_outcome(31, NOW, uo.FAILED_PERMANENT, reason="boom")
    assert (
        db.record_operator_skip(31, reason="r", actor_id=OWNER_ID, now=NOW) == db.SKIP_OK
    )
    assert _row_outcome(db, 31) == uo.OPERATOR_SKIPPED


def test_l1_still_rejects_legacy_row(tmp_path):
    """`/updates_skip` ما بقاش بيتعامل مع الصفوف القديمة — المسار المنفصل."""
    db = _db(tmp_path)
    _seed_legacy(db, 11)
    assert (
        db.record_operator_skip(11, reason="r", actor_id=OWNER_ID, now=NOW)
        == db.SKIP_ALREADY_RESOLVED
    )


# ============================================================================
# 10) OHB2-F01-L2/M1 — أسبقية فئة الفشل الحقيقية على `legacy_null`
#     (انحدار المراجعة: `collect_outcomes` كان بيرجّع legacy_null لفئة فشل حقيقية)
# ============================================================================
class _FakeQueue:
    def __init__(self):
        self.items: list = []

    async def put(self, item):
        self.items.append(item)

    async def join(self):
        return None


class _FakeApplication:
    def __init__(self):
        self.update_queue = _FakeQueue()


def _poller(db):
    from bot.polling import TelegramPoller

    return TelegramPoller(_FakeApplication(), db)


def _fake_update(update_id: int):
    return SimpleNamespace(update_id=update_id)


@pytest.mark.parametrize("genuine", [uo.FAILED_PERMANENT, uo.FAILED_TRANSIENT])
def test_collect_outcomes_preserves_genuine_failure(tmp_path, genuine):
    """`collect_outcomes` الحقيقي مايحوّلش فئة فشل حقيقية على صف NULL لـlegacy_null."""
    db = _db(tmp_path)
    _seed_legacy(db, 11)
    db.mark_update_outcome(11, NOW, genuine, reason="real-evidence")
    pairs = _poller(db).collect_outcomes([_fake_update(11)])
    assert pairs == [(11, genuine)]


def test_collect_outcomes_commit_keeps_failed_permanent(tmp_path):
    """المسار الفعلي (collect → commit) مايمسحش `failed_permanent` ولا سببه."""
    db = _db(tmp_path)
    _seed_legacy(db, 11)
    db.mark_update_outcome(11, NOW, uo.FAILED_PERMANENT, reason="real-bug-evidence")
    poller = _poller(db)
    boundary = db.commit_batch_outcomes(poller.collect_outcomes([_fake_update(11)]), NOW)
    row = db._conn.execute(
        "SELECT outcome, reason FROM update_failures WHERE update_id=11"
    ).fetchone()
    assert row["outcome"] == uo.FAILED_PERMANENT
    assert row["reason"] == "real-bug-evidence"
    assert boundary is None  # فشل حقيقي ⇒ مايتجاوزش (fail-closed كما هو)
    assert _row_outcome(db, 11) is None


def test_process_updates_keeps_genuine_failure_and_blocks_offset(tmp_path):
    """`process_updates` الكامل: الفئة محفوظة + الحدّ/الـoffset مايتقدّموش."""
    db = _db(tmp_path)
    _seed_legacy(db, 11)
    db.mark_update_outcome(11, NOW, uo.FAILED_PERMANENT, reason="keep")
    poller = _poller(db)
    boundary = asyncio.run(poller.process_updates([_fake_update(11)]))
    assert boundary is None
    assert poller._next_offset is None
    row = db._conn.execute(
        "SELECT outcome, reason FROM update_failures WHERE update_id=11"
    ).fetchone()
    assert (row["outcome"], row["reason"]) == (uo.FAILED_PERMANENT, "keep")


def test_collect_outcomes_maps_derived_partial_to_legacy_null(tmp_path):
    """الفئة المشتقّة `partial_or_unknown` مش دليل فشل ⇒ لسه بتتحوّل `legacy_null` (D5)."""
    db = _db(tmp_path)
    _seed_legacy(db, 11)
    db.mark_update_outcome(11, NOW, uo.PARTIAL_OR_UNKNOWN, reason="auto")
    assert _poller(db).collect_outcomes([_fake_update(11)]) == [(11, uo.LEGACY_NULL)]


def test_process_updates_advances_offset_for_resolved_legacy(tmp_path):
    """حسم مشغّل ⇒ `process_updates` الكامل بيقدّم الحدّ والـoffset، والفئة الأصلية محفوظة."""
    db = _db(tmp_path)
    db.mark_update_outcome(10, NOW, uo.DURABLE_COMPLETED)
    _seed_legacy(db, 11)
    db.mark_update_outcome(11, NOW, uo.FAILED_PERMANENT, reason="keep-me")
    assert (
        db.record_legacy_null_resolution(11, reason="r", actor_id=OWNER_ID, now=NOW)
        == db.LEGACY_SKIP_OK
    )
    poller = _poller(db)
    boundary = asyncio.run(
        poller.process_updates([_fake_update(10), _fake_update(11)])
    )
    assert boundary == 11
    assert poller._next_offset == 12
    assert _row_outcome(db, 11) is None  # NULL محفوظ
    row = db._conn.execute(
        "SELECT outcome, reason FROM update_failures WHERE update_id=11"
    ).fetchone()
    assert (row["outcome"], row["reason"]) == (uo.FAILED_PERMANENT, "keep-me")


# ============================================================================
# 11) OHB2-F01-L2/A — كل معرّف يظهر مرة واحدة في `/updates_status`
# ============================================================================
def _status(db) -> str:
    return h._updates_status_text(db)


def test_status_lists_legacy_id_only_once(tmp_path):
    db = _db(tmp_path)
    _seed_legacy(db, 11)
    db.mark_update_outcome(11, NOW, uo.PARTIAL_OR_UNKNOWN, reason="auto")
    db.mark_update_outcome(20, NOW, uo.FAILED_PERMANENT, reason="ValueError")
    db.close()
    db = _db(tmp_path)  # التصنيف عند الفتح
    text = _status(db)
    assert text.count("  - 11 |") == 1  # قسم legacy مرة واحدة
    assert "11 | legacy_null" in text
    assert "11 | failed_permanent" not in text  # مش في قسم الفشل
    assert "20 | failed_permanent" in text  # الفشل الحقيقي ظاهر
    assert "ValueError" in text


def test_status_counts_are_unique(tmp_path):
    db = _db(tmp_path)
    _seed_legacy(db, 11)
    db.mark_update_outcome(11, NOW, uo.PARTIAL_OR_UNKNOWN)
    db.mark_update_outcome(20, NOW, uo.FAILED_PERMANENT, reason="boom")
    assert "عدد المعلّق: 2 (فشل: 1 · قديم بلا نتيجة: 1)" in _status(db)


def test_status_first_obstacle_is_lowest_id(tmp_path):
    db = _db(tmp_path)
    _seed_legacy(db, 30)
    db.mark_update_outcome(31, NOW, uo.FAILED_PERMANENT, reason="boom")
    text = _status(db)
    assert "أول عائق: 30 | legacy_null" in text
    assert "أول فشل: 31 | failed_permanent" in text


def test_status_failure_leads_when_id_is_lower(tmp_path):
    db = _db(tmp_path)
    db.mark_update_outcome(32, NOW, uo.FAILED_PERMANENT, reason="boom")
    _seed_legacy(db, 33)
    text = _status(db)
    assert "أول عائق: 32 | failed_permanent" in text
    assert "أول فشل" not in text


def test_status_resolved_rows_absent_from_both_sections(tmp_path):
    db = _db(tmp_path)
    _seed_legacy(db, 40)
    db.mark_update_outcome(40, NOW, uo.FAILED_PERMANENT, reason="x")
    db.record_legacy_null_resolution(40, reason="r", actor_id=OWNER_ID, now=NOW)
    text = _status(db)
    assert "legacy NULL" not in text
    assert "40 | failed_permanent" not in text
    assert "مفيش تحديثات فاشلة" in text


def test_status_does_not_hide_a_failure_behind_legacy(tmp_path):
    """لو الصف القديم هو أول عائق، الفشل الحقيقي لازم يفضل معروضًا بتفاصيله."""
    db = _db(tmp_path)
    _seed_legacy(db, 5)
    db.mark_update_outcome(6, NOW, uo.FAILED_PERMANENT, reason="must-show")
    text = _status(db)
    assert "أول عائق: 5 | legacy_null" in text
    assert "أول فشل: 6 | failed_permanent" in text
    assert "must-show" in text


# ============================================================================
# 12) OHB2-F01-L2/B — الحالة المحسومة بتفضل ممثَّلة بعد التقليم
# ============================================================================
def test_resolution_represented_after_prune(tmp_path):
    db = _db(tmp_path)
    _seed_legacy(db, 50)
    assert (
        db.record_legacy_null_resolution(50, reason="r", actor_id=OWNER_ID, now=NOW)
        == db.LEGACY_SKIP_OK
    )
    boundary = db.commit_batch_outcomes([(50, db.update_outcome(50))], NOW)
    assert boundary == 50
    assert _row_outcome(db, 50) is None
    db.prune_processed_updates(boundary=50)
    assert db._conn.execute(
        "SELECT 1 FROM processed_updates WHERE update_id=50"
    ).fetchone() is None
    assert db.update_outcome(50) == uo.OPERATOR_SKIPPED
    assert db.is_update_acknowledgment_eligible(50) is True
    # قراءات متكرّرة + إعادة فتح
    assert db.update_outcome(50) == uo.OPERATOR_SKIPPED
    db.close()
    reopened = _db(tmp_path)
    assert reopened.update_outcome(50) == uo.OPERATOR_SKIPPED


def test_prune_does_not_recreate_resolved_row(tmp_path):
    db = _db(tmp_path)
    _seed_legacy(db, 51)
    db.record_legacy_null_resolution(51, reason="r", actor_id=OWNER_ID, now=NOW)
    db.prune_processed_updates(boundary=51)
    db.commit_batch_outcomes([(51, uo.OPERATOR_SKIPPED)], NOW)
    assert db._conn.execute(
        "SELECT 1 FROM processed_updates WHERE update_id=51"
    ).fetchone() is None
    assert db._conn.execute(
        "SELECT COUNT(*) FROM update_resolutions WHERE update_id=51"
    ).fetchone()[0] == 1


def test_pruned_unresolved_legacy_is_not_fabricated(tmp_path):
    db = _db(tmp_path)
    _seed_legacy(db, 52)
    db.prune_processed_updates(boundary=52)
    assert db.update_outcome(52) in (None, uo.LEGACY_NULL)
    assert db.is_update_acknowledgment_eligible(52) is False


def test_l1_resolution_represented_after_prune(tmp_path):
    db = _db(tmp_path)
    db.mark_update_outcome(53, NOW, uo.FAILED_PERMANENT, reason="x")
    assert db.record_operator_skip(53, reason="r", actor_id=OWNER_ID, now=NOW) == db.SKIP_OK
    db.commit_batch_outcomes([(53, uo.OPERATOR_SKIPPED)], NOW)
    db.prune_processed_updates(boundary=53)
    assert db.update_outcome(53) == uo.OPERATOR_SKIPPED
    assert db.is_update_acknowledgment_eligible(53) is True


# ============================================================================
# 13) L1-skipped rows must leave the outstanding-failure section
#     (recorded audit must stay visible — nothing is hidden)
# ============================================================================
def test_status_l1_skipped_row_leaves_failure_section(tmp_path):
    db = _db(tmp_path)
    db.mark_update_outcome(60, NOW, uo.FAILED_PERMANENT, reason="boom")
    assert (
        db.record_operator_skip(60, reason="handled elsewhere", actor_id=OWNER_ID, now=NOW)
        == db.SKIP_OK
    )
    text = _status(db)
    assert "مفيش تحديثات فاشلة" in text
    assert "60 | failed_permanent" not in text
    assert "  - 60 | skip | كان: failed_permanent" in text


def test_status_l1_skip_keeps_other_failures_visible(tmp_path):
    db = _db(tmp_path)
    db.mark_update_outcome(61, NOW, uo.FAILED_PERMANENT, reason="skip-me")
    db.mark_update_outcome(62, NOW, uo.FAILED_TRANSIENT, reason="still-open")
    db.record_operator_skip(61, reason="r", actor_id=OWNER_ID, now=NOW)
    text = _status(db)
    assert "62 | failed_transient" in text
    assert "still-open" in text
    assert "61 | failed_permanent" not in text
    assert "عدد المعلّق: 1 (فشل: 1 · قديم بلا نتيجة: 0)" in text
