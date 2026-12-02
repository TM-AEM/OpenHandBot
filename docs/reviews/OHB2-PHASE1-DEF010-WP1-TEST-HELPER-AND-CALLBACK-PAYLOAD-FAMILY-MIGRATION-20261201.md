# OHB2-PHASE1-DEF010-WP1-TEST-HELPER-AND-CALLBACK-PAYLOAD-FAMILY-MIGRATION (2026-12-01)

**Task ID:** `OHB2-PHASE1-DEF010-WP1-TEST-HELPER-AND-CALLBACK-PAYLOAD-FAMILY-MIGRATION`
**Verdict:** `PARTIAL` — **نصف WP-1 الأول مُنفَّذ ومُتحقَّق** (أداة الاختبار `issue_ref`).
**نصفه الثاني (ترحيل 142/168 حمولة) لا يمكن تنفيذه منفردًا**: المعالجات لا تحلّ المراجع
إطلاقًا (`grep -c 'consume_callback_ref\|callback_refs' bot/handlers.py` = **0**)، فأي ترحيل
مبكر يُحوِّل كل اختبار معالج إلى مسار «رمز مجهول» ⇒ فشل. لذلك يجب أن يُنفَّذ الترحيل **مع**
ربط كل عائلة (WP-2…WP-5) — وهو ما يعنيه معيار WP-1 نفسه: «suite green per family».

لا تنفيذ إنتاجي · لا E6 · لا E7 · لا نشر.

---

## 1. الحالة قبل/بعد

| البند | قبل | بعد |
|---|---|---|
| المسار / الفرع | `/workspace/project/OpenHandBot` / `main` | كما هو |
| HEAD / tree / upstream | `1296e153…` / `04f793b7…` / `origin/main` | كما هو |
| staged / modified / untracked / deleted / ignored | 0 / 31 / 38 / 0 / 9 | 0 / 31 / **40** / 0 / 9 |
| `git diff --shortstat` | `2340+/165-` | **كما هو** (لا ملف متتبَّع تغيّر) |
| `.coverage` / `.pytest_cache` | `7fc8c08d…` / `1795966070` | **بلا تغيير** |

## 2. نص WP-1 المعتمد

`docs/design/OHB2-WP06-PART2-CALLBACK-REFS-DESIGN-SPEC.md` §16.4:

> **WP-1** | Test helper `issue_ref(db, scope, cid, tg)` + migrate payloads family by family |
> Tests exercise real DB paths, no mocks | Helper used; suite green per family | WP-0

## 3. الأداة المُنفَّذة (عقدها)

`tests/cb_refs.py` — طبقة دعم اختبار فقط:

```python
DEFAULT_TELEGRAM_ID = 42

def issue_ref(db: Database, scope: str, cid: str, tg: int = DEFAULT_TELEGRAM_ID,
              *, now: float | None = None) -> str:
    return db.issue_callback_ref(cid, tg, scope, now=now)
```

* **تنفيذ حقيقي**: تستدعي `Database.issue_callback_ref` نفسها — لا محاكاة ولا مخزن رموز موازٍ.
* **عزل**: قاعدة SQLite مؤقتة (`tmp_path`) لكل اختبار؛ لا قاعدة إنتاج ولا شبكة.
* **عقد الإنتاج كما هو**: `ValueError` لنطاق مجهول، `CallbackRefCapacityExhausted` عند الامتلاء.
* **Test-only**: لا يستورد `bot/` الملف (اختبار ثابت `test_helper_is_test_only`).

## 4. اختبارات الأداة (`tests/test_cb_refs_helper.py` — 7)

| الاختبار | يثبت |
|---|---|
| `test_issue_ref_returns_real_bound_token` | رمز 12 حرفًا، وربط (مالك، محادثة، نطاق، TTL) |
| `test_issue_ref_token_is_single_use` | استهلاك مرة واحدة ثم `CONSUMED` |
| `test_issue_ref_enforces_scope_and_owner` | `SCOPE`/`OWNER` بلا استهلاك |
| `test_issue_ref_accepts_explicit_owner` | `tg` صريح |
| `test_issue_ref_propagates_capacity_exhaustion` | A4-a: استثناء السعة بلا كتابة |
| `test_issue_ref_rejects_unknown_scope` | `ValueError` بلا كتابة |
| `test_helper_is_test_only` | لا مرجع للأداة داخل `bot/` |

## 5. جرد العائلات وسبب تأجيل الترحيل

**القياس (2026-12-01):**

* `grep -rn "\"\(status\|cost\|copy\|full\|txt\):[a-zA-Z_]" tests/*.py` ⇒ **142 سطرًا مميزًا** في
  **18 ملفًا**.
* مجموع المطابقات لكل بادئة على حِدة = **168** (38 status + 28 cost + 41 copy + 23 full + 38 txt)
  — الفرق لأن السطر الواحد قد يحمل أكثر من بادئة فيُحسب مرتين في المجموع لكل بادئة.
  **تفسير الفرق مع تقرير WP-2 (168): مُطابَق.**

| الملف | الأسطر |
|---|---|
| `tests/test_reply_txt_file_button.py` | 30 |
| `tests/test_stage4_f1_status_cost_operational_ack.py` | 16 |
| `tests/test_stage2_high_ack_blocking_fix.py` | 16 |
| `tests/test_handlers.py` | 14 |
| `tests/test_wp03_handler_outcome_and_send_guards.py` | 11 |
| `tests/test_manual_polling_handler_outcome_coverage.py` | 10 |
| `tests/test_keyboards.py` | 8 |
| `tests/test_sw04_sw05_authz_upstream_and_delivery.py` | 6 |
| `tests/test_plan05_status_cost_failure_visibility.py` | 6 |
| `tests/test_b06_file_routing.py` | 6 |
| `tests/test_sw07_api_handler_failure_propagation.py` | 4 |
| `tests/test_f1_tombstone_enforcement.py` | 4 |
| `tests/test_f03_status_label_end_to_end.py` | 3 |
| `tests/test_reply_txt_file_button.py` وما تبقّى (5 ملفات) | 8 |

**لماذا لا يمكن الترحيل الآن (دليل):**

1. `bot/handlers.py` لا يذكر `callback_refs` ولا `consume_callback_ref` (**0**).
2. مثال: `show_status` (`bot/handlers.py:2043-2050`) يأخذ `q.data.split(":",1)[1]` مباشرةً
   ويُمرِّره إلى `_authorized_conversation_status` — أي رمز 12 حرفًا سيُعامَل كـ`conversation_id`
   مجهول ⇒ رفض ⇒ فشل الاختبار.
3. §3.4 يمنع أي fallback لمعرّف خام ⇒ لا يمكن «تمرير» الاختبارات المرحَّلة قبل ربط المعالج.

⇒ ترحيل كل عائلة يجب أن يقع في **نفس تغيير** ربطها (WP-2…WP-5)، وهذا ما يضمن «suite green per
family». **لم يُرحَّل أي حمولة الآن** (0/142) عن قصد، ولم تُضعَّف أي توكيدات.

## 6. الملفات والبصمات

| المسار | الحالة | SHA-256 |
|---|---|---|
| `tests/cb_refs.py` | **جديد** | `aff213859d8457e387386623dae1e38da1ab0492563384b1ef3dfa4886917286` |
| `tests/test_cb_refs_helper.py` | **جديد** | `093f6d96002b1497834394341892589531435fb3ce4ed80011c1b243ef4af4d4` |

لا تغيير في أي ملف إنتاجي أو اختبار قائم (diff المتتبَّع = 0).

## 7. التحقق (أوامر ونتائج فعلية)

| الأمر | النتيجة |
|---|---|
| `pytest tests/test_cb_refs_helper.py -q -p no:cacheprovider` | **7 passed** (0.65s) |
| `pytest -q --ignore=tests/*miniapp*` (19 ملفًا مستبعدًا) | **4291 passed, 0 failed** (322.28s, exit 0) |
| `pyflakes bot/ automation/ tools/ main.py tests/` | **exit 0** |
| `tools/check_quality_gates.py` | **OK** |
| `git diff --check` | نظيف |
| `.coverage` / `.pytest_cache` | بلا تغيير |
| `grep -rc 'cb_refs' bot/` | **0** (الأداة test-only) |

**لم يُشغَّل:** Mini App/frontend · CI · شبكة/تيليجرام.

## 8. الفجوات وجاهزية WP-2

* **WP-1a (الأداة): DONE.** **WP-1b (ترحيل الحمولات): DEFERRED** — يجب أن يُنفَّذ داخل كل عائلة.
* **WP-2 صار مؤهلًا**: يملك الآن `issue_ref` لبناء `status:{ref}`/`cost:{ref}`/`copy:{ref}`/
  `full:{ref}`/`txt:{ref}` داخل نفس تغيير الربط (5 معالجات + 142 سطر اختبار في 18 ملفًا)، مع
  الالتزام بترتيب §6.2 والتقاط `CallbackRefCapacityExhausted`.
* **لا حاجب تصميمي**: المسألة ترتيب تنفيذ فقط، ومُوثَّقة الآن بأدلة.

## 9. الفصل بين الحالات

تنفيذ محلي ✅ (أداة الاختبار) · تحقق محلي ✅ · `E5` CI ❌ · `E6` مراجعة مستقلة ❌ ·
`E7` قبول مالك ❌ · `E8` نشر ❌ · لا exactly-once.
