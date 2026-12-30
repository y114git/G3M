"""Widget for mod cards in browser-style views."""

import logging

from PyQt6.QtCore import QObject, QRunnable, Qt, QThreadPool, QTimer, pyqtSignal
from PyQt6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from adapters.gamebanana_adapter import GameBananaAPI
from services.localization_service import tr
from ui.common.styling import (
    get_border_radius,
    get_card_button_metrics,
    get_theme_color,
    get_widget_dimensions,
)
from ui.utils.thread_lifetime import release_on_owner_thread
from ui.utils.ui_utils import UIAnimator
from utils.date_format import format_stored_date
from utils.mod.utils import get_mod_id, is_gamebanana_id
from utils.path_utils import colored_icon

from .base_mod_widget import BaseModWidget

logger = logging.getLogger(__name__)


_compatibility_job_pool = QThreadPool()
_compatibility_job_pool.setMaxThreadCount(3)


class _CompatibilityJobRegistry(QObject):
    """Keeps job signals alive until their queued completion handler runs."""

    def __init__(self) -> None:
        super().__init__()
        self._jobs = {}

    def retain(self, job) -> None:
        self._jobs[job.signals] = job
        job.signals.finished.connect(self._release)

    def release(self, job) -> None:
        self._jobs.pop(job.signals, None)

    def _release(self, _mod_data) -> None:
        self._jobs.pop(self.sender(), None)

    def clear(self) -> None:
        self._jobs.clear()


_compatibility_jobs = _CompatibilityJobRegistry()


def shutdown_compatibility_job_pool(timeout_ms: int) -> None:
    _compatibility_job_pool.clear()
    _compatibility_job_pool.waitForDone(timeout_ms)
    _compatibility_jobs.clear()


class CompatibilityCheckJobSignals(QObject):
    compatibility_checked = pyqtSignal(object, dict)
    finished = pyqtSignal(object)


class CompatibilityCheckJob(QRunnable):
    def __init__(self, mod_data) -> None:
        super().__init__()
        self.mod_data = mod_data
        self.signals = CompatibilityCheckJobSignals()

    def _emit(self, name: str, *args) -> None:
        try:
            # Looking up the signal of a released object raises too.
            getattr(self.signals, name).emit(*args)
        except RuntimeError:
            logger.debug("Compatibility check finished after its UI was released")

    def run(self):
        try:
            from utils.mod.utils import parse_gamebanana_mod_id

            key = get_mod_id(self.mod_data)
            gb_type, gb_id = parse_gamebanana_mod_id(key)
            if not gb_id:
                return
            from adapters.gamebanana_adapter import GameBananaAPI

            api = GameBananaAPI()
            itemtype = "Wip" if gb_type == "wip" else "Mod"
            compat = api.get_supported_files_for_mod(int(gb_id), itemtype=itemtype)
            self._emit("compatibility_checked", self.mod_data, compat)
        except Exception as e:
            logger.warning(
                f"CompatibilityCheckJob: Error checking compatibility: {e}",
                exc_info=True,
            )
        finally:
            self._emit("finished", self.mod_data)
            release_on_owner_thread(self.signals)


class ModCardWidget(BaseModWidget):
    download_requested = pyqtSignal(object)
    uninstall_requested = pyqtSignal(object)
    details_requested = pyqtSignal(object)

    def __init__(self, mod_data, parent=None, parent_app=None) -> None:
        super().__init__(mod_data, parent)
        self.hide()
        if parent_app:
            self.parent_app = parent_app
        elif parent and hasattr(parent, "parent_app"):
            self.parent_app = parent.parent_app
        elif parent:
            current = parent
            while current:
                if hasattr(current, "mod_service") or hasattr(current, "app_state"):
                    self.parent_app = current
                    break
                current = current.parent() if hasattr(current, "parent") else None
        self.is_installed = False
        self._last_icon = getattr(mod_data, "icon", None) or getattr(
            mod_data, "icon_path", None
        )
        self.frame_selector = "modCard"
        self.setObjectName("modCard")
        self.setFrameShape(QFrame.Shape.StyledPanel)
        self.setFixedHeight(self._card_height())
        self._compatibility_job_queued = False
        self._init_ui()
        self._check_installation_status()
        self.update_action_button_state()
        self._update_style()
        if self.is_installed and hasattr(self, "action_button"):
            self._apply_unaction_button_style()
        if is_gamebanana_id(get_mod_id(self.mod_data)):
            QTimer.singleShot(350, self._do_start_compatibility_check)
        UIAnimator.fade_in(
            self,
            200,
            getattr(self.parent_app, "app_state", None)
            if getattr(self, "parent_app", None)
            else None,
        )

    def _update_style(self):
        super()._update_style()
        for attr in ("created_label_title", "updated_label_title"):
            label = getattr(self, attr, None)
            if label:
                label.setStyleSheet(f"color: {self._get_theme_text_color()};")
        if hasattr(self, "action_button"):
            if self.is_installed:
                self._apply_unaction_button_style()
            else:
                self._apply_download_style()

    def _get_theme_text_color(self, fallback="#e8e9eb"):
        config = self._resolve_theme_config()
        return get_theme_color(config, "main_text", fallback) if config else fallback

    def _get_theme_border_color(self, fallback="#039d5b"):
        config = self._resolve_theme_config()
        return get_theme_color(config, "border", fallback) if config else fallback

    def _get_app_state(self):
        if self.parent_app and hasattr(self.parent_app, "app_state"):
            return self.parent_app.app_state
        return None

    def _get_downloads_manager(self):
        if self.parent_app and hasattr(self.parent_app, "downloads_manager"):
            return self.parent_app.downloads_manager
        return None

    def _get_likes_text(self):
        try:
            key = get_mod_id(self.mod_data)
            likes_value = getattr(self.mod_data, "like_count", None)
            if is_gamebanana_id(key):
                has_full = getattr(self.mod_data, "has_full_metadata", True)
                if not has_full:
                    return tr("ui.loading_placeholder")
            return str(likes_value if likes_value is not None else 0)
        except Exception:
            return "N/A"

    def _create_badges(self) -> list[QLabel]:
        """Create the G3M, work-in-progress and note badges that apply to this mod."""
        entry = GameBananaAPI.g3m_confirmed.get(get_mod_id(self.mod_data) or "")
        shown = {
            "g3m": entry is not None,
            "wip": bool(getattr(self.mod_data, "is_wip", False)),
            "note": bool(entry and entry.note),
        }
        self.badges = {kind: QLabel(self) for kind, on in shown.items() if on}
        self._update_badge_tooltips()
        self._set_badge_size(18, "#e8e9eb")
        return list(self.badges.values())

    def _update_badge_tooltips(self) -> None:
        texts = {
            "g3m": tr("ui.g3m_confirmed_tooltip"),
            "wip": tr("ui.wip_badge_tooltip"),
            "note": getattr(
                GameBananaAPI.g3m_confirmed.get(get_mod_id(self.mod_data) or ""), "note", ""
            ),
        }
        for kind, badge in getattr(self, "badges", {}).items():
            badge.setToolTip(texts[kind])

    def _set_badge_size(self, size: int, color: str) -> None:
        """Render every badge in one square so they match at any UI scale."""
        for kind, badge in getattr(self, "badges", {}).items():
            badge.setPixmap(colored_icon(kind, color).pixmap(size, size))
            badge.setFixedSize(size, size)

    def _init_ui(self):
        super()._init_ui()
        likes_text = self._get_likes_text()
        self.likes_label = QLabel(likes_text, self)
        self.likes_label.setObjectName("secondaryText")
        self.likes_label.setToolTip(tr("ui.likes_tooltip"))
        self.likes_label.setAlignment(Qt.AlignmentFlag.AlignRight)
        self.title_layout.addWidget(self.likes_label)
        created_date_text = format_stored_date(self.mod_data.created_date) or "N/A"
        created_container = QWidget(self)
        created_container_layout = QHBoxLayout(created_container)
        created_container_layout.setContentsMargins(0, 0, 0, 0)
        created_container_layout.setSpacing(0)
        created_label_title = QLabel(tr("ui.created_label"), created_container)
        created_label_title.setObjectName("primaryText")
        created_label_value = QLabel(f" {created_date_text}", created_container)
        created_label_value.setObjectName("secondaryText")
        created_container_layout.addWidget(created_label_title)
        created_container_layout.addWidget(created_label_value)
        self.created_container = created_container
        self.created_label_title = created_label_title
        updated_date_text = format_stored_date(self.mod_data.last_updated) or "N/A"
        updated_container = QWidget(self)
        updated_container_layout = QHBoxLayout(updated_container)
        updated_container_layout.setContentsMargins(0, 0, 0, 0)
        updated_container_layout.setSpacing(0)
        updated_label_title = QLabel(tr("ui.updated_label"), updated_container)
        updated_label_title.setObjectName("primaryText")
        updated_label_value = QLabel(f" {updated_date_text}", updated_container)
        updated_label_value.setObjectName("secondaryText")
        updated_container_layout.addWidget(updated_label_title)
        updated_container_layout.addWidget(updated_label_value)
        self.updated_container = updated_container
        self.updated_label_title = updated_label_title
        containers = [
            self.authors_container,
            self.category_container,
            updated_container,
            created_container,
        ]
        for i, container in enumerate(containers):
            self.metadata_layout.addWidget(container)
            if i < len(containers) - 1:
                separator = QLabel("|", self)
                separator.setObjectName("secondaryText")
                self.metadata_layout.addWidget(separator)
        self.metadata_layout.addStretch()
        self.actions_widget = QWidget(self)
        actions_layout = QVBoxLayout(self.actions_widget)
        actions_layout.setContentsMargins(0, 0, 0, 0)
        actions_layout.setSpacing(8)
        actions_layout.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.details_button = QPushButton(tr("ui.details_button"), self.actions_widget)
        self.details_button.setObjectName("cardButton")
        self.details_button.clicked.connect(
            lambda: self.details_requested.emit(self.mod_data)
        )
        self.action_button = QPushButton(tr("buttons.download"), self.actions_widget)
        self.action_button.setObjectName("cardButtonDownload")
        self.action_button.clicked.connect(self._on_action_button_clicked)
        actions_layout.addWidget(self.details_button)
        actions_layout.addWidget(self.action_button)
        self.actions_widget.setVisible(False)
        self.main_layout.addWidget(self.actions_widget)

    def _update_actions_visibility(self):
        if hasattr(self, "actions_widget"):
            self.actions_widget.setVisible(self.is_selected)

    def _check_installation_status(self):
        if self.parent_app and hasattr(self.parent_app, "mod_service"):
            key = get_mod_id(self.mod_data) or ""
            try:
                self.is_installed = self.parent_app.mod_service.is_mod_installed(key)
            except Exception as e:
                logger.error(
                    f"ModCardWidget: Error checking installation by key {key}: {e}",
                    exc_info=True,
                )
                self.is_installed = False
            if not self.is_installed and is_gamebanana_id(key):
                try:
                    self.is_installed = (
                        key in self.parent_app.mod_service._get_mods_cache()
                    )
                except Exception as e:
                    logger.warning(
                        f"ModCardWidget: Error checking cache for key {key}: {e}",
                        exc_info=True,
                    )
        else:
            self.is_installed = False
        self._update_action_button()

    def _do_start_compatibility_check(self):
        try:
            if getattr(self.mod_data, "gamebanana_compatibility_checked", False):
                return
            if self._compatibility_job_queued:
                return
            from adapters.gamebanana_adapter import GameBananaAPI
            from utils.mod.utils import parse_gamebanana_mod_id

            _gb_type, gb_id = parse_gamebanana_mod_id(get_mod_id(self.mod_data))
            if not gb_id:
                return
            cached = GameBananaAPI._compatibility_cache.get(int(gb_id))
            if cached is not None:
                self._on_compatibility_checked(self.mod_data, cached)
                return
            job = CompatibilityCheckJob(self.mod_data)
            job.signals.compatibility_checked.connect(self._on_compatibility_checked)
            job.signals.finished.connect(self._on_compatibility_job_finished)
            _compatibility_jobs.retain(job)
            self._compatibility_job_queued = True
            try:
                _compatibility_job_pool.start(job)
            except Exception:
                _compatibility_jobs.release(job)
                raise
        except Exception as e:
            self._compatibility_job_queued = False
            logger.warning(
                f"ModCardWidget: Failed to start compatibility check: {e}",
                exc_info=True,
            )

    def _on_compatibility_job_finished(self, mod_data) -> None:
        if mod_data == self.mod_data:
            self._compatibility_job_queued = False

    _COMPAT_ATTR_MAP = {
        "gamebanana_supported_files": ("supported_files", []),
        "gamebanana_compatibility_checked": ("compatibility_checked", False),
    }

    def _on_compatibility_checked(self, mod_data, compat_info):
        if mod_data != self.mod_data:
            return
        try:
            for attr, (info_key, default) in self._COMPAT_ATTR_MAP.items():
                setattr(self.mod_data, attr, compat_info.get(info_key, default))
            self._apply_download_style()
        except Exception as e:
            logger.warning(
                f"ModCardWidget: Error updating compatibility info: {e}", exc_info=True
            )

    def _apply_unaction_button_style(self):
        if not hasattr(self, "action_button"):
            return
        text_color = self._get_theme_text_color("#e8e9eb")
        border = self._get_theme_border_color("#039d5b")
        config = self._resolve_theme_config()
        br = get_border_radius(config)
        button_width, button_height, button_font_size = get_card_button_metrics(config)
        from ui.common.styling import build_button_style

        self.action_button.setStyleSheet(
            build_button_style(
                "cardButtonUninstall",
                "#F44336",
                "#d32f2f",
                text_color,
                border,
                width=button_width,
                height=button_height,
                font_size=button_font_size,
                border_radius=br,
            )
        )

    def _update_action_button(self):
        if self.is_installed:
            self.action_button.setText(tr("buttons.delete"))
            self.action_button.setObjectName("cardButtonUninstall")
            self._apply_unaction_button_style()
            self.action_button.setToolTip("")
        else:
            self.action_button.setText(tr("buttons.download"))
            self.action_button.setObjectName("cardButtonDownload")
            self._apply_download_style()
        self.update_action_button_state()

    def update_action_button_state(self):
        if not hasattr(self, "action_button"):
            return
        if self.is_installed:
            self.action_button.setEnabled(True)
            return
        app_state = self._get_app_state()
        if not app_state:
            self.action_button.setEnabled(True)
            return
        if getattr(app_state, "is_installing", False):
            self.action_button.setEnabled(False)
            return
        key = get_mod_id(self.mod_data)
        if is_gamebanana_id(key):
            dm = self._get_downloads_manager()
            if dm:
                for r in dm.records:
                    if (
                        r.canonical_key
                        and r.canonical_key.startswith(key)
                        and r.is_active
                    ):
                        self.action_button.setEnabled(False)
                        self.action_button.setToolTip(
                            tr("downloads.already_downloading")
                        )
                        return
        self.action_button.setEnabled(True)

    def _apply_download_style(self):
        self.action_button.setStyleSheet("")
        self.action_button.setToolTip("")

    def _on_action_button_clicked(self):
        if self.is_installed:
            self.uninstall_requested.emit(self.mod_data)
        else:
            self.download_requested.emit(self.mod_data)

    def update_installation_status(self):
        was_installed = self.is_installed
        self._check_installation_status()
        if was_installed != self.is_installed:
            key = get_mod_id(self.mod_data)
            if is_gamebanana_id(key):
                if not self.is_installed:
                    for attr, val in [
                        ("gamebanana_compatibility_checked", False),
                        ("gamebanana_supported_files", []),
                    ]:
                        setattr(self.mod_data, attr, val)
                self._apply_download_style()

    def update_mod_data(self):
        try:
            if hasattr(self, "icon_label"):
                new_icon = getattr(self.mod_data, "icon", None) or getattr(
                    self.mod_data, "icon_path", None
                )
                if new_icon != getattr(self, "_last_icon", None):
                    self._last_icon = new_icon
                    from ui.common.styling import (
                        get_theme_color,
                        load_mod_icon_universal,
                    )

                    config = self._resolve_theme_config()
                    br = get_border_radius(config)
                    bc = get_theme_color(config, "border") if config else None
                    bw = 2 if bc else 0
                    icon_width, icon_height = get_widget_dimensions(
                        getattr(self, "icon_label", None)
                    )
                    load_mod_icon_universal(
                        self.icon_label,
                        self.mod_data,
                        size=(
                            icon_width or self._icon_size(),
                            icon_height or self._icon_size(),
                        ),
                        local_fallback=self._resolve_local_icon_fallback(),
                        border_radius=br,
                        border_width=bw,
                        border_color=bc,
                    )
            if hasattr(self, "likes_label"):
                self.likes_label.setText(self._get_likes_text())
            if hasattr(self, "description_label"):
                description = getattr(self.mod_data, "description", "") or tr(
                    "ui.no_description"
                )
                key = get_mod_id(self.mod_data)
                if (
                    is_gamebanana_id(key)
                    and not getattr(self.mod_data, "has_full_metadata", True)
                ):
                    description = tr("ui.loading_placeholder")
                if len(description) > 200:
                    description = description[:197] + "..."
                self.description_label.setText(description)
            if not self.is_installed:
                self._apply_download_style()
        except Exception as e:
            logger.warning(
                f"ModCardWidget: Error updating mod data: {e}", exc_info=True
            )

    def set_selected(self, selected):
        self.is_selected = selected
        if hasattr(self, "_update_actions_visibility"):
            self._update_actions_visibility()
        self._update_style()
        if hasattr(self, "action_button") and self.is_installed:
            button_obj_name = self.action_button.objectName()
            if button_obj_name == "cardButtonUninstall":
                self._apply_unaction_button_style()

    def update_labels_text(self):
        super().update_labels_text()
        if hasattr(self, "created_label_title"):
            self.created_label_title.setText(tr("ui.created_label"))
        if hasattr(self, "updated_label_title"):
            self.updated_label_title.setText(tr("ui.updated_label"))
        if hasattr(self, "likes_label"):
            self.likes_label.setToolTip(tr("ui.likes_tooltip"))
        self._update_badge_tooltips()
        if hasattr(self, "details_button"):
            self.details_button.setText(tr("ui.details_button"))
        if hasattr(self, "action_button"):
            self._update_action_button()
