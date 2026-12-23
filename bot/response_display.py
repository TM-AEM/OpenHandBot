"""عرض رد الـ agent كعنصر **مؤقت** في تيليجرام (OHB2-AUTO-AGENT-REPLY-INVALIDATION-R2).

العقد:
- كل رسالة تيليجرام بتُنشأ لعرض رد الـ agent (أجزاء نصية أو ملف `report.md`) بتتسجّل
  بجيل الشات الحالي في `agent_response_display`.
- أول مدخل مالك جديد (أي رسالة/أمر/مرفق) بيبدأ **جيل جديد** ويحذف رسائل العرض القديمة
  **قبل** أي معالجة للرسالة الجديدة.
- أي جزء بيتسلّم بعد تغيّر الجيل (سباق تسليم/مدخل) بيتشال فورًا وباقي الأجزاء ما بتتبعتش.

حدود تيليجرام (موثّقة، مش قابلة للتجاوز من البوت):
- حذف رسالة أقدم من **48 ساعة** مرفوض (`BadRequest`)، وبعض الحالات بلا صلاحية حذف.
- الرسائل المرفوضة نهائيًّا **مايتعاودش** حذفها؛ بتتسجّل في `last_delete_error` واللوج
  وبس — مفيش ادّعاء نجاح، ومفيش حلقة إعادة لا نهائية.
"""
from __future__ import annotations

import logging

from telegram.error import BadRequest, Forbidden, RetryAfter, TelegramError

from .database_ports import ResponseDisplayStore

log = logging.getLogger(__name__)

# نصوص تيليجرام اللي بتعني «الرسالة مش موجودة» ⇒ الحذف **نجح فعليًا** (idempotent).
_GONE_MARKERS = (
    "message to delete not found",
    "message is not found",
    "message not found",
)
# نصوص بتعني رفضًا دائمًا (عمر الرسالة > 48 ساعة، أو مفيش صلاحية حذف).
_PERMANENT_MARKERS = (
    "message can't be deleted",
    "message can not be deleted",
    "message can't be edited",
    "not enough rights",
)


def classify_delete_error(exc: TelegramError) -> str:
    """يصنّف فشل الحذف: `already_gone` | `permanent` | `transient`."""
    text = str(exc).lower()
    if any(marker in text for marker in _GONE_MARKERS):
        return "already_gone"
    if isinstance(exc, Forbidden):
        return "permanent"
    if isinstance(exc, RetryAfter):
        return "transient"
    if isinstance(exc, BadRequest) and any(marker in text for marker in _PERMANENT_MARKERS):
        return "permanent"
    return "transient"


async def delete_response_messages(
    bot, chat_id: int, message_ids: tuple[int, ...]
) -> tuple[int, int, int]:
    """يحذف رسائل عرض الرد. يرجّع (تم حذفها، كانت مختفية، فشلت).

    محاولة **واحدة** لكل رسالة: الفشل بيتسجّل ومايتعاودش تلقائيًا (لا 48 ساعة ولا
    صلاحيات هتتغيّر بإعادة المحاولة)، عشان مايتحوّلش لحلقة لا نهائية ولا يعطّل
    معالجة رسالة المالك الجديدة.
    """
    deleted = gone = failed = 0
    for message_id in message_ids:
        try:
            await bot.delete_message(chat_id=chat_id, message_id=message_id)
            deleted += 1
        except TelegramError as exc:
            outcome = classify_delete_error(exc)
            if outcome == "already_gone":
                gone += 1
                log.info(
                    "R2: رسالة العرض %s/%s محذوفة بالفعل (%s)",
                    chat_id, message_id, type(exc).__name__,
                )
            else:
                failed += 1
                log.warning(
                    "R2: تعذّر حذف رسالة العرض %s/%s (%s، %s) — مش هنعيد المحاولة",
                    chat_id, message_id, outcome, type(exc).__name__,
                )
        except Exception as exc:  # noqa: BLE001 — فشل الحذف مايكسرش أي مسار
            failed += 1
            log.warning(
                "R2: خطأ غير متوقّع في حذف رسالة العرض %s/%s (%s)",
                chat_id, message_id, type(exc).__name__,
            )
    return deleted, gone, failed


async def invalidate_previous_response(
    db: ResponseDisplayStore, bot, chat_id: int, *, update_id: int | None, now: str
) -> int | None:
    """مدخل مالك جديد ⇒ جيل جديد + حذف عرض الرد السابق فورًا.

    يرجّع الجيل الجديد، أو `None` لو نفس التحديث اتعالج قبل كده (إعادة تسليم ⇒
    مفيش إبطال جديد، عشان ما نمسحش عرضًا أحدث اتبعت بعد المدخل الأصلي).
    الأخطاء **مابتطلعش** للمستدعي: حذف فاشل مايمنعش معالجة الرسالة الجديدة.
    """
    try:
        started = db.begin_response_input(chat_id, update_id, now)
    except Exception as exc:  # noqa: BLE001 — تعذّر الحجز مايمنعش المعالجة
        log.warning("R2: تعذّر بدء جيل عرض جديد للشات %s (%s)", chat_id, type(exc).__name__)
        return None
    if started is None:
        return None
    generation, old_ids = started
    if not old_ids:
        return generation
    deleted, gone, failed = await delete_response_messages(bot, chat_id, old_ids)
    if failed:
        try:
            db.note_response_delete_error(
                chat_id, f"failed={failed}/{len(old_ids)}", now
            )
        except Exception as exc:  # noqa: BLE001 — تسجيل الفشل نفسه مايكسرش شيئًا
            log.warning("R2: تعذّر تسجيل فشل الحذف (%s)", type(exc).__name__)
    log.info(
        "R2: مدخل مالك جديد للشات %s ⇒ حذف عرض الرد السابق "
        "(حُذفت %d، كانت مختفية %d، فشلت %d)",
        chat_id, deleted, gone, failed,
    )
    return generation


async def track_response_part(
    db: ResponseDisplayStore, bot, chat_id: int, generation: int, message_id: int, now: str
) -> bool:
    """يسجّل جزءًا من عرض الرد؛ لو الجيل اتغيّر بيتشال فورًا ويرجّع `False`."""
    try:
        recorded = db.record_response_message(chat_id, generation, message_id, now)
    except Exception as exc:  # noqa: BLE001 — تعذّر التسجيل لا يمنع العرض نفسه
        log.warning(
            "R2: تعذّر تسجيل رسالة العرض %s/%s (%s)",
            chat_id, message_id, type(exc).__name__,
        )
        return True
    if recorded:
        return True
    log.info(
        "R2: جزء العرض %s/%s بقى قديمًا (مدخل مالك أحدث) — بيتشال",
        chat_id, message_id,
    )
    await delete_response_messages(bot, chat_id, (message_id,))
    return False
