"""نصوص عربي + تقسيم الرسايل الطويلة عند حد تيليجرام."""
from __future__ import annotations

TELEGRAM_LIMIT = 4096
MAX_PARTS = 3
# TASK 55 (المرحلة B): حدود معاينة العرض الخفيف + هامش أمان لتنسيق تيليجرام.
PROMPT_PREVIEW = 300
REPLY_PREVIEW = 800
FOOTER_RESERVE = 250  # هامش أمان (مفيش ذيل توجيه بعد إزالة الميزة)
_REPLY_LABEL = "\n\nرد الـ agent:\n"
_NO_REPLY = "لسه مفيش رد."
_REPLY_MIN = 200
_ELLIPSIS = " …"

# حالة نهائية خاصة بفشل بيئة التنفيذ (مش من execution_status؛ مشتقة من sandbox_status).
SANDBOX_ERROR = "sandbox_error"

STATE_LABELS = {
    "running": "شغال 🟢",
    "idle": "خامل ⏸️",
    "paused": "موقوف ⏸️",
    "waiting_for_confirmation": "مستني تأكيد ⏳",
    "finished": "منتهي بنجاح ✅️",
    "error": "خطأ ❌️",
    "stuck": "متعلق ⚠️",
    "cancelled": "اتلغى ⚪",
    "canceled": "اتلغى ⚪",
    SANDBOX_ERROR: "خطأ في البيئة ❌️",
    # لا نعرض «غير معروف» في الواجهة: الحالة الغائبة تُترك كما هي في الرسالة.
    "unknown": "",
    None: "",
}

# OHB2-OPENHANDS-WAIT-UNTIL-TERMINAL-STATUS: الحالات الدلالية المحلية. لا نعتبر
# `waiting_for_confirmation` نجاحًا، ولا نعتبر `unknown` أو انتهاء مهلة محلية نجاحًا.
TASK_RUNNING = "running"
# حالة المزود وحدها (finished) لا تعني أن التقرير وصل أو اتسلّم.
TASK_PROVIDER_FINISHED = "provider_finished"
TASK_REPORT_PENDING = "report_pending"
TASK_REPORT_AVAILABLE = "report_available"
TASK_REPORT_UNCERTAIN = "report_uncertain"
TASK_COMPLETED = "completed"
TASK_FAILED = "failed"
TASK_CANCELLED = "cancelled"
TASK_UNKNOWN = "unknown"
TASK_TIMED_OUT = "timed_out"

TASK_STATE_LABELS = {
    TASK_RUNNING: "شغال",
    TASK_PROVIDER_FINISHED: "المزود أنهى التنفيذ",
    TASK_REPORT_PENDING: "التقرير قيد الانتظار",
    TASK_REPORT_AVAILABLE: "التقرير جاهز (قيد التسليم)",
    TASK_REPORT_UNCERTAIN: "تسليم التقرير غير مؤكد",
    TASK_COMPLETED: "مكتمل",
    TASK_FAILED: "فشل",
    TASK_CANCELLED: "اتلغى",
    TASK_UNKNOWN: "غير معروف",
    TASK_TIMED_OUT: "انتهت المهلة",
}

DONE_STATES = {"finished", "error", "stuck", "waiting_for_confirmation", "cancelled"}
# الحالات النهائية المؤهّلة للإشعار: حالات الانتهاء + خطأ البيئة.
TERMINAL_STATES = DONE_STATES | {SANDBOX_ERROR}

_REPORT_PENDING_STATES = {"pending"}
_REPORT_AVAILABLE_STATES = {"sending"}
_REPORT_UNCERTAIN_STATES = {"uncertain"}
_REPORT_DELIVERED_STATES = {"delivered", "not_required"}


def task_state(status: str | None, report_state: str | None = None) -> str:
    """يحوّل حالة المزود + حالة التقرير إلى حالة دلالية محلية.

    `finished` وحدها لا تعني COMPLETED. التقرير يجب أن يكون مُسلَّمًا (أو غير مطلوب)
    قبل اعتبار سير العمل مكتملًا. الحالات الأخرى:
    - finished + pending ⇒ REPORT_PENDING
    - finished + sending ⇒ REPORT_AVAILABLE
    - finished + uncertain ⇒ REPORT_UNCERTAIN
    - finished + timed_out ⇒ TIMED_OUT
    - finished بدون report_state ⇒ PROVIDER_FINISHED (حقيقة المزود فقط)
    - error/stuck/sandbox_error ⇒ FAILED
    - cancelled/canceled ⇒ CANCELLED
    - running/idle/paused ⇒ RUNNING
    - أي قيمة غير معروفة ⇒ UNKNOWN، وليست COMPLETED.
    """
    if isinstance(status, str):
        status = status.lower()
        if status == "canceled":
            status = "cancelled"
    if status == "finished":
        if report_state == "timed_out":
            return TASK_TIMED_OUT
        if report_state in _REPORT_PENDING_STATES:
            return TASK_REPORT_PENDING
        if report_state in _REPORT_AVAILABLE_STATES:
            return TASK_REPORT_AVAILABLE
        if report_state in _REPORT_UNCERTAIN_STATES:
            return TASK_REPORT_UNCERTAIN
        if report_state in _REPORT_DELIVERED_STATES:
            return TASK_COMPLETED
        return TASK_PROVIDER_FINISHED
    if status in {"error", "stuck", SANDBOX_ERROR}:
        return TASK_FAILED
    if status == "cancelled":
        return TASK_CANCELLED
    if status in {"running", "idle", "paused"}:
        return TASK_RUNNING
    return TASK_UNKNOWN


def task_state_label(state: str | None) -> str:
    if state is None:
        return TASK_STATE_LABELS[TASK_UNKNOWN]
    if not isinstance(state, str):
        return TASK_STATE_LABELS[TASK_UNKNOWN]
    return TASK_STATE_LABELS.get(state, TASK_STATE_LABELS[TASK_UNKNOWN])


def get_status(conversation: dict) -> str:
    """الحالة المعيارية الوحيدة لمحادثة — المصدر الواحد للحقيقة للمراقب والمُبلّغ.

    `execution_status` (بحروف صغيرة)، إلا لو `sandbox_status ∈ {ERROR, MISSING}`
    فالحالة `sandbox_error`. الدالة نقية ومفيهاش أي اعتماد على باقي الوحدات.
    """
    execution = conversation.get("execution_status")
    status = str(execution).lower() if execution is not None else "unknown"
    # OpenHands قد يستخدم التهجئة الأمريكية؛ نوحّدها إلى حالة واحدة.
    if status == "canceled":
        status = "cancelled"
    sandbox = str(conversation.get("sandbox_status") or "").upper()
    if sandbox in {"ERROR", "MISSING"}:
        return SANDBOX_ERROR
    return status


def is_terminal(status: str | None) -> bool:
    """حالة نهائية مؤهّلة للإشعار؟ (تشمل sandbox_error)."""
    return status in TERMINAL_STATES


def state_label(state: str | None) -> str:
    if state is None:
        return STATE_LABELS[None]
    if not isinstance(state, str):
        return ""
    return STATE_LABELS.get(state, "")


def status_footer(conversation: dict) -> str:
    """سطر الحالة النهائي في الرسالة؛ الحالة الغائبة لا تُعرض ولا تُستبدل بـ«غير معروف»."""
    label = state_label(get_status(conversation))
    return f"\n\nالحالة: {label}" if label else ""


def format_status_lines(conversations: list[dict]) -> str:
    """بلوك حالات نهاية رسالة قائمة الشاتات؛ يتخطى أي حالة غائبة."""
    lines = []
    for conv in conversations:
        label = state_label(get_status(conv))
        if not label:
            continue
        title = conv.get("title") or "بدون عنوان"
        lines.append(f"• {title}: {label}")
    return "\n".join(lines)


def split_message(text: str, limit: int = TELEGRAM_LIMIT) -> list[str]:
    """يقسّم نص خام (مش HTML) لأجزاء، كل جزء طوله ≤ limit.

    حد تيليجرام (4096) بيتقاس "بعد فك كيانات HTML"، أي بطول النص الخام نفسه
    (التهريب بيتحوّل لكيانات بترجع لنفس عدد الحروف بعد الفك). فالتقسيم بيحصل على
    النص الخام قبل التهريب، وبُحافظ على النص كامل: "".join(parts) == text
    (مفيش أي حرف—بما فيه السطور الجديدة—بيتفقد). التقسيم بيفضّل آخر سطر جديد جوه
    الحد، ولو مفيش (نص متصل) بيقصّ عند الحد بالظبط.
    """
    text = text or ""
    if len(text) <= limit:
        return [text]
    parts: list[str] = []
    while text:
        if len(text) <= limit:
            parts.append(text)
            break
        cut = text.rfind("\n", 0, limit)
        if cut <= 0:
            cut = limit
        parts.append(text[:cut])
        text = text[cut:]
    return parts


def pr_url(conv: dict) -> str | None:
    """رابط الـ PR لو الشات مرتبط بواحد. pr_number ممكن يكون [1] مش رقم."""
    repo = conv.get("selected_repository")
    numbers = conv.get("pr_number")
    if not repo or not numbers:
        return None
    number = numbers[0] if isinstance(numbers, (list, tuple)) and numbers else numbers
    if number is None:
        return None
    return f"https://github.com/{repo}/pull/{number}"


def format_conversation(conv: dict, reply: str | None) -> str:
    """نص خام (مش HTML). اللي بيعرضه لازم يهرّبه بـ escape_html."""
    title = conv.get("title") or "بدون عنوان"
    repo = conv.get("selected_repository") or "بدون مستودع"
    lines = [title, f"المستودع: {repo}"]
    link = pr_url(conv)
    if link:
        lines.append(f"الـ PR: {link}")
    if reply:
        lines.append("")
        lines.append(reply)
    return "\n".join(lines) + status_footer(conv)


def truncate(text: str | None, limit: int) -> tuple[str, bool]:
    """يقصّ نص خام عند حد، ويرجّع (النص، هل اتقص). مسافات بس = نص فاضي."""
    text = (text or "").strip()
    if len(text) <= limit:
        return text, False
    return text[:limit].rstrip() + " …", True


def format_conversation_view(conv: dict, user_text: str | None, reply: str | None) -> tuple[str, bool]:
    """نص خام (يتهرّب عند العرض). بيرجّع (النص، هل الرد اتقص).

    العرض خفيف (رؤوس + آخر برومت + معاينة الرد) عشان الجهاز يستلم نص صغير بس، والرد
    الكامل بيتبعت عند الطلب من زر «عرض كامل». العنوان الطويل ما يخلّيش الرسالة تعدّي
    حد تيليجرام: بنحجز FOOTER_RESERVE كهامش أمان ونحسب حد الرد من المساحة الباقية.

    انحراف عن البرومت (مقصود، ومغطّى باختبار): البرومت حدّد أرضية 200 للرد دايماً،
    لكن ده بيكسر ضمان ≤4096 لما العنوان يبقى طويل جداً. فبنحصر مساحة الهيدر (العنوان
    + بلوك البرومت) في `TELEGRAM_LIMIT - _REPLY_MIN - FOOTER_RESERVE`؛ العنوان اللي
    أطول من كده بيتقص عشان الأرضية 200 والحد الكلي يفضلوا مضمونين مع بعض.
    """
    title = conv.get("title") or "بدون عنوان"
    repo = conv.get("selected_repository") or "بدون مستودع"
    footer = status_footer(conv)
    base = f"المستودع: {repo}"
    link = pr_url(conv)
    if link:
        base += f"\nالـ PR: {link}"
    user_block = ""
    if user_text:
        preview, _ = truncate(user_text, PROMPT_PREVIEW)
        user_block = "\n\nآخر برومت منك:\n" + preview
    reply_block = _REPLY_LABEL
    total_budget = TELEGRAM_LIMIT - FOOTER_RESERVE
    header_budget = (
        total_budget - len(user_block) - len(reply_block) - _REPLY_MIN - len(footer)
    )
    if len(title) + len(base) + 1 > header_budget:
        room = header_budget - len(base) - 1
        cut = title[: max(room - len(_ELLIPSIS), 1)].rstrip() + _ELLIPSIS
        header = cut + "\n" + base
    else:
        header = title + "\n" + base
    head_len = len(header) + len(user_block) + len(reply_block)
    reply_limit = min(REPLY_PREVIEW, total_budget - head_len - len(footer))
    reply_limit = max(reply_limit, _REPLY_MIN)
    if reply:
        preview, cut = truncate(reply, reply_limit)
        return header + user_block + reply_block + preview + footer, cut
    return header + user_block + reply_block + _NO_REPLY + footer, False


def escape_html(text: str) -> str:
    return (
        str(text)
        .replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
    )
