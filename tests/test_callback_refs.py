"""OHB2-DEF-010 / O-1..O-7 — اختبارات طبقة `callback_refs`.

تغطي ما هو **محدَّد** في التصميم المعتمد فقط:
- O-1: رمز 12 حرفًا من `secrets`.
- O-2: TTL/الحدود، وحدود الانتهاء (strict `<`).
- O-3: تنظيف محدود + سقف مسار الإدراج + عدم رمي على فشل القاعدة.
- O-4: استهلاك ذرّي **مكوِّن للمعاملة** (لا BEGIN داخل المساعد).
- O-5: الجدول/الفهرسان، الترحيل 17→18، التكرار، والحفاظ على البيانات القائمة.

الضمان المُختبَر: **أثر واحد على الأكثر لكل رمز**. لا اختبار «exactly-once» لأنه
غير مُدَّعى في التصميم (تسليم تيليجرام أو ذرّية SQLite↔تيليجرام).
"""

from __future__ import annotations

import inspect
import logging
import sqlite3

import pytest

from bot import callback_refs
from bot.db import Database

CID = "a" * 56  # معرّف قانوني طويل يتجاوز كل حمولات `prefix:{cid}`


def _db(tmp_path) -> Database:
    return Database(str(tmp_path / "callback_refs.sqlite3"))


# ---------------------------------------------------------------------------
# O-1 — شكل الرمز
# ---------------------------------------------------------------------------
def test_o1_token_length_and_alphabet():
    token = callback_refs.generate_token()
    assert len(token) == callback_refs.TOKEN_LENGTH == 12
    assert set(token) <= set(
        "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_"
    )


def test_o1_tokens_are_unique_in_practice():
    tokens = {callback_refs.generate_token() for _ in range(500)}
    assert len(tokens) == 500


def test_o1_issue_uses_12_char_token(tmp_path):
    db = _db(tmp_path)
    try:
        token = db.issue_callback_ref(CID, 42, "status", now=1000.0)
        assert len(token) == 12
        assert db.lookup_callback_ref(token)["conversation_id"] == CID
    finally:
        db.close()


# ---------------------------------------------------------------------------
# O-2 — TTL والحدود
# ---------------------------------------------------------------------------
def test_o2_approved_constants():
    assert callback_refs.TTL_SECONDS == 30 * 60
    assert callback_refs.MAX_ROWS == 5000
    assert callback_refs.PRUNE_BATCH == 200
    assert callback_refs.ISSUE_RETRIES == 3


def test_o2_expires_at_is_created_plus_ttl(tmp_path):
    db = _db(tmp_path)
    try:
        token = db.issue_callback_ref(CID, 42, "status", now=1234.5)
        row = db.lookup_callback_ref(token)
        assert row["created_at"] == pytest.approx(1234.5)
        assert row["expires_at"] == pytest.approx(1234.5 + callback_refs.TTL_SECONDS)
        assert row["consumed_at"] is None
    finally:
        db.close()


def test_o2_expiry_boundary_is_strict(tmp_path):
    db = _db(tmp_path)
    try:
        token = db.issue_callback_ref(CID, 42, "status", now=1000.0)
        expires_at = db.lookup_callback_ref(token)["expires_at"]
        with db._conn:
            assert (
                db.consume_callback_ref_nocommit(
                    token, telegram_id=42, action_scope="status", now=expires_at
                )[1]
                == callback_refs.EXPIRED
            )
        # لسه غير مستهلك: الفشل لا يكتب `consumed_at`.
        assert db.lookup_callback_ref(token)["consumed_at"] is None
    finally:
        db.close()


def test_o2_just_before_expiry_is_valid(tmp_path):
    db = _db(tmp_path)
    try:
        token = db.issue_callback_ref(CID, 42, "status", now=1000.0)
        expires_at = db.lookup_callback_ref(token)["expires_at"]
        with db._conn:
            row, status = db.consume_callback_ref_nocommit(
                token, telegram_id=42, action_scope="status", now=expires_at - 0.001
            )
        assert status == callback_refs.OK
        assert row["conversation_id"] == CID
    finally:
        db.close()


# ---------------------------------------------------------------------------
# O-3 — تنظيف محدود وسقف الإدراج
# ---------------------------------------------------------------------------
def test_o3_prune_is_bounded_by_batch(tmp_path):
    db = _db(tmp_path)
    try:
        for i in range(5):
            db.issue_callback_ref(CID, 42, "status", now=float(i))
        # كل الصفوف منتهية عند now=10_000، لكن الدفعة 2 ⇒ حذف 2 فقط.
        removed = db.prune_callback_refs(10_000.0, batch=2)
        assert removed == 2
        assert db.count_callback_refs() == 3
    finally:
        db.close()


def test_o3_prune_keeps_live_rows(tmp_path):
    db = _db(tmp_path)
    try:
        token = db.issue_callback_ref(CID, 42, "status", now=1000.0)
        assert db.prune_callback_refs(1000.0 + 60) == 0
        assert db.lookup_callback_ref(token) is not None
    finally:
        db.close()


def test_o3_prune_is_non_fatal_on_db_error(tmp_path):
    db = _db(tmp_path)
    db.close()  # أي استعلام بعده يرمي sqlite3.ProgrammingError (subclass of sqlite3.Error)
    assert db.prune_callback_refs(1000.0) == 0


def _fill(db, count: int, *, now: float = 1000.0) -> list[str]:
    return [db.issue_callback_ref(CID, 42, "status", now=now) for _ in range(count)]


def _snapshot(db, tokens: list[str]) -> dict[str, dict]:
    return {token: db.lookup_callback_ref(token) for token in tokens}


# ---------------------------------------------------------------------------
# A4-a — السعة: لا إبطال لمرجع حيّ، ورفض إصدار صريح عند الامتلاء
# ---------------------------------------------------------------------------
def test_capacity_full_rejects_and_preserves_every_live_row(tmp_path, monkeypatch):
    monkeypatch.setattr(callback_refs, "MAX_ROWS", 3)
    monkeypatch.setattr(callback_refs, "PRUNE_BATCH", 10)
    db = _db(tmp_path)
    try:
        tokens = _fill(db, 3)
        before = _snapshot(db, tokens)
        with pytest.raises(callback_refs.CallbackRefCapacityExhausted) as excinfo:
            db.issue_callback_ref(CID, 42, "status", now=1001.0)
        assert excinfo.value.live == 3
        assert excinfo.value.max_rows == 3
        assert excinfo.value.action_scope == "status"
        # لا صف جديد، ولا صف حيّ اتغيّر (حالة-بحالة، بما فيها consumed_at).
        assert db.count_callback_refs() == 3
        assert _snapshot(db, tokens) == before
        assert all(row["consumed_at"] is None for row in before.values())
    finally:
        db.close()


def test_capacity_failure_is_atomic_and_connection_stays_usable(tmp_path, monkeypatch):
    monkeypatch.setattr(callback_refs, "MAX_ROWS", 2)
    monkeypatch.setattr(callback_refs, "PRUNE_BATCH", 10)
    db = _db(tmp_path)
    try:
        tokens = _fill(db, 2)
        before = _snapshot(db, tokens)
        for _ in range(3):
            with pytest.raises(callback_refs.CallbackRefCapacityExhausted):
                db.issue_callback_ref(CID, 42, "files", now=1001.0)
        assert db.count_callback_refs() == 2
        assert _snapshot(db, tokens) == before
        # الاتصال/المعاملة سليمان: قراءة وكتابة لاحقتان تنجحان.
        assert db.prune_callback_refs(1002.0) == 0
        with db._conn:
            row, status = db.consume_callback_ref_nocommit(
                tokens[0], telegram_id=42, action_scope="status", now=1002.0
            )
        assert status == callback_refs.OK and row is not None
    finally:
        db.close()


def test_capacity_prunes_expired_then_issues(tmp_path, monkeypatch):
    monkeypatch.setattr(callback_refs, "MAX_ROWS", 2)
    monkeypatch.setattr(callback_refs, "PRUNE_BATCH", 10)
    db = _db(tmp_path)
    try:
        old = _fill(db, 2, now=1000.0)  # expires_at = 2800.0
        with pytest.raises(callback_refs.CallbackRefCapacityExhausted):
            db.issue_callback_ref(CID, 42, "status", now=2799.0)
        # بعد الانتهاء: التنظيف المشروع يفرّغ السعة ثم ينجح الإصدار.
        token = db.issue_callback_ref(CID, 42, "status", now=2800.0)
        assert db.count_callback_refs() == 1
        assert db.lookup_callback_ref(token) is not None
        assert all(db.lookup_callback_ref(t) is None for t in old)
    finally:
        db.close()


def test_prune_never_deletes_live_rows_above_capacity(tmp_path, monkeypatch):
    monkeypatch.setattr(callback_refs, "MAX_ROWS", 3)
    monkeypatch.setattr(callback_refs, "PRUNE_BATCH", 10)
    db = _db(tmp_path)
    try:
        tokens = _fill(db, 3)
        monkeypatch.setattr(callback_refs, "MAX_ROWS", 2)  # حالة تجاوز سابقة
        assert db.prune_callback_refs(1000.0) == 0
        assert db.count_callback_refs() == 3
        assert all(db.lookup_callback_ref(t) is not None for t in tokens)
    finally:
        db.close()


def test_capacity_counts_consumed_but_unexpired_rows_as_live(tmp_path, monkeypatch):
    monkeypatch.setattr(callback_refs, "MAX_ROWS", 2)
    monkeypatch.setattr(callback_refs, "PRUNE_BATCH", 10)
    db = _db(tmp_path)
    try:
        tokens = _fill(db, 2)
        with db._conn:
            assert (
                db.consume_callback_ref_nocommit(
                    tokens[0], telegram_id=42, action_scope="status", now=1001.0
                )[1]
                == callback_refs.OK
            )
        # مستهلَك لكنه غير منتهٍ ⇒ حيّ: لا يُحذف ولا يفتح سعة.
        assert db.prune_callback_refs(1002.0) == 0
        with pytest.raises(callback_refs.CallbackRefCapacityExhausted):
            db.issue_callback_ref(CID, 42, "status", now=1002.0)
        assert db.lookup_callback_ref(tokens[0])["consumed_at"] == pytest.approx(1001.0)
    finally:
        db.close()


def test_capacity_warning_contract_is_bounded_and_sanitised(tmp_path, monkeypatch, caplog):
    monkeypatch.setattr(callback_refs, "MAX_ROWS", 1)
    monkeypatch.setattr(callback_refs, "PRUNE_BATCH", 10)
    db = _db(tmp_path)
    try:
        (token,) = _fill(db, 1)
        with caplog.at_level(logging.WARNING, logger="bot.db"):
            for _ in range(3):
                with pytest.raises(callback_refs.CallbackRefCapacityExhausted):
                    db.issue_callback_ref(CID, 42, "status", now=1001.0)
        capacity_logs = [r for r in caplog.records if "ممتلئة" in r.getMessage()]
        # تحذير واحد لكل حدث رفض — لا تكرار داخل المحاولة الواحدة.
        assert len(capacity_logs) == 3
        text = caplog.text
        assert "live=1" in text and "max=1" in text and "scope=status" in text
        assert token not in text
        assert CID not in text
        messages = "\n".join(r.getMessage() for r in capacity_logs)
        assert str(42) not in messages
    finally:
        db.close()


def test_prune_has_no_live_eviction_path(tmp_path):
    """اختبار تمييزي: مصدر التنظيف فيه `DELETE` واحد مقيّد بالانتهاء — لا فرع «الأقدم انتهاءً»."""
    source = inspect.getsource(Database._prune_callback_refs_nocommit)
    assert source.count("DELETE FROM callback_refs") == 1
    assert "WHERE expires_at <= ?" in source
    assert "ORDER BY expires_at LIMIT ?" in source


def test_capacity_exception_message_carries_counts_only(tmp_path, monkeypatch):
    monkeypatch.setattr(callback_refs, "MAX_ROWS", 1)
    monkeypatch.setattr(callback_refs, "PRUNE_BATCH", 10)
    db = _db(tmp_path)
    try:
        _fill(db, 1)
        with pytest.raises(callback_refs.CallbackRefCapacityExhausted) as excinfo:
            db.issue_callback_ref(CID, 42, "deleteok", now=1001.0)
        message = str(excinfo.value)
        assert message == "callback_refs capacity exhausted (live=1, max=1)"
        assert CID not in message
    finally:
        db.close()


# ---------------------------------------------------------------------------
# O-4 — استهلاك ذرّي مكوِّن للمعاملة
# ---------------------------------------------------------------------------
def test_o4_consume_once_then_consumed(tmp_path):
    db = _db(tmp_path)
    try:
        token = db.issue_callback_ref(CID, 42, "deleteok", now=1000.0)
        with db._conn:
            first = db.consume_callback_ref_nocommit(
                token, telegram_id=42, action_scope="deleteok", now=1001.0
            )
        with db._conn:
            second = db.consume_callback_ref_nocommit(
                token, telegram_id=42, action_scope="deleteok", now=1002.0
            )
        assert first[1] == callback_refs.OK
        assert second == (None, callback_refs.CONSUMED)
    finally:
        db.close()


def test_o4_missing_owner_scope(tmp_path):
    db = _db(tmp_path)
    try:
        with db._conn:
            assert db.consume_callback_ref_nocommit(
                "does-not-ex", telegram_id=42, action_scope="status", now=1.0
            ) == (None, callback_refs.MISSING)
        token = db.issue_callback_ref(CID, 42, "status", now=1000.0)
        with db._conn:
            assert db.consume_callback_ref_nocommit(
                token, telegram_id=99, action_scope="status", now=1001.0
            ) == (None, callback_refs.OWNER)
        with db._conn:
            assert db.consume_callback_ref_nocommit(
                token, telegram_id=42, action_scope="delete", now=1001.0
            ) == (None, callback_refs.SCOPE)
        # فشل المالك/النطاق لا يستهلك الرمز.
        assert db.lookup_callback_ref(token)["consumed_at"] is None
    finally:
        db.close()


def test_o4_helper_does_not_open_its_own_transaction(tmp_path):
    """S-6: الاستدعاء داخل معاملة مفتوحة لا يرمي `OperationalError` (لا BEGIN متداخل)."""
    db = _db(tmp_path)
    try:
        token = db.issue_callback_ref(CID, 42, "open", now=1000.0)
        db._conn.execute("BEGIN IMMEDIATE")
        try:
            row, status = db.consume_callback_ref_nocommit(
                token, telegram_id=42, action_scope="open", now=1001.0
            )
            assert status == callback_refs.OK and row is not None
        finally:
            db._conn.commit()
        assert db.lookup_callback_ref(token)["consumed_at"] is not None
    finally:
        db.close()


def test_o4_rollback_makes_token_reusable(tmp_path):
    """تراجع معاملة المستدعي يُرجع الاستهلاك أيضًا ⇒ الرمز قابل للاستخدام (سلوك مقصود)."""
    db = _db(tmp_path)
    try:
        token = db.issue_callback_ref(CID, 42, "status", now=1000.0)
        db._conn.execute("BEGIN IMMEDIATE")
        db.consume_callback_ref_nocommit(
            token, telegram_id=42, action_scope="status", now=1001.0
        )
        db._conn.rollback()
        assert db.lookup_callback_ref(token)["consumed_at"] is None
        with db._conn:
            assert (
                db.consume_callback_ref_nocommit(
                    token, telegram_id=42, action_scope="status", now=1002.0
                )[1]
                == callback_refs.OK
            )
    finally:
        db.close()


def test_o4_issue_rejects_unknown_scope_and_bad_cid(tmp_path):
    db = _db(tmp_path)
    try:
        with pytest.raises(ValueError):
            db.issue_callback_ref(CID, 42, "not-a-scope")
        with pytest.raises(ValueError):
            db.issue_callback_ref("", 42, "status")
        with pytest.raises(ValueError):
            db.issue_callback_ref("x" * 65, 42, "status")
        assert db.count_callback_refs() == 0
    finally:
        db.close()


# ---------------------------------------------------------------------------
# O-5 — المخطط والترحيل 17 → 18
# ---------------------------------------------------------------------------
def _table_names(db: Database) -> set[str]:
    rows = db._conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
    ).fetchall()
    return {r[0] for r in rows}


def test_o5_table_and_indexes_exist(tmp_path):
    db = _db(tmp_path)
    try:
        assert "callback_refs" in _table_names(db)
        idx = {
            r[0]
            for r in db._conn.execute(
                "SELECT name FROM sqlite_master WHERE type='index' AND tbl_name='callback_refs'"
            )
        }
        assert {"idx_callback_refs_expires", "idx_callback_refs_owner"} <= idx
    finally:
        db.close()


def test_o5_columns_and_not_null_constraints(tmp_path):
    db = _db(tmp_path)
    try:
        cols = {
            r["name"]: r for r in db._conn.execute("PRAGMA table_info(callback_refs)")
        }
        assert set(cols) == {
            "token",
            "telegram_id",
            "conversation_id",
            "action_scope",
            "created_at",
            "expires_at",
            "consumed_at",
        }
        assert cols["token"]["pk"] == 1
        for name in ("telegram_id", "conversation_id", "action_scope", "created_at", "expires_at"):
            assert cols[name]["notnull"] == 1, name
        assert cols["consumed_at"]["notnull"] == 0
        with pytest.raises(sqlite3.IntegrityError):
            with db._conn:
                db._conn.execute(
                    "INSERT INTO callback_refs "
                    "(token, telegram_id, conversation_id, action_scope, created_at, expires_at) "
                    "VALUES ('t', 1, 'c', '', 0, 1)"
                )
    finally:
        db.close()


def test_o5_reinit_is_idempotent_and_preserves_rows(tmp_path):
    path = str(tmp_path / "migrate.sqlite3")
    db = Database(path)
    try:
        token = db.issue_callback_ref(CID, 42, "status", now=1000.0)
    finally:
        db.close()

    again = Database(path)  # إعادة تهيئة على نفس الملف
    try:
        assert "callback_refs" in _table_names(again)
        assert again.lookup_callback_ref(token) is not None
        assert again.issue_callback_ref(CID, 42, "status", now=1001.0) != token
        assert again.count_callback_refs() == 2
    finally:
        again.close()


def test_o5_migration_from_schema_17_database(tmp_path):
    """قاعدة «17» (بلا `callback_refs`) تكتسب الجدول عند أول إقلاع، وبياناتها تُحفظ."""
    path = tmp_path / "old17.sqlite3"
    raw = sqlite3.connect(str(path))
    raw.row_factory = sqlite3.Row
    raw.execute("CREATE TABLE watched (conversation_id TEXT PRIMARY KEY, title TEXT NOT NULL DEFAULT '')")
    raw.execute("INSERT INTO watched (conversation_id, title) VALUES ('conv-1', 'عنوان')")
    raw.commit()
    raw.close()

    db = Database(str(path))
    try:
        assert "callback_refs" in _table_names(db)
        assert db._conn.execute(
            "SELECT title FROM watched WHERE conversation_id='conv-1'"
        ).fetchone()["title"] == "عنوان"
        token = db.issue_callback_ref(CID, 42, "files", now=1000.0)
        with db._conn:
            assert (
                db.consume_callback_ref_nocommit(
                    token, telegram_id=42, action_scope="files", now=1001.0
                )[1]
                == callback_refs.OK
            )
    finally:
        db.close()
