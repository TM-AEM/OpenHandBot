# استضافة Enzonic — حالة التأهيل وضوابط السلامة (OHB2 Plan 07)

> **تحديث الحالة المعتمد (`OHB2-PLAN-17-DEPLOYMENT-AND-DECISION-RECORD-SYNC`):** هذه الوثيقة **مرجع
> حالة تأهيل وضوابط سلامة فقط — وليست دليل نشر أو تفعيل**. في الخطة 07 عُدِّل نطاق التوجيه النشط
> للاستضافة من Katabump المجاني إلى **Enzonic Python Hosting (Panel)**، استنادًا إلى أدلّة الخطة 04
> (`Plan 04`). تبقى حالة التأهيل الحالية على Enzonic **`BLOCKED` ومؤجَّلة صراحةً**.

---

## 1. الحالة التنظيمية الحالية (Plan 04 — Deferred / `BLOCKED`)

| المسار / البوّابة | الحالة المعتمدة | المرجع الموثّق |
| --- | --- | --- |
| **HOST-01** — تأهيل مضيف مجاني بلا بطاقة | **`BLOCKED`** (التأهيل مؤجَّل؛ الكناري `NOT_RUN`) | `docs/reviews/OHB2-PLAN04-HOST01-HOSTING-QUALIFICATION.md` |
| **HOST-02** — جاهزية تفعيل الـ Mini App | **`N/A`** — الميزة اتشالت بالكامل (`OHB2-REMOVE-MINI-APP`)؛ كانت `BLOCKED` قبل الإزالة | `docs/reviews/OHB2-PLAN04-HOST02-ACTIVATION-READINESS.md` (سجل تاريخي) |
| محاولة تنفيذ الكناري على Enzonic (المحاولة 01) | **`BLOCKED`** عند بوّابة التمهيد (`C1–C8 NOT_RUN`، `C9 PASS` شكليًّا) | `docs/reviews/OHB2-PLAN04-ENZONIC-CANARY-EXECUTION-REPORT.md` |
| محاولة تنفيذ الكناري على Enzonic (المحاولة 02) | **`BLOCKED`** (`BLOCKED_AUTHENTICATED_SESSION_NOT_AVAILABLE`؛ `C1, C2, C4–C8 NOT_RUN`؛ **`C3 NOT_RUN — EXPLICITLY EXCLUDED BY OWNER`**؛ `C9 PASS` شكليًّا) | `docs/reviews/OHB2-PLAN04-ENZONIC-CANARY-EXECUTION-REPORT-02.md` |
| ملخص إغلاق الخطة 04 | **`BLOCKED`** (المضيف والتفعيل) | `docs/reviews/OHB2-PLAN04-CLOSURE-SUMMARY.md` |
| فحص التمهيد التاريخي (`Brave Grove`) | وثيقة تمهيد سابقة — **لا تؤهّل المضيف ولا تُصرّح بالنشر** | `docs/OHB2_ENZONIC_DEPLOYMENT_PREFLIGHT.md` |

- **الدقة التنظيمية للوضع:** Enzonic **لم يُثبَت عدم صلاحيته الدائمة تقنيًّا** (`NOT_QUALIFIED` لم يُطلَق؛ لم يُرصَد فشل تقني على الاستضافة لأن بوّابة التمهيد لم تكتمل). التوصيف الدقيق هو أن Enzonic **غير مؤهَّل بعد**، وأن أعمال التأهيل وتجربة الكناري **`BLOCKED` ومؤجَّلة**. كما أن بيانات الاستحقاق المبلَّغ عنها من المالك (`50% CPU`، `~500 MB / 512 MiB RAM`، `1 GB Storage`، وعبارة السكون دون لاعبين) لا تُثبت وحدها أن المنتج **Python Hosting** مستمرّ وليست كافية لتجاوز بوّابة التصنيف.
- **استثناء SQLite الصريح (`C3`):** اختبار SQLite على Enzonic **محظور صراحةً بقرار المالك** (`NOT_RUN — EXPLICITLY EXCLUDED BY OWNER`)، ولا يُعدّل هذا الحظر معمارية SQLite المحلية في OpenHandBot.
- **تطبيق القيود القائمة:** الـ Mini App اتشال من الكود (مفيش `MINI_APP_*` ولا خادم ASGI)، ويبقى Autopush معطّلًا وغير نشط، ولا يُنفَّذ أي نشر أو ترحيل أو تغيير على البنية أحادية العملية وأحادية مالك SQLite (`I2`/`I3`).

---

## 2. تحذير سلامة صارم — الخادم الحي القائم على Enzonic (`OpenHandBot` / `Brave Grove`)

> **تحذير غير قابل للتفاوض:** خادم **`OpenHandBot`** القائم حاليًا على Enzonic (المُشار إليه تاريخيًا باسم `Brave Grove` في `docs/OHB2_ENZONIC_DEPLOYMENT_PREFLIGHT.md`) هو **خادم مشروع حيّ فعلي (`live project server`) — وليس بيئة Canary ولا بيئة اختبار قابلة للتفكيك**.

**ممنوع منعًا باتًا تنفيذ أي من الإجراءات التالية على هذا الخادم القائم:**

1. التفاعل معه أو تعديله بأي شكل.
2. إعادة تشغيله أو إيقافه أو بدئه (`restart` / `stop` / `start`).
3. رفع ملفات إليه أو تعديلها أو حذفها أو استبدالها (بما في ذلك via ZIP أو SFTP).
4. تشغيل أوامر console أو فتح/استخدام طرفية أو وحدة تحكّم الخادم (`terminal` / `console`).
5. تغيير متغيّرات البيئة (`Environment Variables`) أو الإعدادات أو أمر البدء.
6. اختبار SQLite أو WAL أو القفل (`locking`) أو الديمومة على تلك البيئة الحيّة.
7. تنفيذ نشر أو ترحيل أو تفعيل للتطبيق (الـ Mini App اتشال، فمفيش تفعيل ليه)، أو معاملته كبيئة اختبار مؤقتة.

إذا أقرّ المالك مستقبلاً، وبموافقة صريحة مستقلة، استئناف تأهيل الاستضافة: يجب الالتزام بالقيود القائمة للمالك — **عدم اختبار SQLite على الاستضافة الحيّة**، و**عدم استخدام الخادم الحي القائم كـ Canary أبدًا**؛ أي تجربة مستقبلية يجب أن تكون في بيئة معزولة ومستقلة تمامًا بعد إزالة كل العوائق أدناه.

---

## 3. قيود التأهيل والعوائق المُسجَّلة (Plan 04)

القيود والعوائق الثمانية التالية مسجَّلة كما هي في تقرير تنفيذ الكناري وتقارير Plan 04 (ولا تُستأنف هنا):

1. عدم توافر جلسة Enzonic مُصادَق عليها داخل بيئة تنفيذ OpenHands (`__client_uat = 0`، قشرة لوحة بدون جلسة مسجَّلة).
2. حجب المتصفح اللا‑رأسي (`headless browser`) بتدفّق تسجيل الدخول والتحقق التفاعلي من Cloudflare Turnstile (`accounts.enzonic.com/sign-in`).
3. عدم توافر جلسة متصفح رسومية مناسبة (`GUI/VNC`) لإتمام التحقق/الدخول التفاعلي.
4. عدم توافر عميل `SSH`.
5. توثيق `SFTP` من طرف المزوّد دون إثبات مصادقة آمنة وقابلة للاستخدام من بيئة التنفيذ.
6. عدم تأهيل سلوك التخزين الدائم واستمرارية البيانات عبر إعادة التشغيل أو إعادة البناء (`UNKNOWN` / `NOT_RUN` — لا يوجد اختبار ديمومة أو SQLite WAL/locking على المضيف).
7. عدم التحقق الكامل من متطلبات مدخل HTTPS والأصل واسم المضيف والشهادة للحساب (`UNKNOWN` / `NOT_RUN`).
8. عدم تأهيل التشغيل المستمر وسلوك السكون/التوقف (`sleep` / `scale-to-zero`) والقيود الفعلية للموارد والسعة على الحساب (`UNKNOWN` / `NOT_RUN`).

---

## 4. المراجع ذات الصلة والوثائق التاريخية

- **تقارير تأهيل Enzonic (Plan 04):**
  - `docs/reviews/OHB2-PLAN04-HOST01-HOSTING-QUALIFICATION.md`
  - `docs/reviews/OHB2-PLAN04-HOST02-ACTIVATION-READINESS.md`
  - `docs/reviews/OHB2-PLAN04-ENZONIC-CANARY-EXECUTION-REPORT.md`
  - `docs/reviews/OHB2-PLAN04-ENZONIC-CANARY-EXECUTION-REPORT-02.md`
  - `docs/reviews/OHB2-PLAN04-CLOSURE-SUMMARY.md`
- **وثيقة التمهيد التاريخية على Enzonic:** `docs/OHB2_ENZONIC_DEPLOYMENT_PREFLIGHT.md` (تاريخية من Phase 8 — ليست تأهيلاً ولا تفويض نشر).
- **مادة Katabump التاريخية:** `docs/DEPLOY_KATABUMP.md` محفوظة **كمادة تاريخية/خاصة بمزوّد سابق** (وترتبط بها اختبارات قائمة الملفات التشغيلية في `tests/test_deploy_manifest.py`) — لم تعد هي التوجيه النشط للاستضافة بعد تعديل Plan 07.
