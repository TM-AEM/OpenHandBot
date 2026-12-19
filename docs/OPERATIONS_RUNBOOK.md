# دليل تشغيل OpenHandBot (Operations Runbook)

مرجع تشغيلي للمالك/المشغّل: إزاي تثبّت البوت وتشغّله، تفهم قاعدة البيانات وصندوق
الصادر، تتعافى من الأعطال، وتتحقق من الصحة. كل أمر ومتغيّر هنا مستخرَج من المستودع
نفسه (`bot/config.py`، `.env.example`، `bot/db.py`، `bot/app.py`، `bot/outbox.py`،
`bot/notifier.py`، `docs/REGRESSION_GATE.md`، `.github/workflows/ci.yml`).

> نطاق الدليل: التشغيل والصيانة والاسترجاع فقط. تفاصيل الـ API في `docs/API_NOTES.md`،
> والخطة الأصلية في `docs/PLAN.md`، وحالة استضافة Enzonic وضوابط السلامة في `docs/DEPLOY_ENZONIC.md`
> (التأهيل `BLOCKED` ومؤجَّل؛ و`docs/DEPLOY_KATABUMP.md` محفوظ كمرجع تاريخي لمزوّد سابق).

---

## 1) المتطلبات

- **بايثون:** النسخ المدعومة والمختبَرة هي **3.11** و**3.13** (مصفوفة CI في
  `.github/workflows/ci.yml`). التشغيل الحالي على 3.13.
- **الاعتماديات:** كلها في `requirements.txt` (وقت التشغيل) و`requirements-dev.txt`
  (تطوير/اختبار). مفيش خدمات خارجية مطلوبة للاختبارات (بتشتغل على SQLite مؤقت/ذاكرة).
- **وصول الشبكة:** البوت بيعمل long polling على تيليجرام وطلبات HTTPS لـ OpenHands.
  مفيش منفذ وارد مطلوب.
- **بيانات الاعتماد:** توكن بوت تيليجرام + مفتاح OpenHands + معرّفك الرقمي (مستخدم
  واحد بس). كلها متغيّرات بيئة، ممنوع تتحط في الكود أو المستودع.

## 2) التثبيت

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt   # (أو requirements.txt للتشغيل فقط)
cp .env.example .env                  # واملأ القيم
```

قبل أي تشغيل حقيقي، شغّل بوابة الانحدار مرة عشان تتأكد إن البيئة سليمة:

```bash
python -m pyflakes bot/ automation/ tools/ main.py tests/
python -m pytest -q
```

## 3) متغيّرات البيئة

المصدر: `bot/config.py::load_config` و`.env.example`. البوت بيقرأ `.env` عبر
`python-dotenv` (لو الملف موجود)، وأي متغيّر موجود في البيئة بيفضل.

| المتغيّر | مطلوب؟ | الافتراضي | التحقّق |
| --- | --- | --- | --- |
| `TELEGRAM_BOT_TOKEN` | نعم | — | لازم يطابق `^\d{3,}:[A-Za-z0-9_-]{8,}$` (زي `123456:ABC…`) |
| `OPENHANDS_API_KEY` | نعم | — | طوله ≥ 8، ومفيش مسافات/محارف تحكّم |
| `ALLOWED_TELEGRAM_ID` | نعم | — | رقم صحيح موجب **واحد بس** (أكتر من ID مختلف ⇒ رفض) |
| `OPENHANDS_BASE_URL` | لا | `https://app.all-hands.dev` | لازم يبدأ بـ `http://` أو `https://` |
| `LOG_LEVEL` | لا | `INFO` | واحد من `DEBUG, INFO, WARNING, ERROR, CRITICAL` |
| `NOTIFIER_INTERVAL` | لا | `25` | رقم صحيح بين **5** و**3600** ثانية |
| `DB_PATH` | لا | `bot_state.sqlite3` | مسار ملف SQLite (انظر §4) |
| `ATTACHMENT_DOCUMENT_INTAKE_ENABLED` | لا | `0` | `1`/`0` (مفتاح تخزين المستندات؛ `1` تفعيل صريح لمسار التخزين المحلي — راجع `OD-03`) |
| `ATTACHMENT_REMOTE_DELIVERY_ENABLED` | لا | `0` | `1`/`0` (مفتاح رفع المرفقات إلى Agent Server؛ `1` تفعيل صريح بعد قبول المالك للمخاطرة — راجع `openhandbot-file-sending-spec.md`) |
| `AGENT_SERVER_HOST_ALLOWLIST` | **نعم عند تفعيل الرفع البعيد** | فارغ | قائمة مضيفين مفصولة بفواصل: مطابقة تامة، أو لاحقة تبدأ بنقطة للمضيفات الفرعية فقط (`.example.com`). اتركه فارغًا مع تعطيل الرفع البعيد. لا توجد لاحقة رسمية مفترضة |

ملاحظات:

- القيم بتتظبّط تلقائيًا: المسافات وعلامات التنصيص المحيطة بتتشال (`_clean`).
- رسائل أخطاء الإعداد بتذكر **اسم** المتغيّر بس، مش قيمته (احتمال يكون سر).
- `Config` عنده `__repr__` آمن: حتى لو اتسجّل بالغلط، ما بيطبعش التوكن/المفتاح.
- `NOTIFIER_INTERVAL` يقل عن 5 أو يزيد عن 3600 ⇒ `ConfigError` والبوت ما يبدأش.

**قائمة مضيفي Agent Server (`AGENT_SERVER_HOST_ALLOWLIST`):**

- **لا توجد لاحقة رسمية مفترضة** (مثل `all-hands.dev`). حدّد المضيف الفعلي أو لاحقة
  ضيقة يملكها المالك. `example.com` = مطابقة تامة فقط، و`.example.com` = مضيفات فرعية
  فقط (`a.example.com`) ولا يطابق `example.com` ولا `evil-example.com`.
- اللواحق العامة المعروفة مثل `.co.uk` و`.github.io` مرفوضة كمدخلات allowlist؛ استخدم
  مضيفًا تامًّا أو لاحقة خاصة ضيقة. لا يُوسّع الكود مجموعة المضيفين الموثوقة تلقائيًّا.
- **IPv6 literals مرفوضة** في URL وallowlist؛ استخدم DNS hostname. إجابات DNS من نوع
  IPv6 العام مدعومة، لكن عنوانًا مكتوبًا بين `[]` يُرفض برسالة واضحة بدل URL مشوّه.
- المفتاح مطلوب عند `ATTACHMENT_REMOTE_DELIVERY_ENABLED=1`؛ غيابه أو وجود مدخل غير صالح
  ⇒ `ConfigError` والبوت ما يبدأش. مع الرفع البعيد معطّلًا يمكن تركه فارغًا.
- كل عنوان DNS يجب أن يكون **عامًّا**؛ أي إجابة خاصة/محلية/محجوزة، أو فشل DNS، أو تغيّر
  الإجابة بين الاكتشاف والرفع ⇒ رفض مغلق. عناوين multicast والمحجوزة وNAT64 local-use
  مرفوضة؛ بادئة NAT64 well-known تُقبل فقط إذا كان IPv4 المضمّن عامًّا.
  - **IP pinning في transport الرفع:** بعد التحقق، يُبنى `PinnedAsyncHTTPTransport` بعناوين
    IP نفسها. الـbackend المخصص (`_PinnedAsyncNetworkBackend`) يتصل بهذه العناوين فقط،
    ويرفض أي `host` لا يطابق اسم المضيف المتوقع، ولا يجري أي DNS lookup. اسم المضيف الأصلي
    يبقى هوية TLS (`server_hostname`) وHTTP `Host`، وTLS certificate verification يظل
    مفعّلًا؛ الاتصال TCP لا يستخدم اسم المضيف. إذا تغيّرت إجابة DNS بعد إعادة الفحص،
    فالاتصال يظل على العنوان المثبّت؛ وإذا تغيّرت إجابة الفحص نفسه ⇒ رفض مغلق.
  - تعدد العناوين: تُجرّب العناوين المتحقّق منها بالتتابع ضمن مهلة الاتصال، وأي فشل في
    كلها يفشل مغلقًا؛ لا يوجد fallback إلى عنوان غير متحقّق. كل عملية رفع تبني transport
    جديدًا (لا reuse عبر سياقات تحقق مختلفة)، و`httpcore` retries=0.
  - **توافق المكتبة:** هذا يعتمد على `httpx==0.28.1` و`httpcore==1.0.9`؛ `PinnedAsyncHTTPTransport`
    يستبدل `_pool` الخاص بـHTTPX لأن `AsyncHTTPTransport` لا يعرّض `network_backend`.
    أي ترقية لـhttpx/httpcore تتطلب إعادة تشغيل اختبارات pinning. الاختبارات تستخدم
    backend تسجيل محلي، وتتحقق من العنوان الفعلي، SNI، سياق TLS، و`Host`.
- إعادة التوجيه مرفوضة (حتى نفس الأصل)، ولا يُرسل هيدر `Authorization`؛ فقط
  `X-Session-API-Key` إلى الوجهة المكتشفة. مفتاح الجلسة لا يُسجَّل ولا يُعاد في رسائل
  الخطأ. TLS verification مفعّل صراحةً، و`trust_env=False` يمنع proxy البيئة.
- ملفات الـ staging تُقرأ بتحقّق حجم + SHA-256 مخزّن عند القبول؛ استبدال ملف بنفس الحجم
  يُرفض. البصمة تُحسب من نفس file descriptor المستخدم في الكتابة، والقراءة ترفض symlink.
  الصفوف القديمة بلا بصمة تفشل مغلقًا عند محاولة الرفع البعيد (أعد رفع الملف).
- الرفع **ليس exactly-once**: فشل جزئي قد يترك ملفات بعيدة يتيمة، وإعادة المحاولة تعيد
  رفع الملفات كلها إلى نفس المسارات (استبدال idempotent). لا يوجد remote delete/cleanup
  API موثّق، لذلك الملفات اليتيمة تبقى مسؤولية تشغيلية. إذا غاب مفتاح الجلسة في قراءة
  لاحقة يفشل الطلب ولا يُعاد تلقائيًّا؛ أعد إرسال المرفقات بعد إصلاح بيانات المحادثة.

## 4) قاعدة البيانات

- **النوع:** ملف SQLite واحد. **الافتراضي** `bot_state.sqlite3` في مجلد العمل الحالي
  (`bot/config.py`: `db_path`). المسار النسبي بيتفسّر بالنسبة لمجلد التشغيل الحالي —
  لو شغّلت من مكان مختلف، الملف هيتعمل هناك. استخدم مسارًا مطلقًا لو محتاج موقع ثابت.
- **مستثنى من Git:** `.gitignore` فيه `*.sqlite3`، فالملف عمره ما يتدفع للمستودع.
- **الإعداد وقت الإنشاء (`bot/db.py::Database.__init__`):**
  - `PRAGMA journal_mode=WAL` — يسمح بالقراءة أثناء الكتابة (الـ handlers والمراقب
    بيكتبوا في وقت واحد).
  - `PRAGMA busy_timeout=5000` — بدل ما يرمي `database is locked`، بيستنى لحد 5 ثواني.
  - `CREATE TABLE IF NOT EXISTS` للجداول (المصدر: `bot/db.py::_init_schema`؛ **33** جدول):
    `watched`, `user_state`, `conversation_views`, `outbox`, `creation_jobs`, `completion_pending`,
    `settings`, `notification_state`, `notifier_pending`, `notifier_retry_not_before`,
    `notification_inbox`, `agent_response_display`, `deleted_conversations`, `processed_updates`,
    `update_failures`, `update_resolutions`, `update_processing_claims`,
    `polling_owner_lease`, `polling_lifecycle_resets`, `polling_lifecycle_diagnostics`,
    `attachment_batches`, `attachment_items`,
    `attachment_message_identity`,
    `auto_review_provider_snapshots`, `auto_reviews`, `auto_review_memberships`,
    `auto_review_pending_memberships`, `auto_review_stages`, `auto_review_evidence`,
    `auto_review_leases`, `auto_review_reports`, `auto_review_owner_acceptance`,
    `callback_refs`
    (+ فهارس `idx_outbox_status`, `idx_creation_jobs_status`,
    `idx_conversation_views_active_message`, `idx_conversation_views_due`).
    اختبار تكافؤ (`NEW-DEF-08`) بيقارن العدد ده مع `bot/db.py` تلقائيًا.
    **جدول جلسات الويب القديم مابقاش جزء من الـ schema**: مفيش إنشاء
    ولا قراءة/كتابة ليه في الكود. قواعد المشغّلين القدامى ممكن يكون فيها الجدول **خامل** —
    مفيش `DROP TABLE` ولا ترحيل هدّام، والبيانات القديمة مااتلمستش.
  - **`callback_refs` (OHB2-DEF-010 / O-5):** رموز `callback_data` قصيرة العمر — 12 حرفًا
    (72 بت) بدل `conversation_id` الخام (سقف تيليجرام 64 بايت)، TTL 30 دقيقة، بحد أقصى
    5,000 صف، وتنظيف محدود (200/دفعة) عند الإقلاع وعند الإدراج. كل رمز مربوط بالمالك
    والمحادثة والنطاق، ومُستهلك **مرّة واحدة** (ذرّي). الضمان: **أثر واحد على الأكثر لكل
    رمز** — مش تسليم مرّة واحدة من تيليجرام، ومش ذرّية بين SQLite وتيليجرام.
  - **جدول التحديث التلقائي:** `conversation_views` بيحفظ **رسالة العرض الواحدة**
    (`view_id`, `target_token`, `telegram_id`, `chat_id`, `message_id`)، وبصمة المحتوى،
    و`generation`، و`lease_token`/`lease_until`، وموعد الفحص التالي، وحالة `active`،
    و`superseded`. فيه **هدف نشط واحد كحد أقصى لكل `(chat_id, message_id)`** (partial
    unique index)، بينما نفس الشات على رسائل مختلفة يفضل له أهداف مستقلة. أي شاشة/إجراء
    تاني يعيد استخدام الرسالة بيلغي الهدف (`superseded=1` + generation bump) **قبل**
    عرض الشاشة الجديدة. كل تعديل لرسالة محفوظة بيمر عبر `MessageEditCoordinator`
    (`bot/message_edit.py`) بمفتاح `(chat_id, message_id)`: الـ refresh بياخد حق التعديل
    ويعيد فحص الـ target/lease/generation تحته قبل نداء تيليجرام، وكل handler بيعيد استخدام
    الرسالة بياخد نفس الحق حوالين الإلغاء والتعديل. لو الإلغاء فشل بخطأ دائم/بعد إعادة
    محاولة BUSY/LOCKED محدودة، العرض الجديد **مايتمش** (fail closed). مفيش معاملة SQLite
    مفتوحة أثناء انتظار تيليجرام، والمفاتيح المختلفة بتتعدل بالتوازي. الـ 3 ثوانٍ هي
      الفاصل الطبيعي، والـ worker واحد بياخد صفًا واحدًا في المرة (توازي فعلي = 1)؛
      ونفس الفاصل يطبّق على آخر رسالة قائمة شاتات عبر `ConversationListStatusWorker`
      (الحالة فقط، بلا إعادة اكتشاف القائمة)؛

    `REFRESH_MAX_CONCURRENT` وصف للـ worker الفردي مش حارس متعدد العمليات. أي caller
    مباشر قديم لـ `ConversationRefreshService.refresh` بياخد lease ذري على نفس الصف
    (`claim_conversation_view`)، فمفيش كتابة schedule/cache من مسار unleased. العرض
    المقسّم على أكثر من رسالة **مابيتسجّلش** كهدف تحديث (fail closed + سجل تشخيصي)، ولو
    عرض هدف واحد كبر بعد كده لحد تجاوز تيليجرام بيتوقف التحديث ويتعلّم `superseded`
    بدل إعادة محاولة مستحيلة. ملف report في fallback مابيبقاش target. ده **جدول جدولة
    فقط** — ملكية الشات وحالته لسه من OpenHands والتفويض الموجود، ومفيش تغيير في
    `last_accessed` أو المتابعات. `idle` و`paused` مش حالات نهائية حسب سياسة الانتظار
    المعتمدة (نفس `OHB2-OPENHANDS-WAIT-UNTIL-TERMINAL-STATUS-IMPLEMENTATION-REPORT-20261127`)،
    فالعرض بيفضل يتفحص؛ مفيش دلالة provider جديدة مخترعة. الترحيل القديم بيتم في معاملة
    SQLite واحدة، وعند تعارض نفس الرسالة بيفضل الأحدث بـ `updated_at` ثم `view_id`.
    الصفوف غير النشطة الأقدم من 30 يومًا بتتقلم **عند الإقلاع فقط** (سياسة bounded
    بال restart؛ مفيش scheduler جديد)؛ الحذف المؤكد بيشيل صفوف الشات في نفس معاملة الحذف.
  - **جداول المراجعة القديمة (R2–R6):** `auto_review_provider_snapshots`, `auto_reviews`,
    `auto_review_memberships`, `auto_review_pending_memberships`, `auto_review_stages`,
    `auto_review_evidence`, `auto_review_leases`, `auto_review_reports`, و
    `auto_review_owner_acceptance` باقية في المخطط كبيانات legacy فقط. **مفيش كود إنتاجي
    يقرأ بياناتها أو يكتبها بعد تقاعد المراجعة** (عدا ترحيل المخطط الإضافي)، وممنوع `DROP TABLE` أو `DELETE` منها أو من
    `watched`/`deleted_conversations` بدون قرار مالك منفصل ونسخة احتياطية.

- **الترحيلات (`_migrate`):** ليست كلها إضافية. فيه نوعان:
  - **ترحيلات إضافية:** `ALTER TABLE … ADD COLUMN` لأعمدة جديدة، و`CREATE TABLE
    IF NOT EXISTS` للجداول الجديدة. الأعمدة المُدارة:
    `watched.chat_id`, `user_state.awaiting_at`, `user_state.awaiting_title`,
    `watched.submitted_at`, `watched.added_at`, `watched.retry_count`, `outbox.attempts`,
    `auto_reviews.chat_id/scope_policy/lifecycle_state/worker_state/delivery_state/attempts/
    max_attempts/next_attempt_at/delivery_outbox_id/membership_count/implementation_report/
    delivery_text`, و`outbox.review_id/review_delivery_key/review_kind/review_version/
    review_report_id`. دي بتضيف أعضاء/جداول من غير حذف صفوف.
  - **إعادة بناء `conversation_views` القديمة:** لو الجدول القديم مش فيه `view_id`،
    `bot/db.py::_migrate` مش بيضيف عمود؛ بيعمل **rebuild** للجدول كله:
    يبدأ `BEGIN IMMEDIATE`، يشيل الفهارس القديمة، يعيد تسمية الجدول إلى
    `conversation_views_legacy`، ينشئ `conversation_views` بالـ schema الجديدة، وينسخ
    **كل** الصفوف القديمة (`INSERT … SELECT`) مع `view_id` جديد و`target_token` عشوائي،
    و`lease_token=NULL`، ونسخ `lease_until` لو كان موجودًا. بعد النسخ، أي صف ليس الأحدث
    لنفس `(chat_id, message_id)` بيتعلّم `active=0, superseded=1, next_check_at=NULL`
    (الأحدث بـ `updated_at` ثم `view_id`)؛ الصفوف القديمة **لا تُحذف** في هذه الخطوة،
    لكنها تبقى inactive/superseded. بعد ذلك يتم `DROP TABLE conversation_views_legacy`
    بعد نجاح النسخ. العملية كلها داخل معاملة واحدة: أي exception ⇒ `rollback`، ونجاح
    كل الخطوات ⇒ `commit`. لو العملية انقطعت قبل الـ commit، SQLite بترجع للجدول القديم؛
    لو اكتمل الـ commit فالجدول الجديد هو المصدر. **مفيش ادعاء بأن crash بعد commit
    يحتفظ بالجدول القديم**: الـ commit هو حدّ الانتقال. الصفوف inactive الأقدم من 30 يومًا
    ممكن تتقلّم لاحقًا عند الإقلاع فقط حسب retention، وده ليس جزءًا من الترحيل.
  - **التحقق:** الاختبارات `test_old_conversation_view_schema_is_migrated`،
    `test_migration_keeps_newest_updated_at_not_insertion_order`، و
    `test_deletion_removes_view_rows_and_retention_prunes_only_inactive` تغطي نسخ
    الصفوف، اختيار الأحدث، وعدم تقليم target النشط. قبل أي تشغيل إنتاجي على قاعدة قديمة،
    خُد نسخة احتياطية من ملف SQLite (أو استخدم `VACUUM INTO` على نسخة منفصلة) وافحص
    `PRAGMA table_info(conversation_views)` بعد الإقلاع.
- **الصيانة عند بدء التشغيل (`run_startup_maintenance`):** فحص سريع (`PRAGMA
  quick_check`) ثم `PRAGMA optimize` + `PRAGMA incremental_vacuum` (لو `auto_vacuum`
  مفعّل) + `wal_checkpoint(TRUNCATE)`. فشل `incremental_vacuum` وحده
  (`sqlite3.OperationalError` لما `auto_vacuum` مش مفعّل) بيتجاهَل بهدوء جوه `optimize()`
  — **مش** فشل صيانة. أي `sqlite3.DatabaseError` من `quick_check` **مايتبلعش**:
  بيتسجّل `ERROR`، والنتيجة `False`، والبوت مايبدأش (مفيش إصلاح تلقائي).
  - لو القاعدة سليمة: البوت يكمل.
  - لو الفحص فشل: **البوت مابيبدأش** — `main.py` يخرج بكود غير صفري (1) قبل أي polling، ومفيش
    workers ولا ادّعاء جاهزية. **مفيش إصلاح/حذف تلقائي** — راجع القاعدة يدويًا. (لو الفشل حصل
    جوه `_post_init` بعد الإقلاع، بيتسجّل `startup_failed` وبيتمنع التشغيل برضه.)
  - لو الصيانة نفسها فشلت (مش حرجة): بيسجّل `WARNING` ويكمل.
- **الإغلاق النظيف (`app._post_shutdown`):** بالترتيب — يوقف `outbox_worker` و
  `creation_worker` و`completion_worker` و`refresh_worker` و`notifier`،
  يلغي مهام التنظيف (`cancel_cleanup_tasks`)، يقفل عميل httpx (`client.aclose`)،
  يعمل `db.checkpoint()` (`wal_checkpoint(TRUNCATE)`) تاني، وبعدين `db.close()`.
  لو الـ checkpoint فشل، بيسجّل `WARNING` ويكمل الإغلاق.
- **نسخ/استرجاع (مهم):** لأن WAL مفعّل، وقت التشغيل في ملفات `-wal` و`-shm` جنب الملف
  الرئيسي. انسخ **التلاتة مع بعض** وقت توقف البوت (أو بعد checkpoint) عشان تاخد نسخة
  متّسقة. ما تنسخش الملف الرئيسي لوحده وقت التشغيل — ممكن تاخد نسخة ناقصة.

### أوامر فحص يدوية (قراءة فقط، آمنة)

```bash
sqlite3 bot_state.sqlite3 "PRAGMA quick_check;"            # سليم لو رجّع ok
sqlite3 bot_state.sqlite3 "PRAGMA integrity_check;"        # فحص كامل
sqlite3 bot_state.sqlite3 "PRAGMA wal_checkpoint(TRUNCATE);"  # أرجّع الـ WAL للقاعدة
sqlite3 bot_state.sqlite3 "SELECT status, COUNT(*) FROM outbox GROUP BY status;"
sqlite3 bot_state.sqlite3 "SELECT id, status, attempts, updated_at FROM outbox WHERE status IN ('pending','claimed','sending');"
sqlite3 bot_state.sqlite3 "SELECT conversation_id, retry_count FROM watched;"
```

> `sqlite3` أداة سطر أوامر منفصلة (مش جزء من بايثون). لو مش مثبّتة عندك، تقدر تعمل نفس
> الفحوص من غيرها عبر `/outbox` داخل تيليجرام (انظر §8) — ما تفتحش الملف ببايثون بأداة
> مكتوبة بسرعة على قاعدة شغّالة.

## 5) دورة حياة التشغيل

```bash
python main.py
```

- **البدء (`app.post_init`):** 1) صيانة القاعدة (§4) → 2) **تعافي الصندوق**
  (`outbox_recover`, `creation_recover`) قبل أي معالجة → 2.1) **تعافي/تسوية الإكمال
  المحلي** (`completion_recover`: صفوف `sent`/`done` قديمة من غير intent تُرجَع للتكامل
  المحلي بتحفّظ، بدون أي POST خارجي) → 3) بدء **worker واحد مالك** لصندوق البرومتات،
  و**worker واحد مالك** لطلبات الشات الجديد، و**worker واحد مالك** للإكمال المحلي،
  و**المراقب**، و**المُبلّغ**. فيه حرس يمنع إنشاء worker مكرّر لو `post_init` اتنادت تاني.
- **الاستقبال:** حلقة استطلاع **مخصّصة** (`bot/polling.py::TelegramPoller`؛ التطبيق مبني
  بـ `updater(None)` ⇒ مفيش Updater) بتعمل `deleteWebhook(drop_pending_updates=False)`
  عند الإقلاع ثم `getUpdates` بنفسها. **`concurrent_updates(False)`** إعداد على `Application`
  (`bot/app.py`) يفرض `max_concurrent_updates == 1` ⇒ معالجة تحديثات `update_queue` **تسلسليًّا**
  على مستوى `Application`. الحلقة المخصّصة كذلك بتوزّع التحديثات **تسلسليًّا** (تحطّ التحديث
  في الطابور وتستنّى `update_queue.join()` قبل اللي بعده — `bot/polling.py::dispatch_and_wait`)
  ⇒ تحديث بطيء/غير محسوم **بيأخّر** اللي بعده في الدفعة. الإعداد ده **مش** ضمان إضافي للإقرار
  أو exactly-once؛ الحكم على الإقرار **من البادئة المؤهّلة/النتيجة الدائمة** مش من الإعداد ده.
  **مفيش** `run_polling` بتاع PTB ومفيش poller تاني.
- **الحالة المستقرة:** الـ workers بيعالجوا من الطوابير؛ المراقب بيسأل كل
  `NOTIFIER_INTERVAL` ثانية في دورة استطلاع واحدة لكل المحادثات.
- **الإغلاق:** `Ctrl+C` (SIGINT) أو SIGTERM ⇒ `post_shutdown` بيوقف كل حاجة بأمان
  (أي إرسال كان شغّال بيتعلّم حالة آمنة — انظر §7).
- **إعادة التشغيل:** آمنة. التعافي في `post_init` بيحوّل الحالات المتروكة لقيم آمنة
  قبل ما أي worker يشتغل، فمفيش ازدواج إرسال ولا إنشاء مكرّر.
- **مفيش سطح HTTP:** البوت مابيفتحش منفذًا ولا خادم ويب. الحالة بتُراقَب من **اللوج**
  (`bootstrap status: ...`، سطر
  INFO عند الإقلاع، بلا أسرار) ومن أوامر تيليجرام (`/outbox`، `/outbox_status`،
  `/updates_status`) ومن استعلامات SQLite المباشرة (§8، §9).

## 6) بوابة الانحدار والتحقّق

المصدر: `docs/REGRESSION_GATE.md` و`.github/workflows/ci.yml`.

```bash
pip install -r requirements-dev.txt
python -m pyflakes bot/ automation/ tools/ main.py tests/  # لازم يخرج من غير أي تحذير
python -m pip_audit -r requirements-dev.txt                # SCA: لازم «No known vulnerabilities found»
python -m bandit -r bot/ automation/ tools/ main.py -lll -s B613  # SAST: مفيش نتائج عالية الخطورة
python -m pytest -q                                        # كل الاختبارات لازم تعدّي
```

- نفس الخطوات بتشتغل تلقائيًا في GitHub Actions:
  - `.github/workflows/ci.yml` — `push`/`pull_request` على `main` فقط، على
    **Python 3.11 و3.13** (وظيفتان: «Tests & lint» + «Frontend scaffold (build & typecheck)»).
  - `.github/workflows/verify.yml` — `push` على `agent/**` و`openhands-workspace-*`،
    ويدويًا عبر `workflow_dispatch` بمدخل `head_sha` (SHA كامل 40 حرفًا)؛ نفس فحوص
    Python + بناء/فحص أنواع الـ scaffold، مع وظيفة `validate` تتحقق من الـ SHA المطلوب
    والمُستخرَج.
- **مهلة لكل اختبار مفعّلة:** `pytest-timeout==2.4.0` في `requirements-dev.txt`،
  و`pytest.ini` فيه `timeout = 60` و`timeout_method = thread`؛ أي hang بيتقفل عند 60
  ثانية. سياسة التحذيرات `error`: أي تحذير جديد يفشل الحزمة، والاستثناءات محصورة بنص
  الرسالة وفئة محدّدة (تفاصيل في `docs/REGRESSION_GATE.md` و
  `docs/quality/QUALITY-WORKFLOW.md` §11.2).
- `pyflakes` بقى يغطّي `automation/` كمان (فحص ثابت AST، مش استيراد/تنفيذ ⇒ مفيش تشغيل
  لأتمتة/autopush). `pip-audit` و`bandit` اتضافوا في OHB2-PHASE1E، و`bandit` كمان بقى
  يغطّي `automation/` (AUD-07) — نفس سياسة الفشل عند أي نتيجة عالية الخطورة.
- استثناء `B613` في bandit **مقصود**: علامات bidi (RTL) في التعليقات العربية، مش trojan-source.
- تشغيلات سريعة مركّزة (اختيارية):

```bash
python -m pytest -q tests/test_outbox.py tests/test_grouping.py   # الصندوق والتجميع
python -m pytest -q tests/test_config.py                          # الإعدادات
python -m pytest -q tests/test_db_maintenance.py                  # تكامل/صيانة القاعدة
python -m pytest -q tests/test_notifier.py
```

- معايير القبول: فحص ثابت نضيف + كل الاختبارات خضراء + مفيش أسرار في الكود + أي تحديث
  لحقل واحد بيستخدم `UPDATE … WHERE id=:id` ضيّق (مش استبدال صف كامل).

## 7) نموذج الأمان: at-most-once

البوت مصمّم عشان **ما يبعتش نفس البرومت مرتين** (at-most-once)، على حساب إنه ممكن
**ما يبعتش** في حالات نادرة (يفضّل عدم الإرسال عن الإرسال المزدوج).

### حالات صندوق البرومتات (`outbox`)

| الحالة | المعنى | بعد إعادة التشغيل |
| --- | --- | --- |
| `pending` | اتسجّل بثبات، والإرسال لسه مابدأش | آمن ⇒ يتعاود |
| `claimed` | worker خده ذرّيًا، والـ POST لسه مابدأش | آمن ⇒ يرجع `pending` |
| `sending` | بدأ الـ POST والنتيجة مش محسومة | **`unknown`** (ما يتعاودش تلقائيًا) |
| `sent` | نجاح مؤكّد | نهائي |
| `unknown` | نتيجة غامضة (timeout/انقطاع/إلغاء) | نهائي (ما يتعاودش) |
| `failed` | رفض نهائي مؤكّد (4xx **باستثناء 429**) | نهائي |
| `discarded` | شال المالك السجل يدويًا | نهائي |

- حد إعادة المحاولة الآمنة: **`MAX_OUTBOX_ATTEMPTS = 5`** (`bot/outbox.py`). كل فشل
  **قبل** بدء الـ POST (sandbox مش جاهز / فشل قراءة الشات) بيزوّد `attempts` ذرّيًا.
  أول محاولة ⇒ إشعار مؤقّت؛ عند الحد ⇒ الحالة `failed` + إشعار واحد نهائي.
- حد الغموض: `sending` بيتسجّل **بثبات قبل الـ POST بالظبط**. أي انقطاع بعده ⇒ `unknown`
  (ما يتعاودش أبدًا تلقائيًا).

### حالات طلب الشات الجديد (`creation_jobs`)

| الحالة | المعنى | بعد إعادة التشغيل |
| --- | --- | --- |
| `pending` | مسجَّل، وPOST البدء لسه مابدأش | آمن ⇒ يتعاود |
| `claimed` | worker خده، والـ POST لسه مابدأش | آمن ⇒ يرجع `pending` |
| `starting` | بدأ POST البدء (أو استطلاع مهمة معروفة) | بـ `task_id` ⇒ استطلاع GET آمن؛ من غيره ⇒ `unknown` |
| `done` | اتأكد البدء واتعرف `conversation_id` | نهائي |
| `unknown` | نتيجة غامضة | نهائي |
| `failed` | رفض نهائي (4xx **باستثناء 429**)، فشل مهمة، أو **استنفاد محاولات ما قبل POST** (`MAX_CREATION_ATTEMPTS=10`) | نهائي (ما يتعاودش تلقائيًا؛ استرجاع يدوي بـ `/outbox_requeue`) |
| `discarded` | شال المالك السجل يدويًا | نهائي |

- سقف محاولات إنشاء الشات: **`MAX_CREATION_ATTEMPTS = 10`** (`bot/outbox.py`). بيعدّ
  **محاولات ما قبل POST فقط**: فشل قاعدة أثناء `claim_creation_starting`، استرجاع ملكية
  `claimed` متروكة (فحص كل `CREATION_STALE_SCAN_INTERVAL_SECONDS = 30`s)، واسترجاع بدء
  التشغيل لصف `claimed`. العدّاد والتحوّل في **جملة SQL واحدة**: عند المحاولة العاشرة
  يتحوّل الطلب مباشرة إلى `failed` (مفيش حالة `pending` وسيطة) + **إشعار واحد** للمالك
  فيه `creation:<id>` (محجوب لو فيه شاهد حذف؛ وفشل تيليجرام مايتكرّرش تلقائيًا).
- **استثناء صريح:** أي صف عنده `task_id` (POST البدء حصل) خارج السقف تمامًا — بيرجع
  `pending` للاستطلاع (GET) **بلا** زيادة `attempts`، وعمره ما يبقى مؤهّل لـPOST تاني.
  صفوف `starting` كذلك خارج السقف: بـ`task_id` ⇒ استطلاع؛ من غيره ⇒ `unknown`.
- حدود الفحص: `claimed` يُعتبر متروكًا بعد `CREATION_CLAIM_STALE_SECONDS = 30`s،
  و`starting` بعد `CREATION_STARTING_STALE_SECONDS = 300`s.
- الطوابع الزمنية التالفة/المفقودة/المستقبلية **مش** دليل حداثة؛ التحوّل بيتحدّد
  بالحالة: `claimed ⇒ pending` (إعادة POST آمنة لأن POST لم يبدأ)،
  `starting + task_id ⇒ pending` (GET فقط)، `starting` بلا `task_id ⇒ unknown`
  (لا POST أبدًا).
- الاسترجاع اليدوي الوحيد بعد `failed`: `/outbox_requeue creation:<id> confirm`
  (يشترط `failed` **وبلا** `task_id`؛ بيصفّر `attempts`؛ ما بيعملش POST بنفسه).

### إشعارات المُبلّل

- Watcher والمتابعة اليدوية اتشالوا نهائيًا؛ مفيش polling منفصل للمتابعات ولا جدول
  `watch_lifecycles`.
- `Notifier` (`bot/notifier.py`) هو المسؤول الوحيد عن إشعارات تغيّر الحالة. الأحداث
  المعلّقة بتتخزّن في `notification_inbox` وبتتعاد محاولتها بحد أقصى
  `INBOX_DELIVERY_MAX_ATTEMPTS`، والعلامة الدائمة `notifier_pending` بتمنع إعادة إرسال
  أعمى بعد إعادة التشغيل.
- **مش exactly-once:** لو العملية اتقطعت بين ما تيليجرام يقبل الرسالة وما نسجّل النجاح،
  ممكن الإشعار يتبعت تاني بعد إعادة التشغيل — قيد معروف ومقصود.

### حدود الاحتفاظ بحاجز تكرار التحديثات (`processed_updates`)

حاجز الإدخال (`bot/handlers.py::dedupe_update`، مجموعة `-1`) بيمنع معالجة نفس `update_id`
مرتين **طول ما سجله لسه موجود**. السجل نفسه (`processed_updates`) **محدود الحجم**، فالحماية
**مش دائمة**. التفاصيل:

**سياسة الاحتفاظ (retention) — واعية بحدّ الإقرار (Stage 3):**
- الثابت `PROCESSED_UPDATES_KEEP = 50_000` في `bot/handlers.py` (مش على `Database`؛
  النداء بيستخدم `handlers.PROCESSED_UPDATES_KEEP`). القيمة دي **سقف عدد صفوف** إضافي
  — مش مدة زمنية، ومش حجم دفعة حذف.
- التقليم بيحصل **مرة واحدة عند الإقلاع** (`bot/app.py::_post_init`، البند 1.1b):
  بيقرا الحدّ المحفوظ عبر `db.get_acknowledgment_boundary()` ثم ينادي
  `db.prune_processed_updates(handlers.PROCESSED_UPDATES_KEEP, boundary)`.
- القاعدة: بيتشال بس الصفوف `update_id <= boundary` (الحدّ **مونوتوني**، وحلقة الاستطلاع
  بتستأنف من `boundary+1` ⇒ تيليجرام مش هيعيد تسليمها). الصفوف `> boundary`
  (**الذيل غير المؤكَّد**) **بتفضل دايمًا**.
- `keep` سقف إضافي **جوه `<= boundary` بس**: بيسيب أحدث `keep` صف
  (`ORDER BY processed_at DESC, update_id DESC`) ويشيل الأقدم.
- `boundary is None` (مفيش حدّ مثبَّت) ⇒ **no-op**: مفيش تقليم بلا حدّ مؤكَّد.
- لو التقليم فشل، بيتسجّل `WARNING` و**مايمنعش الإقلاع** (مقصود: التقليم غير حرج).
- **مهم:** الـ 50,000 مش «نافذة آمنة» بحد ذاته؛ الأمان جاي من **حدّ الإقرار**، مش من
  العدد. الصفوف فوق الحدّ محمية دايمًا.
- `update_failures` **مش** بيتقلّم بـ`prune_processed_updates` (الدالة بتحذف من
  `processed_updates` بس).
- **OHB2-F01 (OD-8):** `update_failures` **بيُحتفظ بيه للأبد** — مفيش تقليم تلقائي. ده
  دليل تدقيق التشخيص، ومش بيتغيّر ولا بيتمحى بأي قرار مشغّل. `update_resolutions`
  (سجل قرارات المشغّل) **append-only**: مفيش `UPDATE`/`DELETE` من الكود، والفهرس الفريد
  `idx_update_resolutions_once` على `(update_id, action)` بيخلّي القرار الأول غير قابل للتغيير.

**طبيعة الضمان:**
- `processed_updates` بيوفّر **كشف تكرار دائم للسجلات اللي لسه متخزّنة** (مفتاح أساسي
  `update_id`، إدراج `INSERT OR IGNORE`).
- التسجيل الدائم **بيحصل ذرّيًا مع كتابة العملية** في نفس معاملة SQLite (المسارات:
  `add_or_group_outbox`، `add_creation_job`، `consume_one_shot_awaiting`،
  `toggle_notifications_once`) ⇒ إما الاتنين يتكتبوا أو ولا واحد.
- الصفوف اللي بتتقلّم هي `<= boundary` **بس**؛ وبما إن حلقة الاستطلاع بتستأنف من
  `boundary+1`، تيليجرام **مش** هيعيد تسليمها ⇒ الحاجز مش محتاجها. الذيل `> boundary`
  بيفضل محفوظ دايمًا لحماية إعادة التسليم بعد انهيار.
- يفضل **مش ضمان exactly-once** خارجي: التسليم الخارجي at-most-once، والاعتماد على
  صحة الحدّ المونوتوني المحفوظ. الحدّ **مونوتوني بالبناء** (بيتحدّث بس لو القيمة الجديدة
  أكبر)، فالرجوع لورا مش مسار طبيعي؛ الخطر النظري الوحيد هو تلف القيمة المحفوظة لقيمة
  **أكبر** من الحقيقي (تعديل يدوي للقاعدة مثلًا) ثم تصحيحها لاحقًا ⇒ ممكن يكون اتقلّم صف
  لسه قابل لإعادة التسليم. ده قيد نظري ضيّق، مش سلوك متوقع.
- **استثناء مقصود:** عمليات مابتكتبش سجل تكرار دائم (أوامر، تنقّل، أزرار قراءة،
  `watch:`/`unwatch:`) ⇒ إعادة تسليمها بتعيد التنفيذ عادي (أغلبها idempotent/قابلة
  للتكرار عمدًا). ده **مختلف** عن مسار الحماية العادي اللي بيسجّل `update_id`.

**دلالات polling في تيليجرام وPTB (مُتحقَّق منها في PTB v22.8):**
- تيليجرام بيعدّ التحديث **مؤكَّدًا (confirmed)** لما نداء `getUpdates` لاحق يستخدم
  `offset` أكبر من `update_id` بتاعه (توثيق Bot API الرسمي).
- **PTB الافتراضي (`run_polling`) — تاريخي، مش مسار البوت الحالي:** PTB بيقدّم
  `_last_update_id` **بعد** ما يحط التحديثات المجلوبة في طابور التحديثات و**قبل** ما
  الـ handler يخلّص (`.venv/.../telegram/ext/_updater.py`: `update_queue.put` ثم
  `_last_update_id = updates[-1].update_id + 1`) ⇒ الإقرار كان بيسبق التنفيذ. ده السلوك
  اللي **اتغيّر** في Stage 2.
- **البوت الحالي (حلقة مخصّصة، `bot/polling.py::TelegramPoller`):** التطبيق مبني بـ
  `updater(None)` ⇒ **مفيش Updater**. الحلقة بتعمل `deleteWebhook(drop_pending_updates=False)`
  عند الإقلاع (⇒ التحديثات المعلّقة **مابتترميش**)، وبتسحب `getUpdates` بنفسها، وبتقدّم
  الـ `offset` **بس بعد** ما نتيجة التحديث الدائمة تتثبّت في القاعدة. الحكم **من القاعدة**
  (`processed_updates.outcome`) مش من رجوع الـ handler (PTB بيبتلع الاستثناءات).
- الحلقة بتقدّم **أطول بادئة مؤهّلة** بترتيب الاستقبال (مش `max(update_id)+1`)؛ أول تحديث
  **غير مؤهّل** (فشل عابر/نتيجة غامضة/مفيش نتيجة مُسجَّلة) بيحجز كل اللي بعده (head-of-line
  blocking) ⇒ إعادة تسليم لاحقة (fail-closed). الاستئناف بعد إعادة التشغيل من الحدّ الدائم
  `B+1`، أو `None` لو مفيش حدّ (من أقدم غير مؤكَّد).
- `allowed_updates = ("message", "callback_query")` (`bot/polling.py::ALLOWED_UPDATES`):
  الأنواع التانية **مابتُسحَبش** أصلًا من تيليجرام.
- **الإقرار ≠ تسليم:** إقرار تيليجرام **مش** إثبات وصول لـ OpenHands ولا إشعار للمستخدم.
- كل ده **بيقلّل** فرص إعادة التسليم، لكنه **مايحوّلش** آلية الاحتفاظ في القاعدة لضمان
  exactly-once.

**تمييز لازم (4 طبقات منفصلة):**
1. تأكيد تيليجرام من جهة الخادم (عند `offset` أعلى).
2. تقدّم `offset` في البوت (**بعد** تثبيت النتيجة الدائمة في القاعدة).
3. الكشف الدائم في التطبيق (`processed_updates`).
4. اكتمال معاملة العملية (`commit`).
مفيش طبقة فيهم بتوفّر ضمان «مرة واحدة بالظبط» بشكل مستقل.

**المخاطر والحدود** (بحسب أدلة تحقيق `OHB2-PROCESSED-UPDATES-PRUNING-INVESTIGATION`):
- **تاريخي (قبل Stage 3):** التقليم الأعمى كان ممكن يسمح لنفس `update_id` إنه يعدّي
  الحاجز لو لسه هيترسل تاني. ده **اتعالج** بالتقليم الواعي بالحدّ.
- **الوضع الحالي:** الصفوف `<= boundary` مش هتترسل تاني (الحلقة بتستأنف من `boundary+1`)،
  فتقليمها آمن. الاختبارات: `test_prune_noop_without_boundary`،
  `test_prune_without_keep_removes_all_at_or_below_boundary`،
  `test_prune_never_deletes_above_boundary`، `test_prune_keep_window_applies_only_below_boundary`.
- **إعادة التسليم الفعلية في الإنتاج لسه غير مُثبَتة**، والاحتمالية العملية **منخفضة جدًا**
  في الإعداد الحالي (التقليم عند الإقلاع فقط + استئناف الحدّ الدائم بدل رمي المعلّق).
- ده **قيد احتفاظ محدود (bounded-retention limitation)**، **مش** دليل على فساد بيانات
  حالي ولا حادثة إنتاج مؤكّدة.

**اعتبار مستقبلي (غير مُعتمد — للمراجعة فقط):** مراجعة تصميم مستقبلية ممكن تدرس سياسة
احتفاظ بنافذة زمنية متوافقة مع مدة احتفاظ تيليجرام الموثّقة، أو سياسة هجينة (حد أدنى
بالعدد + نافذة زمنية)، مع موازنة نمو التخزين والعبء التشغيلي. **مفيش سياسة جديدة
مختارة أو مُنفَّذة هنا، ومفيش سياسة 24 ساعة معتمدة.**

**مراجع المصدر:** `bot/handlers.py` (`PROCESSED_UPDATES_KEEP`، `dedupe_update`)،
`bot/db.py` (`processed_updates`، `update_is_processed`، `_mark_processed_nocommit`،
`acknowledgment_boundary`، `get_acknowledgment_boundary`، `prune_processed_updates`،
دوال الكتابة الذرّية)، `bot/update_outcomes.py` (`acknowledgment_boundary`)،
`bot/app.py` (استدعاء التقليم في `_post_init`)، `bot/polling.py` (استئناف من `boundary+1`)،
`main.py` (`asyncio.run(run_bot(app))` — حلقة مخصّصة بدل `run_polling`)،
`.venv/.../telegram/ext/_updater.py` (تقدّم `offset`).

## 8) الفحص والتسوية اليدوية

### أوامر البوت (للمالك فقط، أي مستخدم تاني بيتجاهل بصمت)

**OHB2-DEF001-FINAL — نطاق الحجب حسب الحالة:**
- الحالات الحيّة (`pending` غير منتهية) والمنتهية (`pending` منتهية أو `expired`) والنهائية (`delivered`/`rejected`/`failed`) بتحجب النصّ الموجَّه لـ**محادثتها فقط** (`attachment_batches.conversation_id`)؛ نصّ محادثة تانية لنفس المالك بيشتغل عادي، **باستثناء استثناء الهوية أدناه**.
- الحالات غير المحسومة (`intent_recorded`/`dispatching`/`uncertain`) بتحجب محادثتها فقط **لما** دليل الهوية متطابق؛ لو دليل الهوية مفقود/متعارض ⇒ **حجب على نطاق المالك (fail-closed)**.
- **استثناء هوية الرسالة الواردة:** الترتيب الفعلي: فحص unknown-status (يرفع `AttachmentBatchIntegrityError`) → unresolved → incoming identity → live → expired-pending → terminal؛ لذلك identity لا يتجاوز unresolved. بعد unresolved، لو لا توجد حالة unresolved حاجبة و`message_identity_batch_id` يثبت ارتباط الرسالة الواردة بدفعة مسجَّلة في `attachment_message_identity` ⇒ `TERMINAL_ASSOCIATED` بغض النظر عن المحادثة الهدف. ده ينطبق على أي دفعة مرتبطة بالهوية (بما فيها `cancelled`)، وليس فقط إعادة تسليم النيّة الملغاة، ولا ينطبق على كل رسالة بلا association. `TERMINAL_ASSOCIATED` يعني رفضًا fail-closed للنصّ المرتبط، وليس مجرد حجب محادثة الدفعة.
- **blank/غير نصّي:** قد يسبب owner-wide fail-closed أثناء بقاء الحالة الحاجبة فعّالة (live/unresolved/terminal-unproven). الإخلاء الصريح لدفعة `expired`/`rejected` مؤهلة يزيل مساهمة تلك الدفعة في `TERMINAL_UNPROVEN`؛ بعد الإخلاء لا تظل الدفعة وحدها تسبب owner-wide، ولا يزيل الإخلاء `TERMINAL_ASSOCIATED` المستقل ولا حجب دفعة أخرى باقية في المحادثات المستهدفة. حالة الدفعة (`expired`/`rejected`) تبقى كما هي؛ الإخلاء يغيّر التصنيف/المساهمة في الحجب فقط.
- **`cancelled`:** مش بتحجب التوجيه الجديد؛ إعادة تسليم نصّ النيّة الملغاة المرتبط بدليل هوية تفضل `TERMINAL_ASSOCIATED` (وهذا يندرج تحت استثناء الهوية أعلاه).
- **التعافي:** `/attachments_cancel <batch_id> confirm` لدفعة `pending` أو `intent_recorded` (بأثر تدقيق دائم، بلا حذف أدلة)، و`/attachments_clear` لـ`expired`/`rejected`. `dispatching`/`uncertain` غير قابلة للإلغاء (النتيجة البعيدة مجهولة) وتحجب محادثتها فقط عند ارتباط موثوق.
التفاصيل:
`docs/decisions/OHB2-DEF001-FINAL-CONVERSATION-SCOPE-AMENDMENT.md`.

**سباق القبول (F-5):** لو دفعة مرفقات حاجبة اتكتبت **بعد** تصنيف التوجيه وقبل قبول البرومت في `outbox`،
القبول يعيد التصنيف داخل نفس معاملة `BEGIN IMMEDIATE` ويرفض البرومت (نفس رسالة unresolved) بلا صف `outbox`
وبلا إرسال؛ الدفعة لا تُلغى ولا تُحذف.

| الأمر | الاستخدام |
| --- | --- |
| `/attachments` | عرض دفعات المرفقات للمالك (المعرّف، الحالة، المحادثة) — بدون نص أو مسار ملف |
| `/attachments_clear <batch_id> confirm` | إخلاء صريح لدفعة `expired`/`rejected` **واحدة فقط**. بعد الإخلاء لا تُحجب تلك الدفعة كـ`TERMINAL_UNPROVEN` (إلا إذا بقيت دفعة نهائية أخرى غير مُبرَّأة ضمن نطاق المحادثات المستهدفة وفق `_conversation_in_scope`)؛ لا يزيل `TERMINAL_ASSOCIATED` الناتج عن دليل هوية الرسالة الواردة، ولا يزيل حجب `delivered`/`failed`، ولا يحذف ملفات أو صفوف |
| `/attachments_cancel <batch_id> confirm` | إلغاء صريح لدفعة `pending` أو `intent_recorded` **واحدة فقط** (بأثر تدقيق). لا يحذف/ينقل أي ملف أو صف أو دليل هوية، ولا يمسح التوجيه؛ الدفعة الملغاة غير قابلة للكنس |
| `/outbox` | عرض محدود للسجلات **غير المنتهية** (prompt/creation): المعرّف، الحالة، المحاولات، آخر تحديث — **بدون نص البرومت** |
| `/outbox_status <prompt:id \| creation:id>` | تفاصيل سجل واحد (الحالة، المحاولة، آخر خطأ، الطوابع الزمنية) |
| `/outbox_discard <prompt:id \| creation:id> confirm` | تعليم سجل **غير نهائي** كـ `discarded` (نهائي). idempotent |
| `/outbox_mark_sent <prompt:id \| creation:id> confirm` | تعليم سجل `unknown` كـ `sent`/`done` — **تأكيد منك** إن العملية نجحت (مش إثبات من OpenHands). ما بيعيدش إرسال |
| `/outbox_requeue creation:<id> confirm` | إعادة إدخال طلب شات `failed` **بلا** `task_id` إلى `pending` مع تصفير `attempts` (بأثر تدقيق «إعادة إدخال يدوية من المالك»). يرفض `unknown`/`done`/`discarded`/`pending`/`claimed`/`starting` وأي صف عنده `task_id`. ما بيعملش POST — بيوقّظ الـ worker بس |
| `/updates_status` | **قراءة فقط**: الحدّ المحفوظ + أول تحديث فاشل (المعرّف/الفئة/السبب/الوقت) + عدد المعلّق + آخر 5 قرارات مشغّل |
| `/updates_skip <update_id> confirm <reason>` | تخطّي صريح **لتحديث فاشل واحد**: `failed_permanent` أو `failed_transient` أو `partial_or_unknown`. يتطلب كلمة `confirm` وسببًا إلزاميًا (≤200 محرف، بلا محارف تحكّم). الدليل الأصلي يبقى محفوظًا. فئة `partial_or_unknown` بتحذير أقوى (ممكن يكون فيه أثر خارجي جزئي/غير معروف). التخطّي بيمنع **إعادة إرسال** التحديث للـ handler في الدورات التالية (فحص قبل التوزيع في `process_updates`) |
| `/updates_skip_legacy <update_id> confirm-legacy <reason>` | حسم **صف قديم بلا نتيجة** (`processed_updates.outcome IS NULL`) — مصدره غير معروف (نجح/فشل/ضاع). يتطلب `confirm-legacy` (مختلفة عن `confirm` عمدًا) + سبب. بيسجّل قرارًا في `update_resolutions` و**بيسيب العمود NULL**؛ مفيش replay ولا ادّعاء نجاح |

قواعد مهمة:

- المرجع لازم يكون **`prompt:<id>` أو `creation:<id>`** بالظبط (النوع إلزامي — رقم
  مجرّد مرفوض عشان ما يختارش جدول بالغلط).
- `/outbox_discard` و`/outbox_mark_sent` بيسيبوا **الحالات النهائية زي ما هي** (مفيش تغيير).
- الاستثناء الوحيد: `/outbox_requeue` بيرجّع `failed` **بلا `task_id`** إلى `pending` بأمر
  صريح منك. أي صف عنده `task_id` نهائي مهما كانت الحالة (POST ممكن يكون حصل).
- **ممنوع** أي إعادة إرسال تلقائية لسجل `unknown`. القرار الوحيد المتاح: تتأكد بنفسك من
  الموقع، وبعدين إما `mark_sent` (لو وصل فعلًا) أو `discard` (لو مش عايزه). الحالتان
  نهائيتان، فالسجل عمره ما يرجع `pending`.

### إجراء آمن لمعالجة سجل `unknown` أو `failed`

1. `/outbox` ⇒ خد معرّف السجل الغامض.
2. `/outbox_status prompt:<id>` ⇒ شوف آخر خطأ ووقت آخر تحديث.
3. افتح الشات على OpenHands وتأكد بنفسك: هل البرومت وصل/اتنفّذ؟
4. لو **وصل**: `/outbox_mark_sent prompt:<id> confirm`.
   لو **مش عايزه**: `/outbox_discard prompt:<id> confirm`.
5. لو محتاج تبعت من جديد: افتح الشات من الموقع وابعت البرومت من هناك (مش من البوت).

### استرجاع تحديث تيليجرام فاشل (OHB2-F01)

**السياق:** لو handler رفع استثناء **غير عابر**، التحديث بيتسجّل `failed_permanent` في
`update_failures`، و**مايدخلش** `processed_updates` ⇒ `dedupe_update` بيعيد تنفيذه في كل
دورة استطلاع، وحدّ الإقرار بيقف عنده (fail-closed، مقصود — ADR C4/C11). **مفيش تخطّي
تلقائي**؛ المسار الوحيد هو أمر مشغّل صريح.

**الإجراء:**
1. `/updates_status` ⇒ خد `update_id` أول عائق + فئته + سببه.
2. افهم السبب: لو عطل كود، الأصلح إصلاحه ونشر الإصدار — النظام هيعيد المحاولة تلقائيًا
   و**مش** محتاج تخطّي.
3. لو التخطّي هو الخيار الوحيد: `/updates_skip <update_id> confirm <reason>`.
   - السبب **إلزامي** وبيتسجّل كدليل تدقيق دائم — **ماتكتبش أي كلمة سر أو توكن**.
   - الفئة `failed_transient` مسموحة لكن الرسالة بتحذّر إنها غالبًا كانت هتتحلّ تلقائيًا.
   - الفئة `partial_or_unknown` مسموحة بتحذير **أقوى**: ممكن يكون حصل أثر خارجي جزئي فعلًا
     (رسالة اتبعتت / محادثة اتفتحت / برومت اتسجّل) أو نتيجته مش معروفة. التخطّي هنا
     **بيمنع إعادة تنفيذ الـ handler مستقبلًا بس** — **مش** إثبات للنجاح، **ومش** إلغاء
     للأثر، **ومش** تسوية مع OpenHands. راجع الشات على الموقع بنفسك قبل الاعتماد على النتيجة.
4. تحقّق: `/updates_status` ⇒ الحدّ هيتقدّم في دورة الاستطلاع الجاية، والقرار هيظهر في
   «آخر القرارات».

**السلوك المتوقّع:**
- القرار **ذرّي**: سجل في `update_resolutions` + `processed_updates.outcome='operator_skipped'`
  في معاملة `BEGIN IMMEDIATE` واحدة (أو ولا واحد عند أي فشل).
- `update_failures` **مايتغيّرش**: الفئة والسبب والوقت الأصلي محفوظين للأبد.
- **عزل تام:** تخطّي تحديث واحد لا يؤكّد أي تحديث آخر؛ البادئة المؤهّلة هي اللي بتتقدّم بس.
- **حتمي:** إعادة نفس الأمر ⇒ «محسوم بالفعل»، بدون صف تدقيق جديد.
- **بعد الانهيار:** لو العملية ماتت بعد الـ commit وقبل تقديم الـ offset، إعادة التسليم
  بتتصدّ بالـ dedupe (`processed_updates` فيه الصف) ⇒ **مفيش تنفيذ تاني للـ handler**.

**ممنوع:** التخطّي الجماعي، تغيير الـ offset قسريًا، أو أي تخطّي تلقائي. الرفض الآمن
(`already_resolved` / `already_acknowledged` / `unknown_update` / `not_skippable`) بيسيب
الحالة زي ما هي.

**سجل القرار:**
- OD-5 الأصل حدّد `failed_permanent` + `failed_transient`. **OHB2-F01-L1** وسّع القائمة
  لتشمل `partial_or_unknown` (بتحذير أقوى) — القائمة لسه **allow-list مغلقة**: أي فئة
  تانية أو قيمة غير معروفة بترفض بـ `not_skippable`.
- **L2 (OHB2-F01-L2):** صفوف `processed_updates` القديمة بـ`outcome=NULL` ليها دلوقتي
  مسار **منفصل** `/updates_skip_legacy` (تحت). `/updates_skip` نفسه لسه بيرفضها
  بـ`already_resolved` عمدًا.

### استرجاع صفوف تحديث قديمة بلا نتيجة (OHB2-F01-L2)

**المشكلة:** القواعد اللي عاشت قبل عمود `processed_updates.outcome` بتاخد `NULL` في كل
صفوفها القديمة بعد الترقية. الصف NULL **مش مؤهّل**، فبيحجز حدّ الإقرار للأبد: الديدَب
بيمنع إعادة تنفيذ الـ handler، والحدّ ما بيتقدّمش، ومفيش أمر كان بيقدر يحسمه.

**الأمر:** `/updates_skip_legacy <update_id> confirm-legacy <reason>`
(للمالك بس، محادثة خاصة بس، كلمة `confirm-legacy` الحرفية، سبب إلزامي ≤200 بلا محارف تحكّم).

**إيه اللي بيحصل بالظبط:**
1. معاملة `BEGIN IMMEDIATE` واحدة: قراءة الحدّ + إعادة فحص إن الصف موجود و`outcome IS NULL`.
2. صف تدقيق واحد في `update_resolutions` بـ`prior_outcome='legacy_null'` (append-only).
3. صف `update_failures` المشتقّ (لو موجود بـ`partial_or_unknown`) بيتصنّف `legacy_null`
   — **السبب والتوقيت مايتغيّرش**، ومفيش صف جديد بيتولّد.
4. **`processed_updates.outcome` بيفضل `NULL`** — مفيش أي كتابة على الصف.
5. الحدّ بيتقدّم في **دورة الاستطلاع الجاية** (مش فورًا)، لأن الحدّ بيتحسب في
   `commit_batch_outcomes` من حالة القاعدة.

**ممنوع/مستحيل:** إعادة تنفيذ أي handler · ادّعاء نجاح · محو NULL · تخطّي جماعي أو تلقائي.

**⚠️ المعنى التشغيلي:** الصف القديم مصدره **غير معروف** — ممكن يكون نجح، أو فشل، أو
ضاع (نافذة الفقد قبل P1). الحسم **بيلغي أي معالجة مستقبلية له بس**؛ **مش** إثبات نجاح،
**مش** بيلغي أثرًا خارجيًا، **مش** بيسوّي مع OpenHands. راجع الشات/الصندوق بنفسك قبل الاعتماد.

**أسبقية التصنيف (OHB2-F01-L2/M1):** لو الصف القديم عنده **فئة فشل حقيقية** محفوظة في `update_failures` (`failed_permanent`/`failed_transient`)، الفئة دي **بتغلب** `legacy_null` وما بتتغيّرش أبدًا. `legacy_null` بتُستخدم **بس** لما مفيش فئة فشل حقيقية (أو الفئة المشتقّة `partial_or_unknown` بس).

**الرصد:** `/updates_status` بيعرض كل معرّف **مرة واحدة**: قسم الفشل الحقيقي (بعد
استثناء الصفوف المحسومة والصفوف القديمة) وقسم «صفوف قديمة بلا نتيجة (legacy NULL)»
بعدد وبأول 10 صفوف (المعرّف + وقت التسجيل + الفئة المشتقّة) — قراءة فقط. وعند بدء التشغيل بيتكتب
`log.warning` بعدد الصفوف المعلّقة (رقم بس، مفيش أي محتوى رسائل أو معرّفات مستخدمين).

**التقليم:** بعد ما الحدّ يعدّي الصف، `prune_processed_updates` ممكن يشيله زي أي صف
`<= boundary`. **الدليل الدائم هو صف `update_resolutions`** (مش بيتقلّم)، فالقرار بيفضل
قابل للتتبّع. وبعد التقليم، `update_outcome` لسه بيرجّع `operator_skipped` لأن القرار
بيتقرا من `update_resolutions` نفسه (مش من وجود الصف) — والحارس بيمنع إعادة إنشاء صف
متقلّم. الصف القديم **غير المحسوم** اللي بيتقلّم بيرجع `None` (غير مؤهّل) — مفيش
اختلاق نجاح.

### دورة حياة دفعة البرومت والتأكيد العابر (OHB2-R3)

- **تجميع الرسائل:** الرسائل العادية المتتالية لنفس `(conversation_id, chat_id)` تنضم لدفعة
  `outbox` معلّقة واحدة داخل نافذة **ثابتة 2 ثانية** تبدأ من أول رسالة (`created_at`).
  الرسالة اللاحقة لا تمدّد الموعد النهائي؛ رسالة بعد انتهاء النافذة تبدأ دفعة جديدة.
- **الردّ الصريح مستثنى عمدًا (NEW-02):** رسالة المالك التي تردّ على رسالة موجودة في دفعة
  معلّقة (`reply_to_message_id`) تنضم لتلك الدفعة حتى لو وصلت **بعد** نافذة الثانيتين. هذا
  سلوك مقصود وغير مبدَّل هنا. الردّ الصريح لا يضمّ دفعة لا تحتوي الرسالة الأصلية، ولا
  يغيّر `created_at` (الموعد النهائي الأصلي للدفعة)؛ لذلك قد تُرسل الدفعة في دورة العامل
  التالية مباشرة بعد انضمام الردّ المتأخر.
- **تأكيد النجاح:** النص الثابت بالعقد هو `تم الإرسال بنجاح` فقط. كل إرسال للتأكيد
  يستخدم هذا الثابت مباشرةً، وأي قيمة قديمة محفوظة في `completion_pending.notice_text`
  (مثل `اتبعت ✅`) تُتجاهل عند التسليم. لا يوجد ترحيل مدمّر للسجلات التاريخية.
- **دورة التأكيد/الحذف:** بعد تأكيد قبول OpenHands للدفعة (`outbox.status='sent'`) تُرسل
  رسالة تأكيد عابرة واحدة، ثم تُحذف فورًا بمعرّفها المرتجع من تيليجرام (محاولة واحدة،
  بلا إعادة). تُحذف رسائل المالك الأصلية والإقرارات بعد ذلك من الخطة الدائمة. فشل إرسال
  التأكيد لا يمنع حذف رسائل المالك ولا يعيد إرسال البرومت تلقائيًا.
- **فشل حذف التأكيد يبقى ظاهرًا:** إذا رفض تيليجرام الحذف (`Forbidden`/رفض دائم، أو
  خطأ عابر، أو معرّف التأكيد غير متاح)، **لا** يُسجَّل التأكيد كمحذوف. يُحفظ التصنيف في
  `outbox.cleanup_last_error` بصيغة `confirmation_delete=<permanent|transient|missing_id>`،
  وتُكمل رسائل المالك حذفها إن أمكن، لكن حالة التنظيف النهائية تبقى `cleanup_state='failed'`
  ولا تتحول إلى `done`. المعرّف غير المتاح مع صفر رسائل مالك لا يُعتبر نجاحًا. الردّ
  `already_gone` (الرسالة غير موجودة) وحده يُعتبر حذفًا ناجحًا؛ وفشل الحذف لا يعيد إرسال
  البرومت المقبول.
- **ملكية الإكمال ذرّية:** كل مسارات تأكيد الإكمال — المسار السطري inline في
  `_post_claimed` و`CompletionWorker` — تحجز صف `completion_pending` بإجارة ذرّية في
  `next_attempt_at` (`claim_completion_by_id` / `claim_completion_due`) قبل الإرسال. مسار
  inline لا يتخطّى هذه الملكية. لذلك لا يرسل مساران تأكيدًا لنفس الدفعة أثناء الاتصال،
  والصف المحجوز يُستعاد بعد انتهاء الإجارة القصيرة (`COMPLETION_CLAIM_LEASE_SECONDS=30`)
  أو بعد التعافي من إعادة التشغيل؛ لا يوجد صف يبقى محجوزًا إلى الأبد.
- **حدود ما بعد الإرسال (مهم):** لا يوجد ضمان «مرة واحدة بالظبط» لتسليم تيليجرام. إذا
  قُبلت رسالة التأكيد عند تيليجرام ثم انهارت العملية قبل حذف `completion_pending`، فإن
  الإجارة تنتهي وقد يُرسل تأكيد آخر بعد التعافي. هذا مقبول وموثّق؛ لا توجد آلية
  idempotency من جانب تيليجرام. نفس الشيء ينطبق على فشل/تأخّر حذف رسالة تأكيد بعد قبولها.
- **افتراضات التشغيل:** مالك واحد للقاعدة/العملية (عملية بوت واحدة). لا تشغّل أكثر من
  عملية بوت أو نسخة قاعدة على نفس الملف. **إعادة تعيين/تدوير توكن البوت** قد تُعيد
  تسلسل `update_id`؛ استخدم نفس آلية دورة الحياة عبر الأداة المختبَرة
  `tools/reset_polling_lifecycle.py` (بعد إيقاف البوت، وبنفس `DB_PATH`):
  `python tools/reset_polling_lifecycle.py --db "$DB_PATH" --reason token_rotation`
  الأداة ترفع `polling_lifecycle`، تمسح حدّ الإقرار، وتثبّت وقت النشاط — من غير طباعة
  أو قراءة التوكن. افتراضيًا الصفوف القديمة تفضل **بلوكليست** في `processed_updates` /
  `update_failures` / `update_resolutions`، فأي رقم قديم يُعاد تسليمه يُرفض ولا يُنفَّذ
  مرتين؛ ولو رقم جديد اصطدم برقم قديم يُرفض بأمان (fail-safe) بدل إعادة تنفيذ قديمة.
  **لو التوكن نفسه اتغيّر فعلًا** (مش إعادة تهيئة بنفس التوكن) استخدم
  `--clear-seen --confirm-token-change` عشان تمسح حالة الديدَب القديمة كمان، لأن أرقام
  التوكن الجديد قد تتصادم مع القديمة:
  `TELEGRAM_BOT_TOKEN=... python tools/reset_polling_lifecycle.py --db "$DB_PATH" --reason token_rotation --clear-seen --confirm-token-change`
  الأداة ترفض `--clear-seen` من غير `--confirm-token-change`، أو من غير
  `TELEGRAM_BOT_TOKEN` في البيئة، أو لو بصمة التوكن الحالية **مطابقة** للبصمة
  المحفوظة (نفس التوكن). البصمة SHA-256 فقط — الأداة لا تطبع التوكن ولا تكتبه في القاعدة.
  ما تستخدمش `--clear-seen` مع نفس التوكن، لأن تحديثات قديمة معلّقة قد تُعاد وتُنفَّذ.
  لا تعدّل القاعدة يدويًا أثناء تشغيل البوت.
  - **قفل مالك الاستطلاع:** `polling_owner_lease` بيضمن عملية استطلاع واحدة حيّة. أي
    عملية تانية بتفشل في أخذ الـ lease بترفض `deleteWebhook`/`getUpdates` (مفيش polling
    مزدوج)، والـ lease بيُجدَّد دوريًا وبيُحرَّر عند الإغلاق؛ انتهاء الـ lease بعد crash
    بيسمح للعملية الجديدة بالتعافي.
  - **ملكية معالجة التحديث:** `update_processing_claims` بيمنع معالجين/عمّال متزامنين من
    تنفيذ نفس `(update_id, lifecycle)` في نفس الوقت. الملكية بتنتهي بعد TTL أو بتحرير
    المالك (CAS)؛ انتهاؤها **مش** إقرار ولا نجاح — الحدّ مايتقدّمش إلا بنتيجة دائمة مؤهّلة.

### رصد وحل أعمال الإكمال المحلي (F02 STABILIZATION)

بعد ما العملية الخارجية تنجح، البوت بيسجّل **intent إكمال محلي** (إشعار المستخدم + تسجيل
المتابعة) في **نفس معاملة** الانتقال `sent`/`done` — فمستحيل يبقى فيه نجاح خارجي من غير
إكمال محلي قابل للتعافي. الإكمال المحلي **ما بيعملش أي POST خارجي** أبدًا.

- **مصادر الرصد:** `CompletionWorker.health()` في اللوج/الاختبارات
  (`pending` / `eligible` / `deferred` / `exhausted` / `oldest_pending_at` / آخر نجاح/فشل)،
  واستعلام مباشر على `completion_pending`:
  `sqlite3 bot_state.sqlite3 "SELECT ref_kind, COUNT(*) FROM completion_pending WHERE exhausted=1 GROUP BY ref_kind;"`
- **الاستنفاد (`exhausted`):** لو إشعار تيليجرام فشل `COMPLETION_MAX_ATTEMPTS=5` مرة
  (بـ backoff أسّي محدود: 5، 10، 20، 40 ثانية)، الصف يتعلّم `exhausted=1` و**يتسيب ظاهر**
  (مايتشالش)، ويُستبعد من المؤهّل ⇒ مايعطّلش باقي الأعمال (fairness). يظهر في
  `CompletionWorker.health()` كـ `exhausted` وفي الاستعلام أعلاه كصفوف `exhausted=1`.
- **الحل الآمن (بدون إعادة أي عملية خارجية):** بعد ما تتأكد إن سبب الفشل اتحلّ (مثلًا
  الشات اتفتح تاني)، أعد تأهيل الصف بـ `Database.rearm_completion_pending(kind, ref_id, now)`
  — بيصفّر `exhausted`/`next_attempt_at`/`attempts` من غير أي POST. الـ worker هيحاول تاني.
- **الصفوف القديمة (`sent`/`done` من غير intent):** **ما تتسوّاش تلقائيًا** — مستحيل
  نفرّق بأمان بين صف اكتمل فعلًا (الإكمال اتشال بعد النجاح) وصف وقع في نافذة الـ crash
  القديمة، فالتسوية التلقائية كانت هتبعت إشعارات مكرّرة. بدل كده تفضل **ظاهرة للمشغّل**
  كصف `sent`/`done` من غير صف مقابل في `completion_pending` (استعلام §8 أعلاه)،
  وللمشغّل تسوية **يدوية صريحة** لكل مرجع
  بـ `Database.reconcile_legacy_completion(kind, ref_id, now)` — بينشئ intent من الحقول
  الموجودة فعلًا بس، **بدون أي POST خارجي ولا اختلاق نجاح**.
- **ملاحظة:** عناصر `deferred` (مجدولة) وعناصر `exhausted` **لا** تمنع تشغيل الـ worker
  ولا باقي الأعمال، لكنها ظاهرة في `health()` وفي الاستعلام أعلاه للتدخّل.

## 9) استكشاف الأعطال

| العرض | السبب المحتمل | الإجراء |
| --- | --- | --- |
| `ConfigError: متغيرات بيئة ناقصة: …` | متغيّر مطلوب مش متظبّط | ظبّط `TELEGRAM_BOT_TOKEN` / `OPENHANDS_API_KEY` / `ALLOWED_TELEGRAM_ID` |
| `TELEGRAM_BOT_TOKEN شكله غلط` | التوكن مش بصيغة `\d+:[A-Za-z0-9_-]+` | انسخه تاني من @BotFather |
| `NOTIFIER_INTERVAL لازم يكون بين 5 و3600` | قيمة برّا المدى | عدّلها لقيمة صحيحة |
| البوت مش بيرد على حد | `ALLOWED_TELEGRAM_ID` غلط | اتأكد إنه معرّفك الرقمي الصح |
| «الـ sandbox مش قادر يشتغل» | sandbox الشات مش `RUNNING` | البوت بيحاول يوقّظه؛ لو فشل، افتح الشات من الموقع |
| «تعذّر إرسال البرومت بعد عدة محاولات» | استُنفد `MAX_OUTBOX_ATTEMPTS=5` | راجع `/outbox`؛ ابعت من الموقع |
| «تعذّر بدء الشات بعد 10 محاولات» (`creation_jobs.status='failed'`) | استُنفد `MAX_CREATION_ATTEMPTS=10` **قبل** POST | راجع `/outbox_status creation:<id>`؛ للإعادة اليدوية: `/outbox_requeue creation:<id> confirm` (مرفوض لو فيه `task_id`) |
| «مش قادرين نتأكد إن البرومت وصل» (`unknown`) | انقطاع/مهلة أثناء الإرسال | §8: تأكّد من الموقع ثم `mark_sent`/`discard` |
| «مفتاح OpenHands غير صحيح أو منتهي» (401) | مفتاح غلط/منتهي | جدّد `OPENHANDS_API_KEY` |
| «طلبات كتير على OpenHands» (429) | rate limit (فشل عابر) | قبل بدء الـ POST: السجل يفضل `pending` ويتعاود تلقائيًا بحد `MAX_OUTBOX_ATTEMPTS=5`؛ بعد بدء الـ POST: غامض ⇒ `unknown` ⇒ §8 |
| «خطأ داخلي في OpenHands» (500) | عطل مؤقّت عند OpenHands | يتعاود في دورة لاحقة؛ السجل غامض ⇒ §8 |
| «فيه برومت ممكن يكون اتبعت قبل إعادة التشغيل» | تعافي `sending` ⇒ `unknown` | §8: تأكّد من الموقع قبل أي إعادة إرسال |
| رسالة إشعار ما وصلتش للشات | فشل تيليجرام متكرّر | البوت يعيد المحاولة حتى `MAX_WATCH_NOTIFY_RETRIES=5` ثم يوقف المتابعة |
| الشات «لم يعد موجوداً» | اتمسح من OpenHands | المراقب بيلاحظ غيابه `MISSING_LIMIT=3` دورات ثم يبلّغ ويوقف المتابعة |
| `database is locked` | كتابة متزامنة | WAL + `busy_timeout=5000` بيتعاملوا معاه؛ لو استمر راجع مساحة القرص/الصلاحيات |
| «إكمال محلي مستنفد» (`completion_pending.exhausted=1` — استعلام §8) | فشل إشعار تيليجرام متكرّر | راجع الشات، وبعد حل السبب `rearm_completion_pending` (§8) — بدون إعادة أي POST |
| `outbox.cleanup_state='failed'` مع `cleanup_last_error='confirmation_delete=…'` | فشل حذف رسالة التأكيد العابرة (أو معرّفها غير متاح) | لا يُعاد إرسال البرومت؛ راجع اللوج/الخطأ، والتصنيف محفوظ. لا تلمس `cleanup_state` يدويًا أثناء تشغيل البوت |
| `bootstrap status` بيقول فشل تكامل/إقلاع | القاعدة مش متحقّقة أو فشل إقلاع أو worker مش شغّال | شوف اللوج (`startup_failed`) و`Database.is_healthy()`. القاعدة التالفة: أوقف البوت وخد نسخة (§4) — **مفيش إصلاح تلقائي** |
| القاعدة «فحصها فشل» في اللوج | تلف ملف SQLite | أوقف البوت، خد نسخة من الملفات التلاتة (§4)، وافحص بـ `integrity_check` |

ملاحظات تشخيص عامة:

- البوت **مابيسجّلش** نص البرومتات كامل، ولا التوكن/المفتاح (فلتر `RedactingFilter`
  بيخفي أي سر مسجَّل من الرسالة والمعاملات والـ traceback).
- الأخطاء غير المتوقعة في شات واحد **معزولة**: ما توقفش باقي دورة المراقب.
- **صندوق الإشعارات (`notification_inbox`):** جدول دائم بيخزّن كل إشعار داخل قبل محاولة
  التسليم (نمط outbox للإشعارات)، فلو البوت اتقفل/اتعاد تشغيله وسط التسليم، الإشعارات
  المعلّقة بتتعافى وتُعاد من نفس الصف بدل ما تتوه. للفحص اليدوي (قراءة فقط): استعلم
  `notification_inbox` عبر `sqlite3` (راجع §4 للنسخ الآمن) — الصفوف المعلّقة بتظهر كـ
  `pending`. مفيش إصلاح تلقائي لصفوف عالقة: راجع الشات/الصلاحيات ثم أعد التشغيل (التعافي
  في `post_init` بيعالجها)، وما تعدّلش القاعدة أثناء تشغيل البوت.
- **عرض رد الـ agent (`agent_response_display`, OHB2-R2):** صف واحد لكل شات فيه `generation`
  (بيزيد مع كل مدخل مالك جديد) و`message_ids` (رسائل تيليجرام اللي اتبعتت لعرض الرد النهائي،
  بما فيها ملف `report.md`). أول رسالة/أمر من المالك — في `bot/polling.py::dispatch_and_wait`
  قبل أي handler — بتحذف كل رسائل العرض القديمة. قبل الإبطال يوجد قرار ذرّي داخل
  `begin_response_input` يرفض التحديث المعالَج مسبقًا (`processed_updates` أو
  `update_failures`) أو المؤكَّد (`acknowledgment_boundary`) أو الأقدم من آخر مدخل للشات؛
  إعادة التسليم/إعادة التشغيل لا تبدأ جيلًا جديدًا ولا تحذف عرضًا أحدث. استثناء إعادة
  تعيين تسلسل `update_id` بعد سكون طويل (≥ 7 أيام) يُقبل كدورة جديدة **تلقائيًا**:
  الـ poller يفحص عند الإقلاع وقبل كل سحب `polling_last_activity_at` (وقت معالجة/مدخل
  مالك حقيقي، **مش** `agent_response_display.updated_at`)، ولو السكون ≥ 7 أيام يرفع
  `polling_lifecycle` ويمسح حدّ الإقرار في معاملة واحدة، ثم يسحب بـ `offset=None`
  فيجلب الرقم الأقل. الصفوف القديمة تفضل بلوكليست. لو وقت النشاط مفقود أو تالف،
  **مافيش reset تلقائي** (فشل آمن) — استخدم أداة تدوير التوكن أعلاه بعد إيقاف البوت.
  تدوير التوكن يستخدم نفس الآلية والأداة. حدود تيليجرام: الحذف مرفوض بعد
  **48 ساعة** أو بدون صلاحية؛ الحالة دي بتتسجّل في `last_delete_error` واللوج **بلا إعادة
  محاولة**، ومفيش ادّعاء نجاح. لو `message_ids` فاضية مفيش أي حذف. للفحص: استعلم الجدول
  للقراءة فقط.
- أي `500`/`429` عابر من OpenHands وارد؛ السجلات بتفضل متّسقة والـ worker بيتعافى
  في الدورة الجاية. **ملاحظة (OHB2-N10-05):** `429` تصنيفه فشل **عابر** مش دائم — قبل
  بدء الـ POST بيتعاود تلقائيًا، وبعد بدء الـ POST يبقى `unknown` (غامض، مايتعادش
  تلقائيًا) لحماية at-most-once. أي `4xx` تاني (مثل `422`) رفض دائم ⇒ `failed`.

- **رسالة التحكم النشطة (`/start` و`/chat`):** البوت بيحتفظ بمعرّف رسالة تحكم واحدة
  لكل شات في جدول `settings` (بدون جدول جديد). عند تكرار الأمر بيحذف الرسالة السابقة
  **قبل** إرسال البديلة، ويثبت المعرّف الجديد بعد نجاح الإرسال فقط. فشل الحذف (صلاحيات/
  رفض تيليجرام) بيلغي الاستبدال ويسيب الرسالة القديمة مع تشخيص محفوظ؛ رسالة قديمة
  محذوفة بالفعل بتتسوّى بأمان. فشل الإرسال مابيسجّلش رسالة جديدة، وفشل الحفظ بيحاول
  حذف الرسالة الجديدة (rollback) ولا يدّعي نجاح الاستبدال.
  - **نافذة الانهيار (L1):** قبل الحذف وقبل أي إرسال بيتكتب مؤشر دائم
    `control_message_replacement:<chat_id>` في `settings`. لو العملية ماتت بعد ما
    تيليجرام قبل الرسالة الجديدة وقبل حفظ معرّفها، المؤشر بيفضل موجود؛ أي محاولة
    استبدال جديدة بترفض بـ`uncertain_replacement` وبتسجّل نفس الكود في التشخيص،
    **ولا** بتحذف أو ترسل حاجة. ده فشل آمن مقصود: Bot API مابيسمحش باكتشاف معرّف
    الرسالة اليتيمة. ونفس الشيء لو الإرسال رمى استثناء غامض (شبكة/مهلة): المؤشر
    بيفضل موجود لحد ما المشغّل يحسم الحالة. **التعافي اليدوي:** بعد إيقاف البوت، احذف
    الرسالة اليتيمة من تيليجرام بنفسك، ثم امسح المؤشر **بالسكربت المحصّن** في
    «إجراء المالك» تحت (الخطوة 5) — مش بسطر `Database('...')` مباشر، لأن الـconstructor
    بينشئ ملف قاعدة جديد لو المسار غلط. مفيش حذف تلقائي لأي رسالة غير معروفة، ومفيش ادّعاء تسليم مرة واحدة بالظبط.
  - **عملية واحدة (L2):** `start.sh` بينفّذ `main.py` مرة واحدة عبر `exec`، و`main`
    بياخد قفل OS على `DB_PATH.writer.lock` طول عمر العملية. أي عملية تانية على نفس
    القاعدة بتفشل في الإقلاع برسالة واضحة؛ ممنوع تشغيل نسختين أو نسختين من القاعدة
    على نفس الملف.
  - **تسلسل وتنظيف الأقفال (L3):** كل شات ليه قفل in-process بيتشال بعد آخر مستخدم
    (منتظر أو مالك) وبعد ما القفل يتفك؛ المحادثات المختلفة مش بتتسلسل مع بعض. القفل
    ده **مش** بديل عن قفل العملية الواحدة في L2.
  - **تصنيف أخطاء الحذف (L4):** التصنيف بيعتمد على نوع الاستثناء أولًا:
    `already_gone` (الرسالة غير موجودة/معرّف غير صالح)، `delete_forbidden` (`Forbidden`
    أو عبارة صلاحيات صريحة)، `delete_restricted` (رفض عمر/قيود تيليجرام مثل
    `message can't be deleted`)، `delete_transient` (`NetworkError`/`TimedOut`/`RetryAfter`)،
    `delete_rejected` (رفض Telegram آخر)، و`delete_unknown` (خطأ غير متوقع). كل
    التصنيفات ما عدا `already_gone` بتلغي الاستبدال وتفضل fail-closed؛
    `delete_not_confirmed` منفصل لما `delete_message` يرجع `False`.
  - **عرض `/chat` الطويل (L5):** لو الرسالة أطول من حد تيليجرام، المحتوى بيتبعت
    الأول (مقسّم أو `report.md`)، وبعده بتتبعت رسالة تحكم مختصرة فيها نفس الـinline
    keyboard وبتُحفظ كالرسالة النشطة. فشل المحتوى ⇒ `long_content_failed` (مفيش رسالة
    تحكم اتجربت، فالمؤشر بيتشال). فشل رسالة التحكم ⇒ `control_replacement_failed`:
    - **رفض قاطع** (`BadRequest` أو `Forbidden`): تيليجرام رفض الإرسال، فمفيش رسالة
      تحكم اتقبلت؛ المؤشر بيتشال.
    - **نتيجة غامضة** (`NetworkError`، `TimedOut`، `RetryAfter`، أو أي استثناء غير
      مصنّف): ممكن تيليجرام يكون قبل الرسالة وضاع الرد؛ **المؤشر بيفضل**، و`/start`
      أو `/chat` الجايين بيفشلوا بـ`uncertain_replacement` بدون إرسال أو حذف رسالة
      غير معروفة. التعافي يدوي: أوقف البوت، احذف الرسالة اليتيمة من تيليجرام إن وجدت،
      ثم امسح المؤشر بالأمر الموضّح في بند L1. مفيش ادّعاء تسليم Telegram مرة واحدة
      بالظبط.
    عرض المحتوى الطويل نفسه مش بيتسجّل كـconversation view للتحديث التلقائي؛ رسالة
    التحكم المختصرة هي اللي بتتحفظ.
  - **مؤشر عدم اليقين — ماذا يعني وكيف يُحسم بأمان:**
    - **المعنى:** المؤشر `control_message_replacement:<chat_id>` معناه «فيه محاولة
      استبدال لرسالة التحكم نتيجتها غير محسومة». ممكن تيليجرام يكون قبل رسالة تحكم
      جديدة والبوت ماسجّلش معرّفها، وممكن لا. البوت **مايقدرش يعرف** (Bot API ما
      بيسمحش باكتشاف معرّف رسالة يتيمة)، ولذلك مابيخمّنش.
    - **حالتين لازم تتفرّق بينهم:**
      1. **مؤشر باقٍ من محاولة سابقة:** أي `/start` أو `/chat` جاي بيفشل بـ
         `uncertain_replacement` **قبل** أي إرسال أو حذف؛ يعني مفيش طلب لتيليجرام
         أصلًا ومفيش `BadRequest`/`Forbidden` جديد يتقرّأ كدليل.
      2. **رفض `BadRequest`/`Forbidden` على إرسال `/start` أو رسالة `/chat` الأساسية
         نفسها** (مش فرع المحتوى الطويل): الكود الحالي مابيصنّفش الرفض ده «قاطع»
         في المسارين دول، فالمؤشر **بيفضل**. تأكّدت من السلوك ده بتشغيل المسارين
         بـ fakes؛ وبعدها أي أمر جاي بيفشل بـ`uncertain_replacement`. ملاحظة: الرسالة
         القديمة بتتحذف **قبل** الإرسال، فممكن الشات يبقى بلا رسالة تحكم نشطة.
    - **ليه الرفض اللاحق مش دليل:** رفض جديد من تيليجرام بيقول إن **المحاولة دي**
      اترفضت (غالبًا)، لكنه ماكنش ولا يقدر يثبت إن محاولة **أقدم** غامضة (انقطاع
      شبكة/مهلة/توقف العملية بعد قبول تيليجرام) ماتقبلتش. ولو رسالة يتيمة موجودة،
      إرسال بديل أو مسح المؤشر تلقائيًا ممكن يخلّي رسالتين تحكم في الشات. لذلك
      التصميم **مقصود**: يبقى المؤشر ويفشل مغلقًا (fail-closed) لحد ما المالك يحسم
      الحالة بنفسه. مفيش حذف تلقائي لأي رسالة، ومفيش ادّعاء تسليم مرة واحدة بالظبط.
    - **إجراء المالك:**
      1. أوقف البوت (العملية الواحدة L2 هي اللي بتكتب القاعدة؛ ماتكتبش عليها وهي
         شغّالة).
      2. افتح الشات المتأثر في تيليجرام يدويًا (الشات رقمه `CHAT_ID` في
         اللوج/التشخيص بكود `uncertain_replacement` أو `control_replacement_failed`).
      3. دوّر على أي رسالة تحكم يتيمة (رسالة البوت اللي فيها أزرار القائمة/المحادثة
         الأخيرة بعد آخر `/start` أو `/chat`)، واحذفها بنفسك من تيليجرام لو لقيتها.
      4. اتأكد إن **مفيش** رسالة تحكم غير محسومة باقية، وإن الشات نفسه قابل للفحص
         (مش محظور/محذوف/تاريخه ناقص بشكل يمنع التأكد).
      5. **حدّد القاعدة الفعلية أولًا (قبل أي أمر):** `Database(path)` مش بيرفض مسار
         غلط. الـconstructor (`sqlite3.connect` + `_init_schema` + `_migrate`) **بينشئ
         ملف قاعدة جديد فاضي بجدول كامل** لو الملف مش موجود (والمجلد الأب موجود)، وبيجهّز
         الجداول جوه أي ملف عادي فاضي، وماعندوش أي fallback أو تحقق هوية. وجود الملف
         **مش دليل** إنه قاعدة البوت الشغّالة. تحقّق بنفسك وبشكل مستقل من إعداد التشغيل
         الفعلي: قيمة `DB_PATH` في بيئة الاستضافة/ملف `.env`، ولو فاضية فالافتراضي
         `bot_state.sqlite3` **نسبةً لمجلد تشغيل البوت** (`start.sh` بيعمل `cd` لمجلد
         السكربت)؛ حوّله لمسار **مطلق** واستخدم نفس الملف اللي اللوج/الاستضافة بتشاور
         عليه. وجود `<DB_PATH>.writer.lock` جنبه قرينة مساعدة بس، مش إثبات. لو مش
         قادر تثبت إن المسار هو قاعدة البوت الفعلية، **وقّف هنا وصعّد** (بند التصعيد).
         بعدها امسح المؤشر **بس** بالسكربت ده، من مجلد المشروع وبنفس بيئة بايثون اللي
         بيشتغل بيها البوت (`ABS_DB_PATH` مسار مطلق، `CHAT_ID` رقم الشات المتأثر فقط،
         ويقبل سالب لشات المجموعات):

         ```bash
         python - "ABS_DB_PATH" "CHAT_ID" <<'PY'
         import os
         import sys
         from pathlib import Path

         raw, chat = sys.argv[1], sys.argv[2]
         if not os.path.isabs(raw):
             sys.exit("refuse: DB_PATH must be an absolute path")
         try:
             chat_id = int(chat)
         except ValueError:
             sys.exit("refuse: CHAT_ID must be an integer")
         path = Path(raw).resolve()
         if not path.exists():
             sys.exit(f"refuse: database file does not exist: {path}")
         if not path.is_file():
             sys.exit(f"refuse: not a regular file: {path}")
         with path.open("rb") as f:
             if f.read(16) != b"SQLite format 3\x00":
                 sys.exit(f"refuse: not an existing SQLite database: {path}")
         print("resolved database:", path)
         print("chat_id:", chat_id)
         expected = f"CLEAR {chat_id}"
         try:
             with open("/dev/tty") as tty:
                 print(f'Type exactly "{expected}" to clear this marker: ', end="", flush=True)
                 answer = tty.readline().rstrip("\r\n")
         except OSError:
             sys.exit("refuse: no interactive terminal for confirmation")
         if answer != expected:
             sys.exit("refuse: confirmation mismatch; nothing was changed")
         from bot.db import Database

         db = Database(str(path))
         try:
             db.clear_control_message_replacement(chat_id)
         finally:
             db.close()
         print("marker cleared for chat_id", chat_id)
         PY
         ```

         السكربت بيرفض (exit غير صفري وبدون ما يبني `Database`) لو المسار مش مطلق، أو
         الملف مش موجود، أو مش ملف عادي (مجلد مثلًا)، أو مش ملف SQLite موجود فعلًا
         (الفاضي مرفوض)، أو `CHAT_ID` مش رقم صحيح. بعد الفحوص بيطبع **المسار المحلول
         ورقم الشات** ويطلب تأكيدًا حرفيًا `CLEAR <CHAT_ID>` (مثلًا `CLEAR -100123`)
         يُقرأ من الطرفية (`/dev/tty`)؛ أي إدخال مختلف حرفيًا، أو عدم وجود طرفية
         تفاعلية، بيخلّي السكربت يخرج بـexit غير صفري. كل ده **قبل** استيراد `Database`
         أو إنشائه، فالرفض مايغيّرش حاجة. راجع المسار المطبوع: لازم يطابق اللي أثبتّه
         فوق قبل ما تكتب التأكيد. السكربت بيمسح مؤشر الشات ده بس ومابيغيّرش أي إعداد
         تاني. لو رفض أو فشل: ماتجرّبش مسار
         تاني بالتخمين، راجع الإعداد أو صعّد.
      6. شغّل البوت، ابعت `/start` وتأكد إن رسالة تحكم **واحدة** ظهرت، وابعت `/start`
         تاني وتأكد إنها اتبدّلت (واحدة نشطة بس) وإن مفيش `uncertain_replacement`.
    - **ممنوع:** مسح المؤشر لمجرد تجاوز `uncertain_replacement`، أو قبل ما تفحص الشات
      يدويًا وتحسم الحالة، أو لشات غير الشات المتأثر، أو تعديل جدول `settings` بأي
      طريقة تانية غير الأداة الموثّقة.
    - **التصعيد:** لو ماقدرتش تثبت حالة الرسالة (الشات محظور أو محذوف أو مش قابل
      للفحص، أو لقيت أكتر من مرشّح لرسالة يتيمة ومش واضح أيهم، أو مش متأكد إن القاعدة
      اللي بتمسحها هي اللي البوت شغّال عليها، أو المؤشر رجع بعد المسح) **ماتمسحش
      المؤشر**؛ سيبه fail-closed، وسجّل الحالة، وصعّد للمطوّر/المراجع المستقل. الأمران
      `/start` و`/chat` لنفس الشات بيفضلوا معطّلين لحد الحسم، وده المقصود.
  - **الحالة بدون شات:** لو `/chat` مالقاش شات سابق أو اترفض الشات، الرسالة القديمة
    تفضل كما هي ومفيش رسالة تحكم جديدة تُسجّل.

## 10) مرجع سريع

- الإعداد: `bot/config.py` · البيئة: `.env.example`
- القاعدة والترحيلات/الصيانة: `bot/db.py`
- تجميع التطبيق ودورة الحياة: `bot/app.py` · التشغيل: `main.py`
- الصندوق وحدود المحاولات: `bot/outbox.py`
- إشعارات الحالة: `bot/notifier.py`
- أوامر التشغيل: `bot/handlers.py` (`/outbox*`)
- بوابة الانحدار: `docs/REGRESSION_GATE.md` · CI: `.github/workflows/ci.yml`
- الـ API: `docs/API_NOTES.md` · حالة الاستضافة (Enzonic): `docs/DEPLOY_ENZONIC.md` *(تاريخيًا: `docs/DEPLOY_KATABUMP.md`)*

## 11) المراجعة المستقلة — متقاعدة

تم تقاعد ميزة المراجعة بالكامل: `bot/review/` و`ReviewWorker`/`ReviewReportService`
وأزرار `review:` وإعدادات `REVIEW_*` لم تعد موجودة. لا يوجد أي مسار إنتاجي يقرأ
`watched.chat_id` لأغراض المراجعة، ولا أي worker/collector/provider يبدأ من `bot/app.py`
أو `main.py`.

- جداول `auto_review_*` و`watched` و`deleted_conversations` باقية كما هي؛ لا حذف صفوف
  ولا `DROP TABLE` ولا ترحيل هدّام.
- أي صفوف `outbox` قديمة تحمل `review_id` تُعلَّم `failed` بسبب `review_feature_retired`
  ولا تُسلَّم كبرومت عام.
- تقارير المراجعة التاريخية في `docs/reviews/` محفوظة كسجلات تاريخية، وليست تعليمات
  تشغيل أو ادّعاءً بأن الميزة متاحة.
