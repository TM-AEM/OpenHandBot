"""قاعدة بيانات SQLite لحفظ الشاتات المتابَعة وحالة الحوار وصندوق الصادر."""
from __future__ import annotations

import hashlib
import json
import logging
import re
import secrets
import sqlite3
import time
import uuid
from collections.abc import Collection
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from enum import Enum

from . import callback_refs, update_outcomes

log = logging.getLogger(__name__)

# OHB2-SW03: سياسة إعادة محاولة **مشتركة** لقراءات SQLite العابرة (busy/locked). معرّفة في
# طبقة القاعدة عشان كل المسارات تستخدم نفس الميزانية بالظبط (مفيش تكرار سياسة).
# ميزانية صغيرة عمدًا: مجموع الانتظار ≈ 0.25+0.5+1 = 1.75 ثانية كحد أقصى، وبعدها بنرفع
# الاستثناء الأصلي (مفيش فشل مقفول صامت). في وضع WAL القراءة مش بتتحاصر بالكتّاب، فالفشل
# العابر الحقيقي ضيّق جدًا؛ الفشل الدائم (قاعدة تالفة/مقفولة) **مش** هيتعاد.
DEDUPE_RETRY_DELAYS = (0.25, 0.5, 1.0)
# أكواد SQLite العابرة **الأساسية**: BUSY (5) و LOCKED (6). بنطابق الكود الأساسي
# (`sqlite_errorcode & 0xFF`) لو الكود متاح (Python 3.11+)، عشان الأكواد الممتدة اللي
# أصلها BUSY/LOCKED (BUSY_RECOVERY 261، LOCKED_SHAREDCACHE 262، BUSY_SNAPSHOT 517،
# BUSY_TIMEOUT 773، وأي إضافة مستقبلية) تُصنّف عابرة كذلك. لو الكود مش متاح، بنطابق
# النص المعروف كاحتياطي (نسخ أقدم/أخطاء بدون كود).
_TRANSIENT_SQLITE_CODES = frozenset(
    code
    for code in (getattr(sqlite3, "SQLITE_BUSY", None), getattr(sqlite3, "SQLITE_LOCKED", None))
    if code is not None
)
# قناع الكود الأساسي في SQLite: الكود الأساسي = `result_code & 0xFF`، والأكواد الممتدة
# بتضيف بتات أعلى (مثال: BUSY_SNAPSHOT 517 = 0x205 ⇒ 0x05 = BUSY).
_SQLITE_PRIMARY_CODE_MASK = 0xFF


def is_transient_sqlite_error(exc: Exception) -> bool:
    """هل الخطأ فشل SQLite **عابر** (قفل/انشغال) يستحق إعادة محاولة محدودة؟

    بنطابق **الكود الأساسي** (`sqlite_errorcode & 0xFF`) لو الكود متاح — الطريقة المتينة
    اللي بتغطّي الأكواد الممتدة (BUSY_RECOVERY/BUSY_SNAPSHOT/BUSY_TIMEOUT/LOCKED_SHAREDCACHE…)
    اللي أصلها BUSY أو LOCKED. لو الكود مش متاح، بنطابق نص الرسالة المعروف. أي خطأ تاني
    (قاعدة تالفة، قرص ممتلئ، اتصال مقفول، جدول مش موجود) **دائم** ⇒ False (فشل مقفول فورًا،
    مفيش إعادة محاولة).
    """
    if not isinstance(exc, sqlite3.Error):
        return False
    code = getattr(exc, "sqlite_errorcode", None)
    if isinstance(code, int):
        return (code & _SQLITE_PRIMARY_CODE_MASK) in _TRANSIENT_SQLITE_CODES
    if code is not None:
        return False  # كود بنوع غير متوقّع ⇒ نفس سلوك الأصل (مش عابر)، ومفيش استثناء جديد
    msg = str(exc).lower()
    return "locked" in msg or "busy" in msg


# حالات صندوق الصادر (outbox) — كل انتقال مع سلوك التعافي بعد إعادة التشغيل:
#   pending  : اتسجّل بثبات ولسه ماتحاولش الإرسال. آمن يتعاود بعد restart.
#   claimed  : الـ worker اخده ذرّياً (ملكه)، والـ POST لسه مابدأش. آمن يرجع
#              pending بعد restart (الإرسال مابدأش ⇒ مفيش احتمال ازدواج).
#   sending  : بدأت محاولة الإرسال والنتيجة لسه ماتحسمتش بثبات. بعد restart ⇒ unknown.
#   sent     : اتأكد نجاح الإرسال (رد POST سليم). مايتعادش أبداً.
#   unknown  : نتيجة الإرسال غامضة (timeout/انقطاع/إلغاء) وماينفعش نأكد إن
#              الـ server ماخدش البرومت ⇒ مايتعادش تلقائياً (at-most-once).
#   failed   : رفض نهائي مؤكد (رد 4xx **باستثناء 429**). مايتعادش تلقائياً.

OUTBOX_PENDING = "pending"
OUTBOX_CLAIMED = "claimed"
OUTBOX_SENDING = "sending"
OUTBOX_SENT = "sent"
OUTBOX_UNKNOWN = "unknown"
OUTBOX_FAILED = "failed"
OUTBOX_DISCARDED = "discarded"

# OHB2-POST-PUB-01/F02: حالة إكمال الأثر المحلي (الإشعار/المتابعة) — منفصلة عن نتيجة
# العملية الخارجية (status). العقد: `status` بتقول هل الـ POST الخارجي اتأكد (sent) أم
# لأ؛ `notify_state` بتقول هل **الأثر المحلي** (إشعار المستخدم + تسجيل المتابعة) خلص.
#   ""        : لسه محتاج إكمال محلي (أو مالوش أثر محلي مطلوب).
#   "pending" : عملية محلية بدأت (إشعار write-ahead) ولسه ماتأكدتش — تتعافى بعد restart.
#   "sent"    : الأثر المحلي خلص (الإشعار اتسلّم + المتابعة اتسجّلت).
NOTIFY_NONE = ""
NOTIFY_PENDING = "pending"
NOTIFY_SENT = "sent"

# OHB2-TELEGRAM-PROMPT-CLEANUP: durable cleanup state for prompt/ack/confirmation
# message deletion. This is not delivery state; `status` remains authoritative for
# whether the prompt POST was accepted. Cleanup is only scheduled after a confirmed
# `sent` row and a confirmed completion notice.
CLEANUP_NONE = ""
CLEANUP_AWAITING_CONFIRMATION = "awaiting_confirmation"
CLEANUP_ORIGINALS_PENDING = "originals_pending"
CLEANUP_CONFIRMATION_PENDING = "confirmation_pending"
CLEANUP_DONE = "done"
CLEANUP_FAILED = "failed"
# OHB2-R3: رسالة التأكيد العابرة بتتحذف inline قبل تسجيل خطة التنظيف. القيمة 0 في
# `cleanup_confirmation_message_id` معناها «اتحاول حذفها بالفعل — مفيش مرحلة تانية»،
# بينما `None` تفضل معناها «المعرّف مش متاح» (ما ندّعيش اكتمال التنظيف).
CLEANUP_CONFIRMATION_HANDLED_INLINE = 0

# حالات طلب الشات الجديد (creation job) — الجدول منفصل عن outbox عشان الطلب
# مالوش conversation_id لسه وقت التسجيل. نفس منطق الحجز/الغموض:
#   pending   : اتسجّل بثبات ولسه POST البدء مابدأش. آمن يتعاود بعد restart.
#   claimed   : الـ worker اخده ذرّياً (ملكه)، وPOST البدء لسه مابدأش. آمن يرجع pending.
#   starting  : بدأ POST البدء (أو استطلاع مهمة معروفة) والنتيجة لسه ماتحسمتش.
#               لو فيه task_id محفوظ ⇒ الاستطلاع (GET آمن) بس هو اللي يتعاود.
#   done      : اتأكد بدء الشات واتعرف conversation_id. مايتعادش أبداً.
#   unknown   : نتيجة البدء غامضة (timeout/انقطاع/إلغاء/بدون task_id) ⇒ مايتعادش تلقائياً.
#   failed    : رفض نهائي مؤكد (4xx **باستثناء 429**) أو فشل مهمة مؤكد ⇒ مايتعادش تلقائياً.
CREATION_PENDING = "pending"
CREATION_CLAIMED = "claimed"
CREATION_STARTING = "starting"
CREATION_DONE = "done"
CREATION_UNKNOWN = "unknown"
CREATION_FAILED = "failed"
CREATION_DISCARDED = "discarded"

# OHB2-POST-PUB-01/F02: حالة إكمال الأثر المحلي لطلب الشات الجديد (إشعار الرابط +
# تسجيل المتابعة). نفس عقد الـ outbox: `status=done` = الـ POST الخارجي اتأكد، و
# `notify_state` = الأثر المحلي خلص. قاعدة «مايتعادش الـ POST أبدًا» بتفضل
# على `status` (done نهائي) — الإكمال المحلي مستقل تمامًا.
CREATION_NOTIFY_NONE = ""
CREATION_NOTIFY_PENDING = "pending"
CREATION_NOTIFY_SENT = "sent"

# Automatic Telegram conversation refresh targets. `view_id` is the durable identity
# of one rendered message; the unique partial index allows at most one *active* target
# per Telegram message while retaining multiple messages for the same conversation.
# `target_token`/`generation` invalidate in-flight workers, and `lease_token` is the
# ownership token every worker mutation must present.
CONVERSATION_VIEWS_TABLE_SQL = """
CREATE TABLE conversation_views (
    view_id          INTEGER PRIMARY KEY AUTOINCREMENT,
    telegram_id      INTEGER NOT NULL,
    conversation_id  TEXT NOT NULL,
    chat_id          INTEGER NOT NULL,
    message_id       INTEGER NOT NULL,
    target_token     TEXT NOT NULL,
    last_fingerprint TEXT,
    active           INTEGER NOT NULL DEFAULT 1,
    superseded       INTEGER NOT NULL DEFAULT 0,
    failures         INTEGER NOT NULL DEFAULT 0,
    generation       INTEGER NOT NULL DEFAULT 0,
    next_check_at    TEXT,
    lease_token      TEXT,
    lease_until      TEXT,
    created_at       TEXT NOT NULL,
    updated_at       TEXT NOT NULL
);
"""

CONVERSATION_VIEWS_INDEX_SQL = """
CREATE UNIQUE INDEX IF NOT EXISTS idx_conversation_views_active_message
    ON conversation_views(chat_id, message_id) WHERE active=1;
CREATE INDEX IF NOT EXISTS idx_conversation_views_due
    ON conversation_views(active, next_check_at, lease_until);
"""

# Inactive/superseded targets are retained only long enough for diagnostics/restart
# inspection; active targets are never pruned by retention.
CONVERSATION_VIEW_RETENTION_DAYS = 30

# OHB2-AUTO-REVIEW-R2: حجز دورة مراجعة. الـscope صريح من المستدعي (مش اختيار صامت):
# - conversation: دورة نشطة واحدة لكل محادثة.
# - per_pr: دورة نشطة واحدة لكل (محادثة، repository_id، pr_number).
# الـreservation_key هو مفتاح الحدث الدقيق (idempotency)، والـpartial unique indexes
# بتفرض سياسة الـscope المختارة. لا يوجد worker/lease هنا (R5 لاحقًا).
AUTO_REVIEW_SCOPE_CONVERSATION = "conversation"
AUTO_REVIEW_SCOPE_PER_PR = "per_pr"
AUTO_REVIEW_SCOPE_POLICY_CONVERSATION_WIDE = "conversation-wide"
AUTO_REVIEW_STATUS_RESERVED = "reserved"
AUTO_REVIEW_STATUS_TERMINAL = "terminal"
AUTO_REVIEW_STAGE_RESERVED = "reserved"
AUTO_REVIEW_STAGE_QUEUED = "queued"
AUTO_REVIEW_STAGE_EVIDENCE = "evidence"
AUTO_REVIEW_STAGE_BLIND = "blind"
AUTO_REVIEW_STAGE_BLIND_VALIDATED = "blind_validated"
AUTO_REVIEW_STAGE_ADVERSARIAL = "adversarial"
AUTO_REVIEW_STAGE_ADVERSARIAL_VALIDATED = "adversarial_validated"
AUTO_REVIEW_STAGE_VERDICT = "verdict"
AUTO_REVIEW_STAGE_DELIVERY = "delivery"
AUTO_REVIEW_STAGE_DONE = "done"
AUTO_REVIEW_STAGES = (
    AUTO_REVIEW_STAGE_RESERVED,
    AUTO_REVIEW_STAGE_QUEUED,
    AUTO_REVIEW_STAGE_EVIDENCE,
    AUTO_REVIEW_STAGE_BLIND,
    AUTO_REVIEW_STAGE_BLIND_VALIDATED,
    AUTO_REVIEW_STAGE_ADVERSARIAL,
    AUTO_REVIEW_STAGE_ADVERSARIAL_VALIDATED,
    AUTO_REVIEW_STAGE_VERDICT,
    AUTO_REVIEW_STAGE_DELIVERY,
    AUTO_REVIEW_STAGE_DONE,
)
AUTO_REVIEW_LIFECYCLE_QUEUED = "queued"
AUTO_REVIEW_LIFECYCLE_ACTIVE = "active"
AUTO_REVIEW_LIFECYCLE_RETRY_WAIT = "retry_wait"
AUTO_REVIEW_LIFECYCLE_DELIVERY_PENDING = "delivery_pending"
AUTO_REVIEW_LIFECYCLE_TERMINAL = "terminal"
AUTO_REVIEW_LIFECYCLES = (
    AUTO_REVIEW_LIFECYCLE_QUEUED,
    AUTO_REVIEW_LIFECYCLE_ACTIVE,
    AUTO_REVIEW_LIFECYCLE_RETRY_WAIT,
    AUTO_REVIEW_LIFECYCLE_DELIVERY_PENDING,
    AUTO_REVIEW_LIFECYCLE_TERMINAL,
)
AUTO_REVIEW_WORKER_IDLE = "idle"
AUTO_REVIEW_WORKER_CLAIMED = "claimed"
AUTO_REVIEW_WORKER_RUNNING = "running"
AUTO_REVIEW_WORKER_RELEASED = "released"
AUTO_REVIEW_WORKER_EXHAUSTED = "exhausted"
AUTO_REVIEW_WORKER_STATES = (
    AUTO_REVIEW_WORKER_IDLE,
    AUTO_REVIEW_WORKER_CLAIMED,
    AUTO_REVIEW_WORKER_RUNNING,
    AUTO_REVIEW_WORKER_RELEASED,
    AUTO_REVIEW_WORKER_EXHAUSTED,
)
AUTO_REVIEW_DELIVERY_NONE = "none"
AUTO_REVIEW_DELIVERY_PENDING = "pending"
AUTO_REVIEW_DELIVERY_CLAIMED = "claimed"
AUTO_REVIEW_DELIVERY_SENDING = "sending"
AUTO_REVIEW_DELIVERY_SENT = "sent"
AUTO_REVIEW_DELIVERY_UNKNOWN = "unknown"
AUTO_REVIEW_DELIVERY_FAILED = "failed"
AUTO_REVIEW_DELIVERY_STATES = (
    AUTO_REVIEW_DELIVERY_NONE,
    AUTO_REVIEW_DELIVERY_PENDING,
    AUTO_REVIEW_DELIVERY_CLAIMED,
    AUTO_REVIEW_DELIVERY_SENDING,
    AUTO_REVIEW_DELIVERY_SENT,
    AUTO_REVIEW_DELIVERY_UNKNOWN,
    AUTO_REVIEW_DELIVERY_FAILED,
)
# OHB2-AUTO-REVIEW-R6: report versions and owner decisions are separate from the
# technical verdict. A report version is immutable once persisted.
AUTO_REVIEW_REPORT_VERSION = 1
AUTO_REVIEW_OWNER_ACCEPTANCE_EVENT = "OWNER_ACCEPTANCE"
OWNER_ACTION_ACCEPT = "ACCEPT"
OWNER_ACTION_REJECT = "REJECT"
OWNER_ACTIONS = (OWNER_ACTION_ACCEPT, OWNER_ACTION_REJECT)
OWNER_DECISION_RECORDED = "recorded"
OWNER_DECISION_DUPLICATE = "duplicate"
OWNER_DECISION_CONFLICT = "conflict"
OUTBOX_REVIEW_KIND_SUMMARY_DOCUMENT = "summary_document"
AUTO_REVIEW_STAGE_STATUS_RUNNING = "running"
AUTO_REVIEW_STAGE_STATUS_VALIDATED = "validated"
AUTO_REVIEW_STAGE_STATUS_INVALID = "invalid"
AUTO_REVIEW_STAGE_STATUS_FAILED = "failed"
AUTO_REVIEW_STAGE_STATUSES = (
    AUTO_REVIEW_STAGE_STATUS_RUNNING,
    AUTO_REVIEW_STAGE_STATUS_VALIDATED,
    AUTO_REVIEW_STAGE_STATUS_INVALID,
    AUTO_REVIEW_STAGE_STATUS_FAILED,
)
AUTO_REVIEW_OBSERVATION_PENDING = "observed_pending"
AUTO_REVIEW_OBSERVATION_ALREADY = "already_member"
AUTO_REVIEW_OBSERVATION_DEFERRED = "deferred_active_cycle"
AUTO_REVIEW_OBSERVATION_CONFLICT = "conflicting_membership"
AUTO_REVIEW_OBSERVATION_INVALID = "invalid_input"
AUTO_REVIEW_RESERVATION_NEW = "newly_reserved"
AUTO_REVIEW_RESERVATION_ALREADY = "already_reserved"
AUTO_REVIEW_RESERVATION_CONFLICT = "conflicting_identity"
AUTO_REVIEW_RESERVATION_INVALID = "invalid_input"


def build_auto_review_reservation_key(
    *,
    scope: str,
    conversation_id: str,
    repository_id: int,
    head_sha: str,
    pr_number: int | None = None,
) -> str:
    """يبني مفتاح حجز حدثي صريح. اختيار الـscope مسؤولية المستدعي/المالك."""
    if scope == AUTO_REVIEW_SCOPE_CONVERSATION:
        return f"v1:conversation:{conversation_id}:{head_sha}"
    if scope == AUTO_REVIEW_SCOPE_PER_PR:
        if pr_number is None:
            raise ValueError("pr_number مطلوب مع scope=per_pr")
        return f"v1:per_pr:{conversation_id}:{repository_id}:{pr_number}:{head_sha}"
    raise ValueError("scope غير معروف")


def build_conversation_review_key(
    conversation_id: str, memberships: tuple[AutoReviewMembership, ...]
) -> str:
    """Deterministic idempotency key for one conversation-wide PR snapshot."""
    if not isinstance(conversation_id, str) or not _AUTO_REVIEW_ID_RE.match(conversation_id):
        raise ValueError("conversation_id غير صالح")
    ordered = sorted(memberships, key=lambda item: (item.repository_id, item.pr_number))
    if not ordered:
        raise ValueError("memberships مطلوبة")
    payload = [
        [
            item.repository_id,
            item.pr_number,
            item.branch,
            item.base_sha,
            item.head_sha,
        ]
        for item in ordered
    ]
    digest = hashlib.sha256(
        json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()
    return f"v1:conversation-wide:{conversation_id}:{digest}"


_AUTO_REVIEW_SHA_RE = re.compile(r"^[0-9a-f]{40}$")
_AUTO_REVIEW_REPORT_FILENAME_RE = re.compile(r"^review-[0-9a-f]{7}\.md$")
_AUTO_REVIEW_KEY_RE = re.compile(r"^[A-Za-z0-9._:-]{1,256}$")
_AUTO_REVIEW_ID_RE = re.compile(r"^[A-Za-z0-9._:-]{1,128}$")
_AUTO_REVIEW_REPO_RE = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")
_SECRETISH_CONFIG_KEYS = ("key", "token", "secret", "password", "credential", "authorization", "auth")


def _contains_secretish_key(value) -> bool:
    if isinstance(value, dict):
        for key, item in value.items():
            lowered = str(key).lower()
            if any(part in lowered for part in _SECRETISH_CONFIG_KEYS):
                return True
            if _contains_secretish_key(item):
                return True
    elif isinstance(value, (list, tuple)):
        return any(_contains_secretish_key(item) for item in value)
    return False


def _canonical_review_config(payload: dict) -> str:
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


# OHB2-P0-A0: حالات الدفعة/العنصر المحلية للمرفقات (نموذج بيانات A0 — المخطّط فقط).
#   pending          : اتسجّل بثبات (صف موجود) ولسه مافيش محاولة رفع.
#   intent_recorded  : OHB2-P0-A3/D-27 — نيّة محلية متينة (نصّ مصاحب مؤهّل اتخزّن). **مش** إرسال
#                      بعيد؛ الإرسال البعيد لسه حالة مستقبلية (`dispatching`).
#   dispatching      : اتسجّل نية الإرسال **البعيد** (عند الإرسال الفعلي) — مرحلة B.
#   uncertain        : نتيجة الرفع البعيد غامضة (timeout/5xx) ⇒ مصالحة، بلا إعادة عمياء.
#   delivered        : اتأكد التسليم (دليل قراءة/`expires_at`).
#   expired          : فاتت المهلة (T0+15د) قبل التسليم.
#   rejected         : رفض نهائي مؤكد.
#   failed           : فشل نهائي مؤكد.
# الانتقالات سلوك مراحل A2/A3/A4؛ `dispatching` لسه بلا منطق انتقال (مرحلة B).
ATTACHMENT_BATCH_PENDING = "pending"
ATTACHMENT_BATCH_INTENT_RECORDED = "intent_recorded"
ATTACHMENT_BATCH_DISPATCHING = "dispatching"
ATTACHMENT_BATCH_UNCERTAIN = "uncertain"
ATTACHMENT_BATCH_DELIVERED = "delivered"
ATTACHMENT_BATCH_EXPIRED = "expired"
ATTACHMENT_BATCH_REJECTED = "rejected"
ATTACHMENT_BATCH_FAILED = "failed"
# OHB2-WP01 Stage 1: durable local cancellation. This is a non-terminal, non-reapable
# state; it is intentionally not in ATTACHMENT_BATCH_CLEARABLE_STATUSES and must never
# be added to AttachmentReaper._TERMINAL.
ATTACHMENT_BATCH_CANCELLED = "cancelled"
ATTACHMENT_BATCH_STATUSES = (
    ATTACHMENT_BATCH_PENDING,
    ATTACHMENT_BATCH_INTENT_RECORDED,
    ATTACHMENT_BATCH_DISPATCHING,
    ATTACHMENT_BATCH_UNCERTAIN,
    ATTACHMENT_BATCH_DELIVERED,
    ATTACHMENT_BATCH_EXPIRED,
    ATTACHMENT_BATCH_REJECTED,
    ATTACHMENT_BATCH_FAILED,
    ATTACHMENT_BATCH_CANCELLED,
)

# OHB2-WP01 N2: item reaping is allowed only for a terminal parent. Orphan items
# (no parent row) keep their existing separate cleanup policy; every other parent
# state, including pending/unresolved/cancelled/unknown, must fail closed.
ATTACHMENT_BATCH_REAPABLE_STATUSES = frozenset(
    {
        ATTACHMENT_BATCH_DELIVERED,
        ATTACHMENT_BATCH_EXPIRED,
        ATTACHMENT_BATCH_REJECTED,
        ATTACHMENT_BATCH_FAILED,
    }
)

# OHB2-P0-A3/D-32 (F1-1a/F1-1b)، محدَّث بـD-34: تصنيف **صريح** لحالات الدفعة عند حدّ توجيه النصّ في A3.
# القاعدة الحاكمة (OHB2-DEF001-FINAL): حالات **غير محسومة** (لسه فيها نيّة/إرسال معلّق) بتحجب
# البرومت العادي **في محادثتها فقط** لما الارتباط موثوق (وإلا fail-closed على نطاق المالك)؛
# وحالات **نهائية** بتحجب كذلك (D-34: غياب دليل الهوية **مش** دليل على رسالة جديدة) — مش بتسقط
# لمسار البرومت/`_send_prompt`/`outbox`، ولا بتصرّح بتحويل/إعادة نصّ قديم.
#   - unresolved: النيّة/الإرسال لسه معلّق ⇒ **تحجب** (فشل مغلق). `intent_recorded` = نيّة
#     محلية متينة (D-27)؛ `dispatching`/`uncertain` = مراحل B (لسه بلا منطق انتقال).
#   - terminal: نتيجة نهائية ⇒ **تحجب** (fail-closed — D-34، ألغى سلوك D-32 بند 2 القديم
#     «terminal لا تحجب»): المرتبط بدفعة نهائية `TERMINAL_ASSOCIATED`، وبلا دليل هوية
#     `TERMINAL_UNPROVEN` — الاتنين بيمنعوا مسار البرومت العادي.
ATTACHMENT_BATCH_UNRESOLVED_STATUSES = frozenset(
    {
        ATTACHMENT_BATCH_INTENT_RECORDED,
        ATTACHMENT_BATCH_DISPATCHING,
        ATTACHMENT_BATCH_UNCERTAIN,
    }
)

# OHB2-WP01/OD-01 Option C: clearance is deliberately narrower than "terminal".
# Only locally verified expired/rejected batches may be explicitly cleared.
ATTACHMENT_BATCH_CLEARABLE_STATUSES = frozenset(
    {ATTACHMENT_BATCH_EXPIRED, ATTACHMENT_BATCH_REJECTED}
)
# Durable, per-batch clearance marker stored in the existing settings table. Keeping the
# marker outside attachment_message_identity preserves D-35 identity evidence untouched.
ATTACHMENT_TERMINAL_CLEARANCE_KEY_PREFIX = "attachment_terminal_clearance:"

# OHB2-DEF001: إلغاء صريح لدفعة محلية بالكامل (`pending`/`intent_recorded`). `dispatching`/`uncertain`
# مستبعدتان: نتيجة الإرسال البعيد مجهولة فلا يُمحى أثرها. الإلغاء لا يحذف نيّة/هوية/بايتات.
ATTACHMENT_BATCH_CANCELLABLE_STATUSES = frozenset(
    {ATTACHMENT_BATCH_PENDING, ATTACHMENT_BATCH_INTENT_RECORDED}
)
# أثر تدقيق دائم لكل إلغاء، في جدول `settings` الموجود (بلا مخطّط جديد).
ATTACHMENT_CANCELLATION_AUDIT_KEY_PREFIX = "attachment_cancellation_audit:"


class AttachmentBatchIntegrityError(RuntimeError):
    """OHB2-P0-A3/F2: حالة دفعة مرفقات **غير معروفة/غير صالحة** ⇒ رفض مغلق.

    تُرفع عند وجود صفّ `attachment_batches` بحالة خارج `ATTACHMENT_BATCH_STATUSES`
    (تلف بيانات، قيمة مستقبلية غير مدعومة، أو NULL). الرفع **مقصود**: بدل ما تُصنَّف
    الحالة المجهولة `NONE` وتسقط بصمت لمسار البرومت/`outbox` (fail-open)، بينتشر
    الاستثناء للمعالج ⇒ يُسجَّل **فشلًا تقنيًّا غير مؤهّل للإقرار** (`failed_*`)، بلا أي
    صفّ `outbox` وبلا أي نداء بعيد. مفيش كتم للاستثناء ولا تحويله لنجاح/رفض مؤهّل.
    """


class AttachmentBatchStateChanged(RuntimeError):
    """OHB2-WP01 Stage 1: سباق حالة عند إضافة عنصر لدفعة لم تبقَ `pending`.

    يُرفع داخل معاملة الإضافة عندما يخسر الطلب سباقاً مع الإلغاء/الانتهاء/النيّة؛
    المستدعي يحوّله إلى رفض مغلق (بلا كتابة عنصر ولا ملف)، لا إلى نجاح.
    """


class AttachmentStateChangedAtAcceptance(RuntimeError):
    """OHB2-DEF001-POST-AUDIT (F-5): سباق مرفقات عند حدّ قبول البرومت النهائي.

    يُرفع داخل معاملة `add_or_group_outbox` (`BEGIN IMMEDIATE`) لو التصنيف الذرّي عند
    حدّ القبول وجد دفعة مرفقات حاجبة في المحادثة الهدف بعد ما التصنيف المبكّر قال
    `NONE`. المستدعي (`_send_prompt`) يحوّله إلى رفض مغلق (`rejected_ineligible` +
    رسالة unresolved)، بلا صفّ `outbox` وبلا إرسال، ولا يلغي/يحذف الدفعة.
    """


class AttachmentSelectionPending(RuntimeError):
    """R-01: اختيار `newchat`/`reposearch` معلّق؛ `last_accessed` القديم مش هدف صالح.

    يُرفع داخل معاملة الكتابة لو الحالة اتغيّرت بعد الفحص في المعالج. المستدعي يحوّله
    إلى رفض واضح للمستخدم بلا دفعة/عنصر جديد، ولا يرجع للهدف القديم.
    """


# OHB2-P0-A1: حالة عنصر مرفق **اتخزّن** بنجاح (بايتات كاملة + تحقّق). العنصر بيفضل
# `pending` (نفس قيمة A0) قبل كده — بما فيها عند الفشل — عشان كنس A4 يلاقي المعلّق.
ATTACHMENT_ITEM_STORED = "stored"
# OHB2-P0-A4/D-35: عنصر اتكنس (بايتات الـ staging اتحذفت بعد قرار نهائي/انتهاء). علامة
# **عنصر** (مش حالة دفعة) عشان ما نغيّرش مجموعة حالات الدفعة المعتمدة (D-32/D-34). العنصر
# الكنسي `reaped` **مش** `stored` ⇒ الرصد يميّز بين المكنوس والمُخزَّن.
ATTACHMENT_ITEM_REAPED = "reaped"

# OHB2-STABILIZATION-F02: أنواع مراجع أعمال الإكمال المحلي المعلّقة (جدول completion_pending).
# معرّفة هنا عشان طبقة الـ DB تقدر تبني استعلامات التسوية/الرصد من غير اعتماد دائري على outbox.
COMPLETION_KIND_OUTBOX = "outbox"
COMPLETION_KIND_CREATION = "creation"

# OHB2-08-05: صندوق الإشعارات (history) — سجل **تراكمي** للإشعارات اللي اتسلّمت فعلًا
# على تيليجرام، عشان المستخدم يرجع يشوفها بعد ما الرسالة تتوه في الشات.
# ده **مش** مصدر حقيقة جديد للتسليم: `notification_state`/`notifier_pending`
# هما اللي بيحكموا هل الإشعار اتبعت ولا لأ. الصندوق بيسجّل **بعد** نجاح الإرسال بس،
# فبيبقى متسق مع التسليم الفعلي (مفيش ازدواج ومفيش إشعار وهمي).
# أنواع الإشعارات (kind) اللي بتتكتب في الصندوق.
# الأنواع القديمة محفوظة لقراءة صفوف تاريخية فقط؛ لا كاتب جديد ليها.
INBOX_KIND_TERMINAL = "terminal"
INBOX_KIND_TIMEOUT = "timeout"
INBOX_KIND_MISSING = "missing"
INBOX_KIND_STALE_REPORT = "stale_report"
INBOX_KIND_PROACTIVE = "proactive"     # إشعار استباقي عام (المُبلّغ)
# OHB2-OPENHANDS-WAIT-UNTIL-TERMINAL-STATUS: حالة جلب التقرير، منفصلة عن حالة المزود.
REPORT_STATE_NOT_REQUESTED = "not_requested"
REPORT_STATE_PENDING = "pending"
# التقرير متاح وبدأت محاولة تسليمه. الحالة الدائمة تُكتب قبل الإرسال عشان
# إعادة التشغيل لا تعيد إرسالًا أعمى.
REPORT_STATE_SENDING = "sending"
# قد يكون تيليجرام قبل الرسالة لكن تعذّر تثبيت التسليم محليًا. لا يُعاد الإرسال
# تلقائيًا؛ تُستخدم هوية حدث الصندوق/الانتقال للتسوية أو يبقى واضحًا كغير مؤكد.
REPORT_STATE_UNCERTAIN = "uncertain"
REPORT_STATE_DELIVERED = "delivered"
REPORT_STATE_NOT_REQUIRED = "not_required"
REPORT_STATE_TIMED_OUT = "timed_out"

# OHB2-PHASE1C: مجموعة الحذف النهائي **الآمنة** (allowlist صريحة). دول بس أنواع **تقارير
# حالة/نتيجة** مش مرتبطة بعملية قابلة للتنفيذ: مفيش outbox/creation job مرتبط بيهم،
# فحذفهم بعد التسليم + القراءة ما بيفقدش دليلًا تشغيليًا.
#   - `proactive` **مستثنى** لأنه إشعار حالة حيّة لمحادثة (مرتبط بعلامة تسوية `notifier_pending`
#     ومفتاح حدث؛ حذفه يهدّد دليل الاسترجاع).
#   - أي نوع **غير معروف** (مش هنا) محمي تلقائيًا — سياسة fail-closed: أي نوع جديد/غريب
#     مايتحذفش نهائيًا لحد ما يتقيّم ويتضاف صراحةً.
INBOX_DELETABLE_KINDS = frozenset(
    {
        INBOX_KIND_TERMINAL,
        INBOX_KIND_TIMEOUT,
        INBOX_KIND_MISSING,
        INBOX_KIND_STALE_REPORT,
    }
)

# أقصى طول لنص الإشعار المحفوظ. ردود الـ agent ممكن تكون ضخمة؛ بنقصّها عشان القاعدة ما
# تتضخّمش. الرسالة الكاملة بتفضل في تيليجرام؛ الصندوق ملخّص قابل للعرض.
INBOX_MAX_MESSAGE_CHARS = 1000
# أقصى عدد إشعارات محفوظة لكل محادثة (تقليم تراكمي عند الإدراج ⇒ نمو محدود).
INBOX_MAX_PER_CONVERSATION = 50
# أقصى عدد إشعارات محفوظة إجمالًا (تقليم عام عند الإدراج ⇒ سقف تخزين صلب حتى مع محادثات
# كتير). بيمنع النمو غير المحدود لو المستخدم راقب مئات الشاتات.
INBOX_MAX_TOTAL = 500
# أقصى عدد عناصر في صفحة قايمة الصندوق (يتفرض في طبقة الـ API).
INBOX_PAGE_SIZE = 10
# أقصى عدد صحيح يقبله SQLite (INTEGER = 64-bit). أي رقم أكبر منه بيرمي OverflowError
# وقت الـ binding. بنستخدمه كسقف مشترك للتحقق من الحدود (AUD-04/AUD-02).
MAX_SQLITE_INT = 2**63 - 1
# AUD-04: أقصى رقم صفحة مسموح لأي قايمة مُرقّمة (offset = page × page_size). بنحدّد رقم
# الصفحة نفسه عشان يفضل offset = page × size داخل نطاق 64-bit حتى لو page_size كبير،
# ومايتحوّلش لـ OverflowError جوّه SQLite. مليون صفحة × 10 = 10M صف أقصى — أوسع بكتير
# من أي بيانات واقعية (سقوف الصندوق/المحادثات أصغر)، فمفيش تقييد عملي للاستخدام الطبيعي.
MAX_PAGE = 1_000_000

# OHB2-08-05 (Batch 3R): حالة تسليم الحدث (مستقلة تمامًا عن حالة القراءة `read_at`).
#   pending   : الحدث اتسجّل بثبات (durable) ولسه ماتسلّمش لتليجرام. **مايتقلّمش أبدًا.**
#   delivered : تليجرام أكّد التسليم. الحدث باقي في الصندوق كسجل تاريخي.
#   failed    : استنفدنا ميزانية المحاولات (رفض دائم أو فشل متكرّر). الحدث **باقي**
#               ظاهر للمستخدم (مفيش فقد صامت)، بس مايتعادش تلقائيًا.
INBOX_DELIVERY_PENDING = "pending"
INBOX_DELIVERY_DELIVERED = "delivered"
INBOX_DELIVERY_FAILED = "failed"
# OHB2-PHASE1C: نتيجة محاولة الحذف النهائي لصف صندوق (مُفرَض على السيرفر، مش على الواجهة).
#   deleted   : الصف كان مؤهّلًا واتحذف فعلًا.
#   protected : الصف موجود لكنه محمي (مش مؤهّل للحذف النهائي) ⇒ مفيش أي تغيير.
#   missing   : الصف مش موجود أصلًا.
INBOX_DELETE_DELETED = "deleted"
INBOX_DELETE_PROTECTED = "protected"
INBOX_DELETE_MISSING = "missing"
# أقصى طول لتصنيف خطأ التسليم المحفوظ (نوع الاستثناء بس — مفيش نص حسّاس/أسرار).
INBOX_MAX_ERROR_CHARS = 120
# أقصى عدد محاولات تسليم للحدث الواحد قبل ما نصنّفه فاشل (ميزانية مستقلة لكل حدث).
INBOX_DELIVERY_MAX_ATTEMPTS = 5
# OHB2-08-05 (Batch 3R-FIX2-F1): مدة صلاحية حجز الحدث (claim lease). حجز أقدم من كده بيتخطّى/
# يتحرّر (العملية اللي أخدته وقعت قبل ما تحرّره) ⇒ الحدث ما يعلقش محجوزًا للأبد. أطول من أي
# إرسال عادي (ثوانٍ) فمايسببش إرسالًا مزدوجًا عمليًا.
INBOX_CLAIM_LEASE = timedelta(minutes=5)


# مهلة الحالات لمرة واحدة (reply/newchat/reposearch) من آخر نشاط.
# `route` (الشات المختار) **ما بتنتهيش** بالمهلة دي؛ التوجيه الافتراضي بيستمر لحد ما
# المستخدم يفتح/يختار شات تاني أو الهدف يتأكد إنه غير متاح/محذوف.
AWAITING_TTL = timedelta(minutes=10)

# R-01: أثناء اختيار شات جديد/بحث مستودعات، last_accessed السابق مش هدف صالح للمرفقات.
# الحالتان دول بيوقفوا قبول المرفقات/النص المصاحب لحد ما الاختيار يكتمل أو ينتهي.
ATTACHMENT_BLOCKING_SELECTION_KINDS = frozenset({"newchat", "reposearch"})


# OHB2-P0-A0: مهلة الدفعة الثابتة (15 دقيقة) من **أول** ملف في الدفعة المعلّقة. ثابت P0
# (I4) **منفصل** عن `AWAITING_TTL` (10 دقايق)؛ إعادة استخدام `AWAITING_TTL` كانت هتكسر
# المهلة. `T0` بيتخزّن مرة واحدة عند أول ملف وعمره ما بيتمدّد (I6).
ATTACHMENT_BATCH_TTL = timedelta(minutes=15)


# OHB2-R3: نافذة تجميع **ثابتة 2 ثانية** مثبّتة على أول رسالة في الدفعة.
# `created_at` هو المرساة: انضمام رسائل جديدة **لا يمدّد** المهلة، والـ worker لا يحجز
# السجل قبل `created_at + 2s`. رسالة بعد انتهاء النافذة تبدأ دفعة جديدة. الردّ الصريح
# (`reply_to_message_id`) يظل دليلًا أقوى ويُجمّع حتى خارج النافذة (NEW-02).
GROUP_WINDOW = timedelta(seconds=2)


def _parse_iso(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(value)
    except (ValueError, TypeError):
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


def _decode_telegram_message_ids(raw: str | None) -> tuple[int, ...]:
    """يفكّ JSON معرّفات رسائل المالك؛ أي تلف/قيمة غير صالحة ⇒ لا معرّفات."""
    if not raw:
        return ()
    try:
        values = json.loads(raw)
    except (TypeError, ValueError):
        return ()
    if not isinstance(values, list):
        return ()
    out: list[int] = []
    for value in values:
        if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
            return ()
        if value not in out:
            out.append(value)
    return tuple(out)


def _encode_telegram_message_ids(ids: tuple[int, ...]) -> str:
    return json.dumps(list(ids), separators=(",", ":"))


def _decode_telegram_message_parts(
    raw: str | None,
) -> tuple[tuple[int | None, str], ...]:
    """يفكّ أجزاء الدفعة [(message_id, text)]؛ أي تلف ⇒ لا أجزاء (fallback آمن)."""
    if not raw:
        return ()
    try:
        values = json.loads(raw)
    except (TypeError, ValueError):
        return ()
    if not isinstance(values, list):
        return ()
    parts: list[tuple[int | None, str]] = []
    for value in values:
        if not isinstance(value, list) or len(value) != 2:
            return ()
        message_id, text = value
        if message_id is not None and (
            isinstance(message_id, bool)
            or not isinstance(message_id, int)
            or message_id <= 0
        ):
            return ()
        if not isinstance(text, str):
            return ()
        parts.append((message_id, text))
    return tuple(parts)


def _encode_telegram_message_parts(
    parts: tuple[tuple[int | None, str], ...],
) -> str:
    return json.dumps(
        [[message_id, text] for message_id, text in parts],
        ensure_ascii=False,
        separators=(",", ":"),
    )


def _valid_telegram_message_id(value: object) -> bool:
    return (
        isinstance(value, int)
        and not isinstance(value, bool)
        and value > 0
    )


def _attachment_batch_deadline(t0: str | None) -> datetime | None:
    """الموعد النهائي للدفعة = `T0 + ATTACHMENT_BATCH_TTL` (None لو `t0` غير صالح).

    نفس دلالة `attachments.batch_deadline` (مرجع واحد للمهلة `ATTACHMENT_BATCH_TTL`)؛ نسخة
    محلية صغيرة عشان طبقة القاعدة (A3) ما تعتمدش على وحدة المرفقات العليا (تفادي دورية الاستيراد).
    """
    if not t0:
        return None
    try:
        start = datetime.fromisoformat(t0)
    except (ValueError, TypeError):
        return None
    if not start.tzinfo:
        start = start.replace(tzinfo=timezone.utc)
    return start + ATTACHMENT_BATCH_TTL


def normalize_message_identity(
    telegram_id: object, chat_id: object, message_id: object
) -> tuple[int, int, int] | None:
    """OHB2-P0-A3/D-33/D-34: تحقّق تطبيقي للهوية القانونية للرسالة.

    الهوية = `(telegram_id, chat_id, message_id)`، وكلها يجب أن تكون **أعدادًا صحيحة موجبة**.
    SQLite ديناميكي (تصريح النوع = affinity فقط) ⇒ التحقّق هنا **إلزامي**؛ نرفض: غياب/`None`/
    `bool`/غير `int`/`0`/سالب. `True`/`False` (subclass من `int`) مرفوضان صراحةً. ترجّع
    `None` عند أي قيمة غير صالحة ⇒ المستدعي يفشل مغلقًا (لا يخترع هوية). `update_id` **ليس**
    جزءًا من الهوية (هوية تسليم منفصلة).
    """
    out: list[int] = []
    for value in (telegram_id, chat_id, message_id):
        if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
            return None
        out.append(value)
    return (out[0], out[1], out[2])


@dataclass
class Watched:
    """Legacy conversation-ownership row retained as data only.

    No active component writes or schedules these rows after the review feature was
    retired. Existing rows are preserved; no production path reads them for authorization.
    """

    conversation_id: str
    title: str
    last_state: str | None
    chat_id: int | None = None
    added_at: str | None = None


@dataclass
class ConversationView:
    """Target of the automatic Telegram conversation refresh.

    One row per rendered Telegram message. `active` means the view is eligible for
    periodic refresh; `superseded` means the message now represents another screen and
    must never be reactivated by a stale prompt/worker. `target_token` and `generation`
    invalidate in-flight workers, and `lease_token` is the ownership token required by
    every worker mutation. This is scheduling/presentation state only, never
    conversation ownership or lifecycle truth.
    """

    telegram_id: int
    conversation_id: str
    chat_id: int
    message_id: int
    # N-04: **محتوى** الشاشة، مش دليل تسليم. دي بصمة النص + شكل اللوحة بكامل
    # السعة (مراجع الـcallback بتتطبّع لـ`family:*`)، عشان التحديث يتخطّى نفسه لو
    # المحتوى ماتغيّرش. القيمة دي **لا** تثبت إن المستخدم شاف كل الأزرار: لو
    # التسليم حصل والسعة مقفولة، الأزرار الناقصة مش بترجع بمجرد إن السعة تفضى —
    # بترجع لما **المحتوى** يتغيّر أو لما المستخدم يعيد الفتح صراحةً. ممنوع
    # استخدامها كسجل لما تم تسليمه فعلًا.
    last_fingerprint: str | None = None
    failures: int = 0
    next_check_at: str | None = None
    active: bool = True
    view_id: int | None = None
    target_token: str | None = None
    superseded: bool = False
    generation: int = 0
    lease_token: str | None = None
    lease_until: str | None = None
    # Transient: true only for a snapshot returned by an atomic claim. It is
    # never persisted and prevents a fresh row read from being mistaken for
    # ownership of someone else's live lease.
    claimed: bool = False


@dataclass
class NotificationState:
    conversation_id: str
    status: str | None = None
    # آخر حالة اتّبعت/اتخطّت لها إشعار (تمنع التكرار). None = لسه ماتبلّغش عنها أبدًا.
    notified_status: str | None = None
    retry_count: int = 0
    updated_at: str | None = None
    # OHB2-08-05 (Batch 3R-FIX2): عدّاد انتقالات دائم = **عصر الاكتشاف** لكل انتقال حالة
    # نهائية. بيزيد **مرة واحدة عند اكتشاف** انتقال جديد (مش عند التسليم)، ويثبت خلال كل
    # إعادات المحاولة لنفس الانتقال ⇒ إعادة الاستطلاع/إعادة التشغيل لنفس الانتقال تعيد نفس
    # الرقم (idempotent)، وانتقال جديد لنفس الحالة (finished→running→finished) بياخد رقمًا
    # جديدًا ⇒ حدث منفصل. ده الهوية الموحّدة لكل كتّاب الإشعارات.
    transition_seq: int = 0
    # OHB2-08-05 (Batch 3R-FIX2): الحالة النهائية اللي «عصر» `transition_seq` الحالي بيخصّها.
    # بتمنع ترقية العدّاد مرتين لنفس الانتقال المتكرّر، وبتتصفّر عند رؤية حالة غير نهائية
    # (دورة حياة جديدة). NULL = مفيش عصر مفتوح.
    discovered_status: str | None = None


@dataclass(frozen=True)
class NotifierReconcileOutcome:
    """نتيجة ذرّية لتسوية `notifier_pending`، مقروءة داخل معاملة المصالحة نفسها.

    `had_marker=False` ⇒ مفيش علامة في معاملة المصالحة.
    `had_marker=True, persisted=True` ⇒ العلامة كانت موجودة و`notification_state` اتكتبت
    وتم commit.
    `had_marker=True, persisted=False` ⇒ العلامة كانت موجودة لكن الهوية/الحدث لم يعد
    مصرحًا بالكتابة؛ العلامة اتمسحت والحدث اتعلّم delivered (إن كان موجودًا).
    `recorded_state` = الحالة المكتوبة عند `persisted=True`، وإلا None.
    أي exception قبل commit لا يُرجع outcome؛ المعاملة rollback والعلامة تبقى.
    """

    had_marker: bool
    persisted: bool
    recorded_state: str | None


@dataclass
class OutboxItem:
    id: int
    conversation_id: str
    chat_id: int
    text: str
    status: str
    error: str | None
    created_at: str
    updated_at: str
    attempts: int = 0
    # OHB2-07: معرّف العملية اللي العميل يولّده لمنع الازدواج عند إعادة المحاولة.
    client_ref: str | None = None
    # OHB2-POST-PUB-01/F02: حالة إكمال الأثر المحلي (إشعار/متابعة) — منفصلة عن نتيجة
    # العملية الخارجية (`status`). "" = لسه محتاج إكمال، "pending" = بدأ ولسه ماتأكدش
    # (يتعافى)، "sent" = خلص.
    notify_state: str = NOTIFY_NONE
    # معرّفات رسائل المالك الأصلية (قد تكون أكثر من واحدة لو اتجمّعت في نفس السجل).
    # محفوظة للتنظيف بعد نجاح التسليم فقط؛ الصفوف القديمة/غير تيليجرام تفضل ().
    telegram_message_ids: tuple[int, ...] = ()
    # NEW-04: أجزاء النص بترتيبها ومُعرّف كل جزء (None لو مش متاح)، عشان الدمج يحافظ
    # على ترتيب Telegram message_id بدل ترتيب الوصول وحده.
    telegram_message_parts: tuple[tuple[int | None, str], ...] = ()
    # OHB2-TELEGRAM-PROMPT-CLEANUP: acknowledgement message IDs returned by
    # Telegram for this logical outbox batch. They are deleted with the original
    # prompt messages after the delivery confirmation, never before.
    ack_message_ids: tuple[int, ...] = ()
    cleanup_state: str = CLEANUP_NONE
    cleanup_confirmation_message_id: int | None = None
    cleanup_next_at: str | None = None
    cleanup_attempts: int = 0
    cleanup_last_error: str | None = None
    review_id: int | None = None
    review_delivery_key: str | None = None
    review_kind: str | None = None
    review_version: int | None = None
    review_report_id: int | None = None
    attachment_batch_id: str | None = None


@dataclass
class CreationJob:
    id: int
    chat_id: int
    repo: str | None
    text: str
    status: str
    task_id: str | None
    conversation_id: str | None
    error: str | None
    created_at: str
    updated_at: str
    attempts: int = 0
    # OHB2-07: معرّف العملية اللي العميل يولّده لمنع ازدواج إنشاء الشات عند إعادة المحاولة.
    client_ref: str | None = None
    # OHB2-POST-PUB-01/F02: حالة إكمال الأثر المحلي لطلب الشات الجديد (إشعار الرابط +
    # تسجيل المتابعة). نفس عقد الـ outbox.
    notify_state: str = CREATION_NOTIFY_NONE


@dataclass(frozen=True)
class AutoReviewProviderSnapshot:
    """لقطة غير سرية لإعداد مزوّد المراجعة. لا تحتوي API key/token إطلاقًا."""

    id: int
    provider: str
    api_base: str
    model: str
    config_json: str
    config_fingerprint: str
    created_at: str


@dataclass(frozen=True)
class AutoReview:
    id: int
    reservation_key: str
    conversation_id: str
    repository_id: int
    repository_full_name: str
    pr_number: int | None
    branch: str
    base_sha: str | None
    head_sha: str
    scope: str
    status: str
    stage: str
    terminal_reason: str | None
    ci_run_id: str | None
    ci_conclusion: str | None
    verdict: str | None
    report_ref: str | None
    provider_snapshot_id: int
    rounds: int
    reserved_by: str
    reserved_at: str
    created_at: str
    updated_at: str
    error_class: str | None
    error_detail: str | None
    chat_id: int = 0
    scope_policy: str | None = None
    lifecycle_state: str = AUTO_REVIEW_LIFECYCLE_QUEUED
    worker_state: str = AUTO_REVIEW_WORKER_IDLE
    delivery_state: str = AUTO_REVIEW_DELIVERY_NONE
    attempts: int = 0
    max_attempts: int = 5
    next_attempt_at: str | None = None
    delivery_outbox_id: int | None = None
    membership_count: int = 0
    implementation_report: str = ""
    delivery_text: str = ""

    @property
    def conversation_wide(self) -> bool:
        return (
            self.scope == AUTO_REVIEW_SCOPE_CONVERSATION
            and self.scope_policy == AUTO_REVIEW_SCOPE_POLICY_CONVERSATION_WIDE
        )


@dataclass(frozen=True)
class AutoReviewReport:
    """Immutable generated report bound to one review cycle and version."""

    id: int
    review_id: int
    version: int
    filename: str
    content: str
    summary: str
    report_sha256: str
    verdict: str
    created_at: str


@dataclass(frozen=True)
class AutoReviewEvidence:
    review_id: int
    repository_id: int
    pr_number: int
    head_sha: str
    base_sha: str
    evidence_sha256: str
    diff_sha256: str
    coverage_complete: bool
    ci_state: str
    evidence_json: str
    created_at: str


@dataclass(frozen=True)
class AutoReviewOwnerDecision:
    id: int
    review_id: int
    report_version: int
    owner_user_id: int
    action: str
    event_type: str
    idempotency_key: str
    created_at: str


@dataclass(frozen=True)
class OwnerDecisionResult:
    outcome: str
    acceptance_id: int | None
    action: str | None = None


@dataclass(frozen=True)
class AutoReviewReservation:
    """نتيجة حجز ذرّية. `outcome` واحد من AUTO_REVIEW_RESERVATION_*."""

    outcome: str
    review_id: int | None = None
    existing_id: int | None = None
    detail: str = ""


@dataclass(frozen=True)
class AutoReviewMembership:
    """PR membership snapshot for one conversation-wide review cycle."""

    repository_id: int
    repository_full_name: str
    pr_number: int
    branch: str
    base_sha: str
    head_sha: str


@dataclass(frozen=True)
class AutoReviewObservation:
    outcome: str
    review_id: int | None = None
    detail: str = ""


@dataclass(frozen=True)
class AutoReviewClaim:
    review_id: int
    conversation_id: str
    chat_id: int
    scope: str
    scope_policy: str
    lifecycle_state: str
    stage: str
    worker_state: str
    lease_token: str
    lease_epoch: int
    lease_expires_at: str
    attempts: int
    max_attempts: int
    provider_snapshot_id: int


@dataclass(frozen=True)
class AutoReviewStage:
    review_id: int
    repository_id: int
    pr_number: int
    stage: str
    status: str
    attempt: int
    evidence_sha256: str | None
    output_json: str | None
    output_sha256: str | None
    validation_json: str | None
    error_class: str | None
    created_at: str
    updated_at: str


class AutoReviewLeaseLost(RuntimeError):
    """Raised when a worker no longer owns the cycle lease/epoch."""


class AutoReviewConflict(ValueError):
    """Raised for an illegal or conflicting durable review transition."""


@dataclass
class CompletionPending:
    """عمل إكمال محلي معلّق (إشعار/تسجيل متابعة) بعد نجاح العملية الخارجية (F02).

    منفصل تمامًا عن نتيجة العملية الخارجية: وجود صف هنا يعني «الـ POST الخارجي اتأكد،
    ولسه فيه أثر محلي (إشعار المستخدم + تسجيل المتابعة) محتاج إكمال». الإكمال المحلي
    ما بيعملش أي POST خارجي، فالتكرار/التعافي آمن.
    """

    ref_kind: str
    ref_id: int
    chat_id: int
    conversation_id: str
    title: str = ""
    last_state: str | None = None
    submitted_at: str | None = None
    notice_text: str = ""
    attempts: int = 0
    last_error: str | None = None
    # OHB2-STABILIZATION-F02: موعد المحاولة التالية (ISO). NULL/'' = مؤهّل حالًا. بيسمح
    # بجدولة إعادة محاولة دائمة (backoff) فاللي فشل مايفضلش أول عنصر مؤهّل للأبد.
    next_attempt_at: str | None = None
    # OHB2-STABILIZATION-F02: عدد المرات اللي العنصر فشل فيها (مستقل عن `attempts` اللي
    # بيتصفّر عند الجدولة) — بيفرّق بين «مؤجّل» و«مستنفد» بشكل واضح للرصد.
    failures: int = 0
    # OHB2-STABILIZATION-F02: علم «مستنفد/مطلوب تدخّل» (0/1). بيتحدّد لما نوصل
    # COMPLETION_MAX_ATTEMPTS؛ بيبقى ظاهر للمشغّل ومستبعد من العناصر المؤهّلة افتراضيًا.
    exhausted: int = 0
    created_at: str = ""
    updated_at: str = ""


@dataclass
class InboxItem:
    """OHB2-08-05: حدث إشعار واحد في الصندوق (سجل دائم للحدث المُكتشَف).

    الحدث بيتسجّل عند **لحظة اكتشافه المنطقية** (قبل أي محاولة إرسال لتليجرام)، وحالة
    التسليم (`delivery_status`) بتتحدّث **بعد كده** بشكل مستقل — فالصندوق سجل للأحداث
    المُكتشَفة، مش سجل للتسليمات الناجحة بس.
    """

    id: int
    conversation_id: str
    title: str
    kind: str
    message: str
    created_at: str
    read_at: str | None = None
    # OHB2-08-05: مفتاح الهوية المنطقية للحدث (idempotency). NULL للسجلات القديمة اللي
    # اتكتبت قبل إضافة العمود. بيُستخدم لقيد التفرّد الجزئي عشان نفس الحدث ما يتسجّلش مرتين.
    event_key: str | None = None
    # OHB2-08-05 (Batch 3R): بيانات التسليم المستقلة عن حالة القراءة.
    delivery_status: str = INBOX_DELIVERY_DELIVERED
    delivery_attempts: int = 0
    last_attempt_at: str | None = None
    delivered_at: str | None = None
    last_error: str | None = None
    next_retry_at: str | None = None
    # OHB2-08-05 (Batch 3R): وجهة التسليم المحفوظة مع الحدث (المُبلّغ) عشان
    # إعادة المحاولة/الاسترجاع يقدروا يبعتوا الحدث حتى لو صف المتابعة اتشال.
    chat_id: int | None = None
    # OHB2-08-05 (Batch 3R-FIX2): الحالة **المرصودة** عند إنشاء الحدث — **وصفية** بس
    # (للعرض/التنسيق). مش الهوية: الهوية هي `transition_seq`.
    transition_status: str | None = None
    # OHB2-08-05 (Batch 3R-FIX2): هوية الانتقال الدائمة (عصر الاكتشاف). قيد التفرّد الجزئي
    # بيشتغل على (المحادثة، `transition_seq`) للصفوف المعلّقة، فانتقالين مختلفين بنفس الحالة
    # بياخدوا رقمين مختلفين ⇒ حدثين منفصلين (حتى لو واحد لسه معلّق). NULL للسجلات القديمة.
    transition_seq: int | None = None
    # OHB2-08-05 (Batch 3R-FIX2-F1): رمز حجز ذرّي (claim lease) لمحاولة تسليم جارية. NULL =
    # مش محجوز (متاح للاسترجاع). بيتكتب في معاملة ذرّية قبل الإرسال وبيتشال بعد المحاولة،
    # فبيمنع المُبلّل من إرسال نفس الحدث مرتين في نفس اللحظة. مش هُوية دائمة.
    claim_token: str | None = None
    # وقت أخذ الحجز (ISO). بيسمح بحجز له مدة صلاحية: حجز قديم (من عملية وقعت) بيتحرّر تلقائيًا.
    claim_at: str | None = None
    # OHB2-PHASE1C: محور **الأرشفة** (منفصل تمامًا عن القراءة والتسليم). NULL = نشط
    # (ظاهر في الصندوق العادي). وقت ISO = مؤرشف (مخفي من العادي، بيظهر في عرض الأرشيف).
    # الأرشفة **قابلة للعكس** (`archived_at` بس، مفيش أي مساس بالتسليم/العملية/القراءة).
    archived_at: str | None = None
    # OHB2-FINAL-REPLY-RECOVERY-RELIABILITY: حالة **استرجاع الرد النهائي** (محور مستقل
    # تمامًا عن `delivery_*`): محاولات جلب الرد عند `finished`، موعد المحاولة الجاية
    # (ISO)، وآخر نتيجة مصنّفة (missing/ambiguous/api_error/found/exhausted). 0/None/None
    # للصفوف القديمة وللأحداث غير `finished` — دول ما بيدخلوش محور الاسترجاع أصلًا.
    final_reply_attempts: int = 0
    final_reply_next_retry_at: str | None = None
    final_reply_last_outcome: str | None = None
    # F-01: الرد النهائي المُتحقق منه والمُثبَّت عند أول استرجاع ناجح (أول وصول يفوز،
    # مش بيتبدل أبدًا). إعادة محاولات التسليم بتستخدمه مباشرة من غير جلب API تاني،
    # ففشل تليجرام ما بيستهلكش ميزانية الاسترجاع وما بيفقدش ردًا اتلقى فعلًا.
    final_reply_text: str | None = None

    @property
    def unread(self) -> bool:
        return self.read_at is None

    @property
    def archived(self) -> bool:
        return self.archived_at is not None

    @property
    def delivery_pending(self) -> bool:
        return self.delivery_status == INBOX_DELIVERY_PENDING


@dataclass
class AttachmentBatch:
    """OHB2-P0-A0: صف دفعة مرفقات محلية واحدة (المخطّط فقط — بلا منطق دورة حياة).

    الدفعة **client-side** بالكامل (I4/I6/§8.4): `T0` هو ختم UTC المطلق لأول ملف،
    وبيتخزّن **مرة واحدة** وعمره ما بيتمدّد. الحالة مربوطة بالمستخدم والمحادثة الصريحة.
    """

    batch_id: str
    telegram_id: int
    conversation_id: str
    t0: str
    status: str = ATTACHMENT_BATCH_PENDING
    created_at: str | None = None
    updated_at: str | None = None
    # OHB2-P0-A3/D-27: النصّ المصاحب المؤهّل المخزَّن محليًّا (None قبل تسجيل النيّة).
    intent_text: str | None = None


class AttachmentRoutingState(str, Enum):
    """نتيجة تصنيف حالة المرفقات عند حدّ توجيه النصّ (A3 — D-32)."""

    NONE = "none"                        # مفيش أي دفعة ذات صلة ⇒ البرومت العادي كما هو
    LIVE = "live"                        # دفعة `pending` حيّة **وحيدة** ⇒ مسار النصّ المصاحب
    MULTI_LIVE = "multi_live"            # أكثر من دفعة `pending` حيّة ⇒ غموض (فشل مغلق)
    EXPIRED_PENDING = "expired_pending"  # دفعة `pending` **منتهية** (بلا حيّة) ⇒ لا إحياء
    UNRESOLVED = "unresolved"            # دفعة غير محسومة (نيّة/إرسال معلّق) ⇒ تحجب
    TERMINAL = "terminal"                # للتوافق فقط — **لا يُنتجه** التصنيف الحالي (D-34)؛ محفوظ لاستقرار الـ enum
    # OHB2-P0-A3/D-34: تمييز الحالة النهائية بحسب دليل هوية الرسالة الواردة.
    TERMINAL_ASSOCIATED = "terminal_associated"   # النصّ **مُثبَت** ارتباطه بدفعة نهائية ⇒ حجب
    TERMINAL_UNPROVEN = "terminal_unproven"       # دفعة نهائية + **لا** دليل هوية ⇒ فشل مغلق (D-34)
    # OHB2-WP01 Stage 1: دفعة ملغاة صراحةً؛ لا تحجب البرومت العادي لأن Stage 1 لا يلغي
    # إلا `pending` (بلا دليل هوية رسالة).
    CANCELLED = "cancelled"


@dataclass(frozen=True)
class AttachmentRouting:
    """نتيجة `classify_attachment_routing` (A3 — D-32): الحالة + الدفعات ذات الصلة."""

    state: AttachmentRoutingState
    live_batches: tuple[AttachmentBatch, ...] = ()
    unresolved_batches: tuple[AttachmentBatch, ...] = ()


@dataclass
class AttachmentItem:
    """OHB2-P0-A0: صف عنصر واحد داخل دفعة مرفقات (المخطّط فقط).

    `staging_token` مرجع **غير شفّاف** لبايتات الـ staging المحلية (اسم الملف الفعلي
    بيحدّده A1)؛ ما بنخزّنش اسم ملف المستخدم ولا أي محتوى.
    """

    item_id: str
    batch_id: str
    staging_token: str | None = None
    display_name: str | None = None
    size_bytes: int | None = None
    content_sha256: str | None = None
    status: str = ATTACHMENT_BATCH_PENDING
    created_at: str | None = None
    updated_at: str | None = None


class Database:
    def __init__(self, path: str) -> None:
        self._conn = sqlite3.connect(path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        # WAL + busy_timeout عشان الكتابة من الـ handlers والمُبلّل في وقت واحد
        # ما ترميش "database is locked".
        self._conn.execute("PRAGMA journal_mode=WAL")
        self._conn.execute("PRAGMA busy_timeout=5000")
        # OHB2-P0-A3/D-35: فرض المفاتيح الأجنبية على **الاتصال الإنتاجي**. SQLite افتراضيًّا
        # OFF، والـpragma **لكل اتصال** (مش عالمي). تُنفَّذ هنا **قبل أي معاملة** (شرط SQLite:
        # لا يمكن تغييرها داخل معاملة نشطة) — بعد `connect` مباشرة. فشل التفعيل ⇒ استثناء
        # (fail-closed) بدل المتابعة بلا حماية FK على ربط الهوية↔الدفعة.
        self._conn.execute("PRAGMA foreign_keys=ON")
        if self._conn.execute("PRAGMA foreign_keys").fetchone()[0] != 1:
            raise RuntimeError(
                "PRAGMA foreign_keys=ON لم يُفعَّل على اتصال الإنتاج (fail-closed)"
            )
        # OHB2-POST-PUB-01/F06: نتيجة فحص التكامل عند بدء التشغيل. None = لسه ماتفحصش،
        # True = سليم، False = فشل/غير مؤكد. الـ readiness بيعتمد عليها (ما بيعلنش READY
        # قبل ما الفحص المطلوب ينجح فعلاً).
        self.integrity_ok: bool | None = None
        self._init_schema()

    def is_healthy(self) -> bool:
        """هل القاعدة اجتازت فحص التكامل المطلوب عند البدء؟ (False قبل الفحص أو بعده)."""
        return self.integrity_ok is True

    def _init_schema(self) -> None:
        self._conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS watched (
                conversation_id TEXT PRIMARY KEY,
                title           TEXT NOT NULL DEFAULT '',
                last_state      TEXT,
                chat_id         INTEGER,
                added_at        TEXT
            );
            CREATE TABLE IF NOT EXISTS user_state (
                telegram_id INTEGER PRIMARY KEY,
                awaiting_conversation_id TEXT,
                awaiting_kind            TEXT,
                awaiting_at              TEXT,
                awaiting_title           TEXT
            );
            -- Automatic Telegram conversation refresh targets. One row per rendered
            -- message; the unique index is created after the old-schema migration.
            CREATE TABLE IF NOT EXISTS conversation_views (
                view_id          INTEGER PRIMARY KEY AUTOINCREMENT,
                telegram_id      INTEGER NOT NULL,
                conversation_id  TEXT NOT NULL,
                chat_id          INTEGER NOT NULL,
                message_id       INTEGER NOT NULL,
                target_token     TEXT NOT NULL,
                last_fingerprint TEXT,
                active           INTEGER NOT NULL DEFAULT 1,
                superseded       INTEGER NOT NULL DEFAULT 0,
                failures         INTEGER NOT NULL DEFAULT 0,
                generation       INTEGER NOT NULL DEFAULT 0,
                next_check_at    TEXT,
                lease_token      TEXT,
                lease_until      TEXT,
                created_at       TEXT NOT NULL,
                updated_at       TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS outbox (
                id              INTEGER PRIMARY KEY AUTOINCREMENT,
                conversation_id TEXT NOT NULL,
                chat_id         INTEGER NOT NULL,
                text            TEXT NOT NULL,
                status          TEXT NOT NULL DEFAULT 'pending',
                error           TEXT,
                created_at      TEXT NOT NULL,
                updated_at      TEXT NOT NULL,
                attempts        INTEGER NOT NULL DEFAULT 0,
                client_ref      TEXT,
                notify_state    TEXT NOT NULL DEFAULT '',
                telegram_message_ids TEXT NOT NULL DEFAULT '[]',
                telegram_message_parts TEXT NOT NULL DEFAULT '[]',
                ack_message_ids TEXT NOT NULL DEFAULT '[]',
                cleanup_state TEXT NOT NULL DEFAULT '',
                cleanup_confirmation_message_id INTEGER,
                cleanup_next_at TEXT,
                cleanup_attempts INTEGER NOT NULL DEFAULT 0,
                cleanup_last_error TEXT,
                review_id INTEGER,
                review_delivery_key TEXT,
                review_kind TEXT,
                review_version INTEGER,
                review_report_id INTEGER,
                attachment_batch_id TEXT
            );
            CREATE INDEX IF NOT EXISTS idx_outbox_status ON outbox(status);
            CREATE TABLE IF NOT EXISTS creation_jobs (
                id              INTEGER PRIMARY KEY AUTOINCREMENT,
                chat_id         INTEGER NOT NULL,
                repo            TEXT,
                text            TEXT NOT NULL,
                status          TEXT NOT NULL DEFAULT 'pending',
                task_id         TEXT,
                conversation_id TEXT,
                error           TEXT,
                created_at      TEXT NOT NULL,
                updated_at      TEXT NOT NULL,
                attempts        INTEGER NOT NULL DEFAULT 0,
                client_ref      TEXT,
                notify_state    TEXT NOT NULL DEFAULT ''
            );
            CREATE INDEX IF NOT EXISTS idx_creation_jobs_status ON creation_jobs(status);
            -- OHB2-POST-PUB-01/F02: أعمال الإكمال المحلي المعلّقة (إشعار + تسجيل متابعة)
            -- بعد نجاح العملية الخارجية. بتُسجَّل write-ahead، وبتتعافى بعد restart،
            -- وبتتشال بعد ما تخلص. منفصلة تمامًا عن نتيجة العملية الخارجية (outbox/creation
            -- .status) ⇒ الإكمال المحلي ما بيعملش POST خارجي أبدًا (at-most-once محفوظ).
            CREATE TABLE IF NOT EXISTS completion_pending (
                ref_kind        TEXT NOT NULL,
                ref_id          INTEGER NOT NULL,
                chat_id         INTEGER NOT NULL,
                conversation_id TEXT NOT NULL,
                title           TEXT NOT NULL DEFAULT '',
                last_state      TEXT,
                submitted_at    TEXT,
                notice_text     TEXT NOT NULL DEFAULT '',
                attempts        INTEGER NOT NULL DEFAULT 0,
                last_error      TEXT,
                next_attempt_at TEXT,
                failures        INTEGER NOT NULL DEFAULT 0,
                exhausted       INTEGER NOT NULL DEFAULT 0,
                created_at      TEXT NOT NULL,
                updated_at      TEXT NOT NULL,
                PRIMARY KEY (ref_kind, ref_id)
            );
            CREATE TABLE IF NOT EXISTS settings (
                key   TEXT PRIMARY KEY,
                value TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS notification_state (
                conversation_id TEXT PRIMARY KEY,
                status          TEXT,
                notified_status TEXT,
                retry_count     INTEGER NOT NULL DEFAULT 0,
                updated_at      TEXT,
                transition_seq  INTEGER NOT NULL DEFAULT 0,
                discovered_status TEXT
            );
            CREATE TABLE IF NOT EXISTS notifier_pending (
                conversation_id TEXT PRIMARY KEY,
                state           TEXT NOT NULL,
                updated_at      TEXT,
                event_id        INTEGER,
                transition_seq  INTEGER
            );
            CREATE TABLE IF NOT EXISTS notifier_retry_not_before (
                conversation_id TEXT PRIMARY KEY,
                not_before      TEXT NOT NULL
            );
            -- OHB2-AUTO-AGENT-REPLY-INVALIDATION-ON-OWNER-INPUT-R2: أحدث عرض لرد الـ agent
            -- في كل شات (رد نهائي + معرّفات رسائل تيليجرام بتاعته). `generation` بيزيد مع
            -- كل مدخل مالك جديد ⇒ أي تسليم بجيل قديم بيتمنع/يتشال، والرسائل المسجّلة
            -- بتتحذف. الجدول إضافي (`IF NOT EXISTS`) فالقواعد القديمة بتاخده تلقائيًا.
            CREATE TABLE IF NOT EXISTS agent_response_display (
                chat_id              INTEGER PRIMARY KEY,
                conversation_id      TEXT,
                generation           INTEGER NOT NULL DEFAULT 0,
                message_ids          TEXT NOT NULL DEFAULT '[]',
                last_input_update_id INTEGER,
                last_input_at        TEXT,
                lifecycle            INTEGER NOT NULL DEFAULT 0,
                last_delete_error    TEXT,
                updated_at           TEXT NOT NULL
            );
            -- OHB2-08-05: صندوق الإشعارات — سجل **دائم للأحداث المُكتشَفة** (مش للتسليمات
            -- الناجحة بس). الحدث بيتسجّل عند اكتشافه قبل أي إرسال؛ وحالة التسليم
            -- (`delivery_status`) بتتحدّث بشكل مستقل. بيتعمل هنا بـ IF NOT EXISTS
            -- فالقواعد القديمة بتاخده تلقائيًا (إضافي وغير مدمّر — مفيش فقد بيانات).
            CREATE TABLE IF NOT EXISTS notification_inbox (
                id              INTEGER PRIMARY KEY AUTOINCREMENT,
                conversation_id TEXT NOT NULL,
                title           TEXT NOT NULL DEFAULT '',
                kind            TEXT NOT NULL DEFAULT '',
                message         TEXT NOT NULL DEFAULT '',
                created_at      TEXT NOT NULL,
                read_at         TEXT,
                event_key       TEXT,
                delivery_status TEXT NOT NULL DEFAULT 'delivered',
                delivery_attempts INTEGER NOT NULL DEFAULT 0,
                last_attempt_at TEXT,
                delivered_at    TEXT,
                last_error      TEXT,
                next_retry_at   TEXT,
                chat_id         INTEGER,
                transition_status TEXT,
                transition_seq  INTEGER,
                claim_token     TEXT,
                claim_at        TEXT,
                archived_at     TEXT,
                -- OHB2-FINAL-REPLY-RECOVERY-RELIABILITY: محور استرجاع الرد النهائي
                -- (مستقل عن حالة/محاولات التسليم `delivery_*`): عدّاد محاولات جلب الرد
                -- النهائي عند `finished` + موعد المحاولة الجاية + آخر نتيجة مصنّفة
                -- (missing/ambiguous/api_error/found/exhausted). نص الرد نفسه **مش**
                -- بيتخزّن هنا (بيتقرأ وقت التسليم). الصفوف القديمة تاخد 0/NULL.
                final_reply_attempts INTEGER NOT NULL DEFAULT 0,
                final_reply_next_retry_at TEXT,
                final_reply_last_outcome TEXT,
                -- OHB2-FINAL-REPLY-RECOVERY-FINDINGS-REMEDIATION (F-01): الرد النهائي
                -- **المُتحقق منه والمُثبَّت** — بيُكتب مرة واحدة عند أول استرجاع ناجح
                -- (أول وصول يفوز) وبيتعاد استخدامه في إعادة محاولات التسليم لتليجرام
                -- من غير جلب تاني من الـAPI. NULL = لسه ما اتثبّتش رد.
                final_reply_text TEXT
            );
            CREATE INDEX IF NOT EXISTS idx_inbox_unread ON notification_inbox(read_at);
            CREATE INDEX IF NOT EXISTS idx_inbox_conversation
                ON notification_inbox(conversation_id, id);
            -- OHB2-C7 (RESURRECTION-FIX): شاهد حذف **دائم** (tombstone). بيتكتب في نفس
            -- معاملة الحذف، وبيفضل بعد إعادة التشغيل. أي مسار بيعيد إنشاء حالة شات نشطة
            -- (متابعة/إكمال/إشعار/طلب) لازم يرفض معرّف متشاهد (إلا لو المستخدم أعاد
            -- التفاعل صريح ⇒ الـ tombstone يتشال). `CREATE TABLE IF NOT EXISTS` ⇒ القواعد
            -- القديمة بتاخده تلقائيًا (إضافي وغير مدمّر — مفيش فقد بيانات).
            CREATE TABLE IF NOT EXISTS deleted_conversations (
                conversation_id TEXT PRIMARY KEY,
                deleted_at      TEXT,
                remote_state    TEXT,
                remote_updated_at TEXT,
                witness_origin  TEXT,
                witness_attempt_id TEXT,
                witness_preexisting INTEGER NOT NULL DEFAULT 0
            );
            -- OHB2-DUPLICATE-TELEGRAM-PROMPT-DISPATCH: سجل **دائم** لمعرّفات تحديثات تيليجرام
            -- اللي اتعالجت، عشان ضمان «تحديث واحد ⇒ قرار معالجة واحد». `update_id` مفتاح
            -- أساسي (فريد على مستوى تيليجرام)، فإعادة تسليم نفس التحديث (شبكة/إعادة تشغيل/
            -- تزامن) بتتصدّ قبل أي عملية خارجية (إرسال أو إنشاء). ده **كشف تكرار** مش ضمان
            -- exactly-once خارجي (نفس عقد المشروع الموثّق). `processed_at` وصفى للتشغيل
            -- والتنظيف. `CREATE TABLE IF NOT EXISTS` ⇒ إضافي وغير مدمّر للقواعد القديمة.
            CREATE TABLE IF NOT EXISTS processed_updates (
                update_id    INTEGER NOT NULL,
                processed_at TEXT NOT NULL,
                -- OHB2-MANUAL-POLLING-OUTCOME: فئة النتيجة الدائمة. NULL للصفوف القديمة
                -- (= غير مؤهّلة للإقرار، fail-closed) لحد ما تُكتب مع العملية الدائمة.
                outcome      TEXT,
                -- OHB2-R2-F01: دورة الحياة اللي كتبت الصف. الصفوف القديمة = 0.
                lifecycle    INTEGER NOT NULL DEFAULT 0,
                -- OHB2-F01-LIFECYCLE-ACK: الهوية الفعلية هي (update_id, lifecycle)؛
                -- نفس رقم تيليجرام يمكن أن يظهر في دورة حياة جديدة بعد reset.
                PRIMARY KEY (update_id, lifecycle)
            );
            -- OHB2-MANUAL-POLLING-OUTCOME: سجل الفشل الدائم للتحديثات اللي **مالهاش** عمل
            -- دائم (تحديث مرفوض/غير مدعوم، أو handler فشل/ابتلع استثناء). وجود صف هنا = فيه
            -- قرار مُوثَّق (fail-closed: مايتقبلش كنجاح). منفصل عن `processed_updates` عشان
            -- ما نغيّرش دلالات الديدَب القائمة. `CREATE TABLE IF NOT EXISTS` ⇒ إضافي.
            CREATE TABLE IF NOT EXISTS update_failures (
                update_id   INTEGER NOT NULL,
                outcome     TEXT NOT NULL,
                reason      TEXT,
                failed_at   TEXT NOT NULL,
                lifecycle   INTEGER NOT NULL DEFAULT 0,
                PRIMARY KEY (update_id, lifecycle)
            );
            -- OHB2-F01 (OD-1/OD-8): سجل تدقيق **إضافي فقط** لقرارات المشغّل على تحديثات
            -- فاشلة. append-only من ناحية الكود (مفيش UPDATE/DELETE)، و`update_failures`
            -- مايتغيّرش إطلاقًا ⇒ دليل الفشل الأصلي (outcome + reason + failed_at) محفوظ
            -- بايت-ببايت. الفهرس الفريد على (update_id, action, lifecycle) بيخلّي **القرار
            -- الأول** غير قابل للتغيير وبيمنع أي قرار مكرّر/متزامن (idempotent).
            -- `CREATE TABLE IF NOT EXISTS` ⇒ إضافي وغير مدمّر للقواعد القديمة.
            CREATE TABLE IF NOT EXISTS update_resolutions (
                id            INTEGER PRIMARY KEY AUTOINCREMENT,
                update_id     INTEGER NOT NULL,
                action        TEXT NOT NULL CHECK (action IN ('skip')),
                prior_outcome TEXT NOT NULL,
                reason        TEXT NOT NULL,
                actor_id      INTEGER NOT NULL,
                created_at    TEXT NOT NULL,
                lifecycle     INTEGER NOT NULL DEFAULT 0
            );
            CREATE UNIQUE INDEX IF NOT EXISTS idx_update_resolutions_once
                ON update_resolutions(update_id, action, lifecycle);
            -- OHB2-F01-LIFECYCLE-ACK: claim دائم قبل dispatch. وجوده يعني «قيد التنفيذ»
            -- فقط، وليس إقرارًا. ينتهي بالمهلة بعد crash، ولا يتحوّل تلقائيًا إلى completed.
            CREATE TABLE IF NOT EXISTS update_processing_claims (
                lifecycle    INTEGER NOT NULL,
                update_id    INTEGER NOT NULL,
                owner_id     TEXT NOT NULL,
                claimed_at   TEXT NOT NULL,
                expires_at   TEXT NOT NULL,
                PRIMARY KEY (lifecycle, update_id)
            );
            CREATE INDEX IF NOT EXISTS idx_update_claims_expiry
                ON update_processing_claims(expires_at);
            -- OHB2-F01-LIFECYCLE-ACK: مالك الاستطلاع الواحد. lease منتهي = قابل للاستحواذ
            -- بعد crash؛ لا يوجد مسار يسمح لمالك ثانٍ بالعمل أثناء صلاحية الـlease.
            CREATE TABLE IF NOT EXISTS polling_owner_lease (
                lease_key   TEXT PRIMARY KEY CHECK (lease_key = 'poller'),
                owner_id    TEXT NOT NULL,
                acquired_at TEXT NOT NULL,
                heartbeat_at TEXT NOT NULL,
                expires_at  TEXT NOT NULL
            );
            -- تدقيق عمليات إعادة ضبط/تدوير دورة الحياة. لا يحتوي توكن أو أي سر؛ فقط
            -- بصمات SHA-256 (إن وُجدت) وسبب/دليل العملية.
            CREATE TABLE IF NOT EXISTS polling_lifecycle_resets (
                id            INTEGER PRIMARY KEY AUTOINCREMENT,
                reset_at      TEXT NOT NULL,
                reason        TEXT NOT NULL,
                lifecycle_before INTEGER NOT NULL,
                lifecycle_after  INTEGER NOT NULL,
                clear_seen    INTEGER NOT NULL DEFAULT 0,
                token_fingerprint_before TEXT,
                token_fingerprint_after  TEXT,
                evidence      TEXT
            );
            -- تشخيصات عوائق الدورة الحالية (مثل unresolved قديم يمنع أمان offset).
            CREATE TABLE IF NOT EXISTS polling_lifecycle_diagnostics (
                id         INTEGER PRIMARY KEY AUTOINCREMENT,
                kind       TEXT NOT NULL,
                update_id  INTEGER,
                detail     TEXT NOT NULL,
                created_at TEXT NOT NULL,
                UNIQUE(kind, update_id)
            );
            -- OHB2-P0-A0 (المخطّط فقط): حالة الدفعة/العنصر المحلية للمرفقات في قاعدة
            -- SQLite القائمة (نفس المالك — I2/I3/I5، بلا قاعدة ثانية/عمّال/مجدول).
            -- الدفعة **client-side** (I4/I6/§8.4): `t0` ختم UTC مطلق لأول ملف،
            -- **ثابت وعمره ما بيتمدّد**؛ ما بنخزّنش `expires_at` مشتق ولا أي شيء يتحدّث
            -- مع كل ملف. الحالة مربوطة بالمستخدم (`telegram_id`) والمحادثة الصريحة
            -- (`conversation_id`) ⇒ العزل بين المستخدمين/المحادثات قابل للفرض بفحص ملكية
            -- الصف. حالة الدفعة من مجموعة `ATTACHMENT_BATCH_STATUSES`. إضافي وغير مدمّر.
            CREATE TABLE IF NOT EXISTS attachment_batches (
                batch_id        TEXT PRIMARY KEY,
                telegram_id     INTEGER NOT NULL,
                conversation_id TEXT NOT NULL,
                t0              TEXT NOT NULL,
                status          TEXT NOT NULL DEFAULT 'pending',
                created_at      TEXT,
                updated_at      TEXT,
                intent_text     TEXT
            );
            CREATE INDEX IF NOT EXISTS idx_attachment_batches_owner
                ON attachment_batches(telegram_id, conversation_id);
            -- عنصر واحد لكل ملف مرفق في الدفعة. `batch_id` مرجع للدفعة الأب (I5:
            -- صفوف دفعة+عنصر متينة). `staging_token` مرجع غير شفّاف لبايتات الـ staging
            -- (اسم الملف الفعلي/دورة الكتابة = A1)؛ ما بنخزّنش محتوى ولا اسم ملف المستخدم.
            CREATE TABLE IF NOT EXISTS attachment_items (
                item_id       TEXT PRIMARY KEY,
                batch_id      TEXT NOT NULL,
                staging_token TEXT,
                display_name  TEXT,
                size_bytes    INTEGER,
                content_sha256 TEXT,
                status        TEXT NOT NULL DEFAULT 'pending',
                created_at    TEXT,
                updated_at    TEXT
            );
            CREATE INDEX IF NOT EXISTS idx_attachment_items_batch
                ON attachment_items(batch_id);
            -- OHB2-P0-A3/D-33/D-35: دليل هوية رسالة↔دفعة **متين ومستقلّ** عن
            -- `processed_updates` (التقليم مايلمسوش). الهوية القانونية =
            -- (telegram_id, chat_id, message_id)؛ `update_id` هوية تسليم منفصلة وليست بديلًا
            -- عن `message_id`. الـPK يمنع إعادة ربط رسالة واحدة بدفعة أخرى صامتًا (تعارض ⇒
            -- IntegrityError ⇒ فشل مغلق). الـFK `ON DELETE RESTRICT` (بلا cascade) يمنع حذف
            -- دليل الهوية مع الدفعة — يُفرض فعليًّا عبر `PRAGMA foreign_keys=ON` في `__init__`.
            -- بلا مدّة احتفاظ/بلا عامل تنظيف (D-35 بند 6).
            CREATE TABLE IF NOT EXISTS attachment_message_identity (
                telegram_id     INTEGER NOT NULL,
                chat_id         INTEGER NOT NULL,
                message_id      INTEGER NOT NULL,
                batch_id        TEXT    NOT NULL,
                conversation_id TEXT    NOT NULL,
                created_at      TEXT    NOT NULL,
                PRIMARY KEY (telegram_id, chat_id, message_id),
                FOREIGN KEY (batch_id) REFERENCES attachment_batches(batch_id)
                    ON DELETE RESTRICT
            );
            CREATE INDEX IF NOT EXISTS idx_attachment_message_identity_batch
                ON attachment_message_identity(batch_id);

            -- OHB2-AUTO-REVIEW-R2: لقطة إعداد المزوّد غير سرية وثابتة. ممنوع UPDATE/DELETE
            -- (trigger تحت) عشان الدورة الحالية ما تتغيّرش بعد إنشائها. لا تُخزَّن أي مفاتيح.
            CREATE TABLE IF NOT EXISTS auto_review_provider_snapshots (
                id                  INTEGER PRIMARY KEY AUTOINCREMENT,
                provider            TEXT NOT NULL,
                api_base            TEXT NOT NULL,
                model               TEXT NOT NULL,
                config_json         TEXT NOT NULL,
                config_fingerprint  TEXT NOT NULL UNIQUE,
                created_at          TEXT NOT NULL,
                CHECK (length(provider) BETWEEN 1 AND 64),
                CHECK (length(api_base) BETWEEN 1 AND 2048),
                CHECK (length(model) BETWEEN 1 AND 256),
                CHECK (length(config_fingerprint) = 64)
            );
            CREATE TRIGGER IF NOT EXISTS trg_auto_review_provider_snapshot_no_update
            BEFORE UPDATE ON auto_review_provider_snapshots
            BEGIN
                SELECT RAISE(ABORT, 'auto review provider snapshots are immutable');
            END;
            CREATE TRIGGER IF NOT EXISTS trg_auto_review_provider_snapshot_no_delete
            BEFORE DELETE ON auto_review_provider_snapshots
            BEGIN
                SELECT RAISE(ABORT, 'auto review provider snapshots are immutable');
            END;

            -- OHB2-AUTO-REVIEW-R2: سجل حجز دورة المراجعة. `reservation_key` هو مفتاح
            -- الحدث الدقيق (idempotency). الـscope صريح، والـpartial unique indexes
            -- بتفرض سياسة واحدة نشطة إما لكل محادثة أو لكل PR — من غير اختيار صامت.
            -- لا lease/worker fencing هنا (R5).
            CREATE TABLE IF NOT EXISTS auto_reviews (
                id                   INTEGER PRIMARY KEY AUTOINCREMENT,
                reservation_key      TEXT NOT NULL UNIQUE,
                conversation_id      TEXT NOT NULL,
                repository_id        INTEGER NOT NULL,
                repository_full_name TEXT NOT NULL,
                pr_number            INTEGER,
                branch               TEXT NOT NULL DEFAULT '',
                base_sha             TEXT,
                head_sha             TEXT NOT NULL,
                scope                TEXT NOT NULL CHECK (scope IN ('conversation', 'per_pr')),
                status               TEXT NOT NULL DEFAULT 'reserved'
                                     CHECK (status IN ('reserved', 'terminal')),
                stage                TEXT NOT NULL DEFAULT 'reserved',
                terminal_reason      TEXT,
                ci_run_id            TEXT,
                ci_conclusion        TEXT,
                verdict              TEXT,
                report_ref           TEXT,
                provider_snapshot_id INTEGER NOT NULL
                                     REFERENCES auto_review_provider_snapshots(id)
                                     ON DELETE RESTRICT,
                rounds               INTEGER NOT NULL DEFAULT 0,
                reserved_by          TEXT NOT NULL,
                reserved_at          TEXT NOT NULL,
                created_at           TEXT NOT NULL,
                updated_at           TEXT NOT NULL,
                error_class          TEXT,
                error_detail         TEXT,
                chat_id              INTEGER NOT NULL DEFAULT 0,
                scope_policy         TEXT NOT NULL DEFAULT 'conversation-wide',
                lifecycle_state      TEXT NOT NULL DEFAULT 'queued',
                worker_state         TEXT NOT NULL DEFAULT 'idle',
                delivery_state       TEXT NOT NULL DEFAULT 'none',
                attempts             INTEGER NOT NULL DEFAULT 0,
                max_attempts         INTEGER NOT NULL DEFAULT 5,
                next_attempt_at      TEXT,
                delivery_outbox_id   INTEGER,
                membership_count     INTEGER NOT NULL DEFAULT 0,
                implementation_report TEXT NOT NULL DEFAULT '',
                delivery_text        TEXT NOT NULL DEFAULT '',
                CHECK (chat_id >= 0),
                CHECK (scope_policy = 'conversation-wide'),
                CHECK (lifecycle_state IN ('queued','active','retry_wait','delivery_pending','terminal')),
                CHECK (worker_state IN ('idle','claimed','running','released','exhausted')),
                CHECK (delivery_state IN ('none','pending','claimed','sending','sent','unknown','failed')),
                CHECK (attempts >= 0),
                CHECK (max_attempts BETWEEN 1 AND 20),
                CHECK (membership_count >= 0),
                CHECK (length(implementation_report) <= 100000),
                CHECK (length(delivery_text) <= 10000),
                CHECK (length(reservation_key) BETWEEN 1 AND 256),
                CHECK (length(conversation_id) BETWEEN 1 AND 128),
                CHECK (repository_id > 0),
                CHECK (length(repository_full_name) BETWEEN 1 AND 255),
                CHECK (pr_number IS NULL OR pr_number > 0),
                CHECK (length(head_sha) = 40 AND head_sha NOT GLOB '*[^0-9a-f]*'),
                CHECK (base_sha IS NULL OR (length(base_sha) = 40 AND base_sha NOT GLOB '*[^0-9a-f]*')),
                CHECK (scope <> 'per_pr' OR pr_number IS NOT NULL),
                CHECK (status = 'reserved' OR terminal_reason IS NOT NULL),
                CHECK (length(stage) BETWEEN 1 AND 32),
                CHECK (rounds >= 0),
                CHECK (length(reserved_by) BETWEEN 1 AND 64),
                CHECK (ci_run_id IS NULL OR length(ci_run_id) <= 128),
                CHECK (ci_conclusion IS NULL OR length(ci_conclusion) <= 64),
                CHECK (verdict IS NULL OR length(verdict) <= 64),
                CHECK (report_ref IS NULL OR length(report_ref) <= 512),
                CHECK (terminal_reason IS NULL OR length(terminal_reason) <= 256),
                CHECK (error_class IS NULL OR length(error_class) <= 128),
                CHECK (error_detail IS NULL OR length(error_detail) <= 2048)
            );
            CREATE UNIQUE INDEX IF NOT EXISTS ux_auto_reviews_active_conversation
                ON auto_reviews(conversation_id)
                WHERE status = 'reserved' AND scope = 'conversation';
            CREATE UNIQUE INDEX IF NOT EXISTS ux_auto_reviews_active_per_pr
                ON auto_reviews(conversation_id, repository_id, pr_number)
                WHERE status = 'reserved' AND scope = 'per_pr';
            CREATE INDEX IF NOT EXISTS idx_auto_reviews_conversation
                ON auto_reviews(conversation_id);
            CREATE INDEX IF NOT EXISTS idx_auto_reviews_head_sha
                ON auto_reviews(head_sha);

            -- OHB2-AUTO-REVIEW-R5: immutable PR membership snapshot. A cycle is
            -- conversation-wide; every included PR has its own exact SHA evidence.
            CREATE TABLE IF NOT EXISTS auto_review_memberships (
                id                   INTEGER PRIMARY KEY AUTOINCREMENT,
                review_id            INTEGER NOT NULL
                                     REFERENCES auto_reviews(id) ON DELETE CASCADE,
                repository_id        INTEGER NOT NULL,
                repository_full_name TEXT NOT NULL,
                pr_number            INTEGER NOT NULL,
                branch               TEXT NOT NULL DEFAULT '',
                base_sha             TEXT NOT NULL,
                head_sha             TEXT NOT NULL,
                created_at           TEXT NOT NULL,
                CHECK (repository_id > 0),
                CHECK (pr_number > 0),
                CHECK (length(repository_full_name) BETWEEN 1 AND 255),
                CHECK (length(head_sha) = 40 AND head_sha NOT GLOB '*[^0-9a-f]*'),
                CHECK (length(base_sha) = 40 AND base_sha NOT GLOB '*[^0-9a-f]*'),
                UNIQUE (review_id, repository_id, pr_number)
            );
            CREATE INDEX IF NOT EXISTS idx_auto_review_memberships_review
                ON auto_review_memberships(review_id);

            -- New PR observations while an active cycle exists. They never mutate
            -- that cycle's snapshot; the next cycle consumes them atomically.
            CREATE TABLE IF NOT EXISTS auto_review_pending_memberships (
                id                   INTEGER PRIMARY KEY AUTOINCREMENT,
                conversation_id      TEXT NOT NULL,
                repository_id        INTEGER NOT NULL,
                repository_full_name TEXT NOT NULL,
                pr_number            INTEGER NOT NULL,
                branch               TEXT NOT NULL DEFAULT '',
                base_sha             TEXT NOT NULL,
                head_sha             TEXT NOT NULL,
                observed_at          TEXT NOT NULL,
                CHECK (repository_id > 0),
                CHECK (pr_number > 0),
                CHECK (length(head_sha) = 40 AND head_sha NOT GLOB '*[^0-9a-f]*'),
                CHECK (length(base_sha) = 40 AND base_sha NOT GLOB '*[^0-9a-f]*'),
                UNIQUE (conversation_id, repository_id, pr_number)
            );

            -- Per-PR, per-stage durable R4 results. Output is validated JSON and is
            -- never trusted without re-validation against current pinned evidence.
            CREATE TABLE IF NOT EXISTS auto_review_stages (
                review_id            INTEGER NOT NULL
                                     REFERENCES auto_reviews(id) ON DELETE CASCADE,
                repository_id        INTEGER NOT NULL,
                pr_number            INTEGER NOT NULL,
                stage                TEXT NOT NULL CHECK (stage IN ('blind','adversarial')),
                status               TEXT NOT NULL CHECK (status IN ('running','validated','invalid','failed')),
                attempt              INTEGER NOT NULL DEFAULT 0,
                evidence_sha256      TEXT,
                output_json          TEXT,
                output_sha256        TEXT,
                validation_json      TEXT,
                error_class          TEXT,
                created_at           TEXT NOT NULL,
                updated_at           TEXT NOT NULL,
                PRIMARY KEY (review_id, repository_id, pr_number, stage),
                CHECK (attempt >= 0),
                CHECK (evidence_sha256 IS NULL OR length(evidence_sha256) = 64),
                CHECK (output_json IS NULL OR length(output_json) <= 400000),
                CHECK (output_sha256 IS NULL OR length(output_sha256) = 64),
                CHECK (validation_json IS NULL OR length(validation_json) <= 20000),
                CHECK (error_class IS NULL OR length(error_class) <= 128)
            );

            -- Immutable per-PR evidence attestation. Raw diffs are not stored here;
            -- the SHA/coverage/CI metadata binds the exact evidence used.
            CREATE TABLE IF NOT EXISTS auto_review_evidence (
                review_id            INTEGER NOT NULL
                                     REFERENCES auto_reviews(id) ON DELETE CASCADE,
                repository_id        INTEGER NOT NULL,
                pr_number            INTEGER NOT NULL,
                head_sha             TEXT NOT NULL,
                base_sha             TEXT NOT NULL,
                evidence_sha256      TEXT NOT NULL,
                diff_sha256          TEXT NOT NULL,
                coverage_complete    INTEGER NOT NULL,
                ci_state             TEXT NOT NULL,
                evidence_json        TEXT NOT NULL,
                created_at           TEXT NOT NULL,
                PRIMARY KEY (review_id, repository_id, pr_number),
                CHECK (length(head_sha) = 40 AND head_sha NOT GLOB '*[^0-9a-f]*'),
                CHECK (length(base_sha) = 40 AND base_sha NOT GLOB '*[^0-9a-f]*'),
                CHECK (length(evidence_sha256) = 64),
                CHECK (length(diff_sha256) = 64),
                CHECK (coverage_complete IN (0,1)),
                CHECK (length(evidence_json) <= 100000)
            );

            -- One durable lease per cycle. Token + monotonically increasing epoch
            -- fence stale workers out after takeover.
            CREATE TABLE IF NOT EXISTS auto_review_leases (
                review_id            INTEGER PRIMARY KEY
                                     REFERENCES auto_reviews(id) ON DELETE CASCADE,
                owner                TEXT NOT NULL,
                lease_token          TEXT NOT NULL UNIQUE,
                lease_epoch          INTEGER NOT NULL,
                acquired_at          TEXT NOT NULL,
                renewed_at           TEXT,
                expires_at           TEXT NOT NULL,
                CHECK (length(owner) BETWEEN 1 AND 128),
                CHECK (length(lease_token) BETWEEN 1 AND 128),
                CHECK (lease_epoch > 0)
            );
            CREATE INDEX IF NOT EXISTS idx_auto_review_leases_expiry
                ON auto_review_leases(expires_at);

            -- R6: immutable generated report bound to a review cycle/version. The
            -- report is generated only from persisted R5 data and is never rewritten.
            CREATE TABLE IF NOT EXISTS auto_review_reports (
                id                   INTEGER PRIMARY KEY AUTOINCREMENT,
                review_id            INTEGER NOT NULL
                                     REFERENCES auto_reviews(id) ON DELETE CASCADE,
                version              INTEGER NOT NULL,
                filename             TEXT NOT NULL,
                content              TEXT NOT NULL,
                summary              TEXT NOT NULL,
                report_sha256        TEXT NOT NULL,
                verdict              TEXT NOT NULL,
                created_at           TEXT NOT NULL,
                UNIQUE (review_id, version),
                UNIQUE (review_id, report_sha256),
                CHECK (version > 0),
                CHECK (length(filename) BETWEEN 12 AND 64),
                CHECK (length(content) BETWEEN 1 AND 300000),
                CHECK (length(summary) BETWEEN 1 AND 1024),
                CHECK (length(report_sha256) = 64),
                CHECK (verdict IN ('PASS','PASS_WITH_NOTES','FAIL','BLOCKED'))
            );
            CREATE INDEX IF NOT EXISTS idx_auto_review_reports_review
                ON auto_review_reports(review_id, version);

            -- R6: owner decision is an audit event, not the technical verdict. The
            -- unique constraint makes the first decision immutable and idempotent.
            CREATE TABLE IF NOT EXISTS auto_review_owner_acceptance (
                id                   INTEGER PRIMARY KEY AUTOINCREMENT,
                review_id            INTEGER NOT NULL,
                report_version       INTEGER NOT NULL,
                owner_user_id        INTEGER NOT NULL,
                action               TEXT NOT NULL CHECK (action IN ('ACCEPT','REJECT')),
                event_type           TEXT NOT NULL DEFAULT 'OWNER_ACCEPTANCE'
                                     CHECK (event_type = 'OWNER_ACCEPTANCE'),
                idempotency_key      TEXT NOT NULL UNIQUE,
                created_at           TEXT NOT NULL,
                FOREIGN KEY (review_id, report_version)
                    REFERENCES auto_review_reports(review_id, version),
                UNIQUE (review_id, report_version, owner_user_id),
                CHECK (owner_user_id > 0)
            );
            CREATE INDEX IF NOT EXISTS idx_auto_review_owner_acceptance_review
                ON auto_review_owner_acceptance(review_id, report_version);

            -- OHB2-DEF-010 / O-5 (schema 17 → 18): مراجع callback قصيرة العمر. إضافي فقط:
            -- `CREATE TABLE IF NOT EXISTS` ⇒ القواعد القديمة تاخد الجدول فاضي، ولا صفّ
            -- قائم بيتغيّر (لا `ALTER` ولا إعادة كتابة بيانات). الرمز 12 حرفًا (72 بت)،
            -- مربوط بالمالك/المحادثة/النطاق، ومؤقت (TTL 30 دقيقة، `REAL` epoch)
            -- ومُستهلك مرّة واحدة. الضمان: **أثر واحد على الأكثر لكل
            -- رمز** — لا ادّعاء exactly-once لتسليم تيليجرام ولا ذرّية SQLite↔تيليجرام.
            CREATE TABLE IF NOT EXISTS callback_refs (
                token           TEXT PRIMARY KEY,
                telegram_id     INTEGER NOT NULL,
                conversation_id TEXT NOT NULL,
                action_scope    TEXT NOT NULL,
                created_at      REAL NOT NULL,
                expires_at      REAL NOT NULL,
                consumed_at     REAL,
                CONSTRAINT ck_action_scope_nonempty CHECK (length(action_scope) > 0)
            );
            CREATE INDEX IF NOT EXISTS idx_callback_refs_expires ON callback_refs(expires_at);
            CREATE INDEX IF NOT EXISTS idx_callback_refs_owner
                ON callback_refs(telegram_id, conversation_id);
            """
        )
        self._migrate()
        self._conn.executescript(CONVERSATION_VIEWS_INDEX_SQL)
        # OHB2-F01-L2/D5: أول رصد لصفوف قديمة بلا نتيجة ⇒ نصحّح تصنيف صف الفشل المشتقّ
        # (`partial_or_unknown` → `legacy_null`) من غير مسّ السبب/التوقيت. idempotent.
        self._classify_legacy_null_failures_nocommit()
        self._conn.commit()

    def _migrate(self) -> None:
        """يضيف الأعمدة/الجداول الجديدة لقواعد موجودة من نسخ أقدم (غير مدمّر)."""
        # The first conversation_views schema used (telegram_id, conversation_id) as
        # its primary key, which could not represent two messages for one conversation
        # and allowed two conversations to share one message. Rebuild it once with a
        # durable per-message view_id and token/generation/lease columns.
        view_cols = {r["name"] for r in self._conn.execute("PRAGMA table_info(conversation_views)")}
        if view_cols and "view_id" not in view_cols:
            # Keep the rename/copy/drop as one SQLite transaction. A crash must not
            # leave a half-created new table beside an orphaned legacy table.
            self._conn.execute("BEGIN IMMEDIATE")
            try:
                self._conn.execute("DROP INDEX IF EXISTS idx_conversation_views_due")
                self._conn.execute("DROP INDEX IF EXISTS idx_conversation_views_active_message")
                self._conn.execute(
                    "ALTER TABLE conversation_views RENAME TO conversation_views_legacy"
                )
                self._conn.execute(CONVERSATION_VIEWS_TABLE_SQL)
                legacy_cols = {
                    r["name"]
                    for r in self._conn.execute("PRAGMA table_info(conversation_views_legacy)")
                }
                lease_expr = "lease_until" if "lease_until" in legacy_cols else "NULL"
                self._conn.execute(
                    "INSERT INTO conversation_views "
                    "(telegram_id, conversation_id, chat_id, message_id, target_token, "
                    " last_fingerprint, active, superseded, failures, generation, next_check_at, "
                    " lease_token, lease_until, created_at, updated_at) "
                    "SELECT telegram_id, conversation_id, chat_id, message_id, "
                    "       lower(hex(randomblob(16))), last_fingerprint, active, 0, failures, "
                    f"       0, next_check_at, NULL, {lease_expr}, created_at, updated_at "
                    "FROM conversation_views_legacy"
                )
                # The old schema had no uniqueness on (chat_id, message_id). Keep the
                # deterministically newest row per message (updated_at, then view_id)
                # so the partial unique index can be built and an older inactive row
                # can never be reactivated by a later prompt.
                self._conn.execute(
                    "UPDATE conversation_views SET active=0, superseded=1, next_check_at=NULL "
                    "WHERE EXISTS ("
                    "  SELECT 1 FROM conversation_views newer "
                    "  WHERE newer.chat_id=conversation_views.chat_id "
                    "    AND newer.message_id=conversation_views.message_id "
                    "    AND (newer.updated_at>conversation_views.updated_at "
                    "         OR (newer.updated_at=conversation_views.updated_at "
                    "             AND newer.view_id>conversation_views.view_id))"
                    ")"
                )
                self._conn.execute("DROP TABLE conversation_views_legacy")
            except Exception:
                self._conn.rollback()
                raise
            else:
                self._conn.commit()
        columns = {r["name"] for r in self._conn.execute("PRAGMA table_info(watched)")}
        if "chat_id" not in columns:
            self._conn.execute("ALTER TABLE watched ADD COLUMN chat_id INTEGER")
        if "added_at" not in columns:
            self._conn.execute("ALTER TABLE watched ADD COLUMN added_at TEXT")
        state_cols = {r["name"] for r in self._conn.execute("PRAGMA table_info(user_state)")}
        if state_cols and "awaiting_at" not in state_cols:
            self._conn.execute("ALTER TABLE user_state ADD COLUMN awaiting_at TEXT")
        if state_cols and "awaiting_title" not in state_cols:
            self._conn.execute("ALTER TABLE user_state ADD COLUMN awaiting_title TEXT")
        # outbox اتعمل في 04A-4 من غير attempts؛ نضيفه لقواعد موجودة.
        outbox_cols = {r["name"] for r in self._conn.execute("PRAGMA table_info(outbox)")}
        if outbox_cols and "attempts" not in outbox_cols:
            self._conn.execute("ALTER TABLE outbox ADD COLUMN attempts INTEGER NOT NULL DEFAULT 0")
        # OHB2-MANUAL-POLLING-OUTCOME: عمود النتيجة على جدول الديدَب (nullable ⇒ الصفوف
        # القديمة بتاخد NULL = غير مؤهّلة، fail-closed؛ غير مدمّر).
        pu_cols = {r["name"] for r in self._conn.execute("PRAGMA table_info(processed_updates)")}
        if pu_cols and "outcome" not in pu_cols:
            self._conn.execute("ALTER TABLE processed_updates ADD COLUMN outcome TEXT")
        if pu_cols and "lifecycle" not in pu_cols:
            self._conn.execute(
                "ALTER TABLE processed_updates ADD COLUMN lifecycle INTEGER NOT NULL DEFAULT 0"
            )
        uf_cols = {r["name"] for r in self._conn.execute("PRAGMA table_info(update_failures)")}
        if uf_cols and "lifecycle" not in uf_cols:
            self._conn.execute(
                "ALTER TABLE update_failures ADD COLUMN lifecycle INTEGER NOT NULL DEFAULT 0"
            )
        ur_cols = {r["name"] for r in self._conn.execute("PRAGMA table_info(update_resolutions)")}
        if ur_cols and "lifecycle" not in ur_cols:
            self._conn.execute(
                "ALTER TABLE update_resolutions ADD COLUMN lifecycle INTEGER NOT NULL DEFAULT 0"
            )
        agent_display_cols = {
            r["name"] for r in self._conn.execute(
                "PRAGMA table_info(agent_response_display)"
            )
        }
        if agent_display_cols and "last_input_at" not in agent_display_cols:
            self._conn.execute(
                "ALTER TABLE agent_response_display ADD COLUMN last_input_at TEXT"
            )
        if agent_display_cols and "lifecycle" not in agent_display_cols:
            self._conn.execute(
                "ALTER TABLE agent_response_display ADD COLUMN lifecycle INTEGER NOT NULL DEFAULT 0"
            )
        # OHB2-07: معرّف العملية اللي العميل يولّده (idempotency). عمود إضافي nullable،
        # والصفوف القديمة بتاخد NULL (مفيش فقد بيانات، والسلوك القديم زي ما هو).
        if outbox_cols and "client_ref" not in outbox_cols:
            self._conn.execute("ALTER TABLE outbox ADD COLUMN client_ref TEXT")
        # OHB2-POST-PUB-01/F02: حالة إكمال الأثر المحلي (nullable ⇒ الصفوف القديمة بتاخد
        # '' = لسه محتاج إكمال محلي لو الـ POST نجح؛ غير مدمّر).
        if outbox_cols and "notify_state" not in outbox_cols:
            self._conn.execute(
                "ALTER TABLE outbox ADD COLUMN notify_state TEXT NOT NULL DEFAULT ''"
            )
        # OHB2-TELEGRAM-MESSAGE-CLEANUP: معرّفات رسائل المالك الأصلية المرتبطة بالسجل.
        # JSON إضافي بقيمة افتراضية [] للصفوف القديمة (مفيش حذف رسائل قديمة غير معروفة).
        if outbox_cols and "telegram_message_ids" not in outbox_cols:
            self._conn.execute(
                "ALTER TABLE outbox ADD COLUMN telegram_message_ids TEXT NOT NULL DEFAULT '[]'"
            )
        # NEW-04: أجزاء النص المرتّبة حسب Telegram message_id. إضافي وغير مدمّر؛ الصفوف
        # القديمة بتاخد [] ⇒ fallback لترتيب الوصول والنص الحالي.
        if outbox_cols and "telegram_message_parts" not in outbox_cols:
            self._conn.execute(
                "ALTER TABLE outbox ADD COLUMN telegram_message_parts TEXT NOT NULL DEFAULT '[]'"
            )
        # OHB2-TELEGRAM-PROMPT-CLEANUP: additive columns for the logical batch's
        # acknowledgements and durable cleanup progress. Old rows get safe defaults
        # (no ack IDs, no cleanup requested) and are never guessed/deleted.
        if outbox_cols and "ack_message_ids" not in outbox_cols:
            self._conn.execute(
                "ALTER TABLE outbox ADD COLUMN ack_message_ids TEXT NOT NULL DEFAULT '[]'"
            )
        if outbox_cols and "cleanup_state" not in outbox_cols:
            self._conn.execute(
                "ALTER TABLE outbox ADD COLUMN cleanup_state TEXT NOT NULL DEFAULT ''"
            )
        if outbox_cols and "cleanup_confirmation_message_id" not in outbox_cols:
            self._conn.execute(
                "ALTER TABLE outbox ADD COLUMN cleanup_confirmation_message_id INTEGER"
            )
        if outbox_cols and "cleanup_next_at" not in outbox_cols:
            self._conn.execute("ALTER TABLE outbox ADD COLUMN cleanup_next_at TEXT")
        if outbox_cols and "cleanup_attempts" not in outbox_cols:
            self._conn.execute(
                "ALTER TABLE outbox ADD COLUMN cleanup_attempts INTEGER NOT NULL DEFAULT 0"
            )
        if outbox_cols and "cleanup_last_error" not in outbox_cols:
            self._conn.execute("ALTER TABLE outbox ADD COLUMN cleanup_last_error TEXT")
        # OHB2-FILE-SENDING: one outbox row may own one local attachment batch.
        # Nullable for every legacy/text row; no existing row is reinterpreted.
        if outbox_cols and "attachment_batch_id" not in outbox_cols:
            self._conn.execute("ALTER TABLE outbox ADD COLUMN attachment_batch_id TEXT")
        attachment_item_cols = {
            r["name"] for r in self._conn.execute("PRAGMA table_info(attachment_items)")
        }
        if attachment_item_cols and "content_sha256" not in attachment_item_cols:
            self._conn.execute("ALTER TABLE attachment_items ADD COLUMN content_sha256 TEXT")
        creation_cols = {r["name"] for r in self._conn.execute("PRAGMA table_info(creation_jobs)")}
        if creation_cols and "client_ref" not in creation_cols:
            self._conn.execute("ALTER TABLE creation_jobs ADD COLUMN client_ref TEXT")
        if creation_cols and "notify_state" not in creation_cols:
            self._conn.execute(
                "ALTER TABLE creation_jobs ADD COLUMN notify_state TEXT NOT NULL DEFAULT ''"
            )
        # OHB2-STABILIZATION-F02: أعمدة جدولة إعادة المحاولة/الاستنفاد لجدول الإكمال
        # المعلّق. قواعد قديمة (بعد F02 الأصلي) بتاخدها إضافيًا وغير مدمّر — الصفوف القديمة
        # بتاخد NULL/0 = مؤهّلة حالًا ولسه ماتستنفدتش.
        completion_cols = {
            r["name"] for r in self._conn.execute("PRAGMA table_info(completion_pending)")
        }
        if completion_cols and "next_attempt_at" not in completion_cols:
            self._conn.execute("ALTER TABLE completion_pending ADD COLUMN next_attempt_at TEXT")
        if completion_cols and "failures" not in completion_cols:
            self._conn.execute(
                "ALTER TABLE completion_pending ADD COLUMN failures INTEGER NOT NULL DEFAULT 0"
            )
        if completion_cols and "exhausted" not in completion_cols:
            self._conn.execute(
                "ALTER TABLE completion_pending ADD COLUMN exhausted INTEGER NOT NULL DEFAULT 0"
            )
        # بعد ضمان وجود العمودين (للجداول القديمة كمان)، نعمل فهارس معرّف العملية.
        self._conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_outbox_client_ref ON outbox(client_ref)"
        )
        self._conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_creation_jobs_client_ref ON creation_jobs(client_ref)"
        )
        # OHB2-08-04: فهرسان مركّبان مبنيّان على أنماط استعلام فعلية (EXPLAIN QUERY PLAN +
        # قياس). `idx_outbox_status` بيفلتر بـ status بس، فاستعلامات النضج/التجميع بتقرأ كل
        # صفوف الحالة وتعمل ترتيب مؤقّت (USE TEMP B-TREE FOR ORDER BY). الفهرسين دول بيمدّوا
        # مسار الفهرس للحقول اللي بيتفلتر/بيترتّب بيها كمان:
        # - `idx_outbox_status_updated`: بيسرّع `seconds_until_mature` (تحديد موعد نوم الـ
        #   worker — بيتنادى كل دورة) ويخلي الحجز الناضج يفلتر status+updated_at جوه الفهرس.
        # - `idx_outbox_conv_chat_status`: بيسرّع استعلام التجميع في `add_or_group_outbox`
        #   (بيدور على أحدث 'pending' لنفس الوجهة (conversation_id, chat_id)).
        # مفيش مسار كتابة (claim/set_status) بيتأثّر: بيحجز بالـ rowid الأساسي زي ما هو،
        # و`idx_outbox_status` لسه متاح لاستعلامات status-only. إضافي وidempotent.
        self._conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_outbox_status_updated ON outbox(status, updated_at)"
        )
        self._conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_outbox_conv_chat_status "
            "ON outbox(conversation_id, chat_id, status)"
        )
        # creation_jobs اتعمل في 04A-6 (جدول جديد)؛ CREATE IF NOT EXISTS فوق بيكفّي
        # للقواعد القديمة، وبنضمن عمود attempts لو الجدول موجود من نسخة أقدم.
        # OHB2-08-01: علامة التسليم المعلّق للمُبلّغ العام (durable). الجدول بيتعمل من
        # `CREATE TABLE IF NOT EXISTS` فوق، فالقواعد القديمة بتاخده تلقائيًا (إضافي وغير
        # مدمّر — مفيش صفوف ولا فقد بيانات). مفيش أي تعديل على أعمدة موجودة.
        # OHB2-08-05: عمود هوية الحدث في الصندوق (nullable ⇒ الصفوف القديمة بتاخد NULL،
        # مفيش فقد بيانات). الفهارس بتتعمل **بعد** ضمان الأعمدة عشان القواعد القديمة ما تفشلش.
        # OHB2-08-05 (Batch 3R): عمود عدّاد الانتقالات للمُبلّغ (nullable بقيمة افتراضية 0).
        state_cols2 = {
            r["name"] for r in self._conn.execute("PRAGMA table_info(notification_state)")
        }
        if state_cols2 and "transition_seq" not in state_cols2:
            self._conn.execute(
                "ALTER TABLE notification_state ADD COLUMN transition_seq "
                "INTEGER NOT NULL DEFAULT 0"
            )
        # OHB2-08-05 (Batch 3R-FIX2): الحالة النهائية اللي عصر `transition_seq` بيخصّها.
        if state_cols2 and "discovered_status" not in state_cols2:
            self._conn.execute(
                "ALTER TABLE notification_state ADD COLUMN discovered_status TEXT"
            )
        # OHB2-08-05 (Batch 3R): ربط علامة تسليم المُبلّغ المعلّقة بحدث الصندوق (event_id)
        # عشان الاسترجاع بعد إعادة التشغيل يعلّم **نفس** الحدث `delivered` بدل ما يسيب حدثًا
        # معلّق للأبد. عمود إضافي nullable (الصفوف القديمة بتاخد NULL).
        np_cols = {r["name"] for r in self._conn.execute("PRAGMA table_info(notifier_pending)")}
        if np_cols and "event_id" not in np_cols:
            self._conn.execute("ALTER TABLE notifier_pending ADD COLUMN event_id INTEGER")
        if np_cols and "transition_seq" not in np_cols:
            self._conn.execute("ALTER TABLE notifier_pending ADD COLUMN transition_seq INTEGER")
        inbox_cols = {r["name"] for r in self._conn.execute("PRAGMA table_info(notification_inbox)")}
        if inbox_cols and "event_key" not in inbox_cols:
            self._conn.execute("ALTER TABLE notification_inbox ADD COLUMN event_key TEXT")
        # OHB2-08-05 (Batch 3R): أعمدة بيانات التسليم. كلها إضافية nullable (أو بقيمة
        # افتراضية) ⇒ الصفوف القديمة مايتفقدش منها حاجة. الصفوف القديمة (اللي كانت
        # بتتسجّل بعد نجاح الإرسال بس) بنعبّيها `delivered` (ده اللي حصل فعلًا)، والصفوف
        # الجديدة بتتسجّل `pending` من البداية.
        if inbox_cols and "delivery_status" not in inbox_cols:
            self._conn.execute(
                "ALTER TABLE notification_inbox ADD COLUMN delivery_status "
                "TEXT NOT NULL DEFAULT 'delivered'"
            )
        if inbox_cols and "delivery_attempts" not in inbox_cols:
            self._conn.execute(
                "ALTER TABLE notification_inbox ADD COLUMN delivery_attempts "
                "INTEGER NOT NULL DEFAULT 0"
            )
        if inbox_cols and "last_attempt_at" not in inbox_cols:
            self._conn.execute("ALTER TABLE notification_inbox ADD COLUMN last_attempt_at TEXT")
        if inbox_cols and "delivered_at" not in inbox_cols:
            self._conn.execute("ALTER TABLE notification_inbox ADD COLUMN delivered_at TEXT")
        if inbox_cols and "last_error" not in inbox_cols:
            self._conn.execute("ALTER TABLE notification_inbox ADD COLUMN last_error TEXT")
        if inbox_cols and "next_retry_at" not in inbox_cols:
            self._conn.execute("ALTER TABLE notification_inbox ADD COLUMN next_retry_at TEXT")
        if inbox_cols and "chat_id" not in inbox_cols:
            self._conn.execute("ALTER TABLE notification_inbox ADD COLUMN chat_id INTEGER")
        # OHB2-08-05 (Batch 3R-FIX): الحالة المرصودة عند إنشاء الحدث — هوية الانتقال
        # المنطقية المشتركة لكتّاب الإشعارات. عمود إضافي nullable (الصفوف القديمة
        # بتاخد NULL ⇒ مفيش فقد بيانات ولا تأثّر على القيد الموحّد).
        if inbox_cols and "transition_status" not in inbox_cols:
            self._conn.execute(
                "ALTER TABLE notification_inbox ADD COLUMN transition_status TEXT"
            )
        # OHB2-08-05 (Batch 3R-FIX2): عمود هوية الانتقال الدائمة (عصر الاكتشاف). إضافي
        # nullable (الصفوف القديمة بتاخد NULL). **مش** وصف الحالة — الهوية الفعلية.
        if inbox_cols and "transition_seq" not in inbox_cols:
            self._conn.execute(
                "ALTER TABLE notification_inbox ADD COLUMN transition_seq INTEGER"
            )
        # OHB2-08-05 (Batch 3R-FIX2-F1): رمز حجز ذرّي (claim lease) للحدث المعلّق — بيمنع
        # إرسال نفس الحدث من العاملين معًا في نفس اللحظة. إضافي nullable (الصفوف القديمة
        # بتاخد NULL = مش محجوز). بيتشال بعد كل محاولة تسليم (نجحت أو فشلت).
        if inbox_cols and "claim_token" not in inbox_cols:
            self._conn.execute(
                "ALTER TABLE notification_inbox ADD COLUMN claim_token TEXT"
            )
        # وقت أخذ الحجز (ISO) — بيتقرن بـ `claim_token`. بيسمح بحجز له **مدة صلاحية**:
        # حجز قديم (من عملية وقعت قبل ما تحرّره) بيتخطّى/يتحرّر تلقائيًا فما يعلّقش الحدث للأبد.
        if inbox_cols and "claim_at" not in inbox_cols:
            self._conn.execute(
                "ALTER TABLE notification_inbox ADD COLUMN claim_at TEXT"
            )
        # OHB2-PHASE1C: عمود الأرشفة (محور منفصل وقابل للعكس). إضافي nullable ⇒ الصفوف
        # القديمة بتاخد NULL = نشطة (مفيش فقد بيانات، ومفيش تغيير في سلوك القراءة/التسليم).
        if inbox_cols and "archived_at" not in inbox_cols:
            self._conn.execute(
                "ALTER TABLE notification_inbox ADD COLUMN archived_at TEXT"
            )
        # OHB2-FINAL-REPLY-RECOVERY-RELIABILITY: أعمدة محور استرجاع الرد النهائي
        # (إضافية وقابلة للعكس): عدّاد محاولات الاسترجاع + موعد القادمة + آخر نتيجة.
        # الصفوف القديمة بتاخد 0/NULL/NULL = مفيش محاولات استرجاع بعد (نفس سلوك «أول
        # محاولة عند أول تسليم» الحالي) — ومفيش أي مساس بحالة/محاولات التسليم القائمة.
        if inbox_cols and "final_reply_attempts" not in inbox_cols:
            self._conn.execute(
                "ALTER TABLE notification_inbox ADD COLUMN "
                "final_reply_attempts INTEGER NOT NULL DEFAULT 0"
            )
        if inbox_cols and "final_reply_next_retry_at" not in inbox_cols:
            self._conn.execute(
                "ALTER TABLE notification_inbox ADD COLUMN final_reply_next_retry_at TEXT"
            )
        if inbox_cols and "final_reply_last_outcome" not in inbox_cols:
            self._conn.execute(
                "ALTER TABLE notification_inbox ADD COLUMN final_reply_last_outcome TEXT"
            )
        # F-01: الرد النهائي المُثبَّت (إعادة استخدام عبر محاولات التسليم من غير جلب).
        # إضافي nullable ⇒ الصفوف القديمة NULL = ما اتثبّتش رد بعد (سلوك جلب عادي).
        if inbox_cols and "final_reply_text" not in inbox_cols:
            self._conn.execute(
                "ALTER TABLE notification_inbox ADD COLUMN final_reply_text TEXT"
            )
        if inbox_cols:
            self._conn.execute(
                "CREATE UNIQUE INDEX IF NOT EXISTS idx_inbox_event_key "
                "ON notification_inbox(event_key) WHERE event_key IS NOT NULL"
            )
            # تنظيف: الفهرس القديم (Batch 3R-FIX) كان على (المحادثة، transition_status) وده
            # كان بيحجب انتقالًا حقيقيًا تاني بنفس الحالة — اتصلّح في 3R-FIX2. بنشيله الأول
            # (فهرس بس — مفيش مساس بالبيانات) عشان نستبدله بفهرس الهوية الصح.
            self._conn.execute("DROP INDEX IF EXISTS idx_inbox_transition_unique")
            # OHB2-08-05 (Batch 3R-FIX2): قيد التفرّد الموحّد على **هوية الانتقال**
            # (`transition_seq`)، مش على وصف الحالة. ده اللي بيمنع ازدواج الإشعار لنفس
            # الانتقال بين دورات المُبلّل، وفي نفس الوقت **مايحجبش** انتقالًا حقيقيًا
            # مختلفًا بنفس الحالة (ليه رقم عصر مختلف). الصفوف المعلّقة بس داخلة، والقديمة
            # (transition_seq=NULL) برّا. بيتعمل بعد ضمان الأعمدة عشان القواعد القديمة.
            self._conn.execute(
                "CREATE UNIQUE INDEX IF NOT EXISTS idx_inbox_transition_seq_unique "
                "ON notification_inbox(conversation_id, transition_seq) "
                "WHERE transition_seq IS NOT NULL AND delivery_status='pending'"
            )
            # OHB2-08-05 (Batch 3R): فهرس التسليم المعلّق (جزئي، رخيص). بيتعمل بعد ضمان
            # العمود عشان القواعد القديمة ما تفشلش.
            self._conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_inbox_delivery_pending "
                "ON notification_inbox(delivery_status, id) "
                "WHERE delivery_status='pending'"
            )
            # تنظيف: `idx_inbox_created(id)` كان زائد (الـ PK فهرس بالفعل) وبيضاعف الكتابة
            # عند كل إدراج/تقليم. بنشيله لو موجود (فهرس بس — مفيش أي مساس بالبيانات).
            self._conn.execute("DROP INDEX IF EXISTS idx_inbox_created")

        # OHB2-REMOTE-DELETE: حالة الحذف البعيد على الشاهد (deleting ⇒ uncertain/confirmed).
        # أعمدة إضافية على قاعدة موجودة (غير مدمّر: الصفوف القديمة تاخد NULL).
        tomb_cols = {r["name"] for r in self._conn.execute("PRAGMA table_info(deleted_conversations)")}
        if tomb_cols and "remote_state" not in tomb_cols:
            self._conn.execute("ALTER TABLE deleted_conversations ADD COLUMN remote_state TEXT")
        if tomb_cols and "remote_updated_at" not in tomb_cols:
            self._conn.execute("ALTER TABLE deleted_conversations ADD COLUMN remote_updated_at TEXT")
        # OHB2-PR6: هُوية الشاهد **متينة** (بدل مقارنة الطوابع الزمنية — TS-1).
        #   witness_origin     : NULL = شاهد قديم (حذف محلي سابق)، 'attempt' = محاولة حذف بعيد.
        #   witness_attempt_id : رمز المحاولة المالكة (للـ compare-and-swap).
        #   witness_preexisting: 1 = الصف كان موجودًا **قبل** أول محاولة بعيد (شاهد قديم)،
        #                        0 = الصف أنشأته المحاولة نفسها. عمود **تراكمي** (monotonic):
        #                        ما بيتصفّرش أبدًا، فلو محاولة **جديدة** ورثت شاهدًا قديمًا
        #                        بتبان شاهدًا قديمًا دايمًا (منع إعادة التصنيف غلط — TS-1).
        if tomb_cols and "witness_origin" not in tomb_cols:
            self._conn.execute("ALTER TABLE deleted_conversations ADD COLUMN witness_origin TEXT")
        if tomb_cols and "witness_attempt_id" not in tomb_cols:
            self._conn.execute(
                "ALTER TABLE deleted_conversations ADD COLUMN witness_attempt_id TEXT"
            )
        if tomb_cols and "witness_preexisting" not in tomb_cols:
            self._conn.execute(
                "ALTER TABLE deleted_conversations ADD COLUMN "
                "witness_preexisting INTEGER NOT NULL DEFAULT 0"
            )
            # ترحيل غير مدمّر ولا يعتمد على الوقت: أي شاهد قديم موجود **الآن** (قبل أن
            # يعرف الكود العمود الجديد) هو بالتعريف «سابق لأي محاولة» ⇒ نوسمه 1. هذا
            # idempotent (العمود يتضاف مرة واحدة فقط؛ لو أُضيف من قبل لا نلمس البيانات)
            # وآمن عند الانقطاع (ALTER + UPDATE داخل نفس معاملة `_migrate` الذرّية).
            self._conn.execute(
                "UPDATE deleted_conversations SET witness_preexisting=1 WHERE witness_origin IS NULL"
            )
        # OHB2-P0-A0: جدولا المرفقات (`attachment_batches`/`attachment_items`) جديدان
        # بالكامل ⇒ بيتعملوا في `_init_schema` بـ `CREATE TABLE IF NOT EXISTS` (نفس مسار
        # الإضافة غير المدمّر لكل الجداول الجديدة). القواعد القديمة بتاخد الجدولين تلقائيًا
        # عند أول `Database()` من غير أي مساس بالبيانات الموجودة.
        # OHB2-P0-A3/D-27: عمود `intent_text` يتضاف **إضافيًّا وغير مدمّر** لقواعد أُنشئت
        # قبل A3 (الصفوف القديمة بتاخد NULL = بلا نصّ مصاحب — fail-closed).
        batch_cols = {
            r["name"] for r in self._conn.execute("PRAGMA table_info(attachment_batches)")
        }
        if batch_cols and "intent_text" not in batch_cols:
            self._conn.execute(
                "ALTER TABLE attachment_batches ADD COLUMN intent_text TEXT"
            )

        # OHB2-AUTO-REVIEW-R5: additive lifecycle/lease/delivery columns and indexes.
        # Existing R2 rows keep their data; defaults preserve the legacy reservation.
        review_cols = {
            r["name"] for r in self._conn.execute("PRAGMA table_info(auto_reviews)")
        }
        if review_cols:
            additions = (
                ("chat_id", "INTEGER NOT NULL DEFAULT 0"),
                ("scope_policy", "TEXT NOT NULL DEFAULT 'conversation-wide'"),
                ("lifecycle_state", "TEXT NOT NULL DEFAULT 'queued'"),
                ("worker_state", "TEXT NOT NULL DEFAULT 'idle'"),
                ("delivery_state", "TEXT NOT NULL DEFAULT 'none'"),
                ("attempts", "INTEGER NOT NULL DEFAULT 0"),
                ("max_attempts", "INTEGER NOT NULL DEFAULT 5"),
                ("next_attempt_at", "TEXT"),
                ("delivery_outbox_id", "INTEGER"),
                ("membership_count", "INTEGER NOT NULL DEFAULT 0"),
                ("implementation_report", "TEXT NOT NULL DEFAULT ''"),
                ("delivery_text", "TEXT NOT NULL DEFAULT ''"),
            )
            for name, definition in additions:
                if name not in review_cols:
                    self._conn.execute(
                        f"ALTER TABLE auto_reviews ADD COLUMN {name} {definition}"
                    )
            self._conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_auto_reviews_claimable "
                "ON auto_reviews(status, lifecycle_state, next_attempt_at)"
            )
            self._conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_auto_reviews_delivery_pending "
                "ON auto_reviews(lifecycle_state, delivery_state)"
            )

        outbox_cols = {r["name"] for r in self._conn.execute("PRAGMA table_info(outbox)")}
        if outbox_cols:
            if "review_id" not in outbox_cols:
                self._conn.execute("ALTER TABLE outbox ADD COLUMN review_id INTEGER")
            if "review_delivery_key" not in outbox_cols:
                self._conn.execute("ALTER TABLE outbox ADD COLUMN review_delivery_key TEXT")
            if "review_kind" not in outbox_cols:
                self._conn.execute("ALTER TABLE outbox ADD COLUMN review_kind TEXT")
            if "review_version" not in outbox_cols:
                self._conn.execute("ALTER TABLE outbox ADD COLUMN review_version INTEGER")
            if "review_report_id" not in outbox_cols:
                self._conn.execute("ALTER TABLE outbox ADD COLUMN review_report_id INTEGER")
            self._conn.execute(
                "CREATE UNIQUE INDEX IF NOT EXISTS ux_outbox_review_delivery_key "
                "ON outbox(review_delivery_key) WHERE review_delivery_key IS NOT NULL"
            )
            self._conn.execute(
                "CREATE UNIQUE INDEX IF NOT EXISTS ux_outbox_attachment_batch "
                "ON outbox(attachment_batch_id) WHERE attachment_batch_id IS NOT NULL"
            )

        # Membership/evidence snapshots are immutable once written. The cycle
        # snapshot must not be silently rewritten after execution starts.
        self._conn.executescript(
            """
            CREATE TRIGGER IF NOT EXISTS trg_auto_review_membership_no_update
            BEFORE UPDATE ON auto_review_memberships
            BEGIN
                SELECT RAISE(ABORT, 'auto review memberships are immutable');
            END;
            CREATE TRIGGER IF NOT EXISTS trg_auto_review_membership_no_delete
            BEFORE DELETE ON auto_review_memberships
            BEGIN
                SELECT RAISE(ABORT, 'auto review memberships are immutable');
            END;
            CREATE TRIGGER IF NOT EXISTS trg_auto_review_evidence_no_update
            BEFORE UPDATE ON auto_review_evidence
            BEGIN
                SELECT RAISE(ABORT, 'auto review evidence is immutable');
            END;
            CREATE TRIGGER IF NOT EXISTS trg_auto_review_evidence_no_delete
            BEFORE DELETE ON auto_review_evidence
            BEGIN
                SELECT RAISE(ABORT, 'auto review evidence is immutable');
            END;
            CREATE TRIGGER IF NOT EXISTS trg_auto_review_report_no_update
            BEFORE UPDATE ON auto_review_reports
            BEGIN
                SELECT RAISE(ABORT, 'auto review reports are immutable');
            END;
            CREATE TRIGGER IF NOT EXISTS trg_auto_review_report_no_delete
            BEFORE DELETE ON auto_review_reports
            BEGIN
                SELECT RAISE(ABORT, 'auto review reports are immutable');
            END;
            CREATE TRIGGER IF NOT EXISTS trg_auto_review_owner_acceptance_no_update
            BEFORE UPDATE ON auto_review_owner_acceptance
            BEGIN
                SELECT RAISE(ABORT, 'owner acceptance records are immutable');
            END;
            CREATE TRIGGER IF NOT EXISTS trg_auto_review_owner_acceptance_no_delete
            BEFORE DELETE ON auto_review_owner_acceptance
            BEGIN
                SELECT RAISE(ABORT, 'owner acceptance records are immutable');
            END;

            -- Outbox is the single delivery mechanism. This trigger mirrors its
            -- authoritative status into the review cycle without sending anything.
            CREATE TRIGGER IF NOT EXISTS trg_outbox_review_insert
            AFTER INSERT ON outbox
            WHEN NEW.review_id IS NOT NULL
            BEGIN
                UPDATE auto_reviews
                   SET delivery_state = CASE NEW.status
                           WHEN 'sent' THEN 'sent'
                           WHEN 'unknown' THEN 'unknown'
                           WHEN 'failed' THEN 'failed'
                           WHEN 'discarded' THEN 'failed'
                           WHEN 'claimed' THEN 'claimed'
                           WHEN 'sending' THEN 'sending'
                           ELSE 'pending' END,
                       lifecycle_state = CASE
                           WHEN NEW.status IN ('sent','unknown','failed','discarded')
                           THEN 'terminal' ELSE 'delivery_pending' END,
                       status = CASE
                           WHEN NEW.status IN ('sent','unknown','failed','discarded')
                           THEN 'terminal' ELSE status END,
                       stage = CASE
                           WHEN NEW.status IN ('sent','unknown','failed','discarded')
                           THEN 'done' ELSE 'delivery' END,
                       terminal_reason = CASE
                           WHEN NEW.status = 'sent' THEN 'delivered'
                           WHEN NEW.status = 'unknown' THEN 'delivery_unknown'
                           WHEN NEW.status IN ('failed','discarded') THEN 'delivery_failed'
                           ELSE terminal_reason END,
                       updated_at = NEW.updated_at
                 WHERE id = NEW.review_id;
            END;

            CREATE TRIGGER IF NOT EXISTS trg_outbox_review_update
            AFTER UPDATE OF status ON outbox
            WHEN NEW.review_id IS NOT NULL
            BEGIN
                UPDATE auto_reviews
                   SET delivery_state = CASE NEW.status
                           WHEN 'sent' THEN 'sent'
                           WHEN 'unknown' THEN 'unknown'
                           WHEN 'failed' THEN 'failed'
                           WHEN 'discarded' THEN 'failed'
                           WHEN 'claimed' THEN 'claimed'
                           WHEN 'sending' THEN 'sending'
                           ELSE 'pending' END,
                       lifecycle_state = CASE
                           WHEN NEW.status IN ('sent','unknown','failed','discarded')
                           THEN 'terminal' ELSE 'delivery_pending' END,
                       status = CASE
                           WHEN NEW.status IN ('sent','unknown','failed','discarded')
                           THEN 'terminal' ELSE status END,
                       stage = CASE
                           WHEN NEW.status IN ('sent','unknown','failed','discarded')
                           THEN 'done' ELSE 'delivery' END,
                       terminal_reason = CASE
                           WHEN NEW.status = 'sent' THEN 'delivered'
                           WHEN NEW.status = 'unknown' THEN 'delivery_unknown'
                           WHEN NEW.status IN ('failed','discarded') THEN 'delivery_failed'
                           ELSE terminal_reason END,
                       updated_at = NEW.updated_at
                 WHERE id = NEW.review_id;
            END;
            """
        )
        # Outbox remains the single delivery mechanism. This trigger mirrors its
        # authoritative status into the attachment batch; it never sends anything.
        self._conn.executescript(
            """
            CREATE TRIGGER IF NOT EXISTS trg_outbox_attachment_update
            AFTER UPDATE OF status ON outbox
            WHEN NEW.attachment_batch_id IS NOT NULL
            BEGIN
                UPDATE attachment_batches
                   SET status = CASE NEW.status
                           WHEN 'sent' THEN 'delivered'
                           WHEN 'unknown' THEN 'uncertain'
                           WHEN 'failed' THEN 'failed'
                           WHEN 'discarded' THEN 'failed'
                           ELSE 'dispatching' END,
                       updated_at = NEW.updated_at
                 WHERE batch_id = NEW.attachment_batch_id
                   AND status IN ('dispatching','uncertain');
            END;
            """
        )
        self._ensure_lifecycle_aware_update_tables()

    def _ensure_lifecycle_aware_update_tables(self) -> None:
        """Rebuild the update identity tables once to `(update_id, lifecycle)`.

        The original tables used `update_id` as the sole primary key. That made it
        impossible to represent a valid new-lifecycle update whose Telegram id
        collides with an old record. The rebuild copies every existing row
        unchanged (missing lifecycle becomes 0), preserves failure evidence and
        resolution ids, and never deletes history.
        """
        processed_pk = [
            r["name"]
            for r in self._conn.execute("PRAGMA table_info(processed_updates)")
            if int(r["pk"]) > 0
        ]
        failure_pk = [
            r["name"]
            for r in self._conn.execute("PRAGMA table_info(update_failures)")
            if int(r["pk"]) > 0
        ]
        resolution_index_cols: list[str] = []
        for idx in self._conn.execute("PRAGMA index_list(update_resolutions)").fetchall():
            if idx["name"] == "idx_update_resolutions_once":
                resolution_index_cols = [
                    r["name"]
                    for r in self._conn.execute(
                        "PRAGMA index_info(idx_update_resolutions_once)"
                    )
                ]
                break
        need_processed = set(processed_pk) != {"update_id", "lifecycle"}
        need_failures = set(failure_pk) != {"update_id", "lifecycle"}
        need_resolutions = set(resolution_index_cols) != {
            "update_id",
            "action",
            "lifecycle",
        }
        if not (need_processed or need_failures or need_resolutions):
            return
        # `_migrate` may have pending additive ALTERs. Commit them before opening the
        # explicit rebuild transaction; the rebuild itself remains all-or-nothing.
        self._conn.commit()
        self._conn.execute("BEGIN IMMEDIATE")
        try:
            if need_processed:
                old_cols = {
                    r["name"]
                    for r in self._conn.execute("PRAGMA table_info(processed_updates)")
                }
                self._conn.execute(
                    "ALTER TABLE processed_updates RENAME TO processed_updates_legacy_lifecycle"
                )
                self._conn.execute(
                    "CREATE TABLE processed_updates ("
                    " update_id INTEGER NOT NULL,"
                    " processed_at TEXT NOT NULL,"
                    " outcome TEXT,"
                    " lifecycle INTEGER NOT NULL DEFAULT 0,"
                    " PRIMARY KEY (update_id, lifecycle)"
                    ")"
                )
                outcome_expr = "outcome" if "outcome" in old_cols else "NULL"
                lifecycle_expr = "COALESCE(lifecycle, 0)" if "lifecycle" in old_cols else "0"
                self._conn.execute(
                    "INSERT INTO processed_updates"
                    "(update_id, processed_at, outcome, lifecycle) "
                    f"SELECT update_id, processed_at, {outcome_expr}, {lifecycle_expr} "
                    "FROM processed_updates_legacy_lifecycle"
                )
                self._conn.execute("DROP TABLE processed_updates_legacy_lifecycle")
            if need_failures:
                old_cols = {
                    r["name"]
                    for r in self._conn.execute("PRAGMA table_info(update_failures)")
                }
                self._conn.execute(
                    "ALTER TABLE update_failures RENAME TO update_failures_legacy_lifecycle"
                )
                self._conn.execute(
                    "CREATE TABLE update_failures ("
                    " update_id INTEGER NOT NULL,"
                    " outcome TEXT NOT NULL,"
                    " reason TEXT,"
                    " failed_at TEXT NOT NULL,"
                    " lifecycle INTEGER NOT NULL DEFAULT 0,"
                    " PRIMARY KEY (update_id, lifecycle)"
                    ")"
                )
                lifecycle_expr = "COALESCE(lifecycle, 0)" if "lifecycle" in old_cols else "0"
                self._conn.execute(
                    "INSERT INTO update_failures"
                    "(update_id, outcome, reason, failed_at, lifecycle) "
                    f"SELECT update_id, outcome, reason, failed_at, {lifecycle_expr} "
                    "FROM update_failures_legacy_lifecycle"
                )
                self._conn.execute("DROP TABLE update_failures_legacy_lifecycle")
            if need_resolutions:
                old_cols = {
                    r["name"]
                    for r in self._conn.execute("PRAGMA table_info(update_resolutions)")
                }
                self._conn.execute("DROP INDEX IF EXISTS idx_update_resolutions_once")
                self._conn.execute(
                    "ALTER TABLE update_resolutions RENAME TO update_resolutions_legacy_lifecycle"
                )
                self._conn.execute(
                    "CREATE TABLE update_resolutions ("
                    " id INTEGER PRIMARY KEY AUTOINCREMENT,"
                    " update_id INTEGER NOT NULL,"
                    " action TEXT NOT NULL CHECK (action IN ('skip')),"
                    " prior_outcome TEXT NOT NULL,"
                    " reason TEXT NOT NULL,"
                    " actor_id INTEGER NOT NULL,"
                    " created_at TEXT NOT NULL,"
                    " lifecycle INTEGER NOT NULL DEFAULT 0"
                    ")"
                )
                lifecycle_expr = "COALESCE(lifecycle, 0)" if "lifecycle" in old_cols else "0"
                self._conn.execute(
                    "INSERT INTO update_resolutions"
                    "(id, update_id, action, prior_outcome, reason, actor_id, created_at, lifecycle) "
                    "SELECT id, update_id, action, prior_outcome, reason, actor_id, created_at, "
                    f"{lifecycle_expr} FROM update_resolutions_legacy_lifecycle"
                )
                self._conn.execute("DROP TABLE update_resolutions_legacy_lifecycle")
                self._conn.execute(
                    "CREATE UNIQUE INDEX IF NOT EXISTS idx_update_resolutions_once "
                    "ON update_resolutions(update_id, action, lifecycle)"
                )
            self._conn.commit()
        except Exception:
            self._conn.rollback()
            raise

    # ------------------------------------------------- attachment batches (OHB2-P0-A0)
    def create_attachment_batch(
        self,
        batch_id: str,
        telegram_id: int,
        conversation_id: str,
        t0: str,
        status: str = ATTACHMENT_BATCH_PENDING,
        now: str | None = None,
    ) -> None:
        """OHB2-P0-A0: يسجّل صف دفعة مرفقات جديد (المخطّط فقط — بلا دورة حياة).

        `t0` ختم UTC المطلق لأول ملف ويُمرَّر **مرة واحدة**؛ الدالة ما بتحدّثهوش
        (منع تمديد المهلة — I6). `conversation_id` بيُمرَّر من المستدعي بعد التحقق منه
        بـ `files.is_valid_conversation_id` (نطاق A2/A3)؛ المخطّط نفسه ما بيفحصش.
        """
        stamp = now or datetime.now(timezone.utc).isoformat()
        self._conn.execute(
            "INSERT INTO attachment_batches"
            "(batch_id, telegram_id, conversation_id, t0, status, created_at, updated_at) "
            "VALUES(?, ?, ?, ?, ?, ?, ?)",
            (batch_id, int(telegram_id), conversation_id, t0, status, stamp, stamp),
        )
        self._conn.commit()

    def get_attachment_batch(
        self, batch_id: str, *, telegram_id: int | None = None
    ) -> AttachmentBatch | None:
        """يجيب دفعة بالمعرّف، مع فرض **ملكية** الصف لو `telegram_id` اتحدّد.

        نطاق المالك (عزل بين المستخدمين — §5 بند 8): تمرير `telegram_id` بيخلي دفعة
        مستخدم تاني **مش مرئية**، وهو الأساس اللي A2/A3 يفرضوا بيه العزل.
        """
        if telegram_id is None:
            row = self._conn.execute(
                "SELECT * FROM attachment_batches WHERE batch_id=?", (batch_id,)
            ).fetchone()
        else:
            row = self._conn.execute(
                "SELECT * FROM attachment_batches WHERE batch_id=? AND telegram_id=?",
                (batch_id, int(telegram_id)),
            ).fetchone()
        return self._row_to_attachment_batch(row) if row else None

    def add_attachment_item(
        self,
        item_id: str,
        batch_id: str,
        staging_token: str | None = None,
        display_name: str | None = None,
        size_bytes: int | None = None,
        content_sha256: str | None = None,
        status: str = ATTACHMENT_BATCH_PENDING,
        now: str | None = None,
    ) -> None:
        """OHB2-P0-A0: يسجّل صف عنصر واحد جوه دفعة (المخطّط فقط).

        الترتيب اللي بيستخدمه A1 **row-first**: العنصر يتسجّل قبل أي كتابة bytes؛
        `staging_token` مرجع غير شفّاف لبايتات الـ staging (مش اسم ملف المستخدم).
        """
        stamp = now or datetime.now(timezone.utc).isoformat()
        self._insert_attachment_item_nocommit(
            item_id, batch_id, staging_token, display_name, size_bytes,
            content_sha256, status, stamp,
        )
        self._conn.commit()

    def _insert_attachment_item_nocommit(
        self,
        item_id: str,
        batch_id: str,
        staging_token: str | None,
        display_name: str | None,
        size_bytes: int | None,
        content_sha256: str | None,
        status: str,
        stamp: str,
    ) -> None:
        """إدراج صف عنصر **جوه معاملة المستدعي** (بدون commit). مصدر واحد للإدراج."""
        self._conn.execute(
            "INSERT INTO attachment_items"
            "(item_id, batch_id, staging_token, display_name, size_bytes, "
            "content_sha256, status, created_at, updated_at) "
            "VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                item_id,
                batch_id,
                staging_token,
                display_name,
                None if size_bytes is None else int(size_bytes),
                content_sha256,
                status,
                stamp,
                stamp,
            ),
        )

    def list_attachment_items(self, batch_id: str) -> list[AttachmentItem]:
        """عناصر دفعة واحدة بترتيب إدراج مستقر (المخطّط فقط)."""
        rows = self._conn.execute(
            "SELECT * FROM attachment_items WHERE batch_id=? ORDER BY created_at, item_id",
            (batch_id,),
        ).fetchall()
        return [self._row_to_attachment_item(r) for r in rows]

    def set_attachment_item_status(
        self, item_id: str, status: str, *, size_bytes: int | None = None,
        staging_token: str | None = None,
    ) -> bool:
        """OHB2-P0-A1/A2: يحدّث حالة عنصر (`pending` ⇒ `stored`) اختياريًا مع الحجم/التوكن.

        يرجّع True لو صف واحد اتحدّث، وFalse لو العنصر مش موجود (المستدعي **ما يعلنش
        نجاح** على False — fail closed). مش بيمسّ `t0` (مفيش تمديد للمهلة). الاستعلامات
        ثابتة (بلا بناء نص) ⇒ مفيش مخاطر حقن.
        """
        stamp = datetime.now(timezone.utc).isoformat()
        if size_bytes is not None and staging_token is not None:
            cur = self._conn.execute(
                "UPDATE attachment_items SET status=?, size_bytes=?, staging_token=?, "
                "updated_at=? WHERE item_id=?",
                (status, int(size_bytes), staging_token, stamp, item_id),
            )
        elif size_bytes is not None:
            cur = self._conn.execute(
                "UPDATE attachment_items SET status=?, size_bytes=?, updated_at=? "
                "WHERE item_id=?",
                (status, int(size_bytes), stamp, item_id),
            )
        elif staging_token is not None:
            cur = self._conn.execute(
                "UPDATE attachment_items SET status=?, staging_token=?, updated_at=? "
                "WHERE item_id=?",
                (status, staging_token, stamp, item_id),
            )
        else:
            cur = self._conn.execute(
                "UPDATE attachment_items SET status=?, updated_at=? WHERE item_id=?",
                (status, stamp, item_id),
            )
        self._conn.commit()
        return cur.rowcount == 1

    def try_mark_attachment_item_stored(
        self,
        item_id: str,
        *,
        size_bytes: int,
        staging_token: str | None = None,
        content_sha256: str | None = None,
        now: str | None = None,
    ) -> bool:
        """OHB2-LIFE-01/F2 + A4-F5: انتقال **ذرّي مشروط** للعنصر `pending ⇒ stored`.

        يمنع **الإحياء السباقي**: كتابة متأخّرة (بايتات اتنزّلت أثناء نافذة غير متزامنة
        بينما الكنس (LIFE-01) وسم الدفعة `expired` والعنصر `reaped`) ما تقدرش ترجّع العنصر
        `stored` جوّه دفعة انتهت. الشروط **داخل نفس معاملة `BEGIN IMMEDIATE`**:

        - العنصر `status = 'pending'` (مش `stored`/`reaped`/أي حالة تانية).
        - الدفعة الأب موجودة (`EXISTS`).
        - الدفعة `status = 'pending'` (مش `expired`/`delivered`/`rejected`/`failed`/
          `intent_recorded`/`uncertain`/...).
        - **A4-F5:** `now < T0 + 15د` (exact deadline = expired). الفحص مقصود أن يكون
          مستقلًّا عن الكنس: دفعة لسه `pending` بعد المهلة لا تُقبل. `now` الصريح يُحترم؛
          غيابه يعني الوقت الحقيقي UTC المقروء داخل المعاملة.

        `now=None` يستخدم الوقت الحقيقي UTC **بعد** الحصول على قفل `BEGIN IMMEDIATE`
        وقبل فحص المهلة/CAS، فلا يقدمه انتظار القفل. أي فشل في تحليل `now`/`t0` ⇒ False
        (fail closed). **ما بيلمسش `t0`** (مفيش تمديد). ترجّع True فقط لو صف واحد اتحدّث.
        """
        conn = self._conn
        conn.execute("BEGIN IMMEDIATE")
        try:
            effective_now = (
                now if now is not None else datetime.now(timezone.utc).isoformat()
            )
            row = conn.execute(
                "SELECT i.status AS item_status, b.t0 AS batch_t0 "
                "FROM attachment_items i JOIN attachment_batches b "
                "ON b.batch_id = i.batch_id WHERE i.item_id=?",
                (item_id,),
            ).fetchone()
            if row is None or row["item_status"] != ATTACHMENT_BATCH_PENDING:
                conn.rollback()
                return False
            now_dt = _parse_iso(effective_now)
            deadline = _attachment_batch_deadline(row["batch_t0"])
            if deadline is None or now_dt is None or now_dt >= deadline:
                conn.rollback()
                return False
            cur = conn.execute(
                "UPDATE attachment_items SET status=?, size_bytes=?, staging_token=?, "
                "content_sha256=?, updated_at=? WHERE item_id=? AND status=? AND EXISTS ("
                "SELECT 1 FROM attachment_batches b WHERE b.batch_id="
                "attachment_items.batch_id AND b.status=?)",
                (
                    ATTACHMENT_ITEM_STORED,
                    int(size_bytes),
                    staging_token,
                    content_sha256,
                    effective_now,
                    item_id,
                    ATTACHMENT_BATCH_PENDING,
                    ATTACHMENT_BATCH_PENDING,
                ),
            )
            if cur.rowcount == 1:
                conn.commit()
                return True
            conn.rollback()
            return False
        except Exception:
            conn.rollback()
            raise

    # ---------------------------------------------- OHB2-P0-A2: دورة حياة الدفعة
    def latest_pending_attachment_batch(
        self, telegram_id: int, conversation_id: str
    ) -> AttachmentBatch | None:
        """أحدث دفعة `pending` لمستخدم+محادثة (أو None).

        A2: بتربط الملف الجديد بالدفعة القائمة **المؤهّلة** (نفس المستخدم والمحادثة،
        لسه `pending`). ترتيب `rowid` = أحدث دفعة اتسجّلت. الدفعات المنتهية/غير الـ
        `pending` ما بترجعش (المستدعي بيقرّر الإنهاء/الدفعة الجديدة).
        """
        row = self._conn.execute(
            "SELECT * FROM attachment_batches WHERE telegram_id=? AND conversation_id=? "
            "AND status=? ORDER BY rowid DESC LIMIT 1",
            (int(telegram_id), conversation_id, ATTACHMENT_BATCH_PENDING),
        ).fetchone()
        return self._row_to_attachment_batch(row) if row else None

    def mark_attachment_batch_status(self, batch_id: str, status: str, *, now: str) -> bool:
        """يحدّث حالة دفعة (مثلاً `pending` ⇒ `expired`). True لو صف واحد اتحدّث.

        **ما بيلمسش `t0`** (مفيش تمديد/تصفير للمهلة أبدًا — I6).
        """
        cur = self._conn.execute(
            "UPDATE attachment_batches SET status=?, updated_at=? WHERE batch_id=?",
            (status, now, batch_id),
        )
        self._conn.commit()
        return cur.rowcount == 1

    def try_transition_attachment_batch_status(
        self,
        batch_id: str,
        *,
        expected_status: str,
        new_status: str,
        now: str,
    ) -> bool:
        """CAS لحالة دفعة: ينجح فقط لو الحالة الحالية = `expected_status`.

        OHB2-WP01 Stage 1: يستخدمه الإلغاء (pending → cancelled) والانتهاء
        (pending → expired). التحديث نفسه ذرّي في SQLite، و`rowcount` هو دليل الفوز.
        """
        cur = self._conn.execute(
            "UPDATE attachment_batches SET status=?, updated_at=? "
            "WHERE batch_id=? AND status=?",
            (new_status, now, batch_id, expected_status),
        )
        self._conn.commit()
        return cur.rowcount == 1

    def cancel_pending_attachment_batch(
        self,
        telegram_id: int,
        batch_id: str,
        *,
        now: str,
        update_id: int | None = None,
    ) -> str:
        """OHB2-WP01 Stage 1: إلغاء دفعة `pending` واحدة بمالكها وبمعرّف صريح.

        - الملكية جزء من شرط الـ SELECT والـ UPDATE؛ لا كشف لدفعة مالك آخر.
        - الانتقال `pending → cancelled` شرطي داخل `BEGIN IMMEDIATE` (CAS).
        - `update_id` مكرّر ⇒ `duplicate` بلا تغيير (نفس نمط clearance).
        - الحالة `cancelled` ⇒ `already_cancelled` بلا انتقال جديد.
        - أي حالة أخرى ⇒ `not_eligible` بلا تغيير.
        - لا يمسح route/user_state، ولا يحذف/ينقل ملفات أو صفوفاً أو دليل هوية.
        """
        conn = self._conn
        conn.execute("BEGIN IMMEDIATE")
        try:
            if update_id is not None and self.update_is_processed(update_id):
                conn.rollback()
                return "duplicate"
            row = conn.execute(
                "SELECT status FROM attachment_batches "
                "WHERE batch_id=? AND telegram_id=?",
                (batch_id, int(telegram_id)),
            ).fetchone()
            if row is None:
                conn.rollback()
                return "not_found"
            status = row["status"]
            if status == ATTACHMENT_BATCH_CANCELLED:
                if update_id is not None:
                    self.mark_update_outcome(
                        update_id, now, update_outcomes.EXPLICITLY_IGNORED, commit=False
                    )
                conn.commit()
                return "already_cancelled"
            if status not in ATTACHMENT_BATCH_CANCELLABLE_STATUSES:
                conn.rollback()
                return "not_eligible"
            cur = conn.execute(
                "UPDATE attachment_batches SET status=?, updated_at=? "
                "WHERE batch_id=? AND telegram_id=? AND status=?",
                (ATTACHMENT_BATCH_CANCELLED, now, batch_id, int(telegram_id), status),
            )
            if cur.rowcount != 1:
                # Lost a race between the ownership read and the CAS. Re-read once
                # to distinguish idempotent cancellation from another transition.
                current = conn.execute(
                    "SELECT status FROM attachment_batches "
                    "WHERE batch_id=? AND telegram_id=?",
                    (batch_id, int(telegram_id)),
                ).fetchone()
                if current is not None and current["status"] == ATTACHMENT_BATCH_CANCELLED:
                    if update_id is not None:
                        self.mark_update_outcome(
                            update_id, now, update_outcomes.EXPLICITLY_IGNORED, commit=False
                        )
                    conn.commit()
                    return "already_cancelled"
                conn.rollback()
                return "not_eligible"
            # OHB2-DEF001: أثر تدقيق دائم في نفس المعاملة (مين/إمتى/الحالة السابقة). النيّة
            # ودليل الهوية والبايتات بتفضل كما هي؛ `cancelled` مش قابلة للكنس.
            conn.execute(
                "INSERT INTO settings(key, value) VALUES(?, ?) "
                "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                (
                    f"{ATTACHMENT_CANCELLATION_AUDIT_KEY_PREFIX}{batch_id}",
                    f"{int(telegram_id)}|{now}|{status}->{ATTACHMENT_BATCH_CANCELLED}",
                ),
            )
            if update_id is not None:
                self.mark_update_outcome(
                    update_id, now, update_outcomes.DURABLE_COMPLETED, commit=False
                )
            conn.commit()
            return "cancelled"
        except Exception:
            conn.rollback()
            raise

    # ---------------------------------------------- OHB2-P0-A3: النية المحلية المتينة (D-27/D-29/D-30)
    def list_live_pending_attachment_batches(
        self, telegram_id: int, *, now_iso: str
    ) -> list[AttachmentBatch]:
        """كل الدفعات **الحيّة المعلّقة** للمستخدم عبر **كل** المحادثات (D-29).

        «حيّة» = `status=pending` و`T0 + 15د > now` (نفس `ATTACHMENT_BATCH_TTL`، بلا تمديد).
        الدالة دي **قراءة خام على نطاق المالك**: بترجّع كل الدفعات الحيّة عشان
        `classify_attachment_routing` يطبّق عليها نطاق المحادثات المستهدفة. **بعد
        OHB2-DEF001-FINAL**، أكثر من دفعة حيّة لا تُعدّ غموضًا على مستوى المالك؛ الغموض
        (`MULTI_LIVE`) يُحسب فقط من الدفعات الحيّة **داخل المحادثات المستهدفة**. قراءة فقط؛
        ما بتحوّلش ولا بتنهي أي دفعة (الإنهاء سلوك منفصل).
        `t0` غير صالح ⇒ الدفعة **مش حيّة** (fail-closed، نفس `batch_deadline`).
        """
        rows = self._conn.execute(
            "SELECT * FROM attachment_batches WHERE telegram_id=? AND status=? "
            "ORDER BY rowid DESC",
            (int(telegram_id), ATTACHMENT_BATCH_PENDING),
        ).fetchall()
        live: list[AttachmentBatch] = []
        for row in rows:
            batch = self._row_to_attachment_batch(row)
            deadline = _attachment_batch_deadline(batch.t0)
            if deadline is None or _parse_iso(now_iso) is None:
                continue  # ختم غير صالح ⇒ مش حيّة (fail-closed)
            if _parse_iso(now_iso) < deadline:
                live.append(batch)
        return live

    @staticmethod
    def _conversation_in_scope(conversation_id, targets: frozenset[str] | None) -> bool:
        """OHB2-DEF001-FINAL: هل دفعة محادثتها `conversation_id` ذات صلة بنصّ هدفه `targets`؟

        `targets=None` ⇒ نطاق المالك كله (من لا يعرف الهدف). `conversation_id` فارغ/غير نصّي ⇒
        ارتباط غير موثوق ⇒ `True` (fail-closed للعملية دي، من غير استنتاج محادثة).
        """
        if targets is None:
            return True
        if not isinstance(conversation_id, str) or not conversation_id.strip():
            return True
        return conversation_id in targets

    def has_expired_pending_attachment_batch(
        self,
        telegram_id: int,
        *,
        now_iso: str,
        conversation_ids: Collection[str] | None = None,
    ) -> bool:
        """هل فيه دفعة `pending` **مش حيّة** (`T0 + 15د <= now`، أو `T0` غير صالح) للمستخدم؟

        يُستخدم لكشف نصّ قد يخصّ دفعة منتهية (D-29 بند 5: لا تحويل تلقائي إلى برومت عادي).
        **fail-closed:** دفعة معلّقة بـ`t0` غير صالح **مش حيّة** (نفس `list_live_...`) ⇒ بتُحسب
        «مش حيّة» هنا كمان، عشان النصّ مايتسرّبش لمسار البرومت العادي بسبب ختم تالف.
        قراءة فقط؛ ما بتحوّلش حالة أي دفعة (الوسم `expired` سلوك A4/مسارات أخرى).
        """
        targets = None if conversation_ids is None else frozenset(conversation_ids)
        rows = [
            row
            for row in self._conn.execute(
                "SELECT t0, conversation_id FROM attachment_batches "
                "WHERE telegram_id=? AND status=?",
                (int(telegram_id), ATTACHMENT_BATCH_PENDING),
            ).fetchall()
            if self._conversation_in_scope(row["conversation_id"], targets)
        ]
        if not rows:
            return False  # مفيش دفعة معلّقة أصلًا ⇒ مفيش رفض (المسار العادي كما هو)
        now_dt = _parse_iso(now_iso)
        if now_dt is None:
            # فيه دفعة معلّقة بس «الآن» غير صالح ⇒ ما نقدرش نثبت الحيوية ⇒ فشل مغلق.
            return True
        for row in rows:
            deadline = _attachment_batch_deadline(row["t0"])
            if deadline is None or now_dt >= deadline:
                return True
        return False

    def list_unresolved_attachment_batches(self, telegram_id: int) -> list[AttachmentBatch]:
        """كل الدفعات **غير المحسومة** للمستخدم عبر **كل** المحادثات (D-32/F1-1a).

        «غير محسومة» = حالة ضمن `ATTACHMENT_BATCH_UNRESOLVED_STATUSES`
        (`intent_recorded`/`dispatching`/`uncertain`). الدالة دي **قراءة خام على نطاق
        المالك**: بترجّع كل دفعات المالك بغضّ النظر عن المحادثة، عشان يستخدمها
        `blocking_unresolved_attachment_batches`/`classify_attachment_routing` في تطبيق
        نطاق المحادثة المستهدفة. **الحجب الفعلي** (OHB2-DEF001-FINAL): دفعة ذات ارتباط
        موثوق بتحجب نصّ **محادثتها هي فقط**؛ دفعة في محادثة أخرى لنفس المالك لا تحجب نصًّا
        لمحادثة غير مرتبطة. الارتباط غير الموثوق (محادثة فارغة/دليل هوية مفقود أو متعارض)
        يفشل مغلقًا على نطاق المالك. نطاق **المالك** إلزامي (`telegram_id`) ⇒ عزل بين
        المستخدمين. قراءة فقط.
        """
        rows = self._conn.execute(
            "SELECT * FROM attachment_batches WHERE telegram_id=? AND status IN "
            "('intent_recorded','dispatching','uncertain') ORDER BY rowid DESC",
            (int(telegram_id),),
        ).fetchall()
        return [self._row_to_attachment_batch(row) for row in rows]

    def blocking_unresolved_attachment_batches(
        self,
        telegram_id: int,
        conversation_ids: Collection[str] | None = None,
    ) -> list[AttachmentBatch]:
        """الدفعات غير المحسومة التي **تحجب** نصًّا هدفه `conversation_ids` (OHB2-DEF001).

        `conversation_ids=None` ⇒ نطاق **المالك كله** (السلوك القديم، fail-closed) — لمن لا
        يعرف هدف النصّ. غير ذلك، **كل** حالات `ATTACHMENT_BATCH_UNRESOLVED_STATUSES`
        (`intent_recorded`/`dispatching`/`uncertain`) تحجب **فقط** لو محادثتها ضمن الهدف؛
        دفعة في محادثة أخرى لا تحجب نصًّا لمحادثة غير مرتبطة بها (النيّة/الإرسال محليان
        ومرتبطان بمحادثتهما، ولا يُنقلان لمحادثة تانية أبدًا).

        الحجب يبقى على نطاق المالك (fail-closed) في الحالات اللي الارتباط فيها مش قابل للإثبات:
        - `conversation_id` فارغ/غير نصّي، أو دليل هوية الرسالة (`attachment_message_identity`)
          مفقود أو يشير لمحادثة مختلفة عن الدفعة ⇒ ارتباط غير موثوق ⇒ ما نستنتجش المحادثة.
          (`dispatching`/`uncertain` بلا مُنتِج حاليًا؛ لو وُجدت بدليل هوية متطابق تُعامل
          مثل `intent_recorded`: تحجب محادثتها فقط.)

        قراءة فقط؛ لا تحوّل ولا تحذف ولا تعيد كتابة أي دفعة أو دليل هوية.
        """
        unresolved = self.list_unresolved_attachment_batches(telegram_id)
        if conversation_ids is None:
            return unresolved
        targets = frozenset(conversation_ids)
        return [
            batch
            for batch in unresolved
            if self._unresolved_batch_blocks_targets(telegram_id, batch, targets)
        ]

    def _unresolved_batch_blocks_targets(
        self, telegram_id: int, batch: AttachmentBatch, targets: frozenset[str]
    ) -> bool:
        conversation_id = batch.conversation_id
        if not isinstance(conversation_id, str) or not conversation_id.strip():
            return True
        rows = self._conn.execute(
            "SELECT DISTINCT conversation_id FROM attachment_message_identity "
            "WHERE telegram_id=? AND batch_id=?",
            (int(telegram_id), batch.batch_id),
        ).fetchall()
        if {row["conversation_id"] for row in rows} != {conversation_id}:
            return True
        return conversation_id in targets

    def list_cancelled_attachment_batches(self, telegram_id: int) -> list[AttachmentBatch]:
        """الدفعات الملغاة صراحةً للمستخدم (Stage 1) — قراءة فقط.

        `cancelled` ليست نهائية ولا قابلة للكنس/الـclearance؛ وجودها وحده لا يحجب
        البرومت العادي (Stage 1 لا يلغي إلا `pending` بلا دليل هوية رسالة).
        """
        rows = self._conn.execute(
            "SELECT * FROM attachment_batches WHERE telegram_id=? AND status=? "
            "ORDER BY rowid DESC",
            (int(telegram_id), ATTACHMENT_BATCH_CANCELLED),
        ).fetchall()
        return [self._row_to_attachment_batch(row) for row in rows]

    def has_terminal_attachment_batch(self, telegram_id: int) -> bool:
        """هل فيه أي دفعة نهائية خام (delivered/expired/rejected/failed) للمالك؟

        قراءة فقط، بلا تصنيف وبلا فحص هوية. `True` هنا **لا يعني** أن نصًّا معيّنًا
        محجوب: `classify_attachment_routing` هو الذي يطبّق نطاق المحادثة والـclearance.
        هذه الدالة لا تفحص `conversation_id` ولا `attachment_message_identity`؛ لذلك
        لا يجوز تفسير `True` كـ«ارتباط غير موثوق» أو كحجب على نطاق المالك.

        - live/terminal: `classify` يطبّق `_conversation_in_scope` على
          `attachment_batches.conversation_id`؛ blank/غير نصّي ⇒ owner-wide fail-closed.
        - unresolved: `classify` يطبّق `_unresolved_batch_blocks_targets`؛ blank/غير نصّي
          أو دليل هوية مفقود/متعارض ⇒ owner-wide fail-closed؛ وإلا فمحادثة الدفعة فقط؛
          تعارض الهوية في live/terminal لا يوسّع الحجب خارج `conversation_id`.
        - الصفوف التاريخية/التالفة: تُرصد ولا تُصحَّح هنا.

        **OHB2-WP01:** الدالة ترجّع وجود أي دفعة نهائية خام (حتى لو
        expired/rejected مُبرَّأة)؛ التصنيف هو اللي يطبّق استثناء الـclearance.
        """
        row = self._conn.execute(
            "SELECT 1 FROM attachment_batches WHERE telegram_id=? "
            "AND status IN ('delivered','expired','rejected','failed') LIMIT 1",
            (int(telegram_id),),
        ).fetchone()
        return row is not None

    def list_terminal_attachment_batches(self, telegram_id: int) -> list[AttachmentBatch]:
        """كل الدفعات النهائية للمستخدم (قراءة فقط) — للتصنيف والفحص الدقيق.

        OHB2-WP01/OD-01: وجود صفّ نهائي لا يكفي وحده للحجب؛ التصنيف يفحص هل الصفّ
        `expired`/`rejected` ومُبرَّأ صراحةً (clearance) أم لا. `delivered`/`failed`
        لا يُبرَّآن أبدًا.
        """
        rows = self._conn.execute(
            "SELECT * FROM attachment_batches WHERE telegram_id=? "
            "AND status IN ('delivered','expired','rejected','failed') "
            "ORDER BY rowid DESC",
            (int(telegram_id),),
        ).fetchall()
        return [self._row_to_attachment_batch(row) for row in rows]

    def list_attachment_batches_for_owner(self, telegram_id: int) -> list[AttachmentBatch]:
        """كل دفعات المرفقات للمستخدم (قراءة فقط، بلا نصّ النيّة) — لعرض الحالة فقط."""
        rows = self._conn.execute(
            "SELECT * FROM attachment_batches WHERE telegram_id=? ORDER BY rowid DESC",
            (int(telegram_id),),
        ).fetchall()
        return [self._row_to_attachment_batch(row) for row in rows]

    def is_attachment_terminal_cleared(self, telegram_id: int, batch_id: str) -> bool:
        """هل الدفعة النهائية دي عندها clearance صريح للمالك ده؟ (قراءة فقط)

        العلامة مخزّنة في `settings` بمفتاح خاص بالدفعة، والقيمة = `telegram_id` لمنع
        إعادة استخدام علامة مالك آخر. غياب العلامة/قيمتها غير الصالحة ⇒ False (fail-closed).
        """
        row = self._conn.execute(
            "SELECT value FROM settings WHERE key=?",
            (f"{ATTACHMENT_TERMINAL_CLEARANCE_KEY_PREFIX}{batch_id}",),
        ).fetchone()
        if row is None:
            return False
        try:
            return int(row["value"]) == int(telegram_id)
        except (TypeError, ValueError):
            return False

    def clear_attachment_terminal_batch(
        self,
        telegram_id: int,
        batch_id: str,
        *,
        now: str,
        update_id: int | None = None,
    ) -> str:
        """OHB2-WP01/OD-01 Option C: clearance صريح لدفعة واحدة فقط.

        القواعد (fail-closed):
        - الملكية إلزامية (`batch_id` + `telegram_id`).
        - فقط `expired`/`rejected` قابلتان للـclearance.
        - `delivered`/`failed`/أي حالة أخرى ⇒ `not_eligible`، بلا أي كتابة.
        - العلامة تُكتب في نفس معاملة فحص الحالة، والنتيجة الدائمة (`durable_completed`)
          تُكتب معها. لا ردّ نجاح قبل الـcommit (المستدعي يردّ بعد الإرجاع).
        - idempotent: إعادة نفس الدفعة ترجّع `already_cleared` بلا تغيير.
        - `update_id` مكرّر ⇒ `duplicate` بلا تغيير (لا يعيد العملية).
        - لا يمسّ `attachment_message_identity` ولا أي ملفات/صفوف أخرى.

        Return values: `cleared`, `already_cleared`, `not_found`, `not_eligible`, `duplicate`.
        """
        conn = self._conn
        conn.execute("BEGIN IMMEDIATE")
        try:
            if update_id is not None and self.update_is_processed(update_id):
                conn.rollback()
                return "duplicate"
            row = conn.execute(
                "SELECT status FROM attachment_batches "
                "WHERE batch_id=? AND telegram_id=?",
                (batch_id, int(telegram_id)),
            ).fetchone()
            if row is None:
                conn.rollback()
                return "not_found"
            status = row["status"]
            if status not in ATTACHMENT_BATCH_CLEARABLE_STATUSES:
                conn.rollback()
                return "not_eligible"
            key = f"{ATTACHMENT_TERMINAL_CLEARANCE_KEY_PREFIX}{batch_id}"
            existing = conn.execute(
                "SELECT value FROM settings WHERE key=?", (key,)
            ).fetchone()
            if existing is not None and str(existing["value"]) == str(int(telegram_id)):
                if update_id is not None:
                    self.mark_update_outcome(
                        update_id, now, update_outcomes.EXPLICITLY_IGNORED, commit=False
                    )
                conn.commit()
                return "already_cleared"
            conn.execute(
                "INSERT INTO settings(key, value) VALUES(?, ?) "
                "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                (key, str(int(telegram_id))),
            )
            if update_id is not None:
                self.mark_update_outcome(
                    update_id, now, update_outcomes.DURABLE_COMPLETED, commit=False
                )
            conn.commit()
            return "cleared"
        except Exception:
            conn.rollback()
            raise

    def has_unknown_attachment_batch_status(self, telegram_id: int) -> bool:
        """هل فيه صفّ دفعة للمستخدم بحالة **خارج** `ATTACHMENT_BATCH_STATUSES` (أو NULL)؟

        F2 (fail-closed): الحالة المجهولة/التالفة **ممنوع** تُصنَّف `NONE` (اللي كان بيسمح
        بالسقوط الصامت لمسار البرومت/`outbox`). المقارنة في **بايثون** ضد
        `ATTACHMENT_BATCH_STATUSES` نفسها (مصدر واحد، بلا SQL مُركَّب) ⇒ مفيش انحراف، و`None`
        (لو حصل) بيُرفض ضمنًا لأنه مش عضو في المجموعة. عدد الدفعات لكل مستخدم صغير. نطاق
        **المالك** إلزامي. قراءة فقط.
        """
        rows = self._conn.execute(
            "SELECT DISTINCT status FROM attachment_batches WHERE telegram_id=?",
            (int(telegram_id),),
        ).fetchall()
        return any(row["status"] not in ATTACHMENT_BATCH_STATUSES for row in rows)

    # ---------------------------------------------- OHB2-P0-A4: كنس/انتهاء (قراءة + CAS)
    def list_expired_pending_attachment_batches(self, *, now_iso: str) -> list[AttachmentBatch]:
        """كل الدفعات `pending` اللي **فاتت مهلتها** (`T0 + 15د <= now`) عبر **كل** المستخدمين.

        مدخل كنس A4 (قراءة فقط). المهلة تُحسب من `t0` الأصلي **الثابت** (مفيش تمديد/تصفير —
        I4/I6). **fail-closed:** `t0` غير صالح أو «الآن» غير صالح ⇒ تُعتبر **منتهية** (نفس
        دلالة `list_live_pending_attachment_batches`/`has_expired_pending_attachment_batch`)
        عشان ما تفضلش دفعة بلا مهلة قابلة للحساب معلّقة للأبد.
        """
        rows = self._conn.execute(
            "SELECT * FROM attachment_batches WHERE status=? ORDER BY rowid",
            (ATTACHMENT_BATCH_PENDING,),
        ).fetchall()
        now_dt = _parse_iso(now_iso)
        expired: list[AttachmentBatch] = []
        for row in rows:
            batch = self._row_to_attachment_batch(row)
            deadline = _attachment_batch_deadline(batch.t0)
            if deadline is None or now_dt is None or now_dt >= deadline:
                expired.append(batch)
        return expired

    def list_attachment_batches_by_status(self, status: str) -> list[AttachmentBatch]:
        """كل الدفعات بحالة معيّنة عبر كل المستخدمين (قراءة فقط) — مدخل كنس A4 للنهائيات."""
        rows = self._conn.execute(
            "SELECT * FROM attachment_batches WHERE status=? ORDER BY rowid",
            (status,),
        ).fetchall()
        return [self._row_to_attachment_batch(r) for r in rows]

    def list_all_attachment_batches(self) -> list[AttachmentBatch]:
        """كل الدفعات (قراءة فقط) — لكشف الدلاء اليتيمة/العناصر بلا دفعة في A4."""
        rows = self._conn.execute(
            "SELECT * FROM attachment_batches ORDER BY rowid"
        ).fetchall()
        return [self._row_to_attachment_batch(r) for r in rows]

    def list_attachment_items_by_status(self, status: str) -> list[AttachmentItem]:
        """كل العناصر بحالة معيّنة (قراءة فقط) — لكشف/رصد كنس A4."""
        rows = self._conn.execute(
            "SELECT * FROM attachment_items WHERE status=? ORDER BY created_at, item_id",
            (status,),
        ).fetchall()
        return [self._row_to_attachment_item(r) for r in rows]

    def list_all_attachment_items(self) -> list[AttachmentItem]:
        """كل العناصر (قراءة فقط) — لبناء مجموعة التوكنات المرتبطة في A4 (تمييز اليتيم)."""
        rows = self._conn.execute(
            "SELECT * FROM attachment_items ORDER BY created_at, item_id"
        ).fetchall()
        return [self._row_to_attachment_item(r) for r in rows]

    def mark_attachment_item_reaped(self, item_id: str) -> bool:
        """OHB2-P0-A4/D-35: CAS العنصر من `pending`/`stored` ⇒ `reaped` (معاملة واحدة).

        يُنادى **فقط بعد** قرار نهائي/انتهاء مؤكَّد للدفعة (تسلسل DB-أولًا قبل حذف البايتات).
        True لو صف واحد اتحدّث. ما بيمسّش `attachment_message_identity` (دليل الهوية مستقل —
        D-35). عنصر مش موجود أو مش في الحالة المؤهّلة ⇒ False (المستدعي مايعلنش نجاح).

        **OHB2-WP01 N2:** الدفعة الأب لازم تكون في
        `ATTACHMENT_BATCH_REAPABLE_STATUSES` (delivered/expired/rejected/failed). أي حالة
        أخرى — بما فيها pending/intent_recorded/dispatching/uncertain/cancelled/unknown/NULL —
        تُرفض. العنصر اليتيم (بلا صف دفعة أب) يبقى مؤهّلاً لمسار الكنس اليتيم القائم.
        الشرط داخل نفس `UPDATE` ⇒ لا نافذة قراءة-ثم-كتابة بين فحص الأب وتغيير العنصر.
        """
        stamp = datetime.now(timezone.utc).isoformat()
        reapable = tuple(sorted(ATTACHMENT_BATCH_REAPABLE_STATUSES))
        cur = self._conn.execute(
            "UPDATE attachment_items SET status=?, updated_at=? "
            "WHERE item_id=? AND status IN (?, ?) "
            "AND (NOT EXISTS (SELECT 1 FROM attachment_batches b "
            "WHERE b.batch_id=attachment_items.batch_id) "
            "OR EXISTS (SELECT 1 FROM attachment_batches b "
            "WHERE b.batch_id=attachment_items.batch_id "
            "AND b.status IN (?, ?, ?, ?)))",
            (
                ATTACHMENT_ITEM_REAPED,
                stamp,
                item_id,
                ATTACHMENT_BATCH_PENDING,
                ATTACHMENT_ITEM_STORED,
                *reapable,
            ),
        )
        self._conn.commit()
        return cur.rowcount == 1

    def count_attachment_batches(self) -> int:
        row = self._conn.execute("SELECT COUNT(*) AS n FROM attachment_batches").fetchone()
        return int(row["n"]) if row else 0

    def count_attachment_items(self) -> int:
        row = self._conn.execute("SELECT COUNT(*) AS n FROM attachment_items").fetchone()
        return int(row["n"]) if row else 0

    def classify_attachment_routing(
        self,
        telegram_id: int,
        *,
        now_iso: str,
        chat_id: int | None = None,
        message_id: int | None = None,
        target_conversation_ids: Collection[str] | None = None,
    ) -> AttachmentRouting:
        """تصنيف **صريح** لحالة المرفقات عند حدّ توجيه النصّ (A3 — D-32/F1-1a/F1-1b).

        **مصدر قرار واحد** يمنع الشروط المتفرّقة المتضاربة بين القاعدة والمعالج والاختبارات.
        نطاق كل الاستعلامات **بالمالك** (`telegram_id`) ⇒ عزل بين المستخدمين. الترتيب:

        1. **حالات غير محسومة** (`intent_recorded`/`dispatching`/`uncertain`) ⇒ `UNRESOLVED`
           (تحجب). **OHB2-DEF001-FINAL:** لو `target_conversation_ids` معطاة، **كل** حالة
           غير محسومة ذات ارتباط موثوق بمحادثتها تحجب **فقط** النصّ الموجَّه لمحادثتها
           (انظر `blocking_unresolved_attachment_batches`)؛ `None` ⇒ نطاق المالك كله.
           الارتباط غير الموثوق (محادثة فارغة/دليل هوية مفقود أو متعارض) يفشل مغلقًا على
           نطاق المالك.
        **OHB2-DEF001-FINAL (يستبدل نطاق المالك في D-29/D-32/D-34-N2):** البنود 2–5
        بتتقيّد بالمحادثات الهدف (`target_conversation_ids`) باستخدام
        `attachment_batches.conversation_id` فقط. **الحالات غير المحسومة (البند 1)**
        هي الوحيدة التي تفحص تعارض/غياب صفوف `attachment_message_identity` مقابل
        `conversation_id`: غياب/تعارض الدليل فيها يفشل مغلقًا على نطاق المالك.
        الحالات live/terminal **لا** تفحص تعارض الهوية: `conversation_id` الفارغ/غير
        النصّي يفشل مغلقًا على نطاق المالك، لكن تعارض صفوف الهوية مع `conversation_id`
        لا يوسّع الحجب خارج `conversation_id` (سلوك مقصود بموجب تعديل DEF-001؛ راجع
        `_conversation_in_scope`). دليل هوية الرسالة الواردة نفسه
        (`message_identity_batch_id`) يفوز دائمًا (`TERMINAL_ASSOCIATED`) بغض النظر
        عن المحادثة.
        2. **أكثر من دفعة `pending` حيّة** ⇒ `MULTI_LIVE` (غموض ⇒ فشل مغلق).
        3. **دفعة `pending` حيّة واحدة** ⇒ `LIVE` (مسار النصّ المصاحب؛ يبقى ربط route/الملكية
           والتحقّق النهائي للمعالج).
        4. **لا حيّة** لكن فيه دفعة `pending` **منتهية** ⇒ `EXPIRED_PENDING` (لا إحياء/لا تحويل).
        5. **لا حيّة ولا منتهية** لكن فيه دفعة **نهائية** ⇒ `TERMINAL_ASSOCIATED` لو دليل
           الهوية يُثبت الارتباط، أو `TERMINAL_UNPROVEN` بلا دليل. كلاهما يحجب (D-34).
           **استثناء WP-01/OD-01 Option C:** دفعة `expired`/`rejected` عليها clearance صريح
           للمالك تُستثنى من الحجب؛ `delivered`/`failed` لا تُستثنى أبدًا، و`TERMINAL_ASSOCIATED`
           يظل يفوز حتى لو الدفعة مُبرَّأة. العضو `TERMINAL` محفوظ للتوافق فقط.
        6. غير ذلك ⇒ `NONE` (مسار البرومت العادي كما هو).

        **F2 (fail-closed):** لو وُجد أي صفّ بحالة **خارج** `ATTACHMENT_BATCH_STATUSES`
        (أو NULL) ⇒ يرفع `AttachmentBatchIntegrityError` **قبل** أي تصنيف آخر. الحالة المجهولة
        ما بتتحوّلش أبدًا لـ`NONE` (منع السقوط الصامت لمسار البرومت/`outbox`).

        **fail-closed:** استعلام فرعي يفشل (قاعدة معطوبة) ⇒ يرفع الاستثناء للمستدعي (اللي
        بيسجّل فشلًا غير مؤهّل ويوقف). «الآن» غير صالح ⇒ الدفعة مش حيّة (نفس `list_live_...`).

        **D-34 (تعريف `NONE` الصريح — P-1):** `NONE` يُعاد **فقط** بعد تصنيف **ناجح ومكتمل
        ومقيَّد بالمالك** يُثبت أنّه **لا توجد أي حالة دفعة ذات صلة** تربط الرسالة الواردة بدفعة
        قائمة. `NONE` **لا يُعاد أبدًا** عند: وجود دفعة نهائية غير مُبرَّأة في المحادثات
        المستهدفة (`TERMINAL_*`؛ أو على نطاق المالك لو `target_conversation_ids=None`)؛
        دفعة نهائية بلا دليل هوية؛ دفعة نهائية تاريخية غير مُثبَتة؛ دفعات
        متعدّدة تجعل الإسناد غامضًا (`MULTI_LIVE`)؛ فشل الاستعلام/نتائج ناقصة/سجلات تالفة
        (يرفع استثناء). **WP-01/OD-01:** clearance صريح لدفعة `expired`/`rejected` هو الاستثناء
        الوحيد؛ `delivered`/`failed` لا تُبرَّآن، و`TERMINAL_ASSOCIATED` يظل fail-closed.
        """
        # F2: فحص سلامة الحالات **أولًا** (fail-closed) — حالة مجهولة ⇒ رفض مغلق صريح.
        if self.has_unknown_attachment_batch_status(telegram_id):
            raise AttachmentBatchIntegrityError(
                "attachment batch with unknown/unsupported status for owner"
            )
        unresolved = self.blocking_unresolved_attachment_batches(
            telegram_id, target_conversation_ids
        )
        if unresolved:
            return AttachmentRouting(
                AttachmentRoutingState.UNRESOLVED,
                unresolved_batches=tuple(unresolved),
            )
        # OHB2-DEF001-FINAL: دليل هوية الرسالة الواردة نفسها = ارتباط قاطع بدفعة قائمة (نيّة
        # مسجّلة، حتى لو اتلغت لاحقًا) ⇒ فشل مغلق، ما تتحولش لبرومت عادي أبدًا.
        identity = (
            normalize_message_identity(telegram_id, chat_id, message_id)
            if chat_id is not None and message_id is not None
            else None
        )
        if identity is not None and self.message_identity_batch_id(*identity) is not None:
            return AttachmentRouting(AttachmentRoutingState.TERMINAL_ASSOCIATED)
        targets = None if target_conversation_ids is None else frozenset(target_conversation_ids)
        live = [
            batch
            for batch in self.list_live_pending_attachment_batches(
                telegram_id, now_iso=now_iso
            )
            if self._conversation_in_scope(batch.conversation_id, targets)
        ]
        if len(live) > 1:
            return AttachmentRouting(
                AttachmentRoutingState.MULTI_LIVE, live_batches=tuple(live)
            )
        if len(live) == 1:
            return AttachmentRouting(
                AttachmentRoutingState.LIVE, live_batches=(live[0],)
            )
        if self.has_expired_pending_attachment_batch(
            telegram_id, now_iso=now_iso, conversation_ids=targets
        ):
            return AttachmentRouting(AttachmentRoutingState.EXPIRED_PENDING)
        terminal_batches = [
            batch
            for batch in self.list_terminal_attachment_batches(telegram_id)
            if self._conversation_in_scope(batch.conversation_id, targets)
        ]
        if terminal_batches:
            # OHB2-P0-A3/D-34 + OHB2-DEF001-FINAL: دفعة نهائية في المحادثات المستهدفة
            # ⇒ **فشل مغلق**، إلا في
            # OHB2-WP01/OD-01 Option C: دفعة `expired`/`rejected` عليها clearance صريح
            # للمالك. `delivered`/`failed` لا تُبرَّأ أبدًا. `TERMINAL_ASSOCIATED` يفوز
            # دائمًا حتى لو الدفعة مُبرَّأة، لأن دليل الهوية نفسه يمنع السقوط لمسار البرومت.
            uncleared = [
                batch
                for batch in terminal_batches
                if not (
                    batch.status in ATTACHMENT_BATCH_CLEARABLE_STATUSES
                    and self.is_attachment_terminal_cleared(telegram_id, batch.batch_id)
                )
            ]
            if uncleared:
                return AttachmentRouting(AttachmentRoutingState.TERMINAL_UNPROVEN)
            # All terminal batches are explicitly cleared expired/rejected batches.
            if self.list_cancelled_attachment_batches(telegram_id):
                return AttachmentRouting(AttachmentRoutingState.CANCELLED)
            return AttachmentRouting(AttachmentRoutingState.NONE)
        if self.list_cancelled_attachment_batches(telegram_id):
            return AttachmentRouting(AttachmentRoutingState.CANCELLED)
        return AttachmentRouting(AttachmentRoutingState.NONE)

    def _attachment_blocking_selection_kind_nocommit(
        self, conn, telegram_id: int
    ) -> str | None:
        """R-01: نوع اختيار شات جديد/بحث معلّق، للفحص داخل معاملة القبول.

        لا يعتمد على `last_accessed`؛ الاختيار المعلّق نفسه هو الحاجز. الحالة المنتهية
        تفضل حاجزة هنا كمان (fail-closed)؛ المعالج بيوضّح للمستخدم إن المهلة انتهت.
        """
        row = conn.execute(
            "SELECT awaiting_kind FROM user_state WHERE telegram_id=?",
            (int(telegram_id),),
        ).fetchone()
        if row is None or row["awaiting_kind"] not in ATTACHMENT_BLOCKING_SELECTION_KINDS:
            return None
        return row["awaiting_kind"]

    def record_attachment_intent(
        self,
        batch_id: str,
        *,
        telegram_id: int,
        conversation_id: str,
        intent_text: str,
        now: str,
        update_id: int | None,
        chat_id: int | None = None,
        message_id: int | None = None,
    ) -> str | None:
        """OHB2-P0-A3/D-27: يكتب النصّ + الانتقال إلى `intent_recorded` + نتيجة التحديث ذرّيًّا.

        **معاملة واحدة** (`BEGIN IMMEDIATE`): إما الاتنين يتحفظوا أو ولا واحد. **بتعيد التحقّق
        جوّه المعاملة** من الملكية (`telegram_id`) والمحادثة بالضبط (`conversation_id`) والحالة
        (`pending`) والمهلة (`T0 + 15د > now`) — **مش** بتعتمد على قراءة سابقة (منع سباق
        الانتهاء/تغيير الملكية/الحالة). الشرط `status=pending` في الـ`UPDATE` هو حاجز الـCAS
        ضدّ **تسجيلين متزامنين** لنفس الدفعة: الثاني `rowcount=0` ⇒ `None`.

        ترجّع `batch_id` عند النجاح، أو `None` لما الدفعة **مش مؤهّلة** (مش موجودة/مش ملك
        المستخدم/محادثة مختلفة/مش `pending`/منتهية/سباق حالة). النصّ يُخزَّن **كما هو**
        (التطبيع/التحقّق مسؤولية المستدعي — `bot.attachment_text`).

        **مفيش إرسال بعيد ولا صفّ `outbox`** — نيّة محلية فقط (D-27). **مفيش ادّعاء
        exactly-once**؛ التحديث المكرّر (`update_id` مسجّل) بيتسجّل `duplicate_completed`
        ويترجّع `None` بلا أي كتابة (نفس نمط A2).
        """
        conn = self._conn
        conn.execute("BEGIN IMMEDIATE")
        try:
            if update_id is not None and self.update_is_processed(update_id):
                self._mark_processed_nocommit(
                    update_id, now, update_outcomes.DUPLICATE_COMPLETED
                )
                conn.commit()
                return None
            selection_kind = self._attachment_blocking_selection_kind_nocommit(
                conn, telegram_id
            )
            if selection_kind is not None:
                conn.rollback()
                raise AttachmentSelectionPending(selection_kind)
            row = conn.execute(
                "SELECT * FROM attachment_batches WHERE batch_id=?", (batch_id,)
            ).fetchone()
            if row is None:
                conn.rollback()
                return None
            batch = self._row_to_attachment_batch(row)
            now_dt = _parse_iso(now)
            deadline = _attachment_batch_deadline(batch.t0)
            eligible = (
                batch.telegram_id == int(telegram_id)
                and batch.conversation_id == conversation_id
                and batch.status == ATTACHMENT_BATCH_PENDING
                and now_dt is not None
                and deadline is not None
                and now_dt < deadline
            )
            if not eligible:
                conn.rollback()
                return None
            cur = conn.execute(
                "UPDATE attachment_batches SET status=?, intent_text=?, updated_at=? "
                "WHERE batch_id=? AND status=?",
                (ATTACHMENT_BATCH_INTENT_RECORDED, intent_text, now, batch_id,
                 ATTACHMENT_BATCH_PENDING),
            )
            if cur.rowcount != 1:
                conn.rollback()
                return None
            # OHB2-P0-A3/D-33/D-35: دليل الهوية يُكتب **داخل نفس المعاملة** (ذرّي مع النيّة).
            # الهوية غير صالحة (غياب/سوء شكل) ⇒ **فشل مغلق**: نتراجع بلا نيّة (المعالج يسجّل
            # فشلًا غير مؤهّل) — لا نكتب نيّة بلا دليل هوية. قيد الـPK يمنع إعادة الربط؛ تعارض
            # ⇒ `IntegrityError` ⇒ rollback (fail-closed).
            identity = (
                normalize_message_identity(telegram_id, chat_id, message_id)
                if chat_id is not None and message_id is not None
                else None
            )
            if identity is None:
                conn.rollback()
                return None
            conn.execute(
                "INSERT INTO attachment_message_identity "
                "(telegram_id, chat_id, message_id, batch_id, conversation_id, created_at) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (identity[0], identity[1], identity[2], batch_id, conversation_id, now),
            )
            self._mark_processed_nocommit(
                update_id, now, update_outcomes.DURABLE_INTENT_RECORDED
            )
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        return batch_id

    def message_identity_batch_id(
        self, telegram_id: int, chat_id: int, message_id: int
    ) -> str | None:
        """OHB2-P0-A3/D-33: دفعة مرتبطة بهوية رسالة، أو `None` لو مفيش دليل هوية.

        قراءة فقط. **`None` تعني «لا دليل» لا «رسالة جديدة»** (D-34 بند 6): المعالج يعاملها
        كـ`TERMINAL_UNPROVEN` (فشل مغلق) عند وجود دفعة نهائية، لا كبرومت عادي.
        """
        row = self._conn.execute(
            "SELECT batch_id FROM attachment_message_identity "
            "WHERE telegram_id=? AND chat_id=? AND message_id=?",
            (int(telegram_id), int(chat_id), int(message_id)),
        ).fetchone()
        return row["batch_id"] if row is not None else None

    def count_message_identities(self) -> int:
        """عدد صفوف دليل هوية الرسالة (للاختبارات/المراقبة)."""
        return int(
            self._conn.execute(
                "SELECT COUNT(*) FROM attachment_message_identity"
            ).fetchone()[0]
        )

    def record_rejected_ineligible(
        self, *, now: str, update_id: int | None, reason: str | None = None
    ) -> bool:
        """OHB2-P0-A3/D-30: نتيجة رفض نهائية متينة `rejected_ineligible` (مؤهّلة للإقرار).

        قرار **دائم** مسجَّل في `processed_updates.outcome` (معاملة واحدة) ⇒ حدّ الإقرار يقدر
        يتقدّم (مفيش إعادة معالجة لاحقة). **مفيش** كتابة دفعة/`outbox`/إرسال. ترجّع True لو
        اتحفظت، أو False لو مفيش `update_id` صالح (fail-closed: مفيش نتيجة ⇒ غير مؤهّل).

        **حدّ مهم:** ده للحالات **النهائية المؤهّلة** (نصّ غير مؤهّل/غموض/دفعة منتهية). الأعطال
        **التقنية** (فشل قاعدة/تفويض/نتيجة غامضة) **ما بتمرّش** من هنا — بتتسجّل `failed_*`/
        `partial_or_unknown` (غير مؤهّلة) عبر `record_update_failure` (D-30/D-09-R2 fail-closed).
        """
        if update_id is None:
            return False
        conn = self._conn
        conn.execute("BEGIN IMMEDIATE")
        try:
            self.mark_update_outcome(
                update_id, now, update_outcomes.REJECTED_INELIGIBLE,
                reason=reason, commit=False,
            )
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        return True

    def get_attachment_item(
        self, item_id: str, *, batch_id: str | None = None
    ) -> AttachmentItem | None:
        """عنصر بالمعرّف، مع فرض **انتماء الدفعة** لو `batch_id` اتحدّد.

        A1-REV-F3/عزل: تمرير `batch_id` بيمنع تحديث/قراءة عنصر دفعة تانية.
        """
        if batch_id is None:
            row = self._conn.execute(
                "SELECT * FROM attachment_items WHERE item_id=?", (item_id,)
            ).fetchone()
        else:
            row = self._conn.execute(
                "SELECT * FROM attachment_items WHERE item_id=? AND batch_id=?",
                (item_id, batch_id),
            ).fetchone()
        return self._row_to_attachment_item(row) if row else None

    def accept_attachment_item(
        self,
        batch: AttachmentBatch,
        *,
        item_id: str,
        display_name: str | None,
        now: str,
        update_id: int | None = None,
        staging_token: str | None = None,
    ) -> str | None:
        """OHB2-P0-A2: كتابة **النية الدائمة** للقبول + نتيجة التحديث **في معاملة واحدة**.

        بيسجّل صف عنصر `pending` (مرجع العنصر اللي A1 هيكتب بايتاته بعدين — row-first)
        ونتيجة التحديث `durable_intent_recorded` **ذرّيًا**: إما الاتنين يتحفظوا أو ولا
        واحد. ده اللي بيمنع «نجاح كاذب» (قبول من غير دليل دائم) أو «حجب الحدّ للأبد»
        (دليل بلا نتيجة). **مفيش ادّعاء exactly-once**: `update_id` مكرّر (نفس الدفعة أو
        دفعة جديدة) بيتسجّل بـ `duplicate_completed` (دليل دائم، بلا ازدواج).

        **شرط مسبق:** المستدعي (A2) عمل التصنيف، لكن التصنيف **مش دليل** على أن الدفعة
        ما زالت حيّة. داخل `BEGIN IMMEDIATE` نعيد قراءة الدفعة ونتحقّق من الملكية والمحادثة
        والحالة و`now < T0 + 15د` (A4-F5). هذا يمنع إدخال عنصر في دفعة انتهت بين التصنيف
        والقبول حتى لو الكنس لم يعمل بعد. `now` غير صالح أو `t0` غير صالح ⇒ رفض مغلق.

        بترجّع معرّف الدفعة الفعلي اللي العنصر اتسجّل فيه (للـ evidence)، أو **`None`**
        لما التحديث يكون **مكرّرًا** (`update_id` مسجّل قبل كده) ⇒ مفيش عنصر جديد
        اتكتب (F-4). المستدعي **ما يصنعش** معرّف عنصر ولا يفترض قبولًا جديدًا. عند خسارة
        سباق المهلة/الحالة يرفع `AttachmentBatchStateChanged` (فالخدمة ترجع
        `REJECTED_BATCH` بلا عنصر/بايتات).
        """
        conn = self._conn
        conn.execute("BEGIN IMMEDIATE")
        try:
            if update_id is not None and self.update_is_processed(update_id):
                self._mark_processed_nocommit(
                    update_id, now, update_outcomes.DUPLICATE_COMPLETED
                )
                conn.commit()
                return None
            selection_kind = self._attachment_blocking_selection_kind_nocommit(
                conn, batch.telegram_id
            )
            if selection_kind is not None:
                conn.rollback()
                raise AttachmentSelectionPending(selection_kind)
            # OHB2-WP01 Stage 1 + A4-F5: the batch may have been cancelled/expired/
            # intent-recorded after classification. Re-check ownership, conversation,
            # status, and the fixed deadline atomically before the INSERT.
            row = conn.execute(
                "SELECT * FROM attachment_batches WHERE batch_id=?", (batch.batch_id,)
            ).fetchone()
            if row is None:
                conn.rollback()
                raise AttachmentBatchStateChanged(
                    "attachment batch is no longer pending"
                )
            current = self._row_to_attachment_batch(row)
            now_dt = _parse_iso(now)
            deadline = _attachment_batch_deadline(current.t0)
            if (
                current.telegram_id != int(batch.telegram_id)
                or current.conversation_id != batch.conversation_id
                or current.status != ATTACHMENT_BATCH_PENDING
                or now_dt is None
                or deadline is None
                or now_dt >= deadline
            ):
                conn.rollback()
                raise AttachmentBatchStateChanged(
                    "attachment batch is expired or no longer pending"
                )
            cur = conn.execute(
                "INSERT INTO attachment_items"
                "(item_id, batch_id, staging_token, display_name, size_bytes, "
                "content_sha256, status, created_at, updated_at) "
                "SELECT ?, ?, ?, ?, ?, ?, ?, ?, ? "
                "WHERE EXISTS (SELECT 1 FROM attachment_batches b "
                "WHERE b.batch_id=? AND b.telegram_id=? AND b.conversation_id=? "
                "AND b.status=?)",
                (
                    item_id,
                    batch.batch_id,
                    staging_token,
                    display_name,
                    None,
                    None,
                    ATTACHMENT_BATCH_PENDING,
                    now,
                    now,
                    batch.batch_id,
                    int(batch.telegram_id),
                    batch.conversation_id,
                    ATTACHMENT_BATCH_PENDING,
                ),
            )
            if cur.rowcount != 1:
                conn.rollback()
                raise AttachmentBatchStateChanged(
                    "attachment batch is no longer pending"
                )
            self._mark_processed_nocommit(
                update_id, now, update_outcomes.DURABLE_INTENT_RECORDED
            )
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        return batch.batch_id

    def accept_attachment_item_into_new_batch(
        self,
        *,
        telegram_id: int,
        conversation_id: str,
        batch_id: str,
        item_id: str,
        t0: str,
        display_name: str | None,
        now: str,
        update_id: int | None = None,
        staging_token: str | None = None,
    ) -> str | None:
        """OHB2-P0-A2: إنشاء دفعة جديدة + عنصرها + نتيجة التحديث **في معاملة واحدة**.

        دفعة جديدة بتتولّد لما مفيش دفعة `pending` مؤهّلة (أول ملف، أو بعد انتهاء دفعة
        سابقة). `T0 = t0` **يتحطّ مرة واحدة** عند أول ملف (عمره ما بيتمدّد — I6).

        بترجّع معرّف الدفعة الجديدة، أو **`None`** لما التحديث يكون **مكرّرًا**
        (`update_id` مسجّل قبل كده) ⇒ **مافيش** دفعة ولا عنصر جديد اتعملوا (F-4).
        """
        conn = self._conn
        conn.execute("BEGIN IMMEDIATE")
        try:
            if update_id is not None and self.update_is_processed(update_id):
                self._mark_processed_nocommit(
                    update_id, now, update_outcomes.DUPLICATE_COMPLETED
                )
                conn.commit()
                return None
            selection_kind = self._attachment_blocking_selection_kind_nocommit(
                conn, telegram_id
            )
            if selection_kind is not None:
                conn.rollback()
                raise AttachmentSelectionPending(selection_kind)
            conn.execute(
                "INSERT INTO attachment_batches"
                "(batch_id, telegram_id, conversation_id, t0, status, created_at, updated_at) "
                "VALUES(?, ?, ?, ?, ?, ?, ?)",
                (
                    batch_id, int(telegram_id), conversation_id, t0,
                    ATTACHMENT_BATCH_PENDING, now, now,
                ),
            )
            self._insert_attachment_item_nocommit(
                item_id, batch_id, staging_token, display_name, None, None,
                ATTACHMENT_BATCH_PENDING, now,
            )
            self._mark_processed_nocommit(
                update_id, now, update_outcomes.DURABLE_INTENT_RECORDED
            )
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        return batch_id

    @staticmethod
    def _row_to_attachment_batch(row: sqlite3.Row) -> AttachmentBatch:
        return AttachmentBatch(
            batch_id=row["batch_id"],
            telegram_id=row["telegram_id"],
            conversation_id=row["conversation_id"],
            t0=row["t0"],
            status=row["status"],
            created_at=row["created_at"],
            updated_at=row["updated_at"],
            intent_text=row["intent_text"],
        )

    @staticmethod
    def _row_to_attachment_item(row: sqlite3.Row) -> AttachmentItem:
        return AttachmentItem(
            item_id=row["item_id"],
            batch_id=row["batch_id"],
            staging_token=row["staging_token"],
            display_name=row["display_name"],
            size_bytes=row["size_bytes"],
            content_sha256=row["content_sha256"],
            status=row["status"],
            created_at=row["created_at"],
            updated_at=row["updated_at"],
        )

    # ------------------------------------------- deletion tombstone (OHB2-C7)
    def is_deleted(self, conversation_id: str) -> bool:
        """هل الشات عليه شاهد حذف دائم؟ (بيستخدمه كل مسار إعادة إنشاء/إحياء)."""
        row = self._conn.execute(
            "SELECT 1 FROM deleted_conversations WHERE conversation_id=?",
            (conversation_id,),
        ).fetchone()
        return row is not None

    def is_deleted_with_retry(self, conversation_id: str) -> bool:
        """قراءة شاهد الحذف مع إعادة محاولة **محدودة** للفشل العابر بس (OHB2-SW03).

        سياسة واحدة لكل المسارات: محاولة أولى + حتى 3 إعادات بمُدد
        `DEDUPE_RETRY_DELAYS` (0.25/0.5/1.0ث) **للفشل العابر** (SQLite BUSY/LOCKED) بس.
        الفشل الدائم يُرفع فورًا بلا إعادة، وبعد استنفاد الميزانية بنرفع **الاستثناء الأصلي**.
        ممنوع نرجّع `False` (أو أي نتيجة تشبه النجاح) عند فشل القراءة — القراءة الناجحة بس
        هي اللي بتحدّد «متشاهد» من «مش متشاهد» (مفيش فشل يُلبَس لبوس الفراغ).
        """
        attempt = 0
        while True:
            try:
                return self.is_deleted(conversation_id)
            except Exception as exc:  # noqa: BLE001 — التصنيف بيقرّر: عابر يُعاد، دائم يُرفع
                if not is_transient_sqlite_error(exc) or attempt >= len(DEDUPE_RETRY_DELAYS):
                    raise
                delay = DEDUPE_RETRY_DELAYS[attempt]
                attempt += 1
                log.warning(
                    "فحص شاهد الحذف (%s): فشل SQLite عابر (%s) — إعادة محاولة %d/%d بعد %.2fث",
                    conversation_id, type(exc).__name__, attempt, len(DEDUPE_RETRY_DELAYS), delay,
                )
                time.sleep(delay)

    def deleted_conversation_ids(self) -> frozenset[str]:
        """معرّفات الشاتات اللي عليها شاهد حذف — **قراءة واحدة** بميزانية إعادة واحدة.

        OHB2-F03: المسار القديم كان بيفحص كل شات لوحده (`is_deleted_with_retry`)، فميزانية
        الانتظار (0.25+0.5+1.0ث) كانت بتتحسب **لكل شات** على خيط الحلقة ⇒ تجميد يطول
        بعدد الشاتات. هنا الميزانية بتتصرف **مرة واحدة** لكل طلب، والفلترة بعدها في الذاكرة.

        نفس سياسة `is_deleted_with_retry`: العابر (BUSY/LOCKED) بس بيتعاد، والدائم أو
        استنفاد الميزانية بيرفع **الاستثناء الأصلي** — فشل القاعدة **مايتحوّلش** لمجموعة
        فاضية (الفراغ الحقيقي بس هو اللي بيرجّع مجموعة فاضية).
        """
        attempt = 0
        while True:
            try:
                rows = self._conn.execute(
                    "SELECT conversation_id FROM deleted_conversations"
                ).fetchall()
                return frozenset(r["conversation_id"] for r in rows)
            except Exception as exc:  # noqa: BLE001 — التصنيف بيقرّر: عابر يُعاد، دائم يُرفع
                if not is_transient_sqlite_error(exc) or attempt >= len(DEDUPE_RETRY_DELAYS):
                    raise
                delay = DEDUPE_RETRY_DELAYS[attempt]
                attempt += 1
                log.warning(
                    "قراءة شواهد الحذف: فشل SQLite عابر (%s) — إعادة محاولة %d/%d بعد %.2fث",
                    type(exc).__name__, attempt, len(DEDUPE_RETRY_DELAYS), delay,
                )
                time.sleep(delay)

    def _tombstone_nocommit(self, conversation_id: str, now: str) -> None:
        """يسجّل شاهد الحذف **داخل معاملة المستدعي** (idempotent: أول مرة بس تحفظ وقت الحذف)."""
        self._conn.execute(
            "INSERT OR IGNORE INTO deleted_conversations(conversation_id, deleted_at) "
            "VALUES(?, ?)",
            (conversation_id, now),
        )

    # --------------------------------- remote deletion state (OHB2-REMOTE-DELETE)
    # القيم: None (مفيش حذف بعيد) ⇒ 'deleting' (اتطلب حذف بعيد، النتيجة لسه مجهولة)
    # ⇒ 'uncertain' (فشل/انقطاع — محتاج إعادة محاولة/تسوية) أو 'confirmed' (OpenHands أكّد).
    REMOTE_DELETING = "deleting"
    REMOTE_UNCERTAIN = "uncertain"
    REMOTE_CONFIRMED = "confirmed"

    # OHB2-PR6: هُوية الشاهد المتينة. بدل تمييز «قديم/جديد» بمقارنة الطوابع الزمنية
    # (`deleted_at != remote_updated_at` — عرضة لدقّة الساعة/رجوعها/التطبيع — TS-1)،
    # بنعتمد على أعمدة صريحة:
    #   witness_origin      = 'attempt' لشاهد أنشأته محاولة بعيد، NULL لشاهد قديم.
    #   witness_attempt_id  = رمز المحاولة المالكة (compare-and-swap بين المحاولات).
    #   witness_preexisting = 1 لو الصف كان موجودًا قبل أول محاولة بعيد (شاهد قديم)،
    #                         وبيبقى 1 للأبد (monotonic) ⇒ مايتغيّرش مع إعادات المحاولة.
    # التصنيف ما بيعتمدش على الوقت إطلاقًا ⇒ TS-1 مُلغى.
    WITNESS_ORIGIN_ATTEMPT = "attempt"

    def _begin_attempt_nocommit(self, conversation_id: str, now: str, attempt_id: str) -> bool:
        """يوسم محاولة حذف بعيد **داخل معاملة المستدعي**: شاهد + 'deleting' + هُوية المحاولة.

        `witness_preexisting` بيتحدّد **مرة واحدة** عند أول محاولة على الصف، وبعدها بيتغيّرش
        (monotonic): 1 لو الصف كان موجودًا قبل أول محاولة (شاهد قديم)، و0 لو أول محاولة هي اللي
        أنشأته. إعادات المحاولة اللاحقة **ما بتغيّرش** القيمة (لو `witness_origin` قديم =
        'attempt' يبقى عندنا محاولة سابقة ⇒ نحافظ) ⇒ محاولة جديدة على صف أنشأته بنفسها تفضل
        «جديدة»، ومحاولة على شاهد قديم تفضل «قديمة». التصنيف ما بيعتمدش على الوقت إطلاقًا.

        **حراسة الإنهاء (CAS):** مش بنوسم 'deleting' على شات حالته 'confirmed' — إثبات الحذف
        نهائي وما يتلغيش بمحاولة لاحقة. بيرجّع True لو خدنا الملكية، False لو الشات مؤكّد
        مسبقًا (المستدعي يعالجها كحذف مكتمل).
        """
        existed = self._conn.execute(
            "SELECT 1 FROM deleted_conversations WHERE conversation_id=?",
            (conversation_id,),
        ).fetchone() is not None
        self._tombstone_nocommit(conversation_id, now)
        cur = self._conn.execute(
            "UPDATE deleted_conversations SET remote_state=?, remote_updated_at=?, "
            "witness_origin=?, witness_attempt_id=?, "
            "witness_preexisting=CASE "
            "  WHEN witness_origin=? THEN witness_preexisting "  # محاولة سابقة ⇒ نحافظ
            "  WHEN ? THEN 1 ELSE witness_preexisting END "       # أول محاولة على صف موجود ⇒ قديم
            "WHERE conversation_id=? AND (remote_state IS NULL OR remote_state != ?)",
            (
                self.REMOTE_DELETING, now, self.WITNESS_ORIGIN_ATTEMPT, attempt_id,
                self.WITNESS_ORIGIN_ATTEMPT, 1 if existed else 0, conversation_id,
                self.REMOTE_CONFIRMED,
            ),
        )
        return cur.rowcount == 1

    def begin_remote_deletion(self, conversation_id: str, now: str) -> str | None:
        """يوسم الحذف الجاري (شاهد + 'deleting' + هُوية محاولة) في معاملة ذرّية **قبل** النداء.

        يرجّع `attempt_id` الفريد للمحاولة دي (يُستخدم في الـ compare-and-swap بعد النداء)،
        أو None لو الشات **مؤكّد الحذف مسبقًا** (في الحالة دي ما بناخدش ملكية — إثبات الحذف
        نهائي). لو العملية اتقطعت بعد كده، الحالة تفضل (تنجو من restart) فأي إعادة محاولة/
        تسوية تعرف إن فيه حذف بعيد معلّق، ومايتحياش الشات في الوقت نفسه.
        """
        attempt_id = uuid.uuid4().hex
        conn = self._conn
        conn.execute("BEGIN IMMEDIATE")
        try:
            took = self._begin_attempt_nocommit(conversation_id, now, attempt_id)
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        return attempt_id if took else None

    def _set_remote_state_nocommit(self, conversation_id: str, state: str | None, now: str) -> None:
        """يثبّت حالة الحذف البعيد **داخل معاملة المستدعي** (كتابة غير مشروطة)."""
        self._conn.execute(
            "UPDATE deleted_conversations SET remote_state=?, remote_updated_at=? "
            "WHERE conversation_id=?",
            (state, now, conversation_id),
        )

    def set_remote_deletion_state(self, conversation_id: str, state: str | None, now: str) -> None:
        """يثبّت حالة الحذف البعيد ('deleting'/'uncertain'/'confirmed' أو NULL) — كتابة دائمة.

        كتابة غير مشروطة: تُستخدم في مسارات **ملكية المحاولة** (التسوية) اللي بتتأكد من
        ملكية الشاهد بـ CAS على `witness_attempt_id` قبلها. مش مسار «تصفير بيانات محاولة».
        """
        self._set_remote_state_nocommit(conversation_id, state, now)
        self._conn.commit()

    def revert_remote_deletion_cas(
        self, conversation_id: str, attempt_id: str | None, state: str | None, now: str | None
    ) -> bool:
        """compare-and-swap: يرجّع بيانات الحذف البعيد لحالتها السابقة **بس** لو المحاولة دي
        ما زالت مالكة الشاهد (`witness_attempt_id IS attempt_id`) **والحالة ليست 'confirmed'**.

        `IS ?` (مش `= ?`) مقصود: مالك الشاهد القديم بعد الترحيل `NULL`، و`= NULL` ما بتطابقش
        أبدًا فكانت تسيب الصفوف القديمة المعلّقة عالقة للأبد.

        حرس الإنهاء: `'confirmed'` حالة **نهائية** (إثبات حذف بعيد بدليل إيجابي) ⇒ ممنوع أي
        CAS يرجّعها/يطمسها. يرجّع True لو النجح (احنا المالك)، False لو محاولة أحدث سبقتنا أو
        الحالة مؤكّدة (ما بنلمسش — منع lost-update). الكتابة ذرّية داخل `BEGIN IMMEDIATE`.
        """
        conn = self._conn
        conn.execute("BEGIN IMMEDIATE")
        try:
            cur = conn.execute(
                "UPDATE deleted_conversations SET remote_state=?, remote_updated_at=? "
                "WHERE conversation_id=? AND witness_attempt_id IS ? AND remote_state != ?",
                (state, now, conversation_id, attempt_id, self.REMOTE_CONFIRMED),
            )
            ok = cur.rowcount == 1
            conn.commit()
            return ok
        except Exception:
            conn.rollback()
            raise

    def clear_witness_cas(self, conversation_id: str, attempt_id: str | None) -> bool:
        """compare-and-swap: يشيل صف الشاهد **بس** لو المحاولة دي ما زالت مالكة الشاهد
        (`witness_attempt_id IS attempt_id`) **والحالة ليست 'confirmed'**.

        حرس الإنهاء: شاهد 'confirmed' (حذف بعيد مثبت) ما بيتحذفش أبدًا من مسار «الشات لسه
        موجود» ⇒ مفيش إحياء لشات متحذّف. يرجّع True لو النجح (الصف اتشال)، False لو عملية
        أحدث سبقتنا أو الحالة مؤكّدة.
        """
        conn = self._conn
        conn.execute("BEGIN IMMEDIATE")
        try:
            cur = conn.execute(
                "DELETE FROM deleted_conversations "
                "WHERE conversation_id=? AND witness_attempt_id IS ? AND remote_state != ?",
                (conversation_id, attempt_id, self.REMOTE_CONFIRMED),
            )
            ok = cur.rowcount == 1
            conn.commit()
            return ok
        except Exception:
            conn.rollback()
            raise

    def remote_deletion_state(self, conversation_id: str) -> str | None:
        """حالة الحذف البعيد للشات (None لو مفيش حذف بعيد اتبدأ)."""
        row = self._conn.execute(
            "SELECT remote_state FROM deleted_conversations WHERE conversation_id=?",
            (conversation_id,),
        ).fetchone()
        return row["remote_state"] if row is not None else None

    def remote_deletion_metadata(self, conversation_id: str) -> tuple[str | None, str | None]:
        """(حالة الحذف البعيد، طابعه الزمني) في قراءة واحدة — للاسترجاع الأمين بعد الفشل.

        بنقرأ الحقلين مع بعض عشان الاسترجاع يعيد الحالة **والطابع** الأصليين بالظبط (مش طابع
        جديد). هُوية المالك (compare-and-swap) بتُقرأ من `witness_attempt_id()` منفصلة.
        """
        row = self._conn.execute(
            "SELECT remote_state, remote_updated_at FROM deleted_conversations "
            "WHERE conversation_id=?",
            (conversation_id,),
        ).fetchone()
        if row is None:
            return (None, None)
        return (row["remote_state"], row["remote_updated_at"])

    def clear_remote_deletion(self, conversation_id: str) -> None:
        """يشيل شاهد الحذف (استرجاع محلي) — يُستخدم لما يثبت إن الشات **لسه موجود** بعيدًا.

        كتابة غير مشروطة: تُستخدم في مسارات ملكية المحاولة اللي بتتحقق من الملكية أولًا.
        """
        self._conn.execute(
            "DELETE FROM deleted_conversations WHERE conversation_id=?",
            (conversation_id,),
        )
        self._conn.commit()

    def list_pending_remote_deletions(self) -> list[str]:
        """معرّفات الشاتات اللي حذفها البعيد لسه معلّق ('deleting'/'uncertain')."""
        rows = self._conn.execute(
            "SELECT conversation_id FROM deleted_conversations "
            "WHERE remote_state IN (?, ?)",
            (self.REMOTE_DELETING, self.REMOTE_UNCERTAIN),
        ).fetchall()
        return [r["conversation_id"] for r in rows]

    def list_pending_remote_deletions_with_owner(self) -> list[tuple[str, str | None]]:
        """زي `list_pending_remote_deletions` لكن مع رمز المحاولة المالكة لكل شات.

        التسوية بتستخدم المالك (`witness_attempt_id`) للـ compare-and-swap، فما تطمسش
        محاولة أحدث بدأت بعد ما قرأنا القايمة.
        """
        rows = self._conn.execute(
            "SELECT conversation_id, witness_attempt_id FROM deleted_conversations "
            "WHERE remote_state IN (?, ?)",
            (self.REMOTE_DELETING, self.REMOTE_UNCERTAIN),
        ).fetchall()
        return [(r["conversation_id"], r["witness_attempt_id"]) for r in rows]

    def list_pending_remote_deletions_detail(self) -> list[dict]:
        """تفاصيل آمنة للحذف البعيد المعلّق ('deleting'/'uncertain') للعرض والتسوية."""
        rows = self._conn.execute(
            "SELECT conversation_id, remote_state, remote_updated_at, deleted_at "
            "FROM deleted_conversations "
            "WHERE remote_state IN (?, ?) "
            "ORDER BY COALESCE(remote_updated_at, deleted_at) DESC, conversation_id ASC",
            (self.REMOTE_DELETING, self.REMOTE_UNCERTAIN),
        ).fetchall()
        return [
            {
                "conversation_id": r["conversation_id"],
                "state": r["remote_state"],
                "updated_at": r["remote_updated_at"] or r["deleted_at"] or "",
            }
            for r in rows
        ]

    def claim_remote_reconcile(self, conversation_id: str) -> str | None:
        """يمتلك جولة تسوية لحذف بعيد معلّق ('deleting'/'uncertain') بدون تغيير الحالة أو الطابع.

        يرجّع `attempt_id` جديد للـ CAS (لمنع تداخل محاولة أقدم/أحدث)، أو None لو الشات
        مش معلّق أو اتأكّد حذفه مسبقًا ('confirmed'). لو الشاهد كان قديمًا بلا `witness_origin`
        (`NULL`) بيوسمه `'attempt'` مع `witness_preexisting=1` زي `_begin_attempt_nocommit`.
        """
        attempt_id = uuid.uuid4().hex
        conn = self._conn
        conn.execute("BEGIN IMMEDIATE")
        try:
            cur = conn.execute(
                "UPDATE deleted_conversations SET witness_attempt_id=?, witness_origin=?, "
                "witness_preexisting=CASE WHEN witness_origin=? THEN witness_preexisting ELSE 1 END "
                "WHERE conversation_id=? AND remote_state IN (?, ?)",
                (
                    attempt_id,
                    self.WITNESS_ORIGIN_ATTEMPT,
                    self.WITNESS_ORIGIN_ATTEMPT,
                    conversation_id,
                    self.REMOTE_DELETING,
                    self.REMOTE_UNCERTAIN,
                ),
            )
            ok = cur.rowcount == 1
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        return attempt_id if ok else None

    def is_legacy_witness(self, conversation_id: str) -> bool:
        """هل الشاهد **سبق** أول محاولة حذف بعيد (حذف محلي قديم)؟

        التصنيف **متين وغير زمني** (OHB2-PR6 / TS-1): بيعتمد على `witness_preexisting`
        (1 = الصف كان موجودًا قبل المحاولة) بدل مقارنة `deleted_at` بـ `remote_updated_at`.
        الصفوف القديمة (المرحّلة) بتاخد 1؛ أي محاولة جديدة على شاهد قديم بتخليه 1 (monotonic)؛
        ومحاولة جديدة على صف أنشأته بنفسها بتخليه 0. القيمة دائمة ⇒ تنجو من الانهيار/إعادة
        التشغيل/إعادة المحاولة، وما بتعتمدش على دقّة الساعة ولا رجوعها ولا التطبيع.
        """
        row = self._conn.execute(
            "SELECT witness_preexisting FROM deleted_conversations WHERE conversation_id=?",
            (conversation_id,),
        ).fetchone()
        if row is None:
            return False
        return bool(row["witness_preexisting"])

    def witness_attempt_id(self, conversation_id: str) -> str | None:
        """رمز محاولة الحذف المالكة للشاهد (None لو مفيش صف أو الشاهد قديم بلا محاولة)."""
        row = self._conn.execute(
            "SELECT witness_attempt_id FROM deleted_conversations WHERE conversation_id=?",
            (conversation_id,),
        ).fetchone()
        return None if row is None else row["witness_attempt_id"]

    def _clear_tombstone_nocommit(self, conversation_id: str) -> None:
        """يشيل شاهد الحذف **داخل معاملة المستدعي** (إعادة تفاعل صريح من المستخدم)."""
        self._conn.execute(
            "DELETE FROM deleted_conversations WHERE conversation_id=?",
            (conversation_id,),
        )

    def delete_conversation(self, conversation_id: str, now: str, *, remote_confirmed: bool = False) -> dict:
        """حذف محلي آمن لشات في **معاملة ذرّية واحدة** (OHB2-C7).

        يشيل كل الأثر المحلي المرتبط بالشات من غير أي نداء خارجي (مفيش حذف بعيد):
        - `watched`: صفوف الملكية القديمة المرتبطة بالشات تُحذف (مفيش إحياء بعد الحذف).
        - `outbox` غير المنتهي (`pending`/`claimed`): نشطبه كـ `discarded` (CAS من حالتين)
          فمستحيل يتبعت بعده. حالات `sending`/`unknown` (الـ POST ممكن يكون بدأ) **مابنلمسهاش**
          — احترامًا للغموض (مفيش إدّعاء إلغاء، ومفيش إعادة POST تلقائية).
        - `creation_jobs` غير المنتهي (`pending`/`claimed`): نشطبه كـ `discarded` بنفس المنطق.
        - `completion_pending` (كل الأنواع): يتحذف (الآثار المحلية المعلّقة للشات الملغي).
        - `notification_state` / `notifier_pending` / `notifier_retry_not_before`:
          يتحذفوا عشان المُبلّل ما يكتشفش الشات المحذوف كـ «جديد» ويبعت إشعار.
        - `notification_inbox`: بيتسيب **كأثر** (تدقيق) — بيتم وسم تسليمه المعلّق كـ `superseded`
          ومسح الحجز/موعد الإعادة عشان مايتسلّمش بعد الحذف، من غير حذف الصفوف.
        - `user_state` (توجيه برومت معلّق لنفس الشات): يتفكّك (عشان مايتوجّهش لشات ملغي).

        بترجّع ملخّص عددّي (للأثر). idempotent: شات محذوف مسبقًا ⇒ أصفار (مفيش خطأ).
        """
        conn = self._conn
        conn.execute("BEGIN IMMEDIATE")
        try:
            outbox_discarded = conn.execute(
                "UPDATE outbox SET status=?, error=?, updated_at=? WHERE conversation_id=? "
                "AND status IN (?, ?)",
                (OUTBOX_DISCARDED, "اتحذف مع الشات", now, conversation_id,
                 OUTBOX_PENDING, OUTBOX_CLAIMED),
            ).rowcount
            creation_discarded = conn.execute(
                "UPDATE creation_jobs SET status=?, error=?, updated_at=? WHERE conversation_id=? "
                "AND status IN (?, ?)",
                (CREATION_DISCARDED, "اتحذف مع الشات", now, conversation_id,
                 CREATION_PENDING, CREATION_CLAIMED),
            ).rowcount
            completion_deleted = conn.execute(
                "DELETE FROM completion_pending WHERE conversation_id=?", (conversation_id,)
            ).rowcount
            notif_state_deleted = conn.execute(
                "DELETE FROM notification_state WHERE conversation_id=?", (conversation_id,)
            ).rowcount
            conn.execute(
                "DELETE FROM notifier_pending WHERE conversation_id=?", (conversation_id,)
            )
            conn.execute(
                "DELETE FROM notifier_retry_not_before WHERE conversation_id=?", (conversation_id,)
            )
            inbox_superseded = conn.execute(
                "UPDATE notification_inbox SET delivery_status='superseded', claim_token=NULL, "
                "claim_at=NULL, next_retry_at=NULL WHERE conversation_id=? "
                "AND delivery_status IN ('pending', 'failed')",
                (conversation_id,),
            ).rowcount
            watched_deleted = conn.execute(
                "DELETE FROM watched WHERE conversation_id=?", (conversation_id,)
            ).rowcount
            views_deleted = conn.execute(
                "DELETE FROM conversation_views WHERE conversation_id=?", (conversation_id,)
            ).rowcount
            conn.execute(
                "UPDATE user_state SET awaiting_conversation_id=NULL, awaiting_kind=NULL, "
                "awaiting_at=NULL, awaiting_title=NULL WHERE awaiting_conversation_id=?",
                (conversation_id,),
            )
            # OHB2-C7 (RESURRECTION-FIX): شاهد الحذف الدائم يُكتب **آخر** حاجة في نفس
            # المعاملة، بعد إزالة كل الأثر المحلي. ترتيبه آخرًا مقصود: خلال المعاملة نفسها
            # (`record_notification_sent` بتتنادى جوّه المعاملة قبل كده) لازم الشات يبان
            # لسه غير محذوف عشان التسجيل الداخلي يكمّل؛ وبعد الـ commit الشاهد فعّال
            # لأي مسار لاحق (ساعتها مستحيل يتخلّل بين الكتابة والـ commit — قفل الكتابة).
            self._tombstone_nocommit(conversation_id, now)
            # OHB2-REMOTE-DELETE: لو المستدعي أكّد نجاح الحذف البعيد، نثبّت الحالة 'confirmed'
            # في **نفس** معاملة الحذف المحلي (ذرّي: مفيش حالة «محذوف محليًا بلا نتيجة بعيدة»).
            if remote_confirmed:
                conn.execute(
                    "UPDATE deleted_conversations SET remote_state=?, remote_updated_at=? "
                    "WHERE conversation_id=?",
                    (self.REMOTE_CONFIRMED, now, conversation_id),
                )
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        return {
            "outbox_discarded": int(outbox_discarded),
            "creation_discarded": int(creation_discarded),
            "completion_deleted": int(completion_deleted),
            "watched_deleted": int(watched_deleted),
            "notif_state_deleted": int(notif_state_deleted),
            "inbox_superseded": int(inbox_superseded),
            "views_deleted": int(views_deleted),
        }

    def add_watched(
        self,
        conversation_id: str,
        title: str = "",
        chat_id: int | None = None,
        *,
        new_lifecycle: bool = True,
        reengage: bool = False,
    ) -> None:
        """Legacy ownership seed retained for the disabled review subsystem and tests.

        No production path calls this. Background scheduling, polling, notifications and
        lifecycle generations are removed; only the ownership row is persisted.
        """
        del new_lifecycle
        if self.is_deleted(conversation_id):
            if not reengage:
                return
            self._clear_tombstone_nocommit(conversation_id)
            self._conn.commit()
        self._conn.execute(
            "INSERT INTO watched(conversation_id, title, last_state, chat_id, added_at) "
            "VALUES(?, ?, '', ?, ?) "
            "ON CONFLICT(conversation_id) DO UPDATE SET "
            "title=excluded.title, "
            "chat_id=COALESCE(excluded.chat_id, watched.chat_id), "
            "added_at=COALESCE(watched.added_at, excluded.added_at)",
            (conversation_id, title or "", chat_id, datetime.now(timezone.utc).isoformat()),
        )
        self._conn.commit()

    def list_watched(self) -> list[Watched]:
        """Legacy ownership rows (read-only; background scheduling is removed)."""
        rows = self._conn.execute(
            "SELECT conversation_id, title, last_state, chat_id, added_at "
            "FROM watched ORDER BY added_at, conversation_id"
        ).fetchall()
        return [
            self._watched_from_row(row)
            for row in rows
            if not self.is_deleted(row["conversation_id"])
        ]

    def get_watched(self, conversation_id: str) -> Watched | None:
        """Legacy ownership read used only by the disabled review subsystem.

        Background writes, lifecycle generation, polling, and notification delivery are
        removed. Existing rows are retained for owner/chat authorization; new rows are
        never created by production code.
        """
        row = self._conn.execute(
            "SELECT conversation_id, title, last_state, chat_id, added_at "
            "FROM watched WHERE conversation_id=?",
            (conversation_id,),
        ).fetchone()
        return self._watched_from_row(row) if row is not None else None

    def is_watched(self, conversation_id: str) -> bool:
        """Legacy ownership check (read-only; no background behavior depends on it)."""
        row = self._conn.execute(
            "SELECT 1 FROM watched WHERE conversation_id=?", (conversation_id,)
        ).fetchone()
        return row is not None

    @staticmethod
    def _watched_from_row(row) -> Watched:
        return Watched(
            conversation_id=row["conversation_id"],
            title=row["title"],
            last_state=row["last_state"],
            chat_id=row["chat_id"],
            added_at=row["added_at"],
        )

    # ------------------------------------------------------ conversation views
    _VIEW_COLUMNS = (
        "view_id, telegram_id, conversation_id, chat_id, message_id, target_token, "
        "last_fingerprint, failures, next_check_at, active, superseded, generation, "
        "lease_token, lease_until"
    )

    def _view_from_row(self, row, *, claimed: bool = False) -> ConversationView:
        return ConversationView(
            int(row["telegram_id"]),
            row["conversation_id"],
            int(row["chat_id"]),
            int(row["message_id"]),
            row["last_fingerprint"],
            int(row["failures"]),
            row["next_check_at"],
            bool(row["active"]),
            view_id=int(row["view_id"]),
            target_token=row["target_token"],
            superseded=bool(row["superseded"]),
            generation=int(row["generation"]),
            lease_token=row["lease_token"],
            lease_until=row["lease_until"],
            claimed=claimed,
        )

    def upsert_conversation_view(
        self,
        *,
        telegram_id: int,
        conversation_id: str,
        chat_id: int,
        message_id: int,
        last_fingerprint: str | None,
        active: bool,
        next_check_at: str | None,
        now: str,
    ) -> int:
        """Record the rendered Telegram view and its refresh schedule.

        A terminal conversation is stored inactive so a restart cannot resurrect polling
        for it. Any other active target for the same Telegram message is superseded in
        the same transaction, so two conversation views can never share one message.
        The new target token/generation invalidates any worker that claimed the old row.
        """
        target_token = secrets.token_hex(16)
        active_int = 1 if active else 0
        with self._conn:
            existing = self._conn.execute(
                "SELECT view_id FROM conversation_views "
                "WHERE telegram_id=? AND conversation_id=? AND chat_id=? AND message_id=? "
                "ORDER BY view_id DESC LIMIT 1",
                (int(telegram_id), conversation_id, int(chat_id), int(message_id)),
            ).fetchone()
            if existing is None:
                self._conn.execute(
                    "UPDATE conversation_views SET active=0, superseded=1, "
                    "next_check_at=NULL, lease_token=NULL, lease_until=NULL, "
                    "generation=generation+1, updated_at=? "
                    "WHERE chat_id=? AND message_id=?",
                    (now, int(chat_id), int(message_id)),
                )
                cur = self._conn.execute(
                    "INSERT INTO conversation_views "
                    "(telegram_id, conversation_id, chat_id, message_id, target_token, "
                    " last_fingerprint, active, superseded, failures, generation, "
                    " next_check_at, lease_token, lease_until, created_at, updated_at) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?, 0, 0, 0, ?, NULL, NULL, ?, ?)",
                    (
                        int(telegram_id), conversation_id, int(chat_id), int(message_id),
                        target_token, last_fingerprint, active_int, next_check_at, now, now,
                    ),
                )
                return int(cur.lastrowid)
            view_id = int(existing["view_id"])
            self._conn.execute(
                "UPDATE conversation_views SET active=0, superseded=1, "
                "next_check_at=NULL, lease_token=NULL, lease_until=NULL, "
                "generation=generation+1, updated_at=? "
                "WHERE chat_id=? AND message_id=? AND view_id<>?",
                (now, int(chat_id), int(message_id), view_id),
            )
            self._conn.execute(
                "UPDATE conversation_views SET target_token=?, last_fingerprint=?, "
                "active=?, superseded=0, failures=0, next_check_at=?, "
                "lease_token=NULL, lease_until=NULL, generation=generation+1, "
                "updated_at=? WHERE view_id=?",
                (
                    target_token, last_fingerprint, active_int, next_check_at, now, view_id,
                ),
            )
            return view_id

    def request_conversation_view_refresh(
        self, conversation_id: str, *, chat_id: int | None, now: str
    ) -> int:
        """Make an existing view due immediately after a confirmed prompt submission.

        Only targets that have not been superseded are eligible. Terminal (inactive but
        not superseded) targets may be reactivated by a new prompt. The generation bump
        invalidates an older worker and the cleared lease lets the new schedule be
        claimed immediately instead of waiting for the old worker to finish.
        """
        with self._conn:
            cur = self._conn.execute(
                "UPDATE conversation_views SET active=1, failures=0, next_check_at=?, "
                "lease_token=NULL, lease_until=NULL, generation=generation+1, updated_at=? "
                "WHERE conversation_id=? AND (? IS NULL OR chat_id=?) AND superseded=0",
                (now, now, conversation_id, chat_id, chat_id),
            )
            return int(cur.rowcount)

    def claim_conversation_view(
        self, *, view_id: int, now: str, lease_until: str
    ) -> ConversationView | None:
        """Lease one exact view for a direct/compatibility refresh caller.

        The direct service path is upgraded to the same ownership model as the
        worker. The CAS refuses an inactive/superseded view or a live lease held
        by another caller; an expired lease may be replaced.
        """
        lease_token = secrets.token_hex(16)
        row = self._conn.execute(
            "UPDATE conversation_views SET lease_token=?, lease_until=?, "
            "generation=generation+1, updated_at=? "
            "WHERE view_id=? AND active=1 AND superseded=0 "
            "  AND (lease_until IS NULL OR lease_until<=?) "
            f"RETURNING {self._VIEW_COLUMNS}",
            (lease_token, lease_until, now, int(view_id), now),
        ).fetchone()
        self._conn.commit()
        return None if row is None else self._view_from_row(row, claimed=True)

    def claim_due_conversation_view(
        self, now: str, lease_until: str
    ) -> ConversationView | None:
        """Atomically lease one due view and return its ownership token."""
        lease_token = secrets.token_hex(16)
        row = self._conn.execute(
            "UPDATE conversation_views SET lease_token=?, lease_until=?, "
            "generation=generation+1, updated_at=? "
            "WHERE view_id = ("
            "  SELECT view_id FROM conversation_views "
            "  WHERE active=1 AND superseded=0 "
            "    AND (next_check_at IS NULL OR next_check_at<=?) "
            "    AND (lease_until IS NULL OR lease_until<=?) "
            "  ORDER BY COALESCE(next_check_at, '') ASC, created_at ASC, view_id ASC LIMIT 1"
            ") "
            f"RETURNING {self._VIEW_COLUMNS}",
            (lease_token, lease_until, now, now, now),
        ).fetchone()
        self._conn.commit()
        return None if row is None else self._view_from_row(row, claimed=True)

    def is_conversation_view_current(
        self,
        *,
        view_id: int,
        target_token: str,
        generation: int,
        lease_token: str,
    ) -> bool:
        """Is this exact target/lease/generation still the active owner?"""
        row = self._conn.execute(
            "SELECT 1 FROM conversation_views WHERE view_id=? AND target_token=? "
            "AND generation=? AND lease_token=? AND active=1 AND superseded=0",
            (int(view_id), target_token, int(generation), lease_token),
        ).fetchone()
        return row is not None

    def release_conversation_view_lease(
        self, *, view_id: int, lease_token: str, now: str
    ) -> bool:
        """Release our own lease even if the target was superseded; never touch schedule."""
        with self._conn:
            cur = self._conn.execute(
                "UPDATE conversation_views SET lease_token=NULL, lease_until=NULL, "
                "updated_at=? WHERE view_id=? AND lease_token=?",
                (now, int(view_id), lease_token),
            )
            return int(cur.rowcount) == 1

    def finish_conversation_view_refresh_owned(
        self,
        *,
        view_id: int,
        target_token: str,
        generation: int,
        lease_token: str,
        last_fingerprint: str | None,
        active: bool,
        next_check_at: str | None,
        now: str,
    ) -> bool:
        """CAS finish: reject a stale worker after supersede/lease replacement."""
        with self._conn:
            cur = self._conn.execute(
                "UPDATE conversation_views SET last_fingerprint=?, active=?, "
                "failures=0, next_check_at=?, lease_token=NULL, lease_until=NULL, "
                "generation=generation+1, updated_at=? "
                "WHERE view_id=? AND target_token=? AND generation=? AND lease_token=? "
                "AND active=1 AND superseded=0",
                (
                    last_fingerprint, 1 if active else 0, next_check_at, now,
                    int(view_id), target_token, int(generation), lease_token,
                ),
            )
            return int(cur.rowcount) == 1

    def defer_conversation_view_refresh_owned(
        self,
        *,
        view_id: int,
        target_token: str,
        generation: int,
        lease_token: str,
        next_check_at: str,
        now: str,
    ) -> bool:
        """CAS defer/retry: stale failure cannot overwrite a newer target/schedule."""
        with self._conn:
            cur = self._conn.execute(
                "UPDATE conversation_views SET failures=failures+1, next_check_at=?, "
                "lease_token=NULL, lease_until=NULL, generation=generation+1, updated_at=? "
                "WHERE view_id=? AND target_token=? AND generation=? AND lease_token=? "
                "AND active=1 AND superseded=0",
                (
                    next_check_at, now, int(view_id), target_token, int(generation),
                    lease_token,
                ),
            )
            return int(cur.rowcount) == 1

    def deactivate_conversation_view_owned(
        self,
        *,
        view_id: int,
        target_token: str,
        generation: int,
        lease_token: str,
        now: str,
        superseded: bool = False,
    ) -> bool:
        """CAS deactivate: terminal completion or permanent rejection by the owner."""
        with self._conn:
            cur = self._conn.execute(
                "UPDATE conversation_views SET active=0, superseded=?, "
                "next_check_at=NULL, lease_token=NULL, lease_until=NULL, "
                "generation=generation+1, updated_at=? "
                "WHERE view_id=? AND target_token=? AND generation=? AND lease_token=? "
                "AND active=1 AND superseded=0",
                (
                    1 if superseded else 0, now, int(view_id), target_token,
                    int(generation), lease_token,
                ),
            )
            return int(cur.rowcount) == 1

    def invalidate_conversation_views_for_message(
        self, *, telegram_id: int, chat_id: int, message_id: int, now: str
    ) -> int:
        """Supersede every target for a message reused by another screen/action.

        The generation bump and lease clear invalidate any in-flight worker; a stale
        finish/defer/deactivate CAS will be rejected.
        """
        with self._conn:
            cur = self._conn.execute(
                "UPDATE conversation_views SET active=0, superseded=1, "
                "next_check_at=NULL, lease_token=NULL, lease_until=NULL, "
                "generation=generation+1, updated_at=? "
                "WHERE chat_id=? AND message_id=?",
                (now, int(chat_id), int(message_id)),
            )
            return int(cur.rowcount)

    def get_conversation_view(
        self, telegram_id: int, conversation_id: str
    ) -> ConversationView | None:
        row = self._conn.execute(
            f"SELECT {self._VIEW_COLUMNS} FROM conversation_views "
            "WHERE telegram_id=? AND conversation_id=? "
            "ORDER BY active DESC, updated_at DESC, view_id DESC LIMIT 1",
            (int(telegram_id), conversation_id),
        ).fetchone()
        return None if row is None else self._view_from_row(row)

    def get_conversation_view_by_id(self, view_id: int) -> ConversationView | None:
        row = self._conn.execute(
            f"SELECT {self._VIEW_COLUMNS} FROM conversation_views WHERE view_id=?",
            (int(view_id),),
        ).fetchone()
        return None if row is None else self._view_from_row(row)

    def list_conversation_views(self) -> list[ConversationView]:
        rows = self._conn.execute(
            f"SELECT {self._VIEW_COLUMNS} FROM conversation_views "
            "ORDER BY created_at, view_id"
        ).fetchall()
        return [self._view_from_row(r) for r in rows]

    def count_active_conversation_views(self) -> int:
        row = self._conn.execute(
            "SELECT COUNT(*) AS n FROM conversation_views WHERE active=1 AND superseded=0"
        ).fetchone()
        return int(row["n"]) if row else 0

    def prune_inactive_conversation_views(self, before: str) -> int:
        """Bounded retention for inactive/superseded targets older than `before`."""
        with self._conn:
            cur = self._conn.execute(
                "DELETE FROM conversation_views WHERE active=0 AND updated_at < ?", (before,)
            )
            return int(cur.rowcount)

    def seconds_until_next_conversation_refresh(self, now: str) -> float | None:
        """Seconds until the earliest active, unleased, non-superseded view is due."""
        row = self._conn.execute(
            "SELECT next_check_at FROM conversation_views "
            "WHERE active=1 AND superseded=0 "
            "AND (lease_until IS NULL OR lease_until<=?) "
            "ORDER BY CASE WHEN next_check_at IS NULL THEN 0 ELSE 1 END, "
            "next_check_at ASC LIMIT 1",
            (now,),
        ).fetchone()
        if row is None:
            return None
        if row["next_check_at"] is None:
            return 0.0
        now_dt = _parse_iso(now)
        due = _parse_iso(row["next_check_at"])
        if now_dt is None or due is None:
            return 0.0
        return max(0.0, (due - now_dt).total_seconds())

    # -------------------------------------------------------------- user state
    # حالة توجيه الرسالة الجاية.
    #   reply / newchat / reposearch : لمرة واحدة (بتتستهلك أول رسالة) وتنتهي بعد AWAITING_TTL.
    #   route : توجيه مستمر لشات معيّن؛ **ما بينتهيش بالمهلة**؛ بيتغيّر بفتح/اختيار شات
    #           تاني أو يتشال صراحةً. `awaiting_at` لسه بيتحدّث للتوافق/التشخيص.
    def set_awaiting(
        self,
        telegram_id: int,
        conversation_id: str | None,
        kind: str | None,
        title: str | None = None,
        now: datetime | None = None,
        *,
        commit: bool = True,
    ) -> None:
        self._set_awaiting_nocommit(telegram_id, conversation_id, kind, title, now)
        if commit:
            self._conn.commit()

    def _set_awaiting_nocommit(
        self,
        telegram_id: int,
        conversation_id: str | None,
        kind: str | None,
        title: str | None = None,
        now: datetime | None = None,
    ) -> None:
        """يضبط حالة الانتظار **جوه معاملة المستدعي** (بدون commit)."""
        stamp = (now or datetime.now(timezone.utc)).isoformat() if kind else None
        self._conn.execute(
            "INSERT INTO user_state(telegram_id, awaiting_conversation_id, awaiting_kind, "
            "awaiting_at, awaiting_title) VALUES(?, ?, ?, ?, ?) ON CONFLICT(telegram_id) DO UPDATE SET "
            "awaiting_conversation_id=excluded.awaiting_conversation_id, "
            "awaiting_kind=excluded.awaiting_kind, awaiting_at=excluded.awaiting_at, "
            "awaiting_title=excluded.awaiting_title",
            (telegram_id, conversation_id, kind, stamp, title),
        )

    def clear_awaiting(self, telegram_id: int) -> None:
        self.set_awaiting(telegram_id, None, None)

    def renew_awaiting(self, telegram_id: int, now: datetime | None = None) -> None:
        """يجدّد مهلة توجيه `route` **بدون استهلاك** (route مستمر مش لمرة واحدة).

        بنستخدمها في `handle_text` بدل `take_awaiting` عشان مسار route مايعملش أي
        استهلاك؛ الاستهلاك الذرّي بقى للحالات لمرة واحدة بس جوه كتابة السجل الدائم.
        """
        stamp = (now or datetime.now(timezone.utc)).isoformat()
        self._conn.execute(
            "UPDATE user_state SET awaiting_at=? WHERE telegram_id=?", (stamp, telegram_id)
        )
        self._conn.commit()

    @staticmethod
    def awaiting_is_expired(since: datetime | None, now: datetime | None = None) -> bool:
        """هل انتهت مهلة حالة **لمرة واحدة**؟ (route مستمر لا يستخدمها)."""
        if since is None:
            return True
        return (now or datetime.now(timezone.utc)) - since > AWAITING_TTL

    def awaiting_state(
        self, telegram_id: int
    ) -> tuple[str | None, str | None, str | None, datetime | None]:
        """يقرأ حالة الانتظار **بدون استهلاك** (قراءة فقط، بدون أي كتابة).

        P1: بديل `take_awaiting` في `handle_text` — الاستهلاك (مسح الحالة لمرة واحدة أو
        تجديد route) بقى منفصلًا وذرّيًا مع كتابة السجل الدائم. بترجّع
        (conversation_id, kind, title, awaiting_at) أو (None, None, None, None).
        """
        row = self._conn.execute(
            "SELECT awaiting_conversation_id, awaiting_kind, awaiting_title, awaiting_at "
            "FROM user_state WHERE telegram_id=?",
            (telegram_id,),
        ).fetchone()
        if not row or not row["awaiting_kind"]:
            return None, None, None, None
        return (
            row["awaiting_conversation_id"],
            row["awaiting_kind"],
            row["awaiting_title"],
            _parse_iso(row["awaiting_at"]),
        )

    def _clear_awaiting_nocommit(self, telegram_id: int) -> None:
        """يمسح حالة الانتظار **جوه معاملة المستدعي** (بدون commit)."""
        self._conn.execute(
            "UPDATE user_state SET awaiting_conversation_id=NULL, awaiting_kind=NULL, "
            "awaiting_at=NULL, awaiting_title=NULL WHERE telegram_id=?",
            (telegram_id,),
        )

    def clear_awaiting_and_record_outcome(
        self,
        telegram_id: int,
        update_id: int | None,
        now: str,
        outcome: str,
        *,
        reason: str | None = None,
        clear_last_accessed_conversation_id: str | None = None,
        clear_awaiting_conversation_id: str | None = None,
    ) -> bool:
        """OHB2-WP-07 (DEF-013/NEW-DEF-03): يمسح حالة انتظار **ويسجّل نتيجة التحديث ذرّيًّا**.

        مسارات الرد/التنقّل/انتهاء مهلة الحالة كانت بتعمل
        `clear_awaiting` (commit مستقل) **قبل** تسجيل النتيجة (`mark_durable_completed`/
        `mark_explicitly_ignored`) — commit تانٍ. عطل بين الكتابتين كان يسيب حالة ممسوحة
        **بلا** نتيجة مسجّلة ⇒ إعادة التسليم تقع في الفرع العام (تلميح `/start`) بدل السلوك
        الصحيح. هنا الاتنين في **معاملة واحدة** (`BEGIN IMMEDIATE`): إما يتحفظوا معًا أو
        يتراجعوا معًا. الإرسال لتليجرام يفضل **برّه** المعاملة (SQLite وتليجرام مش معاملة
        موزّعة واحدة — عقد OHB2 §F.1). ترجّع True لو اتسجّلت نتيجة (`update_id` صالح)،
        وFalse لو مفيش معرّف (مسح الحالة بس).
        """
        conn = self._conn
        conn.execute("BEGIN IMMEDIATE")
        try:
            if clear_awaiting_conversation_id is None:
                self._clear_awaiting_nocommit(telegram_id)
            else:
                row = conn.execute(
                    "SELECT awaiting_conversation_id FROM user_state WHERE telegram_id=?",
                    (telegram_id,),
                ).fetchone()
                if row is not None and row["awaiting_conversation_id"] == clear_awaiting_conversation_id:
                    self._clear_awaiting_nocommit(telegram_id)
            if clear_last_accessed_conversation_id is not None:
                key = self._last_accessed_key(telegram_id)
                row = conn.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
                if row is not None and row["value"] == clear_last_accessed_conversation_id:
                    self._delete_setting_nocommit(key)
            if update_id is not None:
                self.mark_update_outcome(update_id, now, outcome, reason=reason, commit=False)
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        return update_id is not None

    def clear_unavailable_selection(self, telegram_id: int, conversation_id: str) -> None:
        """يمسح هدف التوجيه غير المتاح ذرّيًّا، فقط لو ما زال هو الهدف الحالي.

        `last_accessed` و`awaiting` ممكن يكونوا اتغيّروا لمستخدم/وجهة أحدث قبل ما نوصل
        هنا. الفحص والمسح الاتنين جوه `BEGIN IMMEDIATE` واحدة: إما الحالتين المتطابقتين
        يتمسحوا مع بعض، أو يتراجعوا مع بعض عند أي فشل. الحالة الأحدث لا تُمسح، والحالات
        غير المرتبطة (repository selection، pending outbox) لا تُلمس.
        """
        conn = self._conn
        conn.execute("BEGIN IMMEDIATE")
        try:
            key = self._last_accessed_key(telegram_id)
            row = conn.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
            if row is not None and row["value"] == conversation_id:
                self._delete_setting_nocommit(key)
            row = conn.execute(
                "SELECT awaiting_conversation_id FROM user_state WHERE telegram_id=?",
                (telegram_id,),
            ).fetchone()
            if row is not None and row["awaiting_conversation_id"] == conversation_id:
                self._clear_awaiting_nocommit(telegram_id)
            conn.commit()
        except Exception:
            conn.rollback()
            raise

    def set_awaiting_and_record_outcome(
        self,
        telegram_id: int,
        conversation_id: str | None,
        kind: str | None,
        update_id: int | None,
        now: str,
        outcome: str,
        *,
        title: str | None = None,
        reason: str | None = None,
        last_accessed_conversation_id: str | None = None,
    ) -> bool:
        """OHB2-WP-07 (NEW-DEF-03): يضبط حالة انتظار **ويسجّل نتيجة التحديث ذرّيًّا**.

        المسارات اللي بتحدّد توجيه (`open_conversation`/`pick_repo`/`repo_search_prompt`/
        `new_chat_no_repo`) كانت بتعمل `set_awaiting` (commit مستقل) **قبل** تسجيل النتيجة
        (`mark_durable_completed`) — commit تانٍ. عطل بين الكتابتين كان يسيب حالة توجيه
        مضبوطة **بلا** نتيجة ⇒ حجب حدّ الإقرار بلا سبب. هنا الاتنين في **معاملة واحدة**.
        الإرسال لتليجرام يفضل **برّه** المعاملة. ترجّع True لو اتسجّلت نتيجة.

        `last_accessed_conversation_id` اختياري: لما المستخدم يفتح/يختار شات فعلًا،
        بنحفظ آخر شات في نفس المعاملة عشان `/chat` يفضل صادق حتى بعد `/start` أو restart.
        """
        conn = self._conn
        conn.execute("BEGIN IMMEDIATE")
        try:
            self._set_awaiting_nocommit(telegram_id, conversation_id, kind, title)
            if last_accessed_conversation_id is not None:
                self._set_setting_nocommit(
                    self._last_accessed_key(telegram_id), last_accessed_conversation_id
                )
            if update_id is not None:
                self.mark_update_outcome(update_id, now, outcome, reason=reason, commit=False)
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        return update_id is not None

    def consume_one_shot_awaiting(
        self, telegram_id: int, expected_kind: str, update_id: int | None, now: str
    ) -> bool:
        """يستهلك حالة انتظار **لمرة واحدة** ويسجّل «معالَج» **ذرّيًا** (معاملة واحدة).

        P1 (مسارات بلا سجل عمل دائم، زي بحث المستودعات): الحالة والعلامة إما يتحفظوا معًا
        أو ولا واحد. تُرجّع True لو استهلكناها فعلًا، False لو الحالة اتغيّرت/انتهت/مستهلكة
        قبل كده. **بعد** ما الأثر (إرسال القائمة) ينجح — عشان عطل قبل كده يخلّي إعادة
        التسليم تعيد التنفيذ (مفيش فقد)، والتكرار المحتمل (قائمة مكرّرة) غير ضار.
        """
        conn = self._conn
        conn.execute("BEGIN IMMEDIATE")
        try:
            if update_id is not None and self.update_is_processed(update_id):
                conn.rollback()
                return False
            row = conn.execute(
                "SELECT awaiting_kind, awaiting_at FROM user_state WHERE telegram_id=?",
                (telegram_id,),
            ).fetchone()
            if row is None or row["awaiting_kind"] != expected_kind:
                conn.rollback()
                return False
            if self.awaiting_is_expired(_parse_iso(row["awaiting_at"]), _parse_iso(now)):
                conn.rollback()
                return False
            self._clear_awaiting_nocommit(telegram_id)
            # OHB2-MANUAL-POLLING-OUTCOME: النتيجة الدائمة ذرّية مع الاستهلاك (إرسال القايمة
            # نجح فعلًا قبل النداء ده).
            self._mark_processed_nocommit(update_id, now, update_outcomes.DURABLE_COMPLETED)
            conn.commit()
            return True
        except Exception:
            conn.rollback()
            raise

    # ------------------------------------------------- telegram update dedup
    # OHB2-DUPLICATE-TELEGRAM-PROMPT-DISPATCH: مفتاح منع التكرار على مستوى **التحديث**.
    # الضمان: تحديث تيليجرام واحد ⇒ قرار معالجة واحد (إرسال واحد لشات موجود، أو إنشاء
    # شات واحد، أو رد واحد) حتى لو وصل مرتين (إعادة تسليم/إعادة تشغيل/تزامن). المفتاح
    # `update_id` فريد على مستوى تيليجرام، فالإدراج ذرّي (`INSERT OR IGNORE`) بيخلّي أول
    # معالج يفوز والبقية تُرفض قبل أي عملية خارجية. ده **كشف تكرار**، مش ضمان exactly-once
    # خارجي (نفس عقد المشروع: at-most-once + تسوية يدوية للنتائج الغامضة).
    def update_is_processed(
        self, update_id: int, lifecycle: int | None = None
    ) -> bool:
        """هل التحديث مسجّل «معالَج» **في دورة الحياة المطلوبة**؟ (قراءة فقط).

        الهوية هي `(update_id, lifecycle)`. الافتراضي هو الدورة الحالية، لأن صفًا من
        دورة سابقة لا يجعل رقمًا جديدًا «معالَجًا» في الدورة الجديدة.
        """
        target = (
            self.get_polling_lifecycle() if lifecycle is None else int(lifecycle)
        )
        row = self._conn.execute(
            "SELECT 1 FROM processed_updates WHERE update_id=? AND lifecycle=?",
            (int(update_id), target),
        ).fetchone()
        return row is not None

    def mark_update_processed(self, update_id: int, now: str) -> bool:
        """يسجّل التحديث «معالَج» **ذرّيًا** (INSERT OR IGNORE على مفتاح أساسي).

        True لو أول مرة، False لو موجود قبل كده. الدالة دي مسار **وحدة/متوافق** (بتستخدمها
        اختبارات الحاجز)؛ المسار الحقيقي في البوت بيسجّل ذرّيًا مع السجل الدائم عبر
        `_mark_processed_nocommit` جوه معاملة كتابة العملية.
        """
        lifecycle = self.get_polling_lifecycle()
        cur = self._conn.execute(
            "INSERT OR IGNORE INTO processed_updates(update_id, processed_at, lifecycle) "
            "VALUES(?, ?, ?)",
            (int(update_id), now, lifecycle),
        )
        self._set_setting_nocommit(self.POLLING_LAST_ACTIVITY_AT_KEY, now)
        self._conn.commit()
        return cur.rowcount == 1

    def _mark_processed_nocommit(
        self, update_id: int | None, now: str, outcome: str | None = None
    ) -> None:
        """يسجّل «معالَج» داخل معاملة المستدعي (no-op لو `update_id` None).

        P1: بيتنادى **في نفس معاملة** كتابة السجل الدائم (outbox/creation) ⇒ التسجيل
        والكتابة إما ينجحوا معًا أو يفشلوا معًا (ذرّية حقيقية، مش ادّعاء).

        OHB2-MANUAL-POLLING-OUTCOME: `outcome` (لو متمرّر) بيتكتب **في نفس المعاملة** ⇒
        النتيجة الدائمة (دليل الإقرار) بتُحفظ ذرّيًا مع العملية اللي نفّذت النية. لو التحديث
        مسجّل قبل كده (مسار تكرار/تزامن)، بنرقّي النتيجة بـ COALESCE (مفيش clobber بقيمة
        NULL) من غير ما نلمس `processed_at`.
        """
        self._set_setting_nocommit(self.POLLING_LAST_ACTIVITY_AT_KEY, now)
        if update_id is None:
            return
        lifecycle = self._get_polling_lifecycle_in_txn(self._conn)
        self._conn.execute(
            "INSERT INTO processed_updates(update_id, processed_at, outcome, lifecycle) "
            "VALUES(?, ?, ?, ?) "
            "ON CONFLICT(update_id, lifecycle) DO UPDATE SET "
            "outcome=COALESCE(excluded.outcome, processed_updates.outcome) "
            "WHERE processed_updates.lifecycle=excluded.lifecycle",
            (int(update_id), now, outcome, lifecycle),
        )

    # ---------------------------------------------- OHB2-MANUAL-POLLING-OUTCOME
    def mark_update_outcome(
        self,
        update_id: int,
        now: str,
        outcome: str,
        *,
        reason: str | None = None,
        commit: bool = True,
    ) -> None:
        """يسجّل **نتيجة دائمة** لتحديث (بـ upsert).

        - النتائج **المؤهّلة** (`durable_*`/`explicitly_ignored`/`duplicate_completed`/
          `rejected_ineligible`/`operator_skipped`) بتتكتب في `processed_updates.outcome`
          (دليل الإقرار).
        - النتائج **غير المؤهّلة** (`failed_*`/`partial_or_unknown`) بتتكتب في
          `update_failures` **بس** — **مش** في `processed_updates` — لأن `processed_updates`
          هو مصدر الديدَب: صف فشل فيه كان هيتقري «مكرّر» فتُفقد إعادة التسليم. غياب النتيجة
          من `processed_updates` = غير مؤهّل (fail-closed) + إعادة التسليم تنفّذ.
        - `reason` عند التحديث: قيمة غير `NULL` تستبدل القديمة، و`NULL` **مايمحوش** سببًا
          محفوظًا (OHB2-F01/N1).

        `commit=False` للاستخدام **جوه معاملة المستدعي** (ذرّية مع العملية الدائمة).
        """
        from . import update_outcomes as _uo

        lifecycle = self._get_polling_lifecycle_in_txn(self._conn)
        self._set_setting_nocommit(self.POLLING_LAST_ACTIVITY_AT_KEY, now)
        if _uo.is_ack_eligible(outcome):
            self._conn.execute(
                "INSERT INTO processed_updates(update_id, processed_at, outcome, lifecycle) "
                "VALUES(?, ?, ?, ?) "
                "ON CONFLICT(update_id, lifecycle) DO UPDATE SET outcome=excluded.outcome "
                "WHERE processed_updates.lifecycle=excluded.lifecycle",
                (int(update_id), now, outcome, lifecycle),
            )
        else:
            # **مهم**: الفشل **مايتكتبش** في `processed_updates` — الجدول ده هو مصدر
            # الديدَب (`update_is_processed`)، وكتابة صف فشل فيه كانت هتخلّي إعادة التسليم
            # تُرفض كتكرار ⇒ فقد التحديث. الفشل بيتسجّل في `update_failures` بس، فغياب
            # النتيجة في `processed_updates` = غير مؤهّل (fail-closed) + إعادة التسليم تنفّذ.
            self._conn.execute(
                "INSERT INTO update_failures(update_id, outcome, reason, failed_at, lifecycle) "
                "VALUES(?, ?, ?, ?, ?) "
                # OHB2-F01/N1: سبب `NULL` **مايمحوش** سببًا محفوظًا؛ سبب أحدث غير `NULL`
                # يستبدل القديم (آخر تشخيص معروف هو الأنفع للمشغّل).
                "ON CONFLICT(update_id, lifecycle) DO UPDATE SET "
                "outcome=excluded.outcome, "
                "reason=COALESCE(excluded.reason, update_failures.reason), "
                "failed_at=excluded.failed_at "
                "WHERE update_failures.lifecycle=excluded.lifecycle",
                (int(update_id), outcome, reason, now, lifecycle),
            )
        if commit:
            self._conn.commit()

    def update_outcome(self, update_id: int, lifecycle: int | None = None) -> str | None:
        """فئة نتيجة التحديث في دورة الحياة المطلوبة (الافتراضي: الحالية).

        - الصفوف الحالية: نفس دلالات outcome/legacy/operator-skip السابقة.
        - الصفوف من دورة سابقة لا تُترجم إلى `duplicate_completed`. ترجع
          `previous_lifecycle_resolved` للمكتمل/المحسوم، أو
          `previous_lifecycle_unresolved` للفشل/legacy NULL. الاتنين غير مؤهّلين
          للحدّ الحالي، فلا يرفعان watermark ولا يُقرّان تلقائيًا.
        """
        from . import update_outcomes as _uo

        target = self.get_polling_lifecycle() if lifecycle is None else int(lifecycle)
        resolution = self._conn.execute(
            "SELECT 1 FROM update_resolutions "
            "WHERE update_id=? AND action=? AND lifecycle=? LIMIT 1",
            (int(update_id), self.SKIP_RESOLUTION_ACTION, target),
        ).fetchone()
        if resolution is not None:
            return _uo.OPERATOR_SKIPPED
        row = self._conn.execute(
            "SELECT outcome FROM processed_updates WHERE update_id=? AND lifecycle=?",
            (int(update_id), target),
        ).fetchone()
        if row is not None:
            if row["outcome"] is not None:
                return row["outcome"]
            return self._legacy_outcome_in_txn(update_id, target)
        failure = self._conn.execute(
            "SELECT outcome FROM update_failures WHERE update_id=? AND lifecycle=?",
            (int(update_id), target),
        ).fetchone()
        if failure is not None:
            return failure["outcome"]
        if lifecycle is None:
            previous = self._previous_lifecycle_state_in_txn(self._conn, update_id)
            if previous == "resolved":
                return _uo.PREVIOUS_LIFECYCLE_RESOLVED
            if previous == "unresolved":
                return _uo.PREVIOUS_LIFECYCLE_UNRESOLVED
        return None

    def update_failure(self, update_id: int, lifecycle: int | None = None) -> str | None:
        """فئة الفشل الأصلية (بلا تحويل إلى duplicate).

        للدورة الحالية، أو لأحدث صف فشل في دورة سابقة عند طلبه بدون lifecycle. هذا
        يحافظ على outcome/reason/timestamp للصف القديم ظاهرًا للمشغّل.
        """
        target = self.get_polling_lifecycle() if lifecycle is None else int(lifecycle)
        row = self._conn.execute(
            "SELECT outcome FROM update_failures WHERE update_id=? AND lifecycle=?",
            (int(update_id), target),
        ).fetchone()
        if row is not None:
            return row["outcome"]
        if lifecycle is None:
            row = self._conn.execute(
                "SELECT outcome FROM update_failures WHERE update_id=? "
                "ORDER BY lifecycle DESC LIMIT 1",
                (int(update_id),),
            ).fetchone()
            if row is not None:
                return row["outcome"]
        return None

    # ------------------------------------------------- OHB2-F01: قرار المشغّل
    # رموز نتيجة `record_operator_skip` (حتمية، بيستخدمها الـ handler للرسائل).
    SKIP_RESOLUTION_ACTION = "skip"
    SKIP_OK = "skipped"
    SKIP_ALREADY_RESOLVED = "already_resolved"
    SKIP_ALREADY_ACKNOWLEDGED = "already_acknowledged"
    SKIP_UNKNOWN_UPDATE = "unknown_update"
    SKIP_NOT_SKIPPABLE = "not_skippable"
    # OHB2-F01-L2: رموز قرار المشغّل على **صف قديم بلا نتيجة** (`outcome IS NULL`).
    LEGACY_SKIP_OK = "legacy_skipped"
    LEGACY_SKIP_NOT_LEGACY = "not_legacy"
    # الفئات اللي المشغّل يقدر يتخطّاها صراحةً: الدائم والعابر (OD-5) والغامض/الجزئي
    # (OHB2-F01-L1). القائمة **مغلقة** (allow-list) ⇒ أي فئة تانية — أو قيمة غريبة —
    # بترجع `not_skippable`. التخطّي هنا بيمنع إعادة تنفيذ الـ handler بس؛ **مش** إثبات
    # ولا إصلاح ولا تسوية لأي أثر خارجي.
    _SKIPPABLE_OUTCOMES = frozenset(
        {"failed_permanent", "failed_transient", "partial_or_unknown"}
    )

    def record_operator_skip(
        self, update_id: int, *, reason: str, actor_id: int, now: str
    ) -> str:
        """قرار مشغّل صريح بتخطّي **تحديث فاشل واحد** (append-only + نتيجة مؤهّلة).

        كل الحالة بتتقرأ وتتكتب **جوه معاملة `BEGIN IMMEDIATE` واحدة**:
          1. الحدّ المحفوظ (`acknowledgment_boundary`) — نفس المعاملة ⇒ مفيش قراءة-ثم-
             كتابة متسابقة مع `commit_batch_outcomes` (اللي بيبدأ بنفس الأمر).
          2. رفض لو `processed_updates` فيه الصف (سبق حسمه/نجح).
          3. رفض لو `update_id <= الحدّ` (متأكَّد عند تيليجرام بالفعل).
          4. رفض لو مفيش صف `update_failures` مطابق (تحديث ماوصلناش/مش فاشل).
          5. رفض لو فئة الفشل بره `_SKIPPABLE_OUTCOMES` (القائمة المغلقة).
          6. إدخال سجل تدقيق واحد (الفهرس الفريد يمنع أي تكرار/تزامن).
          7. كتابة `processed_updates.outcome = operator_skipped`.
        الـ commit بيغطّي (6)+(7) معًا؛ أي فشل ⇒ rollback للاتنين. `update_failures`
        **مايتلمسش** ⇒ دليل الفشل الأصلي محفوظ.

        بترجّع رمزًا حتميًا من `SKIP_*`.
        """
        from . import update_outcomes as _uo

        conn = self._conn
        conn.execute("BEGIN IMMEDIATE")
        try:
            current = self._get_polling_lifecycle_in_txn(conn)
            boundary, boundary_lifecycle = self._boundary_and_lifecycle_in_txn(conn)
            # A completed row in either lifecycle means the operator has nothing to
            # skip here. Previous-lifecycle NULL/failure rows are handled below with
            # their original lifecycle identity.
            if conn.execute(
                "SELECT 1 FROM processed_updates WHERE update_id=? AND lifecycle=?",
                (int(update_id), current),
            ).fetchone():
                conn.rollback()
                return self.SKIP_ALREADY_RESOLVED
            failure = conn.execute(
                "SELECT outcome, lifecycle FROM update_failures "
                "WHERE update_id=? AND lifecycle=?",
                (int(update_id), current),
            ).fetchone()
            if failure is None:
                failure = conn.execute(
                    "SELECT outcome, lifecycle FROM update_failures "
                    "WHERE update_id=? ORDER BY lifecycle DESC LIMIT 1",
                    (int(update_id),),
                ).fetchone()
            if failure is None:
                conn.rollback()
                return self.SKIP_UNKNOWN_UPDATE
            failure_lifecycle = int(failure["lifecycle"])
            prior = failure["outcome"]
            if prior not in self._SKIPPABLE_OUTCOMES:
                conn.rollback()
                return self.SKIP_NOT_SKIPPABLE
            if failure_lifecycle == current:
                if (
                    boundary is not None
                    and boundary_lifecycle == current
                    and int(update_id) <= boundary
                ):
                    conn.rollback()
                    return self.SKIP_ALREADY_ACKNOWLEDGED
            cur = conn.execute(
                "INSERT OR IGNORE INTO update_resolutions("
                "update_id, action, prior_outcome, reason, actor_id, created_at, lifecycle) "
                "VALUES(?, ?, ?, ?, ?, ?, ?)",
                (
                    int(update_id),
                    self.SKIP_RESOLUTION_ACTION,
                    prior,
                    reason,
                    int(actor_id),
                    now,
                    failure_lifecycle,
                ),
            )
            if cur.rowcount != 1:
                conn.rollback()
                return self.SKIP_ALREADY_RESOLVED
            if failure_lifecycle == current:
                conn.execute(
                    "INSERT INTO processed_updates"
                    "(update_id, processed_at, outcome, lifecycle) "
                    "VALUES(?, ?, ?, ?) "
                    "ON CONFLICT(update_id, lifecycle) DO UPDATE SET outcome=excluded.outcome "
                    "WHERE processed_updates.lifecycle=excluded.lifecycle",
                    (int(update_id), now, _uo.OPERATOR_SKIPPED, current),
                )
            self._set_setting_nocommit(self.POLLING_LAST_ACTIVITY_AT_KEY, now)
            conn.commit()
            return self.SKIP_OK
        except Exception:
            conn.rollback()
            raise

    # -------------------------------------------- OHB2-F01-L2: صفوف قديمة (NULL)
    def _legacy_resolution_in_txn(
        self, update_id: int, lifecycle: int | None = None
    ) -> bool:
        """فيه قرار مشغّل مسجّل (append-only) في الدورة المطلوبة؟

        المصدر الدائم للحالة المحسومة هو `update_resolutions` نفسه — **مش** الصف في
        `processed_updates` (الصف ممكن يتقلّم بعد ما الحدّ يعدّيه). عشان كده الفحص ما
        بيعتمدش على وجود الصف (OHB2-F01-L2/B).
        """
        target = self.get_polling_lifecycle() if lifecycle is None else int(lifecycle)
        return (
            self._conn.execute(
                "SELECT 1 FROM update_resolutions "
                "WHERE update_id=? AND action=? AND lifecycle=? LIMIT 1",
                (int(update_id), self.SKIP_RESOLUTION_ACTION, target),
            ).fetchone()
            is not None
        )

    def _legacy_resolution_lifecycle_in_txn(
        self, update_id: int, lifecycle: int | None = None
    ) -> int | None:
        target = self.get_polling_lifecycle() if lifecycle is None else int(lifecycle)
        row = self._conn.execute(
            "SELECT lifecycle FROM update_resolutions "
            "WHERE update_id=? AND action=? AND lifecycle=? LIMIT 1",
            (int(update_id), self.SKIP_RESOLUTION_ACTION, target),
        ).fetchone()
        return int(row["lifecycle"]) if row is not None else None

    def _any_resolution_lifecycle_in_txn(self, update_id: int) -> int | None:
        row = self._conn.execute(
            "SELECT lifecycle FROM update_resolutions "
            "WHERE update_id=? AND action=? ORDER BY lifecycle DESC LIMIT 1",
            (int(update_id), self.SKIP_RESOLUTION_ACTION),
        ).fetchone()
        return int(row["lifecycle"]) if row is not None else None

    def _legacy_outcome_in_txn(self, update_id: int, lifecycle: int) -> str:
        """نتيجة صف قديم (بلا نتيجة في `processed_updates`) — بأسبقية صريحة:

        1. قرار مشغّل مسجّل ⇒ `operator_skipped` (مؤهّل).
        2. **فئة فشل حقيقية** محفوظة في `update_failures` (`failed_permanent`/
           `failed_transient`/أي قيمة مخزّنة غير مشتقّة) ⇒ **هي اللي تغلب**، بلا أي
           إعادة كتابة ⇒ دليل التصنيف الأصلي محفوظ (OHB2-F01-L2/M1).
        3. وإلا ⇒ `legacy_null` (غير مؤهّل).

        الفئات **المشتقّة آليًا** (`partial_or_unknown` من غياب النتيجة، و`legacy_null`
        نفسها) **مش** دليل فشل ⇒ مايغلبوش الحالة القديمة (D5 بيصنّفها `legacy_null`).
        """
        from . import update_outcomes as _uo

        if self._legacy_resolution_in_txn(update_id, lifecycle):
            return _uo.OPERATOR_SKIPPED
        row = self._conn.execute(
            "SELECT outcome FROM update_failures WHERE update_id=? AND lifecycle=?",
            (int(update_id), int(lifecycle)),
        ).fetchone()
        if row is not None and row["outcome"] not in (
            _uo.PARTIAL_OR_UNKNOWN,
            _uo.LEGACY_NULL,
            None,
            "",
        ):
            return row["outcome"]
        return _uo.LEGACY_NULL

    def record_legacy_null_resolution(
        self, update_id: int, *, reason: str, actor_id: int, now: str
    ) -> str:
        """قرار مشغّل صريح على **صف قديم بلا نتيجة** (`processed_updates.outcome IS NULL`).

        الصفوف دي سابقة لعمود `outcome`، ومصدرها **غير معروف**: ممكن المعالجة نجحت، أو
        فشلت، أو ضاعت (نافذة الفقد قبل P1). عشان كده:
        - **مفيش replay ولا إعادة تنفيذ** لأي handler.
        - **مفيش ادّعاء نجاح**: `processed_updates.outcome` بيفضل **NULL** (دليل تاريخي)،
          والقرار بيتسجّل في `update_resolutions` بس (`prior_outcome='legacy_null'`).
        - `update_failures` المشتقّ (لو موجود بـ`partial_or_unknown`) بيتصنّف `legacy_null`
          **من غير** مسّ `reason` أو `failed_at`، ومفيش صف جديد بيتولّد.

        كل ده جوه `BEGIN IMMEDIATE` واحدة: قراءة الحدّ + إعادة فحص الأهلية + سجل التدقيق.
        الفهرس الفريد على `(update_id, action)` بيمنع أي قرار مكرّر/متزامن، وأي فشل ⇒ rollback.

        بترجّع رمزًا حتميًا من `LEGACY_SKIP_*` / `SKIP_*`.
        """
        from . import update_outcomes as _uo

        conn = self._conn
        conn.execute("BEGIN IMMEDIATE")
        try:
            current = self._get_polling_lifecycle_in_txn(conn)
            boundary, boundary_lifecycle = self._boundary_and_lifecycle_in_txn(conn)
            processed = conn.execute(
                "SELECT outcome, lifecycle FROM processed_updates "
                "WHERE update_id=? AND lifecycle=?",
                (int(update_id), current),
            ).fetchone()
            if processed is None:
                processed = conn.execute(
                    "SELECT outcome, lifecycle FROM processed_updates "
                    "WHERE update_id=? ORDER BY lifecycle DESC LIMIT 1",
                    (int(update_id),),
                ).fetchone()
            if processed is None:
                conn.rollback()
                return self.SKIP_UNKNOWN_UPDATE
            row_lifecycle = int(processed["lifecycle"])
            if processed["outcome"] is not None:
                conn.rollback()
                return self.LEGACY_SKIP_NOT_LEGACY
            if (
                row_lifecycle == current
                and boundary is not None
                and boundary_lifecycle == current
                and int(update_id) <= boundary
            ):
                conn.rollback()
                return self.SKIP_ALREADY_ACKNOWLEDGED
            cur = conn.execute(
                "INSERT OR IGNORE INTO update_resolutions("
                "update_id, action, prior_outcome, reason, actor_id, created_at, lifecycle) "
                "VALUES(?, ?, ?, ?, ?, ?, ?)",
                (
                    int(update_id),
                    self.SKIP_RESOLUTION_ACTION,
                    _uo.LEGACY_NULL,
                    reason,
                    int(actor_id),
                    now,
                    row_lifecycle,
                ),
            )
            if cur.rowcount != 1:
                conn.rollback()
                return self.SKIP_ALREADY_RESOLVED
            conn.execute(
                "UPDATE update_failures SET outcome=? "
                "WHERE update_id=? AND outcome=? AND lifecycle=?",
                (_uo.LEGACY_NULL, int(update_id), _uo.PARTIAL_OR_UNKNOWN, row_lifecycle),
            )
            self._set_setting_nocommit(self.POLLING_LAST_ACTIVITY_AT_KEY, now)
            conn.commit()
            return self.LEGACY_SKIP_OK
        except Exception:
            conn.rollback()
            raise

    def list_legacy_null_rows(self, boundary: int | None, limit: int = 10) -> list:
        """صفوف قديمة (`outcome IS NULL`) **غير محسومة** بعد الحدّ — قراءة فقط.

        بترجّع `update_id` + وقت التسجيل + فئة/سبب الفشل المشتقّ (لو موجود). مفيش أي
        محتوى رسائل ولا معرّفات مستخدمين.
        """
        current = self.get_polling_lifecycle()
        sql = (
            "SELECT p.update_id AS update_id, p.lifecycle AS lifecycle, "
            "       p.processed_at AS processed_at, "
            "       f.outcome AS failure_outcome, f.reason AS failure_reason "
            "FROM processed_updates p "
            "LEFT JOIN update_failures f "
            "  ON f.update_id = p.update_id AND f.lifecycle = p.lifecycle "
            "WHERE p.outcome IS NULL "
            "  AND NOT EXISTS ("
            "    SELECT 1 FROM update_resolutions r "
            "    WHERE r.update_id = p.update_id AND r.action = 'skip' "
            "      AND r.lifecycle = p.lifecycle"
            "  )"
        )
        params: list = []
        if boundary is not None:
            sql += " AND (p.lifecycle<>? OR p.update_id > ?)"
            params.extend([current, int(boundary)])
        sql += " ORDER BY p.update_id ASC LIMIT ?"
        params.append(int(limit))
        return list(self._conn.execute(sql, params).fetchall())

    def count_legacy_null_rows(self, boundary: int | None) -> int:
        """عدد الصفوف القديمة غير المحسومة (الحالية بعد الحدّ + السابقة)."""
        current = self.get_polling_lifecycle()
        sql = (
            "SELECT COUNT(*) AS n FROM processed_updates p "
            "WHERE p.outcome IS NULL "
            "AND NOT EXISTS ("
            "  SELECT 1 FROM update_resolutions r "
            "  WHERE r.update_id = p.update_id AND r.action = 'skip' "
            "    AND r.lifecycle = p.lifecycle"
            ")"
        )
        params: list = []
        if boundary is not None:
            sql += " AND (p.lifecycle<>? OR p.update_id > ?)"
            params.extend([current, int(boundary)])
        return int(self._conn.execute(sql, params).fetchone()["n"])

    def _classify_legacy_null_failures_nocommit(self) -> int:
        """D5: تصنيف صفوف `update_failures` المشتقّة للصفوف القديمة كـ`legacy_null`.

        بيمسّ **بس** الفئة المشتقّة آليًا `partial_or_unknown` (اللي بتتولّد من غياب
        النتيجة، مش من فشل حقيقي) واللي ليها صف `processed_updates` بـNULL.
        `reason` و`failed_at` **مايتغيّرش**، ومفيش صف جديد بيتولّد. idempotent.
        """
        from . import update_outcomes as _uo

        # كل الدورات: الفشل المشتقّ لصف NULL في **نفس** الدورة. لا نلمس دورة أخرى.
        pending = self._conn.execute(
            "SELECT 1 FROM update_failures f "
            "JOIN processed_updates p "
            "  ON p.update_id = f.update_id AND p.lifecycle = f.lifecycle "
            "WHERE f.outcome=? AND p.outcome IS NULL LIMIT 1",
            (_uo.PARTIAL_OR_UNKNOWN,),
        ).fetchone()
        if pending is None:
            return 0
        cur = self._conn.execute(
            "UPDATE update_failures SET outcome=? "
            "WHERE outcome=? AND EXISTS ("
            "  SELECT 1 FROM processed_updates p "
            "  WHERE p.update_id = update_failures.update_id "
            "    AND p.lifecycle = update_failures.lifecycle "
            "    AND p.outcome IS NULL"
            ")",
            (_uo.LEGACY_NULL, _uo.PARTIAL_OR_UNKNOWN),
        )
        return cur.rowcount

    def log_legacy_null_summary(self) -> int:
        """D6: تحذير عند الفتح بعدد الصفوف القديمة المعلّقة — بلا أي بيانات حساسة."""
        count = self.count_legacy_null_rows(self.get_acknowledgment_boundary())
        if count:
            log.warning(
                "صفوف تحديث قديمة بلا نتيجة (legacy NULL) بعد حدّ الإقرار: %d — "
                "محتاجة قرار مشغّل صريح عبر /updates_skip_legacy. مفيش إعادة تنفيذ تلقائية.",
                count,
            )
        return count

    # OHB2-F01-L2/A: صف الفشل **مش معلّق** لو:
    #   - عليه قرار مشغّل مسجّل (محسوم ⇒ مش مستني إجراء)، أو
    #   - ليه صف `processed_updates` بـNULL (صف قديم ⇒ بيتعرض في قسمه المخصص).
    # الشرط بيتفعّل بـ`outstanding_only=True` من `/updates_status` بس، عشان أي مستدعي
    # تاني (أو اختبار قديم) يفضل شايف نفس السلوك السابق.
    _NOT_OUTSTANDING_SQL = (
        " AND NOT EXISTS ("
        "   SELECT 1 FROM update_resolutions r "
        "   WHERE r.update_id = update_failures.update_id "
        "     AND r.lifecycle = update_failures.lifecycle"
        " )"
        " AND NOT EXISTS ("
        "   SELECT 1 FROM processed_updates p"
        "   WHERE p.update_id = update_failures.update_id AND p.outcome IS NULL"
        "     AND p.lifecycle = update_failures.lifecycle"
        " )"
    )

    def list_outstanding_update_failures(
        self, boundary: int | None, limit: int = 20, *, outstanding_only: bool = False
    ) -> list:
        """صفوف الفشل **بعد** الحدّ (مرتّبة بالمعرّف) — قراءة فقط، بدون أي محتوى رسائل."""
        current = self.get_polling_lifecycle()
        sql = (
            "SELECT update_id, lifecycle, outcome, reason, failed_at "
            "FROM update_failures WHERE ("
            " (lifecycle=?"
        )
        params: list = [current]
        if boundary is not None:
            sql += " AND update_id > ?"
            params.append(int(boundary))
        sql += (
            ") OR (lifecycle<>? AND NOT EXISTS ("
            "  SELECT 1 FROM update_resolutions r "
            "  WHERE r.update_id = update_failures.update_id "
            "    AND r.action = 'skip' "
            "    AND r.lifecycle = update_failures.lifecycle"
            ")))"
        )
        params.append(current)
        if outstanding_only:
            sql += self._NOT_OUTSTANDING_SQL
        sql += " ORDER BY update_id ASC LIMIT ?"
        params.append(int(limit))
        return list(self._conn.execute(sql, tuple(params)).fetchall())

    def count_outstanding_update_failures(
        self, boundary: int | None, *, outstanding_only: bool = False
    ) -> int:
        """عدد صفوف الفشل (الحالية بعد الحدّ + السابقة غير المحسومة)."""
        current = self.get_polling_lifecycle()
        sql = (
            "SELECT COUNT(*) AS n FROM update_failures WHERE ("
            " (lifecycle=?"
        )
        params: list = [current]
        if boundary is not None:
            sql += " AND update_id > ?"
            params.append(int(boundary))
        sql += (
            ") OR (lifecycle<>? AND NOT EXISTS ("
            "  SELECT 1 FROM update_resolutions r "
            "  WHERE r.update_id = update_failures.update_id "
            "    AND r.action = 'skip' "
            "    AND r.lifecycle = update_failures.lifecycle"
            ")))"
        )
        params.append(current)
        if outstanding_only:
            sql += self._NOT_OUTSTANDING_SQL
        row = self._conn.execute(sql, tuple(params)).fetchone()
        return int(row["n"]) if row is not None else 0

    def list_recent_update_resolutions(self, limit: int = 5) -> list:
        """آخر قرارات المشغّل (كل الدورات) — قراءة فقط."""
        return list(
            self._conn.execute(
                "SELECT update_id, lifecycle, action, prior_outcome, created_at, actor_id "
                "FROM update_resolutions ORDER BY id DESC LIMIT ?",
                (int(limit),),
            ).fetchall()
        )

    def is_update_acknowledgment_eligible(self, update_id: int) -> bool:
        """هل التحديث مؤهّل للإقرار؟ (fail-closed: أي نتيجة غير مؤهّلة أو NULL ⇒ False)."""
        from . import update_outcomes as _uo

        return _uo.is_ack_eligible(self.update_outcome(update_id))

    def acknowledgment_boundary(self, received_ids: list[int]) -> int | None:
        """أطول بادئة مؤهّلة بترتيب الاستقبال ⇒ معرّف آخر تحديث مؤهّل (أو None).

        بتحسب النتائج من `processed_updates.outcome` **المُـcommit**، فحدّ الإقرار مبني على
        دليل دائم مش على رجوع الـ handler. البادئة بتتوقف عند أول تحديث غير مؤهّل.
        """
        from . import update_outcomes as _uo

        outcomes = {uid: self.update_outcome(uid) for uid in received_ids}
        return _uo.acknowledgment_boundary(received_ids, outcomes)

    def commit_batch_outcomes(
        self,
        outcomes: list[tuple[int, str]],
        now: str,
        *,
        lifecycle: int | None = None,
    ) -> int | None:
        """يثبّت نتائج دفعة **و** الحدّ المحلي **في معاملة واحدة** (ذرّي/restart-safe).

        - `outcomes`: [(update_id, outcome), ...] **بترتيب الاستقبال**.
        - بيكتب كل نتيجة (نفس دلالات `mark_update_outcome`) + بيحسب حدّ الإقرار من
          **نفس الحالة داخل نفس المعاملة** + بيثبّت الحدّ في `settings` (مفتاح
          `acknowledgment_boundary`) — كله أو ولا حاجة.
        - بترجّع الحدّ الجديد (أو None)، وبيستخدمه أي مستدعي يستطلِع لاحقًا بـ
          `getUpdates(offset=boundary+1)`.

        **مش** إقرار تيليجرام: ده تسجيل محلي بس. الإقرار الفعلي بيحصل لما طلب
        `getUpdates` التالي يحمل موضع أعلى — وده مسؤولية حلقة الاستطلاع (بره نطاق
        التغيير ده؛ دلالات الـ offset/الإقرار متجمّدة).
        """
        from . import update_outcomes as _uo

        conn = self._conn
        conn.execute("BEGIN IMMEDIATE")
        try:
            current_lifecycle = self._get_polling_lifecycle_in_txn(conn)
            if lifecycle is not None and int(lifecycle) != current_lifecycle:
                # A reset happened while this batch was being processed. Do not write the
                # old batch into the new lifecycle; leave the offset untouched so Telegram
                # redelivers it and the normal dedupe path decides under the new lifecycle.
                conn.rollback()
                log.warning(
                    "R2-F01: دفعة تخص دورة حياة %s ≠ الحالية %s — مفيش تثبيت "
                    "(هتُعاد التسليم بأمان)",
                    lifecycle, current_lifecycle,
                )
                return None
            previous_outcomes = {
                _uo.PREVIOUS_LIFECYCLE_RESOLVED,
                _uo.PREVIOUS_LIFECYCLE_UNRESOLVED,
            }
            for update_id, outcome in outcomes:
                if outcome in previous_outcomes:
                    # دورة سابقة: لا تُكتب في الدورة الحالية ولا تشارك في حدّها.
                    continue
                if _uo.is_ack_eligible(outcome):
                    # OHB2-F01-L2: صف قديم حسمه المشغّل ⇒ القرار مسجّل في
                    # `update_resolutions` بس، و`processed_updates.outcome` بيفضل **NULL**
                    # (دليل تاريخي). بنعدّيه كمؤهّل للحدّ من غير أي كتابة على الصف —
                    # كتابة `operator_skipped` هنا كانت هتمحو حقيقة NULL.
                    if outcome == _uo.OPERATOR_SKIPPED and self._legacy_resolution_in_txn(
                        update_id, current_lifecycle
                    ):
                        continue
                    conn.execute(
                        "INSERT INTO processed_updates"
                        "(update_id, processed_at, outcome, lifecycle) "
                        "VALUES(?, ?, ?, ?) "
                        "ON CONFLICT(update_id, lifecycle) DO UPDATE SET outcome=excluded.outcome "
                        "WHERE processed_updates.lifecycle=excluded.lifecycle",
                        (int(update_id), now, outcome, current_lifecycle),
                    )
                    self._delete_update_claim_in_txn(
                        conn, current_lifecycle, update_id
                    )
                else:
                    # If another owner still holds a valid processing claim, this batch
                    # must not invent a failure row for its work in progress. The
                    # ineligible outcome still blocks the boundary.
                    if outcome == _uo.PARTIAL_OR_UNKNOWN and self._claim_exists_in_txn(
                        conn, current_lifecycle, update_id, now
                    ):
                        continue
                    # نفس قرار `mark_update_outcome`: الفشل **مايدخلش** `processed_updates`
                    # (مصدر الديدَب) ⇒ إعادة التسليم تنفّذ + الحدّ يتوقف عنده (fail-closed).
                    conn.execute(
                        "INSERT INTO update_failures"
                        "(update_id, outcome, reason, failed_at, lifecycle) "
                        "VALUES(?, ?, ?, ?, ?) "
                        # OHB2-F01/N1: هنا بنوصل بـ `reason=None` عمدًا (النتيجة نفسها مش
                        # بتشيل سبب). من غير `COALESCE` كان السبب اللي سجّله
                        # `record_update_failure` بيتمحى في نفس الدفعة ⇒ فقد دليل تشخيصي.
                        "ON CONFLICT(update_id, lifecycle) DO UPDATE SET "
                        "outcome=excluded.outcome, "
                        "reason=COALESCE(excluded.reason, update_failures.reason), "
                        "failed_at=excluded.failed_at "
                        "WHERE update_failures.lifecycle=excluded.lifecycle",
                        (int(update_id), outcome, None, now, current_lifecycle),
                    )
            current_outcomes = [
                (uid, outcome)
                for uid, outcome in outcomes
                if outcome not in previous_outcomes
            ]
            boundary = _uo.acknowledgment_boundary(
                [uid for uid, _ in current_outcomes],
                {uid: self._outcome_in_txn(uid) for uid, _ in current_outcomes},
            )
            if boundary is not None:
                unresolved = self._previous_unresolved_ids_in_txn(conn, boundary)
                if unresolved:
                    # Telegram has one offset: advancing past an unresolved old id would
                    # either lose its retry or skip a future lower new id. Fail closed.
                    self._record_polling_diagnostic_in_txn(
                        conn,
                        "previous_unresolved_collision",
                        int(unresolved[0]),
                        "دورة سابقة unresolved عند/قبل الحدّ؛ الحدّ مااتقدّمش. "
                        "حلّ الصف القديم أو استخدم إجراء تدوير آمن قبل المتابعة.",
                        now,
                    )
                    log.warning(
                        "R2-F01: unresolved previous-lifecycle update %s يمنع تقديم الحدّ "
                        "إلى %s — fail-closed (راجع /updates_status).",
                        unresolved[0],
                        boundary,
                    )
                    boundary = None
            effective_boundary = boundary
            if boundary is not None:
                # OHB2-STAGE2 (D4/monotonicity): الحدّ **مايتراجعش داخل نفس الدورة**.
                # بعد reset الحدّ القديم مالوش دورة حياة حالية ⇒ يبدأ حدّ جديد من الأقل.
                current_boundary, current_boundary_lifecycle = (
                    self._boundary_and_lifecycle_in_txn(conn)
                )
                if current_boundary_lifecycle != current_lifecycle:
                    current_boundary = None
                if current_boundary is None or int(boundary) > current_boundary:
                    conn.execute(
                        "INSERT INTO settings(key, value) VALUES(?, ?) "
                        "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                        (self.ACK_BOUNDARY_KEY, str(int(boundary))),
                    )
                    conn.execute(
                        "INSERT INTO settings(key, value) VALUES(?, ?) "
                        "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                        (self.ACK_BOUNDARY_LIFECYCLE_KEY, str(current_lifecycle)),
                    )
                    effective_boundary = boundary
                else:
                    effective_boundary = current_boundary
            self._set_setting_nocommit(self.POLLING_LAST_ACTIVITY_AT_KEY, now)
            conn.commit()
            return effective_boundary
        except Exception:
            conn.rollback()
            raise

    def _outcome_in_txn(self, update_id: int) -> str | None:
        from . import update_outcomes as _uo

        current = self._get_polling_lifecycle_in_txn(self._conn)
        resolution = self._conn.execute(
            "SELECT 1 FROM update_resolutions "
            "WHERE update_id=? AND action=? AND lifecycle=? LIMIT 1",
            (int(update_id), self.SKIP_RESOLUTION_ACTION, current),
        ).fetchone()
        if resolution is not None:
            return _uo.OPERATOR_SKIPPED
        row = self._conn.execute(
            "SELECT outcome FROM processed_updates WHERE update_id=? AND lifecycle=?",
            (int(update_id), current),
        ).fetchone()
        if row is not None:
            if row["outcome"] is not None:
                return row["outcome"]
            return self._legacy_outcome_in_txn(update_id, current)
        failure = self._conn.execute(
            "SELECT outcome FROM update_failures WHERE update_id=? AND lifecycle=?",
            (int(update_id), current),
        ).fetchone()
        if failure is not None:
            return failure["outcome"]
        previous = self._previous_lifecycle_state_in_txn(self._conn, update_id)
        if previous == "resolved":
            return _uo.PREVIOUS_LIFECYCLE_RESOLVED
        if previous == "unresolved":
            return _uo.PREVIOUS_LIFECYCLE_UNRESOLVED
        return None

    def get_acknowledgment_boundary(self) -> int | None:
        """الحدّ المحلي المُثبَّت **لدورة الحياة الحالية** (None لو مفيش).

        الحدّ من دورة حياة قديمة **مش** صالح للدورة الجديدة: بنتجاهله (ونسجّل تحذير)
        عشان أول تحديث برقم أقل بعد reset يقدر يتقدّم. الصفوف القديمة نفسها تفضل
        بلوكليست في `processed_updates`/`update_failures`/`update_resolutions`.
        """
        raw = self.get_setting(self.ACK_BOUNDARY_KEY)
        if raw is None:
            return None
        try:
            boundary = int(raw)
        except (TypeError, ValueError):
            log.warning("R2-F01: حدّ الإقرار المحفوظ تالف — بيتجاهل (فشل آمن)")
            return None
        lifecycle_raw = self.get_setting(self.ACK_BOUNDARY_LIFECYCLE_KEY)
        try:
            boundary_lifecycle = (
                int(lifecycle_raw) if lifecycle_raw is not None else 0
            )
        except (TypeError, ValueError):
            log.warning("R2-F01: دورة حياة حدّ الإقرار تالفة — الحدّ بيتجاهل (فشل آمن)")
            return None
        current = self.get_polling_lifecycle()
        if boundary_lifecycle != current:
            log.warning(
                "R2-F01: حدّ الإقرار (%s) تابع لدورة حياة %s ≠ الحالية %s — "
                "بيتجاهل لحد ما الدورة الجديدة تثبت حدّها",
                boundary, boundary_lifecycle, current,
            )
            return None
        return boundary

    def prune_processed_updates(
        self, keep: int | None = None, boundary: int | None = None
    ) -> int:
        """يقلّم سجل التحديثات المعالَجة بأمان اعتمادًا على **حدّ الإقرار** (Stage 3).

        قاعدة السلامة: صفوف `update_id <= boundary` **مايحتاجهاش** الديدَب بعد كده، لأن حلقة
        الاستطلاع بتستأنف من `boundary+1` (والحدّ مونوتوني) ⇒ تيليجرام **مش** هيعيد تسليمها.
        صفوف `> boundary` (الذيل غير المؤكَّد) بتفضل دايمًا (احتمال إعادة تسليم بعد انهيار).

        - `boundary is None` (مفيش إقرار مؤكَّد إطلاقًا) ⇒ **no-op**: ممكن إعادة تسليم أي حاجة.
        - `keep is None` ⇒ مفيش سقف إضافي: بنشيل **كل** الصفوف `<= boundary`.
        - `keep` (عدد صحيح) ⇒ بنسيب أحدث `keep` صف **من اللي `<= boundary`** بس.

        بترجّع عدد الصفوف المشالة.
        """
        if boundary is None:
            return 0
        lifecycle = self.get_polling_lifecycle()
        # بنرتّب بـ (processed_at, update_id): update_id هو الترتيب الطبيعي للتحديثات،
        # وبنضمّه مع الوقت لتفادي أي التباس لو الساعة اتأخّرت.
        # صفوف الدورات السابقة **ما تتقلّمش**: هي البلوكليست اللي بيمنع إعادة تنفيذ
        # تحديث قديم لو تيليجرام أعاد رقمًا قديمًا بعد reset.
        if keep is None:
            cur = self._conn.execute(
                "DELETE FROM processed_updates WHERE update_id <= ? AND lifecycle=?",
                (int(boundary), lifecycle),
            )
        else:
            cur = self._conn.execute(
                "DELETE FROM processed_updates WHERE update_id <= ? AND lifecycle=? "
                "AND update_id NOT IN ("
                "  SELECT update_id FROM processed_updates "
                "  WHERE update_id <= ? AND lifecycle=? "
                "  ORDER BY processed_at DESC, update_id DESC LIMIT ?"
                ")",
                (int(boundary), lifecycle, int(boundary), lifecycle, int(keep)),
            )
        self._conn.commit()
        return cur.rowcount if cur.rowcount and cur.rowcount > 0 else 0

    def count_processed_updates(self) -> int:
        row = self._conn.execute("SELECT COUNT(*) AS n FROM processed_updates").fetchone()
        return int(row["n"]) if row else 0

    def take_awaiting(
        self, telegram_id: int, now: datetime | None = None
    ) -> tuple[str | None, str | None, str | None]:
        """يقرأ حالة التوجيه ويستهلكها (أو يجدّدها لو route) في معاملة ذرّية واحدة.

        بيرجّع (conversation_id, kind, title). الحالات اللي لمرة واحدة لو انتهت مهلتها
        بتتمسح ويرجّع kind="expired". `route` المستمر لا ينتهي بالمهلة وبيتجدّد وقته فقط.
        BEGIN IMMEDIATE بياخد قفل الكتابة قبل القراءة، فرسالتين متزامنتين ما يقدروش
        ياخدوا نفس الحالة المستهلكة.
        """
        now = now or datetime.now(timezone.utc)
        conn = self._conn
        conn.execute("BEGIN IMMEDIATE")
        try:
            row = conn.execute(
                "SELECT awaiting_conversation_id, awaiting_kind, awaiting_at, awaiting_title "
                "FROM user_state WHERE telegram_id=?",
                (telegram_id,),
            ).fetchone()
            result: tuple[str | None, str | None, str | None] = (None, None, None)
            if row and row["awaiting_kind"]:
                kind = row["awaiting_kind"]
                since = _parse_iso(row["awaiting_at"])
                if kind == "route":
                    # التوجيه المستمر ما بينتهيش بالمهلة؛ بنحدّث الطابع للتوافق/التشخيص.
                    conn.execute(
                        "UPDATE user_state SET awaiting_at=? WHERE telegram_id=?",
                        (now.isoformat(), telegram_id),
                    )
                    result = (row["awaiting_conversation_id"], kind, row["awaiting_title"])
                elif since is None or now - since > AWAITING_TTL:
                    conn.execute(
                        "UPDATE user_state SET awaiting_conversation_id=NULL, awaiting_kind=NULL, "
                        "awaiting_at=NULL, awaiting_title=NULL WHERE telegram_id=?",
                        (telegram_id,),
                    )
                    result = (None, "expired", None)
                else:
                    conn.execute(
                        "UPDATE user_state SET awaiting_conversation_id=NULL, awaiting_kind=NULL, "
                        "awaiting_at=NULL, awaiting_title=NULL WHERE telegram_id=?",
                        (telegram_id,),
                    )
                    result = (row["awaiting_conversation_id"], kind, row["awaiting_title"])
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        return result

    def get_awaiting(self, telegram_id: int) -> tuple[str | None, str | None]:
        row = self._conn.execute(
            "SELECT awaiting_conversation_id, awaiting_kind FROM user_state WHERE telegram_id=?",
            (telegram_id,),
        ).fetchone()
        if not row:
            return None, None
        return row["awaiting_conversation_id"], row["awaiting_kind"]

    # ------------------------------------------------------------------- outbox
    def add_outbox(
        self,
        conversation_id: str,
        chat_id: int,
        text: str,
        now: str,
        telegram_message_id: int | None = None,
    ) -> int:
        """يسجّل البرومت في الصندوق (status='pending') قبل أي محاولة إرسال."""
        message_ids = (
            (telegram_message_id,)
            if isinstance(telegram_message_id, int)
            and not isinstance(telegram_message_id, bool)
            and telegram_message_id > 0
            else ()
        )
        parts = ((telegram_message_id, text),) if message_ids else ((None, text),)
        cur = self._conn.execute(
            "INSERT INTO outbox"
            "(conversation_id, chat_id, text, status, created_at, updated_at,"
            " telegram_message_ids, telegram_message_parts) VALUES(?, ?, ?, ?, ?, ?, ?, ?)",
            (
                conversation_id, chat_id, text, OUTBOX_PENDING, now, now,
                _encode_telegram_message_ids(message_ids),
                _encode_telegram_message_parts(parts),
            ),
        )
        self._conn.commit()
        return int(cur.lastrowid)

    def add_or_group_outbox(
        self,
        conversation_id: str,
        chat_id: int,
        text: str,
        now: str,
        window: timedelta | None = None,
        client_ref: str | None = None,
        reengage: bool = False,
        update_id: int | None = None,
        consume_awaiting: tuple[int, str] | None = None,
        telegram_message_id: int | None = None,
        reply_to_message_id: int | None = None,
        expected_routing: tuple[int, str] | None = None,
        consume_expired: bool = False,
        block_on_attachment_state: int | None = None,
        attachment_batch_id: str | None = None,
    ) -> int:
        """تجميع (NEW-04): سجل 'pending' واحد يمثّل دفعة البرومت المعلّقة.

        - رسالة عادية (بدون `reply_to_message_id`) تنضم لأحدث سجل 'pending' لنفس
          `(conversation_id, chat_id)` إذا كانت **داخل** `GROUP_WINDOW` (2s) من
          `created_at` (أول رسالة)، وبشرط أن يكون السجل من نفس مصدر البوت
          (`client_ref=None`). الانضمام **لا يمدّد** المهلة (R3).
        - رسالة ردّ صريح (`reply_to_message_id`) تنضم للسجل الذي يحتوي الرسالة الأصلية
          حتى خارج النافذة (NEW-02)، ولا تُدمج بالوقت في سجل لا يحتوي هدف الردّ.
        - بدون هذه الشروط: سجل 'pending' جديد.

        الوجهة = (conversation_id, chat_id). العملية كلها جوه BEGIN IMMEDIATE عشان
        القبول والتحقق من العلاقة والتحديث/الإدراج يحصلوا ذرّيًّا. بنرجّع id السجل.

        OHB2-07 (idempotency): لو `client_ref` اتزوّد وفيه سجل موجود بنفس
        (conversation_id, chat_id, client_ref)، بنرجّع الـ id بتاعه من غير أي كتابة —
        فإعادة إرسال نفس العملية (double-tap / إعادة محاولة بعد انقطاع الرد) ما بتعملش
        برومت مكرّر.

        OHB2-AUDIT-FIX-01 (سباق إحياء الحذف): `reengage=True` معناه «المستخدم تفاعل صريح
        **دلوقتي**» — مش «عملية بدأت قبل الحذف وخلصت بعده». العملية اللي بتحمل `client_ref`
        (مصدرها طلبات العميل: الـ POST ممكن يخلص بعد الحذف بسبب await الشبكة) **عمرها ما
        تحيي** شات متشاهد: بنرفضها (نرجّع 0، بدون أي كتابة) من غير ما نشيل الشاهد. ده يمنع
        الـ POST المتأخّر (أو إعادة المحاولة/الضغط المزدوج) من إحياء شات اتحذف. العمليات من
        غير `client_ref` (مسار البوت) زي ما هي: الصريح (`reengage=True`) يشيل الشاهد، وغير
        الصريح يُرفض. الفحص كله جوه BEGIN IMMEDIATE ⇒ محصّن ضد حذف متزامن.

        P1 (OHB2-ONE-SHOT-CRASH): `consume_awaiting=(telegram_id, expected_kind)` بيخلّي
        **استهلاك حالة انتظار لمرة واحدة** (reply) يحصل **جوه نفس المعاملة** اللي بتكتب
        السجل الدائم. لو الحالة اتغيّرت/انتهت/مستهلكة، بنرجّع 0 من غير أي كتابة (ما
        نستهلكش حالة مش متوقّعة). لو العملية فشلت، الاتنين يتراجعوا معًا ⇒ مفيش نافذة فقد
        (الحالة تفضل قائمة فإعادة التسليم تنفّذ).

        `telegram_message_id` اختياري: معرّف رسالة المالك الأصلية المطلوب حذفها بعد نجاح
        التسليم. عند التجميع بنضمّه لقائمة السجل بدل ما نضيّع رسالة من دفعة سريعة.

        NEW-02 safety: كل جزء له `telegram_message_id` فريد، والتكرار لا يضيف نصًا أو
        معرّفًا ثانيًا. تنظيف السجل يظل مقيّدًا بـ IDs الخاصة به فقط.

        عند `expected_routing`، نتحقق داخل معاملة القبول أن آخر شات محفوظ ما زال هو
        الهدف المتوقّع؛ تغيير الاختيار أثناء التحضير يرفض الطلب (0) بلا صف outbox.

        OHB2-DEF001-POST-AUDIT (F-5): `block_on_attachment_state=<telegram_id>` يفعّل
        **فحصًا ذرّيًا** لحالة المرفقات عند حدّ القبول نفسه: يعيد تصنيف التوجيه للمحادثة
        الهدف **داخل نفس `BEGIN IMMEDIATE`** اللي بيكتب سجل الـoutbox. أي دفعة حاجبة
        (live/expired/unresolved/terminal) ⇒ rollback + `AttachmentStateChangedAtAcceptance`
        (بلا صفّ outbox وبلا استهلاك awaiting). ده يقفل سباق «دفعة مرفقات اتعملت بعد
        التصنيف المبكّر وقبل القبول»: قبول الدفعة (`accept_attachment_item_into_new_batch`)
        كمان `BEGIN IMMEDIATE` ⇒ الاتنين متسلسلين.
        """
        effective_window = window if window is not None else GROUP_WINDOW
        conn = self._conn
        conn.execute("BEGIN IMMEDIATE")
        try:
            # P1 (إغلاق سباق التزامن): الحاجز في group=-1 فحص قراءة، فنداءين متزامنين لنفس
            # `update_id` ممكن يوصلوا هنا الاتنين. الفحص جوه قفل الكتابة (`BEGIN IMMEDIATE`)
            # بيخلّي التاني يشوف «معالَج» ويرجع 0 (مفيش ازدواج). التزامن مُسلسَل: التاني
            # بياخد القفل بعد ما الأول يـcommit.
            if update_id is not None and self.update_is_processed(update_id):
                conn.rollback()
                return 0
            if block_on_attachment_state is not None:
                # OHB2-DEF001-POST-AUDIT (F-5): atomic final acceptance guard. The early
                # classification in `_handle_accompanying_text` is advisory; a concurrent
                # attachment acceptance (also BEGIN IMMEDIATE) may commit a pending batch
                # after it. Re-classify here, inside the same write transaction that
                # creates the outbox row, so the two cannot interleave.
                routing = self.classify_attachment_routing(
                    int(block_on_attachment_state),
                    now_iso=now,
                    chat_id=chat_id,
                    message_id=telegram_message_id,
                    target_conversation_ids={conversation_id},
                )
                own_batch = (
                    attachment_batch_id is not None
                    and routing.state is AttachmentRoutingState.LIVE
                    and len(routing.live_batches) == 1
                    and routing.live_batches[0].batch_id == attachment_batch_id
                ) or (
                    attachment_batch_id is not None
                    and routing.state is AttachmentRoutingState.UNRESOLVED
                    and any(
                        batch.batch_id == attachment_batch_id
                        for batch in routing.unresolved_batches
                    )
                )
                if routing.state not in (
                    AttachmentRoutingState.NONE,
                    AttachmentRoutingState.CANCELLED,
                ) and not own_batch:
                    conn.rollback()
                    raise AttachmentStateChangedAtAcceptance(routing.state)
            if attachment_batch_id is not None:
                # One outbox row owns one batch. Validate ownership, exact
                # conversation, a live pending batch, and fully stored items before
                # moving the batch to `dispatching` in this same transaction.
                if (
                    block_on_attachment_state is None
                    or not isinstance(attachment_batch_id, str)
                    or not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", attachment_batch_id)
                ):
                    conn.rollback()
                    return 0
                batch_row = conn.execute(
                    "SELECT * FROM attachment_batches WHERE batch_id=?",
                    (attachment_batch_id,),
                ).fetchone()
                if batch_row is None:
                    conn.rollback()
                    return 0
                batch = self._row_to_attachment_batch(batch_row)
                now_dt = _parse_iso(now)
                deadline = _attachment_batch_deadline(batch.t0)
                if (
                    batch.telegram_id != int(block_on_attachment_state)
                    or batch.conversation_id != conversation_id
                    or batch.status
                    not in (ATTACHMENT_BATCH_PENDING, ATTACHMENT_BATCH_INTENT_RECORDED)
                    or now_dt is None
                    or deadline is None
                    or now_dt >= deadline
                ):
                    conn.rollback()
                    return 0
                existing = conn.execute(
                    "SELECT id FROM outbox WHERE attachment_batch_id=?",
                    (attachment_batch_id,),
                ).fetchone()
                if existing is not None:
                    conn.rollback()
                    return 0
                items = conn.execute(
                    "SELECT status, size_bytes, staging_token FROM attachment_items "
                    "WHERE batch_id=?",
                    (attachment_batch_id,),
                ).fetchall()
                if not items or any(
                    item["status"] != ATTACHMENT_ITEM_STORED
                    or isinstance(item["size_bytes"], bool)
                    or not isinstance(item["size_bytes"], int)
                    or item["size_bytes"] <= 0
                    or not isinstance(item["staging_token"], str)
                    or not item["staging_token"]
                    for item in items
                ):
                    conn.rollback()
                    return 0
                cur = conn.execute(
                    "UPDATE attachment_batches SET status=?, updated_at=? "
                    "WHERE batch_id=? AND telegram_id=? AND conversation_id=? "
                    "AND status IN (?,?)",
                    (
                        ATTACHMENT_BATCH_DISPATCHING,
                        now,
                        attachment_batch_id,
                        int(block_on_attachment_state),
                        conversation_id,
                        ATTACHMENT_BATCH_PENDING,
                        ATTACHMENT_BATCH_INTENT_RECORDED,
                    ),
                )
                if cur.rowcount != 1:
                    conn.rollback()
                    return 0
            if consume_awaiting is not None:
                # P1: استهلاك حالة الانتظار (لمرة واحدة) ذرّيًا مع كتابة السجل الدائم.
                tg_id, expected_kind = consume_awaiting
                arow = conn.execute(
                    "SELECT awaiting_kind, awaiting_at FROM user_state WHERE telegram_id=?",
                    (tg_id,),
                ).fetchone()
                if arow is None or arow["awaiting_kind"] != expected_kind:
                    conn.rollback()
                    return 0
                if self.awaiting_is_expired(_parse_iso(arow["awaiting_at"]), _parse_iso(now)):
                    if not consume_expired:
                        self._clear_awaiting_nocommit(tg_id)
                        conn.commit()
                        return 0
                    self._clear_awaiting_nocommit(tg_id)
            if expected_routing is not None:
                # F-07: the target was read before this transaction. Verify that the
                # persisted routing reference still points at it at the acceptance
                # boundary. A concurrent selection of B must not silently receive an
                # A prompt; reject without writing an outbox row.
                routing_tg, expected_target = expected_routing
                last = conn.execute(
                    "SELECT value FROM settings WHERE key=?",
                    (self._last_accessed_key(routing_tg),),
                ).fetchone()
                last_target = last["value"] if last is not None else None
                if last_target != expected_target:
                    conn.rollback()
                    return 0
            if self.is_deleted(conversation_id):
                # شات متشاهد: مفيش إحياء. عمليات `client_ref` (طلبات العميل) مرفوضة دايمًا،
                # والعمليات من غير `client_ref` (البوت) لازم تكون صريحة (`reengage`).
                if client_ref or not reengage:
                    conn.rollback()
                    return 0
                self._clear_tombstone_nocommit(conversation_id)
            elif client_ref:
                existing = conn.execute(
                    "SELECT id FROM outbox "
                    "WHERE conversation_id=? AND chat_id=? AND client_ref=? "
                    "ORDER BY id DESC LIMIT 1",
                    (conversation_id, chat_id, client_ref),
                ).fetchone()
                if existing is not None:
                    # OHB2-MANUAL-POLLING-OUTCOME: سجل العمل الدائم موجود بالفعل (نفس
                    # client_ref) ⇒ النتيجة «مكتمل مكرّر» (دليل دائم موجود).
                    self._mark_processed_nocommit(
                        update_id, now, update_outcomes.DUPLICATE_COMPLETED
                    )
                    conn.commit()
                    return int(existing["id"])
            valid_message_id = _valid_telegram_message_id(telegram_message_id)
            if valid_message_id:
                # NEW-02/NEW-04: a Telegram message identity is unique per chat. If a
                # redelivery arrives under a new update_id while the batch is still
                # pending, never append its content twice or create a second row.
                for existing in conn.execute(
                    "SELECT id, telegram_message_ids FROM outbox "
                    "WHERE conversation_id=? AND chat_id=? AND status=? ORDER BY id DESC",
                    (conversation_id, chat_id, OUTBOX_PENDING),
                ).fetchall():
                    if telegram_message_id in _decode_telegram_message_ids(
                        existing["telegram_message_ids"]
                    ):
                        self._mark_processed_nocommit(
                            update_id, now, update_outcomes.DUPLICATE_COMPLETED
                        )
                        conn.commit()
                        return int(existing["id"])
            pending_rows = conn.execute(
                "SELECT id, text, created_at, updated_at, client_ref, telegram_message_ids, "
                "telegram_message_parts FROM outbox "
                "WHERE conversation_id=? AND chat_id=? AND status=? "
                "AND attachment_batch_id IS NULL ORDER BY id DESC",
                (conversation_id, chat_id, OUTBOX_PENDING),
            ).fetchall()
            row = None
            valid_reply = _valid_telegram_message_id(reply_to_message_id)
            if valid_reply:
                # NEW-02: an explicit reply is the strongest identity signal. It can
                # continue its batch even outside the inactivity window, but never
                # pulls in a pending row that does not contain the replied-to message.
                for candidate in pending_rows:
                    ids = _decode_telegram_message_ids(candidate["telegram_message_ids"])
                    if reply_to_message_id not in ids:
                        continue
                    if client_ref is None and candidate["client_ref"] is None:
                        row = candidate
                        break
                    if client_ref is not None and candidate["client_ref"] in (None, client_ref):
                        row = candidate
                        break
            elif client_ref is None and pending_rows:
                # NEW-04: ordinary consecutive messages join the newest bot-originated
                # pending batch only while its persisted inactivity window is open.
                latest = pending_rows[0]
                if latest["client_ref"] is None:
                    now_dt = _parse_iso(now)
                    row_dt = _parse_iso(latest["created_at"])
                    if now_dt is not None and row_dt is not None:
                        elapsed = now_dt - row_dt
                        # R3: المرساة أول رسالة (`created_at`)؛ الانضمام لا يمدّد
                        # المهلة. الحدّ نفسه داخل النافذة (سلوك NEW-04 القائم).
                        if timedelta(0) <= elapsed <= effective_window:
                            row = latest
            mergeable = row is not None and attachment_batch_id is None
            if mergeable:
                # نطبع معرّف العملية على الصف لو كان فاضي، عشان إعادة إرسال نفس
                # العملية تلاقيه وما تكرّرش.
                stamped = row["client_ref"] or client_ref
                existing_ids = list(
                    _decode_telegram_message_ids(row["telegram_message_ids"])
                )
                if valid_message_id and telegram_message_id in existing_ids:
                    # Duplicate Telegram message identity (possibly redelivered under a
                    # new update_id): never append its content twice or extend the timer.
                    self._mark_processed_nocommit(
                        update_id, now, update_outcomes.DURABLE_INTENT_RECORDED
                    )
                    conn.commit()
                    return int(row["id"])
                existing_parts = _decode_telegram_message_parts(
                    row["telegram_message_parts"]
                )
                if existing_parts:
                    parts = list(existing_parts)
                    if valid_message_id:
                        parts.append((telegram_message_id, text))
                    else:
                        parts.append((None, text))
                    if all(
                        isinstance(message_id, int)
                        and not isinstance(message_id, bool)
                        and message_id > 0
                        for message_id, _part_text in parts
                    ):
                        parts.sort(key=lambda part: part[0])
                    merged = "\n".join(part_text for _message_id, part_text in parts)
                    merged_message_ids = [
                        message_id
                        for message_id, _part_text in parts
                        if isinstance(message_id, int)
                        and not isinstance(message_id, bool)
                        and message_id > 0
                    ]
                else:
                    # Legacy rows have no per-part mapping: preserve their text and
                    # existing IDs, then append in arrival order.
                    merged = row["text"] + "\n" + text
                    merged_message_ids = list(existing_ids)
                    if valid_message_id:
                        merged_message_ids.append(telegram_message_id)
                    parts = []
                conn.execute(
                    "UPDATE outbox SET text=?, updated_at=?, client_ref=?, "
                    "telegram_message_ids=?, telegram_message_parts=? WHERE id=?",
                    (
                        merged, now, stamped,
                        _encode_telegram_message_ids(tuple(merged_message_ids)),
                        _encode_telegram_message_parts(tuple(parts)),
                        row["id"],
                    ),
                )
                out_id = int(row["id"])
            else:
                message_ids = (
                    (telegram_message_id,)
                    if _valid_telegram_message_id(telegram_message_id)
                    else ()
                )
                parts = (
                    ((telegram_message_id, text),)
                    if message_ids
                    else ((None, text),)
                )
                cur = conn.execute(
                    "INSERT INTO outbox"
                    "(conversation_id, chat_id, text, status, created_at, updated_at, client_ref,"
                    " telegram_message_ids, telegram_message_parts, attachment_batch_id) "
                    "VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (
                        conversation_id, chat_id, text, OUTBOX_PENDING, now, now, client_ref,
                        _encode_telegram_message_ids(message_ids),
                        _encode_telegram_message_parts(parts),
                        attachment_batch_id,
                    ),
                )
                out_id = int(cur.lastrowid)
            # P1: استهلاك حالة الانتظار (لمرة واحدة) **في نفس المعاملة** مع الكتابة الدائمة
            # (outbox/creation) وعلامة «معالَج» ⇒ إما الثلاثة يتحفظوا معًا أو ولا واحد.
            if consume_awaiting is not None:
                self._clear_awaiting_nocommit(consume_awaiting[0])
            # P1: تسجيل «معالَج» **في نفس معاملة** كتابة السجل الدائم ⇒ ذرّية حقيقية
            # (التسجيل والكتابة إما ينجحوا معًا أو يفشلوا معًا). مسارات بلا `update_id`:
            # `update_id` None ⇒ no-op (مفيش حاجز تحديث أصلًا).
            # OHB2-MANUAL-POLLING-OUTCOME: النية الدائمة اتكتبت (صف 'pending') ⇒ النتيجة
            # `durable_intent_recorded` (دليل إقرار دائم؛ التسليم الخارجي لسه معلّق).
            self._mark_processed_nocommit(
                update_id, now, update_outcomes.DURABLE_INTENT_RECORDED
            )
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        return out_id

    def find_outbox_by_ref(
        self, conversation_id: str, chat_id: int, client_ref: str
    ) -> OutboxItem | None:
        """أحدث سجل صندوق بنفس معرّف العملية (idempotency) أو None."""
        row = self._conn.execute(
            "SELECT * FROM outbox "
            "WHERE conversation_id=? AND chat_id=? AND client_ref=? ORDER BY id DESC LIMIT 1",
            (conversation_id, chat_id, client_ref),
        ).fetchone()
        return self._row_to_outbox(row) if row else None

    def set_outbox_status(
        self, outbox_id: int, status: str, now: str, error: str | None = None, bump: bool = False
    ) -> None:
        if bump:
            self._conn.execute(
                "UPDATE outbox SET status=?, error=?, updated_at=?, attempts=attempts+1 WHERE id=?",
                (status, error, now, outbox_id),
            )
        else:
            self._conn.execute(
                "UPDATE outbox SET status=?, error=?, updated_at=? WHERE id=?",
                (status, error, now, outbox_id),
            )
        self._conn.commit()

    def set_outbox_status_if_in(
        self,
        outbox_id: int,
        new_status: str,
        now: str,
        allowed_statuses,
        error: str | None = None,
    ) -> bool:
        """تحويل حالة **ذرّي مشروط** (compare-and-set) — OHB2-09-05.

        الـ UPDATE نفسه بيشيل شرط الحالة (`WHERE id=? AND status IN (...)`)، فالقرار
        والكتابة في جملة واحدة: لو سجل تاني سبقنا وغيّر الحالة، الـ rowcount هيساوي 0
        وما بيحصلش أي تغيير (مفيش سباق read-then-write). بترجّع True لو الحالة اتغيّرت
        فعلاً. `allowed_statuses` مجموعة/تسلسل حالات المصدر المسموحة.
        """
        allowed = tuple(allowed_statuses)
        if not allowed:
            return False
        placeholders = ", ".join("?" for _ in allowed)
        cur = self._conn.execute(
            f"UPDATE outbox SET status=?, error=?, updated_at=? "
            f"WHERE id=? AND status IN ({placeholders})",
            (new_status, error, now, outbox_id, *allowed),
        )
        changed = cur.rowcount == 1
        self._conn.commit()
        return changed

    def bump_outbox_attempt(self, outbox_id: int, now: str, error: str | None = None) -> int:
        """يزوّد attempts ذرّياً من غير ما يغيّر الحالة، ويرجّع العدّاد الجديد (0 لو مش 'claimed').

        الـ UPDATE والقراءة في جملة واحدة (RETURNING)، فالقيمة الراجعة هي العدّاد الفعلي
        بعد الزيادة — حتى لو أكتر من caller نادوها. ده بيخلّي قرار "وصلنا الحد؟" مبني على
        عدّاد حقيقي مش على snapshot قديم، فمستحيل يتخطّى الحد أو يتكرّر الإشعار النهائي.

        OHB2-N10-28C: (1) ما بنغيّرش الحالة (مفيش رجوع ضمني لـ 'pending' — الحالة بتتظبط
        بنداء CAS صريح من الـ caller). (2) الشرط `status=claimed` بيمنع الـ worker من
        "إحياء" سجل المستخدم شطبه (أو حسمه) بين الحجز والـ POST — لو مش 'claimed'،
        rowcount=0 وبنرجّع 0 (مفيش لمس، ومفيش إعادة إرسال).
        """
        row = self._conn.execute(
            "UPDATE outbox SET error=?, updated_at=?, attempts=attempts+1 "
            "WHERE id=? AND status=? RETURNING attempts",
            (error, now, outbox_id, OUTBOX_CLAIMED),
        ).fetchone()
        self._conn.commit()
        return int(row["attempts"]) if row else 0

    # ------------------------------------------------ prompt cleanup (durable)
    def add_outbox_ack_message_id(
        self, outbox_id: int, message_id: int, now: str | None = None
    ) -> bool:
        """Record an acknowledgement message returned by Telegram for this batch.

        The acknowledgement is already sent when this is called. If the DB write fails,
        the caller must not delete an unknown message; an untracked ack is simply left
        visible. The write is idempotent and does not touch `updated_at` (which is used
        for the existing claim-maturity delay).
        """
        if isinstance(message_id, bool) or not isinstance(message_id, int) or message_id <= 0:
            return False
        conn = self._conn
        conn.execute("BEGIN IMMEDIATE")
        try:
            row = conn.execute(
                "SELECT ack_message_ids FROM outbox WHERE id=?", (int(outbox_id),)
            ).fetchone()
            if row is None:
                conn.rollback()
                return False
            ids = list(_decode_telegram_message_ids(row["ack_message_ids"]))
            if message_id not in ids:
                ids.append(message_id)
            conn.execute(
                "UPDATE outbox SET ack_message_ids=? WHERE id=?",
                (_encode_telegram_message_ids(tuple(ids)), int(outbox_id)),
            )
            conn.commit()
            return True
        except Exception:
            conn.rollback()
            raise

    def begin_outbox_cleanup(
        self,
        outbox_id: int,
        confirmation_message_id: int | None,
        now: str,
        *,
        delay_seconds: float,
        confirmation_already_deleted: bool = False,
        confirmation_delete_error: str | None = None,
    ) -> bool:
        """Persist the cleanup plan after the completion notice was accepted.

        Only a confirmed `sent` row is eligible. The original prompt IDs are already in
        `telegram_message_ids`; acknowledgement IDs are in `ack_message_ids`. If both
        sets are empty, only the confirmation can be deleted. The caller schedules the
        task; a restart can reschedule from this durable state.

        OHB2-R3: `confirmation_already_deleted=True` is valid only after a confirmed
        deletion or an already-gone reply; the row stores the
        `CLEANUP_CONFIRMATION_HANDLED_INLINE` sentinel so stage 2 is skipped and the
        cleanup can still finish as `done` once the originals are gone.

        `confirmation_delete_error` records an unsuccessful inline confirmation deletion
        (or a missing confirmation id). The classification is persisted in
        `cleanup_last_error`; the cleanup runner deletes owner messages but must finish
        the row as `failed`, never `done`.
        """
        error_note = (
            str(confirmation_delete_error)[:200]
            if confirmation_delete_error
            else None
        )
        if confirmation_already_deleted:
            confirmation_message_id = CLEANUP_CONFIRMATION_HANDLED_INLINE
            error_note = None
        elif (
            confirmation_message_id is not None
            and (
                isinstance(confirmation_message_id, bool)
                or not isinstance(confirmation_message_id, int)
                or confirmation_message_id <= 0
            )
        ):
            return False
        conn = self._conn
        conn.execute("BEGIN IMMEDIATE")
        try:
            row = conn.execute(
                "SELECT status, telegram_message_ids, ack_message_ids, cleanup_state "
                "FROM outbox WHERE id=?",
                (int(outbox_id),),
            ).fetchone()
            if row is None or row["status"] != OUTBOX_SENT:
                conn.rollback()
                return False
            if row["cleanup_state"] in (CLEANUP_DONE, CLEANUP_FAILED):
                conn.rollback()
                return False
            originals = _decode_telegram_message_ids(row["telegram_message_ids"])
            acks = _decode_telegram_message_ids(row["ack_message_ids"])
            base = _parse_iso(now) or datetime.now(timezone.utc)
            if originals or acks:
                state = CLEANUP_ORIGINALS_PENDING
                next_at = (base + timedelta(seconds=delay_seconds)).isoformat()
            elif error_note:
                state = CLEANUP_FAILED
                next_at = None
            elif confirmation_message_id is not None:
                state = CLEANUP_CONFIRMATION_PENDING
                next_at = (base + timedelta(seconds=delay_seconds)).isoformat()
            else:
                state = CLEANUP_DONE
                next_at = None
            conn.execute(
                "UPDATE outbox SET cleanup_state=?, cleanup_confirmation_message_id=?, "
                "cleanup_next_at=?, cleanup_attempts=0, cleanup_last_error=? WHERE id=?",
                (state, confirmation_message_id, next_at, error_note, int(outbox_id)),
            )
            conn.commit()
            return True
        except Exception:
            conn.rollback()
            raise

    def list_outbox_cleanup_pending(self) -> list[OutboxItem]:
        rows = self._conn.execute(
            "SELECT * FROM outbox WHERE cleanup_state IN (?, ?) ORDER BY id",
            (CLEANUP_ORIGINALS_PENDING, CLEANUP_CONFIRMATION_PENDING),
        ).fetchall()
        return [self._row_to_outbox(r) for r in rows]

    def mark_outbox_cleanup_originals_done(
        self, outbox_id: int, now: str, *, delay_seconds: float
    ) -> bool:
        conn = self._conn
        conn.execute("BEGIN IMMEDIATE")
        try:
            base = _parse_iso(now) or datetime.now(timezone.utc)
            next_at = (base + timedelta(seconds=delay_seconds)).isoformat()
            cur = conn.execute(
                "UPDATE outbox SET cleanup_state=?, cleanup_next_at=?, "
                "cleanup_attempts=0, "
                "cleanup_last_error=CASE WHEN cleanup_last_error LIKE 'confirmation_delete=%' "
                "THEN cleanup_last_error ELSE NULL END "
                "WHERE id=? AND cleanup_state=?",
                (
                    CLEANUP_CONFIRMATION_PENDING,
                    next_at,
                    int(outbox_id),
                    CLEANUP_ORIGINALS_PENDING,
                ),
            )
            ok = cur.rowcount == 1
            conn.commit()
            return ok
        except Exception:
            conn.rollback()
            raise

    def mark_outbox_cleanup_done(self, outbox_id: int) -> bool:
        conn = self._conn
        conn.execute("BEGIN IMMEDIATE")
        try:
            cur = conn.execute(
                "UPDATE outbox SET cleanup_state=?, cleanup_next_at=NULL, "
                "cleanup_last_error=NULL WHERE id=? AND cleanup_state IN (?, ?) "
                "AND (cleanup_last_error IS NULL "
                "OR cleanup_last_error NOT LIKE 'confirmation_delete=%')",
                (
                    CLEANUP_DONE,
                    int(outbox_id),
                    CLEANUP_ORIGINALS_PENDING,
                    CLEANUP_CONFIRMATION_PENDING,
                ),
            )
            ok = cur.rowcount == 1
            conn.commit()
            return ok
        except Exception:
            conn.rollback()
            raise

    def mark_outbox_cleanup_failed(self, outbox_id: int, error: str) -> None:
        self._conn.execute(
            "UPDATE outbox SET cleanup_state=?, cleanup_next_at=NULL, "
            "cleanup_last_error=CASE WHEN cleanup_last_error LIKE 'confirmation_delete=%' "
            "THEN cleanup_last_error ELSE ? END "
            "WHERE id=? AND cleanup_state IN (?, ?)",
            (
                CLEANUP_FAILED,
                error,
                int(outbox_id),
                CLEANUP_ORIGINALS_PENDING,
                CLEANUP_CONFIRMATION_PENDING,
            ),
        )
        self._conn.commit()

    def record_outbox_cleanup_retry(
        self, outbox_id: int, now: str, *, delay_seconds: float, error: str
    ) -> int:
        conn = self._conn
        conn.execute("BEGIN IMMEDIATE")
        try:
            base = _parse_iso(now) or datetime.now(timezone.utc)
            next_at = (base + timedelta(seconds=delay_seconds)).isoformat()
            row = conn.execute(
                "UPDATE outbox SET cleanup_attempts=cleanup_attempts+1, "
                "cleanup_next_at=?, "
                "cleanup_last_error=CASE WHEN cleanup_last_error LIKE 'confirmation_delete=%' "
                "THEN cleanup_last_error ELSE ? END "
                "WHERE id=? AND cleanup_state IN (?, ?) RETURNING cleanup_attempts",
                (
                    next_at,
                    error,
                    int(outbox_id),
                    CLEANUP_ORIGINALS_PENDING,
                    CLEANUP_CONFIRMATION_PENDING,
                ),
            ).fetchone()
            conn.commit()
            return int(row["cleanup_attempts"]) if row else 0
        except Exception:
            conn.rollback()
            raise

    def note_outbox_cleanup_error(self, outbox_id: int, note: str) -> None:
        """R3: يسجّل فشل حذف رسالة التأكيد العابرة (بلا إعادة محاولة وبلا ادّعاء نجاح)."""
        with self._conn:
            self._conn.execute(
                "UPDATE outbox SET cleanup_last_error=? WHERE id=?",
                (str(note)[:200], int(outbox_id)),
            )

    def claim_outbox(self, now: str, mature_before: str | None = None) -> OutboxItem | None:
        """ياخد ذرّياً أقدم عنصر 'pending' ويحوّله 'claimed' (atomic claim).

        الـ SELECT والـ UPDATE في جملة واحدة، فمفيش سباق بين اتنين workers/iterations.
        بترجّع العنصر (بحالته بعد الحجز) أو None لو مفيش 'pending'. 'claimed' مش
        مؤهّل، فمستحيل ناخد نفس السجل مرتين. الـ 'claimed' معناه ملكية ولسه POST
        مابدأش ⇒ لو العملية اتقطعت هنا يتعافى 'pending' (آمن). الـ 'sending' بيتسجّل
        بثبات قبل الـ POST مباشرة (شوف outbox._post_claimed).

        لو `mature_before` اتحدّد، بنحجز بس السجلات اللي created_at <= mature_before
        (R3: النضج مثبّت على أول رسالة، فالانضمام لا يؤجّل الإرسال)
        (نافذة تجميع القرار 2: نسيب الدفعة تستقر قبل الإرسال). القيمة None بتحافظ على
        السلوك القديم (أي 'pending').
        """
        if mature_before is None:
            sql = (
                "UPDATE outbox SET status=?, updated_at=? "
                "WHERE id=(SELECT id FROM outbox WHERE status=? ORDER BY id LIMIT 1) "
                "RETURNING *"
            )
            params = (OUTBOX_CLAIMED, now, OUTBOX_PENDING)
        else:
            sql = (
                "UPDATE outbox SET status=?, updated_at=? "
                "WHERE id=(SELECT id FROM outbox WHERE status=? AND created_at<=? ORDER BY id LIMIT 1) "
                "RETURNING *"
            )
            params = (OUTBOX_CLAIMED, now, OUTBOX_PENDING, mature_before)
        row = self._conn.execute(sql, params).fetchone()
        self._conn.commit()
        return self._row_to_outbox(row) if row else None

    def claim_outbox_by_id(
        self, outbox_id: int, now: str, mature_before: str | None = None
    ) -> OutboxItem | None:
        """يحجز **سجلًا محدّدًا** (`outbox_id`) من 'pending' إلى 'claimed' ذرّيًا.

        OHB2-WP-05 (DEF-008): المسار المباشر `deliver_outbox` كان يستدعي `claim_outbox`
        غير المُقيَّد بالمعرّف، فيمكن أن يحجز ويرسل سجلًا آخر (أقدم) غير المطلوب. هنا
        الحجز مقيَّد بالمعرّف نفسه، مع احترام نافذة النضج الاختيارية (`mature_before`).
        يرجّع العنصر (بحالته بعد الحجز) أو None لو السجل غير 'pending' أو لم يستوفِ
        النضج. `claimed` غير مؤهّل، فمستحيل ناخد نفس السجل مرتين.
        """
        if mature_before is None:
            sql = (
                "UPDATE outbox SET status=?, updated_at=? "
                "WHERE id=? AND status=? RETURNING *"
            )
            params = (OUTBOX_CLAIMED, now, int(outbox_id), OUTBOX_PENDING)
        else:
            sql = (
                "UPDATE outbox SET status=?, updated_at=? "
                "WHERE id=? AND status=? AND created_at<=? RETURNING *"
            )
            params = (OUTBOX_CLAIMED, now, int(outbox_id), OUTBOX_PENDING, mature_before)
        row = self._conn.execute(sql, params).fetchone()
        self._conn.commit()
        return self._row_to_outbox(row) if row else None

    def seconds_until_mature(self, now: str, window: timedelta) -> float | None:
        """كم ثانية فاضلة لحد ما أقدم عنصر 'pending' يستوفي تأخير النضج؟

        None لو مفيش 'pending' خالص. 0.0 لو أقدم عنصر مستوفي بالفعل (جاهز للحجز).
        """
        return self._seconds_until_mature(_parse_iso(now), window)

    def seconds_until_mature_at(self, now_dt: datetime, window: timedelta) -> float | None:
        """زي `seconds_until_mature` بس بياخد datetime محسوب مقدماً (قراءة ساعة واحدة).

        بنستخدمه في worker التجميع: نفس الطابع الزمني بيتحسب مرة واحدة وبيتمرّر هنا
        وبيتحجز بيه، فمفيش قراءتين للساعة ممكن يخلّوا التأخير غير متّسق مع حدّ النضج.
        """
        return self._seconds_until_mature(now_dt, window)

    def _seconds_until_mature(self, now_dt: datetime | None, window: timedelta) -> float | None:
        row = self._conn.execute(
            "SELECT created_at FROM outbox WHERE status=? ORDER BY created_at LIMIT 1",
            (OUTBOX_PENDING,),
        ).fetchone()
        if row is None:
            return None
        row_dt = _parse_iso(row["created_at"])
        if now_dt is None or row_dt is None:
            return 0.0
        return max(0.0, (row_dt + window - now_dt).total_seconds())

    def oldest_pending_id(self) -> int | None:
        """أقدم عنصر 'pending' (للجدولة الفورية من الـ handlers) أو None."""
        row = self._conn.execute(
            "SELECT id FROM outbox WHERE status=? ORDER BY id LIMIT 1", (OUTBOX_PENDING,)
        ).fetchone()
        return int(row["id"]) if row else None

    def get_outbox(self, outbox_id: int, chat_id: int | None = None) -> OutboxItem | None:
        """يجيب سجل صندوق بالمعرّف.

        OHB2-PHASE1D: `chat_id` اختياري لفرض **ملكية** الصف (نطاق المالك).
        المسارات الداخلية (البوت/الـ workers) بتستدعيها من غير نطاق.
        """
        if chat_id is None:
            row = self._conn.execute("SELECT * FROM outbox WHERE id=?", (outbox_id,)).fetchone()
        else:
            row = self._conn.execute(
                "SELECT * FROM outbox WHERE id=? AND chat_id=?", (outbox_id, int(chat_id))
            ).fetchone()
        return self._row_to_outbox(row) if row else None

    def list_outbox_by_status(self, status: str) -> list[OutboxItem]:
        rows = self._conn.execute(
            "SELECT * FROM outbox WHERE status=? ORDER BY id", (status,)
        ).fetchall()
        return [self._row_to_outbox(r) for r in rows]

    def list_open_outbox(self) -> list[OutboxItem]:
        """كل البرومتات غير المنتهية (pending/claimed/sending) — للعرض والعدّ."""
        rows = self._conn.execute(
            "SELECT * FROM outbox WHERE status IN (?, ?, ?) ORDER BY id",
            (OUTBOX_PENDING, OUTBOX_CLAIMED, OUTBOX_SENDING),
        ).fetchall()
        return [self._row_to_outbox(r) for r in rows]

    def count_outbox(self, status: str | None = None) -> int:
        if status is None:
            row = self._conn.execute("SELECT COUNT(*) AS n FROM outbox").fetchone()
        else:
            row = self._conn.execute(
                "SELECT COUNT(*) AS n FROM outbox WHERE status=?", (status,)
            ).fetchone()
        return int(row["n"])

    @staticmethod
    def _row_to_outbox(row: sqlite3.Row) -> OutboxItem:
        return OutboxItem(
            id=row["id"],
            conversation_id=row["conversation_id"],
            chat_id=row["chat_id"],
            text=row["text"],
            status=row["status"],
            error=row["error"],
            created_at=row["created_at"],
            updated_at=row["updated_at"],
            attempts=row["attempts"],
            client_ref=row["client_ref"],
            notify_state=row["notify_state"],
            telegram_message_ids=_decode_telegram_message_ids(
                row["telegram_message_ids"] if "telegram_message_ids" in row.keys() else None
            ),
            telegram_message_parts=_decode_telegram_message_parts(
                row["telegram_message_parts"]
                if "telegram_message_parts" in row.keys()
                else None
            ),
            ack_message_ids=_decode_telegram_message_ids(
                row["ack_message_ids"] if "ack_message_ids" in row.keys() else None
            ),
            cleanup_state=(
                row["cleanup_state"]
                if "cleanup_state" in row.keys() and row["cleanup_state"] is not None
                else CLEANUP_NONE
            ),
            cleanup_confirmation_message_id=(
                int(row["cleanup_confirmation_message_id"])
                if "cleanup_confirmation_message_id" in row.keys()
                and row["cleanup_confirmation_message_id"] is not None
                else None
            ),
            cleanup_next_at=(
                row["cleanup_next_at"] if "cleanup_next_at" in row.keys() else None
            ),
            cleanup_attempts=(
                int(row["cleanup_attempts"])
                if "cleanup_attempts" in row.keys() and row["cleanup_attempts"] is not None
                else 0
            ),
            cleanup_last_error=(
                row["cleanup_last_error"] if "cleanup_last_error" in row.keys() else None
            ),
            review_id=(
                int(row["review_id"])
                if "review_id" in row.keys() and row["review_id"] is not None
                else None
            ),
            review_delivery_key=(
                row["review_delivery_key"]
                if "review_delivery_key" in row.keys()
                else None
            ),
            review_kind=(
                row["review_kind"]
                if "review_kind" in row.keys() and row["review_kind"] is not None
                else None
            ),
            review_version=(
                int(row["review_version"])
                if "review_version" in row.keys() and row["review_version"] is not None
                else None
            ),
            review_report_id=(
                int(row["review_report_id"])
                if "review_report_id" in row.keys() and row["review_report_id"] is not None
                else None
            ),
            attachment_batch_id=(
                row["attachment_batch_id"]
                if "attachment_batch_id" in row.keys()
                and row["attachment_batch_id"] is not None
                else None
            ),
        )

    # ----------------------------------------------------------- creation jobs
    def add_creation_job(
        self,
        chat_id: int,
        repo: str | None,
        text: str,
        now: str,
        client_ref: str | None = None,
        update_id: int | None = None,
        consume_awaiting: tuple[int, str] | None = None,
    ) -> int:
        """يسجّل طلب شات جديد (status='pending') قبل أي POST بدء (مفيش conversation_id).

        OHB2-07 (idempotency): لو `client_ref` اتزوّد وفيه طلب موجود بنفس
        (chat_id, client_ref)، بنرجّع الـ id بتاعه من غير إنشاء طلب جديد — فإعادة
        المحاولة بعد انقطاع الرد ما بتبدأش شات تاني.

        OHB2-PHASE1D-F4: الحماية دي للحالات **النشطة** بس. لو الصف الموجود خلص **من غير
        شات بعيد** (failed/discarded)، إرسال جديد بنفس المعرّف = محاولة إنشاء **جديدة**،
        فبنعمل صف جديد (وإلا طلب ملغي كان بيسدّ نفس (مستودع+نص) للأبد).
        **مهم:** `done` **مش** ضمن دول — لو الرد ضاع بعد نجاح الإنشاء والعميل أعاد
        نفس المعرّف، لازم نرجّع نفس الصف (مفيش شات مكرّر). ops.js بيعمل معرّف جديد بعد
        `done` فمفيش إعادة استخدام في المسار العادي.

        P1 (OHB2-ONE-SHOT-CRASH): `consume_awaiting=(telegram_id, expected_kind)` بخلّي
        استهلاك حالة انتظار لمرة واحدة (newchat) ذرّيًا مع كتابة الطلب الدائم.
        """
        conn = self._conn
        conn.execute("BEGIN IMMEDIATE")
        try:
            # P1 (إغلاق سباق التزامن): نفس منطق `add_or_group_outbox` — الفحص جوه قفل
            # الكتابة يمنع إنشاء شات مكرّر لو نفس التحديث وصل مرتين متزامنتين.
            if update_id is not None and self.update_is_processed(update_id):
                conn.rollback()
                return 0
            if consume_awaiting is not None:
                # P1: استهلاك حالة الانتظار (لمرة واحدة) ذرّيًا مع كتابة الطلب الدائم.
                tg_id, expected_kind = consume_awaiting
                arow = conn.execute(
                    "SELECT awaiting_kind, awaiting_at FROM user_state WHERE telegram_id=?",
                    (tg_id,),
                ).fetchone()
                if arow is None or arow["awaiting_kind"] != expected_kind:
                    conn.rollback()
                    return 0
                if self.awaiting_is_expired(_parse_iso(arow["awaiting_at"]), _parse_iso(now)):
                    self._clear_awaiting_nocommit(tg_id)
                    conn.commit()
                    return 0
            if client_ref:
                existing = conn.execute(
                    "SELECT id, status FROM creation_jobs WHERE chat_id=? AND client_ref=? "
                    "ORDER BY id DESC LIMIT 1",
                    (chat_id, client_ref),
                ).fetchone()
                if existing is not None and existing["status"] not in (
                    CREATION_FAILED,
                    CREATION_DISCARDED,
                ):
                    # OHB2-MANUAL-POLLING-OUTCOME: طلب الإنشاء الدائم موجود (نفس client_ref)
                    # ⇒ «مكتمل مكرّر» (دليل دائم).
                    self._mark_processed_nocommit(
                        update_id, now, update_outcomes.DUPLICATE_COMPLETED
                    )
                    conn.commit()
                    return int(existing["id"])
            cur = conn.execute(
                "INSERT INTO creation_jobs(chat_id, repo, text, status, created_at, updated_at, client_ref) "
                "VALUES(?, ?, ?, ?, ?, ?, ?)",
                (chat_id, repo, text, CREATION_PENDING, now, now, client_ref),
            )
            # P1: استهلاك حالة الانتظار (لمرة واحدة) **في نفس المعاملة** مع الكتابة الدائمة
            # (outbox/creation) وعلامة «معالَج» ⇒ إما الثلاثة يتحفظوا معًا أو ولا واحد.
            if consume_awaiting is not None:
                self._clear_awaiting_nocommit(consume_awaiting[0])
            # P1: تسجيل «معالَج» **في نفس معاملة** كتابة السجل الدائم ⇒ ذرّية حقيقية.
            # OHB2-MANUAL-POLLING-OUTCOME: طلب الإنشاء الدائم اتكتب (صف 'pending') ⇒
            # `durable_intent_recorded` (دليل إقرار دائم).
            self._mark_processed_nocommit(
                update_id, now, update_outcomes.DURABLE_INTENT_RECORDED
            )
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        return int(cur.lastrowid)

    def find_creation_job_by_ref(self, chat_id: int, client_ref: str) -> CreationJob | None:
        """أحدث طلب شات جديد بنفس معرّف العملية (idempotency) أو None."""
        row = self._conn.execute(
            "SELECT * FROM creation_jobs WHERE chat_id=? AND client_ref=? ORDER BY id DESC LIMIT 1",
            (chat_id, client_ref),
        ).fetchone()
        return self._row_to_creation(row) if row else None

    def get_creation_job(self, job_id: int, chat_id: int | None = None) -> CreationJob | None:
        """يجيب طلب شات جديد بالمعرّف.

        OHB2-PHASE1D: `chat_id` اختياري لفرض **ملكية** الصف (نطاق المالك).
        المسارات الداخلية بتستدعيها من غير نطاق.
        """
        if chat_id is None:
            row = self._conn.execute(
                "SELECT * FROM creation_jobs WHERE id=?", (job_id,)
            ).fetchone()
        else:
            row = self._conn.execute(
                "SELECT * FROM creation_jobs WHERE id=? AND chat_id=?", (job_id, int(chat_id))
            ).fetchone()
        return self._row_to_creation(row) if row else None

    def list_done_creation_jobs_for_conversation(
        self, conversation_id: str
    ) -> tuple[CreationJob, ...]:
        """Return durable ``done`` creation jobs bound to one exact conversation id.

        The canary linkage source requires exactly one row; this query is read-only
        and intentionally does not fall back to repository or OpenHands metadata.
        """
        if not isinstance(conversation_id, str) or not conversation_id:
            return ()
        rows = self._conn.execute(
            "SELECT * FROM creation_jobs WHERE conversation_id=? AND status=? ORDER BY id",
            (conversation_id, CREATION_DONE),
        ).fetchall()
        return tuple(self._row_to_creation(row) for row in rows)

    def list_creation_jobs_for_owner(
        self, chat_id: int, page: int = 0, page_size: int = 10
    ) -> tuple[list[CreationJob], bool]:
        """قايمة طلبات الشات الجديد **المملوكة** لـ `chat_id` (الأحدث أولاً) + has_more.

        OHB2-PHASE1D: نطاق المالك مفروض في الاستعلام نفسه، والترتيب ثابت
        (created_at DESC, id DESC) والترقيم بـ offset — نفس دلالات قايمة الشاتات.

        AUD-04 (دفاع في العمق): رقم الصفحة لازم يكون عددًا صحيحًا داخل [0, MAX_PAGE]
        قبل حساب `offset = page × size`، عشان القيم الكبيرة ما تعملش OverflowError
        جوّه SQLite. رفض القيمة هنا آخر خط دفاع؛ طبقة الـ API بترفضها بـ 400 قبل كده.
        """
        page = int(page)
        if page < 0 or page > MAX_PAGE:
            raise ValueError("رقم الصفحة خارج النطاق المسموح")
        size = int(page_size)
        # `size + 1` (جلب عنصر زيادة لمعرفة has_more) لازم يفضل داخل نطاق SQLite.
        if size < 1 or size >= MAX_SQLITE_INT:
            raise ValueError("حجم الصفحة خارج النطاق المسموح")
        offset = page * size
        if offset > MAX_SQLITE_INT:
            raise ValueError("إزاحة الصفحة خارج نطاق SQLite")
        rows = self._conn.execute(
            "SELECT * FROM creation_jobs WHERE chat_id=? "
            "AND NOT EXISTS (SELECT 1 FROM deleted_conversations d "
            "WHERE d.conversation_id = creation_jobs.conversation_id) "
            "ORDER BY created_at DESC, id DESC LIMIT ? OFFSET ?",
            (int(chat_id), size + 1, offset),
        ).fetchall()
        has_more = len(rows) > size
        jobs = [self._row_to_creation(r) for r in rows[:size]]
        return jobs, has_more

    def list_creation_jobs_by_status(self, status: str) -> list[CreationJob]:
        rows = self._conn.execute(
            "SELECT * FROM creation_jobs WHERE status=? ORDER BY id", (status,)
        ).fetchall()
        return [self._row_to_creation(r) for r in rows]

    def list_open_creation_jobs(self) -> list[CreationJob]:
        """كل الطلبات غير المنتهية (pending/claimed/starting) — للعرض والعدّ."""
        rows = self._conn.execute(
            "SELECT * FROM creation_jobs WHERE status IN (?, ?, ?) ORDER BY id",
            (CREATION_PENDING, CREATION_CLAIMED, CREATION_STARTING),
        ).fetchall()
        return [self._row_to_creation(r) for r in rows]

    def count_creation_jobs(self, status: str | None = None) -> int:
        if status is None:
            row = self._conn.execute("SELECT COUNT(*) AS n FROM creation_jobs").fetchone()
        else:
            row = self._conn.execute(
                "SELECT COUNT(*) AS n FROM creation_jobs WHERE status=?", (status,)
            ).fetchone()
        return int(row["n"])

    def claim_creation_job(self, now: str) -> CreationJob | None:
        """حجز ذرّي لأقدم طلب شات جديد 'pending' ⇒ 'claimed' (جملة واحدة)."""
        row = self._conn.execute(
            "UPDATE creation_jobs SET status=?, updated_at=? "
            "WHERE id=(SELECT id FROM creation_jobs WHERE status=? ORDER BY id LIMIT 1) "
            "RETURNING *",
            (CREATION_CLAIMED, now, CREATION_PENDING),
        ).fetchone()
        self._conn.commit()
        return self._row_to_creation(row) if row else None

    def oldest_pending_creation_id(self) -> int | None:
        row = self._conn.execute(
            "SELECT id FROM creation_jobs WHERE status=? ORDER BY id LIMIT 1", (CREATION_PENDING,)
        ).fetchone()
        return int(row["id"]) if row else None

    def set_creation_status(
        self, job_id: int, status: str, now: str, error: str | None = None, bump: bool = False
    ) -> None:
        if bump:
            self._conn.execute(
                "UPDATE creation_jobs SET status=?, error=?, updated_at=?, attempts=attempts+1 "
                "WHERE id=?",
                (status, error, now, job_id),
            )
        else:
            self._conn.execute(
                "UPDATE creation_jobs SET status=?, error=?, updated_at=? WHERE id=?",
                (status, error, now, job_id),
            )
        self._conn.commit()

    def set_creation_status_if_in(
        self,
        job_id: int,
        new_status: str,
        now: str,
        allowed_statuses,
        error: str | None = None,
        chat_id: int | None = None,
    ) -> bool:
        """تحويل حالة طلب شات **ذرّي مشروط** (CAS) — نظير `set_outbox_status_if_in`.

        القرار والكتابة في جملة SQL واحدة؛ لو سبقنا كاتب تاني، الـ rowcount=0 ومفيش
        تغيير. بترجّع True لو الحالة اتغيّرت فعلاً.

        OHB2-PHASE1D: `chat_id` اختياري لفرض **ملكية** الصف في الـ UPDATE (دفاع في العمق).
        المسارات الداخلية (البوت/الـ workers) بتستدعيها من غير نطاق.
        """
        allowed = tuple(allowed_statuses)
        if not allowed:
            return False
        placeholders = ", ".join("?" for _ in allowed)
        assignments = "status=?, error=?, updated_at=?"
        if chat_id is None:
            cur = self._conn.execute(
                f"UPDATE creation_jobs SET {assignments} "
                f"WHERE id=? AND status IN ({placeholders})",
                (new_status, error, now, job_id, *allowed),
            )
        else:
            cur = self._conn.execute(
                f"UPDATE creation_jobs SET {assignments} "
                f"WHERE id=? AND chat_id=? AND status IN ({placeholders})",
                (new_status, error, now, job_id, int(chat_id), *allowed),
            )
        changed = cur.rowcount == 1
        self._conn.commit()
        return changed

    def record_creation_task_id(self, job_id: int, task_id: str) -> bool:
        """Preserve a remote task_id without changing the current row status.

        Used after a conditional post-POST write loses a race with a newer terminal
        or uncertain state. The task ID remains available as reconciliation evidence.
        """
        if not task_id:
            return False
        cur = self._conn.execute(
            "UPDATE creation_jobs SET task_id=? "
            "WHERE id=? AND (task_id IS NULL OR task_id='')",
            (task_id, job_id),
        )
        changed = cur.rowcount == 1
        self._conn.commit()
        return changed

    def retry_or_fail_creation_pre_post(
        self, job_id: int, now: str, max_attempts: int, reason: str | None = None
    ) -> str:
        """إعادة محاولة ما قبل POST أو إنهاء الطلب عند استنفاد السقف — في جملة واحدة.

        الأهلية والكتابة في نفس الجملة: `claimed` فقط، وبشرط غياب `task_id`
        (`task_id` محفوظ معناه إن POST البدء حصل ⇒ استطلاع GET فقط، مايدخلش المسار ده).
        بترجّع `"failed"` لو التحوّل النهائي حصل، `"pending"` لو الطلب رجع للمحاولة،
        و`"skipped"` لو الصف مش مؤهّل (حالة أحدث/مملوك لحد تاني/عنده task_id).

        مفيش حالة `pending` وسيطة عند بلوغ السقف: `CASE` بيحسب الحالة النهائية في نفس
        الـUPDATE، فمستحيل حد يشوف الصف `pending` بعد ما السقف اتعدّى.
        """
        if max_attempts <= 0:
            return "skipped"
        exhausted = f"استنفد {max_attempts} محاولات"
        if reason:
            exhausted = f"{exhausted} ({reason})"
        row = self._conn.execute(
            "UPDATE creation_jobs SET "
            "status=CASE WHEN attempts+1>=? THEN ? ELSE ? END, "
            "error=CASE WHEN attempts+1>=? THEN ? ELSE ? END, "
            "attempts=attempts+1, updated_at=? "
            "WHERE id=? AND status=? AND (task_id IS NULL OR task_id='') "
            "RETURNING status",
            (
                max_attempts, CREATION_FAILED, CREATION_PENDING,
                max_attempts, exhausted, reason,
                now, job_id, CREATION_CLAIMED,
            ),
        ).fetchone()
        self._conn.commit()
        if row is None:
            return "skipped"
        return "failed" if row["status"] == CREATION_FAILED else "pending"

    def requeue_failed_creation_job(
        self, job_id: int, now: str, reason: str | None = None
    ) -> bool:
        """CAS: طلب شات `failed` **بلا** `task_id` ⇒ `pending` مع تصفير المحاولات.

        للمالك فقط (أمر `/outbox_requeue`). الشرط في نفس الجملة: `failed` وبلا `task_id`؛
        أي صف عنده `task_id` (POST ممكن يكون حصل) مستحيل يرجع مؤهّل لإعادة POST.
        """
        cur = self._conn.execute(
            "UPDATE creation_jobs SET status=?, attempts=0, error=?, updated_at=? "
            "WHERE id=? AND status=? AND (task_id IS NULL OR task_id='')",
            (CREATION_PENDING, reason, now, job_id, CREATION_FAILED),
        )
        changed = cur.rowcount == 1
        self._conn.commit()
        return changed

    def set_creation_starting(
        self,
        job_id: int,
        now: str,
        task_id: str | None = None,
        allowed_statuses=None,
    ) -> bool:
        """يسجّل 'starting' فوراً قبل POST البدء. الـ task_id يتسجّل بس لو الـ API رجّعه.

        (setter منخفض المستوى — بيسجّل الحالة بغضّ النظر عن الحالة الحالية. الحماية
        الذرّية لحدّ الإلغاء بتحصل في `claim_creation_starting` اللي الـ worker بيستخدمه.
        لو `allowed_statuses` اتحدّدت، التنفيذ بيتحوّل لـ CAS ذرّي ويرجّع هل التغيير حصل.)
        """
        if allowed_statuses is not None:
            allowed = tuple(allowed_statuses)
            if not allowed:
                return False
            placeholders = ", ".join("?" for _ in allowed)
            if task_id:
                cur = self._conn.execute(
                    "UPDATE creation_jobs SET status=?, task_id=?, updated_at=? "
                    f"WHERE id=? AND status IN ({placeholders})",
                    (CREATION_STARTING, task_id, now, job_id, *allowed),
                )
            else:
                cur = self._conn.execute(
                    "UPDATE creation_jobs SET status=?, updated_at=? "
                    f"WHERE id=? AND status IN ({placeholders})",
                    (CREATION_STARTING, now, job_id, *allowed),
                )
            changed = cur.rowcount == 1
            self._conn.commit()
            return changed
        if task_id:
            cur = self._conn.execute(
                "UPDATE creation_jobs SET status=?, task_id=?, updated_at=? WHERE id=?",
                (CREATION_STARTING, task_id, now, job_id),
            )
        else:
            cur = self._conn.execute(
                "UPDATE creation_jobs SET status=?, updated_at=? WHERE id=?",
                (CREATION_STARTING, now, job_id),
            )
        changed = cur.rowcount == 1
        self._conn.commit()
        return changed

    def claim_creation_starting(
        self, job_id: int, now: str, task_id: str | None = None
    ) -> bool:
        """CAS: (pending/claimed) ⇒ 'starting' (مع task_id لو مُتاح). بترجّع True لو نجح.

        OHB2-N10-28C: الشرط على حالة غير منتهية وقبل الإرسال (`pending`/`claimed`) — لو
        المستخدم شطب الطلب بين الحجز والـ POST، الـ rowcount=0 وبنرجّع False عشان الـ caller
        ما يبعتش الـ POST أصلاً (الشطب قبل الإرسال الفعلي بيوقف الإرسال، at-most-once).
        `pending` مسموح عشان المسار المباشر المتزامن (الاختبارات) بيسجّل ثم يبدأ فوراً.
        """
        if task_id:
            cur = self._conn.execute(
                "UPDATE creation_jobs SET status=?, task_id=?, updated_at=? "
                "WHERE id=? AND status IN (?, ?)",
                (CREATION_STARTING, task_id, now, job_id, CREATION_PENDING, CREATION_CLAIMED),
            )
        else:
            cur = self._conn.execute(
                "UPDATE creation_jobs SET status=?, updated_at=? WHERE id=? AND status IN (?, ?)",
                (CREATION_STARTING, now, job_id, CREATION_PENDING, CREATION_CLAIMED),
            )
        changed = cur.rowcount == 1
        self._conn.commit()
        return changed

    def set_creation_done(self, job_id: int, now: str, conversation_id: str) -> None:
        self._conn.execute(
            "UPDATE creation_jobs SET status=?, conversation_id=?, updated_at=? WHERE id=?",
            (CREATION_DONE, conversation_id, now, job_id),
        )
        self._conn.commit()

    def finish_creation_done(self, job_id: int, now: str, conversation_id: str) -> bool:
        """CAS: (claimed/starting) ⇒ 'done' مع معرّف المحادثة. بترجّع True لو نجح.

        OHB2-N10-28C: CAS على حالة غير نهائية — لو المستخدم شطب الطلب (أو حسمه) أثناء
        الاستطلاع، الـ rowcount=0 (مفيش clobber) وبنرجّع False (مفيش نجاح وهمي).
        """
        cur = self._conn.execute(
            "UPDATE creation_jobs SET status=?, conversation_id=?, updated_at=? "
            "WHERE id=? AND status IN (?, ?)",
            (CREATION_DONE, conversation_id, now, job_id, CREATION_CLAIMED, CREATION_STARTING),
        )
        changed = cur.rowcount == 1
        self._conn.commit()
        return changed

    def discard_outbox(self, outbox_id: int, now: str, reason: str | None = None) -> str:
        """شطب ذرّي لسجل صندوق مع تمييز حدّ الإلغاء (C2).

        بترجّع:
        - `"discarded"`   : كان مؤهّل قبل الإرسال (pending/claimed) واتشطب فوراً.
        - `"not_confirmed"`: الـ POST ممكن يكون بدأ (sending/unknown) ⇒ **مفيش** شطب
          ولا ادّعاء إلغاء؛ الحالة تفضل زي ما هي والـ caller يبلّغ إن الإلغاء غير مؤكد.
        - `"terminal"`    : خلاص في حالة نهائية (sent/failed/discarded) ⇒ مفيش تغيير.
        """
        cur = self._conn.execute(
            "UPDATE outbox SET status=?, error=?, updated_at=? WHERE id=? AND status IN (?, ?)",
            (OUTBOX_DISCARDED, reason, now, outbox_id, OUTBOX_PENDING, OUTBOX_CLAIMED),
        )
        if cur.rowcount == 1:
            self._conn.commit()
            return "discarded"
        row = self._conn.execute("SELECT status FROM outbox WHERE id=?", (outbox_id,)).fetchone()
        self._conn.commit()
        if row is None:
            return "terminal"
        if row["status"] in (OUTBOX_SENDING, OUTBOX_UNKNOWN):
            return "not_confirmed"
        return "terminal"

    def discard_creation_job(
        self, job_id: int, now: str, reason: str | None = None, chat_id: int | None = None
    ) -> str:
        """شطب ذرّي لطلب شات مع تمييز حدّ الإلغاء — نفس دلالات `discard_outbox`.

        OHB2-PHASE1D: `chat_id` اختياري لفرض **ملكية** الصف في الـ UPDATE والقراءة
        اللاحقة (دفاع في العمق). المسارات الداخلية (البوت/الـ workers) بتستدعيها من غير
        نطاق.
        """
        if chat_id is None:
            cur = self._conn.execute(
                "UPDATE creation_jobs SET status=?, error=?, updated_at=? "
                "WHERE id=? AND status IN (?, ?) AND task_id IS NULL",
                (CREATION_DISCARDED, reason, now, job_id, CREATION_PENDING, CREATION_CLAIMED),
            )
        else:
            cur = self._conn.execute(
                "UPDATE creation_jobs SET status=?, error=?, updated_at=? "
                "WHERE id=? AND chat_id=? AND status IN (?, ?) AND task_id IS NULL",
                (
                    CREATION_DISCARDED,
                    reason,
                    now,
                    job_id,
                    int(chat_id),
                    CREATION_PENDING,
                    CREATION_CLAIMED,
                ),
            )
        if cur.rowcount == 1:
            self._conn.commit()
            return "discarded"
        if chat_id is None:
            row = self._conn.execute(
                "SELECT status, task_id FROM creation_jobs WHERE id=?", (job_id,)
            ).fetchone()
        else:
            row = self._conn.execute(
                "SELECT status, task_id FROM creation_jobs WHERE id=? AND chat_id=?",
                (job_id, int(chat_id)),
            ).fetchone()
        self._conn.commit()
        if row is None:
            return "terminal"
        if row["status"] in (CREATION_STARTING, CREATION_UNKNOWN):
            return "not_confirmed"
        # OHB2-PHASE1D-F1: `pending`/`claimed` بس عليه `task_id` ⇒ الـ POST البدء رجع
        # فعلاً ⇒ الإلغاء غير مؤكد (مفيش شطب). حرس دفاع في العمق لكل المستدعين.
        if row["status"] in (CREATION_PENDING, CREATION_CLAIMED) and row["task_id"]:
            return "not_confirmed"
        return "terminal"


    @staticmethod
    def _row_to_creation(row: sqlite3.Row) -> CreationJob:
        return CreationJob(
            id=row["id"],
            chat_id=row["chat_id"],
            repo=row["repo"],
            text=row["text"],
            status=row["status"],
            task_id=row["task_id"],
            conversation_id=row["conversation_id"],
            error=row["error"],
            created_at=row["created_at"],
            updated_at=row["updated_at"],
            attempts=row["attempts"],
            client_ref=row["client_ref"],
            notify_state=row["notify_state"],
        )

    def close(self) -> None:
        self._conn.close()

    # ------------------------------------------- completion (local effects) F02
    def _upsert_completion_pending_nocommit(
        self,
        ref_kind: str,
        ref_id: int,
        chat_id: int,
        conversation_id: str,
        now: str,
        title: str = "",
        last_state: str | None = None,
        submitted_at: str | None = None,
        notice_text: str = "",
    ) -> None:
        """كتابة intent الإكمال المحلي **بدون commit** (يستخدمها المستدعي في معاملته).

        idempotent: نفس (ref_kind, ref_id) ⇒ تحديث البيانات الوصفية بس، مع **الحفاظ** على
        حالة الجدولة/الاستنفاد (attempts/failures/next_attempt_at/exhausted) — إعادة
        التسجيل مش محاولة جديدة ولا بتصفّر تعافي معلّق.

        OHB2-C7 (RESURRECTION-FIX): لو الشات عليه شاهد حذف دائم ⇒ **مايتعملش intent إكمال**
        (لا إدراج ولا تحديث). ده نقطة الحماية المركزية: `complete_outbox_sent`/
        `complete_creation_done` بيفضلوا يثبّتوا الحالة النهائية للـ POST الناجح (خارجيًا
        تم فعلًا) بس **ما بيخلقوش عمل إكمال محلي** لشات محذوف ⇒ مفيش إحياء ولا إشعار قديم.
        الفحص جوه معاملة المستدعي (BEGIN IMMEDIATE) ⇒ محصّن ضد حذف متزامن.
        """
        if self.is_deleted(conversation_id):
            return
        self._conn.execute(
            "INSERT INTO completion_pending"
            "(ref_kind, ref_id, chat_id, conversation_id, title, last_state, submitted_at,"
            " notice_text, created_at, updated_at) VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?) "
            "ON CONFLICT(ref_kind, ref_id) DO UPDATE SET "
            "chat_id=excluded.chat_id, conversation_id=excluded.conversation_id, "
            "title=excluded.title, last_state=excluded.last_state, "
            "submitted_at=excluded.submitted_at, notice_text=excluded.notice_text, "
            "updated_at=excluded.updated_at",
            (
                ref_kind, ref_id, chat_id, conversation_id, title, last_state,
                submitted_at, notice_text, now, now,
            ),
        )

    def add_completion_pending(
        self,
        ref_kind: str,
        ref_id: int,
        chat_id: int,
        conversation_id: str,
        now: str,
        title: str = "",
        last_state: str | None = None,
        submitted_at: str | None = None,
        notice_text: str = "",
    ) -> None:
        """يسجّل عمل إكمال محلي معلّق (write-ahead، idempotent).

        مسار مستقل (مش جزء من انتقال الحالة الذرّي) — بيتستخدم للتعافي/الاختبارات. المسار
        الإنتاجي للانتقال النهائي بيستخدم `complete_outbox_sent`/`complete_creation_done`
        (انتقال + intent في معاملة واحدة).
        """
        self._upsert_completion_pending_nocommit(
            ref_kind, ref_id, chat_id, conversation_id, now,
            title=title, last_state=last_state, submitted_at=submitted_at,
            notice_text=notice_text,
        )
        self._conn.commit()

    def complete_outbox_sent(
        self,
        outbox_id: int,
        now: str,
        *,
        chat_id: int,
        conversation_id: str,
        title: str = "",
        last_state: str | None = None,
        submitted_at: str | None = None,
        notice_text: str = "",
    ) -> bool:
        """OHB2-STABILIZATION-F02: انتقال `sending`⇒`sent` **و** تسجيل intent الإكمال
        المحلي في **معاملة ذرّية واحدة** (BEGIN IMMEDIATE). يا الاتنين يثبتوا أو ولا واحد.

        ده بيقفل فجوة الـ crash: مستحيل يبقى فيه صف `sent` من غير intent إكمال محفوظ.
        لو الـ CAS فشل (حالة أحدث حسمت السجل) بنرجّع False من غير أي كتابة (مفيش نجاح وهمي).
        """
        conn = self._conn
        conn.execute("BEGIN IMMEDIATE")
        try:
            cur = conn.execute(
                "UPDATE outbox SET status=?, error=?, updated_at=?, cleanup_state=? "
                "WHERE id=? AND status=?",
                (
                    OUTBOX_SENT,
                    None,
                    now,
                    CLEANUP_AWAITING_CONFIRMATION,
                    outbox_id,
                    OUTBOX_SENDING,
                ),
            )
            if cur.rowcount != 1:
                conn.rollback()
                return False
            self._upsert_completion_pending_nocommit(
                COMPLETION_KIND_OUTBOX, outbox_id, chat_id, conversation_id, now,
                title=title, last_state=last_state, submitted_at=submitted_at,
                notice_text=notice_text,
            )
            conn.commit()
            return True
        except Exception:
            conn.rollback()
            raise

    def complete_creation_done(
        self,
        job_id: int,
        now: str,
        conversation_id: str,
        *,
        chat_id: int,
        title: str = "",
        last_state: str | None = "running",
        notice_text: str = "",
    ) -> bool:
        """OHB2-STABILIZATION-F02: انتقال طلب الشات (claimed/starting)⇒`done` **و** تسجيل
        intent الإكمال المحلي في **معاملة ذرّية واحدة**. نفس ضمان `complete_outbox_sent`.

        بيرجّع False لو الـ CAS فشل (المستخدم شطب الطلب أو حسمه) — مفيش clobber ولا نجاح وهمي.
        """
        conn = self._conn
        conn.execute("BEGIN IMMEDIATE")
        try:
            cur = conn.execute(
                "UPDATE creation_jobs SET status=?, conversation_id=?, error=NULL, updated_at=? "
                "WHERE id=? AND status IN (?, ?)",
                (CREATION_DONE, conversation_id, now, job_id, CREATION_CLAIMED, CREATION_STARTING),
            )
            if cur.rowcount != 1:
                conn.rollback()
                return False
            self._upsert_completion_pending_nocommit(
                COMPLETION_KIND_CREATION, job_id, chat_id, conversation_id, now,
                title=title, last_state=last_state, notice_text=notice_text,
            )
            conn.commit()
            return True
        except Exception:
            conn.rollback()
            raise

    def get_completion_pending(self, ref_kind: str, ref_id: int) -> CompletionPending | None:
        row = self._conn.execute(
            "SELECT * FROM completion_pending WHERE ref_kind=? AND ref_id=?",
            (ref_kind, ref_id),
        ).fetchone()
        return self._row_to_completion(row) if row else None

    def list_completion_pending(self) -> list[CompletionPending]:
        rows = self._conn.execute(
            "SELECT * FROM completion_pending ORDER BY created_at, ref_kind, ref_id"
        ).fetchall()
        return [self._row_to_completion(r) for r in rows]

    def claim_completion_by_id(
        self,
        ref_kind: str,
        ref_id: int,
        now: str,
        lease_until: str,
    ) -> CompletionPending | None:
        """Atomically lease one specific completion row for a single owner.

        Same ownership rule as `claim_completion_due`: a row is eligible only when it
        is not exhausted and `next_attempt_at` is NULL or due. The lease moves
        `next_attempt_at` forward; if the process dies, the lease expires and the row
        becomes eligible again for bounded recovery.
        """
        row = self._conn.execute(
            "UPDATE completion_pending SET next_attempt_at=? "
            "WHERE ref_kind=? AND ref_id=? AND exhausted=0 "
            "AND (next_attempt_at IS NULL OR next_attempt_at <= ?) "
            "RETURNING *",
            (lease_until, ref_kind, ref_id, now),
        ).fetchone()
        self._conn.commit()
        return self._row_to_completion(row) if row else None

    def release_completion_claim(
        self, ref_kind: str, ref_id: int, lease_until: str
    ) -> bool:
        """Release a lease only when it still matches this owner's lease value.

        Used after a failed notification send so the row is eligible for the normal
        worker retry/backoff path without waiting for lease expiry.
        """
        cur = self._conn.execute(
            "UPDATE completion_pending SET next_attempt_at=NULL "
            "WHERE ref_kind=? AND ref_id=? AND next_attempt_at=?",
            (ref_kind, ref_id, lease_until),
        )
        self._conn.commit()
        return cur.rowcount == 1

    def renew_completion_claim(
        self,
        ref_kind: str,
        ref_id: int,
        lease_until: str,
        now: str,
        new_lease_until: str,
    ) -> bool:
        """Extend only the caller's still-current, unexpired completion lease.

        The lease value is the ownership token: a newer owner has a different
        `next_attempt_at`, so an older worker cannot extend or revive its lease.
        """
        cur = self._conn.execute(
            "UPDATE completion_pending SET next_attempt_at=?, updated_at=? "
            "WHERE ref_kind=? AND ref_id=? AND next_attempt_at=? "
            "AND next_attempt_at > ? AND exhausted=0",
            (new_lease_until, now, ref_kind, ref_id, lease_until, now),
        )
        self._conn.commit()
        return cur.rowcount == 1

    def completion_claim_is_current(
        self, ref_kind: str, ref_id: int, lease_until: str, now: str
    ) -> bool:
        """True only while this exact lease value owns an unexpired row."""
        row = self._conn.execute(
            "SELECT 1 FROM completion_pending "
            "WHERE ref_kind=? AND ref_id=? AND next_attempt_at=? "
            "AND next_attempt_at > ? AND exhausted=0",
            (ref_kind, ref_id, lease_until, now),
        ).fetchone()
        return row is not None

    def claim_completion_due(self, now: str, lease_until: str) -> CompletionPending | None:
        """يحجز **ذرّياً** أقدم عنصر إكمال مؤهّل (غير مستنفد وموعد محاولته حان) وياخده.

        - `exhausted=1` **مستبعد** (مايفضلش يعطّل العناصر السليمة).
        - `next_attempt_at` في المستقبل ⇒ مؤجّل، مش مؤهّل (backoff دائم).
        - الحجز = كتابة `next_attempt_at=lease_until` (إجارة قصيرة) في نفس الجملة، فمستحيل
          اتنين worker/دورة ياخدوا نفس الصف (safe concurrent claiming). لو العملية وقعت
          قبل الإكمال، الإجارة بتنتهي والصف يرجع مؤهّل (تعافٍ آمن).
        بترجّع العنصر بعد الحجز أو None لو مفيش مؤهّل.
        """
        row = self._conn.execute(
            "UPDATE completion_pending SET next_attempt_at=? "
            "WHERE (ref_kind, ref_id) = ("
            "  SELECT ref_kind, ref_id FROM completion_pending "
            "  WHERE exhausted=0 AND (next_attempt_at IS NULL OR next_attempt_at <= ?) "
            "  ORDER BY COALESCE(next_attempt_at, created_at), created_at, ref_kind, ref_id "
            "  LIMIT 1) "
            "RETURNING *",
            (lease_until, now),
        ).fetchone()
        self._conn.commit()
        return self._row_to_completion(row) if row else None

    def bump_completion_attempt(
        self,
        ref_kind: str,
        ref_id: int,
        now: str,
        error: str | None = None,
        next_attempt_at: str | None = None,
        max_attempts: int | None = None,
        lease_until: str | None = None,
    ) -> int:
        """يزوّد عدّاد المحاولات/الفشل، يجدول إعادة المحاولة، ويرجّع عدد المحاولات الجديد
        (0 لو الصف اتشال).

        لو `max_attempts` اتحدّد ووصلنا له ⇒ نعلّم الصف `exhausted=1` (حالة ظاهرة للمشغّل،
        مايتشالش). الفشل مش بيتحوّل لنجاح أبدًا.

        `lease_until` (اختياري) = قيمة الإجارة التي يملكها المستدعي. عند تمريرها، لا
        تُكتب المحاولة إلا لو الإجارة ما زالت مطابقة وغير منتهية؛ العامل القديم لا يجدول
        أو يستنفد صفًا استولى عليه مالك أحدث.
        """
        if lease_until is None:
            row = self._conn.execute(
                "UPDATE completion_pending SET attempts=attempts+1, failures=failures+1, "
                "last_error=?, next_attempt_at=?, updated_at=?, "
                "exhausted=CASE WHEN ? IS NOT NULL AND attempts+1 >= ? THEN 1 ELSE exhausted END "
                "WHERE ref_kind=? AND ref_id=? RETURNING attempts",
                (error, next_attempt_at, now, max_attempts, max_attempts, ref_kind, ref_id),
            ).fetchone()
        else:
            row = self._conn.execute(
                "UPDATE completion_pending SET attempts=attempts+1, failures=failures+1, "
                "last_error=?, next_attempt_at=?, updated_at=?, "
                "exhausted=CASE WHEN ? IS NOT NULL AND attempts+1 >= ? THEN 1 ELSE exhausted END "
                "WHERE ref_kind=? AND ref_id=? AND next_attempt_at=? "
                "AND next_attempt_at > ? RETURNING attempts",
                (
                    error, next_attempt_at, now, max_attempts, max_attempts,
                    ref_kind, ref_id, lease_until, now,
                ),
            ).fetchone()
        self._conn.commit()
        return int(row["attempts"]) if row else 0

    def clear_completion_pending(
        self, ref_kind: str, ref_id: int, lease_until: str | None = None
    ) -> bool:
        """Delete a completion row, optionally only while the caller owns the lease.

        Production completion paths pass their lease value. A stale worker whose lease
        expired and was replaced cannot delete the newer owner's row; the no-lease form
        remains for legacy/admin/test callers.
        """
        if lease_until is None:
            cur = self._conn.execute(
                "DELETE FROM completion_pending WHERE ref_kind=? AND ref_id=?",
                (ref_kind, ref_id),
            )
        else:
            cur = self._conn.execute(
                "DELETE FROM completion_pending WHERE ref_kind=? AND ref_id=? "
                "AND next_attempt_at=?",
                (ref_kind, ref_id, lease_until),
            )
        self._conn.commit()
        return cur.rowcount == 1

    def rearm_completion_pending(self, ref_kind: str, ref_id: int, now: str) -> bool:
        """يعيد تأهيل عنصر مستنفد (يرجّعه مؤهّل للمحاولة) — تدخّل المشغّل الصريح.

        بيصفّر `exhausted` و`next_attempt_at` و`attempts` (محاولة جديدة) من غير أي عملية
        خارجية. بترجّع True لو فيه صف اتغيّر.
        """
        cur = self._conn.execute(
            "UPDATE completion_pending SET exhausted=0, next_attempt_at=NULL, attempts=0, "
            "last_error=NULL, updated_at=? WHERE ref_kind=? AND ref_id=?",
            (now, ref_kind, ref_id),
        )
        self._conn.commit()
        return cur.rowcount == 1

    def list_completion_exhausted(self) -> list[CompletionPending]:
        rows = self._conn.execute(
            "SELECT * FROM completion_pending WHERE exhausted=1 "
            "ORDER BY updated_at, ref_kind, ref_id"
        ).fetchall()
        return [self._row_to_completion(r) for r in rows]

    def count_completion_pending(self) -> int:
        """عدد أعمال الإكمال المحلي المعلّقة (لإعلان الحالة الصادقة عند عدم اليقين)."""
        row = self._conn.execute("SELECT COUNT(*) AS n FROM completion_pending").fetchone()
        return int(row["n"])

    def completion_stats(self, now: str) -> dict:
        """ملخّص حالة الإكمال المحلي (محدود، بلا محتوى حساس) للرصد/الجاهزية.

        بيرجّع: pending (الكل)، eligible (غير مستنفد وموعد محاولته حان)، deferred
        (غير مستنفد لكن مجدول لمستقبل)، exhausted (مطلوب تدخّل)، oldest_pending_at.
        """
        row = self._conn.execute(
            "SELECT "
            " COUNT(*) AS pending, "
            " SUM(CASE WHEN exhausted=0 AND (next_attempt_at IS NULL OR next_attempt_at <= ?)"
            "          THEN 1 ELSE 0 END) AS eligible, "
            " SUM(CASE WHEN exhausted=0 AND next_attempt_at IS NOT NULL AND next_attempt_at > ?"
            "          THEN 1 ELSE 0 END) AS deferred, "
            " SUM(CASE WHEN exhausted=1 THEN 1 ELSE 0 END) AS exhausted, "
            " MIN(created_at) AS oldest "
            "FROM completion_pending",
            (now, now),
        ).fetchone()
        return {
            "pending": int(row["pending"] or 0),
            "eligible": int(row["eligible"] or 0),
            "deferred": int(row["deferred"] or 0),
            "exhausted": int(row["exhausted"] or 0),
            "oldest_pending_at": row["oldest"],
        }

    def count_legacy_unresolved_completions(self) -> int:
        """عدد الصفوف القديمة اللي **مستحيل** نحدّد بأمان إن إكمالها المحلي ضاع.

        `outbox` في حالة `sent` أو `creation_jobs` في `done` من غير صف إكمال محفوظ.
        دول ممكن يكونوا (أ) اكتملوا فعلًا قبل الإصلاح الذرّي (الإكمال اتشال بعد النجاح)،
        أو (ب) وقعوا في نافذة الـ crash القديمة. **مفيش أي علامة دائمة تفرّق بينهم**، فبدل
        ما نخترع إشعارات مكرّرة لصفوف مكتملة، بنسيبهم ظاهرين للمشغّل (حالة غير محلولة
        صريحة) مع إمكانية تسوية يدوية لكل مرجع. **مافيش POST خارجي ولا اختلاق نجاح.**
        """
        row = self._conn.execute(
            "SELECT ("
            "  (SELECT COUNT(*) FROM outbox o "
            "     LEFT JOIN completion_pending c ON c.ref_kind=? AND c.ref_id=o.id "
            "   WHERE o.status=? AND c.ref_kind IS NULL "
            "     AND o.chat_id IS NOT NULL AND o.conversation_id IS NOT NULL "
            "     AND o.conversation_id != '' "
            "     AND o.conversation_id NOT IN (SELECT conversation_id FROM deleted_conversations)) + "
            "  (SELECT COUNT(*) FROM creation_jobs j "
            "     LEFT JOIN completion_pending c ON c.ref_kind=? AND c.ref_id=j.id "
            "   WHERE j.status=? AND c.ref_kind IS NULL "
            "     AND j.conversation_id IS NOT NULL AND j.chat_id IS NOT NULL "
            "     AND j.conversation_id NOT IN (SELECT conversation_id FROM deleted_conversations)) "
            ") AS n",
            (COMPLETION_KIND_OUTBOX, OUTBOX_SENT, COMPLETION_KIND_CREATION, CREATION_DONE),
        ).fetchone()
        return int(row["n"] or 0)

    def reconcile_legacy_completion(self, ref_kind: str, ref_id: int, now: str) -> bool:
        """تسوية **يدوية صريحة** لصف قديم واحد (تدخّل المشغّل): ينشئ intent إكمال محلي.

        بتشتغل بس على صف `sent`/`done` من غير intent موجود (وإلا False). بتشتقّ البيانات من
        الحقول الموجودة فعلًا (chat_id، conversation_id، title) — **مفيش POST خارجي**. بعد
        التسوية، الإكمال بيتنفّذ بأمان (idempotent). بترجّع True لو اتسوّى.
        """
        if ref_kind == COMPLETION_KIND_OUTBOX:
            row = self._conn.execute(
                "SELECT o.id, o.conversation_id, o.chat_id, o.updated_at, '' AS title "
                "FROM outbox o "
                "WHERE o.id=? AND o.status=? AND o.chat_id IS NOT NULL "
                "  AND o.conversation_id IS NOT NULL AND o.conversation_id != ''",
                (ref_id, OUTBOX_SENT),
            ).fetchone()
            if row is None:
                return False
            # OHB2-C7 (RESURRECTION-FIX): شات متشاهد حذف ⇒ مفيش تسوية (مفيش إحياء).
            if self.is_deleted(row["conversation_id"]):
                return False
            self._upsert_completion_pending_nocommit(
                COMPLETION_KIND_OUTBOX, int(row["id"]), int(row["chat_id"]),
                row["conversation_id"], now, title=row["title"] or "",
                last_state="", submitted_at=row["updated_at"], notice_text="",
            )
        elif ref_kind == COMPLETION_KIND_CREATION:
            row = self._conn.execute(
                "SELECT j.id, j.conversation_id, j.chat_id, j.repo FROM creation_jobs j "
                "WHERE j.id=? AND j.status=? AND j.conversation_id IS NOT NULL "
                "  AND j.chat_id IS NOT NULL",
                (ref_id, CREATION_DONE),
            ).fetchone()
            if row is None:
                return False
            # OHB2-C7 (RESURRECTION-FIX): شات متشاهد حذف ⇒ مفيش تسوية (مفيش إحياء).
            if self.is_deleted(row["conversation_id"]):
                return False
            self._upsert_completion_pending_nocommit(
                COMPLETION_KIND_CREATION, int(row["id"]), int(row["chat_id"]),
                row["conversation_id"], now, title=row["repo"] or "",
                last_state="running", notice_text="",
            )
        else:
            return False
        self._conn.commit()
        return True

    @staticmethod
    def _row_to_completion(row: sqlite3.Row) -> CompletionPending:
        return CompletionPending(
            ref_kind=row["ref_kind"],
            ref_id=row["ref_id"],
            chat_id=row["chat_id"],
            conversation_id=row["conversation_id"],
            title=row["title"] or "",
            last_state=row["last_state"],
            submitted_at=row["submitted_at"],
            notice_text=row["notice_text"] or "",
            attempts=row["attempts"],
            last_error=row["last_error"],
            next_attempt_at=row["next_attempt_at"],
            failures=row["failures"] if "failures" in row.keys() else 0,
            exhausted=row["exhausted"] if "exhausted" in row.keys() else 0,
            created_at=row["created_at"],
            updated_at=row["updated_at"],
        )

    # ------------------------------------------------------------- preferences
    # إعدادات عامة مفاتيح/قيم. منفصلة عن الأسرار (الأسرار متغيرات بيئة بس). تفضيل
    # الإشعارات الافتراضي «مفعّل» (الميزة شغّالة افتراضيًا)، وبيبقى موجود بعد إعادة التشغيل.
    NOTIFICATIONS_KEY = "notifications_enabled"
    # OHB2-MANUAL-POLLING-OUTCOME: مفتاح الحدّ المحلي للإقرار (مش إقرار تيليجرام).
    ACK_BOUNDARY_KEY = "acknowledgment_boundary"
    # OHB2-R2-F01: دورة حياة الاستطلاع. تيليجرام بيختار update_id عشوائيًا بعد أسبوع
    # بلا تحديثات، فممكن يجي رقم أقل من الحدّ القديم. بنفصل الحالة (الحدّ + آخر مدخل +
    # سجل الديدَب) بدورة حياة جديدة بدل تخفيض الحدّ داخل نفس الدورة.
    POLLING_LIFECYCLE_KEY = "polling_lifecycle"
    ACK_BOUNDARY_LIFECYCLE_KEY = "acknowledgment_boundary_lifecycle"
    POLLING_LIFECYCLE_STARTED_AT_KEY = "polling_lifecycle_started_at"
    POLLING_LIFECYCLE_PREVIOUS_BOUNDARY_KEY = "polling_lifecycle_previous_boundary"
    # آخر نشاط معالجة **حقيقي** (مش تحديث عرض الرد). مصدر قرار إعادة الضبط.
    POLLING_LAST_ACTIVITY_AT_KEY = "polling_last_activity_at"
    POLLING_IDLE_RESET = timedelta(days=7)
    TOKEN_FINGERPRINT_KEY = "telegram_token_fingerprint"

    @staticmethod
    def fingerprint_token(token: str) -> str:
        """SHA-256 of the token for change verification; the token itself is never stored."""
        return hashlib.sha256(str(token).encode("utf-8")).hexdigest()

    def get_token_fingerprint(self) -> str | None:
        return self.get_setting(self.TOKEN_FINGERPRINT_KEY)

    def record_token_fingerprint(self, token: str) -> None:
        """Record the first token fingerprint; never overwrite a different one.

        Preserving the old fingerprint is deliberate: if the bot starts with a new
        token before the owner runs the rotation tool, the tool can still prove that
        the token changed. Overwriting would destroy that evidence.
        """
        if not token:
            return
        fingerprint = self.fingerprint_token(token)
        stored = self.get_token_fingerprint()
        if stored is None:
            self.set_setting(self.TOKEN_FINGERPRINT_KEY, fingerprint)
        elif stored != fingerprint:
            log.warning(
                "R2-F01: بصمة توكن البوت الحالية مختلفة عن المحفوظة — "
                "البصمة القديمة محفوظة للتحقق؛ استخدم أداة reset قبل أي clear-seen."
            )

    def set_token_fingerprint_verified(self, fingerprint: str) -> None:
        """Update the fingerprint only after an audited token-change operation."""
        if fingerprint:
            self.set_setting(self.TOKEN_FINGERPRINT_KEY, str(fingerprint))

    # ------------------------------------------------ polling owner lease
    POLLER_LEASE_KEY = "poller"

    def acquire_polling_lease(
        self, owner_id: str, now: str, ttl_seconds: float
    ) -> bool:
        """Atomically acquire/renew the single poller-owner lease.

        Returns False while another owner's lease is still valid. An expired lease is
        reclaimable, which is the crash-recovery path.
        """
        now_dt = _parse_iso(now)
        if now_dt is None or not owner_id:
            return False
        expires = (now_dt + timedelta(seconds=float(ttl_seconds))).isoformat()
        conn = self._conn
        conn.execute("BEGIN IMMEDIATE")
        try:
            row = conn.execute(
                "SELECT owner_id, acquired_at, expires_at FROM polling_owner_lease "
                "WHERE lease_key=?",
                (self.POLLER_LEASE_KEY,),
            ).fetchone()
            if row is not None and row["owner_id"] != owner_id:
                current_expiry = _parse_iso(row["expires_at"])
                if current_expiry is not None and current_expiry > now_dt:
                    conn.rollback()
                    return False
            acquired_at = (
                row["acquired_at"] if row is not None and row["owner_id"] == owner_id else now
            )
            conn.execute(
                "INSERT INTO polling_owner_lease"
                "(lease_key, owner_id, acquired_at, heartbeat_at, expires_at) "
                "VALUES(?, ?, ?, ?, ?) "
                "ON CONFLICT(lease_key) DO UPDATE SET "
                "owner_id=excluded.owner_id, acquired_at=excluded.acquired_at, "
                "heartbeat_at=excluded.heartbeat_at, expires_at=excluded.expires_at",
                (self.POLLER_LEASE_KEY, owner_id, acquired_at, now, expires),
            )
            conn.commit()
            return True
        except Exception:
            conn.rollback()
            raise

    def renew_polling_lease(
        self, owner_id: str, now: str, ttl_seconds: float
    ) -> bool:
        now_dt = _parse_iso(now)
        if now_dt is None or not owner_id:
            return False
        expires = (now_dt + timedelta(seconds=float(ttl_seconds))).isoformat()
        cur = self._conn.execute(
            "UPDATE polling_owner_lease SET heartbeat_at=?, expires_at=? "
            "WHERE lease_key=? AND owner_id=?",
            (now, expires, self.POLLER_LEASE_KEY, owner_id),
        )
        self._conn.commit()
        return cur.rowcount == 1

    def release_polling_lease(self, owner_id: str) -> bool:
        cur = self._conn.execute(
            "DELETE FROM polling_owner_lease WHERE lease_key=? AND owner_id=?",
            (self.POLLER_LEASE_KEY, owner_id),
        )
        self._conn.commit()
        return cur.rowcount == 1

    def get_polling_lease(self) -> dict | None:
        row = self._conn.execute(
            "SELECT * FROM polling_owner_lease WHERE lease_key=?",
            (self.POLLER_LEASE_KEY,),
        ).fetchone()
        return dict(row) if row is not None else None

    def clear_polling_lease(self) -> int:
        """Operator-only cleanup after the bot is stopped (token rotation/reset)."""
        cur = self._conn.execute(
            "DELETE FROM polling_owner_lease WHERE lease_key=?",
            (self.POLLER_LEASE_KEY,),
        )
        self._conn.commit()
        return cur.rowcount

    # ------------------------------------------------ per-update claim
    CLAIM_ACQUIRED = "claimed"
    CLAIM_BUSY = "busy"
    CLAIM_FINAL = "final"
    CLAIM_PREVIOUS_LIFECYCLE = "previous"

    def claim_update_processing(
        self,
        lifecycle: int,
        update_id: int,
        owner_id: str,
        now: str,
        ttl_seconds: float,
    ) -> str:
        """Claim one update for execution without marking it completed.

        A claim is only "in progress"; it expires after a crash and never becomes an
        acknowledgement by itself. Current processed/resolved rows are final; current
        failure rows remain retryable. Previous-lifecycle ids are blocked for automatic
        dispatch.
        """
        now_dt = _parse_iso(now)
        if now_dt is None or not owner_id:
            return self.CLAIM_BUSY
        expires = (now_dt + timedelta(seconds=float(ttl_seconds))).isoformat()
        conn = self._conn
        conn.execute("BEGIN IMMEDIATE")
        try:
            current = self._get_polling_lifecycle_in_txn(conn)
            target = int(lifecycle)
            if target != current:
                conn.rollback()
                return self.CLAIM_PREVIOUS_LIFECYCLE
            processed = conn.execute(
                "SELECT outcome FROM processed_updates WHERE update_id=? AND lifecycle=?",
                (int(update_id), target),
            ).fetchone()
            resolved = conn.execute(
                "SELECT 1 FROM update_resolutions "
                "WHERE update_id=? AND action=? AND lifecycle=? LIMIT 1",
                (int(update_id), self.SKIP_RESOLUTION_ACTION, target),
            ).fetchone()
            if resolved is not None or processed is not None:
                # Any current durable processed row (including legacy NULL) is final:
                # a duplicate worker wakeup must not execute the handler again.
                conn.rollback()
                return self.CLAIM_FINAL
            if self._previous_lifecycle_state_in_txn(conn, update_id) is not None:
                conn.rollback()
                return self.CLAIM_PREVIOUS_LIFECYCLE
            row = conn.execute(
                "SELECT owner_id, expires_at FROM update_processing_claims "
                "WHERE lifecycle=? AND update_id=?",
                (target, int(update_id)),
            ).fetchone()
            if row is not None and row["owner_id"] != owner_id:
                existing_expiry = _parse_iso(row["expires_at"])
                if existing_expiry is not None and existing_expiry > now_dt:
                    conn.rollback()
                    return self.CLAIM_BUSY
            conn.execute(
                "INSERT INTO update_processing_claims"
                "(lifecycle, update_id, owner_id, claimed_at, expires_at) "
                "VALUES(?, ?, ?, ?, ?) "
                "ON CONFLICT(lifecycle, update_id) DO UPDATE SET "
                "owner_id=excluded.owner_id, claimed_at=excluded.claimed_at, "
                "expires_at=excluded.expires_at",
                (target, int(update_id), owner_id, now, expires),
            )
            conn.commit()
            return self.CLAIM_ACQUIRED
        except Exception:
            conn.rollback()
            raise

    def release_update_claim(
        self, lifecycle: int, update_id: int, owner_id: str
    ) -> bool:
        cur = self._conn.execute(
            "DELETE FROM update_processing_claims "
            "WHERE lifecycle=? AND update_id=? AND owner_id=?",
            (int(lifecycle), int(update_id), owner_id),
        )
        self._conn.commit()
        return cur.rowcount == 1

    def delete_update_claim(self, lifecycle: int, update_id: int) -> None:
        self._conn.execute(
            "DELETE FROM update_processing_claims WHERE lifecycle=? AND update_id=?",
            (int(lifecycle), int(update_id)),
        )
        self._conn.commit()

    def get_update_claim(self, lifecycle: int, update_id: int) -> dict | None:
        row = self._conn.execute(
            "SELECT * FROM update_processing_claims WHERE lifecycle=? AND update_id=?",
            (int(lifecycle), int(update_id)),
        ).fetchone()
        return dict(row) if row is not None else None

    def prune_expired_update_claims(self, now: str) -> int:
        now_dt = _parse_iso(now)
        if now_dt is None:
            return 0
        cur = self._conn.execute(
            "DELETE FROM update_processing_claims WHERE expires_at <= ?",
            (now,),
        )
        self._conn.commit()
        return cur.rowcount

    # آخر شات فتحه/اختاره المالك فعلًا. المفتاح لكل telegram_id عشان العزل.
    LAST_ACCESSED_CONVERSATION_KEY_PREFIX = "last_accessed_conversation:"
    _TRUE_VALUES = frozenset({"1", "true", "yes", "on"})

    @classmethod
    def _last_accessed_key(cls, telegram_id: int) -> str:
        return f"{cls.LAST_ACCESSED_CONVERSATION_KEY_PREFIX}{int(telegram_id)}"

    def get_setting(self, key: str, default: str | None = None) -> str | None:
        row = self._conn.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
        return row["value"] if row else default

    def _set_setting_nocommit(self, key: str, value: str) -> None:
        self._conn.execute(
            "INSERT INTO settings(key, value) VALUES(?, ?) "
            "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
            (key, value),
        )

    def _delete_setting_nocommit(self, key: str) -> None:
        self._conn.execute("DELETE FROM settings WHERE key=?", (key,))

    def set_setting(self, key: str, value: str) -> None:
        self._set_setting_nocommit(key, value)
        self._conn.commit()

    # Single active bot control message (/start and /chat). Stored in the existing
    # settings key/value table: no parallel state store and no schema migration.
    ACTIVE_CONTROL_MESSAGE_KEY_PREFIX = "active_control_message:"
    CONTROL_MESSAGE_DIAGNOSTIC_KEY_PREFIX = "control_message_diagnostic:"
    CONTROL_MESSAGE_REPLACEMENT_KEY_PREFIX = "control_message_replacement:"

    @classmethod
    def _active_control_message_key(cls, chat_id: int) -> str:
        return f"{cls.ACTIVE_CONTROL_MESSAGE_KEY_PREFIX}{int(chat_id)}"

    @classmethod
    def _control_message_diagnostic_key(cls, chat_id: int) -> str:
        return f"{cls.CONTROL_MESSAGE_DIAGNOSTIC_KEY_PREFIX}{int(chat_id)}"

    @classmethod
    def _control_message_replacement_key(cls, chat_id: int) -> str:
        return f"{cls.CONTROL_MESSAGE_REPLACEMENT_KEY_PREFIX}{int(chat_id)}"

    def begin_control_message_replacement(
        self,
        chat_id: int,
        previous_message_id: int | None,
        command: str,
    ) -> None:
        """Persist a pre-send uncertainty marker for a control-message replacement.

        The marker is written before the old message is deleted and before Telegram
        is called. It survives a crash after Telegram accepts the new message but
        before the new message ID is stored, which is the irreducible crash window
        of delete-before-send + persist-after-send.
        """
        if command not in ("start", "chat"):
            raise ValueError("unsupported control command")
        if previous_message_id is not None and (
            not isinstance(previous_message_id, int)
            or isinstance(previous_message_id, bool)
            or previous_message_id <= 0
        ):
            raise ValueError("invalid previous control message id")
        payload = json.dumps(
            {
                "chat_id": int(chat_id),
                "previous_message_id": previous_message_id,
                "command": command,
                "started_at": datetime.now(timezone.utc).isoformat(),
            },
            ensure_ascii=False,
            separators=(",", ":"),
        )
        self.set_setting(self._control_message_replacement_key(chat_id), payload)

    def get_control_message_replacement(self, chat_id: int) -> dict | None:
        """Return an unresolved pre-send replacement marker, if valid.

        Invalid/partial markers are cleared rather than trusted, matching the active
        control-message state policy. A valid marker means an earlier replacement
        may have reached Telegram without its message ID being persisted.
        """
        raw = self.get_setting(self._control_message_replacement_key(chat_id))
        if not raw:
            return None
        try:
            data = json.loads(raw)
            if not isinstance(data, dict):
                raise ValueError("invalid control replacement")
            stored_chat_id = data.get("chat_id")
            previous_message_id = data.get("previous_message_id")
            command = data.get("command")
            started_at = data.get("started_at")
            if (
                not isinstance(stored_chat_id, int)
                or isinstance(stored_chat_id, bool)
                or stored_chat_id != int(chat_id)
                or (
                    previous_message_id is not None
                    and (
                        not isinstance(previous_message_id, int)
                        or isinstance(previous_message_id, bool)
                        or previous_message_id <= 0
                    )
                )
                or command not in ("start", "chat")
                or not isinstance(started_at, str)
            ):
                raise ValueError("invalid control replacement")
            return {
                "chat_id": stored_chat_id,
                "previous_message_id": previous_message_id,
                "command": command,
                "started_at": started_at,
            }
        except (TypeError, ValueError, json.JSONDecodeError):
            log.warning(
                "حالة استبدال رسالة التحكم غير صالحة للشات %s — مسحها بأمان",
                chat_id,
            )
            self.clear_control_message_replacement(chat_id)
            return None

    def clear_control_message_replacement(self, chat_id: int) -> None:
        with self._conn:
            self._delete_setting_nocommit(self._control_message_replacement_key(chat_id))

    def get_active_control_message(self, chat_id: int) -> dict | None:
        """Return the stored active control message for ``chat_id``, if valid.

        Corrupt/partial state is cleared rather than trusted. The caller still
        treats the absence as "nothing to delete", which is the safe direction.
        """
        raw = self.get_setting(self._active_control_message_key(chat_id))
        if not raw:
            return None
        try:
            data = json.loads(raw)
            if not isinstance(data, dict):
                raise ValueError("invalid active control message")
            stored_chat_id = data.get("chat_id")
            message_id = data.get("message_id")
            command = data.get("command")
            if (
                not isinstance(stored_chat_id, int)
                or isinstance(stored_chat_id, bool)
                or stored_chat_id != int(chat_id)
                or not isinstance(message_id, int)
                or isinstance(message_id, bool)
                or message_id <= 0
                or command not in ("start", "chat")
            ):
                raise ValueError("invalid active control message")
            return {
                "chat_id": stored_chat_id,
                "message_id": message_id,
                "command": command,
            }
        except (TypeError, ValueError, json.JSONDecodeError):
            log.warning(
                "حالة رسالة التحكم النشطة غير صالحة للشات %s — مسحها بأمان", chat_id
            )
            self.clear_active_control_message(chat_id)
            return None

    def set_active_control_message(
        self, chat_id: int, message_id: int, command: str
    ) -> None:
        if command not in ("start", "chat"):
            raise ValueError("unsupported control command")
        if not isinstance(message_id, int) or isinstance(message_id, bool) or message_id <= 0:
            raise ValueError("invalid control message id")
        payload = json.dumps(
            {
                "chat_id": int(chat_id),
                "message_id": int(message_id),
                "command": command,
            },
            ensure_ascii=False,
            separators=(",", ":"),
        )
        with self._conn:
            self._set_setting_nocommit(self._active_control_message_key(chat_id), payload)
            self._delete_setting_nocommit(self._control_message_diagnostic_key(chat_id))
            self._delete_setting_nocommit(self._control_message_replacement_key(chat_id))

    def clear_active_control_message(self, chat_id: int) -> None:
        with self._conn:
            self._delete_setting_nocommit(self._active_control_message_key(chat_id))

    def record_control_message_diagnostic(
        self,
        chat_id: int,
        code: str,
        *,
        command: str | None = None,
        message_id: int | None = None,
        error_type: str | None = None,
    ) -> None:
        payload = json.dumps(
            {
                "code": str(code),
                "command": command,
                "message_id": message_id,
                "error_type": error_type,
                "at": datetime.now(timezone.utc).isoformat(),
            },
            ensure_ascii=False,
            separators=(",", ":"),
        )
        self.set_setting(self._control_message_diagnostic_key(chat_id), payload)

    def get_control_message_diagnostic(self, chat_id: int) -> dict | None:
        raw = self.get_setting(self._control_message_diagnostic_key(chat_id))
        if not raw:
            return None
        try:
            data = json.loads(raw)
            return data if isinstance(data, dict) else None
        except (TypeError, ValueError, json.JSONDecodeError):
            return None

    def clear_control_message_diagnostic(self, chat_id: int) -> None:
        with self._conn:
            self._delete_setting_nocommit(self._control_message_diagnostic_key(chat_id))

    # ------------------------------------------------ OHB2-R2-F01: polling lifecycle
    def get_polling_lifecycle(self) -> int:
        """دورة حياة الاستطلاع الحالية (0 لو لسه مفيش إعادة ضبط)."""
        return self._get_polling_lifecycle_in_txn(self._conn)

    def _get_polling_lifecycle_in_txn(self, conn) -> int:
        row = conn.execute(
            "SELECT value FROM settings WHERE key=?", (self.POLLING_LIFECYCLE_KEY,)
        ).fetchone()
        try:
            return max(0, int(row["value"])) if row is not None and row["value"] is not None else 0
        except (TypeError, ValueError):
            return 0

    def get_polling_lifecycle_started_at(self) -> str | None:
        return self.get_setting(self.POLLING_LIFECYCLE_STARTED_AT_KEY)

    def _read_polling_last_activity(self, conn) -> str | None:
        """آخر نشاط معالجة موثوق — **مش** `agent_response_display.updated_at`.

        الأولوية: الإعداد الصريح `polling_last_activity_at` (يتكتب مع أي معالجة/مدخل
        مقبول/إعادة ضبط). لو المفتاح **مفقود** (ترقية من نسخة قديمة) بنستخدم أقصى وقت
        معالجة/فشل/آخر مدخل مالك. لو المفتاح موجود لكن تالف ⇒ None (فشل آمن: مفيش reset
        تلقائي) — ممنوع تفسير قيمة تالفة كسكون.
        """
        raw = conn.execute(
            "SELECT value FROM settings WHERE key=?", (self.POLLING_LAST_ACTIVITY_AT_KEY,)
        ).fetchone()
        if raw is not None:
            value = raw["value"]
            return value if _parse_iso(value) is not None else None
        candidates: list[str] = []
        row = conn.execute("SELECT MAX(processed_at) AS ts FROM processed_updates").fetchone()
        if row is not None and row["ts"]:
            candidates.append(row["ts"])
        row = conn.execute("SELECT MAX(failed_at) AS ts FROM update_failures").fetchone()
        if row is not None and row["ts"]:
            candidates.append(row["ts"])
        row = conn.execute(
            "SELECT MAX(last_input_at) AS ts FROM agent_response_display"
        ).fetchone()
        if row is not None and row["ts"]:
            candidates.append(row["ts"])
        parsed = [(ts, _parse_iso(ts)) for ts in candidates if _parse_iso(ts) is not None]
        if not parsed:
            return None
        return max(parsed, key=lambda pair: pair[1])[0]

    def get_polling_last_activity_at(self) -> str | None:
        return self._read_polling_last_activity(self._conn)

    def _boundary_and_lifecycle_in_txn(self, conn) -> tuple[int | None, int | None]:
        boundary_row = conn.execute(
            "SELECT value FROM settings WHERE key=?", (self.ACK_BOUNDARY_KEY,)
        ).fetchone()
        lifecycle_row = conn.execute(
            "SELECT value FROM settings WHERE key=?", (self.ACK_BOUNDARY_LIFECYCLE_KEY,)
        ).fetchone()
        try:
            boundary = (
                int(boundary_row["value"])
                if boundary_row is not None and boundary_row["value"] is not None
                else None
            )
        except (TypeError, ValueError):
            boundary = None
        try:
            boundary_lifecycle = (
                int(lifecycle_row["value"])
                if lifecycle_row is not None and lifecycle_row["value"] is not None
                else 0
            )
        except (TypeError, ValueError):
            boundary_lifecycle = None
        return boundary, boundary_lifecycle

    def maybe_reset_polling_lifecycle(self, now: str) -> bool:
        """Reset the polling lifecycle automatically after >=7 days of real inactivity.

        The reset is only considered when a current-lifecycle acknowledgement boundary
        exists and an authoritative activity timestamp proves the idle gap. Missing or
        malformed evidence is a fail-safe no-op. The actual reset is atomic; it increments
        the lifecycle, clears the boundary, and records the reset time as the new activity
        anchor so a restart does not reset again.
        """
        now_dt = _parse_iso(now)
        if now_dt is None:
            log.warning("R2-F01: وقت إعادة الضبط غير صالح — تخطّي الفحص (فشل آمن)")
            return False
        boundary = self.get_acknowledgment_boundary()
        if boundary is None:
            return False
        activity_raw = self.get_polling_last_activity_at()
        activity = _parse_iso(activity_raw)
        if activity is None:
            log.warning(
                "R2-F01: مفيش وقت نشاط موثوق لإعادة ضبط دورة الاستطلاع — "
                "تخطّي تلقائي (فشل آمن؛ راجع إجراء المشغّل)"
            )
            return False
        if now_dt - activity < self.POLLING_IDLE_RESET:
            return False
        return self._reset_polling_lifecycle(
            now, force=False, reason="idle>=7d", evidence="idle>=7d"
        )

    def reset_polling_lifecycle(
        self,
        now: str,
        *,
        force: bool = True,
        reason: str = "operator",
        clear_seen: bool = False,
        confirm_token_change: bool = False,
        token_fingerprint_before: str | None = None,
        token_fingerprint_after: str | None = None,
        evidence: str | None = None,
    ) -> bool:
        """Explicit owner-controlled lifecycle reset (same atomic mechanism).

        The default is non-destructive: old processed/failure/resolution rows remain
        visible and lifecycle-scoped. `clear_seen=True` is accepted only with an
        explicit token-change confirmation and two different non-empty SHA-256
        fingerprints (before/after). A same-token or unverifiable request returns
        False without deleting anything. The token itself is never stored.
        """
        if clear_seen:
            if not confirm_token_change:
                log.warning(
                    "R2-F01: clear_seen مرفوض — مفيش تأكيد صريح لتغيّر التوكن؛ "
                    "مفيش أي حذف"
                )
                return False
            if (
                not token_fingerprint_before
                or not token_fingerprint_after
                or token_fingerprint_before == token_fingerprint_after
            ):
                log.warning(
                    "R2-F01: clear_seen مرفوض — بصمات التوكن غير كافية/متطابقة؛ "
                    "مفيش أي حذف"
                )
                return False
        return self._reset_polling_lifecycle(
            now,
            force=force,
            reason=reason,
            clear_seen=clear_seen,
            token_fingerprint_before=token_fingerprint_before,
            token_fingerprint_after=token_fingerprint_after,
            evidence=evidence,
        )

    def _reset_polling_lifecycle(
        self,
        now: str,
        *,
        force: bool,
        reason: str,
        clear_seen: bool = False,
        token_fingerprint_before: str | None = None,
        token_fingerprint_after: str | None = None,
        evidence: str | None = None,
    ) -> bool:
        now_dt = _parse_iso(now)
        if now_dt is None:
            log.warning("R2-F01: وقت إعادة الضبط غير صالح — مفيش تغيير")
            return False
        conn = self._conn
        conn.execute("BEGIN IMMEDIATE")
        try:
            current = self._get_polling_lifecycle_in_txn(conn)
            boundary, boundary_lifecycle = self._boundary_and_lifecycle_in_txn(conn)
            activity_raw = self._read_polling_last_activity(conn)
            activity = _parse_iso(activity_raw)
            if not force:
                if boundary is None or boundary_lifecycle != current:
                    conn.rollback()
                    return False
                if activity is None or (now_dt - activity) < self.POLLING_IDLE_RESET:
                    conn.rollback()
                    return False
            new_lifecycle = current + 1
            self._set_setting_nocommit(self.POLLING_LIFECYCLE_KEY, str(new_lifecycle))
            self._set_setting_nocommit(self.POLLING_LIFECYCLE_STARTED_AT_KEY, now)
            self._set_setting_nocommit(self.POLLING_LAST_ACTIVITY_AT_KEY, now)
            if boundary is not None:
                self._set_setting_nocommit(
                    self.POLLING_LIFECYCLE_PREVIOUS_BOUNDARY_KEY, str(boundary)
                )
            self._delete_setting_nocommit(self.ACK_BOUNDARY_KEY)
            self._delete_setting_nocommit(self.ACK_BOUNDARY_LIFECYCLE_KEY)
            if clear_seen:
                # Token rotation only, after explicit fingerprint verification. Old ids
                # are not valid for the new token; this is the only destructive path.
                conn.execute("DELETE FROM update_resolutions")
                conn.execute("DELETE FROM update_failures")
                conn.execute("DELETE FROM processed_updates")
                conn.execute("DELETE FROM update_processing_claims")
                conn.execute("DELETE FROM polling_lifecycle_diagnostics")
                self._set_setting_nocommit(
                    self.TOKEN_FINGERPRINT_KEY, str(token_fingerprint_after)
                )
            conn.execute(
                "INSERT INTO polling_lifecycle_resets"
                "(reset_at, reason, lifecycle_before, lifecycle_after, clear_seen, "
                " token_fingerprint_before, token_fingerprint_after, evidence) "
                "VALUES(?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    now,
                    str(reason)[:200],
                    current,
                    new_lifecycle,
                    1 if clear_seen else 0,
                    token_fingerprint_before,
                    token_fingerprint_after,
                    None if evidence is None else str(evidence)[:300],
                ),
            )
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        idle_seconds = (
            int((now_dt - activity).total_seconds()) if activity is not None else None
        )
        log.info(
            "R2-F01: إعادة ضبط دورة الاستطلاع (%s): %s → %s، الحدّ القديم=%s، "
            "السكون=%sث",
            reason, current, new_lifecycle, boundary, idle_seconds,
        )
        return True

    def update_seen_in_previous_lifecycle(self, update_id: int) -> bool:
        """هل الـ update_id اتشاهد في دورة حياة **سابقة**؟ (بلوكليست دائم)."""
        return self._previous_lifecycle_seen_in_txn(self._conn, int(update_id))

    def _previous_lifecycle_seen_in_txn(self, conn, update_id: int) -> bool:
        current = self._get_polling_lifecycle_in_txn(conn)
        row = conn.execute(
            "SELECT 1 FROM processed_updates WHERE update_id=? AND lifecycle<>? "
            "UNION ALL SELECT 1 FROM update_failures WHERE update_id=? AND lifecycle<>? "
            "UNION ALL SELECT 1 FROM update_resolutions WHERE update_id=? AND lifecycle<>? "
            "LIMIT 1",
            (
                int(update_id), current,
                int(update_id), current,
                int(update_id), current,
            ),
        ).fetchone()
        return row is not None

    def _previous_lifecycle_state_in_txn(self, conn, update_id: int) -> str | None:
        """Classify any previous-lifecycle record: resolved | unresolved | None.

        A previous row is resolved only when it was completed/acknowledged or an
        operator skip exists. Failures, legacy NULLs, and any non-ack outcome stay
        unresolved. This never converts them into duplicate_completed.
        """
        current = self._get_polling_lifecycle_in_txn(conn)
        resolution = conn.execute(
            "SELECT 1 FROM update_resolutions "
            "WHERE update_id=? AND action=? AND lifecycle<>? LIMIT 1",
            (int(update_id), self.SKIP_RESOLUTION_ACTION, current),
        ).fetchone()
        if resolution is not None:
            return "resolved"
        row = conn.execute(
            "SELECT outcome FROM processed_updates "
            "WHERE update_id=? AND lifecycle<>? ORDER BY lifecycle DESC LIMIT 1",
            (int(update_id), current),
        ).fetchone()
        if row is not None:
            if row["outcome"] is not None and update_outcomes.is_ack_eligible(
                row["outcome"]
            ):
                return "resolved"
            return "unresolved"
        failure = conn.execute(
            "SELECT 1 FROM update_failures WHERE update_id=? AND lifecycle<>? LIMIT 1",
            (int(update_id), current),
        ).fetchone()
        return "unresolved" if failure is not None else None

    def _previous_unresolved_ids_in_txn(self, conn, boundary: int) -> list[int]:
        """Previous-lifecycle unresolved ids at or below a proposed current boundary."""
        current = self._get_polling_lifecycle_in_txn(conn)
        ack_values = tuple(sorted(update_outcomes._ACK_ELIGIBLE))
        placeholders = ",".join("?" for _ in ack_values)
        params: list = [current, int(boundary)]
        params.extend(ack_values)
        params.extend([current, int(boundary)])
        params.extend(ack_values)
        rows = conn.execute(
            "SELECT update_id FROM ("
            "  SELECT p.update_id AS update_id FROM processed_updates p "
            "  WHERE p.lifecycle<>? AND p.update_id<=? "
            f"    AND (p.outcome IS NULL OR p.outcome NOT IN ({placeholders})) "
            "    AND NOT EXISTS ("
            "      SELECT 1 FROM update_resolutions r "
            "      WHERE r.update_id=p.update_id AND r.action='skip' "
            "        AND r.lifecycle=p.lifecycle"
            "    ) "
            "  UNION ALL "
            "  SELECT f.update_id AS update_id FROM update_failures f "
            "  WHERE f.lifecycle<>? AND f.update_id<=? "
            "    AND NOT EXISTS ("
            "      SELECT 1 FROM update_resolutions r "
            "      WHERE r.update_id=f.update_id AND r.action='skip' "
            "        AND r.lifecycle=f.lifecycle"
            "    )"
            "    AND NOT EXISTS ("
            "      SELECT 1 FROM processed_updates p2 "
            "      WHERE p2.update_id=f.update_id AND p2.lifecycle=f.lifecycle "
            f"        AND p2.outcome IN ({placeholders})"
            "    )"
            ") ORDER BY update_id ASC LIMIT 10",
            tuple(params),
        ).fetchall()
        return [int(r["update_id"]) for r in rows]

    def _claim_exists_in_txn(
        self, conn, lifecycle: int, update_id: int, now: str
    ) -> bool:
        row = conn.execute(
            "SELECT expires_at FROM update_processing_claims "
            "WHERE lifecycle=? AND update_id=?",
            (int(lifecycle), int(update_id)),
        ).fetchone()
        if row is None:
            return False
        expires = _parse_iso(row["expires_at"])
        now_dt = _parse_iso(now)
        return expires is not None and now_dt is not None and expires > now_dt

    def _delete_update_claim_in_txn(
        self, conn, lifecycle: int, update_id: int
    ) -> None:
        conn.execute(
            "DELETE FROM update_processing_claims WHERE lifecycle=? AND update_id=?",
            (int(lifecycle), int(update_id)),
        )

    def _record_polling_diagnostic_in_txn(
        self,
        conn,
        kind: str,
        update_id: int | None,
        detail: str,
        now: str,
    ) -> None:
        conn.execute(
            "INSERT INTO polling_lifecycle_diagnostics"
            "(kind, update_id, detail, created_at) VALUES(?, ?, ?, ?) "
            "ON CONFLICT(kind, update_id) DO UPDATE SET "
            "detail=excluded.detail, created_at=excluded.created_at",
            (str(kind), None if update_id is None else int(update_id), str(detail), now),
        )

    def record_polling_diagnostic(
        self, kind: str, update_id: int | None, detail: str, now: str
    ) -> None:
        with self._conn:
            self._record_polling_diagnostic_in_txn(
                self._conn, kind, update_id, detail, now
            )

    def list_polling_diagnostics(self, limit: int = 5) -> list:
        return list(
            self._conn.execute(
                "SELECT kind, update_id, detail, created_at "
                "FROM polling_lifecycle_diagnostics ORDER BY id DESC LIMIT ?",
                (int(limit),),
            ).fetchall()
        )

    def get_last_accessed_conversation(self, telegram_id: int) -> str | None:
        """آخر شات فتحه/اختاره المالك ده، أو None لو مفيش سجل صالح."""
        return self.get_setting(self._last_accessed_key(telegram_id))

    def set_last_accessed_conversation(self, telegram_id: int, conversation_id: str) -> None:
        self.set_setting(self._last_accessed_key(telegram_id), conversation_id)

    def clear_last_accessed_conversation(self, telegram_id: int) -> None:
        """يمسح مرجع آخر شات فقط (مش أي شات/ملف/صفوف أخرى)."""
        self._conn.execute(
            "DELETE FROM settings WHERE key=?", (self._last_accessed_key(telegram_id),)
        )
        self._conn.commit()

    def get_notifications_enabled(self) -> bool:
        """تفضيل الإشعارات الاستباقية. الافتراضي True (مفعّل) لو المفتاح مش موجود."""
        raw = self.get_setting(self.NOTIFICATIONS_KEY)
        if raw is None:
            return True
        return raw.strip().lower() in self._TRUE_VALUES

    def set_notifications_enabled(self, enabled: bool) -> None:
        self.set_setting(self.NOTIFICATIONS_KEY, "1" if enabled else "0")

    def toggle_notifications_once(self, update_id: int | None, now: str) -> bool | None:
        """يبدّل تفضيل الإشعارات **مرة واحدة** لكل `update_id` (P3).

        التبديل وعلامة «معالَج» في **نفس المعاملة** ⇒ إعادة تسليم نفس التحديث
        (`update_id` متكرر) ما بتعكسش الحالة تاني. بترجّع:
        - True  : بقى **مفعّل** (تبديل ناجح من متوقف).
        - False : بقى **متوقف** (تبديل ناجح من مفعّل).
        - None  : مرفوض — نفس التحديث اتعالج قبل كده (مفيش تبديل تاني).

        `update_id` None (مسار غير تيليجرام/اختبار) ⇒ تبديل عادي بدون حاجز.
        """
        conn = self._conn
        conn.execute("BEGIN IMMEDIATE")
        try:
            if update_id is not None and self.update_is_processed(update_id):
                conn.rollback()
                return None
            row = conn.execute(
                "SELECT value FROM settings WHERE key=?", (self.NOTIFICATIONS_KEY,)
            ).fetchone()
            raw = row["value"] if row else None
            current = True if raw is None else raw.strip().lower() in self._TRUE_VALUES
            new_state = not current
            conn.execute(
                "INSERT INTO settings(key, value) VALUES(?, ?) "
                "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                (self.NOTIFICATIONS_KEY, "1" if new_state else "0"),
            )
            # OHB2-MANUAL-POLLING-OUTCOME: التبديل الدائم اتـcommit ⇒ نتيجة مكتملة.
            self._mark_processed_nocommit(
                update_id, now, update_outcomes.DURABLE_COMPLETED
            )
            conn.commit()
            return new_state
        except Exception:
            conn.rollback()
            raise

    # ------------------------------------------------- notification snapshots
    # لقطة حالة كل محادثة (للمُبلّغ العام). `notified_status` = آخر حالة اتّبعت/اتخطّى
    # لها إشعار، وده اللي يمنع التكرار. منفصلة عن جدول watched (مفيش اقتران ضمني).
    _UNCHANGED = object()

    def has_notification_states(self) -> bool:
        """هل فيه أي لقطة إشعار مخزّنة؟ استعلام EXISTS خفيف بدل تحميل كل الصفوف."""
        row = self._conn.execute(
            "SELECT 1 FROM notification_state LIMIT 1"
        ).fetchone()
        return row is not None

    def list_notification_states(self) -> dict[str, NotificationState]:
        rows = self._conn.execute(
            "SELECT conversation_id, status, notified_status, retry_count, updated_at, "
            "transition_seq, discovered_status FROM notification_state"
        ).fetchall()
        return {
            r["conversation_id"]: NotificationState(
                r["conversation_id"], r["status"], r["notified_status"],
                r["retry_count"], r["updated_at"], r["transition_seq"],
                r["discovered_status"],
            )
            for r in rows
        }

    def get_notification_state(self, conversation_id: str) -> NotificationState | None:
        row = self._conn.execute(
            "SELECT conversation_id, status, notified_status, retry_count, updated_at, "
            "transition_seq, discovered_status FROM notification_state WHERE conversation_id=?",
            (conversation_id,),
        ).fetchone()
        if row is None:
            return None
        return NotificationState(
            row["conversation_id"], row["status"], row["notified_status"],
            row["retry_count"], row["updated_at"], row["transition_seq"],
            row["discovered_status"],
        )

    def upsert_notification_state(
        self,
        conversation_id: str,
        *,
        status=_UNCHANGED,
        notified_status=_UNCHANGED,
        retry_count=_UNCHANGED,
        updated_at: str | None = None,
        transition_seq=_UNCHANGED,
        discovered_status=_UNCHANGED,
        _commit: bool = True,
    ) -> None:
        """يحدّث لقطة محادثة واحدة بأعمدة ضيّقة (مفيش استبدال صف كامل ببيانات قديمة).

        بيبني `UPDATE` بالأعمدة المتمرّرة بس، فكاتب متزامن مايتدهسش. الصف بيتعمل لو مش
        موجود (INSERT OR IGNORE)، وبعدها تحديث ضيّق.

        `_commit=False` بيخلي النداء ينضمّ لمعاملة المستدعي بدل ما يعمل commit خاص بيه.
        """
        # OHB2-C7 (RESURRECTION-FIX): شات متشاهد حذف ⇒ ما نعملش/نحدّثش لقطة إشعار
        # (منع إشعار قديم عن شات ملغي). محصّن ضد حذف متزامن: الحذف بيكتب الشاهد داخل
        # BEGIN IMMEDIATE، والقراءة دي بتشوفه بمجرد الـ commit.
        if self.is_deleted(conversation_id):
            return
        self._conn.execute(
            "INSERT OR IGNORE INTO notification_state(conversation_id) VALUES(?)",
            (conversation_id,),
        )
        sets: list[str] = []
        params: list[object] = []
        if status is not self._UNCHANGED:
            sets.append("status=?")
            params.append(status)
        if notified_status is not self._UNCHANGED:
            sets.append("notified_status=?")
            params.append(notified_status)
        if retry_count is not self._UNCHANGED:
            sets.append("retry_count=?")
            params.append(retry_count)
        if transition_seq is not self._UNCHANGED:
            sets.append("transition_seq=?")
            params.append(transition_seq)
        if discovered_status is not self._UNCHANGED:
            sets.append("discovered_status=?")
            params.append(discovered_status)
        if updated_at is not None:
            sets.append("updated_at=?")
            params.append(updated_at)
        if sets:
            params.append(conversation_id)
            self._conn.execute(
                f"UPDATE notification_state SET {', '.join(sets)} WHERE conversation_id=?",
                params,
            )
        if _commit:
            self._conn.commit()

    def bump_notification_retry(self, conversation_id: str, now: str) -> int:
        """يزوّد عدّاد محاولات إشعار فاشلة ذرّياً ويرجّع القيمة الجديدة (جملة واحدة)."""
        row = self._conn.execute(
            "INSERT INTO notification_state(conversation_id, retry_count, updated_at) "
            "VALUES(?, 1, ?) "
            "ON CONFLICT(conversation_id) DO UPDATE SET "
            "retry_count=notification_state.retry_count+1, updated_at=excluded.updated_at "
            "RETURNING retry_count",
            (conversation_id, now),
        ).fetchone()
        self._conn.commit()
        return int(row["retry_count"]) if row else 0

    def note_transition(
        self,
        conversation_id: str,
        status: str,
        *,
        terminal: bool,
        now: str,
    ) -> int:
        """OHB2-08-05 (Batch 3R-FIX2): يسجّل **اكتشاف** انتقال ويرجّع هويته الدائمة.

        الهوية (`transition_seq`) = «عصر اكتشاف» الانتقال:
        - انتقال حالة نهائية **جديد** (حالته مختلفة عن آخر حالة نهائية مُكتشَفة) ⇒ العدّاد
          يزيد مرة واحدة ويثبت خلال كل إعادات المحاولة لنفس الانتقال (idempotent).
        - إعادة استطلاع نفس الانتقال (نفس الحالة النهائية) ⇒ نفس الرقم (مفيش زيادة).
        - رؤية حالة **غير نهائية** ⇒ نقفل العصر الحالي (`discovered_status=NULL`) عشان
          الانتقال التالي لنفس الحالة النهائية ياخد رقمًا جديدًا (finished→running→finished).

        بيُحدّث `status` (الحالة المرصودة) دائمًا. `BEGIN IMMEDIATE` بيخلي التسلسل ذرّيًا
        بين العاملين. كتّاب الإشعارات بينادوا عليها ⇒ يشوفوا **نفس** الهوية لنفس الانتقال.
        """
        conn = self._conn
        conn.execute("BEGIN IMMEDIATE")
        try:
            # OHB2-C7 (RESURRECTION-FIX): مفيش إعادة إنشاء لقطة إشعار لشات متشاهد حذف
            # (سباق ممكن: المُبلّل قرأ لقطة قديمة قبل الحذف ثم نادى note_transition بعده).
            if self.is_deleted(conversation_id):
                conn.rollback()
                return 0
            row = conn.execute(
                "SELECT transition_seq, discovered_status FROM notification_state "
                "WHERE conversation_id=?",
                (conversation_id,),
            ).fetchone()
            seq = int(row["transition_seq"]) if row and row["transition_seq"] is not None else 0
            discovered = row["discovered_status"] if row else None
            if terminal:
                if discovered != status:
                    seq += 1
                    discovered = status
            else:
                # رؤية حالة غير نهائية = دورة حياة جديدة ⇒ نقفل العصر (الانتقال القادم
                # لنفس الحالة النهائية ياخد رقمًا جديدًا).
                discovered = None
            conn.execute(
                "INSERT INTO notification_state"
                "(conversation_id, transition_seq, discovered_status, status) "
                "VALUES(?,?,?,?) "
                "ON CONFLICT(conversation_id) DO UPDATE SET "
                "transition_seq=excluded.transition_seq, "
                "discovered_status=excluded.discovered_status, status=excluded.status",
                (conversation_id, seq, discovered, status),
            )
            conn.commit()
            return seq
        except Exception:
            conn.rollback()
            raise

    def record_notification_sent(
        self, conversation_id: str, status: str, now: str, *, _commit: bool = True
    ) -> None:
        """يسجّل إن إشعار الحالة ده اتبعت فعلًا (تليجرام أكّد النجاح).

        بيتنادى بعد نجاح الإرسال بس، عشان المُبلّغ ما يعيدش إشعار نفس الحالة.

        `_commit=False` بيخلي الكتابة تنضمّ لمعاملة المستدعي.
        """
        self.upsert_notification_state(
            conversation_id, status=status, notified_status=status, retry_count=0,
            updated_at=now, _commit=_commit,
        )

    def _notification_state_transition_is_current_nocommit(
        self,
        conn,
        conversation_id: str,
        expected_transition_seq: int | None,
    ) -> bool:
        """هل عصر الانتقال الحالي مطابق للهوية الملتقطة؟ (داخل معاملة المستدعي)."""
        if expected_transition_seq is None:
            return True
        row = conn.execute(
            "SELECT transition_seq FROM notification_state WHERE conversation_id=?",
            (conversation_id,),
        ).fetchone()
        current = (
            int(row["transition_seq"])
            if row is not None and row["transition_seq"] is not None
            else None
        )
        return current == expected_transition_seq

    def record_notification_sent_if_current(
        self,
        conversation_id: str,
        status: str,
        now: str,
        expected_transition_seq: int | None = None,
    ) -> bool:
        """CAS: يسجّل التسليم فقط لو عصر الانتقال الحالي ما زال مطابقًا."""
        if expected_transition_seq is None:
            return False
        conn = self._conn
        conn.execute("BEGIN IMMEDIATE")
        try:
            if not self._notification_state_transition_is_current_nocommit(
                conn, conversation_id, expected_transition_seq
            ):
                conn.rollback()
                return False
            self.record_notification_sent(
                conversation_id, status, now, _commit=False
            )
            conn.commit()
            return True
        except Exception:
            conn.rollback()
            raise

    # ------------------------------------- agent response display (OHB2-R2)
    def response_generation(self, chat_id: int) -> int:
        """الجيل الحالي لعرض رد الـ agent في الشات (0 = مفيش أي عرض بعد)."""
        row = self._conn.execute(
            "SELECT generation FROM agent_response_display WHERE chat_id=?", (chat_id,)
        ).fetchone()
        return int(row["generation"]) if row else 0

    def get_response_display(
        self, chat_id: int
    ) -> tuple[int, tuple[int, ...], str | None] | None:
        """(الجيل، معرّفات رسائل العرض، آخر خطأ حذف) أو None لو مفيش سجل."""
        row = self._conn.execute(
            "SELECT generation, message_ids, last_delete_error "
            "FROM agent_response_display WHERE chat_id=?",
            (chat_id,),
        ).fetchone()
        if row is None:
            return None
        return (
            int(row["generation"]),
            _decode_telegram_message_ids(row["message_ids"]),
            row["last_delete_error"],
        )

    def response_input_seen(self, chat_id: int, update_id: int | None) -> bool:
        """Legacy read-only check: is this update id already recorded/acknowledged?

        The authoritative atomic decision is in `begin_response_input`.
        """
        if not isinstance(update_id, int) or isinstance(update_id, bool):
            return False
        current = self.get_polling_lifecycle()
        if self.update_is_processed(update_id, current):
            return True
        failure = self._conn.execute(
            "SELECT 1 FROM update_failures WHERE update_id=? AND lifecycle=?",
            (update_id, current),
        ).fetchone()
        if failure is not None:
            return True
        if self._previous_lifecycle_state_in_txn(self._conn, update_id) is not None:
            return True
        boundary = self.get_acknowledgment_boundary()
        if boundary is not None and update_id <= boundary:
            return True
        row = self._conn.execute(
            "SELECT last_input_update_id FROM agent_response_display WHERE chat_id=?",
            (chat_id,),
        ).fetchone()
        return bool(row) and row["last_input_update_id"] == update_id

    def begin_response_input(
        self, chat_id: int, update_id: int | None, now: str
    ) -> tuple[int, tuple[int, ...]] | None:
        """Start a new response generation for a genuinely new owner input.

        The duplicate/stale decision and the generation increment happen in one
        `BEGIN IMMEDIATE` transaction, so two concurrent updates cannot both pass a
        stale check. Returns `(new_generation, old_message_ids)`, or `None` when the
        update is already processed/acknowledged or older than the chat's last input.

        Durable evidence used: `processed_updates` (durable processing boundary),
        `update_failures` (already attempted), `acknowledgment_boundary` (current
        lifecycle only), and the per-chat `last_input_update_id` (current lifecycle
        only). Telegram normally increases `update_id` sequentially, but after at least
        a week without updates Telegram may choose the next id randomly. The poller
        performs the lifecycle reset before fetching; within one lifecycle a lower id is
        still stale. Token rotation uses the same reset mechanism
        (`Database.reset_polling_lifecycle` / `tools/reset_polling_lifecycle.py`).
        """
        conn = self._conn
        conn.execute("BEGIN IMMEDIATE")
        try:
            current_lifecycle = self._get_polling_lifecycle_in_txn(conn)
            row = conn.execute(
                "SELECT generation, message_ids, last_input_update_id, last_input_at, "
                "lifecycle, updated_at FROM agent_response_display WHERE chat_id=?",
                (chat_id,),
            ).fetchone()
            if isinstance(update_id, int) and not isinstance(update_id, bool):
                processed = conn.execute(
                    "SELECT 1 FROM processed_updates "
                    "WHERE update_id=? AND lifecycle=?",
                    (int(update_id), current_lifecycle),
                ).fetchone()
                failed = conn.execute(
                    "SELECT 1 FROM update_failures "
                    "WHERE update_id=? AND lifecycle=?",
                    (int(update_id), current_lifecycle),
                ).fetchone()
                resolved = conn.execute(
                    "SELECT 1 FROM update_resolutions "
                    "WHERE update_id=? AND action=? AND lifecycle=? LIMIT 1",
                    (int(update_id), self.SKIP_RESOLUTION_ACTION, current_lifecycle),
                ).fetchone()
                boundary, boundary_lifecycle = self._boundary_and_lifecycle_in_txn(conn)
                acknowledged = (
                    boundary is not None
                    and boundary_lifecycle == current_lifecycle
                    and int(update_id) <= boundary
                )
                previous = self._previous_lifecycle_state_in_txn(conn, update_id)
                if (
                    processed is not None
                    or failed is not None
                    or resolved is not None
                    or previous is not None
                ):
                    if previous is not None:
                        log.warning(
                            "R2-F01: update_id=%s موجود في دورة سابقة (%s) — "
                            "مرفوض للـdispatch التلقائي؛ الحالة محفوظة للمشغّل",
                            update_id, previous,
                        )
                    conn.rollback()
                    return None
                last_input = row["last_input_update_id"] if row is not None else None
                last_is_int = isinstance(last_input, int) and not isinstance(last_input, bool)
                stale_by_order = False
                if (
                    last_is_int
                    and row is not None
                    and int(row["lifecycle"]) == current_lifecycle
                ):
                    if int(update_id) == int(last_input):
                        stale_by_order = True
                    elif int(update_id) < int(last_input):
                        last_at = _parse_iso(row["last_input_at"])
                        if last_at is None:
                            last_at = _parse_iso(row["updated_at"])
                        now_at = _parse_iso(now)
                        reset_gap = (
                            last_at is not None
                            and now_at is not None
                            and (now_at - last_at) >= self.POLLING_IDLE_RESET
                        )
                        stale_by_order = not reset_gap
                if acknowledged or stale_by_order:
                    conn.rollback()
                    return None
            generation = (int(row["generation"]) if row else 0) + 1
            old_ids = _decode_telegram_message_ids(row["message_ids"]) if row else ()
            conn.execute(
                "INSERT INTO agent_response_display"
                "(chat_id, generation, message_ids, last_input_update_id, last_input_at, "
                "lifecycle, updated_at) VALUES(?,?, '[]', ?, ?, ?, ?) "
                "ON CONFLICT(chat_id) DO UPDATE SET "
                "generation=excluded.generation, message_ids='[]', "
                "last_input_update_id=excluded.last_input_update_id, "
                "last_input_at=excluded.last_input_at, "
                "lifecycle=excluded.lifecycle, "
                "updated_at=excluded.updated_at",
                (chat_id, generation, update_id, now, current_lifecycle, now),
            )
            self._set_setting_nocommit(self.POLLING_LAST_ACTIVITY_AT_KEY, now)
            conn.commit()
            return generation, old_ids
        except Exception:
            conn.rollback()
            raise

    def record_response_message(
        self, chat_id: int, generation: int, message_id: int, now: str
    ) -> bool:
        """يسجّل رسالة من عرض الرد **لو** الجيل لسه الحالي. `False` ⇒ الجزء قديم.

        أول عرض في شات مالهوش صف ⇒ الجيل الحالي = 0، والصف بيتعمل هنا.
        """
        conn = self._conn
        conn.execute("BEGIN IMMEDIATE")
        try:
            row = conn.execute(
                "SELECT generation, message_ids, lifecycle "
                "FROM agent_response_display WHERE chat_id=?",
                (chat_id,),
            ).fetchone()
            current = int(row["generation"]) if row else 0
            current_lifecycle = self._get_polling_lifecycle_in_txn(conn)
            if row is not None and int(row["lifecycle"]) != current_lifecycle:
                conn.rollback()
                return False
            if current != generation:
                conn.rollback()
                return False
            ids = list(_decode_telegram_message_ids(row["message_ids"])) if row else []
            if message_id not in ids:
                ids.append(message_id)
            conn.execute(
                "INSERT INTO agent_response_display"
                "(chat_id, generation, message_ids, lifecycle, updated_at) "
                "VALUES(?,?,?,?,?) "
                "ON CONFLICT(chat_id) DO UPDATE SET "
                "message_ids=excluded.message_ids, lifecycle=excluded.lifecycle, "
                "updated_at=excluded.updated_at",
                (
                    chat_id,
                    current,
                    _encode_telegram_message_ids(tuple(ids)),
                    current_lifecycle,
                    now,
                ),
            )
            conn.commit()
            return True
        except Exception:
            conn.rollback()
            raise

    def note_response_delete_error(self, chat_id: int, note: str, now: str) -> None:
        """يسجّل فشل حذف (بلا ادّعاء نجاح). ملاحظة قصيرة، بلا أي محتوى حسّاس."""
        with self._conn:
            self._conn.execute(
                "UPDATE agent_response_display SET last_delete_error=?, updated_at=? "
                "WHERE chat_id=?",
                (str(note)[:200], now, chat_id),
            )

    # --------------------------------------------- notifier durable pending (OHB2-08-01)
    def set_notifier_pending(
        self,
        conversation_id: str,
        state: str,
        now: str,
        event_id: int | None = None,
        transition_seq: int | None = None,
    ) -> None:
        """علامة write-ahead **دائمة** للمُبلّغ: إشعار انتهاء اتّبعت (اتقبل) لكن تسجيله
        الدائم لسه معلّق.

        بتتكتب **بعد** ما تليجرام يأكّد الإرسال و**قبل** تسجيل `notification_state`
        الدائم. عكس التلميح in-memory القديم، العلامة دي بتفضل بعد إعادة تشغيل العملية،
        فالدورة الجاية تسوّيها (تسجّل الحالة الدائمة) **قبل أي إرسال** — فمايحصلش إعادة
        إرسال عمياء. كتابة ضيّقة على جدول مستقل، ما بتلمسش `notification_state`.

        `event_id` = معرّف حدث الصندوق المرتبط، و`transition_seq` = هوية الانتقال،
        (OHB2-08-05 Batch 3R) عشان التسوية بعد إعادة التشغيل تعلّم نفس الحدث `delivered`
        وترقّي عدّاد الانتقالات لآخر انتقال اتسلّم فعلًا.
        """
        self._conn.execute(
            "INSERT INTO notifier_pending"
            "(conversation_id, state, updated_at, event_id, transition_seq) "
            "VALUES(?,?,?,?,?) "
            "ON CONFLICT(conversation_id) DO UPDATE SET "
            "state=excluded.state, updated_at=excluded.updated_at, "
            "event_id=COALESCE(excluded.event_id, notifier_pending.event_id), "
            "transition_seq=COALESCE(excluded.transition_seq, notifier_pending.transition_seq)",
            (conversation_id, state, now, event_id, transition_seq),
        )
        self._conn.commit()

    def get_notifier_pending(self, conversation_id: str) -> str | None:
        """حالة التسليم المعلّق الدائمة لمحادثة، أو None لو مفيش علامة."""
        row = self._conn.execute(
            "SELECT state FROM notifier_pending WHERE conversation_id=?",
            (conversation_id,),
        ).fetchone()
        return row["state"] if row else None

    def get_notifier_pending_row(self, conversation_id: str) -> tuple[int | None, int | None] | None:
        """(event_id, transition_seq) لعلامة التسليم المعلّقة، أو None لو مفيش علامة."""
        row = self._conn.execute(
            "SELECT event_id, transition_seq FROM notifier_pending WHERE conversation_id=?",
            (conversation_id,),
        ).fetchone()
        if row is None:
            return None
        event_id = int(row["event_id"]) if row["event_id"] is not None else None
        seq = int(row["transition_seq"]) if row["transition_seq"] is not None else None
        return event_id, seq

    def list_notifier_pending(self) -> dict[str, str]:
        """كل علامات التسليم المعلّق الدائمة (conversation_id -> state)."""
        rows = self._conn.execute(
            "SELECT conversation_id, state FROM notifier_pending"
        ).fetchall()
        return {r["conversation_id"]: r["state"] for r in rows}

    def clear_notifier_pending(self, conversation_id: str) -> None:
        """يمسح علامة التسليم المعلّق الدائمة (بعد نجاح التسجيل الدائم)."""
        self._conn.execute(
            "DELETE FROM notifier_pending WHERE conversation_id=?", (conversation_id,)
        )
        self._conn.commit()

    def _reconcile_notifier_pending_atomic(
        self, conversation_id: str, now: str
    ) -> NotifierReconcileOutcome:
        """يسوّي علامة التسليم المعلّق ويصف نتيجتها داخل معاملة واحدة.

        يبدأ `BEGIN IMMEDIATE` قبل قراءة العلامة، ثم يقرأ العلامة والحدث المرتبط
        والهوية والانتقال، ويقرر، ويكتب النتيجة، ويمسح العلامة، ويُثبّت كل ذلك بـcommit
        واحد. لا يوجد nested transaction، ولا يمكن لعلامة أن تظهر بين فحص الوجود
        والمصالحة لأن الفحص والمصالحة في المعاملة نفسها.

        `had_marker` = كانت هناك علامة وقت المعاملة.
        `persisted` = العلامة كانت موجودة وكُتبت `notification_state` وتم commit.
        `recorded_state` = الحالة المكتوبة عند `persisted=True`، وإلا None.
        أي استثناء قبل commit ⇒ rollback، والعلامة تبقى، ولا يُرجع outcome.

        التسوية لا تكتب `notification_state` إلا لو حدث الصندوق المرتبط بالعلامة
        ما زال يحمل `transition_seq` المطابق. العلامة القديمة غير المرتبطة بحدث
        تُعامل كأصل `(None, 0)` وتُفحص بنفس الـCAS. عند الرفض: يُعلَّم الحدث `delivered` فقط إن
        كان موجودًا (تليجرام قبل الرسالة فعلًا)، وتُمسح العلامة، ولا تُكتب
        `notification_state` الجديدة. ده يفصل تسليم تليجرام عن نجاح التسجيل المحلي.

        OHB2-08-05 (Batch 3R): لو العلامة مربوطة بحدث صندوق (`event_id`)، بنعلّمه
        `delivered` **في نفس المعاملة** — فالتسليم الناجح والحدث المتين يتحوّلوا لـ delivered
        مع بعض (مفيش حدث معلّق للأبد بعد إعادة التشغيل).
        """
        conn = self._conn
        conn.execute("BEGIN IMMEDIATE")
        try:
            row = conn.execute(
                "SELECT state, event_id, transition_seq FROM notifier_pending "
                "WHERE conversation_id=?",
                (conversation_id,),
            ).fetchone()
            if row is None:
                conn.commit()
                return NotifierReconcileOutcome(
                    had_marker=False, persisted=False, recorded_state=None
                )
            state = row["state"]
            event_id = row["event_id"]
            marker_seq = row["transition_seq"]
            expected_transition_seq = marker_seq
            event_row = None
            authorized = False
            if event_id is not None:
                event_row = conn.execute(
                    "SELECT transition_seq FROM notification_inbox WHERE id=?",
                    (int(event_id),),
                ).fetchone()
                if event_row is not None:
                    event_seq = event_row["transition_seq"]
                    if (
                        marker_seq is not None
                        and event_seq is not None
                        and int(marker_seq) != int(event_seq)
                    ):
                        authorized = False
                    else:
                        expected_transition_seq = (
                            event_seq if event_seq is not None else marker_seq
                        )
                        authorized = self._notification_state_transition_is_current_nocommit(
                            conn, conversation_id, expected_transition_seq
                        )
            else:
                authorized = self._notification_state_transition_is_current_nocommit(
                    conn, conversation_id, expected_transition_seq
                )
            if authorized:
                self.record_notification_sent(
                    conversation_id, state, now, _commit=False
                )
            elif event_id is not None:
                log.warning(
                    "رفض تسوية إشعار %s: هوية الحدث %s/انتقاله لم تعد مطابقة",
                    conversation_id,
                    int(event_id),
                )
            if event_id is not None and event_row is not None:
                # التسليم الخارجي حصل فعلًا؛ نسجّله كـdelivered حتى لو رُفضت كتابة
                # الحالة المحلية. لا نلمس `notification_state` في حالة الرفض.
                self.mark_inbox_delivered(int(event_id), now, _commit=False)
            # OHB2-08-05 (Batch 3R-FIX2): `transition_seq` بقى **عصر اكتشاف** بيتثبّت عند
            # الاكتشاف (في `note_transition`)، مش عند التسليم. فالتسوية **ما بتلمسوش** —
            # ترقيته هنا كانت ممكن تنزّله/تدوس على عصر انتقال أحدث.
            conn.execute(
                "DELETE FROM notifier_pending WHERE conversation_id=?", (conversation_id,)
            )
            conn.commit()
            return NotifierReconcileOutcome(
                had_marker=True,
                persisted=authorized,
                recorded_state=state if authorized else None,
            )
        except Exception:
            conn.rollback()
            raise

    def reconcile_notifier_pending(self, conversation_id: str, now: str) -> str | None:
        """واجهة متوافقة: ترجع الحالة المسجّلة أو None، دون كشف تفاصيل النتيجة.

        تستخدم نفس المعاملة الذرّية التي تستخدمها `reconcile_notifier_pending_outcome()`؛
        الفرق أن هذه الواجهة تحافظ على العقد القديم `str | None`.
        """
        outcome = self._reconcile_notifier_pending_atomic(conversation_id, now)
        return outcome.recorded_state

    def reconcile_notifier_pending_outcome(
        self, conversation_id: str, now: str
    ) -> NotifierReconcileOutcome:
        """نتيجة صريحة وذرّية للمسار الإنتاجي.

        قراءة وجود العلامة، وقراءة الحدث/الهوية/الانتقال، والقرار، والكتابة، ومسح
        العلامة كلها داخل `BEGIN IMMEDIATE` واحدة. لذلك:
        - لا marker ⇒ `had_marker=False, persisted=False, recorded_state=None`.
        - marker ونجحت المصالحة ⇒ `had_marker=True, persisted=True, recorded_state=state`.
        - marker ورُفضت الهوية ⇒ `had_marker=True, persisted=False, recorded_state=None`.
        - فشل persistence/exception ⇒ rollback وانتشار الاستثناء؛ لا outcome، والعلامة
          تبقى قابلة لإعادة المحاولة.
        """
        return self._reconcile_notifier_pending_atomic(conversation_id, now)

    # -------------------------------------- retry-after deadlines (OHB2-08-02R)
    def set_retry_not_before(self, conversation_id: str, not_before_iso: str) -> None:
        """يسجّل **موعد إعادة المحاولة الدائم** لمحادثة (UTC ISO) بعد RetryAfter (429).

        عكس المؤقّت in-memory القديم، الموعد ده بيفضل بعد إعادة تشغيل العملية، فالدورة
        الجاية ما بتحاولش قبل ما الموعد يعدّي. جدول مستقل (كتابة ضيّقة، ما بتلمسش
        `notification_state` ولا `watched`).
        """
        self._conn.execute(
            "INSERT INTO notifier_retry_not_before(conversation_id, not_before) VALUES(?,?) "
            "ON CONFLICT(conversation_id) DO UPDATE SET not_before=excluded.not_before",
            (conversation_id, not_before_iso),
        )
        self._conn.commit()

    def get_retry_not_before(self, conversation_id: str) -> str | None:
        """موعد إعادة المحاولة الدائم لمحادثة (UTC ISO)، أو None لو مفيش."""
        row = self._conn.execute(
            "SELECT not_before FROM notifier_retry_not_before WHERE conversation_id=?",
            (conversation_id,),
        ).fetchone()
        return row["not_before"] if row else None

    def list_retry_not_before(self) -> dict[str, str]:
        """كل مواعيد إعادة المحاولة الدائمة (conversation_id -> UTC ISO)."""
        rows = self._conn.execute(
            "SELECT conversation_id, not_before FROM notifier_retry_not_before"
        ).fetchall()
        return {r["conversation_id"]: r["not_before"] for r in rows}

    def clear_retry_not_before(self, conversation_id: str) -> None:
        """يمسح موعد إعادة المحاولة الدائم (بعد ما يعدّي أو عند إعادة الجدولة)."""
        self._conn.execute(
            "DELETE FROM notifier_retry_not_before WHERE conversation_id=?",
            (conversation_id,),
        )
        self._conn.commit()

    # ------------------------------------------------ notification inbox (OHB2-08-05)
    # OHB2-08-05 (Batch 3R): الصندوق بقى سجل **دائم للأحداث المُكتشَفة**، مش سجل للتسليمات
    # الناجحة بس. الحدث بيتسجّل عند لحظة اكتشافه المنطقية (`add_inbox_event`،
    # delivery_status='pending') **قبل** أي محاولة إرسال، وحالة التسليم بتتحدّث بعد كده
    # بشكل مستقل (`mark_inbox_delivered` / `record_inbox_attempt`). كده الحدث مايتفقدش لو
    # تيليجرام فشل أو العملية وقعت. حالة القراءة (`read_at`) مستقلة تمامًا عن حالة التسليم.
    def add_inbox_event(
        self,
        conversation_id: str,
        title: str,
        kind: str,
        message: str,
        now: str,
        *,
        event_key: str | None = None,
        chat_id: int | None = None,
        transition_status: str | None = None,
        transition_seq: int | None = None,
    ) -> int | None:
        """يسجّل حدث إشعار **دائم** (delivery_status='pending') ويرجّع المعرّف.

        بيتنادى عند لحظة اكتشاف الحدث، **قبل** أي إرسال لتليجرام. الرسالة بتتقصّ عند
        `INBOX_MAX_MESSAGE_CHARS`. التقليم (قراءة أولًا) في نفس المعاملة. الإدراج idempotent
        لو `event_key` موجود (قيد التفرّد الجزئي) ⇒ يرجّع `None` (مفيش صف جديد).

        `chat_id` = وجهة التسليم المحفوظة مع الحدث عشان الاسترجاع/إعادة المحاولة يقدروا
        يبعتوا الحدث من غير الاعتماد على صف المتابعة (اللي ممكن يكون اتشال).

        `transition_status` (Batch 3R-FIX2) = **وصف** الحالة المرصودة (للعرض/التنسيق).
        `transition_seq` = **هوية** الانتقال الدائمة (عصر الاكتشاف). لو فيه صف انتقال معلّق
        بنفس (المحادثة، `transition_seq`)، القيد الموحّد بيرفض الصف الجديد وبنرجّع `None`
        (مفيش ازدواج لنفس الانتقال). انتقال مختلف لنفس الحالة ليه رقم مختلف ⇒ صف منفصل.

        """
        return self._insert_inbox(
            conversation_id, title, kind, message, now,
            event_key=event_key, chat_id=chat_id,
            delivery_status=INBOX_DELIVERY_PENDING, delivered_at=None,
            transition_status=transition_status, transition_seq=transition_seq,
        )

    def add_inbox_item(
        self,
        conversation_id: str,
        title: str,
        kind: str,
        message: str,
        now: str,
        *,
        event_key: str | None = None,
        chat_id: int | None = None,
    ) -> int | None:
        """يسجّل إشعار **اتسلّم فعلًا** (delivery_status='delivered') ويرجّع المعرّف.

        متوافق للخلف: أي كود قديم بيستخدمه لتسجيل تسليم ناجح. الصفوف الجديدة الموصى بيها
        بقت `add_inbox_event` (حدث أولًا) + تحديث التسليم بعدين.
        """
        return self._insert_inbox(
            conversation_id, title, kind, message, now,
            event_key=event_key, chat_id=chat_id,
            delivery_status=INBOX_DELIVERY_DELIVERED, delivered_at=now,
        )

    def _insert_inbox(
        self,
        conversation_id: str,
        title: str,
        kind: str,
        message: str,
        now: str,
        *,
        event_key: str | None,
        chat_id: int | None,
        delivery_status: str,
        delivered_at: str | None,
        transition_status: str | None = None,
        transition_seq: int | None = None,
    ) -> int | None:
        text = message or ""
        if len(text) > INBOX_MAX_MESSAGE_CHARS:
            text = text[:INBOX_MAX_MESSAGE_CHARS]
        conn = self._conn
        conn.execute("BEGIN IMMEDIATE")
        try:
            # OHB2-C7 (RESURRECTION-FIX): مفيش إدراج حدث إشعار لشات متشاهد حذف (منع إشعار
            # قديم عن شات ملغي). الفحص جوه المعاملة ⇒ محصّن ضد حذف متزامن.
            if self.is_deleted(conversation_id):
                conn.rollback()
                return None
            cur = conn.execute(
                "INSERT INTO notification_inbox"
                "(conversation_id, title, kind, message, created_at, read_at, event_key, "
                " delivery_status, delivery_attempts, delivered_at, chat_id, "
                " transition_status, transition_seq) "
                "VALUES(?, ?, ?, ?, ?, NULL, ?, ?, 0, ?, ?, ?, ?) "
                "ON CONFLICT(event_key) WHERE event_key IS NOT NULL DO NOTHING",
                (conversation_id, title or "", kind or "", text, now, event_key,
                 delivery_status, delivered_at, chat_id, transition_status, transition_seq),
            )
            if cur.rowcount == 0:
                # نفس الحدث اتسجّل قبل كده (نفس event_key) ⇒ مفيش صف جديد.
                conn.commit()
                return None
            new_id = int(cur.lastrowid)
            self._prune_inbox(conn, conversation_id)
            conn.commit()
            return new_id
        except sqlite3.IntegrityError:
            # OHB2-08-05 (Batch 3R-FIX2): القيد الموحّد (المحادثة، `transition_seq`) رفض
            # صفًا ثانيًا لنفس **الانتقال** (مثلاً المُبلّل لقى نفس الانتقال المسجّل
            # سجّله). مش خطأ: نرجّع None (مفيش حدث جديد). أي IntegrityError تانية (مثلاً
            # event_key) بتتفشّل عادي من الـ except العام تحت.
            conn.rollback()
            if transition_seq is not None and self._has_transition_row(
                conversation_id, transition_seq
            ):
                return None
            raise
        except Exception:
            conn.rollback()
            raise

    def _has_transition_row(self, conversation_id: str, transition_seq: int) -> bool:
        """هل فيه صف انتقال **معلّق** بنفس (المحادثة، `transition_seq`)؟ (فحص بعد IntegrityError)."""
        row = self._conn.execute(
            "SELECT 1 FROM notification_inbox "
            "WHERE conversation_id=? AND transition_seq=? AND delivery_status='pending' "
            "LIMIT 1",
            (conversation_id, transition_seq),
        ).fetchone()
        return row is not None

    def find_pending_transition(
        self, conversation_id: str, transition_seq: int
    ) -> InboxItem | None:
        """أحدث صف انتقال **معلّق** بنفس (المحادثة، `transition_seq`) — هوية الانتقال الموحّدة.

        OHB2-08-05 (Batch 3R-FIX2): بيمكّن العاملين من مشاركة **نفس** صف الحدث لنفس
        الانتقال (نفس رقم العصر). لو موجود، التاني بيعيد استخدامه (يسترجعه/يعلّمه) بدل ما
        يسجّل صف تاني. بيطابق قيد التفرّد الجزئي (`delivery_status='pending'`).
        """
        if transition_seq is None:
            return None
        row = self._conn.execute(
            f"SELECT {self._INBOX_COLUMNS} FROM notification_inbox "
            "WHERE conversation_id=? AND transition_seq=? AND delivery_status='pending' "
            "ORDER BY id DESC LIMIT 1",
            (conversation_id, int(transition_seq)),
        ).fetchone()
        return self._inbox_from_row(row) if row else None

    def find_latest_pending_transition(self, conversation_id: str) -> InboxItem | None:
        """أحدث صف انتقال **معلّق** لمحادثة، بغض النظر عن عصر `transition_seq`.

        OHB2-08-05 (Batch 3R-FIX2-N2): هوية الانتقال **الكانونية** للمحادثة دلوقتي = أعلى
        `transition_seq` معلّق. المُبلّل بيستخدمها لتحديد إذا الحدث المعلّق هو *العصر الحالي*
        (يتولّاه عادي) ولا **متجاوز** (superseded، انتقال أحدث عدّاه) — في الحالة التانية
        لسه بيتولّاه لو المتابعة **عالقة** عشان ما يعلقش
        للأبد (عيب N-2). بيرجّع `None` لو مفيش أي صف انتقال معلّق.
        """
        row = self._conn.execute(
            f"SELECT {self._INBOX_COLUMNS} FROM notification_inbox "
            "WHERE conversation_id=? AND transition_seq IS NOT NULL "
            "AND delivery_status='pending' "
            "ORDER BY transition_seq DESC, id DESC LIMIT 1",
            (conversation_id,),
        ).fetchone()
        return self._inbox_from_row(row) if row else None

    def mark_inbox_failed(self, item_id: int, now: str, error: str | None = None) -> bool:
        """يعلّم حدثًا `failed` **بدون** استهلاك محاولة (استنفاد ميزانية/رفض دائم).

        OHB2-08-05 (Batch 3R-FIX): بيمكّن مسار الاسترجاع من تصنيف الحدث فاشل بشكل صريح
        (بدل تركه معلّق للأبد) من غير ما يزوّد عدّاد المحاولات (اللي بالفعل وصل الحد).
        """
        if error is not None:
            error = str(error)[:INBOX_MAX_ERROR_CHARS]
        cur = self._conn.execute(
            "UPDATE notification_inbox SET delivery_status='failed', "
            "last_attempt_at=?, last_error=COALESCE(?, last_error), next_retry_at=NULL, "
            "claim_token=NULL, claim_at=NULL "
            "WHERE id=?",
            (now, error, int(item_id)),
        )
        self._conn.commit()
        return bool(cur.rowcount)

    def _prune_inbox(self, conn, conversation_id: str) -> None:
        """تقليم الصندوق (سياسة صريحة) **داخل معاملة المستدعي**.

        السياسة (OHB2-08-05 Batch 3R-FIX):
        - الصفوف **المعلّقة** (`pending`) و**غير المقروءة** (`read_at IS NULL`)
          **مايتقلّمش أبدًا** — إشعار مستني تسليم أو لسه ماتشافش مايتحذفش صامت.
        - الصفوف **المؤرشفة** (`archived_at IS NOT NULL`) **مايتقلّمش أبدًا** (OHB2-PHASE1C):
          الأرشفة إجراء **مقصود من المستخدم** للاحتفاظ بالإشعار؛ التقليم التلقائي مايلغيهاش.
        - الصفوف **المقروءة وغير المؤرشفة** بس هي المؤهّلة للتقليم، الأقدم أولًا (تحديد
          ثابت: `id ASC`).
        - السقف لكل محادثة (`INBOX_MAX_PER_CONVERSATION`) والسقف العام (`INBOX_MAX_TOTAL`)
          بيفضلوا **سقوفًا ناعمة**: لو الصفوف المحمية لوحدها تعدّي السقف، الجدول يتعدّاه
          (مفيش حذف لصف محمي عشان نرضي سقف). التقليم بيتخطّى الصفوف المحمية باستمرار.
        """
        # 1) تقليم لكل محادثة (المقروءة غير المؤرشفة بس).
        conn.execute(
            "DELETE FROM notification_inbox "
            "WHERE conversation_id=? AND delivery_status!='pending' AND read_at IS NOT NULL "
            "AND archived_at IS NULL "
            "AND id NOT IN ("
            "SELECT id FROM notification_inbox "
            "WHERE conversation_id=? AND delivery_status!='pending' AND read_at IS NOT NULL "
            "AND archived_at IS NULL "
            "ORDER BY id DESC LIMIT ?)",
            (conversation_id, conversation_id, INBOX_MAX_PER_CONVERSATION),
        )
        # 2) تقليم عام (المقروءة غير المؤرشفة بس).
        conn.execute(
            "DELETE FROM notification_inbox "
            "WHERE delivery_status!='pending' AND read_at IS NOT NULL "
            "AND archived_at IS NULL AND id NOT IN ("
            "SELECT id FROM notification_inbox "
            "WHERE delivery_status!='pending' AND read_at IS NOT NULL "
            "AND archived_at IS NULL "
            "ORDER BY id DESC LIMIT ?)",
            (INBOX_MAX_TOTAL,),
        )

    _INBOX_COLUMNS = (
        "id, conversation_id, title, kind, message, created_at, read_at, event_key, "
        "delivery_status, delivery_attempts, last_attempt_at, delivered_at, last_error, "
        "next_retry_at, chat_id, transition_status, transition_seq, claim_token, claim_at, "
        "archived_at, final_reply_attempts, final_reply_next_retry_at, "
        "final_reply_last_outcome, final_reply_text"
    )

    @staticmethod
    def _inbox_from_row(r) -> InboxItem:
        return InboxItem(
            r["id"], r["conversation_id"], r["title"], r["kind"], r["message"],
            r["created_at"], r["read_at"], r["event_key"],
            r["delivery_status"], r["delivery_attempts"], r["last_attempt_at"],
            r["delivered_at"], r["last_error"], r["next_retry_at"], r["chat_id"],
            r["transition_status"], r["transition_seq"], r["claim_token"], r["claim_at"],
            r["archived_at"], r["final_reply_attempts"], r["final_reply_next_retry_at"],
            r["final_reply_last_outcome"], r["final_reply_text"],
        )

    @staticmethod
    def _inbox_visibility_clause(archived: bool) -> str:
        """شرط محور الأرشفة + استبعاد الشاتات المتشاهدة حذفًا (منع إفصاح محتوى شات محذوف).

        `archived=False` (الافتراضي) = الصندوق النشط (غير المؤرشف)؛ `archived=True` =
        الأرشيف بس. وفي **الحالتين** بنستبعد أي صف `conversation_id` عليه شاهد حذف دائم
        (نفس معنى `is_deleted`) — كشرط SQL واحد ⇒ مايظهرش عنوان/نص شات محذوف في الصندوق
        (ولا في عدّاد غير المقروء). الصفوف نفسها **ما بتتحذفش** (بتفضل أثر تدقيق للـ
        تسوية/المنع) وبنستبعدها من العرض بس.
        """
        axis = "archived_at IS NOT NULL" if archived else "archived_at IS NULL"
        return (
            f"({axis}) AND NOT EXISTS (SELECT 1 FROM deleted_conversations d "
            "WHERE d.conversation_id = notification_inbox.conversation_id)"
        )

    def list_inbox(
        self,
        *,
        limit: int = INBOX_PAGE_SIZE,
        offset: int = 0,
        unread_only: bool = False,
        archived: bool = False,
    ) -> list[InboxItem]:
        """قايمة الصندوق (الأحدث أولًا)، بترقيم محدود على مستوى SQL (payload محدود).

        `archived=False` (الافتراضي) = الصندوق النشط (غير المؤرشف). `archived=True` =
        عرض الأرشيف بس. الأرشفة محور مستقل ⇒ ما بتغيّرش ترتيب `id DESC` ولا حالة القراءة.

        AUD-04 (دفاع في العمق): `limit`/`offset` لازم يكونوا داخل نطاق SQLite قبل
        الـ binding؛ أي قيمة أكبر ترفض بدل ما ترمي OverflowError (500).
        """
        limit = int(limit)
        offset = int(offset)
        if limit < 0 or offset < 0 or limit > MAX_SQLITE_INT or offset > MAX_SQLITE_INT:
            raise ValueError("حدود الصفحة خارج النطاق المسموح")
        clauses = [self._inbox_visibility_clause(archived)]
        if unread_only:
            clauses.append("read_at IS NULL")
        where = "WHERE " + " AND ".join(clauses)
        rows = self._conn.execute(
            f"SELECT {self._INBOX_COLUMNS} FROM notification_inbox {where} "
            f"ORDER BY id DESC LIMIT ? OFFSET ?",
            (int(limit), int(offset)),
        ).fetchall()
        return [self._inbox_from_row(r) for r in rows]

    def get_inbox_item(self, item_id: int) -> InboxItem | None:
        """عنصر صندوق واحد بالمعرّف، أو None لو مش موجود."""
        row = self._conn.execute(
            f"SELECT {self._INBOX_COLUMNS} FROM notification_inbox WHERE id=?",
            (int(item_id),),
        ).fetchone()
        return self._inbox_from_row(row) if row else None

    def find_inbox_by_event_key(self, event_key: str) -> InboxItem | None:
        """يبحث عن حدث بمفتاح الهوية (idempotency)، أو None لو مش موجود."""
        if not event_key:
            return None
        row = self._conn.execute(
            f"SELECT {self._INBOX_COLUMNS} FROM notification_inbox WHERE event_key=?",
            (event_key,),
        ).fetchone()
        return self._inbox_from_row(row) if row else None

    def count_inbox(
        self, *, unread_only: bool = False, pending_only: bool = False, archived: bool = False
    ) -> int:
        """عدد عناصر الصندوق (كلها / غير المقروءة / المعلّقة) داخل نطاق الأرشفة.

        `archived=False` (الافتراضي) = العناصر **النشطة** (غير المؤرشفة) بس — فالشارة
        وعدّ غير المقروء بيفضلوا على الصندوق الفعلي (الأرشيف محور مستقل).
        """
        clauses = [self._inbox_visibility_clause(archived)]
        if unread_only:
            clauses.append("read_at IS NULL")
        if pending_only:
            clauses.append("delivery_status='pending'")
        where = "WHERE " + " AND ".join(clauses)
        row = self._conn.execute(
            f"SELECT COUNT(*) AS n FROM notification_inbox {where}"
        ).fetchone()
        return int(row["n"]) if row else 0

    def mark_inbox_read(self, item_id: int, now: str) -> bool:
        """يعلّم عنصر صندوق كمقروء (idempotent). True لو العنصر موجود (حتى لو مقروء)."""
        conn = self._conn
        cur = conn.execute(
            "UPDATE notification_inbox SET read_at=COALESCE(read_at, ?) WHERE id=?",
            (now, int(item_id)),
        )
        conn.commit()
        if cur.rowcount and cur.rowcount > 0:
            return True
        # rowcount=0 ممكن يعني العنصر موجود ومقروء بالفعل (COALESCE ما غيّرش حاجة).
        row = conn.execute(
            "SELECT 1 FROM notification_inbox WHERE id=?", (int(item_id),)
        ).fetchone()
        return row is not None

    def mark_all_inbox_read(self, now: str) -> int:
        """يعلّم كل غير المقروء كمقروء. يرجّع عدد العناصر اللي اتغيّرت."""
        conn = self._conn
        cur = conn.execute(
            "UPDATE notification_inbox SET read_at=? WHERE read_at IS NULL", (now,)
        )
        conn.commit()
        return int(cur.rowcount or 0)

    def archive_inbox_item(self, item_id: int, now: str) -> bool | None:
        """يؤرشف صف صندوق (idempotent). True لو بقى مؤرشف، False لو العنصر مش موجود.

        OHB2-PHASE1C: الأرشفة **قابلة للعكس** ومستقلة تمامًا عن محور التسليم/القراءة —
        بتكتب `archived_at` بس. أرشفة صف مؤرشف بالفعل ما بتغيّرش وقت الأرشفة الأصلي
        (COALESCE) ⇒ idempotent، ومفيش أي مساس بالتسليم/العملية/القراءة.
        """
        conn = self._conn
        cur = conn.execute(
            "UPDATE notification_inbox SET archived_at=COALESCE(archived_at, ?) WHERE id=?",
            (now, int(item_id)),
        )
        conn.commit()
        if cur.rowcount and cur.rowcount > 0:
            return True
        row = conn.execute(
            "SELECT 1 FROM notification_inbox WHERE id=?", (int(item_id),)
        ).fetchone()
        return True if row is not None else False

    def unarchive_inbox_item(self, item_id: int) -> bool | None:
        """يلغي أرشفة صف (idempotent). True لو بقى نشط، False لو العنصر مش موجود.

        ما بيمسحش الصف؛ بيمسح `archived_at` بس ⇒ الصف يرجع للصندوق النشط بنفس الهوية
        وبنفس حالة القراءة/التسليم.
        """
        conn = self._conn
        cur = conn.execute(
            "UPDATE notification_inbox SET archived_at=NULL WHERE id=?", (int(item_id),)
        )
        conn.commit()
        if cur.rowcount and cur.rowcount > 0:
            return True
        row = conn.execute(
            "SELECT 1 FROM notification_inbox WHERE id=?", (int(item_id),)
        ).fetchone()
        return True if row is not None else False

    def has_open_outbox(self, conversation_id: str) -> bool:
        """هل فيه برومت **غير منتهٍ** (pending/claimed/sending) لنفس المحادثة؟

        OHB2-PHASE1C: حارس الحذف النهائي — إشعار لمحادثة عليها عملية إرسال جارية أو
        معلّقة مايتحذفش (حتى لو مُسلَّم+مقروء) عشان ما نفقدش دليل العملية المعلّقة.
        """
        row = self._conn.execute(
            "SELECT 1 FROM outbox WHERE conversation_id=? "
            "AND status IN (?, ?, ?) LIMIT 1",
            (conversation_id, OUTBOX_PENDING, OUTBOX_CLAIMED, OUTBOX_SENDING),
        ).fetchone()
        return row is not None

    def has_notifier_pending(self, conversation_id: str) -> bool:
        """هل فيه علامة تسليم معلّقة (`notifier_pending`) لنفس المحادثة؟

        OHB2-PHASE1C: حارس الحذف النهائي — علامة التسوية المعلّقة دليل تشغيلي حيّ
        (بتُستخدم للاسترجاع/التسوية)، فإشعار نفس المحادثة مايتحذفش نهائيًا.
        """
        row = self._conn.execute(
            "SELECT 1 FROM notifier_pending WHERE conversation_id=? LIMIT 1",
            (conversation_id,),
        ).fetchone()
        return row is not None

    def inbox_item_delete_eligibility(self, item_id: int) -> str:
        """تصنيف أهلية الصف للحذف النهائي: deleted / protected / missing.

        OHB2-PHASE1C — سياسة الحذف النهائي (مُفرَضة على السيرفر، **fail-closed**):
        - `missing`  : الصف مش موجود.
        - `protected`: الصف محمي. الحالات المحمية:
            * `kind` **غير معروف** (مش في `INBOX_DELETABLE_KINDS`) — أي نوع لسه
              ماتقيّمش/غريب بيتعامَل محميًا (ما نفقدش دليلًا ما عرفناش دلالته).
            * `delivery_status != 'delivered'` — لسه معلّق أو فشل (دليل تسليم).
            * غير مقروء (`read_at IS NULL`) — المستخدم لسه ما شافهوش.
            * مرجع في `notifier_pending.event_id` — دليل تسوية معلّق لازم للاسترجاع.
            * المحادثة عليها علامة `notifier_pending` — دليل تسوية حيّ لنفس المحادثة.
            * المحادثة عليها برومت **غير منتهٍ** في `outbox` — عملية جارية/معلّقة.
        - `deleted`  : مؤهّل (نوع آمن + مُسلَّم + مقروء + مفيش دليل تسوية/عملية مرتبط).
          ده **أضيق** من مجموعة التقليم، فما فيش تقليل لأي ضمان.
        """
        row = self._conn.execute(
            "SELECT conversation_id, kind, read_at, delivery_status "
            "FROM notification_inbox WHERE id=?",
            (int(item_id),),
        ).fetchone()
        if row is None:
            return INBOX_DELETE_MISSING
        # سياسة fail-closed: نوع غير معروف (أو `proactive`) ⇒ محمي.
        if row["kind"] not in INBOX_DELETABLE_KINDS:
            return INBOX_DELETE_PROTECTED
        if row["delivery_status"] != INBOX_DELIVERY_DELIVERED or row["read_at"] is None:
            return INBOX_DELETE_PROTECTED
        ref = self._conn.execute(
            "SELECT 1 FROM notifier_pending WHERE event_id=? LIMIT 1", (int(item_id),)
        ).fetchone()
        if ref is not None:
            return INBOX_DELETE_PROTECTED
        conversation_id = row["conversation_id"]
        if self.has_notifier_pending(conversation_id):
            return INBOX_DELETE_PROTECTED
        if self.has_open_outbox(conversation_id):
            return INBOX_DELETE_PROTECTED
        return INBOX_DELETE_DELETED

    def delete_inbox_item(self, item_id: int) -> str:
        """يحذف صف صندوق **نهائيًا** لو مؤهّل، في معاملة ذرّية واحدة.

        يرجّع `deleted` (اتحذف فعلًا) / `protected` (محمي، مفيش تغيير) / `missing`
        (مش موجود). الأهلية بتُعاد فحصها **داخل** المعاملة (`BEGIN IMMEDIATE`) ⇒ مفيش
        سباق مع تسجيل تسليم/ربط `notifier_pending` في نفس اللحظة. الحذف بيلمس جدول
        `notification_inbox` بس — مفيش أي مساس بصفوف outbox/creation/watched/
        notification_state/notifier_pending (مفيش حذف عرضي لسجل عملية أو تسوية).
        """
        ident = int(item_id)
        conn = self._conn
        conn.execute("BEGIN IMMEDIATE")
        try:
            verdict = self.inbox_item_delete_eligibility(ident)
            if verdict != INBOX_DELETE_DELETED:
                conn.commit()
                return verdict
            conn.execute("DELETE FROM notification_inbox WHERE id=?", (ident,))
            conn.commit()
            return INBOX_DELETE_DELETED
        except Exception:
            conn.rollback()
            raise

    def mark_inbox_delivered(self, item_id: int, now: str, *, _commit: bool = True) -> bool:
        """يسجّل نجاح تسليم تليجرام للحدث (delivery_status='delivered'). idempotent.

        `_commit=False` بيخلي الكتابة تنضمّ لمعاملة المستدعي (تسجيل ذرّي مع ماسح/متابعة).
        """
        conn = self._conn
        cur = conn.execute(
            "UPDATE notification_inbox SET delivery_status='delivered', "
            "delivered_at=COALESCE(delivered_at, ?), last_attempt_at=?, "
            "next_retry_at=NULL, last_error=NULL, claim_token=NULL, claim_at=NULL WHERE id=?",
            (now, now, int(item_id)),
        )
        if _commit:
            conn.commit()
        return bool(cur.rowcount)

    def record_inbox_attempt(
        self,
        item_id: int,
        now: str,
        *,
        error: str | None = None,
        next_retry_at: str | None = None,
        mark_failed: bool = False,
    ) -> int:
        """يسجّل محاولة تسليم فاشلة للحدث ويرجّع عدّاد المحاولات الجديد.

        `error` = تصنيف آمن (نوع الاستثناء) بيتقصّ عند `INBOX_MAX_ERROR_CHARS`. لو
        `mark_failed` نعلّمه `failed` (استنفدنا الميزانية) من غير مسح الحدث. لو
        `next_retry_at` موجود بنسجّل الموعد (RetryAfter) — **من غير** استهلاك عدّاد عادي
        (المستدعي بيبعت `mark_failed=False` و`next_retry_at` بس).
        """
        if error is not None:
            error = str(error)[:INBOX_MAX_ERROR_CHARS]
        conn = self._conn
        conn.execute(
            "UPDATE notification_inbox SET delivery_attempts=delivery_attempts+1, "
            "last_attempt_at=?, last_error=COALESCE(?, last_error), next_retry_at=?, "
            "claim_token=NULL, claim_at=NULL "
            "WHERE id=?",
            (now, error, next_retry_at, int(item_id)),
        )
        if mark_failed:
            conn.execute(
                "UPDATE notification_inbox SET delivery_status='failed' WHERE id=?",
                (int(item_id),),
            )
        row = conn.execute(
            "SELECT delivery_attempts FROM notification_inbox WHERE id=?", (int(item_id),)
        ).fetchone()
        conn.commit()
        return int(row["delivery_attempts"]) if row else 0

    def set_inbox_retry_deadline(self, item_id: int, next_retry_at: str | None) -> None:
        """يحدّث موعد إعادة المحاولة للحدث من غير ما يستهلك عدّاد محاولات (RetryAfter).

        OHB2-08-05 (Batch 3R-FIX2-F1): بيشيل رمز الحجز كمان — بعد RetryAfter الحدث لازم
        يبقى متاح للاسترجاع (لو سيبنا الحجز، الاسترجاع هيتخطّاه للأبد).
        """
        self._conn.execute(
            "UPDATE notification_inbox SET next_retry_at=?, claim_token=NULL, claim_at=NULL WHERE id=?",
            (next_retry_at, int(item_id)),
        )
        self._conn.commit()

    def record_final_reply_attempt(
        self, item_id: int, *, outcome: str, next_retry_at: str | None = None
    ) -> int:
        """يسجّل محاولة **استرجاع الرد النهائي** للحدث ويرجّع عدّاد محاولات الاسترجاع الجديد.

        محور مستقل عن محاولات التسليم (`record_inbox_attempt`): هنا بنزوّد
        `final_reply_attempts` بس، وبنخزّن `outcome` (تصنيف آمن قصير من كود المُبلّغ:
        missing/ambiguous/api_error/exhausted) وموعد المحاولة الجاية
        (`final_reply_next_retry_at`). الحجز (claim) بيتحرّر في نفس الكتابة عشان الحدث
        يبقى متاحًا لميعاده.

        OHB2-FINAL-REPLY-RECOVERY-FINDINGS-REMEDIATION (F-02): موعد الاسترجاع
        **مش** بيتزامن لأي عمود تاني. عمود جدولة التسليم (`next_retry_at`) يخص
        محور التسليم وحده (RetryAfter/محاولات تليجرام)، وموعد الاسترجاع يخص محور
        الاسترجاع وحده — والاتنين بيتحققوا مستقلًا في `list_due_pending_inbox` فأي
        واحد ما يدوسش على التاني. الكتابة كلها في معاملة واحدة (commit واحد).
        """
        conn = self._conn
        conn.execute(
            "UPDATE notification_inbox SET "
            "final_reply_attempts=final_reply_attempts+1, "
            "final_reply_last_outcome=?, final_reply_next_retry_at=?, "
            "claim_token=NULL, claim_at=NULL WHERE id=?",
            (str(outcome), next_retry_at, int(item_id)),
        )
        row = conn.execute(
            "SELECT final_reply_attempts FROM notification_inbox WHERE id=?",
            (int(item_id),),
        ).fetchone()
        conn.commit()
        return int(row["final_reply_attempts"]) if row else 0

    def persist_final_reply_text(self, item_id: int, reply_text: str) -> bool:
        """يثبّت الرد النهائي المُتحقق منه على صف الحدث (F-01). يرجّع True لو الكتابة حصلت.

        **أول كتابة تفوز ولا تُستبدل أبدًا**: الشرط `final_reply_text IS NULL` في نفس
        جملة UPDATE الذرّية معناه إن ردًا مُثبَّتًا ما بيتبدلش بنتيجة أقدم/أغرب أبدًا،
        وإعادة الجلب بعد التثبيت ما بتحصلش أصلًا في المُبلّغ (بيستخدم المُثبَّت مباشرة).
        الكتابة بتزوّد عدّاد الاسترجاع مرة واحدة (محاولة ناجحة حقيقية) وتخزّن النتيجة
        `found` وتمسح موعد الاسترجاع الجاي. **مش** بتمس رمز الحجز (claim): المستدعي في
        مسار الاسترجاع لسه ماسك الحجز لحد ما الإرسال يخلص (`mark_inbox_delivered`/
        `record_inbox_attempt` بيحررّوه كالعادة) — التحرير المبكر كان هيضعف حماية الـ
        claim lease أثناء نافذة الإرسال.
        """
        conn = self._conn
        cur = conn.execute(
            "UPDATE notification_inbox SET final_reply_text=?, "
            "final_reply_attempts=final_reply_attempts+1, "
            "final_reply_last_outcome='found', final_reply_next_retry_at=NULL "
            "WHERE id=? AND final_reply_text IS NULL",
            (reply_text, int(item_id)),
        )
        conn.commit()
        return bool(cur.rowcount)

    def list_due_pending_inbox(
        self,
        now: str,
        *,
        limit: int = 20,
        kinds: tuple[str, ...] | None = None,
        unclaimed: bool = False,
        claim_cutoff: str | None = None,
    ) -> list[InboxItem]:
        """أحداث تسليم معلّقة **حان وقتها** (موعدا التسليم والاسترجاع فاضيين/عدّوا)، الأقدم أولًا.

        F-02: المحوران مستقلان — الحدث ما يبقاش مستحقًا إلا لو **الاتنين** حان وقتهما:
        `next_retry_at` (تسليم تليجرام) **و**`final_reply_next_retry_at` (استرجاع الرد
        النهائي). الصفوف بلا محور استرجاع عندها العمود NULL ⇒ الشرط التاني دائمًا صح
        ليها (سلوك ما قبل فصل المحاور كما هو).

        `kinds` = أنواع الإشعارات المسموحة (لكل مالك تسليم مساحته).

        `unclaimed=True` (Batch 3R-FIX2-F1) يستثني الصفوف **المحجوزة** (`claim_token` مش
        فاضي) — أي حدث بتُحاول تسليمه لحظة كده من عامل تاني — **إلا** الحجز المنتهي
        (`claim_at` أقدم من `claim_cutoff`، من عملية وقعت) فبيعتبر متاح. بيتقرن دائمًا بـ
        `claim_pending_inbox` الذرّي عشان القرار ما يبقاش check-then-act.
        """
        clauses = [
            "delivery_status='pending'",
            "(next_retry_at IS NULL OR next_retry_at<=?)",
            "(final_reply_next_retry_at IS NULL OR final_reply_next_retry_at<=?)",
        ]
        params: list[object] = [now, now]
        if kinds is not None:
            placeholders = ",".join("?" for _ in kinds)
            clauses.append(f"kind IN ({placeholders})")
            params.extend(kinds)
        if unclaimed:
            clauses.append(
                "(claim_token IS NULL OR (claim_at IS NOT NULL AND claim_at<=?))"
            )
            params.append(claim_cutoff)
        rows = self._conn.execute(
            f"SELECT {self._INBOX_COLUMNS} FROM notification_inbox "
            f"WHERE {' AND '.join(clauses)} ORDER BY id ASC LIMIT ?",
            (*params, int(limit)),
        ).fetchall()
        return [self._inbox_from_row(r) for r in rows]

    def claim_pending_inbox(
        self, item_id: int, token: str, now: str, *, cutoff: str | None = None
    ) -> bool:
        """يحجز حدثًا معلّقًا **ذرّيًا** لمحاولة تسليم واحدة (claim lease). True = الحجز نجح.

        OHB2-08-05 (Batch 3R-FIX2-F1): `UPDATE ... WHERE id=? AND delivery_status='pending'
        AND claim_token IS NULL` بيسجّل الرمز بس لو الصف لسه معلّق **وغير محجوز**، في معاملة
        ذرّية واحدة. القرار والكتابة في نفس الجملة ⇒ آمن عبر اتصالات SQLite منفصلة (مفيش
        check-then-act). لو عامل تاني حجز الصف بالفعل، `rowcount=0` ونرجّع False (ما نرسلش).

        `now` = وقت الحجز (بيتسجّل في `claim_at`). `cutoff` (اختياري) = حد انتهاء الصلاحية:
        لو موجود، الحجز المنتهي (`claim_at<=cutoff`، من عملية وقعت) بيتخطّى ونستولي عليه
        (بس بنشيل `claim_at` القديم ونسجّل الجديد) — فمافيش حدث يعلق محجوزًا للأبد.
        الرمز بيتشال في `record_inbox_attempt`/`mark_inbox_delivered`/`mark_inbox_failed`.
        """
        conn = self._conn
        conn.execute("BEGIN IMMEDIATE")
        try:
            if cutoff is None:
                where = "id=? AND delivery_status='pending' AND claim_token IS NULL"
                args = (token, now, int(item_id))
            else:
                where = (
                    "id=? AND delivery_status='pending' AND "
                    "(claim_token IS NULL OR (claim_at IS NOT NULL AND claim_at<=?))"
                )
                args = (token, now, int(item_id), cutoff)
            cur = conn.execute(
                f"UPDATE notification_inbox SET claim_token=?, claim_at=? WHERE {where}",
                args,
            )
            conn.commit()
            return cur.rowcount == 1
        except Exception:
            conn.rollback()
            raise

    def clear_inbox_claim(self, item_id: int, token: str) -> None:
        """يشيل رمز الحجز (بس لو مطابق للرمز، أمانًا) — للحالات اللي التسليم فيها مابدأش."""
        self._conn.execute(
            "UPDATE notification_inbox SET claim_token=NULL, claim_at=NULL "
            "WHERE id=? AND claim_token=?",
            (int(item_id), token),
        )
        self._conn.commit()

    # -------------------------------------------------------- integrity / upkeep
    def quick_check(self) -> bool:
        """فحص سريع للتكامل (PRAGMA quick_check). True = سليم.

        بيرمي sqlite3.DatabaseError لو فيه تلف في القرص/الملف — ما بنسكتش عليه.
        """
        row = self._conn.execute("PRAGMA quick_check").fetchone()
        return bool(row) and row[0] == "ok"

    def integrity_check(self) -> bool:
        """فحص تكامل كامل (PRAGMA integrity_check). True = سليم."""
        row = self._conn.execute("PRAGMA integrity_check").fetchone()
        return bool(row) and row[0] == "ok"

    def optimize(self) -> None:
        """تحسين دوري: ANALYZE + تفريغ مساحة (incremental vacuum لو مفعّل)."""
        self._conn.execute("PRAGMA optimize")
        try:
            self._conn.execute("PRAGMA incremental_vacuum")
        except sqlite3.OperationalError:
            # incremental_vacuum بيتطلب auto_vacuum؛ لو مش مفعّل نتجاهله بهدوء.
            pass
        self._conn.commit()

    def checkpoint(self, mode: str = "TRUNCATE") -> None:
        """يرجّع بيانات WAL لقاعدة البيانات الرئيسية ويقصّر الـ WAL (upkeep آمن)."""
        self._conn.execute(f"PRAGMA wal_checkpoint({mode})")
        self._conn.commit()

    def run_startup_maintenance(self) -> bool:
        """صيانة تشغيل آمنة: فحص سريع ثم تحسين + checkpoint.

        OHB2-POST-PUB-01/F06: نتيجة الفحص السريع بقت **مرجعية** — بتتخزّن في
        `integrity_ok` وبتتحكم في الجاهزية وبدء الـ workers. بترجّع True لو الفحص السريع
        سليم، وFalse لو القاعدة تالفة أو الفحص نفسه رمى (وبتسجّل سبب واضح).
        ما بتحذفش/تعيد بناء قاعدة تالفة (مفيش إصلاح تلقائي)، وما بترميش.
        """
        try:
            healthy = self.quick_check()
        except sqlite3.DatabaseError as exc:
            log.error("فحص قاعدة البيانات فشل (%s)", type(exc).__name__)
            self.integrity_ok = False
            return False
        if not healthy:
            log.error("قاعدة البيانات فحصها فشل (quick_check != ok)")
            self.integrity_ok = False
            return False
        try:
            self.optimize()
            self.checkpoint()
            # OHB2-DEF-010/O-3: مراجع الـcallback المنتهية — دفعة محدودة (200)، ونفس
            # الميزانية للصفوف الزائدة. `prune_callback_refs` ما بترميش على فشل القاعدة.
            self.prune_callback_refs(time.time())
        except sqlite3.Error as exc:
            # الصيانة مش حرجة: القاعدة سليمة، فمنعطّلش البوت عشانها.
            log.warning("صيانة قاعدة البيانات اتخطّت (%s)", type(exc).__name__)
        self.integrity_ok = True
        return True

    # ------------------------------------------------------------------
    # OHB2-DEF-010 / O-1..O-7: مراجع callback قصيرة العمر (schema 18)
    # ------------------------------------------------------------------
    def issue_callback_ref(
        self,
        conversation_id: str,
        telegram_id: int,
        action_scope: str,
        *,
        now: float | None = None,
    ) -> str:
        """يُصدر رمزًا جديدًا مربوطًا بالمالك/المحادثة/النطاق (O-1/O-2/O-3).

        **يملك معاملته**: `with self._conn` (BEGIN/commit ضمنيًا). يُستدعى وقت بناء
        الـkeyboard، ولا يُستدعى من داخل معاملة مفتوحة (وإلا لأُنهيت معاملة المستدعي).

        سقف الصفوف (`MAX_ROWS`) يُطبَّق **قبل** الإدراج (insert-path cap، O-3).
        تصادم المفتاح الأساسي ⇒ رمز جديد، بحد أقصى `ISSUE_RETRIES` محاولات.
        """
        if not callback_refs.is_known_scope(action_scope):
            raise ValueError(f"unknown callback action scope: {action_scope!r}")
        if not conversation_id or len(conversation_id) > 64:
            raise ValueError("conversation_id must be 1..64 chars")
        issued_at = float(now) if now is not None else time.time()
        expires_at = issued_at + callback_refs.TTL_SECONDS
        for attempt in range(callback_refs.ISSUE_RETRIES):
            token = callback_refs.generate_token()
            live = 0
            try:
                with self._conn:
                    # A4-a: تنظيف **المنتهي فقط** قبل الإدراج؛ لا إبطال لمرجع حيّ.
                    self._cap_callback_refs_nocommit(issued_at)
                    live = self._count_callback_refs_nocommit()
                    if live < callback_refs.MAX_ROWS:
                        self._conn.execute(
                            "INSERT INTO callback_refs "
                            "(token, telegram_id, conversation_id, action_scope, created_at, "
                            "expires_at) VALUES (?, ?, ?, ?, ?, ?)",
                            (
                                token,
                                int(telegram_id),
                                conversation_id,
                                action_scope,
                                issued_at,
                                expires_at,
                            ),
                        )
                        return token
                # وصلنا هنا فقط عند الامتلاء: معاملة التنظيف اتعملت commit، ولا صف جديد اتكتب.
                self._report_capacity_exhausted(live, action_scope)
                raise callback_refs.CallbackRefCapacityExhausted(
                    live, callback_refs.MAX_ROWS, action_scope
                )
            except sqlite3.IntegrityError:
                if attempt == callback_refs.ISSUE_RETRIES - 1:
                    raise
        raise AssertionError("unreachable")

    def _report_capacity_exhausted(self, live: int, action_scope: str) -> None:
        """تحذير واحد مقيّد لكل حدث رفض (A4-a) — أعداد ونطاق فقط، بلا رموز أو معرّفات."""
        log.warning(
            "سعة مراجع الـcallback ممتلئة — رفض إصدار جديد (live=%d, max=%d, scope=%s)",
            int(live),
            int(callback_refs.MAX_ROWS),
            action_scope,
        )

    def _cap_callback_refs_nocommit(self, now: float) -> None:
        """سقف الإدراج (O-3): لو وصلنا `MAX_ROWS` ننظّف أولًا — داخل معاملة المستدعي."""
        live = int(
            self._conn.execute("SELECT COUNT(*) AS n FROM callback_refs").fetchone()["n"]
        )
        if live >= callback_refs.MAX_ROWS:
            self._prune_callback_refs_nocommit(now, callback_refs.PRUNE_BATCH)

    def lookup_callback_ref(self, token: str) -> dict | None:
        """قراءة صف الرمز كما هو (بلا حكم) — للتشخيص/الاختبارات."""
        row = self._conn.execute(
            "SELECT token, telegram_id, conversation_id, action_scope, created_at, "
            "expires_at, consumed_at FROM callback_refs WHERE token = ?",
            (token,),
        ).fetchone()
        return dict(row) if row is not None else None

    def consume_callback_ref_nocommit(
        self, token: str, *, telegram_id: int, action_scope: str, now: float
    ) -> tuple[dict | None, str]:
        """يستهلك الرمز **داخل معاملة المستدعي** (O-4): لا BEGIN/commit/rollback هنا.

        يرجّع `(row, status)` حيث status ∈ {ok, missing, expired, consumed, owner,
        scope, raced}. لا إجراء عند أي status غير `ok`. الاستهلاك ذرّي بالشرط
        `consumed_at IS NULL` — أثر واحد على الأكثر لكل رمز (لا exactly-once للإرسال).
        """
        row = self._conn.execute(
            "SELECT token, telegram_id, conversation_id, action_scope, created_at, "
            "expires_at, consumed_at FROM callback_refs WHERE token = ?",
            (token,),
        ).fetchone()
        if row is None:
            return None, callback_refs.MISSING
        try:
            expires_at = float(row["expires_at"])
        except (TypeError, ValueError):
            return None, callback_refs.EXPIRED
        if float(now) >= expires_at:
            return None, callback_refs.EXPIRED
        if row["consumed_at"] is not None:
            return None, callback_refs.CONSUMED
        if int(row["telegram_id"]) != int(telegram_id):
            return None, callback_refs.OWNER
        if str(row["action_scope"]) != str(action_scope):
            return None, callback_refs.SCOPE
        cur = self._conn.execute(
            "UPDATE callback_refs SET consumed_at = ? WHERE token = ? AND consumed_at IS NULL",
            (float(now), token),
        )
        if cur.rowcount != 1:
            return None, callback_refs.RACED
        return dict(row), callback_refs.OK

    def prune_callback_refs(
        self, now: float, *, batch: int = callback_refs.PRUNE_BATCH
    ) -> int:
        """تنظيف محدود (O-3). غير حرج: أي فشل قاعدة ⇒ 0 بلا رمي."""
        try:
            with self._conn:
                return self._prune_callback_refs_nocommit(now, batch)
        except sqlite3.Error as exc:
            log.warning("تنظيف مراجع الـcallback اتخطّى (%s)", type(exc).__name__)
            return 0

    def _prune_callback_refs_nocommit(self, now: float, batch: int) -> int:
        """يحذف **المنتهي فقط** (`expires_at <= now`)، الأقدم انتهاءً، بحدّ `batch`.

        A4-a: لا يوجد أي مسار يحذف مرجعًا غير منتهٍ لصنع مساحة. الامتلاء بمراجع حيّة
        يُعالَج برفض الإصدار (`CallbackRefCapacityExhausted`)، لا بالحذف.
        """
        limit = max(int(batch), 0)
        if limit == 0:
            return 0
        cur = self._conn.execute(
            "DELETE FROM callback_refs WHERE token IN ("
            "  SELECT token FROM callback_refs WHERE expires_at <= ?"
            "  ORDER BY expires_at LIMIT ?)",
            (float(now), limit),
        )
        return max(cur.rowcount, 0)

    def _count_callback_refs_nocommit(self) -> int:
        """عدد الصفوف الحالي — داخل معاملة المستدعي (بلا BEGIN)."""
        return int(
            self._conn.execute("SELECT COUNT(*) AS n FROM callback_refs").fetchone()["n"]
        )

    def count_callback_refs(self) -> int:
        return self._count_callback_refs_nocommit()

    def discard_callback_ref(
        self,
        token: str,
        *,
        telegram_id: int,
        conversation_id: str,
        action_scope: str,
    ) -> bool:
        """يحذف مرجعًا **أصدرته العملية الحالية وتحقّق أنها لم تُسلَّم** (WP-2/N-05).

        ده **ليس** مسار صنع مساحة: `A4-a` بيمنع حذف مرجع حيّ عشان نفضّي السعة،
        وده محفوظ — النداء هنا مش من `issue_callback_ref` ولا من التنظيف، ومعندوش
        أي علاقة بالسعة. الغرض الوحيد: مرجع اتعمل `commit` وبعدين **ثبت** إن
        التنفيذ ما وصلش لتيليجرام، فمنسيبهوش معلّقًا لحد انتهاء الـTTL.

        الأمان: الحذف **مشروط** بالرمز نفسه + المالك + المحادثة + النطاق، فمستحيل
        يمسح مرجعًا بتاع عملية تانية. ولو الرمز اتستهلك خلاص (`consumed_at` مش NULL)
        يبقى اتحلّ لمستخدم ⇒ نرجّع False وبنسيبه (ماينفعش نبطل أثرًا اتنفّذ).

        يرجّع True فقط لما صف واحد بالظبط اتحذف.
        """
        try:
            with self._conn:
                cur = self._conn.execute(
                    "DELETE FROM callback_refs WHERE token = ? AND telegram_id = ? "
                    "AND conversation_id = ? AND action_scope = ? AND consumed_at IS NULL",
                    (str(token), int(telegram_id), str(conversation_id), str(action_scope)),
                )
                return cur.rowcount == 1
        except sqlite3.Error as exc:  # تنظيف غير حرج: أفضل من رفع استثناء يخفي الأصل
            log.warning("تعذّر إبطال مرجع callback غير مُسلَّم (%s)", type(exc).__name__)
            return False
