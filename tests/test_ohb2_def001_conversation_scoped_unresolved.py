"""OHB2-DEF001 — دفعة `intent_recorded` ما تحجبش نصّ محادثة غير مرتبطة بها.

العيب: `classify_attachment_routing` كان بيصنّف الدفعات غير المحسومة على نطاق المالك
(`telegram_id`) كله، فدفعة `intent_recorded` في المحادثة A كانت بتحجب أي نصّ عادي لكل
محادثات المالك. الإصلاح: الحجب بقى على **المحادثة المستلمة للنصّ فعلًا**، بشرط ارتباط موثوق
(`conversation_id` للدفعة + دليل هوية الرسالة متطابقين)، وفي غير ذلك fail-closed على نطاق المالك.

الاختبارات بتشتغل على `Application.process_update` الحقيقي + SQLite مؤقتة + عميل وهمي
(بلا Telegram/OpenHands حقيقيين).
"""
from __future__ import annotations

import dataclasses
import inspect
import threading
from datetime import datetime, timezone

import pytest

import bot.handlers as h_mod
from bot import update_outcomes as uo
from bot.db import (
    ATTACHMENT_BATCH_CANCELLED,
    ATTACHMENT_BATCH_DELIVERED,
    ATTACHMENT_BATCH_DISPATCHING,
    ATTACHMENT_BATCH_EXPIRED,
    ATTACHMENT_BATCH_FAILED,
    ATTACHMENT_BATCH_INTENT_RECORDED,
    ATTACHMENT_BATCH_PENDING,
    ATTACHMENT_BATCH_REJECTED,
    ATTACHMENT_BATCH_UNCERTAIN,
    AttachmentRoutingState,
    Database,
)
from tests.test_attachment_batch_state_routing_f1_1a import (
    CID_B,
    _client,
    _expired_t0,
    _harness,
    _live_t0,
    _no_remote,
)
from tests.test_duplicate_update_dispatch import CHAT_ID, CID_A, OWNER_ID

CID_C = "33333333444455556666777788889999"
OTHER_OWNER = OWNER_ID + 1
U_D1 = 4_100_000  # نطاق معرّفات تحديث فريد لهذا الملف
_msg_seq = iter(range(1000, 100000))


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _real_intent(db: Database, batch_id: str, cid: str, *, owner: int = OWNER_ID) -> None:
    """دفعة `intent_recorded` حقيقية عبر `record_attachment_intent` (دليل هوية ذرّي معها)."""
    db.create_attachment_batch(batch_id, owner, cid, _live_t0())
    got = db.record_attachment_intent(
        batch_id,
        telegram_id=owner,
        conversation_id=cid,
        intent_text=f"نيّة {batch_id}",
        now=_now(),
        update_id=next(_msg_seq) + 7_000_000,
        chat_id=CHAT_ID,
        message_id=next(_msg_seq),
    )
    assert got == batch_id
    assert db.get_attachment_batch(batch_id).status == ATTACHMENT_BATCH_INTENT_RECORDED


def _snapshot(db: Database, batch_id: str) -> tuple:
    row = db._conn.execute(
        "SELECT status, intent_text, conversation_id, telegram_id, updated_at "
        "FROM attachment_batches WHERE batch_id=?",
        (batch_id,),
    ).fetchone()
    ident = db._conn.execute(
        "SELECT telegram_id, chat_id, message_id, conversation_id, created_at "
        "FROM attachment_message_identity WHERE batch_id=? ORDER BY message_id",
        (batch_id,),
    ).fetchall()
    return tuple(row), tuple(tuple(r) for r in ident)


def _classify(db: Database, targets, *, owner: int = OWNER_ID):
    return db.classify_attachment_routing(owner, now_iso=_now(), target_conversation_ids=targets)


# ============================================================================
# 1) الإصلاح الأساسي: A غير محسومة ⇒ نصّ B شغّال
# ============================================================================
def test_unresolved_in_A_does_not_block_text_for_B(tmp_path, monkeypatch):
    a = _harness(tmp_path, monkeypatch, _client())
    _real_intent(a.db, "bA", CID_A)
    before = _snapshot(a.db, "bA")
    a.route(CID_B)

    a.process(U_D1 + 1, "برومت للمحادثة B")
    a.h.deliver_pending()

    assert a.h.client.sends == [(CID_B, "برومت للمحادثة B")]
    assert a.db.update_outcome(U_D1 + 1) != uo.REJECTED_INELIGIBLE
    assert _snapshot(a.db, "bA") == before  # النيّة والهوية والطابع الزمني ما اتلمسوش


# ============================================================================
# 2) نفس المحادثة: الحجب باقي
# ============================================================================
def test_unresolved_in_A_still_blocks_text_for_A(tmp_path, monkeypatch):
    a = _harness(tmp_path, monkeypatch, _client())
    _real_intent(a.db, "bA", CID_A)
    before = _snapshot(a.db, "bA")
    a.route(CID_A)

    a.process(U_D1 + 2, "برومت للمحادثة A")
    a.h.deliver_pending()

    assert a.db.update_outcome(U_D1 + 2) == uo.REJECTED_INELIGIBLE
    assert a.replies == [h_mod.ATTACHMENT_TEXT_UNRESOLVED_TEXT]
    assert _snapshot(a.db, "bA") == before
    _no_remote(a)


def test_unresolved_in_B_does_not_block_text_for_A(tmp_path, monkeypatch):
    # OHB2-DEF001-FINAL: الاتجاه العكسي — نيّة في B لا تحجب نصّ A.
    a = _harness(tmp_path, monkeypatch, _client())
    _real_intent(a.db, "bB", CID_B)
    before = _snapshot(a.db, "bB")
    a.route(CID_A)

    a.process(U_D1 + 50, "برومت للمحادثة A")
    a.h.deliver_pending()

    assert a.h.client.sends == [(CID_A, "برومت للمحادثة A")]
    assert a.db.update_outcome(U_D1 + 50) != uo.REJECTED_INELIGIBLE
    assert _snapshot(a.db, "bB") == before


def test_unrelated_conversation_is_none_with_unresolved_in_A(tmp_path):
    # OHB2-DEF001-POST-AUDIT (T-1 negative control): deterministic unit-level check that
    # an `intent_recorded` batch in A never blocks B. Disabling unresolved scoping makes
    # this UNRESOLVED and fails here (and in the handler-level isolation tests).
    db = Database(str(tmp_path / "t.sqlite3"))
    _real_intent(db, "bA", CID_A)
    assert _classify(db, {CID_B}).state is AttachmentRoutingState.NONE
    assert _classify(db, {CID_A}).state is AttachmentRoutingState.UNRESOLVED


def test_live_pending_in_A_does_not_block_text_for_B(tmp_path, monkeypatch):
    # D-29 القديمة (حاجز غموض على مستوى المالك) مُستبعدة: دفعة حيّة في A لا تحجب نصّ B.
    a = _harness(tmp_path, monkeypatch, _client())
    a.mkbatch(CID_A, t0=_live_t0(), batch_id="bA")
    a.route(CID_B)

    a.process(U_D1 + 51, "برومت للمحادثة B")
    a.h.deliver_pending()

    assert a.h.client.sends == [(CID_B, "برومت للمحادثة B")]
    assert a.db.get_attachment_batch("bA").status == ATTACHMENT_BATCH_PENDING


def test_terminal_in_A_does_not_block_text_for_B(tmp_path, monkeypatch):
    # D-34/N-2 القديمة (حجب نهائي عبر المحادثات) مُستبعدة لمحادثة غير مرتبطة.
    a = _harness(tmp_path, monkeypatch, _client())
    a.mkbatch(CID_A, t0=_expired_t0(), batch_id="bA",
              status=ATTACHMENT_BATCH_EXPIRED)
    a.route(CID_B)

    a.process(U_D1 + 52, "برومت للمحادثة B")
    a.h.deliver_pending()

    assert a.h.client.sends == [(CID_B, "برومت للمحادثة B")]
    assert a.db.get_attachment_batch("bA").status == ATTACHMENT_BATCH_EXPIRED


def test_reply_kind_target_with_unresolved_is_blocked(tmp_path, monkeypatch):
    # حالة `reply` (اختيار محادثة صريح) لمحادثة فيها نيّة ⇒ محجوب حتى لو last_accessed مختلف.
    a = _harness(tmp_path, monkeypatch, _client())
    _real_intent(a.db, "bA", CID_A)
    a.route(CID_B)
    a.db.set_awaiting(OWNER_ID, CID_A, "reply")

    a.process(U_D1 + 3, "رد على A")

    assert a.db.update_outcome(U_D1 + 3) == uo.REJECTED_INELIGIBLE
    _no_remote(a)


# ============================================================================
# 3) النصّ ما يتوجّهش لمحادثة "نشطة لاحقًا"
# ============================================================================
def test_text_never_routed_to_later_active_conversation(tmp_path, monkeypatch):
    a = _harness(tmp_path, monkeypatch, _client())
    _real_intent(a.db, "bA", CID_A)

    a.route(CID_B)
    a.process(U_D1 + 4, "أول نصّ")
    a.h.deliver_pending()
    a.route(CID_A)  # المستخدم بدّل للمحادثة اللي فيها النيّة
    a.process(U_D1 + 5, "تاني نصّ")
    a.h.deliver_pending()

    assert a.h.client.sends == [(CID_B, "أول نصّ")]  # مفيش حاجة اتبعتت لـA أبدًا
    assert a.db.update_outcome(U_D1 + 5) == uo.REJECTED_INELIGIBLE
    assert a.db.get_attachment_batch("bA").status == ATTACHMENT_BATCH_INTENT_RECORDED


def test_send_time_recheck_blocks_when_target_changed_after_classification(
    tmp_path, monkeypatch
):
    # TOCTOU: لقطة التصنيف المبكّر (قديمة) بتقول "مفيش هدف"، لكن الهدف الفعلي عند الإرسال A.
    a = _harness(tmp_path, monkeypatch, _client())
    _real_intent(a.db, "bA", CID_A)
    a.route(CID_A)
    monkeypatch.setattr(h_mod, "_text_target_conversation_ids", lambda db, tid: frozenset())

    a.process(U_D1 + 6, "نصّ")
    a.h.deliver_pending()

    assert a.db.update_outcome(U_D1 + 6) == uo.REJECTED_INELIGIBLE
    assert a.replies == [h_mod.ATTACHMENT_TEXT_UNRESOLVED_TEXT]
    _no_remote(a)


def test_text_target_set_helper(tmp_path):
    db = Database(str(tmp_path / "t.sqlite3"))
    assert h_mod._text_target_conversation_ids(db, OWNER_ID) == frozenset()
    db.set_last_accessed_conversation(OWNER_ID, CID_A)
    assert h_mod._text_target_conversation_ids(db, OWNER_ID) == {CID_A}
    db.set_awaiting(OWNER_ID, CID_B, "reply")
    assert h_mod._text_target_conversation_ids(db, OWNER_ID) == {CID_A, CID_B}
    # newchat/reposearch ما بيبعتوش لمحادثة موجودة ⇒ مفيش هدف
    db.set_awaiting(OWNER_ID, None, "newchat")
    assert h_mod._text_target_conversation_ids(db, OWNER_ID) == frozenset()


# ============================================================================
# 4) دفعات غير محسومة متعدّدة في محادثات مختلفة ⇒ تصنيف مستقل
# ============================================================================
def test_multiple_unresolved_batches_classified_independently(tmp_path):
    db = Database(str(tmp_path / "t.sqlite3"))
    _real_intent(db, "bA", CID_A)
    _real_intent(db, "bB", CID_B)

    def blocking(targets):
        return sorted(b.batch_id for b in db.blocking_unresolved_attachment_batches(OWNER_ID, targets))

    assert blocking({CID_A}) == ["bA"]
    assert blocking({CID_B}) == ["bB"]
    assert blocking({CID_C}) == []
    assert blocking({CID_A, CID_B}) == ["bA", "bB"]
    assert blocking(None) == ["bA", "bB"]  # نطاق المالك القديم لمن لا يعرف الهدف
    assert _classify(db, {CID_C}).state is AttachmentRoutingState.NONE
    assert _classify(db, {CID_A}).state is AttachmentRoutingState.UNRESOLVED
    assert [b.batch_id for b in _classify(db, {CID_B}).unresolved_batches] == ["bB"]


def test_unresolved_of_other_owner_never_blocks(tmp_path):
    db = Database(str(tmp_path / "t.sqlite3"))
    _real_intent(db, "bX", CID_A, owner=OTHER_OWNER)
    assert _classify(db, {CID_A}).state is AttachmentRoutingState.NONE
    assert _classify(db, None).state is AttachmentRoutingState.NONE


# ============================================================================
# 5) ارتباط مفقود/غامض ⇒ فشل مغلق بلا توجيه عابر للمحادثات
# ============================================================================
def test_missing_identity_evidence_fails_closed_owner_wide(tmp_path, monkeypatch):
    a = _harness(tmp_path, monkeypatch, _client())
    a.mkbatch(CID_A, t0=_live_t0(), batch_id="bA", status=ATTACHMENT_BATCH_INTENT_RECORDED)
    a.route(CID_B)

    a.process(U_D1 + 10, "برومت")

    assert a.db.update_outcome(U_D1 + 10) == uo.REJECTED_INELIGIBLE
    _no_remote(a)


def test_identity_pointing_to_other_conversation_fails_closed(tmp_path, monkeypatch):
    a = _harness(tmp_path, monkeypatch, _client())
    _real_intent(a.db, "bA", CID_A)
    a.db._conn.execute(
        "UPDATE attachment_message_identity SET conversation_id=? WHERE batch_id=?",
        (CID_C, "bA"),
    )
    a.db._conn.commit()
    a.route(CID_B)

    a.process(U_D1 + 11, "برومت")

    assert a.db.update_outcome(U_D1 + 11) == uo.REJECTED_INELIGIBLE
    _no_remote(a)


@pytest.mark.parametrize("bad_cid", ["", "   "])
def test_blank_conversation_id_fails_closed(tmp_path, bad_cid):
    db = Database(str(tmp_path / "t.sqlite3"))
    db.create_attachment_batch("bA", OWNER_ID, bad_cid, _live_t0(), status=ATTACHMENT_BATCH_INTENT_RECORDED)
    assert _classify(db, {CID_B}).state is AttachmentRoutingState.UNRESOLVED


@pytest.mark.parametrize("status", [ATTACHMENT_BATCH_DISPATCHING, ATTACHMENT_BATCH_UNCERTAIN])
def test_dispatching_and_uncertain_are_conversation_scoped(tmp_path, status):
    # OHB2-DEF001-FINAL: نتيجة بعيدة مجهولة تحجب محادثتها هي فقط (مش المالك كله).
    db = Database(str(tmp_path / "t.sqlite3"))
    _real_intent(db, "bA", CID_A)
    db._conn.execute("UPDATE attachment_batches SET status=? WHERE batch_id='bA'", (status,))
    db._conn.commit()
    assert _classify(db, {CID_B}).state is AttachmentRoutingState.NONE
    assert _classify(db, {CID_A}).state is AttachmentRoutingState.UNRESOLVED
    assert _classify(db, {CID_A, CID_B}).state is AttachmentRoutingState.UNRESOLVED
    assert _classify(db, None).state is AttachmentRoutingState.UNRESOLVED
    # مش قابلة للإلغاء: انتقال كاذب (النتيجة البعيدة مجهولة) — والأدلة محفوظة
    before = _snapshot(db, "bA")
    assert db.cancel_pending_attachment_batch(OWNER_ID, "bA", now=_now()) == "not_eligible"
    assert _snapshot(db, "bA") == before


def test_newchat_selection_is_not_blocked_by_unresolved_elsewhere(tmp_path, monkeypatch):
    # `newchat` بيعمل محادثة جديدة؛ مفيش دفعة قديمة تخصّها ⇒ مش محجوب بنيّة محادثة تانية.
    a = _harness(tmp_path, monkeypatch, _client())
    _real_intent(a.db, "bA", CID_A)
    a.route(CID_A)
    a.db.set_awaiting(OWNER_ID, None, "newchat")

    state = a.db.classify_attachment_routing(
        OWNER_ID,
        now_iso=_now(),
        target_conversation_ids=h_mod._text_target_conversation_ids(a.db, OWNER_ID),
    ).state

    assert state is AttachmentRoutingState.NONE


# ============================================================================
# 6-8) الاسترداد: الانتقالات المسموحة فقط، الملكية، idempotency
#      (إلغاء `intent_recorded` نفسه مش مصرّح به — الحاجز محفوظ ومُختبَر هنا)
# ============================================================================
def _audit(db: Database, batch_id: str):
    row = db._conn.execute(
        "SELECT value FROM settings WHERE key=?", (f"attachment_cancellation_audit:{batch_id}",)
    ).fetchone()
    return None if row is None else row[0]


def test_cancel_intent_recorded_is_audited_and_preserves_evidence(tmp_path):
    db = Database(str(tmp_path / "t.sqlite3"))
    _real_intent(db, "bA", CID_A)
    (_, intent_before, *_), ident_before = _snapshot(db, "bA")

    assert db.cancel_pending_attachment_batch(OWNER_ID, "bA", now=_now()) == "cancelled"
    assert db.cancel_pending_attachment_batch(OWNER_ID, "bA", now=_now()) == "already_cancelled"

    (status, intent_after, *_), ident_after = _snapshot(db, "bA")
    assert status == ATTACHMENT_BATCH_CANCELLED
    assert intent_after == intent_before and intent_after is not None  # لا حذف أدلة
    assert ident_after == ident_before and ident_after != ()
    audit = _audit(db, "bA")
    assert audit is not None and audit.startswith(f"{OWNER_ID}|") and audit.endswith("intent_recorded->cancelled")
    # clear مش لـintent_recorded/cancelled
    assert db.clear_attachment_terminal_batch(OWNER_ID, "bA", now=_now()) == "not_eligible"
    # الدفعة الملغاة ما بتحجبش أي محادثة، ولا هي قابلة للحصاد (reapable)
    assert _classify(db, {CID_A}).state is AttachmentRoutingState.CANCELLED


def test_cancel_pending_audit_row_and_non_eligible_states_have_no_audit(tmp_path):
    db = Database(str(tmp_path / "t.sqlite3"))
    db.create_attachment_batch("p1", OWNER_ID, CID_A, _live_t0())
    assert db.cancel_pending_attachment_batch(OWNER_ID, "p1", now=_now()) == "cancelled"
    assert _audit(db, "p1").endswith("pending->cancelled")
    for i, st in enumerate((ATTACHMENT_BATCH_EXPIRED, ATTACHMENT_BATCH_REJECTED,
                            ATTACHMENT_BATCH_DELIVERED, ATTACHMENT_BATCH_FAILED)):
        db.create_attachment_batch(f"x{i}", OWNER_ID, CID_A, _expired_t0(), status=st)
        assert db.cancel_pending_attachment_batch(OWNER_ID, f"x{i}", now=_now()) == "not_eligible"
        assert db.get_attachment_batch(f"x{i}").status == st
        assert _audit(db, f"x{i}") is None


def test_cancel_failure_mid_transaction_rolls_back(tmp_path, monkeypatch):
    db = Database(str(tmp_path / "t.sqlite3"))
    _real_intent(db, "bA", CID_A)
    before = _snapshot(db, "bA")

    class _Boom:
        def __init__(self, conn):
            self._c = conn

        def execute(self, sql, *a, **k):
            if "attachment_cancellation_audit" in str(a) or "INSERT" in sql.upper() and "settings" in sql.lower():
                raise RuntimeError("db down")
            return self._c.execute(sql, *a, **k)

        def __getattr__(self, n):
            return getattr(self._c, n)

    real = db._conn
    monkeypatch.setattr(db, "_conn", _Boom(real))
    with pytest.raises(Exception):
        db.cancel_pending_attachment_batch(OWNER_ID, "bA", now=_now())
    monkeypatch.setattr(db, "_conn", real)

    assert _snapshot(db, "bA") == before  # الحالة رجعت، مفيش انتقال كاذب
    assert _audit(db, "bA") is None


def test_redelivered_text_of_cancelled_intent_is_not_dispatched(tmp_path):
    db = Database(str(tmp_path / "t.sqlite3"))
    db.create_attachment_batch("bA", OWNER_ID, CID_A, _live_t0())
    db.record_attachment_intent(
        "bA", telegram_id=OWNER_ID, conversation_id=CID_A, intent_text="نيّة", now=_now(),
        update_id=9_100_001, chat_id=CHAT_ID, message_id=7777,
    )
    assert db.cancel_pending_attachment_batch(OWNER_ID, "bA", now=_now()) == "cancelled"
    # OHB2-DEF001-POST-AUDIT (T-2): explicit contract assertions — no silent skip when a
    # required parameter disappears or changes incompatibly.
    params = inspect.signature(db.classify_attachment_routing).parameters
    for name in ("chat_id", "message_id"):
        assert name in params, f"classify_attachment_routing must accept {name}"
        assert params[name].kind in (
            inspect.Parameter.KEYWORD_ONLY,
            inspect.Parameter.POSITIONAL_OR_KEYWORD,
        ), f"{name} must be keyword-usable"
    r = db.classify_attachment_routing(
        OWNER_ID, now_iso=_now(), target_conversation_ids={CID_B},
        chat_id=CHAT_ID, message_id=7777,
    )
    assert r.state is AttachmentRoutingState.TERMINAL_ASSOCIATED


def test_other_owner_cannot_cancel_or_clear(tmp_path):
    db = Database(str(tmp_path / "t.sqlite3"))
    db.create_attachment_batch("p1", OWNER_ID, CID_A, _live_t0())
    db.create_attachment_batch("e1", OWNER_ID, CID_A, _expired_t0(), status=ATTACHMENT_BATCH_EXPIRED)

    assert db.cancel_pending_attachment_batch(OTHER_OWNER, "p1", now=_now()) == "not_found"
    assert db.clear_attachment_terminal_batch(OTHER_OWNER, "e1", now=_now()) == "not_found"

    assert db.get_attachment_batch("p1").status == ATTACHMENT_BATCH_PENDING
    assert db.is_attachment_terminal_cleared(OWNER_ID, "e1") is False


def test_duplicate_recovery_commands_are_idempotent(tmp_path):
    db = Database(str(tmp_path / "t.sqlite3"))
    db.create_attachment_batch("p1", OWNER_ID, CID_A, _live_t0())
    db.create_attachment_batch("e1", OWNER_ID, CID_A, _expired_t0(), status=ATTACHMENT_BATCH_EXPIRED)

    assert db.cancel_pending_attachment_batch(OWNER_ID, "p1", now=_now()) == "cancelled"
    assert db.cancel_pending_attachment_batch(OWNER_ID, "p1", now=_now()) == "already_cancelled"
    assert db.clear_attachment_terminal_batch(OWNER_ID, "e1", now=_now()) == "cleared"
    assert db.clear_attachment_terminal_batch(OWNER_ID, "e1", now=_now()) == "already_cleared"
    assert db.get_attachment_batch("p1").status == ATTACHMENT_BATCH_CANCELLED
    assert db.get_attachment_batch("e1").status == ATTACHMENT_BATCH_EXPIRED


# ============================================================================
# 9) تزامن: تسجيل النيّة × الإلغاء × التصنيف على نفس القاعدة (اتصالات منفصلة)
# ============================================================================
def test_concurrent_intent_cancel_and_classify_stay_consistent(tmp_path):
    path = str(tmp_path / "race.sqlite3")
    Database(path)  # يجهّز المخطّط
    errors: list[BaseException] = []

    for i in range(15):
        batch_id = f"r{i}"
        setup = Database(path)
        setup.create_attachment_batch(batch_id, OWNER_ID, CID_A, _live_t0())
        results: dict[str, object] = {}
        barrier = threading.Barrier(3)

        def intent():
            db = Database(path)
            barrier.wait()
            try:
                results["intent"] = db.record_attachment_intent(
                    batch_id, telegram_id=OWNER_ID, conversation_id=CID_A,
                    intent_text="نيّة", now=_now(), update_id=8_000_000 + i,
                    chat_id=CHAT_ID, message_id=500 + i,
                )
            except BaseException as exc:  # noqa: BLE001
                errors.append(exc)

        def cancel():
            db = Database(path)
            barrier.wait()
            try:
                results["cancel"] = db.cancel_pending_attachment_batch(
                    OWNER_ID, batch_id, now=_now()
                )
            except BaseException as exc:  # noqa: BLE001
                errors.append(exc)

        def classify():
            db = Database(path)
            barrier.wait()
            try:
                # أي تصنيف أثناء السباق لازم يكون حالة صالحة، ومحادثة B ما تتأثّرش أبدًا
                results["state_b"] = _classify(db, {CID_B}).state
            except BaseException as exc:  # noqa: BLE001
                errors.append(exc)

        threads = [threading.Thread(target=f) for f in (intent, cancel, classify)]
        [t.start() for t in threads]
        [t.join(timeout=30) for t in threads]

        assert not errors, errors
        status = setup.get_attachment_batch(batch_id).status
        # الإلغاء دايمًا بينجح (pending أو intent_recorded)؛ النيّة إمّا اتسجّلت قبله (أدلة محفوظة)
        # أو اتمنعت (بلا نيّة/هوية) — مفيش حالة وسط
        assert status == ATTACHMENT_BATCH_CANCELLED
        assert results["cancel"] == "cancelled"
        row, ident = _snapshot(setup, batch_id)
        if results["intent"] == batch_id:
            assert row[1] is not None and ident != ()
        else:
            assert results["intent"] is None and ident == () and row[1] is None
        assert _audit(setup, batch_id) is not None
        # OHB2-DEF001-POST-AUDIT (T-1): assert the worker's *actual* concurrent
        # classification for B. The batch lives in A, so B must be NONE (no transition
        # observed) or CANCELLED (cancel already committed); it must never be a blocking
        # state. The deterministic negative control for this rule is
        # `test_unrelated_conversation_is_none_with_unresolved_in_A`.
        assert results["state_b"] in (
            AttachmentRoutingState.NONE,
            AttachmentRoutingState.CANCELLED,
        ), results["state_b"]
        assert _classify(setup, {CID_B}).state is not AttachmentRoutingState.UNRESOLVED
        # نظّف الدفعة عشان ما تأثّرش على الجولة اللي بعدها (مفيش MULTI_LIVE)
        setup._conn.execute("UPDATE attachment_batches SET status='delivered' WHERE batch_id=?", (batch_id,))
        setup._conn.commit()


# ============================================================================
# 10) فشل العمليات يترك الحالة والأدلّة سليمة
# ============================================================================
def test_failed_intent_write_rolls_back_and_preserves_prior_evidence(tmp_path):
    db = Database(str(tmp_path / "t.sqlite3"))
    _real_intent(db, "bA", CID_A)
    before_a = _snapshot(db, "bA")
    ident = db._conn.execute(
        "SELECT chat_id, message_id FROM attachment_message_identity WHERE batch_id='bA'"
    ).fetchone()
    db.create_attachment_batch("bB", OWNER_ID, CID_B, _live_t0())
    before_b = _snapshot(db, "bB")

    # نفس هوية الرسالة لدفعة تانية ⇒ تعارض PK ⇒ IntegrityError ⇒ rollback كامل
    with pytest.raises(Exception):
        db.record_attachment_intent(
            "bB", telegram_id=OWNER_ID, conversation_id=CID_B, intent_text="نيّة B",
            now=_now(), update_id=8_100_000, chat_id=ident["chat_id"], message_id=ident["message_id"],
        )

    assert _snapshot(db, "bB") == before_b          # لسه pending بلا نيّة ولا هوية
    assert _snapshot(db, "bA") == before_a          # الأدلّة القديمة ما اتمسّتش
    assert db.update_outcome(8_100_000) is None     # مفيش نتيجة تحديث نصف مكتوبة


def test_classify_failure_never_dispatches(tmp_path, monkeypatch):
    a = _harness(tmp_path, monkeypatch, _client())
    _real_intent(a.db, "bA", CID_A)
    a.route(CID_B)

    def _boom(*_a, **_k):
        raise RuntimeError("simulated classify failure")

    monkeypatch.setattr(a.db, "classify_attachment_routing", _boom)
    a.process(U_D1 + 20, "برومت")

    outcome = a.db.update_outcome(U_D1 + 20)
    assert outcome is not None and not uo.is_ack_eligible(outcome)
    _no_remote(a)


def test_send_time_recheck_failure_never_dispatches(tmp_path, monkeypatch):
    a = _harness(tmp_path, monkeypatch, _client())
    a.route(CID_B)

    def _boom(*_a, **_k):
        raise RuntimeError("simulated recheck failure")

    monkeypatch.setattr(a.db, "blocking_unresolved_attachment_batches", _boom)
    a.process(U_D1 + 21, "برومت")

    outcome = a.db.update_outcome(U_D1 + 21)
    assert outcome is not None and not uo.is_ack_eligible(outcome)
    _no_remote(a)


# ============================================================================
# 11) باقي الحالات متسقة مع السياسة المعتمدة (D-29/D-32/D-34/OD-01) — ما اتغيّرتش
# ============================================================================
@pytest.mark.parametrize(
    "status,t0,expected",
    [
        (ATTACHMENT_BATCH_PENDING, _live_t0, AttachmentRoutingState.LIVE),
        (ATTACHMENT_BATCH_PENDING, _expired_t0, AttachmentRoutingState.EXPIRED_PENDING),
        (ATTACHMENT_BATCH_EXPIRED, _expired_t0, AttachmentRoutingState.TERMINAL_UNPROVEN),
        (ATTACHMENT_BATCH_REJECTED, _expired_t0, AttachmentRoutingState.TERMINAL_UNPROVEN),
        (ATTACHMENT_BATCH_DELIVERED, _expired_t0, AttachmentRoutingState.TERMINAL_UNPROVEN),
        (ATTACHMENT_BATCH_FAILED, _expired_t0, AttachmentRoutingState.TERMINAL_UNPROVEN),
        (ATTACHMENT_BATCH_CANCELLED, _expired_t0, AttachmentRoutingState.CANCELLED),
    ],
)
def test_every_state_is_scoped_by_conversation(tmp_path, status, t0, expected):
    # OHB2-DEF001-FINAL: كل حالة بتحجب/تتصنّف في محادثتها فقط؛ المحادثة غير المرتبطة NONE.
    db = Database(str(tmp_path / "t.sqlite3"))
    db.create_attachment_batch("bA", OWNER_ID, CID_A, t0(), status=status)
    unrelated = (
        {AttachmentRoutingState.CANCELLED}  # حالة معلوماتية غير حاجبة (handler بيرجّع False)
        if status == ATTACHMENT_BATCH_CANCELLED
        else {AttachmentRoutingState.NONE}
    )
    assert _classify(db, {CID_B}).state in unrelated
    assert _classify(db, {CID_A}).state is expected
    assert _classify(db, {CID_A, CID_B}).state is expected
    assert _classify(db, None).state is expected  # بدون هدف معروف ⇒ نطاق المالك (fail-closed)
    # العكس: دفعة B وحالة A تانية
    db2 = Database(str(tmp_path / "t2.sqlite3"))
    db2.create_attachment_batch("bB", OWNER_ID, CID_B, t0(), status=status)
    assert _classify(db2, {CID_A}).state in unrelated
    assert _classify(db2, {CID_B}).state is expected


def test_cleared_terminal_batch_still_unblocks_per_od01(tmp_path):
    db = Database(str(tmp_path / "t.sqlite3"))
    db.create_attachment_batch("e1", OWNER_ID, CID_A, _expired_t0(), status=ATTACHMENT_BATCH_EXPIRED)
    assert _classify(db, {CID_A}).state is AttachmentRoutingState.TERMINAL_UNPROVEN
    assert db.clear_attachment_terminal_batch(OWNER_ID, "e1", now=_now()) == "cleared"
    assert _classify(db, {CID_A}).state is AttachmentRoutingState.NONE


def test_live_pending_in_own_conversation_still_becomes_intent_with_unresolved_elsewhere(
    tmp_path, monkeypatch
):
    # A فيها نيّة غير محسومة، وB فيها دفعة حيّة واحدة ⇒ نصّ B يبقى نصّ مصاحب لدفعة B (مش محجوب).
    a = _harness(tmp_path, monkeypatch, _client())
    _real_intent(a.db, "bA", CID_A)
    a.mkbatch(CID_B, t0=_live_t0(), batch_id="bB")
    a.route(CID_B)

    a.process(U_D1 + 30, "نصّ مصاحب لـB")

    assert a.db.get_attachment_batch("bB").status == ATTACHMENT_BATCH_INTENT_RECORDED
    assert a.db.get_attachment_batch("bA").status == ATTACHMENT_BATCH_INTENT_RECORDED
    assert a.db.update_outcome(U_D1 + 30) == uo.DURABLE_INTENT_RECORDED
    _no_remote(a)


# ============================================================================
# 12) تعطيل استقبال المستندات الجديد ما يغيّرش معاملة الدفعات الموجودة
# ============================================================================
def test_disabled_intake_does_not_change_existing_unresolved_handling(tmp_path, monkeypatch):
    a = _harness(tmp_path, monkeypatch, _client())
    cfg = a.h.app.bot_data["config"]
    a.h.app.bot_data["config"] = dataclasses.replace(cfg, attachment_document_intake_enabled=False)
    _real_intent(a.db, "bA", CID_A)

    a.route(CID_A)
    a.process(U_D1 + 40, "برومت A")
    a.route(CID_B)
    a.process(U_D1 + 41, "برومت B")
    a.h.deliver_pending()

    assert a.db.update_outcome(U_D1 + 40) == uo.REJECTED_INELIGIBLE
    assert a.h.client.sends == [(CID_B, "برومت B")]
    assert a.db.get_attachment_batch("bA").status == ATTACHMENT_BATCH_INTENT_RECORDED
