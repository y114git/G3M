"""Unit tests for test update flow."""

import logging
import os
import shutil
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from itertools import pairwise
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
import requests
from PyQt6 import QtCore

from config.config import APP_VERSION
from models.exceptions import AppError
from services import updatecheck_service as updates
from utils import path_utils
from utils.path_utils import version_sort_key


def test_get_update_info_returns_platform_specific_payload(app_state, monkeypatch):
    """Checks that getting update info returns platform specific payload."""
    from services.updatecheck_service import UpdateChecker

    app_state.global_settings = {
        "launcher_files": {
            "version": "9.9.9",
            "urls": {"linux-x86_64": RELEASE},
            "message": "Update",
        }
    }
    checker = UpdateChecker(app_state=app_state, feedback_service=Mock())
    monkeypatch.setattr("services.updatecheck_service.ARCH", "x86_64")

    update_info = checker.get_update_info(system="Linux", beta_enabled=False)

    assert update_info == {
        "version": "9.9.9",
        "url": RELEASE,
        "message": "Update",
        "message_ru": None,
        "message_en": None,
    }


def test_get_update_info_skips_current_version(app_state):
    """Checks that getting update info skips current version."""
    from services.updatecheck_service import UpdateChecker

    feedback_service = Mock()
    app_state.global_settings = {
        "launcher_files": {
            "version": APP_VERSION,
            "urls": {"linux-x86_64": RELEASE},
        }
    }
    checker = UpdateChecker(app_state=app_state, feedback_service=feedback_service)

    assert checker.get_update_info(system="Linux", beta_enabled=False) is None
    feedback_service.update_status.assert_called_once()


def test_get_platform_key_normalizes_windows_and_linux_arm64(app_state, monkeypatch):
    """Update URLs use the native architecture for every supported system."""
    from services.updatecheck_service import UpdateChecker

    checker = UpdateChecker(app_state=app_state, feedback_service=Mock())
    monkeypatch.setattr("services.updatecheck_service.ARCH", "AMD64")
    assert checker._get_platform_key("Windows") == "windows-x86_64"
    monkeypatch.setattr("services.updatecheck_service.ARCH", "aarch64")
    assert checker._get_platform_key("Linux") == "linux-arm64"
    monkeypatch.setattr("services.updatecheck_service.ARCH", "arm64")
    assert checker._get_platform_key("Darwin") == "macos-arm64"


def test_check_for_updates_suppresses_status_update_failure_on_error(
    app_state, monkeypatch
):
    """Checks that a broken status label does not crash failed update checks."""
    from services.updatecheck_service import UpdateChecker

    feedback_service = Mock()
    feedback_service.update_status.side_effect = RuntimeError("status failed")
    checker = UpdateChecker(app_state=app_state, feedback_service=feedback_service)
    monkeypatch.setattr(
        checker,
        "get_update_info",
        Mock(side_effect=RuntimeError("settings unavailable")),
    )

    checker.check_for_updates()

    feedback_service.update_status.assert_called_once()


def test_prompt_for_update_queues_when_game_is_running():
    """Checks that prompting for update queues when game is running."""
    from presentation.update_presenter import prompt_for_update

    app = Mock()
    app.app_state.update_in_progress = False
    app.app_state.game_is_running = True
    app.app_state.pending_dialogs = []

    prompt_for_update(app, {"version": "9.9.9"})

    assert app.app_state.pending_dialogs == [("update", {"version": "9.9.9"})]
    app.update_checker.perform_update.assert_not_called()


def test_prompt_for_update_reject_ignores_broken_status_feedback():
    """Checks that declining an update is not broken by a dead status widget."""
    from presentation.update_presenter import prompt_for_update

    app = Mock()
    app.app_state.update_in_progress = False
    app.app_state.game_is_running = False
    app.app_state.pending_announce_check = False
    app.feedback_service.ask_update.return_value = "later"
    app.feedback_service.update_status.side_effect = RuntimeError("status deleted")
    app._localized_value.return_value = "Notes"

    prompt_for_update(app, {"version": "9.9.9", "message": "Notes"})

    assert app.app_state.update_in_progress is False
    app.feedback_service.update_status.assert_called_once()
    app.update_checker.perform_update.assert_not_called()


def test_announce_poll_warning_failure_returns_false(monkeypatch, caplog):
    """Checks that poll submit failure is not hidden by a broken warning dialog."""
    from presentation.update_presenter import check_and_show_announce

    created = {}

    class _Signal:
        def connect(self, callback):
            self.callback = callback

    class _AnnounceDialog:
        def __init__(self, announce, parent, on_submit_poll) -> None:
            created["dialog"] = self
            self.announce = announce
            self.parent = parent
            self.on_submit_poll = on_submit_poll
            self.accepted_with_ok = _Signal()
            self.finished = _Signal()

        def setWindowModality(self, _modality):  # noqa: N802
            return None

        def show(self):
            return None

    monkeypatch.setitem(
        sys.modules,
        "ui.dialogs.announce_dialog",
        SimpleNamespace(AnnounceDialog=_AnnounceDialog),
    )
    app = Mock()
    app.app_state.initialization_completed = True
    app.app_state.is_shown_to_user = True
    app.app_state.global_settings = {
        "announce": {
            "version": 2,
            "messages": {"message_en": "Vote"},
        }
    }
    app.app_state.local_config = {"announce_version": 1}
    app.app_state.active_announce_dialog = None
    app.isVisible.return_value = True
    app._localized_value.return_value = "Vote"
    app.announce_service.submit_poll_vote.return_value = (False, "Nope")

    check_and_show_announce(app)

    with (
        monkeypatch.context() as m,
        caplog.at_level(logging.ERROR),
    ):
        m.setattr(
            "presentation.update_presenter.QMessageBox.warning",
            Mock(side_effect=RuntimeError("dialog deleted")),
        )
        assert created["dialog"].on_submit_poll(["a"]) is False

    assert "Update presenter: warning dialog failed" in caplog.text


def test_update_check_before_server_settings_is_repeated_when_they_arrive(app_state):
    from services.updatecheck_service import UpdateChecker

    checker = UpdateChecker(app_state=app_state, feedback_service=Mock())
    app_state.global_settings = {}

    assert checker.get_update_info(system="Linux", beta_enabled=False) is None
    assert checker.awaiting_settings

    app_state.global_settings = {"launcher_files": {"version": APP_VERSION, "urls": {}}}
    checker.get_update_info(system="Linux", beta_enabled=False)

    assert not checker.awaiting_settings


def _settings(version):
    return {"launcher_files": {"version": version, "urls": {}}}


def _app(settings, monkeypatch, *, game_running=False, initialized=True):
    from presentation import update_presenter

    monkeypatch.setattr(update_presenter, "is_game_running", lambda: game_running)
    announce = Mock()
    monkeypatch.setattr(update_presenter, "check_and_show_announce", announce)
    app = SimpleNamespace(
        app_state=SimpleNamespace(
            global_settings=settings, initialization_completed=initialized
        ),
        update_checker=Mock(),
    )
    return app, announce


@pytest.mark.parametrize(
    ("old", "new", "game_running", "initialized", "checks"),
    [
        (_settings("1.0.0"), _settings("9.9.9"), False, True, 1),
        (
            _settings("9.9.9"),
            {**_settings("9.9.9"), "announce": {"version": 2}},
            False,
            True,
            0,
        ),
        (_settings("1.0.0"), _settings("9.9.9"), True, True, 0),
        (_settings("1.0.0"), _settings("9.9.9"), False, False, 0),
    ],
)
def test_new_launcher_entry_from_a_settings_sync_triggers_an_update_check(
    monkeypatch, old, new, game_running, initialized, checks
):
    from presentation import update_presenter

    app, _ = _app(old, monkeypatch, game_running=game_running, initialized=initialized)

    update_presenter.apply_synced_global_settings(app, new)

    assert app.app_state.global_settings == new
    assert app.update_checker.check_for_updates.call_count == checks


@pytest.mark.parametrize(("game_running", "checks"), [(False, 1), (True, 0)])
def test_refresh_checks_for_an_update_once_the_server_settings_are_loaded(
    monkeypatch, game_running, checks
):
    from presentation import update_presenter

    app, announce = _app(_settings("9.9.9"), monkeypatch, game_running=game_running)

    update_presenter.on_refresh_settings_loaded(app, True)
    update_presenter.on_refresh_settings_loaded(app, False)

    assert app.update_checker.check_for_updates.call_count == checks * 2
    announce.assert_called_once_with(app, force_check=True)


RELEASE = (
    "https://github.com/y114git/G3M/releases/download/9.9.9/G3M-Linux-x86_64-9.9.9.zip"
)
ASSET = "https://release-assets.githubusercontent.com/github-production-release-asset/1037353461/abc-123"


@pytest.mark.parametrize(
    ("stable", "beta", "beta_enabled", "expected"),
    [
        ("9.9.9", "2.1.4", True, "9.9.9"),
        ("9.9.8", "9.9.9-beta.1", True, "9.9.9-beta.1"),
        ("9.9.9", "9.9.9-beta.1", True, "9.9.9"),
        ("9.9.8", "9.9.9-beta.1", False, "9.9.8"),
    ],
)
def test_beta_updates_also_offer_a_newer_stable_release(
    app_state, monkeypatch, stable, beta, beta_enabled, expected
):
    app_state.global_settings = {
        key: {"version": version, "urls": {"linux-x86_64": RELEASE.replace("9.9.9", version)}}
        for key, version in (("launcher_files", stable), ("launcher_beta_files", beta))
    }
    monkeypatch.setattr(updates, "ARCH", "x86_64")
    checker = updates.UpdateChecker(app_state=app_state, feedback_service=Mock())

    info = checker.get_update_info(system="Linux", beta_enabled=beta_enabled)
    assert info and info["version"] == expected


def test_version_order():
    assert version_sort_key("V3.4.9") == version_sort_key("3.4.9+build")
    versions = ["3.4.8", "v3.4.9-beta.2", "3.4.9-beta.10", "3.4.9", "3.4.10"]
    assert all(version_sort_key(a) < version_sort_key(b) for a, b in pairwise(versions))


@pytest.fixture
def checker(app_state):
    return updates.UpdateChecker(app_state, Mock())


@pytest.mark.parametrize(
    ("system", "platform", "arch"),
    [
        ("Windows", "Windows", "x86_64"),
        ("Linux", "Linux", "x86_64"),
        ("Linux", "Linux", "arm64"),
        ("Darwin", "macOS", "x86_64"),
        ("Darwin", "macOS", "arm64"),
    ],
)
def test_legacy_updates_require_a_matching_archive(
    checker, monkeypatch, system, platform, arch
):
    monkeypatch.setattr(updates, "ARCH", arch)
    key = f"{platform.lower()}-{arch}"
    legacy = f"{key}-legacy"
    url = RELEASE.replace("Linux-x86_64", f"{platform}-{arch}")
    archive = url.replace(".zip", "-pyqt6.7.1.zip")
    urls = {key: url, f"{key}-portable": url, legacy: archive}
    checker.app_state.global_settings = {
        "launcher_files": {"version": "9.9.9", "urls": urls}
    }
    monkeypatch.setattr(QtCore, "PYQT_VERSION_STR", "6.11.0")
    assert checker.get_update_info(system=system)["url"] == url
    monkeypatch.setattr(QtCore, "PYQT_VERSION_STR", "6.7.1")
    info = checker.get_update_info(system=system)
    assert info["url"] == archive
    urls[legacy] = url
    assert checker.get_update_info(system=system) is None
    del urls[legacy]
    assert checker.get_update_info(system=system) is None


@pytest.mark.parametrize("arch", ["x86_64", "arm64"])
def test_windows_feed_uses_matching_architecture(checker, monkeypatch, arch):
    monkeypatch.setattr(updates, "ARCH", arch)
    key = f"windows-{arch}"
    url = RELEASE.replace("Linux-x86_64", f"Windows-{arch}")
    checker.app_state.global_settings = {
        "launcher_files": {"version": "9.9.9", "urls": {key: url}}
    }
    info = checker.get_update_info(system="Windows")
    assert info["url"] == url


@pytest.mark.parametrize("arch", ["x86_64", "arm64"])
def test_portable_link_comes_before_the_link_kept_for_old_versions(checker, monkeypatch, arch):
    monkeypatch.setattr(updates, "ARCH", arch)
    url = RELEASE.replace("Linux-x86_64", f"Windows-{arch}")
    older = url.replace("9.9.9", "3.4.9")
    checker.app_state.global_settings = {
        "launcher_files": {
            "version": "9.9.9",
            "urls": {f"windows-{arch}": older, f"windows-{arch}-portable": url},
        }
    }
    assert checker.get_update_info(system="Windows")["url"] == url
    del checker.app_state.global_settings["launcher_files"]["urls"][f"windows-{arch}-portable"]
    assert checker.get_update_info(system="Windows") is None


def test_skip_and_disable_do_not_block_manual_checks(checker, monkeypatch):
    from presentation import update_presenter

    monkeypatch.setattr(update_presenter, "is_game_running", lambda: False)
    app = Mock(app_state=checker.app_state, update_checker=checker)
    app.app_state.game_is_running = app.app_state.update_in_progress = False
    app.feedback_service.ask_update.return_value = "skip"
    app._localized_value.return_value = "Notes"
    update_presenter.prompt_for_update(app, {"version": "9.9.9"})
    app.settings_service.write_local_config.assert_called_once()
    offered = Mock()
    checker.update_available.connect(offered)
    monkeypatch.setattr(
        checker, "get_update_info", Mock(return_value={"version": "v9.9.9"})
    )
    checker.check_for_updates()
    offered.assert_not_called()
    checker.get_update_info.return_value = {"version": "10.0.0"}
    checker.check_for_updates()
    offered.assert_called_once()
    app.app_state.local_config["auto_update_check"] = False
    checker.check_for_updates()
    assert checker.get_update_info.call_count == 2
    checker.get_update_info.return_value = {"version": "9.9.9"}
    monkeypatch.setattr(
        update_presenter,
        "reload_global_settings",
        lambda _, callback, **kwargs: callback(True),
    )
    update_presenter.check_updates_manually(app)
    offered.assert_called_with({"version": "9.9.9"})


@pytest.fixture
def fake_release(monkeypatch):
    data = SimpleNamespace(location=ASSET, length=3, calls=[])

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path == "/redirect":
                self.send_response(302)
                self.send_header("Location", data.location)
            else:
                self.send_response(200)
                if data.length is not None:
                    self.send_header("Content-Length", str(data.length))
            self.end_headers()
            if self.path != "/redirect":
                self.wfile.write(b"zip")

    with HTTPServer(("127.0.0.1", 0), Handler) as server, requests.Session() as session:
        session.trust_env = False

        def get(url, **options):
            data.calls.append(url)
            path = "redirect" if url.startswith("https://github.com/") else "asset"
            return session.get(
                f"http://127.0.0.1:{server.server_port}/{path}", **options
            )

        monkeypatch.setattr(updates, "get_session", lambda _: SimpleNamespace(get=get))
        thread = threading.Thread(target=server.serve_forever, args=(0.02,))
        thread.start()
        try:
            yield data
        finally:
            server.shutdown()
            thread.join()


def test_stale_release_tag_is_never_downloaded(checker, tmp_path, fake_release, monkeypatch):
    monkeypatch.setattr(updates, "ARCH", "x86_64")
    checker.app_state.global_settings = {
        "launcher_files": {"version": "9.9.10", "urls": {"linux-x86_64": RELEASE}}
    }
    assert checker.get_update_info(system="Linux") is None
    with pytest.raises(AppError):
        checker._download_archive({"version": "9.9.10", "url": RELEASE}, str(tmp_path))
    assert not fake_release.calls


def test_incompatible_beta_leaves_stable_available(checker, monkeypatch):
    monkeypatch.setattr(updates, "ARCH", "x86_64")
    checker.app_state.global_settings = {
        "launcher_files": {"version": "9.9.9", "urls": {"linux-x86_64": RELEASE}},
        "launcher_beta_files": {
            "version": "9.9.10-beta.1",
            "urls": {"windows-x86_64": RELEASE.replace("9.9.9", "9.9.10-beta.1")},
        },
    }
    info = checker.get_update_info(system="Linux", beta_enabled=True)
    assert info and info["version"] == "9.9.9"


@pytest.mark.parametrize("url", [RELEASE, RELEASE.replace(".zip", "-pyqt6.7.1.zip")])
def test_download_verifies_release_and_redirect(checker, tmp_path, fake_release, url):
    info = {"version": "9.9.9", "url": url}
    assert Path(checker._download_archive(info, str(tmp_path))).read_bytes() == b"zip"
    assert fake_release.calls == [url, ASSET]


def test_download_without_content_length(checker, tmp_path, fake_release):
    fake_release.length = None
    info = {"version": "9.9.9", "url": RELEASE}
    assert Path(checker._download_archive(info, str(tmp_path))).read_bytes() == b"zip"


def test_refuse_unexpected_archive_name_before_download(checker, tmp_path, fake_release):
    url = RELEASE.replace("Linux-x86_64", "Windows-x86_64-Other")
    with pytest.raises(AppError):
        checker._download_archive({"version": "9.9.9", "url": url}, str(tmp_path))
    assert not fake_release.calls


@pytest.mark.parametrize(
    "url",
    [
        ASSET,
        RELEASE.replace("https:", "http:"),
        RELEASE.replace("G3M/", "G3MTool/"),
        RELEASE.replace("github.com", "github.com@other.org"),
    ],
)
def test_reject_untrusted_release_before_request(checker, url):
    session = Mock()
    with pytest.raises(AppError):
        checker._release_response(session, url)
    session.get.assert_not_called()


@pytest.mark.parametrize("failure", ["redirect", "short", "empty", "invalid_length"])
def test_failed_download_cleans_stage(
    checker, tmp_path, monkeypatch, fake_release, failure
):
    monkeypatch.setattr(updates.platform, "system", lambda: "Linux")
    monkeypatch.setattr(sys, "executable", str(tmp_path / "G3M"))
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    if failure == "redirect":
        fake_release.location = ASSET.replace("githubusercontent.com", "example.org")
    if failure == "short":
        fake_release.length = 5
    if failure == "empty":
        fake_release.length = 0
    if failure == "invalid_length":
        fake_release.length = "invalid"
    checker._extract_archive = Mock()
    error = Mock()
    checker.update_error.connect(error)
    checker._update_worker({"version": "9.9.9", "url": RELEASE})
    assert len(fake_release.calls) == (1 if failure == "redirect" else 2)
    checker._extract_archive.assert_not_called()
    error.assert_called_once()
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize("system", ["Linux", "Darwin"])
def test_permission_checked_before_download(checker, tmp_path, monkeypatch, system):
    monkeypatch.setattr(updates.platform, "system", lambda: system)
    monkeypatch.setattr(
        sys, "executable", str(tmp_path / "G3M.app" / "Contents" / "MacOS" / "G3M")
    )
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(os, "access", lambda *_: False)
    checker._download_archive = Mock()
    checker._update_worker({"version": "9.9.9"})
    checker._download_archive.assert_not_called()


def test_stage_next_to_the_program_inherits_its_permissions(
    checker, tmp_path, monkeypatch
):
    monkeypatch.setattr(sys, "executable", str(tmp_path / "G3M.exe"))
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    if os.name != "nt":
        monkeypatch.setattr(updates.platform, "system", lambda: "Linux")

    def permissions(folder):
        listing = subprocess.check_output(["icacls", str(folder)], errors="replace")
        return listing.replace(str(folder), "").split()

    if os.name == "nt":
        # Everyone may read: a private folder would not have this entry.
        subprocess.run(["icacls", tmp_path, "/grant", "*S-1-1-0:(OI)(CI)RX"], check=True)
    control = tmp_path / "control"
    control.mkdir()
    seen = []

    def download(_info, folder):
        if os.name == "nt":
            seen.append(permissions(folder))
        else:
            seen.append(Path(folder).stat().st_mode & 0o777)
        raise AppError("errors.damaged_update")

    monkeypatch.setattr(checker, "_download_archive", download)
    checker._update_worker({"version": "9.9.9"})
    if os.name == "nt":
        assert seen[0] == permissions(control)
    else:
        assert seen[0] == control.stat().st_mode & 0o777
    assert list(tmp_path.iterdir()) == [control]


@pytest.mark.parametrize("program", ["G3M.exe", "protected/G3M.exe"])
def test_only_old_abandoned_stages_are_removed(tmp_path, monkeypatch, program):
    monkeypatch.setattr(sys, "executable", str(tmp_path / program))
    monkeypatch.setattr(path_utils.tempfile, "gettempdir", lambda: str(tmp_path if "/" in program else tmp_path / "temp"))
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(path_utils, "CURRENT_PLATFORM", "Linux")
    old, fresh, unrelated = (tmp_path / f"g3m-update-{name}" for name in "abc")
    for folder in (old, fresh, unrelated):
        folder.mkdir()
    # A user's own files: a copy of the program named .old, and a folder that only looks like a stage.
    users = tmp_path / f"{Path(program).name}.old"
    users.write_bytes(b"a copy the user keeps")
    kept = [tmp_path / f"g3m-update-{name}" for name in ("notes", "previous", "original")]
    for folder in kept:
        folder.mkdir()
        (folder / "update.zip").touch()
    for folder in kept[1:]:
        (folder / ".g3m-stage").touch()
        (folder / folder.name.removeprefix("g3m-update-")).mkdir()
    for folder in (old, fresh):
        (folder / ".g3m-stage").touch()
    for folder in (old, unrelated, *kept):
        os.utime(folder, (0, 0))
    path_utils.cleanup_old_updater_files()
    assert not old.exists()
    assert fresh.exists() and unrelated.exists() and users.exists()
    assert all(folder.exists() for folder in kept)


@pytest.mark.parametrize("where", ["temp", "program"])
def test_only_the_temp_folder_loses_an_unmarked_stage_of_3_4_8(tmp_path, monkeypatch, where):
    (tmp_path / "temp").mkdir()
    (tmp_path / "program").mkdir()
    monkeypatch.setattr(sys, "executable", str(tmp_path / "program" / "G3M"))
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(path_utils, "CURRENT_PLATFORM", "Linux")
    monkeypatch.setattr(path_utils.tempfile, "gettempdir", lambda: str(tmp_path / "temp"))
    stage = tmp_path / where / "g3m-update-a1b2_c3d"
    (stage / "extracted").mkdir(parents=True)
    (stage / "update.zip").touch()
    os.utime(stage, (0, 0))
    path_utils.cleanup_old_updater_files()
    assert stage.exists() == (where == "program")


@pytest.mark.parametrize("protected_part", ["folder", "program"])
def test_windows_protected_folder_uses_temp_stage(checker, tmp_path, monkeypatch, protected_part):
    target = tmp_path / "protected" / "G3M.exe"
    target.parent.mkdir()
    target.write_bytes(b"original")
    monkeypatch.setattr(sys, "executable", str(target))
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(updates.platform, "system", lambda: "Windows")
    mkdir = Path.mkdir

    def protected(path, *args, **kwargs):
        if path.parent == target.parent:
            raise PermissionError
        mkdir(path, *args, **kwargs)

    def locked(path, _new):
        error = PermissionError()
        error.winerror = 5
        raise error

    if protected_part == "folder":
        monkeypatch.setattr(Path, "mkdir", protected)
    else:
        monkeypatch.setattr(Path, "rename", locked)
    monkeypatch.setattr(updates.tempfile, "tempdir", str(tmp_path))
    checker._download_archive = Mock(side_effect=AppError("errors.damaged_update"))
    checker._update_worker({"version": "9.9.9"})
    stage = Path(checker._download_archive.call_args.args[1])
    assert stage.parent == tmp_path
    assert not stage.exists()
    assert target.read_bytes() == b"original"


def test_windows_archive_requires_the_app(checker, tmp_path, monkeypatch):
    launch = Mock()
    monkeypatch.setattr(updates, "Popen", launch)
    (tmp_path / "other.exe").touch()
    with pytest.raises(AppError):
        checker._launch_windows_update(tmp_path / "old.exe", tmp_path, "9.9.9")
    launch.assert_not_called()


@pytest.mark.parametrize("failure", ["move", "launch", "success"])
def test_unix_helper_restarts_and_cleans(checker, tmp_path, failure):
    bash = (
        "C:/Program Files/Git/bin/bash.exe" if os.name == "nt" else shutil.which("bash")
    )
    if not bash or not Path(bash).exists():
        pytest.skip("bash unavailable")
    stage = tmp_path / "stage"
    stage.mkdir()
    target = tmp_path / (
        "old 'copy' æ 100%" if os.name == "nt" else """old 'copy' "æ" 100%"""
    )
    target.write_bytes(b'#!/bin/bash\necho "$G3M_UPDATE_FAILED" > restored\n')
    target.chmod(0o700)
    payload = stage / "new"
    if failure != "move":
        payload.write_bytes(
            b"#!/bin/bash\nexit 1\n"
            if failure == "launch"
            else b"#!/bin/bash\necho ok > started\n"
        )
        payload.chmod(0o700)
    # A program file must be at its path at every step: note a move that finds it gone.
    missing = 'mv() { if [ "${@: -1}" = "$target" ] && [ ! -e "$target" ]; then echo > gone; fi; command mv "$@"; }\n'
    subprocess.run(
        [
            bash,
            "-c",
            missing + checker._unix_script(),
            "test",
            "99999999",
            f"./{target.name}",
            "stage/new",
            "stage",
            "",
        ],
        cwd=tmp_path,
        check=True,
        timeout=15,
    )
    assert not stage.exists()
    assert not (tmp_path / "gone").exists()
    if failure == "success":
        assert (tmp_path / "started").exists()
        assert not (tmp_path / "restored").exists()
    else:
        reason = "replace" if failure == "move" else "start"
        assert (tmp_path / "restored").read_text().strip() == reason


def test_unix_helper_keeps_the_backup_that_cannot_be_put_back(checker, tmp_path):
    bash = (
        "C:/Program Files/Git/bin/bash.exe" if os.name == "nt" else shutil.which("bash")
    )
    if not bash or not Path(bash).exists():
        pytest.skip("bash unavailable")
    stage = tmp_path / "stage"
    binary = Path("Contents", "MacOS", "G3M")
    scripts = {
        tmp_path / "G3M.app": b'#!/bin/bash\necho "$G3M_UPDATE_FAILED $G3M_UPDATE_BACKUP" > said\n',
        # A file where the failed bundle should go makes the restore fail.
        stage / "new.app": b"#!/bin/bash\necho > stage/failed\nexit 1\n",
    }
    for bundle, script in scripts.items():
        (bundle / binary).parent.mkdir(parents=True)
        (bundle / binary).write_bytes(script)
        (bundle / binary).chmod(0o700)
    subprocess.run(
        [bash, "-c", checker._unix_script(), "test", "99999999", "./G3M.app", "stage/new.app", "stage", f"/{binary.as_posix()}"],
        cwd=tmp_path,
        check=True,
        timeout=15,
    )
    assert (tmp_path / "said").read_text().strip() == "restore stage/original"
    assert (stage / "original" / binary).is_file()


@pytest.fixture(scope="module")
def dummy_programs(tmp_path_factory):
    compiler = Path(
        os.environ["SYSTEMROOT"], "Microsoft.NET/Framework64/v4.0.30319/csc.exe"
    )
    if not compiler.exists():
        pytest.skip("Windows .NET Framework compiler unavailable")
    root = tmp_path_factory.mktemp("programs")
    source = root / "app.cs"
    source.write_text(
        """
using System;
using System.IO;
class App {
    static int Main(string[] args) {
        string path = Environment.GetEnvironmentVariable("G3M_TARGET");
        string failure = Environment.GetEnvironmentVariable("G3M_UPDATE_FAILED");
#if OLD
        File.WriteAllText(path + ".old", failure);
        if (failure == "restore")
            File.WriteAllText(path + ".kept", Environment.GetEnvironmentVariable("G3M_UPDATE_BACKUP"));
        return 0;
#else
        File.WriteAllText(path + ".started", path);
        if (Environment.GetEnvironmentVariable("LOCK_TARGET") == "1")
            File.SetAttributes(path, FileAttributes.ReadOnly);
        return Environment.GetEnvironmentVariable("FAIL_START") == "1" ? 1 : 0;
#endif
    }
}
""",
        encoding="utf-8",
    )
    for name in ("OLD", "NEW"):
        subprocess.run(
            [
                compiler,
                "/nologo",
                "/target:winexe",
                f"/define:{name}",
                f"/out:{root / name}.exe",
                source,
            ],
            check=True,
        )
    return root


@pytest.mark.skipif(os.name != "nt", reason="Windows PowerShell")
@pytest.mark.parametrize("failure", ["", "replace", "start", "protected", "declined", "restore"])
def test_windows_swap_in_custom_folder(
    checker, tmp_path, monkeypatch, dummy_programs, failure, qtbot
):
    from zipfile import ZipFile

    target = tmp_path / "custom [1] & 'æ' %TEMP% 你好" / "G3M.exe"
    target.parent.mkdir()
    shutil.copyfile(dummy_programs / "OLD.exe", target)
    protected = failure in {"protected", "declined", "restore"}
    stage = (tmp_path if protected else target.parent) / "stage"
    stage.mkdir()
    archive = stage / "update.zip"
    with ZipFile(archive, "w") as release:
        release.write(dummy_programs / "NEW.exe", "G3M.exe")
    extracted = stage / "extracted"
    checker._extract_archive("Windows", str(archive), str(extracted))
    launch = Mock()
    monkeypatch.setattr(updates, "Popen", launch)
    monkeypatch.setattr(updates, "ARCH", "AMD64")
    checker._launch_windows_update(target, extracted, "9.9.9")
    command = launch.call_args.args[0]
    env = launch.call_args.kwargs["env"]
    env["G3M_PID"] = "99999999"
    env["FAIL_START"] = str(int(failure in {"start", "protected", "restore"}))
    if failure == "replace":
        (extracted / "G3M.exe").write_bytes(b"changed")
    if failure == "restore":
        env["LOCK_TARGET"] = "1"
    # Exercise the protected path without requesting elevation.
    assert command[-1].count("$options.Verb = 'RunAs'") == 1
    command[-1] = command[-1].replace(
        "$options.Verb = 'RunAs'", "$options.Verb = 'Invalid'" if failure == "declined" else ""
    )
    subprocess.run(command, cwd=tmp_path, env=env, check=True, timeout=90)
    assert not stage.exists()
    backup = Path(env["G3M_BACKUP"])
    if failure == "restore":
        assert backup.read_bytes() == (dummy_programs / "OLD.exe").read_bytes()
        said = Path(str(target) + ".kept")
        qtbot.waitUntil(lambda: said.exists() and said.read_text(encoding="utf-8") == str(backup), timeout=10000)
        return
    assert not backup.exists()
    if failure == "declined":
        failure = "replace"
    if failure == "protected":
        failure = "start"
    if failure:
        assert target.read_bytes() == (dummy_programs / "OLD.exe").read_bytes()
        restored = Path(str(target) + ".old")
        qtbot.waitUntil(
            lambda: restored.exists() and restored.read_text() == failure, timeout=10000
        )
    else:
        assert target.read_bytes() == (dummy_programs / "NEW.exe").read_bytes()
        assert not Path(str(target) + ".old").exists()
        assert Path(str(target) + ".started").read_text(encoding="utf-8") == str(target)
