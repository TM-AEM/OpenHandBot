"""OHB2-F01 — استرجاع المشغّل لتحديثات فاشلة (تخطّي صريح + سجل تدقيق).

بيغطّي:
1. بقاء `FAILED_PERMANENT` غير مؤهّل ⇒ إعادة تنفيذ/إعادة تسليم (fail-closed كما هو).
2. `operator_skipped` مؤهّل للإقرار، وباقي فئات الفشل لسه غير مؤهّلة.
3. قرار المشغّل ذرّي (معاملة واحدة) + append-only + حتمي عند التكرار.
4. تقدّم الحدّ عبر البادئة المؤهّلة **بس** (عزل التحديثات الأخرى).
5. حفظ دليل الفشل الأصلي (outcome/reason/failed_at) بعد التخطّي.
6. إصلاح N1: `reason=None` مايمحوش سببًا محفوظًا.
7. أوامر `/updates_status` (قراءة فقط) و`/updates_skip` (تفويض + تأكيد + سبب).
8. crash/restart/dedupe بعد الحسم.

مفيش شبكة ولا قاعدة حيّة: قاعدة معزولة في `tmp_path`.
"""
from __future__ import annotations

import asyncio
import sqlite3
from pathlib import Path
from types import SimpleNamespace

import pytest

import bot.handlers as h
from bot import update_outcomes as uo
from bot.db import Database
from bot.polling import TelegramPoller

OWNER_ID = 7
CHAT_ID = 99
NOW = "2026-01-01T00:00:00+00:00"


# ------------------------------------------------------------------ أدوات
def _db(tmp_path) -> Database:
    return Database(str(Path(tmp_path) / "f01.sqlite3"))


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


def _update(user_id=OWNER_ID, *, chat_type="private", update_id=500, args=None):
    msg = FakeMessage()
    msg.text = "/cmd"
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


def _seed_failure(db, update_id: int, outcome: str = uo.FAILED_PERMANENT, reason="RuntimeError"):
    db.mark_update_outcome(update_id, NOW, outcome, reason=reason)


# ============================================================================
# 1) الأهلية — fail-closed كما هي + العضو الجديد
# ============================================================================
def test_operator_skipped_is_ack_eligible():
    assert uo.is_ack_eligible(uo.OPERATOR_SKIPPED) is True
    assert uo.OPERATOR_SKIPPED in uo._ACK_ELIGIBLE


@pytest.mark.parametrize(
    "outcome",
    [uo.FAILED_TRANSIENT, uo.FAILED_PERMANENT, uo.PARTIAL_OR_UNKNOWN, None, "", "garbage"],
)
def test_failure_classes_remain_ineligible(outcome):
    assert uo.is_ack_eligible(outcome) is False


def test_boundary_accepts_operator_skipped_only_in_prefix():
    outcomes = {10: uo.DURABLE_COMPLETED, 11: uo.OPERATOR_SKIPPED, 12: uo.FAILED_PERMANENT}
    assert uo.acknowledgment_boundary([10, 11, 12], outcomes) == 11


# ============================================================================
# 2) محلّل الأمر
# ============================================================================
def test_parse_skip_args_valid():
    assert h._parse_updates_skip_args(["123", "confirm", "handler", "bug"]) == (123, "handler bug")
    assert h._parse_updates_skip_args(["1", "CONFIRM", "x"]) == (1, "x")


@pytest.mark.parametrize(
    "args",
    [
        [],
        ["123"],
        ["123", "confirm"],
        ["abc", "confirm", "x"],
        ["0", "confirm", "x"],
        ["-5", "confirm", "x"],
        ["١٢٣", "confirm", "x"],  # أرقام عربية — مرفوضة (ASCII فقط)
        ["123", "yes", "x"],
        ["123", "confirm", "   "],
        ["123", "confirm", "a" * 201],
        ["123", "confirm", "bad\nreason"],
        ["123", "confirm", "bad\x00reason"],
    ],
)
def test_parse_skip_args_rejects(args):
    assert h._parse_updates_skip_args(args) is None


# ============================================================================
# 3) قرار التخطّي — الذرّية والحتمية والعزل
# ============================================================================
def test_skip_ok_writes_resolution_and_processed(tmp_path):
    db = _db(tmp_path)
    _seed_failure(db, 11)
    assert db.record_operator_skip(11, reason="handler-bug", actor_id=OWNER_ID, now=NOW) == db.SKIP_OK
    assert db.update_outcome(11) == uo.OPERATOR_SKIPPED
    rows = db.list_recent_update_resolutions(5)
    assert len(rows) == 1
    assert rows[0]["update_id"] == 11
    assert rows[0]["action"] == "skip"
    assert rows[0]["prior_outcome"] == uo.FAILED_PERMANENT


def test_skip_preserves_original_failure_evidence(tmp_path):
    db = _db(tmp_path)
    _seed_failure(db, 11, reason="ValueError")
    before = db.update_failure(11)
    db.record_operator_skip(11, reason="r", actor_id=OWNER_ID, now=NOW)
    assert db.update_failure(11) == before == uo.FAILED_PERMANENT
    row = db._conn.execute(
        "SELECT outcome, reason, failed_at FROM update_failures WHERE update_id=11"
    ).fetchone()
    assert (row["outcome"], row["reason"], row["failed_at"]) == (
        uo.FAILED_PERMANENT,
        "ValueError",
        NOW,
    )


def test_skip_rejects_unknown_update(tmp_path):
    db = _db(tmp_path)
    assert db.record_operator_skip(999, reason="r", actor_id=OWNER_ID, now=NOW) == db.SKIP_UNKNOWN_UPDATE
    assert db.list_recent_update_resolutions(5) == []


def test_skip_rejects_already_processed(tmp_path):
    db = _db(tmp_path)
    db.mark_update_outcome(11, NOW, uo.DURABLE_COMPLETED)
    assert db.record_operator_skip(11, reason="r", actor_id=OWNER_ID, now=NOW) == db.SKIP_ALREADY_RESOLVED
    assert db.list_recent_update_resolutions(5) == []


def test_skip_rejects_at_or_below_boundary(tmp_path):
    """الحدّ محفوظ والصف اتقلّم (زي `prune_processed_updates`) ⇒ رفض بالحدّ مش بالصف."""
    db = _db(tmp_path)
    db.commit_batch_outcomes([(10, uo.DURABLE_COMPLETED)], NOW)
    assert db.get_acknowledgment_boundary() == 10
    db._conn.execute("DELETE FROM processed_updates WHERE update_id=10")
    db._conn.commit()
    _seed_failure(db, 10)
    assert db.record_operator_skip(10, reason="r", actor_id=OWNER_ID, now=NOW) == db.SKIP_ALREADY_ACKNOWLEDGED
    assert db.list_recent_update_resolutions(5) == []


def test_skip_allows_partial_or_unknown(tmp_path):
    """L1: `partial_or_unknown` بقى قابلًا للتخطّي اليدوي — لكن بنفس ضوابط المالك."""
    db = _db(tmp_path)
    _seed_failure(db, 11, outcome=uo.PARTIAL_OR_UNKNOWN, reason=None)
    assert db.record_operator_skip(11, reason="r", actor_id=OWNER_ID, now=NOW) == db.SKIP_OK
    assert db.update_outcome(11) == uo.OPERATOR_SKIPPED
    rows = db.list_recent_update_resolutions(5)
    assert len(rows) == 1 and rows[0]["prior_outcome"] == uo.PARTIAL_OR_UNKNOWN
    # الدليل الأصلي كما هو (reason كان None أصلًا)
    assert db.update_failure(11) == uo.PARTIAL_OR_UNKNOWN


def test_skip_rejects_unknown_outcome_value(tmp_path):
    """القائمة allow-list مغلقة: أي قيمة غريبة في `update_failures` مش قابلة للتخطّي."""
    db = _db(tmp_path)
    db._conn.execute(
        "INSERT INTO update_failures(update_id, outcome, reason, failed_at) VALUES(?,?,?,?)",
        (11, "something_else", "x", NOW),
    )
    db._conn.commit()
    assert db.record_operator_skip(11, reason="r", actor_id=OWNER_ID, now=NOW) == db.SKIP_NOT_SKIPPABLE
    assert db.list_recent_update_resolutions(5) == []


def test_skip_allows_transient(tmp_path):
    db = _db(tmp_path)
    _seed_failure(db, 11, outcome=uo.FAILED_TRANSIENT, reason="OperationalError")
    assert db.record_operator_skip(11, reason="r", actor_id=OWNER_ID, now=NOW) == db.SKIP_OK


def test_skip_is_idempotent(tmp_path):
    db = _db(tmp_path)
    _seed_failure(db, 11)
    assert db.record_operator_skip(11, reason="first", actor_id=OWNER_ID, now=NOW) == db.SKIP_OK
    assert db.record_operator_skip(11, reason="second", actor_id=OWNER_ID, now=NOW) == db.SKIP_ALREADY_RESOLVED
    rows = db.list_recent_update_resolutions(5)
    assert len(rows) == 1
    assert rows[0]["prior_outcome"] == uo.FAILED_PERMANENT
    stored = db._conn.execute("SELECT reason FROM update_resolutions").fetchall()
    assert [r["reason"] for r in stored] == ["first"]  # القرار الأول غير قابل للتغيير


class _CommitFailsConn:
    """بروكسي اتصال: كل حاجة بتتفوّض، لكن `commit` بيفشل (محاكاة انهيار قبل الحسم)."""

    def __init__(self, conn):
        self._conn = conn

    def __getattr__(self, name):
        return getattr(self._conn, name)

    def commit(self):
        raise sqlite3.OperationalError("disk I/O error")


def test_skip_rolls_back_both_writes_on_commit_failure(tmp_path, monkeypatch):
    db = _db(tmp_path)
    _seed_failure(db, 11)
    real = db._conn
    monkeypatch.setattr(db, "_conn", _CommitFailsConn(real))
    with pytest.raises(sqlite3.OperationalError):
        db.record_operator_skip(11, reason="r", actor_id=OWNER_ID, now=NOW)
    monkeypatch.setattr(db, "_conn", real)
    assert db.list_recent_update_resolutions(5) == []
    assert db.update_outcome(11) == uo.FAILED_PERMANENT
    assert db.update_is_processed(11) is False


def test_boundary_advances_only_across_eligible_prefix(tmp_path):
    db = _db(tmp_path)
    _seed_failure(db, 11)
    _seed_failure(db, 12)
    db.record_operator_skip(11, reason="r", actor_id=OWNER_ID, now=NOW)
    boundary = db.commit_batch_outcomes(
        [(10, uo.DURABLE_COMPLETED), (11, uo.OPERATOR_SKIPPED), (12, uo.FAILED_PERMANENT)], NOW
    )
    assert boundary == 11  # 12 لسه حاجز
    assert db.get_acknowledgment_boundary() == 11


def test_earlier_failure_still_blocks_after_skip(tmp_path):
    db = _db(tmp_path)
    _seed_failure(db, 9)
    _seed_failure(db, 10)
    db.record_operator_skip(10, reason="r", actor_id=OWNER_ID, now=NOW)
    boundary = db.commit_batch_outcomes(
        [(9, uo.FAILED_PERMANENT), (10, uo.OPERATOR_SKIPPED)], NOW
    )
    assert boundary is None
    assert db.get_acknowledgment_boundary() is None


def test_restart_preserves_resolution(tmp_path):
    path = str(Path(tmp_path) / "restart.sqlite3")
    db1 = Database(path)
    _seed_failure(db1, 11)
    assert db1.record_operator_skip(11, reason="keep", actor_id=OWNER_ID, now=NOW) == db1.SKIP_OK
    db1.commit_batch_outcomes([(10, uo.DURABLE_COMPLETED), (11, uo.OPERATOR_SKIPPED)], NOW)
    db1.close()

    db2 = Database(path)
    assert db2.update_outcome(11) == uo.OPERATOR_SKIPPED
    assert db2.get_acknowledgment_boundary() == 11
    rows = db2.list_recent_update_resolutions(5)
    assert len(rows) == 1 and rows[0]["prior_outcome"] == uo.FAILED_PERMANENT
    assert db2.record_operator_skip(11, reason="again", actor_id=OWNER_ID, now=NOW) == db2.SKIP_ALREADY_RESOLVED


# ============================================================================
# 4) N1 — سبب الفشل مايتمحوش
# ============================================================================
def test_reason_survives_commit_batch_outcomes(tmp_path):
    db = _db(tmp_path)
    db.mark_update_outcome(11, NOW, uo.FAILED_PERMANENT, reason="ValueError")
    db.commit_batch_outcomes([(11, uo.FAILED_PERMANENT)], NOW)
    row = db._conn.execute("SELECT reason FROM update_failures WHERE update_id=11").fetchone()
    assert row["reason"] == "ValueError"


def test_null_reason_never_erases_prior(tmp_path):
    db = _db(tmp_path)
    db.mark_update_outcome(11, NOW, uo.FAILED_PERMANENT, reason="KeyError")
    db.mark_update_outcome(11, NOW, uo.FAILED_PERMANENT, reason=None)
    row = db._conn.execute("SELECT reason FROM update_failures WHERE update_id=11").fetchone()
    assert row["reason"] == "KeyError"


def test_newer_non_null_reason_replaces(tmp_path):
    db = _db(tmp_path)
    db.mark_update_outcome(11, NOW, uo.FAILED_PERMANENT, reason="KeyError")
    db.mark_update_outcome(11, NOW, uo.FAILED_PERMANENT, reason="TypeError")
    row = db._conn.execute("SELECT reason FROM update_failures WHERE update_id=11").fetchone()
    assert row["reason"] == "TypeError"


# ============================================================================
# 5) الاستطلاع — الفشل يعيد المحاولة ولا يتخطّى تلقائيًا
# ============================================================================
class _FakeApp:
    """تطبيق وهمي: طابور تحديثات + عامل يعالج عنصرًا واحدًا في المرة (زي PTB)."""

    def __init__(self, db, on_update):
        self.bot_data = {"db": db}
        self.update_queue: asyncio.Queue = asyncio.Queue()
        self._on_update = on_update
        self.calls = 0

    async def consume(self):
        while True:
            update = await self.update_queue.get()
            try:
                self.calls += 1
                await self._on_update(update)
            except Exception as exc:  # noqa: BLE001 — محاكاة `handle_processing_error`
                ctx = SimpleNamespace(bot_data={"db": self.bot_data["db"]})
                h.record_update_failure(update, ctx, exc)
            finally:
                self.update_queue.task_done()


async def _run_cycle(db, on_update, batch):
    app = _FakeApp(db, on_update)
    task = asyncio.create_task(app.consume())
    poller = TelegramPoller(app, db)
    try:
        await poller.process_updates([SimpleNamespace(update_id=uid) for uid in batch])
    finally:
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            pass
    return app


async def test_permanent_failure_retries_and_blocks(tmp_path):
    db = _db(tmp_path)

    async def _fail(update):
        raise RuntimeError("boom")

    app1 = await _run_cycle(db, _fail, [11])
    app2 = await _run_cycle(db, _fail, [11])

    assert app1.calls == 1 and app2.calls == 1  # اتنفّذ تاني ⇒ مفيش dedupe لفشل
    assert db.update_is_processed(11) is False
    assert db.update_outcome(11) == uo.FAILED_PERMANENT
    assert db.get_acknowledgment_boundary() is None
    # N1: السبب محفوظ رغم كتابة `commit_batch_outcomes` بـ NULL
    row = db._conn.execute("SELECT reason FROM update_failures WHERE update_id=11").fetchone()
    assert row["reason"] == "RuntimeError"


async def test_no_automatic_skip_over_many_cycles(tmp_path):
    db = _db(tmp_path)

    async def _fail(update):
        raise RuntimeError("boom")

    for _ in range(3):
        await _run_cycle(db, _fail, [11])
    assert db.list_recent_update_resolutions(5) == []
    assert db.get_acknowledgment_boundary() is None


async def test_crash_after_skip_commit_prevents_reexecution(tmp_path):
    """بعد الحسم: إعادة التسليم بتتصدّ بالـ dedupe ⇒ مفيش تنفيذ تاني للـ handler."""
    db = _db(tmp_path)
    _seed_failure(db, 11)
    assert db.record_operator_skip(11, reason="r", actor_id=OWNER_ID, now=NOW) == db.SKIP_OK
    # محاكاة إعادة تشغيل: poller جديد، والـ handler بيتنادى بس لو مش «معالَج».
    executed = {"n": 0}

    async def _handler(update):
        if db.update_is_processed(update.update_id):
            return  # dedupe (زي `dedupe_update`)
        executed["n"] += 1

    await _run_cycle(db, _handler, [11])
    assert executed["n"] == 0
    assert db.get_acknowledgment_boundary() == 11


# ============================================================================
# 5b) OD-02 Option B — التخطّي المشغّلي يُفحص **قبل** الإرسال
# ============================================================================
async def test_operator_skipped_update_is_not_dispatched(tmp_path):
    """تحديث مسجّل `operator_skipped` نهائيًّا مايتوزّعش تاني، والحدّ يتقدّم بالنتيجة المحفوظة."""
    db = _db(tmp_path)
    _seed_failure(db, 11)
    assert db.record_operator_skip(11, reason="r", actor_id=OWNER_ID, now=NOW) == db.SKIP_OK

    async def _handler(update):
        raise AssertionError("تحديث متخطّى اتوزّع")

    app = await _run_cycle(db, _handler, [11])
    assert app.calls == 0
    assert db.get_acknowledgment_boundary() == 11
    assert db.update_outcome(11) == uo.OPERATOR_SKIPPED


async def test_unskipped_failure_is_still_dispatched(tmp_path):
    """حماية من التوسّع: `failed_permanent` غير المحسوم يفضل يتوزّع (إعادة محاولة زي الأول)."""
    db = _db(tmp_path)
    _seed_failure(db, 11)

    async def _fail(update):
        raise RuntimeError("boom")

    app = await _run_cycle(db, _fail, [11])
    assert app.calls == 1
    assert db.update_outcome(11) == uo.FAILED_PERMANENT
    assert db.get_acknowledgment_boundary() is None


async def test_rejected_ineligible_is_still_dispatched(tmp_path):
    """فئة مؤهّلة غير `operator_skipped` (`rejected_ineligible`) مايتغيّرش سلوك إرسالها."""
    db = _db(tmp_path)
    db.mark_update_outcome(12, NOW, uo.REJECTED_INELIGIBLE, reason="text_document_too_large")

    async def _ok(update):
        return None

    app = await _run_cycle(db, _ok, [12])
    assert app.calls == 1
    assert db.update_outcome(12) == uo.REJECTED_INELIGIBLE


async def test_mixed_batch_skips_only_the_resolved_update(tmp_path):
    """دفعة مختلطة: المتخطّى مايتوزّعش، والباقي يتوزّع بترتيبه، والحدّ يتقدّم للاتنين."""
    db = _db(tmp_path)
    _seed_failure(db, 11)
    assert db.record_operator_skip(11, reason="r", actor_id=OWNER_ID, now=NOW) == db.SKIP_OK
    seen: list[int] = []

    async def _ok(update):
        seen.append(update.update_id)
        db.mark_update_outcome(update.update_id, NOW, uo.DURABLE_COMPLETED)

    app = await _run_cycle(db, _ok, [11, 12])
    assert app.calls == 1
    assert seen == [12]
    assert db.get_acknowledgment_boundary() == 12


# ============================================================================
# 6) الأوامر
# ============================================================================
def _state_snapshot(db):
    """لقطة لكل الحالة اللي المفروض `/updates_status` مايلمسهاش."""
    return {
        "failures": [
            tuple(r)
            for r in db._conn.execute(
                "SELECT update_id, outcome, reason, failed_at FROM update_failures ORDER BY update_id"
            )
        ],
        "resolutions": db._conn.execute("SELECT COUNT(*) AS n FROM update_resolutions").fetchone()["n"],
        "boundary": db.get_acknowledgment_boundary(),
    }


def test_updates_status_does_not_touch_polling_or_operator_state(tmp_path):
    """قراءة فقط: مفيش أي تغيير في update_failures / update_resolutions / الحدّ.

    ملاحظة مقصودة: الأمر بيسجّل نتيجة تحديثه **نفسه** (explicitly_ignored) عشان مايتحوّلش
    لتحديث poison غير محدود — ده أثره الوحيد، ومش بيمسّ حالة الاستطلاع.
    """
    db = _db(tmp_path)
    _seed_failure(db, 11, reason="ValueError")
    db.commit_batch_outcomes([(10, uo.DURABLE_COMPLETED), (11, uo.FAILED_PERMANENT)], NOW)
    before = _state_snapshot(db)
    ctx = _ctx(db)
    update = _update(update_id=500)
    asyncio.run(h.updates_status(update, ctx))
    assert _state_snapshot(db) == before, "‏/updates_status غيّر حالة الاستطلاع"
    assert len(update.message.replies) == 1
    assert db.update_outcome(500) == uo.EXPLICITLY_IGNORED


def test_updates_status_reports_boundary_and_failure(tmp_path):
    db = _db(tmp_path)
    _seed_failure(db, 11, reason="ValueError")
    db.commit_batch_outcomes([(10, uo.DURABLE_COMPLETED), (11, uo.FAILED_PERMANENT)], NOW)
    ctx = _ctx(db)
    update = _update(update_id=500)
    asyncio.run(h.updates_status(update, ctx))
    text = update.message.replies[0]
    assert "10" in text  # الحدّ
    assert "11" in text and "failed_permanent" in text and "ValueError" in text
    assert "/updates_skip" in text


def test_updates_status_empty_state(tmp_path):
    db = _db(tmp_path)
    ctx = _ctx(db)
    update = _update(update_id=500)
    asyncio.run(h.updates_status(update, ctx))
    assert "مفيش تحديثات فاشلة" in update.message.replies[0]


def test_updates_skip_command_happy_path(tmp_path):
    db = _db(tmp_path)
    _seed_failure(db, 11)
    ctx = _ctx(db, args=["11", "confirm", "handler-bug"])
    update = _update(update_id=500)
    asyncio.run(h.updates_skip(update, ctx))
    assert db.update_outcome(11) == uo.OPERATOR_SKIPPED
    assert "تم تخطّي" in update.message.replies[0]
    # أمر المشغّل نفسه بقى مؤهّل (مش poison جديد)
    assert db.update_outcome(500) == uo.DURABLE_COMPLETED


def test_updates_skip_transient_shows_warning(tmp_path):
    db = _db(tmp_path)
    _seed_failure(db, 11, outcome=uo.FAILED_TRANSIENT, reason="OperationalError")
    ctx = _ctx(db, args=["11", "confirm", "stuck"])
    update = _update(update_id=500)
    asyncio.run(h.updates_skip(update, ctx))
    assert "⚠️" in update.message.replies[0]


def test_updates_skip_unauthorized_user(tmp_path):
    db = _db(tmp_path)
    _seed_failure(db, 11)
    ctx = _ctx(db, allowed=(OWNER_ID,), args=["11", "confirm", "x"])
    update = _update(user_id=999, update_id=500)
    asyncio.run(h.updates_skip(update, ctx))
    assert update.message.replies == []
    assert db.list_recent_update_resolutions(5) == []
    assert db.update_outcome(11) == uo.FAILED_PERMANENT


def test_updates_skip_rejected_in_group_chat(tmp_path):
    db = _db(tmp_path)
    _seed_failure(db, 11)
    ctx = _ctx(db, args=["11", "confirm", "x"])
    update = _update(chat_type="group", update_id=500)
    asyncio.run(h.updates_skip(update, ctx))
    assert update.message.replies == []
    assert db.list_recent_update_resolutions(5) == []


@pytest.mark.parametrize(
    "args",
    [["11", "confirm"], ["11"], ["11", "yes", "x"], ["abc", "confirm", "x"], ["11", "confirm", " "]],
)
def test_updates_skip_bad_syntax(tmp_path, args):
    db = _db(tmp_path)
    _seed_failure(db, 11)
    ctx = _ctx(db, args=args)
    update = _update(update_id=500)
    asyncio.run(h.updates_skip(update, ctx))
    assert "استخدام" in update.message.replies[0]
    assert db.list_recent_update_resolutions(5) == []
    assert db.update_outcome(500) == uo.EXPLICITLY_IGNORED  # الأمر نفسه محسوم، مش poison


def test_updates_skip_duplicate_is_deterministic(tmp_path):
    db = _db(tmp_path)
    _seed_failure(db, 11)
    first = _update(update_id=500)
    asyncio.run(h.updates_skip(first, _ctx(db, args=["11", "confirm", "r"])))
    second = _update(update_id=501)
    asyncio.run(h.updates_skip(second, _ctx(db, args=["11", "confirm", "r"])))
    assert "تم تخطّي" in first.message.replies[0]
    assert "محسوم بالفعل" in second.message.replies[0]
    assert len(db.list_recent_update_resolutions(5)) == 1


def test_updates_skip_unknown_update_message(tmp_path):
    db = _db(tmp_path)
    ctx = _ctx(db, args=["777", "confirm", "r"])
    update = _update(update_id=500)
    asyncio.run(h.updates_skip(update, ctx))
    assert "مفيش فشل مسجّل" in update.message.replies[0]
    assert db.list_recent_update_resolutions(5) == []


# ============================================================================
# 7) OHB2-F01-L1 — `partial_or_unknown` بتخطّي يدوي + تحذير أقوى
# ============================================================================
def test_updates_skip_partial_unknown_shows_strong_warning(tmp_path):
    db = _db(tmp_path)
    _seed_failure(db, 11, outcome=uo.PARTIAL_OR_UNKNOWN, reason=None)
    ctx = _ctx(db, args=["11", "confirm", "cancelled-midway"])
    update = _update(update_id=500)
    asyncio.run(h.updates_skip(update, ctx))
    text = update.message.replies[0]
    assert "تم تخطّي" in text
    assert "تحذير أقوى" in text
    assert "أثر خارجي" in text
    assert "بيمنع إعادة تنفيذ" in text
    assert "مش بيلغي" in text
    assert "مش بيعمل تسوية" in text
    assert db.update_outcome(11) == uo.OPERATOR_SKIPPED


def test_updates_skip_partial_unknown_unauthorized(tmp_path):
    db = _db(tmp_path)
    _seed_failure(db, 11, outcome=uo.PARTIAL_OR_UNKNOWN, reason=None)
    ctx = _ctx(db, allowed=(OWNER_ID,), args=["11", "confirm", "x"])
    update = _update(user_id=999, update_id=500)
    asyncio.run(h.updates_skip(update, ctx))
    assert update.message.replies == []
    assert db.list_recent_update_resolutions(5) == []
    assert db.update_outcome(11) == uo.PARTIAL_OR_UNKNOWN


def test_updates_skip_partial_unknown_rejected_in_group(tmp_path):
    db = _db(tmp_path)
    _seed_failure(db, 11, outcome=uo.PARTIAL_OR_UNKNOWN, reason=None)
    ctx = _ctx(db, args=["11", "confirm", "x"])
    update = _update(chat_type="group", update_id=500)
    asyncio.run(h.updates_skip(update, ctx))
    assert update.message.replies == []
    assert db.list_recent_update_resolutions(5) == []


@pytest.mark.parametrize("args", [["11"], ["11", "confirm"], ["11", "yes", "x"], ["11", "confirm", "  "]])
def test_updates_skip_partial_unknown_requires_confirm_and_reason(tmp_path, args):
    db = _db(tmp_path)
    _seed_failure(db, 11, outcome=uo.PARTIAL_OR_UNKNOWN, reason=None)
    ctx = _ctx(db, args=args)
    update = _update(update_id=500)
    asyncio.run(h.updates_skip(update, ctx))
    assert "استخدام" in update.message.replies[0]
    assert db.list_recent_update_resolutions(5) == []
    assert db.update_outcome(11) == uo.PARTIAL_OR_UNKNOWN


def test_partial_unknown_skip_rolls_back_both_writes(tmp_path, monkeypatch):
    db = _db(tmp_path)
    _seed_failure(db, 11, outcome=uo.PARTIAL_OR_UNKNOWN, reason=None)
    real = db._conn
    monkeypatch.setattr(db, "_conn", _CommitFailsConn(real))
    with pytest.raises(sqlite3.OperationalError):
        db.record_operator_skip(11, reason="r", actor_id=OWNER_ID, now=NOW)
    monkeypatch.setattr(db, "_conn", real)
    assert db.list_recent_update_resolutions(5) == []
    assert db.update_failure(11) == uo.PARTIAL_OR_UNKNOWN
    assert db.update_is_processed(11) is False


def test_partial_unknown_skip_is_idempotent(tmp_path):
    db = _db(tmp_path)
    _seed_failure(db, 11, outcome=uo.PARTIAL_OR_UNKNOWN, reason=None)
    assert db.record_operator_skip(11, reason="first", actor_id=OWNER_ID, now=NOW) == db.SKIP_OK
    assert db.record_operator_skip(11, reason="second", actor_id=OWNER_ID, now=NOW) == db.SKIP_ALREADY_RESOLVED
    assert len(db.list_recent_update_resolutions(5)) == 1
    stored = db._conn.execute("SELECT reason FROM update_resolutions").fetchall()
    assert [r["reason"] for r in stored] == ["first"]


async def test_no_automatic_skip_for_partial_unknown(tmp_path):
    """فئة غامضة من غير أمر مشغّل: تفضل تعيد المحاولة وتحجب — مفيش تخطّي تلقائي."""
    db = _db(tmp_path)
    _seed_failure(db, 11, outcome=uo.PARTIAL_OR_UNKNOWN, reason=None)

    async def _no_outcome(update):
        return  # ابتلاع صامت: الـ handler خلص بدون أي نتيجة مؤهّلة

    apps = [await _run_cycle(db, _no_outcome, [11]) for _ in range(3)]
    assert sum(a.calls for a in apps) == 3  # اتعاد تنفيذه كل دورة
    assert db.list_recent_update_resolutions(5) == []
    assert db.update_outcome(11) == uo.PARTIAL_OR_UNKNOWN
    assert db.get_acknowledgment_boundary() is None
