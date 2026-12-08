"""أزرار inline للبوت."""
from __future__ import annotations

from typing import Callable

from telegram import InlineKeyboardButton, InlineKeyboardMarkup

from . import features
from .callback_refs import CallbackRefCapacityExhausted
from .messages import format_conversation_view, get_status, state_label

CALLBACK_DATA_LIMIT = 64  # حد تيليجرام بالبايت

# OHB2-DEF-010/WP-2: العائلات الخمسة الوحيدة اللي بتحمل مراجع callback في لوحة
# الشات. ده **المصدر الوحيد للحقيقة**: `bot.refresh` بيستخدم نفس الـtuple وقت
# تطبيع البصمة، واختبار ثابت بيتأكد إن الباني فعلاً بيصدر العائلات دي بالظبط.
REF_FAMILIES: tuple[str, ...] = ("status", "cost", "copy", "full", "txt")


def preview_ref(_scope: str) -> str:
    """مرجع وهمي ثابت لبناء «لوحة معاينة» تُستخدم في حساب البصمة فقط.

    البصمة بتطبّع أي `family:<token>` إلى `family:*`، فالقيمة `*` بتخلّي بصمة
    المعاينة مطابقة لبصمة اللوحة الحقيقية **بدون** أي كتابة في قاعدة البيانات
    وبدون أي احتمال لسعة المراجع. اللوحة الناتجة عمرها ما بتُرسل لتيليجرام.
    """
    return "*"


# OHB2-F05/D2: معرّف الشات بيُحطّ جوّه الـcallback، وأقصى طول مسموح لمعرّف شات صالح هو
# `MAX_CONVERSATION_ID_LEN` (64) — أطول من سقف تيليجرام نفسه. عشان كده بنقيس **بايتات
# UTF-8** قبل البناء، ولو مش هيدخل: مفيش اقتطاع/هاش/استبدال (ده ممكن يستهدف شات غلط)،
# وبنسلّم لوحة بديلة بمعرّفات ثابتة + نص مرئي فيه المعرّف كامل والمسار البديل.
_CONVERSATION_CALLBACK_SHAPES: tuple[str, ...] = (
    "open:{id}",
    "txt:{id}",
    "watch:{id}",
    "status:{id}",
    "unwatch:{id}",
    "delete:{id}",
    "deleteok:{id}",
    "copy:{id}",
    "full:{id}",
    "cost:{id}",
    "files:{id}:0",
    "files:{id}:0:0",
    "file:{id}:0:0",
)

LONG_ID_FALLBACK_TEXT = (
    "⚠️ معرّف الشات أطول من حد أزرار تيليجرام (64 بايت)، فالأزرار مش متاحة للمحادثة دي.\n"
    "المعرّف: {cid}\n"
    "تقدر تفتحها من التطبيق المصغّر: /app"
)

# OHB2-F05/P2: التطبيق المصغّر ممكن يكون متعطّل (`MINI_APP_ENABLED=0` أو رابط ناقص)،
# وساعتها `/app` مسار ميت. النص البديل لازم يقول الحقيقة والمسارات المدعومة فعلًا:
# `/chat` (أمر موجود بيفتح آخر محادثة فتحها المالك) + المعرّف الكامل للاستخدام خارج البوت.
LONG_ID_FALLBACK_TEXT_NO_MINI_APP = (
    "⚠️ معرّف الشات أطول من حد أزرار تيليجرام (64 بايت)، فالأزرار مش متاحة للمحادثة دي.\n"
    "المعرّف: {cid}\n"
    "مفيش مسار بالأزرار لفتحها، والتطبيق المصغّر متعطّل.\n"
    "لو دي آخر محادثة فتحتها: /chat هيفتحها. غير كده افتحها من OpenHands Cloud بالمعرّف فوق."
)


def callback_fits(callback_data: str) -> bool:
    """هل الـ`callback_data` في حدود تيليجرام (64 بايت UTF-8)؟"""
    return len(callback_data.encode("utf-8")) <= CALLBACK_DATA_LIMIT


def conversation_callbacks_fit(conversation_id: str) -> bool:
    """هل كل الأزرار المبنية من المعرّف ده هتدخل في الحد؟"""
    if not isinstance(conversation_id, str) or not conversation_id:
        return False
    return all(
        callback_fits(shape.format(id=conversation_id))
        for shape in _CONVERSATION_CALLBACK_SHAPES
    )


def _item_conversation_id(item) -> str:
    if isinstance(item, dict):
        return item.get("id") or ""
    return getattr(item, "conversation_id", "") or ""


def skipped_long_id_items(items: list) -> list[str]:
    """معرّفات العناصر اللي مش هينفع نعملها أزرار — عشان الواجهة تعلنها بدل ما تخفيها."""
    return [
        _item_conversation_id(item)
        for item in items
        if not conversation_callbacks_fit(_item_conversation_id(item))
    ]


def long_id_fallback_text(conversation_id: str, *, mini_app_available: bool = False) -> str:
    """نص بديل مرئي: المعرّف كامل (للنسخ) + مسار عملي **موجود فعلًا** — بلا اقتطاع.

    `mini_app_available` بيحدّد المسار: `/app` لو التطبيق المصغّر مفعّل، وإلا مسارات
    البوت المدعومة (`/chat`) + المعرّف للاستخدام خارج البوت.
    """
    template = LONG_ID_FALLBACK_TEXT if mini_app_available else LONG_ID_FALLBACK_TEXT_NO_MINI_APP
    return template.format(cid=conversation_id)


def long_id_fallback_menu() -> InlineKeyboardMarkup:
    """لوحة بديلة بمعرّفات ثابتة قصيرة بس (رجوع للقائمة/الشاتات)."""
    return InlineKeyboardMarkup(
        [
            [_btn(MY_CHATS, callback_data="list:0")],
            [_btn(BACK, callback_data="menu")],
        ]
    )


def conversation_view_text(
    conv: dict,
    user_text: str | None,
    reply: str | None,
    *,
    conversation_id: str,
    mini_app_available: bool = False,
) -> tuple[str, bool]:
    """نص عرض الشات — **المصدر الوحيد** للفتح الصريح والتحديث التلقائي (R-01).

    قبل كده كان `handlers._open_conversation_view` بيضيف ملاحظة المعرّف الطويل
    (`_long_id_note`) على النص، بينما `refresh` كان بيبني النص من غيرها. النتيجة:
    بصمة المحتوى للفتح كانت بتشمل الملاحظة وبصمة التحديث لأ — فأول تحديث تلقائي
    لشات بمعرّف ≥ 55 حرفًا كان بيعدّل الرسالة ويحذف الملاحظة (تعديل بلا داعي +
    فقدان تفسير F-05 للمستخدم).

    الدالة دي بتضمن إن المسارين بيبنوا **نفس** النص بالظبط، وبالتالي نفس البصمة.

    ترجّع `(text, reply_cut)` — نفس عقد `messages.format_conversation_view`.
    """
    text, reply_cut = format_conversation_view(conv, user_text, reply)
    if not conversation_callbacks_fit(conversation_id):
        # نفس الصياغة اللي كانت في `handlers._long_id_note` (سطرين فاصلين + النص البديل).
        text += "\n\n" + long_id_fallback_text(
            conversation_id, mini_app_available=mini_app_available
        )
    return text, reply_cut


def _btn(text: str, callback_data: str) -> InlineKeyboardButton:
    """زر بـ callback_data متحقَّق منه: أي قيمة أطول من 64 بايت ترفع خطأ بدل ما تتكسر عند الإرسال."""
    if len(callback_data.encode("utf-8")) > CALLBACK_DATA_LIMIT:
        raise ValueError("callback_data أطول من 64 بايت")
    return InlineKeyboardButton(text, callback_data=callback_data)


def mini_app_button(url: str) -> InlineKeyboardButton:
    """زر inline لفتح الـ Mini App (OHB2-03). لازم https:// عام."""
    return InlineKeyboardButton(MINI_APP, web_app={"url": url})


def mini_app_launch(url: str) -> InlineKeyboardMarkup:
    """لوحة فتح الـ Mini App: زر web_app وحده."""
    return InlineKeyboardMarkup([[mini_app_button(url)]])


BACK = "رجوع"
NEW_CHAT = "شات جديد"
NO_REPO = "🚫 بدون مستودع"
MY_CHATS = "شاتاتي"
MORE = "المزيد"
STATUS = "الحالة"
FILES = "الملفات"
COST = "التكلفة"
WATCHES = "متابعاتي"
DELETE = "🗑 حذف الشات"
DELETE_CONFIRM = "🗑 أكّد الحذف"
DELETE_CANCEL = "إلغاء"
WATCH = "تابع"
UNWATCH = "إلغاء"
COPY_REPLY = "📄 عرض للنسخ اليدوي"
COPY_MINI_APP = "📋 نسخ مباشر من التطبيق"
FULL_REPLY = "عرض كامل"
# OHB2-BOT-REPLY-TXT-FILE-BUTTON: زر منفصل لتنزيل الرد الكامل كملف .txt (مش نسخ).
TXT_REPLY = "ملف النص"
NOTIFICATIONS = "الإشعارات"
NOTIF_MENU = "notif:menu"
NOTIF_TOGGLE = "notif:toggle"
NOTIF_TURN_OFF = "⛔ إيقاف الإشعارات"
NOTIF_TURN_ON = "✅ تفعيل الإشعارات"
# OHB2-03: فتح الـ Mini App
MINI_APP = "🚀 فتح التطبيق"
MINI_APP_CB = "app:open"


def main_menu(mini_app_url: str = "") -> InlineKeyboardMarkup:
    rows: list[list[InlineKeyboardButton]] = []
    # OHB2-03: نقطة دخول الـ Mini App (زر web_app) فوق القائمة لو الرابط متاح.
    if mini_app_url:
        rows.append([mini_app_button(mini_app_url)])
    rows.append(
        [
            _btn(MY_CHATS, callback_data="list:0"),
            _btn(NEW_CHAT, callback_data="newchat"),
        ]
    )
    # NTF-04: نقطة دخول ضبط الإشعارات الاستباقية.
    rows.append([_btn(NOTIFICATIONS, callback_data=NOTIF_MENU)])
    # القرار 4: زر «متابعاتي» (إدارة يدوية للمتابعات) مخفي مؤقتًا مع باقي الميزات المؤجّلة.
    if not features.is_hidden("followups"):
        rows.append([_btn(WATCHES, callback_data="watched:0")])
    return InlineKeyboardMarkup(rows)


def notifications_menu(enabled: bool) -> InlineKeyboardMarkup:
    """أزرار ضبط الإشعارات: زر تبديل واضح + رجوع. النص بيعكس الحالة الحالية."""
    toggle = _btn(NOTIF_TURN_OFF if enabled else NOTIF_TURN_ON, callback_data=NOTIF_TOGGLE)
    return InlineKeyboardMarkup([[toggle], [_btn(BACK, callback_data="menu")]])


def watches_menu(items: list, page: int, has_more: bool) -> InlineKeyboardMarkup:
    # OHB2-F05: العناصر اللي معرّفها أطول من حد الـcallback بتتعلن في نص الرسالة
    # (`skipped_long_id_items`) بدل ما تتخفي — مفيش اقتطاع ولا استبدال معرّف.
    items = [w for w in items if conversation_callbacks_fit(w.conversation_id)]
    rows: list[list[InlineKeyboardButton]] = []
    for w in items:
        title = (w.title or "بدون عنوان")[:32]
        label = f"{title} — {state_label(w.last_state)}"
        rows.append(
            [
                _btn(label, callback_data=f"open:{w.conversation_id}"),
                _btn(UNWATCH, callback_data=f"unwatch:{w.conversation_id}"),
            ]
        )
    nav: list[InlineKeyboardButton] = []
    if page > 0:
        nav.append(_btn("السابق", callback_data=f"watched:{page - 1}"))
    if has_more:
        nav.append(_btn(MORE, callback_data=f"watched:{page + 1}"))
    if nav:
        rows.append(nav)
    rows.append([_btn(BACK, callback_data="menu")])
    return InlineKeyboardMarkup(rows)


def conversations_menu(items: list[dict], page: int, has_more: bool) -> InlineKeyboardMarkup:
    # OHB2-F05: نفس السياسة — العناصر الطويلة تتعلن في النص، مش تتخفي.
    items = [conv for conv in items if conversation_callbacks_fit(conv.get("id") or "")]
    rows: list[list[InlineKeyboardButton]] = []
    for conv in items:
        title = (conv.get("title") or "بدون عنوان")[:40]
        label = f"{title} — {state_label(get_status(conv))}"
        rows.append([_btn(label, callback_data=f"open:{conv['id']}")])
    nav: list[InlineKeyboardButton] = []
    if page > 0:
        nav.append(_btn("السابق", callback_data=f"list:{page - 1}"))
    if has_more:
        nav.append(_btn(MORE, callback_data=f"list:{page + 1}"))
    if nav:
        rows.append(nav)
    rows.append([_btn(BACK, callback_data="menu")])
    return InlineKeyboardMarkup(rows)


def conversation_actions(
    conversation_id: str,
    watched: bool = False,
    *,
    has_reply: bool = False,
    reply_cut: bool = False,
    mini_app_url: str = "",
    files_cb: str | None = None,
    refs: Callable[[str], str] | None = None,
) -> InlineKeyboardMarkup:
    # OHB2-F05: معرّف مش هيدخل في 64 بايت ⇒ لوحة بديلة بمعرّفات ثابتة، والنص البديل
    # (`long_id_fallback_text`) بيتعرض من المستدعي. مفيش اقتطاع ولا زر بيضيع بصمت.
    if not conversation_callbacks_fit(conversation_id):
        return long_id_fallback_menu()
    # الميزات المؤجّلة (القرار 4): الملفات/التكلفة مخفية، وزر المتابعة اليدوية
    # (تابع/إلغاء المتابعة) مخفي مع «متابعاتي». زر الرجوع يفضل ظاهر.
    toggle = (
        _btn("إلغاء المتابعة", callback_data=f"unwatch:{conversation_id}")
        if watched
        else _btn(WATCH, callback_data=f"watch:{conversation_id}")
    )
    rows: list[list[InlineKeyboardButton]] = []
    # TASK 55 (المرحلة B): صف النسخ فوق كل حاجة لو فيه رد. الافتراضي (has_reply=False)
    # بيسيب الشكل القديم بالظبط عشان الاستدعاءات والاختبارات القديمة ما تتكسرش.
    if has_reply:
        copy_row: list[InlineKeyboardButton] = []
        if refs is None:
            copy_cb: str | None = f"copy:{conversation_id}"
        else:
            try:
                copy_cb = f"copy:{refs('copy')}"
            except CallbackRefCapacityExhausted:
                copy_cb = None
        if copy_cb is not None:
            copy_row.append(_btn(COPY_REPLY, callback_data=copy_cb))
        if reply_cut:
            full_cb: str | None
            if refs is None:
                full_cb = f"full:{conversation_id}"
            else:
                try:
                    full_cb = f"full:{refs('full')}"
                except CallbackRefCapacityExhausted:
                    full_cb = None
            if full_cb is not None:
                copy_row.append(_btn(FULL_REPLY, callback_data=full_cb))
        if copy_row:
            rows.append(copy_row)
        # OHB2-BOT-REPLY-TXT-FILE-BUTTON: زر منفصل تمامًا (callback مختلف) لتنزيل الرد
        # الكامل كملف .txt. لو الـ Mini App متاح، نضيف رابط النسخ المباشر للحافظة جنبه.
        txt_row: list[InlineKeyboardButton] = []
        if refs is None:
            txt_cb: str | None = f"txt:{conversation_id}"
        else:
            try:
                txt_cb = f"txt:{refs('txt')}"
            except CallbackRefCapacityExhausted:
                txt_cb = None
        if txt_cb is not None:
            txt_row.append(_btn(TXT_REPLY, callback_data=txt_cb))
        if mini_app_url:
            txt_row.append(InlineKeyboardButton(COPY_MINI_APP, web_app={"url": mini_app_url}))
        if txt_row:
            rows.append(txt_row)
    extra: list[InlineKeyboardButton] = []
    if not features.is_hidden("files"):
        extra.append(_btn(FILES, callback_data=files_cb or f"files:{conversation_id}:0"))
    if not features.is_hidden("cost"):
        cost_cb: str | None
        if refs is None:
            cost_cb = f"cost:{conversation_id}"
        else:
            try:
                cost_cb = f"cost:{refs('cost')}"
            except CallbackRefCapacityExhausted:
                cost_cb = None
        if cost_cb is not None:
            extra.append(_btn(COST, callback_data=cost_cb))
    # OHB2-DEF-010/WP-2: when an issuer is supplied the status, cost, copy, full,
    # and txt payloads carry single-use references, never raw conversation ids.
    # Capacity exhaustion is fail-closed per button: omit only the affected action.
    status_cb: str | None
    if refs is None:
        status_cb = f"status:{conversation_id}"
    else:
        try:
            status_cb = f"status:{refs('status')}"
        except CallbackRefCapacityExhausted:
            status_cb = None
    if status_cb is not None:
        status_button = _btn(STATUS, callback_data=status_cb)
        if extra:
            rows.append([status_button, *extra])
        else:
            rows.append([status_button])
    elif extra:
        rows.append(extra)
    if not features.is_hidden("followups"):
        rows.append([toggle])
    rows.append([_btn(BACK, callback_data="list:0")])
    # OHB2-C7: زر حذف الشات (محلي فقط) — منفصل في صف لوحده عشان مايتضغطش بالغلط،
    # والحذف الفعلي محتاج تأكيد صريح (`delete_confirm_menu`).
    rows.append([_btn(DELETE, callback_data=f"delete:{conversation_id}")])
    return InlineKeyboardMarkup(rows)


def files_only_menu(files_cb: str) -> InlineKeyboardMarkup:
    """لوحة احتياطية قصيرة لمتصفح الملفات لما معرّف الشات الطويل يكسر حد 64 بايت."""
    return InlineKeyboardMarkup(
        [
            [_btn(FILES, callback_data=files_cb)],
            [_btn(MY_CHATS, callback_data="list:0")],
        ]
    )


def delete_confirm_menu(conversation_id: str) -> InlineKeyboardMarkup:
    """تأكيد حذف الشات (OHB2-MINIAPP): زر تأكيد صريح + زر إلغاء. الحذف بعيد فعلي (من OpenHands) ثم تثبيت محلي."""
    if not conversation_callbacks_fit(conversation_id):
        return long_id_fallback_menu()
    return InlineKeyboardMarkup(
        [
            [_btn(DELETE_CONFIRM, callback_data=f"deleteok:{conversation_id}")],
            [_btn(DELETE_CANCEL, callback_data=f"open:{conversation_id}")],
        ]
    )


def files_menu(
    conversation_id: str, files: list[str], start: int, page: int, has_more: bool, gen: int
) -> InlineKeyboardMarkup:
    if not conversation_callbacks_fit(conversation_id):
        return long_id_fallback_menu()
    # callback data بحد 64 بايت، فبنستخدم رقم النسخة ورقم الملف مش مساره الكامل.
    # gen بيربط الزرار بالنسخة الحالية للذاكرة، فزرار من تحديث أقدم بيتجاهل بأمان.
    rows: list[list[InlineKeyboardButton]] = []
    for offset, name in enumerate(files):
        rows.append([_btn(name[:60], callback_data=f"file:{conversation_id}:{gen}:{start + offset}")])
    nav: list[InlineKeyboardButton] = []
    if page > 0:
        nav.append(_btn("السابق", callback_data=f"files:{conversation_id}:{gen}:{page - 1}"))
    if has_more:
        nav.append(_btn(MORE, callback_data=f"files:{conversation_id}:{gen}:{page + 1}"))
    if nav:
        rows.append(nav)
    rows.append([_btn(BACK, callback_data=f"open:{conversation_id}")])
    return InlineKeyboardMarkup(rows)


def browser_menu(
    nav: str,
    dir_index: int,
    dir_path: str,
    entries: list[tuple[str, str, int]],
    page: int,
    total_pages: int,
    has_parent: bool,
) -> InlineKeyboardMarkup:
    """لوحة متصفح الملفات الهرمي (DEF-010-safe: كل callback بيستخدم رمز/فهارس قصيرة).

    `entries` = [(النوع، المسار الكامل، الفهرس الهدف)] — المجلدات الأول ثم الملفات.
    """
    rows: list[list[InlineKeyboardButton]] = []
    for kind, path, target in entries:
        name = path.rsplit("/", 1)[-1] or path
        if kind == "dir":
            rows.append([_btn(f"📁 {name[:58]}/", callback_data=f"fbd:{nav}:{target}")])
        else:
            rows.append(
                [
                    _btn(
                        f"📄 {name[:58]}",
                        callback_data=f"fbf:{nav}:{dir_index}:{target}",
                    )
                ]
            )
    nav_row: list[InlineKeyboardButton] = []
    if has_parent:
        nav_row.append(_btn("⬆️ لأعلى", callback_data=f"fbu:{nav}:{dir_index}"))
    if dir_path:
        nav_row.append(_btn("🏠 الرئيسية", callback_data=f"fbr:{nav}"))
    if nav_row:
        rows.append(nav_row)
    page_row: list[InlineKeyboardButton] = []
    if page > 0:
        page_row.append(_btn("⬅️ السابق", callback_data=f"fbp:{nav}:{dir_index}:{page - 1}"))
    if page < total_pages - 1:
        page_row.append(_btn("➡️ التالي", callback_data=f"fbp:{nav}:{dir_index}:{page + 1}"))
    if page_row:
        rows.append(page_row)
    rows.append(
        [
            _btn("🔄 تحديث", callback_data=f"fbx:{nav}:{dir_index}"),
            _btn("↩️ رجوع للشات", callback_data=f"fbb:{nav}"),
        ]
    )
    return InlineKeyboardMarkup(rows)


def repositories_menu(items: list[dict], page: int, has_more: bool, gen: int, start: int = 0) -> InlineKeyboardMarkup:
    """أزرار المستودعات بدون أي نص حر في callback_data.

    الأزرار بتحمل رقم نسخة القايمة (gen) وفهرس المستودع فقط؛ الاسم الكامل والبحث
    محفوظين في حالة السيرفر. زر قديم (gen مختلف) بيتتجاهل بأمان.
    """
    rows: list[list[InlineKeyboardButton]] = []
    for offset, repo in enumerate(items):
        name = repo.get("full_name") or "بدون اسم"
        rows.append([_btn(name, callback_data=f"pickrepo:{gen}:{start + offset}")])
    nav: list[InlineKeyboardButton] = []
    if page > 0:
        nav.append(_btn("السابق", callback_data=f"repos:{gen}:{page - 1}"))
    if has_more:
        nav.append(_btn(MORE, callback_data=f"repos:{gen}:{page + 1}"))
    if nav:
        rows.append(nav)
    # شات بدون مستودع: الخيار متاح دايماً في صفحة المستودعات (مش مربوط بمستودع معيّن).
    rows.append([_btn(NO_REPO, callback_data="norepo")])
    rows.append([_btn("بحث", callback_data="reposearch")])
    rows.append([_btn(BACK, callback_data="menu")])
    return InlineKeyboardMarkup(rows)


def repos_empty_menu() -> InlineKeyboardMarkup:
    """لوحة قايمة المستودعات الفاضية: نفضل نسمح بشات بدون مستودع + بحث + رجوع."""
    return InlineKeyboardMarkup(
        [
            [_btn(NO_REPO, callback_data="norepo")],
            [_btn("بحث", callback_data="reposearch")],
            [_btn(BACK, callback_data="menu")],
        ]
    )
