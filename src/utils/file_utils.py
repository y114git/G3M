"""File operation utilities."""

import contextlib
import json
import logging
import os
import re
import shutil
import stat
import tempfile
import threading
import time
from collections.abc import Callable
from types import SimpleNamespace
from typing import TypeVar

from config.config import (
    DATA_FILE_EXTENSIONS,
    DELTAMOD_INFO_FILENAME,
    ICON_PNG_FILENAME,
    IS_WINDOWS_PLATFORM,
    META_JSON_FILENAME,
    META_TOML_FILENAME,
    MOD_CONFIG_FILENAME,
    MOD_VERSIONS_DIR,
)
from services.migration_service import migrate_legacy_chapter_id
from utils.network_utils import download_file, get_filename_from_url, get_session

logger = logging.getLogger(__name__)

T = TypeVar("T")


def _retry_operation[T](
    operation: Callable[[], T],
    max_retries: int = 5,
    delay: float = 0.1,
    op_name: str = "operation",
    path: str = "",
) -> T:
    """Retry a file operation with exponential backoff."""
    last_error = None
    for attempt in range(max_retries):
        try:
            return operation()
        except (OSError, PermissionError, shutil.Error) as e:
            last_error = e
            if attempt < max_retries - 1:
                logger.debug(
                    f"{op_name}: Attempt {attempt + 1}/{max_retries} failed for {path}: {e}, retrying..."
                )
                time.sleep(delay * (attempt + 1))
            else:
                logger.warning(
                    f"{op_name}: Failed for {path} after {max_retries} attempts: {e}"
                )
    raise last_error if last_error else RuntimeError(f"{op_name} failed")


def _fix_windows_permissions(path: str) -> None:
    if IS_WINDOWS_PLATFORM:
        with contextlib.suppress(OSError):
            os.chmod(path, stat.S_IWRITE | stat.S_IREAD)


def download_file_with_progress(
    url: str,
    target_path: str,
    progress_callback=None,
    session=None,
    cancel_check=None,
    on_response=None,
    downloaded_ref=None,
) -> bool:
    session = session or get_session()
    downloaded_ref = downloaded_ref or [0]
    try:
        download_file(
            session,
            url,
            target_path,
            progress_callback=progress_callback,
            downloaded_ref=downloaded_ref,
            cancel_check=cancel_check,
            on_response=on_response,
        )
        if progress_callback:
            progress_callback(100)
        return True
    except RuntimeError as e:
        if str(e) == "download_cancelled":
            logger.debug("download_file_with_progress: Download cancelled")
            return False
        logger.error(
            f"download_file_with_progress: Download failed: {e}", exc_info=True
        )
        return False
    except Exception as e:
        logger.error(
            f"download_file_with_progress: Download failed: {e}", exc_info=True
        )
        return False


def download_and_extract_archive(
    url: str,
    target_dir: str,
    progress_callback=None,
    total_size: int = 0,
    downloaded_ref: list[int] | None = None,
    session=None,
    is_game_installation=False,
    cancel_check=None,
    on_response=None,
):
    from utils.archive_utils import extract_archive

    downloaded_ref, session = downloaded_ref or [0], session or get_session()
    os.makedirs(target_dir, exist_ok=True)
    fname = get_filename_from_url(session, url)
    with managed_temporary_directory(prefix="g3m-dl-") as tmp:
        tmp_path = os.path.join(tmp, fname)
        download_file(
            session,
            url,
            tmp_path,
            progress_callback,
            total_size,
            downloaded_ref,
            cancel_check=cancel_check,
            on_response=on_response,
        )
        if not (cancel_check and cancel_check()):
            extract_archive(
                tmp_path,
                target_dir,
                fname=fname,
                is_game_installation=is_game_installation,
            )


def normalize_mod_package(
    mod_root: str,
    *,
    check_executables: bool = True,
    require_mod_config: bool = False,
    require_manifest: bool = False,
) -> dict[str, str | None]:
    if not os.path.isdir(mod_root):
        raise ValueError("mod_root_not_directory")
    flatten_single_child_directories(mod_root)
    meta_path, mod_config_path, icon_path = (
        find_deltamod_info_file(mod_root),
        _find_file_recursive(mod_root, MOD_CONFIG_FILENAME),
        _find_file_recursive(mod_root, ICON_PNG_FILENAME),
    )
    if require_manifest and not meta_path:
        raise FileNotFoundError("manifest_missing")
    if require_mod_config and not mod_config_path:
        raise FileNotFoundError("mod_config_missing")
    if check_executables:
        _ensure_no_prohibited_files(mod_root)
    return {
        "meta_path": meta_path,
        "mod_config_path": mod_config_path,
        "icon_path": icon_path,
    }


def flatten_single_child_directories(root: str):
    while True:
        try:
            entries = [
                e
                for e in os.listdir(root)
                if e not in (".", "..") and not e.startswith("__MACOSX")
            ]
        except OSError:
            return
        files, dirs = (
            [e for e in entries if os.path.isfile(os.path.join(root, e))],
            [e for e in entries if os.path.isdir(os.path.join(root, e))],
        )
        if files or len(dirs) != 1:
            return
        child = os.path.join(root, dirs[0])
        if os.path.islink(child) or os.path.isjunction(child):
            return
        staging = tempfile.mkdtemp(prefix=".g3m-flatten-", dir=root)
        detached = os.path.join(staging, "content")
        try:
            os.replace(child, detached)
            for item in os.listdir(detached):
                src, dst = os.path.join(detached, item), os.path.join(root, item)
                if os.path.lexists(dst):
                    raise FileExistsError(dst)
                shutil.move(src, dst)
            os.rmdir(detached)
            os.rmdir(staging)
        except OSError:
            logger.warning("Cannot flatten package; remaining contents retained at %s", staging)
            raise


def _find_file_recursive(root: str, filename: str) -> str | None:
    fn_lower = filename.lower()
    for r, _, files in os.walk(root):
        for f in files:
            if f.lower() == fn_lower:
                return os.path.join(r, f)
    return None


def _ensure_no_prohibited_files(root: str):
    prohibited = {".exe", ".js", ".ts", ".bat", ".cmd"}
    for r, _, files in os.walk(root):
        for f in files:
            if os.path.splitext(f)[1].lower() in prohibited:
                raise ValueError(f"prohibited_file:{os.path.join(r, f)}")


def sanitize_filename(name: str) -> str:
    return re.sub(r'[\\/*?:"<>|]', "", name).strip()


def _cleanup_tmp(path: str) -> None:
    try:
        if os.path.exists(path):
            os.remove(path)
    except OSError as error:
        logger.debug("Best-effort operation failed: %s", error, exc_info=True)


def save_json(
    path: str, data: dict, indent: int = 2, max_retries: int = 5, delay: float = 0.1
) -> None:
    """Save JSON data to file with retry logic."""
    dir_path = os.path.dirname(path)
    if dir_path:
        os.makedirs(dir_path, exist_ok=True)
    to_save = data.copy() if isinstance(data, dict) else data
    tmp = os.path.join(
        dir_path or ".",
        f"{os.path.basename(path)}.{os.getpid()}.{threading.get_ident()}.tmp",
    )
    for attempt in range(max_retries):
        try:
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(to_save, f, indent=indent, ensure_ascii=False)
            if os.path.exists(path):
                _fix_windows_permissions(path)
            os.replace(tmp, path)
            return
        except (PermissionError, OSError) as e:
            if attempt < max_retries - 1:
                logger.debug(
                    f"save_json: Attempt {attempt + 1}/{max_retries} failed for {path}: {e}, retrying..."
                )
                time.sleep(delay * (attempt + 1))
                _cleanup_tmp(tmp)
            else:
                _cleanup_tmp(tmp)
                raise
        except (TypeError, ValueError) as e:
            _cleanup_tmp(tmp)
            raise ValueError(f"Data is not JSON-serializable: {e}") from e


def load_json(path: str) -> dict:
    """Load JSON file."""
    try:
        if not os.path.exists(path):
            return {}
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        return data
    except (FileNotFoundError, json.JSONDecodeError, PermissionError, OSError) as e:
        if isinstance(e, json.JSONDecodeError):
            bak = f"{path}.invalid.bak"
            with contextlib.suppress(OSError):
                os.replace(path, bak)
            logger.warning(f"Corrupted JSON, backed up to {bak}")
        elif not isinstance(e, FileNotFoundError):
            logger.warning(f"Error loading JSON {path}: {e}")
        return {}
    except Exception as e:
        logger.error(f"Error loading JSON {path}: {e}", exc_info=True)
        return {}


def remove_archive_extension(filename: str) -> str:
    fl = filename.lower()
    return (
        filename[:-7]
        if fl.endswith(".tar.gz")
        else (
            filename[:-9] if fl.endswith(".tar.lzma") else os.path.splitext(filename)[0]
        )
    )


def get_chapter_folder_name(chapter_id, game=None) -> str:
    cid = str(chapter_id)
    from models.game_modes import get_game

    game_def = get_game(game) if game else None
    if game_def:
        return game_def.get_folder_name(cid)
    if "_" in cid:
        prefix = cid.rsplit("_", 1)[0]
        game_def = get_game(prefix)
        if game_def:
            return game_def.get_folder_name(cid)
        return f"chapter_{cid.rsplit('_', 1)[1]}"
    game_def = get_game(cid)
    if game_def:
        return game_def.get_folder_name(cid)
    return cid


def normalize_chapter_id(chapter_id, game: str | None = None) -> str:
    """Normalize chapter/file keys to the config-facing tab_id/game_id form."""
    cid = str(chapter_id)
    from models.game_modes import get_game

    game_def = get_game(game) if game else None
    if game_def and (tab := game_def.get_tab(cid)):
        return tab.tab_id
    for lookup in (cid, cid.rsplit("_", 1)[0] if "_" in cid else None):
        if lookup:
            lookup_game = get_game(lookup)
            if lookup_game and (tab := lookup_game.get_tab(cid)):
                return tab.tab_id
    migrated = migrate_legacy_chapter_id(cid)
    if game_def and (tab := game_def.get_tab(migrated)):
        return tab.tab_id
    return migrated


def get_unique_mod_dir(mods_dir, mod_name):
    sanitized = sanitize_filename(mod_name)
    if not os.path.exists(os.path.join(mods_dir, sanitized)):
        return sanitized
    counter = 1
    while os.path.exists(os.path.join(mods_dir, f"{sanitized}_{counter}")):
        counter += 1
    return f"{sanitized}_{counter}"


def find_mod_dir_by_id(mods_dir: str, mod_id: str) -> str | None:
    for folder_name in os.listdir(mods_dir):
        if folder_name.startswith("."):
            continue
        config_path = os.path.join(mods_dir, folder_name, MOD_CONFIG_FILENAME)
        try:
            with open(config_path, encoding="utf-8") as handle:
                data = json.load(handle)
        except (OSError, ValueError):
            continue
        if isinstance(data, dict) and data.get("id") == mod_id:
            return os.path.dirname(config_path)
    return None


def replace_mod_dir(previous: str, staged: str) -> str:
    """Swap a finished folder into the one it updates, keeping that mod's version snapshots."""
    if os.path.isdir(versions := os.path.join(previous, MOD_VERSIONS_DIR)):
        shutil.copytree(versions, os.path.join(staged, MOD_VERSIONS_DIR), dirs_exist_ok=True)
    retired = tempfile.mkdtemp(prefix=".replaced-", dir=os.path.dirname(previous))
    parked = os.path.join(retired, "previous")
    os.rename(previous, parked)
    try:
        os.rename(staged, previous)
    except OSError:
        os.rename(parked, previous)
        shutil.rmtree(retired, ignore_errors=True)
        raise
    shutil.rmtree(retired, ignore_errors=True)
    return previous


@contextlib.contextmanager
def staged_mod_dir(mods_dir: str, mod_name: str, mod_id: str):
    """Yield a folder to build a mod in; it replaces the installed mod only if the build succeeds.

    ``final`` holds the mod's folder once the block has completed.
    """
    os.makedirs(mods_dir, exist_ok=True)
    staged = SimpleNamespace(path=tempfile.mkdtemp(prefix=".staging-", dir=mods_dir), final="")
    try:
        yield staged
        if previous := find_mod_dir_by_id(mods_dir, mod_id):
            staged.final = replace_mod_dir(previous, staged.path)
        else:
            staged.final = os.path.join(mods_dir, get_unique_mod_dir(mods_dir, mod_name))
            os.rename(staged.path, staged.final)
    except BaseException:
        shutil.rmtree(staged.path, ignore_errors=True)
        raise


def ensure_writable(path: str) -> bool:
    try:
        if os.path.exists(path):
            st = os.stat(path)
            os.chmod(path, st.st_mode | stat.S_IWUSR)
        if os.path.isdir(path):
            for root, dirs, files in os.walk(path):
                for name in dirs + files:
                    p = os.path.join(root, name)
                    try:
                        st = os.stat(p)
                        os.chmod(p, st.st_mode | stat.S_IWUSR)
                    except (OSError, PermissionError):
                        continue
        return True
    except (OSError, PermissionError):
        return False


def get_file_filter(filter_type: str) -> str:
    filter_extensions = {
        "image_files": "*.jpg *.png *.bmp *.gif *.webp *.ico *.jpeg",
        "background_images": "*.jpg *.png *.bmp *.gif *.webp *.ico *.jpeg *.mp4 *.webm *.avi *.mkv *.mov *.m4v *.3gp *.mpg *.mpeg *.flv *.wmv",
        "xdelta_files": "*.xdelta *.vcdiff",
        "data_files": " ".join(f"*{ext}" for ext in DATA_FILE_EXTENSIONS),
        "archive_files": "*.zip *.rar *.7z *.tar.gz *.tar.bz2 *.tar.xz *.tar *.tgz *.tbz2 *.txz *.lzma",
        "all_files": "*",
        "extended_archives": "*.zip *.rar *.7z *.tar.gz *.tar.bz2 *.tar.xz *.tar *.tgz *.tbz2 *.txz *.lzma",
        "game_files": "*.exe",
        "text_files": "*.txt",
    }

    def tr(key):
        return key.replace("file_descriptions.", "").replace("_", " ").title()

    filter_descriptions = {
        "image_files": tr("file_descriptions.image_files"),
        "background_images": tr("file_descriptions.background_images"),
        "xdelta_files": tr("file_descriptions.xdelta_files"),
        "data_files": tr("file_descriptions.data_files"),
        "archive_files": tr("file_descriptions.archives"),
        "extended_archives": tr("file_descriptions.archives"),
        "game_files": tr("file_descriptions.game_files"),
        "text_files": tr("file_descriptions.text_files"),
        "all_files": tr("file_descriptions.all_files"),
    }
    extensions = filter_extensions.get(filter_type, "*")
    description = filter_descriptions.get(filter_type, filter_type)
    all_files_desc = filter_descriptions.get("all_files", "All files")
    return f"{description} ({extensions});;{all_files_desc} (*)"


def find_deltamod_info_file(directory: str) -> str | None:
    for name in (META_TOML_FILENAME, META_JSON_FILENAME, DELTAMOD_INFO_FILENAME):
        path = os.path.join(directory, name)
        if os.path.exists(path):
            return path
    return None


def has_deltamod_info_file(file_list: list[str] | set[str]) -> bool:
    return any(check_filename_is_deltamod_info(name) for name in file_list)


def check_filename_is_deltamod_info(filename: str) -> bool:
    return filename.lower() in {
        META_TOML_FILENAME.lower(),
        META_JSON_FILENAME.lower(),
        DELTAMOD_INFO_FILENAME.lower(),
    }


def _ensure_dst_dir(dst: str, op_name: str) -> bool:
    dst_dir = os.path.dirname(dst)
    if dst_dir and not os.path.exists(dst_dir):
        try:
            os.makedirs(dst_dir, exist_ok=True)
        except OSError as e:
            logger.warning(f"{op_name}: Failed to create dest dir {dst_dir}: {e}")
            return False
    return True


def safe_remove(path: str, max_retries: int = 5, delay: float = 0.1) -> bool:
    if not os.path.exists(path):
        return True

    def do_remove():
        _fix_windows_permissions(path)
        os.remove(path)

    try:
        _retry_operation(do_remove, max_retries, delay, "safe_remove", path)
        return True
    except Exception:
        return False


def safe_move(src: str, dst: str, max_retries: int = 5, delay: float = 0.1) -> bool:
    if not os.path.exists(src):
        return False
    if not _ensure_dst_dir(dst, "safe_move"):
        return False

    def do_move():
        if os.path.isfile(src):
            _fix_windows_permissions(src)
        shutil.move(src, dst)

    try:
        _retry_operation(do_move, max_retries, delay, "safe_move", f"{src} -> {dst}")
        return True
    except Exception:
        return False


def _rmtree_error_handler(func, path, _):
    if IS_WINDOWS_PLATFORM:
        try:
            os.chmod(path, stat.S_IWRITE | stat.S_IREAD | stat.S_IEXEC)
            func(path)
        except OSError as error:
            logger.debug("Best-effort operation failed: %s", error, exc_info=True)


class _DirectoryStillExistsError(PermissionError):
    """Raised when rmtree returns without actually removing the directory."""


def _verified_rmtree(path: str, rmtree_kwargs: dict) -> None:
    shutil.rmtree(path, **rmtree_kwargs)
    if os.path.exists(path):
        raise _DirectoryStillExistsError(f"Directory still exists after rmtree: {path}")


def safe_rmtree(path: str, max_retries: int = 3, delay: float = 0.5) -> bool:
    if not os.path.exists(path):
        return True
    if not os.path.isdir(path):
        return safe_remove(path, max_retries, delay)
    import sys

    rmtree_kwargs = (
        {"onexc": _rmtree_error_handler}
        if sys.version_info >= (3, 12)
        else {
            "onerror": lambda func, path, exc_info: _rmtree_error_handler(
                func, path, exc_info[1]
            )
        }
    )
    try:
        _retry_operation(
            lambda: _verified_rmtree(path, rmtree_kwargs),
            max_retries,
            delay,
            "safe_rmtree",
            path,
        )
        return True
    except Exception as exc:
        if isinstance(exc, _DirectoryStillExistsError):
            return False
        if not IS_WINDOWS_PLATFORM:
            try:
                renamed = os.path.join(
                    tempfile.gettempdir(), f"g3m_cleanup_{int(time.time())}"
                )
                if not os.path.exists(renamed):
                    os.rename(path, renamed)
                    threading.Thread(
                        target=lambda: (
                            time.sleep(5),
                            shutil.rmtree(renamed, ignore_errors=True),
                        ),
                        daemon=True,
                    ).start()
            except Exception as e:
                logger.debug(
                    f"safe_rmtree: failed to rename {path} for deferred cleanup: {e}",
                    exc_info=True,
                )
        return False


def cleanup_temporary_directory(
    path: str, max_retries: int = 5, delay: float = 0.2
) -> bool:
    if not path or not os.path.exists(path):
        return True
    if safe_rmtree(path, max_retries=max_retries, delay=delay):
        return True

    deferred_path = path
    renamed_path = os.path.join(
        tempfile.gettempdir(),
        f"g3m_cleanup_{int(time.time() * 1000)}_{os.getpid()}_{threading.get_ident()}",
    )
    try:
        if not os.path.exists(renamed_path):
            os.replace(path, renamed_path)
            deferred_path = renamed_path
    except OSError as e:
        logger.warning(
            "cleanup_temporary_directory: failed to move %s for deferred cleanup: %s",
            path,
            e,
        )

    def _deferred_cleanup() -> None:
        for attempt in range(max_retries):
            if safe_rmtree(deferred_path, max_retries=1, delay=delay):
                return
            time.sleep(delay * (attempt + 1))
        logger.warning(
            "cleanup_temporary_directory: deferred cleanup still failed for %s",
            deferred_path,
        )

    threading.Thread(target=_deferred_cleanup, daemon=True).start()
    return not os.path.exists(path)


@contextlib.contextmanager
def managed_temporary_directory(
    *, suffix: str = "", prefix: str = "", root_dir: str | None = None
):
    temp_dir = tempfile.mkdtemp(suffix=suffix, prefix=prefix, dir=root_dir)
    try:
        yield temp_dir
    finally:
        if not cleanup_temporary_directory(temp_dir):
            logger.warning(
                "managed_temporary_directory: temporary directory scheduled for deferred cleanup: %s",
                temp_dir,
            )
