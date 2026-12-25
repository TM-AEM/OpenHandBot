"""أوامر تيليجرام وأزرارها. كل الرسايل عربي، والمستخدم المالك بس يترد عليه."""
from __future__ import annotations

import asyncio
import errno
import functools
import io
import logging
import os
import re
import sqlite3
import time
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Callable
from urllib.parse import urlsplit

import httpx
from anyio import to_thread
from telegram import InputFile, Update
from telegram.constants import ParseMode
from telegram.error import (
    BadRequest as _TelegramBadRequest,
    NetworkError as _TelegramNetworkError,
    RetryAfter as _TelegramRetryAfter,
    TelegramError,
    TimedOut as _TelegramTimedOut,
)
from telegram.ext import ApplicationHandlerStop, ContextTypes

from . import agent_files
from . import callback_refs
from . import control_message
from . import keyboards as kb
from . import outbox
from . import deletion
from . import update_outcomes
from .attachment_text import validate_accompanying_text
from .refresh import IssuedRef, view_fingerprint
# OHB2-SW03: سياسة إعادة المحاولة **المشتركة** معرّفة في طبقة القاعدة (مصدر واحد)، وبنعيد
# تصديرها بأسماء الوحدة دي عشان التوافق الخلفي مع الاستدعاءات/الاختبارات القائمة.
from .db import (
    ATTACHMENT_BLOCKING_SELECTION_KINDS,
    DEDUPE_RETRY_DELAYS as _DEDUPE_RETRY_DELAYS,
    AttachmentRoutingState,
    AttachmentSelectionPending,
    AttachmentStateChangedAtAcceptance,
    is_transient_sqlite_error as _is_transient_sqlite_error,
)
from .errors import ApiError, OperationalApiFailure, error_text
from .file_cache import FileCache
from .openhands_client import collect_conversations
from .files import (
    CONVERSATION_ERRORS,
    MAX_PREVIEW_BYTES,
    FileService,
    FileStatus,
    authorize_conversation_detailed,
    file_status_message,
)
from .message_edit import get_message_edit_coordinator
from .messages import (
    escape_html,
    format_status_lines,
    get_status,
    is_terminal,
    pr_url,
    state_label,
)
from .sender import send_long

log = logging.getLogger(__name__)

PAGE_SIZE = 10
REPOS_PAGE_SIZE = 8
FILES_PAGE_SIZE = 10
# TASK 55 (المرحلة B/C): كاش قصير للتبادل الأخير (full/txt) وكاش قايمة الشاتات.
# الرام محدود (308MB على Katabump) فبنحدّ عدد المداخل.
EXCHANGE_TTL = 45.0
EXCHANGE_CACHE_MAX = 20
LIST_TTL = 45.0

# OHB2-DEF-010/WP-2A: stale-menu and denial copy for consumed callback references.
_STATUS_REF_EXPIRED = "الزر ده قديم. ابعت /start وافتح الشات من جديد."
_STATUS_REF_DENIED = "مش مسموح."
_LONG_CONTENT_CONTROL_TEXT = (
    "تم فتح الشات. الرد طويل، واترسل في رسائل منفصلة. استخدم الأزرار تحت."
)
# OHB2-CHAT-COMMAND-LATENCY-REMEDIATION: رسالة حالة مؤقتة فورية لأمر /chat — تُرسل قبل
# أي استرجاع بعيد، ثم تُعدَّل لتصبح رسالة العرض/الرفض النهائية نفسها (أو تُمسح كبديل
# احتياطي)، فلا ينتظر المستخدم صامتًا أثناء تفويض الملكية وجلب آخر تبادل.
_CHAT_PROCESSING_TEXT = "جارٍ فتح آخر شات…"


def _allowed(update: Update, config) -> bool:
    """مستخدم مسموح *و* في محادثة خاصة. صلاحية المستخدم ما تعنيش صلاحية أي جروب."""
    user = update.effective_user
    if not (user and config.is_allowed(user.id)):
        return False
    chat = getattr(update, "effective_chat", None)
    return chat is not None and getattr(chat, "type", None) == "private"


def _query_message(query):
    message = getattr(query, "message", None)
    if message is None:
        message = getattr(query, "_message", None)
    return message


def _query_edit_lock(query):
    message = _query_message(query)
    return get_message_edit_coordinator().lock(
        getattr(message, "chat_id", None),
        getattr(message, "message_id", None),
    )


def _control_message_lifecycle(context: ContextTypes.DEFAULT_TYPE):
    """Return the per-context lifecycle owner so /start and /chat share one lock."""
    db = context.bot_data["db"]
    lifecycle = context.bot_data.get("control_message_lifecycle")
    if (
        lifecycle is None
        or lifecycle.db is not db
        or lifecycle.bot is not context.bot
    ):
        lifecycle = control_message.ControlMessageLifecycle(db, context.bot)
        context.bot_data["control_message_lifecycle"] = lifecycle
    return lifecycle


class _MessageAdapter:
    """يخلي Message يبان زي CallbackQuery بالنسبة لـ edit_message_text."""

    def __init__(self, message) -> None:
        self._message = message

    async def edit_message_text(self, text: str, **kwargs) -> None:
        await self._message.edit_text(text, **kwargs)


async def _safe_answer(q, text=None, *, show_alert: bool = False) -> None:
    """يردّ على كولباك تيليجرام بأمان: فشل الرد **مايوقفش** معالجة الكولباك ولا يكسر التعافي.

    OHB2-WP-02 (DEF-005): استعلام قديم (`BadRequest: Query is too old`) أو مهلة عابرة
    (`TimedOut`) في `q.answer` كان بيرمي استثناء غير مُلتقَط ⇒ `FAILED_PERMANENT` ⇒ حجب
    الاستطلاع. هنا بنلتقط **`(TelegramError, asyncio.TimeoutError)` بس**، و**ما بنلتقطش
    `asyncio.CancelledError`** (BaseException) ⇒ الإلغاء ينتشر زي ما هو. بنسجّل نوع الخطأ
    بس (من غير نصه، ممكن يحتوي أسرار).

    الاصطلاح (قرار المالك B): بلا نص ⇒ `q.answer()` بلا وسائط زائدة؛ بنص ⇒ تمرير **موضعي**؛
    `show_alert` بيتمرّر **بس** لما يكون مطلوبًا فعلاً (True) عشان ما نمرّرش وسائط مفتاحية
    غير مستخدمة للمستدعيات/الدوبلز.
    """
    try:
        if text is None:
            await q.answer()
        elif show_alert:
            await q.answer(text, show_alert=True)
        else:
            await q.answer(text)
    except (TelegramError, asyncio.TimeoutError) as exc:
        log.warning("تعذّر الرد على الكولباك (%s)", type(exc).__name__)


async def _safe_edit_noop(query, text: str, **kwargs) -> bool:
    """تعديل رسالة كولباك بأمان للمواقع الخمسة في OHB2-WP-02 (NEW-DEF-01).

    فشل التعديل **الحميد/العابر** (`BadRequest: Message is not modified`، رسالة محذوفة،
    `TimedOut`) بيتعالج كـ no-op غير حاجب ⇒ **مايتحوّلش** لـ `FAILED_PERMANENT`/`FAILED_TRANSIENT`
    ولا يوقف الإقرار. بيلتقط **`(TelegramError, asyncio.TimeoutError)` بس** — **مايلتقطش**
    `asyncio.CancelledError` (ينتشر)، و**مابيخفيش** أخطاء البرمجة/القاعدة غير المتوقّعة (بتنتشر).
    بيسجّل نوع الخطأ بس (من غير نصه/أسرار). بيرجّع True لو اتعدّلت، وFalse لو فشل حميد.

    منفصل عن `_safe_edit` **عمدًا** (قرار المالك A): `_safe_edit` بيعيد رفع أي خطأ مش
    «not modified» (سلوك fail-closed مثبَّت بمُستدعِيه الآخرين) — ما بنغيّرهوش.
    """
    try:
        async with _query_edit_lock(query):
            await query.edit_message_text(text, **kwargs)
        return True
    except (TelegramError, asyncio.TimeoutError) as exc:
        log.warning("تعذّر تعديل رسالة الكولباك (%s)", type(exc).__name__)
        return False


async def _safe_edit(query, text: str, **kwargs) -> bool:
    """يرجّع True لو اتعدّلت الرسالة، وFalse لو مفيش تغيير (زر تحديث)."""
    try:
        async with _query_edit_lock(query):
            await query.edit_message_text(text, **kwargs)
        return True
    except Exception as exc:  # noqa: BLE001
        if "not modified" not in str(exc).lower():
            raise
        return False


async def _edit_or_send(
    query, text: str, chat_id: int, bot, *, return_message: bool = False,
    html_ready: bool = False, **kwargs
):
    """يعدّل الرسالة الحالية؛ ولو طويلة عليها يبعتها مقسّمة من جديد.

    بيرجّع True لو اتعرض العرض فعلاً (اتعدّلت الرسالة أو اتبعتت من جديد)، وFalse لو
    فشل العرض. مع `return_message=True` بيرجّع `(displayed, actual_message_or_None)`
    عشان الـ target يسجّل الرسالة الفعلية، لا رسالة الكولباك القديمة، في مسار الطول.
    """
    try:
        async with _query_edit_lock(query):
            await query.edit_message_text(
                text if html_ready else escape_html(text), parse_mode=ParseMode.HTML, **kwargs
            )
        return (True, getattr(query, "message", None)) if return_message else True
    except Exception as exc:  # noqa: BLE001
        message = str(exc).lower()
        if "not modified" in message:
            return (True, getattr(query, "message", None)) if return_message else True
        if "too long" in message:
            try:
                sent = await send_long(chat_id, text, bot)
                return (True, sent) if return_message else True
            except Exception as send_exc:  # noqa: BLE001 — فشل الإرسال البديل = فشل عرض
                log.warning("فشل إرسال العرض البديل (%s)", type(send_exc).__name__)
                return (False, None) if return_message else False
        log.warning("فشل عرض الشات (%s)", type(exc).__name__)
        return (False, None) if return_message else False


async def _display_conversation_view(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
    text: str,
    *,
    q=None,
    reply_markup=None,
    return_message: bool = False,
    html_ready: bool = False,
):
    """يعرض عرض الشات في مسار الكولباك (تعديل) أو مسار الأمر (رسالة جديدة).

    `return_message=True` بيرجّع `(displayed, message_or_None)` بدل bool، عشان مسار
    الفتح يسجّل معرّف الرسالة للتحديث التلقائي مع الحفاظ على دلالة نجاح العرض حتى لو
    الإرسال البديل الطويل ما رجّعش كائن رسالة.
    """
    if q is not None:
        displayed, message = await _edit_or_send(
            q, text, q.message.chat_id, context.bot,
            return_message=True, reply_markup=reply_markup, html_ready=html_ready,
        )
        if not return_message:
            return displayed
        return displayed, (message if displayed else None)
    try:
        message = await update.message.reply_text(
            text if html_ready else escape_html(text),
            parse_mode=ParseMode.HTML, reply_markup=reply_markup
        )
        return (True, message) if return_message else True
    except Exception as exc:  # noqa: BLE001 — فشل العرض يُبلَّغ، لا يُخفى
        if "too long" in str(exc).lower():
            try:
                sent = await send_long(update.effective_chat.id, text, context.bot)
                return (True, sent) if return_message else True
            except Exception as send_exc:  # noqa: BLE001 — فشل الإرسال البديل = فشل عرض
                log.warning("فشل إرسال العرض البديل (%s)", type(send_exc).__name__)
                return (False, None) if return_message else False
        log.warning("فشل عرض الشات (%s)", type(exc).__name__)
        return (False, None) if return_message else False


async def _safe_send_html(bot, chat_id: int, text: str) -> bool:
    """يرسل نصًّا (يُهرَّب) عبر `send_message` **بأمان**: يرجّع True لو اتبعت، False لو فشل التسليم.

    OHB2-WP-03 (NEW-DEF-04): المسارات اللي كانت بتستدعي `context.bot.send_message`
    الخام (رد/رفض/عرض) لازم ما تسيبش فشل تيليجرام يرمي استثناء غير مُلتقَط ⇒
    `FAILED_PERMANENT` (DEF-002) وتعليق الاستطلاع. هنا بنلتقط **`(TelegramError,
    asyncio.TimeoutError)` بس** — **ما بنلتقطش `asyncio.CancelledError`** (ينتشر) ولا
    أخطاء البرمجة/القاعدة غير المتوقّعة (بتنتشر). بنسجّل نوع الخطأ بس (بلا نص، ممكن أسرار).
    اللي بينده لازم ياخد باله من القيمة الراجعة ويسجّل فشل العرض (`mark_display_failed`).
    """
    try:
        await bot.send_message(chat_id, escape_html(text), parse_mode=ParseMode.HTML)
        return True
    except (TelegramError, asyncio.TimeoutError) as exc:
        log.warning("تعذّر إرسال رسالة تيليجرام (%s)", type(exc).__name__)
        return False


async def _delete_chat_status_message(bot, status_message) -> None:
    """يمسح رسالة حالة `/chat` المؤقتة (best-effort) من غير ما يخفي أي نتيجة.

    يلتقط `(TelegramError, asyncio.TimeoutError)` بس — زي نمط `_safe_send_html`:
    الإلغاء (`CancelledError`) وأخطاء البرمجة بينتشروا، والفشل هنا حميد دايمًا
    (الرسالة مجرد مؤشر معالجة مؤقت، والنتيجة النهائية اتعرضت/هتتعرض بمسارها الأصلي).
    بيسجّل نوع الخطأ بس (من غير نصه، ممكن يحتوي أسرار).
    """
    if status_message is None:
        return
    chat_id = getattr(status_message, "chat_id", None)
    message_id = getattr(status_message, "message_id", None)
    if chat_id is None or message_id is None:
        return
    delete_message = getattr(bot, "delete_message", None)
    if delete_message is None:
        return
    try:
        await delete_message(chat_id, message_id)
    except (TelegramError, asyncio.TimeoutError) as exc:
        log.warning("تعذّر مسح رسالة حالة /chat (%s)", type(exc).__name__)


async def _try_edit_chat_status_message(status_message, text: str) -> bool:
    """يعدّل رسالة حالة `/chat` لنص نهائي (رفض/خطأ). False يعني: كمّل بالمسار الأصلي.

    `False` عند غياب `edit_text` (دوبلز قديمة) أو أي فشل تيليجرام حميد — المستدعي
    يرجع لعرض رسالة جديدة ثم يمسح الحالة. الإلغاء ما بيتبلعش.
    """
    edit_text = getattr(status_message, "edit_text", None)
    if edit_text is None:
        return False
    try:
        await edit_text(escape_html(text), parse_mode=ParseMode.HTML)
        return True
    except (TelegramError, asyncio.TimeoutError) as exc:
        log.warning("تعذّر تعديل رسالة حالة /chat (%s)", type(exc).__name__)
        return False


def _file_cache(context: ContextTypes.DEFAULT_TYPE) -> FileCache:
    """ذاكرة الملفات المؤقتة المحدودة (LRU) من bot_data (بتتعمل مرة واحدة)."""
    return context.bot_data.setdefault("file_cache", FileCache())


def _identity_cache(context: ContextTypes.DEFAULT_TYPE):
    """كاش هوية المالك المشترك على مستوى البوت (OHB2-09-A2-04).

    مربوط بالعميل المشترك الواحد (`bot_data["client"]`) عشان `/users/me` يتنادى مرة
    واحدة عبر كل مسارات الشات في البوت. الكاش مقيّد بالعميل: لو العميل اتغيّر (بناء
    جديد) بنعمل كاش جديد، فما يتسرّبش بين اعتمادين/جلسات.
    """
    from .files import IdentityCache

    client = context.bot_data["client"]
    entry = context.bot_data.get("identity_cache")
    if entry is not None and entry[0] is client:
        return entry[1]
    cache = IdentityCache(client)
    context.bot_data["identity_cache"] = (client, cache)
    return cache


def _files_service(context: ContextTypes.DEFAULT_TYPE) -> FileService:
    """`FileService` فوق نفس العميل المشترك وكاش الهوية المشترك (مفيش عميل تاني).

    F-1: بنمرّر قاعدة بيانات البوت كمان عشان `FileService.authorize` يفرض شاهد الحذف
    قبل أي قراءة ملفات (نفس الحماية اللي بيمرّ بيها مسار البوت).
    """
    return FileService(
        context.bot_data["client"],
        identity=_identity_cache(context),
        db=context.bot_data.get("db"),
    )


def _browser_cache(context: ContextTypes.DEFAULT_TYPE):
    """ذاكرة لقطات متصفح الملفات (LRU + TTL + رموز قصيرة) — كائن واحد لكل بوت."""
    from .file_browser import BrowserCache

    return context.bot_data.setdefault("file_browser_cache", BrowserCache())


def _files_open_cb(context: ContextTypes.DEFAULT_TYPE, conversation_id: str) -> str:
    """callback قصير لزر «الملفات» — رمز ثابت بدل معرّف الشات الطويل (DEF-010)."""
    return f"fbo:{_browser_cache(context).token_for(conversation_id)}"


def _ref_issuer(
    context: ContextTypes.DEFAULT_TYPE, conversation_id: str, telegram_id: int
) -> Callable[[str], str]:
    """Return a keyboard ref issuer bound to the live DB and the actual Telegram owner."""
    db = context.bot_data["db"]

    def issue(scope: str) -> str:
        return db.issue_callback_ref(conversation_id, telegram_id, scope)

    return issue


class _IssuedRefs:
    """مراجع callback صادرة لعملية تسليم **واحدة**، مع سحب مُقيَّد (N-05 / R-02).

    بيجمع `(scope, token)` وقت الإصدار، و`retract()` بيمسح **الصفوف دي بس** وبشرط
    إنها لسه غير مستهلكة. الحذف مشروط في القاعدة بـ(token, owner, conversation,
    scope, consumed_at IS NULL) عبر `Database.discard_callback_ref` — فمستحيل يمس
    مرجعًا بتاع عملية تانية (تسليم سابق، محادثة تانية، نطاق تاني) أو مرجعًا اتحلّ
    لمستخدم. اللي بيفرّق «مرجع العملية دي» عن «مرجع تسليم سابق» هو قائمة `issued`
    نفسها؛ مفيش عمود في المخطط بيميّزهم.

    **إمتى بيتسحب (مسارات الـhandlers):** `retract()` بيتنادى من `_issued_refs` لما
    كتلة **بناء** اللوحة ترمي — وده دايمًا **قبل** أي `await` لتيليجرام، فالتسليم
    مستحيل يكون حصل. أي فشل بعد ما نداء العرض/التعديل يتعمله `await` — **بما فيه
    رفض صريح من تيليجرام** — بيتعامل هنا على إنه غامض/عابر، والمراجع بتفضل لحد
    الـTTL. (تصنيف `_is_transient_operational_error` الموجود في الملف ده بيخصّ إعادة
    محاولة دفعات الـoutbox — OHB2-WP-04 — ومش مستخدم هنا ولا بيوصل لـ`retract()`.)

    **مش نفس عقد `bot.refresh._retract_undelivered_refs` بالظبط:** الدالة دي بتسحب
    كمان **بعد** الـ`await` لما `_edit` تصنّف رد تيليجرام كرفض صريح — `oversized`،
    `permanent`، أو `RetryAfter` (429 مصحوب بـ`parameters.retry_after`) — لأن الرد
    الصريح معناه إن التعديل **مااتطبّقش**. مسارات الـhandlers ماعندهاش الوصل ده
    (الـ`retract()` مش موصول بأي تصنيف لاستثناءات التسليم)، فبتفضل على السياسة
    الأكثر تحفّظًا: سحب قبل الـ`await` بس، وإبقاء بعدها.

    في الحالتين ده **مش** تسليم «مرة واحدة بالظبط»: مرجع اتسلم فعلًا بيفضل صالح لحد
    ما يستهلك أو تنتهي مدة الـTTL.
    """

    def __init__(self, context: ContextTypes.DEFAULT_TYPE, conversation_id: str, telegram_id: int):
        self._db = context.bot_data["db"]
        self._conversation_id = conversation_id
        self._telegram_id = telegram_id
        self.issued: list[IssuedRef] = []

    def issue(self, scope: str) -> str:
        token = self._db.issue_callback_ref(
            self._conversation_id, self._telegram_id, scope
        )
        self.issued.append((scope, token))
        return token

    def retract(self) -> int:
        removed = 0
        for scope, token in self.issued:
            try:
                if self._db.discard_callback_ref(
                    token,
                    telegram_id=self._telegram_id,
                    conversation_id=self._conversation_id,
                    action_scope=scope,
                ):
                    removed += 1
            except Exception as exc:  # noqa: BLE001 — تنظيف ما يحجبش سبب الفشل الأصلي
                log.warning(
                    "تعذّر سحب مرجع callback غير مُسلَّم (%s)", type(exc).__name__
                )
        return removed


@contextmanager
def _issued_refs(
    context: ContextTypes.DEFAULT_TYPE, conversation_id: str, telegram_id: int
):
    """يسحب المراجع الصادرة لو الكتلة رمَت **قبل** أي `await` لتيليجرام.

    الاستخدام: لفّ بناء اللوحة (وباقي العمل المحلي) فقط، واقفل الكتلة **قبل**
    استدعاء العرض/التعديل. أي استثناء جوه الكتلة (بما فيه `CancelledError`) معناه إن
    التسليم ما حصلش ⇒ سحب. أي فشل بعد الكتلة غامض ⇒ إبقاء.
    """
    batch = _IssuedRefs(context, conversation_id, telegram_id)
    try:
        yield batch
    except BaseException:
        batch.retract()
        raise


def _callback_token(data: object, scope: str) -> str | None:
    prefix = f"{scope}:"
    if not isinstance(data, str) or not data.startswith(prefix):
        return None
    token = data[len(prefix):]
    return token or None


async def _consume_ref(
    update: Update, context: ContextTypes.DEFAULT_TYPE, scope: str
) -> dict | None:
    """Resolve and consume a callback reference before authorization (§6.2).

    Returns the bound row on success. Every other outcome returns None after showing
    the established denial/stale message and recording the durable outcome.
    """
    q = update.callback_query
    token = _callback_token(getattr(q, "data", None), scope)
    if token is None:
        await _safe_edit(q, _STATUS_REF_EXPIRED)
        mark_explicitly_ignored(update, context)
        return None
    db = context.bot_data["db"]
    db._conn.execute("BEGIN IMMEDIATE")
    try:
        row, result = db.consume_callback_ref_nocommit(
            token,
            telegram_id=update.effective_user.id,
            action_scope=scope,
            now=time.time(),
        )
        db._conn.commit()
    except BaseException:
        db._conn.rollback()
        raise
    if result == callback_refs.OK:
        return row
    if result in (callback_refs.OWNER, callback_refs.SCOPE):
        await _safe_edit(q, _STATUS_REF_DENIED)
        _authorization_ignored(update, context)
        return None
    await _safe_edit(q, _STATUS_REF_EXPIRED)
    mark_explicitly_ignored(update, context)
    return None


def _conversation_actions_or_files(
    context: ContextTypes.DEFAULT_TYPE,
    conversation_id: str,
    *,
    files_cb: str,
    telegram_id: int,
    **kwargs,
):
    """لوحة الشات الكاملة، أو لوحة ملفات مختصرة لو معرّف الشات الطويل كسر حد 64 بايت.

    ده مسار احتياطي لمتصفح الملفات فقط (DEF-010)؛ مسارات الشات التانية مااتغيّرتش.

    OHB2-F05: `kb.conversation_actions` بقت بترجّع `long_id_fallback_menu` بدل ما ترفع
    `ValueError`، فلازم نفحص الحدّ هنا عشان مسار متصفح الملفات يفضل يحتفظ بزر `fbo:<token>`
    (الـtoken قصير) بدل ما يتحوّل للوحة العامّة اللي بتفقد زر الملفات.
    """
    if not kb.conversation_callbacks_fit(conversation_id):
        return kb.files_only_menu(files_cb)
    try:
        # R-02: أي فشل في البناء قبل التسليم ⇒ سحب المراجع الصادرة (مفيش await هنا).
        with _issued_refs(context, conversation_id, telegram_id) as refs:
            return kb.conversation_actions(
                conversation_id,
                files_cb=files_cb,
                refs=refs.issue,
                **kwargs,
            )
    except ValueError:
        return kb.files_only_menu(files_cb)


def _is_expected_upstream_rejection(exc: ApiError | None) -> bool:
    """OHB2-SW-07: هل `UPSTREAM_ERROR` ده **رفض 4xx متوقّع** (لا ينتشر)؟

    `authorize_conversation_detailed` بترجّع `UPSTREAM_ERROR` عند أي `ApiError` من
    `get_conversations` أو `/users/me`. لازم نفرّق:

    - **4xx متوقّع** (401/403/404/409/410/422): نتيجة مستخدم متوقّعة (مفتاح غلط/غير
      مصرّح/مورد مش موجود) ⇒ **رجوع عادي** بعد الرسالة. ده يحفظ تمييز 403/404 ويمنع
      تحويل الرفض المصرّح لفشل عابر.
    - **5xx / 429 / بلا `status_code`** (مهلة/انقطاع): فشل تشغيلي ⇒ **ينتشر**.

    لما مفيش استثناء أصلي (مسار الرفض المشتقّ زي `DELETED`) ⇒ رفض متوقّع (مفيش رفع).
    """
    return exc is None or outbox.is_permanent(exc)


async def _authorized_conversation_status(
    client, context: ContextTypes.DEFAULT_TYPE, conversation_id: str, *, allow_deleted: bool = False
):
    """زي `_authorized_conversation` لكن بترجّع **الحالة والاستثناء الأصلي**:
    `(conv | None, status, message, exc | None)`.

    OHB2-SW-07: المسارات المعنية بانتشار الفشل التشغيلي (فتح/رد كامل/ملف نص) محتاجة تفرّق
    بين `UPSTREAM_ERROR` **التشغيلي** (5xx/429/بلا كود ⇒ ينتشر بعد العرض) و`UPSTREAM_ERROR`
    **المتوقّع** (4xx: 401/403/404 ⇒ رجوع عادي)، والرفض المشتقّ (`NOT_FOUND`/`DELETED`/
    `UNAUTHORIZED` ⇒ رجوع عادي). `_authorized_conversation` (الغلاف) بتفضل ترجّع
    `(conv, message)` زي ما هي عشان باقي المستدعين مايتغيّروش.
    """
    conv, status, error, exc = await authorize_conversation_detailed(
        client, _identity_cache(context), conversation_id, context.bot_data.get("db"),
        allow_deleted=allow_deleted,
    )
    if conv is not None:
        return conv, FileStatus.OK, None, None
    if status is FileStatus.UPSTREAM_ERROR:
        # رسالة الخطأ المتنقّحة لو موجودة (مسار `get_conversations`)، وإلا الرسالة
        # الافتراضية (مسار الهوية `/users/me` اللي بيرجّع None). في الحالتين الاستثناء
        # الأصلي بيتنقل عشان التصنيف 4xx/تشغيلي (OHB2-SW-07).
        message = error or CONVERSATION_ERRORS[FileStatus.UPSTREAM_ERROR][2]
        return None, status, message, exc
    _code, _http, message = CONVERSATION_ERRORS.get(
        status, ("upstream_error", 502, "تعذّر الوصول للشات دلوقتي، جرّب تاني.")
    )
    return None, status, message, None


# OHB2-F06/D4 — DEPRECATED / TEST-ONLY: مش نقطة دخول وقت تشغيل.
# كل معالجات الإنتاج بتنادي `_authorized_conversation_status` (اللي بترجّع الحالة
# والاستثناء الأصلي)، مش الغلاف ده. الغلاف فاضل عشان التوافق مع الاختبارات والتوثيق
# اللي بيشاور على العقد ده. **مايتحذفش** ومينفعش يتغيّر توقيعه بلا قرار مالك جديد.
async def _authorized_conversation(
    client, context: ContextTypes.DEFAULT_TYPE, conversation_id: str, *, allow_deleted: bool = False
):
    """يفوّض شات عبر **نفس** تنفيذ `FileService` (ملكية/معرّف/فشل مغلق).

    يرجّع `(conv | None, message)`؛ لو `conv` فاضي فـ `message` رسالة عربي آمنة. عند
    فشل upstream (429/503/مهلة/انقطاع) بنعرض رسالة الخطأ المتنقّحة (زي مسار البوت
    القديم)، ولسه **مفيش أي جلب بيانات محمية** غير الميتاداتا المتفوَّض عليها.

    F-1: بنمرّر قاعدة بيانات البوت (`bot_data["db"]`) عشان فرض شاهد الحذف يحصل **قبل**
    أي نداء بعيد — أي مسار بيمرّ من هنا (فتح/حالة/رد/ملفات/حذف)
    يرفض الشات المتشاهد برسالة «مش موجود» من غير أي كشف. `allow_deleted=True` استثناء
    مقصود لمسار الحذف بس.
    """
    conv, _status, message, _exc = await _authorized_conversation_status(
        client, context, conversation_id, allow_deleted=allow_deleted
    )
    return conv, message


async def _invalidate_refresh_target(update: Update, context: ContextTypes.DEFAULT_TYPE) -> bool:
    """Stop tracking a conversation view before its message is reused.

    Every handler that edits/replaces the callback message with another screen must
    call this first. The refresh worker then cannot edit that message after the
    navigation, and a later prompt cannot reactivate the superseded target.
    """
    q = getattr(update, "callback_query", None)
    message = getattr(q, "message", None) if q is not None else None
    user = getattr(update, "effective_user", None)
    if message is not None:
        list_service = context.bot_data.get("list_status_service")
        if list_service is not None:
            list_service.invalidate_message(
                chat_id=getattr(message, "chat_id", None),
                message_id=getattr(message, "message_id", None),
            )
    service = context.bot_data.get("refresh_service")
    if service is None or message is None or user is None:
        return True
    async with get_message_edit_coordinator().lock(
        getattr(message, "chat_id", None), getattr(message, "message_id", None)
    ):
        await service.supersede_message_with_retry(
            telegram_id=getattr(user, "id", None),
            chat_id=getattr(message, "chat_id", None),
            message_id=getattr(message, "message_id", None),
        )
    return True


def _conversation_preview_fingerprint(
    text: str,
    conversation_id: str,
    *,
    has_reply: bool,
    reply_cut: bool,
    files_cb: str,
) -> str:
    """بصمة الشاشة الثابتة: النص + شكل اللوحة لو السعة كانت متاحة بالكامل.

    بتُحسب من لوحة معاينة (`kb.preview_ref`) بدون أي كتابة في قاعدة البيانات، عشان
    تسجيل الفتح ما يعتمدش على أزرار نجحت أو فشلت في الحصول على مرجع (M-01).
    """
    preview = kb.conversation_actions(
        conversation_id,
        has_reply=has_reply,
        reply_cut=reply_cut,
        files_cb=files_cb,
        refs=kb.preview_ref,
    )
    return view_fingerprint(text, preview)


# OHB2-CHAT-NEW-PROMPT-ASYNC-OLD-REPLY-CLEANUP: حذف غير حاجب للرد القديم عند
# قبول برومبت جديد. السجلات في الذاكرة (bot_data) على نمط list_cache/repo_nav:
# آخر رسالة عرض لكل (شات، محادثة) ورسايل «عرض كامل» المرسلة. عند قبول البرومبت
# بتتلقط المعرفات الحالية وتتجدول مهمة حذف best-effort — مسار الإرسال نفسه
# لا عمل DB/شبكة إضافيًا ولا انتظارًا أبدًا.
_DASHBOARD_MESSAGE_IDS_KEY = "dashboard_message_ids"
_FULL_REPLY_MESSAGE_IDS_KEY = "full_reply_message_ids"
_OLD_REPLY_CLEANUP_TASKS_KEY = "old_reply_cleanup_tasks"
_OLD_REPLY_DELETE_TIMEOUT_SECONDS = 15.0


def _valid_telegram_message_id(value) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and value > 0


def _dashboard_message_registry(context) -> dict:
    return context.bot_data.setdefault(_DASHBOARD_MESSAGE_IDS_KEY, {})


def _full_reply_message_registry(context) -> dict:
    return context.bot_data.setdefault(_FULL_REPLY_MESSAGE_IDS_KEY, {})


async def _delete_old_reply_messages(bot, context, chat_id, conversation_id, message_ids) -> None:
    """حذف best-effort لرسايل الرد القديم — لا ترفع أبدًا (إلا الإلغاء نفسه).

    كل معرف بيمر بحارسين قبل الحذف: لو بقى هو رسالة العرض الحالية لنفس
    (الشات، المحادثة) — اتعدّل مكانه بمحتوى جديد — أو بقى رسالة التحكم الحية
    ⇒ يُتخطى. أي فشل تيليجرام (محذوفة أصلًا/ممنوع/عابر/مهلة) بيتلوج وبيكمل
    للي بعده؛ الفشل هنا لا يمسّ أي برومبت جديد.
    """
    for message_id in message_ids:
        try:
            if (
                _dashboard_message_registry(context).get((chat_id, conversation_id))
                == message_id
            ):
                continue
            db = context.bot_data.get("db")
            if db is not None:
                active = db.get_active_control_message(chat_id)
                if active and active.get("message_id") == message_id:
                    continue
            await asyncio.wait_for(
                bot.delete_message(chat_id, message_id),
                timeout=_OLD_REPLY_DELETE_TIMEOUT_SECONDS,
            )
        except asyncio.CancelledError:
            raise
        except Exception as exc:  # noqa: BLE001 — best-effort: أي فشل حذف ما يوقفش الباقي
            log.warning(
                "تعذّر حذف رسالة رد قديم %s في الشات %s (%s)",
                message_id, chat_id, type(exc).__name__,
            )


def _schedule_old_reply_cleanup(context, chat_id, conversation_id, *, exclude_ids=()) -> None:
    """يلتقط معرفات الرد القديم الحالية ويجدول حذفها بلا انتظار — ولا يرفع أبدًا.

    اللقطة لحظية عند قبول البرومبت: أي رسالة تُنشأ بعدها (برومبت جديد/حالة/
    تحكم جديد) ليست في القائمة أصلًا، والاستبعادات الصريحة طبقة إضافية. فشل
    الجدولة نفسه بيتلوج وبيعدي — الإرسال يكمل طبيعي في كل الأحوال.
    """
    try:
        targets: list[int] = []
        dashboard_id = _dashboard_message_registry(context).pop(
            (chat_id, conversation_id), None
        )
        if _valid_telegram_message_id(dashboard_id):
            targets.append(dashboard_id)
        full_ids = _full_reply_message_registry(context).pop(
            (chat_id, conversation_id), None
        )
        if full_ids:
            targets.extend(i for i in full_ids if _valid_telegram_message_id(i))
        excluded = {i for i in exclude_ids if _valid_telegram_message_id(i)}
        targets = [i for i in dict.fromkeys(targets) if i not in excluded]
        if not targets:
            return
        task = asyncio.create_task(
            _delete_old_reply_messages(
                context.bot, context, chat_id, conversation_id, tuple(targets)
            )
        )
        tasks = context.bot_data.setdefault(_OLD_REPLY_CLEANUP_TASKS_KEY, set())
        tasks.add(task)

        def _finished(done_task, _tasks=tasks) -> None:
            _tasks.discard(done_task)
            if not done_task.cancelled():
                exc = done_task.exception()
                if exc is not None:  # احتياطي دفاعي: جسم المهمة يبلع كل شيء أصلًا
                    log.warning(
                        "مهمة تنظيف الرد القديم انتهت بخطأ (%s)", type(exc).__name__
                    )

        task.add_done_callback(_finished)
    except Exception as exc:  # noqa: BLE001 — الجدولة ما توقفش الإرسال أبدًا
        log.warning("تعذّرت جدولة تنظيف الرد القديم (%s)", type(exc).__name__)


def _register_conversation_view(
    context,
    *,
    telegram_id: int,
    conversation_id: str,
    message,
    text: str,
    markup,
    conv: dict,
    fingerprint: str | None = None,
) -> None:
    """يسجّل رسالة العرض الحالية للتحديث التلقائي (لو الخدمة مربوطة).

    فشل التسجيل لا يغيّر نجاح الفتح: العرض اتّم بالفعل، والتحديث التلقائي ميزة
    مساعدة مش شرط للفتح. مفيش أي تغيير لـ `last_accessed` هنا.
    """
    chat_id = getattr(message, "chat_id", None)
    message_id = getattr(message, "message_id", None)
    # OHB2-CHAT-NEW-PROMPT-ASYNC-OLD-REPLY-CLEANUP: سجل خفيف في الذاكرة لآخر
    # رسالة عرض لكل (شات، محادثة) — يُلتقط عند قبول برومبت جديد لجدولة حذف
    # الرد القديم بلا أي عمل DB/شبكة على مسار الإرسال. مستقل عن refresh_service:
    # الرسالة موجودة في تيليجرام سواء التحديث التلقائي مربوط ولا لا.
    # chat_id ممكن يبقى سالبًا في مجموعات تيليجرام (-100…) ⇒ الصلاحية هنا
    # "عدد حقيقي غير صفري" لا "موجب"؛ معرف الرسالة نفسه موجب دائمًا.
    if (
        isinstance(chat_id, int) and not isinstance(chat_id, bool) and chat_id != 0
        and _valid_telegram_message_id(message_id)
    ):
        _dashboard_message_registry(context)[(chat_id, conversation_id)] = message_id
    service = context.bot_data.get("refresh_service")
    if service is None or message is None:
        return
    service.record_view(
        telegram_id=telegram_id,
        conversation_id=conversation_id,
        chat_id=chat_id,
        message_id=message_id,
        text=text,
        markup=markup,
        terminal=is_terminal(get_status(conv)),
        fingerprint=fingerprint,
    )


def _store_exchange(context, conversation_id, user_text, reply):
    """يخزّن آخر تبادل (برومت مستخدم + رد agent) لكاش قصير، ويحافظ على الحد الأقصى."""
    cache = context.bot_data.setdefault("exchange_cache", {})
    cache[conversation_id] = (time.monotonic(), user_text, reply)
    while len(cache) > EXCHANGE_CACHE_MAX:
        cache.pop(next(iter(cache)))  # الأقدم أولاً (ترتيب الإدخال)


async def _get_exchange(context, conversation_id):
    """آخر تبادل من الكاش لو لسه طازة، وإلا من الـ API (وبيخزّنه).

    الكاش بيخدم زر full بس — فتح الشات (open) بيقرا طازة دايماً.
    """
    cache = context.bot_data.setdefault("exchange_cache", {})
    hit = cache.get(conversation_id)
    if hit and time.monotonic() - hit[0] < EXCHANGE_TTL:
        return hit[1], hit[2]
    user_text, reply = await context.bot_data["client"].get_last_exchange(conversation_id)
    _store_exchange(context, conversation_id, user_text, reply)
    return user_text, reply


async def _guard(update: Update, context: ContextTypes.DEFAULT_TYPE) -> bool:
    cfg = context.bot_data["config"]
    if not _allowed(update, cfg):
        chat = getattr(update, "effective_chat", None)
        log.info(
            "تجاهل تحديث غير مسموح (مستخدم=%s، نوع الشات=%s)",
            update.effective_user and update.effective_user.id,
            getattr(chat, "type", None),
        )
        # OHB2-MANUAL-POLLING-HANDLER-OUTCOME: رفض تفويض مقصود ⇒ نتيجة صريحة
        # `explicitly_ignored` (مفيش إعادة معالجة لاحقة). سلوك التفويض ما بيتغيّرش.
        _authorization_ignored(update, context)
        return False
    return True


# OHB2-DUPLICATE-TELEGRAM-PROMPT-DISPATCH: سقف نافذة الاحتفاظ بمعرّفات التحديثات المعالَجة.
# ضخم عمدًا (مش «آخر N ثانية» زمني) عشان منعرّضش إعادة تسليم قديمة لمعالجة تانية، وفي
# نفس الوقت السجل مايكبرش بلا حدود (تقليم دوري عند الإقلاع بس — مفيش جدولة جديدة).
PROCESSED_UPDATES_KEEP = 50_000

# OHB2-TRANSIENT-DB-FAILURE: ميزانية إعادة محاولة **محدودة** لفشل SQLite **عابر** بس
# (busy/locked)، عند فحص حاجز التحديث. الميزانية صغيرة عمدًا: الحاجز مسار ساخن (كل تحديث)،
# والانتظار بيأخّر كل التحديثات التانية (المعالجة تسلسلية). `busy_timeout=5000` في القاعدة
# بيغطّي معظم حالات القفل، فالمحاولات دي احتياطية لحالات نادرة. مجموع الانتظار ≈ 0.25+0.5+1
# = 1.75 ثانية كحد أقصى، وبعدها **فشل مقفول** (زي السلوك الأصلي). ملاحظة: في وضع WAL القراءة
# مش بتتحاصر بالكتّاب، فالفشل العابر الحقيقي ضيّق جدًا؛ الفشل الدائم (قاعدة تالفة/مقفولة) **مش**
# هيتعاد، فبيرجع فشل مقفول فورًا.
# OHB2-SW03: `_DEDUPE_RETRY_DELAYS` و`_is_transient_sqlite_error` بقت مستوردة من `bot/db.py`
# (سياسة واحدة في `bot/db.py`). التصدير باسم الوحدة دي محفوظ للتوافق الخلفي.


async def _check_update_processed_with_retry(db, update_id: int) -> bool:
    """يفحص «معالَج» مع إعادة محاولة **محدودة** للفشل العابر بس.

    ده **مش** ضمان no-loss: بعد استنفاد الميزانية (أو عند فشل دائم) بنرفع الاستثناء عشان
    المتصل يفشل **مقفول** (نفس السلوك الأصلي). القيمة المضافة: نافذة فشل عابر ضيّقة جدًا
    بتتغطّى بمحاولات قصيرة بدل ما تتسبّب في إسقاط تحديث فورًا.
    """
    delay = 0.0
    attempt = 0
    while True:
        try:
            return db.update_is_processed(update_id)
        except Exception as exc:  # noqa: BLE001 — التصنيف بيقرّر: عابر يُعاد، دائم يُرفع
            if not _is_transient_sqlite_error(exc) or attempt >= len(_DEDUPE_RETRY_DELAYS):
                raise
            delay = _DEDUPE_RETRY_DELAYS[attempt]
            attempt += 1
            log.warning(
                "حاجز التحديث (%s): فشل SQLite عابر (%s) — إعادة محاولة %d/%d بعد %.2fث",
                update_id, type(exc).__name__, attempt, len(_DEDUPE_RETRY_DELAYS), delay,
            )
            await asyncio.sleep(delay)


async def _is_deleted_with_retry(db, conversation_id: str) -> bool:
    """يقرأ شاهد الحذف مع إعادة محاولة **محدودة** للفشل العابر بس (SW-01).

    نفس سياسة `_check_update_processed_with_retry`: الفشل العابر (SQLite BUSY/LOCKED)
    بيتغطّى بمحاولات قصيرة (`_DEDUPE_RETRY_DELAYS`)، وبعد استنفاد الميزانية (أو عند فشل
    دائم) **بنرفع الاستثناء الأصلي**. ممنوع نرجّع `False` عند الفشل (ده كان بيحوّل الفشل
    إلى «متشاهد» ويولّد رسالة حذف كاذبة)؛ وممنوع نرجّع `True` كمان. القراءة الناجحة بس هي
    اللي بتحدّد «متشاهد» من «مش متشاهد».
    """
    delay = 0.0
    attempt = 0
    while True:
        try:
            return db.is_deleted(conversation_id)
        except Exception as exc:  # noqa: BLE001 — التصنيف بيقرّر: عابر يُعاد، دائم يُرفع
            if not _is_transient_sqlite_error(exc) or attempt >= len(_DEDUPE_RETRY_DELAYS):
                raise
            delay = _DEDUPE_RETRY_DELAYS[attempt]
            attempt += 1
            log.warning(
                "فحص شاهد الحذف (%s): فشل SQLite عابر (%s) — إعادة محاولة %d/%d بعد %.2fث",
                conversation_id, type(exc).__name__, attempt, len(_DEDUPE_RETRY_DELAYS), delay,
            )
            await asyncio.sleep(delay)


def _is_operational_api_failure(exc: ApiError) -> bool:
    """OHB2-SW-07: هل الـ `ApiError` فشل upstream **حقيقي** لازم ينتشر بعد عرضه؟

    التصنيف (مصدر واحد: `outbox.is_permanent` — نفس عقد صندوق الصادر، بلا تكرار):

    - **4xx متوقّع** (404 مش موجود / 403 ممنوع / 410 اتمسح / 409 تعارض / 422 طلب غلط):
      نتيجة **مستخدم متوقّعة** ⇒ مفيش رفع (ترجع عاديًّا بعد الرسالة). ده اللي يحفظ
      تمييز 403/404/410 وما يحوّلش الرفض المصرّح أو المورد المحذوف لفشل عابر.
    - **5xx** (500/502/503/504): عطل خدمة upstream ⇒ **فشل تشغيلي** ⇒ ينتشر.
    - **429**: rate limit ⇒ **عابر** (`is_permanent` بيستثنيه) ⇒ ينتشر.
    - **بلا `status_code`** (مهلة/انقطاع اتصال/نتيجة غامضة): عابر ⇒ ينتشر.

    كده الفشل التشغيلي مايتحوّلش لـ «إتمام معالجة ناجح»، والمستخدم لسه شايف نفس الرسالة
    المتنقّحة قبل الرفع.
    """
    return not outbox.is_permanent(exc)


async def _raise_if_operational_api_failure(exc: ApiError) -> None:
    """يعرض رسالة الخطأ المتنقّحة (زي القديم) ثم **يرفع** لو الفشل تشغيلي (SW-07).

    الفشل المتوقّع (4xx) بيرجع عاديًّا (سلوك قديم محفوظ). الفشل التشغيلي بيُرفع كنوع
    `OperationalApiFailure` يحمل **نفس** الرسالة والكود ⇒ `error_text()` تفضل متسقة،
    ومعالج الأخطاء يقدر يرصده بدل ما يختفي. `asyncio.CancelledError` (BaseException)
    مايتـcaughtش هنا خالص ⇒ مفيش كتم إلغاء.
    """
    if _is_operational_api_failure(exc):
        raise OperationalApiFailure(error_text(exc), getattr(exc, "status_code", None))


async def dedupe_update(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """حاجز الإدخال: يضمن «تحديث تيليجرام واحد ⇒ قرار معالجة واحد» (OHB2-DUP-DISPATCH).

    مسجّل في **مجموعة أعلى أولوية** (group=-1) عشان يشتغل قبل كل الـ handlers التانية،
    ولأن PTB بينفّذ handler واحد بس لكل مجموعة، ده أول و آخر handler في المجموعة دي.

    السلوك:
    - تحديث من غير `update_id` صالح (مش Update حقيقي) ⇒ نتخطّى (ما بنمنعش أي حاجة).
    - `update_id` شُفناه قبل كده (مسجّل «معالَج») ⇒ **تحديث مكرّر** ⇒ نوقف المعالجة تمامًا
      (`ApplicationHandlerStop`) قبل أي عملية خارجية.
    - غير كده ⇒ نكمّل لمعالج واحد (المجموعة 0).

    P1 (إغلاق نافذة الفقد): الحاجز **فحص قراءة فقط** (`db.update_is_processed`). التسجيل
    نفسه بيحصل **ذرّيًا مع كتابة السجل الدائم** جوه معاملة `add_or_group_outbox` /
    `add_creation_job`. النتيجة:
    - لو العملية ماتت **قبل** كتابة السجل الدائم ⇒ مفيش تسجيل «معالَج» ⇒ إعادة التسليم
      بتنفّذ (مفيش فقد).
    - لو ماتت **بعد** الكتابة (اللي بتشمل التسجيل في نفس المعاملة) ⇒ السجل موجود ⇒ إعادة
      التسليم مكرّرة ⇒ تتخطّى (مفيش ازدواج).

    ملاحظة نطاق (مقصودة، وليست سهوًا): العمليات اللي **مابتعملش** سجل عمل دائم (رد/توجيه
    فقط: أوامر، تنقّل، أزرار قراءة) مش مسجّلة «معالَج»، فإعادة تسليمها بتعيد الرد. أغلبها
    قراءة/idempotent. التبديل `notif:toggle` (اللي بيغيّر حالة دائمة صغيرة) **بقى**
    مسجّلًا ذرّيًا مع التبديل (`Database.toggle_notifications_once`) — P3. باقي الأزرار
    اللي بتغيّر حالة صغيرة قابلة للتكرار عمدًا: الضغطة المكرّرة
    بتعيد نفس الأثر (upsert/إزالة) فمفيش ضرر، ومنعها كان يحتاج مسارًا موازيًا بلا قيمة.
    الالتزام القائم «تحديث واحد ⇒ قرار إرسال/إنشاء واحد» محفوظ بالكامل.

    P2 (فشل القاعدة): فحص الحاجز بيتنفّذ عبر `_check_update_processed_with_retry`، اللي
    بيعيد المحاولة **محدودًا** (ميزانية صغيرة ≈ 1.75ث) للفشل **العابر** بس (SQLite
    busy/locked). لو الفشل **دائم** (قاعدة تالفة/مقفولة/جدول مش موجود) أو استنفدت الميزانية،
    بنفشل **مقفول**: بنسجّل التتبّع الكامل بنفسنا (`log.exception`)، وبنمنع الـ handlers
    الباقية (`ApplicationHandlerStop`) عشان مايحصلش معالجة مزدوجة. الإيقاف صريح (مش اعتمادًا على
    إن PTB بيوقف عند الاستثناء — اتأكّد إن PTB **بيكمّل** للمجموعة الجاية لو الاستثناء
    مش `ApplicationHandlerStop`، وبيبتلع الـ stop نفسه من غير ما يسجّله).

    **حدود P2 (موثّقة، غير مُصلَحة):** ده **مش** ضمان no-loss. `ApplicationHandlerStop`
    بيوقف المعالجة بس؛ مافيش requeue ولا تخزين للفشل. وفي الحلقة المخصّصة الحالية
    (`bot/polling.py`) الـ offset **ما بيتقدّمش** لو النتيجة غير مؤهّلة ⇒ التحديث **بيتعاد
    تسليمه** (مش إسقاط) لما القاعدة ترجع — وده يغيّر سلوك `run_polling` القديم اللي كان
    بيقدّم الـ offset عند السحب. كمان لو
    القاعدة غير متاحة، فمافيش وسيلة **آمنة** نثبّت بيها «التحديث ده مقبول ولسه محتاج معالجة»
    بدون كتابة في **نفس** القاعدة المعطوبة (أي وسيلة تانية = مخزن/worker جديد = ممنوع).
    لذا السلوك يفضل: **رفض آمن + تسجيل واضح**، مع احتمال **إسقاط** نادر لتحديث واحد وقت فشل
    **دائم/طويل**. إعادة المحاولة المحدودة بتضيّق نافذة الفشل **العابر** فقط؛ ما بتغطّيش الفشل
    الدائم. المسار المقبول الوحيد للتعافي هو ما تعالجه مسارات الاسترجاع الموجودة
    (outbox/creation) للسجلات اللي **اتكتبت** فعلًا؛ اللي **مااتكتبش** ما بيتعالجش.
    ضمان no-loss كامل يحتاج قرارًا معماريًا (إدارة offset مخصّصة أو طابور دائم قبل المعالجة)
    — بره نطاق ده التغيير ومحتاج موافقة صريحة.
    """
    update_id = getattr(update, "update_id", None)
    if not isinstance(update_id, int):
        return
    db = context.bot_data.get("db")
    if db is None:
        return  # مفيش قاعدة (استخدام غير معتاد/اختبار) ⇒ ما نمنعش المعالجة
    try:
        processed = await _check_update_processed_with_retry(db, update_id)
    except Exception as exc:  # noqa: BLE001 — فشل الحاجز ⇒ فشل مقفول صريح
        # لا نسيبه يكمّل كأن الفحص نجح. `ApplicationHandlerStop` بيوقف كل المجموعات (مفيش
        # معالجة مزدوجة)، بس PTB بيبتلعه من غير ما يسجّل أي حاجة — فبنسجّل التتبّع الكامل
        # بنفسنا هنا (مفيش توه صامت)، وبعدين بنوقف المعالجة صراحةً.
        log.exception(
            "فشل فحص حاجز التحديث (%s) — اتوقف معالجة التحديث (فشل مقفول)",
            update_id,
        )
        # OHB2-MANUAL-POLLING-HANDLER-OUTCOME: الفشل المقفول لازم يتسجّل **بثبات** كفشل
        # (غير مؤهّل للإقرار) بدل ما يفضل «مفيش نتيجة». كده **مستحيل** يتحوّل لتجاهل/نجاح
        # صامت. التسجيل هنا مباشرةً لأن `ApplicationHandlerStop` **مش** بيوصل لمعالج أخطاء
        # PTB. الفشل بيتكتب في `update_failures` بس (مش جدول الديدَب) ⇒ إعادة التسليم لسه
        # تنفّذ، فمفيش «ترخيص» مزدوج صامت.
        try:
            db.mark_update_outcome(
                update_id, outbox.now_iso(), _classify_failure(exc),
                reason=type(exc).__name__,
            )
        except Exception as rec_exc:  # noqa: BLE001 — تعذّر التسجيل ⇒ غير مؤهّل (آمن)
            log.warning(
                "تعذّر تسجيل فشل حاجز التحديث (%s): %s",
                update_id, type(rec_exc).__name__,
            )
        raise ApplicationHandlerStop
    if not processed:
        try:
            previous_lifecycle = db.update_seen_in_previous_lifecycle(update_id)
        except Exception:  # noqa: BLE001 — فشل الفحص ⇒ فشل مقفول (مفيش معالجة قديمة)
            log.exception(
                "فشل فحص دورة حياة التحديث (%s) — اتوقف معالجة التحديث (فشل مقفول)",
                update_id,
            )
            raise ApplicationHandlerStop
        if previous_lifecycle:
            log.warning(
                "تحديث تيليجرام (%s) شوهد في دورة حياة سابقة — اتخطّى "
                "(بلوكليست الديدَب بعد reset)",
                update_id,
            )
            raise ApplicationHandlerStop
        return
    log.info("تحديث تيليجرام مكرّر (%s) — اتخطّى قبل أي عملية", update_id)
    # أوقف أي handler تاني (بأي مجموعة) لنفس التحديث المكرّر.
    raise ApplicationHandlerStop


def _update_id(update: Update) -> int | None:
    """معرّف التحديث لو موجود وصالح، وإلا None (تحديثات الاختبار/الـ adapters).

    P1: بيتمرّر لـ `add_or_group_outbox`/`add_creation_job` عشان تسجيل «معالَج» يحصل
    **ذرّيًا** مع كتابة السجل الدائم.
    """
    value = getattr(update, "update_id", None)
    return value if isinstance(value, int) else None


def _is_transient_operational_error(exc: BaseException) -> bool:
    """هل الاستثناء فشل **شبكي/تيليجرام عابر** مؤهّل لإعادة محاولة الدفعة؟

    OHB2-WP-04 (DEF-002) — القاعدة المحافظة:

    - **`telegram.error.BadRequest` ⇒ NOT transient** (رفض نهائي مؤكّد من تيليجرام، زي
      «Query is too old» أو رسالة مش موجودة). مهم جدًا: في `python-telegram-bot` 22.8
      الكلاس ده **فرع من `NetworkError`**، فلازم يتفحّص **قبل** `NetworkError` وإلا كان
      هيتصنّف عابرًا غلط.
    - **`telegram.error.RetryAfter` / `TimedOut` / `NetworkError` ⇒ transient** (rate limit
      / مهلة / انقطاع شبكة).
    - **`asyncio.TimeoutError` (== `TimeoutError`) ⇒ transient**.
    - **`httpx.TransportError` ⇒ transient** (فشل نقل على مستوى الاتصال).
    - **`OSError` المُقيَّد بالسّياق فقط:** أخطاء الشبكة/السوكيت العابرة
      (`ConnectionError`، `TimeoutError`، `EAGAIN`/`EWOULDBLOCK`/`ECONNRESET`/`ETIMEDOUT`
      /`ECONNREFUSED`/`EINTR`/`EPIPE`) ⇒ transient؛ لكن أخطاء القرص/الصلاحيات/البنية
      المحلية (`PermissionError`، `FileNotFoundError`، `IsADirectoryError`، `ENOSPC`…)
      تفضل **دائمة** ⇒ مش عابرة (مفيش إعادة محاولة صامتة لفشل غير شبكي).

    ملاحظة: `CancelledError` بتتعامل في `_classify_failure` قبل الاستدعاء (مش عابرة هنا).
    """
    # فرع BadRequest **قبل** NetworkError لأن BadRequest ⊂ NetworkError في PTB 22.8.
    if isinstance(exc, _TelegramBadRequest):
        return False
    if isinstance(exc, (_TelegramRetryAfter, _TelegramTimedOut, _TelegramNetworkError)):
        return True
    if isinstance(exc, asyncio.TimeoutError):
        return True
    if isinstance(exc, httpx.TransportError):
        return True
    if isinstance(exc, OSError):
        # أخطاء السوكيت/الشبكة الفرعية (ConnectionError ⊃ BrokenPipeError/ConnectionResetError/
        # ConnectionAbortedError/ConnectionRefusedError) دائمًا عابرة. غير كده نفحص errno.
        if isinstance(exc, ConnectionError):
            return True
        code = getattr(exc, "errno", None)
        return code in _TRANSIENT_OS_ERRNOS
    return False


# أكواد errno العابرة (شبكة/سوكيت/مقاطعة). أي كود تاني ⇒ فشل محلي دائم.
_TRANSIENT_OS_ERRNOS = frozenset(
    {
        errno.EAGAIN,
        errno.EWOULDBLOCK,
        errno.EINTR,
        errno.ECONNRESET,
        errno.ECONNREFUSED,
        errno.ECONNABORTED,
        errno.ETIMEDOUT,
        errno.EPIPE,
        errno.EHOSTUNREACH,
        errno.ENETUNREACH,
    }
)


def _classify_failure(exc: BaseException) -> str:
    """يصنّف فشل الـ handler لفئة نتيجة (OHB2-MANUAL-POLLING-OUTCOME).

    - `asyncio.CancelledError` (إلغاء/إغلاق) ⇒ `PARTIAL_OR_UNKNOWN` (مفيش حسم).
    - فشل SQLite **عابر** (BUSY/LOCKED)، أو `ApiError` **تشغيلي** (5xx/429/بلا كود)،
      أو **شبكي/تيليجرام عابر** (`RetryAfter`/`TimedOut`/`NetworkError`/`asyncio.TimeoutError`/
      `httpx.TransportError`/`OSError` شبكي مُقيَّد) ⇒ `FAILED_TRANSIENT` (إعادة محاولة الدفعة).
      `BadRequest` **مش** عابر (رفض نهائي)، حتى لو فرع من `NetworkError`.
      `RefreshInvalidationError` بعد استنفاد ميزانية BUSY/LOCKED يحمل `transient=True`
      ⇒ `FAILED_TRANSIENT`؛ الفشل الدائم في الإلغاء يظل `FAILED_PERMANENT`.
    - أي حاجة تانية (فشل دائم/برمجي/رفض غير متوقّع) ⇒ `FAILED_PERMANENT`.

    التفويض للسياسة المشتركة في `update_outcomes.classify_error_outcome` (مصدر واحد)
    عشان معالج الأخطاء والـ handlers يستخدموا نفس القاعدة.
    """
    if isinstance(exc, asyncio.CancelledError):
        return update_outcomes.PARTIAL_OR_UNKNOWN
    transient = (
        (isinstance(exc, sqlite3.Error) and _is_transient_sqlite_error(exc))
        or getattr(exc, "transient", False) is True
        or (isinstance(exc, ApiError) and not outbox.is_permanent(exc))
        or _is_transient_operational_error(exc)
    )
    return update_outcomes.classify_error_outcome(
        exc, transient=transient
    ) or update_outcomes.FAILED_PERMANENT


def _authorization_ignored(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """يسجّل **نتيجة صريحة** لمسار رفض التفويض (غير مصرّح/محادثة غير خاصة) ⇒
    `EXPLICITLY_IGNORED` (دليل دائم ⇒ مؤهّل للإقرار، مفيش إعادة معالجة لاحقة).

    ده **رفض مقصود** (رسالة غير مالك/جروب) مش فشل — ما بنعرضش أي بيانات ومش بنغيّر
    سلوك التفويض. معرّف `update_id` بتاع تيليجرام غير سري، والكتابة بتتخطّى في
    الاختبارات (مفيش `update_id` صالح) عن طريق `mark_explicitly_ignored`.
    """
    mark_explicitly_ignored(update, context)


def record_update_failure(
    update: Update, context: ContextTypes.DEFAULT_TYPE, exc: BaseException
) -> str | None:
    """يسجّل **فشل/غموض** التحديث بثبات (best-effort) ⇒ مستحيل يتحوّل لنجاح.

    بيتنادى من مسارين:
    1. **معالج الأخطاء** (`handle_processing_error`) لأي استثناء بيوصل لـ PTB — بما فيه
       اللي الـ handler بيبتلعه في `except` ثم يرجّع (PTB بيبتلعه ويرجّع عاديًّا).
    2. مسارات الـ handler اللي بتلتقط استثناء وتعرّض رسالة للمستخدم ثم ترجع عاديًّا
       (زي `delete_conversation_confirm`/`list_conversations`) — بنسجّل
       الفشل **من جوّه** الـ handler عشان قرار الإقرار يفضل صحيح.

    الفشل المُسجَّل ⇒ `processed_updates.outcome` غير مؤهّل + صف في `update_failures`،
    فحدّ الإقرار بيتوقف عنده (fail-closed). لو الكتابة نفسها فشلت (قاعدة معطوبة) بنسجّل
    تحذير ونسيبها: غياب النتيجة = غير مؤهّل (الاتجاه الآمن).

    بترجّع فئة النتيجة المسجّلة (أو None لو مفيش `update_id`/قاعدة).
    """
    update_id = _update_id(update)
    db = context.bot_data.get("db") if getattr(context, "bot_data", None) else None
    if update_id is None or db is None:
        return None
    outcome = _classify_failure(exc)
    try:
        db.mark_update_outcome(
            update_id, outbox.now_iso(), outcome, reason=type(exc).__name__
        )
    except Exception as rec_exc:  # noqa: BLE001 — تعذّر التسجيل ⇒ غير مؤهّل (آمن)
        log.warning(
            "تعذّر تسجيل فشل التحديث (%s): %s", update_id, type(rec_exc).__name__
        )
        return outcome
    log.warning(
        "تحديث فاشل (%s): نتيجة=%s سبب=%s — مش مؤهّل للإقرار",
        update_id, outcome, type(exc).__name__,
    )
    return outcome


def mark_explicitly_ignored(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """يسجّل نتيجة `explicitly_ignored` **بثبات** لمسار مُتجاهَل صريح (بلا نية دائمة).

    مسارات الرد/التنقّل/الأوامر مالهاش عمل دائم، فبتُسجَّل «مُتجاهَل صريح» ⇒ مؤهّلة
    للإقرار (مفيش إعادة معالجة لاحقة)، وبتفرّقها عن «مفيش نتيجة» (غير مؤهّل). best-effort:
    لو تعذّر التسجيل بنسجّل تحذير ونسيبها (غياب النتيجة = غير مؤهّل = آمن).
    """
    update_id = _update_id(update)
    db = context.bot_data.get("db") if getattr(context, "bot_data", None) else None
    if update_id is None or db is None:
        return
    try:
        db.mark_update_outcome(
            update_id, outbox.now_iso(), update_outcomes.EXPLICITLY_IGNORED
        )
    except Exception as exc:  # noqa: BLE001 — تعذّر التسجيل ⇒ غير مؤهّل (آمن)
        log.warning(
            "تعذّر تسجيل تجاهل التحديث (%s): %s", update_id, type(exc).__name__
        )


def mark_durable_completed(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """يسجّل نتيجة `durable_completed` **بثبات** لعملية محلية **اتـcommit بالفعل**.

    بتُنادى **بعد** ما التغيير الدائم المحلي يخلص (مش قبله) ⇒ ما بتدّعيش نجاحًا قبل
    الـ commit. لو تعذّر التسجيل بنسجّل تحذير ونسيبها (غياب النتيجة = غير مؤهّل = آمن).
    """
    update_id = _update_id(update)
    db = context.bot_data.get("db") if getattr(context, "bot_data", None) else None
    if update_id is None or db is None:
        return
    try:
        db.mark_update_outcome(
            update_id, outbox.now_iso(), update_outcomes.DURABLE_COMPLETED
        )
    except Exception as exc:  # noqa: BLE001 — تعذّر التسجيل ⇒ غير مؤهّل (آمن)
        log.warning(
            "تعذّر تسجيل اكتمال التحديث (%s): %s", update_id, type(exc).__name__
        )


def mark_ambiguous_external(
    update: Update, context: ContextTypes.DEFAULT_TYPE, reason: str
) -> None:
    """يسجّل نتيجة **غامضة** لعملية خارجية فشلت (نتيجة غير محسومة) ⇒ `PARTIAL_OR_UNKNOWN`.

    بيتنادى بعد ما المسار يعرض رسالة الفشل **ويرجع عاديًّا** (بدل ما ينتشر) — عشان النتيجة
    تفضل موثّقة كـ «غير محسومة» ومستحيل تتحسب نجاح/تجاهل (fail-closed). لو تعذّر التسجيل
    بنسجّل تحذير ونسيبها (غياب النتيجة = غير مؤهّل = آمن).
    """
    update_id = _update_id(update)
    db = context.bot_data.get("db") if getattr(context, "bot_data", None) else None
    if update_id is None or db is None:
        return
    try:
        db.mark_update_outcome(
            update_id, outbox.now_iso(), update_outcomes.PARTIAL_OR_UNKNOWN, reason=reason
        )
    except Exception as exc:  # noqa: BLE001 — تعذّر التسجيل ⇒ غير مؤهّل (آمن)
        log.warning(
            "تعذّر تسجيل غموض التحديث (%s): %s", update_id, type(exc).__name__
        )


def mark_display_failed(
    update: Update, context: ContextTypes.DEFAULT_TYPE, reason: str
) -> None:
    """يسجّل **فشل عرض** المحتوى المطلوب (فشل تعديل/إرسال تيليجرام) ⇒ `FAILED_TRANSIENT`.

    العرض هو المحتوى الوحيد اللي المستخدم طلبه، ففشله (تسليم تيليجرام) فشل عابر
    (قابل لإعادة المحاولة)، **مش** نجاح ومش تجاهل مقصود ⇒ غير مؤهّل للإقرار.
    """
    update_id = _update_id(update)
    db = context.bot_data.get("db") if getattr(context, "bot_data", None) else None
    if update_id is None or db is None:
        return
    try:
        db.mark_update_outcome(
            update_id, outbox.now_iso(), update_outcomes.FAILED_TRANSIENT, reason=reason
        )
    except Exception as exc:  # noqa: BLE001 — تعذّر التسجيل ⇒ غير مؤهّل (آمن)
        log.warning(
            "تعذّر تسجيل فشل عرض التحديث (%s): %s", update_id, type(exc).__name__
        )


def mark_failed_permanent(
    update: Update, context: ContextTypes.DEFAULT_TYPE, reason: str
) -> None:
    """يسجّل فشلًا **دائمًا** غير متوقّع (مفيش إعادة محاولة مفيدة) ⇒ `FAILED_PERMANENT`.

    غير مؤهّل للإقرار ⇒ الحدّ يتوقف عنده ويحتاج تدخّلًا يدويًّا (حجر خارجي). الرفض
    الحتميّ لحدود المستخدم **مش** من هنا — له `mark_rejected_ineligible` (OD-02 Option B).
    """
    update_id = _update_id(update)
    db = context.bot_data.get("db") if getattr(context, "bot_data", None) else None
    if update_id is None or db is None:
        return
    try:
        db.mark_update_outcome(
            update_id, outbox.now_iso(), update_outcomes.FAILED_PERMANENT, reason=reason
        )
    except Exception as exc:  # noqa: BLE001 — تعذّر التسجيل ⇒ غير مؤهّل (آمن)
        log.warning(
            "تعذّر تسجيل الفشل الدائم (%s): %s", update_id, type(exc).__name__
        )


def mark_rejected_ineligible(
    update: Update, context: ContextTypes.DEFAULT_TYPE, reason: str
) -> None:
    """يسجّل **رفضًا حتميًّا لحدّ المستخدم** ⇒ `REJECTED_INELIGIBLE` (مؤهّل للإقرار).

    OHB2-PHASE1/OD-02 Option B (2026-11-30): يُنادى **فقط بعد** نجاح إشعار المستخدم
    بالرفض. الرفض حتميّ ومعروف قبل التنفيذ (مثال: ملف `.txt` أكبر من سقف تيليجرام) ⇒
    إعادة التسليم كانت هتكرّر نفس الرفض بلا فايدة، فالقرار يتسجّل دائمًا مؤهّلًا.
    **ممنوع** يُنادى لو الإشعار فشل: ساعتها المسار يسجّل `failed_transient` (إعادة محاولة).
    """
    update_id = _update_id(update)
    db = context.bot_data.get("db") if getattr(context, "bot_data", None) else None
    if update_id is None or db is None:
        return
    try:
        db.mark_update_outcome(
            update_id, outbox.now_iso(), update_outcomes.REJECTED_INELIGIBLE, reason=reason
        )
    except Exception as exc:  # noqa: BLE001 — تعذّر التسجيل ⇒ غير مؤهّل (آمن)
        log.warning(
            "تعذّر تسجيل الرفض النهائي (%s): %s", update_id, type(exc).__name__
        )


def mark_operational_failure(
    update: Update, context: ContextTypes.DEFAULT_TYPE, reason: str
) -> None:
    """يسجّل فشل upstream **تشغيلي** (5xx/429/مهلة/انقطاع) ⇒ `FAILED_TRANSIENT`.

    OHB2-STAGE4-F1: مسارات العرض (`show_status`) بترجع عاديًّا بعد عرض رسالة
    الفشل، فمن غير تسجيل صريح كان التحديث ياخد نتيجة مؤهّلة (تجاهل/نجاح) أو «مفيش نتيجة».
    الفشل التشغيلي **مش** رفض نهائي مؤكّد ⇒ ممنوع يتسجّل `explicitly_ignored`؛ لازم
    `FAILED_TRANSIENT` (غير مؤهّل، fail-closed) عشان الحدّ **مايتقدّمش** فوقه.

    **صارم (strict) عن قصد:** لو تعذّر تسجيل النتيجة (قاعدة معطوبة) بنرفع الاستثناء بدل ما
    نبلعه. ده مسار فشل تشغيلي، فمنعرض رسالة المستخدم **قبل** النداء (بره الدالة)، والرفع
    هنا بيفضل آمن: (أ) `collect_outcomes` بتشوف «مفيش نتيجة» ⇒ `partial_or_unknown` (غير
    مؤهّل، نفس نتيجة الفشل) ⇒ الحدّ مايتقدّمش؛ (ب) معالج الأخطاء بيسجّل الفشل بثبات (best-effort).
    ممنوع هنا نرجّع «نجاح صامت» (وده اللي كان بيمنع تسجيل الفشل).
    """
    update_id = _update_id(update)
    db = context.bot_data.get("db") if getattr(context, "bot_data", None) else None
    if update_id is None or db is None:
        return
    db.mark_update_outcome(
        update_id, outbox.now_iso(), update_outcomes.FAILED_TRANSIENT, reason=reason
    )


async def handle_processing_error(
    update: object, context: ContextTypes.DEFAULT_TYPE
) -> None:
    """معالج أخطاء PTB: يسجّل فشل التحديث **بثبات** بدل ما يُبتلع كنجاح.

    PTB بينده المعالج ده لأي استثناء في handler (`process_update` ⇒ `process_error`)،
    و**بدونه** كان بيسجّل الاستثناء ويرجّع عاديًّا ⇒ رجوع `process_update` يبان نجاح.
    دلوقتي الفشل بيتسجّل في القاعدة (غير مؤهّل للإقرار) ⇒ قرار الإقرار صحيح.

    ما بيعملش أي عملية خارجية، وما بيعيدش رفع الاستثناء (PTB بيعتبر إن معالج الأخطاء
    تعامل معاه)، وما بيكتبش نص الاستثناء (احتمال أسرار) — النوع بس.
    """
    exc = getattr(context, "error", None)
    if exc is None or isinstance(exc, ApplicationHandlerStop):
        return  # مفيش خطأ حقيقي (أو إيقاف مقصود مش فشل)
    if isinstance(update, Update):
        record_update_failure(update, context, exc)
    log.error("فشل معالجة تحديث (نوع=%s) — اتسجّل كفشل، مش نجاح.", type(exc).__name__)


HELP_TEXT = (
    "أنا بوت تحكمك في OpenHands Cloud. الأوامر المتاحة:\n"
    "/chat — فتح آخر محادثة تم الوصول إليها\n"
    "/start — القائمة الرئيسية\n"
    "/help — هذه المساعدة\n"
    "/notifications — ضبط الإشعارات الاستباقية\n"
    "/attachments — حالة دفعات المرفقات\n"
    "/attachments_clear — إخلاء دفعة expired/rejected صراحةً\n"
    "/attachments_cancel — إلغاء دفعة pending أو intent_recorded واحدة (يتطلب confirm)\n"
    "\n"
    "صيانة الصندوق (للمالك):\n"
    "/outbox — السجلات المعلّقة\n"
    "/outbox_status — تفاصيل سجل واحد\n"
    "/outbox_discard — شطب سجل (يتطلب confirm)\n"
    "/outbox_mark_sent — تأكيد إرسال سجل (يتطلب confirm)\n"
    "/outbox_requeue — إعادة إدخال طلب شات فاشل بلا task_id (يتطلب confirm)\n"
    "\n"
    "استرجاع التحديثات الفاشلة (للمالك):\n"
    "/updates_status — الحدّ + أول تحديث فاشل + آخر القرارات (قراءة فقط)\n"
    "/updates_skip — تخطّي تحديث فاشل واحد (يتطلب confirm + سبب)\n"
    "/updates_skip_legacy — حسم صف قديم بلا نتيجة (يتطلب confirm-legacy + سبب)\n"
    "السبب بيتسجّل كدليل تدقيق — ماتكتبش أي كلمة سر أو توكن.\n"
    "⚠️ التخطّي بيمنع إعادة التنفيذ بس؛ لو الفئة «غامض/جزئي» ممكن يكون فيه أثر خارجي "
    "حصل جزئيًا أو نتيجته مش معروفة. الصفوف القديمة بلا نتيجة ممكن تكون نجحت أو فشلت "
    "أو ضاعت — الحسم بيلغي المعالجة المستقبلية بس، ومفيش إعادة تنفيذ."
)


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not await _guard(update, context):
        return

    async def _send_control():
        return await update.message.reply_text(
            "أهلاً 👋\nأنا بوت تحكمك في OpenHands Cloud.\n"
            "اختار من الأزرار تحت، أو افتح شات وابعتله برومت.",
            reply_markup=kb.main_menu(),
        )

    await _control_message_lifecycle(context).replace(
        update.effective_chat.id,
        command=control_message.CONTROL_START,
        send=_send_control,
    )
    # OHB2-WP-07 (NEW-DEF-03 / NAV-01): مسح حالة الانتظار + النتيجة الدائمة في **معاملة
    # واحدة**، و**بعد** الرد عمدًا: `reply_text` الخام ممكن يرفع (شبكة/تيليجرام). لو
    # المسح والنتيجة حصلوا قبله، كان فشل الإرسال العابر يتسجّل `explicitly_ignored`
    # (مؤهّل للإقرار) ⇒ فشل يتحوّل لنجاح ويُحجب الحدّ. كده الفشل يرفع قبل أي كتابة.
    context.bot_data["db"].clear_awaiting_and_record_outcome(
        update.effective_user.id, _update_id(update), outbox.now_iso(),
        update_outcomes.EXPLICITLY_IGNORED,
    )
    # /start إعادة ضبط عامة: يمسح الحالة المؤقتة ويترك آخر شات محفوظًا.


async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not await _guard(update, context):
        return
    await update.message.reply_text(HELP_TEXT)
    mark_explicitly_ignored(update, context)


async def show_menu(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    q = update.callback_query
    await _invalidate_refresh_target(update, context)
    await _safe_answer(q)
    if not _allowed(update, context.bot_data["config"]):
        # OHB2-MANUAL-POLLING-HANDLER-OUTCOME: رفض تفويض مقصود ⇒ نتيجة صريحة.
        _authorization_ignored(update, context)
        return
    await _safe_edit_noop(
        q, "أهلاً 👋 اختار من الأزرار:", reply_markup=kb.main_menu()
    )
    # OHB2-WP-07 (NEW-DEF-03 / NAV-02): مسح حالة الانتظار + النتيجة الدائمة في **معاملة
    # واحدة**. الترتيب محفوظ: المسح بيتحفظ مع النتيجة **بعد** العرض بس — لو العرض رمى
    # استثناء غير متوقّع، مفيش حالة تُمحى ولا نتيجة تُسجّل (fail-closed، مفيش مسح بلا نتيجة).
    context.bot_data["db"].clear_awaiting_and_record_outcome(
        update.effective_user.id, _update_id(update), outbox.now_iso(),
        update_outcomes.EXPLICITLY_IGNORED,
    )


def _notifications_text(enabled: bool) -> str:
    state = "مفعّلة ✅" if enabled else "متوقفة ⛔"
    return (
        f"إشعارات OpenHands الاستباقية: {state}\n\n"
        "لما تكون مفعّلة، هبلّغك لما أي محادثة توصل لحالة نهائية "
        "(انتهت/خطأ/متعلّقة/مستنية تأكيد/خطأ بيئة).\n"
        "الإيقاف بيوقف الإشعارات الاستباقية بس — باقي أوامر البوت وأزراره زي ما هي."
    )


async def notifications_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not await _guard(update, context):
        return
    db = context.bot_data["db"]
    await update.message.reply_text(
        _notifications_text(db.get_notifications_enabled()),
        reply_markup=kb.notifications_menu(db.get_notifications_enabled()),
    )
    mark_explicitly_ignored(update, context)


async def notifications_menu(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    q = update.callback_query
    await _invalidate_refresh_target(update, context)
    await _safe_answer(q)
    if not _allowed(update, context.bot_data["config"]):
        # OHB2-MANUAL-POLLING-HANDLER-OUTCOME: رفض تفويض مقصود ⇒ نتيجة صريحة.
        _authorization_ignored(update, context)
        return
    db = context.bot_data["db"]
    enabled = db.get_notifications_enabled()
    await _safe_edit_noop(
        q, _notifications_text(enabled), reply_markup=kb.notifications_menu(enabled)
    )
    mark_explicitly_ignored(update, context)


async def notifications_toggle(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    q = update.callback_query
    await _invalidate_refresh_target(update, context)
    if not _allowed(update, context.bot_data["config"]):
        # OHB2-MANUAL-POLLING-HANDLER-OUTCOME: رفض تفويض مقصود ⇒ نتيجة صريحة.
        _authorization_ignored(update, context)
        await _safe_answer(q)
        return
    db = context.bot_data["db"]
    # P3: التبديل + علامة «معالَج» في **معاملة واحدة** ⇒ إعادة تسليم نفس التحديث
    # (`update_id` متكرر) ما بتعكسش الحالة تاني؛ تحديث مختلف بيكمل التبديل عادي.
    new_state = db.toggle_notifications_once(_update_id(update), outbox.now_iso())
    if new_state is None:
        await _safe_answer(q)  # تحديث مكرّر: مفيش تبديل تاني (ومافيش عرض مضلّل)
        return
    # OHB2-SW09/OHB2-WP-02: التبديل اتعمّل (commit) بالفعل فوق. فشل تأكيد الكولباك بعد الـ
    # commit (استثناء تيليجرام/شبكة) **مايوقفش** تحديث الواجهة اللي بعده — التفضيل اتغيّر فعلًا
    # ولازم الرسالة تعكس الحالة الجديدة. `_safe_answer` بتلفّ الـ answer لوحده (بأضيق حدود)،
    # وبتلتقط `(TelegramError, asyncio.TimeoutError)` بس ⇒ `asyncio.CancelledError` ينتشر،
    # وبنسجّل نوع الخطأ بس (من غير نصه، ممكن يحتوي أسرار).
    await _safe_answer(q, "تم التحديث ✅")
    # OHB2-WP-02 (NEW-DEF-01): تعديل الرسالة بعد الـ commit عبر `_safe_edit_noop` ⇒ فشل تعديل
    # حميد/عابر (رسالة محذوفة/«not modified»/مهلة) **مايحوّلش** `DURABLE_COMPLETED` لفشل ولا
    # يلوّث `update_failures`؛ `DURABLE_COMPLETED` المُلتزَم في `toggle_notifications_once` محفوظ.
    await _safe_edit_noop(
        q, _notifications_text(new_state), reply_markup=kb.notifications_menu(new_state)
    )


def _without_deleted(db, items: list[dict]) -> list[dict]:
    """يشيل الشاتات المحذوفة محليًا (tombstone) من قايمة شاتات البوت (OHB2-F1).

    القايمة بتيجي من بحث بعيد مش عارف بالحذف المحلي، فبندمجها مع شاهد الحذف قبل الترقيم
    عشان الشات المحذوف ما يظهرش لا من كاش قديم ولا من بحث جديد.

    OHB2-SW03 (كان OHB2-AUDIT-FIX-04): فشل قراءة شواهد الحذف **مايتحوّلش** لقايمة فاضية.
    الفشل **بينتشر** للمستدعي بدل ما يُلبَس لبوس «مفيش شاتات» — الفراغ الحقيقي (مدخل فاضي
    أو كل الشاتات متشاهدة) لسه بيرجّع `[]` بشكل مشروع، لكن فشل القاعدة **مش** فراغ.
    حماية F-1 نفسها ما اتغيّرتش: الشات المتشاهد لسه بيُفلتر.

    OHB2-F03: قراءة **واحدة** لكل الشواهد (`db.deleted_conversation_ids`) بميزانية إعادة
    واحدة، بدل فحص كل شات لوحده (اللي كان بيضاعف النوم المتزامن على خيط الحلقة بعدد
    الشاتات). الفلترة والترتيب في الذاكرة، ونفس سياسة الأخطاء.
    """
    if not items:
        return items
    deleted = db.deleted_conversation_ids()
    return [c for c in items if (c.get("id") or "") not in deleted]


def _long_id_note(conversation_id: str) -> str:
    """نص بديل مرئي (OHB2-F05/D2) لو معرّف الشات أطول من حد الـcallback — وإلا سلسلة فاضية."""
    if kb.conversation_callbacks_fit(conversation_id):
        return ""
    return "\n\n" + kb.long_id_fallback_text(conversation_id)


def _long_id_note_for_items(items) -> str:
    """زي `_long_id_note` لكن لقايمة: بيعلن كل معرّف «طويل» بدل ما يخفيه بصمت."""
    skipped = kb.skipped_long_id_items(items)
    if not skipped:
        return ""
    return "\n\n" + "\n\n".join(
        kb.long_id_fallback_text(cid)
        for cid in skipped
    )


async def list_conversations(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    q = update.callback_query
    await _invalidate_refresh_target(update, context)
    await _safe_answer(q)
    if not _allowed(update, context.bot_data["config"]):
        # OHB2-MANUAL-POLLING-HANDLER-OUTCOME: رفض تفويض مقصود ⇒ نتيجة صريحة.
        _authorization_ignored(update, context)
        return
    page = int(q.data.split(":", 1)[1])
    client = context.bot_data["client"]
    # نجيب كل صفحات البحث (نتبع next_page_id بحد أقصى). `collect_conversations` بيرجّع
    # القايمة مرتّبة بـ `updated_at` تنازليًا وبدون تكرارات (عقد ترتيب صريح، مش معتمد على
    # ترتيب الـ API الخام) — فالترقيم ثابت عبر الصفحات.
    # TASK 55 (G4): كاش قصير للقايمة عشان الضغط على «المزيد» ما يعملش طلب API كل مرة.
    cache = context.bot_data.get("list_cache")
    if cache and time.monotonic() - cache[0] < LIST_TTL:
        items = cache[1]
        truncated = cache[2] if len(cache) > 2 else False
    else:
        try:
            collected = await collect_conversations(client)
        except ApiError as exc:
            # OHB2-SW-07: نعرض الرسالة المتنقّحة (زي القديم)؛ ولو الفشل تشغيلي (5xx/429/
            # بلا كود) نرفعه بعد العرض بدل ما يتحوّل لـ «إتمام معالجة ناجح». رفض 4xx
            # المتوقّع (404/403/410) يفضل رجوع عادي (نتيجة مستخدم متوقّعة).
            await _safe_edit(q, error_text(exc))
            await _raise_if_operational_api_failure(exc)
            # وصلنا هنا ⇒ رفض 4xx متوقّع (الفشل التشغيلي اترفع فوق) ⇒ نتيجة مستخدم صريحة.
            # OHB2-WP-07 (NEW-DEF-03 / NAV-03): المسح + النتيجة في **معاملة واحدة**، وهنا
            # فقط بعد استثناء الفشل التشغيلي ⇒ مستحيل يتسجّل `explicitly_ignored` لفشل 5xx.
            context.bot_data["db"].clear_awaiting_and_record_outcome(
                update.effective_user.id, _update_id(update), outbox.now_iso(),
                update_outcomes.EXPLICITLY_IGNORED,
            )
            return
        items = collected["items"]
        truncated = collected["truncated"]
        if items:
            context.bot_data["list_cache"] = (time.monotonic(), items, truncated)
    # OHB2-F1: الشاتات المحذوفة محليًا لازم تختفي من القايمة قبل الترقيم — سواء جاية من
    # كاش قديم أو من بحث بعيد جديد (البحث مش عارف بالحذف المحلي).
    # OHB2-SW03: فشل قراءة الشواهد (بعد الإعادة المحدودة) **مايتحوّلش** لقايمة فاضية ولا
    # لرسالة «ما فيهاش شاتات» الكاذبة — بنعرض رسالة فشل عامة (من غير تفاصيل داخلية) وبنرجع.
    try:
        items = _without_deleted(context.bot_data["db"], items)
    except Exception as exc:  # noqa: BLE001 — فشل قاعدة بعد الإعادة المحدودة ⇒ فشل صريح
        log.exception("تعذّر فلترة الشواهد في قايمة الشاتات (%s)", type(exc).__name__)
        # OHB2-MANUAL-POLLING-OUTCOME: فشل القاعدة المُبتلَع (بنعرض رسالة ونرجع عاديًّا)
        # لازم يتسجّل كفشل ⇒ مايتقبلش كنجاح.
        await _safe_edit(
            q, "تعذّر عرض الشاتات دلوقتي، جرّب تاني.",
            reply_markup=kb.main_menu(),
        )
        # OHB2-WP-07 (NEW-DEF-03 / NAV-03): المسح + نتيجة **الفشل نفسها** في معاملة واحدة.
        # قبل كده كان `record_update_failure` بيكتب الفشل (commit) والمسح حصل في أول
        # المعالج (commit تانٍ). التصنيف هنا هو نفسه اللي `record_update_failure` بيستخدمه
        # (`_classify_failure`)، فمفيش تغيير في فئة النتيجة — بس بقى في معاملة واحدة،
        # ومستحيل تتسجّل نتيجة مؤهّلة على فشل.
        context.bot_data["db"].clear_awaiting_and_record_outcome(
            update.effective_user.id, _update_id(update), outbox.now_iso(),
            _classify_failure(exc), reason=type(exc).__name__,
        )
        log.warning(
            "تحديث فاشل (%s): نتيجة=%s سبب=%s — مش مؤهّل للإقرار",
            _update_id(update), _classify_failure(exc), type(exc).__name__,
        )
        return
    if not items:
        await _safe_edit(q, "ما فيهاش شاتات.", reply_markup=kb.main_menu())
        context.bot_data["db"].clear_awaiting_and_record_outcome(
            update.effective_user.id, _update_id(update), outbox.now_iso(),
            update_outcomes.EXPLICITLY_IGNORED,
        )
        return
    start = page * PAGE_SIZE
    chunk = items[start : start + PAGE_SIZE]
    if not chunk:
        page, start = 0, 0
        chunk = items[:PAGE_SIZE]
    has_more = len(items) > start + PAGE_SIZE
    header = f"آخر الشاتات (صفحة {page + 1}):"
    if truncated:
        # OHB2-AUDIT-FIX-05: القايمة أطول من الحد المسموح ⇒ نعلن ده بدل إخفاء صامت.
        header += f"\n(القايمة طويلة — بنعرض أحدث {len(items)} شات.)"
    header += _long_id_note_for_items(chunk)
    status_block = format_status_lines(chunk)
    text = header
    if status_block:
        text += "\n\nالحالات:\n" + status_block
    markup = kb.conversations_menu(chunk, page, has_more)
    await _safe_edit(q, text, reply_markup=markup)
    service = context.bot_data.get("list_status_service")
    if service is not None and getattr(q, "message", None) is not None:
        service.record_view(
            telegram_id=update.effective_user.id,
            chat_id=q.message.chat_id,
            message_id=q.message.message_id,
            base_text=header,
            items=chunk,
            page=page,
            has_more=has_more,
            text=text,
            markup=markup,
        )
    context.bot_data["db"].clear_awaiting_and_record_outcome(
        update.effective_user.id, _update_id(update), outbox.now_iso(),
        update_outcomes.EXPLICITLY_IGNORED,
    )


async def _open_conversation_view(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
    conversation_id: str,
    *,
    q=None,
    status_message=None,
    _status_state: dict | None = None,
) -> bool:
    """يفتح شات موجود بنفس مسار العرض/الاختيار، للكولباك أو للأمر.

    `status_message` (مسار أمر `/chat` فقط): رسالة المعالجة («جارٍ فتح آخر شات…») المُرسلة فورًا
    قبل أي استرجاع بعيد. تُستهلك هنا بإحدى طريقتين: تُعدَّل لتصبح رسالة العرض/
    الرفض/الخطأ النهائية نفسها، أو (احتياطي التعديل الفاشل) تُمسح بعد عرض البديل
    الأصلي. `_status_state` قاموس مشترك مع `chat()` يعلّم هل الحالة لسه «معلّقة»
    (`pending`) عشان الـwrapper يمسحها عند أي استثناء/إلغاء **غير مُستهلَكة** — ولا
    يمسح أبدًا رسالة نهائية اتعدّلت بالفعل. بلا `status_message` السلوك الأصلي حرفيًا.
    """
    client = context.bot_data["client"]
    status_pending = status_message is not None

    def _set_status_pending(value: bool) -> None:
        nonlocal status_pending
        status_pending = value
        if _status_state is not None:
            _status_state["pending"] = value

    async def _clear_status() -> None:
        # تعليم الاستهلاك **قبل** المسح: أي إعادة دخول/استثناء أثناء المسح ما يكررش.
        if status_pending:
            _set_status_pending(False)
            await _delete_chat_status_message(context.bot, status_message)

    async def _display_with_status(text: str) -> bool:
        """يعرض نصًا نهائيًا (رفض/خطأ) — بتعديل رسالة الحالة لو أمكن، وإلا بالمسار الأصلي."""
        if status_message is not None and await _try_edit_chat_status_message(
            status_message, text
        ):
            _set_status_pending(False)
            return True
        displayed = await _display_conversation_view(update, context, text, q=q)
        await _clear_status()
        return displayed

    # OHB2-09-06: تفويض ملكية الشات أولًا (نفس عقد FileService)، بعدين نجيب آخر تبادل طازة.
    # (فتح الشات بيقرا طازة دايماً — مش من كاش full.)
    try:
        conv, status, message, auth_exc = await _authorized_conversation_status(
            client, context, conversation_id
        )
    except BaseException:
        # إلغاء/فشل غير متوقع أثناء التفويض: الحالة المؤقتة ما تفضلش «جارٍ» معلّقة.
        await _clear_status()
        raise
    if conv is None:
        # OHB2-SW-05: ناخد بالنا من نتيجة العرض؛ فشل عرض رسالة الرفض يتسجّل بدل ما يتخفي.
        displayed = await _display_with_status(message)
        if not displayed:
            log.warning("تعذّر عرض رسالة رفض فتح الشات %s (فشل تسليم تيليجرام).", conversation_id)
            mark_display_failed(update, context, "open_rejection_display_failed")
        # `/chat` فقط: الرفض النهائي (مش موجود/محذوف/غير مصرّح/4xx متوقّع) يمنع بقاء
        # مؤشر آخر شات إلى هدف غير صالح. فشل upstream العابر (5xx/429/مهلة) لا يمسح المرجع.
        terminal_rejection = status in (
            FileStatus.NOT_FOUND,
            FileStatus.DELETED,
            FileStatus.UNAUTHORIZED,
        ) or (
            status is FileStatus.UPSTREAM_ERROR
            and _is_expected_upstream_rejection(auth_exc)
        )
        # OHB2-SW-07: فشل upstream **تشغيلي** (5xx/429/مهلة/انقطاع) ينتشر بعد عرض الرسالة
        # قبل تسجيل أي نتيجة. رفض 4xx المتوقّع (401/403/404/410) يرجّع عادي.
        if status is FileStatus.UPSTREAM_ERROR and not _is_expected_upstream_rejection(auth_exc):
            await _raise_if_operational_api_failure(auth_exc)
        # عرض الرفض هو المحتوى المطلوب؛ فشله عابر وغير مؤهّل، وما يمسحش الاختيار/النتيجة.
        if not displayed:
            return False
        if q is None and terminal_rejection:
            # F-01: clearing only the setting leaves a stale awaiting row alive;
            # the next text then goes to the unavailable conversation. Clear the
            # matching routing state and record the outcome in one transaction.
            context.bot_data["db"].clear_awaiting_and_record_outcome(
                update.effective_user.id,
                _update_id(update),
                outbox.now_iso(),
                update_outcomes.EXPLICITLY_IGNORED,
                clear_last_accessed_conversation_id=conversation_id,
                clear_awaiting_conversation_id=conversation_id,
            )
        else:
            # OHB2-STAGE2-HIGH-ACK-BLOCKING-FIX: رفض نهائي مؤكّد (مش موجود/متشاهد/غير مصرّح)
            # ⇒ نتيجة صريحة مؤهّلة للإقرار.
            mark_explicitly_ignored(update, context)
        return False
    try:
        user_text, reply = await client.get_last_exchange(conversation_id)
    except ApiError as exc:
        # نفس المسار المتسامح لرسالة الخطأ: مفيش اختيار جديد ولا انهيار في الـ callback.
        displayed = await _display_with_status(error_text(exc))
        if not displayed:
            log.warning("تعذّر عرض خطأ آخر تبادل للشات %s (فشل تسليم تيليجرام).", conversation_id)
            mark_display_failed(update, context, "open_exchange_error_display_failed")
        # Operational upstream failures must propagate before any outcome is recorded.
        await _raise_if_operational_api_failure(exc)
        if not displayed:
            return False
        if q is None and _is_expected_upstream_rejection(exc):
            context.bot_data["db"].clear_awaiting_and_record_outcome(
                update.effective_user.id,
                _update_id(update),
                outbox.now_iso(),
                update_outcomes.EXPLICITLY_IGNORED,
                clear_last_accessed_conversation_id=conversation_id,
                clear_awaiting_conversation_id=conversation_id,
            )
        else:
            mark_explicitly_ignored(update, context)
        return False
    except BaseException:
        # إلغاء/فشل غير ApiError أثناء الجلب: امسح الحالة المؤقتة وبعدين انشر الأصل.
        await _clear_status()
        raise
    _store_exchange(context, conversation_id, user_text, reply)
    db = context.bot_data["db"]
    # R-01: النص من **نفس** الباني المشترك اللي `refresh` بيستخدمه، فالملاحظة بتاعة
    # المعرّف الطويل (F-05) موجودة في المسارين وبصمة المحتوى متطابقة.
    text, reply_cut = kb.conversation_view_text(
        conv,
        user_text,
        reply,
        conversation_id=conversation_id,
    )
    files_cb = _files_open_cb(context, conversation_id)
    # R-02: البناء + حساب البصمة عمل محلي بالكامل (مفيش `await` لتيليجرام)، فأي فشل
    # هنا — بما فيه الإلغاء — يعني إن التسليم ما حصلش ⇒ المراجع الصادرة تتسحب. الكتلة
    # تُقفل **قبل** `_display_conversation_view`، لأن أي فشل بعد الـawait غامض.
    with _issued_refs(context, conversation_id, update.effective_user.id) as refs:
        markup = kb.conversation_actions(
            conversation_id,
            has_reply=reply is not None,
            reply_cut=reply_cut,
            files_cb=files_cb,
            refs=refs.issue,
        )
        # البصمة المسجّلة لازم تكون **مستقلة عن سعة المراجع**: لو السعة كانت ضيقة وقت
        # الفتح، اللوحة المسلّمة بتكون ناقصة أزرار، وبصمة اللوحة دي كانت هتخلّي أول
        # تحديث تلقائي يفتكر إن المحتوى اتغيّر ويعمل تعديل بلا داعي (M-01).
        preview_fingerprint = _conversation_preview_fingerprint(
            text,
            conversation_id,
            has_reply=reply is not None,
            reply_cut=reply_cut,
            files_cb=files_cb,
        )
    # نحفظ آخر شات مفتوح/مختار بعد ما العرض يظهر فعلاً، عشان فشل العرض ما يغيّرش الهدف.
    # لا نُنشئ حالة `route` (توجيه تلقائي خاص بالشات) بعد إزالة هذه الميزة؛ نمسح أي
    # حالة انتظار مؤقتة ونحفظ `last_accessed` والنتيجة في معاملة واحدة.
    long_content_fallback = False
    if q is None:
        async def _send_control():
            nonlocal long_content_fallback
            # OHB2-CHAT-COMMAND-LATENCY-REMEDIATION: لو رسالة الحالة قادرة على التعديل،
            # تبقى **هي** رسالة العرض/التحكم النهائية (نفس الـmessage_id) — بلا رسالة
            # دائمة إضافية وبلا تغيير في عقد `ControlMessageLifecycle.replace` (بيرجع
            # بالرسالة المُعدَّلة كرسالة تحكم جديدة). فشل التعديل الحميد ⇒ المسار الأصلي
            # (إرسال جديد) ثم مسح الحالة؛ وفشل «too long» ⇒ فرع المحتوى الطويل الأصلي.
            skip_direct_send = False
            if status_message is not None:
                edit_text = getattr(status_message, "edit_text", None)
                if edit_text is not None:
                    try:
                        # نص العرض HTML جاهز من الباني المشترك — من غير تهريب إضافي.
                        edited = await edit_text(
                            text,
                            parse_mode=ParseMode.HTML,
                            reply_markup=markup,
                        )
                    except asyncio.CancelledError:
                        raise
                    except Exception as exc:  # noqa: BLE001 - edit failure falls back safely
                        skip_direct_send = "too long" in str(exc).lower()
                        if not skip_direct_send:
                            log.warning(
                                "تعذّر تعديل رسالة حالة /chat (%s) — إرسال العرض من جديد.",
                                type(exc).__name__,
                            )
                    else:
                        _set_status_pending(False)
                        return edited if edited is not None else status_message
            if not skip_direct_send:
                try:
                    sent = await update.message.reply_text(
                        text,
                        parse_mode=ParseMode.HTML,
                        reply_markup=markup,
                    )
                except Exception as exc:  # noqa: BLE001 - only the too-long branch is recoverable
                    if "too long" not in str(exc).lower():
                        raise
                else:
                    await _clear_status()
                    return sent
            try:
                await send_long(update.effective_chat.id, text, context.bot)
            except Exception as send_exc:  # noqa: BLE001 - content delivery failed
                await _clear_status()
                raise control_message.ControlMessageError("long_content_failed") from send_exc
            long_content_fallback = True
            try:
                control_sent = await update.message.reply_text(
                    _LONG_CONTENT_CONTROL_TEXT,
                    reply_markup=markup,
                )
            except Exception as control_exc:  # noqa: BLE001 - content already delivered
                await _clear_status()
                raise control_message.ControlMessageError(
                    "control_replacement_failed",
                    definitive_send_rejection=control_message.is_definitive_send_rejection(
                        control_exc
                    ),
                ) from control_exc
            await _clear_status()
            return control_sent

        try:
            result = await _control_message_lifecycle(context).replace(
                update.effective_chat.id,
                command=control_message.CONTROL_CHAT,
                send=_send_control,
                allow_non_control=True,
            )
        except asyncio.CancelledError:
            await _clear_status()
            raise
        except Exception as exc:  # noqa: BLE001 - lifecycle failure is a display failure
            await _clear_status()
            log.warning(
                "تعذّر استبدال رسالة تحكم /chat (%s).", type(exc).__name__
            )
            mark_display_failed(update, context, "control_message_failed")
            return False
        displayed, view_message = True, result.message
    else:
        displayed, view_message = await _display_conversation_view(
            update, context, text, q=q, reply_markup=markup, return_message=True,
            html_ready=True,
        )
    if displayed:
        db.set_awaiting_and_record_outcome(
            update.effective_user.id, None, None,
            _update_id(update), outbox.now_iso(), update_outcomes.EXPLICITLY_IGNORED,
            last_accessed_conversation_id=conversation_id,
        )
        if not long_content_fallback:
            _register_conversation_view(
                context,
                telegram_id=update.effective_user.id,
                conversation_id=conversation_id,
                message=view_message,
                text=text,
                markup=markup,
                conv=conv,
                fingerprint=preview_fingerprint,
            )
        return True
    # OHB2-STAGE2-HIGH-ACK-BLOCKING-FIX: العرض هو المحتوى اللي المستخدم طلبه؛ فشل تسليمه
    # فشل **عابر** (قابل لإعادة المحاولة) — نفس سياسة show_status — **مش** نجاح
    # ومش تجاهل. بدون التسجيل كان التحديث يفضل بلا نتيجة (غير مؤهّل) بلا تمييز للسبب.
    log.warning("تعذّر عرض الشات %s (فشل تعديل/إرسال تيليجرام).", conversation_id)
    mark_display_failed(update, context, "open_display_failed")
    return False


async def chat(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """/chat — يفتح آخر شات فتحه/اختاره المالك فعلًا."""
    if not await _guard(update, context):
        return
    db = context.bot_data["db"]
    telegram_id = update.effective_user.id
    last_conversation_id = db.get_last_accessed_conversation(telegram_id)
    if not last_conversation_id:
        await update.message.reply_text(
            "مفيش شات سابق متاح. استخدم /start لاختيار شات."
        )
        mark_explicitly_ignored(update, context)
        return
    # OHB2-CHAT-COMMAND-LATENCY-REMEDIATION: ملاحظة فورية **قبل** أي استرجاع بعيد —
    # التفويض (`get_conversations` + هوية) وجلب آخر تبادل مرحلتان متسلسلتان ممكن
    # ياخدوا ثواني، والمستخدم كان بيقابل صمت كامل لحد ما العرض النهائي يوصل.
    # فشل إرسال الحالة نفسها (تيليجرام/مهلة) ما يوقفش الأمر: بيكمل بالمسار الأصلي
    # والعرض النهائي بيتبعت كرسالة جديدة. الإلغاء ما بيتبلعش هنا.
    status_message = None
    status_state = {"pending": False}
    try:
        status_message = await update.message.reply_text(_CHAT_PROCESSING_TEXT)
    except (TelegramError, asyncio.TimeoutError) as exc:
        log.warning("تعذّر إرسال رسالة حالة /chat (%s)", type(exc).__name__)
        status_message = None
    if status_message is not None:
        status_state["pending"] = True
    try:
        await _open_conversation_view(
            update, context, last_conversation_id,
            status_message=status_message, _status_state=status_state,
        )
    except BaseException:
        # شبكة أمان أخيرة: الحالة لو لسه «معلّقة» (مش مُستهلَكة برسالة نهائية)
        # تُمسح قبل إعادة نشر الاستثناء/الإلغاء كما هو — مفيش مهام يتيمة ولا أخطاء ضائعة.
        if status_state["pending"]:
            await _delete_chat_status_message(context.bot, status_message)
        raise


async def open_conversation(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    q = update.callback_query
    await _invalidate_refresh_target(update, context)
    await _safe_answer(q)
    if not _allowed(update, context.bot_data["config"]):
        # OHB2-MANUAL-POLLING-HANDLER-OUTCOME: رفض تفويض مقصود ⇒ نتيجة صريحة.
        _authorization_ignored(update, context)
        return
    conversation_id = q.data.split(":", 1)[1]
    await _open_conversation_view(update, context, conversation_id, q=q)


async def full_reply(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """TASK 55 (المرحلة B): يبعت الرد الكامل (نفس منطق send_long)."""
    q = update.callback_query
    await _safe_answer(q)
    if not _allowed(update, context.bot_data["config"]):
        # OHB2-MANUAL-POLLING-HANDLER-OUTCOME: رفض تفويض مقصود ⇒ نتيجة صريحة.
        _authorization_ignored(update, context)
        return
    ref = await _consume_ref(update, context, "full")
    if ref is None:
        return
    conversation_id = ref["conversation_id"]
    chat_id = q.message.chat_id
    # OHB2-09-06: تفويض ملكية الشات قبل قراءة آخر تبادل (نفس عقد FileService).
    _conv, status, message, auth_exc = await _authorized_conversation_status(
        context.bot_data["client"], context, conversation_id
    )
    if _conv is None:
        # OHB2-WP-03 (NEW-DEF-04): ردّ الفشل عبر `_safe_send_html` (مش send_message خام).
        displayed = await _safe_send_html(context.bot, chat_id, message)
        # OHB2-SW-07: فشل upstream تشغيلي (5xx/429/بلا كود) ينتشر بعد الرسالة؛ رفض 4xx
        # المتوقّع + الرفض المشتقّ يرجّع عادي.
        if status is FileStatus.UPSTREAM_ERROR and not _is_expected_upstream_rejection(auth_exc):
            await _raise_if_operational_api_failure(auth_exc)
        if not displayed:
            mark_display_failed(update, context, "full_reply_rejection_display_failed")
            return
        # OHB2-STAGE2-HIGH-ACK-BLOCKING-FIX: رفض نهائي مؤكّد ⇒ نتيجة صريحة مؤهّلة للإقرار
        # (الفشل التشغيلي فوق بيرفع قبلها ⇒ مستحيل يتحوّل لتجاهل كاذب).
        mark_explicitly_ignored(update, context)
        return
    try:
        _, reply = await _get_exchange(context, conversation_id)
    except ApiError as exc:
        displayed = await _safe_send_html(context.bot, chat_id, error_text(exc))
        await _raise_if_operational_api_failure(exc)
        if not displayed:
            mark_display_failed(update, context, "full_reply_error_display_failed")
            return
        mark_explicitly_ignored(update, context)
        return
    if not reply:
        if not await _safe_send_html(context.bot, chat_id, "لسه مفيش رد للشات ده."):
            mark_display_failed(update, context, "full_reply_no_reply_display_failed")
            return
        mark_explicitly_ignored(update, context)
        return
    # OHB2-CHAT-NEW-PROMPT-ASYNC-OLD-REPLY-CLEANUP: تتبّع معرفات رسايل «عرض
    # كامل» المرسلة فعليًا عشان تتحذف مع الرد القديم عند برومبت جديد.
    sent_message_ids: list[int] = []

    def _collect_sent_part(message_id) -> bool:
        # عقد send_long: on_part بيستقبل message_id (int) مش كائن الرسالة.
        if _valid_telegram_message_id(message_id):
            sent_message_ids.append(message_id)
        return True

    try:
        await send_long(chat_id, reply, context.bot, on_part=_collect_sent_part)
    except (TelegramError, asyncio.TimeoutError) as exc:
        # OHB2-WP-03 (NEW-DEF-04): فشل تسليم الرد الكامل (فشل عرض) ⇒ failed_transient.
        log.warning("تعذّر إرسال الرد الكامل (%s)", type(exc).__name__)
        # أجزاء وصلت فعلًا قبل الفشل ⇒ تُتتبّع برضه عشان التنظيف ما يسيبهاش يتيمة.
        if sent_message_ids:
            _full_reply_message_registry(context).setdefault(
                (chat_id, conversation_id), []
            ).extend(sent_message_ids)
        mark_display_failed(update, context, "full_reply_display_failed")
        return
    if sent_message_ids:
        _full_reply_message_registry(context).setdefault(
            (chat_id, conversation_id), []
        ).extend(sent_message_ids)
    mark_explicitly_ignored(update, context)



async def delete_conversation_prompt(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """OHB2-REMOTE-DELETE: يعرض تأكيد حذف الشات **من OpenHands**. تفويض الملكية قبل أي حذف."""
    q = update.callback_query
    await _invalidate_refresh_target(update, context)
    await _safe_answer(q)
    if not _allowed(update, context.bot_data["config"]):
        # OHB2-MANUAL-POLLING-HANDLER-OUTCOME: رفض تفويض مقصود ⇒ نتيجة صريحة.
        _authorization_ignored(update, context)
        return
    conversation_id = q.data.split(":", 1)[1]
    # F-1: `allow_deleted=True` — أول ضغطة على 🗑 عملية صريحة على شات ممكن يكون متشاهد
    # (deleting/uncertain). الحذف المحلي بيسيب الشات في `deleted_conversations`، فحجب
    # شاشة التأكيد كان بيقطع إعادة المحاولة الموثّقة (نفس ما اتصلح في زر التأكيد
    # `deleteok:`). الحماية الحقيقية في CAS الحذف جوه `delete_conversation`.
    conv, status, message, auth_exc = await _authorized_conversation_status(
        context.bot_data["client"], context, conversation_id, allow_deleted=True
    )
    if conv is None:
        await _safe_edit(q, message)
        # OHB2-WP-03 (DEF-004): الفشل التشغيلي (5xx/429/بلا كود) ⇒ `failed_transient`
        # غير مؤهّل؛ الرفض النهائي المتوقّع ⇒ تجاهل صريح مؤهّل.
        if status is FileStatus.UPSTREAM_ERROR and not _is_expected_upstream_rejection(auth_exc):
            mark_operational_failure(update, context, "delete_prompt_upstream_failure")
            return
        mark_explicitly_ignored(update, context)
        return
    title = conv.get("title") or "بدون عنوان"
    await _safe_edit(
        q,
        f"متأكد إنك عايز تحذف الشات «{title}»؟\n"
        "ده هيحذفه نهائيًا من OpenHands نفسه (مش إخفاء محلي) — العملية مش قابلة للرجوع."
        + _long_id_note(conversation_id),
        reply_markup=kb.delete_confirm_menu(conversation_id),
    )
    mark_explicitly_ignored(update, context)


async def delete_conversation_confirm(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """OHB2-REMOTE-DELETE: تأكيد حذف الشات **من OpenHands** ثم محليًا. تفويض الملكية إلزامي."""
    q = update.callback_query
    await _invalidate_refresh_target(update, context)
    await _safe_answer(q)
    if not _allowed(update, context.bot_data["config"]):
        # OHB2-MANUAL-POLLING-HANDLER-OUTCOME: رفض تفويض مقصود ⇒ نتيجة صريحة.
        _authorization_ignored(update, context)
        return
    conversation_id = q.data.split(":", 1)[1]
    client = context.bot_data["client"]
    db = context.bot_data["db"]
    # تفويض الملكية **قبل** أي حذف — العميل بيبعت المعرّف بس، والملكية بتتأكد server-side.
    # F-1: `allow_deleted=True` — إعادة محاولة الحذف عملية صريحة على شات ممكن يكون متشاهد
    # (deleting/uncertain)؛ الحماية الحقيقية في طبقة القاعدة (CAS الحذف)، مش في حجب القراءة.
    conv, status, message, auth_exc = await _authorized_conversation_status(
        client, context, conversation_id, allow_deleted=True
    )
    if conv is None:
        pending_state = db.remote_deletion_state(conversation_id)
        if not (
            status is FileStatus.NOT_FOUND
            and pending_state in (db.REMOTE_DELETING, db.REMOTE_UNCERTAIN)
        ):
            await _safe_edit(q, message)
            # OHB2-WP-03 (DEF-004): الفشل التشغيلي (5xx/429/بلا كود) ⇒ `failed_transient`
            # غير مؤهّل (fail-closed) — كان بيتسجّل تجاهل مؤهّل فيبلع الفشل العابر؛ الرفض
            # النهائي المتوقّع (مش موجود/غير مصرّح/متشاهد) ⇒ تجاهل صريح مؤهّل.
            if status is FileStatus.UPSTREAM_ERROR and not _is_expected_upstream_rejection(auth_exc):
                mark_operational_failure(update, context, "delete_confirm_upstream_failure")
                return
            mark_explicitly_ignored(update, context)
            return
    try:
        result = await deletion.delete_conversation_remote(client, db, conversation_id)
    except sqlite3.Error as exc:
        log.exception("تعذّر حذف الشات %s", conversation_id)
        # OHB2-MANUAL-POLLING-OUTCOME: الفشل المُبتلَع (بنعرض رسالة ونرجع عاديًّا) لازم
        # يتسجّل كفشل ⇒ مايتقبلش كنجاح.
        record_update_failure(update, context, exc)
        await _safe_edit(q, "تعذّر الحذف دلوقتي (خطأ مؤقت في قاعدة البيانات). جرّب تاني.")
        return
    # نجاح الحذف (المؤكّد) ⇒ ترتيب/محتوى القايمة اتغيّر ⇒ نبطّل كاش القايمة (زي البرومت/
    # بدء الشات). مابنبطّلوش في حالات الفشل/النتيجة المجهولة (الشات ممكن لسه بعيدًا).
    if result.status == deletion.STATUS_DELETED:
        context.bot_data.pop("list_cache", None)
        # قوايم/لقطات الملفات للشات المحذوف تبقى بايتة (مفيش تنقّل على مسارات قديمة).
        _file_cache(context).invalidate(conversation_id)
        _browser_cache(context).invalidate(conversation_id)
    await _safe_edit(
        q,
        result.message,
        reply_markup=kb.main_menu(),
    )
    if result.status == deletion.STATUS_DELETED:
        mark_durable_completed(update, context)
    elif result.status == deletion.STATUS_FAILED:
        mark_ambiguous_external(update, context, "delete_confirmed_remote_failed")
    else:
        mark_ambiguous_external(update, context, "delete_result_pending")


async def show_status(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    q = update.callback_query
    await _invalidate_refresh_target(update, context)
    await _safe_answer(q)
    if not _allowed(update, context.bot_data["config"]):
        # OHB2-MANUAL-POLLING-HANDLER-OUTCOME: رفض تفويض مقصود ⇒ نتيجة صريحة.
        _authorization_ignored(update, context)
        return
    # OHB2-DEF-010/WP-2A: resolve + consume the single-use reference before any
    # authorization helper, so an unresolved token never reaches the remote API.
    ref = await _consume_ref(update, context, "status")
    if ref is None:
        return
    conversation_id = ref["conversation_id"]
    # OHB2-09-06: تفويض الشات عبر نفس عقد FileService (ملكية + فشل مغلق) قبل أي عرض.
    # OHB2-STAGE4-F1: نستخدم المسار المفصّل عشان نفرّق بين **فشل تشغيلي** (5xx/429/مهلة/
    # انقطاع) و**رفض نهائي مؤكّد** (مش موجود/متشاهد/غير مصرّح). قبل كده كان الاتنين
    # بيتسجّلوا `explicitly_ignored` مؤهّل ⇒ تحديث عرض فاشل تشغيليًّا كان بيتقبل كأنه اتعالج.
    conv, status, message, auth_exc = await _authorized_conversation_status(
        context.bot_data["client"], context, conversation_id
    )
    if conv is None:
        await _safe_edit(q, message)
        # OHB2-STAGE4-F1: الفشل التشغيلي (5xx/429/بلا كود) ⇒ فشل عابر **غير مؤهّل**
        # (fail-closed) — نفس سياسة open/full. الحدّ مايتقدّمش فوقه، وإعادة التسليم
        # بعد التعافي تنفّذ تاني. ممنوع يتحوّل لتجاهل/نجاح (وده كان عيب F1).
        if status is FileStatus.UPSTREAM_ERROR and not _is_expected_upstream_rejection(auth_exc):
            mark_operational_failure(update, context, "show_status_upstream_failure")
            return
        # رفض نهائي مؤكّد (مش موجود/متشاهد/غير مصرّح) ⇒ نتيجة صريحة مؤهّلة للإقرار (مفيش
        # نية دائمة، زي باقي مسارات الرفض) ⇒ الحدّ يتقدّم ⇒ مفيش حجب أبدي.
        mark_explicitly_ignored(update, context)
        return
    lines = [f"العنوان: {conv.get('title') or 'بدون عنوان'}"]
    link = pr_url(conv)
    if link:
        lines.append(f"الـ PR: {link}")
    sandbox = conv.get("sandbox_status")
    if sandbox:
        lines.append(f"الـ sandbox: {sandbox}")
    label = state_label(get_status(conv))
    if label:
        lines.append(f"الحالة: {label}")
    # R-02: البناء محلي ⇒ فشله يعني عدم تسليم مؤكَّد، فالمراجع الصادرة تتسحب.
    with _issued_refs(context, conversation_id, update.effective_user.id) as refs:
        markup = kb.conversation_actions(
            conversation_id,
            files_cb=_files_open_cb(context, conversation_id),
            refs=refs.issue,
        )
    # OHB2-SW-05: لازم ناخد بالنا من القيمة الراجعة — العرض ده هو المحتوى الوحيد اللي
    # المستخدم طلبه، ففشل عرضه (False) لازم يتسجّل صريح بدل ما نرجّع وكأننا نجحنا.
    if not await _edit_or_send(
        q, "\n".join(lines), q.message.chat_id, context.bot,
        reply_markup=markup,
    ):
        log.warning("تعذّر عرض حالة الشات %s (فشل تعديل/إرسال تيليجرام).", conversation_id)
        mark_display_failed(update, context, "show_status_display_failed")
        return
    # OHB2-PLAN-01-STAGE4: العرض اتحقق فعلاً (اتعدّلت الرسالة أو اتبعتت من جديد) ⇒ مسار
    # قراءة/تنقّل ناجح (مفيش نية دائمة) ⇒ نتيجة صريحة مؤهّلة، زي باقي مسارات العرض
    # (open_conversation/full_reply/…). بدونها كان التحديث الناجح يفضل **بلا نتيجة**
    # (غير مؤهّل) ⇒ حجب fail-closed للحدّ من غير سبب.
    mark_explicitly_ignored(update, context)


async def list_files(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    q = update.callback_query
    await _invalidate_refresh_target(update, context)
    await _safe_answer(q)
    if not _allowed(update, context.bot_data["config"]):
        # OHB2-MANUAL-POLLING-HANDLER-OUTCOME: رفض تفويض مقصود ⇒ نتيجة صريحة.
        _authorization_ignored(update, context)
        return
    parts = q.data.split(":")
    if len(parts) < 2:
        await _safe_edit(q, _FILES_EXPIRED)
        mark_explicitly_ignored(update, context)
        return
    conversation_id = parts[1]
    # أزرار قديمة (بدون gen) أو صفحة مش رقم ⇒ نتجاهلها بأمان برسالة ودّية.
    try:
        page = int(parts[-1])
    except ValueError:
        await _safe_edit(q, _FILES_EXPIRED)
        mark_explicitly_ignored(update, context)
        return
    # OHB2-09-06: عبر FileService المشترك (تفويض الملكية + allowlist للمسارات الآمنة).
    listing = await _files_service(context).list_files(conversation_id)
    if listing.status is not FileStatus.OK:
        await _safe_edit(q, file_status_message(listing.status, listing.error))
        if listing.status is FileStatus.UPSTREAM_ERROR:
            # فشل upstream ⇒ نتيجة غامضة (غير مؤهّلة).
            mark_ambiguous_external(update, context, "files_listing_upstream_error")
        else:
            mark_explicitly_ignored(update, context)
        return
    files = list(listing.files)
    if not files:
        await _safe_edit(
            q,
            "ما فيهاش ملفات." + _long_id_note(conversation_id),
            reply_markup=_conversation_actions_or_files(
                context,
                conversation_id,
                files_cb=_files_open_cb(context, conversation_id),
                telegram_id=update.effective_user.id,
            ),
        )
        mark_explicitly_ignored(update, context)
        return
    # نخزّن القايمة عشان الـ callback data (حد 64 بايت) ما يشيلش المسار الكامل.
    # ذاكرة مؤقتة محدودة (LRU) مع نسخة لكل شات: أي زر قديم (نسخة أقدم/اتشال) بيرجّع «مش موجود».
    gen = _file_cache(context).put(conversation_id, files)
    start = page * FILES_PAGE_SIZE
    chunk = files[start : start + FILES_PAGE_SIZE]
    has_more = len(files) > start + FILES_PAGE_SIZE
    await _safe_edit(
        q,
        f"ملفات الشات (صفحة {page + 1}):" + _long_id_note(conversation_id),
        reply_markup=kb.files_menu(conversation_id, chunk, start, page, has_more, gen),
    )
    mark_explicitly_ignored(update, context)


async def show_file(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    q = update.callback_query
    await _invalidate_refresh_target(update, context)
    await _safe_answer(q)
    if not _allowed(update, context.bot_data["config"]):
        # OHB2-MANUAL-POLLING-HANDLER-OUTCOME: رفض تفويض مقصود ⇒ نتيجة صريحة.
        _authorization_ignored(update, context)
        return
    try:
        _, conversation_id, gen_raw, index_raw = q.data.split(":", 3)
        gen, index = int(gen_raw), int(index_raw)
    except ValueError:
        await _safe_edit(q, _FILES_EXPIRED)
        mark_explicitly_ignored(update, context)
        return
    # النسخة والاتشاف لازم يطابقوا الحالة الحالية للذاكرة: أي زر قديم (نسخة أقدم)، أو
    # ملف اتشال/اتغير، أو شات مش موجود ⇒ «مش موجود» من غير أي كشف لمحتوى الشات.
    found = _file_cache(context).get(conversation_id, gen)
    if found is None:
        await _safe_edit(q, _FILE_MISSING)
        mark_explicitly_ignored(update, context)
        return
    files, _ = found
    if index >= len(files):
        await _safe_edit(q, _FILE_MISSING)
        mark_explicitly_ignored(update, context)
        return
    path = files[index]
    # OHB2-09-06: قراءة **محدودة** عبر FileService (allowlist + حد صلب + تصنيف نص)،
    # مش `client.read_file` غير المحدود. يمنع تحميل ملف ضخم في الذاكرة.
    content = await _files_service(context).read_preview(conversation_id, path)
    if content.status is not FileStatus.OK:
        # ثنائي/ترميز غير مدعوم/كبير/مش موجود/غير مصرّح ⇒ رسالة واضحة بدل محتوى مشوّه.
        await _safe_edit(q, _bot_file_status_message(content.status, content.error))
        if content.status is FileStatus.UPSTREAM_ERROR:
            mark_ambiguous_external(update, context, "file_preview_upstream_error")
        else:
            mark_explicitly_ignored(update, context)
        return
    body = content.text or ""
    name = path.rsplit("/", 1)[-1] or "file.txt"
    if content.truncated:
        body += "\n\n… (المعاينة مقصوصة — الملف أكبر من حد العرض الآمن.)"
    buffer = io.BytesIO(body.encode("utf-8"))
    try:
        await context.bot.send_document(
            chat_id=q.message.chat_id, document=InputFile(buffer, filename=name)
        )
    except (TelegramError, asyncio.TimeoutError) as exc:
        # OHB2-WP-03 (DEF-004/NEW-DEF-04): فشل تسليم معاينة الملف ⇒ failed_transient.
        log.warning("تعذّر إرسال معاينة الملف (%s)", type(exc).__name__)
        mark_display_failed(update, context, "show_file_display_failed")
        return
    mark_explicitly_ignored(update, context)


# ---------------------------------------------------------------- متصفح الملفات الهرمي
_BINARY_UNAVAILABLE = (
    "الملف ده ثنائي (مثل ZIP أو صورة)، والبوت بيعرض الملفات النصية بس. "
    "تنزيل بايتات ملفات مساحة العمل مش متاح حاليًا عبر تكامل Cloud V1 المدعوم."
)
_NOT_UTF8_UNAVAILABLE = (
    "الملف بترميز غير مدعوم (مش UTF-8)، فمش ممكن معاينته كنص. "
    "تنزيل بايتات الملف مش متاح حاليًا عبر Cloud V1 المدعوم."
)
_TOO_LARGE_UNAVAILABLE = (
    f"الملف أكبر من حد المعاينة النصية الآمن ({MAX_PREVIEW_BYTES // 1024} KiB). "
    "تنزيل بايتات الملف مش متاح حاليًا عبر Cloud V1 المدعوم."
)
_FILES_BROWSER_TOO_LARGE = (
    "قايمة الملفات أكبر من حد التصفح المؤقت الآمن. جرّب شات أصغر أو استخدم قايمة الملفات "
    "من جديد بعد تقليل عدد الملفات."
)
_FILES_LISTING_FAILED = "تعذّر الوصول لقايمة الملفات دلوقتي. جرّب تاني."


def _bot_file_status_message(status: FileStatus, error: str | None = None) -> str:
    """رسالة البوت للملفات غير النصية — لا تقول إن ZIP ممنوع، ولا تدّعي تنزيلًا."""
    if status is FileStatus.BINARY:
        return _BINARY_UNAVAILABLE
    if status is FileStatus.NOT_UTF8:
        return _NOT_UTF8_UNAVAILABLE
    if status is FileStatus.TOO_LARGE:
        return _TOO_LARGE_UNAVAILABLE
    return file_status_message(status, error)


async def _browser_list_files(update, context, q, conversation_id: str):
    """قايمة ملفات المتصفح مع حدود خطأ واضحة؛ المستدعي يُسقط اللقطة القديمة قبل النداء."""
    try:
        return await _files_service(context).list_files(conversation_id)
    except Exception as exc:  # noqa: BLE001 — حدود واجهة: نعرض فشلًا واضحًا بدل حالة قديمة
        log.warning("تعذّر جلب قايمة الملفات (%s)", type(exc).__name__)
        await _safe_edit(q, _FILES_LISTING_FAILED)
        mark_ambiguous_external(update, context, "files_listing_exception")
        return None


def _browser_get(context: ContextTypes.DEFAULT_TYPE, nav: str):
    if not isinstance(nav, str) or not nav:
        return None
    return _browser_cache(context).get(nav)


def _browser_owned(update: Update, state) -> bool:
    return state is not None and state.owner_id == update.effective_user.id


async def _render_browser(q, state, dir_index: int, page: int) -> None:
    if not isinstance(dir_index, int) or dir_index < 0 or dir_index >= len(state.dirs):
        await _safe_edit(q, _FILES_EXPIRED)
        return
    dir_path = state.dirs[dir_index]
    page = state.clamp_page(dir_path, page)
    entries = list(state.page_entries(dir_path, page))
    total_pages = state.page_count(dir_path)
    await _safe_edit(
        q,
        f"📁 {dir_path or '/'}\nصفحة {page + 1}/{total_pages}",
        reply_markup=kb.browser_menu(
            state.nav, dir_index, dir_path, entries, page, total_pages, dir_path != ""
        ),
    )


async def browse_open(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """فتح متصفح الملفات من زر «الملفات» برمز شات قصير (DEF-010-safe)."""
    q = update.callback_query
    await _invalidate_refresh_target(update, context)
    await _safe_answer(q)
    if not _allowed(update, context.bot_data["config"]):
        _authorization_ignored(update, context)
        return
    try:
        token = q.data.split(":", 1)[1]
    except IndexError:
        await _safe_edit(q, _FILES_EXPIRED)
        mark_explicitly_ignored(update, context)
        return
    cache = _browser_cache(context)
    conversation_id = cache.conversation_for(token)
    if not conversation_id:
        await _safe_edit(q, _FILES_EXPIRED)
        mark_explicitly_ignored(update, context)
        return
    cache.invalidate_snapshots(conversation_id)
    listing = await _browser_list_files(update, context, q, conversation_id)
    if listing is None:
        return
    if listing.status is not FileStatus.OK:
        await _safe_edit(q, file_status_message(listing.status, listing.error))
        if listing.status is FileStatus.UPSTREAM_ERROR:
            mark_ambiguous_external(update, context, "files_listing_upstream_error")
        else:
            mark_explicitly_ignored(update, context)
        return
    if not listing.files:
        await _safe_edit(
            q,
            "ما فيهاش ملفات." + _long_id_note(conversation_id),
            reply_markup=_conversation_actions_or_files(
                context,
                conversation_id,
                files_cb=f"fbo:{token}",
                telegram_id=update.effective_user.id,
            ),
        )
        mark_explicitly_ignored(update, context)
        return
    state = cache.put(conversation_id, update.effective_user.id, listing.files)
    if state.nav not in cache:
        await _safe_edit(q, _FILES_BROWSER_TOO_LARGE)
        mark_explicitly_ignored(update, context)
        return
    await _render_browser(q, state, 0, 0)
    mark_explicitly_ignored(update, context)


async def browse_dir(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    q = update.callback_query
    await _invalidate_refresh_target(update, context)
    await _safe_answer(q)
    if not _allowed(update, context.bot_data["config"]):
        _authorization_ignored(update, context)
        return
    try:
        _, nav, raw_dir = q.data.split(":", 2)
        dir_index = int(raw_dir)
    except (ValueError, TypeError):
        await _safe_edit(q, _FILES_EXPIRED)
        mark_explicitly_ignored(update, context)
        return
    state = _browser_get(context, nav)
    if not _browser_owned(update, state):
        await _safe_edit(q, _FILES_EXPIRED)
        mark_explicitly_ignored(update, context)
        return
    await _render_browser(q, state, dir_index, 0)
    mark_explicitly_ignored(update, context)


async def browse_page(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    q = update.callback_query
    await _invalidate_refresh_target(update, context)
    await _safe_answer(q)
    if not _allowed(update, context.bot_data["config"]):
        _authorization_ignored(update, context)
        return
    try:
        _, nav, raw_dir, raw_page = q.data.split(":", 3)
        dir_index, page = int(raw_dir), int(raw_page)
    except (ValueError, TypeError):
        await _safe_edit(q, _FILES_EXPIRED)
        mark_explicitly_ignored(update, context)
        return
    state = _browser_get(context, nav)
    if not _browser_owned(update, state):
        await _safe_edit(q, _FILES_EXPIRED)
        mark_explicitly_ignored(update, context)
        return
    await _render_browser(q, state, dir_index, page)
    mark_explicitly_ignored(update, context)


async def browse_up(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    q = update.callback_query
    await _invalidate_refresh_target(update, context)
    await _safe_answer(q)
    if not _allowed(update, context.bot_data["config"]):
        _authorization_ignored(update, context)
        return
    try:
        _, nav, raw_dir = q.data.split(":", 2)
        dir_index = int(raw_dir)
    except (ValueError, TypeError):
        await _safe_edit(q, _FILES_EXPIRED)
        mark_explicitly_ignored(update, context)
        return
    state = _browser_get(context, nav)
    if not _browser_owned(update, state) or not (0 <= dir_index < len(state.dirs)):
        await _safe_edit(q, _FILES_EXPIRED)
        mark_explicitly_ignored(update, context)
        return
    from .file_browser import parent_path

    parent = parent_path(state.dirs[dir_index])
    await _render_browser(q, state, state.dir_index.get(parent, 0), 0)
    mark_explicitly_ignored(update, context)


async def browse_root(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    q = update.callback_query
    await _invalidate_refresh_target(update, context)
    await _safe_answer(q)
    if not _allowed(update, context.bot_data["config"]):
        _authorization_ignored(update, context)
        return
    try:
        _, nav = q.data.split(":", 1)
    except ValueError:
        await _safe_edit(q, _FILES_EXPIRED)
        mark_explicitly_ignored(update, context)
        return
    state = _browser_get(context, nav)
    if not _browser_owned(update, state):
        await _safe_edit(q, _FILES_EXPIRED)
        mark_explicitly_ignored(update, context)
        return
    await _render_browser(q, state, 0, 0)
    mark_explicitly_ignored(update, context)


async def browse_refresh(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """تحديث اللقطة (ملفات اتضافت/اتشالت) مع البقاء في نفس المجلد إن أمكن."""
    q = update.callback_query
    await _invalidate_refresh_target(update, context)
    await _safe_answer(q)
    if not _allowed(update, context.bot_data["config"]):
        _authorization_ignored(update, context)
        return
    try:
        _, nav, raw_dir = q.data.split(":", 2)
        dir_index = int(raw_dir)
    except (ValueError, TypeError):
        await _safe_edit(q, _FILES_EXPIRED)
        mark_explicitly_ignored(update, context)
        return
    state = _browser_get(context, nav)
    if not _browser_owned(update, state):
        await _safe_edit(q, _FILES_EXPIRED)
        mark_explicitly_ignored(update, context)
        return
    old_dir = state.dirs[dir_index] if 0 <= dir_index < len(state.dirs) else ""
    cache = _browser_cache(context)
    cache.invalidate_snapshots(state.conversation_id)
    listing = await _browser_list_files(update, context, q, state.conversation_id)
    if listing is None:
        return
    if listing.status is not FileStatus.OK:
        await _safe_edit(q, file_status_message(listing.status, listing.error))
        if listing.status is FileStatus.UPSTREAM_ERROR:
            mark_ambiguous_external(update, context, "files_listing_upstream_error")
        else:
            mark_explicitly_ignored(update, context)
        return
    if not listing.files:
        token = _browser_cache(context).token_for(state.conversation_id)
        await _safe_edit(
            q,
            "ما فيهاش ملفات." + _long_id_note(state.conversation_id),
            reply_markup=_conversation_actions_or_files(
                context,
                state.conversation_id,
                files_cb=f"fbo:{token}",
                telegram_id=update.effective_user.id,
            ),
        )
        mark_explicitly_ignored(update, context)
        return
    new_state = cache.put(state.conversation_id, update.effective_user.id, listing.files)
    if new_state.nav not in cache:
        await _safe_edit(q, _FILES_BROWSER_TOO_LARGE)
        mark_explicitly_ignored(update, context)
        return
    await _render_browser(q, new_state, new_state.dir_index.get(old_dir, 0), 0)
    mark_explicitly_ignored(update, context)


async def browse_file(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    q = update.callback_query
    await _invalidate_refresh_target(update, context)
    await _safe_answer(q)
    if not _allowed(update, context.bot_data["config"]):
        _authorization_ignored(update, context)
        return
    try:
        _, nav, raw_dir, raw_file = q.data.split(":", 3)
        dir_index, file_index = int(raw_dir), int(raw_file)
    except (ValueError, TypeError):
        await _safe_edit(q, _FILES_EXPIRED)
        mark_explicitly_ignored(update, context)
        return
    state = _browser_get(context, nav)
    if not _browser_owned(update, state) or not (0 <= dir_index < len(state.dirs)):
        await _safe_edit(q, _FILES_EXPIRED)
        mark_explicitly_ignored(update, context)
        return
    files = state.dir_files.get(state.dirs[dir_index], ())
    if not (0 <= file_index < len(files)):
        await _safe_edit(q, _FILES_EXPIRED)
        mark_explicitly_ignored(update, context)
        return
    path = files[file_index]
    content = await _files_service(context).read_preview(state.conversation_id, path)
    if content.status is not FileStatus.OK:
        await _safe_edit(q, _bot_file_status_message(content.status, content.error))
        if content.status is FileStatus.UPSTREAM_ERROR:
            mark_ambiguous_external(update, context, "file_preview_upstream_error")
        else:
            mark_explicitly_ignored(update, context)
        return
    body = content.text or ""
    name = path.rsplit("/", 1)[-1] or "file.txt"
    if content.truncated:
        body += "\n\n… (المعاينة مقصوصة — الملف أكبر من حد العرض الآمن.)"
    buffer = io.BytesIO(body.encode("utf-8"))
    try:
        await context.bot.send_document(
            chat_id=q.message.chat_id, document=InputFile(buffer, filename=name)
        )
    except (TelegramError, asyncio.TimeoutError) as exc:
        log.warning("تعذّر إرسال معاينة الملف (%s)", type(exc).__name__)
        mark_display_failed(update, context, "browse_file_display_failed")
        return
    mark_explicitly_ignored(update, context)


async def browse_back(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    q = update.callback_query
    await _invalidate_refresh_target(update, context)
    await _safe_answer(q)
    if not _allowed(update, context.bot_data["config"]):
        _authorization_ignored(update, context)
        return
    try:
        _, nav = q.data.split(":", 1)
    except ValueError:
        await _safe_edit(q, _FILES_EXPIRED)
        mark_explicitly_ignored(update, context)
        return
    state = _browser_get(context, nav)
    if not _browser_owned(update, state):
        await _safe_edit(q, _FILES_EXPIRED)
        mark_explicitly_ignored(update, context)
        return
    token = _browser_cache(context).token_for(state.conversation_id)
    await _safe_edit(
        q,
        "رجعت للشات." + _long_id_note(state.conversation_id),
        reply_markup=_conversation_actions_or_files(
            context,
            state.conversation_id,
            files_cb=f"fbo:{token}",
            telegram_id=update.effective_user.id,
        ),
    )
    mark_explicitly_ignored(update, context)


# OHB2-UNSUPPORTED-FILE-SAFE-REJECTION: رسالة الرفض الوحيدة للمرفقات غير المدعومة.
# نص ثابت عربي، **ما بيوعدش** بحفظ/طابور/تسليم، وبيوجّه المستخدم للنص العادي. نسخة
# منفصلة تُستخدم فقط لو استقبال المستندات مفعّل صراحةً (OD-03) — من غير ما نوعد
# بمستند وهو متوقّف.
UNSUPPORTED_ATTACHMENT_TEXT = (
    "نوع الوسيط ده غير مدعوم حاليًا. يمكنك إرسال رسالتك كنص عادي."
)
UNSUPPORTED_ATTACHMENT_DOCUMENT_ENABLED_TEXT = (
    "نوع الوسيط ده غير مدعوم حاليًا. "
    "يمكنك إرسال رسالتك كنص عادي، أو إرسال ملف كمستند (Document) لو محتاج."
)

# OHB2-P0-A2: نصوص رد مسار المرفقات المدعومة (بلا وعد بإرسال — الإرسال مرحلة A3/B).
# OHB2-WP01/DEF-011-C: لا نقول «مستلم» لمجرد الوصول؛ النص ده يُستخدم فقط بعد نجاح
# التخزين المحلي الفعلي (AcceptOutcome.STORED)، ولا يوعد بأي مسار بعيد.
ATTACHMENT_ACCEPTED_TEXT = (
    "تم استلام الملف وحفظه محليًا بشكل مؤقت ✅ — "
    "مش مرفوع لـ OpenHands. ابعت أوامرك (النص المصاحب) خلال 15 دقيقة من أول ملف."
)
ATTACHMENT_DUPLICATE_TEXT = (
    "الملف ده كان متسجل قبل كده ✅ — مفيش نسخة جديدة. "
    "ابعت أوامرك (النص المصاحب) خلال 15 دقيقة من أول ملف."
)
ATTACHMENT_UNSUPPORTED_TYPE_TEXT = (
    "نوع الملف ده غير مسموح. ابعت ملف نصي/مستند مدعوم، أو رسالتك كنص."
)
ATTACHMENT_TOO_LARGE_TEXT = (
    "حجم الملف كبير أوي (الحد الأقصى 3 ميجابايت). ابعت ملف أصغر."
)
# OHB2-REPAIR-PLAN-01/FIX-03: تجاوز سقف الدفعة (عدد الملفات) أو السقف الكلي للتخزين.
ATTACHMENT_QUOTA_TEXT = (
    "وصلت للحد الأقصى لعدد/حجم الملفات في الدفعة دي. ابعت ملفات أقل أو أصغر."
)
ATTACHMENT_AUTH_FAILED_TEXT = (
    "مش قادر أتحقّق من صلاحية الشات دلوقتي. جرّب تاني."
)
# OHB2-LIFE-03: مفتاح إيقاف استقبال المستندات المحلي (ATTACHMENT_DOCUMENT_INTAKE_ENABLED=0).
# رسالة صادقة: استقبال الملفات متوقف، وباقي المسارات (نص/أزرار) شغّالة.
ATTACHMENT_INTAKE_DISABLED_TEXT = (
    "استقبال الملفات متوقف حاليًا. مش بيتم حفظ أو إرسال أي ملف. "
    "ابعت رسالتك كنص عادي."
)
ATTACHMENT_ERROR_TEXT = (
    "تعذّر استلام الملف دلوقتي. جرّب تاني."
)
# OHB2-WP01 Stage 1: سباق إلغاء/حالة أثناء القبول — لا نقول إن الملف اتقبل.
ATTACHMENT_BATCH_CANCELLED_TEXT = (
    "الدفعة دي اتلغت أو اتغيّرت، فمش هينفع نضيف ليها الملف ده. "
    "استخدم /attachments أو ابدأ دفعة جديدة."
)
# R-01: اختيار شات جديد/بحث مستودعات معلّق. last_accessed السابق مش هدف صالح،
# ولازم المستخدم يكمل/يعيد الاختيار قبل أي ملف أو نص مصاحب.
ATTACHMENT_SELECTION_PENDING_TEXT = (
    "اختار شات أول (أو كمّل اختيار الشات الجديد) وبعدين ابعت الملف. الملف مااتحفظش."
)
ATTACHMENT_SELECTION_EXPIRED_TEXT = (
    "انتهت مهلة اختيار الشات. افتح الشات تاني وابعت الملف."
)
ATTACHMENT_TEXT_SELECTION_PENDING_TEXT = (
    "اختار شات أول (أو كمّل اختيار الشات الجديد) وبعدين ابعت النص. النص مااتسجلش."
)
ATTACHMENT_TEXT_SELECTION_EXPIRED_TEXT = (
    "انتهت مهلة اختيار الشات. افتح الشات تاني وابعت النص."
)

# OHB2-P0-A3/D-27..D-30: نصوص ردّ مسار النصّ المصاحب (محلي فقط — لا وعد بإرسال بعيد).
ATTACHMENT_TEXT_RECORDED_TEXT = (
    "وصل ✅ — حفظت النصّ المصاحب مع الملفات المعلّقة."
)
ATTACHMENT_TEXT_AMBIGUOUS_TEXT = (
    "مش قادر أحدّد الملفات المقصودة بالنصّ ده. اختار الشات المطلوب وابعت الملفات والنصّ من جديد."
)
ATTACHMENT_TEXT_EXPIRED_TEXT = (
    "فاتت مهلة الملفات المعلّقة (15 دقيقة). ابعت الملفات تاني مع النصّ المصاحب."
)
# OHB2-P0-A3/D-32 (F1-1a): دفعة **غير محسومة** (نيّة/إرسال معلّق) موجودة ⇒ النصّ محجوب.
ATTACHMENT_TEXT_UNRESOLVED_TEXT = (
    "فيه ملفات معلّقة لسه بتتجهّز للنصّ ده. استنّى شويّة وجرّب تاني، أو افتح شات جديد."
)


def _attachment_display_name(message) -> str | None:
    """اسم الملف المعروض من رسالة تيليجرام (مستند: `file_name`، وإلا None).

    **بيانات وصفية غير موثوقة** — A1 بيطبّعها ويخزّنها كنص وصفة بس (عمرها ما تُستخدم
    كمسار). الصور/الصوت/الفيديو مالهاش اسم ⇒ None.
    """
    document = getattr(message, "document", None)
    if document is not None:
        return getattr(document, "file_name", None)
    return None


def _attachment_declared_size(message) -> int | None:
    """الحجم المُعلَن غير الموثوق من رسالة تيليجرام (`file_size`)، أو None.

    A2 بيطبّعه (`normalize_declared_size`) قبل تمريره لـ A1؛ الحجم الفعلي المُتدفّق
    بيفضل مرجعي في A1.
    """
    for attr in ("document", "audio", "video", "voice", "video_note", "animation"):
        obj = getattr(message, attr, None)
        if obj is not None and getattr(obj, "file_size", None) is not None:
            return obj.file_size
    return None


def _attachment_file_id(message) -> str | None:
    """`file_id` لأكبر ملف في الرسالة (مستند/صور/وسائط)، أو None لو مش متاح."""
    document = getattr(message, "document", None)
    if document is not None and getattr(document, "file_id", None):
        return document.file_id
    photo = getattr(message, "photo", None)
    if photo:
        # آخر عنصر = أكبر مقاس (ترتيب تيليجرام).
        return getattr(photo[-1], "file_id", None)
    for attr in ("audio", "video", "voice", "video_note", "animation"):
        obj = getattr(message, attr, None)
        if obj is not None and getattr(obj, "file_id", None):
            return obj.file_id
    return None


def _attachment_remote_delivery_enabled(context: ContextTypes.DEFAULT_TYPE) -> bool:
    cfg = context.bot_data.get("config")
    return bool(getattr(cfg, "attachment_remote_delivery_enabled", False))


def _attachment_service(context: ContextTypes.DEFAULT_TYPE):
    from .attachments import (
        MAX_ITEMS_PER_BATCH,
        MAX_STAGING_TOTAL_BYTES,
        AttachmentService,
        StagingStore,
    )

    db = context.bot_data["db"]
    store = context.bot_data.get("attachment_store")
    if store is None:
        # OHB2-WP07-DEF011-A (Option B, owner-approved 2026-11-21): enforce the
        # per-batch file cap (10) and the global staged-byte cap (64 MiB) in the
        # single production store. `StagingStore` defaults stay `None`, so no
        # other caller gets implicit enforcement; the 3 MiB per-file cap remains
        # always on. Preserved orphan files still count toward the global cap.
        store = StagingStore(
            db,
            context.bot_data["config"].db_path,
            max_items_per_batch=MAX_ITEMS_PER_BATCH,
            max_total_bytes=MAX_STAGING_TOTAL_BYTES,
            clock=lambda: datetime.now(timezone.utc),
        )
        context.bot_data["attachment_store"] = store
    return AttachmentService(db, store, context.bot_data["client"], _identity_cache(context))


# OHB2-REPAIR-PLAN-01/FIX-02: أقصى عدد تنزيلات مرفقات متزامنة (حصر على مستوى العملية).
MAX_CONCURRENT_DOWNLOADS = 4

# OHB2-REPAIR-PLAN-01/FIX-01: حجم القطعة المقروءة في كل خطوة (بثّ/قراءة محلية).
_DOWNLOAD_CHUNK_BYTES = 64 * 1024

# OHB2-REPAIR-PLAN-01/FIX-02: semaphore التنزيلات المتزامنة، مربوط بحلقة الأحداث
# الجارية (يُعاد إنشاؤه لو تغيّرت الحلقة — آمن مع `asyncio.run` المتكرّر في الاختبارات).
_download_semaphore: "asyncio.Semaphore | None" = None
_download_semaphore_loop = None


def _get_download_semaphore() -> "asyncio.Semaphore":
    global _download_semaphore, _download_semaphore_loop
    loop = asyncio.get_running_loop()
    if _download_semaphore is None or _download_semaphore_loop is not loop:
        _download_semaphore = asyncio.Semaphore(MAX_CONCURRENT_DOWNLOADS)
        _download_semaphore_loop = loop
    return _download_semaphore


def _telegram_httpx_client(context):
    """عميل httpx الفعلي داخل طلب PTB (أو None لو مش متاح/مش متوقّع)."""
    request = getattr(context.bot, "request", None)
    client = getattr(request, "_client", None)
    if client is not None and hasattr(client, "stream"):
        return client
    return None


def _read_local_capped(path: str, max_bytes: int) -> bytes:
    """قراءة ملف محلي (سيرفر Bot API) على قطع بسقف صلب (FIX-01، بلا لمّ الملف كاملًا)."""
    from .attachments import AttachmentTooLargeError

    buf = bytearray()
    with open(path, "rb") as handle:
        while True:
            chunk = handle.read(_DOWNLOAD_CHUNK_BYTES)
            if not chunk:
                break
            if len(buf) + len(chunk) > max_bytes:
                raise AttachmentTooLargeError()
            buf += chunk
    return bytes(buf)


_URI_SCHEME_RE = re.compile(r"^[A-Za-z][A-Za-z0-9+.-]{1,}:")


def _classify_telegram_file_path(file_path: object) -> str:
    """يصنّف `tg_file.file_path` بشكل حتمي مغلق إلى `'url'` أو `'local'`.

    أي URI بمخطط غير `http`/`https` أو `http(s)` مشوّه (مثل `https:/...`، بلا host،
    IPv6 غير مكتمل، بورت غير صالح، مسافات/تحكّم، `//...`، أو بايت NUL) يرفع
    `StagingError` فورًا بلا سقوط لمسار محلي.
    """
    from .attachments import StagingError

    if not isinstance(file_path, str) or not file_path:
        raise StagingError(
            "تنزيل مرفق تيليجرام غير محدود غير متاح (مفيش URL ولا ملف محلي مقيّد)"
        )
    if "\x00" in file_path:
        raise StagingError("مسار ملف تيليجرام غير صالح")
    if file_path.startswith("//"):
        raise StagingError("رابط تنزيل تيليجرام غير صالح")

    lowered = file_path.lower()
    has_http_prefix = lowered.startswith(("http://", "https://"))
    if has_http_prefix or _URI_SCHEME_RE.match(file_path):
        if any(ch.isspace() or ord(ch) < 32 or ord(ch) == 127 for ch in file_path):
            raise StagingError("رابط تنزيل تيليجرام غير صالح")
        try:
            parts = urlsplit(file_path)
            hostname = parts.hostname
            _ = parts.port
        except ValueError as exc:
            raise StagingError("رابط تنزيل تيليجرام غير صالح") from exc
        if parts.scheme.lower() not in ("http", "https") or not has_http_prefix:
            raise StagingError("رابط تنزيل تيليجرام غير صالح أو مخطّط غير مدعوم")
        if not parts.netloc or not hostname:
            raise StagingError("رابط تنزيل تيليجرام غير صالح")
        return "url"

    return "local"


async def _download_attachment_chunks(context, file_id: str, max_bytes: int):
    """مُكرِّر بايتات الملف من تيليجرام بسقف بايت صلب فعلي (FIX-01 / FIX-R04).

    مسارات الاستلام **المقبولة** فقط — كلها بحدّ فعلي على البايتات المستلمة:
    1) **بثّ HTTPX** (المسار الأساسي): من شبكة تيليجرام على قطع عبر عميل httpx
       الموجود في طلب PTB؛ نتوقّف **فورًا** أول ما المجموع يعدّي `max_bytes`.
    2) **قراءة ملف محلي مقيّدة** (سيرفر Bot API محلي/اختبار): على قطع بسقف صلب.

    **مرفوض (fail closed):** أي حالة تانية (بلا URL مع عميل بثّ متاح، أو بلا ملف محلي
    قابل للقراءة، أو URL مشوّه/مخطّط غير http/https) ⇒ `StagingError`. **مابنستخدمش
    `File.download_to_memory` كمسار بديل**: في `python-telegram-bot==22.8` بتلمّ
    **الرد كامل** في الذاكرة وتنادي `out.write(buf)` **مرّة واحدة** ⇒ مش مسار محدود،
    ومايصحّش نعتبره سقفًا صلبًا.
    """
    from .attachments import AttachmentTooLargeError, StagingError

    # FIX-02: الحصر على مستوى التنزيل الفعلي (القراءة كاملة تتم هنا قبل رجوع المُكرِّر).
    async with _get_download_semaphore():
        tg_file = await context.bot.get_file(file_id)
        file_path = getattr(tg_file, "file_path", None)
        kind = _classify_telegram_file_path(file_path)

        if kind == "local":
            # مسار محلي (سيرفر Bot API محلي/اختبار): ملف على القرص ⇒ قراءة مقيّدة.
            if os.path.isfile(file_path):
                try:
                    # DEF-011: القراءة المقيّدة إدخال/إخراج بحت ⇒ في خيط عامل بدل حجب
                    # الحلقة. مفيش قاعدة هنا (مسار + سقف بايت بس).
                    data = await to_thread.run_sync(
                        functools.partial(_read_local_capped, file_path, max_bytes)
                    )
                    return iter([data])
                except AttachmentTooLargeError:
                    raise
                except OSError as exc:  # ملف غير قابل للقراءة ⇒ رفض مغلق (مش فشل صامت)
                    raise StagingError(
                        f"تعذّر قراءة ملف تيليجرام المحلي ({type(exc).__name__})"
                    ) from exc
            # مفيش URL ومفيش ملف محلي قابل للقراءة ⇒ مفيش مسار استلام محدود ⇒ رفض مغلق.
            raise StagingError(
                "تنزيل مرفق تيليجرام غير محدود غير متاح (مفيش URL ولا ملف محلي مقيّد)"
            )

        client = _telegram_httpx_client(context)
        if client is None:
            # مفيش عميل بثّ متاح ⇒ `download_to_memory` غير محدود ⇒ رفض مغلق بدل قبول
            # غير محدود (ما فيهش تبديل صامت لطريقة تنزيل غير محدودة).
            raise StagingError(
                "تنزيل مرفق تيليجرام غير محدود غير متاح (عميل البثّ مش متاح)"
            )

        url = tg_file._get_encoded_url()
        buf = bytearray()
        try:
            async with client.stream("GET", url, headers={"Accept-Encoding": "identity"}) as resp:
                # 3xx إعادة توجيه مش محتوى ⇒ رفض آمن (نفس سياسة `read_file_text_bounded`).
                if 300 <= resp.status_code < 400:
                    raise StagingError(
                        f"رد إعادة توجيه غير متوقّع من تيليجرام (HTTP {resp.status_code})"
                    )
                if resp.status_code >= 400:
                    raise StagingError(f"تنزيل تيليجرام فشل (HTTP {resp.status_code})")
                # ترميز محتوى غير `identity` ⇒ رفض آمن بدل تخزين بايتات مضغوطة (المجموع
                # التراكمي على البايتات الخام هو الضمان).
                raw_encoding = resp.headers.get("content-encoding")
                encoding = raw_encoding.strip().lower() if raw_encoding is not None else ""
                if encoding and encoding != "identity":
                    raise StagingError(f"ترميز محتوى غير متوقّع من تيليجرام ({raw_encoding})")
                async for chunk in resp.aiter_raw():
                    if not chunk:
                        continue
                    if len(buf) + len(chunk) > max_bytes:
                        raise AttachmentTooLargeError()
                    buf += chunk
        except AttachmentTooLargeError:
            raise
        except StagingError:
            raise
        except Exception as exc:  # noqa: BLE001 — أي فشل نقل ⇒ ينتشر (فشل مُسجّل، مش نجاح كاذب)
            raise StagingError(f"تعذّر تنزيل الملف من تيليجرام ({type(exc).__name__})") from exc
        return iter([bytes(buf)])


def _pending_selection_state(db, telegram_id: int):
    """R-01: حالة اختيار شات جديد/بحث مستودعات معلّقة، أو None.

    `last_accessed` وحده لا يكفي: أثناء `newchat`/`reposearch` ممكن يكون لسه محفوظًا
    من شات سابق، لكنه مش اختيار صالح للمرفقات أو النص المصاحب.
    """
    _pending, kind, _title, awaiting_at = db.awaiting_state(telegram_id)
    if kind in ("newchat", "reposearch"):
        return kind, awaiting_at
    return None


async def _reject_pending_selection(
    update: Update, context: ContextTypes.DEFAULT_TYPE, *, for_attachment: bool
) -> bool:
    """R-01: يرفض العملية أثناء اختيار شات معلّق، برسالة واضحة وبلا fallback."""
    db = context.bot_data["db"]
    state = _pending_selection_state(db, update.effective_user.id)
    if state is None:
        return False
    _kind, awaiting_at = state
    if db.awaiting_is_expired(awaiting_at):
        db.clear_awaiting_and_record_outcome(
            update.effective_user.id,
            _update_id(update),
            outbox.now_iso(),
            update_outcomes.EXPLICITLY_IGNORED,
        )
        reply = (
            ATTACHMENT_SELECTION_EXPIRED_TEXT
            if for_attachment
            else ATTACHMENT_TEXT_SELECTION_EXPIRED_TEXT
        )
    else:
        mark_explicitly_ignored(update, context)
        reply = (
            ATTACHMENT_SELECTION_PENDING_TEXT
            if for_attachment
            else ATTACHMENT_TEXT_SELECTION_PENDING_TEXT
        )
    try:
        await update.message.reply_text(reply)
    except Exception as exc:  # noqa: BLE001 — فشل الرد ⇒ فشل مُسجّل، مش نجاح صامت
        record_update_failure(update, context, exc)
        raise
    return True


async def handle_attachment(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """OHB2-P0-A2: قبول آمن لمرفق مدعوم — ربط بمستخدم+محادثة+دفعة، `T0` عند أول ملف.

    المدخل غير موثوق بالكامل. التسلسل (fail-closed):
    - التفويض (`_guard`) ⇒ مستخدم مالك في محادثة خاصة.
    - محادثة مفتوحة/مختارة آخر مرة ⇒ بدونها نرفض (مفيش اختيار = مفيش محادثة مختارة،
      ومفيش إنشاء شات جديد كبديل — البند 6 في R4).
    - تفويض ملكية المحادثة + شاهد الحذف (fail closed) **قبل** أي قبول دائم.
    - الرد **بعد** كتابة النية الدائمة (row-first) ⇒ فشل الرد = فشل مُسجّل (مش نجاح كاذب).

    مفيش إرسال بعيد (A3/B)، ومفيش إنشاء شات، ومفيش لمس لمسار النص.
    """
    if not await _guard(update, context):
        return
    message = update.message
    # OHB2-LIFE-03: مفتاح إيقاف استقبال المستندات المحلي. لو معطّل ⇒ رفض صادق **قبل** أي
    # get_file/تنزيل/صف/ملف/نداء OpenHands/سجل outbox. ما بيعطّلش مسارات النص/الأزرار.
    cfg = context.bot_data.get("config")
    if cfg is not None and not getattr(cfg, "attachment_document_intake_enabled", True):
        try:
            await message.reply_text(ATTACHMENT_INTAKE_DISABLED_TEXT)
        except Exception as exc:  # noqa: BLE001 — فشل الرد ⇒ فشل مُسجّل (مش نجاح صامت)
            record_update_failure(update, context, exc)
            raise
        mark_explicitly_ignored(update, context)
        return
    telegram_id = update.effective_user.id
    db = context.bot_data["db"]
    update_id = _update_id(update)

    # R-01: اختيار شات جديد/بحث معلّق ⇒ last_accessed القديم مش هدف صالح.
    if await _reject_pending_selection(update, context, for_attachment=True):
        return

    # محادثة مفتوحة/مختارة آخر مرة: مفيش اختيار ⇒ رفض (مفيش fallback).
    conversation_id = db.get_last_accessed_conversation(telegram_id)
    if not conversation_id:
        try:
            await message.reply_text(
                "افتح شات الأول (من القائمة) وابعت الملف جواه، عشان نعرف نبعته فين."
            )
        except Exception as exc:  # noqa: BLE001 — فشل الرد ⇒ فشل مُسجّل، مش نجاح صامت
            record_update_failure(update, context, exc)
            raise
        mark_explicitly_ignored(update, context)
        return

    file_id = _attachment_file_id(message)
    display_name = _attachment_display_name(message)
    declared_size = _attachment_declared_size(message)
    if not file_id:
        # رسالة مرفق بلا ملف قابل للتنزيل ⇒ رفض آمن (بلا قبول دائم).
        try:
            await message.reply_text(ATTACHMENT_UNSUPPORTED_TYPE_TEXT)
        except Exception as exc:  # noqa: BLE001
            record_update_failure(update, context, exc)
            raise
        mark_explicitly_ignored(update, context)
        return

    from .attachments import AcceptOutcome

    service = _attachment_service(context)
    # FIX-01: سقف البايت الصلب = سقف الملف في طبقة الـ staging (مصدر واحد للحقيقة).
    max_bytes = service.store.max_bytes

    async def _chunks_factory():
        return await _download_attachment_chunks(context, file_id, max_bytes)

    now = datetime.now(timezone.utc)
    try:
        result = await service.accept(
            telegram_id=telegram_id,
            conversation_id=conversation_id,
            display_name=display_name,
            declared_size=declared_size,
            update_id=update_id,
            now=now,
            chunks_factory=_chunks_factory,
        )
    except Exception as exc:  # noqa: BLE001 — فشل غير متوقّع ⇒ فشل مُسجّل (مش نجاح كاذب)
        record_update_failure(update, context, exc)
        raise

    # A caption on a single stored document can be dispatched immediately. Albums
    # deliberately wait for the following text so all items share one batch.
    caption = getattr(message, "caption", None)
    if (
        result.outcome is AcceptOutcome.STORED
        and result.batch_id
        and isinstance(caption, str)
        and caption.strip()
        and not getattr(message, "media_group_id", None)
        and _attachment_remote_delivery_enabled(context)
    ):
        caption_validation = validate_accompanying_text(caption)
        if caption_validation.eligible:
            if await _send_prompt(
                update,
                context,
                conversation_id,
                caption_validation.normalized,
                attachment_batch_id=result.batch_id,
            ):
                return

    # اختيار الرسالة حسب النتيجة. الرد **بعد** النية الدائمة (row-first).
    stage_value = result.stage.value if result.stage is not None else None
    if result.outcome is AcceptOutcome.STORED:
        reply = ATTACHMENT_ACCEPTED_TEXT
    elif result.outcome is AcceptOutcome.ACCEPTED:
        # اتقبل بثبات بس البايتات ماتخزّنتش (حجم/نوع/سقف فعلي) ⇒ نقول الحقيقة للمستخدم.
        if stage_value == "rejected_size":
            reply = ATTACHMENT_TOO_LARGE_TEXT
        elif stage_value == "rejected_quota":
            reply = ATTACHMENT_QUOTA_TEXT
        elif stage_value in ("rejected_type", "rejected_name"):
            reply = ATTACHMENT_UNSUPPORTED_TYPE_TEXT
        else:
            reply = ATTACHMENT_ERROR_TEXT
    elif result.outcome is AcceptOutcome.REJECTED:
        if stage_value == "rejected_size":
            reply = ATTACHMENT_TOO_LARGE_TEXT
        elif stage_value == "rejected_quota":
            reply = ATTACHMENT_QUOTA_TEXT
        elif stage_value == "rejected_selection":
            reply = ATTACHMENT_SELECTION_PENDING_TEXT
        elif stage_value == "rejected_batch":
            reply = ATTACHMENT_BATCH_CANCELLED_TEXT
        else:
            reply = ATTACHMENT_UNSUPPORTED_TYPE_TEXT
    elif result.outcome is AcceptOutcome.AUTH_FAILED:
        reply = ATTACHMENT_AUTH_FAILED_TEXT
    elif result.outcome is AcceptOutcome.DUPLICATE:
        # إعادة تسليم لتحديث اتقبل قبل كده (حاجز التكرار group=-1 عادةً بيوقفها قبل هنا):
        # مفيش عنصر جديد ⇒ نقول الحقيقة (متسجل قبل كده) بدل ادّعاء قبول جديد، وبلا لمس
        # النتيجة الدائمة (`duplicate_completed` اتكتبت ذرّيًّا جوّه الكتابة) — F-4.
        reply = ATTACHMENT_DUPLICATE_TEXT
    else:
        reply = ATTACHMENT_ERROR_TEXT

    try:
        await message.reply_text(reply)
    except Exception as exc:  # noqa: BLE001 — فشل الرد ⇒ فشل مُسجّل (مش نجاح كاذب)
        record_update_failure(update, context, exc)
        raise

    # الرد نجح. النتيجة الدائمة اتكتبت ذرّيًّا مع القبول (durable_intent_recorded)؛
    # مسارات الرفض بلا قبول دائم ⇒ تجاهل صريح (مؤهّل للإقرار). أي فشل تخزين بعد القبول
    # بيسيب العنصر `pending` (يتكنس في A4) — النتيجة الدائمة تفضل `durable_intent_recorded`
    # (دليل دائم موجود) فما بنكتبش فوقها.
    if result.outcome in (AcceptOutcome.REJECTED, AcceptOutcome.AUTH_FAILED):
        mark_explicitly_ignored(update, context)


async def handle_unsupported_attachment(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> None:
    """يرفض المرفقات/الوسائط غير المدعومة برسالة واحدة، **بدون أي أثر جانبي**.

    المدخل غير موثوق: **ما بننزّلش** ملف (`get_file`/تنزيل)، **ما بنحفظش** ولا معرّف ملف
    ولا مسار ولا تعليق (caption)، **ما بنسجّلش** أي بيانات، **ما بنعملش** نداء OpenHands،
    **ما بننشئش** شات، **ما بنحطّش** برومت في الصندوق، **وما بنعدّلش** رسالة المستخدم.

    فشل إرسال الرد **مايتحوّلش** لنجاح كاذب: بنسجّل فشل التحديث (غير مؤهّل للإقرار) ونعيد
    رفع الاستثناء لمعالج أخطاء PTB (نفس سياسة الأخطاء القائمة). النجاح ⇒ `explicitly_ignored`
    (مفيش نية دائمة)، مثل باقي مسارات القراءة/التنقّل.
    """
    if not await _guard(update, context):
        return
    cfg = context.bot_data.get("config")
    intake_enabled = bool(
        cfg is not None and getattr(cfg, "attachment_document_intake_enabled", False)
    )
    text = (
        UNSUPPORTED_ATTACHMENT_DOCUMENT_ENABLED_TEXT
        if intake_enabled
        else UNSUPPORTED_ATTACHMENT_TEXT
    )
    try:
        await update.message.reply_text(text)
    except Exception as exc:  # noqa: BLE001 — فشل الرد ⇒ فشل مُسجّل، مش نجاح صامت
        record_update_failure(update, context, exc)
        raise
    mark_explicitly_ignored(update, context)


async def handle_unmatched_update(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> None:
    """الـ fallback: يسجّل `explicitly_ignored` لأي تحديث **مفيش له handler مطابق**.

    مسجَّل كـ `TypeHandler(Update)` في **آخر** group 0 (أدنى أولوية) ⇒ بيتنادى **بس** لو
    محدش قبله (ولا أي group تانية) تعامل مع التحديث (مفيش handler مطابق فعلاً).

    قواعد السلامة (D1):
    - **ما بيكتبش فوق نتيجة محفوظة**: لو التحديث شاف handler فعلي (أو معالج أخطاء) وسجّل
      نتيجة (نجاح/فشل/تجاهل/غموض) ⇒ `update_outcome` بترجّع قيمة ⇒ بنخرج فورًا.
    - **ما بيحوّلش استثناء لتجاهل**: الـ fallback ما بيتنادىش أصلًا لو handler مطابق رفع
      استثناء (PTB بيروح لمعالج الأخطاء ⇒ `record_update_failure`)، ولا بيكتب نتيجة لمفيش
      `update_id` صالح.
    - **مكرّر** (`dedupe_update` في group -1 ⇒ `ApplicationHandlerStop`) ⇒ الـ fallback ما
      بيشتغلش خالص.

    النتيجة: تحديث مفيش له handler (زي رسالة نوع مش مدعوم، أو `callback_query` بـ pattern مش
    مطابق) بيتسجّل «مُتجاهَل صريح» ⇒ **مؤهّل للإقرار** (مايحجبش الحدّ للأبد)، **بدون** أي أثر
    جانبي خارجي (مفيش إرسال، مفيش نداء OpenHands).
    """
    update_id = _update_id(update)
    db = context.bot_data.get("db") if getattr(context, "bot_data", None) else None
    if update_id is None or db is None:
        return
    try:
        if db.update_outcome(update_id) is not None:
            return  # فيه نتيجة محفوظة (نجاح/فشل/تجاهل) ⇒ ممنوع نكتب فوقها
        db.mark_update_outcome(
            update_id, outbox.now_iso(), update_outcomes.EXPLICITLY_IGNORED
        )
    except Exception as exc:  # noqa: BLE001 — تعذّر التسجيل ⇒ غير مؤهّل (آمن، fail-closed)
        log.warning(
            "تعذّر تسجيل تجاهل تحديث غير مطابق (%s): %s", update_id, type(exc).__name__
        )


def _text_target_conversation_ids(db, telegram_id: int) -> frozenset[str]:
    """OHB2-DEF001: المحادثات **الموجودة** اللي النصّ العادي ممكن يتبعت لها فعلًا (مجموعة أوسع آمنة).

    نفس مصادر الهدف اللي بيستخدمها `handle_text` للإرسال: المحادثة المحفوظة في حالة `reply`
    و`last_accessed` (الهدف الافتراضي، وهو كمان بديل `reply` المنتهية). `newchat`/`reposearch`
    ما بتبعتش لمحادثة موجودة أصلًا ⇒ مجموعة فاضية. مفيش استنتاج من الأحدث/الطوابع/النص؛ ولو
    فيه شك بنوسّع المجموعة (الحجب أوسع) بدل ما نضيّقها.
    """
    pending, kind, _title, _awaiting_at = db.awaiting_state(telegram_id)
    if kind in ATTACHMENT_BLOCKING_SELECTION_KINDS:
        return frozenset()
    targets: set[str] = set()
    if kind == "reply" and pending:
        targets.add(pending)
    last_target = db.get_last_accessed_conversation(telegram_id)
    if last_target:
        targets.add(last_target)
    return frozenset(targets)


async def _handle_accompanying_text(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> bool:
    """OHB2-P0-A3/D-27/D-29/D-30: يربط النصّ المصاحب بدفعة واحدة بالضبط (محلي فقط).

    ترجّع **True** لو تعاملت مع التحديث (نيّة متينة أو رفض نهائي مسجّل)، و**False** لو
    التحديث مالوش علاقة بدفعة معلّقة (يمشي لمسار البرومت العادي زي ما هو).

    السياسة (fail-closed، D-29/D-32/D-34 — محدَّثة بـOHB2-DEF001-FINAL):
    - **`NONE` مُتحقَّق** (لا دفعة ذات صلة بالمالك بعد استنفاد كل الفحوص) ⇒ False (سلوك A0/A2).
    - **دفعة غير محسومة** (`intent_recorded`/`dispatching`/`uncertain`) في **محادثة النصّ
      المستهدفة** ⇒ **تحجب** البرومت العادي (فشل مغلق). دفعة في محادثة أخرى لنفس المالك لا
      تحجب. الارتباط غير الموثوق (محادثة فارغة/دليل هوية مفقود أو متعارض) يفشل مغلقًا على
      نطاق المالك. الرفض نهائي مؤهّل للإقرار.
    - **دفعة حيّة واحدة بالضبط** ⇒ نصّ **مؤهّل** (D-28) ⇒ نيّة متينة (`intent_recorded` + النصّ +
      دليل الهوية + `durable_intent_recorded`) ذرّيًّا؛ نصّ **غير مؤهّل** ⇒ `rejected_ineligible`.
    - **أكثر من دفعة حيّة في المحادثات المستهدفة**، أو **دفعة حيّة لمحادثة مستهدفة مختلفة عن
      الاختيار**، أو **لا اختيار**، أو **اختيار لمحادثة مختلفة**، أو **شاهد حذف** ⇒ **غموض ⇒
      فشل مغلق**: `rejected_ineligible` (نهائي) + ردّ توضيحي. **مفيش** ربط بأحدث دفعة،
      **مفيش** استبدال محادثة، **مفيش** تحويل لبرومت عادي.
    - **دفعة `pending` منتهية في المحادثات المستهدفة** (بلا حيّة) ⇒ `rejected_ineligible`
      (لا إحياء/لا تحويل تلقائي).
    - **دفعة نهائية** (`delivered`/`expired`/`rejected`/`failed`) **في المحادثات المستهدفة**
      ⇒ **فشل مغلق (D-34)**: `TERMINAL_UNPROVEN` عند غياب دليل هوية الرسالة، و
      `TERMINAL_ASSOCIATED` عند وجوده ⇒ كلاهما `rejected_ineligible` (لا سقوط لمسار
      البرومت/`_send_prompt`/`outbox`، ولا تحويل/إحياء تلقائي). غياب دليل الهوية **ليس**
      دليلًا على رسالة جديدة. دفعة نهائية في محادثة أخرى لا تحجب.

    **محلي فقط:** لا نداء بعيد، ولا صفّ `outbox`، ولا إرسال. «إعادة التحقّق» (D-26) = هوية الاختيار
    + ملكية تيليجرام (المستخدم نفسه مالك الحالة والدفعة) + الربط بالضبط + صلاحية الدفعة + شاهد
    الحذف — كلها محليًّا.
    """
    message = update.message
    text = getattr(message, "text", None)
    if not isinstance(text, str):
        return False
    db = context.bot_data["db"]
    telegram_id = update.effective_user.id
    now_dt = datetime.now(timezone.utc)
    now_iso = now_dt.isoformat()

    # تصنيف صريح (D-32/D-34): مصدر قرار واحد. أي عطل في القاعدة ⇒ استثناء ⇒ فشل مسجَّل غير مؤهّل.
    # الهوية القانونية للرسالة تُمرَّر للتصنيف لتمييز الحالة النهائية المرتبطة عن غير المُثبَتة.
    routing = db.classify_attachment_routing(
        telegram_id,
        now_iso=now_iso,
        chat_id=getattr(update.effective_chat, "id", None),
        message_id=getattr(message, "message_id", None),
        # OHB2-DEF001: دفعة غير محسومة تحجب النصّ الموجَّه لمحادثتها فقط، مش المالك كله.
        target_conversation_ids=_text_target_conversation_ids(db, telegram_id),
    )
    state = routing.state

    if state is AttachmentRoutingState.NONE:
        # `NONE` مُتحقَّق فقط: لا دفعة ذات صلة بالمالك ⇒ البرومت العادي كما هو (A0/A2)،
        # رَهينةً بفحوص الاختيار/الملكية/المحادثة المستقلة في `handle_text` بعده.
        return False

    if state in (
        AttachmentRoutingState.TERMINAL_ASSOCIATED,
        AttachmentRoutingState.TERMINAL_UNPROVEN,
    ):
        # OHB2-P0-A3/D-34: نصّ **مرتبط** بدفعة نهائية أو **غير مُثبَت** الارتباط بها ⇒ فشل مغلق.
        # لا سقوط لمسار البرومت/`_send_prompt`/`outbox`، ولا تحويل/إحياء/استبدال/تخمين. غياب
        # دليل الهوية **ليس** دليلًا على رسالة جديدة. رفض نهائي مؤهّل للإقرار (`REJECTED_INELIGIBLE`).
        await _reject_accompanying_text(
            update, context, ATTACHMENT_TEXT_AMBIGUOUS_TEXT, reason="terminal_unproven"
        )
        return True

    if state is AttachmentRoutingState.UNRESOLVED:
        # دفعة/دفعات غير محسومة (نيّة/إرسال معلّق) ⇒ تحجب البرومت العادي (D-32/F1-1a).
        await _reject_accompanying_text(
            update, context, ATTACHMENT_TEXT_UNRESOLVED_TEXT, reason="unresolved_batch"
        )
        return True

    if state is AttachmentRoutingState.MULTI_LIVE:
        # غموض في المحادثات المستهدفة (أكثر من دفعة حيّة) ⇒ فشل مغلق.
        await _reject_accompanying_text(
            update, context, ATTACHMENT_TEXT_AMBIGUOUS_TEXT, reason="multi_batch"
        )
        return True

    if state is AttachmentRoutingState.EXPIRED_PENDING:
        # دفعة/دفعات `pending` **منتهية** بس ⇒ لا إحياء ولا تحويل تلقائي (D-29 بند 5).
        await _reject_accompanying_text(
            update, context, ATTACHMENT_TEXT_EXPIRED_TEXT, reason="expired_batch"
        )
        return True

    if state is AttachmentRoutingState.CANCELLED:
        # الإلغاء الصريح (`pending` أو `intent_recorded` — OHB2-DEF001-FINAL) لا يحجب
        # البرومت العادي؛ تكرار تسليم نصّ النيّة الملغاة بيرجع TERMINAL_ASSOCIATED قبل هنا.
        return False

    # state is AttachmentRoutingState.LIVE — دفعة حيّة واحدة بالضبط.
    batch = routing.live_batches[0]
    # R-01: لو المستخدم بدأ اختيار شات جديد/بحث، النصّ ده مايتحولش لدفعة قديمة.
    if await _reject_pending_selection(update, context, for_attachment=False):
        return True
    selected_cid = db.get_last_accessed_conversation(telegram_id)
    if not selected_cid or selected_cid != batch.conversation_id:
        # لا هدف، أو هدف مختلف عن دفعة النصّ ⇒ لا ربط/لا استبدال (فشل مغلق).
        await _reject_accompanying_text(
            update, context, ATTACHMENT_TEXT_AMBIGUOUS_TEXT, reason="selection_mismatch"
        )
        return True

    # شاهد الحذف (fail-closed): شات محذوف ⇒ لا نيّة (فشل مغلق، بلا تفصيل).
    try:
        if db.is_deleted(batch.conversation_id):
            await _reject_accompanying_text(
                update, context, ATTACHMENT_TEXT_AMBIGUOUS_TEXT, reason="deleted"
            )
            return True
    except Exception as exc:  # noqa: BLE001 — تعذّر فحص الحذف ⇒ فشل مغلق مسجَّل (غير مؤهّل)
        record_update_failure(update, context, exc)
        raise

    validation = validate_accompanying_text(text)
    if not validation.eligible:
        await _reject_accompanying_text(
            update, context, ATTACHMENT_TEXT_AMBIGUOUS_TEXT,
            reason=f"text_{validation.eligibility.value}",
        )
        return True

    if _attachment_remote_delivery_enabled(context):
        consume = None
        pending_cid, pending_kind = db.get_awaiting(telegram_id)
        if pending_cid == batch.conversation_id and pending_kind in ("reply", "route"):
            consume = (telegram_id, pending_kind)
        await _send_prompt(
            update,
            context,
            batch.conversation_id,
            validation.normalized,
            consume_awaiting=consume,
            attachment_batch_id=batch.batch_id,
        )
        return True

    # نيّة محلية متينة (ذرّية). أي عطل تقني ⇒ فشل مسجَّل (غير مؤهّل)، مش رفض نهائي.
    try:
        batch_id = db.record_attachment_intent(
            batch.batch_id,
            telegram_id=telegram_id,
            conversation_id=batch.conversation_id,
            intent_text=validation.normalized,
            now=now_iso,
            update_id=_update_id(update),
            chat_id=getattr(update.effective_chat, "id", None),
            message_id=getattr(message, "message_id", None),
        )
    except AttachmentSelectionPending:
        # R-01: الاختيار اتغيّر بعد الفحص وقبل المعاملة ⇒ رفض واضح، بلا ربط بالدفعة القديمة.
        await _reject_accompanying_text(
            update,
            context,
            ATTACHMENT_TEXT_SELECTION_PENDING_TEXT,
            reason="selection_pending",
        )
        return True
    except Exception as exc:  # noqa: BLE001 — عطل قاعدة ⇒ فشل تقني مُسجَّل (fail-closed)
        record_update_failure(update, context, exc)
        raise

    if batch_id is None:
        # غيّر حالته/سباق حالة/تكرار تحديث ⇒ مفيش نيّة جديدة. لو التحديث اتسجّل قبل كده
        # (duplicate_completed) النتيجة موجودة ⇒ نقفل بهدوء. غير كده ⇒ رفض نهائي (fail-closed).
        uid = _update_id(update)
        if uid is not None and db.update_outcome(uid) is not None:
            return True
        await _reject_accompanying_text(
            update, context, ATTACHMENT_TEXT_AMBIGUOUS_TEXT, reason="intent_race"
        )
        return True

    # النيّة الدائمة اتكتبت (النتيجة `durable_intent_recorded` ذرّيًّا جوّه). الرد **بعد**
    # الالتزام (row-first) ⇒ فشل الرد = فشل مُسجَّل (مش نجاح كاذب).
    try:
        await message.reply_text(ATTACHMENT_TEXT_RECORDED_TEXT)
    except Exception as exc:  # noqa: BLE001 — فشل الرد ⇒ فشل مُسجَّل، مش نجاح صامت
        record_update_failure(update, context, exc)
        raise
    return True


async def _reject_accompanying_text(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
    reply: str,
    *,
    reason: str,
) -> None:
    """D-30: يثبّت رفضًا نهائيًّا `rejected_ineligible` **قبل** ردّ أفضل-جهد واحد.

    **الترتيب:** (1) النتيجة الدائمة تُـcommit أولًا؛ (2) محاولة ردّ واحدة أفضل-جهد. لو الردّ
    فشل **بعد** الالتزام، **ما بنحوّلش** الرفض النهائي لفشل قابل لإعادة المحاولة (مفيش exactly-once
    ولا تسليم مضمون للردّ). نافذة الفشل الموثّقة: انهيار بين الالتزام والردّ ⇒ قد يُفقَد الردّ
    (القرار `rejected_ineligible` يفضل ثابتًا ومؤهّلًا للإقرار).
    """
    db = context.bot_data["db"]
    try:
        db.record_rejected_ineligible(
            now=outbox.now_iso(), update_id=_update_id(update), reason=reason
        )
    except Exception as exc:  # noqa: BLE001 — تعذّر تثبيت النتيجة ⇒ غير مؤهّل (fail-closed)
        record_update_failure(update, context, exc)
        raise
    try:
        await update.message.reply_text(reply)
    except Exception as exc:  # noqa: BLE001 — ردّ أفضل-جهد: الرفض الدائم يفضل ثابتًا
        log.warning(
            "تعذّر إرسال ردّ الرفض (%s) — النتيجة الدائمة محفوظة (best-effort، بلا exactly-once)",
            type(exc).__name__,
        )


async def _reply_no_routing_target(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """يرفض نصًّا عاديًّا بدون هدف مختار — بلا إنشاء شات أو اختيار شات آخر."""
    mark_explicitly_ignored(update, context)
    await update.message.reply_text(
        "مفيش شات محدد. افتح شات من القائمة أو استخدم /start أو /chat الأول، "
        "وبعدها ابعت رسالتك."
    )


async def handle_text(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not await _guard(update, context):
        return
    db = context.bot_data["db"]
    telegram_id = update.effective_user.id
    # OHB2-P0-A3/D-29: فرع النصّ المصاحب **قبل** أي مسار برومت عادي (وقبل فحص انتهاء الحالة)
    # عشان نصّ قد يخصّ دفعة معلّقة ما يتسرّبش لمسار البرومت/الـ outbox. الفحص **محلي فقط**
    # (بلا نداء بعيد)؛ وبيرجّع True لو تعامل مع التحديث (نيّة متينة أو رفض نهائي).
    if await _handle_accompanying_text(update, context):
        return
    # P1 (OHB2-ONE-SHOT-CRASH): قراءة **بدون استهلاك**. الحالات لمرة واحدة (reply/newchat/
    # reposearch) بتتستهلك **ذرّيًا مع كتابة السجل الدائم** جوه
    # add_or_group_outbox/add_creation_job (أو consume_one_shot_awaiting لبحث المستودعات)
    # ⇒ مفيش نافذة بين استهلاك الحالة وكتابة العمل يضيع فيها البرومت لو العملية ماتت.
    # الحالات لمرة واحدة (reply/newchat/reposearch) هي الوحيدة الباقية بعد إزالة route.
    pending, kind, title, awaiting_at = db.awaiting_state(telegram_id)
    last_target = db.get_last_accessed_conversation(telegram_id)
    # الحالات لمرة واحدة (newchat/reposearch) لسه ليها مهلة. `reply` استثناء: لو انتهت
    # مهلته، الهدف المختار المحفوظ (`last_accessed`) يفضل هو الافتراضي.
    if kind in ("newchat", "reposearch") and db.awaiting_is_expired(awaiting_at):
        # حالة منتهية: نمسحها ونسجّل «تجاهل صريح» **ذرّيًّا** (نفس سلوك `take_awaiting`
        # القديم، بدون استهلاك مسبق). OHB2-WP-07 (DEF-013): المسح والنتيجة في معاملة واحدة
        # (`clear_awaiting_and_record_outcome`) — قبل كده كان المسح يـcommit لوحده، فعطل بين
        # الكتابتين كان يسيب حالة ممسوحة بلا نتيجة ⇒ إعادة التسليم تقع في الفرع العام.
        db.clear_awaiting_and_record_outcome(
            telegram_id, _update_id(update), outbox.now_iso(),
            update_outcomes.EXPLICITLY_IGNORED,
        )
        await update.message.reply_text(
            "انتهت مهلة التوجيه. افتح الشات تاني وابعت برومتك."
        )
        # البرومت **مااتنفّذش** عمدًا (الحالة منتهية) ⇒ تجاهل صريح (مفيش نية دائمة معلّقة).
        return
    if kind == "reply" and pending and db.awaiting_is_expired(awaiting_at):
        # اختيار محادثة سابقة انتهت مهلته، لكن آخر شات مختار محفوظ ⇒ نكمل عليه بدل
        # إجبار المستخدم على /start أو إعادة الفتح.
        if last_target:
            await _send_prompt(
                update, context, last_target, update.message.text,
                consume_awaiting=(telegram_id, "reply"),
                consume_expired=True,
                routing_target_required=True,
            )
        else:
            db.clear_awaiting_and_record_outcome(
                telegram_id, _update_id(update), outbox.now_iso(),
                update_outcomes.EXPLICITLY_IGNORED,
            )
            await update.message.reply_text(
                "انتهت مهلة اختيار الشات. افتح الشات تاني وابعت برومتك."
            )
        return
    if kind == "reply" and pending:
        await _send_prompt(
            update, context, pending, update.message.text,
            consume_awaiting=(telegram_id, "reply"),
        )
    elif kind == "newchat":
        await _start_new_chat(
            update, context, pending, update.message.text,
            consume_awaiting=(telegram_id, "newchat"),
        )
    elif kind == "reposearch":
        query = update.message.text.strip()
        sent = await update.message.reply_text("اختار مستودع للشات الجديد:\nبحث: " + query)
        # OHB2-WP-03 (DEF-003): لو `_show_repos` رجعت False (رفض 4xx متوقّع) **ما
        # نستهلكش** حالة البحث ⇒ الحالة تفضل قابلة لإعادة المحاولة (الفشل التشغيلي 5xx
        # بيرفع من جوه `_show_repos` فينشر ولا يوصل هنا). ده يمنع فقد حالة `reposearch`
        # عند 4xx. النجاح ⇒ نستهلك ونأكّد «معالَج» في معاملة واحدة.
        if not await _show_repos(_MessageAdapter(sent), context, page=0, query=query):
            # مفيش نيّة دائمة اتكتبت (مفيش سجل عمل) والرد اتعرض ⇒ تجاهل صريح مؤهّل للإقرار
            # (بدل `outcome=None` اللي كان بيحجب الحدّ)، والحالة تفضل قائمة.
            mark_explicitly_ignored(update, context)
            return
        # P1: نستهلك حالة البحث **بعد** ما القايمة تتبعت (عطل قبل كده ⇒ إعادة التسليم تعيد
        # التنفيذ؛ قايمة مكرّرة غير ضارة)، والاستهلاك + علامة «معالَج» في معاملة واحدة.
        if not db.consume_one_shot_awaiting(
            telegram_id, "reposearch", _update_id(update), outbox.now_iso()
        ):
            # OHB2-WP-03 (DEF-003): الحالة اتغيّرت/انتهت/مستهلكة بين القراءة والاستهلاك ⇒
            # مفيش نتيجة ⇒ تجاهل صريح (بدل `outcome=None`).
            uid = _update_id(update)
            if uid is not None and db.update_outcome(uid) is None:
                mark_explicitly_ignored(update, context)
    elif last_target:
        # الافتراضي الدائم: أي نص عادي بعد اختيار شات يروح لآخر شات مفتوح/مختار.
        await _send_prompt(
            update, context, last_target, update.message.text,
            routing_target_required=True,
        )
    else:
        await _reply_no_routing_target(update, context)


async def attachments_list(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """/attachments — يعرض دفعات المرفقات الخاصة بالمالك (بيانات وصفية فقط).

    OHB2-WP01/OD-01: القايمة موجودة عشان الـclearance يكون **بمعرّف دفعة محدّد**، مش
    تخمين/أحدث دفعة. لا تعرض نصّ النيّة ولا أي مسار ملف.
    """
    if not await _guard(update, context):
        return
    db = context.bot_data["db"]
    batches = db.list_attachment_batches_for_owner(update.effective_user.id)
    if not batches:
        await update.message.reply_text("مفيش دفعات مرفقات محفوظة.")
        mark_explicitly_ignored(update, context)
        return
    lines = ["📎 دفعات المرفقات:"]
    for batch in batches:
        lines.append(
            f"• {batch.batch_id} | الحالة: {batch.status} | المحادثة: {batch.conversation_id}"
        )
    lines.append("للإخلاء الصريح لدفعة expired/rejected: /attachments_clear <batch_id> confirm")
    lines.append("لإلغاء دفعة pending أو intent_recorded واحدة: /attachments_cancel <batch_id> confirm")
    await update.message.reply_text("\n".join(lines))
    mark_explicitly_ignored(update, context)


async def attachments_clear(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """/attachments_clear <batch_id> confirm — clearance صريح لدفعة واحدة.

    OHB2-WP01/OD-01 Option C: لا يمسح terminal block تلقائيًا، ولا يمسّ أي حالة
    توجيه/اختيار. فقط `expired`/`rejected` بعد فحص ملكية/حالة دائم. النجاح لا يُعلن قبل
    commit.
    """
    if not await _guard(update, context):
        return
    args = list(context.args or [])
    if len(args) != 2 or args[1].strip().lower() != "confirm":
        await update.message.reply_text(
            "الاستخدام: /attachments_clear <batch_id> confirm\n"
            "الإخلاء مسموح فقط لدفعة expired أو rejected."
        )
        mark_explicitly_ignored(update, context)
        return
    batch_id = args[0].strip()
    if not batch_id:
        await update.message.reply_text(
            "الاستخدام: /attachments_clear <batch_id> confirm"
        )
        mark_explicitly_ignored(update, context)
        return
    db = context.bot_data["db"]
    try:
        result = db.clear_attachment_terminal_batch(
            update.effective_user.id,
            batch_id,
            now=outbox.now_iso(),
            update_id=_update_id(update),
        )
    except Exception:
        # لا ردّ نجاح عند فشل القاعدة؛ PTB/record_update_failure يسجّل الفشل غير المؤهّل.
        raise
    messages = {
        "cleared": "تم إخلاء الدفعة دي صراحةً. لو فيه دفعات نهائية تانية غير مُخلّاة، هتفضل محجوبة.",
        "already_cleared": "الدفعة دي متخلّية بالفعل؛ مفيش تغيير.",
        "not_found": "مفيش دفعة بالمعرّف ده لهذا المالك.",
        "not_eligible": "الإخلاء مسموح فقط لدفعة expired أو rejected.",
        "duplicate": "التحديث ده اتعالج قبل كده؛ مفيش تغيير.",
    }
    await update.message.reply_text(messages.get(result, "تعذّر إخلاء الدفعة."))
    if result in ("not_found", "not_eligible"):
        mark_explicitly_ignored(update, context)


async def attachments_cancel(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """/attachments_cancel <batch_id> confirm — إلغاء دفعة `pending` واحدة.

    OHB2-WP01 Stage 1: لا يمسح اختيار آخر شات، ولا يحذف/ينقل أي ملف أو صف أو دليل هوية.
    النجاح لا يُعلن قبل commit؛ الأخطاء تُرفع بلا ردّ نجاح.
    """
    if not await _guard(update, context):
        return
    args = list(context.args or [])
    if len(args) != 2 or args[1].strip().lower() != "confirm":
        await update.message.reply_text(
            "الاستخدام: /attachments_cancel <batch_id> confirm\n"
            "الإلغاء مسموح فقط لدفعة pending أو intent_recorded."
        )
        mark_explicitly_ignored(update, context)
        return
    batch_id = args[0].strip()
    if not batch_id:
        await update.message.reply_text(
            "الاستخدام: /attachments_cancel <batch_id> confirm"
        )
        mark_explicitly_ignored(update, context)
        return
    service = _attachment_service(context)
    try:
        result = await service.cancel_pending_batch(
            telegram_id=update.effective_user.id,
            batch_id=batch_id,
            now=outbox.now_iso(),
            update_id=_update_id(update),
        )
    except Exception:
        # لا ردّ نجاح عند فشل القاعدة/المخزن؛ PTB/record_update_failure يسجّل الفشل.
        raise
    messages = {
        "cancelled": "اتلغت معالجة الدفعة. الملفات والبيانات محفوظة محليًا ومش هتتحذف تلقائيًا.",
        "already_cancelled": "الدفعة دي ملغاة بالفعل؛ مفيش تغيير.",
        "not_found": "مفيش دفعة بالمعرّف ده لهذا المالك.",
        "not_eligible": "الإلغاء مسموح فقط لدفعة pending أو intent_recorded.",
        "duplicate": "التحديث ده اتعالج قبل كده؛ مفيش تغيير.",
    }
    await update.message.reply_text(messages.get(result, "تعذّر إلغاء الدفعة."))
    if result in ("not_found", "not_eligible"):
        mark_explicitly_ignored(update, context)


async def _send_prompt(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
    conversation_id: str,
    text: str,
    title: str | None = None,
    consume_awaiting: tuple[int, str] | None = None,
    *,
    routing_target_required: bool = False,
    consume_expired: bool = False,
    attachment_batch_id: str | None = None,
) -> bool:
    """يسجّل البرومت في الصندوق (بثبات) قبل أي إرسال — بلا أي ردّ فوري.

    OHB2-R3: مفيش إقرار لكل رسالة. الرسائل المتتالية بتتجمّع في دفعة واحدة (نافذة
    2 ثانية مثبّتة على أول رسالة)، والتأكيد الوحيد ("تم الإرسال بنجاح") بيتبعت بعد
    تأكيد التسليم لـ OpenHands وبيتحذف فورًا.
    """
    if not text.strip():
        # نص فاضي/مسافات ⇒ مفيش نية دائمة ⇒ تجاهل صريح (مفيش إعادة معالجة لاحقة).
        mark_explicitly_ignored(update, context)
        return False
    db = context.bot_data["db"]
    chat_id = update.effective_chat.id
    # OHB2-DEF001: فحص **عند الإرسال** على المحادثة الفعلية المستلمة للنصّ (مش المجموعة
    # الأوسع اللي استخدمها التصنيف المبكّر) ⇒ نيّة غير محسومة لنفس المحادثة ما تتجاوزش
    # لو الهدف اتغيّر بين التصنيف والإرسال. أي عطل قاعدة ⇒ فشل مسجَّل غير مؤهّل (fail-closed).
    try:
        blocked = db.blocking_unresolved_attachment_batches(
            update.effective_user.id, {conversation_id}
        )
        if attachment_batch_id is not None:
            blocked = [batch for batch in blocked if batch.batch_id != attachment_batch_id]
        target_blocked = bool(blocked)
    except Exception as exc:  # noqa: BLE001 — تعذّر الفحص ⇒ لا إرسال، فشل مسجَّل
        record_update_failure(update, context, exc)
        raise
    if target_blocked:
        await _reject_accompanying_text(
            update, context, ATTACHMENT_TEXT_UNRESOLVED_TEXT,
            reason="unresolved_batch_target",
        )
        return False
    # F-1: الشات المتشاهد ممنوع من أي تفاعل — نرفض **قبل** تسجيل أي برومت. مسار البوت
    # ده بينادي `reengage=True` (من غير client_ref)، واللي طبقة القاعدة بتعتبره إعادة
    # تفاعل صريح (بيشيل الشاهد). فلو الشات اتحذف محليًا بعد ما التوجيه اتفتح (سباق)،
    # لازم نرفض هنا بدل ما نحيي الشات — ده فرض F-1 على مسار الإرسال.
    # SW-01: «متشاهد» بتتقرّر من **نجاح** القراءة بس. أي فشل قراءة (عابر بعد استنفاد
    # المحاولات المحدودة، أو دائم) **بيطلع** للمستدعي ⇒ مفيش رسالة حذف كاذبة، ومفيش رجوع
    # عادي كأن البرومت اتحفظ. الفشل العابر (BUSY/LOCKED) بس هو اللي بيُعاد محدودًا.
    deleted = await _is_deleted_with_retry(db, conversation_id)
    if deleted:
        # شاهد الحذف قد يكون 'deleting' (غير مؤكّد) مش حذفًا نهائيًا. نمسح الهدف
        # المحفوظ فقط لو الحذف البعيد مؤكّد؛ غير كده نسيب التوجيه كما هو.
        if db.remote_deletion_state(conversation_id) == db.REMOTE_CONFIRMED:
            try:
                db.clear_unavailable_selection(update.effective_user.id, conversation_id)
            except Exception:  # noqa: BLE001 — الحذف مؤكّد؛ فشل المسح لا يُعلن نجاحًا
                log.exception(
                    "تعذّر مسح هدف التوجيه المحذوف %s ذرّيًّا", conversation_id
                )
        await update.message.reply_text(
            "الشات ده اتحذف — مش ممكن نبعت له رسايل. افتح شات تاني."
        )
        mark_explicitly_ignored(update, context)
        return False
    if attachment_batch_id is not None:
        try:
            attachments = db.list_attachment_items(attachment_batch_id)
            if not attachments:
                raise ValueError("empty attachment batch")
            lines = [text.rstrip(), "", "Attached files (uploaded to the sandbox):"]
            for index, attachment in enumerate(attachments, 1):
                lines.append(
                    "- "
                    + agent_files.build_remote_path(
                        conversation_id,
                        attachment_batch_id,
                        index,
                        attachment.display_name,
                    )
                )
            text = "\n".join(lines)
        except Exception as exc:  # noqa: BLE001 — local metadata/path failure is fail-closed
            record_update_failure(update, context, exc)
            await update.message.reply_text(
                "تعذّر تجهيز المرفقات للإرسال. جرّب تاني أو ألغِ الدفعة."
            )
            return False
    # نسجّل 'pending' قبل ما نبدأ أي إرسال، عشان البرومت مايضيعش لو العملية اتقطعت.
    # OHB2-R3: الرسائل المتتالية داخل نافذة 2 ثانية (من أول رسالة) تتجمّع في نفس سجل
    # الصندوق؛ الردّ الصريح يظل دليلًا أقوى ويعمل حتى خارج النافذة.
    # P1: بنمرّر `update_id` عشان تسجيل «معالَج» يحصل **ذرّيًا مع** كتابة السجل الدائم (نفس
    # المعاملة) ⇒ لو العملية ماتت قبل الكتابة، الحاجز مايتسجّلش ⇒ إعادة التسليم بتنفّذ (مفيش
    # فقد)؛ ولو اتكتب، إعادة التسليم مكرّرة ⇒ تتخطّى (مفيش ازدواج). القيمة 0 معناها إن
    # التحديث ده اتسجّل للتوّ (فوز بسباق تزامن) ⇒ مانبعثش تأكيد كاذب، اللي فاز بيتأكد.
    expected_routing = (
        (update.effective_user.id, conversation_id)
        if routing_target_required
        else None
    )
    message = getattr(update, "message", None)
    reply_to = getattr(message, "reply_to_message", None)
    caption = getattr(message, "caption", None)
    # The attachment update itself is already marked processed by the group=-1
    # dedupe gate. Passing its update_id here would make acceptance a no-op.
    outbox_update_id = (
        None
        if attachment_batch_id is not None
        and isinstance(caption, str)
        and caption.strip()
        else _update_id(update)
    )
    try:
        out_id = db.add_or_group_outbox(
            conversation_id, chat_id, text, outbox.now_iso(), reengage=True,
            update_id=outbox_update_id, consume_awaiting=consume_awaiting,
            telegram_message_id=getattr(message, "message_id", None),
            reply_to_message_id=getattr(reply_to, "message_id", None),
            expected_routing=expected_routing,
            consume_expired=consume_expired,
            block_on_attachment_state=update.effective_user.id,
            attachment_batch_id=attachment_batch_id,
        )
    except AttachmentStateChangedAtAcceptance:
        # OHB2-DEF001-POST-AUDIT (F-5): an attachment batch became blocking in the target
        # conversation after the early classification. The outbox transaction rolled back
        # (no row, no consumed awaiting state); reject instead of dispatching the prompt.
        await _reject_accompanying_text(
            update, context, ATTACHMENT_TEXT_UNRESOLVED_TEXT,
            reason="attachment_state_changed_at_acceptance",
        )
        return False
    if out_id == 0:
        # OHB2-WP-03 (DEF-003): `out_id == 0` may mean a duplicate update, an expired/
        # consumed one-shot state, a deleted target, or (F-07) a routing target that
        # changed at the acceptance boundary. Never report acceptance for the latter.
        routing_changed = False
        selection_cleared = False
        if routing_target_required:
            last = db.get_last_accessed_conversation(update.effective_user.id)
            if last is None:
                # R-02: a concurrent clear-to-None is a real routing change, not a
                # duplicate/no-op. It must not disappear into a silent ignore.
                selection_cleared = True
            else:
                routing_changed = last != conversation_id
        uid = _update_id(update)
        already_recorded = uid is not None and db.update_outcome(uid) is not None
        if uid is not None and not already_recorded:
            mark_explicitly_ignored(update, context)
        if not already_recorded and selection_cleared:
            await update.message.reply_text(
                "الشات المختار اتغيّر أو اتشال قبل حفظ رسالتك. "
                "افتح الشات تاني وابعت رسالتك."
            )
        elif not already_recorded and routing_changed:
            await update.message.reply_text(
                "تغيّر الشات المختار قبل حفظ رسالتك. ابعتها تاني للشات الجديد."
            )
        elif attachment_batch_id is not None and not already_recorded:
            await update.message.reply_text(
                "تعذّر تجهيز المرفقات للإرسال. جرّب تاني أو ألغِ الدفعة."
            )
        return False
    # TASK 55 (C): ترتيب القايمة بيتغيّر بعد البرومت ⇒ نبطّل كاش القايمة.
    context.bot_data.pop("list_cache", None)
    # OHB2-CHAT-NEW-PROMPT-ASYNC-OLD-REPLY-CLEANUP: البرومبت اتقبل بثبات خلاص ⇒
    # جدولة حذف الرد القديم (الداشبورد + «عرض كامل») كمهمة غير حاجبة. الدالة لا
    # تنتظر ولا ترفع: أي فشل جدولة/حذف لا يمسّ الإرسال.
    _schedule_old_reply_cleanup(
        context, chat_id, conversation_id,
        exclude_ids=(getattr(message, "message_id", None),),
    )
    # OHB2-R3: مفيش إقرار لكل رسالة/جزء. الدفعة بتتجمّع 2 ثانية وبعدها بيتبعت
    # **تأكيد واحد عابر** ("تم الإرسال بنجاح") بعد تأكيد التسليم الفعلي، وبيتحذف فورًا.
    worker = context.bot_data.get("outbox_worker")
    if worker is not None:
        # worker واحد مالك؛ بنوقّظه بدل ما نعمل task جديد لكل برومت.
        worker.wake()
    return True


# OHB2-F06/D4 — DEPRECATED / TEST-ONLY: مش نقطة دخول وقت تشغيل.
# التسليم الفعلي في الإنتاج بيمرّ عبر `OutboxWorker` (طابور الصندوق). الغلاف ده بقى
# للاختبارات والتوثيق التاريخي بس. **مايتحذفش** ومينفعش يتغيّر توقيعه بلا قرار مالك جديد.
async def _deliver_outbox(client, db, bot, outbox_id: int) -> None:
    await outbox.deliver_outbox(client, db, bot, outbox_id)


async def outbox_recover(app) -> None:
    await outbox.outbox_recover(app)


async def creation_recover(app) -> None:
    await outbox.creation_recover(app)


async def start_new_chat(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    q = update.callback_query
    await _invalidate_refresh_target(update, context)
    await _safe_answer(q)
    if not _allowed(update, context.bot_data["config"]):
        # OHB2-MANUAL-POLLING-HANDLER-OUTCOME: رفض تفويض مقصود ⇒ نتيجة صريحة.
        _authorization_ignored(update, context)
        return
    await _show_repos(q, context, page=0, query="", user_id=update.effective_user.id)
    # OHB2-WP-07 (NEW-DEF-03 / NAV-05): مسح حالة الانتظار + النتيجة الدائمة في **معاملة
    # واحدة**، **بعد** `_show_repos` عمدًا: هي بترفع `OperationalApiFailure` على فشل
    # تشغيلي (5xx/429/بلا كود). لو المسح+النتيجة حصلوا قبلها، كان التحديث يتسجّل
    # `explicitly_ignored` (مؤهّل للإقرار) ثم يفشل التشغيل ⇒ فشل يتحوّل لنجاح ويُحجب
    # الحدّ. هنا: الفشل التشغيلي يرفع قبل أي كتابة ⇒ `record_update_failure` يسجّل فشلًا
    # غير مؤهّل (fail-closed)، والقاعدة ما بتتلمسش.
    context.bot_data["db"].clear_awaiting_and_record_outcome(
        update.effective_user.id, _update_id(update), outbox.now_iso(),
        update_outcomes.EXPLICITLY_IGNORED,
    )


_NAV_EXPIRED = "القايمة دي انتهت، افتح «شات جديد» من القائمة تاني."
_FILES_EXPIRED = "قايمة الملفات دي قديمة، افتح «الملفات» من الشات تاني."
_FILE_MISSING = "الملف مش موجود، افتح قايمة الملفات تاني."


def _repo_nav(context: ContextTypes.DEFAULT_TYPE, user_id: int) -> dict:
    return context.bot_data.setdefault("repo_nav", {}).get(user_id) or {}


async def repos_page(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    q = update.callback_query
    await _invalidate_refresh_target(update, context)
    await _safe_answer(q)
    if not _allowed(update, context.bot_data["config"]):
        # OHB2-MANUAL-POLLING-HANDLER-OUTCOME: رفض تفويض مقصود ⇒ نتيجة صريحة.
        _authorization_ignored(update, context)
        return
    try:
        _, gen_raw, page_raw = q.data.split(":", 2)
        gen, page = int(gen_raw), int(page_raw)
    except ValueError:
        await _safe_edit(q, _NAV_EXPIRED, reply_markup=kb.main_menu())
        mark_explicitly_ignored(update, context)
        return
    nav = _repo_nav(context, update.effective_user.id)
    if nav.get("gen") != gen:  # زر من قايمة أقدم
        await _safe_edit(q, _NAV_EXPIRED, reply_markup=kb.main_menu())
        mark_explicitly_ignored(update, context)
        return
    await _show_repos(q, context, page=page, query=nav.get("query", ""), user_id=update.effective_user.id)
    mark_explicitly_ignored(update, context)


async def repo_search_prompt(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    q = update.callback_query
    await _invalidate_refresh_target(update, context)
    await _safe_answer(q)
    if not _allowed(update, context.bot_data["config"]):
        # OHB2-MANUAL-POLLING-HANDLER-OUTCOME: رفض تفويض مقصود ⇒ نتيجة صريحة.
        _authorization_ignored(update, context)
        return
    context.bot_data["db"].set_awaiting_and_record_outcome(
        update.effective_user.id, "", "reposearch",
        _update_id(update), outbox.now_iso(), update_outcomes.DURABLE_COMPLETED,
    )
    await _safe_edit(q, "ابعت كلمة للبحث في المستودعات.")


async def _show_repos(
    q, context: ContextTypes.DEFAULT_TYPE, page: int, query: str, user_id: int | None = None
) -> bool:
    """يعرض قايمة المستودعات. يرجّع True لو عرض القايمة (أو «مفيش نتايج»)، وFalse لو
    رفض 4xx متوقّع (رسالة الخطأ اتعرضت ورجعنا عاديًّا).

    OHB2-WP-03 (DEF-003): الفشل **التشغيلي** (5xx/429/بلا كود) يفضل ينتشر
    (`_raise_if_operational_api_failure`) زي ما هو؛ القيمة الراجعة بتفرّق بس الرفض
    المتوقّع عن النجاح عشان مسار `reposearch` ما يستهلكش حالة المستخدم عند 4xx.
    """
    client = context.bot_data["client"]
    if user_id is None:
        user_id = context.bot_data["config"].owner_id
    try:
        repos = await client.search_repositories(query=query)
    except ApiError as exc:
        await _safe_edit(q, error_text(exc))
        # OHB2-SW-07: فشل بحث المستودعات التشغيلي (5xx/429/بلا كود) ينتشر بعد عرض
        # الرسالة بدل ما يتحوّل لإتمام ناجح؛ رفض 4xx المتوقّع يرجّع عادي (False).
        await _raise_if_operational_api_failure(exc)
        return False
    start = page * REPOS_PAGE_SIZE
    chunk = repos[start : start + REPOS_PAGE_SIZE]
    if not chunk:
        await _safe_edit(
            q,
            "ما لقيتش مستودعات. تقدر تبدأ شات بدون مستودع.",
            reply_markup=kb.repos_empty_menu(),
        )
        return True
    # الأسماء الكاملة والبحث بيتخزّنوا هنا؛ الأزرار بتحمل رقم النسخة والفهرس بس (حد 64 بايت).
    gen = context.bot_data["repo_gen"] = context.bot_data.get("repo_gen", 0) + 1
    context.bot_data.setdefault("repo_nav", {})[user_id] = {
        "gen": gen,
        "query": query,
        "names": [r.get("full_name") or "" for r in repos],
    }
    has_more = len(repos) > start + REPOS_PAGE_SIZE
    title = "اختار مستودع للشات الجديد:" + (f"\nبحث: {query}" if query else "")
    await _safe_edit(
        q, title, reply_markup=kb.repositories_menu(chunk, page, has_more, gen, start=start)
    )
    return True


async def pick_repo(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    q = update.callback_query
    await _invalidate_refresh_target(update, context)
    await _safe_answer(q)
    if not _allowed(update, context.bot_data["config"]):
        # OHB2-MANUAL-POLLING-HANDLER-OUTCOME: رفض تفويض مقصود ⇒ نتيجة صريحة.
        _authorization_ignored(update, context)
        return
    try:
        _, gen_raw, idx_raw = q.data.split(":", 2)
        gen, idx = int(gen_raw), int(idx_raw)
    except ValueError:
        await _safe_edit(q, _NAV_EXPIRED, reply_markup=kb.main_menu())
        mark_explicitly_ignored(update, context)
        return
    nav = _repo_nav(context, update.effective_user.id)
    names = nav.get("names") or []
    if nav.get("gen") != gen or not 0 <= idx < len(names) or not names[idx]:
        await _safe_edit(q, _NAV_EXPIRED, reply_markup=kb.main_menu())
        mark_explicitly_ignored(update, context)
        return
    repo = names[idx]
    context.bot_data["db"].set_awaiting_and_record_outcome(
        update.effective_user.id, repo, "newchat",
        _update_id(update), outbox.now_iso(), update_outcomes.DURABLE_COMPLETED,
    )
    await _safe_edit(q, f"المستودع: {repo}\nابعت البرومت اللي عايز تبدأ بيه الشات (بعد 10 دقايق من غير رد هتتلغي).")


async def new_chat_no_repo(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """شات جديد من غير مستودع (المهمة OHB2: إنشاء شات بمستودع أو بدونه)."""
    q = update.callback_query
    await _invalidate_refresh_target(update, context)
    await _safe_answer(q)
    if not _allowed(update, context.bot_data["config"]):
        # OHB2-MANUAL-POLLING-HANDLER-OUTCOME: رفض تفويض مقصود ⇒ نتيجة صريحة.
        _authorization_ignored(update, context)
        return
    context.bot_data["db"].set_awaiting_and_record_outcome(
        update.effective_user.id, None, "newchat",
        _update_id(update), outbox.now_iso(), update_outcomes.DURABLE_COMPLETED,
    )
    await _safe_edit(
        q,
        "شات من غير مستودع.\nابعت البرومت اللي عايز تبدأ بيه الشات (بعد 10 دقايق من غير رد هتتلغي).",
    )


async def _start_new_chat(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
    repo: str | None,
    text: str,
    consume_awaiting: tuple[int, str] | None = None,
) -> None:
    if not text.strip():
        mark_explicitly_ignored(update, context)
        return
    db = context.bot_data["db"]
    chat_id = update.effective_chat.id
    # نسجّل طلب الشات الجديد (بثبات) قبل أي POST بدء، عشان مايضيعش لو العملية اتقطعت.
    # P1: `update_id` ⇒ تسجيل «معالَج» **ذرّيًا مع** كتابة السجل الدائم (نفس المعاملة).
    # P1: `consume_awaiting` ⇒ استهلاك حالة `newchat` **في نفس المعاملة** (مفيش نافذة فقد).
    # القيمة 0 معناها إن نفس التحديث اتسجّل للتوّ (فوز بسباق تزامن) ⇒ مانبدأش شات تاني
    # ولا نأكّد تأكيد كاذب.
    job_id = db.add_creation_job(
        chat_id, repo, text, outbox.now_iso(),
        update_id=_update_id(update), consume_awaiting=consume_awaiting,
    )
    if job_id == 0:
        # OHB2-WP-03 (DEF-003): زي `_send_prompt` — إمّا سباق تزامن (الفائز سجّل النتيجة
        # الدائمة ذرّيًّا) أو حالة `newchat` اتغيّرت/انتهت/مستهلكة ⇒ مفيش نيّة دائمة ولا
        # نتيجة ⇒ نسجّل «تجاهل صريح» بدل `outcome=None` (اللي كان بيحجب حدّ الإقرار).
        uid = _update_id(update)
        if uid is not None and db.update_outcome(uid) is None:
            mark_explicitly_ignored(update, context)
        return
    await update.message.reply_text("وصل ✅ جاري بدء شات جديد.")
    worker = context.bot_data.get("creation_worker")
    if worker is not None:
        worker.wake()


async def _create_chat(context: ContextTypes.DEFAULT_TYPE, chat_id: int, repo: str | None, text: str) -> None:
    """مسار متزامن مباشر (للاستخدام من الاختبارات): يسجّل job وينفّذه فوراً.

    (الحماية الذرّية لحدّ الإلغاء بتحصل جوه `_start_conversation`: CAS 'pending'/'claimed'
    ⇒ 'starting' قبل الـ POST، فأي شطب متزامن يوقف الإرسال الفعلي.)
    """
    client = context.bot_data["client"]
    db = context.bot_data["db"]
    bot = context.bot
    job_id = db.add_creation_job(chat_id, repo, text, outbox.now_iso())
    job = db.get_creation_job(job_id)
    await outbox._start_conversation(
        client, db, bot, job, context.bot_data["config"].openhands_base_url
    )
    # TASK 55 (C): بعد نجاح بدء الشات، ترتيب القايمة اتغيّر ⇒ نبطّل كاش القايمة.
    context.bot_data.pop("list_cache", None)


# ------------------------------------------------ manual outbox reconciliation
# أوامر المالك فقط لمراجعة/حل سجلات الصندوق الغامضة. كلها بتمر بـ _guard أولاً.
#
# مرجع السجل لازم يحدّد النوع صراحةً: "prompt:<id>" أو "creation:<id>". السبب إن
# جدولي outbox و creation_jobs معرّفاتهم الرقمية ممكن تتقاطع (1 في الاتنين)، فمرجع
# رقمي مجرّد كان يقدر يختار السجل الغلط. المرجع لازم يحل لجدول واحد وسجل واحد بس،
# وأي مرجع ناقص/غير صالح/غامض بيفشل مقفول (fail closed) من غير أي تغيير في الحالة.
_TERMINAL_OUTBOX = {"sent", "failed", "discarded"}
_TERMINAL_CREATION = {"done", "failed", "discarded"}

_REF_TYPES = {
    "prompt": ("outbox", "برومت"),
    "creation": ("creation", "طلب شات"),
}


def _safe_ts(value: str | None) -> str:
    """طابع زمني آمن للعرض (تاريخ + ساعة بدون كسور، وبدون أي بيانات حساسة)."""
    if not value:
        return "?"
    text = str(value).replace("T", " ")
    return text[:16]


def _parse_ref(token: str | None) -> tuple[str, int] | None:
    """يحلّل مرجع "<type>:<id>" لـ (نوع، معرّف). None لو ناقص/غير صالح/غامض.

    - النوع لازم يكون بالضبط "prompt" أو "creation" (بدون اختلاف حالة).
    - المعرّف لازم صحيح موجب.
    - أي مرجع رقمي مجرّد (بدون نوع) مرفوض عشان مايختارش جدول بالغلط.
    """
    if not token:
        return None
    raw = token.strip()
    if ":" not in raw:
        return None
    type_raw, _, id_raw = raw.partition(":")
    if type_raw not in _REF_TYPES:
        return None
    id_raw = id_raw.strip()
    if not id_raw.isdigit():
        return None
    value = int(id_raw)
    if value <= 0:
        return None
    return (type_raw, value)


def _get_record(db, ref: tuple[str, int]):
    """يرجّع السجل من الجدول اللي المرجع بيحدّده بالظبط (مش بحث في الاتنين)."""
    kind, rid = ref
    if kind == "prompt":
        return db.get_outbox(rid)
    return db.get_creation_job(rid)


def _outbox_usage(name: str) -> str:
    return f"استخدام: /{name} <prompt:id | creation:id> — مثال: /{name} prompt:3"


async def outbox_list(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """/outbox — عرض محدود للسجلات غير المنتهية (بدون نص البرومت أو أي أسرار)."""
    if not await _guard(update, context):
        return
    db = context.bot_data["db"]
    items = db.list_open_outbox()
    jobs = db.list_open_creation_jobs()
    lines = ["📤 صندوق الصادر (غير المنتهي):"]
    if not items:
        lines.append("• مفيش برومتات معلّقة.")
    for item in items:
        lines.append(
            f"• prompt:{item.id} | الحالة: {item.status} | محاولات: {item.attempts} "
            f"| آخر تحديث: {_safe_ts(item.updated_at)}"
        )
    lines.append("🆕 طلبات شات جديد (غير المنتهية):")
    if not jobs:
        lines.append("• مفيش طلبات معلّقة.")
    for job in jobs:
        lines.append(
            f"• creation:{job.id} | الحالة: {job.status} | محاولات: {job.attempts} "
            f"| آخر تحديث: {_safe_ts(job.updated_at)}"
        )
    await update.message.reply_text("\n".join(lines))
    mark_explicitly_ignored(update, context)


async def outbox_status(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """/outbox_status <prompt:id|creation:id> — تفاصيل سجل واحد بدون نص/أسرار."""
    if not await _guard(update, context):
        return
    db = context.bot_data["db"]
    args = list(context.args or [])
    ref = _parse_ref(args[0] if args else None)
    if ref is None:
        await update.message.reply_text(_outbox_usage("outbox_status"))
        mark_explicitly_ignored(update, context)
        return
    kind, rid = ref
    record = _get_record(db, ref)  # الجدول محدد بالنوع — مفيش بحث في الاتنين
    if record is None:
        await update.message.reply_text(f"مفيش سجل بالمعرّف {kind}:{rid}.")
        mark_explicitly_ignored(update, context)
        return
    if kind == "prompt":
        await update.message.reply_text(
            f"برومت prompt:{record.id}\n"
            f"الحالة: {record.status}\n"
            f"المحادثة: {record.conversation_id}\n"
            f"محاولات: {record.attempts}\n"
            f"آخر خطأ: {record.error or '—'}\n"
            f"آخر تحديث: {_safe_ts(record.updated_at)}"
        )
        mark_explicitly_ignored(update, context)
        return
    await update.message.reply_text(
        f"طلب شات creation:{record.id}\n"
        f"الحالة: {record.status}\n"
        f"المستودع: {record.repo or '—'}\n"
        f"معرّف المهمة: {record.task_id or '—'}\n"
        f"المحادثة: {record.conversation_id or '—'}\n"
        f"محاولات: {record.attempts}\n"
        f"آخر خطأ: {record.error or '—'}\n"
        f"آخر تحديث: {_safe_ts(record.updated_at)}"
    )
    mark_explicitly_ignored(update, context)


async def outbox_discard(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """/outbox_discard <prompt:id|creation:id> confirm — يتخلّص من سجل (نهائي). idempotent."""
    if not await _guard(update, context):
        return
    db = context.bot_data["db"]
    args = list(context.args or [])
    ref = _parse_ref(args[0] if args else None)
    if ref is None:
        await update.message.reply_text(_outbox_usage("outbox_discard"))
        mark_explicitly_ignored(update, context)
        return
    kind, rid = ref
    label = _REF_TYPES[kind][1]
    if len(args) < 2 or args[1].strip().lower() != "confirm":
        await update.message.reply_text(
            f"تأكيد مطلوب: /outbox_discard {kind}:{rid} confirm\n"
            "ده هيعلّم السجل 'discarded' (نهائي) من غير أي إعادة إرسال."
        )
        mark_explicitly_ignored(update, context)
        return
    record = _get_record(db, ref)  # الجدول محدد بالنوع — مفيش بحث في الاتنين
    if record is None:
        await update.message.reply_text(f"مفيش سجل بالمعرّف {kind}:{rid}.")
        mark_explicitly_ignored(update, context)
        return
    terminal = _TERMINAL_OUTBOX if kind == "prompt" else _TERMINAL_CREATION
    if record.status in terminal:
        await update.message.reply_text(
            f"{label} {kind}:{rid} خلاص في حالة نهائية ({record.status}) — مفيش تغيير."
        )
        mark_explicitly_ignored(update, context)
        return
    # OHB2-N10-28C: شطب **ذرّي** مع حدّ إلغاء واضح. الشطب بيتنفّذ بس لو لسه مؤهّل قبل
    # الإرسال (pending/claimed). لو الـ POST ممكن يكون بدأ (sending/unknown) ما بنشطبش
    # وما بندّعيش إلغاء — بنبلّغ إن الإلغاء غير مؤكد ونسيب السجل للاستعلام/التسوية.
    if kind == "prompt":
        outcome = db.discard_outbox(rid, outbox.now_iso(), "اتشال يدوياً")
    else:
        outcome = db.discard_creation_job(rid, outbox.now_iso(), "اتشال يدوياً")
    if outcome == "discarded":
        log.info("discard: ref=%s:%s status=discarded", kind, rid)
        await update.message.reply_text(f"تم تعليم {label} {kind}:{rid} كـ 'discarded'.")
        mark_durable_completed(update, context)
        return
    if outcome == "not_confirmed":
        # الشطب بعد ما الـ POST ممكن يكون بدأ ⇒ مفيش ادّعاء إلغاء (C2 Case 3) — النتيجة
        # غامضة (الـ POST ممكن يكون اتنفّذ) ⇒ غير مؤهّلة.
        await update.message.reply_text(
            f"{label} {kind}:{rid} ممكن يكون بدأ الإرسال بالفعل — الإلغاء غير مؤكد.\n"
            "استعلم عن الحالة من الموقع، ولو مش متأكد استخدم /outbox_status أو /outbox_mark_sent."
        )
        mark_ambiguous_external(update, context, "outbox_discard_not_confirmed")
        return
    # بين القراءة والشطب حد تاني حسم السجل (نهائي) ⇒ مفيش تغيير.
    current = _get_record(db, ref)
    status_now = current.status if current is not None else "؟"
    await update.message.reply_text(
        f"{label} {kind}:{rid} خلاص في حالة نهائية ({status_now}) — مفيش تغيير."
    )
    mark_explicitly_ignored(update, context)


async def outbox_mark_sent(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """/outbox_mark_sent <prompt:id|creation:id> confirm — تأكيد المالك إن العملية الغامضة نجحت."""
    if not await _guard(update, context):
        return
    db = context.bot_data["db"]
    args = list(context.args or [])
    ref = _parse_ref(args[0] if args else None)
    if ref is None:
        await update.message.reply_text(_outbox_usage("outbox_mark_sent"))
        mark_explicitly_ignored(update, context)
        return
    kind, rid = ref
    label = _REF_TYPES[kind][1]
    if len(args) < 2 or args[1].strip().lower() != "confirm":
        await update.message.reply_text(
            f"تأكيد مطلوب: /outbox_mark_sent {kind}:{rid} confirm\n"
            "ده تأكيد منك إن العملية نجحت فعلاً (مش إثبات من OpenHands). "
            "مش هيعيد أي إرسال، بس بيقفل السجل."
        )
        mark_explicitly_ignored(update, context)
        return
    record = _get_record(db, ref)  # الجدول محدد بالنوع — مفيش بحث في الاتنين
    if record is None:
        await update.message.reply_text(f"مفيش سجل بالمعرّف {kind}:{rid}.")
        mark_explicitly_ignored(update, context)
        return
    if record.status == "unknown":
        # 'unknown' → حالة نهائية (sent/done): تفضل نهائية ومستحيل ترجع 'pending'،
        # فمفيش إعادة إرسال أو إنشاء تلقائي (at-most-once محفوظ). OHB2-N10-28C: CAS ذرّي
        # من 'unknown' بس، عشان ما نقلبش حالة أحدث حسمها حد تاني (مفيش read-then-write).
        if kind == "prompt":
            changed = db.set_outbox_status_if_in(
                rid, "sent", outbox.now_iso(), {"unknown"}, "أكّده المالك"
            )
            final = "sent"
        else:
            changed = db.set_creation_status_if_in(
                rid, "done", outbox.now_iso(), {"unknown"}, "أكّده المالك"
            )
            final = "done"
        if not changed:
            # سبقنا كاتب تاني وحسم السجل بين القراءة والكتابة ⇒ ما نغيّرش حاجة.
            current = _get_record(db, ref)
            status_now = current.status if current is not None else "؟"
            if status_now == final:
                await update.message.reply_text(
                    f"{label} {kind}:{rid} معَلّم '{final}' بالفعل — مفيش تغيير."
                )
                # OHB2-WP-03 (DEF-003): سباق CAS خسره اللي فاز وحسم السجل للحالة النهائية
                # ⇒ مفيش نيّة دائمة هنا، لكن النتيجة مطلوبة ⇒ «تجاهل صريح» مؤهّل للإقرار
                # (بدل `outcome=None` اللي كان بيعمل `partial_or_unknown` ويحجب الحدّ).
                mark_explicitly_ignored(update, context)
            else:
                await update.message.reply_text(
                    f"{label} {kind}:{rid} حالته '{status_now}' — الأمر ده لـ 'unknown' بس."
                )
                mark_explicitly_ignored(update, context)
            return
        log.info("mark_sent: ref=%s:%s unknown->%s", kind, rid, final)
        await update.message.reply_text(
            f"تم تعليم {label} {kind}:{rid} كـ '{final}' (تأكيد منك — مش إثبات من OpenHands)."
        )
        mark_durable_completed(update, context)
        return
    already = "sent" if kind == "prompt" else "done"
    if record.status == already:
        await update.message.reply_text(f"{label} {kind}:{rid} معَلّم '{already}' بالفعل — مفيش تغيير.")
        mark_explicitly_ignored(update, context)
        return
    await update.message.reply_text(
        f"{label} {kind}:{rid} حالته '{record.status}' — الأمر ده لـ 'unknown' بس."
    )
    mark_explicitly_ignored(update, context)


async def outbox_requeue(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """/outbox_requeue creation:<id> confirm — إعادة إدخال طلب شات `failed` بلا task_id.

    الاسترجاع الوحيد المتاح بعد استنفاد `MAX_CREATION_ATTEMPTS`: الطلب كان `failed`
    **بلا** `task_id` (أي أن POST البدء لم يبدأ أبدًا) ⇒ يرجع `pending` بمحاولات مصفّرة.
    الأمر ما بيعملش أي POST بنفسه؛ بيسجّل النية وبيوقّظ الـ worker فقط. أي صف عنده
    `task_id` (POST ممكن يكون حصل) مرفوض نهائيًا — at-most-once محفوظ.
    """
    if not await _guard(update, context):
        return
    db = context.bot_data["db"]
    args = list(context.args or [])
    ref = _parse_ref(args[0] if args else None)
    if ref is None:
        await update.message.reply_text(
            "استخدام: /outbox_requeue creation:<id> confirm — مثال: /outbox_requeue creation:3"
        )
        mark_explicitly_ignored(update, context)
        return
    kind, rid = ref
    if kind != "creation":
        await update.message.reply_text(
            "/outbox_requeue لطلبات الشات بس (creation:<id>). "
            "البرومتات: /outbox_mark_sent أو /outbox_discard."
        )
        mark_explicitly_ignored(update, context)
        return
    if len(args) < 2 or args[1].strip().lower() != "confirm":
        await update.message.reply_text(
            f"تأكيد مطلوب: /outbox_requeue creation:{rid} confirm\n"
            "ده هيرجّع الطلب 'pending' ويصفّر عدّاد المحاولات — ما بيعملش أي POST بنفسه."
        )
        mark_explicitly_ignored(update, context)
        return
    record = db.get_creation_job(rid)
    if record is None:
        await update.message.reply_text(f"مفيش سجل بالمعرّف creation:{rid}.")
        mark_explicitly_ignored(update, context)
        return
    if record.status != "failed":
        hint = (
            " لو الحالة 'unknown' فده معناه إن POST البدء ممكن يكون حصل — راجع "
            "/outbox_status ثم /outbox_mark_sent."
            if record.status == "unknown"
            else ""
        )
        await update.message.reply_text(
            f"طلب الشات creation:{rid} حالته '{record.status}' — الأمر ده لـ 'failed' بس.{hint}"
        )
        mark_explicitly_ignored(update, context)
        return
    if record.task_id:
        # دفاع في العمق: صف عنده task_id معناه إن POST البدء حصل ⇒ مستحيل يرجع مؤهّل.
        await update.message.reply_text(
            f"طلب الشات creation:{rid} عنده task_id (بدأ فعلاً) — مش هينفع إعادة إدخاله. "
            "استخدم /outbox_status لمتابعته."
        )
        mark_explicitly_ignored(update, context)
        return
    changed = db.requeue_failed_creation_job(
        rid, outbox.now_iso(), "إعادة إدخال يدوية من المالك"
    )
    if not changed:
        current = db.get_creation_job(rid)
        status_now = current.status if current is not None else "؟"
        await update.message.reply_text(
            f"طلب الشات creation:{rid} حالته '{status_now}' — مفيش تغيير (سبقنا كاتب تاني)."
        )
        mark_explicitly_ignored(update, context)
        return
    log.info("requeue: ref=creation:%s failed->pending", rid)
    await update.message.reply_text(
        f"تم إرجاع طلب الشات creation:{rid} إلى 'pending' وتصفير المحاولات. "
        "الـ worker هيحاول تاني — مفيش POST اتبعت من الأمر ده."
    )
    worker = context.bot_data.get("creation_worker")
    if worker is not None:
        worker.wake()
    mark_durable_completed(update, context)


# ============================================================================
# OHB2-F01 — استرجاع المشغّل لتحديثات فاشلة (قراءة + تخطّي صريح)
#
# القاعدة الحاكمة: **مفيش تخطّي تلقائي**. الحلقة تفضل fail-closed (ADR C4/C11)،
# والمشغّل هو المسار الوحيد لتخطّي تحديث واحد بعينه. الدليل الأصلي في
# `update_failures` **مايتغيّرش**، والقرار بيتسجّل append-only في `update_resolutions`.
# ============================================================================

# OD-4: سبب حرّ إلزامي، بحد أقصى 200 محرف، وممنوع أي محرف تحكّم (بما فيه NUL/سطر جديد).
_UPDATE_SKIP_REASON_MAX = 200

_UPDATES_SKIP_USAGE = (
    "استخدام: /updates_skip <update_id> confirm <reason>\n"
    "مثال: /updates_skip 12345 confirm handler-bug\n"
    "السبب إلزامي (≤200 محرف) وبيتسجّل كدليل تدقيق — **ماتكتبش أي كلمة سر أو توكن**.\n"
    "⚠️ التخطّي بيمنع إعادة تنفيذ الـ handler بس. لو الفئة «غامض/جزئي»، ممكن يكون فيه "
    "أثر خارجي حصل جزئيًا أو نتيجته مش معروفة — التخطّي مش بيثبت ولا بيلغي ولا بيسوّي الأثر."
)


def _is_valid_skip_reason(reason: str) -> bool:
    """سبب تدقيق صالح؟ (غير فاضي، ≤200، بلا محارف تحكّم)."""
    if not reason or len(reason) > _UPDATE_SKIP_REASON_MAX:
        return False
    return not any(ord(ch) < 0x20 or ch == "\x7f" for ch in reason)


def _parse_updates_skip_args(args: list[str]) -> tuple[int, str] | None:
    """يحلّل `<update_id> confirm <reason...>` ⇒ (معرّف، سبب) أو None.

    صارم عمدًا: معرّف ASCII رقمي موجب، كلمة `confirm` الحرفية، وسبب غير فاضي.
    أي نقص/زيادة شكل ⇒ None (مفيش تخمين).
    """
    if len(args) < 3:
        return None
    raw_id = args[0].strip()
    if not raw_id.isascii() or not raw_id.isdigit():
        return None
    update_id = int(raw_id)
    if update_id <= 0:
        return None
    if args[1].strip().lower() != "confirm":
        return None
    reason = " ".join(args[2:]).strip()
    if not _is_valid_skip_reason(reason):
        return None
    return update_id, reason


_UPDATES_SKIP_LEGACY_USAGE = (
    "استخدام: /updates_skip_legacy <update_id> confirm-legacy <reason>\n"
    "مثال: /updates_skip_legacy 12345 confirm-legacy pre-outcome-column\n"
    "السبب إلزامي (≤200 محرف) وبيتسجّل كدليل تدقيق — **ماتكتبش أي كلمة سر أو توكن**.\n"
    "⚠️ ده تحديث قديم اتسجّل قبل ما البوت يبدأ يسجّل النتيجة، فمصدره **غير معروف**: "
    "ممكن يكون نجح، أو فشل، أو ضاع. الحسم **بيلغي أي معالجة مستقبلية له بس** — "
    "**مش** إثبات نجاح، **ومش** بيلغي أثر خارجي، و**مش** بيسوّي مع OpenHands. "
    "مفيش إعادة تنفيذ تلقائية."
)


def _parse_updates_skip_legacy_args(args: list[str]) -> tuple[int, str] | None:
    """يحلّل `<update_id> confirm-legacy <reason...>` ⇒ (معرّف، سبب) أو None.

    صارم عمدًا: معرّف ASCII رقمي موجب، وكلمة `confirm-legacy` الحرفية (مختلفة عن
    `confirm` عشان مايحصلش حسم صف قديم بالعادة العضلية)، وسبب غير فاضي.
    """
    if len(args) < 3:
        return None
    raw_id = args[0].strip()
    if not raw_id.isascii() or not raw_id.isdigit():
        return None
    update_id = int(raw_id)
    if update_id <= 0:
        return None
    if args[1].strip().lower() != "confirm-legacy":
        return None
    reason = " ".join(args[2:]).strip()
    if not _is_valid_skip_reason(reason):
        return None
    return update_id, reason


def _updates_status_text(db) -> str:
    """يبني نص `/updates_status` — قراءة فقط، بدون محتوى رسائل أو أي بيانات مستخدم."""
    boundary = db.get_acknowledgment_boundary()
    # `outstanding_only=True`: الصفوف المحسومة (عليها قرار مشغّل) والصفوف القديمة (NULL)
    # مايتعرضوش في قسم الفشل — التانية ليها قسمها المخصص ⇒ كل معرّف يظهر **مرة واحدة**.
    failures = db.list_outstanding_update_failures(boundary, outstanding_only=True)
    count = db.count_outstanding_update_failures(boundary, outstanding_only=True)
    legacy_count = db.count_legacy_null_rows(boundary)
    legacy_rows = db.list_legacy_null_rows(boundary) if legacy_count else []
    resolutions = db.list_recent_update_resolutions(5)
    diagnostics = db.list_polling_diagnostics(3)
    total = count + legacy_count

    lines = ["🧭 حالة إقرار التحديثات (قراءة فقط):"]
    lines.append(
        "• الحدّ المحفوظ: " + (str(boundary) if boundary is not None else "لا يوجد (مفيش إقرار مؤكَّد)")
    )
    for diagnostic in diagnostics:
        lines.append(
            f"• تشخيص دورة الحياة: {diagnostic['kind']} | "
            f"تحديث: {diagnostic['update_id'] if diagnostic['update_id'] is not None else '—'} | "
            f"{_safe_ts(diagnostic['created_at'])}"
        )
    if total == 0:
        lines.append("• مفيش تحديثات فاشلة معلّقة. ✅")
    else:
        lines.append(
            f"• عدد المعلّق: {total} (فشل: {count} · قديم بلا نتيجة: {legacy_count})"
        )
        first_failure_id = failures[0]["update_id"] if failures else None
        first_legacy_id = legacy_rows[0]["update_id"] if legacy_rows else None
        legacy_leads = first_legacy_id is not None and (
            first_failure_id is None or first_legacy_id < first_failure_id
        )
        if legacy_leads:
            lines.append(
                f"• أول عائق: {first_legacy_id} | legacy_null | راجع قسم الصفوف القديمة"
            )
        # أول فشل حقيقي بيتعرض **دايمًا** لو موجود — حتى لو الصف القديم قبله — عشان
        # مايتخفيش أي سجل. التسمية بتفرّق بين «أول عائق» و«أول فشل» من غير تكرار.
        if failures:
            first = failures[0]
            label = "• أول فشل" if legacy_leads else "• أول عائق"
            lines.append(
                f"{label}: "
                f"{first['update_id']} | {first['outcome']} | "
                f"السبب: {first['reason'] or 'غير مسجّل'} | {_safe_ts(first['failed_at'])}"
            )
            if count > len(failures):
                lines.append(f"• (معروض أول {len(failures)} فشل فقط)")
    if legacy_count:
        lines.append(f"• صفوف قديمة بلا نتيجة (legacy NULL): {legacy_count}")
        for row in legacy_rows:
            derived = row["failure_outcome"] or "غير مسجّل"
            lines.append(
                f"  - {row['update_id']} | اتسجّل: {_safe_ts(row['processed_at'])} "
                f"| مشتقّ: {derived}"
            )
        if legacy_count > len(legacy_rows):
            lines.append(f"  (معروض أول {len(legacy_rows)} فقط)")
        lines.append(
            "  ⚠️ نتيجة غير معروفة (ممكن نجح/فشل/ضاع) — مفيش إعادة تنفيذ تلقائية.\n"
            "  للحسم اليدوي: /updates_skip_legacy <update_id> confirm-legacy <reason>"
        )
    if resolutions:
        lines.append("• آخر القرارات:")
        for row in resolutions:
            lines.append(
                f"  - {row['update_id']} | {row['action']} | كان: {row['prior_outcome']} "
                f"| {_safe_ts(row['created_at'])}"
            )
    lines.append(
        "للتخطّي اليدوي: /updates_skip <update_id> confirm <reason>\n"
        "للصفوف القديمة بلا نتيجة: /updates_skip_legacy <update_id> confirm-legacy <reason>\n"
        "السبب بيتسجّل كدليل تدقيق — ماتكتبش أي كلمة سر أو توكن."
    )
    return "\n".join(lines)


async def updates_status(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """/updates_status — قراءة فقط: الحدّ + أول تحديث فاشل + العدد + آخر القرارات."""
    if not await _guard(update, context):
        return
    db = context.bot_data["db"]
    text = _updates_status_text(db)
    await update.message.reply_text(text)
    # أمر قراءة فقط ⇒ مفيش نيّة دائمة (نفس عُرف `/outbox_status`). النتيجة بتتسجّل
    # **بعد** الرد عشان فشل الإرسال يرفع قبل أي كتابة (fail-closed).
    mark_explicitly_ignored(update, context)


async def updates_skip(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """/updates_skip <update_id> confirm <reason> — تخطّي صريح لتحديث فاشل واحد.

    - للمالك بس، وفي محادثة خاصة بس (نفس `_guard`/`_allowed`).
    - مفيش زر callback ومفيش استدعاء من مجموعة.
    - القرار ذرّي (معاملة واحدة) + append-only، و`update_failures` مايتغيّرش.
    - تكرار الأمر حتمي: نفس الرسالة، بدون صف تدقيق جديد.
    """
    if not await _guard(update, context):
        return
    db = context.bot_data["db"]
    parsed = _parse_updates_skip_args(list(context.args or []))
    if parsed is None:
        await update.message.reply_text(_UPDATES_SKIP_USAGE)
        mark_explicitly_ignored(update, context)
        return
    update_id, reason = parsed
    # لقطة للعرض فقط (الفئة وقت الأمر)؛ الحسم الفعلي جوه معاملة القاعدة.
    prior = db.update_failure(update_id)
    result = db.record_operator_skip(
        update_id,
        reason=reason,
        actor_id=update.effective_user.id,
        now=outbox.now_iso(),
    )
    if result == db.SKIP_OK:
        log.info(
            "updates_skip: id=%s prior=%s actor=%s", update_id, prior, update.effective_user.id
        )
        # الحسم الدائم خلص بالفعل ⇒ نسجّل النتيجة **قبل** الرد، عشان فشل الإرسال
        # مايحوّلش أمر المشغّل نفسه لتحديث poison غير محدود.
        mark_durable_completed(update, context)
        text = (
            f"تم تخطّي التحديث {update_id} (كان: {prior}).\n"
            "الدليل الأصلي محفوظ، والحدّ هيتقدّم في دورة الاستطلاع الجاية."
        )
        if prior == update_outcomes.PARTIAL_OR_UNKNOWN:
            text += (
                "\n\n⚠️ تحذير أقوى — فئة «غامض/جزئي»:\n"
                "• ممكن يكون **حصل أثر خارجي جزئي فعلًا** (رسالة اتبعتت، محادثة اتفتحت، "
                "أو برومت اتسجّل)، أو النتيجة **مش معروفة** خالص.\n"
                "• التخطّي **بيمنع إعادة تنفيذ الـ handler مستقبلًا بس**.\n"
                "• التخطّي **مش إثبات** إن العملية نجحت، و**مش بيلغي** الأثر، "
                "و**مش بيعمل تسوية** مع OpenHands.\n"
                "راجع الشات على الموقع بنفسك قبل ما تعتمد على النتيجة."
            )
        elif prior == update_outcomes.FAILED_TRANSIENT:
            text += (
                "\n⚠️ تنبيه: الفئة كانت «فشل عابر» — غالبًا كان هيتحلّ تلقائيًا. "
                "لو السبب مش واضح، راجع /updates_status."
            )
        await update.message.reply_text(text)
        return
    if result == db.SKIP_ALREADY_RESOLVED:
        await update.message.reply_text(
            f"التحديث {update_id} محسوم بالفعل — مفيش تغيير."
        )
        mark_explicitly_ignored(update, context)
        return
    if result == db.SKIP_ALREADY_ACKNOWLEDGED:
        await update.message.reply_text(
            f"التحديث {update_id} متأكَّد عند تيليجرام بالفعل (≤ الحدّ) — مفيش تغيير."
        )
        mark_explicitly_ignored(update, context)
        return
    if result == db.SKIP_UNKNOWN_UPDATE:
        await update.message.reply_text(
            f"مفيش فشل مسجّل بالمعرّف {update_id}. راجع /updates_status."
        )
        mark_explicitly_ignored(update, context)
        return
    # SKIP_NOT_SKIPPABLE
    await update.message.reply_text(
        f"التحديث {update_id} فئته ({prior or 'غير معروفة'}) مش قابلة للتخطّي اليدوي."
    )
    mark_explicitly_ignored(update, context)


async def updates_skip_legacy(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """/updates_skip_legacy <update_id> confirm-legacy <reason> — حسم صف قديم بلا نتيجة.

    - للمالك بس، وفي محادثة خاصة بس (نفس `_guard`/`_allowed`).
    - **مفيش replay**: الـ handler ما بيتنفّذش تاني، ومفيش أي نداء خارجي.
    - **مفيش ادّعاء نجاح**: `processed_updates.outcome` بيفضل NULL (دليل تاريخي)،
      والقرار بيتسجّل في `update_resolutions` (`prior_outcome='legacy_null'`).
    - صف واحد لكل نداء؛ مفيش تخطّي جماعي/تلقائي.
    - تكرار الأمر حتمي: نفس الرسالة، بدون صف تدقيق جديد.
    """
    if not await _guard(update, context):
        return
    db = context.bot_data["db"]
    parsed = _parse_updates_skip_legacy_args(list(context.args or []))
    if parsed is None:
        await update.message.reply_text(_UPDATES_SKIP_LEGACY_USAGE)
        mark_explicitly_ignored(update, context)
        return
    update_id, reason = parsed
    result = db.record_legacy_null_resolution(
        update_id,
        reason=reason,
        actor_id=update.effective_user.id,
        now=outbox.now_iso(),
    )
    if result == db.LEGACY_SKIP_OK:
        log.info(
            "updates_skip_legacy: id=%s actor=%s", update_id, update.effective_user.id
        )
        # القرار الدائم خلص بالفعل ⇒ نسجّل نتيجة الأمر **قبل** الرد، عشان فشل الإرسال
        # مايحوّلش أمر المشغّل نفسه لتحديث poison غير محدود.
        mark_durable_completed(update, context)
        await update.message.reply_text(
            f"تم حسم التحديث القديم {update_id} (قرار مشغّل).\n"
            "⚠️ ده صف اتسجّل قبل ما البوت يبدأ يسجّل النتيجة: ممكن يكون **نجح**، "
            "أو **فشل**، أو **ضاع** — النتيجة مش معروفة.\n"
            "الحسم بيلغي أي معالجة مستقبلية له بس. **مش** إثبات نجاح، **ومش** بيلغي "
            "أثر خارجي، و**مش** بيسوّي مع OpenHands. **مفيش إعادة تنفيذ.**\n"
            "الدليل الأصلي (الصف ونتيجته NULL) محفوظ، والحدّ هيتقدّم في دورة الاستطلاع الجاية."
        )
        return
    if result == db.SKIP_ALREADY_RESOLVED:
        await update.message.reply_text(
            f"التحديث القديم {update_id} محسوم بالفعل — مفيش تغيير."
        )
        mark_explicitly_ignored(update, context)
        return
    if result == db.SKIP_ALREADY_ACKNOWLEDGED:
        await update.message.reply_text(
            f"التحديث {update_id} متأكَّد عند تيليجرام بالفعل (≤ الحدّ) — مفيش تغيير."
        )
        mark_explicitly_ignored(update, context)
        return
    if result == db.LEGACY_SKIP_NOT_LEGACY:
        await update.message.reply_text(
            f"التحديث {update_id} عنده نتيجة مسجّلة — ده مش صف قديم. "
            "استخدم /updates_skip لو محتاج تخطّيه."
        )
        mark_explicitly_ignored(update, context)
        return
    # SKIP_UNKNOWN_UPDATE: مفيش صف في processed_updates بالمعرّف ده خالص.
    await update.message.reply_text(
        f"مفيش تحديث مسجّل بالمعرّف {update_id}. راجع /updates_status."
    )
    mark_explicitly_ignored(update, context)
