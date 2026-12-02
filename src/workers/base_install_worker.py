"""Base worker class for mod installation."""

import contextlib
import logging
import os
import shutil
from collections.abc import Callable

from PyQt6.QtCore import pyqtSignal

from config.config import UI_COLORS
from services.localization_service import tr
from ui.utils.thread_lifetime import ManagedQThread
from ui.utils.ui_utils import format_size_mb

logger = logging.getLogger(__name__)


class BaseInstallWorker(ManagedQThread):
    """Base class for mod installation worker threads."""

    progress = pyqtSignal(int)
    status = pyqtSignal(str, str)
    result_ready = pyqtSignal(bool, str)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._cancelled = False
        self._session = None
        self._active_response = None

    def _safe_close(self, resource, label: str) -> None:
        if resource is None:
            return
        try:
            resource.close()
        except Exception as e:
            logger.debug(
                f"{self.__class__.__name__}.cancel: Error closing {label}: {e}"
            )

    def _safe_emit(self, signal, *args) -> None:
        try:
            signal.emit(*args)
        except Exception as e:
            logger.warning(
                "%s: failed to emit %s: %s",
                self.__class__.__name__,
                getattr(signal, "signal", signal.__class__.__name__),
                e,
                exc_info=True,
            )

    def cancel(self):
        self._cancelled = True
        try:
            self._safe_close(self._session, "session")
            self._safe_close(self._active_response, "response")
        except Exception as e:
            logger.debug(f"{self.__class__.__name__}.cancel: Error during cleanup: {e}")
        finally:
            self._safe_emit(
                self.status, tr("status.operation_cancelled"), UI_COLORS["status_error"]
            )

    def _make_download_progress_callback(
        self,
        status_text: str,
        total_ref: list[int],
        downloaded_ref: list[int],
        status_color: str | None = None,
    ) -> Callable[[int], None]:
        if status_color is None:
            status_color = UI_COLORS["status_warning"]

        def progress_callback(progress: int):
            if not self._cancelled:
                self._safe_emit(self.progress, progress)
                if total_ref[0] > 0:
                    downloaded_mb = format_size_mb(downloaded_ref[0])
                    total_mb = format_size_mb(total_ref[0])
                    self._safe_emit(
                        self.status,
                        f"{status_text} ({downloaded_mb} / {total_mb})", status_color
                    )

        return progress_callback

    def _make_download_response_callback(self, total_ref: list[int]):
        """Keeps the response for cancel and takes the size from the first full response."""

        def on_response(r):
            self._active_response = r
            if not total_ref[0] and getattr(r, "status_code", 200) == 200:
                with contextlib.suppress(TypeError, ValueError):
                    total_ref[0] = int(r.headers.get("content-length", 0))

        return on_response

    def _download_archive_base(
        self, url: str, target_path: str, status_msg: str
    ) -> bool:
        from utils.file_utils import download_file_with_progress

        try:
            self._safe_emit(self.status, status_msg, UI_COLORS["status_warning"])
            from utils.network_utils import get_session

            session = get_session()
            self._session = session
            downloaded_ref = [0]
            total_ref = [0]
            success = download_file_with_progress(
                url,
                target_path,
                progress_callback=self._make_download_progress_callback(
                    status_msg, total_ref, downloaded_ref
                ),
                session=session,
                cancel_check=lambda: self._cancelled,
                on_response=self._make_download_response_callback(total_ref),
                downloaded_ref=downloaded_ref,
            )
            if not success:
                raise RuntimeError("download_failed")
            self._safe_emit(self.progress, 100)
            return True
        except RuntimeError as e:
            if str(e) == "download_cancelled" or self._cancelled:
                return False
            raise
        except Exception as e:
            logger.error(
                f"{self.__class__.__name__}: Download failed: {e}", exc_info=True
            )
            return False

    def _create_unique_mod_dir(self, mods_dir: str, mod_name: str) -> str:
        from utils.file_utils import sanitize_filename

        folder_name = sanitize_filename(mod_name)
        target_mod_dir = os.path.join(mods_dir, folder_name)
        counter = 1
        while os.path.exists(target_mod_dir):
            target_mod_dir = os.path.join(mods_dir, f"{folder_name}_{counter}")
            counter += 1
        os.makedirs(target_mod_dir, exist_ok=True)
        return target_mod_dir

    def _copy_directory_contents(self, src_dir: str, dst_dir: str):
        for item in os.listdir(src_dir):
            src_path = os.path.join(src_dir, item)
            dst_path = os.path.join(dst_dir, item)
            if os.path.isdir(src_path):
                if os.path.exists(dst_path):
                    shutil.rmtree(dst_path)
                shutil.copytree(src_path, dst_path)
            else:
                shutil.copy2(src_path, dst_path)
