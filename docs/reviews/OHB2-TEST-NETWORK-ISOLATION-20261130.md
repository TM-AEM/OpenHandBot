# OHB2-TEST-NETWORK-ISOLATION — عزل ثلاثة اختبارات Mini App عن الشبكة الخارجية (2026-11-30)

**Task ID:** `OHB2-TEST-NETWORK-ISOLATION`
**Verdict:** **`DONE`** (عزل محلي مُتحقَّق منه؛ الاختبارات الثلاثة تعمل بلا أي اتصال خارجي)
**Evidence classes:** `E1` (pyflakes, `git diff --check`, collection), `E2` (مسبار خارجي للحواجز), `E3` (اختبارات مركّزة), `E4` (الحزمة الكاملة)
**غير مُدَّعى:** CI (`E5`)، مراجعة مستقلة (`E6`)، قبول المالك (`E7`)، نشر (`E8`).

---

## 1. Preflight (قبل أي تغيير)

| البند | القيمة |
|---|---|
| المستودع / الفرع | `/workspace/project/OpenHandBot` / `main` |
| `HEAD` / tree | `1296e15399d077aa355b0a23ad87a263c847996a` / `04f793b76f12284f75e2296429955074d1fed440` |
| staged / modified / untracked / deleted / ignored | 0 / **26** / **21** / 0 / 9 |
| `git diff --shortstat` | `1659 insertions(+), 98 deletions(-)` |
| `.coverage` | sha256 `7fc8c08df561c7259c21acb692b1de4d9c9ebe88fdd734e1fcbf10b7f855977a` |
| `.pytest_cache` | mtime `1795966070` |
| `.venv/` | موجود ومُهمَل (ignored) |
| `.openhands/` | **غير موجود** في هذه النسخة ولا أُنشئ |

بيان الحالة الكامل محفوظ في `/tmp/qw_net_baseline_status.txt` قبل التعديل وبُوثر مع النهائي بعده.

**أدوات العزل والمحاكاة المتاحة فعليًا (تم التحقق لا الافتراض):**
`httpx` 0.28.1 — يحتوي `httpx.MockTransport` (مُستخدَم في المستودع؟ لا سابقًا، لكنه ضمن الحزمة المثبَّتة).
`pytest` 9.0.3 — `monkeypatch` و`fixture` هما ما يستخدمه الاختبار أصلًا.
`OpenHandsClient.__init__(base_url, api_key, timeout=30.0, transport=None)` — يقبل `transport` مُصمَّمًا للحقن (`bot/openhands_client.py:34`)، فمفيش حاجة لتثبيت أي حزمة أو تغيير كود التطبيق.

**الأتمتة قبل التغيير:** ملف الاختبار عنده بالفعل `@pytest.fixture(autouse=True) def _no_network` يعطّل نداءات تيليجرام (`set_my_commands` / `set_chat_menu_button`) — وده السبب إن الاتصال الخارجي الوحيد الباقي كان OpenHands.

---

## 2. الاختبارات الثلاثة المعنية وحدود النداء الخارجي

Node IDs (كما تُجمَّع في pytest 9):

1. `tests/test_miniapp_integration.py::test_build_application_wires_mini_app_lifecycle`
2. `tests/test_miniapp_integration.py::test_post_init_repeated_does_not_start_second_web_server`
3. `tests/test_miniapp_integration.py::test_single_database_owner`

**مسار النداء الخارجي (مُثبَت بالقياس، مش بالقراءة فقط):**

```
test_*  →  asyncio.run(run())  →  await app.post_init(app)
        →  bot/app.py::_post_init  (قائمة الشاتات/التسوية)
        →  OpenHandsClient.search_conversations (bot/openhands_client.py:75)
        →  GET https://app.all-hands.dev/api/v1/app-conversations/search?limit=50
        →  TCP connect 34.44.63.36:443
```

الأدلة قبل التغيير (أدوات في `/tmp`، لا اتصال خارجي جديد لإثبات الحاجة — القياس نفسه هو النداء الذي كان الاختبار يعملّه أصلًا):

* `netwatch` (patches `socket.socket.connect`) على الملف كله: **3** أسطر `CONNECT ('34.44.63.36', 443)` — واحد لكل اختبار من الثلاثة، وأسماؤها مطبوعة مع الإطار `asyncio.run(run())`.
* `reqwatch` (patches `httpx.AsyncClient.send`) على الملف كله: **5** طلبات `GET https://app.all-hands.dev/api/v1/app-conversations/search?limit=50`، منها **3** في الاختبارات الثلاثة.
* ستة اختبارات أخرى في نفس الملف لم تُظهر أي `CONNECT` (النداء محصور بالثلاثة المعنية).

---

## 3. استراتيجية العزل (اختبار-فقط، داخل `tests/test_miniapp_integration.py`)

طبقتان، وكلاهما مُحدَّد النطاق: تُركَّبان عبر fixture **غير** autouse تُطلب باسم `offline_openhands` في الاختبارات الثلاثة فقط.

### 3.1 اعتراض حدّ الشبكة الفعلي (طبقة النقل)

```python
def _offline_openhands_transport() -> httpx.MockTransport:
    def handler(request):
        if request.url.path.endswith("/app-conversations/search"):
            return httpx.Response(200, json={"items": [], "next_page_id": None})
        raise AssertionError(f"نداء OpenHands غير متوقّع في اختبار معزول: {request.method} {request.url}")
    return httpx.MockTransport(handler)


class _OfflineOpenHandsClient(OpenHandsClient):
    def __init__(self, base_url, api_key, timeout=30.0, transport=None):
        super().__init__(base_url, api_key, timeout=timeout, transport=_offline_openhands_transport())
```

التركيب: `monkeypatch.setattr("bot.app.OpenHandsClient", _OfflineOpenHandsClient)` قبل `build_application(cfg)`.

كل كود العميل الحقيقي يظل مُنفَّذًا (بناء الـ URL، الهيدرز، `_request`، فحص 3xx/4xx، `_decode_json`، `search_conversations`، الترتيب والتحويل) — **الاستبدال على مستوى الـ transport فقط**، والرد `{"items": [], "next_page_id": None}` هو الشكل الموثَّق الذي يقرأه `_as_items`/`next_page_id` (حالة «مفيش شاتات» صحيحة دلاليًا لهذه الاختبارات التي تعمل على قاعدة فاضية).

### 3.2 حارس يمنع أي اتصال غير محلي ويفشل بصوت عالٍ

```python
def _assert_local_address(address) -> None:
    host = address[0] if isinstance(address, tuple) else str(address)
    if not (str(host).startswith("127.") or str(host) in ("::1", "localhost")):
        raise AssertionError(f"اتصال شبكي خارجي ممنوع في اختبار معزول: {address!r}")
```

يُركَّب على `socket.socket.connect` داخل الـ fixture، مع `yield attempts` ثم `assert attempts == []` في النهاية كتأكيد إضافي. الاتصال المحلي على `127.0.0.1` (فحص `/health` للسيرفر المحلي) يظل مسموحًا، لأن الاختبار يختبر السيرفر المحلي فعلًا.

أي مسار HTTP غير `/app-conversations/search` أو أي عنوان غير محلي ⇒ `AssertionError` فوري داخل الاختبار (فشل ظاهر، لا تعليق ولا صمت).

---

## 4. الـ Assertions محفوظة كما هي

| الاختبار | الـ assertions (بدون أي تغيير) |
|---|---|
| `test_build_application_wires_mini_app_lifecycle` | `"mini_app" in app.bot_data` · `server is not None and server.started is True` · `r.status_code == 200` (فحص `/health` على `127.0.0.1`) · `app.bot_data["mini_app_task"].done()` |
| `test_post_init_repeated_does_not_start_second_web_server` | `app.bot_data["mini_app_server"] is first` بعد `post_init` ثانية |
| `test_single_database_owner` | `len(created) == 1` · `app.bot_data["db"] is created[0]` |

لم يُحذف أو يُعلَّم بأي skip أي اختبار، ولم يُخفَّف أي assert. التغيير الفعلي في الملف: **+59 / −3** (الأسطر الثلاثة المحذوفة هي توقيعات الدوال الثلاثة، أُضيف إليها معامل `offline_openhands`).

---

## 5. نتائج التحقق

| # | الأمر | النتيجة |
|---|---|---|
| 1 | `.venv/bin/python -m pytest -q -p no:cacheprovider <الثلاثة node IDs>` | **3 passed** (1.25–1.28s) exit 0 |
| 2 | نفس الأمر مع `-p netwatch` (يرصد `socket.connect`) | **0** سطر `CONNECT (` ⇒ صفر اتصال TCP غير محلي |
| 3 | `pytest -q tests/test_miniapp_integration.py` | **9 passed** (1.81s) exit 0 |
| 4 | `pytest -q --collect-only tests/test_miniapp_integration.py` | **9 tests collected** exit 0 |
| 5 | `pytest -q tests/test_miniapp_integration.py tests/test_app.py` (جار مباشر لدورة `post_init`) | **21 passed** exit 0 |
| 6 | `pytest -q` (الحزمة الكاملة، تحقق عدم انعكاس على اختبارات أخرى) | **4643 passed, 0 warnings, exit 0** (344.13s) |
| 7 | `python -m pyflakes bot/ automation/ tools/ main.py tests/` | exit 0، صفر ملاحظات |
| 8 | `git diff --check` | نظيف (لا trailing whitespace/conflict markers) |

### 5.1 مسبار الضابط السلبي (`E2`, خارج المستودع: `/tmp/qw_net/test_isolation_probe.py`)

4 اختبارات — كلها passed — تثبت أن الحواجز تفشل بصوت عالٍ:

| المسبار | النتيجة |
|---|---|
| `_assert_local_address(("93.184.216.34", 443))` | `AssertionError: اتصال شبكي خارجي ممنوع …` |
| `_assert_local_address(("127.0.0.1", 8080))` و`("::1", 8080)` | يمر |
| تركيب الحارس على `socket.connect` ثم محاولة اتصال بعنوان عام | `AssertionError` — يُرفض **قبل** أي syscall/حزمة |
| `_offline_openhands_transport()`: مسار `/app-conversations/search` | `200` و`{"items": [], "next_page_id": None}` |
| نفس النقل: مسار `/other` | `AssertionError: نداء OpenHands غير متوقّع …` |

### 5.2 تأكيد عدم إرسال أي طلب إلى `app.all-hands.dev` أثناء التحقق

الرصد على مستوى `socket.connect` (وليس على مستوى httpx) أعطى **صفر** اتصال غير محلي في تشغيل الملف كله وفي تشغيل الاختبارات الثلاثة. الطبقة `reqwatch` تُظهر أن كود العميل الحقيقي يظل يعمل، لكنه يخدمه `MockTransport` محليًا بلا socket. لم تُجرَ أي عملية شبكة خارجية للتحقق من هذه النتيجة (الأدوات ترصد فقط، ولا تُصدر حزمًا).

---

## 6. الملفات المتغيرة

| المسار | النوع | التغيير |
|---|---|---|
| `tests/test_miniapp_integration.py` | tracked، **متغيّر الآن** | +59/−3: استيراد `OpenHandsClient`، ثلاثة مساعدات على مستوى الوحدة (`_assert_local_address`, `_offline_openhands_transport`, `_OfflineOpenHandsClient`)، fixture `offline_openhands`، وإضافة المعامل للاختبارات الثلاثة |
| `docs/reviews/OHB2-TEST-NETWORK-ISOLATION-20261130.md` | جديد | هذا التقرير |
| `.agent/PROGRESS.md` | tracked (متغيّر سابقًا) | إضافة بلوك المهمة فقط |

**لم يُلمَس إطلاقًا:** `bot/web/`، `bot/web/static/`، `bot/` (أي كود تطبيق)، `tests/_miniapp_helpers.py`، أي اختبار آخر، `pytest.ini`، `requirements*.txt`، `.github/`، أي وثيقة Mini App.

---

## 7. الحالة النهائية وGit

| | Baseline | Final |
|---|---|---|
| `HEAD` / tree | `1296e153…` / `04f793b…` | **كما هو** |
| staged / modified / untracked / deleted / ignored | 0 / 26 / 21 / 0 / 9 | 0 / **27** / **22** / 0 / 9 |
| `git diff --shortstat` | `1659+/98-` | `1728+/101-` |
| `diff` بين بياني `git status --porcelain` | — | سطران فقط: ` M tests/test_miniapp_integration.py` و`?? docs/reviews/OHB2-TEST-NETWORK-ISOLATION-20261130.md` |
| `.coverage` | `7fc8c08d…` | **نفسه** |
| `.pytest_cache` | mtime `1795966070` | **نفسه** |
| `.venv/` | موجود/ignored | **كما هو**، بلا أي تثبيت/ترقية/إزالة حزم |
| `.openhands/` | غير موجود | **غير موجود** (لم يُنشأ) |

كل عنصر متسخ أو untracked أو ignored موجود في الـ baseline ما زال موجودًا؛ الاختلاف الوحيد هو ملف الاختبار الذي صار متغيّرًا. لا staging، لا commit، لا push/fetch/pull، لا فرع/عمل شجري، لا reset/clean.

---

## 8. الحدود والملاحظات المتبقية

1. **محلي فقط:** لا commit/push ⇒ طرف CI (3.11 و3.13) **UNVERIFIED**. الحزمة الكاملة جرت محليًا على Python 3.13.15.
2. **الاختبارات الثلاثة لا تزال تُشغّل مسار `post_init` كاملًا** (قاعدة، تعافي، سيرفر Mini App) و`build_application` حقيقيًا؛ المعزول هو الشبكة الخارجية فقط.
3. **ملاحظة خارج النطاق (لم يُعالَج):** ملف الاختبار يحتوي `@pytest.fixture(autouse=True) _no_network` يعطّل نداءات تيليجرام لكل اختبارات الملف — سلوك سابق لم يُغيَّر لأن المهمة تخص الاختبارات الثلاثة فقط.
4. **ملاحظة خارج النطاق (لم يُعالَج):** الرد الثابت `{"items": []}` يمثّل «مفيش شاتات» فقط؛ لو احتاج اختبار مستقبلي بيانات شاتات، لازم يوسّع المعالج بنفسه (سيناريو مختلف، خارج نطاق هذه المهمة).
5. **لا مراجعة مستقلة ولا قبول مالك ولا نشر** — لا تُدَّعى.
