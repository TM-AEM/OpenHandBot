"""Automatic refresh of the rendered Telegram conversation view.

The manual refresh button used the same `open:<id>` callback as ordinary opening.
This module preserves that fetch/render path for a background worker:

- ownership, tombstone, and metadata authorization use the existing
  `files.authorize_conversation_detailed` implementation;
- the latest prompt, agent message, and FinishAction report come from the existing
  `OpenHandsClient.get_last_exchange` implementation;
- rendering reuses `messages.format_conversation_view` and
  `keyboards.conversation_actions`;
- scheduling is persisted in SQLite (`conversation_views`) so restart recovery does
  not depend on in-memory tasks.

Polling is intentionally separate from notification state: an opened conversation is
not a follow-up, and automatic refresh must never alter `last_accessed` or the user's
default conversation. A single worker owns the refresh table and leases one row at a
time, so the same view cannot be refreshed concurrently. Every worker write is a CAS
against the exact view id, target token, generation, and lease token it claimed.
"""
from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import time
from datetime import datetime, timedelta, timezone
from typing import Callable

from telegram import InlineKeyboardMarkup
from telegram.constants import ParseMode
from telegram.error import BadRequest, Forbidden, RetryAfter, TelegramError

from . import keyboards as kb
from .db import (
    DEDUPE_RETRY_DELAYS,
    ConversationView,
    is_transient_sqlite_error,
)
from .errors import ApiError
from .files import FileStatus, IdentityCache, authorize_conversation_detailed
from .message_edit import MessageEditCoordinator, get_message_edit_coordinator
from .messages import (
    escape_html,
    format_status_lines,
    get_status,
    is_terminal,
    split_message,
)
from .notifier import _retry_after_seconds
from .outbox import _BaseWorker, is_permanent

log = logging.getLogger(__name__)

REFRESH_INTERVAL_SECONDS = 3
LIST_STATUS_INTERVAL_SECONDS = 3
LIST_STATUS_KEY_PREFIX = "conversation_list_status:"
MAX_REFRESH_BACKOFF_SECONDS = 15 * 60

# R-03: مرجع callback صادر من عملية تسليم واحدة — `(scope, token)`.
# يُستخدم لتجميع ما أصدرته العملية بالظبط ثم سحب **غير المُسلَّم** منه فقط (N-05).
IssuedRef = tuple[str, str]
REFRESH_LEASE_SECONDS = 120
# One worker processes one due row at a time. This is the explicit bound on
# concurrent OpenHands/Telegram work; it is intentionally not a second worker pool.
REFRESH_MAX_CONCURRENT = 1
REFRESH_DISPATCH_GAP_SECONDS = 0.05
EXCHANGE_CACHE_MAX = 20
_REQUESTED_VIEW_PARTS = 1

_PERMANENT_EDIT_MARKERS = (
    "message to edit not found",
    "message can't be edited",
    "message_id_invalid",
    "chat not found",
    "bot was blocked",
    "not enough rights",
    "have no rights",
)


def _fingerprint_keyboard(markup):
    try:
        keyboard = markup.to_dict() if markup is not None else None
    except Exception:  # noqa: BLE001 — fingerprint must never break rendering
        return None
    if isinstance(keyboard, dict):
        # Rotating callback buttons carry a fresh single-use reference on every
        # render. Normalise them so the no-op guard tracks rendered content, not
        # token identity.
        for row in keyboard.get("inline_keyboard") or []:
            for button in row:
                if not isinstance(button, dict):
                    continue
                callback_data = button.get("callback_data")
                if not isinstance(callback_data, str):
                    continue
                for family in kb.REF_FAMILIES:
                    if callback_data.startswith(f"{family}:"):
                        button["callback_data"] = f"{family}:*"
                        break
    return keyboard


def view_fingerprint(text: str, markup) -> str:
    """Stable digest of the rendered text and keyboard.

    Telegram cannot tell us whether an edit is redundant, so this is the local
    no-op guard. It is derived from the exact content we render, with single-use
    callback references normalised to their family prefix.
    """
    keyboard = _fingerprint_keyboard(markup)
    payload = json.dumps(
        {"text": text, "keyboard": keyboard},
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


class RefreshInvalidationError(RuntimeError):
    """A screen replacement could not durably invalidate its old refresh target.

    ``transient`` is set only when the bounded BUSY/LOCKED retry budget was
    exhausted. Permanent and unexpected database failures keep it false so the
    handler failure classifier does not turn them into retryable work.
    """

    def __init__(self, message: str, *, transient: bool = False) -> None:
        super().__init__(message)
        self.transient = bool(transient)


class ConversationRefreshService:
    def __init__(
        self,
        client,
        db,
        bot,
        *,
        identity: IdentityCache | None = None,
        files_cb_factory=None,
        clock=None,
        exchange_cache: dict | None = None,
        exchange_cache_max: int = EXCHANGE_CACHE_MAX,
        edit_coordinator: MessageEditCoordinator | None = None,
    ) -> None:
        self.client = client
        self.db = db
        self.bot = bot
        self._identity = identity or IdentityCache(client)
        self._files_cb_factory = files_cb_factory
        self._clock = clock or (lambda: datetime.now(timezone.utc))
        self._worker: ConversationRefreshWorker | None = None
        self._exchange_cache = exchange_cache
        self._exchange_cache_max = max(1, int(exchange_cache_max))
        self._edits = edit_coordinator or get_message_edit_coordinator()

    def attach_worker(self, worker: "ConversationRefreshWorker") -> None:
        self._worker = worker

    def now(self) -> datetime:
        value = self._clock()
        return value if value.tzinfo else value.replace(tzinfo=timezone.utc)

    def now_iso(self) -> str:
        return self.now().astimezone(timezone.utc).isoformat()

    def deadline(self, seconds: float) -> str:
        return (self.now() + timedelta(seconds=seconds)).astimezone(timezone.utc).isoformat()

    def wake(self) -> None:
        if self._worker is not None:
            self._worker.wake()

    def record_view(
        self,
        *,
        telegram_id: int,
        conversation_id: str,
        chat_id: int,
        message_id: int,
        text: str,
        markup,
        terminal: bool,
        fingerprint: str | None = None,
    ) -> int | None:
        """Record the actual Telegram message just rendered by an explicit open.

        ``fingerprint`` is the canonical (capacity-independent) digest of the
        screen: text plus the keyboard shape a full-capacity render would have.
        Callers that can render a preview pass it explicitly so a screen opened
        while callback-ref capacity was short is not mistaken for changed content
        on the next refresh. When omitted, the digest of ``markup`` is used.

        What the stored digest does and does not mean (N-04):

        * It identifies **content**. It is the guard that stops the refresh worker
          from re-editing an identical screen, so it must not vary with the number
          of callback refs that happened to be available.
        * It is **not** a delivery receipt. ``markup`` may have been rendered while
          capacity was short, in which case some action buttons were omitted
          fail-closed. The stored digest still describes the full-capacity screen.
        * Consequently, capacity becoming available does **not** by itself restore
          omitted buttons. An unchanged refresh remains a no-op by design: editing
          would replace a keyboard the user is already using (M-01). The omitted
          buttons return when the content actually changes — which yields a new
          digest and a real edit — or when the user reopens the conversation
          explicitly, which re-renders and records a fresh view.

        The open itself already fetched fresh data, so the next periodic check is one
        full interval away. A terminal view is stored inactive but not superseded, so a
        later confirmed prompt may reactivate it. Any older target for the same message
        is superseded in the same transaction.
        """
        if not self._valid_target(telegram_id, chat_id, message_id):
            return None
        if len(split_message(text)) > _REQUESTED_VIEW_PARTS:
            # A split view has no single Telegram message that can be atomically
            # refreshed. Track nothing and retire any previous target for this
            # message rather than leaving a stale screen refreshable.
            try:
                self.db.invalidate_conversation_views_for_message(
                    telegram_id=telegram_id,
                    chat_id=chat_id,
                    message_id=message_id,
                    now=self.now_iso(),
                )
            except Exception as exc:  # noqa: BLE001 — registration is best-effort
                log.warning(
                    "تعذّر إلغاء هدف قديم بعد عرض مقسّم للشات %s (%s)",
                    conversation_id,
                    type(exc).__name__,
                )
            log.warning(
                "عرض الشات %s أطول من رسالة واحدة؛ لن يُسجَّل هدف تحديث تلقائي",
                conversation_id,
            )
            return None
        if fingerprint is None:
            fingerprint = view_fingerprint(text, markup)
        next_check = None if terminal else self.deadline(REFRESH_INTERVAL_SECONDS)
        try:
            view_id = self.db.upsert_conversation_view(
                telegram_id=telegram_id,
                conversation_id=conversation_id,
                chat_id=chat_id,
                message_id=message_id,
                last_fingerprint=fingerprint,
                active=not terminal,
                next_check_at=next_check,
                now=self.now_iso(),
            )
        except Exception as exc:  # noqa: BLE001 — view tracking must not break opening
            log.warning(
                "تعذّر تسجيل عرض الشات %s للتحديث التلقائي (%s)",
                conversation_id, type(exc).__name__,
            )
            return None
        if not terminal:
            self.wake()
        return view_id

    def supersede_message(
        self,
        *,
        telegram_id: int,
        chat_id: int,
        message_id: int,
        now: str | None = None,
    ) -> int:
        """Invalidate any conversation target for a message reused by another screen.

        Called by navigation/action handlers before they edit the message. The durable
        generation bump rejects an in-flight worker's finish/defer/deactivate CAS.
        """
        if not self._valid_target(telegram_id, chat_id, message_id):
            return 0
        return self.db.invalidate_conversation_views_for_message(
            telegram_id=telegram_id,
            chat_id=chat_id,
            message_id=message_id,
            now=now or self.now_iso(),
        )

    async def supersede_message_with_retry(
        self,
        *,
        telegram_id: int,
        chat_id: int,
        message_id: int,
        now: str | None = None,
    ) -> int:
        """Fail-closed invalidation with only bounded SQLite BUSY/LOCKED retries."""
        attempt = 0
        while True:
            try:
                return self.supersede_message(
                    telegram_id=telegram_id,
                    chat_id=chat_id,
                    message_id=message_id,
                    now=now,
                )
            except Exception as exc:  # noqa: BLE001 — classify before deciding
                transient = is_transient_sqlite_error(exc)
                if not transient:
                    raise RefreshInvalidationError(
                        "تعذّر تثبيت إلغاء هدف تحديث الرسالة"
                    ) from exc
                if attempt >= len(DEDUPE_RETRY_DELAYS):
                    raise RefreshInvalidationError(
                        "تعذّر تثبيت إلغاء هدف تحديث الرسالة بعد استنفاد ميزانية BUSY/LOCKED",
                        transient=True,
                    ) from exc
                delay = DEDUPE_RETRY_DELAYS[attempt]
                attempt += 1
                log.warning(
                    "تعذّر إلغاء عرض الرسالة %s/%s (%s) — إعادة محاولة %d/%d بعد %.2fث",
                    chat_id,
                    message_id,
                    type(exc).__name__,
                    attempt,
                    len(DEDUPE_RETRY_DELAYS),
                    delay,
                )
                await asyncio.sleep(delay)

    def request_immediate(self, conversation_id: str, chat_id: int | None = None) -> None:
        """Mark existing, non-superseded view targets due after a confirmed prompt POST.

        No target means the view was not opened after this feature was deployed; no
        synthetic message is created. Superseded navigation targets are intentionally
        not reactivated.
        """
        try:
            changed = self.db.request_conversation_view_refresh(
                conversation_id, chat_id=chat_id, now=self.now_iso()
            )
        except Exception as exc:  # noqa: BLE001 — confirmation must not become failure
            log.warning(
                "تعذّر جدولة تحديث فوري للشات %s (%s)",
                conversation_id, type(exc).__name__,
            )
            return
        if changed:
            self.wake()

    def _ref_issuer(self, target: ConversationView, issued: list[IssuedRef] | None = None):
        """Ref issuer for a real delivery.

        ``issued`` collects ``(family, token)`` pairs in emission order. The caller
        uses it to retract *only* the refs this operation created, and only when it
        can prove the edit never reached Telegram (WP-2/N-05).
        """

        def issue(scope: str) -> str:
            token = self.db.issue_callback_ref(
                target.conversation_id, target.telegram_id, scope
            )
            if issued is not None:
                issued.append((scope, token))
            return token

        return issue

    def _retract_undelivered_refs(
        self, target: ConversationView, issued: list[IssuedRef]
    ) -> int:
        """Delete refs this operation issued but provably never delivered.

        Safety rules, in order of importance:

        1. Only tokens recorded in ``issued`` are touched — never a ref belonging to
           another operation, another target, or an earlier delivery.
        2. Deletion is additionally conditioned on owner + conversation + scope +
           unconsumed in the database, so a token that somehow already resolved is
           left alone.
        3. Callers must only invoke this when non-delivery is *proven*. That holds for
           failures raised before the Telegram call is awaited, and for **explicit
           error responses** from Telegram that reject the request outright
           (`oversized`, `permanent`, and `retry`/429 — the API answered instead of
           applying the edit). It does **not** hold for an ambiguous outcome
           (timeout, connection drop, cancellation), where the edit may already have
           been applied; those refs are deliberately left to expire at their TTL.
        """
        removed = 0
        for scope, token in issued:
            try:
                if self.db.discard_callback_ref(
                    token,
                    telegram_id=target.telegram_id,
                    conversation_id=target.conversation_id,
                    action_scope=scope,
                ):
                    removed += 1
            except Exception as exc:  # noqa: BLE001 — cleanup must not mask the cause
                log.warning(
                    "تعذّر سحب مرجع callback غير مُسلَّم (%s)", type(exc).__name__
                )
        if removed:
            log.info(
                "سُحبت %d مراجع callback لم تُسلَّم للشات %s",
                removed, target.conversation_id,
            )
        return removed

    async def refresh(self, target: ConversationView) -> None:
        """Run one refresh while guaranteeing cleanup of the lease it owns.

        ``_refresh_leased`` performs the existing fetch/edit/schedule flow. This
        wrapper is the ownership boundary: whatever path exits the inner flow,
        including cancellation, a database error before its own try block, or an
        early validation return, the exact lease acquired here is released using
        its token CAS. A newer lease or a cleared lease is never touched.
        """
        leased_target = self._ensure_lease(target)
        if leased_target is None:
            return
        try:
            await self._refresh_leased(leased_target)
        finally:
            self._release(leased_target)

    async def _authorize_and_fetch(
        self, target: ConversationView
    ) -> tuple[dict, str | None, str | None] | None:
        """Authorize the target and fetch its latest exchange, or stop this refresh."""
        conv, status, _message, auth_exc = await authorize_conversation_detailed(
            self.client,
            self._identity,
            target.conversation_id,
            self.db,
            empty_is_ambiguous=True,
        )
        if conv is None:
            if status is FileStatus.AMBIGUOUS:
                self._defer(target, "بيانات الشات فارغة/غامضة")
            elif status is FileStatus.UPSTREAM_ERROR and not (
                auth_exc is not None and is_permanent(auth_exc)
            ):
                self._defer(target, "فشل مؤقت في تفويض الشات")
            else:
                self._deactivate(target, superseded=True)
            return None

        new_status = get_status(conv)
        if new_status == "unknown":
            # لا نستبدل حالة معروفة بحالة غائبة؛ الرسالة تفضل كما هي.
            self._defer(target, "لا يوجد تحديث للحالة")
            return None

        try:
            user_text, reply = await self.client.get_last_exchange(target.conversation_id)
        except ApiError as exc:
            if is_permanent(exc):
                self._deactivate(target, superseded=True)
            else:
                self._defer(target, "فشل مؤقت في جلب آخر تبادل")
            return None

        if not self._is_current(target):
            self._release(target)
            return None
        return conv, user_text, reply

    def _prepare_refresh_render(
        self,
        target: ConversationView,
        text: str,
        reply: str | None,
        reply_cut: bool,
        files_cb: str | None,
    ) -> tuple[
        str,
        Callable[[Callable[[str], str] | None], InlineKeyboardMarkup],
    ] | None:
        """Build the preview keyboard and fingerprint, or deactivate on failure."""
        def render(refs):
            return kb.conversation_actions(
                target.conversation_id,
                has_reply=reply is not None,
                reply_cut=reply_cut,
                files_cb=files_cb,
                refs=refs,
            )

        try:
            preview_markup = render(kb.preview_ref)
        except ValueError:
            # A conversation id that cannot fit Telegram callback limits is a
            # permanent rendering failure, not a transient upstream failure.
            self._deactivate(target, superseded=True)
            return
        # Canonical digest: the text plus the keyboard shape a full-capacity
        # render would produce. It is deliberately independent of which families
        # could obtain a reference right now, so a capacity-degraded delivery is
        # never mistaken for changed content on the next refresh.
        #
        # N-04: this is *content identity*, not delivery state. It never proves
        # that the keyboard a user is currently looking at carried every button,
        # and it is not repaired merely by capacity becoming available — an
        # unchanged refresh stays a no-op. The digest also covers the payload
        # that is actually sent (the HTML-ready text from the shared builder;
        # ``_edit`` sends it as-is),
        # so it cannot drift from the delivered message body.
        fingerprint = view_fingerprint(text, preview_markup)
        return fingerprint, render

    def _handle_edit_outcome(
        self,
        target: ConversationView,
        issued: list[IssuedRef],
        outcome: str,
        retry_after: float | None,
    ) -> bool:
        """Apply edit-result side effects; return False when the refresh must stop."""
        if outcome == "retry":
            # N-04: `RetryAfter` (429) ردّ **صريح** من تيليجرام على
            # الطلب: اترفض بسبب flood limits ومااتنفّذش — مش مهلة ولا
            # انقطاع اتصال. يعني عدم التسليم **مُبرهَن** بنفس المنطق
            # اللي بيخلّي `oversized`/`permanent` قابلين للسحب.
            #
            # السحب **قبل** الجدولة: المحاولة الجاية بتبني لوحة جديدة
            # بـ`_ref_issuer` وبتصدر مراجع جديدة، فالمراجع بتاعة المحاولة
            # المرفوضة كانت هتفضل حيّة لحد الـTTL وتاكل من السعة بلا أي
            # فايدة (تكرار 429 كان بيجمّع صفوف ميتة).
            self._retract_undelivered_refs(target, issued)
            self._defer(target, "Telegram RetryAfter", retry_after=retry_after)
            return False
        if outcome == "oversized":
            # R-07: تيليجرام **رفض** التعديل صراحةً (الرسالة أطول من
            # الحدّ) ⇒ التعديل **مااتطبّقش**، فعدم التسليم مُبرهَن
            # (ردّ صريح من الخدمة، مش مهلة/انقطاع). نسحب المراجع
            # الصادرة قبل الإيقاف بدل ما تفضل لحد الـTTL.
            self._retract_undelivered_refs(target, issued)
            log.warning(
                "عرض الشات %s تجاوز حد رسالة تيليجرام؛ إيقاف التحديث التلقائي",
                target.conversation_id,
            )
            self._deactivate(target, superseded=True)
            return False
        if outcome == "permanent":
            # R-07: رفض دائم (محظور/بلا صلاحية/رسالة قديمة) ⇒ ردّ صريح
            # يعني التعديل مااتطبّقش ⇒ سحب المراجع الصادرة.
            self._retract_undelivered_refs(target, issued)
            self._deactivate(target, superseded=True)
            return False
        if outcome == "transient":
            # غامض (مهلة/انقطاع/خطأ شبكة): ممكن تيليجرام يكون طبّق
            # التعديل ⇒ ممنوع السحب، المراجع تنتهي بالـTTL.
            self._defer(target, "فشل مؤقت في تعديل رسالة تيليجرام")
            return False
        return True

    async def _refresh_leased(self, target: ConversationView) -> None:
        """Fetch fresh data, edit only on change, and persist the next schedule."""
        target = self._current_target(target)
        if target is None:
            return
        try:
            fetched = await self._authorize_and_fetch(target)
            if fetched is None:
                return
            conv, user_text, reply = fetched

            # R-01: نفس باني النص المشترك اللي الفتح الصريح بيستخدمه — فالملاحظة
            # بتاعة المعرّف الطويل جزء من المحتوى في المسارين، وبصمة التحديث ما
            # تختلفش عن بصمة الفتح لمجرد اختلاف المسار.
            text, reply_cut = kb.conversation_view_text(
                conv,
                user_text,
                reply,
                conversation_id=target.conversation_id,
            )
            files_cb = (
                self._files_cb_factory(target.conversation_id)
                if self._files_cb_factory is not None
                else None
            )
            terminal = is_terminal(get_status(conv))

            prepared = self._prepare_refresh_render(
                target, text, reply, reply_cut, files_cb
            )
            if prepared is None:
                return
            fingerprint, render = prepared

            if fingerprint != target.last_fingerprint:
                # The edit right is acquired before the final ownership check. A
                # navigation replacement that already started waits for this edit;
                # a navigation that wins first makes the target stale and prevents
                # this edit from starting.
                async with self._edits.lock(target.chat_id, target.message_id):
                    if not self._is_current(target):
                        self._release(target)
                        return
                    current = self.db.get_conversation_view_by_id(target.view_id)
                    if current is None:
                        self._release(target)
                        return
                    if current.last_fingerprint == fingerprint:
                        # A concurrent render already recorded this exact content;
                        # no persistent refs or Telegram edit are needed.
                        fingerprint = current.last_fingerprint
                    else:
                        # P-2: issue real refs only after ownership is confirmed and
                        # while holding the edit lock. A stale target never persists
                        # refs that cannot be delivered.
                        #
                        # N-05: everything fallible *before* delivery is done first —
                        # the preview render above, the ownership checks, and the
                        # text split — so a failure there cannot strand a reference.
                        # After issuance, non-delivery is proven in two situations:
                        # (a) a failure raised while rendering the real markup (nothing
                        # has been awaited yet); (b) an **explicit error response** from
                        # Telegram (`oversized`, `permanent`, and — since N-04 — `retry`,
                        # i.e. 429), which means the edit was rejected and not applied.
                        # Only a genuinely ambiguous outcome (a timeout, connection drop
                        # or cancellation, where the request may already have been
                        # accepted) leaves the refs alone to expire at their TTL.
                        issued: list[IssuedRef] = []
                        try:
                            markup = render(self._ref_issuer(target, issued))
                        except ValueError:
                            # Contract violation (unknown scope / bad id): provably
                            # nothing reached Telegram, so retract what we created.
                            self._retract_undelivered_refs(target, issued)
                            self._deactivate(target, superseded=True)
                            return
                        except BaseException:
                            # Any other failure here, including cancellation, happens
                            # before the Telegram call is awaited — no delivery can
                            # have occurred, so retract and re-raise/return.
                            self._retract_undelivered_refs(target, issued)
                            raise
                        outcome, retry_after = await self._edit(target, text, markup)
                        if not self._handle_edit_outcome(
                            target, issued, outcome, retry_after
                        ):
                            return

            # Re-check again before committing the result/cache. A superseded target
            # must never write its old fingerprint or exchange into the new target.
            if not self._is_current(target):
                self._release(target)
                return
            if not self._finish(target, fingerprint, terminal):
                self._release(target)
                return
            if not self._finished_target_still_current(target):
                # A prompt-immediate/navigation/delete may have changed the row
                # after our CAS finish but before the cache write.
                return
            self._remember_exchange(target.conversation_id, user_text, reply)
        except asyncio.CancelledError:
            raise
        except Exception as exc:  # noqa: BLE001 — one conversation must not kill the worker
            log.warning(
                "خطأ غير متوقع في تحديث الشات %s (%s)",
                target.conversation_id, type(exc).__name__,
            )
            self._defer(target, "خطأ غير متوقع")

    def _ensure_lease(self, target: ConversationView) -> ConversationView | None:
        """Claim an unleased compatibility target before any refresh work.

        Production workers already pass a leased target. Direct compatibility
        callers are upgraded to the same ownership model; if another holder owns
        the row, or it is inactive/superseded/deleted, this returns None.
        """
        view_id = getattr(target, "view_id", None)
        if view_id is None:
            return None
        if getattr(target, "claimed", False) and getattr(target, "lease_token", None):
            return target
        try:
            return self.db.claim_conversation_view(
                view_id=view_id,
                now=self.now_iso(),
                lease_until=self.deadline(REFRESH_LEASE_SECONDS),
            )
        except Exception as exc:  # noqa: BLE001 — a failed claim must not edit
            log.warning(
                "تعذّر حجز تحديث الشات %s (%s)",
                target.conversation_id, type(exc).__name__,
            )
            return None

    def _current_target(self, target: ConversationView) -> ConversationView | None:
        """Re-read the durable row and reject an inactive/superseded snapshot.

        Every refresh now carries an explicit lease. A target may only continue
        when its exact lease, target token, and generation are still current.
        """
        view_id = getattr(target, "view_id", None)
        lease_token = getattr(target, "lease_token", None)
        if view_id is None or not lease_token:
            return None
        row = self.db.get_conversation_view_by_id(view_id)
        if row is None or not row.active or row.superseded:
            return None
        if row.target_token != target.target_token:
            return None
        if row.lease_token != lease_token or row.generation != target.generation:
            return None
        return target

    def _is_current(self, target: ConversationView) -> bool:
        view_id = getattr(target, "view_id", None)
        lease_token = getattr(target, "lease_token", None)
        if view_id is None or not lease_token:
            return False
        return self.db.is_conversation_view_current(
            view_id=view_id,
            target_token=target.target_token,
            generation=target.generation,
            lease_token=lease_token,
        )

    def _release(self, target: ConversationView) -> bool:
        """Release this target's lease if it is still the current owner.

        The database update matches the exact lease token, so a newer worker's
        lease is never cleared. The return value is diagnostic only: a cleared
        or replaced lease is an expected no-op, while a database failure is
        logged and remains observable rather than being reported as success.
        """
        view_id = getattr(target, "view_id", None)
        lease_token = getattr(target, "lease_token", None)
        if view_id is None or not lease_token:
            return False
        try:
            released = self.db.release_conversation_view_lease(
                view_id=view_id, lease_token=lease_token, now=self.now_iso()
            )
        except Exception as exc:  # noqa: BLE001
            log.warning(
                "تعذّر تحرير حجز تحديث الشات %s (%s) — الحجز لم يُؤكَّد تحريره",
                target.conversation_id, type(exc).__name__,
            )
            return False
        if not released:
            log.debug(
                "حجز تحديث الشات %s لم يُحرَّر: انتهى/استُبدل بحجز أحدث",
                target.conversation_id,
            )
        return bool(released)

    def _finish(self, target: ConversationView, fingerprint: str, terminal: bool) -> bool:
        lease_token = getattr(target, "lease_token", None)
        if lease_token is None or target.view_id is None:
            return False
        next_check = None if terminal else self.deadline(REFRESH_INTERVAL_SECONDS)
        return self.db.finish_conversation_view_refresh_owned(
            view_id=target.view_id,
            target_token=target.target_token,
            generation=target.generation,
            lease_token=lease_token,
            last_fingerprint=fingerprint,
            active=not terminal,
            next_check_at=next_check,
            now=self.now_iso(),
        )

    def _finished_target_still_current(self, target: ConversationView) -> bool:
        row = self.db.get_conversation_view_by_id(target.view_id)
        return bool(
            row is not None
            and row.target_token == target.target_token
            and row.generation == target.generation + 1
            and not row.superseded
        )

    def _remember_exchange(self, conversation_id: str, user_text, reply) -> None:
        cache = self._exchange_cache
        if cache is None:
            return
        cache[conversation_id] = (time.monotonic(), user_text, reply)
        while len(cache) > self._exchange_cache_max:
            cache.pop(next(iter(cache)))

    async def _edit(self, target: ConversationView, text: str, markup) -> tuple[str, float | None]:
        try:
            await self.bot.edit_message_text(
                chat_id=target.chat_id,
                message_id=target.message_id,
                text=text,
                parse_mode=ParseMode.HTML,
                reply_markup=markup,
            )
            return "ok", None
        except RetryAfter as exc:
            return "retry", _retry_after_seconds(exc)
        except (BadRequest, Forbidden) as exc:
            message = str(exc).lower()
            if "not modified" in message:
                return "ok", None
            if "too long" in message:
                return "oversized", None
            if any(marker in message for marker in _PERMANENT_EDIT_MARKERS):
                return "permanent", None
            return "transient", None
        except (TelegramError, asyncio.TimeoutError):
            return "transient", None

    def _defer(
        self,
        target: ConversationView,
        reason: str,
        *,
        retry_after: float | None = None,
    ) -> None:
        failures = target.failures + 1
        delay = (
            min(max(float(retry_after), 1.0), float(MAX_REFRESH_BACKOFF_SECONDS))
            if retry_after is not None
            else self._backoff_delay(failures)
        )
        next_check = self.deadline(delay)
        lease_token = getattr(target, "lease_token", None)
        if lease_token is None or target.view_id is None:
            return
        try:
            changed = self.db.defer_conversation_view_refresh_owned(
                view_id=target.view_id,
                target_token=target.target_token,
                generation=target.generation,
                lease_token=lease_token,
                next_check_at=next_check,
                now=self.now_iso(),
            )
            if not changed:
                self._release(target)
        except Exception as exc:  # noqa: BLE001 — DB failure must not become success
            log.warning(
                "تعذّر تأجيل تحديث الشات %s (%s) — %s",
                target.conversation_id, type(exc).__name__, reason,
            )

    def _deactivate(
        self, target: ConversationView, *, superseded: bool = False
    ) -> None:
        lease_token = getattr(target, "lease_token", None)
        if lease_token is None or target.view_id is None:
            return
        try:
            changed = self.db.deactivate_conversation_view_owned(
                view_id=target.view_id,
                target_token=target.target_token,
                generation=target.generation,
                lease_token=lease_token,
                now=self.now_iso(),
                superseded=superseded,
            )
            if not changed:
                self._release(target)
        except Exception as exc:  # noqa: BLE001 — DB failure must not become success
            log.warning(
                "تعذّر إيقاف تحديث الشات %s (%s)",
                target.conversation_id, type(exc).__name__,
            )

    @staticmethod
    def _backoff_delay(failures: int) -> float:
        exponent = min(max(int(failures), 1) - 1, 5)
        return min(
            float(REFRESH_INTERVAL_SECONDS) * (2 ** exponent),
            float(MAX_REFRESH_BACKOFF_SECONDS),
        )

    @staticmethod
    def _valid_target(telegram_id, chat_id, message_id) -> bool:
        return all(
            isinstance(value, int) and not isinstance(value, bool) and value > 0
            for value in (telegram_id, chat_id, message_id)
        )


class ConversationListStatusService:
    """Persisted status-only refresh for the last rendered conversations list.

    The list message is not a conversation view (it has no single conversation to
    fetch), so it gets its own small target. Only the status footer is rebuilt;
    the conversation list itself is not rediscovered or reordered here.
    """

    def __init__(
        self,
        client,
        db,
        bot,
        *,
        owner_id: int,
        edit_coordinator: MessageEditCoordinator | None = None,
    ) -> None:
        self.client = client
        self.db = db
        self.bot = bot
        self._owner_id = int(owner_id)
        self._edits = edit_coordinator or get_message_edit_coordinator()

    @property
    def _key(self) -> str:
        return f"{LIST_STATUS_KEY_PREFIX}{self._owner_id}"

    def _load(self) -> dict | None:
        raw = self.db.get_setting(self._key)
        if not raw:
            return None
        try:
            payload = json.loads(raw)
        except (TypeError, ValueError):
            return None
        if not isinstance(payload, dict):
            return None
        items = payload.get("items")
        if not isinstance(items, list):
            return None
        return payload

    def _save(self, payload: dict) -> None:
        self.db.set_setting(
            self._key,
            json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")),
        )

    def has_target(self) -> bool:
        return self._load() is not None

    def invalidate_message(self, *, chat_id, message_id) -> bool:
        payload = self._load()
        if payload is None:
            return False
        if payload.get("chat_id") != chat_id or payload.get("message_id") != message_id:
            return False
        self.db.set_setting(self._key, "")
        return True

    def record_view(
        self,
        *,
        telegram_id: int,
        chat_id: int,
        message_id: int,
        base_text: str,
        items: list[dict],
        page: int,
        has_more: bool,
        text: str,
        markup,
    ) -> None:
        if not all(
            isinstance(value, int) and not isinstance(value, bool) and value > 0
            for value in (telegram_id, chat_id, message_id)
        ):
            return
        stored_items = []
        statuses: dict[str, str] = {}
        for item in items:
            cid = item.get("id")
            if not isinstance(cid, str) or not cid:
                continue
            status = get_status(item)
            stored_items.append({"id": cid, "title": item.get("title") or "بدون عنوان"})
            if status != "unknown":
                statuses[cid] = status
        if not stored_items:
            self.db.set_setting(self._key, "")
            return
        self._save(
            {
                "telegram_id": telegram_id,
                "chat_id": chat_id,
                "message_id": message_id,
                "base_text": base_text,
                "items": stored_items,
                "page": int(page),
                "has_more": bool(has_more),
                "statuses": statuses,
                "fingerprint": view_fingerprint(text, markup),
            }
        )

    async def _collect_status_changes(
        self,
    ) -> tuple[dict, list[dict], dict[str, str]] | None:
        """Load the target and return changed statuses without persisting anything."""
        payload = self._load()
        if payload is None:
            return None
        items = payload["items"]
        ids = [item["id"] for item in items if isinstance(item, dict) and item.get("id")]
        if not ids:
            return None
        try:
            conversations = await self.client.get_conversations(ids)
        except ApiError:
            return None
        by_id = {
            str(conv.get("id")): conv
            for conv in conversations
            if isinstance(conv, dict) and conv.get("id") is not None
        }
        statuses = dict(payload.get("statuses") or {})
        changed = False
        for cid in ids:
            conv = by_id.get(cid)
            if conv is None:
                continue
            status = get_status(conv)
            if status == "unknown" or statuses.get(cid) == status:
                continue
            statuses[cid] = status
            changed = True
        if not changed:
            return None
        return payload, items, statuses

    async def refresh(self) -> bool:
        collected = await self._collect_status_changes()
        if collected is None:
            return False
        payload, items, statuses = collected

        display_items = [
            {
                "id": item["id"],
                "title": item.get("title") or "بدون عنوان",
                "execution_status": statuses.get(item["id"]),
            }
            for item in items
        ]
        status_block = format_status_lines(display_items)
        text = payload.get("base_text") or ""
        if status_block:
            text += "\n\nالحالات:\n" + status_block
        markup = kb.conversations_menu(
            display_items,
            int(payload.get("page") or 0),
            bool(payload.get("has_more")),
        )
        fingerprint = view_fingerprint(text, markup)
        if fingerprint == payload.get("fingerprint"):
            payload["statuses"] = statuses
            self._save(payload)
            return False

        chat_id = payload.get("chat_id")
        message_id = payload.get("message_id")
        async with self._edits.lock(chat_id, message_id):
            try:
                await self.bot.edit_message_text(
                    text=escape_html(text),
                    chat_id=chat_id,
                    message_id=message_id,
                    parse_mode=ParseMode.HTML,
                    reply_markup=markup,
                )
            except TelegramError as exc:
                message = str(exc).lower()
                if "not modified" in message:
                    payload["statuses"] = statuses
                    payload["fingerprint"] = fingerprint
                    self._save(payload)
                    return False
                if any(marker in message for marker in _PERMANENT_EDIT_MARKERS):
                    self.db.set_setting(self._key, "")
                return False
        payload["statuses"] = statuses
        payload["fingerprint"] = fingerprint
        self._save(payload)
        return True


class ConversationListStatusWorker(_BaseWorker):
    """Single owner of the last list message's 3-second status refresh."""

    def __init__(self, service: ConversationListStatusService) -> None:
        super().__init__(
            service.client,
            service.db,
            service.bot,
            poll_interval=LIST_STATUS_INTERVAL_SECONDS,
            max_idle=LIST_STATUS_INTERVAL_SECONDS,
        )
        self._service = service

    def _claim(self):
        return object() if self._service.has_target() else None

    async def _process(self, item) -> None:
        await self._service.refresh()

    def _is_retry_pending(self, item) -> bool:
        return False

    def _idle_delay(self) -> float:
        return LIST_STATUS_INTERVAL_SECONDS

    def _next_delay(self) -> float:
        return LIST_STATUS_INTERVAL_SECONDS


class ConversationRefreshWorker(_BaseWorker):
    """Single owner of the persisted conversation-view refresh schedule."""

    def __init__(
        self,
        service: ConversationRefreshService,
        *,
        poll_interval: float = 1.0,
        max_idle: float = float(REFRESH_INTERVAL_SECONDS),
    ) -> None:
        super().__init__(
            service.client, service.db, service.bot,
            poll_interval=poll_interval, max_idle=max_idle,
        )
        self._service = service
        self.max_concurrent = REFRESH_MAX_CONCURRENT
        service.attach_worker(self)

    def _claim(self):
        now = self._service.now_iso()
        return self._service.db.claim_due_conversation_view(
            now, self._service.deadline(REFRESH_LEASE_SECONDS)
        )

    async def _process(self, item) -> None:
        await self._service.refresh(item)

    def _is_retry_pending(self, item) -> bool:
        view_id = getattr(item, "view_id", None)
        row = (
            self._service.db.get_conversation_view_by_id(view_id)
            if view_id is not None
            else self._service.db.get_conversation_view(item.telegram_id, item.conversation_id)
        )
        return bool(row is not None and row.active and row.failures > 0)

    def _due_delay(self) -> float:
        remaining = self._service.db.seconds_until_next_conversation_refresh(
            self._service.now_iso()
        )
        if remaining is None:
            return self._max_idle
        return max(REFRESH_DISPATCH_GAP_SECONDS, min(remaining, self._max_idle))

    def _next_delay(self) -> float:
        if self._consecutive_failures:
            return super()._next_delay()
        return self._due_delay()

    def _idle_delay(self) -> float:
        return self._due_delay()
