"""نصوص عربي + تقسيم الرسايل الطويلة عند حد تيليجرام."""
from __future__ import annotations

TELEGRAM_LIMIT = 4096
MAX_PARTS = 3
# OHB2-CHAT-DASHBOARD-COMPACT-PREVIEW-REMEDIATION: حدود معاينة الداشبورد المدمجة —
# بتقدير عرض السطر المرئي في تيليجرام. الأصول الكاملة محفوظة كما هي في المصدر
# (أحداث المزود)؛ المعاينة للقراءة السريعة فقط، والرد الكامل متاح من زر «عرض كامل».
# OHB2-CHAT-DASHBOARD-AGENT-REPLY-FIVE-LINES-REMEDIATION: حد البرومبت كما هو بلا
# تغيير (سطران مرئيان — البرومبت يُعرض كما كان بالضبط)؛ حد رد الـ agent بقى
# خمسة أسطر مرئية. سطر الحالة خارج ميزانية أي معاينة دائمًا.
PREVIEW_PROMPT_LINES = 2
PREVIEW_REPLY_LINES = 5
PREVIEW_CHARS_PER_LINE = 45
_REPLY_LABEL = "\n\nرد الـ agent:\n"
_NO_REPLY = "لسه مفيش رد."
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


def status_footer(conversation: dict, *, always: bool = False) -> str:
    """سطر الحالة النهائي في الرسالة.

    الحالة الغائبة لا تُعرض ولا تُستبدل بـ«غير معروف» — إلا لو `always` مضبوطة
    (عرض الشات في الداشبورد): ساعتها بيظهر سطر صريح «غير متاحة حاليًا» عشان
    الحالة ما تختفيش أبدًا من العرض، من غير ما نخترع حالة غير موجودة في المصدر.
    """
    label = state_label(get_status(conversation))
    if label:
        return f"\n\nالحالة: {label}"
    return "\n\nالحالة: غير متاحة حاليًا" if always else ""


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


def _preview_text(text: str | None, max_visual_lines: int) -> tuple[str, bool]:
    """معاينة مدمجة بحد `max_visual_lines` سطرًا مرئيًا كحد أقصى؛ (النص، هل اتقص).

    السطر المرئي يُقدَّر بـ `PREVIEW_CHARS_PER_LINE` حرف: سطر مصدر أطول من كده
    بيستهلك أكتر من سطر مرئي واحد، فالنص الطويل أحادي السطر بيتقص لحد الأسطر
    المسموح برضه. القص على الحروف الخام **قبل** الهروب (HTML) فما تتقسمش كيانات
    الهروب (`&lt;` إلخ) أبدًا. الدالة نقية: بترجّع مقطعًا جديدًا والأصل محفوظ
    عند المستدعي/المصدر ولا يتغيّر.
    """
    normalized = (text or "").replace("\r\n", "\n").replace("\r", "\n").strip()
    if not normalized:
        return "", False
    budget = max_visual_lines * PREVIEW_CHARS_PER_LINE
    lines = normalized.split("\n")
    out: list[str] = []
    used = 0
    cut = False
    for line in lines:
        if used >= max_visual_lines:
            cut = True
            break
        remaining = max_visual_lines - used
        visual = max(1, -(-len(line) // PREVIEW_CHARS_PER_LINE))
        if visual <= remaining:
            out.append(line)
            used += visual
        else:
            out.append(line[: remaining * PREVIEW_CHARS_PER_LINE].rstrip())
            used = max_visual_lines
            cut = True
            break
    preview = "\n".join(out)
    if cut:
        if len(preview) + len(_ELLIPSIS) > budget:
            preview = preview[: max(budget - len(_ELLIPSIS), 0)].rstrip()
        preview = (preview + _ELLIPSIS) if preview else "…"
    return preview, cut


def _escaped_prefix(raw: str, room: int) -> str:
    """أطول بادئة مهروبة من `raw` تسع في `room` حرف (مع «…» عند القص).

    القص على النص الخام ثم الهروب، فما تتقسمش كيانات HTML. `room <= 0` ⇒ "".
    """
    if room <= 0:
        return ""
    escaped = escape_html(raw)
    if len(escaped) <= room:
        return escaped
    budget = room - 1  # مكان لـ «…»
    lo, hi = 0, len(raw)
    while lo < hi:
        mid = (lo + hi + 1) // 2
        if len(escape_html(raw[:mid])) <= budget:
            lo = mid
        else:
            hi = mid - 1
    return escape_html(raw[:lo]) + "…"


def format_conversation_view(conv: dict, user_text: str | None, reply: str | None) -> tuple[str, bool]:
    """عرض الشات في الداشبورد — نص **HTML جاهز** للإرسال (مش خام).

    OHB2-CHAT-DASHBOARD-COMPACT-PREVIEW-REMEDIATION: كل مقطع مشتق من المزود
    (عنوان/مستودع/برومبت/رد) بيتهرّب هنا بـ `escape_html`، وأوسمة الاقتباس
    (`<blockquote>`) حقيقية. المُسلِّم (فتح صريح أو تحديث تلقائي) بيبعت النص
    كما هو بـ ParseMode.HTML **من غير تهريب إضافي** — ده عقد هذا الباني
    تحديدًا، وباقي البُناة (`format_conversation`) بيبقوا خامًا كما كانوا.
    بيرجّع (النص، هل الرد اتقص في المعاينة).

    الشكل:
      الهيدر: عنوان + مستودع (+ رابط PR)
      آخر برومت منك: + بلوك اقتباس بمعاينة البرومبت (لو فيه برومبت)
      رد الـ agent: + بلوك اقتباس بمعاينة الرد (أو «لسه مفيش رد.»)
      الحالة: <التسمية المعيارية> — دائمًا تحت اقتباس الرد مباشرة وبره أي بلوك

    سطر الحالة محسوب من `get_status` (المصدر المعياري الوحيد) وبـ `always=True`:
    حتى لو الحالة غير متاحة بيظهر صريحًا ولا يختفي أبدًا، ومش مرتبط بحدود
    المعاينة. الطول الكلي مضمون ≤ `TELEGRAM_LIMIT` حتى مع عنوان/مستودع/نصوص
    مهربّة ضخمة: العنوان (والمستودع عند الحاجة الباثولوجية) بيتقص على مستوى
    الخام قبل الهروب، ومعاينتا البرومبت/الرد محصورتان بحدودهما (سطران للبرومبت،
    خمسة للرد) بأي حال.
    """
    title = conv.get("title") or "بدون عنوان"
    repo = conv.get("selected_repository") or "بدون مستودع"
    link = pr_url(conv)
    footer = status_footer(conv, always=True)
    user_block = ""
    if user_text and user_text.strip():
        preview, _ = _preview_text(user_text, PREVIEW_PROMPT_LINES)
        if preview:
            user_block = (
                "\n\nآخر برومت منك:\n<blockquote>"
                + escape_html(preview)
                + "</blockquote>"
            )
    if reply and reply.strip():
        preview, cut = _preview_text(reply, PREVIEW_REPLY_LINES)
        reply_block = (
            _REPLY_LABEL + "<blockquote>" + escape_html(preview) + "</blockquote>"
        )
    else:
        cut = False
        reply_block = _REPLY_LABEL + "<blockquote>" + _NO_REPLY + "</blockquote>"
    tail = user_block + reply_block + footer
    repo_label = "المستودع: "
    link_line = ("\nالـ PR: " + escape_html(link)) if link else ""
    title_reserve = len(_ELLIPSIS) + 2
    if link_line and (
        len(repo_label) + 1 + len(link_line) > TELEGRAM_LIMIT - len(tail) - title_reserve
    ):
        # مستودع باثولوجي الطول: سطر الرابط نفسه مش هيسع ⇒ يُترك السطر كله.
        link_line = ""
    # نحجز مكان الذيل كله + سطر العنوان الأدنى، ونقص المستودع عند الحاجة،
    # وبعدين نقص العنوان في المساحة الباقية الفعلية — فالمجموع ≤ الحد دائمًا.
    repo_room = (
        TELEGRAM_LIMIT - len(tail) - len(repo_label) - len(link_line) - 1 - title_reserve
    )
    base = repo_label + _escaped_prefix(str(repo), max(repo_room, 0)) + link_line
    title_room = TELEGRAM_LIMIT - len(tail) - len(base) - 1
    header = _escaped_prefix(str(title), max(title_room, 0)) + "\n" + base
    return header + tail, cut


def escape_html(text: str) -> str:
    return (
        str(text)
        .replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
    )
