"""المراقب: polling كل 20-30 ثانية وإشعار الانتهاء.

TASK 54: إشعارات الانتهاء ليها ميزانية محاولات مستمرة (MAX_WATCH_NOTIFY_RETRIES،
العدّاد في watched.retry_count). **مش تسليم exactly-once**: لو العملية اتقطعت بين ما
تيليجرام يقبل الرسالة وما نسجّل النجاح، ممكن الرسالة تتبعت تاني — لأن مفيش آلية
idempotency مثبَّتة بين تيليجرام وقاعدة البيانات.

NTF-13: بعد ما تيليجرام يقبل رسالة انتهاء، بنكتب **علامة تسليم معلّق** على صف المتابعة
(watched.pending_delivery_state) قبل التسجيل الدائم. العلامة دي بتخلّي إزالة المتابعة من
أي مسار (يدوي/المراقب) واسترجاع إعادة التشغيل يكمّلوا التسجيل بدل ما يسيبوا حالة قديمة
يعيد المُبلّغ إرسالها.

نافذة إعادة التشغيل (متبقّية وغير قابلة للإزالة): لو العملية اتقطعت **قبل** ما العلامة
تتكتب على القرص، بعد إعادة التشغيل مايبقاش فيه أثر للتسليم ⇒ ممكن يُعاد الإرسال. تيليجرام
مابيرجّعش تأكيد دائم نعتمد عليه لإثبات الاستلام بعد إعادة التشغيل، فالحالة دي غامضة
بطبيعتها. العلامة بتضيّق النافذة (بين قبول تيليجرام وكتابة العلامة) لكن ما بتلغيهاش،
وما بنزعمش exactly-once.
"""
from __future__ import annotations

import asyncio
import logging
import uuid
from dataclasses import replace
from datetime import datetime, timedelta, timezone

from telegram.error import RetryAfter, TelegramError

from .db import (
    INBOX_CLAIM_LEASE,
    INBOX_DELIVERY_DELIVERED,
    INBOX_DELIVERY_MAX_ATTEMPTS,
    INBOX_KIND_MISSING,
    INBOX_KIND_STALE_REPORT,
    INBOX_KIND_TERMINAL,
    INBOX_KIND_TIMEOUT,
    REPORT_STATE_DELIVERED,
    REPORT_STATE_NOT_REQUESTED,
    REPORT_STATE_NOT_REQUIRED,
    REPORT_STATE_PENDING,
    REPORT_STATE_SENDING,
    REPORT_STATE_TIMED_OUT,
    REPORT_STATE_UNCERTAIN,
)
from .errors import ApiError
from .messages import SANDBOX_ERROR, get_status, is_terminal, state_label
from .notifier import _parse_retry_deadline, _retry_after_seconds
from .openhands_client import parse_timestamp
from .sender import send_long

log = logging.getLogger(__name__)

# U01: لا توجد مهلة محلية تحوّل انتظار التقرير إلى «مكتمل». بعد 24 ساعة نبلّغ
# TIMED_OUT صراحةً ونوقف المتابعة، مع بقاء الحالة النهائية/provider كما هي.
# مهلة المتابعة الكاملة: بعدها إشعار واضح بدل حذف صامت.
FOLLOW_TIMEOUT = timedelta(hours=24)
# عدد الدورات المتتالية اللي الشات فيها مش ظاهر قبل ما نعتبره اتمسح فعلاً.
MISSING_LIMIT = 3
# TASK 54: أقصى عدد محاولات فاشلة متتالية لإشعار انتهاء واحد قبل ما نستسلم.
# العدّاد متخزّن في SQLite (watched.retry_count) فمابيتصفّرش بإعادة التشغيل، وبيرجع 0
# لما تبدأ دورة إشعار جديدة (حالة غير منتهية جديدة / إضافة متابعة).
MAX_WATCH_NOTIFY_RETRIES = 5
# OHB2-OPENHANDS-WAIT-UNTIL-TERMINAL-STATUS: سقف backoff استطلاع المزود. الفاصل
# الأساسي هو WATCHER_INTERVAL، ويتضاعف عند فشل الطلب حتى 15 دقيقة.
MAX_POLL_BACKOFF_SECONDS = 15 * 60
# حالات منتهية ممكن ما يطلعش فيها رد للـ agent، فانتقال حقيقي ليها كافي.
_NO_REPORT_STATES = {"error", "stuck", "waiting_for_confirmation", "cancelled", SANDBOX_ERROR}


class Watcher:
    def __init__(
        self,
        client,
        db,
        bot,
        chat_id: int,
        interval: int = 25,
        clock=None,
        allowed_chats=None,
        on_owner_delivery=None,
        opportunistic_sweeper=None,
    ) -> None:
        if not isinstance(interval, int) or isinstance(interval, bool) or interval <= 0:
            raise ValueError("فترة المراقب لازم تكون رقم صحيح موجب")
        # وجهات الإشعار المسموحة (محادثات خاصة للمستخدمين المسموحين). أي شات متابَع
        # محفوظ له chat_id برّاها (مثلاً جروب قديم) الإشعار بيروح للوجهة الافتراضية.
        self._allowed_chats = frozenset(allowed_chats) if allowed_chats else None
        # نقطة التنسيق الاختيارية مع المُبلّغ العام: بتتنادى **بعد** ما تليجرام يأكّد
        # نجاح إشعار مملوك للمراقب، بنفس الحالة المعيارية. بتُستخدم لسدّ نافذة التسليم
        # المتبقية (بين فحص المُبلّغ للمتابعة وإرساله). بتبقى None في الاستخدام المستقل.
        self._on_owner_delivery = on_owner_delivery
        self._clock = clock or (lambda: datetime.now(timezone.utc))
        self._misses: dict[str, int] = {}
        # NTF-15/17/19: محادثات اتّبعت لها رسالة انتهاء (تليجرام قبل) لكن كتابة **علامة التسليم
        # المعلّق** نفسها فشلت (خطأ SQLite قبل أي أثر دائم). بنسيب المتابعة (ما بنشيلهاش)
        # والقيمة = (الحالة اللي **اتّبعت فعلًا**, معرّف دورة المتابعة `watch_seq` ساعتها)،
        # عشان الدورة الجاية تعيد كتابة العلامة بالحالة الصح **قبل أي إرسال**، والإزالة
        # اليدوية تقدر تكمّل التسجيل الذرّي. المعرّف الثابت بيمنع تلميح قديم إنه يأثّر على
        # متابعة جديدة. مش مصدر الحقيقة (ده الصف الدائم `watched.pending_delivery_state`)؛
        # تلميح in-memory مكمّل. لو العملية قفلت قبل ما العلامة تتكتب، تيليجرام مابيرجّعش
        # تأكيد دائم ⇒ الحالة غامضة بطبيعتها (ممكن إعادة إرسال) — مش بنزعم exactly-once.
        self._marker_pending: dict[str, tuple[str, str]] = {}
        self._client = client
        self._db = db
        self._bot = bot
        self._default_chat_id = chat_id
        self._interval = interval
        self._task: asyncio.Task | None = None
        # OHB2-OPENHANDS-WAIT-UNTIL-TERMINAL-STATUS: تأخير الدورة القادمة في _run.
        # tick نفسه لا ينام (الاختبارات والاستدعاء المباشر يفضلوا فوريين)، لكن _run
        # يستخدمه لتنفيذ backoff حقيقي بعد فشل جلب الحالات.
        self._next_delay = float(interval)
        # OHB2-LIFE-01: كنس انتهاكي اختياري من الـ tick **الموجود** (مفيش عامل/مجدول جديد).
        # None ⇒ السلوك السابق بالظبط (كنس الإقلاع فقط). الحرس/الخنق/الفشل داخل الغلاف.
        self._opportunistic_sweeper = opportunistic_sweeper
        # OHB2-08-02R: مواعيد إعادة المحاولة بعد RetryAfter بقت **دائمة لكل محادثة** في
        # `db.notifier_retry_not_before` (UTC ISO)، مش مؤقّت in-memory. كده الموعد بيفضل
        # بعد إعادة التشغيل، و429 لمحادثة ما بيوقفش باقي المتابعات.
        # NTF-20: ننسّق التلميح in-memory مع أي دورة متابعة جديدة يبدأها أي مستدعي
        # (`add_watched(new_lifecycle=True)`)، حتى لو المستدعي مايعرفش المراقب.
        db.on_new_watch_lifecycle = self._on_new_watch_lifecycle
        # OHB2-08-03: ننسّق التلميح in-memory مع أي إزالة متابعة تتم من أي مسار (الـ handlers
        # أو fallback `db.remove_watched` لما المراقب مش متاح)، حتى لو المستدعي
        # مايعرفش المراقب. كده دليل تسليم in-memory مايتسيّبش معلّق ⇒ مايحصلش إشعار مكرّر.
        db.on_unwatch = self._on_unwatch

    # ------------------------------------------------------------------ lifecycle guards
    # Every watcher mutation below is conditional on the watch_seq and lifecycle
    # generation captured before the await. These helpers keep the SQL CAS in one
    # place so no caller falls back to an unconditional write.
    def _set_report_state(self, w, state: str) -> bool:
        return self._db.set_report_state_if_current(
            w.conversation_id, state, w.watch_seq, w.generation
        )

    def _advance_state(self, w, state: str) -> bool:
        return self._db.advance_watched_state_if_current(
            w.conversation_id, state, w.watch_seq, w.generation
        )

    def _set_pending_delivery(self, w, state: str) -> bool:
        return self._db.set_pending_delivery_if_current(
            w.conversation_id, state, w.watch_seq, w.generation
        )

    def _clear_pending_delivery(self, w) -> bool:
        return self._db.clear_pending_delivery_if_current(
            w.conversation_id, w.watch_seq, w.generation
        )

    def _lifecycle_is_current(self, w) -> bool:
        """آخر فحص قبل إرسال خارجي: هل الدورة الملتقَطة لسه هي الحالية؟

        ده حرس **قبل** الإرسال فقط؛ لا يمكن جعل إرسال Telegram وSQLite معاملة واحدة.
        لو الدورة اتغيّرت بعد الفحص وقبل/أثناء الإرسال، تبقى نافذة متبقية موثّقة.
        """
        snapshot, generation = self._db.get_watch_snapshot(w.conversation_id)
        return (
            snapshot is not None
            and snapshot.watch_seq == w.watch_seq
            and generation == w.generation
        )

    def _remove_watched(self, w) -> bool:
        return self._db.remove_watched_if_seq(
            w.conversation_id, w.watch_seq, expected_generation=w.generation
        )

    def _increment_retry(self, w) -> int:
        return self._db.increment_watched_retry_if_current(
            w.conversation_id, w.watch_seq, w.generation
        )

    def _mark_verified(self, w, verified_at: str, next_check_at: str) -> bool:
        return self._db.mark_watched_verified_if_current(
            w.conversation_id, verified_at, next_check_at, w.watch_seq, w.generation
        )

    def _refresh_title_guarded(self, w, title: str) -> bool:
        return self._db.update_watched_title_if_current(
            w.conversation_id, title, w.watch_seq, w.generation
        )

    def _clear_retry_deadline(self, w) -> bool:
        return self._db.clear_retry_not_before_if_current(
            w.conversation_id, w.watch_seq, w.generation
        )

    def _set_retry_deadline(self, w, deadline: str) -> bool:
        return self._db.set_retry_not_before_if_current(
            w.conversation_id, deadline, w.watch_seq, w.generation
        )

    def _hint_matches(self, conversation_id: str, w) -> bool:
        hint = self._marker_pending.get(conversation_id)
        return hint is not None and hint[1] == w.watch_seq

    def _store_marker(self, conversation_id: str, state: str, watch_seq: str) -> None:
        self._marker_pending[conversation_id] = (state, watch_seq)

    def _drop_marker(self, conversation_id: str) -> None:
        self._marker_pending.pop(conversation_id, None)

    def _on_new_watch_lifecycle(self, conversation_id: str) -> None:
        """NTF-20: hook بيتنادى من `Database.add_watched` قبل بدء دورة متابعة جديدة.

        بيثبّت أي تلميح in-memory لنفس دورة المتابعة الحالية كعلامة دائمة (أو يمسحه لو
        كتابة العلامة فشلت أصلاً)، عشان الدورة الجديدة تسوّيها (تسجّل `notified_status`
        وتمسحها) بدل ما الدليل يتفقد. تلميح بمعرّف مختلف (دورة أحدث) بيتجاهله/يتشال.
        """
        w = self._db.get_watched(conversation_id)
        hint = self._marker_pending.get(conversation_id)
        # NTF-23: دورة متابعة جديدة ⇒ نصفّر عدّاد الغياب (قرار «مش موجود» قديم ما يتطبّقش
        # على دورة جديدة بنفس المحادثة).
        self._misses.pop(conversation_id, None)
        if hint is None:
            return
        if w is not None and self._hint_matches(conversation_id, w):
            self._set_pending_delivery(w, hint[0])
        self._drop_marker(conversation_id)

    def _on_unwatch(self, conversation_id: str) -> None:
        """OHB2-08-03: hook بيتنادى من `Database.remove_watched*` قبل حذف الصف.

        بيثبّت التلميح in-memory المطابق كعلامة دائمة **قبل** الحذف، فالـ fallback (لما
        المستدعي بينادي `db.remove_watched` مباشرةً بدل `watcher.unwatch`، أو المراقب مش
        متاح لحظتها) يلاقي العلامة ويكمّل التسجيل بدل ما يسيبه معلّق ⇒ مايحصلش إشعار مكرّر.
        التلميح بيتبط بمعرّف دورة المتابعة (`watch_seq`)، فمتابعة اتعملت من جديد (معرّف
        مختلف) بتتجاهله.

        التلميح **مابيتشالش** هنا: المستدعي اللي بيعرف إن العملية نجحت هو اللي بيشيله
        (`Watcher.unwatch` / `_on_new_watch_lifecycle`)، فلو الحذف فشل بعد التثبيت الدليل
        يفضل متاح (retry آمن). لو الكتابة نفسها فشلت، الاستثناء بيطلع فالإزالة ما تتكمّلش
        (fail-safe، مفيش فقد صامت).
        """
        w = self._db.get_watched(conversation_id)
        hint = self._marker_pending.get(conversation_id)
        if hint is not None and w is not None and self._hint_matches(conversation_id, w):
            self._set_pending_delivery(w, hint[0])

    def start(self) -> None:
        self._task = asyncio.create_task(self._run())

    def set_owner_delivery(self, callback) -> None:
        """يضبط نقطة التنسيق مع المُبلّغ بعد الإنشاء (المراقب بيتعمل قبل المُبلّغ).

        التوقيع:
        `callback(conversation_id, status, now, expected_watch_seq, expected_generation,
        expected_transition_seq=None) -> bool`.
        الـcallback لازم يفرض الهوية ذرّيًا عند كتابة `notification_state` ويرجّع `False`
        للرفض. `None` في الاستخدام المستقل ⇒ التسجيل المباشر عبر CAS في القاعدة.
        """
        self._on_owner_delivery = callback

    async def stop(self) -> None:
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass

    async def _run(self) -> None:
        await self._wait_for_initial_check()
        while True:
            try:
                await self.tick()
            except asyncio.CancelledError:
                raise
            except Exception:  # noqa: BLE001
                log.exception("خطأ في دورة المراقب")
            await asyncio.sleep(self._next_delay)

    async def _wait_for_initial_check(self) -> None:
        """بعد restart: يحترم next_check_at المحفوظ بدل استطلاع فوري مكرر."""
        try:
            watched = self._db.list_watched()
        except Exception as exc:  # noqa: BLE001
            log.warning("تعذّر قراءة مواعيد المتابعة عند الإقلاع (%s)", type(exc).__name__)
            return
        now = self._clock()
        future = [
            ts for w in watched
            if (ts := parse_timestamp(w.next_check_at)) is not None and ts > now
        ]
        if not future:
            return
        delay = min((min(future) - now).total_seconds(), MAX_POLL_BACKOFF_SECONDS)
        if delay > 0:
            await asyncio.sleep(delay)

    def _backoff_delay(self, failures: int) -> float:
        """تأخير محدود: interval، ثم يتضاعف لكل فشل متتالٍ حتى 15 دقيقة."""
        exponent = min(max(int(failures), 1) - 1, 5)
        return min(float(self._interval) * (2 ** exponent), float(MAX_POLL_BACKOFF_SECONDS))

    async def tick(self) -> None:
        # OHB2-LIFE-01: كنس انتهاكي **محدود/مخنوق** من الـ tick الموجود (لو مربوط). محلي
        # فقط، بلا نداء بعيد، ولا بيعطّل الـ tick: أي فشل جوه الغلاف بيتسجّل ويرجع None.
        # الحرس (خنق زمني + إعادة دخول) جوه `OpportunisticSweeper` ⇒ مفيش كنسة كاملة على
        # كل tick، ومفيش كنسين متوازيين. كنس الإقلاع (A4) يفضل مسار التعافي.
        if self._opportunistic_sweeper is not None:
            await self._opportunistic_sweeper.maybe_sweep_async()
        # OHB2-08-05 (Batch 3R): نعيد محاولة أحداث الصندوق المعلّقة **قبل** المعالجة
        # العادية. الأحداث اللي محادثاتها متابَعة بتتخطّى هنا (بتتعامل في مسار المتابعة
        # النشط)، فبنستهدف اللي اتشالت متابعتها (استنفاد/إلغاء) أو معلّقة عبر إعادة تشغيل.
        await self._recover_pending_events()
        watched = self._db.list_watched()
        if not watched:
            return
        # F-1 (فرض شاهد الحذف): نشيل الشاتات المتشاهدة (deleted/deleting/uncertain) **قبل**
        # أي نداء بعيد — الحذف المحلي بيسيب صف المتابعة موجود في حالات deleting/uncertain،
        # فمن غير الفلتر ده المراقب يفضل يكلّم OpenHands (`get_conversations`) ويبعت محتوى
        # شات اتحذف. نتخطّى (مش نمسح الصف) عشان إعادة المحاولة/الإحياء الصريح يفضلوا شغالين.
        watched = [w for w in watched if not self._is_tombstoned(w.conversation_id)]
        if not watched:
            return
        ids = [w.conversation_id for w in watched]
        try:
            convs = {c["id"]: c for c in await self._client.get_conversations(ids)}
        except ApiError as exc:
            # فشل شبكة/مزود: نثبت العدّاد والموعد القادم، ولا نغيّر حالة أي مهمة.
            failures = 1
            next_check = self._deadline_iso(self._backoff_delay(1))
            try:
                observed = 0
                for current in watched:
                    count = self._db.mark_poll_failure_if_current(
                        current.conversation_id,
                        next_check,
                        current.watch_seq,
                        current.generation,
                    )
                    observed = max(observed, count)
                failures = observed or 1
                if failures > 1:
                    next_check = self._deadline_iso(self._backoff_delay(failures))
                    for current in watched:
                        self._db.set_poll_next_check_if_current(
                            current.conversation_id,
                            next_check,
                            current.watch_seq,
                            current.generation,
                        )
            except Exception as db_exc:  # noqa: BLE001
                log.warning(
                    "تعذّر تسجيل فشل الاستطلاع (%s)؛ هنسيب الموعد في الذاكرة",
                    type(db_exc).__name__,
                )
            self._next_delay = self._backoff_delay(failures)
            log.warning("تعذّر جلب حالة الشاتات: %s", exc)
            return

        self._next_delay = float(self._interval)

        for w in watched:
            # OHB2-08-02R: موعد إعادة محاولة **دائم** للمحادثة دي بعد RetryAfter. لو لسه
            # ما عدّاش، نتخطّى المحادثة دي بالكامل (بما فيها مسار الشات المفقود) — مش
            # الدورة كلها. 429 لمحادثة ما بيوقفش باقي المتابعات. موعد منتهي/تالف ⇒ نمسحه
            # ونكمّل (fail-safe: إعادة محاولة، مش فقد إشعار).
            raw_deadline = self._db.get_retry_not_before(w.conversation_id)
            if raw_deadline is not None:
                deadline = _parse_retry_deadline(raw_deadline)
                if deadline is not None and self._clock() < deadline:
                    continue
                try:
                    if not self._clear_retry_deadline(w):
                        # الصف تغيّر/اتشال أثناء الانتظار: لا نمسح موعد دورة أحدث.
                        log.warning(
                            "تغيّرت دورة المتابعة للشات %s أثناء مسح موعد إعادة المحاولة؛ هيتخطّى",
                            w.conversation_id,
                        )
                        continue
                except Exception as exc:  # noqa: BLE001
                    log.warning(
                        "تعذّر مسح موعد إعادة محاولة الشات %s (%s)، هيتخطّى",
                        w.conversation_id, type(exc).__name__,
                    )
                    # OHB2-WP-05 (DEF-007): الرسالة بتقول «هيتخطّى» — لازم نتخطّى فعلًا.
                    # من غير `continue` كنا بنقع في مسار الإشعار رغم فشل المسح، فيتناقض
                    # السجل مع السلوك (خطر إشعار مكرّر رغم إن الموعد لسه قايم).
                    continue
            conv = convs.get(w.conversation_id)
            if not conv:
                await self._handle_missing(w)
                continue
            self._misses.pop(w.conversation_id, None)
            self._refresh_title_guarded(w, conv.get("title") or "")
            # آخر استطلاع ناجح وموعد المحاولة القادمة. فشل كتابته لا يغيّر حالة المهمة
            # ولا يسمح بإنهاء المتابعة؛ نتخطّى الدورة ونعيد المحاولة لاحقًا.
            try:
                if not self._mark_verified(
                    w, self._now_iso(), self._deadline_iso(self._interval)
                ):
                    log.warning(
                        "تغيّرت دورة المتابعة للشات %s أثناء تسجيل الاستطلاع؛ هيتخطّى",
                        w.conversation_id,
                    )
                    continue
            except Exception as exc:  # noqa: BLE001
                log.warning(
                    "تعذّر تسجيل آخر استطلاع ناجح للشات %s (%s)؛ هيتخطّى",
                    w.conversation_id, type(exc).__name__,
                )
                continue
            state = get_status(conv)
            # NTF-15: عزل الأخطاء لكل شات (يشمل مسار الاسترجاع كمان). خطأ في محادثة واحدة
            # ما يوقفش باقي الدورة. بنسجّل النوع بس (مش النص، ممكن يحتوي أسرار).
            try:
                if not await self._handle_pending_recovery(w, state):
                    continue
                if parse_timestamp(w.submitted_at) is not None:
                    await self._process_submitted(w, conv, state)
                else:
                    await self._process_legacy(w, conv, state)
            except asyncio.CancelledError:
                raise
            except Exception as exc:  # noqa: BLE001
                log.error(
                    "خطأ غير متوقع في متابعة الشات %s (%s)", w.conversation_id, type(exc).__name__
                )

    _WATCHER_INBOX_KINDS = (
        INBOX_KIND_TERMINAL,
        INBOX_KIND_TIMEOUT,
        INBOX_KIND_MISSING,
        INBOX_KIND_STALE_REPORT,
    )

    def _is_tombstoned(self, conversation_id: str) -> bool:
        """F-1: هل الشات عليه شاهد حذف فعّال؟ **فشل مغلق**: أي خطأ قراءة ⇒ نعتبره متشاهد.

        نفس سلوك بقية الحرّاس (`notifier._process`، `outbox._complete_outbox`): الشات
        المتشاهد مايتكلّمش معاه. الفرق إننا هنا بنفشل **مغلق** لو قراءة الشاهد فشلت —
        المراقب مسار كتابة (بيبعت للمستخدم) فالإخفاء المؤقت أأمن من الإرسال الخاطئ.
        """
        try:
            return self._db.is_deleted(conversation_id)
        except Exception as exc:  # noqa: BLE001 — قاعدة غير متاحة ⇒ فشل مغلق (تخطّي)
            log.warning(
                "تعذّر قراءة شاهد الحذف للشات %s (%s)؛ هيتخطّى (فشل مغلق).",
                conversation_id, type(exc).__name__,
            )
            return True

    async def _recover_pending_events(self) -> None:
        """يعيد محاولة أحداث الصندوق المعلّقة اللي المراقب مالكها (أنواع المتابعة)."""
        now = self._now_iso()
        try:
            due = self._db.list_due_pending_inbox(
                now,
                kinds=self._WATCHER_INBOX_KINDS,
                exclude_watched=True,
                unclaimed=True,
                claim_cutoff=(self._clock() - INBOX_CLAIM_LEASE).isoformat(),
            )
        except Exception as exc:  # noqa: BLE001
            log.warning("تعذّر جلب أحداث الصندوق المعلّقة (%s)", type(exc).__name__)
            return
        for item in due:
            try:
                await self._deliver_pending_event(item)
            except asyncio.CancelledError:
                raise
            except Exception as exc:  # noqa: BLE001
                log.error("خطأ في استرجاع حدث الصندوق %s (%s)", item.id, type(exc).__name__)

    async def _deliver_pending_event(self, item) -> None:
        """يبعت حدثًا معلّقًا (استرجاع) ويحدّث حالته. الحدث **بيفضل موجود** دايمًا.

        OHB2-08-05 (Batch 3R-FIX2-F1): بيحجز الصف **ذرّيًا** قبل الإرسال (زي مسار المُبلّل)
        فلو العاملين حاولوا نفس الحدث معًا واحد بس يبعت.
        """
        claim = uuid.uuid4().hex
        now = self._now_iso()
        cutoff = (self._clock() - INBOX_CLAIM_LEASE).isoformat()
        if not self._db.claim_pending_inbox(item.id, claim, now, cutoff=cutoff):
            return  # عامل تاني حجزه/سلّمه لحظة كده ⇒ ما نرسلش
        # F-1: حدث معلّق لشات عليه شاهد حذف (اتعلّم superseded على الحذف المؤكّد، لكن ممكن
        # يكون لسه pending لو الحذف لسه deleting/uncertain) ⇒ ما نبعتهوش. الحجز فوق لسه
        # بيتشال عشان ما نسيبه معلّق. مفيش أي نداء بعيد هنا أصلاً.
        if self._is_tombstoned(item.conversation_id):
            self._db.clear_inbox_claim(item.id, claim)
            return
        # F4: الهوية من **وقت إنشاء الحدث**، مش من صف المتابعة الحالي وقت الاسترجاع.
        # لو الدورة اتغيّرت قبل الاسترجاع، الـCAS يرفض الكتابة على الدورة الجديدة.
        # `None` في generation = صف قديم/غير موثوق ⇒ الـCAS يرفض بأمان.
        expected_watch_seq = item.origin_watch_seq
        expected_generation = item.origin_watch_generation
        dest = item.chat_id if item.chat_id is not None else self._default_chat_id
        if self._allowed_chats is not None and dest not in self._allowed_chats:
            dest = self._default_chat_id
        try:
            await send_long(dest, item.message, self._bot)
        except RetryAfter as exc:
            self._db.set_inbox_retry_deadline(
                item.id, self._deadline_iso(_retry_after_seconds(exc))
            )
            return
        except TelegramError as exc:
            exhausted = (item.delivery_attempts + 1) >= INBOX_DELIVERY_MAX_ATTEMPTS
            self._db.record_inbox_attempt(
                item.id, now, error=type(exc).__name__, mark_failed=exhausted
            )
            return
        except Exception:
            self._db.clear_inbox_claim(item.id, claim)
            raise
        self._db.mark_inbox_delivered(item.id, now)
        # OHB2-08-05 (Batch 3R-FIX): لو الحدث المسترجَع ممثّل للانتقال **الحالي** للحالة
        # (`transition_status`)، ننسّق مع المُبلّل: نسجّل الانتقال "مُبلّغ" عشان مايعملش
        # إشعار استباقي منافس لنفس الانتقال (إزالة ازدواج عبر العاملين). معزول: أي خطأ
        # هنا ما يبطّلش التسليم (الحدث اتعلّم delivered بالفعل).
        # Batch 3R-FIX2: ننسّق بس لو الحدث هو **العصر الحالي** — حدث قديم اتجاوزه انتقال
        # أحدث (superseded) مايدوسش على `notified_status` الحالي.
        state = self._db.get_notification_state(item.conversation_id)
        current_seq = state.transition_seq if state is not None else None
        if (
            item.transition_status
            and item.transition_seq is not None
            and item.transition_seq == current_seq
            and self._on_owner_delivery is not None
        ):
            try:
                recorded = self._on_owner_delivery(
                    item.conversation_id,
                    item.transition_status,
                    now,
                    expected_watch_seq,
                    expected_generation,
                    item.transition_seq,
                )
                if not recorded:
                    log.info(
                        "الشات %s: هوية الحدث اتغيّرت أثناء استرجاعه %s؛ "
                        "التسليم حصل لكن حالة الإشعار لم تُكتب",
                        item.conversation_id,
                        item.id,
                    )
            except Exception as exc:  # noqa: BLE001
                log.warning(
                    "تعذّر تنسيق تسليم الانتقال %s بعد الاسترجاع (%s)",
                    item.conversation_id, type(exc).__name__,
                )

    def _refresh_title(self, w, conv: dict) -> None:
        """يخزّن العنوان الطازج للشات المتابَع (لو اتغيّر). معزول: أي خطأ ما يوقفش الدورة."""
        try:
            self._refresh_title_guarded(w, conv.get("title") or "")
        except Exception as exc:  # noqa: BLE001
            log.warning(
                "تعذّر تحديث عنوان الشات %s (%s)", w.conversation_id, type(exc).__name__
            )

    async def _handle_missing(self, w) -> None:
        """شات مش ظاهر في الرد: ممكن يكون عطل مؤقت، فنستنى كذا دورة ثم نبلّغ صراحةً."""
        count = self._misses.get(w.conversation_id, 0) + 1
        self._misses[w.conversation_id] = count
        if count < MISSING_LIMIT:
            return
        text = f"الشات «{w.title or 'بدون عنوان'}» لم يعد موجوداً على OpenHands، وتم إيقاف متابعته."
        if await self._deliver(w, text, kind=INBOX_KIND_MISSING):
            self._misses.pop(w.conversation_id, None)
            self._remove_watched(w)

    async def _process_legacy(self, w, conv: dict, state: str | None) -> None:
        """متابعة بدون برومبت مسجّل: الإشعار على انتقال حقيقي من حالة غير منتهية لمنتهية."""
        if is_terminal(state) and not is_terminal(w.last_state):
            try:
                delivered = await self._notify(w, conv, state)
            except TelegramError as exc:
                self._handle_notify_failure(w, exc)
                return
            if not delivered:
                return  # اتسلّم لتليجرام بس التسجيل فشل: هنسيبه متابَع ومانشيلوش
            self._remove_watched(w)
            return
        if self._expired(w.added_at, FOLLOW_TIMEOUT) and not is_terminal(state):
            if await self._notify_timeout(w, conv, state):
                return
        self._advance_state(w, state or "")

    def _terminal_transition(self, w, state: str | None) -> bool:
        """انتقال نهائي جديد: من غير نهائي إلى نهائي، أو بين نهايتين مختلفتين.

        `finished` ثم `error`/`cancelled` حالة نهائية مختلفة، فلا يجوز أن تختفي
        خلف `last_state=finished`. نفس الحالة المتكررة لا تُعدّ انتقالًا جديدًا.
        """
        return is_terminal(state) and (
            not is_terminal(w.last_state) or w.last_state != state
        )

    async def _reconcile_report_delivery(self, w, state: str | None) -> bool:
        """تسوية تسليم تقرير غير محسوم باستخدام هوية حدث الصندوق الدائمة.

        - حدث التسليم الحالي `delivered` ⇒ التقرير وصل فعلًا: نثبّت الحالة ونشيل المتابعة.
        - حدث `pending`/`failed` أو لا يوجد حدث ⇒ النتيجة غير مؤكدة؛ لا نرسل مرة أخرى
          تلقائيًا ونترك `report_state=uncertain` للتوضيح/المهلة.
        """
        try:
            snapshot = self._db.get_notification_state(w.conversation_id)
            seq = snapshot.transition_seq if snapshot is not None else None
            if seq is None:
                return False
            event = self._db.find_inbox_by_event_key(
                self._inbox_event_key(w, INBOX_KIND_TERMINAL, seq)
            )
            if event is None:
                return False
            if event.transition_status and state and event.transition_status != state:
                return False
            if event.delivery_status == INBOX_DELIVERY_DELIVERED:
                self._set_report_state(w, REPORT_STATE_DELIVERED)
                self._remove_watched(w)
                return True
            self._set_report_state(w, REPORT_STATE_UNCERTAIN)
            log.warning(
                "تسليم تقرير الشات %s غير مؤكد (حدث %s بحالة %s)؛ لن نعيد الإرسال تلقائيًا",
                w.conversation_id, event.id, event.delivery_status,
            )
            return False
        except Exception as exc:  # noqa: BLE001
            log.warning(
                "تعذّرت تسوية تسليم تقرير الشات %s (%s)؛ لن نعيد الإرسال تلقائيًا",
                w.conversation_id, type(exc).__name__,
            )
            return False

    async def _process_submitted(self, w, conv: dict, state: str | None) -> None:
        """U01: الانتهاء لازم يتثبت بتقرير أحدث من وقت إرسال البرومبت."""
        submitted = parse_timestamp(w.submitted_at)
        # حالة إرسال غير محسومة: لا نعيد الإرسال أعمى. نراجع حدث الصندوق أولًا.
        if w.report_state in {REPORT_STATE_SENDING, REPORT_STATE_UNCERTAIN}:
            if await self._reconcile_report_delivery(w, state):
                return
            if w.report_state == REPORT_STATE_SENDING:
                try:
                    self._set_report_state(w, REPORT_STATE_UNCERTAIN)
                except Exception as exc:  # noqa: BLE001
                    log.warning(
                        "تعذّر وسم تسليم تقرير الشات %s كغير مؤكد (%s)",
                        w.conversation_id, type(exc).__name__,
                    )
            if self._expired(w.submitted_at, FOLLOW_TIMEOUT):
                await self._notify_terminal_timeout(w, conv, state)
            return
        # إن كان التقرير اتسلّم بالفعل لكن حذف صف المتابعة فشل سابقًا، لا نعيد الإرسال.
        if w.report_state == REPORT_STATE_DELIVERED:
            self._remove_watched(w)
            return
        transition = self._terminal_transition(w, state)
        if is_terminal(state):
            try:
                report = await self._client.get_reply_since(w.conversation_id, submitted)
            except ApiError as exc:
                log.warning(
                    "تعذّر جلب أحداث الشات %s (HTTP %s)، هيتعاود في الدورة الجاية",
                    w.conversation_id, getattr(exc, "status_code", "?"),
                )
                return  # عطل مؤقت: ما نغيّرش الحالة المسجّلة ولا نشيل المتابعة
            if report is not None or (state in _NO_REPORT_STATES and transition):
                try:
                    # علامة write-ahead دائمة قبل الإرسال: لو وقعت العملية بعد قبول
                    # تيليجرام وقبل `delivered`، الدورة الجاية لا ترسل مرة أخرى أعمى.
                    # لو الدورة اتغيّرت أثناء الجلب، نرسل تقرير الدورة القديمة لكن
                    # من غير أي كتابة على الصف الجديد.
                    self._set_report_state(w, REPORT_STATE_SENDING)
                    delivered = await self._notify(
                        w, conv, state, report=report, fresh_only=True
                    )
                except TelegramError as exc:
                    # رفض مؤكد قبل القبول: نرجع لـ pending حتى تُعاد المحاولة بأمان.
                    try:
                        self._set_report_state(w, REPORT_STATE_PENDING)
                    except Exception as marker_exc:  # noqa: BLE001
                        log.warning(
                            "تعذّر إرجاع حالة تقرير الشات %s إلى pending (%s)",
                            w.conversation_id, type(marker_exc).__name__,
                        )
                    self._handle_notify_failure(w, exc)
                    return
                if not delivered:
                    # اتسلّم لتليجرام بس التسجيل فشل، أو عامل آخر يملك نفس الحدث.
                    # `report_state=sending` تمنع أي إعادة إرسال أعمى في الدورة الجاية.
                    return
                self._set_report_state(
                    w,
                    REPORT_STATE_DELIVERED if report is not None else REPORT_STATE_NOT_REQUIRED,
                )
                self._remove_watched(w)
                return
            # OpenHands أكّد حالة نهائية، لكن التقرير النهائي لم يظهر بعد. هذه ليست
            # «مكتملة»: نسجّل الحالة النهائية وحالة التقرير للاستعادة ونستمر في محاولة
            # جلب التقرير حتى يظهر أو تنتهي مهلة الانتظار المحلية.
            self._set_report_state(w, REPORT_STATE_PENDING)
            self._advance_state(w, state)
            if self._expired(w.submitted_at, FOLLOW_TIMEOUT):
                await self._notify_terminal_timeout(w, conv, state)
            return
        if self._expired(w.submitted_at, FOLLOW_TIMEOUT):
            if await self._notify_timeout(w, conv, state):
                return
        if w.report_state == REPORT_STATE_PENDING:
            # المزود رجع غير نهائي بعد terminal مؤقت؛ لا نترك حالة تقرير قديمة.
            self._set_report_state(w, REPORT_STATE_NOT_REQUESTED)
        self._advance_state(w, state or "")

    async def _notify_terminal_timeout(self, w, conv: dict, state: str | None) -> bool:
        """مهلة انتظار التقرير بعد تأكيد حالة نهائية (TIMED_OUT، ليست COMPLETED)."""
        title = conv.get("title") or w.title or "بدون عنوان"
        self._set_report_state(w, REPORT_STATE_TIMED_OUT)
        text = (
            f"انتهت مهلة انتظار التقرير النهائي للشات «{title}» (24 ساعة). "
            f"OpenHands أكّد الحالة النهائية: {state_label(state)}، لكن التقرير لم يظهر. "
            "لم يتم اعتبار المهمة مكتملة. راجع الشات من الموقع."
        )
        if await self._deliver(w, text, kind=INBOX_KIND_TIMEOUT, title=title):
            self._remove_watched(w)
            return True
        return False

    async def _notify_timeout(self, w, conv: dict, state: str | None) -> bool:
        title = conv.get("title") or w.title or "بدون عنوان"
        self._set_report_state(w, REPORT_STATE_TIMED_OUT)
        text = (
            f"انتهت مهلة متابعة الشات «{title}» (24 ساعة) والشات لسه مش منتهي "
            f"(الحالة: {state_label(state)}). تم إيقاف المتابعة، راجعه من الموقع."
        )
        if await self._deliver(w, text, kind=INBOX_KIND_TIMEOUT, title=title):
            self._remove_watched(w)
            return True
        return False

    async def _deliver(self, w, text: str, *, kind: str = INBOX_KIND_MISSING, title: str = "") -> bool:
        # F3: لا نرسل إشعارًا خارجيًا بعد ما دورة المتابعة اتغيّرت. الفحص قبل الإرسال
        # يمنع الحالة الواضحة؛ التغيّر بين الفحص و`send_long` يبقى نافذة لا يمكن إغلاقها
        # بمعاملة SQLite (الإرسال الخارجي مش جزءًا من المعاملة).
        if not self._lifecycle_is_current(w):
            log.info(
                "الشات %s: دورة المتابعة اتغيّرت قبل إرسال %s؛ تم إلغاء الإرسال",
                w.conversation_id, kind,
            )
            return False
        # OHB2-08-05 (Batch 3R): نسجّل **الحدث** في الصندوق **قبل** أي إرسال (event-first)
        # عشان مايتفقدش لو تليجرام فشل أو العملية وقعت. حالة التسليم بتتحدّث بعد المحاولة.
        event_id = self._record_event(w, title, kind, text)
        try:
            await send_long(self._destination(w), text, self._bot)
        except RetryAfter as exc:
            # OHB2-08-02R: 429 على مسار التسليم (مهلة/شات مفقود): نجدول إعادة محاولة
            # دائمة للمحادثة (من غير عدّاد، من غير إزالة) ونرجّع False — ما بنصنّفه فشل.
            self._schedule_retry_after(w, exc)
            if event_id is not None:
                self._db.set_inbox_retry_deadline(
                    event_id, self._deadline_iso(_retry_after_seconds(exc))
                )
            return False
        except TelegramError as exc:
            # فشل التسليم: الحدث باقي `pending` (مايتفقدش)، وبنزوّد ميزانية محاولات
            # المتابعة (وبنشيلها عند الاستنفاد — والحدث يفضل معلّق للاسترجاع).
            if event_id is not None:
                self._db.record_inbox_attempt(
                    event_id, self._now_iso(), error=type(exc).__name__
                )
            self._handle_notify_failure(w, exc)
            return False
        if event_id is not None:
            self._db.mark_inbox_delivered(event_id, self._now_iso())
        return True

    def _now_iso(self) -> str:
        return self._clock().isoformat()

    def _record_event(
        self, w, title: str, kind: str, text: str,
        transition_status: str | None = None, transition_seq: int | None = None,
    ) -> int | None:
        """يسجّل الحدث (event-first) ويرجّع معرّفه، أو None لو التسجيل فشل.

        idempotent: نفس الحدث (نفس `event_key`) يرجّع معرّف الصف الموجود بدل ما يعمل صف
        جديد. معزول: أي خطأ قاعدة بيتسجّل تحذير بس (الإرسال مايتوقفش عليه)، لكن ساعتها
        بنرجّع None (مفيش ضمان استرجاع — والاسترجاع ما بيتأكّدش كإنه حصل).

        `transition_status` = وصف الحالة المرصودة (ميتاداتا). `transition_seq` (Batch 3R-FIX2)
        = هوية الانتقال الدائمة (عصر الاكتشاف). لو فيه صف انتقال غير مُسلّم بنفس (المحادثة،
        الهوية)، القيد الموحّد يرفض الصف وبنرجّع None (مفيش ازدواج لنفس الانتقال بين العاملين).
        """
        key = self._inbox_event_key(w, kind, transition_seq)
        try:
            event_id = self._db.add_inbox_event(
                w.conversation_id, title or w.title or "", kind, text,
                self._now_iso(), event_key=key, chat_id=self._destination(w),
                transition_status=transition_status, transition_seq=transition_seq,
                origin_watch_seq=w.watch_seq,
                origin_watch_generation=w.generation,
            )
            if event_id is None:
                existing = self._db.find_inbox_by_event_key(key)
                return existing.id if existing else None
            return event_id
        except Exception as exc:  # noqa: BLE001
            log.warning(
                "تعذّر تسجيل حدث الصندوق للشات %s (%s)", w.conversation_id, type(exc).__name__
            )
            return None

    def _inbox_event_key(self, w, kind: str, transition_seq: int | None = None) -> str:
        """OHB2-08-05: مفتاح الهوية المنطقية للحدث (idempotency).

        OHB2-08-05 (Batch 3R-FIX2-N1): لأحداث **الانتقال** (اللي ليها `transition_seq`، زي
        `terminal`) المفتاح بيستبدل الحقل المتغيّر `last_state` بـ **هوية الانتقال الدائمة**
        (`transition_seq`) — اللي المُبلّل بيستخدمها كمان. قبل كده كان على `watch_seq` +
        `last_state`، والاتنين **مش بيتغيّروا** لما التسليم يفشل ⇒ انتقال نهائي تانٍ بنفس
        الحالة كان يعيد استخدام نفس المفتاح ويتفقد (العيب N-1). دلوقتي `finished→running→
        finished` بيدي `transition_seq` مختلف ⇒ مفتاح مختلف ⇒ حدث منفصل.

        بنحتفظ بـ `watch_seq` في المفتاح: دورة متابعة جديدة (`watch_seq` جديد) تفضل تعتبر
        الحدث جديدًا (زي اختبار إعادة المتابعة)، وإعادة الاستطلاع لنفس الدورة + نفس الانتقال
        تفضل idempotent. الهوية **الموحّدة** بين العاملين هي `transition_seq` (مفروضة بقيد
        التفرّد الجزئي على `(conversation_id, transition_seq)`)، فده مش تخصيص لسجل مكرّر.

        لباقي الأنواع (timeout/missing/stale_report — من غير `transition_seq`) بنحتفظ
        بالسلوك القديم على `watch_seq` + الحالة (هوية دورة المتابعة)، عشان ما نغيّرش
        دلالات الأنواع غير الانتقالية.
        """
        if transition_seq is not None:
            return (
                f"{w.conversation_id}|{kind}|{w.watch_seq}|{w.generation}|{transition_seq}"
            )
        return f"{w.conversation_id}|{kind}|{w.watch_seq}|{w.last_state or ''}"

    def _record_inbox(
        self, conversation_id: str, title: str, kind: str, text: str, *, event_key: str = ""
    ) -> None:
        """متوافق للخلف: يسجّل حدثًا في الصندوق (event-first، `delivery_status='pending'`).

        المسار الأساسي بقى `_record_event`؛ دي بترجّع للسلوك الافتراضي. معزولة: أي خطأ
        في كتابة الصندوق بيتسجّل تحذير بس ولا يكسر مسار الإشعار. هوية دورة المتابعة
        غير معروفة هنا ⇒ الحدث يُعامل كصف قديم ولا يكتب `notification_state`.
        """
        try:
            self._db.add_inbox_event(
                conversation_id, title, kind, text,
                self._now_iso(),
                event_key=event_key or None,
            )
        except Exception as exc:  # noqa: BLE001
            log.warning(
                "تعذّر تسجيل حدث الصندوق للشات %s (%s)", conversation_id, type(exc).__name__
            )

    def _destination(self, w) -> int:
        chat_id = w.chat_id or self._default_chat_id
        if self._allowed_chats is not None and chat_id not in self._allowed_chats:
            return self._default_chat_id
        return chat_id

    def _expired(self, since_iso: str | None, limit: timedelta) -> bool:
        since = parse_timestamp(since_iso)
        return since is not None and self._clock() - since > limit

    def _deadline_iso(self, delay_seconds: float) -> str:
        """موعد إعادة محاولة مطلق (UTC ISO) = ساعة المراقب + المدة (OHB2-08-02R)."""
        return (self._clock() + timedelta(seconds=delay_seconds)).isoformat()

    def _schedule_retry_after(self, w, exc: RetryAfter) -> None:
        """يسجّل موعد إعادة محاولة **دائم** للمحادثة بعد RetryAfter (429) (OHB2-08-02R).

        ما بيستهلكش عدّاد محاولات، وما بيشيلش المتابعة، وما بيصنّف 429 فشل دائم. بيوقف
        المحادثة دي بس لحد الموعد (fail-safe لو الكتابة فشلت: ممكن نحاول بدري، مش نفقد).
        """
        delay = _retry_after_seconds(exc)
        try:
            scheduled = self._set_retry_deadline(w, self._deadline_iso(delay))
            if not scheduled:
                log.warning(
                    "تغيّرت دورة المتابعة للشات %s أثناء جدولة إعادة المحاولة؛ مش هنسجّلها",
                    w.conversation_id,
                )
                return
        except Exception as exc2:  # noqa: BLE001
            log.warning(
                "تعذّر تسجيل موعد إعادة محاولة الشات %s (%s)؛ هنحاول الدورة الجاية",
                w.conversation_id, type(exc2).__name__,
            )
        log.warning(
            "تليجرام طلب انتظار %.0f ثانية لإشعار الشات %s (429)، هنعيد بعد كده",
            delay, w.conversation_id,
        )

    @staticmethod
    def _log_delivery_failure(w, exc: Exception) -> None:
        # عزل الأخطاء لكل شات؛ نسجّل النوع بس، مش نص الاستثناء (ممكن يحتوي أسرار).
        log.warning(
            "فشل إشعار الشات %s (%s)، هيتعاود في الدورة الجاية",
            w.conversation_id, type(exc).__name__,
        )

    def _on_persist_failure(self, w, state: str, exc: Exception) -> None:
        """فشل تسجيل تسليم اتّبع فعلًا (تليجرام أكّد بس SQLite رفض).

        NTF-13: العلامة الدائمة (watched.pending_delivery_state) **اتكتبت بالفعل** قبل
        محاولة التسجيل، فمافيش حالة in-memory محتاجة تحديث. بنسيب الشات متابَع (ما
        بنشيلوش كإن التسجيل نجح) ونسجّل تحذير؛ الدورة الجاية هتعيد التسجيل قبل أي إرسال.
        """
        log.warning(
            "تعذّر تسجيل تسليم الشات %s (%s)؛ هنسيبه متابَع ونعيد المحاولة قبل أي إرسال",
            w.conversation_id, type(exc).__name__,
        )

    def _handle_notify_failure(self, w, exc: Exception) -> None:
        """فشل إشعار انتهاء: يزوّد العدّاد المستمر، وبعد الحد يستسلم ويسيب المتابعة.

        العدّاد متخزّن في SQLite فمايتصفّرش بإعادة التشغيل. لما يوصل الحد بنشيل المتابعة
        عشان نفس الإشعار مايتحاولش تاني كل دورة. بنسجّل النوع بس (ممكن يحوي أسرار).
        NTF-23: العدّاد والإزالة مشروطان بمعرّف الدورة الملتقَط (`watch_seq`): لو دورة
        جديدة اتعملت أثناء await، قرار الفشل القديم ما يتطبّقش على الدورة الجديدة
        (ما نزوّدش عدّادها ولا نشيلها).
        OHB2-08-02R: `RetryAfter` (429) مش فشل دائم — بنجدول موعد إعادة محاولة **دائم**
        للمحادثة (من غير ما نزوّد العدّاد ولا نصنّفه فشل)، فباقي المتابعات ما بتتأثّرش.
        """
        if isinstance(exc, RetryAfter):
            self._schedule_retry_after(w, exc)
            return
        count = self._increment_retry(w)
        if count == 0:
            return  # الدورة اتغيّرت/الصف مش موجود ⇒ قرار قديم ما يتطبّقش
        if count >= MAX_WATCH_NOTIFY_RETRIES:
            log.warning(
                "استسلمنا من إشعار انتهاء الشات %s بعد %d محاولة فاشلة (%s)؛ هنوقف المتابعة",
                w.conversation_id, count, type(exc).__name__,
            )
            self._remove_watched(w)
        else:
            self._log_delivery_failure(w, exc)

    async def _notify(
        self, w, conv: dict, state: str, report: str | None = None, fresh_only: bool = False
    ) -> bool:
        """يبعت إشعار انتهاء ويسجّله. True = اتسجّل التسليم، False = اتسلّم بس التسجيل فشل/اترفض.

        بيرمي `TelegramError` لو الإرسال نفسه فشل (المستدعي بيتعامل معاها). أخطاء التسجيل
        (SQLite) أو رفض الـCAS لدورة متغيّرة بيرجّعوا False — ما بترميش، فما بتتلخبطش مع
        فشل الإرسال. `False` لا يعني أن تليجرام لم يستلم الرسالة.
        """
        title = conv.get("title") or "بدون عنوان"
        header = f"انتهى الشات: {title}\nالحالة: {state_label(state)}"
        if state == "waiting_for_confirmation":
            header += "\nالشات مستني تأكيدك، افتح الموقع للمتابعة."
        if fresh_only:
            # ما نجيبش "آخر رد" أبداً هنا: ممكن يبقى تقرير قديم. نستخدم بس التقرير
            # الأحدث من البرومبت اللي المراقب لقاه، أو نبعت العنوان بدونه.
            reply = report
        else:
            try:
                reply = await self._client.get_last_reply(w.conversation_id)
            except ApiError:
                reply = None
        text = header + ("\n\n" + reply if reply else "")
        # OHB2-08-05 (Batch 3R): نسجّل **الحدث** في الصندوق **قبل** أي إرسال (event-first)
        # عشان مايتفقدش لو تليجرام فشل أو العملية وقعت. حالة التسليم بتتحدّث بعد المحاولة.
        # Batch 3R-FIX2: الهوية = عصر الانتقال (`note_transition`، idempotent ومشترك مع
        # المُبلّل)، والوصف `transition_status=state`.
        seq = self._db.note_transition(
            w.conversation_id,
            state,
            terminal=True,
            now=self._now_iso(),
            expected_watch_seq=w.watch_seq,
            expected_generation=w.generation,
        )
        event_id = None
        if seq > 0:
            event_id = self._record_event(
                w, title, INBOX_KIND_TERMINAL, text,
                transition_status=state, transition_seq=seq,
            )
            if event_id is None:
                # القيد الموحّد رفض صفًا منافسًا: فيه صف انتقال مشترك بنفس الهوية (نفس العصر)
                # سجّله عامل تاني (المُبلّل). مانبعتش (التاني هيسلّمه مرة واحدة) ومانعلّمش
                # الحالة مسجّلة (عشان ما نحجبش إشعار انتقال حقيقي). بنرجّع False (مفيش تسليم
                # مسجّل من هنا) عشان المستدعي ما يشيلش المتابعة.
                shared = self._db.find_pending_transition(w.conversation_id, seq)
                if shared is not None:
                    log.info(
                        "الشات %s: انتقال %s (عصر %d) مسجّل بالفعل من عامل تاني (حدث %d)؛ المراقب هيتخطّى",
                        w.conversation_id, state, seq, shared.id,
                    )
                    return False
        else:
            log.info(
                "الشات %s: دورة المتابعة اتغيّرت قبل تسجيل الانتقال %s؛ هنبعت التقرير القديم بلا كتابة حالة جديدة",
                w.conversation_id, state,
            )
        try:
            await send_long(self._destination(w), text, self._bot)
        except RetryAfter as exc:
            if event_id is not None:
                self._db.set_inbox_retry_deadline(
                    event_id, self._deadline_iso(_retry_after_seconds(exc))
                )
            raise
        except TelegramError as exc:
            if event_id is not None:
                self._db.record_inbox_attempt(
                    event_id, self._now_iso(), error=type(exc).__name__
                )
            raise
        if event_id is not None:
            self._db.mark_inbox_delivered(event_id, self._now_iso())
        # NTF-13/15: تليجرام أكّد التسليم ⇒ نكتب **علامة التسليم المعلّق** على الصف أول
        # (قبل التسجيل الدائم). لو الدورة اتغيّرت أثناء الإرسال، التسليم القديم لازم
        # يتسجّل في `notification_state`، لكن ممنوع نلمس الصف الجديد.
        try:
            marker_written = self._set_pending_delivery(w, state)
        except Exception as exc:  # noqa: BLE001
            row = self._db.get_watched(w.conversation_id)
            if (
                row is not None
                and row.watch_seq == w.watch_seq
                and row.generation == w.generation
            ):
                self._store_marker(w.conversation_id, state, row.watch_seq)
            log.warning(
                "تعذّر تسجيل علامة تسليم الشات %s (%s)، هنعيد المحاولة قبل أي إرسال",
                w.conversation_id, type(exc).__name__,
            )
            return False
        if not marker_written:
            # الدورة القديمة انتهت أثناء الإرسال. نسجّل التسليم القديم فقط، بلا
            # pending_delivery_state ولا marker على الدورة الجديدة. `_persist_delivery`
            # ممكن يرفض لو ظهرت دورة أحدث؛ الرسالة نفسها اتّبعت بالفعل، لكن التسجيل
            # ما اتمّش، فالمستدعي مايشيلش المتابعة الحالية.
            try:
                persisted = self._persist_delivery(w, state)
            except Exception as exc:  # noqa: BLE001
                self._on_persist_failure(w, state, exc)
                return False
            if not persisted:
                log.info(
                    "الشات %s: الرسالة اتّبعت لكن تسجيل الإشعار اترفض لدورة أقدم؛ "
                    "مفيش كتابة على الدورة الحالية",
                    w.conversation_id,
                )
            return persisted
        self._drop_marker(w.conversation_id)
        try:
            persisted = self._persist_delivery(w, state)
        except Exception as exc:  # noqa: BLE001
            self._on_persist_failure(w, state, exc)
            return False
        if not persisted:
            return False
        self._clear_pending_delivery(w)
        return True

    def _persist_delivery(self, w, state: str) -> bool:
        """تسجيل تسليم حالة نهائية اتّبع فعلًا (تليجرام أكّد). بيرمي لو التسجيل فشل.

        الهوية الملتقَطة (`watch_seq` + `generation`) بتتبعت للـhook، والـhook بيفرضها
        **ذرّيًا عند كتابة `notification_state`**. مفيش فحص مسبق هنا: أي فحص قبل الـhook
        بيسيب نافذة بينه وبين الكتابة. الـhook لازم يرجّع `True` للنجاح و`False` للرفض.
        """
        now = datetime.now(timezone.utc).isoformat()
        if self._on_owner_delivery is not None:
            return bool(
                self._on_owner_delivery(
                    w.conversation_id, state, now, w.watch_seq, w.generation
                )
            )
        return self._db.record_notification_sent_if_current(
            w.conversation_id, state, now, w.watch_seq, w.generation
        )

    def unwatch(
        self, conversation_id: str, *,
        update_id: int | None = None, now: str | None = None,
        outcome: str | None = None,
    ) -> None:
        """يزيل متابعة يدويًا مع الحفاظ على عدم الإرسال المكرّر (NTF-17/20).

        NTF-20: بنسوّي أي تسليم معلّق **دائم** الأول (نسجّله ونمسح العلامة) قبل الحذف —
        عشان إزالة المتابعة ما تفقدش دليل تسليم ممكن تيليجرام يكون قبله بالفعل. كمان
        بنسوّي التلميح in-memory لو بيطابق نفس دورة المتابعة. لو التسجيل فشل، الاستثناء
        بيطلع والصف والعلامة بيفضلوا (retry آمن، مفيش حذف صامت).

        OHB2-WP-07 (NEW-DEF-03): لو `outcome` متمرّر (ومعه `update_id`)، نتيجة التحديث
        بتتسجّل في **نفس معاملة** الحذف/التسجيل (ذرّية كاملة). الافتراضي (`None`) يحفظ
        السلوك القديم بالحرف (مفيش كتابة نتيجة من هنا).
        """
        reconciled = self._db.reconcile_pending_delivery(conversation_id)
        w = self._db.get_watched(conversation_id)
        hint = self._marker_pending.get(conversation_id)
        if reconciled is None and w is not None and self._hint_matches(conversation_id, w):
            # مفيش علامة دائمة، بس فيه تلميح لنفس الدورة ⇒ نكمّل التسجيل الذرّي.
            # بنكمّل التسجيل الأول؛ لو فشل، الاستثناء بيطلع والتلميح بيفضل (retry آمن).
            self._db.remove_watched_completing(
                conversation_id, hint[0], now=now, update_id=update_id, outcome=outcome,
            )
            self._drop_marker(conversation_id)
        else:
            # تسليم اتسوّى بالفعل، أو تلميح قديم/مفيش تلميح ⇒ إزالة عادية (مافيش إرسال مكرّر).
            self._drop_marker(conversation_id)
            self._db.remove_watched(
                conversation_id, update_id=update_id, now=now, outcome=outcome,
            )

    def request_new_lifecycle(
        self, conversation_id: str, title: str = "", chat_id: int | None = None
    ) -> None:
        """NTF-20: نقطة دخول صريحة لبدء دورة متابعة جديدة بأمان (بتنسيق مع التسليم المعلّق).

        بتفوّض لـ `db.add_watched(new_lifecycle=True)` اللي بيثبّت التلميح in-memory (عبر
        الـ hook) ويسوّي أي علامة دائمة (يسجّل `notified_status` ويمسحها) ويولّد `watch_seq`
        جديد — في معاملة واحدة. كده الدليل ما يتفقدش (مفيش إرسال مكرّر) والدورة الجديدة
        نظيفة، وأي تلميح قديم مايقدرش يأثّر عليها (المعرّف مختلف). لو التسجيل فشل، الاستثناء
        بيطلع والدورة الجديدة ما بتتعملش (مفيش فقد صامت).
        """
        self._db.add_watched(conversation_id, title, chat_id, new_lifecycle=True)

    async def _handle_pending_recovery(self, w, state: str | None) -> bool:
        """NTF-15/17: يعالج التسليم المعلّق قبل الإرسال. True = نكمّل المسار العادي، False = نتوقّف.

        حالتان:
        - العلامة الدائمة موجودة (تسليم اتّبعت بس تسجيله الدائم لسه معلّق، أو استرجاع إعادة
          تشغيل): نسجّلها (بدون إعادة إرسال) ونشيل العلامة؛ لو الحالة الحالية زي المعلّقة،
          الإشعار اتّبعت فعلًا ⇒ نشيل المتابعة ونقف؛ غير كده نكمّل عشان الحالة الأحدث توصل.
        - تلميح `_marker_pending` (الإرسال اتقبل بس كتابة العلامة نفسها فشلت): نعيد كتابة
          العلامة **قبل أي إرسال**؛ لو نجحت نكمّل الاسترجاع العادي، لو لسه فاشلة نقف
          (مفيش إعادة إرسال أعمى). التلميح بيتبط بمعرّف دورة المتابعة (`watch_seq`) فمتابعة
          اتعملت من جديد (معرّف مختلف) بتتجاهله. الاستثناءات بتطلع للمستدعي اللي بيعزلها لكل
          شات (M-1).
        """
        if w.pending_delivery_state is None and w.conversation_id in self._marker_pending:
            hint_state, _hint_seq = self._marker_pending[w.conversation_id]
            if self._hint_matches(w.conversation_id, w):
                if not self._set_pending_delivery(w, hint_state):
                    return False
                self._drop_marker(w.conversation_id)
                w = replace(w, pending_delivery_state=hint_state)
            else:
                self._drop_marker(w.conversation_id)  # تلميح قديم: نتجاهله
        if w.pending_delivery_state is not None:
            if not self._recover_pending_delivery(w):
                return False
            if state == w.pending_delivery_state:
                self._remove_watched(w)
                return False
        return True

    def _recover_pending_delivery(self, w) -> bool:
        """NTF-13: يسترجع/يكمّل تسليم معلّق. True = العلامة اتشالت (اتسجّلت)، False = لسه فاشلة.

        الحالة المتسجّلة هي **الحالة اللي اتّبعت فعلًا** (`w.pending_delivery_state`، مش
        الحالة الحالية). كده لو الشات اتحوّل A→B والحالة المعلّقة A، التسجيل بيسجّل A
        (اللي اتّبعت فعلًا)، والمستدعي بيكمّل مع B. لو التسجيل فشل، بنرجّع False والعلامة
        تفضل مكانها (مافيش إعادة إرسال أعمى، ولسه هنعيد المحاولة الدورة الجاية).
        """
        try:
            persisted = self._persist_delivery(w, w.pending_delivery_state)
        except Exception as exc:  # noqa: BLE001
            log.warning(
                "تعذّر تسجيل تسليم الشات %s (%s)، هنعيد المحاولة في الدورة الجاية",
                w.conversation_id, type(exc).__name__,
            )
            return False
        if not persisted:
            return False
        return self._clear_pending_delivery(w)
