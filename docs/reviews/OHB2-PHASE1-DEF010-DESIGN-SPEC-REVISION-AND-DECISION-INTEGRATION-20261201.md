# OHB2-PHASE1-DEF010-DESIGN-SPEC-REVISION-AND-DECISION-INTEGRATION (2026-12-01)

**Task ID:** `OHB2-PHASE1-DEF010-DESIGN-SPEC-REVISION-AND-DECISION-INTEGRATION`
**Verdict:** `DOCUMENTATION_COMPLETE` — تصميم مُنقَّح وجاهز للتنفيذ اللاحق. **لا تنفيذ، لا مراجعة مستقلة،
لا قبول مالك، لا نشر.**

---

## 1. الوثيقة المرجعية (المصدر المعتمد)

**`docs/design/OHB2-WP06-PART2-CALLBACK-REFS-DESIGN-SPEC.md`** — هي المرجع الوحيد، والدليل:

* هي الوثيقة الوحيدة التي تحمل **مواصفة تصميم** لـ`callback_refs` (970 سطرًا قبل هذه المراجعة) وتحتوي
  §3.4 (التباس الرمز/المعرّف) و§6.2 (الترتيب المُلزِم) و§8 (نموذج تكوين المعاملة).
* كل آثار O-1…O-7 والـbriefings تُحيل إليها: `docs/reviews/OHB2-WP06-PART2-OWNER-DECISION-BRIEFING.md`،
  `docs/reviews/OHB2-WP06-PART2-DESIGN-REMEDIATION-REPORT.md`، وتقرير المطابقة
  `docs/reviews/OHB2-PHASE1-DEF010-DESIGN-RECONCILIATION-AND-OWNER-DECISION-PACK-20261201.md`
  (تقرير تحليل، **ليس** مواصفة).
* لا توجد وثيقة تصميم منافسة: `docs/design/` لا يحتوي مواصفة `callback_refs` ثانية، والتقارير في
  `docs/reviews/` و`docs/audits/` وصفية/تحليلية فقط.

**لم يكن هناك التباس في السلطة ⇒ لم يُفعَّل شرط التوقف.**

---

## 2. الحالة قبل/بعد

| البند | قبل | بعد |
|---|---|---|
| المسار / الفرع | `/workspace/project/OpenHandBot` / `main` | كما هو |
| HEAD / tree / upstream | `1296e153…` / `04f793b7…` / `origin/main` | كما هو |
| refs / backups / stash / worktrees | 19 / 3 / 0 / 1 | كما هو |
| staged / modified / untracked / deleted / ignored | 0 / 30 / 35 / 0 / 9 | 0 / **31** / 35 / 0 / 9 |
| `git diff --shortstat` | `2069+/117-` | `2325+/165-` |
| `.coverage` / `.pytest_cache` | `7fc8c08d…` / `1795966070` | **بلا تغيير** |

**المسارات المتغيّرة:** `docs/design/OHB2-WP06-PART2-CALLBACK-REFS-DESIGN-SPEC.md` فقط
(`+256 / −48`)، وهذا التقرير (جديد). لا مصدر/اختبار/مخطط/إعداد/AGENTS.md/.agent تغيّر.

**البصمات:** المواصفة بعد المراجعة `87898be4eba2227e5ceed61c1e1e93f684a4a425c037e064d44163727d9f9a39`.

---

## 3. تتبّع القرارات Q1–Q5 داخل المواصفة

| القرار | الموضع في المواصفة | الحالة |
|---|---|---|
| **Q1** `fbo:` منفصل | §1.4 (out of scope)، §10.2 (سطر Out of scope Q1) | مُدمج |
| **Q2** ترحيل `open:` الخام | §1.3، §6.6، §16.3 (Raw `open:` migration paths) | مُدمج |
| **Q3** الجرد 5/12 | §1.3، §2.2 (12 صفًا + حذف `export_conversation`/`reply_prompt`)، §8.4/§8.5، §10.2، §13.2، §16.2/§16.3 | مُدمج |
| **Q4** A4-a فقط | §5.2 (سياسة السعة)، §5.3 (صف)، §11 صف 13، §14 A7، §16.1 | مُدمج |
| **Q5** إبقاء الحارس وإزالة القائمة لاحقًا | §6.6 (شروط الإزالة الأربعة)، §16.4 (WP-7) | مُدمج |

**ملاحظة اتساق:** §15 صار «Owner decisions — all resolved» مع إبقاء الجدول التاريخي، و§13.1/§13.2
حُدِّثا (3 معالجات معاملات، 12 معالجًا) لمنع التناقض الداخلي.

---

## 4. الجرد المتحقَّق منه (5 / 2 / 12)

**بُناة مُصدرة (5)** — `bot/keyboards.py`:
`watches_menu:170-194` (`open:`, `unwatch:`) · `conversations_menu:195-213` (`open:`) ·
`conversation_actions:214-265` (`status`, `files`, `cost`, `delete`, `watch`/`unwatch`, `copy`,
`full`, `txt`) · `delete_confirm_menu:276-287` (`deleteok:`, `open:`) ·
`files_menu:288-308` (`file:`, `files:`, `open:`).

**بُناة تمرير (2):** `files_only_menu:266-275` (تمرّر `files_cb`) · `long_id_fallback_menu:89-98`
(بلا cid).

**معالجات مستهلكة (12)** — `bot/handlers.py`:
`open_conversation:1528` · `copy_reply:1540` · `full_reply:1597` · `send_reply_txt:1746` ·
`watch_conversation:1855` · `unwatch_conversation:1901` · `delete_conversation_prompt:1945` ·
`delete_conversation_confirm:1982` · `show_status:2043` · `show_cost:2097` · `list_files:2135` ·
`show_file:2192`.

**غياب `reply:`/`export:`:** `grep -n "^def reply_keyboard" bot/keyboards.py` = 0؛ `grep -rn '"export:' bot/`
= 0 ومحمي بـ`tests/test_export_removal.py`؛ `reply:` محذوف في `1296e15` (رسالة الـcommit نفسها).
**`fbo:`:** `bot/handlers.py:305-307` (مُصدر) و`:2317` (مستهلك) — خارج النطاق بقرار Q1.

---

## 5. ما تغيّر في المواصفة (ملخّص)

1. **الترويسة:** Revision 3 (2026-12-01)، baseline `1296e15`، وحالة
   `DESIGN_REV-3 — READY FOR IMPLEMENTATION PLANNING (NOT AUTHORIZED TO IMPLEMENT)`.
2. **§1.3/§1.4:** سطح النطاق الدقيق (5/2/12) + استثناءات صريحة (`fbo:`، A4-b، `reply:`/`export:`،
   تغيير القيم/المخطط).
3. **§2.1/§2.2:** حالة REV-3 (`callback_refs` موجود، 29 جدولًا، **بلا مستدعٍ إنتاجي**) + الجدول
   12 صفًا + حذف صفّي `export_conversation`/`reply_prompt` مع دليل الحذف.
4. **§3.1:** `28 → 29` بدل `17 → 18`، وحالة `ALREADY_IMPLEMENTED`.
5. **§5.2:** القيم المتحقَّقة (5000/1800/200/3/12) + **سياسة الامتلاء A4-a**: لا إبطال لمرجع حيّ،
   `CallbackRefCapacityExhausted`، WARNING واحد، لا كتابة، لا زر. + **تسجيل تعارض قائم** في الكود.
6. **§5.3/§11:** صفّا فشل جديدان (امتلاء السعة).
7. **§6.6 (جديد):** الحارس fail-closed وشروط إزالة `long_id_fallback_menu` الأربعة.
8. **§8.4/§8.5:** 3 معالجات معاملات بدل 4، وإزالة `reply_prompt`/`export_conversation`.
9. **§10.2:** جدول المُصدر/المرر/المستهلك/خارج النطاق المتحقَّق.
10. **§13/§15:** اتساق العدّ (12/3) وحالة القرارات «all resolved».
11. **§16 (جديد):** سجل القرارات، مصفوفتا التتبّع، مسارات `open:` الأربعة، **8 حزم عمل**،
    خطة اختبارات، ومخاطر متبقية.
12. **Appendix A.1:** أوامر التحقق الفعلية + تحذير أن `grep -c "CREATE TABLE IF NOT EXISTS"` = 37
    ظهورًا بينما **الأسماء المتميزة = 29** (يجب استخدام الأسماء المتميزة كما يفعل اختبار التكافؤ).

---

## 6. التحقق المحلي (فعلي)

| الفحص | النتيجة |
|---|---|
| `git diff --check` | نظيف (exit 0) |
| `git diff --numstat` للمواصفة | `256 / 48` |
| توازن أسوار الكود في المواصفة | 32 (زوجي) |
| حدود كل مراجع `bot/*.py:NNN` داخل المواصفة | 0 خارج الحدود |
| تناقض العدّ (`exactly 14` / `All 14`) | لا يوجد |
| أسماء الجداول المتميزة في `bot/db.py` | **29** و`callback_refs` ضمنها |
| `grep -rn "issue_callback_ref" bot/` | تعريف فقط (لا مستدعٍ إنتاجي) |
| `.coverage` / `.pytest_cache` | بلا تغيير |

**لم يُشغَّل:** أي `pytest` (بما فيه `tests/test_doc_code_parity.py` — اختبار تطبيقي، ممنوع في هذه
المهمة)، ولا pyflakes/بوابات/تغطية/CI. تحقّقت يدويًا أن سطر الـRunbook `**29** جدول` لم يُلمس
وأن الجدول الجديد مذكور فيه (من المهمة السابقة).

---

## 7. خطة التنفيذ اللاحقة (ملخّصة من §16.4)

`WP-0` إصلاح السعة (إزالة فرع الإبطال الحيّ + استثناء السعة) → `WP-1` helper اختبار وترحيل
عائلات الاختبارات → `WP-2` `status/cost/copy/full/txt` → `WP-3` `watch/unwatch/open` (BEGIN) →
`WP-4` `delete/deleteok` → `WP-5` `files/file` + `open:` الخام → `WP-6` S‑2/S‑3/S‑4/S‑10/S‑11 →
`WP-7` إزالة `long_id_fallback_menu` فقط بعد استيفاء شروط §6.6.

**معايير قبول دنيا:** كل حمولة ≤ 64 بايت لمعرّف 64 حرفًا · لا مسار يعامل الرمز كمعرّف · لا نداء
upstream برمز غير محلول · ترتيب §6.2 مُثبت باختبار · عند السعة: فشل إصدار بلا كتابة وبقاء المراجع
الحيّة · اختبارات عدّ 5/12 و`fbo:` غير ممسوس.

---

## 8. مخاطر تقنية متبقية

1. **تعارض كود/تصميم قائم:** `bot/db.py::_prune_callback_refs_nocommit` ما زال يحذف الأقدم انتهاءً
   عند تجاوز `MAX_ROWS` — يخالف Q4 ويجب إصلاحه في `WP-0` (موثَّق في §5.2.6).
2. **الكثافة:** 7–8 مراجع لكل عرض من `conversation_actions`؛ الوصول للسقف يعطي فشلًا آمنًا (زر مفقود)
   لا إبطالًا — مقايضة توافر مقبولة بقرار Q4.
3. **نظامان للرموز** (`fbo:` في الذاكرة، `callback_refs` دائم) — بقرار Q1.
4. **لا exactly-once:** أثر واحد على الأكثر لكل رمز.

---

## 9. تأكيدات

لا تعديل على الكود/الاختبارات/المخطط/الترحيل/الإعداد/التبعيات/الوقت التشغيلي/AGENTS.md/.agent ·
لا git add/commit/push/fetch/branch/stash/PR/merge/deploy/release · لا CI/GitHub/API/شبكة/تيليجرام ·
لا Mini App · لا Phase 2/E6/E7/E8 · لا exactly-once.
