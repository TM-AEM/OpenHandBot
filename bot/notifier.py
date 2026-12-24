"""المُبلّغ العام: إشعارات استباقية لكل المحادثات.

- بيستخدم نفس `OpenHandsClient` والقاعدة `Database` وأداة الإرسال `send_long`.
- اللقطات متخزّنة في SQLite (`notification_state`) مش ملف JSON.
- أول تشغيل (مفيش لقطة سابقة) = تأسيس خط أساس بدون إشعار عن المحادثات المنتهية الموجودة.
- التعطيل بوقف التسليم بس، مع استمرار تحديث اللقطات وتعليم الحالة ⇒ مفيش تراكم قديم
  يتّبع عند إعادة التفعيل.

OHB2-08-01: علامة التسليم المعلّق بقت **دائمة** في جدول `notifier_pending` (مش تلميح
in-memory). بتتكتب بعد ما تليجرام يأكّد الإرسال وقبل التسجيل الدائم، وبتفضل بعد إعادة
تشغيل العملية ⇒ الدورة الجاية تسوّيها **قبل أي إرسال** بدل ما تعيد الإرسال أعمى.

ملاحظة صريحة (مفيش exactly-once): تليجرام مابيرجّعش مفتاح idempotency لـ `sendMessage`.
فيه نافذة غامضة غير قابلة للإزالة بين ما تليجرام **يقبل** الرسالة وما نسجّل التسليم
**بشكل دائم** محليًا: لو العملية اتقطعت جوّه النافذة دي، بعد إعادة التشغيل ممكن الرسالة
تتبعت تاني (احتمال ازدواج). بنضيّق النافذة (علامة write-ahead + تسجيل ذرّي) لكن ما
بنلغيهاش، وبنفضّل استرجاع آمن وعدم يقين صريح على فقد إشعار بصمت.

OHB2-FINAL-REPLY-RECOVERY-FINDINGS-REMEDIATION (F-04): جدول تأخير إشعار الاكتمال.
المحاولة الأولى لحظة اكتشاف `finished`؛ وبين المحاولات (6 كحد أقصى) فواصل أسّية
30/60/120/240/480 ثانية، والمحاولة السادسة طرفية: الاستنفاد فيها بيبعت تنبيه الغياب
الصريح فورًا في نفس المحاولة من غير انتظار إضافي. أقصى تأخير ممكن قبل التنبيه
الصريح ≈ 930 ثانية (~15.5 دقيقة) + حتى دورة مُبلّغ واحدة لكل محاولة (الافتراضي
25 ثانية) — أرقام تقريبية لا وعودًا دقيقة، لأن إيقاع الدورات وانحراف الساعة
بيحرّكوها. وطول انتظار الاسترجاع **ما بيتبعتش أي إشعار اكتمال جزئي**: الإشعار كله
محجوب لحد ما الرد يُثبَّت ويُسلَّم، أو تخلص ميزانية الاسترجاع فيتبعت التنبيه الصريح
بغيابه مرة واحدة. الرد اللي اتثبّت فعلًا بيتصمد في الصف (F-01) فإعادة محاولات
التسليم لتليجرام ما بتعيدش الجلب وما بتستهلكش ميزانية الاسترجاع.
"""
from __future__ import annotations

import asyncio
import logging
import uuid
from datetime import datetime, timedelta, timezone

from telegram.error import RetryAfter, TelegramError

from .db import (
    INBOX_CLAIM_LEASE,
    INBOX_DELIVERY_MAX_ATTEMPTS,
    INBOX_KIND_PROACTIVE,
    NotificationState,
)
from .errors import ApiError
from .messages import SANDBOX_ERROR, get_status, is_terminal
from .sender import send_long
from . import response_display

log = logging.getLogger(__name__)

# أقصى عدد محاولات تسليم فاشلة متتالية لإشعار محادثة واحدة قبل الاستسلام (متخزّن في
# SQLite فمايتصفّرش بإعادة التشغيل). ما بيمنعش باقي المحادثات من الإشعار.
MAX_NOTIFY_RETRIES = 5

# OHB2-08-05 (Batch 3R-FIX2-F1): مدة صلاحية حجز الحدث (claim lease). حجز أقدم من كده
# بيتخطّى/يتحرّر (العملية اللي أخدته وقعت قبل ما تحرّره) ⇒ الحدث ما يعلقش محجوزًا للأبد.
# أطول من أي إرسال عادي (ثوانٍ) فمايسببش إرسالًا مزدوجًا عمليًا. المصدر الموحّد في `db`.
_CLAIM_LEASE = INBOX_CLAIM_LEASE

# سقف أمان لعدد الصفحات في دورة واحدة: يمنع حلقة لا نهائية لو الـ API رجّع مؤشرات
# فريدة بلا نهاية (النموذج كان محدود بتكرار المؤشر بس).
MAX_PAGES = 200

STATUS_MESSAGES = {
    "finished": "✅ انتهى تنفيذ المهمة في OpenHands.",
    "error": "❌ حدث خطأ أثناء تنفيذ المهمة.",
    "stuck": "⚠️ يبدو أن وكيل OpenHands عالق.",
    "waiting_for_confirmation": "⏸️ الوكيل ينتظر تأكيدك.",
    SANDBOX_ERROR: "❌ حدث خطأ في بيئة تنفيذ OpenHands.",
}
_DEFAULT_MESSAGE = "⚠️ تغيّرت حالة المحادثة."
_FINAL_REPLY_LABEL = "\n\nرد الـ agent:\n"
# OHB2-AUTO-AGENT-FINAL-RESPONSE: `finished` بدون رد متاح مش نجاح كامل. لازم نقول
# للمالك صريح إن الرد مش متاح بدل ما نبعته كأنه إشعار اكتمال عادي.
_NO_FINAL_REPLY_NOTICE = (
    "\n\n⚠️ مفيش رد نهائي متاح من الـ agent (تعذّر استرجاعه من OpenHands)."
)

# OHB2-FINAL-REPLY-RECOVERY-RELIABILITY: «اكتمل في OpenHands» و«وصل الرد النهائي
# للمستخدم عبر تليجرام» حدثان مختلفان. لو الرد مش ظاهر بعد عند اكتشاف `finished`
# (لسه ما اتكتبش/ما اتنشرش في الـ API)، بنؤجّل **إشعار الاكتمال كله** (الحدث يفضل
# `pending` بموعد استرجاع دائم في الصف) ونعيد الجلب بتراجع أسّي محدود — بدل ما نبعته
# بتنبيه الغياب ونعلّمه `delivered` فنفقد الرد للأبد. لو الميزانية خلصت، ساعتها بس
# بيتبعت التنبيه الصريح (`_NO_FINAL_REPLY_NOTICE`) ويتعامل كتسليم مكتمل أمانةً.
# الحالة كلها متخزّنة في أعمدة `final_reply_*` على صف الصندوق فبتصمد قدام restart،
# وعدادها مستقل عن عدّاد محاولات التسليم لتليجرام (`delivery_attempts`).
# F-04: الجدول الفعلي — المحاولة 1 فورية، ثم فواصل 30/60/120/240/480 ثانية بين
# المحاولات 1←6 (المحاولة 6 هي الطرفية: عند فشلها الميزانية تخلص ويتبعت التنبيه
# الصريح في نفس المحاولة). مجموع الفواصل 930 ثانية ≈ 15.5 دقيقة كحد أقصى قبل
# التنبيه الصريح، + حتى دورة واحدة (25ث افتراضيًا) انحرافًا لكل محاولة. طول
# الانتظار إشعار الاكتمال محجوب كليًا (مش جزئي). التفاصيل في docstring الوحدة.
FINAL_REPLY_MAX_ATTEMPTS = 6
FINAL_REPLY_BACKOFF_BASE_SECONDS = 30.0
FINAL_REPLY_BACKOFF_MAX_SECONDS = 900.0
# تصنيفات نتيجة محاولة الاسترجاع المخزّنة في `final_reply_last_outcome`.
_FINAL_REPLY_OUTCOME_MISSING = "missing"
_FINAL_REPLY_OUTCOME_API_ERROR = "api_error"
_FINAL_REPLY_OUTCOME_FOUND = "found"
_FINAL_REPLY_OUTCOME_EXHAUSTED = "exhausted"


def _compose_message(message: str, status: str | None, reply: str | None) -> str:
    """يبني نص التسليم: الحالة + الرد النهائي (أو تنبيه صريح بغيابه).

    الرد نفسه **مش** بيتخزّن في `notification_inbox` (الجدول ده سقفه صغير)؛ بيتقرأ
    وقت التسليم عشان يفضل مربوطًا بالـ SHA/الحالة اللحظية. غياب الرد عند `finished`
    بيتقال صريح — مفيش رد وهمي ومفيش ادّعاء نجاح كامل.
    """
    if reply:
        return f"{message}{_FINAL_REPLY_LABEL}{reply}"
    if status == "finished":
        return f"{message}{_NO_FINAL_REPLY_NOTICE}"
    return message


def _retry_after_seconds(exc: RetryAfter) -> float:
    """مدة الانتظار اللي تليجرام طلبها (`retry_after`). int ثواني أو timedelta."""
    value = exc.retry_after
    if isinstance(value, timedelta):
        return max(0.0, value.total_seconds())
    try:
        return max(0.0, float(value))
    except (TypeError, ValueError):
        return 0.0


def _parse_retry_deadline(raw: str | None) -> datetime | None:
    """يحلّل موعد إعادة محاولة دائم (UTC ISO). None لو القيمة فاضية/تالفة (fail-safe)."""
    if not raw:
        return None
    try:
        parsed = datetime.fromisoformat(raw)
    except (ValueError, TypeError):
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def format_notification(conv: dict, status: str, base_url: str) -> str:
    """نص إشعار عربي واحد (خام، يتهرّب عند الإرسال)."""
    title = conv.get("title") or "محادثة بدون عنوان"
    message = STATUS_MESSAGES.get(status, _DEFAULT_MESSAGE)
    link = f"{base_url.rstrip('/')}/conversations/{conv.get('id')}"
    return f"{message}\n\nالمحادثة: {title}\nالحالة: {status}\n{link}"


class Notifier:
    def __init__(
        self,
        client,
        db,
        bot,
        chat_id: int,
        interval: int = 25,
        base_url: str = "https://app.all-hands.dev",
        page_size: int = 50,
        clock=None,
        allowed_chats=None,
    ) -> None:
        if not isinstance(interval, int) or isinstance(interval, bool) or interval <= 0:
            raise ValueError("فترة المُبلّغ لازم تكون رقم صحيح موجب")
        if not isinstance(page_size, int) or isinstance(page_size, bool) or page_size <= 0:
            raise ValueError("حجم صفحة المُبلّغ لازم يكون رقم صحيح موجب")
        # وجهات الإشعار المسموحة (محادثات خاصة للمستخدمين المسموحين). الافتراضي = owner.
        self._allowed_chats = frozenset(allowed_chats) if allowed_chats else None
        self._clock = clock or (lambda: datetime.now(timezone.utc))
        self._client = client
        self._db = db
        self._bot = bot
        self._chat_id = chat_id
        self._interval = interval
        self._base_url = base_url
        self._page_size = page_size
        # OHB2-08-01: علامة التسليم المعلّق بقت **دائمة** في `db.notifier_pending`. مفيش
        # تلميح in-memory بيحمل دليل تسليم (كان بيضيع بإعادة التشغيل). الدورة الجاية
        # بتقرأ العلامة من القاعدة وتكمّل التسجيل **قبل أي إرسال**.
        #
        # OHB2-08-02R: مواعيد إعادة المحاولة بعد RetryAfter بقت **دائمة لكل محادثة** في
        # `db.notifier_retry_not_before` (UTC ISO)، مش مؤقّت in-memory. كده الموعد بيفضل
        # بعد إعادة التشغيل، و429 لمحادثة ما بيوقفش باقي المحادثات.
        self._task: asyncio.Task | None = None

    def start(self) -> None:
        self._task = asyncio.create_task(self._run())

    def _deadline_iso(self, delay_seconds: float) -> str:
        """موعد إعادة محاولة مطلق (UTC ISO) = ساعة المُبلّغ + المدة. يستخدم `_clock`
        القابل للحقن في الاختبارات (ساعة وهمية)."""
        return (self._clock() + timedelta(seconds=delay_seconds)).isoformat()

    def record_notification_sent(self, conversation_id: str, status: str, now: str) -> None:
        """كتابة مباشرة للتسجيل بعد نجاح الإرسال (مسار التوافق القديم)."""
        self._db.record_notification_sent(conversation_id, status, now)

    def record_notification_sent_if_current(
        self,
        conversation_id: str,
        status: str,
        now: str,
        expected_transition_seq: int | None = None,
    ) -> bool:
        """CAS: يسجّل التسليم فقط لو عصر الانتقال الحالي ما زال مطابقًا."""
        return self._db.record_notification_sent_if_current(
            conversation_id,
            status,
            now,
            expected_transition_seq,
        )

    def _proactive_event_key(self, conversation_id: str, status: str, seq: int) -> str:
        """مفتاح هوية الحدث الاستباقي = (المحادثة، النوع، رقم عصر الانتقال الدائم).

        OHB2-08-05 (Batch 3R-FIX2): `seq` = عصر **الاكتشاف** (من `note_transition`) — يزيد
        مرة واحدة عند اكتشاف انتقال جديد (حتى لنفس الحالة)، ويثبت خلال كل إعادات المحاولة
        لنفس الانتقال. فـ `finished→running→finished` بيدي رقمين مختلفين ⇒ حدثين منفصلين،
        وإعادة الاستطلاع/إعادة التشغيل لنفس الانتقال بتعيد نفس المفتاح ⇒ مفيش تكرار.
        """
        return f"{conversation_id}|{INBOX_KIND_PROACTIVE}|{seq}"

    def _record_inbox_event(
        self,
        conv: dict,
        conversation_id: str,
        status: str,
        seq: int,
    ) -> int | None:
        """يسجّل **الحدث** الاستباقي في الصندوق (delivery_status='pending') ويرجّع معرّفه.

        بيتنادى عند لحظة اكتشاف الانتقال، **قبل** أي إرسال (event-first). idempotent بنفس
        `event_key`. معزول: أي خطأ قاعدة بيتسجّل تحذير بس، لكن بنرجّع None (مفيش ضمان ربط).

        OHB2-08-05 (Batch 3R-FIX2): بنمرّر `transition_seq=seq` كهوية الانتقال الموحّدة
        (والـ `transition_status=status` وصفية بس). انتقال مختلف بنفس الحالة ليه رقم
        مختلف ⇒ صف منفصل.
        """
        try:
            title = conv.get("title") or "محادثة بدون عنوان"
            message = format_notification(conv, status, self._base_url)
            key = self._proactive_event_key(conversation_id, status, seq)
            event_id = self._db.add_inbox_event(
                conversation_id, title, INBOX_KIND_PROACTIVE, message,
                self._clock().isoformat(), event_key=key, chat_id=self._chat_id,
                transition_status=status, transition_seq=seq,
            )
            if event_id is None:
                # `event_id=None` يعني إما (أ) نفس الـ event_key مسجّل قبل كده (إعادة
                # محاولة لنفس الحدث)، أو (ب) القيد الموحّد رفض صفًا منافسًا (نفس الانتقال
                # مسجّل من عامل تاني). نرجّع معرّف صفنا لو موجود؛ وإلا None (المستدعي بيميّز
                # المشترك عبر `find_pending_transition(seq)`).
                existing = self._db.find_inbox_by_event_key(key)
                return existing.id if existing else None
            return event_id
        except Exception as exc:  # noqa: BLE001
            log.warning(
                "تعذّر تسجيل حدث الصندوق للمحادثة %s (%s)",
                conversation_id, type(exc).__name__,
            )
            return None

    def _record_inbox(self, conv: dict, conversation_id: str, status: str) -> None:
        """متوافق للخلف: يسجّل حدثًا استباقيًا (delivery_status='pending').

        بيُستخدم عصر الانتقال الحالي (من `note_transition`) عشان الهوية تفضل متسقة مع
        المسار الأساسي. معزول: أي خطأ بيتسجّل تحذير بس.
        """
        seq = self._db.note_transition(conversation_id, status, terminal=True, now=self._clock().isoformat())
        self._record_inbox_event(conv, conversation_id, status, seq)

    async def stop(self) -> None:
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass

    async def _run(self) -> None:
        while True:
            try:
                await self.tick()
            except asyncio.CancelledError:
                raise
            except Exception:  # noqa: BLE001
                log.exception("خطأ في دورة المُبلّغ")
            await asyncio.sleep(self._interval)

    # ------------------------------------------------------------------ fetch
    async def _fetch_all(self) -> list[dict]:
        """يجيب كل المحادثات بتتبّع الـ cursor بأمان.

        بيرمي ApiError لو الـ cursor اتكرّر أو الرد/العناصر شكلها غير متوقع — قبل أي
        كتابة حالة، فمايتخزّنش رد مبتور.
        """
        conversations: list[dict] = []
        page_id = None
        seen: set[str] = set()
        pages = 0
        while True:
            result = await self._client.search_conversations(limit=self._page_size, page_id=page_id)
            if not isinstance(result, dict):
                raise ApiError("رد بحث المحادثات شكله غير متوقع")
            items = result.get("items")
            if not isinstance(items, list):
                raise ApiError("رد بحث المحادثات مفيهوش عناصر")
            conversations.extend(it for it in items if isinstance(it, dict))
            next_page = result.get("next_page_id")
            if not next_page:
                break
            if next_page in seen:
                raise ApiError("تكرار في مؤشر ترقيم المحادثات")
            seen.add(next_page)
            page_id = next_page
            pages += 1
            if pages >= MAX_PAGES:
                raise ApiError("عدد صفحات ترقيم المحادثات تعدّى الحد الآمن")
        return conversations

    # ------------------------------------------------------------------- tick
    async def tick(self) -> None:
        # لقطة أول تشغيل (فاضية = مفيش أي لقطة سابقة) لتأسيس خط الأساس بدون إشعار.
        first_run = not self._db.has_notification_states()
        try:
            conversations = await self._fetch_all()
        except ApiError as exc:
            # عطل مؤقت: ما نلمسش اللقطات المخزّنة، ونعيد المحاولة الدورة الجاية.
            log.warning("تعذّر جلب المحادثات للمُبلّغ (%s)، هيتعاود", type(exc).__name__)
            return

        present = {c.get("id") for c in conversations if c.get("id")}
        # OHB2-08-05 (Batch 3R): استرجاع/إعادة محاولة أحداث الصندوق الاستباقية المعلّقة اللي
        # محادثاتها **اختفت من البحث** (المسار العادي مش هيعالجها) — مش اللي لسه ظاهرة
        # (دي مملوكة لـ `_process` وبتتعاد محاولتها هناك، فإعادة المحاولة هنا هتكرّر الإرسال).
        await self._recover_pending_events(exclude_cids=present)
        enabled = self._db.get_notifications_enabled()
        now = self._clock().isoformat()
        for conv in conversations:
            cid = conv.get("id")
            if not cid:
                continue
            try:
                await self._process(conv, first_run, enabled, now)
            except asyncio.CancelledError:
                raise
            except Exception as exc:  # noqa: BLE001
                # عزل الأخطاء: محادثة واحدة ما توقفش الدورة. نسجّل النوع بس (ممكن يحوي أسرار).
                log.error("خطأ غير متوقع في إشعار المحادثة %s (%s)", cid, type(exc).__name__)

    async def _recover_pending_events(self, *, exclude_cids: set[str] | None = None) -> None:
        """يعيد محاولة أحداث الصندوق المعلّقة (event-first recovery).

        بيسترجع الأحداث الاستباقية (`proactive`)، مع استثناء المحادثات اللي عليها علامة
        تسليم معلّق (`notifier_pending` — مملوكة للمسار العادي)، والمحادثات الموجودة في
        `exclude_cids` (ظاهرة في البحث الحالي ⇒ `_process` هيعالجها؛ إعادة المحاولة هنا
        هتكرّر الإرسال).
        """
        now = self._clock().isoformat()
        claim_cutoff = (self._clock() - _CLAIM_LEASE).isoformat()
        try:
            due: list = []
            # OHB2-N10-02 (M1): الأحداث الاستباقية العامة بتتحكم فيها إعداد الإشعارات، زي
            # المسار العادي (`_process`: `if not enabled … return`). لو الإشعارات متعطّلة،
            # ما نسترجعش الأحداث الاستباقية المعلّقة (تفضل `pending` لحد ما تتفعّل تاني).
            if self._db.get_notifications_enabled():
                due += self._db.list_due_pending_inbox(
                    now,
                    kinds=(INBOX_KIND_PROACTIVE,),
                    unclaimed=True,
                    claim_cutoff=claim_cutoff,
                )
            in_flight = self._db.list_notifier_pending()
        except Exception as exc:  # noqa: BLE001
            log.warning("تعذّر جلب أحداث الصندوق المعلّقة (%s)", type(exc).__name__)
            return
        seen: set[int] = set()
        for item in due:
            if item.id in seen:
                continue
            seen.add(item.id)
            if item.conversation_id in in_flight:
                continue
            # F-1 (فرض شاهد الحذف): حدث معلّق لشات عليه شاهد حذف (deleted/deleting/uncertain)
            # مايتسلّمش. الحذف المحلي بيسيب الصف معلّقًا في حالات deleting/uncertain (وسم
            # `superseded` بيحصل بس على الحذف المؤكّد)، فمن غير الحرس ده المُبلّل يبعت محتوى
            # شات اتحذف. فشل مغلق عند خطأ القاعدة (نعتبره متشاهد).
            if self._is_tombstoned(item.conversation_id):
                continue
            if exclude_cids is not None and item.conversation_id in exclude_cids:
                # OHB2-08-05 (Batch 3R-FIX2): المحادثة ظاهرة في البحث الحالي ⇒ `_process`
                # هيعالج **الانتقال الحالي** (أحدث عصر). نتخطّى الحدث اللي هو نفس الانتقال
                # الحالي (عشان ما نبعتهوش مرتين)، لكن **نوصّل** أي حدث قديم اتجاوزه انتقال
                # أحدث (superseded) — عشان إشعار انتقال حقيقي مايتفقدش لما يبقى معلّقًا
                # والانتقال الأحدث عدّاه (السبب الجذري اللي المراجعة لقيته).
                state = self._db.get_notification_state(item.conversation_id)
                current_seq = state.transition_seq if state is not None else None
                if item.transition_seq is None or item.transition_seq == current_seq:
                    continue
            if item.delivery_attempts >= INBOX_DELIVERY_MAX_ATTEMPTS:
                # OHB2-08-05 (Batch 3R-FIX): استنفدنا ميزانية الحدث (بدون RetryAfter) —
                # نعلّمه `failed` بشكل صريح بدل تركه معلّقًا للأبد. الحدث **بيفضل** ظاهرًا.
                try:
                    self._db.mark_inbox_failed(item.id, self._clock().isoformat())
                except Exception as exc:  # noqa: BLE001
                    log.warning(
                        "تعذّر تصنيف الحدث %s فاشلًا (%s)", item.id, type(exc).__name__
                    )
                continue
            try:
                await self._deliver_pending_event(item)
            except asyncio.CancelledError:
                raise
            except Exception as exc:  # noqa: BLE001
                log.error(
                    "خطأ في استرجاع حدث الصندوق %s (%s)", item.id, type(exc).__name__
                )

    def _is_tombstoned(self, conversation_id: str) -> bool:
        """F-1: هل الشات عليه شاهد حذف فعّال؟ **فشل مغلق**: أي خطأ قراءة ⇒ نعتبره متشاهد.

        مسار الاسترجاع بيبعت للمستخدم، فالإخفاء المؤقت أأمن من الإرسال الخاطئ لمحتوى
        شات اتحذف.
        """
        try:
            return self._db.is_deleted(conversation_id)
        except Exception as exc:  # noqa: BLE001 — قاعدة غير متاحة ⇒ فشل مغلق (تخطّي)
            log.warning(
                "تعذّر قراءة شاهد الحذف للشات %s (%s)؛ هيتخطّى (فشل مغلق).",
                conversation_id, type(exc).__name__,
            )
            return True

    async def _fetch_final_reply(
        self, conversation_id: str
    ) -> tuple[str | None, str | None]:
        """يجلب الرد النهائي **مصنّفًا**: (النص, None) عند الوجود بثقة؛
        (None, سبب) عند غياب قابل للاسترجاع المؤجّل؛ (None, None) لو العميل ما
        بيدعمش استرجاع الرد أصلًا (سلوك قديم: تنبيه غياب فوري — العميل الحقيقي
        بيدعم التصنيف دايمًا).

        «نهائي» = رد agent أحدث زمنيًا من آخر رسالة مستخدم (العميل بيفرض ده ويفشل
        مغلقًا عند غياب الطوابع). أي استثناء API/شبكة بيمرّ كما هو — المستدعي
        بيصنّفه `api_error` ويؤجّل، مش بيعتبره غيابًا مؤكدًا.
        """
        classified = getattr(self._client, "get_final_reply_classified", None)
        if callable(classified):
            return await classified(conversation_id)
        getter = getattr(self._client, "get_final_reply", None)
        if not callable(getter):
            return None, None
        reply = await getter(conversation_id)
        if isinstance(reply, str) and reply.strip():
            return reply, None
        return None, _FINAL_REPLY_OUTCOME_MISSING

    def _final_reply_due(self, next_retry_at: str | None) -> bool:
        """هل آن أوان محاولة استرجاع جديدة؟ موعد فاضي/تالف ⇒ أيوة (fail-safe:
        إعادة محاولة، مش فقد رد) — نفس سياسة مواعيد RetryAfter الدائمة."""
        if not next_retry_at:
            return True
        deadline = _parse_retry_deadline(next_retry_at)
        return deadline is None or self._clock() >= deadline

    def _schedule_final_reply_outcome(
        self, event_id: int, conversation_id: str, outcome: str, current_attempts: int
    ) -> bool:
        """يسجّل نتيجة محاولة استرجاع. يرجّع True لو الميزانية استنفدت (المستدعي
        بيبعته دلوقتي بتنبيه الغياب الصريح)، وFalse لو اتأجّل بثبات لميعاد جاي.

        `current_attempts` = عدّاد الاسترجاع الحالي للحدث قبل المحاولة دي. التأجيل
        أسّي محدود (30ث ← 900ث) ومتخزّن دائمًا في الصف فبيصمد قدام restart. هذه
        المحاولات مستقلة تمامًا عن محاولات التسليم لتليجرام.
        """
        attempts = current_attempts + 1
        if attempts >= FINAL_REPLY_MAX_ATTEMPTS:
            self._db.record_final_reply_attempt(
                event_id, outcome=_FINAL_REPLY_OUTCOME_EXHAUSTED, next_retry_at=None
            )
            log.warning(
                "المحادثة %s: استنفدنا ميزانية استرجاع الرد النهائي بعد %d محاولة "
                "(آخر نتيجة: %s)؛ هيتبعت تنبيه صريح بغيابه ومش هيتعاد استرجاعه",
                conversation_id, attempts, outcome,
            )
            return True
        delay = min(
            FINAL_REPLY_BACKOFF_BASE_SECONDS * (2 ** (attempts - 1)),
            FINAL_REPLY_BACKOFF_MAX_SECONDS,
        )
        self._db.record_final_reply_attempt(
            event_id, outcome=outcome, next_retry_at=self._deadline_iso(delay)
        )
        logger = log.warning if outcome == _FINAL_REPLY_OUTCOME_API_ERROR else log.info
        logger(
            "المحادثة %s: الرد النهائي لسه مش متاح (%s)؛ هيتعاد استرجاعه بعد %.0f ثانية (محاولة %d/%d)",
            conversation_id, outcome, delay, attempts, FINAL_REPLY_MAX_ATTEMPTS,
        )
        return False

    def _persist_final_reply(self, event_id: int, conversation_id: str, reply: str) -> str:
        """يثبّت الرد المُتحقق منه في الصف (F-01) ويرجّع النص الموثوق للتسليم.

        أول تثبيت يفوز: لو الصف فيه رد مُثبَّت أصلًا (سباق نادر)، بنرجّع المُثبَّت ده
        مش الوارد — الرد المُثبَّت ما بيتبدلش أبدًا. فشل الكتابة (قاعدة واقعة) بيتنبّه
        بس والتسليم بيكمل بالنص اللي في الإيد دلوقتي: ده **مش** نجاح كاذب، لأن
        المستخدم ما بيستلمش حاجة لحد ما تليجرام يقبل الإرسال فعلًا؛ ولو الإرسال فشل،
        الدورة الجاية بتعيد الجلب (قابل للاسترجاع) لأن التثبيت ما حصلش.
        """
        try:
            if self._db.persist_final_reply_text(event_id, reply):
                return reply
        except Exception as exc:  # noqa: BLE001
            log.warning(
                "تعذّر تثبيت الرد النهائي للمحادثة %s (%s)؛ التسليم هيكمل بالنص الحالي",
                conversation_id, type(exc).__name__,
            )
            return reply
        existing = self._db.get_inbox_item(event_id)
        if existing is not None and existing.final_reply_text:
            return existing.final_reply_text
        return reply

    async def _resolve_final_reply(
        self,
        *,
        conversation_id: str,
        event_id: int | None,
        attempts: int,
        next_retry_at: str | None,
        persisted_text: str | None,
    ) -> tuple[str | None, bool]:
        """سياسة استرجاع الرد النهائي الموحّدة للمسارين (F-03) — مصدر وحيد للسياسة.

        يرجّع (الرد الموثوق أو None، deferred): `deferred=True` يعني «ما تبعتش حاجة
        دلوقتي» (لسه في ميعاد الاسترجاع، أو اتأجل بثبات لميعاد جاي) والمستدعي بيرجع
        فورًا. الترتيب:
        1. رد مُثبَّت صالح (`persisted_text`) ⇒ يُستخدم مباشرة من غير جلب API ولا
           استهلاك ميزانية استرجاع (F-01) — حتى لو الـ API وقع بعد التثبيت.
        2. ميعاد الاسترجاع (`next_retry_at`) لسه ما جاش ⇒ deferred من غير جلب.
        3. جلب ⇒ وُجد: تثبيت فوري في الصف ثم (النص، False)؛ غياب/خطأ API: جدولة
           واحدة عبر `_schedule_final_reply_outcome` — اتأجل ⇒ (None, True)؛
           الميزانية خلصت ⇒ (None, False) فيسقط المستدعي لتنبيه الغياب الصريح.
        `event_id=None` (مسار `_process` المتدهور بلا صف حدث): مفيش تأجيل دائم
        ممكن ⇒ نفس السلوك القديم (تنبيه فوري) مع تنبيه في اللوج.
        استثناءات الجلب (API/شبكة) بتتصنّف `api_error` هنا؛ استثناءات كتابة الجدولة
        بتمرّ كما هي — المستدعي بيحرّر الحجز لو معاه واحد (F-06).
        """
        if persisted_text:
            return persisted_text, False
        if not self._final_reply_due(next_retry_at):
            return None, True
        try:
            reply, missing_reason = await self._fetch_final_reply(conversation_id)
        except asyncio.CancelledError:
            raise
        except Exception as exc:  # noqa: BLE001 — API/شبكة: مؤقت قابل للاسترجاع
            missing_reason = _FINAL_REPLY_OUTCOME_API_ERROR
            log.warning(
                "المحادثة %s: فشل استرجاع الرد النهائي (%s)؛ هيتعاد في ميعاده",
                conversation_id, type(exc).__name__,
            )
            reply = None
        if missing_reason is not None:
            if event_id is None:
                log.warning(
                    "المحادثة %s: الرد النهائي مش متاح (%s) ومفيش حدث صندوق للتأجيل؛ هيتبعت التنبيه فورًا",
                    conversation_id, missing_reason,
                )
                return None, False
            exhausted = self._schedule_final_reply_outcome(
                event_id, conversation_id, missing_reason, attempts
            )
            return None, not exhausted
        if reply and event_id is not None:
            reply = self._persist_final_reply(event_id, conversation_id, reply)
        return reply, False

    async def _deliver_display(self, chat_id: int, message: str, status: str | None) -> None:
        """يبعت الإشعار؛ ولو ده عرض اكتمال بيتتبّع كعنصر مؤقت (OHB2-R2).

        العرض بيتسجّل بجيل الشات الحالي. لو الجيل اتغيّر أثناء الإرسال (مدخل مالك
        جديد) بنوقف باقي الأجزاء وبنشيل اللي اتبعت. الحالات غير `finished` مش عرض
        رد ⇒ مش بتتتبّع، فمش بتتحذف مع المدخل الجديد (إشعارات حالة مستقلة).
        """
        if status != "finished":
            await send_long(chat_id, message, self._bot)
            return
        generation = self._db.response_generation(chat_id)
        now = self._clock().isoformat()

        async def on_part(message_id: int) -> bool:
            return await response_display.track_response_part(
                self._db, self._bot, chat_id, generation, message_id, now
            )

        await send_long(chat_id, message, self._bot, on_part=on_part)

    async def _deliver_pending_event(self, item) -> None:
        """يبعت حدثًا معلّقًا (استرجاع) ويحدّث حالته. الحدث **بيفضل موجود** دايمًا.

        OHB2-08-05 (Batch 3R-FIX2-F1): بيحجز الصف **ذرّيًا** قبل الإرسال (claim lease)،
        فلو العاملين حاولوا نفس الحدث معًا واحد بس يبعت (التاني بيشوف الحجز ويسيب). الحجز
        بيتشال في `record_inbox_attempt`/`mark_inbox_delivered`/`set_inbox_retry_deadline`.
        """
        claim = uuid.uuid4().hex
        now = self._clock().isoformat()
        cutoff = (self._clock() - _CLAIM_LEASE).isoformat()
        if not self._db.claim_pending_inbox(item.id, claim, now, cutoff=cutoff):
            return  # عامل تاني حجزه/سلّمه لحظة كده ⇒ ما نرسلش
        dest = item.chat_id if item.chat_id is not None else self._chat_id
        if self._allowed_chats is not None and dest not in self._allowed_chats:
            dest = self._chat_id
        # OHB2-FINAL-REPLY-RECOVERY-RELIABILITY + F-03/F-06: مرحلة الاسترجاع بنفس
        # سياسة `_process` حرفيًا (`_resolve_final_reply` — بوابة الميعاد، الرد
        # المُثبَّت، الجلب، والتثبيت/التأجيل). أي استثناء من المرحلة دي (كتابة
        # جدولة/قاعدة) بيحرّر الحجز **برمزنا إحنا** — `clear_inbox_claim` محمي
        # بالرمز فما بيأثرش على حجز عامل تاني — وبيرمي عشان الاستثناء يتعزل فوق؛
        # الحدث يفضل `pending` وقابل للاسترجاع فورًا من غير انتظار انتهاء الـ
        # lease. لو تحرير الحجز نفسه فشل (القاعدة واقعة) فالـ lease (5 دقائق) هو
        # الـ backstop كما كان — ما بنضعفش حماية التزامن أبدًا.
        final_reply: str | None = None
        if item.transition_status == "finished":
            try:
                final_reply, deferred = await self._resolve_final_reply(
                    conversation_id=item.conversation_id,
                    event_id=item.id,
                    attempts=item.final_reply_attempts,
                    next_retry_at=item.final_reply_next_retry_at,
                    persisted_text=item.final_reply_text,
                )
            except BaseException:
                try:
                    self._db.clear_inbox_claim(item.id, claim)
                except Exception:  # noqa: BLE001 — الـ lease هو الـ backstop
                    pass
                raise
            if deferred:
                # مؤجّل (ميعاد لسه ما جاش أو اتأجل بثبات): حرّر الحجز واخرج من
                # غير إرسال. التحرير هنا آمن حتى لو الكتابة حرّرته أصلًا (no-op).
                self._db.clear_inbox_claim(item.id, claim)
                return
        try:
            await self._deliver_display(
                dest,
                _compose_message(item.message, item.transition_status, final_reply),
                item.transition_status,
            )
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
            # فشل غير متوقّع قبل التسجيل: نحرّر الحجز عشان الحدث مايتعلّقش محجوز للأبد.
            self._db.clear_inbox_claim(item.id, claim)
            raise
        self._db.mark_inbox_delivered(item.id, now)
        # OHB2-08-05 (Batch 3R-FIX): لو الحدث المسترجَع ممثّل للانتقال **الحالي** للحالة
        # (`transition_status`)، نسجّل الانتقال "مُبلّغ" عشان المُبلّل مايعيدش إرسال نفس
        # الانتقال الاستباقي لاحقًا (مصدر الازدواج في H-1). معزول: أي خطأ هنا ما يبطّلش
        # التسليم (الحدث اتعلّم delivered بالفعل).
        # Batch 3R-FIX2: ننسّق بس لو الحدث هو **العصر الحالي** — حدث قديم اتجاوزه انتقال
        # أحدث (superseded) مايدوسش على `notified_status` الحالي (ده كان ممكن يسبّب ازدواج
        # للانتقال الحالي).
        state = self._db.get_notification_state(item.conversation_id)
        current_seq = state.transition_seq if state is not None else None
        if (
            item.transition_status
            and item.transition_seq is not None
            and item.transition_seq == current_seq
        ):
            try:
                recorded = self.record_notification_sent_if_current(
                    item.conversation_id,
                    item.transition_status,
                    now,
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
                    "تعذّر تسجيل انتقال %s مُبلّغ بعد الاسترجاع (%s)",
                    item.conversation_id, type(exc).__name__,
                )

    async def _process(self, conv: dict, first_run: bool, enabled: bool, now: str) -> None:
        cid = conv.get("id")
        status = get_status(conv)

        # OHB2-C7 (RESURRECTION-FIX): شات اتحذف محليًا ⇒ نتخطّاه تمامًا. الحذف المحلي شال
        # لقطة الإشعار، فبدون الحرس ده الشات (لسه موجود بعيدًا) هيبان «جديد»
        # للمُبلّل الاستباقي ويتبعتله إشعار لشات شاله المستخدم. مفيش كتابة ولا إرسال.
        if self._db.is_deleted(cid):
            return

        # OHB2-08-01: تسليم معلّق **دائم** من دورة سابقة (تليجرام أكّد بس التسجيل فشل،
        # أو استرجاع بعد إعادة تشغيل): نسوّيه (نسجّل الحالة اللي اتّبعت فعلًا ونمسح
        # العلامة) **قبل** أي قرار إرسال. لو التسجيل لسه فاشل، نستنى الدورة الجاية —
        # ما نرسلش تاني. ده اللي بيمنع الإرسال الأعمى بعد restart.
        #
        # M-02: من هنا حتى snapshot أدناه **ما ينفعش** يتضاف `await`. البنية المدعومة
        # فيها Notifier واحد على event loop واحد؛ الفصل ده هو اللي يضمن ألا ينشئ كاتب
        # كاتب جديد بين المصالحة والكتابة. أي multi-writer يحتاج CAS إضافي على snapshot.
        pending = self._db.get_notifier_pending(cid)
        if pending is not None:
            try:
                outcome = self._db.reconcile_notifier_pending_outcome(cid, now)
            except Exception as exc:  # noqa: BLE001
                log.warning(
                    "تعذّر تسجيل إشعار المحادثة %s المعلّق (%s)، هنعيد المحاولة في الدورة الجاية",
                    cid, type(exc).__name__,
                )
                return
            if not outcome.persisted:
                # العلامة كانت موجودة عند بداية الدورة، لكن التسوية لم تسجّل الحالة:
                # إما رفضت الهوية/الحدث، أو اختفت العلامة قبل المعاملة. الحالتان آمنتان
                # للتوقف؛ لا نكمل إلى snapshot حتى لا نكتب فوق دورة أحدث.
                return

        # OHB2-08-02R: موعد إعادة المحاولة **الدائم** للمحادثة دي بعد RetryAfter. لو لسه
        # ما عدّاش، نتخطّى المحادثة دي بس (مش الدورة كلها) — 429 لمحادثة ما بيوقفش باقي
        # المحادثات. لو الموعد عدّى (أو القيمة تالفة) نمسحه ونكمّل عادي. موعد **منتهي** أو
        # غير صالح ⇒ إعادة محاولة (fail-safe)، مش فقد إشعار.
        raw_deadline = self._db.get_retry_not_before(cid)
        if raw_deadline is not None:
            deadline = _parse_retry_deadline(raw_deadline)
            if deadline is not None and self._clock() < deadline:
                return
            try:
                self._db.clear_retry_not_before(cid)
            except Exception as exc:  # noqa: BLE001
                log.warning(
                    "تعذّر مسح موعد إعادة محاولة إشعار %s (%s)، هيتخطّى",
                    cid, type(exc).__name__,
                )
                # OHB2-WP-05 (DEF-007): الرسالة بتقول «هيتخطّى» — لازم نرجع فعلًا. من غير
                # `return` كنا بنكمّل ونبعت إشعار رغم إن موعد إعادة المحاولة لسه قايم.
                return

        # أول تشغيل (مفيش لقطة سابقة خالص): تأسيس خط أساس بدون إشعار — حتى عن
        # المحادثات المنتهية الموجودة، عشان ما نغرقش المستخدم بإشعارات قديمة.
        if first_run:
            self._db.upsert_notification_state(
                cid, status=status, notified_status=status, retry_count=0, updated_at=now
            )
            return

        # نقرأ اللقطة الطازجة **هنا** (مش من بداية الدورة): أي كاتب تاني ممكن يكون
        # علّم نفس الحالة أثناء مرحلة جلب المُبلّغ. القراءة المتأخرة دي بتسدّ نافذة
        # الازدواج المؤكّدة (stale snapshot). محادثة ظهرت بعد خط الأساس ⇒ لقطة جديدة.
        snap = self._db.get_notification_state(cid) or NotificationState(cid)

        terminal = is_terminal(status)
        # OHB2-08-05 (Batch 3R-FIX2): نسجّل **عصر الاكتشاف** (idempotent) — يثبت خلال كل
        # إعادات المحاولة لنفس الانتقال، ويزيد مرة واحدة لكل انتقال جديد (حتى بنفس الحالة
        # بعد رجوع غير نهائي).
        seq = self._db.note_transition(cid, status, terminal=terminal, now=now)
        # انتقال مؤهّل = حالة نهائية لسه ماتعاملناش معاها (`notified_status` لسه مش
        # نفس الحالة). تكرار نفس الحالة النهائية ما بيعملش إشعار تاني.
        eligible = terminal and snap.notified_status != status
        if not eligible:
            # مفيش إشعار: نحدّث الحالة المرصودة ونعلّم إننا حاسبناها.
            self._db.upsert_notification_state(
                cid, status=status, notified_status=status, updated_at=now
            )
            return

        if not enabled:
            # تسليم مكتوم (معطّل): نعلّم الحالة "محسوبة" عشان إعادة التفعيل ما
            # تبعتش إشعار قديم متأخر. (مفيش حدث في الصندوق.)
            self._db.upsert_notification_state(
                cid, status=status, notified_status=status, retry_count=0, updated_at=now
            )
            return

        # حدث أولًا (event-first): نسجّل الحدث قبل أي إرسال عشان مايتفقدش لو تليجرام فشل.
        # الهوية = رقم عصر الانتقال (`seq`)، والوصف = `status`.
        event_id = self._record_inbox_event(
            conv, cid, status, seq,
        )

        # OHB2-08-05 (Batch 3R-FIX2): لو `_record_inbox_event` رجّعت None، فيه صف انتقال
        # معلّق **مشترك** بنفس الهوية (نفس عصر الانتقال) سجّله العامل التاني. ساعتها إحنا
        # **مش** مالكين الحدث: ما نبعتش (التاني هيسترجعه ويبعت مرة واحدة) وما نعلّمش الحالة
        # محسوبة (عشان ما نحجبش إشعار انتقال حقيقي). انتقال مختلف بنفس الحالة ليه رقم مختلف
        # ⇒ مش مشترك (مايتحجبش).
        shared = self._db.find_pending_transition(cid, seq) if event_id is None else None
        if shared is not None:
            log.info(
                "المحادثة %s: انتقال %s (عصر %d) مسجّل بالفعل من عامل تاني (حدث %d)؛ المُبلّل هيتخطّى",
                cid, status, seq, shared.id,
            )
            return

        # OHB2-FINAL-REPLY-RECOVERY-RELIABILITY + F-03: نقرأ صف الحدث الدائم لتمرير
        # حالة الاسترجاع (محاولات/ميعاد/نص مُثبَّت) لسياسة `_resolve_final_reply`
        # الموحّدة أدناه — بوابة الميعاد نفسها بقت جوه السياسة دي (مصدر وحيد)،
        # وفحص ميزانية التسليم أدناه يسبقها كالعادة.
        event_item = None
        if status == "finished" and event_id is not None:
            event_item = self._db.get_inbox_item(event_id)

        if snap.retry_count >= MAX_NOTIFY_RETRIES:
            # استنفدنا ميزانية الإشعار: نعلّم الحدث `failed` (باقي ظاهر للمستخدم) بدل ما
            # يفضل معلّق للأبد، ونسجّل الحالة محسوبة عشان مايحجبش باقي المحادثات.
            log.warning("تخطّي إشعار المحادثة %s: استنفدنا المحاولات (%d)", cid, snap.retry_count)
            if event_id is not None:
                self._db.record_inbox_attempt(
                    event_id, now, error="retry_exhausted", mark_failed=True
                )
            self._db.upsert_notification_state(
                cid, status=status, notified_status=status, retry_count=0, updated_at=now
            )
            return

        # OHB2-FINAL-REPLY-RECOVERY-RELIABILITY + F-03: مرحلة جلب الرد النهائي
        # منفصلة عن مرحلة الإرسال وبنفس سياسة `_deliver_pending_event` حرفيًا
        # (`_resolve_final_reply`): رد مُثبَّت ⇒ استخدام مباشر؛ غياب قابل للاسترجاع
        # أو فشل API مؤقت ⇒ تأجيل دائم في الصف والرجوع من غير إرسال (الاكتمال في
        # OpenHands مش معناه إن الرد اتسلّم)؛ استنفاد الميزانية ⇒ السقوط لتنبيه
        # الغياب الصريح الحالي في نفس المحاولة دي. استثناءات كتابة الجدولة بتمرّ
        # لعزل الدورة فوق (F-06): مفيش إرسال ولا نجاح كاذب عند فشل الكتابة.
        final_reply: str | None = None
        if status == "finished":
            final_reply, deferred = await self._resolve_final_reply(
                conversation_id=cid,
                event_id=event_id,
                attempts=event_item.final_reply_attempts if event_item is not None else 0,
                next_retry_at=(
                    event_item.final_reply_next_retry_at if event_item is not None else None
                ),
                persisted_text=(
                    event_item.final_reply_text if event_item is not None else None
                ),
            )
            if deferred:
                return  # مؤجّل بثبات — يفضل pending لميعاد الاسترجاع الجاي

        try:
            message = _compose_message(
                format_notification(conv, status, self._base_url), status, final_reply
            )
            await self._deliver_display(self._chat_id, message, status)
        except RetryAfter as exc:
            # OHB2-08-02R: تليجرام طلب انتظار (429). **مش** فشل دائم: ما نزوّدش عدّاد
            # المحاولات، وما نعلّمش الحالة. نسجّل موعد إعادة محاولة **دائم** (UTC) للمحادثة
            # دي بس، فالحالة تفضل مؤهّلة وباقي المحادثات ما بتتأثّرش. لو الكتابة فشلت،
            # نتخطّى بلا عدّاد (fail-safe: ممكن نحاول بدري، مش نفقد إشعار).
            delay = _retry_after_seconds(exc)
            try:
                self._db.set_retry_not_before(cid, self._deadline_iso(delay))
            except Exception as exc2:  # noqa: BLE001
                log.warning(
                    "تعذّر تسجيل موعد إعادة محاولة إشعار %s (%s)؛ هنحاول الدورة الجاية",
                    cid, type(exc2).__name__,
                )
            if event_id is not None:
                self._db.set_inbox_retry_deadline(event_id, self._deadline_iso(delay))
            log.warning(
                "تليجرام طلب انتظار %.0f ثانية لإشعار المحادثة %s (429)، هنعيد بعد كده",
                delay, cid,
            )
            return
        except TelegramError as exc:
            # فشل التسليم: نحدّث الحالة المرصودة بس **من غير** ما نعلّمها "محسوبة"
            # (notified_status يفضل زي ما هو) عشان يتعاود. العدّاد مستمر ومحدود.
            count = self._db.bump_notification_retry(cid, now)
            if event_id is not None:
                self._db.record_inbox_attempt(event_id, now, error=type(exc).__name__)
            self._db.upsert_notification_state(cid, status=status, updated_at=now)
            log.warning(
                "فشل إشعار المحادثة %s (%s)، المحاولة %d/%d",
                cid, type(exc).__name__, count, MAX_NOTIFY_RETRIES,
            )
            if count >= MAX_NOTIFY_RETRIES:
                log.warning("استسلمنا من إشعار المحادثة %s بعد %d محاولة فاشلة", cid, count)
            return

        # تليجرام أكّد النجاح. OHB2-08-01: نسجّل **علامة تسليم معلّق دائمة** الأول (بعد
        # التأكيد وقبل التسجيل الدائم)، مربوطة بحدث الصندوق وهوية الانتقال (Batch 3R).
        # لو الكتابة نفسها فشلت، ما بنسجّلش النجاح الدائم (notified_status يفضل زي ما هو)
        # فالحالة تفضل مؤهّلة، لكن **مفيش علامة دائمة** — نافذة إعادة إرسال معترف بيها
        # (مفيش exactly-once). الحدث يفضل `pending` وبيتعاود بالاسترجاع.
        try:
            self._db.set_notifier_pending(
                cid, status, now, event_id=event_id, transition_seq=seq
            )
        except Exception as exc:  # noqa: BLE001
            log.warning(
                "تعذّر تسجيل علامة تسليم إشعار %s (%s)؛ ممكن يتعاد الإرسال بعد إعادة تشغيل",
                cid, type(exc).__name__,
            )
            return

        # تسجيل ذرّي: ينجح أو يفشل مع بعض. لو نجح، العلامة اتمسحت واللقطة اتحدّثت والحدث
        # اتعلّم `delivered` والعدّاد اترقّى ⇒ مفيش إعادة إرسال. لو فشل، العلامة **تفضل**.
        try:
            self._db.reconcile_notifier_pending(cid, now)
        except Exception as exc:  # noqa: BLE001
            log.warning(
                "تعذّر تسجيل إشعار المحادثة %s بعد تسليم ناجح (%s)، هنعيد المحاولة قبل أي إرسال",
                cid, type(exc).__name__,
            )
