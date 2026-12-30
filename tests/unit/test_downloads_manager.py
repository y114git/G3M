"""Download coordinator terminal-state tests."""

import json
import shutil
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from models.download_models import (
    DownloadRecord,
    DownloadStatus,
    SourceKind,
    TargetKind,
    UseStatus,
)
from services.downloads.manager import DownloadsManager, _safe_filename


def test_manual_setup_metadata_includes_the_game_version(tmp_path):
    manager = DownloadsManager(str(tmp_path), lambda: {})
    record = DownloadRecord(id="manual", display_name="Mod", metadata={"gb_mod_id": 42, "game_version": "1.08"})
    assert manager._build_dialog_metadata(record)["game_version"] == "1.08"


def test_gamebanana_checksum_mismatch_warns_instead_of_installing(tmp_path, monkeypatch):
    from workers.download_worker import CHECKSUM_WARNING, DownloadWorker

    mods_dir = tmp_path / "mods"
    mods_dir.mkdir()
    manager = DownloadsManager(str(tmp_path), lambda: {})
    manager.set_app_context(mods_dir=str(mods_dir))
    install = Mock()
    monkeypatch.setattr(manager, "_start_use", install)
    monkeypatch.setattr(DownloadWorker, "start", lambda worker: worker.run())
    monkeypatch.setattr("utils.network_utils.get_session", lambda: object())
    monkeypatch.setattr("utils.network_utils.download_file", lambda _session, _url, path, **_kwargs: Path(path).write_bytes(b"corrupt archive"))
    monkeypatch.setattr(DownloadsManager, "_fetch_live_md5", staticmethod(lambda _metadata: None))

    record_id, _duplicate = manager.enqueue(
        "Update", source_kind=SourceKind.GAMEBANANA,
        source_url="https://gamebanana.com/dl/123", metadata={"md5": "0" * 32}, auto_use=True,
    )

    record = manager.store.find(record_id)
    assert record is not None
    assert record.download_status == DownloadStatus.DOWNLOADED
    assert record.use_status == UseStatus.READY
    assert record.error_message == CHECKSUM_WARNING
    assert record.file_exists is True
    assert record.needs_attention is True
    install.assert_not_called()


def test_worker_cleanup_uses_native_safe_retirement(monkeypatch) -> None:
    from services.downloads.manager import _cleanup_worker

    worker = object()
    retired = []
    monkeypatch.setattr(
        "ui.utils.thread_lifetime.retire_qthread", retired.append
    )

    _cleanup_worker(worker)

    assert retired == [worker]


def test_mod_downloads_keep_their_original_profile_and_deduplicate_per_profile(tmp_path, monkeypatch):
    manager = DownloadsManager(str(tmp_path), lambda: {})
    monkeypatch.setattr(manager, "_start_download", lambda _record: None)
    first_dir = str(tmp_path / "first")
    second_dir = str(tmp_path / "second")
    manager.set_app_context(mods_dir=first_dir)
    first_id, duplicate = manager.enqueue("Mod", canonical_key="gb_mod_1_2")
    assert not duplicate
    manager.set_app_context(mods_dir=second_dir)
    second_id, duplicate = manager.enqueue("Mod", canonical_key="gb_mod_1_2")
    assert not duplicate
    assert second_id != first_id
    first_record = manager.store.find(first_id)
    second_record = manager.store.find(second_id)
    assert first_record is not None
    assert second_record is not None
    assert manager._mod_target_dir(first_record) == first_dir
    assert manager._mod_target_dir(second_record) == second_dir
    assert manager.enqueue("Mod", canonical_key="gb_mod_1_2") == (second_id, True)


def test_legacy_download_uses_the_manager_profile_when_matching_duplicates(tmp_path, monkeypatch):
    manager = DownloadsManager(str(tmp_path), lambda: {})
    monkeypatch.setattr(manager, "_start_download", lambda _record: None)
    manager.set_app_context(mods_dir=str(tmp_path / "active"))
    legacy = DownloadRecord(id="legacy", display_name="Mod", canonical_key="mod", metadata={})
    manager.store.add(legacy)
    record_id, duplicate = manager.enqueue("Mod", canonical_key="mod", metadata={"target_mods_dir": str(tmp_path / "other")})
    assert not duplicate
    assert record_id != legacy.id
    assert manager.enqueue("Mod", canonical_key="mod") == (legacy.id, True)


def test_catalog_theme_can_be_downloaded_again_after_deletion(tmp_path, monkeypatch):
    manager = DownloadsManager(str(tmp_path), lambda: {})
    monkeypatch.setattr(manager, "_start_download", lambda _record: None)
    previous = DownloadRecord(id="old-theme", display_name="Theme", target_kind=TargetKind.THEME,
                              canonical_key="theme:test:1", download_status=DownloadStatus.DOWNLOADED,
                              use_status=UseStatus.READY, ever_installed=True, file_exists=False)
    manager.store.add(previous)
    record_id, duplicate = manager.enqueue("Theme", target_kind=TargetKind.THEME, canonical_key="theme:test:1")
    assert not duplicate
    assert record_id != previous.id
    assert manager.store.find(previous.id) is None


def test_late_worker_success_cannot_replace_cancelled_state(tmp_path) -> None:
    manager = DownloadsManager(str(tmp_path), lambda: {})
    record = DownloadRecord(
        id="download-race",
        display_name="Race",
        download_status=DownloadStatus.DOWNLOADING,
    )
    manager.store.add(record)

    manager.action_cancel_download(record.id)
    manager._on_download_finished(record.id, True, "", str(tmp_path / "late.zip"))

    assert record.download_status == DownloadStatus.CANCELLED
    assert record.use_status == UseStatus.CANCELLED
    assert record.file_exists is False


def test_stale_retry_generation_cannot_remove_active_worker(tmp_path) -> None:
    manager = DownloadsManager(str(tmp_path), lambda: {})
    record = DownloadRecord(
        id="download-retry-race",
        display_name="Race",
        download_status=DownloadStatus.DOWNLOADING,
    )
    manager.store.add(record)
    active_worker = object()
    manager._workers[record.id] = active_worker
    manager._download_generations[record.id] = 2

    manager._on_download_finished(
        record.id, True, "", str(tmp_path / "stale.zip"), generation=1
    )

    assert manager._workers[record.id] is active_worker
    assert record.download_status == DownloadStatus.DOWNLOADING


def test_clear_downloads_removes_generation_for_deleted_record(tmp_path) -> None:
    manager = DownloadsManager(str(tmp_path), lambda: {})
    record = DownloadRecord(
        id="done", display_name="Done", download_status=DownloadStatus.DOWNLOADED
    )
    manager.store.add(record)
    manager._download_generations[record.id] = 3

    manager.clear_downloads()

    assert record.id not in manager._download_generations


def test_manual_setup_result_is_not_reported_as_installed(tmp_path) -> None:
    manager = DownloadsManager(str(tmp_path), lambda: {})
    record = DownloadRecord(
        id="wip-84933",
        display_name="DELTARUNE Multiplayer Mod!",
        download_status=DownloadStatus.DOWNLOADED,
        use_status=UseStatus.USING,
        file_path=str(tmp_path / "multiplayer.zip"),
        file_exists=True,
    )
    manager.store.add(record)
    completions = []
    manager.use_completed.connect(lambda: completions.append(True))

    manager._on_use_finished(record.id, False, True, "")

    assert record.use_status == UseStatus.NEEDS_MANUAL
    assert record.ever_installed is False
    assert completions == []


def test_gamebanana_update_uses_its_snapshotted_mods_directory(tmp_path, monkeypatch) -> None:
    queued_profile = tmp_path / "queued-profile"
    active_profile = tmp_path / "active-profile"
    queued_profile.mkdir()
    active_profile.mkdir()
    archive = tmp_path / "update.zip"
    archive.write_bytes(b"archive")
    manager = DownloadsManager(str(tmp_path), lambda: {})
    manager.set_app_context(mods_dir=str(active_profile))
    record = DownloadRecord(
        id="profile-bound-update",
        display_name="Update",
        target_kind=TargetKind.MOD,
        file_path=str(archive),
        file_exists=True,
        metadata={
            "target_mods_dir": str(queued_profile),
            "gb_mod_id": 42,
            "gb_file_id": 77,
            "timestamp": 123,
        },
    )
    manager.store.add(record)
    captured = {}

    class Worker:
        def __init__(self, **kwargs) -> None:
            captured.update(kwargs)
            self.use_finished = SimpleNamespace(connect=lambda _callback: None)

        def start(self) -> None:
            pass

    monkeypatch.setattr("workers.use_worker.UseWorker", Worker)

    manager._start_use(record.id)
    manager._remember_gamebanana_file(record)

    assert captured["mods_dir"] == str(queued_profile)
    saved = json.loads((queued_profile / "mods_data.json").read_text(encoding="utf-8"))
    assert saved["gb_mod_42"]["gamebanana_file_id"] == 77
    assert saved["gb_mod_42"]["gamebanana_file_timestamp"] == 123
    assert not (active_profile / "mods_data.json").exists()


def _gamebanana_record(tmp_path, **metadata) -> DownloadRecord:
    return DownloadRecord(
        id="gb",
        target_kind=TargetKind.MOD,
        metadata={"target_mods_dir": str(tmp_path), "gb_mod_id": 42, **metadata},
    )


def test_installed_gamebanana_file_replaces_the_previous_marker(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr("time.time", lambda: 1000.5)
    (tmp_path / "mods_data.json").write_text(
        json.dumps(
            {
                "gb_mod_42": {
                    "playtime_hours": 2.0,
                    "gamebanana_file_id": 1,
                    "gamebanana_file_timestamp": 10,
                    "gamebanana_file_version": "1.0",
                    "gamebanana_file_name": "old.zip",
                },
                "gb_mod_7": {"playtime_hours": 1.0},
            }
        ),
        encoding="utf-8",
    )
    manager = DownloadsManager(str(tmp_path), lambda: {})

    manager._remember_gamebanana_file(
        _gamebanana_record(tmp_path, gb_file_id=2, file_version="", file_name="new.zip")
    )

    assert json.loads((tmp_path / "mods_data.json").read_text(encoding="utf-8")) == {
        "gb_mod_42": {
            "playtime_hours": 2.0,
            "gamebanana_file_id": 2,
            "gamebanana_file_version": "",
            "gamebanana_file_name": "new.zip",
            "gamebanana_installed_at": 1000,
        },
        "gb_mod_7": {"playtime_hours": 1.0},
    }


def test_unreadable_mod_data_is_not_overwritten_by_the_marker(tmp_path) -> None:
    (tmp_path / "mods_data.json").write_text("{broken", encoding="utf-8")
    manager = DownloadsManager(str(tmp_path), lambda: {})

    manager._remember_gamebanana_file(_gamebanana_record(tmp_path, gb_file_id=2))

    assert (tmp_path / "mods_data.json").read_text(encoding="utf-8") == "{broken"


def test_manual_install_of_a_download_remembers_its_gamebanana_file(tmp_path) -> None:
    manager = DownloadsManager(str(tmp_path), lambda: {})
    record = _gamebanana_record(tmp_path, gb_file_id=5, timestamp=50)
    manager.store.add(record)

    manager._complete_manual_install(record)

    saved = json.loads((tmp_path / "mods_data.json").read_text(encoding="utf-8"))
    assert saved["gb_mod_42"]["gamebanana_file_id"] == 5
    assert saved["gb_mod_42"]["gamebanana_file_timestamp"] == 50
    assert record.ever_installed


def test_installs_run_one_at_a_time(tmp_path, monkeypatch):
    manager = DownloadsManager(str(tmp_path), lambda: {})
    manager.set_app_context(mods_dir=str(tmp_path))
    archive = tmp_path / "mod.zip"
    archive.write_bytes(b"x")
    running = DownloadRecord(id="running", target_kind=TargetKind.MOD, use_status=UseStatus.USING, file_path=str(archive), file_exists=True)
    waiting = DownloadRecord(id="waiting", target_kind=TargetKind.MOD, file_path=str(archive), file_exists=True)
    manager.store.add(running)
    manager.store.add(waiting)
    manager._workers["running"] = Mock()
    retries = []
    monkeypatch.setattr("services.downloads.manager.QTimer.singleShot", lambda ms, callback: retries.append((ms, callback)))

    manager._start_use("waiting")

    assert waiting.use_status != UseStatus.USING
    assert len(retries) == 1


def test_late_install_result_cannot_retire_a_retry(tmp_path, monkeypatch):
    manager = DownloadsManager(str(tmp_path), lambda: {})
    manager.set_app_context(mods_dir=str(tmp_path))
    record = DownloadRecord(id="mod", file_path="mod.zip", file_exists=True)
    manager.store.add(record)
    monkeypatch.setattr("workers.use_worker.UseWorker.start", lambda _worker: None)
    manager._start_use(record.id)
    worker = manager._workers[record.id]
    manager.action_cancel_download(record.id)
    monkeypatch.setattr("workers.download_worker.DownloadWorker.start", lambda _worker: None)
    record.source_url = "https://example.com/mod.zip"
    manager.action_retry(record.id)
    retry = manager._workers[record.id]

    worker.use_finished.emit(record.id, True, False, "")

    assert manager._workers.get(record.id) is retry
    assert not record.ever_installed


def test_queued_install_does_not_run_twice(tmp_path, monkeypatch):
    manager = DownloadsManager(str(tmp_path), lambda: {})
    manager.set_app_context(mods_dir=str(tmp_path))
    archive = tmp_path / "mod.zip"
    archive.touch()
    record = DownloadRecord(id="mod", file_path=str(archive), file_exists=True, use_status=UseStatus.READY)
    manager.store.add(record)
    later = []
    monkeypatch.setattr("services.downloads.manager.QTimer.singleShot", lambda _ms, callback: later.append(callback))
    start = Mock()
    monkeypatch.setattr("workers.use_worker.UseWorker.start", start)
    manager._auto_manual_active = "other"
    manager._start_use(record.id)
    manager._start_use(record.id)
    manager._auto_manual_active = None
    later.pop(0)()
    manager._on_use_finished(record.id, True, False, "")
    if later:
        later.pop(0)()

    start.assert_called_once()


def _finished_mod_record(**changes):
    return DownloadRecord(id="old", display_name="Mod", canonical_key="gb_mod_1_2", download_status=DownloadStatus.DOWNLOADED,
                          use_status=UseStatus.READY, file_exists=False, **changes)


@pytest.mark.parametrize(
    "changes",
    [
        {"ever_installed": True},
        {"use_status": UseStatus.NEEDS_MANUAL},
        {"use_status": UseStatus.FAILED},
        {"use_status": UseStatus.CANCELLED},
    ],
)
def test_a_mod_can_be_downloaded_again_after_a_finished_attempt(tmp_path, monkeypatch, changes):
    manager = DownloadsManager(str(tmp_path), lambda: {})
    started = []
    monkeypatch.setattr(manager, "_start_download", started.append)
    previous = _finished_mod_record()
    for name, value in changes.items():
        setattr(previous, name, value)
    manager.store.add(previous)

    record_id, duplicate = manager.enqueue("Mod", canonical_key="gb_mod_1_2")

    assert not duplicate
    assert record_id != previous.id
    assert manager.store.find(previous.id) is None
    assert len(started) == 1


@pytest.mark.parametrize(
    "changes",
    [
        {"download_status": DownloadStatus.DOWNLOADING},
        {"use_status": UseStatus.USING},
        {"use_status": UseStatus.PENDING_AUTO},
        {"use_status": UseStatus.READY},  # downloaded and waiting for the user to install it
    ],
)
def test_a_mod_that_is_active_or_waiting_is_not_queued_twice(tmp_path, monkeypatch, changes):
    manager = DownloadsManager(str(tmp_path), lambda: {})
    monkeypatch.setattr(manager, "_start_download", lambda _record: None)
    previous = _finished_mod_record()
    for name, value in changes.items():
        setattr(previous, name, value)
    manager.store.add(previous)

    assert manager.enqueue("Mod", canonical_key="gb_mod_1_2") == (previous.id, True)


@pytest.mark.parametrize(("always_manual", "queued"), [(False, ["manual"]), (True, [])])
def test_a_mod_that_needs_manual_install_is_tried_automatically_unless_the_setting_forbids_it(
    tmp_path, qapp, monkeypatch, always_manual, queued
):
    manager = DownloadsManager(str(tmp_path), lambda: {"manual_install_always": always_manual})
    record = DownloadRecord(id="manual", display_name="Mod", target_kind=TargetKind.MOD)
    manager._store.add(record)
    monkeypatch.setattr(manager, "_next_auto_manual", Mock())

    manager._on_use_finished("manual", False, True, "")

    assert manager._auto_manual_queue == queued
    stored = manager._store.find("manual")
    assert stored is not None
    assert stored.use_status == UseStatus.NEEDS_MANUAL


def test_each_download_attempt_uses_its_own_target_path(tmp_path, monkeypatch) -> None:
    manager = DownloadsManager(str(tmp_path), lambda: {})
    record = DownloadRecord(
        id="download-attempt-paths",
        display_name="Mod",
        source_url="https://example.com/mod.zip",
        download_status=DownloadStatus.QUEUED,
    )
    manager.store.add(record)
    paths = []

    def fake_worker(_record_id, _url, target_path, **_kwargs):
        paths.append(target_path)
        return Mock()

    monkeypatch.setattr("workers.download_worker.DownloadWorker", fake_worker)

    manager._start_download(record)
    manager._start_download(record)

    assert paths[0] != paths[1]
    assert all(Path(p).name.startswith(f"{record.id}__") for p in paths)


def test_download_generations_keep_advancing_across_cancel_and_retries(
    tmp_path, monkeypatch
) -> None:
    manager = DownloadsManager(str(tmp_path), lambda: {})
    record = DownloadRecord(
        id="cancel-retry-gen",
        display_name="Mod",
        source_url="https://example.com/mod.zip",
        download_status=DownloadStatus.QUEUED,
    )
    manager.store.add(record)
    attempts = []

    def fake_worker(_record_id, _url, target_path, **_kwargs):
        worker = Mock()
        worker.download_finished = SimpleNamespace(
            connect=lambda callback: attempts.append((target_path, callback))
        )
        return worker

    monkeypatch.setattr("workers.download_worker.DownloadWorker", fake_worker)

    manager._start_download(record)
    manager.action_cancel_download(record.id)
    manager.action_retry(record.id)
    attempts[1][1](record.id, False, "network error", "")
    manager.action_retry(record.id)

    assert len({path for path, _ in attempts}) == 3
    attempts[0][1](record.id, True, "", attempts[0][0])
    assert record.download_status == DownloadStatus.DOWNLOADING
    assert manager._workers[record.id] is not None



def test_gamebanana_marker_is_written_under_the_mod_data_lock(tmp_path) -> None:
    held = []

    class Lock:
        def __enter__(self) -> None:
            held.append(True)

        def __exit__(self, *_args: object) -> None:
            held.append(False)

    manager = DownloadsManager(str(tmp_path), lambda: {})
    manager.set_app_context(mods_dir=str(tmp_path), metadata_lock=Lock())
    manager.set_app_context(mods_dir=str(tmp_path))

    manager._remember_gamebanana_file(_gamebanana_record(tmp_path, gb_file_id=2))

    assert held == [True, False]
    assert (tmp_path / "mods_data.json").is_file()


def test_switching_profile_keeps_the_plugin_and_theme_targets(tmp_path) -> None:
    manager = DownloadsManager(str(tmp_path), lambda: {})
    plugin_install_service = Mock()
    manager.set_app_context(
        mods_dir=str(tmp_path / "first"), plugin_install_service=plugin_install_service, themes_dir=str(tmp_path / "themes")
    )
    manager.set_app_context(mods_dir=str(tmp_path / "second"))

    assert manager.mods_dir == str(tmp_path / "second")
    assert manager._plugin_install_service is plugin_install_service
    assert manager._themes_dir == str(tmp_path / "themes")


def test_manual_setup_takes_a_download_that_is_not_an_archive(tmp_path):
    manager = DownloadsManager(str(tmp_path), lambda: {})
    download = tmp_path / "0a1b__g2__skin.win"
    download.write_bytes(b"payload")
    record = DownloadRecord(id="raw", display_name="Skin", file_path=str(download), metadata={"gb_mod_id": 1})

    temp_dir, content_path, _metadata, game = manager._extract_for_manual(record)

    assert (Path(content_path) / "skin.win").read_bytes() == b"payload"
    assert game is None
    shutil.rmtree(temp_dir)


def test_manual_setup_that_cannot_start_tells_the_user_and_keeps_the_record(tmp_path, monkeypatch):
    manager = DownloadsManager(str(tmp_path), lambda: {})
    record = DownloadRecord(id="lost", display_name="Mod", file_path=str(tmp_path / "gone.zip"))
    manager.store.add(record)
    shown = Mock()
    monkeypatch.setattr(manager, "_show_manual_setup_error", shown)

    manager._open_manual_install_dialog(record)

    shown.assert_called_once()
    stored = manager.store.find("lost")
    assert stored is not None
    assert stored.use_status == UseStatus.NEEDS_MANUAL
    assert stored.error_message


def test_continue_setup_waits_for_a_running_install(tmp_path, qapp, monkeypatch):
    manager = DownloadsManager(str(tmp_path), lambda: {})
    record = DownloadRecord(id="second", display_name="Mod", use_status=UseStatus.NEEDS_MANUAL)
    manager.store.add(record)
    active = []
    opened = Mock(side_effect=lambda *_args: active.append(manager._auto_manual_active))
    later = []
    monkeypatch.setattr(manager, "_open_manual_install_dialog", opened)
    monkeypatch.setattr("services.downloads.manager.QTimer.singleShot", lambda _ms, call: later.append(call))
    manager._auto_manual_active = "first"
    manager._auto_manual_queue.append("second")

    manager.action_continue_setup("second")

    manager.action_continue_setup("second")

    opened.assert_not_called()
    assert record.waiting_for_install
    assert len(later) == 1
    assert manager._auto_manual_queue == []
    assert not DownloadRecord.from_dict(record.to_dict()).waiting_for_install
    manager._auto_manual_active = None
    later.pop()()
    assert active == ["second"]
    assert manager._auto_manual_active is None
    assert not record.waiting_for_install


@pytest.mark.parametrize("ending", ["delete", "cancel"])
def test_removing_or_cancelling_a_record_ends_its_wait(tmp_path, qapp, monkeypatch, ending):
    manager = DownloadsManager(str(tmp_path), lambda: {})
    record = DownloadRecord(id="waiting", display_name="Mod", use_status=UseStatus.NEEDS_MANUAL)
    manager.store.add(record)
    opened, later = Mock(), []
    monkeypatch.setattr(manager, "_open_manual_install_dialog", opened)
    monkeypatch.setattr("services.downloads.manager.QTimer.singleShot", lambda _ms, call: later.append(call))
    presenter = SimpleNamespace(is_converting=True)
    monkeypatch.setattr(manager, "_resolve_presenter_parent", lambda _parent: (None, presenter))
    manager.action_continue_setup("waiting")

    getattr(manager, "action_delete" if ending == "delete" else "action_cancel_download")("waiting")
    presenter.is_converting = False
    later.pop()()

    opened.assert_not_called()
    assert ending == "delete" or not record.waiting_for_install
    assert not later


def test_a_long_file_name_keeps_its_extension():
    name = "my_very_long_frickbears3_custom_music_replacement_track_version_two_final_mix.ogg"

    assert _safe_filename(name) == name[:76] + ".ogg"
    assert _safe_filename("a" * 90) == "a" * 80
    assert _safe_filename("skin?.win") == "skin_.win"
