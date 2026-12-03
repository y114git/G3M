"""Unit tests for close-time cleanup and shortcut journal recovery."""

from types import SimpleNamespace
from typing import Any, cast
from unittest.mock import Mock, patch

from PyQt6.QtCore import QObject, pyqtSignal

from services import game_runner
from services.launch_service import GameLauncher
from services.launch_transaction import LaunchState
from services.mod_operation_executor import ModRecoveryConflictError


def _launcher(tmp_path):
    config_dir = tmp_path / "config"
    config_dir.mkdir()
    app_state = SimpleNamespace(config_dir=str(config_dir), local_config={})
    return GameLauncher(app_state, Mock(), Mock())


def test_close_cleanup_keeps_journal_while_game_is_running(qapp):
    from app.cleanup import perform_close_cleanup

    root = QObject()
    vars(root)["_safe_set_parent_none"] = Mock()
    vars(root)["customization_service"] = Mock()
    vars(root)["settings_service"] = Mock()
    vars(root)["app_state"] = Mock()
    vars(root)["app_state"].local_config = {}
    vars(root)["hide"] = Mock()
    launcher = Mock()
    launcher.monitor_thread = None
    launcher.is_game_running = True
    vars(root)["game_launcher"] = launcher

    with (
        patch("app.cleanup.QThreadPool.globalInstance", return_value=None),
        patch("app.cleanup.shutdown_compatibility_job_pool"),
        patch("app.cleanup.QApplication.processEvents"),
    ):
        perform_close_cleanup(root)

    launcher._cleanup_direct_launch_files.assert_not_called()


def test_launcher_reports_running_only_in_the_running_state(qapp, tmp_path):
    launcher = _launcher(tmp_path)
    assert launcher.is_game_running is False
    launcher.launch_transaction.state = LaunchState.RUNNING
    assert launcher.is_game_running is True


def test_blocking_conflict_resolution_keeps_the_follow_up_blocking(qapp, tmp_path):
    launcher = _launcher(tmp_path)
    launcher._ask_recovery_conflict = Mock(return_value="force")
    launcher._run_journal_operation = Mock()
    journal = Mock()

    launcher._resolve_direct_cleanup_conflict(
        journal, False, None, ModRecoveryConflictError("changed"), True
    )

    assert launcher._run_journal_operation.call_args.kwargs["blocking"] is True
    assert launcher._run_journal_operation.call_args.kwargs["force"] is True


def test_blocking_conflict_retire_stays_blocking(qapp, tmp_path):
    launcher = _launcher(tmp_path)
    launcher._ask_recovery_conflict = Mock(return_value="keep")
    launcher._run_journal_operation = Mock()

    launcher._resolve_direct_cleanup_conflict(
        Mock(), False, None, ModRecoveryConflictError("changed"), True
    )

    assert launcher._run_journal_operation.call_args.args[0] == "retire"
    assert launcher._run_journal_operation.call_args.kwargs["blocking"] is True


def test_blocking_cleanup_waits_for_the_in_flight_journal_thread(qapp, tmp_path):
    class FakeJournalThread(QObject):
        result_ready = pyqtSignal(object)

        def __init__(self, journal) -> None:
            super().__init__()
            self.journal = journal

        def wait(self):
            events.append("wait")
            self.result_ready.emit((True, []))

    launcher = _launcher(tmp_path)
    events = []
    journal = SimpleNamespace(state="applied")
    launcher._operation_journal = cast(Any, journal)
    thread = FakeJournalThread(journal)
    continuation = Mock()
    thread.result_ready.connect(continuation)
    launcher._operation_journal_thread = cast(Any, thread)
    launcher._run_journal_operation = Mock(
        side_effect=lambda *a, **k: events.append("restore") or True
    )

    with patch("services.launch_service.retire_qthread") as retire_mock:
        launcher._cleanup_direct_launch_files(blocking=True)
    qapp.processEvents()

    assert events == ["wait", "restore"]
    continuation.assert_not_called()
    retire_mock.assert_called_once_with(thread)
    assert launcher._operation_journal_thread is None
    assert launcher._cleanup_pending is False
    assert launcher._run_journal_operation.call_args.kwargs["journal"] is journal


def test_blocking_cleanup_clears_journal_finished_by_in_flight_thread(qapp, tmp_path):
    launcher = _launcher(tmp_path)
    journal = SimpleNamespace(state="applied")
    launcher._operation_journal = cast(Any, journal)
    thread = Mock()
    thread.journal = journal

    def finish_restore():
        journal.state = "restored"

    thread.wait.side_effect = finish_restore
    launcher._operation_journal_thread = cast(Any, thread)
    launcher._run_journal_operation = Mock(return_value=True)

    with patch("services.launch_service.retire_qthread"):
        launcher._cleanup_direct_launch_files(blocking=True)

    thread.result_ready.disconnect.assert_called_once_with()
    assert launcher._operation_journal is None
    assert launcher._run_journal_operation.call_args.kwargs["journal"] is None


def test_startup_recovery_also_covers_the_shortcut_journal(qapp, tmp_path):
    launcher = _launcher(tmp_path)
    config_dir = tmp_path / "config"
    for name in ("operation-session", "operation-shortcut-session"):
        (config_dir / name).mkdir()
        (config_dir / name / "manifest.json").write_text("{}", encoding="utf-8")
    launcher._start_session_recovery = Mock()

    with patch("services.launch_service.is_game_running", return_value=False):
        launcher.recover_previous_session()
    assert launcher._start_session_recovery.call_args.args[0].name == "operation-session"

    launcher._start_session_recovery.reset_mock()
    launcher._on_session_recovery_finished(config_dir / "operation-session", Mock(), True, [])
    assert (
        launcher._start_session_recovery.call_args.args[0].name
        == "operation-shortcut-session"
    )


def test_startup_recovery_skips_while_game_is_running(qapp, tmp_path):
    launcher = _launcher(tmp_path)
    config_dir = tmp_path / "config"
    for name in ("operation-session", "operation-shortcut-session"):
        (config_dir / name).mkdir()
        (config_dir / name / "manifest.json").write_text("{}", encoding="utf-8")
    launcher._start_session_recovery = Mock()

    with patch("services.launch_service.is_game_running", return_value=True):
        launcher.recover_previous_session()

    launcher._start_session_recovery.assert_not_called()
    assert (config_dir / "operation-session" / "manifest.json").is_file()
    assert (config_dir / "operation-shortcut-session" / "manifest.json").is_file()


def test_vanilla_shortcut_recovers_the_shortcut_journal_before_plugin_hooks(
    monkeypatch, tmp_path
):
    calls = []
    game_mode = SimpleNamespace(get_game_path=lambda _config: str(tmp_path))
    monkeypatch.setattr(game_runner, "_configure_logging", lambda: None)
    monkeypatch.setattr(
        game_runner, "_parse_shortcut_arg", lambda _arg: {"game_id": "deltarune"}
    )
    monkeypatch.setattr(game_runner, "get_game", lambda _game_id: game_mode)
    monkeypatch.setattr(game_runner, "_load_config", lambda: {})
    monkeypatch.setattr(game_runner, "get_user_data_root", lambda: str(tmp_path))
    monkeypatch.setattr(game_runner, "is_game_running", lambda: False)
    monkeypatch.setattr(
        game_runner,
        "execute_shortcut_plugin_hook",
        lambda _runtime, hook, *a, **k: calls.append(hook) or True,
    )
    monkeypatch.setattr(game_runner, "_launch_game", lambda *a, **k: None)
    monkeypatch.setattr(game_runner, "_restore_shortcut_state", lambda *a, **k: True)
    monkeypatch.setattr(
        game_runner,
        "_recover_shortcut_operation_session",
        lambda root, _journal_type: calls.append(root) or True,
    )

    game_runner.run_shortcut("{}")

    assert calls[:2] == [
        tmp_path / "settings" / "operation-shortcut-session",
        "before_mod_apply_shortcut",
    ]


def test_vanilla_shortcut_skips_recovery_while_game_is_running(monkeypatch, tmp_path):
    recovered = []
    launched = []
    game_mode = SimpleNamespace(get_game_path=lambda _config: str(tmp_path))
    monkeypatch.setattr(game_runner, "_configure_logging", lambda: None)
    monkeypatch.setattr(
        game_runner, "_parse_shortcut_arg", lambda _arg: {"game_id": "deltarune"}
    )
    monkeypatch.setattr(game_runner, "get_game", lambda _game_id: game_mode)
    monkeypatch.setattr(game_runner, "_load_config", lambda: {})
    monkeypatch.setattr(game_runner, "get_user_data_root", lambda: str(tmp_path))
    monkeypatch.setattr(game_runner, "is_game_running", lambda: True)
    monkeypatch.setattr(game_runner, "execute_shortcut_plugin_hook", lambda *a, **k: True)
    monkeypatch.setattr(game_runner, "_launch_game", lambda *a, **k: launched.append(True))
    monkeypatch.setattr(game_runner, "_restore_shortcut_state", lambda *a, **k: True)
    monkeypatch.setattr(
        game_runner,
        "_recover_shortcut_operation_session",
        lambda root, _journal_type: recovered.append(root) or False,
    )

    game_runner.run_shortcut("{}")

    assert recovered == []
    assert launched == [True]
