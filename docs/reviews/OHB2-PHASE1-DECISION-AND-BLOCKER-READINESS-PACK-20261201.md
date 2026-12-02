# OHB2-PHASE1-DECISION-AND-BLOCKER-READINESS-PACK (2026-12-01)

**Task ID:** `OHB2-PHASE1-DECISION-AND-BLOCKER-READINESS-PACK`
**Mode:** READ-ONLY investigation + هذا التقرير فقط. **لا** قرار مالك، **لا** كود، **لا** نشر، **لا** CI، **لا** Phase 2.
**Verdict:** `DONE` (readiness) — مع **تصحيح جوهري** لافتراض سابق حول `O-7` (انظر §4.1).

> **غير مُدَّعى:** لا قبول مالك، لا مراجعة مستقلة، لا `E5`–`E8`، لا اكتمال Phase 1، ولا أي تنفيذ.

---

## 1. خط الأساس والحفظ

| البند | القيمة (قياس حالي) | مطابقة للمرجع |
|---|---|---|
| المسار / الفرع | `/workspace/project/OpenHandBot` / `main` | ✅ |
| HEAD / tree | `1296e153…` / `04f793b7…` | ✅ |
| upstream | `origin/main` = `1296e153…` | ✅ |
| refs / backups / stash / worktrees | 19 / 3 / 0 / 1 | ✅ |
| staged / modified / untracked / deleted / ignored | 0 / **30** / **29** / 0 / 9 | ✅ |
| `git diff --shortstat` | `1893+/115-` | ✅ |
| `.coverage` / `.pytest_cache` | `7fc8c08d…` / `1795966070` | محفوظان بلا لمس |

**الحفظ:** بيان `git status --porcelain` مأخوذ قبل العمل؛ الدلتا النهائية = **ملف واحد جديد** (هذا التقرير). لم يُعدَّل أي مسار قائم.

---

## 2. مصفوفة الأدلة (موجزة، مع مراجع)

| البند | الحالة | الدليل |
|---|---|---|
| `OD-01`/`OD-03` | قرار مالك 2026-11-22 | `docs/decisions/OHB2-WP01-OD01-OD03-OWNER-DECISION-RECORD.md` |
| `OD-04`/`DEF-006` | منفَّذ **ومودَع** | `bot/app.py` (HEAD:89,104 + شجرة:92-97) · `docs/OPERATIONS_RUNBOOK.md:252-254` · `tests/test_u04_concurrency.py:115-116` |
| `D-12` | موثَّق | `bot/attachments.py:71-75` · `tests/test_d12_limits_semantics.py` |
| `OD-02` | منفَّذ محليًا (غير مُودَع) | `bot/polling.py:164-172,185-187` · `tests/test_f01_operator_recovery.py:415,430,444,457` |
| `WP-07` | **منشور** (انظر §4.1) | `git log -1 --format='%H %s' 30dfa0d` = `feat: sync complete OHB2 WP-05/WP-06/WP-07 remediation work to main`; عدّاد وسوم `OHB2-WP-07` متساوٍ HEAD/شجرة: `db 5/5`, `watcher 1/1`, `handlers 10/10`, `app 1/1` |
| `WP-01` | منفَّذ محليًا (غير مُودَع) | `bot/config.py:447` · `bot/db.py:464-471` · `tests/test_wp01_attachment_lifecycle.py` |
| R7 `D-04` | تصميم مشروط؛ قيمة ناقصة | `docs/decisions/OHB2-R7-D04-APPROVED-DESIGN-RECORD-20261130.md:22,58,64,91` |
| `PR #7` | **UNVERIFIED** عن بُعد | `docs/reviews/OHB2-PHASE1-BACKLOG-RECONCILIATION-AND-NEXT-WORKPACKAGE-20261130.md:52,126` (`[R]`: `OPEN` عند `31dec52`) |
| `D-05`/`FIND-02` | **BLOCKED** | `docs/reviews/OHB2-R7-WP03-D05-PROVENANCE-RECOVERY-AND-ISOLATED-VALIDATION-20261130.md:6-9,128,187-192` |

---

## 3. `R7 D-04` — القيم المطلوبة من المالك (بدون اختيار)

### 3.1 القيود المعتمدة (لا تُعاد مناقشتها)

| القيد | المرجع |
|---|---|
| الشكل: **TTL قصير + إبطال صريح** | `…APPROVED-DESIGN-RECORD…:22,57` |
| `AUTH-03 = A1` (helper مكافئ قبل دورة المراجعة) | `…:22`, v4 pack `:230-244` |
| `INTEGRATION-05` **مؤجَّل** | `…:22` |
| موافقة `SCHEMA-01` **مشروطة**: بروتوكول تثبيت/تعافٍ + تكامل تطبيقي + مراجعة مستقلة | `…APPROVED-DESIGN-RECORD…:31-40`؛ v4 pack `:30-48,493` |
| التثبيت المتكرر/الجزئي **FAIL** حاليًا (one-shot فقط) | v4 pack `:44` |

### 3.2 القيم الغائبة (لا يوجد مصدر authoritative)

| # | القيمة | الدليل على الغياب |
|---|---|---|
| **V1** | **مدة TTL بالثواني** | v4 pack `:342` (`Pending OD-R7-D04-LIFECYCLE-04` / `No` / `Not selected/tested`), `:541-542`, `:555` |
| **V2** | **تعريف حدث «الإبطال النظامي»** (المُشغِّل + من يستدعيه) | v4 pack `:467` (`R-07: No separate system-invalidation event`) |

### 3.3 بدائل V1 (أشكال سياسة، لا قيم مقترحة)

| البديل | الوصف | الأثر الأمني | الأثر التشغيلي | التوافق | القابلية للاختبار |
|---|---|---|---|---|---|
| **V1-a** | TTL ثابت قصير يُحدَّد بالثواني (قيمة يوفّرها المالك) | نافذة إثبات قديم محدودة ومعروفة | إعادة إثبات دورية بسيطة | يحتاج `expires_at` فقط (v4) | عالية: ساعة قابلة للحقن (clock injection) |
| **V1-b** | TTL مربوط بدورة المراجعة (ينتهي بانتهاء الدورة/الحالة النهائية) | لا نافذة زمنية عمياء، لكن يعتمد على دقة الأحداث | إعادة إثبات أقل | يحتاج ربطًا بدورة الحالة | متوسطة: يحتاج محاكاة أحداث |
| **V1-c** | مزدوج: سقف ثابت **+** إبطال صريح مبكر | الأقوى (سقف + إبطال) | الأعلى تعقيدًا | الأقرب للشكل المعتمد | عالية مع اختبارين منفصلين |

*ملاحظة:* الشكل المعتمد (`…:22`) هو **V1-c**؛ المتبقي هو **الرقم**. لا رقم مقترح هنا.

### 3.4 بدائل V2 (مجموعة أحداث الإبطال)

| البديل | الأحداث | الأثر الأمني | التوافق | القابلية للاختبار | ملاحظة اعتماد |
|---|---|---|---|---|---|
| **V2-a** (الحد الأدنى) | (1) طلب مراجعة جديد لنفس المحادثة يُبطل الإثبات السابق | يمنع إعادة استخدام إثبات قديم في دورة جديدة | يستخدم دورة المراجعة القائمة (`bot/review/`، `tests/test_review_authorization_revalidation.py`) | عالية (حدث محلي) | لا سطح جديد |
| **V2-b** (موسّع محليًا) | V2-a + (2) حذف المحادثة يُبطل | يمنع إثباتًا لمحادثة محذوفة | يستخدم `bot/deletion.py` القائم | عالية | لا سطح جديد |
| **V2-c** (موسّع خارجيًا) | V2-b + (3) إغلاق/دمج PR، أو (4) أمر إبطال صريح للمالك | الأقوى | (3) يحتاج مزوّدًا خارجيًا؛ (4) يحتاج **أمرًا جديدًا** | منخفضة اليوم | **يتطلب تفويضًا صريحًا** لسطح جديد |

*توصية (غير ملزمة، غير معتمدة):* اعتماد **V1-c + V2-b** كأصغر مجموعة متسقة، مع قيمة V1 يوفّرها المالك. **لا يُعتبر هذا اختيارًا.**

### 3.5 ما يبقى محجوبًا حتى الاعتماد

DDL/مخطط v4 · أي كود انتهاء صلاحية · اختبارات حدود الانتهاء · تكامل `reserve_conversation_review` · بروتوكول التثبيت/التعافي · الهجرة. (`INTEGRATION-05` مؤجَّل صراحةً.)

---

## 4. `WP-07` / `O-7` / `callback_refs`

### 4.1 **تصحيح جوهري: `O-7` مُحقَّق — WP-07 منشور**

| الدليل | القيمة |
|---|---|
| الكوميت | `30dfa0d6432cdb8f7787edde38f48fb482b6ced6` — `feat: sync complete OHB2 WP-05/WP-06/WP-07 remediation work to main` (2026-11-21) |
| علاقته بـHEAD | `git merge-base --is-ancestor 30dfa0d HEAD` ⇒ **true**؛ و`origin/main == HEAD == 1296e15` |
| محتوى WP-07 | `git show HEAD:bot/app.py` يحتوي `concurrent_updates(False)` (`:104`) ووسم DEF-006 (`:89`); عدّاد وسوم `OHB2-WP-07` متطابق HEAD/شجرة في `bot/db.py` (5/5), `bot/watcher.py` (1/1), `bot/handlers.py` (10/10), `bot/app.py` (1/1) |
| نصّ O-7 | «**Commit/stabilize WP-07 first** (not "independent")» — `docs/reviews/OHB2-WP06-PART2-OWNER-DECISION-BRIEFING.md:54` |
| فرق شجرة العمل في `bot/app.py` | **ليس** WP-07: `BOT_COMMANDS` (+3 أوامر) + تسجيل معالجات F-01 + `log_legacy_null_summary()` + صياغة تعليق (`git diff HEAD -- bot/app.py` = 15+/3-) |

⇒ **`O-7` = SATISFIED** (WP-07 مُودَع في `main`/`origin/main`). الادعاء السابق «WP-07 غير منشور ⇒ `callback_refs` محجوب» **SUPERSEDED**.

**سؤال المالك الوحيد المتبقي (Q1):** هل «published» في `O-7` = «مُودَع في `main`» (الوضع الحالي) أم «مُتحقَّق بـCI أخضر على `main`»؟ الفرق يحدّد إن كان `callback_refs` جاهزًا الآن أو بعد تشغيل CI فقط. **لا يُفترض الجواب.**

### 4.2 حدود نشر الشجرة الحالية (لا WP-07)

WP-07 منشور؛ الشجرة الحالية = **عمل لاحق** غير مُودَع (30 معدَّلًا + 29 untracked). الأكثرية لهذه الحزم:

| الحزمة | أمثلة مسارات (دليل `git diff --stat` / `ls-files --others`) |
|---|---|
| QW (P0B/P0C/P1/G7) | `AGENTS.md` (22+/1-), `docs/quality/QUALITY-WORKFLOW.md`, `docs/quality/templates/01-04`, `tools/check_quality_gates.py`, `tests/test_quality_gates_g7.py`, `pytest.ini` (14+), `requirements-dev.txt` (2+) |
| F-01 / F-01-L2 (استرجاع مشغّل) | `bot/app.py`, `bot/handlers.py`, `bot/db.py`, `bot/update_outcomes.py`, `tests/test_f01_*` |
| OD-02 / WP-01 / D-12 | `bot/polling.py` (25+), `bot/attachments.py` (5+), `bot/config.py` (24±), `tests/test_d12_limits_semantics.py`, `tests/test_wp03_handler_outcome_and_send_guards.py` |
| WP-03 / DEF-004 / NEW-DEF-04 | `bot/handlers.py`, `bot/outbox.py` (4+), `bot/web/services.py` (7+), `bot/review/authorization.py` (7+) |
| Mini App (اختبارات معزولة فقط) | `tests/test_miniapp_integration.py` (62±) |
| توثيق/تقارير Phase 1 | `docs/OPERATIONS_RUNBOOK.md` (107±), `docs/proposals/OHB2-TELEGRAM-ACK-ARCHITECTURE-ADR.md` (228+), `docs/reviews/*`, `.agent/PROGRESS.md` (314+) |

**قيد حاسم:** WP-07 ليس قابلًا للفصل عن بقية العمل باختيار ملفات — نفس الملفات (`bot/db.py` +446, `bot/handlers.py` +429) تحمل أعمالًا متعددة ⇒ النشر = **الحزمة المحلية كاملة** أو إعادة بناء يدوية (غير مصرَّح بها).

### 4.3 تسلسل نشر مقترح وحدود التفويض (لا يُنفَّذ هنا)

| الخطوة | الإجراء | التفويض المطلوب |
|---|---|---|
| S0 | موافقة على نطاق النشر (الحزمة كاملة) واسم الفرع | **تفويض 1** |
| S1 | `git switch -c agent/phase1-quality-and-remediation` من `1296e15` | ضمن تفويض 1 |
| S2 | staging **بمسار صريح** (لا `git add .`) في 3 كوميتات: (a) QW + بوابات + سياسة pytest + AGENTS، (b) كود remediation + الاختبارات، (c) تقارير/سجلات Phase 1 | ضمن تفويض 1 |
| S3 | `git push -u origin agent/…` ⇒ تشغيل `CI` (`E5`) | ضمن تفويض 1 |
| S4 | فتح PR | **تفويض 2** |
| S5 | دمج | **تفويض 3** |

**تبعيات لاحقة:** `O-5`/`O-6`/`O-4` لـ`callback_refs` · `E5` نتيجة CI · `QW-P18` (تصنيفه التاريخي لا يُعاد فتحه) · `PR #7` يحتاج **تحققًا بعيدًا** (غير مُتحقَّق محليًا).

---

## 5. `WP-01` / `E5`–`E7` — التتابع

| البوابة | الحالة | الدليل |
|---|---|---|
| `E3` تنفيذ | ✅ | `tests/test_wp01_attachment_lifecycle.py`, `bot/db.py:464-471` |
| `E4` اختبارات محلية | ✅ | 4256 passed (تقرير OD-02 §5) |
| `E5` CI | ❌ | لا push ⇒ لا دليل على الشجرة |
| `E6` مراجعة مستقلة | ❌ | لا هوية مراجع منفصلة |
| `E7` قبول مالك | ❌ | لا سجل |

**التعارض:** قاعدة المالك «**أنهِ Phase 1 قبل بدء مراجعات Phase 2**» تتعارض مع كون قبول `WP-01` يتطلب `E6`/`E7`.

**أصغر قرار مطلوب (Q2):** اختر واحدًا فقط:
* **(أ) اعتبار `E6`/`E7` بوابات Phase‑1** (مراجعة الشجرة المحلية قبل النشر) — يتطلب هوية مراجع منفصلة الآن.
* **(ب) إعادة تعريف إتمام Phase‑1 = تنفيذ + تحقق محلي** ونقل `E6`/`E7` إلى Phase 2 — يفتح النشر فورًا بلا مراجعة مسبقة.

لا يُتخذ هذا القرار هنا.

---

## 6. الحواجز الخارجية — قائمة أدلة

| البند | المفقود بالضبط | المصدر/المورّد | ما يفتحه |
|---|---|---|---|
| `OD-05` / `WP-10` | بيانات اعتماد **Enzonic SFTP** (`us-four.enzonic.com:2022`) | المالك/المزوّد | `DEF-015`/`DEF-016`, Stage B |
| `OD-05` / `H1` | وصول مضيف canary (`tools/katabump-sqlite-canary/canary.py`) | المالك/الاستضافة | استمرارية SQLite |
| `OD-05` / `HOST-01/02` | ingress عام HTTPS | المالك/البنية | تحقق خارجي |
| `OD-05` / `MT-2` | جهاز **Android 12** فعلي | المالك | تنزيل WebView |
| `OD-05` / API | عقد إصدارات OpenHands (`v1.68.1`/`v1.79.0`/`v1.87.1`) | المزوّد | مطابقة المخطط |
| `D-05` | **قرار عقد المسار المطلق** (غير محسوم) — `docs/decisions/OHB2-P0-OWNER-DECISIONS-REGISTER.md:432-440` | المالك | إغلاق D-05 |
| `D-05` provenance | **0/6** أدلة: غياب snapshots كاملة، غياب `reconstruction_manifest.json`/`dependency_provenance.json`، غياب لقطات `/tmp`، `bot/review/collector.py` غير موجود عند القاعدة | غير موجودة (غير قابلة للاسترجاع) | إعادة تشغيل البوابة |
| `FIND-02` | لم يُصرَّح بأي معالجة؛ محجوب تبعًا | — | — |

**مؤكَّد الغياب** (محليًا): 0/6 provenance، لا manifests، لا snapshots (`…PROVENANCE-RECOVERY…:66-92,187-192`).
**غير مُتحقَّق (UNVERIFIED):** حالة `PR #7` عن بُعد · حالة `PR #8/#9` · أي ادعاء عن أنظمة Enzonic/H1 الحيّة.

**مسألة منفصلة غير حرجة:** تحذير event loop عند تشغيل `tests/test_f01_operator_recovery.py` منفردًا — لم يُحقَّق فيها هنا ولم تُعدَّل.

---

## 7. أسئلة غير محلولة (تحتاج مالكًا)

| # | السؤال |
|---|---|
| Q1 | تعريف «published» في `O-7`: مُودَع في `main` (الحالي) أم CI أخضر على `main`؟ |
| Q2 | هل `E6`/`E7` بوابات Phase‑1 أم Phase‑2؟ (§5) |
| Q3 | قيمة `TTL` بالثواني + مجموعة أحداث الإبطال (§3) |
| Q4 | نطاق النشر: الحزمة المحلية كاملة، واسم الفرع، وعدد الكوميتات (§4.3) |
| Q5 | هل يُفتح PR تلقائيًا بعد push أم بتفويض منفصل؟ (§4.3) |
| Q6 | مصير `PR #7` (قديم عند `31dec52`) بعد تحقق بعيد |
| Q7 | بيانات اعتماد/أجهزة `OD-05` (§6) |
| Q8 | مسار `D-05` (قرار + provenance) (§6) |

---

## 8. القيود

قراءة فقط + هذا التقرير. لا كود/اختبار/إعداد/مخطط/Mini App · لا `.agent/PROGRESS.md` ولا أي ملف قائم · لا Git (staging/commit/push/fetch/branch/stash/PR/merge) · لا شبكة/CI/API · لا pytest/تغطية/pyflakes/بوابات · لا Phase 2 ولا مراجعة مستقلة · لا تنفيذ `D-04`/`callback_refs`/`WP-07`/أي remediation.
