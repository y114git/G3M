"""Unit tests for test process utils."""

import os

import requests

from services.localization_service import tr
from utils.process_utils import (
    bounded_output_preview,
    build_external_process_env,
    extract_wine_prefix_info,
    find_proton_executable,
    format_filesystem_error,
    format_network_error,
    format_plugin_error,
    resolve_portproton_command,
    resolve_windows_launch_command_and_env,
)


def test_bounded_output_preview_keeps_prefix_suffix_and_marks_omission():
    text = "prefix-" + ("x" * 5000) + "-suffix"

    preview = bounded_output_preview(text, limit=200)

    assert len(preview) == 200
    assert preview.startswith("prefix-")
    assert preview.endswith("-suffix")
    assert "characters omitted" in preview


def test_bounded_output_preview_never_exceeds_tiny_limit():
    assert len(bounded_output_preview("x" * 100, limit=5)) == 5


def test_bounded_output_preview_marker_counts_all_unretained_characters():
    preview = bounded_output_preview("x" * 100, limit=40)
    retained = preview.count("x")
    assert f"[{100 - retained} characters omitted]" in preview


def test_build_external_process_env_restores_ld_library_path_from_orig():
    env = {
        "LD_LIBRARY_PATH": "/bundle/lib",
        "LD_LIBRARY_PATH_ORIG": "/usr/lib:/usr/local/lib",
        "PATH": "/usr/bin",
    }

    result = build_external_process_env(system="Linux", base_env=env)

    assert result is not None
    assert result["LD_LIBRARY_PATH"] == "/usr/lib:/usr/local/lib"
    assert result["LD_LIBRARY_PATH_ORIG"] == "/usr/lib:/usr/local/lib"
    assert result["PATH"] == "/usr/bin"


def test_build_external_process_env_removes_ld_library_path_when_orig_missing():
    env = {
        "LD_LIBRARY_PATH": "/bundle/lib",
        "PATH": "/usr/bin",
    }

    result = build_external_process_env(system="Linux", base_env=env)

    assert result is not None
    assert "LD_LIBRARY_PATH" not in result
    assert result["PATH"] == "/usr/bin"


def test_build_external_process_env_drops_everything_that_points_into_the_bundle(monkeypatch):
    monkeypatch.setattr("sys._MEIPASS", "/run/_MEI1", raising=False)
    env = {
        "QT_PLUGIN_PATH": "/run/_MEI1/PyQt6/Qt6/plugins",
        "XDG_DATA_DIRS": os.pathsep.join(("/run/_MEI1/share", "/usr/local/share", "/usr/share")),
        "_PYI_ARCHIVE_FILE": "/opt/G3M",
        "HOME": "/home/player",
    }

    assert build_external_process_env(system="Linux", base_env=env) == {
        "XDG_DATA_DIRS": os.pathsep.join(("/usr/local/share", "/usr/share")),
        "HOME": "/home/player",
    }


def test_build_external_process_env_returns_none_outside_linux():
    env = {"LD_LIBRARY_PATH": "/bundle/lib"}

    result = build_external_process_env(system="Windows", base_env=env)

    assert result is None


def test_format_filesystem_error_reports_permission_denied():
    error = PermissionError(13, "Permission denied", "C:/mods/protected")

    assert (
        format_filesystem_error(error)
        == tr("errors.permission_denied", path="C:/mods/protected")
    )


def test_format_filesystem_error_reports_missing_file():
    error = FileNotFoundError(2, "No such file", "C:/mods/missing")

    assert (
        format_filesystem_error(error)
        == tr("errors.file_not_found", path="C:/mods/missing")
    )


def test_format_filesystem_error_falls_back_to_generic_message():
    assert format_filesystem_error(OSError("odd failure")) == tr("errors.file_operation_failed", error="odd failure")
    assert format_filesystem_error(OSError("Disk full")) == tr("problems.tool.no_space")


def test_format_network_error_reports_timeout():
    assert format_network_error(requests.exceptions.Timeout("boom")) == tr(
        "errors.network_timeout"
    )


def test_format_network_error_reports_http_404():
    response = requests.Response()
    response.status_code = 404
    error = requests.exceptions.HTTPError(response=response)

    assert format_network_error(error) == tr("errors.network_http_404")


def test_format_network_error_reports_dns_error():
    error = requests.exceptions.ConnectionError("NameResolutionError")

    assert format_network_error(error) == tr("errors.network_dns_error")


def test_format_plugin_error_reports_missing_entry():
    assert format_plugin_error(
        "missing_entry", plugin_id="sigma", details="C:/plugins/sigma/plugin.py"
    ) == tr("plugins.error_missing_entry", path="C:/plugins/sigma/plugin.py")


def test_format_plugin_error_reports_generic_runtime_failure():
    assert format_plugin_error("boom", plugin_id="sigma") == tr(
        "plugins.error_runtime_failed", plugin="sigma", error="boom"
    )


def test_format_plugin_error_reports_missing_module():
    error = ModuleNotFoundError(
        "No module named 'utils.mod.config_parser'",
        name="utils.mod.config_parser",
    )

    assert format_plugin_error(error, plugin_id="sigma") == tr(
        "plugins.error_missing_module",
        plugin="sigma",
        module="utils.mod.config_parser",
    )


def test_resolve_portproton_command_falls_back_when_configured_value_is_whitespace():
    assert (
        resolve_portproton_command(
            {
                "custom_portproton_path": "   ",
                "portproton_path": "   ",
            }
        )
        == "portproton"
    )


def test_extract_wine_prefix_info_detects_proton_compatdata_and_custom_wine_prefixes():
    proton_data = (
        "/home/alice/.local/share/Steam/steamapps/compatdata/123456"
        "/pfx/drive_c/users/steamuser/AppData/Local/Frickbears3"
    )
    assert extract_wine_prefix_info(proton_data) == (
        "/home/alice/.local/share/Steam/steamapps/compatdata/123456/pfx",
        "/home/alice/.local/share/Steam/steamapps/compatdata/123456",
        "/home/alice/.local/share/Steam",
    )

    assert extract_wine_prefix_info(
        "/mnt/games/SteamLibrary/steamapps/compatdata/999/pfx"
    ) == (
        "/mnt/games/SteamLibrary/steamapps/compatdata/999/pfx",
        "/mnt/games/SteamLibrary/steamapps/compatdata/999",
        "/mnt/games/SteamLibrary",
    )

    assert extract_wine_prefix_info(
        "/home/alice/my_wine/drive_c/users/alice/AppData/Local/Frickbears3"
    ) == ("/home/alice/my_wine", None, None)

    assert extract_wine_prefix_info("/home/alice/.local/share/Frickbears3") == (
        None,
        None,
        None,
    )


def test_find_proton_executable_prefers_experimental_and_library_protons(tmp_path):
    steam = tmp_path / "Steam"
    lib2 = tmp_path / "Lib2"
    (steam / "steamapps").mkdir(parents=True)
    (steam / "steamapps" / "libraryfolders.vdf").write_text(
        f'"libraryfolders" {{ "1" {{ "path" "{str(lib2).replace(chr(92), "/")}" }} }}',
        encoding="utf-8",
    )
    p9 = steam / "steamapps" / "common" / "Proton 9.0" / "proton"
    p9.parent.mkdir(parents=True)
    p9.write_text("#!/bin/sh\n", encoding="utf-8")

    p_exp = lib2 / "steamapps" / "common" / "Proton - Experimental" / "proton"
    p_exp.parent.mkdir(parents=True)
    p_exp.write_text("#!/bin/sh\n", encoding="utf-8")

    found = find_proton_executable(str(steam), home_dir=str(tmp_path))
    assert found is not None
    assert "Proton - Experimental" in found


def test_resolve_windows_launch_command_and_env_uses_proton_or_wineprefix(tmp_path):
    compat = "/home/alice/.local/share/Steam/steamapps/compatdata/42"
    data_dir = f"{compat}/pfx/drive_c/users/steamuser/AppData/Local/Frickbears3"
    exe = "/home/alice/Games/Frickbears3/FRICKBEARS3.exe"

    # 1. Proton compatdata + Proton binary found -> runs via Proton
    cmd, env = resolve_windows_launch_command_and_env(
        exe,
        system="Linux",
        game_data_path=data_dir,
        base_env={"PATH": "/usr/bin"},
        proton_finder=lambda _root: "/opt/proton/proton",
    )
    assert cmd == ["/opt/proton/proton", "run", exe]
    assert env is not None
    assert env["STEAM_COMPAT_DATA_PATH"] == compat
    assert "WINEPREFIX" not in env

    # 2. Proton compatdata + custom Wine configured -> runs custom Wine with WINEPREFIX
    cmd2, env2 = resolve_windows_launch_command_and_env(
        exe,
        system="Linux",
        local_config={"custom_wine_path": "/usr/bin/wine-ge"},
        game_data_path=data_dir,
        base_env={"PATH": "/usr/bin"},
        proton_finder=lambda _root: "/opt/proton/proton",
    )
    assert cmd2 == ["/usr/bin/wine-ge", exe]
    assert env2 is not None
    assert env2["WINEPREFIX"] == f"{compat}/pfx"

    # 3. Custom Wine prefix -> sets WINEPREFIX for wine
    cmd3, env3 = resolve_windows_launch_command_and_env(
        exe,
        system="Linux",
        game_data_path="/home/alice/winepfx/drive_c/users/alice/AppData/Local/Game",
        base_env={"PATH": "/usr/bin"},
        proton_finder=lambda _root: None,
    )
    assert cmd3[1] == exe
    assert env3 is not None
    assert env3["WINEPREFIX"] == "/home/alice/winepfx"

    # 4. PortProton -> sets WINEPREFIX when prefix exists
    cmd4, env4 = resolve_windows_launch_command_and_env(
        exe,
        system="Linux",
        local_config={"use_portproton": True},
        game_data_path=data_dir,
        base_env={"PATH": "/usr/bin"},
    )
    assert cmd4 == ["portproton", "run", exe]
    assert env4 is not None
    assert env4["WINEPREFIX"] == f"{compat}/pfx"

    # 5. Normal non-prefix path -> no WINEPREFIX
    cmd5, env5 = resolve_windows_launch_command_and_env(
        exe,
        system="Linux",
        game_data_path=str(tmp_path),
        base_env={"PATH": "/usr/bin"},
        proton_finder=lambda _root: None,
    )
    assert cmd5[1] == exe
    assert env5 is not None
    assert "WINEPREFIX" not in env5


def test_resolve_windows_launch_command_and_env_macos_and_windows(tmp_path):
    exe = "/Users/alice/Games/Frickbears3/FRICKBEARS3.exe"
    mac_prefix = "/Users/alice/CrossOver/Bottles/MyGame/drive_c/users/crossover/AppData/Local/Game"

    # macOS with Wine/CrossOver prefix -> sets WINEPREFIX even when base env is None
    cmd, env = resolve_windows_launch_command_and_env(
        exe,
        system="Darwin",
        game_data_path=mac_prefix,
        base_env={"PATH": "/usr/bin"},
    )
    assert cmd[1] == exe
    assert env is not None
    assert env["WINEPREFIX"] == "/Users/alice/CrossOver/Bottles/MyGame"

    # macOS without Wine prefix -> keeps env as None
    cmd_plain, env_plain = resolve_windows_launch_command_and_env(
        exe,
        system="Darwin",
        game_data_path=str(tmp_path),
        base_env={"PATH": "/usr/bin"},
    )
    assert cmd_plain[1] == exe
    assert env_plain is None

    # Windows native -> returns target executable with None env
    win_exe = r"C:\Games\Frickbears3\FRICKBEARS3.exe"
    assert resolve_windows_launch_command_and_env(
        win_exe,
        system="Windows",
        game_data_path=r"C:\Users\alice\AppData\Local\Frickbears3",
        base_env={"PATH": r"C:\Windows\System32"},
    ) == ([win_exe], None)


def test_resolve_windows_launch_command_and_env_secondary_steam_library_picks_client_root(tmp_path, monkeypatch):
    home = tmp_path / "home"
    real_steam = home / ".local" / "share" / "Steam"
    real_steam.mkdir(parents=True)
    lib2 = tmp_path / "mnt" / "games" / "SteamLibrary"
    data_dir = lib2 / "steamapps" / "compatdata" / "999" / "pfx" / "drive_c" / "Game"
    data_dir.mkdir(parents=True)
    monkeypatch.setattr("os.path.expanduser", lambda _p: str(home))

    exe = "/mnt/games/SteamLibrary/steamapps/common/Frickbears3/FRICKBEARS3.exe"
    cmd, env = resolve_windows_launch_command_and_env(
        exe,
        system="Linux",
        game_data_path=str(data_dir),
        base_env={"PATH": "/usr/bin"},
        proton_finder=lambda _root: "/opt/proton/proton",
    )
    assert cmd == ["/opt/proton/proton", "run", exe]
    assert env is not None
    assert env["STEAM_COMPAT_CLIENT_INSTALL_PATH"] == str(real_steam)
