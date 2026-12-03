from bot import keyboards as kb


def _callbacks(markup):
    return [b.callback_data for row in markup.inline_keyboard for b in row]


def test_main_menu_has_two_buttons():
    cbs = _callbacks(kb.main_menu())
    assert "list:0" in cbs
    assert "newchat" in cbs
    # OHB2-09-06: «متابعاتي» اتسترجعت (ظاهرة افتراضيًا).
    assert "watched:0" in cbs


def test_main_menu_shows_followups_when_unhidden(monkeypatch):
    monkeypatch.setattr(kb.features, "DEFERRED_FEATURES_HIDDEN", False)
    assert "watched:0" in _callbacks(kb.main_menu())


def test_main_menu_hides_followups_when_flag_on(monkeypatch):
    monkeypatch.setattr(kb.features, "DEFERRED_FEATURES_HIDDEN", True)
    assert "watched:0" not in _callbacks(kb.main_menu())


def test_conversation_actions_shows_watch_toggle():
    # OHB2-09-06: زر تابع/إلغاء المتابعة اليدوي اتسترجعت (ظاهر افتراضيًا).
    assert "watch:c1" in _callbacks(kb.conversation_actions("c1", watched=False))
    assert "unwatch:c1" in _callbacks(kb.conversation_actions("c1", watched=True))


def test_conversation_actions_shows_watch_toggle_when_unhidden(monkeypatch):
    monkeypatch.setattr(kb.features, "DEFERRED_FEATURES_HIDDEN", False)
    assert "watch:c1" in _callbacks(kb.conversation_actions("c1", watched=False))
    assert "unwatch:c1" in _callbacks(kb.conversation_actions("c1", watched=True))


def test_watches_menu_lists_open_and_unwatch():
    from bot.db import Watched

    items = [Watched("c1", "شات", "running")]
    cbs = _callbacks(kb.watches_menu(items, 0, has_more=False))
    assert "open:c1" in cbs
    assert "unwatch:c1" in cbs


def test_watches_menu_pagination():
    from bot.db import Watched

    cbs = _callbacks(kb.watches_menu([Watched("c1", "شات", "running")], 2, has_more=True))
    assert "watched:1" in cbs
    assert "watched:3" in cbs


def test_conversations_menu_uses_page_number_for_more():
    items = [{"id": "c1", "title": "ع", "execution_status": "finished"}]
    markup = kb.conversations_menu(items, page=0, has_more=True)
    cbs = _callbacks(markup)
    assert "open:c1" in cbs
    assert "list:1" in cbs


def test_conversations_menu_no_more_when_last_page():
    items = [{"id": "c1", "title": "ع", "execution_status": "running"}]
    markup = kb.conversations_menu(items, page=0, has_more=False)
    cbs = _callbacks(markup)
    assert "list:1" not in cbs
    assert "open:c1" in cbs


def test_conversations_menu_uses_normalized_status_label():
    """OHB2-WP-06 (DEF-009): وصف الزر يستخدم `get_status(conv)` ⇒ تسمية عربية معيارية."""
    # execution_status بحروف كبيرة + sandbox ERROR ⇒ "خطأ بيئة" (مش النص الخام).
    items = [{"id": "c1", "title": "ع", "execution_status": "RUNNING", "sandbox_status": "ERROR"}]
    labels = [b.text for row in kb.conversations_menu(items, page=0, has_more=False).inline_keyboard
              for b in row]
    assert any("خطأ بيئة" in t for t in labels)
    # execution_status مفقود ⇒ "غير معروف" (مش "unknown").
    items2 = [{"id": "c2", "title": "ع"}]
    labels2 = [b.text for row in kb.conversations_menu(items2, page=0, has_more=False).inline_keyboard
               for b in row]
    assert any("غير معروف" in t for t in labels2)
    assert all("unknown" not in t for t in labels2)


def test_conversations_menu_second_page_has_previous():
    items = [{"id": "c1", "title": "ع", "execution_status": "running"}]
    cbs = _callbacks(kb.conversations_menu(items, page=2, has_more=True))
    assert "list:1" in cbs
    assert "list:3" in cbs


def test_conversation_actions_has_new_buttons():
    cbs = _callbacks(kb.conversation_actions("c1"))
    # الأساسيات (حالة/رجوع) بتفضل ظاهرة؛ زر الرد والتحديث وإلغاء التوجيه اتشالوا.
    assert "list:0" in cbs
    assert any(cb.startswith("status:") for cb in cbs)
    assert "open:c1" not in cbs
    assert "cancelroute" not in cbs
    # OHB2-09-06: الملفات/التكلفة اتسترجعت (ظاهرة افتراضيًا).
    for restored in ("files:c1:0", "cost:c1"):
        assert restored in cbs


def test_conversation_actions_shows_deferred_when_unhidden(monkeypatch):
    monkeypatch.setattr(kb.features, "DEFERRED_FEATURES_HIDDEN", False)
    cbs = _callbacks(kb.conversation_actions("c1"))
    for expected in ("files:c1:0", "cost:c1", "watch:c1"):
        assert expected in cbs


# =====================================================================
# TASK 55 (المرحلة B): صف النسخ (نسخ الرد / عرض كامل)
# =====================================================================
def test_conversation_actions_default_shape_unchanged():
    # الافتراضي (has_reply=False) بيسيب الشكل القديم بالظبط: مفيش أي زر نسخ.
    cbs = _callbacks(kb.conversation_actions("c1"))
    assert "copy:c1" not in cbs and "full:c1" not in cbs


def test_conversation_actions_has_reply_adds_copy_row():
    markup = kb.conversation_actions("c1", has_reply=True)
    cbs = _callbacks(markup)
    assert "copy:c1" in cbs
    assert "full:c1" not in cbs  # الرد مش مقصوص ⇒ مفيش "عرض كامل"
    # صف النسخ أول صف.
    assert markup.inline_keyboard[0][0].callback_data == "copy:c1"


def test_conversation_actions_reply_cut_adds_full_reply():
    markup = kb.conversation_actions("c1", has_reply=True, reply_cut=True)
    cbs = _callbacks(markup)
    assert "copy:c1" in cbs and "full:c1" in cbs


def test_conversation_actions_copy_callback_within_limit():
    cbs = _callbacks(kb.conversation_actions("a" * 36, has_reply=True, reply_cut=True))
    assert all(len(cb.encode()) <= 64 for cb in cbs)


def test_files_menu_uses_index_not_path():
    markup = kb.files_menu("c1", ["a/b/very_long_name.py", "x.py"], start=0, page=0, has_more=False, gen=3)
    cbs = _callbacks(markup)
    assert "file:c1:3:0" in cbs
    assert "file:c1:3:1" in cbs
    assert all(len(cb.encode()) <= 64 for cb in cbs)


def test_files_menu_pagination():
    markup = kb.files_menu("c1", ["x.py"], start=20, page=2, has_more=True, gen=1)
    cbs = _callbacks(markup)
    assert "files:c1:1:1" in cbs
    assert "files:c1:1:3" in cbs


def test_repositories_menu_has_search_and_pick():
    items = [{"full_name": "x/y"}]
    cbs = _callbacks(kb.repositories_menu(items, 0, has_more=False, gen=7))
    assert "pickrepo:7:0" in cbs
    assert "reposearch" in cbs


# =====================================================================
# OHB2-03: زر الـ Mini App (web_app) في القائمة
# =====================================================================
def test_main_menu_without_url_has_no_web_app_button():
    markup = kb.main_menu()
    assert all(b.web_app is None for row in markup.inline_keyboard for b in row)


def test_main_menu_with_url_has_web_app_button_first():
    markup = kb.main_menu("https://app.example.com/mini")
    first = markup.inline_keyboard[0][0]
    assert first.web_app is not None
    assert first.web_app["url"] == "https://app.example.com/mini"
    # باقي الأزرار الأساسية لسه موجودة.
    cbs = _callbacks(markup)
    assert "list:0" in cbs and "newchat" in cbs and kb.NOTIF_MENU in cbs


def test_mini_app_launch_is_web_app_only():
    markup = kb.mini_app_launch("https://app.example.com/mini")
    row = markup.inline_keyboard[0]
    assert len(row) == 1
    assert row[0].web_app is not None
    assert row[0].callback_data is None


def test_copy_reply_label_clarifies_manual_copy():
    assert kb.COPY_REPLY == "📄 عرض للنسخ اليدوي"
    markup = kb.conversation_actions("c1", has_reply=True)
    assert markup.inline_keyboard[0][0].text == "📄 عرض للنسخ اليدوي"


def test_conversation_actions_with_mini_app_url_adds_web_app_when_has_reply():
    markup = kb.conversation_actions("c1", has_reply=True, mini_app_url="https://app.example.com/mini")
    web_btns = [b for row in markup.inline_keyboard for b in row if b.web_app is not None]
    assert len(web_btns) == 1
    assert web_btns[0].text == kb.COPY_MINI_APP
    assert web_btns[0].web_app["url"] == "https://app.example.com/mini"
    # بدون رد، ما يظهرش زر النسخ من التطبيق
    markup_no_reply = kb.conversation_actions("c1", has_reply=False, mini_app_url="https://app.example.com/mini")
    assert all(b.web_app is None for row in markup_no_reply.inline_keyboard for b in row)


def test_conversation_actions_status_uses_issued_ref_only():
    issued = []

    def refs(scope):
        issued.append(scope)
        return f"{scope}ref12345"

    cbs = _callbacks(kb.conversation_actions("c1", refs=refs))
    assert "status:statusref12345" in cbs
    assert "status:c1" not in cbs
    assert issued == ["cost", "status"]


def test_conversation_actions_cost_uses_issued_ref_only():
    issued = []

    def refs(scope):
        issued.append(scope)
        return f"{scope}ref12345"

    cbs = _callbacks(kb.conversation_actions("c1", refs=refs))
    cost_cb = next(cb for cb in cbs if cb.startswith("cost:"))
    assert cost_cb == "cost:costref12345"
    assert "cost:c1" not in cbs
    assert len(cost_cb.encode()) <= 64
    assert issued == ["cost", "status"]


def test_conversation_actions_copy_uses_issued_ref_only():
    issued = []

    def refs(scope):
        issued.append(scope)
        return f"{scope}ref12345"

    cbs = _callbacks(kb.conversation_actions("c1", has_reply=True, refs=refs))
    copy_cb = next(cb for cb in cbs if cb.startswith("copy:"))
    assert copy_cb == "copy:copyref12345"
    assert "copy:c1" not in cbs
    assert len(copy_cb.encode()) <= 64
    assert "txt:txtref12345" in cbs
    assert "status:statusref12345" in cbs
    assert "cost:costref12345" in cbs
    assert issued == ["copy", "txt", "cost", "status"]


def test_conversation_actions_full_uses_issued_ref_only():
    issued = []

    def refs(scope):
        issued.append(scope)
        return f"{scope}ref12345"

    cbs = _callbacks(
        kb.conversation_actions("c1", has_reply=True, reply_cut=True, refs=refs)
    )
    full_cb = next(cb for cb in cbs if cb.startswith("full:"))
    assert full_cb == "full:fullref12345"
    assert "full:c1" not in cbs
    assert len(full_cb.encode()) <= 64
    assert "copy:copyref12345" in cbs
    assert "txt:txtref12345" in cbs
    assert issued == ["copy", "full", "txt", "cost", "status"]


def test_conversation_actions_omits_only_full_when_full_capacity_exhausted():
    def refs(scope):
        if scope == "full":
            raise kb.CallbackRefCapacityExhausted(5000, 5000, scope)
        return f"{scope}ref12345"

    markup = kb.conversation_actions(
        "c1", has_reply=True, reply_cut=True, refs=refs
    )
    cbs = _callbacks(markup)
    assert not any(cb.startswith("full:") for cb in cbs)
    assert "copy:copyref12345" in cbs
    assert "txt:txtref12345" in cbs
    assert "status:statusref12345" in cbs
    assert "cost:costref12345" in cbs
    assert all(row for row in markup.inline_keyboard)


def test_conversation_actions_full_and_copy_capacity_do_not_leave_empty_row():
    def refs(scope):
        if scope in ("full", "copy"):
            raise kb.CallbackRefCapacityExhausted(5000, 5000, scope)
        return f"{scope}ref12345"

    markup = kb.conversation_actions(
        "c1", has_reply=True, reply_cut=True, refs=refs
    )
    callbacks = _callbacks(markup)
    assert not any(cb.startswith(("full:", "copy:")) for cb in callbacks)
    assert "txt:txtref12345" in callbacks
    assert all(row for row in markup.inline_keyboard)


def test_conversation_actions_omits_only_copy_when_copy_capacity_exhausted():
    def refs(scope):
        if scope == "copy":
            raise kb.CallbackRefCapacityExhausted(5000, 5000, scope)
        return f"{scope}ref12345"

    cbs = _callbacks(
        kb.conversation_actions("c1", has_reply=True, reply_cut=True, refs=refs)
    )
    assert not any(cb.startswith("copy:") for cb in cbs)
    assert "full:fullref12345" in cbs
    assert "txt:txtref12345" in cbs
    assert "status:statusref12345" in cbs
    assert "cost:costref12345" in cbs


def test_conversation_actions_copy_capacity_does_not_leave_empty_row():
    def refs(scope):
        if scope == "copy":
            raise kb.CallbackRefCapacityExhausted(5000, 5000, scope)
        return f"{scope}ref12345"

    markup = kb.conversation_actions("c1", has_reply=True, refs=refs)
    callbacks = _callbacks(markup)
    assert all(row for row in markup.inline_keyboard)
    assert not any(cb.startswith("copy:") for cb in callbacks)
    assert "txt:txtref12345" in callbacks


def test_conversation_actions_txt_uses_issued_ref_only():
    issued = []

    def refs(scope):
        issued.append(scope)
        return f"{scope}ref12345"

    cbs = _callbacks(kb.conversation_actions("c1", has_reply=True, refs=refs))
    txt_cb = next(cb for cb in cbs if cb.startswith("txt:"))
    assert txt_cb == "txt:txtref12345"
    assert "txt:c1" not in cbs
    assert len(txt_cb.encode()) <= 64
    assert "copy:copyref12345" in cbs
    assert "status:statusref12345" in cbs
    assert "cost:costref12345" in cbs
    assert issued == ["copy", "txt", "cost", "status"]


def test_conversation_actions_omits_only_txt_when_txt_capacity_exhausted():
    def refs(scope):
        if scope == "txt":
            raise kb.CallbackRefCapacityExhausted(5000, 5000, scope)
        return f"{scope}ref12345"

    markup = kb.conversation_actions(
        "c1", has_reply=True, reply_cut=True, refs=refs
    )
    cbs = _callbacks(markup)
    assert not any(cb.startswith("txt:") for cb in cbs)
    assert "copy:copyref12345" in cbs
    assert "full:fullref12345" in cbs
    assert "status:statusref12345" in cbs
    assert "cost:costref12345" in cbs
    assert all(row for row in markup.inline_keyboard)


def test_conversation_actions_txt_capacity_keeps_mini_app_button():
    def refs(scope):
        if scope == "txt":
            raise kb.CallbackRefCapacityExhausted(5000, 5000, scope)
        return f"{scope}ref12345"

    markup = kb.conversation_actions(
        "c1",
        has_reply=True,
        mini_app_url="https://app.example.com/mini",
        refs=refs,
    )
    cbs = _callbacks(markup)
    assert not any(cb and cb.startswith("txt:") for cb in cbs)
    assert any(
        button.web_app and button.web_app["url"] == "https://app.example.com/mini"
        for row in markup.inline_keyboard
        for button in row
    )
    assert all(row for row in markup.inline_keyboard)


def test_conversation_actions_omits_status_when_capacity_exhausted():
    def refs(scope):
        if scope == "status":
            raise kb.CallbackRefCapacityExhausted(5000, 5000, scope)
        return "costref12345"

    cbs = _callbacks(kb.conversation_actions("c1", refs=refs))
    assert not any(cb.startswith("status:") for cb in cbs)
    assert "cost:costref12345" in cbs
    assert any(cb.startswith("files:") for cb in cbs)
    assert "list:0" in cbs


def test_conversation_actions_omits_only_cost_when_cost_capacity_exhausted():
    def refs(scope):
        if scope == "cost":
            raise kb.CallbackRefCapacityExhausted(5000, 5000, scope)
        return "statusref12345"

    cbs = _callbacks(kb.conversation_actions("c1", refs=refs))
    assert "status:statusref12345" in cbs
    assert not any(cb.startswith("cost:") for cb in cbs)
    assert any(cb.startswith("files:") for cb in cbs)
    assert "list:0" in cbs


def test_conversation_actions_omits_both_when_capacity_exhausted():
    def refs(scope):
        raise kb.CallbackRefCapacityExhausted(5000, 5000, scope)

    cbs = _callbacks(kb.conversation_actions("c1", refs=refs))
    assert not any(cb.startswith("status:") for cb in cbs)
    assert not any(cb.startswith("cost:") for cb in cbs)
    assert any(cb.startswith("files:") for cb in cbs)
    assert "list:0" in cbs
