# خط أساس تغطية الأسطر (Line Coverage Baseline)

> **الحالة:** قياس **جديد** على هذه الشجرة بتاريخ 2026-11-29. الأرقام دي مش منقولة من أي
> تقرير تاريخي (الـ 89.37% التاريخي **مش** مستخدم كدليل هنا).
> **المقياس:** تغطية **أسطر فقط** (line coverage). مفيش أي ادّعاء تغطية فروع (branch coverage).

## المصدر (Provenance)

| العنصر | القيمة |
| --- | --- |
| Commit | `dbe95e1a74f03cc2065f1b7394cdeb0662911905` |
| Tree | `4260d54c229e4802cb171c3be3482016a0e8be78` |
| التاريخ | 2026-11-29 |
| النظام | Linux x86_64 |
| Python | 3.13.15 و3.11.18 |
| pytest | 9.0.3 |
| pytest-asyncio | 1.3.0 |
| pytest-cov | 7.1.0 |
| coverage.py | 7.17.5 |
| بيئة القياس | venv معزول، `pip install -r requirements-dev.txt` |

## النطاق

- **مُقاس:** `bot/` كامل (بما فيه `bot/review/*.py`) زائد `main.py`. الإجمالي **44 ملفًا**
  (`43` تحت `bot/` + `main.py`).
  **OHB2-REMOVE-MINI-APP:** الـ 9 ملفات `bot/web/*.py` اتشالت مع الميزة، فالنطاق نقص من
  52 إلى 44 ملفًا.
- **مستبعَد:** `tests/`، و`automation/` و`tools/` (خارج نطاق البوابة). واجهة الـ Mini App
  (JS/أصول ثابتة في `bot/web/static` و`tests/frontend`) مابقتش موجودة أصلًا.
- **استثناءات إضافية:** **لا شيء**. بنعتمد على استثناءات `coverage.py` الافتراضية فقط
  (`pragma: no cover`، `if __name__ == .__main__.:`، `raise NotImplementedError`، ...).
  عدد الأسطر المستبعَدة فعليًا في القياس: **15**.

## الأمر القابل للتكرار

```bash
pip install -r requirements-dev.txt
python -m pytest -q --cov=bot --cov=main \
  --cov-report=term --cov-report=json:coverage.json
```

- `coverage.json` و`.coverage` مُتجاهَلان في `.gitignore`.

## الأرقام المقاسة (line coverage)

| Python | covered_lines | num_statements | النسبة | نتيجة الحزمة |
| --- | --- | --- | --- | --- |
| 3.13.15 | 14237 | 15980 | 89.0926% | 4450 passed، 0 failed |
| 3.11.18 | 14226 | 15980 | 89.0238% | 4450 passed، 0 failed |

الفرق (11 سطرًا) بين الإصدارين **حقيقي ومُقاس** وليس تقديرًا: `bot/app.py` (+11)،
`bot/handlers.py` (+1)، `bot/watcher.py` (−1) — فروق مسارات خاصة بإصدار Python.
عشان كده خط الأساس **مُفتَّح بإصدار Python** (`3.13` و`3.11`)، والبوابة بتختار صفّ
الإصدار اللي بتشتغل عليه.

## العلامات القابلة للقراءة آليًا (مصدر الحقيقة للبوابة)

<!-- coverage-ratchet: python=3.13 covered=14237 total=15980 -->
<!-- coverage-ratchet: python=3.11 covered=14226 total=15980 -->

**ممنوع** تعديل الأرقام دي يدويًا للتفاوض على البوابة. الزيادة تُسجَّل بعد قياس جديد
بنفس الأمر. أي نقص حقيقي لازم يبقى قرارًا واعيًا موثّقًا، مش تعديلًا صامتًا.

## دلالات البوابة (ratchet)

- المقارنة **عدد صحيح دقيقة** (cross-multiplication)، من غير أي floating point:
  تنجح لو `current_covered * baseline_total >= baseline_covered * current_total`.
- **مساواة ⇒ نجاح**. **أي نقص — حتى أقل من نقطة أساس واحدة — ⇒ فشل**.
- **fail-closed**: `coverage.json` مفقود أو تالف، أو حقول مش أعداد صحيحة، أو مفيش صفّ
  للإصدار الحالي ⇒ خروج بكود **2** (مش نجاح صامت).

## القيود

- **line coverage فقط**؛ مفيش branch coverage ولا ادّعاء بيه.
- **عملية واحدة**: القياس مش بيشمل عمليات فرعية (مفيش `coverage.process_startup()`)،
  فمثلًا `python -c "import main"` اللي بيشغّله `tests/test_deploy_manifest.py` مش محسوب.
- التغطية بتختلف بين إصدارات Python (مثبت فوق)، فالخط الأساس مُفتَّح بالإصدار.
- الأرقام مرتبطة بـ commit/tree محددين (فوق)؛ أي تغيير كود بيغيّر المقام، والبوابة
  بتقارن **النسبة** مش العدد المطلق.
