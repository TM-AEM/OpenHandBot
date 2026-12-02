# OHB2-PHASE1-DEF010-DESIGN-RECONCILIATION-AND-OWNER-DECISION-PACK (2026-12-01)

**Task ID:** `OHB2-PHASE1-DEF010-DESIGN-RECONCILIATION-AND-OWNER-DECISION-PACK`
**Mode:** تدقيق مستودع **قراءة فقط** + هذا التقرير. **Verdict: `READ_ONLY_COMPLETE`.**
**غير مُدَّعى:** لا تنفيذ، لا قبول مالك، لا `E5`–`E8`، ولا exactly-once.

---

## 1. خط الأساس والحالة النهائية

| البند | قبل | بعد |
|---|---|---|
| المسار / الفرع | `/workspace/project/OpenHandBot` / `main` | كما هو |
| HEAD / tree / upstream | `1296e153…` / `04f793b7…` / `origin/main` | **كما هو** |
| refs / backups / stash / worktrees | 19 / 3 / 0 / 1 | كما هو |
| staged / modified / untracked / deleted / ignored | 0 / 30 / 34 / 0 / 9 | 0 / 30 / **35** / 0 / 9 |
| `git diff --shortstat` | `2069+/117-` | **`2069+/117-`** |
| `.coverage` / `.pytest_cache` | `7fc8c08d…` / `1795966070` | **بلا تغيير** |

الدلتا = **سطر واحد** (`??` هذا التقرير). لا مصدر/اختبار/مخطط/إعداد/توثيق قائم تغيّر.

---

## 2. التحقق المستقل من نتائج الحجب السابقة

| ادعاء التقرير السابق | النتيجة المستقلة | الدليل |
|---|---|---|
| 5 بُناة تُصدر cid (لا 8) | **مؤكَّد** | `bot/keyboards.py`: `watches_menu:170-194`، `conversations_menu:195-213`، `conversation_actions:214-265`، `delete_confirm_menu:276-287`، `files_menu:288-308` |
| 12 معالجًا (لا 14) | **مؤكَّد** | §4.2 |
| `reply_keyboard` غير موجود | **مؤكَّد** | `grep -n "^def reply_keyboard" bot/keyboards.py` = 0 |
| `reply:` غير موجود | **مؤكَّد** | صفر في `bot/`؛ حُذف في **HEAD نفسه**: `1296e15 feat(bot): remove the "رد" reply button…` |
| `export:` غير موجود | **مؤكَّد** | صفر في `bot/`؛ `tests/test_export_removal.py` يفرض الغياب النهائي |
| `fbo:` آلية رمز ثالثة | **مؤكَّد** | `bot/file_browser.py:124-176` (`BrowserCache.token_for`/`conversation_for`)، `bot/handlers.py:305-307,2317` |
| `open:` خام داخل لوحات الملفات/الحذف | **مؤكَّد** | `bot/keyboards.py:283,305` |
| 317 موضع اختبار | **مؤكَّد لكنه تقدير منخفض** | العدّ الأدق: **404** سطرًا لبادئات cid (+10 لـ`fbo:`) — §4.3 |
| `issue_callback_ref` بلا مستخدم إنتاجي | **مؤكَّد** | `grep -rn "issue_callback_ref" bot/` = تعريف فقط (`bot/db.py:10508`) |

---

## 3. التصنيف (لكل عنصر تصنيف واحد)

### 3.1 البُناة

| الباني | السطور | يُصدر | التصنيف |
|---|---|---|---|
| `watches_menu` | `bot/keyboards.py:170-194` | `open:{cid}`، `unwatch:{cid}` | `CONFIRMED` |
| `conversations_menu` | `:195-213` | `open:{cid}` | `CONFIRMED` |
| `conversation_actions` | `:214-265` | `status`, `files` (أو `files_cb`)، `cost`, `delete`, `watch`/`unwatch`, `copy`, `full`, `txt` | `CONFIRMED` |
| `delete_confirm_menu` | `:276-287` | `deleteok:{cid}`، `open:{cid}` | `CONFIRMED` |
| `files_menu` | `:288-308` | `file:{cid}:{gen}:{idx}`، `files:{cid}:{gen}:{page}`، `open:{cid}` | `CONFIRMED` |
| `files_only_menu` | `:266-275` | **يمرّر** `files_cb` جاهزًا | `CONFIRMED` (forwarding) |
| `long_id_fallback_menu` | `:89-98` | `list:0`، `menu` (بلا cid) | `OUT_OF_SCOPE` |
| `main_menu` / `notifications_menu` | `:145-169` | بلا cid | `OUT_OF_SCOPE` |
| `browser_menu` | `:309-358` | `fbb/fbd/fbf/fbp/fbr/fbu/fbx:{nav}` (رمز جلسة) | `OUT_OF_SCOPE` (A1) |
| `repositories_menu` / `repos_empty_menu` | `:359-391` | `pickrepo/repos:{gen}` (بلا cid) | `OUT_OF_SCOPE` |
| `reply_keyboard` (التصميم) | — | — | `REMOVE_FROM_SCOPE_CANDIDATE` |

### 3.2 المعالجات المستهلكة لـcid (12)

| # | المعالج | السطر | البادئة | النطاق | مالك المعاملة |
|---|---|---|---|---|---|
| 1 | `open_conversation` | `bot/handlers.py:1528` | `open:` | `open` | `set_awaiting_and_record_outcome` (**BEGIN IMMEDIATE**) |
| 2 | `copy_reply` | `:1540` | `copy:` | `copy` | — |
| 3 | `full_reply` | `:1597` | `full:` | `full` | — |
| 4 | `send_reply_txt` | `:1746` | `txt:` | `txt` | — |
| 5 | `watch_conversation` | `:1855` | `watch:` | `watch` | `add_watched_and_record_outcome` (**BEGIN**) |
| 6 | `unwatch_conversation` | `:1901` | `unwatch:` | `unwatch` | `remove_watched`/`watcher.unwatch` (**BEGIN**) |
| 7 | `delete_conversation_prompt` | `:1945` | `delete:` | `delete` | — |
| 8 | `delete_conversation_confirm` | `:1982` | `deleteok:` | `deleteok` | حذف بعيد ثم تثبيت |
| 9 | `show_status` | `:2043` | `status:` | `status` | — |
| 10 | `show_cost` | `:2097` | `cost:` | `cost` | — |
| 11 | `list_files` | `:2135` | `files:` | `files` | — |
| 12 | `show_file` | `:2192` | `file:` | `file` | — |
| — | `reply_prompt` (التصميم) | — | `reply:` | — | `REMOVE_FROM_SCOPE_CANDIDATE` |
| — | `export_conversation` (التصميم) | — | `export:` | — | `REMOVE_FROM_SCOPE_CANDIDATE` |
| — | `browse_open` | `:2317` | `fbo:` | — | `OUT_OF_SCOPE` (A1) |
| — | `list_conversations` / `list_watches` | `:1295` / `:1817` | `list:` / `watched:` | — | `OUT_OF_SCOPE` (بلا cid) |

### 3.3 `fbo:` و`open:` الخام

| العنصر | الدليل | التصنيف |
|---|---|---|
| مُنتِج `fbo:` | `bot/handlers.py:305-307` (`_files_open_cb`) | `CONFIRMED` |
| رمز `fbo:` | `bot/file_browser.py:151-166`: SHA-256 مختصر 16 حرفًا، **ثابت لكل شات**، ذاكرة عملية فقط (`OrderedDict`)، سقف `max_tokens` + إخلاء | `CONFIRMED` |
| مستهلك `fbo:` | `browse_open` (`bot/handlers.py:2317`) | `CONFIRMED` |
| `open:` خام في `delete_confirm_menu:283` و`files_menu:305` | — | `CONFIRMED` |
| حارس الطول | `callback_fits`/`conversation_callbacks_fit` (`bot/keyboards.py:49-62`) ⇒ اللوحات ترجع `long_id_fallback_menu` بدل الرمي | `CONFIRMED` |

### 3.4 O-1..O-7 القائمة

| العنصر | الدليل | التصنيف |
|---|---|---|
| O-1/O-2/O-3 ثوابت وسلوك | `bot/callback_refs.py:24-33` | `ALREADY_IMPLEMENTED` |
| O-4 استهلاك مكوِّن للمعاملة | `bot/db.py:10571-10605` | `ALREADY_IMPLEMENTED` |
| O-5 جدول+فهرسان (29 جدولًا) | `bot/db.py:1808-1836` | `ALREADY_IMPLEMENTED` |
| O-6 تكافؤ الـRunbook | `docs/OPERATIONS_RUNBOOK.md:96,104-108`؛ `tests/test_doc_code_parity.py` | `ALREADY_IMPLEMENTED` |
| O-7 WP-07 مُودَع | `git merge-base --is-ancestor 30dfa0d HEAD` = true | `CONFIRMED` |
| الربط (Stage 3) | `issue_callback_ref` بلا مستدعٍ إنتاجي | `UNKNOWN` → لا، بل **غير منفَّذ** (يُصنَّف `ADD_TO_SCOPE_CANDIDATE`) |

---

## 4. الأدلة الكمّية

### 4.1 ترتيب §6.2 (غير قابل للتغيير)
`docs/design/OHB2-WP06-PART2-CALLBACK-REFS-DESIGN-SPEC.md:472-496`: `_allowed` → parse → **resolve+consume** → owner → scope → `_authorized_conversation_status` → action.

### 4.2 نطاق الترحيل
`grep -rn "\"<prefix>:" tests/*.py | wc -l`:

| open | status | files | file | delete | deleteok | watch | unwatch | copy | full | txt | cost | **Σ cid** | fbo |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 110 | 40 | 21 | 19 | 10 | 19 | 19 | 32 | 41 | 23 | 39 | 31 | **404** | 10 |

(الفرق عن «317» في التقرير السابق: تعبير grep أضيق.)

### 4.3 كثافة الإصدار لكل عرض

| اللوحة | رموز لكل عرض |
|---|---|
| `conversation_actions` | **7–8** (status, files, cost, delete, watch/unwatch, copy, full*, txt) |
| `watches_menu` | 2 لكل عنصر (open + unwatch) |
| `conversations_menu` | 1 لكل عنصر |
| `files_menu` | 1 لكل ملف + 2 تنقّل (`files:`) + 1 رجوع (`open:`) |
| `delete_confirm_menu` | 2 (deleteok + open) |

---

## 5. تحليل A1–A4 (توصية فقط — القرار للمالك)

### A1 — `fbo:` منفصلًا أم مدموجًا؟

| البديل | الأثر | الكلفة/الخطر |
|---|---|---|
| **A1-a إبقاؤه منفصلًا** (تفضيل المالك) | لا اتساع نطاق؛ `fbo:` رمز أصلًا (لا cid في الحمولة) | نظامان للرموز؛ `fbo:` **غير دائم** (ذاكرة عملية) وغير single-use، ويضيع عند إعادة التشغيل |
| **A1-b دمجه في `callback_refs`** | توحيد؛ ديمومة + TTL + ربط مالك/نطاق | يغيّر دلالة: `fbo:` **ثابت لكل شات** (زر قابل لإعادة الاستخدام) بينما `callback_refs` **أحادي الاستخدام** ⇒ كل فتح ملفات يستهلك الزر؛ يلمس `bot/file_browser.py` + `browse_*` + 10 مواضع اختبار |

**توصية:** `A1-a` (إبقاؤه منفصلًا) — لا يحمل cid، والدمج يغيّر دلالة زر قائم بلا حاجة مثبتة.
**حالة القرار:** `PENDING_OWNER_APPROVAL`.

### A2 — `open:` الخام في لوحات الملفات/الحذف

| المسار | الإصدار | الاستهلاك | الطول |
|---|---|---|---|
| `delete_confirm_menu:283` (إلغاء) | `open:{cid}` | `open_conversation:1528` | 5 + cid ≤ 64 ⇒ يفشل عند cid ≥ 60 |
| `files_menu:305` (رجوع) | `open:{cid}` | نفس المعالج | نفس الحدّ |
| `watches_menu:180` / `conversations_menu:202` | `open:{cid}` | نفس المعالج | نفس الحدّ |

* **الأثر الحالي:** لا رمي — `conversation_callbacks_fit` (`bot/keyboards.py:54-62`) يمنع بناء اللوحة ويعرض `long_id_fallback_menu` (`:89-98`) ⇒ **تدهور واجهة** لا عطل.
* **الترحيل:** `open:` → رمز يوحّد كل مسارات `open` (110 موضع اختبار).
* **توصية:** ترحيله مع بقية العائلات في نفس الدفعة (`A2` مقبول مبدئيًا)، لأن تركه خامًا يُبقي تدهور لوحات الحذف/الملفات لمعرّفات 60–64.
**حالة القرار:** `PENDING_OWNER_APPROVAL`.

### A3 — 12 لا 14

* `reply:`: محذوف في HEAD (`1296e15`)، لا أثر في `bot/`.
* `export:`: محذوف نهائيًا ومحمي باختبار (`tests/test_export_removal.py:24-36`).
* المراجع الباقية في `docs/audits/*` و`docs/reviews/*` **تاريخية** فقط.
**توصية:** تثبيت الجرد على **5 بُناة + 12 معالجًا** وتحديث `spec §10.2` (`:775-790`) بذلك.
**حالة القرار:** `PENDING_OWNER_APPROVAL`.

### A4 — السعة وTTL

| المعطى | القيمة/الدليل |
|---|---|
| `MAX_ROWS` / `TTL` / `PRUNE_BATCH` | 5,000 / 1,800 ث / 200 (`bot/callback_refs.py:28-30`) |
| الكثافة القصوى للعرض | 8 (`conversation_actions`) |
| مستخدم واحد (المالك) بضغط سريع (عرض كل 2 ث) | 240 رمزًا/دقيقة ⇒ **5,000 في ~21 دقيقة** (< TTL 30د) |
| سلوك الامتلاء الحالي | `_prune_callback_refs_nocommit` (`bot/db.py:10618-10640`): يحذف المنتهي أولًا، ولو بقى `> MAX_ROWS` **يحذف الأقدم انتهاءً وإن كان صالحًا** ⇒ **إبطال صامت لمراجع حيّة** |
| التنظيف | إقلاع + سقف إدراج (`bot/db.py:10496-10499`, `:10508-10560`) |

**بدائل:**
* **A4-a الإبقاء 5000/30د + سياسة «لا إبطال لحيّ»:** عند الامتلاء يفشل الإصدار بأمان (زر بلا رمز أو `long_id_fallback_menu`) مع `log.warning`؛ لا يمسّ مراجع نشطة. يتطلب تعديل `_prune...`/`issue_...` (كود موجود بالفعل، تغيير سلوكي صغير).
* **A4-b إعادة استخدام رمز غير مستهلك لنفس (مالك، محادثة، نطاق):** يخفض الكثافة من 8/عرض إلى ≤8/محادثة؛ يحفظ single-use بعد الاستهلاك. يتطلب تعديل `issue_callback_ref` (فهرس `idx_callback_refs_owner` موجود).
* **A4-c رفع السقف** (لا يوصى به قبل قياس).

**توصية:** `A4-a` فورًا + `A4-b` إن أثبت القياس كثافة عالية. القيم تبقى 5000/30د.
**حالة القرار:** `PENDING_OWNER_APPROVAL`.

---

## 6. حزم العمل بالترتيب الآمن

| # | الحزمة | تعتمد على |
|---|---|---|
| **WP-A** | تحديث التصميم: 5/12، إزالة `reply:`/`export:`، حسم A1 | قرار مالك |
| **WP-B** | سياسة السعة «لا إبطال لحيّ» + قياس كثافة (A4-a) | WP-A (A4) |
| **WP-C** | أداة اختبار `issue_ref` + ترحيل حمولات الاختبارات عائلةً عائلة | WP-A |
| **WP-D** | ربط `status`/`cost`/`copy`/`full`/`txt` (بلا معاملة) أولًا | WP-C |
| **WP-E** | ربط `watch`/`unwatch`/`open` (معاملات قائمة، §6.2 + spec §8.5) | WP-D |
| **WP-F** | ربط `delete`/`deleteok` | WP-E |
| **WP-G** | ربط `files`/`file` + `open` الخام في اللوحات | WP-F |
| **WP-H** | S-2/S-3/S-4/S-10/S-11 + إغلاق `long_id_fallback_menu` إن أمكن | WP-G |

## 7. الاختبارات المطلوبة للتنفيذ اللاحق

`issue/consume` لكل نطاق · ترتيب §6.2 (resolve قبل `_authorized_conversation_status`) · S-3 (لا نداء API برمز غير محلول) · S-4 (مالك/محادثة/نطاق) · S-10 (`_safe_answer` فقط) · S-11 (تسليم مكرّر ⇒ رسالة قديمة، بلا إجراء) · حدود الطول لكل حمولة (≤64 بايت عند cid=64) · سلوك الامتلاء (لا إبطال لحيّ) · انتهاء/TTL حدودي · تراجع المعاملة ⇒ رمز قابل لإعادة الاستخدام.

## 8. أسئلة تحتاج مالكًا

| # | السؤال |
|---|---|
| Q1 | اعتماد A1-a (إبقاء `fbo:` منفصلًا)؟ |
| Q2 | اعتماد ترحيل `open:` الخام (A2)؟ |
| Q3 | اعتماد الجرد 5/12 وحذف `reply:`/`export:` من التصميم؟ |
| Q4 | اعتماد A4-a (لا إبطال لحيّ عند الامتلاء) و/أو A4-b (إعادة استخدام الرمز غير المستهلك)؟ |
| Q5 | هل يبقى `long_id_fallback_menu` بعد الربط الكامل أم يُحذف؟ |

## 9. القيود

قراءة فقط + هذا التقرير. لا كود/اختبار/مخطط/إعداد/Mini App · لا git add/commit/push/fetch/branch/stash/PR/merge · لا CI/GitHub/API/شبكة · لا Phase 2/E6/E7/E8 · لا exactly-once.
