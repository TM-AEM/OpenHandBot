"""AUD-04: حدود الترقيم — منع overflow في `page × size` عند طبقة القاعدة.

الثغرة الأصلية: `page=2**62` كان بيتضرب في حجم الصفحة ⇒ offset أكبر من نطاق SQLite
(64-bit) ⇒ `OverflowError` جوّه SQLite ⇒ HTTP 500.

**بعد إزالة الواجهة السابقة (OHB2-LEGACY-UI-CLEANUP):** طبقة الـ HTTP اللي كانت بتتحقق من
`page` وترجّع 400 اتشالت مع الميزة، والدفاع الباقي الحيّ هو **طبقة القاعدة** نفسها
(`bot/db.py`)، اللي بترفض أي `offset`/`page`/`page_size` خارج النطاق بـ`ValueError`
قبل أي `binding`. الاختبارات هنا بتحرس ده تحديدًا: مفيش `OverflowError` ومفيش تكميم
صامت ومفيش استعلام بقيمة غير صالحة.
"""
from __future__ import annotations

import pytest

from bot.db import (
    INBOX_PAGE_SIZE,
    MAX_PAGE,
    MAX_SQLITE_INT,
    Database,
)

OWNER = 555

# الحالة الأصلية اللي بلّغ عنها التدقيق.
PAGE_2_62 = 2**62


def _seed(tmp_path):
    """قاعدة حقيقية فيها إشعار ومتابعة وطلب إنشاء."""
    db = Database(str(tmp_path / "seed.sqlite3"))
    db.add_inbox_item("c1", "t", "terminal", "m", "t0")
    db.add_watched("c1", title="T")
    db.add_creation_job(OWNER, "repo", "hello", "2026-01-01T00:00:00+00:00")
    return db


def test_db_layer_defence_in_depth_rejects_bad_offset(tmp_path):
    """آخر خط دفاع: طبقة القاعدة ترفض limit/offset خارج نطاق 64-bit بـ ValueError."""
    db = _seed(tmp_path)
    with pytest.raises(ValueError):
        db.list_inbox(limit=INBOX_PAGE_SIZE, offset=MAX_SQLITE_INT + 1)
    with pytest.raises(ValueError):
        db.list_inbox(limit=INBOX_PAGE_SIZE, offset=-1)
    with pytest.raises(ValueError):
        db.list_creation_jobs_for_owner(OWNER, page=MAX_PAGE + 1)


def test_overflow_boundary_arithmetic_documented():
    """توثيق حدّ الضرب: page=2**62 × حجم الصفحة يتجاوز نطاق SQLite (سبب الـ 500 القديم)."""
    assert PAGE_2_62 * INBOX_PAGE_SIZE > MAX_SQLITE_INT
    assert MAX_PAGE * INBOX_PAGE_SIZE <= MAX_SQLITE_INT


def test_oversized_page_size_rejected_at_db_layer(tmp_path):
    """حجم صفحة ضخم لازم يترفض قبل الـ binding (`size+1` ممكن يعدّي نطاق SQLite)."""
    db = _seed(tmp_path)
    with pytest.raises(ValueError):
        db.list_creation_jobs_for_owner(OWNER, page=0, page_size=MAX_SQLITE_INT)
    with pytest.raises(ValueError):
        db.list_creation_jobs_for_owner(OWNER, page=0, page_size=0)
    with pytest.raises(ValueError):
        db.list_creation_jobs_for_owner(OWNER, page=0, page_size=-3)


def test_multiplication_overflow_boundary(tmp_path):
    """حدّ الضرب: أقصى صفحة مسموحة × حجم الصفحة يفضل داخل نطاق SQLite؛
    أي (page,size) يتعدّاه يترفض قبل الوصول لـ SQL."""
    db = _seed(tmp_path)
    # (MAX_PAGE, INBOX_PAGE_SIZE) داخل النطاق ⇒ مسموح (صفحة فاضية، مش خطأ).
    assert MAX_PAGE * INBOX_PAGE_SIZE <= MAX_SQLITE_INT
    assert db.list_inbox(limit=INBOX_PAGE_SIZE, offset=MAX_PAGE * INBOX_PAGE_SIZE) == []
    # أكبر من نطاق SQLite ⇒ مرفوض (لا OverflowError).
    with pytest.raises(ValueError):
        db.list_inbox(limit=INBOX_PAGE_SIZE, offset=MAX_SQLITE_INT + 1)
