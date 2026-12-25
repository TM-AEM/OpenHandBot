from bot.messages import (
    SANDBOX_ERROR,
    escape_html,
    format_conversation,
    get_status,
    is_terminal,
    pr_url,
    split_message,
    state_label,
)


def test_state_labels_arabic():
    assert state_label("finished") == "منتهي بنجاح ✅️"
    assert state_label("running") == "شغال 🟢"
    assert state_label(None) == ""
    assert state_label("weird") == ""
    assert state_label(SANDBOX_ERROR) == "خطأ في البيئة ❌️"
    # لا نعرض «غير معروف» في الواجهة.
    assert state_label("unknown") == ""


def test_state_label_of_get_status_never_leaks_raw_string():
    """مواقع العرض بتمرّر get_status(conv) ⇒ ترجمة عربية، والحالة الغائبة لا تُعرض."""
    assert state_label(get_status({})) == ""
    assert state_label(get_status({"execution_status": None})) == ""
    # حروف كبيرة ⇒ تُنزَّل ثم تُترجم.
    assert state_label(get_status({"execution_status": "FINISHED"})) == "منتهي بنجاح ✅️"
    # sandbox_status ∈ {ERROR, MISSING} ⇒ خطأ في البيئة.
    assert state_label(get_status({"execution_status": "running", "sandbox_status": "ERROR"})) == "خطأ في البيئة ❌️"
    assert state_label(get_status({"execution_status": "running", "sandbox_status": "MISSING"})) == "خطأ في البيئة ❌️"


def test_format_conversation_uses_normalized_status():
    """DEF-009: `format_conversation`/`format_conversation_view` يعرضان الحالة المعيارية."""
    conv = {"title": "t", "selected_repository": "o/r", "execution_status": "FINISHED"}
    assert "الحالة: منتهي بنجاح ✅️" in format_conversation(conv, None)
    view, _ = format_conversation_view(conv, None, None)
    assert "الحالة: منتهي بنجاح ✅️" in view
    # sandbox ERROR يتفوّق على execution_status في العرض.
    err = {"title": "t", "execution_status": "running", "sandbox_status": "ERROR"}
    assert "الحالة: خطأ في البيئة ❌️" in format_conversation(err, None)
    assert format_conversation(conv, None).rstrip().endswith("الحالة: منتهي بنجاح ✅️")
    assert view.rstrip().endswith("الحالة: منتهي بنجاح ✅️")


def test_get_status_is_the_single_canonical_derivation():
    # sandbox_status ∈ {ERROR, MISSING} ⇒ sandbox_error (بأي حالة أحرف)، وإلا execution_status.
    assert get_status({"execution_status": "finished"}) == "finished"
    assert get_status({"execution_status": "RUNNING"}) == "running"
    assert get_status({"execution_status": "finished", "sandbox_status": "ERROR"}) == SANDBOX_ERROR
    assert get_status({"execution_status": "finished", "sandbox_status": "MISSING"}) == SANDBOX_ERROR
    assert get_status({"execution_status": "running", "sandbox_status": "RUNNING"}) == "running"
    assert get_status({}) == "unknown"


def test_is_terminal_includes_sandbox_error():
    for s in ("finished", "error", "stuck", "waiting_for_confirmation", SANDBOX_ERROR):
        assert is_terminal(s)
    for s in ("running", "idle", "paused", None, "unknown"):
        assert not is_terminal(s)


def test_split_short_unchanged():
    assert split_message("مرحبا") == ["مرحبا"]


def test_split_long_respects_limit():
    text = ("سطر " * 2000).strip()
    parts = split_message(text, limit=100)
    assert all(len(p) <= 100 for p in parts)
    # النص كامل بلا فقد (بما فيه السطور الجديدة).
    assert "".join(parts) == text


def test_split_prefers_newline_boundary():
    text = "a" * 50 + "\n" + "b" * 50
    parts = split_message(text, limit=60)
    assert parts[0] == "a" * 50


def test_split_is_lossless_with_newlines():
    # النص القديم كان بيرمي السطور الجديدة عند الحد (lstrip) — دلوقتي لازم يتّحفظ.
    text = "aaa\n\nbbb"
    parts = split_message(text, limit=4)
    assert "".join(parts) == text
    assert all(len(p) <= 4 for p in parts)


def test_split_handles_long_unbroken_text():
    text = "x" * 250
    parts = split_message(text, limit=100)
    assert "".join(parts) == text
    assert all(len(p) <= 100 for p in parts)
    assert [len(p) for p in parts] == [100, 100, 50]


def test_format_conversation_is_raw_text():
    conv = {"title": "<b>hack</b>", "selected_repository": "x/y", "execution_status": "running"}
    out = format_conversation(conv, "رد <س>")
    assert "<b>hack</b>" in out
    assert "شغال" in out
    assert "رد <س>" in out


def test_escape_html_neutralizes_markup():
    assert escape_html("<b>&</b>") == "&lt;b&gt;&amp;&lt;/b&gt;"
    assert escape_html("رد <س>") == "رد &lt;س&gt;"


def _html_unescape(text: str) -> str:
    import html

    return html.unescape(text)


def test_split_message_handles_html_escaping_correctly():
    # نص طويل فيه < و > و & — بعد التهريب بيتحوّل لكيانات، وطول تيليجرام بيتقاس
    # على النص بعد فك الكيانات (raw)، فالحد لازم يتطبق على الـ raw.
    raw = ("a<b>&c " * 1000).strip()
    parts = split_message(raw)
    assert "".join(parts) == raw  # مفيش فقد
    for part in parts:
        escaped = escape_html(part)
        # الـ HTML source مفكوك بيرجّع نفس النص، وطوله جوه حد تيليجرام.
        assert _html_unescape(escaped) == part
        assert len(_html_unescape(escaped)) <= 4096


def test_split_message_handles_unicode_and_emoji():
    # عربي + إيموجي غير BMP + markup. حد تيليجرام بيتقاس بعد فك الكيانات أي بطول
    # النص الخام (code points)، والإيموجي غير BMP بيتحسب نقطة واحدة مش وحدتين.
    # إحنا مابنستخدمش MessageEntity offsets (مفيش entities)، فمفيش حسابات UTF-16.
    mixed = ("😀 مرحبا <b> " * 800).strip()
    parts = split_message(mixed)
    assert "".join(parts) == mixed  # ترتيب ومحتوى كامل بلا فقد
    for part in parts:
        decoded = _html_unescape(escape_html(part))
        assert decoded == part  # الـ HTML source صالح وبيفكّ لنفس النص
        assert len(decoded) <= 4096

    # سلسلة إيموجي متصلة طويلة تتقسّم بأمان وبلا فقد.
    emoji = "😀" * 5000
    emoji_parts = split_message(emoji)
    assert "".join(emoji_parts) == emoji
    assert all(len(p) <= 4096 for p in emoji_parts)


def test_pr_url_handles_list_and_scalar():
    assert pr_url({"selected_repository": "x/y", "pr_number": [1]}) == "https://github.com/x/y/pull/1"
    assert pr_url({"selected_repository": "x/y", "pr_number": 7}) == "https://github.com/x/y/pull/7"
    assert pr_url({"selected_repository": "x/y", "pr_number": []}) is None
    assert pr_url({"selected_repository": "x/y"}) is None
    assert pr_url({"pr_number": [1]}) is None


def test_format_conversation_includes_pr_link():
    conv = {"title": "t", "selected_repository": "x/y", "pr_number": [3]}
    out = format_conversation(conv, None)
    assert "https://github.com/x/y/pull/3" in out


# =====================================================================
# TASK 55 (المرحلة B): truncate + format_conversation_view
# =====================================================================
from bot.messages import (  # noqa: E402
    PREVIEW_CHARS_PER_LINE,
    PREVIEW_PROMPT_LINES,
    PREVIEW_REPLY_LINES,
    TELEGRAM_LIMIT,
    format_conversation_view,
)

FOOTER = ""  # إرشاد التوجيه اتشال من رسالة فتح الشات.


# OHB2-CHAT-DASHBOARD-COMPACT-PREVIEW-REMEDIATION: دالة `truncate` القديمة
# (قص بعدد الحروف) اتشالت — كانت مستخدمة بس في عرض الشات — وحلّت محلها معاينة
# أسطر مرئية (`_preview_text` بحدود البرومبت/الرد). اختبارات المعاينة في
# tests/test_conversation_dashboard_preview.py.


def test_view_without_user_text():
    conv = {"title": "شات", "execution_status": "running"}
    out, cut = format_conversation_view(conv, None, "رد")
    assert "شات" in out and "شغال" in out
    assert "رد الـ agent:" in out
    assert "رد" in out
    assert "آخر برومت" not in out  # مفيش برومت ⇒ مفيش بلوك
    assert cut is False


def test_view_with_user_text_and_short_reply():
    conv = {"title": "شات", "execution_status": "finished"}
    out, cut = format_conversation_view(conv, "برومتي", "ردي")
    assert "آخر برومت منك:" in out and "برومتي" in out
    assert "رد الـ agent:" in out and "ردي" in out
    assert cut is False


def test_view_reply_none_shows_placeholder():
    conv = {"title": "شات", "execution_status": "running"}
    out, cut = format_conversation_view(conv, "برومتي", None)
    assert "لسه مفيش رد." in out
    assert cut is False


def test_view_long_reply_is_cut():
    conv = {"title": "شات", "execution_status": "finished"}
    out, cut = format_conversation_view(conv, None, "ر" * 5000)
    assert cut is True
    # معاينة الرد محصورة بخمسة أسطر مرئية كحد أقصى، فالناتج قصير مهما طال الأصل.
    assert len(out) < 2000
    assert "…" in out


def test_view_long_prompt_is_truncated():
    conv = {"title": "شات", "execution_status": "running"}
    out, _ = format_conversation_view(conv, "ب" * 5000, None)
    # معاينة البرومت محصورة بسطرين مرئيين (مش النص الكامل)، والحالة تحتها ظاهرة.
    assert out.count("ب") <= PREVIEW_PROMPT_LINES * PREVIEW_CHARS_PER_LINE
    assert "…" in out
    assert out.rstrip().endswith("الحالة: شغال 🟢")


def test_view_very_long_title_stays_within_limit_with_footer():
    # عنوان طويل جداً يفعّل تصغير حد الرد؛ الإجمالي + الذيل لازم ≤ 4096.
    conv = {"title": "ع" * 3300, "execution_status": "running"}
    out, _ = format_conversation_view(conv, None, "ر" * 5000)
    assert len(out) + len(FOOTER) <= TELEGRAM_LIMIT


def test_view_reply_preview_five_lines_even_with_large_header():
    # OHB2-CHAT-DASHBOARD-AGENT-REPLY-FIVE-LINES-REMEDIATION: معاينة الرد خمسة
    # أسطر مرئية كحد أقصى دايمًا (والبرومبت لسه سطرين كما كان)، والحالة تحتها
    # ظاهرة دائمًا ولا تدخل في ميزانية الأسطر.
    conv = {"title": "ع" * 100, "execution_status": "running"}
    out, cut = format_conversation_view(conv, None, "ر" * 5000)
    assert cut is True
    assert PREVIEW_REPLY_LINES * PREVIEW_CHARS_PER_LINE >= out.count("ر") >= 200
    assert out.rstrip().endswith("الحالة: شغال 🟢")
    assert len(out) <= TELEGRAM_LIMIT


def test_view_long_title_and_prompt_stay_within_limit():
    # عنوان + برومت + رد طويلين جداً ⇒ العنوان بيتقص عشان الضمان ≤4096،
    # والمعاينات محصورة بحدودها (سطران للبرومبت، خمسة للرد)، والحالة آخر سطر ظاهرة دائمًا.
    conv = {"title": "ع" * 6000, "execution_status": "running", "selected_repository": "o/r"}
    out, cut = format_conversation_view(conv, "ب" * 6000, "ر" * 6000)
    assert len(out) + len(FOOTER) <= TELEGRAM_LIMIT
    assert cut is True
    assert out.count("ر") >= 80
    assert out.rstrip().endswith("الحالة: شغال 🟢")
