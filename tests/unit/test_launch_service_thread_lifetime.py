from unittest.mock import Mock

import pytest

from services.background_operations import BackgroundOperationManager
from services.launch_service import GameLauncher


class _Signal:
    def __init__(self) -> None:
        self.callback = None

    def connect(self, callback):
        self.callback = callback


class _RunningThread:
    def __init__(self) -> None:
        self.finished = _Signal()
        self.patcher = Mock()
        self.deleted = False

    def isRunning(self):  # noqa: N802
        return True

    def deleteLater(self):  # noqa: N802
        self.deleted = True


def test_patching_thread_is_strongly_retained_until_native_finish(qapp, monkeypatch):
    import ui.utils.thread_lifetime as thread_lifetime

    operations = BackgroundOperationManager()
    monkeypatch.setattr(thread_lifetime, "background_operations", operations)
    launcher = GameLauncher(Mock(local_config={}), Mock(), Mock())
    thread = _RunningThread()
    vars(launcher)["_patching_thread"] = thread
    launcher._continue_after_patching = Mock()

    launcher._on_patching_finished({}, True)

    assert operations.snapshot()["threads"] == 1
    assert launcher._patching_thread is None
    assert thread.finished.callback is not None

    thread.finished.callback()

    assert operations.snapshot()["threads"] == 0
    assert thread.deleted is True


@pytest.mark.parametrize("enabled", [True, False])
def test_failed_patch_dialog_respects_preference_and_stops_launch(qapp, monkeypatch, enabled):
    from services.warning_service import create_warning_event

    config = {"warning_preferences": {"warning_overrides": {"xdelta_apply_failed": enabled}}}
    feedback = Mock()
    launcher = GameLauncher(Mock(local_config=config), feedback, Mock())
    failure = create_warning_event("xdelta_apply_failed", details="checksum mismatch", fatal=True)
    thread = Mock(failure=failure, _cancelled=False)
    thread.isInterruptionRequested.return_value = False
    vars(launcher)["_patching_thread"] = thread
    monkeypatch.setattr("services.launch_service.retire_qthread", lambda _: None)
    launcher._continue_after_patching = Mock()

    launcher._on_patching_finished({}, False)

    if enabled:
        feedback.ask_patching_warning.assert_called_once_with(failure)
    else:
        feedback.ask_patching_warning.assert_not_called()
    launcher._continue_after_patching.assert_not_called()
