# بوابة الانحدار (Regression Gate)

أي تغيير في الكود لازم يعدّي البوابة دي قبل ما يندمج في `main`. نفس الخطوات بتشتغل
تلقائيًا في GitHub Actions على Python 3.11 و3.13:
- `.github/workflows/ci.yml` — `push`/`pull_request` على `main` فقط.
- `.github/workflows/verify.yml` — `push` على `agent/**` و`openhands-workspace-*`،
  وكذلك يدويًا عبر `workflow_dispatch` بمدخل `head_sha` (SHA كامل 40 حرفًا).

## الخطوات (بالترتيب)

```bash
pip install -r requirements-dev.txt
python -m pyflakes bot/ automation/ tools/ main.py tests/  # فحص ثابت: مفيش imports/متغيرات ميتة
python -m pip_audit -r requirements-dev.txt                # فحص أمني للتبعيات (SCA)
python -m bandit -r bot/ automation/ tools/ main.py -lll -s B613  # فحص أمني ثابت للكود (SAST)
python -m pytest -q --cov=bot --cov=main --cov-report=term --cov-report=json:coverage.json  # الاختبارات + قياس تغطية الأسطر
node --test tests/frontend/*.test.js                       # اختبارات الواجهة
```

## مهلة الاختبارات وسياسة التحذيرات (الحالة الفعلية)

- `pytest.ini` فيه بس `asyncio_mode = auto` و`testpaths = tests` و`pythonpath = .` —
  **مفيش** `timeout` ولا `filterwarnings` ولا `addopts`.
- `requirements-dev.txt` **مافيهوش** `pytest-timeout`؛ المثبَّت: `pytest==9.0.3`،
  `pytest-asyncio==1.3.0`، `pytest-cov==7.1.0`، `pyflakes==4.0.3`، `pip-audit==2.10.1`،
  `bandit==1.9.4`.
  ⇒ **مفيش مهلة لكل اختبار**. أي hang بيتحدّد بس بـ `timeout-minutes` بتاع وظيفة CI
  (`ci.yml`: 10 لكل وظيفة؛ `verify.yml`: 5 لـ `validate` و15 لـ `python`/`frontend`).
- التحذيرات **مش** بتتحوّل لأخطاء (`-W error` مش مستخدم)؛ بتظهر في ملخّص pytest
  وبتتسجّل، لكنها **مش** بتفشّل البوابة.
- `pytest-cov==7.1.0` مثبَّت، وبوابة التغطية بتشتغل بـ **ratchet عددي** (مش
  `--cov-fail-under`) — شوف §«بوابة التغطية (line coverage ratchet)».
- **غير مُنفَّذ محليًا:** هدف QW-P1 المعتمد (`pytest-timeout==2.4.0` مع `timeout = 120`
  و`timeout_method = signal`) **مش موجود** في `pytest.ini` ولا `requirements-dev.txt`
  في هذه الشجرة ⇒ مينفعش يُوصَف كسياسة سارية. تفعيله يحتاج مهمة منفصلة تعدّل الملفين
  (خارج نطاق توثيق WP-5).

## بوابة التغطية (line coverage ratchet)

- **المقياس:** تغطية **أسطر فقط**؛ مفيش ادّعاء branch coverage.
- **النطاق:** `bot/` كامل + `main.py`. مستبعَد: `tests/`، و`automation/`، و`tools/`.
  (واجهة الـ Mini App و`bot/web/*.py` اتشالوا مع الميزة — `OHB2-REMOVE-MINI-APP`.)
- **الاستثناءات:** استثناءات `coverage.py` الافتراضية فقط — مفيش `exclude_lines` مخصّص.
- **خط الأساس:** `docs/quality/COVERAGE-BASELINE.md` (قياس جديد على الشجرة الحالية،
  مُفتَّح بإصدار Python: 3.11 و3.13).
- **البوابة:** خطوة إلزامية inline في `.github/workflows/ci.yml` و`.github/workflows/verify.yml`
  (نفس المقتطف حرفيًا، مفيش سكربت منفصل). مقارنة **عدد صحيح دقيقة** بدون floating point:
  تنجح لو `current_covered * baseline_total >= baseline_covered * current_total`.
  مساواة ⇒ نجاح؛ أي نقص ⇒ فشل؛ بيانات مفقودة/تالفة ⇒ فشل مغلق (exit 2).
- **مفيش تجاوز:** مفيش `if:` ولا `continue-on-error` على خطوة القياس أو البوابة.

## معايير القبول

1. **فحص ثابت نضيف**: `pyflakes` ما يطلّعش أي تحذير على `bot/` و`automation/`
   و`tools/` و`main.py` و`tests/`.
2. **كل الاختبارات خضراء**: `pytest` و`node --test` بيعدّوا كامل من غير أي فشل/خطأ،
   وتغطية الأسطر **ما بتقلّش** عن خط الأساس في `docs/quality/COVERAGE-BASELINE.md`.
3. **مفيش ثغرات تبعيات معروفة**: `pip-audit` يرجّع «No known vulnerabilities found».
4. **مفيش نتائج SAST عالية الخطورة**: `bandit -r bot/ automation/ tools/ main.py -lll -s B613`
   يخرج بصفر (B613 = محارف bidi مقصودة في التعليقات العربية، مش trojan-source). النطاق
   بيغطّي `automation/` كمان (AUD-07).
5. **مفيش أسرار في الكود**: التوكنات والمفاتيح متغيرات بيئة بس (راجع قسم الأمان في README).
6. **مفيش كتابة كاملة لسجل ممكن يكون قديم**: أي تحديث لحقل واحد يستخدم
   `UPDATE ... WHERE id=:id` ضيّق (مش استبدال الصف كامل).

## تشغيل محلي سريع

```bash
python -m pytest -q tests/test_outbox.py tests/test_grouping.py   # صندوق الصادر والتجميع
python -m pytest -q tests/test_config.py                          # الإعدادات (مستخدم واحد)
python -m pytest -q tests/test_db_maintenance.py                  # تكامل قاعدة البيانات
```

## ملاحظات

- الاختبارات بتشتغل على `sqlite :memory:` أو ملفات مؤقتة — مفيش اعتماد على شبكة أو خدمات خارجية.
- لو أضفت لغة/ميزة جديدة، اتأكد إن اختباراتها بتغطّي الحالات السلبية كمان (مش المسار السعيد بس).
