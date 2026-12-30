"""Application startup and initialization."""

import argparse
import atexit
import contextlib
import faulthandler
import logging
import os
import platform
import shutil
import sys
import tempfile
import threading
import time
import traceback
from typing import Any, cast

from PyQt6.QtCore import (
    PYQT_VERSION_STR,
    QLibraryInfo,
    QLockFile,
    QStandardPaths,
    QtMsgType,
    QTranslator,
    qInstallMessageHandler,
    qVersion,
)
from PyQt6.QtNetwork import QLocalServer, QLocalSocket
from PyQt6.QtWidgets import QApplication, QMessageBox

from bootstrap.bootstrap_coordinator import BootstrapCoordinator
from bootstrap.user_data_bootstrap import resolve_user_data_root_with_migration
from config.config import (
    APP_DISPLAY_NAME,
    APP_ORGANIZATION_NAME,
    APP_VERSION,
    LEGACY_TEMP_DIR_GLOBS,
    LOG_ARCHIVE_DIR_NAME,
    LOG_ARCHIVE_FILE_PREFIX,
    SINGLE_INSTANCE_KEY,
    TEMP_DIR_GLOBS,
    URL_PROTOCOL_DESKTOP_ENTRY_NAME,
    URL_PROTOCOL_DESKTOP_FILENAME,
    URL_PROTOCOL_MIME_TYPES,
    URL_PROTOCOL_PREFIXES,
    URL_PROTOCOL_SCHEMES,
)
from services.game_detection_service import get_running_game_process_name
from services.localization_service import localization_service, tr
from utils.log_format import ConciseFormatter
from utils.native_integration import start_detached
from utils.path_utils import get_launcher_dir, resource_path

logger = logging.getLogger(__name__)

_translator = QTranslator()
SINGLE_INSTANCE_ACTIVATE = "__g3m_activate__"
_fault_log_handle = None


def check_game_processes():
    return get_running_game_process_name()


def configure_logging(app_name: str, user_data_root: str) -> str:
    logs_dir = os.path.join(user_data_root, "logs")
    os.makedirs(logs_dir, exist_ok=True)
    log_path = os.path.join(logs_dir, f"{app_name.lower()}.log")
    archive_dir = os.path.join(logs_dir, LOG_ARCHIVE_DIR_NAME)
    os.makedirs(archive_dir, exist_ok=True)
    if os.path.exists(log_path) and os.path.getsize(log_path) > 0:
        try:
            from datetime import datetime

            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            archive_path = os.path.join(
                archive_dir, f"{LOG_ARCHIVE_FILE_PREFIX}_{timestamp}.log"
            )
            shutil.copy2(log_path, archive_path)
        except Exception:
            logger.debug("Failed to archive previous log file", exc_info=True)
    root = logging.getLogger()
    had_handlers = bool(root.handlers)
    root.setLevel(logging.INFO)
    fmt = ConciseFormatter("%(asctime)s %(levelname)s %(name)s: %(message)s")
    has_log_file_handler = any(
        isinstance(handler, logging.FileHandler)
        and os.path.abspath(getattr(handler, "baseFilename", ""))
        == os.path.abspath(log_path)
        for handler in root.handlers
    )
    if not has_log_file_handler:
        with open(log_path, "w", encoding="utf-8"):
            pass
        file_handler = logging.FileHandler(log_path, encoding="utf-8")
        file_handler.setFormatter(fmt)
        root.addHandler(file_handler)
    if not had_handlers:
        console = logging.StreamHandler()
        console.setLevel(logging.WARNING)
        console.setFormatter(fmt)
        root.addHandler(console)
    urllib3_logger = logging.getLogger("urllib3")
    urllib3_logger.setLevel(logging.WARNING)
    requests_logger = logging.getLogger("requests")
    requests_logger.setLevel(logging.WARNING)
    return log_path


def install_process_exit_logging(app_name: str) -> None:
    started_at = time.monotonic()

    def _log_process_exit() -> None:
        uptime = max(0.0, time.monotonic() - started_at)
        logger.info("%s process exiting after %.2fs", app_name, uptime)
        for handler in logging.getLogger().handlers:
            with contextlib.suppress(Exception):
                handler.flush()

    atexit.register(_log_process_exit)


def _safe_critical(title: str, message: str) -> None:
    try:
        QMessageBox.critical(None, title, message)
    except Exception:
        logger.exception("Failed to show startup critical dialog")


def _fail_startup(message: str) -> int:
    """A windowed build has no console, so a startup failure needs a dialog and a file that survive a missing log."""
    logger.error("STARTUP ERROR: %s", message)
    log_file = os.path.join(tempfile.gettempdir(), "g3m-startup-error.log")
    opener = lambda path, flags: os.open(path, flags, 0o600)  # noqa: E731  (owner only, /tmp is shared on Linux)
    with contextlib.suppress(Exception), open(log_file, "a", encoding="utf-8", opener=opener) as handle:
        handle.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')} {message}\n")
    _safe_critical(APP_DISPLAY_NAME, message)
    return 1


def install_crash_diagnostics(app_name: str, log_path: str) -> str:
    """Install best-effort diagnostics into the main application log.

    _fault_log_handle is intentionally kept open for the process lifetime rather
    than managed by a context manager: faulthandler and _qt_message_handler need
    a live descriptor when a crash happens. Repeated calls close and replace the
    previous handle, and the OS closes the final descriptor on process exit.
    """
    global _fault_log_handle
    try:
        if _fault_log_handle:
            with contextlib.suppress(Exception):
                faulthandler.disable()
            with contextlib.suppress(Exception):
                _fault_log_handle.close()
        _fault_log_handle = open(log_path, "a", encoding="utf-8")  # noqa: SIM115
        _fault_log_handle.write(
            f"\n===== {app_name} crash diagnostics start =====\n"
            f"{app_name} {APP_VERSION}, {platform.system()} {platform.release()}, "
            f"Python {platform.python_version()}, PyQt {PYQT_VERSION_STR}, Qt {qVersion()}, "
            f"GUI thread 0x{threading.get_native_id():08x}\n"
        )
        _fault_log_handle.flush()
        faulthandler.enable(file=_fault_log_handle, all_threads=True)
    except Exception:
        logger.debug("Failed to enable faulthandler diagnostics", exc_info=True)

    def _thread_hook(args):
        logger.critical(
            "Uncaught thread exception in %s",
            getattr(args.thread, "name", "<unknown>"),
            exc_info=(args.exc_type, args.exc_value, args.exc_traceback),
        )

    threading.excepthook = _thread_hook

    def _unraisable_hook(args):
        logger.critical(
            "Unraisable exception in %r",
            getattr(args, "object", None),
            exc_info=(
                getattr(args, "exc_type", None),
                getattr(args, "exc_value", None),
                getattr(args, "exc_traceback", None),
            ),
        )

    sys.unraisablehook = _unraisable_hook

    def _qt_message_handler(msg_type, context, message):
        level = logging.INFO
        if msg_type == QtMsgType.QtWarningMsg:
            level = logging.WARNING
        elif msg_type == QtMsgType.QtCriticalMsg:
            level = logging.ERROR
        elif msg_type == QtMsgType.QtFatalMsg:
            level = logging.CRITICAL
        logger.log(
            level,
            "Qt message: %s (%s:%s, %s)",
            message,
            getattr(context, "file", None) or "",
            getattr(context, "line", 0) or 0,
            getattr(context, "function", None) or "",
        )
        if msg_type == QtMsgType.QtFatalMsg and _fault_log_handle:
            with contextlib.suppress(Exception):
                _fault_log_handle.write(f"Qt fatal: {message}\n")
                faulthandler.dump_traceback(file=_fault_log_handle, all_threads=True)
                _fault_log_handle.flush()

    qInstallMessageHandler(_qt_message_handler)
    return log_path


def install_excepthook(show_message_callback=None):
    def _hook(exctype, value, tb):
        try:
            logger.critical("Uncaught exception", exc_info=(exctype, value, tb))
        except Exception:
            with contextlib.suppress(Exception):
                pass
        try:
            if callable(show_message_callback):
                msg = "".join(traceback.format_exception(exctype, value, tb))
                show_message_callback(msg)
        except Exception as e:
            logger.error("Failed to show exception message: %s", e)

    sys.excepthook = _hook


def _protocol_executable() -> str:
    if getattr(sys, "frozen", False):
        return f'"{sys.executable}"'
    # get_launcher_dir() is src/utils when running from source, so main.py sits one level up
    main_script_path = os.path.abspath(os.path.join(get_launcher_dir(), "..", "main.py"))
    return f'"{sys.executable}" "{main_script_path}"'


def _install_linux_desktop_icon() -> str:
    src_icon = resource_path("assets/icons/icon.png")
    if not os.path.isfile(src_icon):
        return ""
    icons_dir = os.path.expanduser("~/.local/share/icons/hicolor/256x256/apps")
    os.makedirs(icons_dir, exist_ok=True)
    dst_icon = os.path.join(icons_dir, "g3m.png")
    try:
        if os.path.isfile(dst_icon):
            with open(src_icon, "rb") as f_src, open(dst_icon, "rb") as f_dst:
                if f_src.read() == f_dst.read():
                    return dst_icon
    except OSError:
        logger.debug("Could not compare existing desktop icon, reinstalling", exc_info=True)
    shutil.copy2(src_icon, dst_icon)
    return dst_icon


def register_url_protocol():
    executable_path = _protocol_executable()
    system = platform.system()
    try:
        if system == "Windows":
            import winreg

            for scheme in URL_PROTOCOL_SCHEMES:
                key_path = f"Software\\Classes\\{scheme}"
                with winreg.CreateKey(winreg.HKEY_CURRENT_USER, key_path) as key:
                    winreg.SetValue(key, "", winreg.REG_SZ, f"URL:{scheme.upper()} Protocol")
                    winreg.SetValueEx(key, "URL Protocol", 0, winreg.REG_SZ, "")
                    command_key_path = f"{key_path}\\shell\\open\\command"
                    with winreg.CreateKey(
                        winreg.HKEY_CURRENT_USER, command_key_path
                    ) as command_key:
                        command = f'{executable_path} "%1"'
                        winreg.SetValue(command_key, "", winreg.REG_SZ, command)
        elif system == "Linux":
            icon_path = _install_linux_desktop_icon()
            lines = [
                "[Desktop Entry]",
                f"Name={URL_PROTOCOL_DESKTOP_ENTRY_NAME}",
                "Comment=Mod manager for GameMaker games",
                f"Exec={executable_path} %u",
            ]
            if icon_path:
                lines.append(f"Icon={icon_path}")
            lines.extend([
                "Type=Application",
                "Terminal=false",
                "Categories=Game;Utility;",
                "StartupWMClass=G3M",
                f"MimeType={';'.join(URL_PROTOCOL_MIME_TYPES)};",
            ])
            desktop_file_content = "\n".join(lines) + "\n"
            apps_dir = os.path.expanduser("~/.local/share/applications")
            os.makedirs(apps_dir, exist_ok=True)
            desktop_file_path = os.path.join(apps_dir, URL_PROTOCOL_DESKTOP_FILENAME)
            with open(desktop_file_path, "w", encoding="utf-8") as f:
                f.write(desktop_file_content)
            if shutil.which("xdg-mime"):
                for mime_type in URL_PROTOCOL_MIME_TYPES:
                    start_detached(
                        ["xdg-mime", "default", URL_PROTOCOL_DESKTOP_FILENAME, mime_type]
                    )
    except Exception as e:
        logger.warning(f"Failed to register URL protocol handler: {e}", exc_info=True)


class SingleInstanceServer(QLocalServer):
    def __init__(self, app_instance) -> None:
        super().__init__()
        self.app_instance = app_instance
        self.newConnection.connect(self.handle_new_connection)

    def handle_new_connection(self):
        socket = self.nextPendingConnection()
        if socket:
            # A closure over the socket is garbage to Python while Qt can still call it.
            socket.readyRead.connect(self.read_socket_data)
            socket.disconnected.connect(socket.deleteLater)

    def read_socket_data(self):
        socket = cast(QLocalSocket, self.sender())
        data = socket.readAll().data()
        socket.close()
        try:
            payload = data.decode("utf-8")
        except UnicodeDecodeError as e:
            logger.warning(f"SingleInstanceServer: failed to decode incoming data: {e}")
            return
        if payload == SINGLE_INSTANCE_ACTIVATE:
            self.app_instance.activate_requested_signal.emit()
        elif payload.startswith(URL_PROTOCOL_PREFIXES):
            self.app_instance.url_received_signal.emit(payload)


def setup_app():
    language_code = localization_service.detect_system_language()
    localization_service.load_language(language_code)
    os.environ["QT_LOGGING_RULES"] = ";".join(
        [
            "qt.qpa.screen.warning=false",
            "qt.qpa.window.warning=false",
            "qt.multimedia.ffmpeg=false",
            "qt.multimedia=false",
        ]
    )
    if not getattr(sys, "frozen", False):
        os.environ.setdefault("QT_MEDIA_BACKEND", "ffmpeg")
    app = QApplication(sys.argv)
    qt_locale_file = localization_service.get_qt_locale_name(language_code)
    if qt_locale_file:
        path = QLibraryInfo.path(QLibraryInfo.LibraryPath.TranslationsPath)
        if _translator.load(qt_locale_file, path):
            app.installTranslator(_translator)
    app.setApplicationName(APP_DISPLAY_NAME)
    # Wayland finds the window icon through the desktop entry with this name.
    app.setDesktopFileName(URL_PROTOCOL_DESKTOP_FILENAME.removesuffix(".desktop"))
    app.setApplicationVersion(APP_VERSION)
    app.setOrganizationName(APP_ORGANIZATION_NAME)
    from PyQt6.QtGui import QIcon

    app.setWindowIcon(QIcon(resource_path("assets/icons/icon.ico")))
    return app


def cleanup_old_temp_directories():
    import glob

    from utils.file_utils import safe_rmtree

    temp_base = tempfile.gettempdir()
    patterns = [
        *(os.path.join(temp_base, pattern) for pattern in TEMP_DIR_GLOBS),
        *(os.path.join(temp_base, pattern) for pattern in LEGACY_TEMP_DIR_GLOBS),
    ]
    cleaned_count = 0
    for pattern in patterns:
        try:
            for temp_dir in glob.glob(pattern):
                if os.path.isdir(temp_dir):
                    try:
                        mtime = os.path.getmtime(temp_dir)
                        if time.time() - mtime > 3600 and safe_rmtree(temp_dir):
                            cleaned_count += 1
                            logger.debug(f"Cleaned up old temp directory: {temp_dir}")
                    except OSError as e:
                        logger.debug(
                            f"Failed to check/remove temp directory {temp_dir}: {e}"
                        )
        except Exception as e:
            logger.debug(f"Failed to cleanup temp directories matching {pattern}: {e}")
    if cleaned_count > 0:
        logger.info(
            f"Cleaned up {cleaned_count} old temporary directory(ies) from previous sessions"
        )


def _remove_legacy_lock_dir(legacy_dir: str, current_dir: str) -> None:
    """Drop the lock file older versions left in a separate app-data folder."""
    if not legacy_dir or os.path.normcase(legacy_dir) == os.path.normcase(current_dir):
        return
    for name in ("g3m.instance.lock", "g3m.instance.lock.lock"):
        with contextlib.suppress(OSError):
            os.remove(os.path.join(legacy_dir, name))
    with contextlib.suppress(OSError):
        os.rmdir(legacy_dir)


def run_app(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    user_root = ""
    if platform.system() == "Linux":
        os.environ.setdefault("NO_AT_BRIDGE", "1")
    try:
        app = setup_app()
    except Exception as e:
        logger.exception("STARTUP ERROR: failed to create QApplication: %s", e)
        traceback.print_exc(file=sys.stderr)
        return 1
    try:
        user_root = resolve_user_data_root_with_migration()
    except Exception as e:
        traceback.print_exc(file=sys.stderr)
        return _fail_startup(f"Failed to initialize: {e}\n\n{traceback.format_exc()}")
    parser = argparse.ArgumentParser(description=APP_DISPLAY_NAME)
    parser.add_argument(
        "--force-start",
        action="store_true",
        help="Force start even if another instance is detected",
    )
    args, _ = parser.parse_known_args(argv)
    url_arg = next((arg for arg in argv if arg.startswith(URL_PROTOCOL_PREFIXES)), None)
    socket = QLocalSocket()
    socket.connectToServer(SINGLE_INSTANCE_KEY)
    if socket.waitForConnected(500):
        payload = url_arg or SINGLE_INSTANCE_ACTIVATE
        if not _forward_to_running_instance(socket, payload):
            return _fail_startup("Another G3M window is open but did not answer.")
        socket.disconnectFromServer()
        return 0
    legacy_lock_dir = QStandardPaths.writableLocation(
        QStandardPaths.StandardLocation.AppLocalDataLocation
    )
    lock_dir = user_root or legacy_lock_dir
    try:
        os.makedirs(lock_dir, exist_ok=True)
    except OSError as error:
        return _fail_startup(f"Could not prepare the single-instance lock: {error}")
    instance_lock = QLockFile(os.path.join(lock_dir, "g3m.instance.lock"))
    instance_lock.setStaleLockTime(0)
    if not instance_lock.tryLock(0):
        lock_error = instance_lock.error()
        if lock_error != QLockFile.LockError.LockFailedError:
            return _fail_startup(f"Could not acquire the single-instance lock: {lock_error}")
        deadline = time.monotonic() + 30
        while time.monotonic() < deadline:
            socket = QLocalSocket()
            socket.connectToServer(SINGLE_INSTANCE_KEY)
            if socket.waitForConnected(250):
                payload = url_arg or SINGLE_INSTANCE_ACTIVATE
                if not _forward_to_running_instance(socket, payload):
                    socket.disconnectFromServer()
                    time.sleep(0.1)
                    continue
                socket.disconnectFromServer()
                return 0
            if instance_lock.tryLock(0):
                break
            time.sleep(0.1)
        else:
            return _fail_startup("Another G3M instance holds the startup lock.")
    cast(Any, app)._g3m_instance_lock = instance_lock
    # A one-click install starts a second process. Only the lock owner may rotate the log.
    try:
        log_path = configure_logging(APP_DISPLAY_NAME, user_root)
        install_process_exit_logging(APP_DISPLAY_NAME)
        install_crash_diagnostics(APP_DISPLAY_NAME, log_path)
        install_excepthook()
        cleanup_old_temp_directories()
    except Exception as e:
        traceback.print_exc(file=sys.stderr)
        return _fail_startup(f"Failed to initialize: {e}\n\n{traceback.format_exc()}")
    _remove_legacy_lock_dir(legacy_lock_dir, lock_dir)
    QLocalServer.removeServer(SINGLE_INSTANCE_KEY)
    initial_external_game_process = (
        None if args.force_start else check_game_processes()
    )
    if initial_external_game_process:
        logger.info(
            "Detected running game process at startup: %s",
            initial_external_game_process,
        )
    try:
        register_url_protocol()
    except Exception as e:
        logger.warning(
            f"Failed to register URL protocol during startup: {e}", exc_info=True
        )
    from app.window import AppWindow

    coordinator = BootstrapCoordinator(
        app=app,
        user_root=user_root,
        initial_url=url_arg,
        initial_external_game_process=initial_external_game_process,
        window_factory=AppWindow,
        server_factory=SingleInstanceServer,
    )
    cast(Any, app)._bootstrap_coordinator = coordinator
    coordinator.launch()
    try:
        return app.exec()
    except Exception as e:
        error_msg = tr("errors.unexpected_startup_error", details=str(e))
        logger.exception(f"STARTUP ERROR: {error_msg}")
        _safe_critical(tr("errors.startup_error_title"), error_msg)
        return 1


def _forward_to_running_instance(socket: QLocalSocket, payload: str) -> bool:
    data = payload.encode("utf-8")
    if socket.writeData(data) != len(data):
        logger.warning("Could not forward activation to the running G3M instance")
        return False
    if not socket.waitForBytesWritten(1000):
        logger.warning("Timed out forwarding activation to the running G3M instance")
        return False
    return True
