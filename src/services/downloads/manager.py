"""Downloads system coordinator."""

import contextlib
import logging
import os
import re
import shutil
import threading
import time
import uuid

from PyQt6 import sip
from PyQt6.QtCore import QObject, QTimer, pyqtSignal

from models.download_models import (
    USE_DECLINED,
    DownloadRecord,
    DownloadStatus,
    SourceKind,
    TargetKind,
    UseStatus,
)
from services.downloads.store import DownloadsStore
from services.localization_service import tr
from utils.process_utils import format_filesystem_error
from utils.time_utils import utc_now_iso

logger = logging.getLogger(__name__)

_SAFE_RE = re.compile(r"[^\w\-. ]+")
_EXTENSION_RE = re.compile(r"\.[A-Za-z0-9]{1,10}$")


def _safe_filename(name: str) -> str:
    safe = _SAFE_RE.sub("_", name)
    extension = match.group() if (match := _EXTENSION_RE.search(safe)) else ""
    return safe[: 80 - len(extension)] + extension if len(safe) > 80 else safe or "file"


def _cleanup_worker(worker, *, cancel=False):
    if not worker:
        return
    from ui.utils.thread_lifetime import retire_qthread

    if cancel and hasattr(worker, "cancel"):
        worker.cancel()
        with contextlib.suppress(RuntimeError, AttributeError):
            worker.requestInterruption()
    retire_qthread(worker)


def _safe_update_status(feedback_service, message: str, color: str) -> None:
    try:
        feedback_service.update_status(message, color)
    except Exception:
        logger.warning("DownloadsManager status feedback failed", exc_info=True)


class DownloadsManager(QObject):
    """Coordinator for all download/use operations. Created once in AppWindow."""

    record_added = pyqtSignal(object)
    record_updated = pyqtSignal(object)
    record_removed = pyqtSignal(str)
    badge_changed = pyqtSignal(int, bool)
    use_completed = pyqtSignal()

    def __init__(self, base_dir: str, settings_getter, parent=None) -> None:
        super().__init__(parent)
        self._store = DownloadsStore(base_dir)
        self._settings = settings_getter
        self._workers = {}
        self._download_generations: dict[str, int] = {}
        self._mods_dir: str | None = None
        self._plugin_install_service = None
        self._themes_dir: str | None = None
        self._progress_emit_state: dict[str, tuple[int, int, int, float]] = {}
        self._auto_manual_queue: list[str] = []
        self._auto_manual_active: str | None = None
        self._metadata_lock = threading.RLock()

    def set_app_context(
        self, *, mods_dir: str, plugin_install_service=None, themes_dir: str | None = None, metadata_lock=None
    ):
        self._mods_dir = mods_dir
        if metadata_lock is not None:
            # the lock the mod service holds around mods_data.json, so neither write loses the other
            self._metadata_lock = metadata_lock
        # a profile switch passes only the new mods folder; the plugin and theme targets stay
        if plugin_install_service is not None:
            self._plugin_install_service = plugin_install_service
        if themes_dir is not None:
            self._themes_dir = themes_dir

    @property
    def store(self) -> DownloadsStore:
        return self._store

    @property
    def records(self):
        return self._store.records

    @property
    def mods_dir(self) -> str | None:
        return self._mods_dir

    def startup(self):
        self._store.load()
        self._store.startup_recovery()
        self._emit_badge()

    def enqueue(
        self,
        display_name: str,
        source_kind: SourceKind = SourceKind.EXTERNAL_URL,
        target_kind: TargetKind = TargetKind.MOD,
        source_url: str | None = None,
        source_file_path: str | None = None,
        canonical_key: str | None = None,
        metadata: dict | None = None,
        auto_use: bool | None = None,
    ) -> tuple[str, bool]:
        metadata = dict(metadata or {})
        if target_kind == TargetKind.MOD and self._mods_dir:
            metadata.setdefault("target_mods_dir", self._mods_dir)
        if canonical_key:
            existing = self._store.find_by_canonical_key(
                canonical_key,
                target_mods_dir=metadata.get("target_mods_dir") if target_kind == TargetKind.MOD else None,
                fallback_mods_dir=self._mods_dir,
            )
            if existing:
                # A finished attempt (installed before, failed, or left for a manual install) must not block asking again.
                finished_attempt = existing.ever_installed or existing.use_status in (
                    UseStatus.NEEDS_MANUAL,
                    UseStatus.FAILED,
                    UseStatus.CANCELLED,
                )
                if existing.is_active or not (
                    finished_attempt or target_kind in (TargetKind.PLUGIN, TargetKind.THEME)
                ):
                    return existing.id, True
                self._replace_existing_record(existing.id)

        settings = self._settings()
        record = DownloadRecord(
            id=uuid.uuid4().hex[:12],
            display_name=display_name,
            source_kind=source_kind,
            target_kind=target_kind,
            source_url=source_url,
            source_file_path=source_file_path,
            canonical_key=canonical_key,
            auto_use=(
                not settings.get("downloads_no_auto_use", False)
                if auto_use is None
                else auto_use
            ),
            delete_after_use=settings.get("downloads_delete_after_use", False),
            metadata=metadata,
        )
        self._store.add(record)
        self.record_added.emit(record)
        self._start_download(record)
        self._emit_badge()
        return record.id, False

    def _replace_existing_record(self, record_id: str) -> None:
        record = self._store.find(record_id)
        if not record:
            return
        worker = self._workers.pop(record_id, None)
        self._download_generations.pop(record_id, None)
        _cleanup_worker(worker, cancel=True)
        self._store.delete_file_for_record(record)
        self._store.remove(record_id)
        self.record_removed.emit(record_id)

    def _start_download(self, record: DownloadRecord):
        logger.info("Download started")
        generation = self._download_generations.get(record.id, 0) + 1
        self._download_generations[record.id] = generation
        record.download_status = DownloadStatus.DOWNLOADING
        self._store.update(record)
        self.record_updated.emit(record)

        safe_name = _safe_filename(record.display_name)
        ext = ""
        for src in (
            record.metadata.get("file_name", ""),
            record.source_url or "",
            record.source_file_path or "",
        ):
            base = src.split("?")[0].split("#")[0]
            _, e = os.path.splitext(base)
            if e:
                ext = e
                break
        if ext and safe_name.casefold().endswith(ext.casefold()):
            safe_name = safe_name[: -len(ext)] or "file"
        target_path = os.path.join(
            # The generation keeps a stale worker's cleanup away from a retry's file.
            self._store.downloads_dir, f"{record.id}__g{generation}__{safe_name}{ext}"
        )

        if record.source_file_path and os.path.exists(record.source_file_path):
            from workers.download_worker import LocalFileCopyWorker

            worker = LocalFileCopyWorker(
                record.id, record.source_file_path, target_path, parent=self
            )
            worker.download_finished.connect(
                lambda record_id, success, error, saved_path, gen=generation: (
                    self._on_download_finished(
                        record_id, success, error, saved_path, gen
                    )
                )
            )
            self._workers[record.id] = worker
            worker.start()
            return

        if not record.source_url:
            self._on_download_finished(
                record.id, False, "No download URL", "", generation
            )
            return

        from utils.network_utils import GAMEBANANA_DOWNLOAD_HOSTS
        from workers.download_worker import DownloadWorker

        gamebanana = record.source_kind == SourceKind.GAMEBANANA
        worker = DownloadWorker(
            record.id,
            record.source_url,
            target_path,
            expected_md5=record.metadata.get("md5") if gamebanana else None,
            allowed_hosts=GAMEBANANA_DOWNLOAD_HOSTS if gamebanana else None,
            md5_refresh=(lambda: self._fetch_live_md5(record.metadata)) if gamebanana else None,
            parent=self,
        )
        worker.progress_updated.connect(self._on_download_progress)
        worker.download_finished.connect(
            lambda record_id, success, error, saved_path, gen=generation: (
                self._on_download_finished(record_id, success, error, saved_path, gen)
            )
        )
        self._workers[record.id] = worker
        worker.start()

    @staticmethod
    def _fetch_live_md5(metadata: dict) -> str | None:
        """Re-read the file checksum when the cached listing predates a re-upload."""
        from adapters.gamebanana_adapter import GameBananaAPI

        item_type = "Wip" if metadata.get("item_type") == "wip" else "Mod"
        for file_data in GameBananaAPI().get_mod_files(metadata.get("gb_mod_id"), item_type) or []:
            if str(file_data.get("_idRow")) == str(metadata.get("gb_file_id")):
                return str(file_data.get("_sMd5Checksum") or "").strip().casefold() or None
        return None

    def _on_download_progress(
        self, record_id: str, pct: int, bytes_recv: int, bytes_total: int
    ):
        if (source := self.sender()) is not None and source is not self._workers.get(record_id):
            return
        record = self._store.find(record_id)
        if not record:
            return
        now = time.monotonic()
        previous = self._progress_emit_state.get(record_id)
        if previous is not None:
            prev_pct, prev_recv, prev_total, prev_ts = previous
            unchanged = (
                pct == prev_pct
                and bytes_recv == prev_recv
                and bytes_total == prev_total
            )
            if unchanged:
                return
            if (
                pct != 100
                and bytes_total == prev_total
                and pct == prev_pct
                and (bytes_recv - prev_recv) < 256 * 1024
                and (now - prev_ts) < 0.075
            ):
                return
        self._progress_emit_state[record_id] = (pct, bytes_recv, bytes_total, now)
        record.progress = pct
        record.bytes_received = bytes_recv
        record.bytes_total = bytes_total
        self.record_updated.emit(record)

    def _on_download_finished(
        self,
        record_id: str,
        success: bool,
        error: str,
        saved_path: str,
        generation: int | None = None,
    ):
        record = self._store.find(record_id)
        if not record:
            return
        current_generation = self._download_generations.get(record_id)
        if generation is not None and generation != current_generation:
            logger.debug(
                "DownloadsManager: ignoring stale generation %s for %s (current=%s)",
                generation,
                record_id,
                current_generation,
            )
            return
        worker = self._workers.pop(record_id, None)
        self._progress_emit_state.pop(record_id, None)
        _cleanup_worker(worker)
        if record.download_status not in (
            DownloadStatus.QUEUED,
            DownloadStatus.DOWNLOADING,
        ):
            logger.debug(
                "DownloadsManager: ignoring late terminal result for %s (%s)",
                record_id,
                record.download_status,
            )
            return

        if not success:
            is_cancel = error == "cancelled"
            record.download_status = (
                DownloadStatus.CANCELLED if is_cancel else DownloadStatus.FAILED
            )
            record.use_status = UseStatus.CANCELLED if is_cancel else UseStatus.FAILED
            record.error_message = None if is_cancel else error
            record.finished_at = utc_now_iso()
            record.file_exists = False
            self._store.update(record)
            self.record_updated.emit(record)
            self._emit_badge()
            return

        record.download_status = DownloadStatus.DOWNLOADED
        record.progress = 100
        record.file_path = saved_path
        record.file_exists = True
        record.finished_at = utc_now_iso()
        record.error_message = error or None

        if record.auto_use and not error:
            record.use_status = UseStatus.PENDING_AUTO
            self._store.update(record)
            self.record_updated.emit(record)
            self._queue_use(record, 200)
        else:
            record.use_status = UseStatus.READY
            self._store.update(record)
            self.record_updated.emit(record)
        self._emit_badge()

    def _queue_use(self, record: DownloadRecord, delay: int) -> None:
        generation = self._download_generations.get(record.id)

        def start_if_pending():
            if (not sip.isdeleted(self) and record.use_status == UseStatus.PENDING_AUTO
                    and self._download_generations.get(record.id) == generation):
                self._start_use(record.id)

        QTimer.singleShot(delay, start_if_pending)

    def _installing_with_worker(self) -> bool:
        presenter = self._resolve_presenter_parent(self.parent())[1]
        if getattr(presenter, "is_converting", False) is True:
            return True  # a conversion outlives the dialog that started it
        return any(other.use_status == UseStatus.USING and other.id in self._workers for other in self._store.records)

    def _start_use(self, record_id: str):
        record = self._store.find(record_id)
        if not record or not record.file_exists or not record.file_path or record_id in self._workers:
            return
        if self._auto_manual_active or self._installing_with_worker():
            # Installs write into the same mods folder, so they run one at a time.
            record.use_status = UseStatus.PENDING_AUTO
            self._queue_use(record, 500)
            return
        mods_dir = self._mod_target_dir(record)
        if record.target_kind == TargetKind.PLUGIN and not self._plugin_install_service:
            logger.warning("DownloadsManager: plugin_install_service not set")
            record.use_status = UseStatus.FAILED
            record.error_message = "Plugin installer not available"
            self._store.update(record)
            self.record_updated.emit(record)
            self._emit_badge()
            return
        if record.target_kind == TargetKind.THEME and not self._themes_dir:
            logger.warning("DownloadsManager: themes_dir not set")
            record.use_status = UseStatus.FAILED
            record.error_message = "Theme catalog is not available"
            self._store.update(record)
            self.record_updated.emit(record)
            self._emit_badge()
            return
        if record.target_kind == TargetKind.MOD and not mods_dir:
            logger.warning(f"DownloadsManager: mods_dir is not set, cannot run Use for {record.display_name or record.id}")
            record.use_status = UseStatus.FAILED
            record.error_message = "Application context not ready"
            self._store.update(record)
            self.record_updated.emit(record)
            self._emit_badge()
            return

        record.use_status = UseStatus.USING
        self._store.update(record)
        self.record_updated.emit(record)

        from workers.use_worker import UseWorker

        worker = UseWorker(
            record_id=record.id,
            file_path=record.file_path,
            target_kind=record.target_kind,
            mods_dir=mods_dir or "",
            metadata=record.metadata,
            plugin_install_service=self._plugin_install_service,
            themes_dir=self._themes_dir,
            parent=self,
        )
        worker.use_finished.connect(self._on_use_finished)
        self._workers[record.id] = worker
        logger.info("Install started")
        worker.start()

    def _on_use_finished(
        self, record_id: str, success: bool, needs_manual: bool, error: str
    ):
        if (source := self.sender()) is not None and source is not self._workers.get(record_id):
            return
        record = self._store.find(record_id)
        if not record:
            return
        worker = self._workers.pop(record_id, None)
        _cleanup_worker(worker)
        logger.info("Install finished (success=%s, manual=%s)", success, needs_manual)

        if error == USE_DECLINED:
            record.use_status = UseStatus.READY
            self._store.update(record)
            self.record_updated.emit(record)
            self._emit_badge()
            return
        if not success and not needs_manual:
            record.use_status = UseStatus.FAILED
            record.error_message = error or "Use failed"
            self._store.update(record)
            self.record_updated.emit(record)
            self._emit_badge()
            return
        if (
            isinstance(record.metadata, dict)
            and record.metadata.get("name")
            and record.display_name == f"GameBanana mod {record.metadata.get('gb_mod_id')}"
        ):
            record.display_name = str(record.metadata["name"])
        if needs_manual:
            record.use_status = UseStatus.NEEDS_MANUAL
            self._store.update(record)
            self.record_updated.emit(record)
            self._emit_badge()
            if record.target_kind == TargetKind.MOD and not self._settings().get("manual_install_always", False):
                self._auto_manual_queue.append(record.id)
                QTimer.singleShot(0, self._next_auto_manual)
            return
        self._remember_gamebanana_file(record)
        record.ever_installed = True
        record.error_message = None
        # The archive of a plugin or theme is removed by its install.
        record.file_exists = bool(record.file_path) and os.path.isfile(record.file_path)
        if record.delete_after_use:
            record.use_status = UseStatus.READY
            self.record_updated.emit(record)
            self._download_generations.pop(record.id, None)
            self._store.delete_file_for_record(record)
            self._store.remove(record.id)
            self.record_removed.emit(record.id)
        else:
            record.use_status = UseStatus.READY
            self._store.update(record)
            self.record_updated.emit(record)
        self._emit_badge()
        self.use_completed.emit()

    def _mod_target_dir(self, record: DownloadRecord) -> str | None:
        metadata = record.metadata if isinstance(record.metadata, dict) else {}
        target_mods_dir = metadata.get("target_mods_dir")
        return target_mods_dir if isinstance(target_mods_dir, str) else self._mods_dir

    def _remember_gamebanana_file(self, record: DownloadRecord) -> None:
        """Note which GameBanana file the mod now comes from, so updates compare against it."""
        metadata = record.metadata if isinstance(record.metadata, dict) else {}
        raw_mod_id = metadata.get("gb_mod_id")
        file_id = metadata.get("gb_file_id")
        item_type = str(metadata.get("item_type") or "mod").casefold()
        mods_dir = self._mod_target_dir(record)
        if not mods_dir or not raw_mod_id or not file_id or item_type not in {"mod", "wip"}:
            return
        metadata_path = os.path.join(mods_dir, "mods_data.json")
        with self._metadata_lock:
            self._write_gamebanana_marker(metadata_path, metadata, item_type, raw_mod_id, file_id)

    @staticmethod
    def _write_gamebanana_marker(metadata_path: str, metadata: dict, item_type: str, raw_mod_id, file_id) -> None:
        import json

        from utils.file_utils import save_json
        from utils.mod.utils import GAMEBANANA_FILE_KEYS

        try:
            saved = {}
            if os.path.isfile(metadata_path):
                with open(metadata_path, encoding="utf-8") as handle:
                    saved = json.load(handle)
            if not isinstance(saved, dict):
                raise ValueError("mods_data.json is not an object")
            mod_id = f"gb_{item_type}_{int(raw_mod_id)}"
            entry = saved.get(mod_id)
            marker = {
                key: value
                for key, value in (entry.items() if isinstance(entry, dict) else ())
                if key not in GAMEBANANA_FILE_KEYS
            }
            marker["gamebanana_file_id"] = int(file_id)
            with contextlib.suppress(KeyError, TypeError, ValueError):
                marker["gamebanana_file_timestamp"] = int(metadata["timestamp"])
            if "file_version" in metadata:
                marker["gamebanana_file_version"] = str(metadata.get("file_version") or "")
            if metadata.get("file_name"):
                marker["gamebanana_file_name"] = str(metadata["file_name"])
            marker["gamebanana_installed_at"] = int(time.time())
            saved[mod_id] = marker
            save_json(metadata_path, saved, indent=2)
        except (OSError, TypeError, ValueError) as error:
            # an unreadable file is left alone: saving over it would wipe every mod's data
            logger.warning("DownloadsManager: failed to save GameBanana file marker: %s", error)

    def action_install(self, record_id: str):
        record = self._store.find(record_id)
        if not record or record.use_status != UseStatus.READY:
            return
        if not record.file_exists or not record.file_path or not os.path.isfile(record.file_path):
            # Installed before and the archive is gone (a plugin or theme removes it): download it again and install it.
            if record.ever_installed:
                self._download_again(record, auto_use=True)
            else:
                record.download_status = DownloadStatus.FAILED
                record.use_status = UseStatus.FAILED
                record.error_code = "file_missing"
                record.error_message = "The downloaded file is missing"
                self._store.update(record)
                self.record_updated.emit(record)
            return
        self._start_use(record_id)

    def _download_again(self, record: DownloadRecord, *, auto_use: bool | None = None) -> None:
        record.error_code = None
        record.error_message = None
        record.finished_at = None
        record.download_status = DownloadStatus.QUEUED
        record.use_status = UseStatus.NOT_STARTED
        record.progress = 0
        record.bytes_received = 0
        record.file_exists = False
        if auto_use is not None:
            record.auto_use = auto_use
        self._store.update(record)
        self.record_updated.emit(record)
        self._start_download(record)
        self._emit_badge()

    def action_overwrite(self, record_id: str):
        record = self._store.find(record_id)
        if record and record.use_status == UseStatus.OVERWRITE_PENDING:
            self._start_use(record_id)

    def action_cancel_install(self, record_id: str):
        record = self._store.find(record_id)
        if record and record.use_status == UseStatus.OVERWRITE_PENDING:
            record.use_status = UseStatus.READY
            self._store.update(record)
            self.record_updated.emit(record)
            self._emit_badge()

    def action_cancel_download(self, record_id: str):
        record = self._store.find(record_id)
        if not record:
            return
        worker = self._workers.pop(record_id, None)
        self._download_generations[record_id] = (
            self._download_generations.get(record_id, 0) + 1
        )
        _cleanup_worker(worker, cancel=True)
        self._progress_emit_state.pop(record_id, None)
        record.download_status = DownloadStatus.CANCELLED
        record.use_status = UseStatus.CANCELLED
        record.waiting_for_install = False
        record.file_exists = False
        record.finished_at = utc_now_iso()
        self._store.update(record)
        self.record_updated.emit(record)
        self._emit_badge()

    def action_retry(self, record_id: str):
        record = self._store.find(record_id)
        if not record:
            return
        retry_install = (
            record.download_status == DownloadStatus.DOWNLOADED
            and record.use_status == UseStatus.FAILED
        )
        if not retry_install and record.download_status not in (
            DownloadStatus.FAILED,
            DownloadStatus.CANCELLED,
        ):
            return
        record.error_code = None
        record.error_message = None
        record.finished_at = None
        if retry_install and record.file_path and os.path.isfile(record.file_path):
            record.file_exists = True
            self._start_use(record_id)
            self._emit_badge()
            return
        self._download_again(record)

    def action_delete(self, record_id: str):
        record = self._store.find(record_id)
        if not record:
            return
        worker = self._workers.pop(record_id, None)
        self._download_generations.pop(record_id, None)
        _cleanup_worker(worker, cancel=True)
        self._progress_emit_state.pop(record_id, None)
        self._store.delete_file_for_record(record)
        self._store.remove(record_id)
        self.record_removed.emit(record_id)
        self._emit_badge()

    def action_continue_setup(self, record_id: str, parent_widget=None):
        record = self._store.find(record_id)
        if record and not record.waiting_for_install:
            self._continue_setup(record_id, parent_widget)

    def _continue_setup(self, record_id: str, parent_widget):
        record = self._store.find(record_id)
        if (
            not record
            or record.target_kind != TargetKind.MOD
            or record.use_status != UseStatus.NEEDS_MANUAL
            or record.id == self._auto_manual_active
        ):
            return
        if record.id in self._auto_manual_queue:
            self._auto_manual_queue.remove(record.id)
        busy = bool(self._auto_manual_active) or self._installing_with_worker()
        if record.waiting_for_install != busy:
            record.waiting_for_install = busy
            self._store.update(record)
            self.record_updated.emit(record)
        if busy:
            # Installs write into the same mods folder, so the dialog waits for its turn.
            QTimer.singleShot(500, lambda: self._continue_setup(record_id, parent_widget))
            return
        if parent_widget is not None and sip.isdeleted(parent_widget):
            parent_widget = None  # the window that asked was closed while waiting
        self._auto_manual_active = record.id
        try:
            self._open_manual_install_dialog(record, parent_widget)
        finally:
            self._auto_manual_active = None
            if self._auto_manual_queue:
                QTimer.singleShot(0, self._next_auto_manual)

    def _next_auto_manual(self) -> None:
        """Try the queued downloads one at a time; a mod that cannot set itself up stays in Needs manual install."""
        if self._auto_manual_active or not self._auto_manual_queue:
            return
        if self._installing_with_worker():
            QTimer.singleShot(500, self._next_auto_manual)
            return
        record = self._store.find(self._auto_manual_queue.pop(0))
        if record and record.use_status == UseStatus.NEEDS_MANUAL and record.file_path:
            self._auto_manual_active = record.id
            try:
                self._auto_manual_install(record)
            except Exception as error:
                logger.warning(
                    "DownloadsManager: automatic installation of %s was skipped: %s",
                    record.display_name or record.id, format_filesystem_error(error, path=record.file_path or ""),
                )
            finally:
                self._auto_manual_active = None
        if self._auto_manual_queue:
            QTimer.singleShot(0, self._next_auto_manual)

    def _auto_manual_install(self, record: DownloadRecord) -> None:
        parent, presenter = self._resolve_presenter_parent(self.parent())
        if presenter is None:
            return
        temp_dir, content_path, gb_metadata, game_type = self._extract_for_manual(record)
        try:
            installed = presenter.try_auto_install(
                parent,
                prepared_path=content_path,
                source_file_path=self._manual_source_name(record),
                initial_game_type=game_type,
                gamebanana_metadata=gb_metadata,
                target_mods_dir=self._mod_target_dir(record),
            )
        finally:
            shutil.rmtree(temp_dir, ignore_errors=True)
        if installed:
            self._complete_manual_install(record)

    @staticmethod
    def _manual_source_name(record: DownloadRecord) -> str | None:
        metadata = record.metadata if isinstance(record.metadata, dict) else {}
        for candidate in (
            metadata.get("file_name"),
            record.source_file_path,
            record.file_path,
        ):
            if isinstance(candidate, str) and candidate.strip():
                base = os.path.basename(candidate.strip())
                cleaned = re.sub(r"^[0-9a-f]+__g\d+__", "", base)
                if cleaned:
                    return cleaned
        return record.file_path

    def _extract_for_manual(self, record: DownloadRecord) -> tuple[str, str, dict, str | None]:
        import tempfile

        from utils.archive_utils import extract_archive, unwrap_single_directory_chain
        from utils.mod.archive import archive_format

        if not record.file_path or not os.path.isfile(record.file_path):
            raise FileNotFoundError(record.file_path or "Downloaded archive path is missing")
        temp_dir = tempfile.mkdtemp(prefix="g3m_manual_")
        try:
            if archive_format(record.file_path) is None:
                raw_name = self._manual_source_name(record) or os.path.basename(record.file_path)
                clean_name = _safe_filename(os.path.basename(raw_name)).strip(". ") or "file"
                shutil.copy2(record.file_path, os.path.join(temp_dir, clean_name))
            else:
                extract_archive(record.file_path, temp_dir)
            content_path = unwrap_single_directory_chain(temp_dir)
        except BaseException:
            shutil.rmtree(temp_dir, ignore_errors=True)
            raise
        metadata = record.metadata if isinstance(record.metadata, dict) else {}
        raw_game = metadata.get("game")
        game_type = str(raw_game).strip() if isinstance(raw_game, str) and raw_game.strip() else None
        return temp_dir, content_path, self._build_dialog_metadata(record), game_type

    def _complete_manual_install(self, record: DownloadRecord) -> None:
        record.error_message = None
        self._remember_gamebanana_file(record)
        if self._store.find(record.id) is None:  # the user removed it while the install ran
            self.use_completed.emit()
            return
        record.ever_installed = True
        record.use_status = UseStatus.READY
        if record.delete_after_use:
            self._download_generations.pop(record.id, None)
            self._store.delete_file_for_record(record)
            self._store.remove(record.id)
            self.record_removed.emit(record.id)
        else:
            self._store.update(record)
            self.record_updated.emit(record)
        self._emit_badge()
        self.use_completed.emit()

    def _resolve_presenter_parent(self, parent_widget=None):
        visited: set[int] = set()
        for start in (parent_widget, self.parent()):
            current = start
            while current is not None and id(current) not in visited:
                visited.add(id(current))
                presenter = getattr(current, "pizza_oven_conversion_presenter", None)
                if presenter is not None:
                    return current, presenter
                next_parent = None
                for attr_name in ("parentWidget", "parent"):
                    parent_getter = getattr(current, attr_name, None)
                    if not callable(parent_getter):
                        continue
                    try:
                        next_parent = parent_getter()
                    except Exception:
                        next_parent = None
                    if next_parent is not None:
                        break
                current = next_parent
        return parent_widget or self.parent(), None

    @staticmethod
    def _show_manual_setup_error(parent, error_text: str) -> None:
        from PyQt6.QtWidgets import QMessageBox, QWidget

        owner = parent if isinstance(parent, QWidget) else None
        try:
            QMessageBox.critical(
                owner,
                tr("errors.error"),
                tr("errors.manual_install_failed", error=error_text),
            )
        except Exception:
            logger.debug("Could not display manual setup error dialog", exc_info=True)

    def _open_manual_install_dialog(self, record: DownloadRecord, parent_widget=None):
        from PyQt6.QtWidgets import QWidget

        temp_dir = None
        try:
            parent = parent_widget or self.parent()
            owner, presenter = self._resolve_presenter_parent(parent)
            if presenter is None:
                raise RuntimeError(tr("errors.manual_install_unavailable"))
            temp_dir, content_path, gb_metadata, initial_game_type = self._extract_for_manual(record)
            dialog_parent = parent_widget if isinstance(parent_widget, QWidget) else owner
            source_name = self._manual_source_name(record)

            options = {
                "prepared_path": content_path,
                "source_file_path": source_name,
                "temp_dir": temp_dir,
                "initial_game_type": initial_game_type,
                "gamebanana_metadata": gb_metadata,
                "target_mods_dir": self._mod_target_dir(record),
                "on_success": lambda: self._complete_manual_install(record),
            }
            if presenter.should_offer_conversion(content_path, gb_metadata):
                presenter.prompt_with_manual_options(
                    dialog_parent,
                    error_title=tr("errors.mod_not_compatible_title"),
                    error_text=tr("errors.mod_requires_manual_installation"),
                    informative_text=tr("dialogs.manual_install_available"),
                    **options,
                )
            elif not presenter.open_manual_install_dialog(dialog_parent, **options):
                shutil.rmtree(temp_dir, ignore_errors=True)
        except Exception as e:
            error_text = format_filesystem_error(e, path=record.file_path or "")
            logger.warning(
                "DownloadsManager: manual install dialog failed: %s",
                error_text,
            )
            if temp_dir:
                with contextlib.suppress(Exception):
                    shutil.rmtree(temp_dir, ignore_errors=True)
            record.use_status = UseStatus.NEEDS_MANUAL
            record.error_message = error_text
            self._store.update(record)
            self.record_updated.emit(record)
            self._show_manual_setup_error(parent_widget or self.parent(), error_text)

    def _build_dialog_metadata(self, record: DownloadRecord) -> dict:
        m = record.metadata or {}
        if not m.get("gb_mod_id"):
            return {"name": record.display_name} if record.display_name else {}
        payload = {
            "mod_id": m["gb_mod_id"],
            "gb_file_id": m.get("gb_file_id"),
            "item_type": m.get("item_type", "mod"),
            "name": m.get("name") or record.display_name,
            "authors": m.get("authors") or [],
            "version": m.get("version"),
            "game_version": m.get("game_version"),
            "description": m.get("description"),
            "file_name": m.get("file_name"),
            "homepage": m.get("homepage") or m.get("profile_url"),
            "icon": m.get("icon"),
            "tags": m.get("tags") or [],
            "category": m.get("category"),
        }
        if m.get("game"):
            payload["game"] = m["game"]
        return payload

    def enqueue_with_feedback(self, feedback_service, **kwargs) -> tuple[str, bool]:
        """Enqueue and show appropriate status feedback. Returns (record_id, is_duplicate)."""
        from config.config import UI_COLORS
        from services.localization_service import tr

        record_id, is_dup = self.enqueue(**kwargs)
        if is_dup:
            _safe_update_status(
                feedback_service,
                tr("downloads.already_downloading"),
                UI_COLORS["status_warning"],
            )
        else:
            _safe_update_status(
                feedback_service,
                tr("downloads.enqueued", name=kwargs.get("display_name", "")),
                UI_COLORS["status_info"],
            )
        return record_id, is_dup

    def clear_downloads(self):
        for r in [r for r in self._store.records if not r.is_active]:
            self._download_generations.pop(r.id, None)
            self._store.delete_file_for_record(r)
            self._store.remove(r.id)
            self.record_removed.emit(r.id)
        self._emit_badge()

    def _emit_badge(self):
        count = sum(
            1
            for r in self._store.records
            if r.effective_status_key
            in ("downloading", "ready", "installing", "needs_manual")
        )
        attention = any(r.needs_attention for r in self._store.records)
        self.badge_changed.emit(count, attention)
