"""Close event cleanup logic extracted from AppWindow."""

import contextlib
import logging
import time
from collections.abc import Iterable, Mapping

from PyQt6.QtCore import QObject, QThread, QThreadPool
from PyQt6.QtWidgets import QApplication

from config.config import THREAD_WAIT_TIMEOUT
from services.background_operations import background_operations
from ui.utils.image_loader import shutdown_image_loader_pool
from ui.utils.ui_utils import safe_stop_thread
from ui.widgets.mod.mod_card_widget import shutdown_compatibility_job_pool

logger = logging.getLogger(__name__)

_THREAD_ATTRS = (
    "_mod_scan_thread",
    "_scan_thread",
    "_bg_loader",
    "_catalog_worker",
    "_worker",
    "_post_fetch_worker",
    "_user_data_root_worker",
    "thread",
    "_thread",
    "worker_thread",
    "_worker_thread",
    "monitor_thread",
    "fetch_thread",
    "details_thread",
    "metadata_thread",
    "install_thread",
    "full_install_thread",
    "current_install_thread",
    "changelog_thread",
    "presence_thread",
)
_THREAD_CONTAINER_ATTRS = (
    "_workers",
    "_load_more_threads",
)
_THREAD_OWNER_ATTRS = (
    "downloads_manager",
    "game_launcher",
    "library_display",
    "mod_service",
    "refresh_controller",
    "search_display",
    "update_checker",
)


def _is_managed_shutdown_thread(w, thread, owner) -> bool:
    managed_owners = []
    for attr in ("session_manager",):
        candidate = getattr(w, attr, None)
        if candidate is not None:
            managed_owners.append(candidate)
    if owner in managed_owners:
        return True
    with contextlib.suppress(Exception):
        parent = thread.parent()
        if parent in managed_owners:
            return True
    return False


def _thread_running_state(thread):
    with contextlib.suppress(RuntimeError, AttributeError, TypeError):
        return thread.isRunning()
    return None


def _iter_shutdown_threads(w):
    seen = set()
    seen_owners = set()

    def emit(thread, owner=None, source=None):
        if isinstance(thread, QThread) and id(thread) not in seen:
            seen.add(id(thread))
            return thread, owner, source
        return None

    def append_owner(owners, owner):
        if owner is None or id(owner) in seen_owners:
            return
        seen_owners.add(id(owner))
        owners.append(owner)

    owners = []
    append_owner(owners, w)
    with contextlib.suppress(Exception):
        for child in w.findChildren(QObject):
            append_owner(owners, child)
    for attr in _THREAD_OWNER_ATTRS:
        with contextlib.suppress(Exception):
            append_owner(owners, getattr(w, attr, None))
    for owner in owners:
        if owner is None:
            continue
        if payload := emit(owner, owner=owner, source="<owner>"):
            yield payload
        for attr in _THREAD_ATTRS:
            if payload := emit(getattr(owner, attr, None), owner=owner, source=attr):
                yield payload
        for attr in _THREAD_CONTAINER_ATTRS:
            container = getattr(owner, attr, None)
            values = container.values() if isinstance(container, Mapping) else container
            if not values or not isinstance(values, Iterable):
                continue
            for candidate in values:
                if payload := emit(candidate, owner=owner, source=attr):
                    yield payload


def perform_close_cleanup(w):
    """Perform cleanup during closeEvent. `w` is the AppWindow instance."""
    try:
        # one failing service must not skip restoring the game files further down
        for stop in (
            w.customization_service.cleanup,
            getattr(getattr(w, "game_launch", None), "shutdown", None),
            getattr(getattr(w, "discord_rich_presence_service", None), "shutdown", None),
            getattr(getattr(w, "session_manager", None), "stop", None),
        ):
            if stop is None:
                continue
            try:
                stop()
            except Exception:
                logger.warning("Cleanup step %s failed", getattr(stop, "__qualname__", stop), exc_info=True)
        if getattr(w, "search_display", None) and w.search_display:
            with contextlib.suppress(Exception):
                w.search_display.cleanup()
        for thread, owner, source in _iter_shutdown_threads(w):
            if _is_managed_shutdown_thread(w, thread, owner):
                logger.debug(
                    "Cleanup skipping managed thread source=%s owner=%s object=%r",
                    source,
                    type(owner).__name__ if owner is not None else None,
                    thread,
                )
                continue
            logger.debug(
                "Cleanup stopping thread source=%s owner=%s running=%s object=%r",
                source,
                type(owner).__name__ if owner is not None else None,
                _thread_running_state(thread),
                thread,
            )
            w._safe_set_parent_none(thread)
            safe_stop_thread(thread, timeout=THREAD_WAIT_TIMEOUT, blocking=True)
            logger.debug(
                "Cleanup stopped thread source=%s owner=%s running=%s object=%r",
                source,
                type(owner).__name__ if owner is not None else None,
                _thread_running_state(thread),
                thread,
            )
        shutdown_started = time.monotonic()

        def remaining_timeout_ms() -> int:
            elapsed_ms = int((time.monotonic() - shutdown_started) * 1000)
            return max(0, THREAD_WAIT_TIMEOUT - elapsed_ms)

        pool = QThreadPool.globalInstance()
        if pool is not None:
            pool.clear()
            with contextlib.suppress(Exception):
                pool.waitForDone(remaining_timeout_ms())
        with contextlib.suppress(Exception):
            shutdown_compatibility_job_pool(remaining_timeout_ms())
        with contextlib.suppress(Exception):
            shutdown_image_loader_pool(remaining_timeout_ms())
        background_operations.cancel_threads(remaining_timeout_ms())
        if w.game_launcher.is_game_running is True:
            # restoring under a live game would corrupt it; the next session recovers the journal
            logger.info("Game still running at close; leaving the operation journal for recovery")
        else:
            w.game_launcher._cleanup_direct_launch_files(blocking=True)
        background_operations.cancel_processes()
        if getattr(w, "main_tab_widget", None):
            w.app_state.local_config["last_active_tab"] = (
                w.main_tab_widget.currentIndex()
            )
            w.settings_service.write_local_config()
        w.settings_service.save_window_geometry(w)
        QApplication.processEvents()
        w.hide()
    except Exception as e:
        logger.error(f"closeEvent: error during cleanup: {e}", exc_info=True)
