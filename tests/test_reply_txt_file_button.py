"""OHB2-BOT-REPLY-TXT-FILE-BUTTON: زر «ملف النص» — تنزيل الرد الكامل كملف .txt.

إجراء **منفصل** عن «نسخ الرد» (`copy:`) و«عرض كامل» (`full:`): callback مختلف (`txt:`)
ومسار إرسال مختلف (`send_document`). المصدر هو **الرد الكامل** من الـ API (نفس مصدر
copy/full)، مش نص رسالة تيليجرام واحدة. كل نداءات تيليجرام مموّهة (مفيش رسايل حقيقية).
"""
from __future__ import annotations

import asyncio
import string
from types import SimpleNamespace

import pytest
from telegram.error import BadRequest

import bot.handlers as h
import bot.sender as sender
from bot import callback_refs
from bot import keyboards as kb
from bot.db import Database
from bot.sender import TXT_FILENAME, TextDocumentTooLargeError, send_text_document
from tests import cb_refs

OWNER_UUID = "owner-uuid-123"
CONV = {"id": "A", "title": "شات A", "execution_status": "finished", "selected_repository": "o/r"}
CB = SimpleNamespace(chat_id=99, message_id=555)


# ----------------------------------------------------------------- harness
class FakeConfig:
    def __init__(self, allowed_id=1):
        self.allowed_telegram_ids = frozenset({allowed_id})
        self.owner_id = allowed_id
        self.openhands_base_url = "https://app.all-hands.dev"
        self.mini_app_enabled = False
        self.mini_app_url = ""

    def is_allowed(self, user_id):
        return user_id in self.allowed_telegram_ids


class FakeClient:
    def __init__(self, conv=CONV, user_text="برومتي", reply="ردي", *, exchange_error=None):
        self._conv = conv
        self._user_text = user_text
        self._reply = reply
        self._exchange_error = exchange_error
        self.exchange_calls = 0
        self.conv_calls = 0

    async def get_conversations(self, ids):
        self.conv_calls += 1
        if not self._conv:
            return []
        return [{**self._conv,
                 "created_by_user_id": self._conv.get("created_by_user_id", OWNER_UUID)}]

    async def get_current_user(self):
        return {"id": OWNER_UUID}

    async def get_last_exchange(self, cid):
        self.exchange_calls += 1
        if self._exchange_error:
            raise self._exchange_error
        return (self._user_text, self._reply)


class TxtRecBot:
    """بوت مموّه: يلتقط الرسايل والمستندات ومعاملات الإرسال، مع إمكانية فشل مُبرمَج."""

    def __init__(self, *, fail_document=None):
        self.messages = []
        self.documents = []
        self.doc_kwargs = []
        self.doc_chat_ids = []
        self._fail_document = fail_document

    async def send_message(self, chat_id=None, text=None, **kw):
        self.messages.append((text, kw.get("parse_mode")))

    async def send_document(self, chat_id=None, document=None, **kw):
        if self._fail_document is not None:
            raise self._fail_document
        self.documents.append(document)
        self.doc_chat_ids.append(chat_id)
        self.doc_kwargs.append(kw)


class CQ:
    def __init__(self, data, *, message_id=555):
        self.data = data
        self.edits = []
        self.message = SimpleNamespace(chat_id=99, message_id=message_id)
        self.answered = 0

    async def answer(self):
        self.answered += 1

    async def edit_message_text(self, text, **kw):
        self.edits.append(text)


def _update(q, user_id=1, chat_type="private"):
    return SimpleNamespace(
        effective_user=SimpleNamespace(id=user_id),
        effective_chat=SimpleNamespace(id=99, type=chat_type),
        callback_query=q,
        message=None,
    )


def _ctx(tmp_path, client, bot=None):
    ctx = SimpleNamespace()
    ctx.bot_data = {
        "config": FakeConfig(1),
        "db": Database(str(tmp_path / "t.sqlite3")),
        "client": client,
    }
    ctx.bot = bot if bot is not None else TxtRecBot()
    return ctx


def _run_txt(ctx, q, user_id=1, chat_type="private"):
    asyncio.run(h.send_reply_txt(_update(q, user_id, chat_type), ctx))


def _txt(ctx, cid="A"):
    return cb_refs.txt_payload(ctx.bot_data["db"], cid, 1)


# -------------------------------------------- 1. الزر في الكيبورد الصحيح
def test_txt_button_present_with_reply():
    cbs = [b.callback_data for row in kb.conversation_actions("A", has_reply=True).inline_keyboard for b in row]
    assert "txt:A" in cbs


def test_txt_button_label_exact():
    labels = [b.text for row in kb.conversation_actions("A", has_reply=True).inline_keyboard for b in row]
    assert "ملف النص" in labels


def test_txt_button_absent_without_reply():
    cbs = [b.callback_data for row in kb.conversation_actions("A").inline_keyboard for b in row]
    assert not any(c and c.startswith("txt:") for c in cbs)


# -------------------------------------- 2. callback متميّز عن النسخ
def test_txt_callback_distinct_from_copy_and_full():
    markup = kb.conversation_actions("A", has_reply=True, reply_cut=True)
    cbs = [b.callback_data for row in markup.inline_keyboard for b in row]
    assert "copy:A" in cbs and "full:A" in cbs and "txt:A" in cbs
    assert len({"copy:A", "full:A", "txt:A"}) == 3  # ثلاث إجراءات مختلفة


def test_txt_callback_within_telegram_limit():
    cbs = [b.callback_data for row in kb.conversation_actions("a" * 36, has_reply=True).inline_keyboard for b in row]
    for c in cbs:
        assert len(c.encode("utf-8")) <= 64


def test_txt_button_uses_issued_ref_only():
    markup = kb.conversation_actions(
        "A", has_reply=True, refs=lambda scope: f"{scope}ref12345"
    )
    cbs = [b.callback_data for row in markup.inline_keyboard for b in row]
    assert "txt:txtref12345" in cbs
    assert "txt:A" not in cbs
    assert len("txt:txtref12345".encode("utf-8")) <= 64


def test_all_production_conversation_actions_calls_pass_refs():
    import ast
    import pathlib

    root = pathlib.Path(__file__).resolve().parents[1]
    for name in ("handlers.py", "refresh.py"):
        tree = ast.parse((root / "bot" / name).read_text(encoding="utf-8"))
        calls = [
            node
            for node in ast.walk(tree)
            if isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and node.func.attr == "conversation_actions"
        ]
        assert calls, name
        for call in calls:
            assert any(kw.arg == "refs" for kw in call.keywords), (name, call.lineno)


# ---------------------------------------- 3/4/10. إرسال مستند كامل صحيح
def test_txt_button_sends_txt_document(tmp_path):
    ctx = _ctx(tmp_path, FakeClient(reply="ردي الكامل"))
    _run_txt(ctx, CQ(_txt(ctx)))
    assert len(ctx.bot.documents) == 1
    doc = ctx.bot.documents[0]
    assert doc.filename.endswith(".txt")


def test_txt_document_contains_complete_response(tmp_path):
    reply = "السطر الأول\nالسطر الثاني\nالسطر الثالث"
    ctx = _ctx(tmp_path, FakeClient(reply=reply))
    _run_txt(ctx, CQ(_txt(ctx)))
    assert ctx.bot.documents[0].input_file_content.decode("utf-8") == reply


def test_txt_document_sent_to_correct_chat_and_associated(tmp_path):
    ctx = _ctx(tmp_path, FakeClient())
    _run_txt(ctx, CQ(_txt(ctx), message_id=777))
    kw = ctx.bot.doc_kwargs[0]
    assert ctx.bot.doc_chat_ids[0] == 99
    assert kw["reply_to_message_id"] == 777
    assert kw["allow_sending_without_reply"] is True


def test_txt_document_filename_is_reply_txt(tmp_path):
    ctx = _ctx(tmp_path, FakeClient())
    _run_txt(ctx, CQ(_txt(ctx)))
    assert ctx.bot.documents[0].filename == "reply.txt"
    assert TXT_FILENAME == "reply.txt"


def test_txt_document_mime_is_text_plain(tmp_path):
    ctx = _ctx(tmp_path, FakeClient())
    _run_txt(ctx, CQ(_txt(ctx)))
    assert ctx.bot.documents[0].mimetype.startswith("text/plain")


def test_txt_no_message_body_sent_on_success(tmp_path):
    # النجاح = مستند فقط؛ مفيش نص الرد جوه رسالة (ومفيش كابشن).
    ctx = _ctx(tmp_path, FakeClient(reply="ردي"))
    _run_txt(ctx, CQ(_txt(ctx)))
    assert ctx.bot.messages == []
    assert "caption" not in ctx.bot.doc_kwargs[0]


# ------------------------------------------------ 5. UTF-8 عربي
def test_txt_arabic_utf8_roundtrip(tmp_path):
    reply = "مرحبًا بالعالم — هذا رد عربي كامل."
    ctx = _ctx(tmp_path, FakeClient(reply=reply))
    _run_txt(ctx, CQ(_txt(ctx)))
    raw = ctx.bot.documents[0].input_file_content
    assert isinstance(raw, bytes)
    assert raw.decode("utf-8") == reply


# ------------------------------- 6. إيموجي/ترقيم/سطور فاضية/متعدد الأسطر
def test_txt_preserves_emoji_punctuation_blank_lines(tmp_path):
    reply = "سطر ١ 🎉\n\nسطر ٢ — «اقتباس»، علامات: ؟!؛\n\n\nسطر ٣ ✅"
    ctx = _ctx(tmp_path, FakeClient(reply=reply))
    _run_txt(ctx, CQ(_txt(ctx)))
    assert ctx.bot.documents[0].input_file_content.decode("utf-8") == reply


# -------------------------------------- 7/8. أطول من حد الرسالة و256 محرف
def test_txt_longer_than_message_limit_exported_completely(tmp_path):
    reply = "ب" * 5000  # أطول من حد رسالة تيليجرام (4096)
    ctx = _ctx(tmp_path, FakeClient(reply=reply))
    _run_txt(ctx, CQ(_txt(ctx)))
    assert ctx.bot.documents[0].input_file_content.decode("utf-8") == reply


def test_txt_longer_than_256_chars_exported_completely(tmp_path):
    reply = "ن" * 300
    ctx = _ctx(tmp_path, FakeClient(reply=reply))
    _run_txt(ctx, CQ(_txt(ctx)))
    assert ctx.bot.documents[0].input_file_content.decode("utf-8") == reply


# ------------------- 9. رد مقسوم لعدة رسايل ⇒ ملف واحد بالترتيب الأصلي الكامل
def test_txt_split_across_messages_exported_as_one_complete_response(tmp_path):
    from bot.messages import split_message

    reply = "سطر رقم %d فيه نص كفاية للاختبار\n" * 500
    reply = reply % tuple(range(500))
    parts = split_message(reply)
    assert len(parts) > 3  # الرد اتبعت في البوت مقسومًا لعدة رسايل
    assert "".join(parts) == reply
    ctx = _ctx(tmp_path, FakeClient(reply=reply))
    _run_txt(ctx, CQ(_txt(ctx)))
    assert len(ctx.bot.documents) == 1
    assert ctx.bot.documents[0].input_file_content.decode("utf-8") == reply


# ------------------------------------------------ 11. التفويض/الملكية
def test_txt_unauthorized_user_gets_no_document(tmp_path):
    ctx = _ctx(tmp_path, FakeClient())
    _run_txt(ctx, CQ(_txt(ctx)), user_id=999)
    assert ctx.bot.documents == []
    assert ctx.bot.messages == []


def test_txt_non_private_chat_gets_no_document(tmp_path):
    ctx = _ctx(tmp_path, FakeClient())
    _run_txt(ctx, CQ(_txt(ctx)), chat_type="group")
    assert ctx.bot.documents == []


def test_txt_owner_mismatch_refused(tmp_path):
    other = {**CONV, "created_by_user_id": "someone-else"}
    ctx = _ctx(tmp_path, FakeClient(conv=other))
    _run_txt(ctx, CQ(_txt(ctx)))
    assert ctx.bot.documents == []
    assert ctx.bot.messages  # رسالة رفض آمنة


def test_txt_callback_data_cannot_cross_conversations(tmp_path):
    # تغيير المعرّف في callback data لا يمنح وصولًا: التفويض server-side على المعرّف.
    other = {**CONV, "id": "B", "created_by_user_id": "someone-else"}
    ctx = _ctx(tmp_path, FakeClient(conv=other))
    _run_txt(ctx, CQ(_txt(ctx, "B")))
    assert ctx.bot.documents == []


class _MissingConvClient(FakeClient):
    """يرجّع `A` عادي لكن `B` مش موجودة؛ ويسجّل **كل** طلب بحث فعلي.

    `returned_ids` مش زينة: هو الدليل الحتمي على غياب الـfallback. لو المعالج حاول
    يقرأ `A` بعد فشل `B`، الطلب التاني هيظهر في القايمة دي والاختبار هيفشل.
    """

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.returned_ids = []

    async def get_conversations(self, ids):
        self.conv_calls += 1
        ids = list(ids)
        self.returned_ids.append(ids)
        if "B" in ids:
            return []
        return await super().get_conversations(ids)


# الأبجدية المعلَنة للرمز: `secrets.token_urlsafe` ⇒ base64url بلا حشو.
_TOKEN_ALPHABET = frozenset(
    string.ascii_letters + string.digits + "-_"
)
# بادئة النطاق `txt` — مقيسة فى `test_txt_payload_prefix_is_declared_scope` ومستخدمة هنا.
_TXT_PREFIX = "txt:"


def test_txt_ref_for_missing_conversation_cannot_fall_back(tmp_path):
    """مرجع `txt` لمحادثة غير موجودة ⇒ fail-closed بلا fallback وبلا تسليم ملف.

    **لماذا أُعيدت كتابة هذا الاختبار:** النسخة السابقة كانت تؤكّد `"B" not in payload`.
    وهو شرط **غير صالح احتماليًا**: الرمز `secrets.token_urlsafe(9)` = 12 حرفًا من
    `[A-Za-z0-9_-]` (64 رمزًا)، فاحتمال وجود الحرف `B` في رمز واحد = `1-(63/64)**12
    ≈ 17.22%` (نظريًا؛ والقياس الفعلي على 200,000 رمز: 17.27%). أي أن الاختبار كان يفشل
    عشوائيًا في ~17% من التشغيلات **مع أن العقد سليم**. عيّنة فشل حقيقية من هذه الجلسة:
    `'txt:ugB1GrEvCIlc'`.

    كان أيضًا يخلط بين **خصوصية المعرّف** (ألا يظهر `cid` في الحمولة) و**العقد الأمني**
    (ألا يُتاح وصول لبيانات محادثة أخرى). الأسئلة تحوّلت إلى تأكيدات حتمية على البنية
    والربط والسلوك، وخصوصية المعرّف صارت مقيسة في
    `test_txt_payload_length_independent_of_conversation_id_length`.
    """
    client = _MissingConvClient()
    ctx = _ctx(tmp_path, client)
    payload = _txt(ctx, "B")

    # 1) البادئة والنطاق: `txt:` واحد فقط، والرمز 12 حرفًا من الأبجدية المعلَنة.
    assert payload.startswith(_TXT_PREFIX)
    assert payload.count(":") == 1
    token = payload.removeprefix(_TXT_PREFIX)
    assert len(token) == callback_refs.TOKEN_LENGTH == 12
    assert len(token.encode("utf-8")) == 12  # ASCII ⇒ البايتات = الحروف (حد تيليجرام)
    assert all(ch in _TOKEN_ALPHABET for ch in token), f"token outside alphabet: {token!r}"

    # 2) الربط الصحيح في القاعدة: المالك + المحادثة B (لا A) + النطاق txt.
    row = ctx.bot_data["db"].lookup_callback_ref(token)
    assert row is not None
    assert row["conversation_id"] == "B"
    assert row["action_scope"] == "txt"
    assert int(row["telegram_id"]) == 1
    assert row["consumed_at"] is None  # لم يُستهلك قبل الضغط

    # 3) المحادثة المفقودة مرفوضة، بلا أي وصول upstream وبلا ملف.
    q = CQ(payload)
    _run_txt(ctx, q)
    assert ctx.bot.documents == []     # لا تسليم ملف
    assert ctx.bot.doc_chat_ids == []
    assert ctx.bot.messages            # رسالة رفض/فشل آمنة
    assert q.answered == 1
    assert client.conv_calls == 1      # محاولة بحث واحدة فقط (على B)
    assert client.exchange_calls == 0  # لا قراءة رد إطلاقًا

    # 4) **لا fallback**: الطلبات الفعلية على upstream هي `[["B"]]` فقط.
    assert client.returned_ids == [["B"]]

    # 5) fail-closed: رفض ظاهر للمستخدم، بلا أي تعديل رسالة يدّعي نجاحًا.
    #    مسار الرفض هنا يمرّ عبر `_safe_send_html` (رسالة جديدة) لا `_safe_edit`،
    #    فالتأكيد على الرسالة المُسلَّمة نفسها هو ما يراه المستخدم فعلًا.
    assert q.edits == []
    rejection_texts = [text for text, _pm in ctx.bot.messages]
    assert rejection_texts, "no user-visible rejection was delivered"
    assert any(t and ("مش موجود" in t or "تعذّر" in t or "جرّب" in t) for t in rejection_texts), rejection_texts


def test_txt_payload_prefix_is_declared_scope():
    """النطاق معلَن حرفيًا `txt` ومستخدم في بناء الكيبورد وفكّ الحمولة — نفس المصدر."""
    assert _TXT_PREFIX == "txt:"
    cbs = [
        b.callback_data
        for row in kb.conversation_actions("A", has_reply=True).inline_keyboard
        for b in row
    ]
    assert any(c and c.startswith(_TXT_PREFIX) for c in cbs)
    assert h._callback_token("txt:" + "a" * 12, "txt") == "a" * 12
    assert h._callback_token("txt:", "txt") is None


def test_txt_missing_conversation_ref_is_consumed_once(tmp_path):
    """المرجع يُستهلك حتى عند الفشل ⇒ لا إعادة استخدام ولا نداء upstream ثانٍ."""
    client = _MissingConvClient()
    ctx = _ctx(tmp_path, client)
    payload = _txt(ctx, "B")
    token = payload.removeprefix(_TXT_PREFIX)

    _run_txt(ctx, CQ(payload))
    row = ctx.bot_data["db"].lookup_callback_ref(token)
    assert row is not None and row["consumed_at"] is not None

    before = (client.conv_calls, client.exchange_calls)
    second = CQ(payload)
    _run_txt(ctx, second)
    assert second.edits[-1] == h._STATUS_REF_EXPIRED
    assert (client.conv_calls, client.exchange_calls) == before  # صفر نداءات إضافية
    assert ctx.bot.documents == []


@pytest.mark.parametrize(
    "raw_payload",
    ["txt:B", "txt:A", "txt:", "txt", "txt:" + "x" * 11, "txt:" + "x" * 13, "status:" + "x" * 12],
)
def test_txt_malformed_payload_never_reaches_upstream(tmp_path, raw_payload):
    """معرّف خام/حمولة فارغة/طول غير 12/نطاق مختلف ⇒ رفض محلي بلا أي نداء upstream."""
    client = FakeClient()
    ctx = _ctx(tmp_path, client)
    q = CQ(raw_payload)
    _run_txt(ctx, q)
    assert ctx.bot.documents == []
    assert client.conv_calls == 0
    assert client.exchange_calls == 0
    assert q.edits[-1] == h._STATUS_REF_EXPIRED


def test_txt_payload_length_independent_of_conversation_id_length(tmp_path):
    """خصوصية المعرّف مقيسة حتميًا: طول الحمولة ثابت (16 حرفًا) لأي `cid` من 1 إلى 64
    حرفًا، وبادئتها ثابتة، وباقيها رمز 12 حرفًا من الأبجدية المعلَنة ⇒ **لا يوجد موضع**
    في الحمولة يمكن أن يحمل الـ`cid`، لأن البادئة والطول معروفان مسبقًا.

    هذا هو البديل الحتمي الصحيح للشرط الاحتمالي `"B" not in payload`. المقياس هنا على
    **بنية** الحمولة، لا على احتمال ظهور حرف معيّن داخل رمز عشوائي.

    **تحذير مسجَّل من هذه المهمة:** النسخة الأولى من إعادة الكتابة استخدمت
    `assert cid not in token` — وهو **نفس الخطأ الاحتمالي القديم** (الحرف `"A"` ظهر داخل
    رمز عشوائي في تشغيل السويت الواسع). أُزيل عمدًا؛ لا يوجد أي تأكيد في هذا الملف يعتمد
    على غياب محتوى عشوائي. البديل الحتمي الوحيد الصحيح هو التحقق من **المعنى**: الرمز
    يربط بالـ`cid` عبر صف القاعدة (`lookup_callback_ref`)، لا عبر تضمينه نصًّا.
    """
    db = _ctx(tmp_path, FakeClient()).bot_data["db"]
    lengths = set()
    for cid in ("A", "B", "conv-1234", "x" * 64, "شات-عربي-طويل"):
        payload = cb_refs.txt_payload(db, cid, 1)
        lengths.add(len(payload))
        assert payload.startswith(_TXT_PREFIX)
        token = payload.removeprefix(_TXT_PREFIX)
        assert len(token) == 12
        assert all(ch in _TOKEN_ALPHABET for ch in token)
    # `txt:` (4) + رمز (12) = 16 حرفًا دائمًا، مستقلاً عن cid (و ≤ 64 بايت لتيليجرام).
    assert lengths == {16}
    assert 16 <= 64


def test_txt_missing_ref_fails_closed_without_upstream(tmp_path):
    client = FakeClient()
    ctx = _ctx(tmp_path, client)
    q = CQ("txt:missingtoken")
    _run_txt(ctx, q)
    assert ctx.bot.documents == []
    assert client.conv_calls == 0
    assert client.exchange_calls == 0
    assert q.edits[-1] == h._STATUS_REF_EXPIRED


def test_txt_raw_conversation_id_fails_closed(tmp_path):
    client = FakeClient()
    ctx = _ctx(tmp_path, client)
    q = CQ("txt:A")
    _run_txt(ctx, q)
    assert ctx.bot.documents == []
    assert client.conv_calls == 0
    assert client.exchange_calls == 0
    assert q.edits[-1] == h._STATUS_REF_EXPIRED


def test_txt_expired_ref_fails_closed_without_upstream(tmp_path):
    client = FakeClient()
    ctx = _ctx(tmp_path, client)
    payload = cb_refs.txt_payload(ctx.bot_data["db"], "A", 1, now=0.0)
    q = CQ(payload)
    _run_txt(ctx, q)
    assert ctx.bot.documents == []
    assert client.conv_calls == 0
    assert client.exchange_calls == 0
    assert q.edits[-1] == h._STATUS_REF_EXPIRED


def test_txt_replayed_ref_fails_closed_without_second_upstream(tmp_path):
    client = FakeClient(reply="ردي")
    ctx = _ctx(tmp_path, client)
    payload = _txt(ctx)
    first = CQ(payload)
    _run_txt(ctx, first)
    second = CQ(payload)
    _run_txt(ctx, second)
    assert len(ctx.bot.documents) == 1
    assert client.exchange_calls == 1
    assert second.edits[-1] == h._STATUS_REF_EXPIRED


def test_txt_raced_ref_fails_closed_without_upstream(tmp_path):
    client = FakeClient()
    ctx = _ctx(tmp_path, client)
    db = ctx.bot_data["db"]
    payload = _txt(ctx)
    db._conn.execute(
        "CREATE TRIGGER simulate_txt_race BEFORE UPDATE ON callback_refs "
        "BEGIN SELECT RAISE(IGNORE); END"
    )
    db._conn.commit()
    q = CQ(payload)
    _run_txt(ctx, q)
    assert ctx.bot.documents == []
    assert client.conv_calls == 0
    assert client.exchange_calls == 0
    assert q.edits[-1] == h._STATUS_REF_EXPIRED


def test_txt_foreign_owner_ref_is_denied_without_upstream(tmp_path):
    client = FakeClient()
    ctx = _ctx(tmp_path, client)
    payload = cb_refs.txt_payload(ctx.bot_data["db"], "A", 42)
    q = CQ(payload)
    _run_txt(ctx, q)
    assert ctx.bot.documents == []
    assert client.conv_calls == 0
    assert client.exchange_calls == 0
    assert q.edits[-1] == h._STATUS_REF_DENIED
    token = payload.split(":", 1)[1]
    assert ctx.bot_data["db"].lookup_callback_ref(token)["consumed_at"] is None


def test_txt_wrong_scope_ref_is_denied_without_upstream(tmp_path):
    client = FakeClient()
    ctx = _ctx(tmp_path, client)
    token = cb_refs.issue_ref(ctx.bot_data["db"], "status", "A", 1)
    q = CQ(f"txt:{token}")
    _run_txt(ctx, q)
    assert ctx.bot.documents == []
    assert client.conv_calls == 0
    assert client.exchange_calls == 0
    assert q.edits[-1] == h._STATUS_REF_DENIED
    assert ctx.bot_data["db"].lookup_callback_ref(token)["consumed_at"] is None


# ---------------------------------- 12. مرجع غير صالح/متشاهد/مش متاح
def test_txt_invalid_reference_refused(tmp_path):
    client = FakeClient(conv=None)
    ctx = _ctx(tmp_path, client)
    q = CQ("txt:not-a-valid-id")
    _run_txt(ctx, q)
    assert ctx.bot.documents == []
    assert client.conv_calls == 0
    assert client.exchange_calls == 0
    assert q.edits[-1] == h._STATUS_REF_EXPIRED


def test_txt_deleted_conversation_refused(tmp_path):
    ctx = _ctx(tmp_path, FakeClient())
    ctx.bot_data["db"].delete_conversation("A", "2026-01-01T00:00:00+00:00", remote_confirmed=True)
    _run_txt(ctx, CQ(_txt(ctx)))
    assert ctx.bot.documents == []
    assert ctx.bot.messages


# -------------------- 13. فشل قراءة القاعدة لا يُفسَّر كرد فاضي/محذوف
def test_txt_db_read_failure_fails_closed_no_document(tmp_path, monkeypatch):
    ctx = _ctx(tmp_path, FakeClient())
    db = ctx.bot_data["db"]

    def boom(_cid):
        raise RuntimeError("db down")

    monkeypatch.setattr(db, "is_deleted", boom)
    _run_txt(ctx, CQ(_txt(ctx)))
    assert ctx.bot.documents == []  # مفيش ملف فاضي/مضلّل
    assert ctx.bot.messages  # رفض آمن صريح


# ------------------------------------------- 14. فشل رفع المستند
def test_txt_upload_failure_reports_error_not_success(tmp_path):
    from telegram.error import TelegramError

    bot = TxtRecBot(fail_document=TelegramError("upload failed"))
    ctx = _ctx(tmp_path, FakeClient(reply="ردي"), bot=bot)
    _run_txt(ctx, CQ(_txt(ctx)))
    assert bot.documents == []  # ما ادّعيناش نجاح
    assert bot.messages  # رسالة خطأ عربي


def test_txt_upload_generic_exception_reports_error(tmp_path):
    bot = TxtRecBot(fail_document=RuntimeError("boom"))
    ctx = _ctx(tmp_path, FakeClient(reply="ردي"), bot=bot)
    _run_txt(ctx, CQ(_txt(ctx)))
    assert bot.documents == []
    assert bot.messages


# ---------------------------------------- 15. رد فاضي / مستند أكبر من الحد
def test_txt_empty_reply_no_document(tmp_path):
    ctx = _ctx(tmp_path, FakeClient(reply=""))
    _run_txt(ctx, CQ(_txt(ctx)))
    assert ctx.bot.documents == []
    assert [m[0] for m in ctx.bot.messages] == ["لسه مفيش رد للشات ده."]


def test_txt_none_reply_no_document(tmp_path):
    ctx = _ctx(tmp_path, FakeClient(reply=None))
    _run_txt(ctx, CQ(_txt(ctx)))
    assert ctx.bot.documents == []


def test_txt_oversized_document_refused_not_truncated(tmp_path, monkeypatch):
    monkeypatch.setattr(sender, "TELEGRAM_DOCUMENT_MAX_BYTES", 10)
    ctx = _ctx(tmp_path, FakeClient(reply="ب" * 100))
    _run_txt(ctx, CQ(_txt(ctx)))
    assert ctx.bot.documents == []  # مفيش ملف مقصوص
    assert ctx.bot.messages and "كبير" in ctx.bot.messages[0][0]


def test_send_text_document_raises_when_oversized(monkeypatch):
    monkeypatch.setattr(sender, "TELEGRAM_DOCUMENT_MAX_BYTES", 4)
    bot = TxtRecBot()
    with pytest.raises(TextDocumentTooLargeError):
        asyncio.run(send_text_document(99, "أكثر من أربعة", bot))
    assert bot.documents == []


def test_send_text_document_uploads_in_memory_utf8():
    bot = TxtRecBot()
    asyncio.run(send_text_document(99, "نص 🎉", bot))
    doc = bot.documents[0]
    assert doc.input_file_content == "نص 🎉".encode("utf-8")
    assert doc.filename == "reply.txt"
    assert bot.doc_chat_ids[0] == 99
    assert "reply_to_message_id" not in bot.doc_kwargs[0]  # مفيش ربط لما مفيش رسالة


# ---------------------------------- 16/17. النسخ والأزرار القائمة ما اتغيرتش
def test_copy_reply_behavior_unchanged(tmp_path):
    ctx = _ctx(tmp_path, FakeClient(reply="رد <b> & </b>"))
    payload = cb_refs.copy_payload(ctx.bot_data["db"], "A", 1)
    asyncio.run(h.copy_reply(_update(CQ(payload)), ctx))
    text = ctx.bot.messages[0][0]
    assert text.startswith("<pre>") and text.endswith("</pre>")
    assert "&lt;b&gt;" in text and "&amp;" in text
    assert ctx.bot.documents == []  # النسخ مش بيعمل ملف


def test_full_reply_behavior_unchanged(tmp_path):
    ctx = _ctx(tmp_path, FakeClient(reply="ب" * 5000))
    payload = cb_refs.full_payload(ctx.bot_data["db"], "A", 1)
    asyncio.run(h.full_reply(_update(CQ(payload)), ctx))
    assert len(ctx.bot.messages) == 2  # send_long يقسّم لقطعتين
    assert ctx.bot.documents == []


def test_existing_keyboard_buttons_preserved():
    cbs = [b.callback_data for row in kb.conversation_actions("A", has_reply=True, reply_cut=True).inline_keyboard for b in row]
    for expected in ("copy:A", "full:A", "list:0", "delete:A"):
        assert expected in cbs
    assert any(cb.startswith("status:") for cb in cbs)
    assert "open:A" not in cbs
    assert "cancelroute" not in cbs


def test_txt_button_registered_as_own_handler():
    import bot.app as app_module

    src = __import__("inspect").getsource(app_module.build_application)
    assert 'pattern=r"^txt:"' in src
    assert "handlers.send_reply_txt" in src


# -------------------------------- إضافي: فشل إجابة الكولباك مايوقفش التنزيل
def test_txt_callback_answer_failure_still_delivers(tmp_path):
    # OHB2-WP-02: الدوبل كان يرمي `RuntimeError` (نوع مش حقيقي من `q.answer`)؛ الكود القديم
    # كان بيلتقط `Exception` عمومًا فكان بيخفي عدم دقة الدوبل. `_safe_answer` بيلتقط
    # `(TelegramError, asyncio.TimeoutError)` بس (قرار المالك B)، و«Query is too old» نوعها
    # الحقيقي `BadRequest` (⊂ TelegramError) — زي باقي دوبلز المستودع وزي اختبار WP-02 المحدّد.
    # النيّة والتحقّقات زي ما هي: فشل الرد مايمنعش تسليم الملف.
    class FailingAnswerCQ(CQ):
        async def answer(self):
            raise BadRequest("Query is too old")

    ctx = _ctx(tmp_path, FakeClient(reply="ردي الكامل"))
    _run_txt(ctx, FailingAnswerCQ(_txt(ctx)))
    assert len(ctx.bot.documents) == 1
    assert ctx.bot.documents[0].input_file_content.decode("utf-8") == "ردي الكامل"
