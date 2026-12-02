"""OHB2-DEF-010 / O-1..O-7 — مراجع callback قصيرة العمر.

`callback_data` في تيليجرام محدود بـ 64 بايت، و`conversation_id` القانوني يصل 64 حرفًا
⇒ أي حمولة `prefix:{cid}` تتجاوز السقف. الحل: الرمز (token) 12 حرفًا يُحلّ **محليًا**
من جدول `callback_refs` (schema 18)، فلا يظهر `conversation_id` في الحمولة إطلاقًا.

الضمانات **المحدودة والمقصودة** (تُحفظ في الكود والتوثيق):

- **أثر واحد على الأكثر لكل رمز** (single-use ذرّي عبر `UPDATE … WHERE consumed_at IS NULL`).
- **ليس** تسليمًا مرّة واحدة من تيليجرام، و**ليس** ذرّية بين SQLite وتيليجرام: انهيار بعد
  الـ`commit` وقبل الرد يترك الرمز مستهلكًا والمستخدم يرى رسالة «قائمة قديمة» — وهو
  الاتجاه الآمن.
- الرمز **ليس** سرًّا تشفيريًّا: هو معرّف عشوائي 72 بت يمنع التخمين العملي فقط، ويُربط
  بالمالك والمحادثة والنطاق ويُستهلك مرّة واحدة.

القيم (O-1/O-2/O-3) معتمدة من المالك: 12 حرفًا، TTL 30 دقيقة، 5,000 صف، دفعة تنظيف 200.
"""

from __future__ import annotations

import secrets

# O-1: `secrets.token_urlsafe(9)` ⇒ 12 حرفًا بالضبط من `[A-Za-z0-9_-]`.
TOKEN_BYTES = 9
TOKEN_LENGTH = 12

# O-2: حدود المورد.
TTL_SECONDS = 30 * 60
MAX_ROWS = 5000
PRUNE_BATCH = 200

# S-1: إعادة محاولة عند تصادم المفتاح الأساسي (احتمالها ~6.6e-14 عند 5,000 صف).
ISSUE_RETRIES = 3


class CallbackRefCapacityExhausted(RuntimeError):
    """السعة ممتلئة بمراجع **حيّة** ⇒ رفض الإصدار (قرار المالك A4-a).

    لا يُحذف/يُبطل أي مرجع غير منتهٍ لصنع مساحة. الاستثناء يحمل أعدادًا ونطاقًا فقط —
    بلا رمز ولا `conversation_id` (منعًا لتسريب أي بيانات في السجلات).
    """

    def __init__(self, live: int, max_rows: int, action_scope: str) -> None:
        self.live = int(live)
        self.max_rows = int(max_rows)
        self.action_scope = str(action_scope)
        super().__init__(
            f"callback_refs capacity exhausted (live={self.live}, max={self.max_rows})"
        )


# نتائج `consume_callback_ref_nocommit` — كلها «لا إجراء» ما عدا OK.
OK = "ok"
MISSING = "missing"
EXPIRED = "expired"
CONSUMED = "consumed"
OWNER = "owner"
SCOPE = "scope"
RACED = "raced"

# النطاقات المعروفة (بذرة O-5؛ الربط يمنع إعادة استخدام رمز `status` على `delete`).
KNOWN_SCOPES = frozenset(
    {
        "status",
        "files",
        "file",
        "delete",
        "deleteok",
        "watch",
        "unwatch",
        "reply",
        "open",
        "full",
        "copy",
        "txt",
        "cost",
        "export",
    }
)


def generate_token() -> str:
    """رمز عشوائي 12 حرفًا (72 بت). يستخدم `secrets` فقط — لا `random`."""
    return secrets.token_urlsafe(TOKEN_BYTES)


def is_known_scope(scope: str) -> bool:
    """هل النطاق ضمن المجموعة المعروفة؟ (fail-closed للقيم غير المعروفة)."""
    return scope in KNOWN_SCOPES
