# OHB2-PHASE1-DEF010-STAGE3-WIRING (2026-12-01)

**Task ID:** `OHB2-PHASE1-DEF010-STAGE3-WIRING`
**Mode:** فحص/تنفيذ محلي. **Verdict: `BLOCKED`** — لم يُنفَّذ أي ربط، ولم يُغيَّر أي ملف.

**سببان مستقلان (كلٌّ منهما كافٍ):**

1. **انحراف التصميم عن الكود الحالي (Spec drift):** تصميم Stage 3 المعتمد يسمّي **8 بُناة**
   و**14 معالجًا** (`docs/design/OHB2-WP06-PART2-CALLBACK-REFS-DESIGN-SPEC.md:769-790`،
   `docs/reviews/OHB2-WP06-PART2-OWNER-DECISION-BRIEFING.md:132-140`). الكود الحالي فيه
   **5 بُناة** تُصدر `conversation_id` الخام (+`files_only_menu` يستقبل `files_cb` جاهزًا) و
   **12 معالجًا** تستهلكه — والبادئات `reply:` و`export:` **غير موجودة**، وأُضيفت آلية رمز
   ثالثة (`fbo:` عبر `BrowserCache.token_for`) لا يذكرها التصميم. المصفوفة الدقيقة غير قابلة
   للاشتقاق بلا استنتاج دلالات ممنوع.
2. **حجم الترحيل:** 317 موضع حمولة في 29 ملف اختبار (+45 موضعًا لـ`conversation_actions`)،
   وبلا مسار توافق مسموح (spec `§3.4` يمنع أي fallback يعامل المقطع كـ`conversation_id`) ⇒
   الربط الكامل يستلزم ترحيلًا متزامنًا لكل الاختبارات؛ التنفيذ الجزئي يكسر الحزمة.

> لا ادعاء exactly-once، ولا `E5`–`E8`، ولا قبول مالك.

---

## 1. خط الأساس والحالة النهائية (بلا تغيير)

| البند | قبل | بعد |
|---|---|---|
| HEAD / tree / upstream | `1296e153…` / `04f793b7…` / `origin/main` | **كما هو** |
| refs / backups / stash / worktrees | 19 / 3 / 0 / 1 | كما هو |
| staged / modified / untracked / deleted / ignored | 0 / 30 / 33 / 0 / 9 | **0 / 30 / 33 / 0 / 9** |
| `git diff --shortstat` | `2069+/117-` | **`2069+/117-`** |
| `.coverage` / `.pytest_cache` | `7fc8c08d…` / `1795966070` | **بلا تغيير** |

**لم يُعدَّل/يُنشأ أي ملف** — لا كود، لا اختبار، لا تقرير سابق. هذا التقرير هو المخرج الوحيد.

## 2. إعادة التحقق من المتطلبين السابقين

| المتطلب | الدليل الحالي |
|---|---|
| **O-7** | `git merge-base --is-ancestor 30dfa0d HEAD` ⇒ **true** (`30dfa0d` = WP-05/WP-06/WP-07 sync, 2026-11-21)؛ `origin/main == HEAD == 1296e15` |
| **OD-04** | `bot/app.py:107` `.concurrent_updates(False)`؛ `tests/test_u04_concurrency.py:115-116` |
| **O-1..O-6** | `bot/callback_refs.py`، `bot/db.py:1808-1836,10508-10645`، `docs/OPERATIONS_RUNBOOK.md:96,104-108` |

## 3. الترتيب المُلزِم (spec §6.2) — لا يتغيّر

```
1. _allowed()                      -- أولًا، بلا تغيير
2. parse بنيوي لـ q.data           -- فشل ⇒ رسالة قديمة + EXPLICITLY_IGNORED
3. resolve token → conversation_id + consume (قبل أي مساعد تفويض)
4. telegram_id == caller
5. action_scope == expected
6. _authorized_conversation_status()
7. الإجراء فقط الآن
```
(`docs/design/OHB2-WP06-PART2-CALLBACK-REFS-DESIGN-SPEC.md:474-496`)

## 4. انحراف التصميم عن الكود (الدليل)

| العنصر | التصميم (2026-11-19) | الكود الحالي (2026-12-01) |
|---|---|---|
| بُناة تُصدر cid خام | **8** (`§10.2`) | **5**: `watches_menu` (`bot/keyboards.py:180-181`)، `conversations_menu` (`:202`)، `conversation_actions` (`:230-262`)، `delete_confirm_menu` (`:282-283`)، `files_menu` (`:297-305`) + `files_only_menu` (`:266-274`) يستقبل `files_cb` جاهزًا |
| `reply_keyboard` | مذكور | **غير موجود** في `bot/keyboards.py` |
| معالجات تستهلك cid | **14** | **12** (§5) |
| بادئة `reply:` | مذكورة | غير موجودة (`grep '"reply:' bot/` = 0) |
| بادئة `export:` | مذكورة | غير موجودة |
| آلية رمز ثالثة | غير مذكورة | `fbo:` عبر `BrowserCache.token_for` (`bot/handlers.py:305-307`, `browse_open:2317`) |
| `open:` داخل لوحات الملفات/الحذف | — | يظل cid خامًا (`bot/keyboards.py:283,305`) — التصميم لا يقول هل يُرمَّز |

## 5. مصفوفة الربط (المشتقّة من الكود، لا من التصميم)

| # | المعالج | السطر | البادئة | النطاق المطلوب | مالك المعاملة |
|---|---|---|---|---|---|
| 1 | `open_conversation` | `bot/handlers.py:1528` | `open:` | `open` | `set_awaiting_and_record_outcome` (**BEGIN**) |
| 2 | `copy_reply` | `:1540` | `copy:` | `copy` | بلا معاملة |
| 3 | `full_reply` | `:1597` | `full:` | `full` | بلا |
| 4 | `send_reply_txt` | `:1746` | `txt:` | `txt` | بلا |
| 5 | `watch_conversation` | `:1855` | `watch:` | `watch` | `add_watched_and_record_outcome` (**BEGIN**) |
| 6 | `unwatch_conversation` | `:1901` | `unwatch:` | `unwatch` | `remove_watched`/`watcher.unwatch` (**BEGIN**) |
| 7 | `delete_conversation_prompt` | `:1945` | `delete:` | `delete` | بلا |
| 8 | `delete_conversation_confirm` | `:1982` | `deleteok:` | `deleteok` | حذف بعيد ثم تثبيت |
| 9 | `show_status` | `:2043` | `status:` | `status` | بلا |
| 10 | `show_cost` | `:2097` | `cost:` | `cost` | بلا |
| 11 | `list_files` | `:2135` (`parts`) | `files:` | `files` | بلا |
| 12 | `show_file` | `:2192` (`split(":",3)`) | `file:` | `file` | بلا |

**غير مشمول (ليس cid):** `list_conversations:1295` (`list:`)، `list_watches:1817` (`watched:`)،
`browse_open:2317` (`fbo:` = رمز `BrowserCache` قائم).

## 6. أدلة الحجب

| السبب | الرقم/الدليل |
|---|---|
| مواضع حمولات cid في الاختبارات | **317** موضعًا في **29** ملفًا (`grep -rn "\"\(status\|open\|delete\|…\):[a-zA-Z_]" tests/*.py`) |
| مواضع `conversation_actions(` في الاختبارات | **45** (الباني المشترك لـ10 نطاقات) |
| مسار توافق مسموح | **لا** — spec `§3.4` (`:298-316`): «no code path that falls back to treating the segment as a conversation ID» |
| مواضع `files:`/`file:` في الاختبارات | **38** في 14 ملفًا (أصغر عائلة، ومع ذلك متشابكة) |
| التشابك | `conversation_actions` يُصدر `files:{cid}:0` افتراضيًا (`bot/keyboards.py:250`) بينما المسار الفعلي يستخدم `fbo:` (`bot/handlers.py:305-307`) ⇒ عائلتان لرمزين لنفس الزر |

## 7. أسئلة/فجوات تمنع الاشتقاق (تحتاج قرارًا لا استنتاجًا)

| # | الفجوة |
|---|---|
| **A1** | هل تُهاجر آلية `fbo:` (`BrowserCache.token_for`) إلى `callback_refs` أم تبقى؟ التصميم صامت. |
| **A2** | هل يُرمَّز `open:` داخل `files_menu`/`delete_confirm_menu` (أزرار الرجوع/الإلغاء)؟ التصميم يعدّها ضمن الـ14 لكن الكود يضعها في لوحات أخرى. |
| **A3** | تأكيد إزالة `reply:`/`export:` (12 معالجًا بدل 14) — أي أن التصميم «مُتشعِّب» ويحتاج تحديثًا معتمدًا. |
| **A4** | السعة: `conversation_actions` سيُصدر ~10 رموز لكل عرض؛ مع `MAX_ROWS=5000` وTTL=30د، هل هذا مقبول أم يلزم رمز واحد لكل عرض متعدد النطاقات؟ التصميم يفترض نطاقًا واحدًا لكل رمز ولا يحسب الكثافة. |

## 8. خطة مرحلية مقترحة (لا تُنفَّذ هنا)

1. **P0 — تحديث التصميم (مالك):** إجابة A1–A4 + تحديث §10.2 إلى 5/12.
2. **P1 — أداة اختبار:** helper في `tests/conftest.py`: `issue_ref(db, scope, cid, tg)`؛ ثم ترحيل
   حمولات الاختبارات عائلةً عائلة (38 موضعًا للعائلة الأولى).
3. **P2 — عائلة واحدة كاملة:** باني + معالج + اختبارات + S‑2/S‑3/S‑4/S‑10/S‑11 لنفس النطاق.
4. **P3 — التكرار** لكل عائلة (11 متبقية) مع تشغيل الحزمة بعد كل عائلة.
5. **P4 — الإغلاق:** حذف `long_id_fallback_menu` إن لم تعد لازمة، وتوثيق أن DEF‑010 مغلق.

## 9. غير المُدَّعى

- لا تنفيذ ولا تحقق جديد في هذه المهمة (لا pytest/pyflakes/بوابات — لم يُغيَّر شيء يستدعيها).
- `E5` CI ❌ · `E6` مراجعة مستقلة ❌ · `E7` قبول مالك ❌ · `E8` نشر ❌.
- DEF‑010 **ما زال مفتوحًا** وقت التشغيل: `files:{cid}:{gen}:{page}` يتجاوز السقف عند cid ≥ 47 حرفًا.
