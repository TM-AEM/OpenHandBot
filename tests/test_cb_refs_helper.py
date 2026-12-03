"""OHB2-DEF-010 / WP-1 — اختبارات أداة الاختبار `issue_ref`.

تثبت أن الأداة تستخدم العقد الحقيقي (`Database.issue_callback_ref` / الاستهلاك) على
قاعدة معزولة، وأنها لا تُنشئ أي مسار احتياطي أو محاكاة.
"""

from __future__ import annotations

import pathlib

import pytest

from bot import callback_refs
from bot.db import Database
from tests.cb_refs import (
    DEFAULT_TELEGRAM_ID,
    copy_payload,
    cost_payload,
    full_payload,
    issue_ref,
    txt_payload,
)

CID = "c" * 56


def _db(tmp_path) -> Database:
    return Database(str(tmp_path / "wp1_helper.sqlite3"))


def test_issue_ref_returns_real_bound_token(tmp_path):
    db = _db(tmp_path)
    try:
        token = issue_ref(db, "status", CID)
        assert len(token) == callback_refs.TOKEN_LENGTH == 12
        row = db.lookup_callback_ref(token)
        assert row["conversation_id"] == CID
        assert row["telegram_id"] == DEFAULT_TELEGRAM_ID
        assert row["action_scope"] == "status"
        assert row["expires_at"] == pytest.approx(row["created_at"] + callback_refs.TTL_SECONDS)
    finally:
        db.close()


def test_issue_ref_token_is_single_use(tmp_path):
    db = _db(tmp_path)
    try:
        token = issue_ref(db, "cost", CID, now=1000.0)
        with db._conn:
            first = db.consume_callback_ref_nocommit(
                token, telegram_id=DEFAULT_TELEGRAM_ID, action_scope="cost", now=1001.0
            )
        with db._conn:
            second = db.consume_callback_ref_nocommit(
                token, telegram_id=DEFAULT_TELEGRAM_ID, action_scope="cost", now=1002.0
            )
        assert first[1] == callback_refs.OK and first[0]["conversation_id"] == CID
        assert second == (None, callback_refs.CONSUMED)
    finally:
        db.close()


def test_issue_ref_enforces_scope_and_owner(tmp_path):
    db = _db(tmp_path)
    try:
        token = issue_ref(db, "copy", CID, now=1000.0)
        with db._conn:
            assert db.consume_callback_ref_nocommit(
                token, telegram_id=DEFAULT_TELEGRAM_ID, action_scope="full", now=1001.0
            ) == (None, callback_refs.SCOPE)
        with db._conn:
            assert db.consume_callback_ref_nocommit(
                token, telegram_id=7, action_scope="copy", now=1001.0
            ) == (None, callback_refs.OWNER)
        assert db.lookup_callback_ref(token)["consumed_at"] is None
    finally:
        db.close()


def test_cost_payload_binds_cost_scope_and_owner(tmp_path):
    db = _db(tmp_path)
    try:
        payload = cost_payload(db, CID, 77)
        prefix, token = payload.split(":", 1)
        assert prefix == "cost"
        row = db.lookup_callback_ref(token)
        assert row["conversation_id"] == CID
        assert row["telegram_id"] == 77
        assert row["action_scope"] == "cost"
    finally:
        db.close()


def test_copy_payload_binds_copy_scope_and_owner(tmp_path):
    db = _db(tmp_path)
    try:
        payload = copy_payload(db, CID, 77)
        prefix, token = payload.split(":", 1)
        assert prefix == "copy"
        assert len(payload.encode()) <= 64
        row = db.lookup_callback_ref(token)
        assert row["conversation_id"] == CID
        assert row["telegram_id"] == 77
        assert row["action_scope"] == "copy"
    finally:
        db.close()


def test_full_payload_binds_full_scope_and_owner(tmp_path):
    db = _db(tmp_path)
    try:
        payload = full_payload(db, CID, 77)
        prefix, token = payload.split(":", 1)
        assert prefix == "full"
        assert len(payload.encode()) <= 64
        row = db.lookup_callback_ref(token)
        assert row["conversation_id"] == CID
        assert row["telegram_id"] == 77
        assert row["action_scope"] == "full"
    finally:
        db.close()


def test_txt_payload_binds_txt_scope_and_owner(tmp_path):
    db = _db(tmp_path)
    try:
        payload = txt_payload(db, CID, 77)
        prefix, token = payload.split(":", 1)
        assert prefix == "txt"
        assert len(payload.encode()) <= 64
        row = db.lookup_callback_ref(token)
        assert row["conversation_id"] == CID
        assert row["telegram_id"] == 77
        assert row["action_scope"] == "txt"
    finally:
        db.close()


def test_issue_ref_accepts_explicit_owner(tmp_path):
    db = _db(tmp_path)
    try:
        token = issue_ref(db, "txt", CID, 99, now=1000.0)
        assert db.lookup_callback_ref(token)["telegram_id"] == 99
    finally:
        db.close()


def test_issue_ref_propagates_capacity_exhaustion(tmp_path, monkeypatch):
    monkeypatch.setattr(callback_refs, "MAX_ROWS", 0)
    db = _db(tmp_path)
    try:
        with pytest.raises(callback_refs.CallbackRefCapacityExhausted):
            issue_ref(db, "status", CID)
        assert db.count_callback_refs() == 0
    finally:
        db.close()


def test_issue_ref_rejects_unknown_scope(tmp_path):
    db = _db(tmp_path)
    try:
        with pytest.raises(ValueError):
            issue_ref(db, "not-a-scope", CID)
        assert db.count_callback_refs() == 0
    finally:
        db.close()


def test_helper_is_test_only():
    """لا يستورد `bot/` الأداة، ولا يوجد أي مسار احتياطي في الإنتاج."""
    root = pathlib.Path(__file__).resolve().parents[1]
    for path in (root / "bot").rglob("*.py"):
        source = path.read_text(encoding="utf-8")
        assert "cb_refs" not in source, path
