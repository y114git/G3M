"""Application state management with reactive properties."""

import logging
import threading
from typing import Any

from PyQt6.QtCore import QObject, QThread, pyqtSignal

from models.game_modes import DeltaruneGame, GameDefinition
from models.mod_models import AnyModInfo
from utils.mod.utils import get_mod_id

logger = logging.getLogger(__name__)


class AppState(QObject):
    """Central application state manager with reactive properties and signals."""

    is_installing_changed = pyqtSignal(bool)
    is_patching_changed = pyqtSignal(bool)
    game_mode_changed = pyqtSignal(object)
    current_mode_changed = pyqtSignal(str)
    selected_chapter_changed = pyqtSignal(object)
    operation_cancelled_changed = pyqtSignal(bool)
    filtered_mods_changed = pyqtSignal(list)
    current_page_changed = pyqtSignal(int)
    search_text_changed = pyqtSignal(str)
    library_search_text_changed = pyqtSignal(str)
    current_task_changed = pyqtSignal(object)
    action_button_text_changed = pyqtSignal(str)
    action_button_enabled_changed = pyqtSignal(bool)
    external_game_process_name_changed = pyqtSignal(str)
    progress_bar_visible_changed = pyqtSignal(bool)
    progress_bar_value_changed = pyqtSignal(int)
    all_mods_updated = pyqtSignal(list)
    gb_rate_limit_error = pyqtSignal()
    _reactive_attrs = {
        "_is_installing": "is_installing_changed",
        "_is_patching": "is_patching_changed",
        "_game_mode": "game_mode_changed",
        "_current_mode": "current_mode_changed",
        "_selected_chapter_id": "selected_chapter_changed",
        "_operation_cancelled": "operation_cancelled_changed",
        "_filtered_mods": "filtered_mods_changed",
        "_current_page": "current_page_changed",
        "_search_text": "search_text_changed",
        "_library_search_text": "library_search_text_changed",
        "_current_task": "current_task_changed",
        "_action_button_text": "action_button_text_changed",
        "_action_button_enabled": "action_button_enabled_changed",
        "_external_game_process_name": "external_game_process_name_changed",
        "_progress_bar_visible": "progress_bar_visible_changed",
        "_progress_bar_value": "progress_bar_value_changed",
    }

    def __init__(self) -> None:
        super().__init__()
        self.mods_metadata_lock = threading.RLock()
        self.local_config: dict[str, Any] = {}
        self.game_path: str = ""
        self.demo_game_path: str = ""
        self.undertale_game_path: str = ""
        self.config_dir: str = ""
        self.mods_dir: str = ""
        self.mods_metadata_path: str = ""
        self.config_path: str = ""
        self._all_mods: list[AnyModInfo] = []
        self.mods_loaded: bool = False
        self.library_initialized: bool = False
        self.is_settings_view: bool = False
        self._current_mode: str = "normal"
        self._selected_chapter_id: int | None = None
        self._is_installing: bool = False
        self._is_patching: bool = False
        self.update_in_progress: bool = False
        self.initialization_completed: bool = False
        self.is_shown_to_user: bool = False
        self._game_mode: GameDefinition = DeltaruneGame()
        self.global_settings: dict[str, Any] = {}
        self.global_settings_loaded_at: float = 0.0
        self.is_full_install: bool = False
        self.game_is_running: bool = False
        self._external_game_process_name: str = ""
        self.pending_dialogs: list[Any] = []
        self._operation_cancelled: bool = False
        self._filtered_mods: list[AnyModInfo] = []
        self._current_page: int = 1
        self._search_text: str = ""
        self._library_search_text: str = ""
        self._current_task: QThread | None = None
        self._action_button_text: str = ""
        self._action_button_enabled: bool = True
        self._progress_bar_visible: bool = False
        self._progress_bar_value: int = 0
        self.gamebanana_loaded_pages: dict[int, int] = {}
        self.gamebanana_search_loaded_pages: dict[str, dict[int, int]] = {}
        self.gamebanana_loading: bool = False
        self.has_internet: bool = True
        self.pending_announce_check: bool = False
        self.network_session: Any | None = None
        self.global_settings_load_in_progress: bool = False
        self.global_settings_callbacks: list = []

    def __setattr__(self, name: str, value: Any) -> None:
        reactive_attrs = getattr(type(self), "_reactive_attrs", None)
        if reactive_attrs and name in reactive_attrs:
            old_value = getattr(self, name, None) if hasattr(self, name) else None
            super().__setattr__(name, value)
            if old_value != value:
                signal_name = reactive_attrs[name]
                signal = getattr(self, signal_name, None)
                if signal:
                    signal.emit(value)
        else:
            super().__setattr__(name, value)

    def get_all_mods(self) -> list[AnyModInfo]:
        with self.mods_metadata_lock:
            return list(self._all_mods)

    def set_all_mods(self, mods: list[AnyModInfo]) -> None:
        with self.mods_metadata_lock:
            self._all_mods = list(mods) if mods else []

    def append_mod(self, mod: AnyModInfo) -> None:
        with self.mods_metadata_lock:
            if mod not in self._all_mods:
                self._all_mods.append(mod)

    def extend_all_mods(self, mods: list[AnyModInfo]) -> None:
        with self.mods_metadata_lock:
            existing_keys = {get_mod_id(m) for m in self._all_mods}
            for mod in mods:
                key = get_mod_id(mod)
                if key and key not in existing_keys:
                    self._all_mods.append(mod)
                    existing_keys.add(key)

    @property
    def all_mods(self) -> list[AnyModInfo]:
        return self.get_all_mods()

    @all_mods.setter
    def all_mods(self, value: list[AnyModInfo]) -> None:
        self.set_all_mods(value)

    @property
    def is_installing(self) -> bool:
        return self._is_installing

    @is_installing.setter
    def is_installing(self, value: bool) -> None:
        self._is_installing = value

    @property
    def is_patching(self) -> bool:
        return self._is_patching

    @is_patching.setter
    def is_patching(self, value: bool) -> None:
        self._is_patching = value

    @property
    def game_mode(self) -> GameDefinition:
        return self._game_mode

    @game_mode.setter
    def game_mode(self, mode: GameDefinition) -> None:
        self._game_mode = mode

    @property
    def current_mode(self) -> str:
        return self._current_mode

    @current_mode.setter
    def current_mode(self, mode: str) -> None:
        self._current_mode = mode

    @property
    def selected_chapter_id(self) -> int | None:
        return self._selected_chapter_id

    @selected_chapter_id.setter
    def selected_chapter_id(self, chapter_id: int | None) -> None:
        self._selected_chapter_id = chapter_id

    @property
    def operation_cancelled(self) -> bool:
        return self._operation_cancelled

    @operation_cancelled.setter
    def operation_cancelled(self, value: bool) -> None:
        self._operation_cancelled = value

    @property
    def filtered_mods(self) -> list[AnyModInfo]:
        return self._filtered_mods

    @filtered_mods.setter
    def filtered_mods(self, value: list[AnyModInfo]) -> None:
        self._filtered_mods = value

    @property
    def current_page(self) -> int:
        return self._current_page

    @current_page.setter
    def current_page(self, value: int) -> None:
        self._current_page = value

    @property
    def search_text(self) -> str:
        return self._search_text

    @search_text.setter
    def search_text(self, value: str) -> None:
        self._search_text = value

    @property
    def library_search_text(self) -> str:
        return self._library_search_text

    @library_search_text.setter
    def library_search_text(self, value: str) -> None:
        self._library_search_text = value

    @property
    def current_task(self) -> QThread | None:
        return self._current_task

    @current_task.setter
    def current_task(self, task: QThread | None) -> None:
        self._current_task = task

    @property
    def action_button_text(self) -> str:
        return self._action_button_text

    @action_button_text.setter
    def action_button_text(self, value: str) -> None:
        self._action_button_text = value

    @property
    def action_button_enabled(self) -> bool:
        return self._action_button_enabled

    @action_button_enabled.setter
    def action_button_enabled(self, value: bool) -> None:
        self._action_button_enabled = value

    @property
    def external_game_process_name(self) -> str:
        return self._external_game_process_name

    @external_game_process_name.setter
    def external_game_process_name(self, value: str | None) -> None:
        self._external_game_process_name = str(value or "")

    @property
    def progress_bar_visible(self) -> bool:
        return self._progress_bar_visible

    @progress_bar_visible.setter
    def progress_bar_visible(self, value: bool) -> None:
        self._progress_bar_visible = value

    @property
    def progress_bar_value(self) -> int:
        return self._progress_bar_value

    @progress_bar_value.setter
    def progress_bar_value(self, value: int) -> None:
        self._progress_bar_value = value

    def clear_current_task(self) -> None:
        self._current_task = None

    def reset_install_state(self) -> None:
        self.is_installing = False
        self.progress_bar_visible = False
        self.progress_bar_value = 0
        self.clear_current_task()

    def cancel_current_operation(self):
        self._operation_cancelled = True
        logger.info("AppState: Cancel button clicked")
        if not self._current_task:
            logger.warning("AppState: No current_task to cancel")
            return
        cancel = getattr(self._current_task, "cancel", None)
        if callable(cancel):
            logger.info(
                f"AppState: Calling cancel() on current_task: {type(self._current_task).__name__}"
            )
            try:
                cancel()
            except Exception as e:
                logger.error(
                    f"AppState: Error calling cancel() on task: {e}", exc_info=True
                )
        else:
            logger.warning(
                f"AppState: current_task {type(self._current_task).__name__} does not have cancel() method"
            )
