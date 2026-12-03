# OHB2-PHASE1-DEF010-WP2D-FULL-REF-ISSUANCE-AND-MIGRATION — تقرير تنفيذ محلي

- **Task ID:** `OHB2-PHASE1-DEF010-WP2D-FULL-REF-ISSUANCE-AND-MIGRATION`
- **Parent Task ID:** `OHB2-PHASE1-DEF010-WP2A-STATUS-REF-ISSUANCE-AND-MIGRATION`
- **التاريخ:** 2026-12-02
- **الحالة:** `DONE` للنطاق المحلي المطلوب. لا commit / push / PR / CI / مراجعة مستقلة / قبول مالك / نشر.

---

## 0. علاقة WP-2A Status بهذا التنفيذ

الشجرة الحالية كانت تحتوي **WP-2A Status مكتملًا** قبل هذه الجلسة: إصدار `status:{ref}`،
استهلاك `_consume_ref`، تمرير `refs=` و`telegram_id=update.effective_user.id`، وتطبيع
`status:*` في refresh. لم تُعَد كتابة WP-2A ولم تُغيَّر دلالاته؛ أُعيد التحقق منه بـ**110
اختبارات Status** (E3) وضمن الحزمة الآمنة الكاملة. سياق المهمة النشط بعد اكتمال WP-2A/B/C
كان **WP-2D Full**، وهو ما يوثّقه هذا التقرير.

## 1. الهدف والنطاق

ترحيل كولباك «عرض كامل» من `full:{conversation_id}` الخام إلى `full:{ref}` أحادي الاستخدام،
مقيّد بالملكية والنطاق، ويُستهلك قبل أي تفويض أو نداء upstream. النطاق **Full فقط**؛ لم يُنفَّذ
`WP-2E TXT` ولم تُغيَّر عائلات Status/Cost/Copy أو TXT أو Watch أو Files.

## 2. Baseline والتحقق من الحالة

| البند | القيمة |
|---|---|
| مسار المستودع | `/workspace/project/OpenHandBot` |
| الفرع | `openhands-workspace-W5myGSFrpne5YO2xFy4vF` |
| HEAD | `222bd46cb0388ec0f3b4cd6997d8314ab6b17c98` |
| Upstream | لا يوجد |
| Staged | 0 |
| Modified | 24 |
| Untracked | 2 (تقريرا WP-2A وWP-2C السابقان، محفوظان) |
| Deleted | 0 |
| Ignored | 11 |
| `git diff --shortstat` | `24 files changed, 1291 insertions(+), 128 deletions(-)` — تراكمي WP-2A/B/C/D |
| `.coverage` | 61,440 بايت — لم يُلمس |
| `coverage.json` | 871,688 بايت — لم يُلمس |
| `.pytest_cache` | mtime `2026-12-02 21:09:16` — لم يُلمس (`-p no:cacheprovider`) |

بعد إضافة ملحق `.agent/PROGRESS.md` صارت الحالة النهائية: untracked=3
(تقريرات WP-2A/WP-2C/WP-2D) و`git diff --shortstat = 24 files, 1303+/128-` تراكميًا.
الزيادة (+12 سطرًا) من ملحق PROGRESS فقط؛ التقرير نفسه untracked ولا يدخل في `shortstat`.
كلها توثيق، وليست كودًا إنتاجيًا أو اختبارات.

كل التشغيلات استخدمت `COVERAGE_FILE=/tmp/wp2d/.coverage` و`-p no:cacheprovider`، فلم تُكتب
تغطية أو كاش داخل المستودع. لم تُلمس ملفات Mini App/frontend ولم تُشغَّل اختباراتها.

### 2.1 إعادة قياس inventory

مرجع المهمة ذكر **40 موضعًا / 14 ملفًا**. القياس الدقيق على `HEAD` باستخدام `git grep 'full:'`
أعطى **31 سطرًا / 13 ملفًا** (3 إنتاجية + 28 اختبارية في 11 ملفًا)، ويشمل:

- false positive واحد: `with pytest.raises(ConfigError) as full` في `tests/test_review_config.py`.
- تأكيدات builder عند `refs=None` وrouting/prefix assertions.
- حالات سلبية مقصودة (missing/raw/wrong-scope).

الفرق عن 40/14 سببه أن رقم المهمة كان inventory أوسع من `full:` (يشمل `"full"` scope و`FULL_REPLY`
ونصوصًا غير تنفيذية). بعد الترحيل أصبح القياس **43 سطرًا / 13 ملفًا** (4 إنتاجية + 39 اختبارية
في 11 ملفًا)، موزعة كالتالي:

| الفئة | العدد | ملاحظة |
|---|---:|---|
| إنتاج | 4 | pattern التسجيل، shape comment، fallback `refs=None`، وإصدار `full:{ref}` |
| helper اختباري | 2 | docstring و`return f"full:{...}"` في `tests/cb_refs.py` |
| markers تُوسَّع وقت التشغيل | 11 | `_payload` / `_cb` / `_run_reply_handler` / F1 expanders |
| حالات سلبية مقصودة | 3 | missing token، raw `full:A` fail-closed، wrong-scope |
| تأكيدات/routing/fingerprint | 23 | builder `refs=None`، issued-ref assertions، `startswith("full:")`، تسجيل pattern، false positive |

**النتيجة:** لا fixture خام `full:<cid>` يصل إلى `full_reply` في أي مسار اختباري عادي. المسارات
السلبية فقط هي التي تُمرّر raw/missing عمدًا لإثبات fail-closed.

## 3. التغييرات

### الإنتاج

| الملف | التغيير |
|---|---|
| `bot/keyboards.py` | `conversation_actions` يصدر `full:{ref}` عبر `refs("full")`، ويحذف زر Full فقط عند `CallbackRefCapacityExhausted`، ويحافظ على fallback الخام عند `refs=None`. لا يتغيّر سلوك Copy/Status/Cost أو ترتيب الأزرار. |
| `bot/handlers.py` | `full_reply` يستهلك `full:` عبر `_consume_ref(update, context, "full")` قبل `_authorized_conversation_status` وقبل `_get_exchange`، ويستخدم `conversation_id` من الصف المُستهلك. `OWNER`/`SCOPE` ⇒ «مش مسموح.» + `_authorization_ignored`؛ `MISSING`/`EXPIRED`/`CONSUMED`/`RACED` ⇒ رسالة المرجع القديم + `mark_explicitly_ignored`. `now=time.time()` محفوظ. كل مواقع العرض تمرّر `refs=` و`telegram_id=update.effective_user.id`. |
| `bot/refresh.py` | `_fingerprint_keyboard` يطبّع `full:*` ضمن العائلات الدوّارة `status/cost/copy/full`، و`_ref_issuer(target)` يصدر Full refs أثناء refresh. |

### الاختبارات

- أُضيف `tests/cb_refs.full_payload(db, cid, tg, now=...)` كحمولة حقيقية عبر `Database.issue_callback_ref`؛ لا كتابة DB وقت الاستيراد.
- رُحّلت fixtures Full في: `test_stage2_high_ack_blocking_fix.py`، `test_wp03_handler_outcome_and_send_guards.py`، `test_f1_tombstone_enforcement.py`، `test_sw07_api_handler_failure_propagation.py`، `test_b06_file_routing.py`، `test_reply_txt_file_button.py`، `test_handlers.py`.
- أُضيفت تغطية: إصدار Full ref في keyboard، حد 64 بايت، ربط الملكية الحقيقية، حذف زر Full فقط عند نفاد السعة، عدم ترك صف فارغ عند نفاد Full+Copy، missing، raw fail-closed، replay/single-use، RACED عبر SQLite trigger، owner mismatch، scope mismatch، expired، إصدار refresh، وتطبيع fingerprint.
- حُدِّثت تأكيدات `open` القديمة من `full:A` إلى `startswith("full:")` وفحص الصف المُصدَر (`telegram_id`، `conversation_id`، `action_scope`).

## 4. معايير القبول

| المعيار | الحالة | الدليل |
|---|---|---|
| إصدار Full ref عبر `refs("full")` وحذف الزر عند نفاد السعة فقط | مُتحقَّق | `tests/test_keyboards.py::test_conversation_actions_full_uses_issued_ref_only` و`...omits_only_full...` و`...full_and_copy_capacity...` |
| استهلاك Full قبل التفويض/upstream، مع lifecycle وauthorization الصحيحين | مُتحقَّق | 8 اختبارات `test_full_*` في `tests/test_handlers.py`؛ `conv_calls == 0` و`exchange_calls == 0` لكل رفض |
| الملكية الفعلية `update.effective_user.id` وليست `tg=42` أو `update_id` | مُتحقَّق | `test_open_long_reply_offers_full_button` يفحص `telegram_id == 1`؛ `test_refresh_issues_full_ref_for_cut_reply` يفحص صف الـref |
| تطبيع `full:*` في refresh fingerprint | مُتحقَّق | `test_view_fingerprint_ignores_rotating_full_refs` و`test_refresh_issues_full_ref_for_cut_reply` |
| ترحيل كل fixtures Full التنفيذية | مُتحقَّق | inventory أعلاه؛ لا raw fixture يصل إلى `full_reply` |
| الحفاظ على Status/Cost/Copy/TXT والسلوك القائم | مُتحقَّق | الحزمة الآمنة كاملة 4336 passed؛ اختبارات keyboard/handlers/refresh القائمة |
| التحقق الكامل والبوابات | مُتحقَّق | الأوامر والنتائج في §5 |

## 5. التحقق والأدلة

| الأمر | النتيجة الفعلية | فئة الدليل |
|---|---|---|
| `pytest -q tests/test_keyboards.py tests/test_cb_refs_helper.py tests/test_automatic_conversation_refresh.py tests/test_handlers.py` | **186 passed** (14.29s) | E3 |
| `pytest -q tests/test_stage2_high_ack_blocking_fix.py tests/test_wp03_handler_outcome_and_send_guards.py tests/test_f1_tombstone_enforcement.py` | **185 passed** (17.47s) | E3 |
| `pytest -q tests/test_sw07_api_handler_failure_propagation.py tests/test_b06_file_routing.py tests/test_reply_txt_file_button.py` | **89 passed** (7.47s) | E3 |
| `pytest -q tests/test_handlers.py` بعد إضافة فحص الملكية | **118 passed** (12.04s) | E3 |
| `pytest -q tests/test_handlers.py -k full` | **10 passed, 108 deselected** | E3 |
| `pytest -q tests/test_keyboards.py -k 'full or capacity'` | **9 passed, 27 deselected** | E3 |
| WP-2A Status regression suites: `test_f03_status_label_end_to_end.py`, `test_f02_f03_f05_f06_remediation.py`, `test_features_hidden.py`, `test_plan05_status_cost_failure_visibility.py`, `test_stage4_f1_status_cost_operational_ack.py` | **110 passed** (6.46s) | E3 |
| الحزمة الآمنة غير Mini App: 20 `--ignore` | **4336 passed, 0 failed, 0 skipped, 0 warnings** (336.50s) | E4 |
| `pytest --collect-only` على نفس الاختيار | **4336 tests collected** (1.25s) | E3/E4 |
| `--cov=bot --cov=main` (خارج المستودع) | **14169 / 16529 = 85.7221%** — معلوماتية فقط، **NOT COMPARABLE** | E4 (تغطية) |
| `python -m pyflakes bot/ automation/ tools/ main.py tests/` | exit **0** | E1 |
| `git diff --check` | exit **0** | E1 |
| `python tools/check_quality_gates.py` | **G1–G7 PASS** · `quality gates: OK` | E1 |
| `node --test tests/frontend/*.test.js` | **272 pass, 0 fail** | E3 |
| `python -m bandit -r bot/ automation/ tools/ main.py -lll -s B613` | **High: 0** | E1 |
| `python -m pip_audit -r requirements-dev.txt` | **No known vulnerabilities found** | E1 |

### حدود التغطية

تغطية الحزمة الآمنة ليست ratchet: اختبارات Mini App/frontend مستثناة (وهي المصدر الأساسي لتغطية
`bot/web/*`)، والشجرة تغيّرت عن baseline. لذلك لا يُدَّعى PASS ولا FAIL؛ الـratchet يُقاس في CI
على SHA منشور مع الحزمة الكاملة.

## 6. غير المُتحقَّق / غير المنفَّذ

- **لا commit / push / PR / CI** — لم يُطلب، وكل العمل محلي.
- **Python 3.11:** غير متاح في البيئة (UNVERIFIED). التشغيل على Python **3.13.15** فقط.
- **E5 CI:** غير متاح.
- **E6 مراجعة مستقلة:** `INDEPENDENT_REVIEW_BLOCKED` — لا هوية منفصلة؛ إعادة قراءة الذات ليست مراجعة مستقلة.
- **E7 قبول مالك:** لم يُطلب.
- **E8 نشر:** لم يُطلب.
- **لا نداء Telegram/OpenHands حقيقي** ولا smoke test حي.
- **`WP-2E TXT`** لم يبدأ ولم يُعدَّل.

## 7. الافتراضات والقرارات

1. عند نفاد سعة Full، يُحذف زر Full فقط ويبقى Copy/TXT/Status/Cost؛ لا صف فارغ.
2. fallback الخام `full:{conversation_id}` يبقى فقط عندما `refs=None` (builder/اختبارات قديمة)، وليس في أي مسار إنتاج.
3. markers الاختبارية `"full:c1"` / `"full:A"` تُوسَّع إلى refs حقيقية وقت التشغيل عبر expanders، وليس وقت الاستيراد، لتجنّب كتابة DB عند collection.
4. الحالات السلبية المقصودة (missing/raw/wrong-scope) تُبقي النص الخام عمدًا لإثبات fail-closed.
5. لا تبعيات جديدة؛ استُخدم `CallbackRefCapacityExhausted` و`callback_refs` القائمين.

## 8. الفرع والـcommits

- الفرع: `openhands-workspace-W5myGSFrpne5YO2xFy4vF`
- HEAD: `222bd46cb0388ec0f3b4cd6997d8314ab6b17c98` (بلا تغيير)
- **لا commits جديدة.**
- كل التغييرات غير مُودَعة (unstaged/untracked) داخل الشجرة الحالية.

## 9. الخطوة التالية المقترحة

مراجعة مستقلة Phase 2 على SHA مثبّت، أو تفويض منفصل لبدء `WP-2E TXT`. لا يُنشر شيء قبل
تفويض commit/push/CI صريح.
