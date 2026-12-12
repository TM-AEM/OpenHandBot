"""OHB2-09-A2-03: التحقق الرقمي الصارم لقيم التكلفة — طبقة البوت.

تاريخيًا كان الملف بيغطّي وحدة الواجهة السابقة (`_as_number`/`_cost_dto`) والمسار
`GET /conversations/{id}/cost`. بعد إزالة الواجهة السابقة (OHB2-LEGACY-UI-CLEANUP) بقى
التنفيذ الوحيد الحيّ هو `bot/messages.py::_finite_number` + `format_cost`، فالاختبارات
هنا بتحرس **نفس العقد** على الطبقة اللي البوت بيرسم بيها التكلفة:

- أي قيمة مش رقم حقيقي محدود (None/bool/نص/كائن/قايمة/NaN/±Inf) ⇒ `None`، مفيش تمثيل كاذب.
- الأعداد الصحيحة الكبيرة محفوظة كنوعها بلا فقد دقة (مفيش تحويل `float` صامت).
- الصفر والسالب مقبولان (قيمة حقيقية، مش خطأ).
- `format_cost` مابيطبعش عملة ولا `NaN`/`inf` ولا بيرمي استثناء على مدخلات تالفة.
"""
from __future__ import annotations

import math

import pytest

from bot.messages import _finite_number, format_cost

CID = "c1"


# ---------------------------------------------------------------- unit: _finite_number
@pytest.mark.parametrize(
    "value, expected",
    [
        (None, None),
        (0, 0),
        (0.0, 0.0),
        (2.5, 2.5),
        (7, 7),
        (-3, -3),
        (-0.5, -0.5),
        (10**30, 10**30),  # عدد صحيح ضخم: محفوظ كنوعه بلا فقد دقة
        (True, None),
        (False, None),
        (float("nan"), None),
        (float("inf"), None),
        (float("-inf"), None),
        ("1.5", None),
        ({}, None),
        ([], None),
    ],
)
def test_finite_number_rejects_non_finite_and_non_numbers(value, expected):
    assert _finite_number(value) == expected
    # أي قيمة مقبولة لازم تكون محدودة فعلاً.
    result = _finite_number(value)
    if result is not None:
        assert math.isfinite(result)


def test_finite_number_preserves_int_type_no_precision_loss():
    big = 10**30 + 1
    assert _finite_number(big) == big
    assert isinstance(_finite_number(big), int)  # مفيش تحويل float


# ---------------------------------------------------------------- unit: format_cost
@pytest.mark.parametrize("bad", [float("nan"), float("inf"), float("-inf"), True, "x", {}, []])
def test_format_cost_bad_cost_prints_no_number(bad):
    """قيمة غير محدودة/غير رقمية ⇒ السطر مايظهرش خالص (مفيش NaN/inf في النص)."""
    out = format_cost({"model_name": "m", "accumulated_cost": bad})
    assert "التكلفة التراكمية" not in out
    assert "nan" not in out.lower() and "inf" not in out.lower()


def test_format_cost_zero_and_negative_preserved():
    assert "0.0000" in format_cost({"accumulated_cost": 0, "model_name": "m"})
    assert "-1.2500" in format_cost({"accumulated_cost": -1.25, "model_name": "m"})


def test_format_cost_missing_metrics_is_honest_empty_state():
    assert format_cost(None) == "مفيش بيانات تكلفة."
    assert format_cost({}) == "مفيش بيانات تكلفة."
    assert format_cost("not-a-dict") == "مفيش بيانات تكلفة."
