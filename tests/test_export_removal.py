"""OHB2-REMOVE-EXPORT: the export button and export feature are permanently gone."""
from __future__ import annotations

import inspect

import bot.handlers as handlers
import bot.keyboards as keyboards
from bot import features

EXPLANATORY_TEXT = "بيبعتلك الرد جوه code block"




def test_export_is_not_a_feature_flag():
    assert "export" not in features.HIDDEN_FEATURES


def test_keyboard_has_no_export_button():
    callbacks = [
        button.callback_data
        for row in keyboards.conversation_actions("c1").inline_keyboard
        for button in row
        if button.callback_data
    ]
    assert not any(cb.startswith("export:") for cb in callbacks)
    labels = [
        button.text
        for row in keyboards.conversation_actions("c1").inline_keyboard
        for button in row
    ]
    assert not any("تصدير" in label for label in labels)


def test_explanatory_copy_is_removed():
    source = inspect.getsource(handlers._open_conversation_view)
    assert EXPLANATORY_TEXT not in source
