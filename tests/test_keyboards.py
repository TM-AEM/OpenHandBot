from bot import keyboards as kb


def _callbacks(markup):
    return [b.callback_data for row in markup.inline_keyboard for b in row]


def test_main_menu_has_two_buttons():
    cbs = _callbacks(kb.main_menu())
    assert "list:0" in cbs
    assert "newchat" in cbs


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


def test_conversations_menu_keeps_status_out_of_buttons():
    """الحالة تُعرض في نهاية نص الرسالة، لا داخل أزرار القائمة."""
    items = [{"id": "c1", "title": "ع", "execution_status": "RUNNING", "sandbox_status": "ERROR"}]
    labels = [b.text for row in kb.conversations_menu(items, page=0, has_more=False).inline_keyboard
              for b in row]
    assert labels[0] == "ع"
    assert all("خطأ" not in t and "شغال" not in t for t in labels)


def test_conversations_menu_second_page_has_previous():
    items = [{"id": "c1", "title": "ع", "execution_status": "running"}]
    cbs = _callbacks(kb.conversations_menu(items, page=2, has_more=True))
    assert "list:1" in cbs
    assert "list:3" in cbs


def test_conversation_actions_has_new_buttons():
    cbs = _callbacks(kb.conversation_actions("c1"))
    # الأساسيات (رجوع) بتفضل ظاهرة؛ زر الحالة والرد والتحديث وإلغاء التوجيه اتشالوا.
    assert "list:0" in cbs
    assert not any(cb.startswith("status:") for cb in cbs)
    assert "open:c1" not in cbs
    assert "cancelroute" not in cbs
    assert "files:c1:0" not in cbs


def test_conversation_actions_files_button_is_retired():
    markup = kb.conversation_actions("c1")
    cbs = _callbacks(markup)
    labels = [button.text for row in markup.inline_keyboard for button in row]
    assert "files:c1:0" not in cbs
    assert "الملفات" not in labels
    assert not any(cb.startswith(("files:", "fbo:")) for cb in cbs)


# =====================================================================
# TASK 55 (المرحلة B): أزرار عرض الرد (عرض كامل فقط)
# =====================================================================
def test_conversation_actions_default_shape_unchanged():
    # الافتراضي (has_reply=False) بيسيب الشكل القديم بالظبط: مفيش أي زر رد.
    cbs = _callbacks(kb.conversation_actions("c1"))
    assert "copy:c1" not in cbs and "full:c1" not in cbs and "txt:c1" not in cbs


def test_manual_copy_and_txt_buttons_and_callbacks_are_absent():
    assert not hasattr(kb, "COPY_REPLY")
    assert not hasattr(kb, "TXT_REPLY")
    markup = kb.conversation_actions("c1", has_reply=True, reply_cut=True)
    labels = [button.text for row in markup.inline_keyboard for button in row]
    assert "📄 عرض للنسخ اليدوي" not in labels
    assert "ملف النص" not in labels
    assert not any(
        (button.callback_data or "").startswith(("copy:", "txt:"))
        for row in markup.inline_keyboard
        for button in row
    )


def test_conversation_actions_has_reply_without_cut_adds_full_reply_only():
    markup = kb.conversation_actions("c1", has_reply=True)
    cbs = _callbacks(markup)
    assert "copy:c1" not in cbs
    assert "full:c1" in cbs  # زر «عرض كامل» متاح مع أي رد
    assert "txt:c1" not in cbs


def test_conversation_actions_reply_cut_adds_full_reply_only():
    markup = kb.conversation_actions("c1", has_reply=True, reply_cut=True)
    cbs = _callbacks(markup)
    assert "full:c1" in cbs
    assert not any(cb.startswith(("copy:", "txt:")) for cb in cbs)


def test_conversation_actions_reply_callbacks_within_limit():
    cbs = _callbacks(kb.conversation_actions("a" * 36, has_reply=True, reply_cut=True))
    assert all(len(cb.encode()) <= 64 for cb in cbs)
    assert not any(cb.startswith(("copy:", "txt:")) for cb in cbs)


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









def test_conversation_actions_has_no_status_button():
    issued = []

    def refs(scope):
        issued.append(scope)
        return f"{scope}ref12345"

    cbs = _callbacks(kb.conversation_actions("c1", refs=refs))
    assert not any(cb.startswith("status:") for cb in cbs)
    assert issued == []


def test_conversation_actions_never_issues_copy_or_txt_ref():
    issued = []

    def refs(scope):
        issued.append(scope)
        return f"{scope}ref12345"

    cbs = _callbacks(kb.conversation_actions("c1", has_reply=True, refs=refs))
    assert "full:fullref12345" in cbs
    assert not any(cb.startswith(("copy:", "txt:")) for cb in cbs)
    assert issued == ["full"]
    assert not hasattr(kb, "COPY_REPLY")
    assert not hasattr(kb, "TXT_REPLY")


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
    assert not any(cb.startswith(("copy:", "txt:")) for cb in cbs)
    assert issued == ["full"]


def test_conversation_actions_omits_full_when_capacity_exhausted():
    def refs(scope):
        raise kb.CallbackRefCapacityExhausted(5000, 5000, scope)

    markup = kb.conversation_actions(
        "c1", has_reply=True, reply_cut=True, refs=refs
    )
    callbacks = _callbacks(markup)
    assert not any(cb.startswith(("full:", "copy:", "txt:")) for cb in callbacks)
    assert all(row for row in markup.inline_keyboard)


def test_conversation_actions_never_issues_status_ref():
    def refs(scope):
        return f"{scope}ref12345"

    cbs = _callbacks(kb.conversation_actions("c1", refs=refs))
    assert not any(cb.startswith("status:") for cb in cbs)
    assert not any(cb.startswith(("files:", "fbo:")) for cb in cbs)
    assert "list:0" in cbs


def test_conversation_actions_omits_both_when_capacity_exhausted():
    def refs(scope):
        raise kb.CallbackRefCapacityExhausted(5000, 5000, scope)

    cbs = _callbacks(kb.conversation_actions("c1", refs=refs))
    assert not any(cb.startswith("status:") for cb in cbs)
    assert not any(cb.startswith(("files:", "fbo:")) for cb in cbs)
    assert "list:0" in cbs
