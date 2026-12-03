"""OHB2-DEF-010 / WP-1 — أداة اختبار مشتركة لإصدار مراجع callback حقيقية.

**Test-support فقط**: لا يستوردها `bot/` إطلاقًا. تستخدم `Database.issue_callback_ref`
الحقيقية على قاعدة SQLite معزولة لكل اختبار — فلا محاكاة، ولا مخزن رموز موازٍ، ولا
fallback لمعرّف خام (spec §3.4).

الغرض: بعد ربط كل عائلة (WP-2…WP-5) تبني الاختبارات الحمولة `prefix:{ref}` برمز حقيقي
مُصدَر من نفس القاعدة التي يستخدمها المعالج، بدل معرّف المحادثة الخام.
"""

from __future__ import annotations

from bot.db import Database

# المالك المستخدم في معظم اختبارات الـhandlers (ALLOWED_TELEGRAM_ID في الـfixtures).
DEFAULT_TELEGRAM_ID = 42


def issue_ref(
    db: Database,
    scope: str,
    cid: str,
    tg: int = DEFAULT_TELEGRAM_ID,
    *,
    now: float | None = None,
) -> str:
    """يُصدر رمزًا حقيقيًا (12 حرفًا) مربوطًا بـ(المالك `tg`، المحادثة `cid`، `scope`).

    يرفع `ValueError` لنطاق غير معروف و`CallbackRefCapacityExhausted` عند امتلاء السعة —
    نفس عقد الإنتاج بلا التفاف.
    """
    return db.issue_callback_ref(cid, tg, scope, now=now)


def status_payload(
    db: Database,
    cid: str,
    tg: int = DEFAULT_TELEGRAM_ID,
    *,
    now: float | None = None,
) -> str:
    """`status:<real-token>` — حمولة جاهزة للاختبارات التي تقود `show_status`."""
    return f"status:{issue_ref(db, 'status', cid, tg, now=now)}"


def cost_payload(
    db: Database,
    cid: str,
    tg: int = DEFAULT_TELEGRAM_ID,
    *,
    now: float | None = None,
) -> str:
    """`cost:<real-token>` — حمولة جاهزة للاختبارات التي تقود `show_cost`."""
    return f"cost:{issue_ref(db, 'cost', cid, tg, now=now)}"


def copy_payload(
    db: Database,
    cid: str,
    tg: int = DEFAULT_TELEGRAM_ID,
    *,
    now: float | None = None,
) -> str:
    """`copy:<real-token>` — حمولة جاهزة للاختبارات التي تقود `copy_reply`."""
    return f"copy:{issue_ref(db, 'copy', cid, tg, now=now)}"


def full_payload(
    db: Database,
    cid: str,
    tg: int = DEFAULT_TELEGRAM_ID,
    *,
    now: float | None = None,
) -> str:
    """`full:<real-token>` — حمولة جاهزة للاختبارات التي تقود `full_reply`."""
    return f"full:{issue_ref(db, 'full', cid, tg, now=now)}"


def txt_payload(
    db: Database,
    cid: str,
    tg: int = DEFAULT_TELEGRAM_ID,
    *,
    now: float | None = None,
) -> str:
    """`txt:<real-token>` — حمولة جاهزة للاختبارات التي تقود `send_reply_txt`."""
    return f"txt:{issue_ref(db, 'txt', cid, tg, now=now)}"
