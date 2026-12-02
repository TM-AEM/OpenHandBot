# OHB2-PHASE1-EVIDENCE-REFRESH-AND-GATE-RATCHET-CLOSURE (2026-11-30)

**Task ID:** `OHB2-PHASE1-EVIDENCE-REFRESH-AND-GATE-RATCHET-CLOSURE`
**Verdict:** **`DONE`** — دليل تغطية جديد على الشجرة الحالية + بوابة G7 آلية + سجل حالة مُصحَّح (append-only).
**Evidence classes:** `E1` (بوابات G1–G7، pyflakes)، `E3` (اختبارات G7 المركّزة + الاختبارات الثلاثة المرخَّصة)، `E4` (اختيار الحزمة الآمن).
**غير مُدَّعى:** CI (`E5`)، مراجعة مستقلة (`E6`)، قبول مالك (`E7`)، نشر (`E8`). لم تبدأ أي مراجعة Phase 2.

---

## 1. خط الأساس والحفظ

| البند | baseline | final |
|---|---|---|
| Branch / `HEAD` / tree | `main` / `1296e153…` / `04f793b7…` | **كما هو** |
| upstream | `origin/main` = `1296e15` | كما هو |
| refs / backup refs / stash | 19 / 3 / 0 | كما هو |
| staged / deleted / ignored | 0 / 0 / 9 | 0 / 0 / 9 |
| modified / untracked | 27 / 22 | 27 / **24** (‎+`tests/test_quality_gates_g7.py`، +تقرير هذا البلوك) |
| `git diff --shortstat` | `1728 insertions(+), 101 deletions(-)` | `1756 insertions(+), 101 deletions(-)` (‎+28 سطرًا في `.agent/PROGRESS.md`) |
| `.coverage` sha256 | `7fc8c08d…f855977a` | **نفسه** |
| `.pytest_cache` mtime | `1795966070` | **نفسه** |
| `.venv/` | Python 3.13.15 · pytest 9.0.3 · pytest-cov 7.1.0 · pytest-timeout 2.4.0 · coverage 7.18.0 · pyflakes 4.0.3 | **بلا تثبيت/ترقية/إزالة** |
| `.openhands/` | غير موجود | غير موجود (لم يُنشأ) |

`diff` بين `git status --porcelain` قبل وبعد يُظهر **سطرين إضافيين فقط** (ملف الاختبار الجديد وهذا التقرير). لا عنصر سابق فُقد أو تغيّر.

منع الكتابة في المستودع: `-p no:cacheprovider`، و`COVERAGE_FILE=/tmp/qw_closeout/…`، و`PYTHONDONTWRITEBYTECODE=1`، و`--cov-report=json:/tmp/…`.

---

## 2. الاختيار والاستثناءات (Mini App)

| البند | القيمة |
|---|---|
| كل الحزمة | 4643 اختبارًا |
| **المستثنى: 410** | `tests/test_miniapp_*.py` (17 ملفًا، منها `test_miniapp_integration.py` كاملًا) · `tests/test_real_http_miniapp_download.py` · `tests/test_frontend_ops.py` (يشغّل `node --test` على `bot/web/static/ops.js`) · `tests/frontend/` |
| **المُنفَّذ: 4233** | كل ما تبقّى، بما فيه الاختبارات التي تستورد `build_web_app` لأغراض غير Mini App (مثل `test_a2_*`, `test_sw03_*`) — لم تُستثنَ لأنها ليست مسارات Mini App المسمّاة |
| الاختبارات الثلاثة المرخَّصة | نُفِّذت **منفصلة** فقط: `test_build_application_wires_mini_app_lifecycle`, `test_post_init_repeated_does_not_start_second_web_server`, `test_single_database_owner` |

السبب الموثّق للاستثناء: نصّ الموجز (‎"do not run or modify Mini App/frontend tests except these three node IDs"). الاستثناء **لم يتوسّع**، ولم يُعدَّل أي اختبار Mini App.

---

## 3. التشغيل والنتائج

### 3.1 الاختيار الآمن (`E4`)

```
COVERAGE_FILE=/tmp/qw_closeout/.coverage-subset \
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=/tmp/qw_net \
.venv/bin/python -m pytest -q -p no:cacheprovider -p netwatch <20×--ignore> \
  --cov=bot --cov=main --cov-report=term --cov-report=json:/tmp/qw_closeout/coverage.json
```

| المؤشّر | القيمة |
|---|---|
| exit code | **0** |
| النتيجة | **4233 passed · 0 failed · 0 skipped · 0 errors · 0 warnings** |
| المدة | 355.04 s (0:05:55) |
| **اتصالات خارجية** | **0** (`EXTERNAL_CONNECT_TOTAL=0` من رصد `socket.connect` خارجي) |

### 3.2 الاختبارات الثلاثة المرخَّصة (`E3`)

`3 passed in 1.34s` · `EXTERNAL_CONNECT_TOTAL=0`.

### 3.3 التغطية

| المؤشّر | القيمة |
|---|---|
| covered / statements | **13972 / 16308** |
| النسبة | **85.68%** |
| baseline المُسجَّل (3.13) | 14237 / 15980 |
| المطلوب عند `total=16308` لتحقيق النسبة الأساسية | 14530 سطرًا مغطّى (الفارق 558) |
| **حكم ratchet** | **`NOT COMPARABLE`** |

أسباب عدم القابلية للمقارنة (كلها مُثبتة):
1. **اختيار الاختبارات مختلف**: 410 اختبارًا مستثنى وهي المصدر الأساسي لتغطية `bot/web/*` — في هذا التشغيل: `bot/web/runner.py` **0%**، `bot/web/download.py` **29%**، `bot/web/app.py` **67%**، `bot/web/services.py` **67%**.
2. **شجرة المصدر تغيّرت** عن الـbaseline: `16308` مقابل `15980` statement (عمل Phase 1 غير المُودَع يضيف كودًا).
3. الـbaseline نفسه مأخوذ من CI لـ`1296e15` مع الحزمة الكاملة.

لذلك **لا يُدَّعى PASS ولا FAIL**؛ الـratchet يجب أن يُقاس في CI على SHA المنشور مع الحزمة الكاملة.

### 3.4 pyflakes (`E1`)

`.venv/bin/python -m pyflakes bot/ automation/ tools/ main.py tests/` ⇒ **exit 0**، صفر ملاحظات.

---

## 4. بوابة G7 (`tools/check_quality_gates.py`)

### 4.1 ما تفرضه

| القاعدة | التفصيل |
|---|---|
| `timeout` | يجب أن يكون `60` حرفيًا |
| `timeout_method` | يجب أن يكون `thread` |
| `filterwarnings` | أول مُدخل `error` **مجرّد** (بلا نطاق) |
| الاستثناءات | **الثلاثة الموثّقة فقط**، بنص الرسالة والفئة المطابقة حرفيًا |
| مرفوض | `ignore::DeprecationWarning` · رسالة فارغة · فئة `Warning`/`Exception` · استثناء غير موثّق · مكرّر · معاد تصنيفه · مقيَّد بوحدة/سطر · أي action غير `ignore` بعد `error` |
| التشخيص | كل مخالفة تُطبع كـ`pytest.ini:<سطر>: السبب` |

التنفيذ يحترم بنية الفاحص القائمة (`Finding`/`GateResult`/`GATES`)؛ ولم تُمسّ G1–G6.

### 4.2 النتائج

| الفحص | النتيجة |
|---|---|
| `python3 tools/check_quality_gates.py` (الشجرة الحقيقية) | **G1…G7 PASS** · `quality gates: OK` · exit 0 · `note: 4 filterwarnings entries checked` |
| `tests/test_quality_gates_g7.py` | **14 passed** |
| اختبار التكامل `run(ROOT)` | يؤكد أن الترتيب `["G1"…"G7"]` وكلها PASS |
| **التحكم السلبي (CLI، جذر مؤقت في `/tmp`)** | `timeout=600` + `ignore::DeprecationWarning` بلا استثناء موثّق ⇒ `G7 FAIL` مع **`pytest.ini:10`** و**`pytest.ini:20`** + «exception is missing» ⇒ **exit 1** |

لم يُلمَس `pytest.ini` الحقيقي في أي تحكم سلبي: كل النسخ في `tmp_path` أو `/tmp/qw_closeout/root_neg`.

### 4.3 التوثيق

`docs/quality/QUALITY-WORKFLOW.md`:
* §11.1 — صف **G7** في جدول البوابات + «all seven gates pass».
* §11.2 — جملة تربط الجدول بالبوابة وتوضح أن تغيير السياسة يتطلب تغيير `pytest.ini` + القسم + قائمة الاستثناءات في الفاحص معًا.

---

## 5. سجل الحالة (append-only)

`.agent/PROGRESS.md` — بلوك واحد (‎+28 سطرًا) بعنوان `OHB2-PHASE1-EVIDENCE-REFRESH-AND-GATE-RATCHET-CLOSURE (2026-11-30)`. الأسطر التاريخية لم تُحذف ولم تُعَد كتابتها.

**التصحيحات (تُلغي ما يسبقها في هذه النقاط فقط):**

| العنصر | الحالة السابقة | الحالة المسجَّلة الآن | الدليل |
|---|---|---|---|
| `F-01 L2` | `PARTIAL` / «pytest UNVERIFIED» | **`DONE`** تنفيذًا واختبارات محلية | `E3`+`E4`؛ `test_f01_l2_legacy_null_recovery.py`, `test_f01_operator_recovery.py` |
| `F-02`/`F-03`/`F-05`/`F-06` | `DONE` محلي | مؤكَّدة `E4` | + `OHB2-PHASE1-RED-SUITE-…-20261130.md` |
| `F-07`/`F-08` | — | مؤكَّدة `E4`؛ **`DEF-011` يبقى `PARTIAL`** لأن A محجوب (`D-12`/`OD-04`) | `test_def011_review_remediation.py` |
| `QW-P0B` / `QW-P0C` / `QW-P1` | — | `DONE` بـ`E1`/`E2`+`E3`+`E4`، **غير منشورة، غير مراجَعة** | تقاريرها في `docs/reviews/` |
| بيئة pytest المعزولة · إصلاح الحزمة الحمراء · `TEST-NETWORK-ISOLATION` | — | `DONE` بمسارات تقاريرها ومستويات أدلتها | `docs/reviews/…20261130.md` |

**قرارات المالك والحواجز الخارجية** سُجّلت كما هي دون أي تغيير: `OD-01/03`, `OD-02`, `OD-04`+`D-12`, `O-5..O-7`, `OD-05`, `R7 D-04`, `PR #7`, `WP-03/D-05`+`FIND-02`, و`PR #8/#9 = UNVERIFIED`.

---

## 6. الملفات المتغيرة في هذه المهمة

| المسار | الحالة | التغيير |
|---|---|---|
| `tools/check_quality_gates.py` | untracked (سابقًا) | ‎+148 سطرًا: ثوابت QW-P1، `parse_ini_values`, `gate_g7`, إضافة G7 إلى `GATES`، تحديث docstring |
| `tests/test_quality_gates_g7.py` | **untracked (جديد)** | 14 اختبارًا: إعداد صحيح + 10 تحكمات سلبية على `tmp_path` + تكامل `run(ROOT)` |
| `docs/quality/QUALITY-WORKFLOW.md` | untracked (سابقًا) | صف G7 في §11.1، «seven gates»، جملة الربط في §11.2 |
| `.agent/PROGRESS.md` | modified | append-only ‎+28 سطرًا |
| `docs/reviews/OHB2-PHASE1-EVIDENCE-REFRESH-AND-GATE-RATCHET-CLOSURE-20261130.md` | **جديد** | هذا التقرير |

**لم يُلمَس:** أي كود تطبيق (`bot/`, `main.py`)، أي Mini App (`bot/web/**`, الأصول، الوثائق)، أي اختبار Mini App (حتى الثلاثة المرخَّصة — نُفِّذت فقط)، `pytest.ini`، `requirements*.txt`، `.github/**`، `.venv/`.

---

## 7. تجميع مقترح للنشر (لتفويض مالك لاحق فقط — ليس نشرًا)

| الحزمة | المحتوى المقترح |
|---|---|
| 1. عقد الجودة + البوابات | `docs/quality/QUALITY-WORKFLOW.md`, `docs/quality/templates/01..04`, `tools/check_quality_gates.py`, `tests/test_quality_gates_g7.py`, `AGENTS.md`, `pytest.ini`, `requirements-dev.txt` |
| 2. إصلاحات F ‏(كود + اختبارات) | `bot/app.py`, `bot/config.py`, `bot/db.py`, `bot/handlers.py`, `bot/keyboards.py`, `bot/outbox.py`, `bot/review/authorization.py`, `bot/update_outcomes.py`, `bot/web/services.py` + الاختبارات المعدَّلة/الجديدة |
| 3. وثائق/تقارير | `docs/reviews/**`, `docs/OPERATIONS_RUNBOOK.md`, `docs/proposals/…ADR.md`, `docs/MINI_APP.md` (حسب الحزمة) |
| 4. اختبارات + عزل الشبكة | `tests/test_quality_gates_g7.py`, `tests/test_miniapp_integration.py`, `tests/test_notifications_controls.py` |

**تحذير إلزامي:** CI يجب أن يُعاد تشغيله على **SHA المنشور النهائي**؛ شهادة `F-04` (`run 46358191391`) تخصّ `1296e15` فقط ولا تُصادق على الشجرة المتسخة. و`ratchet` لا يمكن الحكم عليه محليًا (§3.3) ⇒ الحكم النهائي من CI فقط.

---

## 8. الحدود

1. لا CI (`E5`) ولا نشر؛ الشجرة غير مُودَعة.
2. لا مراجعة مستقلة (`E6`)، لا قبول مالك (`E7`) — لم تبدأ Phase 2.
3. التغطية **غير قابلة للمقارنة** بالـbaseline لأسباب مُوثّقة في §3.3؛ لم تُدَّع PASS/FAIL.
4. Python 3.11 غير متاح محليًا ⇒ طرف 3.11 `UNVERIFIED`.
5. `PR #8/#9` و`QW-P18` CI: لا استعلام API في هذه المهمة.
6. اختبارات Mini App لم تُشغَّل عدا الثلاثة المرخَّصة؛ أثر استثنائها على التغطية مذكور صريحًا.
