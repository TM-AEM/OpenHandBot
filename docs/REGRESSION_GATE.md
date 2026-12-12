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
npm ci && npm run build && npm run lint                     # scaffold الواجهة المتبقي (build/typecheck)
```

## مهلة الاختبارات وسياسة التحذيرات (الحالة الفعلية)

- `pytest.ini` فيه `asyncio_mode = auto` و`testpaths = tests` و`pythonpath = .`، بالإضافة إلى
  `timeout = 60` و`timeout_method = thread` و`filterwarnings = error` (سياسة QW-P1).
- `requirements-dev.txt` بيثبّت `pytest-timeout==2.4.0` مع `pytest==9.0.3`،
  `pytest-asyncio==1.3.0`، `pytest-cov==7.1.0`، `pyflakes==4.0.3`، `pip-audit==2.10.1`،
  `bandit==1.9.4`.
  ⇒ **فيه مهلة لكل اختبار** (60 ثانية، تشمل الـfixtures). أبطأ اختبار مقاس 3.13s، والهامش
  ~19×؛ وأي hang إضافي بيتحدّد برضه بـ`timeout-minutes` بتاع وظيفة CI
  (`ci.yml`: 10 لكل وظيفة؛ `verify.yml`: 5 لـ `validate` و15 لـ `python`/`frontend`).
- أي تحذير جديد **يفشل** الحزمة (`filterwarnings = error`). الاستثناءان الموثّقان محصوران
  بنص الرسالة وفئة محدّدة، وكلاهما من مكتبة خارجية (`anyio`/`telegram`).
- `pytest-cov==7.1.0` مثبَّت، وبوابة التغطية بتشتغل بـ **ratchet عددي** (مش
  `--cov-fail-under`) — شوف §«بوابة التغطية (line coverage ratchet)».
- استثناء `starlette.testclient` اتشال مع التبعية نفسها (`OHB2-REMOVE-MINI-APP`)، لأن
  الإشارة لفئة `starlette.exceptions.StarletteDeprecationWarning` كانت بتفشّل قراءة
  الإعداد كله لو `starlette` مش مثبّتة (وهو الوضع الصحيح بعد الإزالة).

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
2. **كل الاختبارات خضراء**: `pytest` بيعدّي كامل من غير أي فشل/خطأ، و`npm run build`
   و`npm run lint` بيعدّوا للـscaffold المتبقي، وتغطية الأسطر **ما بتقلّش** عن خط الأساس
   في `docs/quality/COVERAGE-BASELINE.md`.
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
