"""Unit tests for test feedback."""

import html
from types import SimpleNamespace
from typing import cast
from unittest.mock import Mock

import pytest


def _make_message_box_stub():
    box = SimpleNamespace()
    box.Icon = SimpleNamespace(Question=object())
    box.StandardButton = SimpleNamespace(Yes=1, No=2)
    box.setIcon = Mock()
    box.setWindowTitle = Mock()
    box.setTextFormat = Mock()
    box.setText = Mock(side_effect=lambda value: vars(box).__setitem__("text", value))
    box.setStandardButtons = Mock()
    box.setDefaultButton = Mock()
    box.exec = Mock(return_value=box.StandardButton.Yes)
    box.text = ""
    box.set_localized_title = lambda key, **kwargs: box.setWindowTitle(box.translator(key, **kwargs))
    box.localize = lambda setter, key, **kwargs: setter(box.translator(key, **kwargs))
    box.localize_text = lambda control, key, **kwargs: control
    box.add_localized_button = lambda key, role: box.addButton(box.translator(key), role)
    factory = Mock(return_value=box)
    factory.Icon = box.Icon
    factory.StandardButton = box.StandardButton
    return factory, box


def test_ask_question_keeps_html_details(monkeypatch, qapp):
    from ui.common import feedback as feedback_module
    from ui.common.feedback import FeedbackManager

    factory, box = _make_message_box_stub()
    monkeypatch.setattr(feedback_module, "QMessageBox", factory)
    manager = FeedbackManager()

    result = manager.ask_question(
        "status.update_available",
        "status.update_available",
        "<b>New launcher version</b><br>Line 2",
        default_yes=True,
        details_is_html=True,
    )

    assert result is True
    assert box.text.endswith("<b>New launcher version</b><br>Line 2")
    box.setTextFormat.assert_called_once_with(feedback_module.Qt.TextFormat.RichText)


def test_closing_dependency_dialog_without_resolve_button_cancels(monkeypatch, qapp):
    from ui.common import feedback as feedback_module

    factory, box = _make_message_box_stub()
    factory.ButtonRole = SimpleNamespace(AcceptRole=1, ActionRole=2, RejectRole=3)
    box.addButton = Mock(side_effect=[object(), object()])
    box.clickedButton = Mock(return_value=None)
    monkeypatch.setattr(feedback_module, "QMessageBox", factory)

    assert feedback_module.FeedbackManager().ask_dependency_resolution(
        "Missing dependencies", can_activate=False, can_download=False,
    ) == "cancel"


def test_ask_question_escapes_plain_details(monkeypatch, qapp):
    from ui.common import feedback as feedback_module
    from ui.common.feedback import FeedbackManager

    factory, box = _make_message_box_stub()
    monkeypatch.setattr(feedback_module, "QMessageBox", factory)
    manager = FeedbackManager()

    result = manager.ask_question(
        "status.update_available",
        "status.update_available",
        "<b>New launcher version</b><br>Line 2",
        True,
    )

    assert result is True
    assert html.escape("<b>New launcher version</b><br>Line 2", quote=False) in box.text


def test_ask_text_question_uses_rich_text_message_box(monkeypatch, qapp):
    from ui.common import feedback as feedback_module
    from ui.common.feedback import FeedbackManager

    factory, box = _make_message_box_stub()
    monkeypatch.setattr(feedback_module, "QMessageBox", factory)
    manager = FeedbackManager()

    assert manager.ask_text_question("Confirm", "Use <mod>?", default_yes=True)

    box.setIcon.assert_called_once_with(factory.Icon.Question)
    box.setWindowTitle.assert_called_once_with("Confirm")
    box.setTextFormat.assert_called_once_with(feedback_module.Qt.TextFormat.RichText)
    assert box.text == "Use &lt;mod&gt;?"
    box.setStandardButtons.assert_called_once_with(
        factory.StandardButton.Yes | factory.StandardButton.No
    )
    box.setDefaultButton.assert_called_once_with(factory.StandardButton.Yes)


def test_show_message_does_not_escape_plain_apostrophes_to_entities(monkeypatch, qapp):
    from ui.common import feedback as feedback_module
    from ui.common.feedback import FeedbackManager

    factory, box = _make_message_box_stub()
    factory.Icon.Critical = object()
    factory.Icon.Warning = object()
    factory.Icon.Information = object()
    monkeypatch.setattr(feedback_module, "QMessageBox", factory)
    manager = FeedbackManager(
        tr_func=lambda key, **kwargs: {
            "dialogs.warning": "Warning",
            "errors.mod_no_files": "Mod '{mod_name}' has no files to install.",
        }.get(key, str(key)).format(**kwargs)
    )

    manager.show_message(
        "warning", "errors.mod_no_files", mod_name="CoolMod"
    )

    assert "&#x27;" not in box.text
    assert box.text == "Mod 'CoolMod' has no files to install."


def test_feedback_manager_scoped_translator_localizes_titles_and_messages(
    monkeypatch, qapp
):
    from ui.common import feedback as feedback_module
    from ui.common.feedback import FeedbackManager

    factory, box = _make_message_box_stub()
    monkeypatch.setattr(feedback_module, "QMessageBox", factory)
    manager = FeedbackManager(
        tr_func=lambda key, **_kwargs: {
            "dialogs.delete_save": "Delete save?",
            "dialogs.delete_save_confirmation": "Delete permanently?",
        }.get(key, f"[{key}]")
    )
    scoped = manager.scoped(
        lambda key, **_kwargs: {
            "dialogs.delete_save": "Delete save?",
            "dialogs.delete_save_confirmation": "Delete permanently?",
        }.get(key, f"[{key}]")
    )

    result = scoped.ask_question(
        "dialogs.delete_save",
        "dialogs.delete_save_confirmation",
    )

    assert result is True
    box.setWindowTitle.assert_called_once_with("Delete save?")
    assert "Delete permanently?" in box.text


def test_warning_keeps_windows_paths_and_the_complete_tool_error(monkeypatch, qapp):
    from ui.common.feedback import FeedbackManager

    manager = FeedbackManager()
    path = r"C:\new profile\mods\nowy\rozdzial 1.xdelta"
    details = f"xdelta3: file open failed: read: {path}: " + "path " * 44 + "\nxdelta exited with code 1"
    messages = []
    monkeypatch.setattr(manager, "_exec_patching_warning_dialog", lambda _title, body, *_args, **_kwargs: (messages.append(body) or "cancel", False))
    manager.ask_patching_warning("Patch failed", details)
    assert messages == ["Patch failed\n\n" + details]


def test_scrollable_warning_keeps_the_whole_body(monkeypatch, qapp):
    from ui.common.feedback import FeedbackManager

    manager = FeedbackManager()
    text = "\n".join(f"Warning {i}" for i in range(60))
    messages = []
    monkeypatch.setattr(manager, "_exec_patching_warning_dialog", lambda _title, body, *_args, **_kwargs: (messages.append(body) or "cancel", False))
    manager.ask_patching_warning(text)
    assert messages == [text]


def test_long_path_wraps_without_changing_the_copied_text(qapp, qtbot):
    from PyQt6.QtCore import Qt
    from PyQt6.QtWidgets import QTextEdit

    from ui.common.feedback import FeedbackManager, QMessageBox

    path = "C:\\" + "newpath\\" * 32 + "rozdzial 1.xdelta"
    box = QMessageBox()
    qtbot.addWidget(box)
    box.setStyleSheet("QLabel { font-size: 18px; }")
    box.setTextFormat(Qt.TextFormat.RichText)
    box.setText(FeedbackManager._format_html("Patch failed", path))
    box.show()
    qapp.processEvents()
    view = box.findChild(QTextEdit)
    assert view.isVisible() and view.isReadOnly()
    assert view.toPlainText().endswith(path)
    for bar in (view.horizontalScrollBar(), view.verticalScrollBar()):
        assert bar is not None and bar.maximum() == 0


def test_a_themed_long_message_shows_its_last_line_and_follows_a_new_text(qapp, qtbot, monkeypatch):
    from PyQt6.QtCore import QRect, Qt
    from PyQt6.QtWidgets import QTextEdit

    from services.localization_service import tr
    from ui.common.feedback import FeedbackManager, QMessageBox

    screen = SimpleNamespace(availableGeometry=lambda: QRect(0, 0, 800, 600))
    monkeypatch.setattr(QMessageBox, "screen", lambda self: screen)
    box = QMessageBox()
    qtbot.addWidget(box)
    box.setStyleSheet("QLabel { font-size: 12px; } QTextEdit { border: 2px solid red; padding: 8px; min-height: 100px; font-size: 18px; }")
    box.setTextFormat(Qt.TextFormat.RichText)
    box.setText(FeedbackManager._format_html("Patch failed", "\n".join(f"line {i}" for i in range(500))))
    box.show()
    qapp.processEvents()
    view = box.findChild(QTextEdit)
    bar = view.verticalScrollBar()
    assert bar is not None and bar.maximum() == 0
    assert view.toPlainText().endswith("…\n" + tr("ui.details_in_log"))
    box.setText(FeedbackManager._format_html("Second <text> & more"))
    qapp.processEvents()
    assert view.toPlainText() == "Second <text> & more"
    assert view.height() < 100


@pytest.mark.parametrize("details", ["word " * 280, "漢" * 1400, "x" * 3000])
def test_wrapped_error_fits_small_screen_and_shows_where_to_read_the_rest(qapp, monkeypatch, details):
    from PyQt6.QtCore import QRect, QTimer

    from services.localization_service import tr
    from ui.common.feedback import FeedbackManager, QMessageBox

    screen = SimpleNamespace(availableGeometry=lambda: QRect(0, 0, 800, 600))
    monkeypatch.setattr(QMessageBox, "screen", lambda self: screen)
    parent = QMessageBox()
    parent.setStyleSheet("QLabel { font-size: 18px; }")
    shown = []

    def inspect():
        box = qapp.activeModalWidget()
        shown.append((box.height(), html.unescape(box.text())))
        box.reject()

    QTimer.singleShot(0, inspect)
    FeedbackManager(parent).show_message("error", "errors.mod_patching_failed", details)
    (height, text), = shown
    assert height < 600
    assert details[:100] in text
    assert text.endswith(tr("ui.details_in_log"))


@pytest.mark.parametrize("action", ["continue", "cancel", "report", "close"])
def test_long_patching_warning_keeps_actions_on_screen(monkeypatch, qapp, qtbot, action):
    from PyQt6.QtCore import QRect, QTimer
    from PyQt6.QtGui import QScreen
    from PyQt6.QtWidgets import QMessageBox, QPlainTextEdit, QPushButton

    from services.localization_service import tr
    from services.warning_service import create_warning_event
    from ui.common import feedback as module
    from ui.common.dialog_theme import DynamicDialog

    class SmallScreenDialog(DynamicDialog):
        def screen(self):
            return cast(QScreen, SimpleNamespace(availableGeometry=lambda: QRect(0, 0, 800, 600)))

    monkeypatch.setattr(module, "QDialog", SmallScreenDialog)
    errors = []

    def interact():
        dialog = qapp.activeModalWidget()
        if dialog is None:
            QTimer.singleShot(10, interact)
            return
        try:
            qtbot.addWidget(dialog)
            assert dialog.height() <= 520
            assert dialog.width() <= 760
            scroll = dialog.findChild(QPlainTextEdit)
            assert scroll.verticalScrollBar().maximum() > 0
            assert "line 999" in scroll.toPlainText()
            assert scroll.horizontalScrollBar().maximum() == 0
            for button in dialog.findChildren(QPushButton):
                assert dialog.rect().contains(button.rect().translated(button.mapTo(dialog, button.rect().topLeft())))
            if action == "close":
                from PyQt6.QtWidgets import QCheckBox

                assert dialog.findChild(QCheckBox) is not None
                assert [button.text() for button in dialog.findChildren(QPushButton)] == [tr("common.close")]
            key = {"close": "common.close", "continue": "dialogs.patching_warning.continue_button", "cancel": "dialogs.patching_warning.cancel_button", "report": "dialogs.conflicts.open_report"}[action]
            next(button for button in dialog.findChildren(QPushButton) if button.text() == tr(key)).click()
        except Exception as error:
            errors.append(error)
        finally:
            if dialog.isVisible():
                dialog.reject()

    QTimer.singleShot(0, interact)
    manager = module.FeedbackManager()
    result, disabled = manager._exec_patching_warning_dialog(
        "Warning", "x" * 3000 + "\n".join(f"Report line {index}" for index in range(1000)),
        QMessageBox.Icon.Warning, True, action != "close",
        warning_event=create_warning_event("patching_warning", fallback_message="Failed", fatal=True) if action == "close" else None,
    )
    assert not errors, errors
    assert result == ("cancel" if action == "close" else action)
    assert not disabled


@pytest.mark.parametrize(
    ("method", "arguments", "button", "answer"),
    [
        ("ask_operation_recovery_failure", ("locked", "C:/G3M"), "data_root.retry", "retry"),
        ("ask_operation_recovery_failure", ("locked", "C:/G3M"), "dialogs.patching_warning.leave_files", "keep"),
        ("ask_operation_recovery_failure", ("locked", "C:/G3M"), None, "cancel"),
        ("ask_operation_recovery_conflict", ("C:/game/data.win",), "dialogs.patching_warning.force_restore", "force"),
        ("ask_operation_recovery_conflict", ("C:/game/data.win",), None, "keep"),
    ],
)
def test_recovery_dialogs_answer_with_the_pressed_button(qapp, qtbot, method, arguments, button, answer):
    from PyQt6.QtCore import QTimer
    from PyQt6.QtWidgets import QMessageBox, QPushButton

    from services.localization_service import tr
    from ui.common.feedback import FeedbackManager

    manager = FeedbackManager(None)
    manager._should_show_dialog = lambda: True
    shown = []

    def press():
        box = next(widget for widget in qapp.topLevelWidgets() if isinstance(widget, QMessageBox) and widget.isVisible())
        shown.append(box.text())
        if button is None:
            box.reject()
        else:
            next(item for item in box.findChildren(QPushButton) if item.text() == tr(button)).click()

    QTimer.singleShot(200, press)
    assert getattr(manager, method)(*arguments) == answer
    assert all(argument in shown[0] for argument in arguments)
