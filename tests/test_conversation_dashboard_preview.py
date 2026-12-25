"""OHB2-CHAT-DASHBOARD-COMPACT-PREVIEW-REMEDIATION — معاينة الداشبورد المدمجة.

عقد عرض الشات (المصدر الوحيد: `bot.messages.format_conversation_view` عبر
`bot.keyboards.conversation_view_text`، للفتح الصريح والتحديث التلقائي معًا):
- آخر برومبت في بلوك اقتباس (`<blockquote>`) بمعاينة ≤ سطرين مرئيين + «…».
- آخر رد في بلوك اقتباس منفصل بحد خمسة أسطر مرئية («…» عند تجاوزها).
- سطر الحالة (`الحالة: ...` من `get_status`/`state_label`) **مباشرة تحت** اقتباس
  الرد وبره أي بلوك — دائم الظهور (حتى لو الحالة غير متاحة: «غير متاحة حاليًا»)،
  ولا يتأثر أبدًا بقصّ المعاينة.
- الأصول الكاملة لا تتغير: القص على مقطع معروض فقط، والنصوص الأصلية محفوظة.

سطر «مرئي» يُقدَّر بـ `PREVIEW_CHARS_PER_LINE` حرفًا (نفس تقدير الباني).
"""
import asyncio
import copy
import re
from types import SimpleNamespace

import pytest

import bot.handlers as h
from bot import keyboards as kb
from bot.messages import (
    PREVIEW_CHARS_PER_LINE,
    PREVIEW_PROMPT_LINES,
    PREVIEW_REPLY_LINES,
    TELEGRAM_LIMIT,
    _preview_text,
    format_conversation_view,
)
from bot.refresh import view_fingerprint

RUNNING = {"title": "شات", "execution_status": "running"}


def _blocks(text: str) -> list[str]:
    return re.findall(r"<blockquote>(.*?)</blockquote>", text, flags=re.S)


def _visual_lines(text: str) -> int:
    """تقدير مستقل لعدد الأسطر المرئية بنفس قاعدة الباني (45 حرفًا/سطر)."""
    return sum(
        max(1, -(-len(line) // PREVIEW_CHARS_PER_LINE)) for line in text.split("\n")
    )


def _markup():
    return kb.conversation_actions(
        "c1", has_reply=True, reply_cut=False, refs=lambda family: "probe-ref"
    )


# --------------------------------------------------------------------------- #
# 1) برومبت ورد قصيران: كاملين في الاقتباس، بلا قص
# --------------------------------------------------------------------------- #
def test_short_prompt_and_response_full_in_quotes_no_cut():
    text, cut = format_conversation_view(RUNNING, "صلّح الباج", "تم الإصلاح")
    blocks = _blocks(text)
    assert blocks == ["صلّح الباج", "تم الإصلاح"]
    assert "…" not in text
    assert cut is False


# --------------------------------------------------------------------------- #
# 2) برومبت طويل ⇒ سطران مرئيان كحد أقصى + «…»
# --------------------------------------------------------------------------- #
def test_long_multiline_prompt_truncated_to_two_visual_lines():
    prompt = "السطر الأول\nالسطر الثاني\nالسطر الثالث\nالسطر الرابع"
    text, _ = format_conversation_view(RUNNING, prompt, "رد")
    block = _blocks(text)[0]
    assert _visual_lines(block) <= PREVIEW_PROMPT_LINES
    assert block.endswith("…")
    assert "السطر الأول" in block
    assert "السطر الثالث" not in block


def test_long_single_line_prompt_truncated_to_two_visual_lines():
    text, _ = format_conversation_view(RUNNING, "ب" * 5000, "رد")
    block = _blocks(text)[0]
    assert _visual_lines(block) <= PREVIEW_PROMPT_LINES
    assert block.endswith("…")
    assert block.count("ب") <= PREVIEW_PROMPT_LINES * PREVIEW_CHARS_PER_LINE


# --------------------------------------------------------------------------- #
# 3) رد طويل ⇒ خمسة أسطر مرئية + «…» وreply_cut=True (زر «عرض كامل»)
# --------------------------------------------------------------------------- #
def test_long_response_truncated_to_five_visual_lines_and_cut_flag():
    text, cut = format_conversation_view(RUNNING, "برومبت", "ر" * 5000)
    block = _blocks(text)[1]
    assert _visual_lines(block) <= PREVIEW_REPLY_LINES
    assert block.endswith("…")
    assert cut is True


# --------------------------------------------------------------------------- #
# 4) الاتنين طوال ⇒ كل بلوك مقصوص باستقلالية
# --------------------------------------------------------------------------- #
def test_both_long_truncated_independently():
    prompt = "\n".join(f"برومبت سطر {i}" for i in range(5))
    reply = "\n".join(f"رد سطر {i}" for i in range(7))
    text, cut = format_conversation_view(RUNNING, prompt, reply)
    first, second = _blocks(text)
    assert _visual_lines(first) <= PREVIEW_PROMPT_LINES and first.endswith("…")
    assert _visual_lines(second) <= PREVIEW_REPLY_LINES and second.endswith("…")
    assert "رد سطر 4" in second and "رد سطر 5" not in second
    assert cut is True


# --------------------------------------------------------------------------- #
# 5) الحالة مباشرة تحت اقتباس الرد، بره البلوك، آخر سطر
# --------------------------------------------------------------------------- #
def test_status_immediately_below_response_quote():
    text, _ = format_conversation_view(RUNNING, "برومبت", "رد")
    quote_end = text.rindex("</blockquote>") + len("</blockquote>")
    status_at = text.index("الحالة:")
    assert text[quote_end:status_at] == "\n\n"
    assert text.rstrip().endswith("الحالة: شغال 🟢")
    # البرومبت قبل الرد زمنيًا في العرض، ولا حالة جوه أي اقتباس.
    assert text.index("آخر برومت منك:") < text.index("<blockquote>")
    assert all("الحالة:" not in block for block in _blocks(text))


# --------------------------------------------------------------------------- #
# 6) الحالة تصمد عبر إعادة بناء التحديث التلقائي (نفس الباني + بصمة ثابتة)
# --------------------------------------------------------------------------- #
def test_status_survives_refresh_rebuild_and_fingerprint_stable():
    conv = dict(RUNNING)
    first, _ = kb.conversation_view_text(conv, "برومبت", "رد", conversation_id="c1")
    # محاكاة دورة تحديث: إعادة بناء من نفس حالة المزود ⇒ نفس النص والبصمة ⇒
    # الـ refresh يلاقي «بلا تغيير» فما يعدّلش، والحالة تفضل ظاهرة كما هي.
    second, _ = kb.conversation_view_text(conv, "برومبت", "رد", conversation_id="c1")
    assert first == second
    assert "الحالة: شغال 🟢" in second
    assert view_fingerprint(first, _markup()) == view_fingerprint(second, _markup())


# --------------------------------------------------------------------------- #
# 7) الحالة تصمد عبر دورة تعديل/استبدال (تغيّر حالة المزود)
# --------------------------------------------------------------------------- #
def test_status_survives_edit_replacement_cycle():
    conv = dict(RUNNING)
    before, _ = kb.conversation_view_text(conv, "برومبت", "لسه بيشتغل", conversation_id="c1")
    assert before.rstrip().endswith("الحالة: شغال 🟢")
    # Edit cycle: نفس الباني يعيد البناء من حالة المزود الجديدة عند كل تحديث.
    conv["execution_status"] = "finished"
    after, _ = kb.conversation_view_text(conv, "برومبت", "خلص", conversation_id="c1")
    assert after.rstrip().endswith("الحالة: منتهي بنجاح ✅️")
    assert "شغال 🟢" not in after
    # المعاينات نفسها ما اتأثرتش بتبديل الحالة.
    assert _blocks(before)[0] == _blocks(after)[0] == "برومبت"


# --------------------------------------------------------------------------- #
# 8) برومبت غائب + رد وحالة ظاهرين
# --------------------------------------------------------------------------- #
def test_missing_prompt_response_and_status_visible():
    text, cut = format_conversation_view(RUNNING, None, "رد موجود")
    assert "آخر برومت منك:" not in text
    assert _blocks(text) == ["رد موجود"]
    assert text.rstrip().endswith("الحالة: شغال 🟢")
    assert cut is False


# --------------------------------------------------------------------------- #
# 9) برومبت حاضر + رد غائب ⇒ بديل «لسه مفيش رد.» والحالة ظاهرة تحتها
# --------------------------------------------------------------------------- #
def test_prompt_present_response_missing_status_visible():
    text, cut = format_conversation_view(RUNNING, "برومتي", None)
    assert _blocks(text) == ["برومتي", "لسه مفيش رد."]
    assert text.rstrip().endswith("الحالة: شغال 🟢")
    assert cut is False


# --------------------------------------------------------------------------- #
# 10) حالة فارغة/غير متاحة ⇒ سطر صريح، لا حذف صامت ولا اختراع حالة
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize(
    "conv",
    [
        {"title": "شات"},
        {"title": "شات", "execution_status": None},
        {"title": "شات", "execution_status": "weird"},
        {"title": "شات", "execution_status": {"bad": 1}},
        {"title": "شات", "execution_status": ["running"]},
        {"title": "شات", "execution_status": 123},
    ],
    ids=["absent", "none", "unrecognized", "unhashable-dict", "list", "int"],
)
def test_unavailable_status_explicit_never_omitted(conv):
    text, _ = format_conversation_view(conv, "برومبت طويل هنا", "رد هنا برضه")
    quote_end = text.rindex("</blockquote>") + len("</blockquote>")
    status_at = text.index("الحالة:")
    assert text[quote_end:status_at] == "\n\n"
    assert text.rstrip().endswith("الحالة: غير متاحة حاليًا")
    assert "unknown" not in text
    assert "غير معروف" not in text


# --------------------------------------------------------------------------- #
# 11) انتقالات حقيقية: running ← finished (من مصدر المزود نفسه)
# --------------------------------------------------------------------------- #
def test_running_to_finished_transition_reflected():
    running_text, _ = format_conversation_view(RUNNING, "ب", "ر")
    finished_text, _ = format_conversation_view(
        {"title": "شات", "execution_status": "finished"}, "ب", "ر"
    )
    assert running_text.rstrip().endswith("الحالة: شغال 🟢")
    assert finished_text.rstrip().endswith("الحالة: منتهي بنجاح ✅️")
    # لا فرق غير سطر الحالة.
    assert running_text.replace("شغال 🟢", "X") == finished_text.replace("منتهي بنجاح ✅️", "X")


# --------------------------------------------------------------------------- #
# 12) حالة فشل وخطأ بيئة
# --------------------------------------------------------------------------- #
def test_failed_and_sandbox_error_statuses():
    failed, _ = format_conversation_view(
        {"title": "شات", "execution_status": "error"}, "ب", "ر"
    )
    assert failed.rstrip().endswith("الحالة: خطأ ❌️")
    sandbox, _ = format_conversation_view(
        {"title": "شات", "execution_status": "running", "sandbox_status": "ERROR"},
        "ب",
        "ر",
    )
    assert sandbox.rstrip().endswith("الحالة: خطأ في البيئة ❌️")


# --------------------------------------------------------------------------- #
# 13) محارف تيليجرام الخاصة: تهريب صحيح، بلا تهريب مزدوج، بلا وسوم من المحتوى
# --------------------------------------------------------------------------- #
def test_special_chars_escaped_without_double_escape_or_injected_tags():
    text, _ = format_conversation_view(
        {"title": "شات <x>", "execution_status": "finished"},
        'برومبت <script> & "اقتباس"',
        "رد <b>عريض</b> & <i>مائل</i>",
    )
    assert "&lt;script&gt;" in text
    assert "&lt;b&gt;عريض&lt;/b&gt;" in text
    assert "&lt;i&gt;مائل&lt;/i&gt;" in text
    assert "&amp;" in text
    assert "<script>" not in text and "<b>" not in text and "<i>" not in text
    assert "&amp;amp;" not in text and "&amp;lt;" not in text  # مفيش تهريب مزدوج
    assert text.count("<blockquote>") == 2
    assert text.count("</blockquote>") == 2
    assert "شات &lt;x&gt;" in text  # العنوان كمان مهرب في الباني


# --------------------------------------------------------------------------- #
# 14) عربي/RTL متعدد الأسطر محفوظ كما هو (داخل حدود المعاينة)
# --------------------------------------------------------------------------- #
def test_arabic_rtl_multiline_preserved():
    prompt = "لو سمحت راجع ملف تسجيل الدخول\nوصلّح خطأ الجلسة المنتهية"
    reply = "تمت المراجعة والإصلاح\nالسبب كان انتهاء صلاحية التوكن"
    text, cut = format_conversation_view(RUNNING, prompt, reply)
    assert _blocks(text) == [prompt, reply]
    assert cut is False


# --------------------------------------------------------------------------- #
# 15) حدود الأسطر: قص عند حد السطر بالضبط، CRLF، وفارغ
# --------------------------------------------------------------------------- #
def test_preview_line_boundaries():
    # وضع البرومبت (سطران) — بلا تغيير عن المهمة السابقة.
    assert _preview_text("أول\nثاني", PREVIEW_PROMPT_LINES) == ("أول\nثاني", False)
    preview, cut = _preview_text("أول\nثاني\nثالث", PREVIEW_PROMPT_LINES)
    assert cut is True and preview.endswith("…")
    assert "أول" in preview and "ثاني" in preview and "ثالث" not in preview
    assert _visual_lines(preview) <= PREVIEW_PROMPT_LINES
    # وضع الرد (خمسة أسطر) — نفس القواعد بحد الخمسة.
    five = "\n".join(["أ", "ب", "ج", "د", "هـ"])
    assert _preview_text(five, PREVIEW_REPLY_LINES) == (five, False)
    preview, cut = _preview_text(five + "\nو", PREVIEW_REPLY_LINES)
    assert cut is True and preview.endswith("…")
    assert _visual_lines(preview) <= PREVIEW_REPLY_LINES
    # سطر واحد بطول خمسة أسطر مرئية بالضبط (225) ⇒ بلا قص؛ 226 ⇒ قص وبقاء خمسة.
    exact = "x" * (PREVIEW_REPLY_LINES * PREVIEW_CHARS_PER_LINE)
    assert _preview_text(exact, PREVIEW_REPLY_LINES) == (exact, False)
    over = "x" * (PREVIEW_REPLY_LINES * PREVIEW_CHARS_PER_LINE + 1)
    preview, cut = _preview_text(over, PREVIEW_REPLY_LINES)
    assert cut is True and preview.endswith("…")
    assert _visual_lines(preview) <= PREVIEW_REPLY_LINES
    # CRLF تُطبَّع، والفارغ/المسافات ⇒ ("", False) في الوضعين.
    assert _preview_text("أ\r\nب", PREVIEW_REPLY_LINES) == ("أ\nب", False)
    assert _preview_text(None, PREVIEW_REPLY_LINES) == ("", False)
    assert _preview_text("   \n  ", PREVIEW_PROMPT_LINES) == ("", False)


# --------------------------------------------------------------------------- #
# 16) عقد التنقل: reply_cut بيتحدد من قصّ المعاينة (زر «عرض كامل»)
# --------------------------------------------------------------------------- #
def test_reply_cut_contract_for_navigation():
    _, short_cut = kb.conversation_view_text(RUNNING, "ب", "رد قصير", conversation_id="c1")
    _, five_line_cut = kb.conversation_view_text(
        RUNNING, "ب", "ر" * 150, conversation_id="c1"
    )
    _, long_cut = kb.conversation_view_text(RUNNING, "ب", "ر" * 500, conversation_id="c1")
    assert short_cut is False
    assert five_line_cut is False  # 150 حرفًا = ضمن أسطر الرد الخمسة المرئية
    assert long_cut is True


# --------------------------------------------------------------------------- #
# 17) القصّ لا يمسّ الأصول: dict المحادثة والنصوص الأصلية بلا تغيير
# --------------------------------------------------------------------------- #
def test_truncation_never_modifies_originals():
    conv = {"title": "شات", "execution_status": "running", "selected_repository": "o/r"}
    snapshot = copy.deepcopy(conv)
    prompt = "ب" * 5000
    reply = "ر" * 5000
    format_conversation_view(conv, prompt, reply)
    assert conv == snapshot
    assert prompt == "ب" * 5000
    assert reply == "ر" * 5000


# --------------------------------------------------------------------------- #
# 18) أطوال عدائية ⇒ ≤ حد تيليجرام، الحالة آخر سطر، وسوم متوازنة
# --------------------------------------------------------------------------- #
def test_adversarial_lengths_within_telegram_limit_and_footer_last():
    conv = {
        "title": "<" * 6000,
        "execution_status": "running",
        "selected_repository": "o/" + "r" * 6000,
    }
    text, cut = format_conversation_view(conv, "&" * 6000, "<" * 6000)
    assert len(text) <= TELEGRAM_LIMIT
    assert text.rstrip().endswith("الحالة: شغال 🟢")
    assert text.count("<blockquote>") == text.count("</blockquote>") == 2
    assert "&lt;" * 10 in text  # محتوى `<` مهرب مش وسم خام
    assert cut is True


# --------------------------------------------------------------------------- #
# 19) ملاحظة المعرّف الطويل مهربّة (نص العرض HTML جاهز) وبعد سطر الحالة
# --------------------------------------------------------------------------- #
def test_long_id_note_escaped_in_html_ready_text():
    cid = "&" * 60
    text, _ = kb.conversation_view_text(RUNNING, "ب", "ر", conversation_id=cid)
    assert ("&" * 60) not in text
    assert "&amp;" in text
    assert "الحالة: شغال 🟢" in text


# --------------------------------------------------------------------------- #
# 20) عقد التسليم: html_ready يمرّر النص كما هو بلا تهريب مزدوج؛
#     والافتراضي (نص خام لباقي الشاشات) لسه بيتهرّب
# --------------------------------------------------------------------------- #
class _CaptureQuery:
    def __init__(self):
        self.sent_text = None
        self.message = SimpleNamespace(chat_id=1, message_id=2)

    async def edit_message_text(self, text, **kwargs):
        self.sent_text = text


def test_delivery_html_ready_passes_through_without_double_escape():
    view_text, _ = format_conversation_view(RUNNING, "برومبت <x>", "رد <y>")
    query = _CaptureQuery()
    assert asyncio.run(h._edit_or_send(query, view_text, 1, None, html_ready=True)) is True
    assert query.sent_text == view_text
    assert "<blockquote>" in query.sent_text
    # الافتراضي لباقي الرسايل الخام: التهريب كما كان.
    raw_query = _CaptureQuery()
    assert asyncio.run(h._edit_or_send(raw_query, "نص <b>", 1, None)) is True
    assert raw_query.sent_text == "نص &lt;b&gt;"


# --------------------------------------------------------------------------- #
# OHB2-CHAT-DASHBOARD-AGENT-REPLY-FIVE-LINES-REMEDIATION
# --------------------------------------------------------------------------- #
def test_user_prompt_remains_exactly_unchanged():
    """البرومبت كما هو بالضبط: حد السطرين الحالي لم يتغير في هذه المهمة."""
    prompt = "السطر الأول\nالسطر الثاني\nالسطر الثالث"
    text, _ = format_conversation_view(RUNNING, prompt, "رد")
    assert _blocks(text)[0] == "السطر الأول\nالسطر الثاني …"
    # برومبت قصير يظهر كاملًا كما هو.
    short, _ = format_conversation_view(RUNNING, "برومبت قصير", "رد")
    assert _blocks(short)[0] == "برومبت قصير"
    # بلوك البرومبت مستقل عن تغيّر الرد والحالة (لم يُمسّ بخمسة أسطر الرد).
    other, _ = format_conversation_view(
        {"title": "شات", "execution_status": "finished"}, prompt, "رد تاني خالص"
    )
    assert _blocks(other)[0] == _blocks(text)[0]


def test_agent_response_one_line():
    text, cut = format_conversation_view(RUNNING, "برومبت", "رد من سطر واحد")
    assert _blocks(text)[1] == "رد من سطر واحد"
    assert cut is False


def test_agent_response_exactly_five_lines_no_truncation():
    reply = "\n".join(f"سطر الرد {i}" for i in range(1, 6))
    text, cut = format_conversation_view(RUNNING, "برومبت", reply)
    block = _blocks(text)[1]
    assert block == reply
    assert "…" not in block
    assert _visual_lines(block) == PREVIEW_REPLY_LINES
    assert cut is False


def test_agent_response_six_lines_truncated_to_five():
    lines = [f"سطر الرد {i}" for i in range(1, 8)]
    text, cut = format_conversation_view(RUNNING, "برومبت", "\n".join(lines))
    block = _blocks(text)[1]
    assert _visual_lines(block) <= PREVIEW_REPLY_LINES
    assert block.endswith("…")
    assert "سطر الرد 5" in block
    assert "سطر الرد 6" not in block
    assert cut is True


def test_truncation_marker_stays_within_five_lines():
    # خمس أسطر ممتلئة بالضبط + سادس: العلامة «…» داخل ميزانية الخمسة لا سادسًا.
    reply = "\n".join(["y" * PREVIEW_CHARS_PER_LINE] * 5 + ["سادس"])
    text, cut = format_conversation_view(RUNNING, "برومبت", reply)
    block = _blocks(text)[1]
    assert cut is True
    assert block.endswith("…")
    assert _visual_lines(block) <= PREVIEW_REPLY_LINES


def test_status_not_counted_toward_five_line_budget():
    reply = "\n".join(f"سطر {i}" for i in range(1, 6))  # خمسة أسطر بالضبط
    text, _ = format_conversation_view(RUNNING, "برومبت", reply)
    block = _blocks(text)[1]
    assert _visual_lines(block) == 5  # كاملة، والحالة لم تُقتطع منها أبدًا
    quote_end = text.rindex("</blockquote>") + len("</blockquote>")
    assert text[quote_end:text.index("الحالة:")] == "\n\n"
    assert text.rstrip().endswith("الحالة: شغال 🟢")


def test_full_response_button_present_when_reply_cut():
    markup = kb.conversation_actions(
        "c1", has_reply=True, reply_cut=True, refs=lambda family: "probe-ref"
    )
    texts = [b.text for row in markup.inline_keyboard for b in row]
    assert kb.FULL_REPLY in texts  # «عرض كامل» — الوصول للرد الأصلي الكامل


def test_arabic_five_line_response_preserved_verbatim():
    reply = (
        "الخطوة الأولى: فحص السجلات\n"
        "الخطوة الثانية: تحديد السبب\n"
        "الخطوة الثالثة: تطبيق الإصلاح\n"
        "الخطوة الرابعة: إعادة الاختبار\n"
        "الخطوة الخامسة: التأكد من النتيجة"
    )
    text, cut = format_conversation_view(RUNNING, "برومبت", reply)
    assert _blocks(text)[1] == reply
    assert cut is False
