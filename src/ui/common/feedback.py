"""User feedback and dialog management."""

import html
import json
import logging
from dataclasses import replace
from typing import TYPE_CHECKING, cast, override

from PyQt6.QtCore import QObject, Qt, pyqtSignal
from PyQt6.QtGui import QScreen, QTextDocument
from PyQt6.QtWidgets import (
    QCheckBox,
    QHBoxLayout,
    QLabel,
    QPlainTextEdit,
    QPushButton,
    QStyle,
    QTextEdit,
    QVBoxLayout,
)

from services.localization_service import tr
from services.warning_service import (
    WarningEvent,
    WarningSeverity,
    get_warning_definition,
    normalize_warning_preferences,
)
from ui.common.dialog_theme import DynamicDialog as QDialog
from ui.common.dialog_theme import DynamicMessageBox
from utils.process_utils import (
    SCROLL_DIALOG_MAX_CHARS,
    SCROLL_DIALOG_MAX_LINES,
    limit_dialog_text,
)

if TYPE_CHECKING:
    from models.app_state import AppState

logger = logging.getLogger(__name__)


def _html(text: str) -> str:
    return html.escape(text, quote=False).replace("\n", "<br>")


class QMessageBox(DynamicMessageBox):
    """Fit plain diagnostics after Qt has applied the theme and wrapped the text."""

    _view: QTextEdit | None = None
    _view_height = 0

    @override
    def setText(self, a0: str | None) -> None:
        super().setText(a0)
        if self._view is not None:
            self._fill_view(self._view)

    @override
    def showEvent(self, a0) -> None:
        super().showEvent(a0)
        screen = self.screen()
        label = self.findChild(QLabel, "qt_msgbox_label")
        layout = self.layout()
        if screen is None or label is None or layout is None or label.isHidden():
            return
        available = screen.availableGeometry()
        height = available.height() - 80 - (self.height() - label.height())
        width = available.width() - 40 - (self.width() - label.width())
        if label.height() <= height and label.minimumSizeHint().width() <= label.width() <= width:
            return
        if "<" in self.text().replace("<br>", ""):  # The update prompt supplies its own rich text.
            return
        # A label can clip an unbroken path. Wrap it without inserting characters into copied text.
        view = QTextEdit(self)
        font = label.font()
        size = f"{font.pixelSize()}px" if font.pixelSize() > 0 else f"{font.pointSizeF()}pt"
        # The theme gives text fields a border, a minimum height and a larger font.
        view.setStyleSheet(
            "QTextEdit { border: none; padding: 0; margin: 0; background: transparent; min-height: 0; "
            f"font-size: {size}; }}"
        )
        view.setReadOnly(True)
        # The text is cut to fit, and a bar shown before the final size would take room from it.
        view.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        view.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        view.setFixedWidth(min(760, width))
        layout.replaceWidget(label, view)
        label.hide()
        view.show()
        self._view, self._view_height = view, height
        self._fill_view(view)

    def _fill_view(self, view: QTextEdit) -> None:
        text = html.unescape(self.text().replace("<br>", "\n"))
        document = cast(QTextDocument, view.document())
        document.setTextWidth(view.width())
        view.setPlainText(text)
        if document.size().height() > self._view_height:
            text = self._fit_text(document, text, self._view_height)
            super().setText(_html(text))
            view.setPlainText(text)
        view.setFixedHeight(min(self._view_height, int(document.size().height()) + 2))
        layout = self.layout()
        if layout is not None:
            self.setFixedSize(layout.sizeHint())

    @staticmethod
    def _fit_text(document: QTextDocument, text: str, height: int) -> str:
        suffix = "…\n" + tr("ui.details_in_log")
        low, high = 0, len(text) - len(suffix)
        while high - low > 1:
            mid = (low + high) // 2
            document.setPlainText(text[:mid].rstrip() + suffix)
            if document.size().height() <= height:
                low = mid
            else:
                high = mid
        # No line limit: a long list was counted before, and a second count would be too low.
        return limit_dialog_text(text, len(text), low + len(suffix))


def safe_show_message(feedback_service, level: str, title: str, message: str) -> None:
    try:
        feedback_service.show_message(level, title, message)
    except Exception:
        logger.warning("Feedback message failed", exc_info=True)


class FeedbackManager(QObject):
    """Manages user feedback through dialogs and status messages."""

    status_updated = pyqtSignal(str, str)

    def __init__(self, parent_widget=None, tr_func=None) -> None:
        super().__init__()
        self.parent_widget = parent_widget
        self.app_state: AppState | None = None
        self._tr = tr_func or tr

    def _should_show_dialog(self):
        if self.app_state and hasattr(self.app_state, "game_is_running"):
            return not self.app_state.game_is_running
        return True

    @staticmethod
    def _format_html(message: str, details: str = "") -> str:
        text = f"{message}\n\n{details}" if details else message
        return _html(limit_dialog_text(text, SCROLL_DIALOG_MAX_LINES, SCROLL_DIALOG_MAX_CHARS))

    @staticmethod
    def _warning_text(message: str, details: str) -> str:
        body = limit_dialog_text(message, SCROLL_DIALOG_MAX_LINES, SCROLL_DIALOG_MAX_CHARS)
        if not details:
            return body
        return body + "\n\n" + limit_dialog_text(details, SCROLL_DIALOG_MAX_LINES, SCROLL_DIALOG_MAX_CHARS)

    def show_message(
        self, message_type: str, message_key: str, details: str = "", **kwargs
    ):
        if not self._should_show_dialog():
            return
        t = self._tr
        type_map = {
            "error": (QMessageBox.Icon.Critical, "errors.error"),
            "warning": (QMessageBox.Icon.Warning, "dialogs.warning"),
            "info": (QMessageBox.Icon.Information, "dialogs.info"),
            "success": (QMessageBox.Icon.Information, "dialogs.success"),
        }
        icon, title = type_map.get(
            message_type, (QMessageBox.Icon.Information, "dialogs.success")
        )
        msg_box = QMessageBox(self.parent_widget)
        msg_box.translator = t
        msg_box.setIcon(icon)
        msg_box.set_localized_title(title)
        msg_box.setTextFormat(Qt.TextFormat.RichText)
        msg_box.localize(lambda text: msg_box.setText(self._format_html(text, details)), message_key, **kwargs)
        msg_box.exec()

    def ask_question(
        self,
        title_key: str,
        message_key: str,
        details: str = "",
        default_yes: bool = False,
        details_is_html: bool = False,
        **kwargs,
    ) -> bool:
        if not self._should_show_dialog():
            return False
        t = self._tr
        msg_box = QMessageBox(self.parent_widget)
        msg_box.translator = t
        msg_box.setIcon(QMessageBox.Icon.Question)
        msg_box.set_localized_title(title_key, **kwargs)
        msg_box.setTextFormat(Qt.TextFormat.RichText)
        if details and details_is_html:
            msg_box.localize(lambda text: msg_box.setText(self._format_html(text) + "<br><br>" + details), message_key, **kwargs)
        else:
            msg_box.localize(lambda text: msg_box.setText(self._format_html(text, details)), message_key, **kwargs)
        msg_box.setStandardButtons(
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
        )
        if default_yes:
            msg_box.setDefaultButton(QMessageBox.StandardButton.Yes)
        else:
            msg_box.setDefaultButton(QMessageBox.StandardButton.No)
        reply = msg_box.exec()
        return reply == QMessageBox.StandardButton.Yes

    def ask_update(self, details: str) -> str:
        if not self._should_show_dialog():
            return "later"
        box = QMessageBox(self.parent_widget)
        box.translator = self._tr
        box.setIcon(QMessageBox.Icon.Question)
        box.set_localized_title("status.update_available")
        box.setTextFormat(Qt.TextFormat.RichText)
        box.setText(details)
        box.setStandardButtons(QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
        skip = box.add_localized_button("dialogs.skip_version", QMessageBox.ButtonRole.ActionRole)
        box.setDefaultButton(QMessageBox.StandardButton.Yes)
        box.setEscapeButton(QMessageBox.StandardButton.No)
        if box.exec() == QMessageBox.StandardButton.Yes:
            return "install"
        return "skip" if box.clickedButton() is skip else "later"

    def ask_text_question(
        self, title: str, message: str, *, default_yes: bool = False
    ) -> bool:
        if not self._should_show_dialog():
            return False
        msg_box = QMessageBox(self.parent_widget)
        msg_box.translator = self._tr
        msg_box.setIcon(QMessageBox.Icon.Question)
        msg_box.setWindowTitle(title)
        msg_box.setTextFormat(Qt.TextFormat.RichText)
        msg_box.setText(self._format_html(message))
        msg_box.setStandardButtons(
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
        )
        msg_box.setDefaultButton(
            QMessageBox.StandardButton.Yes
            if default_yes
            else QMessageBox.StandardButton.No
        )
        return msg_box.exec() == QMessageBox.StandardButton.Yes

    def ask_relation_arrangement(self, message: str, details: str = "") -> str:
        """Offer the one safe profile-order change suggested by operation relations."""
        if not self._should_show_dialog():
            return "cancel"
        msg_box = QMessageBox(self.parent_widget)
        msg_box.translator = self._tr
        msg_box.setIcon(QMessageBox.Icon.Warning)
        msg_box.set_localized_title("dialogs.patching_warning.title")
        msg_box.setTextFormat(Qt.TextFormat.RichText)
        msg_box.setText(self._format_html(message, details))
        apply_button = msg_box.add_localized_button("dialogs.patching_warning.apply_arrangement", QMessageBox.ButtonRole.AcceptRole)
        continue_button = msg_box.add_localized_button("dialogs.patching_warning.launch_without_changes", QMessageBox.ButtonRole.ActionRole)
        msg_box.add_localized_button("dialogs.patching_warning.cancel_button", QMessageBox.ButtonRole.RejectRole)
        msg_box.setDefaultButton(continue_button)
        msg_box.exec()
        if msg_box.clickedButton() is apply_button:
            return "apply"
        if msg_box.clickedButton() is continue_button:
            return "continue"
        return "cancel"

    def ask_dependency_activation(self, message: str, details: str = "") -> str:
        """Offer to activate installed dependencies without changing launch implicitly."""
        if not self._should_show_dialog():
            return "cancel"
        msg_box = QMessageBox(self.parent_widget)
        msg_box.translator = self._tr
        msg_box.setIcon(QMessageBox.Icon.Question)
        msg_box.set_localized_title("dialogs.patching_warning.title")
        msg_box.setTextFormat(Qt.TextFormat.RichText)
        msg_box.setText(self._format_html(message, details))
        activate_button = msg_box.add_localized_button("dialogs.patching_warning.activate_dependencies", QMessageBox.ButtonRole.AcceptRole)
        continue_button = msg_box.add_localized_button("dialogs.patching_warning.launch_without_dependencies", QMessageBox.ButtonRole.ActionRole)
        msg_box.add_localized_button("dialogs.patching_warning.cancel_button", QMessageBox.ButtonRole.RejectRole)
        msg_box.setDefaultButton(activate_button)
        msg_box.exec()
        if msg_box.clickedButton() is activate_button:
            return "activate"
        if msg_box.clickedButton() is continue_button:
            return "continue"
        return "cancel"

    def ask_operation_recovery_failure(self, details: str, backup_folder: str) -> str:
        """Let the user retry the restore, leave the files as they are, or stop; closing the box stops."""
        if not self._should_show_dialog():
            return "cancel"
        msg_box = QMessageBox(self.parent_widget)
        msg_box.translator = self._tr
        msg_box.setIcon(QMessageBox.Icon.Warning)
        msg_box.set_localized_title("dialogs.patching_warning.title")
        text = self._tr("dialogs.patching_warning.recovery_failed", folder=backup_folder)
        msg_box.setTextFormat(Qt.TextFormat.RichText)
        msg_box.setText(self._format_html(text, details))
        retry_button = msg_box.add_localized_button("data_root.retry", QMessageBox.ButtonRole.AcceptRole)
        keep_button = msg_box.add_localized_button("dialogs.patching_warning.leave_files", QMessageBox.ButtonRole.DestructiveRole)
        cancel_button = msg_box.add_localized_button("dialogs.patching_warning.cancel_button", QMessageBox.ButtonRole.RejectRole)
        msg_box.setDefaultButton(retry_button)
        msg_box.setEscapeButton(cancel_button)
        msg_box.exec()
        if msg_box.clickedButton() is retry_button:
            return "retry"
        return "keep" if msg_box.clickedButton() is keep_button else "cancel"

    def ask_operation_recovery_conflict(self, details: str) -> str:
        """Let the user force the restore or keep external edits; closing the box keeps them."""
        if not self._should_show_dialog():
            return "keep"
        msg_box = QMessageBox(self.parent_widget)
        msg_box.translator = self._tr
        msg_box.setIcon(QMessageBox.Icon.Warning)
        msg_box.set_localized_title("dialogs.patching_warning.title")
        text = self._tr("dialogs.patching_warning.recovery_conflict")
        msg_box.setTextFormat(Qt.TextFormat.RichText)
        msg_box.setText(self._format_html(text, details))
        force_button = msg_box.add_localized_button("dialogs.patching_warning.force_restore", QMessageBox.ButtonRole.DestructiveRole)
        keep_button = msg_box.add_localized_button("dialogs.patching_warning.keep_external_changes", QMessageBox.ButtonRole.RejectRole)
        msg_box.setDefaultButton(keep_button)
        msg_box.setEscapeButton(keep_button)
        msg_box.exec()
        return "force" if msg_box.clickedButton() is force_button else "keep"

    def ask_dependency_resolution(
        self,
        message: str,
        details: str = "",
        can_download: bool = False,
        can_activate: bool = True,
    ) -> str:
        """Let the user resolve required mods or explicitly launch without them."""
        if not self._should_show_dialog():
            return "cancel"
        msg_box = QMessageBox(self.parent_widget)
        msg_box.translator = self._tr
        msg_box.setIcon(QMessageBox.Icon.Question)
        msg_box.set_localized_title("dialogs.patching_warning.title")
        msg_box.setTextFormat(Qt.TextFormat.RichText)
        msg_box.setText(self._format_html(message, details))
        resolve_button = None
        if can_download or can_activate:
            resolve_button = msg_box.add_localized_button("dialogs.patching_warning.install_and_activate_dependencies"
                    if can_download
                    else "dialogs.patching_warning.activate_dependencies", QMessageBox.ButtonRole.AcceptRole)
        continue_button = msg_box.add_localized_button("dialogs.patching_warning.launch_selected_mods", QMessageBox.ButtonRole.ActionRole)
        msg_box.add_localized_button("dialogs.patching_warning.cancel_button", QMessageBox.ButtonRole.RejectRole)
        msg_box.setDefaultButton(resolve_button or continue_button)
        msg_box.exec()
        clicked_button = msg_box.clickedButton()
        if resolve_button is not None and clicked_button is resolve_button:
            return "resolve"
        if clicked_button is continue_button:
            return "continue"
        return "cancel"

    def ask_patching_warning(
        self,
        message: str | WarningEvent,
        details: str = "",
        report_path: str | None = None,
    ) -> bool:
        if not self._should_show_dialog():
            return False
        icon = QMessageBox.Icon.Warning
        title = self._tr("dialogs.patching_warning.title")
        warning_id = ""
        if isinstance(message, WarningEvent):
            definition = get_warning_definition(message.warning_id)
            warning_id = definition.warning_id
            context = message.context
            title = self._tr("dialogs.error" if message.fatal else definition.title_key, **context)
            body = self._tr(definition.body_key, **context)
            message_text = message.fallback_message or body
            details = message.details or details
            report_path = message.report_path or report_path
            icon = {
                WarningSeverity.CRITICAL: QMessageBox.Icon.Critical,
                WarningSeverity.MAJOR: QMessageBox.Icon.Warning,
                WarningSeverity.MINOR: QMessageBox.Icon.Information,
            }[definition.severity]
        else:
            message_text = message
        while True:
            action, dont_show_again = self._exec_patching_warning_dialog(
                title,
                self._warning_text(message_text, details),
                icon,
                bool(warning_id),
                bool(report_path),
                warning_event=replace(message, details=details) if isinstance(message, WarningEvent) else None,
            )
            if dont_show_again:
                self._disable_warning(warning_id)
            if action == "continue":
                return True
            if action in {"cancel", ""}:
                return False
            if action == "report" and report_path:
                from ui.dialogs.conflicts_dialog import ConflictsDialog

                ConflictsDialog(report_path, parent=self.parent_widget).exec()

    def _exec_patching_warning_dialog(
        self,
        title: str,
        message_text: str,
        icon: QMessageBox.Icon,
        allow_disable: bool,
        has_report: bool,
        *,
        warning_event: WarningEvent | None = None,
    ) -> tuple[str, bool]:
        dialog = QDialog(self.parent_widget)
        dialog.translator = self._tr
        dialog.setWindowTitle(title)
        dialog.setModal(True)
        available = cast(QScreen, dialog.screen()).availableGeometry()
        dialog.setMinimumWidth(min(420, available.width() - 40))
        dialog.setMaximumSize(available.width() - 40, available.height() - 80)
        dialog.resize(min(760, dialog.maximumWidth()), min(460, dialog.maximumHeight()))
        dialog.setObjectName("patching_warning_dialog")
        result = {"action": "cancel"}

        root = QVBoxLayout(dialog)
        root.setContentsMargins(14, 12, 14, 12)
        root.setSpacing(12)

        body = QHBoxLayout()
        body.setSpacing(12)
        icon_label = QLabel(dialog)
        icon_label.setAlignment(Qt.AlignmentFlag.AlignTop)
        icon_map = {
            QMessageBox.Icon.Critical: QStyle.StandardPixmap.SP_MessageBoxCritical,
            QMessageBox.Icon.Warning: QStyle.StandardPixmap.SP_MessageBoxWarning,
            QMessageBox.Icon.Information: QStyle.StandardPixmap.SP_MessageBoxInformation,
        }
        pixmap = cast(QStyle, dialog.style()).standardIcon(
            icon_map.get(icon, QStyle.StandardPixmap.SP_MessageBoxWarning)
        ).pixmap(32, 32)
        icon_label.setPixmap(pixmap)
        body.addWidget(icon_label, 0, Qt.AlignmentFlag.AlignTop)

        message_view = QPlainTextEdit(dialog)
        message_view.setReadOnly(True)
        message_view.setFrameShape(QPlainTextEdit.Shape.NoFrame)
        message_view.setPlainText(message_text)
        if warning_event is not None:
            definition = get_warning_definition(warning_event.warning_id)
            dialog.set_localized_title("dialogs.error" if warning_event.fatal else definition.title_key, **warning_event.context)
            if not warning_event.fallback_message:
                dialog.localize(
                    lambda text: message_view.setPlainText(self._warning_text(text, warning_event.details)),
                    definition.body_key,
                    owner=message_view,
                    **warning_event.context,
                )
        body.addWidget(message_view, 1)
        root.addLayout(body)

        buttons = QHBoxLayout()
        buttons.setSpacing(8)
        dont_show_checkbox = None
        if allow_disable:
            dont_show_checkbox = dialog.localize_text(QCheckBox(dialog), "dialogs.patching_warning.dont_show_again")
            root.addWidget(dont_show_checkbox, 0, Qt.AlignmentFlag.AlignLeft)
        buttons.addStretch(1)

        if has_report:
            report_btn = dialog.localize_text(QPushButton(dialog), "dialogs.conflicts.open_report")
            report_btn.clicked.connect(lambda: (result.update(action="report"), dialog.accept()))
            buttons.addWidget(report_btn)

        fatal = warning_event is not None and warning_event.fatal
        if not fatal:
            continue_btn = dialog.localize_text(QPushButton(dialog), "dialogs.patching_warning.continue_button")
            continue_btn.clicked.connect(lambda: (result.update(action="continue"), dialog.accept()))
            buttons.addWidget(continue_btn)
        cancel_btn = dialog.localize_text(
            QPushButton(dialog), "common.close" if fatal else "dialogs.patching_warning.cancel_button"
        )
        cancel_btn.clicked.connect(lambda: (result.update(action="cancel"), dialog.reject()))
        buttons.addWidget(cancel_btn)
        root.addLayout(buttons)
        cancel_btn.setDefault(True)
        dialog.exec()
        return result["action"], bool(dont_show_checkbox and dont_show_checkbox.isChecked())

    def _disable_warning(self, warning_id: str) -> None:
        if not warning_id or self.app_state is None:
            return
        config = getattr(self.app_state, "local_config", None)
        if not isinstance(config, dict):
            return
        prefs = normalize_warning_preferences(config)
        overrides = prefs.setdefault("warning_overrides", {})
        overrides[warning_id] = False
        config_path = getattr(self.app_state, "config_path", "")
        if not config_path:
            return
        try:
            with open(config_path, "w", encoding="utf-8") as f:
                json.dump(config, f, indent=4, ensure_ascii=False)
        except Exception:
            logger.warning("Failed to persist warning preference", exc_info=True)

    def update_status(self, message: str, color: str = ""):
        self.status_updated.emit(message, color)

    def scoped(self, tr_func=None):
        return _ScopedFeedbackManager(self, tr_func or self._tr)


class _ScopedFeedbackManager(FeedbackManager):
    """Delegates feedback behavior while overriding translation scope."""

    def __init__(self, base_manager: FeedbackManager, tr_func) -> None:
        QObject.__init__(self)
        self._base_manager = base_manager
        self._tr = tr_func

    def __getattr__(self, name) -> object:
        return getattr(self._base_manager, name)

    def show_message(
        self, message_type: str, message_key: str, details: str = "", **kwargs
    ):
        return FeedbackManager.show_message(
            self,
            message_type,
            message_key,
            details,
            **kwargs,
        )

    def ask_question(
        self,
        title_key: str,
        message_key: str,
        details: str = "",
        default_yes: bool = False,
        details_is_html: bool = False,
        **kwargs,
    ) -> bool:
        return FeedbackManager.ask_question(
            self,
            title_key,
            message_key,
            details,
            default_yes,
            details_is_html,
            **kwargs,
        )

    def ask_patching_warning(
        self,
        message: str | WarningEvent,
        details: str = "",
        report_path: str | None = None,
    ) -> bool:
        return FeedbackManager.ask_patching_warning(
            self,
            message,
            details,
            report_path,
        )

    def update_status(self, message: str, color: str = ""):
        self._base_manager.update_status(message, color)

    def _should_show_dialog(self):
        return self._base_manager._should_show_dialog()

    @property
    def parent_widget(self):
        return self._base_manager.parent_widget
