"""Application update checking and installation."""

import base64
import hashlib
import logging
import os
import platform
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import uuid
from pathlib import Path
from subprocess import DEVNULL, Popen, run
from urllib.parse import urljoin, urlsplit

import requests
from PyQt6.QtCore import QObject, pyqtSignal

from config.config import APP_VERSION, ARCH, DOWNLOAD_CHUNK_SIZE, UI_COLORS
from models.app_state import AppState
from models.exceptions import AppError
from services.background_operations import background_operations
from services.localization_service import tr
from ui.common.feedback import FeedbackManager
from utils.network_utils import get_session
from utils.path_utils import version_sort_key
from utils.process_utils import (
    build_external_process_env,
    format_filesystem_error,
    format_network_error,
)

logger = logging.getLogger(__name__)


class UpdateChecker(QObject):
    """Manages launcher update checking and installation."""

    update_available = pyqtSignal(dict)
    status_changed = pyqtSignal(str, str)
    progress_updated = pyqtSignal(int)
    update_finished = pyqtSignal()
    update_error = pyqtSignal(str)
    quit_requested = pyqtSignal()

    def __init__(
        self, app_state: AppState, feedback_service: FeedbackManager, parent=None
    ) -> None:
        super().__init__(parent)
        self.app_state = app_state
        self.feedback_service = feedback_service
        # The first check can run before the server settings arrive; it is repeated once they do.
        self.awaiting_settings = False

    def _safe_update_status(self, message: str, color: str) -> None:
        try:
            self.feedback_service.update_status(message, color)
        except Exception:
            logger.exception("UpdateChecker: failed to update status")

    def check_for_updates(self, *, manual: bool = False):
        if not manual and not self.app_state.local_config.get(
            "auto_update_check", True
        ):
            return
        beta_enabled = self.app_state.local_config.get("beta_updates_enabled", False)
        system = platform.system()
        if beta_enabled:
            self._safe_update_status(
                tr("status.beta_updates_enabled"), UI_COLORS["status_warning"]
            )
        try:
            update_info = self.get_update_info(system=system, beta_enabled=beta_enabled)
            if update_info is None:
                return
            skipped = self.app_state.local_config.get("skipped_update_version")
            if (
                not manual
                and skipped
                and version_sort_key(skipped)
                == version_sort_key(update_info["version"])
            ):
                return
            if system == "Darwin" and "AppTranslocation" in sys.executable:
                logger.warning(
                    "UpdateChecker: App Translocation detected: %s", sys.executable
                )
                self._safe_update_status(
                    tr("errors.app_translocation_detected"), UI_COLORS["status_error"]
                )
                return
            logger.info(
                "UpdateChecker: Update available - version %s",
                update_info["version"],
            )
            self.update_available.emit(update_info)
        except Exception as e:
            key = (
                "errors.update_check_network_error"
                if isinstance(e, requests.RequestException)
                else "errors.update_check_general_error"
            )
            self._safe_update_status(
                tr(
                    key,
                    error=(
                        format_network_error(e)
                        if isinstance(e, requests.RequestException)
                        else str(e)
                    ),
                ),
                UI_COLORS["status_error"],
            )

    def get_update_info(
        self, *, system: str | None = None, beta_enabled: bool | None = None
    ) -> dict | None:
        system = system or platform.system()
        if beta_enabled is None:
            beta_enabled = self.app_state.local_config.get(
                "beta_updates_enabled", False
            )
        settings = self.app_state.global_settings
        channels = [settings.get("launcher_files")]
        # A newer stable release also reaches the people who take betas.
        if beta_enabled:
            channels.append(settings.get("launcher_beta_files"))
        feeds = [feed for feed in channels if isinstance(feed, dict)]
        self.awaiting_settings = not feeds
        if not feeds:
            self._safe_update_status(
                tr("status.update_info_not_found"), UI_COLORS["status_warning"]
            )
            return None
        newer = False
        best = None
        for feed in feeds:
            version = str(feed.get("version", "")).strip()
            if version_sort_key(version) <= version_sort_key(APP_VERSION):
                continue
            newer = True
            offer = self._platform_offer(feed, version, system)
            if offer and (
                not best or version_sort_key(version) > version_sort_key(best["version"])
            ):
                best = offer
        if best:
            return best
        if newer:
            self._safe_update_status(
                tr("errors.no_build_for_os", platform=self._get_platform_key(system)),
                UI_COLORS["status_warning"],
            )
        else:
            self._safe_update_status(
                tr("status.app_version_up_to_date"), UI_COLORS["status_success"]
            )
        return None

    def _platform_offer(
        self, launcher_files: dict, remote_version: str, system: str
    ) -> dict | None:
        platform_key = self._get_platform_key(system) or ""
        urls = launcher_files.get("urls") or {}
        # 3.4.8 and older can only run a Setup from the plain Windows links, so a feed
        # can keep one there and give the single file under its own key.
        keys = (f"{platform_key}-portable", platform_key, platform_key.removesuffix("-x86_64"))
        key = next((key for key in keys if urls.get(key)), "")
        download_url = urls.get(key)
        if not download_url or not self._matches_version(download_url, remote_version):
            return None
        return {
            "version": remote_version,
            "url": download_url,
            **{
                field: launcher_files[field][key]
                for field in ("size", "sha256")
                if key in launcher_files.get(field, {})
            },
            "message": launcher_files.get(
                "message", tr("dialogs.new_version_available_simple")
            ),
            "message_ru": launcher_files.get("message_ru"),
            "message_en": launcher_files.get("message_en"),
        }

    @staticmethod
    def _matches_version(url: str, version: str) -> bool:
        tag = urlsplit(url).path.split("/")[-2:-1]
        return bool(tag) and tag[0].removeprefix("v") == version.removeprefix("v")

    def perform_update(self, update_info):
        self.status_changed.emit(
            tr("status.update_available"), UI_COLORS["status_info"]
        )
        threading.Thread(
            target=self._update_worker, args=(update_info,), daemon=True
        ).start()

    def _get_platform_key(self, system: str) -> str | None:
        platform_name = {
            "Windows": "windows",
            "Linux": "linux",
            "Darwin": "macos",
        }.get(system)
        if platform_name is None:
            return None
        return f"{platform_name}-{self._normalize_architecture(ARCH)}"

    @staticmethod
    def _normalize_architecture(machine: str) -> str:
        normalized = machine.strip().lower().replace("-", "_")
        if normalized in {"amd64", "x64", "x86_64"}:
            return "x86_64"
        if normalized in {"aarch64", "arm64"}:
            return "arm64"
        return normalized

    @staticmethod
    def _release_response(session, url: str) -> requests.Response:
        for hop in range(6):
            address = urlsplit(url)
            release = address.netloc == "github.com" and re.fullmatch(
                r"/y114git/G3M/releases/download/[a-zA-Z0-9][\w.-]*/"
                r"G3M-(?:Windows|Linux|macOS)-(?:x86_64|x64|arm64)-v?\d[\w.-]*\.zip",
                address.path,
            )
            # GitHub has moved its asset hosts before, so only the domain is fixed.
            asset = hop and (address.hostname or "").endswith(".githubusercontent.com")
            if address.scheme != "https" or not (release or asset):
                raise AppError("errors.invalid_update_url")
            response = session.get(url, stream=True, timeout=60, allow_redirects=False)
            if not response.is_redirect:
                return response
            with response:
                url = urljoin(url, response.headers["Location"])
        raise AppError("errors.invalid_update_url")

    def _download_archive(self, update_info: dict, tmp_dir: str) -> str:
        if not self._matches_version(update_info["url"], update_info["version"]):
            raise AppError("errors.invalid_update_url")
        archive = Path(tmp_dir, "update.zip")
        self.status_changed.emit(
            tr("status.downloading_version", version=update_info["version"]),
            UI_COLORS["status_warning"],
        )
        try:
            with self._release_response(
                get_session(self.app_state), update_info["url"]
            ) as response:
                response.raise_for_status()
                length = response.headers.get("Content-Length")
                size = update_info.get(
                    "size", int(length) if length is not None else None
                )
                if (
                    response.status_code != 200
                    or ("size" in update_info and type(size) is not int)
                    or (size is not None and size <= 0)
                    or (length is not None and int(length) != size)
                ):
                    raise AppError("errors.damaged_update")
                digest = hashlib.sha256()
                received = 0
                shown = -1
                with archive.open("wb") as output:
                    for chunk in response.iter_content(chunk_size=DOWNLOAD_CHUNK_SIZE):
                        received += len(chunk)
                        if size and received > size:
                            raise AppError("errors.damaged_update")
                        digest.update(chunk)
                        output.write(chunk)
                        # One signal per percent keeps the UI thread responsive.
                        if size and (percent := received * 100 // size) != shown:
                            self.progress_updated.emit(percent)
                            shown = percent
                if (
                    not received
                    or (size and received != size)
                    or (
                        "sha256" in update_info
                        and digest.hexdigest() != str(update_info["sha256"]).lower()
                    )
                ):
                    raise AppError("errors.damaged_update")
        except (requests.exceptions.ChunkedEncodingError, ValueError) as error:
            raise AppError("errors.damaged_update") from error
        return str(archive)

    def _extract_archive(
        self, system: str, archive_path: str, extraction_dir: str
    ) -> None:
        os.makedirs(extraction_dir, exist_ok=True)
        logger.info(
            "[UPDATE] Extracting archive to %s (platform: %s)",
            extraction_dir,
            system,
        )
        if system == "Darwin":
            try:
                run(
                    ["/usr/bin/ditto", "-x", "-k", archive_path, extraction_dir],
                    check=True,
                )
            except FileNotFoundError as exc:
                raise AppError("errors.archive_not_found") from exc
            except PermissionError as exc:
                raise AppError("errors.permission_denied", path=archive_path) from exc
            return
        from utils.mod.archive import materialize_archive

        try:
            materialize_archive(archive_path, extraction_dir)
        except FileNotFoundError as exc:
            raise AppError("errors.archive_not_found") from exc
        except PermissionError as exc:
            raise AppError("errors.permission_denied", path=archive_path) from exc

    def _launch_windows_update(self, target: Path, extracted: Path, version: str):
        payload = extracted / "G3M.exe"
        if not payload.is_file():
            raise AppError("errors.exe_not_found_in_archive")
        stage = extracted.parent
        backup = target.with_name(f"{stage.name}.exe")
        with payload.open("rb") as source:
            digest = hashlib.file_digest(source, "sha256").hexdigest()
        # Only the swap needs elevation. Keep the backup on the target volume and
        # leave both launches to the original user, including after a UAC refusal.
        # Pass paths as data, including quotes that PowerShell treats as delimiters.
        values = "\0".join(
            (str(target), str(payload), str(stage), str(backup), digest, version)
        )
        data = base64.b64encode(values.encode("utf-16le")).decode()
        swap = rf"""
$ErrorActionPreference = 'Stop'
$values = [Text.Encoding]::Unicode.GetString([Convert]::FromBase64String('{data}'))
$target, $payload, $stage, $backup, $digest, $version = $values.Split([char]0)
"""
        swap += r"""
$pending = $backup + '.new'
try {
    [IO.File]::Copy($payload, $pending)
    $stream = [IO.File]::OpenRead($pending)
    try {
        $hash = [Security.Cryptography.SHA256]::Create().ComputeHash($stream)
        if ([BitConverter]::ToString($hash).Replace('-', '') -ne $digest) { throw 'Invalid copy' }
    } finally {
        $stream.Dispose()
    }
    for ($attempt = 0; ; $attempt++) {
        try {
            [IO.File]::Replace($pending, $target, $backup)
            break
        } catch [IO.IOException] {
            if ($attempt -ge 40 -or [IO.File]::Exists($backup)) { throw }
            Start-Sleep -Milliseconds 250
        }
    }
    for ($i = 0; $i -lt 600; $i++) {
        if ([IO.File]::Exists($stage + '\started')) {
            [IO.File]::Delete($backup)
            try {
                $root = 'HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\{6A8E9F32-1B3A-4F2F-9C0A-6E28B9B8C5D1}'
                foreach ($suffix in '}_is1', '_is1') {
                    $entry = Get-ItemProperty -LiteralPath ($root + $suffix) -ErrorAction SilentlyContinue
                    if ($entry.InstallLocation -and ([IO.Path]::Combine($entry.InstallLocation, 'G3M.exe') -eq $target)) {
                        Set-ItemProperty -LiteralPath ($root + $suffix) -Name DisplayVersion -Value $version
                    }
                }
            } catch {}
            exit 0
        }
        if ([IO.File]::Exists($stage + '\failed')) { break }
        Start-Sleep -Milliseconds 100
    }
    [IO.File]::Replace($backup, $target, $pending)
} finally {
    [IO.File]::Delete($pending)
}
"""
        encoded = base64.b64encode(swap.encode("utf-16le")).decode()
        script = r"""
$ErrorActionPreference = 'Stop'
$target = $env:G3M_TARGET
$stage = $env:G3M_STAGE
$backup = $env:G3M_BACKUP
Wait-Process -Id $env:G3M_PID -ErrorAction SilentlyContinue
$failure = 'replace'
try {
    $options = @{}
    if ([IO.Path]::GetDirectoryName($stage) -ne [IO.Path]::GetDirectoryName($target)) {
        $options.Verb = 'RunAs'
    }
    $swap = Start-Process -FilePath ([IO.Path]::Combine($PSHOME, 'powershell.exe')) -PassThru -WindowStyle Hidden @options -ArgumentList (
        '-NoProfile -NonInteractive -EncodedCommand ' + $env:G3M_SWAP)
    while (-not [IO.File]::Exists($backup) -or [IO.File]::Exists($backup + '.new')) {
        if ($swap.WaitForExit(100)) { throw 'Replacement failed' }
    }
    $failure = 'start'
    $child = Start-Process -FilePath $target -PassThru
    if ($child.WaitForExit(30000) -and $child.ExitCode -ne 0) { throw 'Startup failed' }
    [IO.File]::WriteAllText($stage + '\started', '')
    $swap.WaitForExit()
} catch {
    if ($swap) {
        [IO.File]::WriteAllText($stage + '\failed', '')
        $swap.WaitForExit()
    }
    $env:G3M_UPDATE_FAILED = $failure
    if ([IO.File]::Exists($backup)) {
        $env:G3M_UPDATE_FAILED = 'restore'
        $env:G3M_UPDATE_BACKUP = $backup
        Start-Process -FilePath $backup
    } else {
        Start-Process -FilePath $target
    }
}
Remove-Item -LiteralPath $stage -Recurse -Force
"""
        return Popen(
            [
                os.path.join(
                    os.environ["SYSTEMROOT"],
                    "System32",
                    "WindowsPowerShell",
                    "v1.0",
                    "powershell.exe",
                ),
                "-NoProfile",
                "-NonInteractive",
                "-WindowStyle",
                "Hidden",
                "-Command",
                script,
            ],
            env=dict(
                os.environ,
                G3M_PID=str(os.getpid()),
                G3M_TARGET=str(target),
                G3M_SWAP=encoded,
                G3M_BACKUP=str(backup),
                G3M_STAGE=str(stage),
                PYINSTALLER_RESET_ENVIRONMENT="1",
            ),
            stdin=DEVNULL,
            stdout=DEVNULL,
            stderr=DEVNULL,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )

    @staticmethod
    def _unix_script() -> str:
        return """
pid=$1
target=$2
payload=$3
stage=$4
binary=$5
backup="$stage/original"
failure=replace
while kill -0 "$pid" 2>/dev/null; do sleep 0.5; done
# A file is copied and then renamed over, so the program is never missing; a bundle can only be moved.
if if [ -d "$target" ]; then mv "$target" "$backup"; else cp -p "$target" "$backup"; fi; then
    if mv -f "$payload" "$target"; then
        "$target$binary" &
        child=$!
        for _ in $(seq 60); do
            kill -0 "$child" 2>/dev/null || break
            sleep 0.5
        done
        if kill -0 "$child" 2>/dev/null || wait "$child"; then
            rm -rf "$stage"
            exit 0
        fi
        failure=start
    fi
    if { [ ! -d "$backup" ] || [ ! -e "$target" ] || mv "$target" "$stage/failed"; } && mv -f "$backup" "$target"; then
        :
    else
        export G3M_UPDATE_FAILED=restore G3M_UPDATE_BACKUP="$backup"
        exec "$backup$binary"
    fi
fi
rm -rf "$stage"
export G3M_UPDATE_FAILED="$failure"
exec "$target$binary"
"""

    def _launch_unix_update(self, target: Path, extracted: Path, system: str):
        binary = ""
        if system == "Darwin":
            payload = extracted / "G3M.app"
            binary = "/Contents/MacOS/G3M"
            if not (payload / binary.lstrip("/")).is_file():
                raise AppError("errors.app_not_found_after_unpack")
            run(
                ["/usr/bin/xattr", "-rd", "com.apple.quarantine", str(payload)],
                check=False,
            )
        else:
            payload = extracted / "archive_content" / "G3M"
            if not payload.is_file():
                raise AppError("errors.executable_not_found_after_unpack")
            payload.chmod(target.stat().st_mode & 0o777)
        env = build_external_process_env(system=system) or os.environ.copy()
        env["PYINSTALLER_RESET_ENVIRONMENT"] = "1"
        return Popen(
            [
                "/bin/bash",
                "-c",
                self._unix_script(),
                "g3m-update",
                str(os.getpid()),
                str(target),
                str(payload),
                str(extracted.parent),
                binary,
            ],
            start_new_session=True,
            stdin=DEVNULL,
            stdout=DEVNULL,
            stderr=DEVNULL,
            env=env,
        )

    def _update_worker(self, update_info):
        stage = None
        launched = False
        try:
            system = platform.system()
            target = Path(sys.executable).resolve()
            if not getattr(sys, "frozen", False):
                raise AppError("errors.app_path_not_found")
            if system == "Darwin":
                bundle = next(
                    (parent for parent in target.parents if parent.suffix == ".app"),
                    None,
                )
                if not bundle or "AppTranslocation" in target.parts:
                    raise AppError("errors.app_path_not_found")
                target = bundle
            if system != "Windows" and not os.access(target.parent, os.W_OK):
                raise AppError(
                    "errors.update_permission_error_no_write_access",
                    path=str(target.parent),
                )
            try:
                if system == "Windows":
                    self._require_replaceable(target)
                # Not mkdtemp: on Windows its private permissions would stay on the new G3M.exe.
                folder = target.parent / f"g3m-update-{uuid.uuid4().hex[:8]}"
                folder.mkdir()
                stage = folder
            except PermissionError:
                if system != "Windows":
                    raise
                stage = Path(tempfile.mkdtemp(prefix="g3m-update-"))
            # Marks the folder as the updater's own for the cleanup at a later start.
            (stage / ".g3m-stage").touch()
            archive = self._download_archive(update_info, str(stage))
            self.status_changed.emit(
                tr("status.unpacking_and_installing"), UI_COLORS["status_warning"]
            )
            extracted = stage / "extracted"
            self._extract_archive(system, archive, str(extracted))
            if system == "Windows":
                process = self._launch_windows_update(
                    target, extracted, update_info["version"]
                )
            else:
                process = self._launch_unix_update(target, extracted, system)
            launched = True
            background_operations.track_process(process, cancel=lambda: None)
            self.status_changed.emit(
                tr("status.restarting"), UI_COLORS["status_success"]
            )
            self.quit_requested.emit()
        except PermissionError as e:
            logger.error(
                "[UPDATE] Permission error during update: %s", e, exc_info=True
            )
            self.status_changed.emit(
                tr("errors.update_permission_error"), UI_COLORS["status_error"]
            )
            self.update_error.emit(tr("dialogs.update_permission_error_details"))
        except AppError as e:
            logger.error("[UPDATE] Update failed with app error: %s", e, exc_info=True)
            self.status_changed.emit(str(e), UI_COLORS["status_error"])
            self.update_error.emit(str(e))
        except Exception as e:
            logger.error("[UPDATE] Update failed with error: %s", e, exc_info=True)
            formatted_error = self._format_update_worker_error(e)
            self.status_changed.emit(
                tr("errors.update_failed", error=formatted_error),
                UI_COLORS["status_error"],
            )
            self.update_error.emit(
                tr("errors.update_could_not_complete", error=formatted_error)
            )
        finally:
            if not launched:
                if stage is not None:
                    shutil.rmtree(stage, ignore_errors=True)
                self.update_finished.emit()

    @staticmethod
    def _require_replaceable(target: Path) -> None:
        """Raise PermissionError when this user may add files beside the program but not replace it."""
        try:
            target.rename(target)
        except OSError as error:
            # Missing rights are reported before a sharing violation of the running program.
            if getattr(error, "winerror", None) == 5:
                raise

    @staticmethod
    def _format_update_worker_error(error: Exception) -> str:
        if isinstance(error, requests.RequestException):
            return format_network_error(error)
        if isinstance(error, (FileNotFoundError, PermissionError)):
            return format_filesystem_error(error)
        return str(error)
