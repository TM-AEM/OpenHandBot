"""إرسال الرسايل الطويلة: تقسيم، أو ملف .md لو زادت عن 3 أجزاء.

`send_long` بتستقبل نص خام (مش HTML)، وتهرّبه قبل الإرسال عشان أي `<` أو `&`
في رد الـ agent ما يكسّرش رسالة تيليجرام.
"""
from __future__ import annotations

import inspect
import io

from telegram import InputFile
from telegram.constants import ParseMode

from .messages import MAX_PARTS, escape_html, split_message


async def _send_report_file(chat_id: int, text: str, bot):
    """إرسال النص كملف report.md (المسار المشترك لما يزيد عن MAX_PARTS)."""
    buffer = io.BytesIO(text.encode("utf-8"))
    buffer.name = "report.md"
    return await bot.send_document(
        chat_id=chat_id, document=InputFile(buffer, filename="report.md")
    )


async def _accept_part(on_part, message) -> bool:
    """ينادي `on_part(message_id)` ويحوّله لـ bool. `None` (بلا معرّف) ⇒ مقبول."""
    message_id = getattr(message, "message_id", None)
    if message_id is None:
        return True
    result = on_part(message_id)
    if inspect.isawaitable(result):
        result = await result
    return bool(result)


async def send_long(chat_id: int, text: str, bot, on_part=None):
    """Send a long text; return the last actual text message (None for a file).

    `on_part(message_id)` اختياري: بيتنادى بعد كل إرسال. لو رجّع `False` (أو coroutine
    بترجّع `False`) بنوقف باقي الأجزاء فورًا — بيستخدمه مسار عرض رد الـ agent عشان
    يمنع تسليم أجزاء قديمة بعد مدخل مالك جديد.
    """
    parts = split_message(text)
    if len(parts) <= MAX_PARTS:
        last = None
        for part in parts:
            last = await bot.send_message(
                chat_id=chat_id, text=escape_html(part), parse_mode=ParseMode.HTML
            )
            if on_part is not None and not await _accept_part(on_part, last):
                return last
        return last
    message = await _send_report_file(chat_id, text, bot)
    if on_part is not None:
        await _accept_part(on_part, message)
    return None
