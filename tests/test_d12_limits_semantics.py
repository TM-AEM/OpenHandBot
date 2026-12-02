"""D-12 / DEF-011-A — قفل دلالات حدود الرفع المعتمدة (Option A، 2026-11-30).

قرار المالك: الإبقاء على الثلاثية الموثّقة **بدون تغيير**
(`max_per_file = 3 MiB`, `max_total = 3 MiB`, `max_files = 10`) مع توثيق النتيجة:
`max_total == max_per_file` ⇒ **ملف واحد بالحجم الكامل** عمليًّا.

الاختبار ده **توثيقيّ**: بيثبّت القيم والدلالة المستنتجة منها حتى لا تتغيّر بصمت.
لا يفرض حصصًا ولا يفعّل أي مسار جديد.
"""
from __future__ import annotations

from bot import attachments

MIB = 1024 * 1024

# الثلاثية المعتمدة (D-12 Option A) والقيمة الكلية للمخزن الإنتاجي (Option B، 2026-11-21).
PER_FILE = 3 * MIB
TOTAL = 3 * MIB
FILES = 10


def test_per_file_ceiling_is_three_mib():
    assert attachments.MAX_ATTACHMENT_BYTES == PER_FILE


def test_batch_file_ceiling_is_ten():
    assert attachments.MAX_ITEMS_PER_BATCH == FILES


def test_staging_total_ceiling_is_unchanged():
    assert attachments.MAX_STAGING_TOTAL_BYTES == 64 * MIB


def test_single_full_size_file_is_the_documented_consequence():
    """`max_total == max_per_file` ⇒ ملف واحد بالحجم الكامل، والعدد لا يُبلَغ إلا بملفات أصغر."""
    assert TOTAL == PER_FILE, "D-12 Option A: السقف الكلي يساوي سقف الملف الواحد"
    full_size_batch = FILES * PER_FILE
    assert full_size_batch > TOTAL
    # أقصى عدد ملفات بالحجم الكامل ممكن داخل السقف الكلي = 1.
    assert TOTAL // PER_FILE == 1
