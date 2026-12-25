"""A session left behind by an interrupted launch must never block the next launch."""

from unittest.mock import Mock

import pytest

from services import game_runner
from services.launch_service import GameLauncher
from services.mod_operation_executor import (
    ModOperationExecutionError,
    ModOperationJournal,
    ModRecoveryConflictError,
    lock_session,
)


@pytest.fixture
def session(app_state, tmp_path):
    """A game file that a mod replaced, with the journal of a session that never ended."""
    target = tmp_path / "game" / "data.win"
    target.parent.mkdir()
    target.write_bytes(b"ORIGINAL")
    root = GameLauncher(app_state, Mock(), Mock())._operation_session_root()
    journal = ModOperationJournal(root)
    journal.capture(target)
    target.write_bytes(b"MOD")
    journal.seal()
    return root, target


def _press_play(qtbot, app_state, tmp_path, feedback, *, launched=True):
    launcher = GameLauncher(app_state, feedback, Mock(mods_needing_newer_g3m=Mock(return_value=[])))
    launcher._get_current_game_path = Mock(return_value=str(tmp_path))
    launcher._continue_after_patching = started = Mock()
    launcher._handle_launch_failure = failed = Mock()
    launcher._launch_game_with_selections({})
    qtbot.waitUntil(lambda: started.called or failed.called)
    assert started.called is launched
    assert failed.called is not launched
    return launcher, failed


def test_play_restores_a_session_that_startup_skipped(qtbot, app_state, tmp_path, session, monkeypatch):
    root, target = session
    monkeypatch.setattr("services.launch_service.is_game_running", lambda: True)
    assert GameLauncher(app_state, Mock(), Mock()).recover_previous_session() is False
    assert target.read_bytes() == b"MOD"

    monkeypatch.setattr("services.launch_service.is_game_running", lambda: False)
    _press_play(qtbot, app_state, tmp_path, Mock())

    assert target.read_bytes() == b"ORIGINAL"
    ModOperationJournal(root)


def test_play_asks_before_it_restores_files_of_a_running_game(qtbot, app_state, tmp_path, session, monkeypatch):
    _root, target = session
    running = [True, True]
    monkeypatch.setattr("services.launch_service.is_game_running", lambda: bool(running))
    feedback = Mock()

    def close_the_game(*_args):
        assert target.read_bytes() == b"MOD"
        running.pop()
        return "retry"

    feedback.ask_operation_recovery_failure.side_effect = close_the_game

    _press_play(qtbot, app_state, tmp_path, feedback)

    assert feedback.ask_operation_recovery_failure.call_count == 2
    assert target.read_bytes() == b"ORIGINAL"


def test_opening_g3m_again_leaves_the_session_in_use_alone(app_state, session):
    _root, target = session
    launcher = GameLauncher(app_state, Mock(), Mock())
    launcher.launch_transaction.begin()

    assert launcher.recover_previous_session() is False
    assert target.read_bytes() == b"MOD"


@pytest.fixture
def shortcut_session(app_state, session):
    root, target = session
    shortcut_root = GameLauncher(app_state, Mock(), Mock())._shortcut_session_root()
    root.rename(shortcut_root)
    return shortcut_root, target


@pytest.mark.parametrize("game_running", [False, True])
def test_play_leaves_the_session_of_a_running_shortcut_alone(
    qtbot, app_state, tmp_path, shortcut_session, monkeypatch, game_running
):
    root, target = shortcut_session
    monkeypatch.setattr("services.launch_service.is_game_running", lambda: game_running)
    shortcut = lock_session(root)
    assert shortcut

    _press_play(qtbot, app_state, tmp_path, Mock(), launched=game_running)

    assert target.read_bytes() == b"MOD"
    shortcut.unlock()
    monkeypatch.setattr("services.launch_service.is_game_running", lambda: False)
    _press_play(qtbot, app_state, tmp_path, Mock())
    assert target.read_bytes() == b"ORIGINAL"


@pytest.mark.parametrize(("choice", "content"), [("force", b"ORIGINAL"), ("keep", b"UPDATE")])
def test_play_asks_about_files_changed_outside_g3m(
    qtbot, app_state, tmp_path, session, choice, content
):
    root, target = session
    target.write_bytes(b"UPDATE")
    feedback = Mock()
    feedback.ask_operation_recovery_conflict.return_value = choice

    _press_play(qtbot, app_state, tmp_path, feedback)

    feedback.ask_operation_recovery_conflict.assert_called_once_with(target.as_posix())
    assert target.read_bytes() == content
    ModOperationJournal(root)


@pytest.mark.parametrize(
    "manifest", [b"\0" * 64, b"[]", b'{"state": [], "entries": []}', b'{"state": "applied", "entries": [{"path": "x", "kind": {}}]}']
)
def test_play_sets_a_damaged_journal_aside_with_its_backups(qtbot, app_state, tmp_path, session, manifest):
    root, target = session
    (root / "manifest.json").write_bytes(manifest)
    feedback = Mock()
    feedback.ask_operation_recovery_failure.return_value = "keep"

    _press_play(qtbot, app_state, tmp_path, feedback)

    assert target.read_bytes() == b"MOD"
    kept = next(root.parent.glob("operation-session-kept-*"))
    assert (kept / "backups" / "00000000").read_bytes() == b"ORIGINAL"
    ModOperationJournal(root)


def test_play_retries_a_failed_restore(qtbot, app_state, tmp_path, session, monkeypatch):
    _root, target = session
    restore = ModOperationJournal.restore
    attempts = iter([OSError("locked")])

    def locked_once(self, **kwargs):
        for error in attempts:
            raise error
        restore(self, **kwargs)

    monkeypatch.setattr(ModOperationJournal, "restore", locked_once)
    feedback = Mock()
    feedback.ask_operation_recovery_failure.return_value = "retry"

    _press_play(qtbot, app_state, tmp_path, feedback)

    feedback.ask_operation_recovery_failure.assert_called_once()
    assert target.read_bytes() == b"ORIGINAL"


def test_cancelled_restore_stops_the_launch_and_keeps_the_session(
    qtbot, app_state, tmp_path, session, monkeypatch
):
    root, target = session
    monkeypatch.setattr(ModOperationJournal, "restore", Mock(side_effect=OSError("locked")))
    feedback = Mock()
    feedback.ask_operation_recovery_failure.return_value = "cancel"

    launcher, failed = _press_play(qtbot, app_state, tmp_path, feedback, launched=False)

    failed.assert_called_once_with("restore")
    assert launcher.is_recovering_session is False
    assert target.read_bytes() == b"MOD"
    assert ModOperationJournal.needs_recovery(root)


def test_play_restores_the_session_this_window_left(qtbot, app_state, tmp_path, session):
    root, target = session
    launcher = GameLauncher(app_state, Mock(), Mock(mods_needing_newer_g3m=Mock(return_value=[])))
    launcher._operation_journal = ModOperationJournal.load(root)
    launcher._get_current_game_path = Mock(return_value=str(tmp_path))
    launcher._continue_after_patching = started = Mock()

    launcher._launch_game_with_selections({})

    qtbot.waitUntil(lambda: started.called)
    assert target.read_bytes() == b"ORIGINAL"
    assert launcher._operation_journal is None
    started.assert_called_once_with({}, True, False)


@pytest.mark.parametrize("killed", [False, True])
def test_interrupted_restore_can_continue_and_keeps_its_backups(tmp_path, monkeypatch, killed):
    error = KeyboardInterrupt() if killed else OSError("disk full")
    folder, last = tmp_path / "folder", tmp_path / "last"
    folder.mkdir()
    (folder / "a").write_bytes(b"1")
    (folder / "b").write_bytes(b"1")
    last.write_bytes(b"2")
    journal = ModOperationJournal(tmp_path / "session")
    journal.capture(folder)
    journal.capture(last)
    (folder / "a").write_bytes(b"MOD")
    last.write_bytes(b"MOD")
    journal.seal()

    def half_done(_source, target, **_kwargs):
        target.mkdir()
        (target / "a").write_bytes(b"ha")
        raise error

    with monkeypatch.context() as patched, pytest.raises(type(error)):
        patched.setattr("services.mod_operation_executor.shutil.copytree", half_done)
        journal.restore()

    again = ModOperationJournal.load(journal.root)
    if killed:
        with pytest.raises(ModRecoveryConflictError):
            again.restore()
        again.restore(force=True)
    else:
        again.restore()

    assert sorted(path.name for path in folder.iterdir()) == ["a", "b"]
    assert ((folder / "a").read_bytes(), last.read_bytes()) == (b"1", b"2")


def test_keeping_the_files_of_a_half_done_restore_keeps_the_backups(session, monkeypatch):
    root, target = session
    with monkeypatch.context() as patched, pytest.raises(OSError, match="locked"):
        patched.setattr("services.mod_operation_executor.shutil.copy2", Mock(side_effect=OSError("locked")))
        ModOperationJournal.load(root).restore()
    target.write_bytes(b"UPDATE")
    journal = ModOperationJournal.load(root)
    with pytest.raises(ModRecoveryConflictError):
        journal.restore()

    journal.retire()

    assert target.read_bytes() == b"UPDATE"
    assert not ModOperationJournal.needs_recovery(root)
    kept = next(root.parent.glob("operation-session-kept-*"))
    assert (kept / "backups" / "00000000").read_bytes() == b"ORIGINAL"


def test_closing_g3m_during_the_recovery_starts_no_game(app_state, tmp_path):
    launcher = GameLauncher(app_state, Mock(), Mock())
    launcher.parent = Mock(return_value=Mock(_close_cleanup_started=True))
    launcher._recovery_launch = launch = Mock()

    launcher._on_session_recovery_finished(tmp_path, Mock(), True, [])

    launch.assert_not_called()


def test_a_failed_forced_restore_still_knows_the_users_own_files(tmp_path, monkeypatch):
    first, saves = tmp_path / "first", tmp_path / "saves"
    first.write_bytes(b"1")
    saves.mkdir()
    journal = ModOperationJournal(tmp_path / "session")
    journal.capture(first)
    journal.capture(saves, preserve_external=True, controlled_path=saves / "mod")
    first.write_bytes(b"MOD")
    (saves / "mod").write_bytes(b"MOD")
    journal.seal()
    (saves / "own").write_bytes(b"OWN")

    with monkeypatch.context() as patched, pytest.raises(OSError, match="locked"):
        patched.setattr("services.mod_operation_executor.shutil.copy2", Mock(side_effect=OSError("locked")))
        journal.restore(force=True)

    retried = ModOperationJournal.load(journal.root)
    with pytest.raises(ModRecoveryConflictError):
        retried.restore()
    retried.restore(force=True)

    assert [path.name for path in saves.iterdir()] == ["own"]
    assert first.read_bytes() == b"1"


def test_restore_without_its_backup_leaves_the_game_file(tmp_path):
    target = tmp_path / "data.win"
    target.write_bytes(b"ORIGINAL")
    journal = ModOperationJournal(tmp_path / "session")
    journal.capture(target)
    target.write_bytes(b"MOD")
    journal.seal()
    (journal.backups / "00000000").unlink()

    with pytest.raises(ModOperationExecutionError, match="backup is missing"):
        journal.restore()

    assert target.read_bytes() == b"MOD"


@pytest.mark.parametrize("folder_left", [False, True])
def test_recovery_does_not_bring_back_an_uninstalled_game(tmp_path, folder_left):
    target = tmp_path / "game" / "data.win"
    target.parent.mkdir()
    target.write_bytes(b"ORIGINAL")
    journal = ModOperationJournal(tmp_path / "session")
    journal.capture(target)
    target.write_bytes(b"MOD")
    journal.seal()
    target.unlink()
    if not folder_left:
        target.parent.rmdir()

    with pytest.raises(ModRecoveryConflictError):
        journal.restore()

    assert not target.exists()


@pytest.mark.parametrize("game_running", [False, True])
def test_shortcut_hands_a_conflict_over_to_the_g3m_window(session, tmp_path, monkeypatch, game_running):
    root, target = session
    target.write_bytes(b"UPDATE")
    monkeypatch.setattr(game_runner, "_configure_logging", lambda: None)
    monkeypatch.setattr(game_runner, "get_game", lambda _id: Mock(get_game_path=lambda _config: str(tmp_path)))
    monkeypatch.setattr(game_runner, "_load_config", dict)
    monkeypatch.setattr(game_runner, "is_game_running", lambda: game_running)
    monkeypatch.setattr("services.mod_config_migration_service.migrate_managed_mods", lambda _root: Mock(issues=[]))
    monkeypatch.setattr(game_runner, "_shortcut_journal_root", lambda: root)
    launch = Mock()
    monkeypatch.setattr(game_runner, "_launch_game", launch)

    config = '{"game_id": "deltarune", "mod_ids": ["mod"]}'
    assert game_runner.run_shortcut(config) is False
    shortcut = lock_session(root)
    assert shortcut
    with pytest.raises(SystemExit):
        game_runner.run_shortcut(config)
    shortcut.unlock()

    launch.assert_not_called()
    assert target.read_bytes() == b"UPDATE"
    assert ModOperationJournal.needs_recovery(root)
