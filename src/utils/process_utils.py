"""Helpers for launching external processes safely from packaged builds."""

import errno
import logging
import os
import re
import shutil
import sys
from collections.abc import Iterable, Mapping

from services.localization_service import tr

logger = logging.getLogger(__name__)


def bounded_output_preview(value: object, limit: int = 4000) -> str:
    """Return a marked prefix/suffix preview suitable for persistent UI logs."""
    text = str(value or "")
    if len(text) <= limit:
        return text
    limit = max(0, limit)
    if not limit:
        return ""
    omitted = len(text)
    while True:
        marker = f"... [{omitted} characters omitted] ..."
        if len(marker) >= limit:
            return marker[:limit]
        retained = limit - len(marker)
        new_omitted = len(text) - retained
        if new_omitted == omitted:
            break
        omitted = new_omitted
    prefix_length = retained * 2 // 3
    suffix_length = retained - prefix_length
    return text[:prefix_length] + marker + (text[-suffix_length:] if suffix_length else "")


DIALOG_MAX_LINES = 15
DIALOG_MAX_CHARS = 1500
# the patching warning scrolls inside a fixed-height dialog, so it can list more than a plain box
SCROLL_DIALOG_MAX_LINES = 100
SCROLL_DIALOG_MAX_CHARS = 12_000
LIST_MAX_ITEMS = 10


def limit_dialog_text(
    text: str, max_lines: int = DIALOG_MAX_LINES, max_chars: int = DIALOG_MAX_CHARS
) -> str:
    """Cut text shown in a dialog to the given size; the full text goes to the log.

    The result never exceeds the limits, so limiting it again changes nothing.
    """
    lines = text.splitlines()
    if len(lines) <= max_lines and len(text) <= max_chars:
        return text
    logger.info("Dialog text shortened, full text:\n%s", bounded_output_preview(text, 100_000))
    budget = max_chars - 100  # room for the closing line
    shown: list[str] = []
    used = 0
    for line in lines[: max_lines - 1]:
        if used + len(line) + 1 > budget:
            break
        shown.append(line)
        used += len(line) + 1
    if shown and len(lines) >= max_lines:
        marker = tr("ui.more_in_log", count=len(lines) - len(shown))
        return "\n".join([*shown, marker])

    marker = tr("ui.details_in_log")
    # Keep the start of a long diagnostic even when it follows a short heading.
    prefix = (lines[0] if len(lines) >= max_lines else text)[: max_chars - len(marker) - 2]
    if not text[len(prefix) : len(prefix) + 1].isspace():
        boundary = max(prefix.rfind(" "), prefix.rfind("\n"))
        if boundary > 0 and len(prefix) - boundary <= 80:
            prefix = prefix[:boundary]
    return f"{prefix.rstrip()}…\n{marker}"


def join_limited(items: Iterable[str], separator: str = ", ", max_items: int = LIST_MAX_ITEMS) -> str:
    """Join names for a message, keeping the first few and pointing to the log for the rest."""
    names = [str(item) for item in items]
    if len(names) <= max_items:
        return separator.join(names)
    logger.info("List shortened, full list: %s", separator.join(names))
    return separator.join([*names[:max_items], tr("ui.more_in_log", count=len(names) - max_items)])


def build_external_process_env(
    *, system: str, base_env: Mapping[str, str] | None = None
) -> dict[str, str] | None:
    """Sanitize inherited env for system processes launched from frozen Linux apps.

    PyInstaller adjusts ``LD_LIBRARY_PATH`` so the bundled app prefers its own shared
    libraries. External programs such as Wine should not inherit that modified search
    path, or they may load incompatible Qt/OpenGL/Vulkan libraries from the bundle.
    The same goes for every other path into the bundle, such as ``QT_PLUGIN_PATH``, and
    for the bootloader state, which breaks a G3M started later by that program.
    """

    if system != "Linux":
        return None

    env = dict(os.environ if base_env is None else base_env)
    original_ld_library_path = env.get("LD_LIBRARY_PATH_ORIG")
    if original_ld_library_path is not None:
        env["LD_LIBRARY_PATH"] = original_ld_library_path
    else:
        env.pop("LD_LIBRARY_PATH", None)
    bundle_root = getattr(sys, "_MEIPASS", None)
    if bundle_root:
        for name, value in list(env.items()):
            if name.startswith("_PYI_"):
                del env[name]
            elif bundle_root in value:
                kept = [entry for entry in value.split(os.pathsep) if bundle_root not in entry]
                if kept:
                    env[name] = os.pathsep.join(kept)
                else:
                    del env[name]
    return env


def resolve_wine_command(local_config: Mapping[str, str] | None = None) -> str:
    """Resolve the Wine executable name/path for Linux launches."""

    config = local_config or {}
    custom_wine_path = str(config.get("custom_wine_path", "") or "").strip()
    if custom_wine_path:
        return custom_wine_path
    if shutil.which("wine"):
        return "wine"
    if shutil.which("wine64"):
        return "wine64"
    return "wine"


def resolve_portproton_command(local_config: Mapping[str, str] | None = None) -> str:
    """Resolve the PortProton executable name/path for Linux launches."""

    config = local_config or {}
    candidate = str(
        config.get("custom_portproton_path") or config.get("portproton_path") or ""
    ).strip()
    return candidate or "portproton"


def is_path_like_command(command_name: str) -> bool:
    return bool(command_name) and (
        os.path.isabs(command_name) or "/" in command_name or "\\" in command_name
    )


def format_external_process_error(
    process_error: Exception,
    *,
    command: list[str] | None = None,
    target_path: str = "",
) -> str:
    command = command or []
    command_name = str(command[0]) if command else ""
    base_name = os.path.basename(command_name).lower()
    error_path = str(getattr(process_error, "filename", "") or "")
    error_errno = getattr(process_error, "errno", None)
    error_text = str(process_error).lower()

    if isinstance(process_error, IsADirectoryError) or error_errno == errno.EISDIR:
        return tr(
            "errors.launch_target_is_directory",
            path=error_path or target_path or command_name,
        )

    if isinstance(process_error, FileNotFoundError) or error_errno == errno.ENOENT:
        if "g3mtool" in base_name:
            if is_path_like_command(command_name):
                return tr("errors.custom_g3mtool_not_found", path=command_name)
            return tr("errors.g3mtool_command_not_found")
        if "portproton" in base_name:
            if is_path_like_command(command_name):
                return tr("errors.custom_portproton_not_found", path=command_name)
            return tr("errors.portproton_not_found")
        if base_name.startswith("wine"):
            if is_path_like_command(command_name):
                return tr("errors.custom_wine_not_found", path=command_name)
            return tr("errors.wine_not_found")
        if error_path and target_path and os.path.abspath(error_path) == os.path.abspath(target_path):
            return tr("errors.launch_target_missing", path=target_path)
        if error_path and command_name and error_path == command_name:
            if is_path_like_command(command_name):
                return tr("errors.launch_command_missing_path", path=command_name)
            return tr("errors.launch_command_not_found", command=command_name)
        if command_name:
            if is_path_like_command(command_name):
                return tr("errors.launch_command_missing_path", path=command_name)
            return tr("errors.launch_command_not_found", command=command_name)
        return tr("errors.launch_target_missing", path=target_path)

    if isinstance(process_error, PermissionError) or error_errno in (
        errno.EACCES,
        errno.EPERM,
    ):
        if "g3mtool" in base_name:
            return tr(
                "errors.g3mtool_permission_denied",
                path=error_path or command_name or target_path,
            )
        return tr(
            "errors.launch_permission_denied",
            path=error_path or target_path or command_name,
        )

    invalid_exe_keywords = [
        "not a valid",
        "invalid",
        "cannot execute",
        "exec format error",
        "bad executable",
        "invalid executable",
    ]
    if error_errno == errno.ENOEXEC or any(
        keyword in error_text for keyword in invalid_exe_keywords
    ):
        if "g3mtool" in base_name:
            return tr(
                "errors.g3mtool_invalid_executable",
                path=command_name or error_path,
            )
        return tr(
            "errors.invalid_executable_file",
            file=os.path.basename(target_path or command_name),
        )

    return tr("errors.game_launch_error", error=str(process_error))


def format_filesystem_error(error: Exception, *, path: str = "") -> str:
    error_path = str(getattr(error, "filename", "") or path or "?")
    user_message = getattr(error, "user_message", None)
    if user_message:
        return str(user_message)
    if isinstance(error, PermissionError):
        return tr("errors.permission_denied", path=error_path)
    if isinstance(error, FileNotFoundError):
        return tr("errors.file_not_found", path=error_path)
    if getattr(error, "errno", None) == errno.ENOSPC:
        return tr("problems.tool.no_space")
    from utils.problem_text import classify_tool_output, friendly_tool_error

    if classify_tool_output(error) != "unknown":
        return friendly_tool_error(error)
    return tr("errors.file_operation_failed", error=str(error))


def format_network_error(error: Exception, *, url: str = "") -> str:
    try:
        import requests
    except Exception:
        requests = None

    error_text = str(error)
    lowered = error_text.lower()
    if requests is not None:
        if isinstance(error, requests.exceptions.Timeout):
            return tr("errors.network_timeout")
        if isinstance(error, requests.exceptions.SSLError):
            return tr("errors.network_ssl_error")
        if isinstance(error, requests.exceptions.HTTPError):
            response = getattr(error, "response", None)
            status_code = int(getattr(response, "status_code", 0) or 0)
            if status_code == 403:
                return tr("errors.network_http_403")
            if status_code == 404:
                return tr("errors.network_http_404")
            if status_code == 429:
                return tr("errors.network_http_429")
            if 500 <= status_code <= 599:
                return tr("errors.network_http_5xx", status_code=status_code)
            if status_code:
                return tr("errors.network_http_error", status_code=status_code)
        if isinstance(error, requests.exceptions.ConnectionError):
            if (
                "name resolution" in lowered
                or "nameresolutionerror" in lowered
                or "getaddrinfo" in lowered
            ):
                return tr("errors.network_dns_error")
            if "connection refused" in lowered:
                return tr("errors.network_connection_refused")
            return tr("errors.network_connection_error")
        if isinstance(error, requests.exceptions.RequestException):
            return tr("errors.network_request_failed", error=error_text)

    if isinstance(error, OSError) and "connection dropped during download" in lowered:
        return tr("errors.network_connection_interrupted")
    return tr("errors.network_request_failed", error=error_text or url or "unknown error")


def format_plugin_error(
    error: Exception | str,
    *,
    plugin_id: str = "",
    details: str = "",
) -> str:
    error_code = str(error or "").strip()
    plugin_label = plugin_id or "plugin"
    plugin_path = details or plugin_label
    error_map = {
        "plugin_not_available": tr("plugins.error_not_available", plugin=plugin_label),
        "missing_manifest": tr("plugins.error_missing_manifest", plugin=plugin_label),
        "invalid_config_version": tr("plugins.error_invalid_manifest", plugin=plugin_label),
        "invalid_id": tr("plugins.error_invalid_manifest", plugin=plugin_label),
        "invalid_version": tr("plugins.error_invalid_manifest", plugin=plugin_label),
        "invalid_api_version": tr("plugins.error_invalid_manifest", plugin=plugin_label),
        "invalid_tags": tr("plugins.error_invalid_manifest", plugin=plugin_label),
        "invalid_hooks": tr("plugins.error_invalid_manifest", plugin=plugin_label),
        "invalid_relations": tr("plugins.error_invalid_manifest", plugin=plugin_label),
        "missing_id": tr("plugins.error_invalid_manifest", plugin=plugin_label),
        "missing_name": tr("plugins.error_invalid_manifest", plugin=plugin_label),
        "missing_description": tr("plugins.error_invalid_manifest", plugin=plugin_label),
        "missing_author": tr("plugins.error_invalid_manifest", plugin=plugin_label),
        "missing_version": tr("plugins.error_invalid_manifest", plugin=plugin_label),
        "missing_api_version": tr("plugins.error_invalid_manifest", plugin=plugin_label),
        "missing_entry": tr("plugins.error_missing_entry", path=plugin_path),
        "missing_icon": tr("plugins.error_missing_icon", path=plugin_path),
        "path_traversal": tr("plugins.error_unsafe_path", plugin=plugin_label),
        "invalid_entry_spec": tr("plugins.error_invalid_entry", plugin=plugin_label),
        "missing_factory": tr("plugins.error_missing_factory", plugin=plugin_label),
        "archive_too_many_files": tr("plugins.error_archive_invalid", plugin=plugin_label),
        "archive_too_large": tr("plugins.error_archive_invalid", plugin=plugin_label),
        "plugin_not_found": tr("plugins.error_not_found", plugin=plugin_label),
        "plugin_incompatible": tr("plugins.error_incompatible_api", plugin=plugin_label),
        "missing_dependencies": tr("plugins.error_missing_dependencies", plugin=plugin_label),
        "conflicts_present": tr("plugins.error_conflicts_present", plugin=plugin_label),
    }
    if error_code in error_map:
        return error_map[error_code]
    if isinstance(error, ModuleNotFoundError):
        return tr(
            "plugins.error_missing_module",
            plugin=plugin_label,
            module=error.name or error_code,
        )
    if isinstance(error, FileNotFoundError):
        return tr("plugins.error_file_not_found", path=getattr(error, "filename", "") or plugin_path)
    if isinstance(error, PermissionError):
        return tr("plugins.error_permission_denied", path=getattr(error, "filename", "") or plugin_path)
    return tr("plugins.error_runtime_failed", plugin=plugin_label, error=error_code or details or "unknown error")


def _join_posix_parts(parts: list[str], leading_slash: bool) -> str:
    joined = "/".join(parts)
    return ("/" + joined) if leading_slash else joined


def extract_wine_prefix_info(game_data_path: str) -> tuple[str | None, str | None, str | None]:
    """Return ``(wineprefix, compat_data_path, steam_root)`` inferred from ``game_data_path``."""
    raw = str(game_data_path or "").strip()
    if not raw:
        return None, None, None
    normalized = raw.replace("\\", "/").rstrip("/")
    leading_slash = normalized.startswith("/")
    parts = [p for p in normalized.split("/") if p]
    if not parts:
        return None, None, None

    wineprefix: str | None = None
    for i, part in enumerate(parts):
        if part.lower() == "drive_c" and i > 0:
            wineprefix = _join_posix_parts(parts[:i], leading_slash)
            break
    if wineprefix is None:
        if parts[-1].lower() == "pfx" or os.path.isdir(os.path.join(raw, "drive_c")):
            wineprefix = _join_posix_parts(parts, leading_slash)
        elif os.path.isdir(os.path.join(raw, "pfx", "drive_c")) or (
            len(parts) >= 2 and parts[-2].lower() == "compatdata"
        ):
            wineprefix = _join_posix_parts([*parts, "pfx"], leading_slash)

    if wineprefix is None:
        return None, None, None

    wp_leading = wineprefix.startswith("/")
    wp_parts = [p for p in wineprefix.split("/") if p]
    compat_data_path: str | None = None
    steam_root: str | None = None
    if len(wp_parts) >= 3 and wp_parts[-1].lower() == "pfx" and wp_parts[-3].lower() == "compatdata":
        compat_data_path = _join_posix_parts(wp_parts[:-1], wp_leading)
        if len(wp_parts) >= 5 and wp_parts[-4].lower() == "steamapps":
            steam_root = _join_posix_parts(wp_parts[:-4], wp_leading)
    return wineprefix, compat_data_path, steam_root


def _steam_library_roots(root: str) -> list[str]:
    vdf = os.path.join(root, "steamapps", "libraryfolders.vdf")
    if not os.path.isfile(vdf):
        return []
    try:
        with open(vdf, encoding="utf-8", errors="replace") as handle:
            text = handle.read()
    except OSError:
        return []
    return [m.group(1).replace("\\\\", "/") for m in re.finditer(r'"path"\s+"([^"]+)"', text)]


def _proton_rank(name: str) -> tuple[int, tuple[int, ...], str]:
    lowered = name.lower()
    if "experimental" in lowered:
        return (2, (), lowered)
    nums = tuple(int(n) for n in re.findall(r"\d+", name))
    return (1 if nums else 0, nums, lowered)


def find_proton_executable(
    steam_root: str | None = None,
    *,
    home_dir: str | None = None,
    extra_roots: Iterable[str] = (),
) -> str | None:
    """Find the best available Steam Proton ``proton`` binary on Linux."""
    home = home_dir or os.path.expanduser("~")
    seed_roots = [
        steam_root or "",
        os.environ.get("STEAM_COMPAT_CLIENT_INSTALL_PATH", ""),
        os.path.join(home, ".local", "share", "Steam"),
        os.path.join(home, ".steam", "steam"),
        os.path.join(home, ".steam", "root"),
        os.path.join(home, ".var", "app", "com.valvesoftware.Steam", ".local", "share", "Steam"),
        *extra_roots,
    ]
    roots: list[str] = []
    seen: set[str] = set()
    for candidate in seed_roots:
        c = candidate.strip()
        if not c or c in seen or not os.path.isdir(c):
            continue
        seen.add(c)
        roots.append(c)
        for lib in _steam_library_roots(c):
            if lib not in seen and os.path.isdir(lib):
                seen.add(lib)
                roots.append(lib)

    best: tuple[tuple[int, tuple[int, ...], str], str] | None = None
    for root in roots:
        for parent in (
            os.path.join(root, "steamapps", "common"),
            os.path.join(root, "compatibilitytools.d"),
        ):
            if not os.path.isdir(parent):
                continue
            try:
                entries = os.listdir(parent)
            except OSError:
                continue
            for entry in entries:
                if "proton" not in entry.lower():
                    continue
                proton_bin = os.path.join(parent, entry, "proton")
                if os.path.isfile(proton_bin):
                    rank = _proton_rank(entry)
                    if best is None or rank > best[0]:
                        best = (rank, proton_bin)
    return best[1] if best else None


def _with_wineprefix(
    env: dict[str, str] | None,
    base_env: Mapping[str, str] | None,
    wineprefix: str | None,
) -> dict[str, str] | None:
    """Ensure WINEPREFIX is populated when a prefix path is detected."""
    if not wineprefix:
        return env
    resolved = dict(os.environ if base_env is None else base_env) if env is None else env
    if not resolved.get("WINEPREFIX"):
        resolved["WINEPREFIX"] = wineprefix
        logger.info("Using WINEPREFIX from game data path: %s", wineprefix)
    return resolved


def _find_steam_client_root(
    steam_root: str | None,
    env: Mapping[str, str],
    home_dir: str | None = None,
) -> str | None:
    """Resolve the Steam client installation root for Proton, avoiding secondary library roots."""
    home = home_dir or os.path.expanduser("~")
    candidates = [
        env.get("STEAM_COMPAT_CLIENT_INSTALL_PATH"),
        os.path.join(home, ".local", "share", "Steam"),
        os.path.join(home, ".steam", "steam"),
        os.path.join(home, ".steam", "root"),
        os.path.join(home, ".var", "app", "com.valvesoftware.Steam", ".local", "share", "Steam"),
    ]
    if steam_root and (
        os.path.isfile(os.path.join(steam_root, "steam.sh"))
        or os.path.isdir(os.path.join(steam_root, "ubuntu12_32"))
    ):
        candidates.insert(0, steam_root)
    elif steam_root:
        candidates.append(steam_root)

    for candidate in candidates:
        if candidate and os.path.isdir(candidate):
            return candidate
    return None


def resolve_windows_launch_command_and_env(
    target_path: str,
    *,
    system: str,
    local_config: Mapping[str, object] | None = None,
    game_data_path: str = "",
    base_env: Mapping[str, str] | None = None,
    proton_finder=find_proton_executable,
) -> tuple[list[str], dict[str, str] | None]:
    """Build command and environment for launching a Windows game on Windows, Linux, or macOS."""
    config_str: dict[str, str] = {str(k): str(v or "") for k, v in (local_config or {}).items()}
    env = build_external_process_env(system=system, base_env=base_env)
    if system == "Windows":
        return [target_path], env

    wineprefix, compat_data_path, steam_root = extract_wine_prefix_info(game_data_path)
    use_portproton = bool((local_config or {}).get("use_portproton", False))
    custom_wine_path = config_str.get("custom_wine_path", "").strip()

    if use_portproton:
        command = [resolve_portproton_command(config_str), "run", target_path]
        return command, _with_wineprefix(env, base_env, wineprefix)

    if system == "Linux" and not custom_wine_path and compat_data_path:
        proton_exe = proton_finder(steam_root)
        if proton_exe:
            if env is None:
                env = dict(os.environ if base_env is None else base_env)
            env["STEAM_COMPAT_DATA_PATH"] = compat_data_path
            client_root = _find_steam_client_root(steam_root, env)
            if client_root:
                env["STEAM_COMPAT_CLIENT_INSTALL_PATH"] = client_root
            logger.info("Using Steam Proton (%s) with compatdata: %s", proton_exe, compat_data_path)
            return [proton_exe, "run", target_path], env

    command = [resolve_wine_command(config_str), target_path]
    return command, _with_wineprefix(env, base_env, wineprefix)
