"""Unit tests for strict installed-mod state."""

import json
import os
from pathlib import Path
from types import SimpleNamespace

import pytest

from models.exceptions import ModUninstallationError
from models.mod_models import BrowserModInfo, LocalModInfo
from services.mod.service import ModManager
from utils.file_utils import load_json, save_json
from utils.mod.config import MOD_CONFIG_VERSION


def _installed(app_state, mod_id, folder_name=None):
    folder = os.path.join(app_state.mods_dir, folder_name or mod_id)
    os.makedirs(folder)
    save_json(os.path.join(folder, "mod_config.json"), _config(mod_id))
    return folder


def _config(mod_id="local_operation", target="${game_path}/chapter2_windows/data.win"):
    return {
        "config_version": MOD_CONFIG_VERSION,
        "id": mod_id,
        "name": "Operation Mod",
        "version": "1.0.0",
        "authors": ["Author"],
        "game": "deltarune",
        "files": [
            {
                "source": "${mod_path}/patch.xdelta",
                "target": target,
                "type": "patch",
            }
        ],
    }


def test_operation_mods_are_visible_in_the_sections_targeted_by_operations():
    config = _config()
    manager = ModManager.__new__(ModManager)
    local_mod = LocalModInfo.from_dict(config)
    vars(manager)["_get_mods_cache"] = lambda: {
        "local_operation": SimpleNamespace(config_data=config)
    }

    assert local_mod.sections == frozenset({"deltarune_2"})
    assert manager.mod_has_files_for_chapter(local_mod, "deltarune_2")
    assert not manager.mod_has_files_for_chapter(local_mod, "deltarune_3")


def test_create_mod_object_refreshes_the_existing_local_operation_model():
    manager = ModManager.__new__(ModManager)
    manager._BROWSER_ONLY_DATE_FIELD = "created_date"
    existing = LocalModInfo.from_dict(_config())

    refreshed = manager.create_mod_object_from_info(
        _config(target="${game_path}/chapter4_windows/data.win")
        | {"name": "Updated", "playtime_hours": 0.5},
        [existing],
    )

    assert refreshed is existing
    assert existing.name == "Updated"
    assert existing.sections == frozenset({"deltarune_4"})
    assert existing.playtime_hours == pytest.approx(0.5)


def test_create_mod_object_keeps_remote_listing_separate():
    manager = ModManager.__new__(ModManager)
    manager._BROWSER_ONLY_DATE_FIELD = "created_date"
    remote = BrowserModInfo(
        id="gb_mod_1",
        name="Remote",
        version="1.0.0",
        authors=["Author"],
        description="Description",
        game="deltarune",
    )

    imported = manager.create_mod_object_from_info(_config("gb_mod_1"), [remote])

    assert imported is not remote
    assert remote.name == "Remote"
    assert imported is not None
    assert imported.sections == frozenset({"deltarune_2"})


def test_load_local_mods_refreshes_sections_after_config_edit(app_state, feedback_service):
    mod_folder = os.path.join(app_state.mods_dir, "operation")
    os.makedirs(mod_folder, exist_ok=True)
    save_json(os.path.join(mod_folder, "mod_config.json"), _config("local_operation"))
    manager = ModManager(app_state, feedback_service)
    existing = LocalModInfo.from_dict(_config("local_operation"))
    app_state.all_mods = [existing]

    save_json(
        os.path.join(mod_folder, "mod_config.json"),
        _config("local_operation", "${game_path}/chapter4_windows/data.win"),
    )
    assert manager.load_local_mods()

    assert app_state.all_mods == [existing]
    assert existing.sections == frozenset({"deltarune_4"})


def test_load_local_mods_treats_every_installed_id_alike(app_state, feedback_service):
    for mod_id in ("dojo_plus", "local_operation"):
        folder = os.path.join(app_state.mods_dir, mod_id)
        os.makedirs(folder, exist_ok=True)
        save_json(os.path.join(folder, "mod_config.json"), {**_config(mod_id), "tags": ["gameplay"]})
    manager = ModManager(app_state, feedback_service)
    app_state.all_mods = []

    assert manager.load_local_mods()
    assert manager.load_local_mods()  # a second pass refreshes the mods it already holds

    assert {mod.id: mod.tags for mod in app_state.all_mods} == {
        "dojo_plus": ["gameplay"],
        "local_operation": ["gameplay"],
    }


def test_uninstall_preserves_uninstall_error_when_feedback_fails(
    app_state, feedback_service, monkeypatch
):
    manager = ModManager(app_state, feedback_service)
    monkeypatch.setattr(
        manager,
        "delete_mod_files",
        lambda *_args, **_kwargs: (_ for _ in ()).throw(
            PermissionError(13, "Permission denied", "C:/mods/ghost_mod")
        ),
    )
    monkeypatch.setattr(feedback_service, "show_message", lambda *_args: None)

    with pytest.raises(ModUninstallationError):
        manager.uninstall_mod(SimpleNamespace(id="ghost_mod", name="Ghost Mod"))


def test_record_playtime_quarantines_corrupt_metadata(app_state):
    manager = ModManager.__new__(ModManager)
    manager.app_state = app_state
    with open(app_state.mods_metadata_path, "w", encoding="utf-8") as file:
        file.write('{"mod":')

    manager.add_playtime_hours(["mod"], 1.0)

    assert load_json(app_state.mods_metadata_path) == {"mod": {"playtime_hours": 1.0}}


def test_metadata_migration_holds_the_lock_until_it_has_written(app_state, feedback_service, monkeypatch):
    import threading

    import services.mod.service as service

    _installed(app_state, "gb_mod_1")
    save_json(app_state.mods_metadata_path, {})
    manager = ModManager(app_state, feedback_service)
    acquired = []

    def migrate(_config, metadata):
        # a download writing its marker meanwhile must wait instead of being overwritten
        def probe():
            got = app_state.mods_metadata_lock.acquire(timeout=0.3)
            acquired.append(got)
            if got:
                app_state.mods_metadata_lock.release()

        thread = threading.Thread(target=probe)
        thread.start()
        thread.join()
        metadata["gb_mod_1"] = {"added_date": "x"}
        return None, True

    monkeypatch.setattr(service, "migrate_mod_metadata", migrate)

    manager.migrate_metadata_from_local_configs()

    assert acquired == [False]


def test_record_playtime_keeps_metadata_when_the_file_is_locked(app_state, monkeypatch):
    manager = ModManager.__new__(ModManager)
    manager.app_state = app_state
    with open(app_state.mods_metadata_path, "w", encoding="utf-8") as file:
        file.write('{"other": {"playtime_hours": 5}}')
    real_open = open

    def locked(path, *args, **kwargs):
        if str(path) == str(app_state.mods_metadata_path):
            raise PermissionError(13, "Permission denied", str(path))
        return real_open(path, *args, **kwargs)

    monkeypatch.setattr("builtins.open", locked)
    manager.add_playtime_hours(["mod"], 1.0)
    monkeypatch.undo()

    assert load_json(app_state.mods_metadata_path) == {"other": {"playtime_hours": 5}}


def test_uninstall_reports_a_folder_that_could_not_be_removed(app_state, feedback_service, monkeypatch, tmp_path):
    folder = Path(_installed(app_state, "stuck_mod"))
    manager = ModManager(app_state, feedback_service)
    monkeypatch.setattr("utils.file_utils.safe_rmtree", lambda *_args, **_kwargs: False)
    monkeypatch.setattr(feedback_service, "show_message", lambda *_args: None)

    with pytest.raises(ModUninstallationError):
        manager.uninstall_mod(SimpleNamespace(id="stuck_mod", name="Stuck", folder_path=str(folder)))

    assert folder.exists()


def test_delete_never_falls_back_to_a_path_built_from_the_mod_name(app_state, feedback_service):
    other = _installed(app_state, "other_mod", folder_name="Shared")
    manager = ModManager(app_state, feedback_service)

    for name in ("Shared", "..", "."):
        manager.delete_mod_files(SimpleNamespace(id="gone_mod", name=name, folder_path=""))

    assert os.path.isdir(other)
    assert os.path.isdir(app_state.mods_dir)


def test_delete_refuses_a_folder_that_holds_another_mod(app_state, feedback_service):
    other = _installed(app_state, "other_mod")
    manager = ModManager(app_state, feedback_service)

    with pytest.raises(OSError, match="not the folder of mod gone_mod"):
        manager.delete_mod_files(SimpleNamespace(id="gone_mod", name="Gone", folder_path=other))

    assert os.path.isdir(other)


def test_delete_removes_the_mods_own_folder(app_state, feedback_service):
    folder = _installed(app_state, "own_mod", folder_name="Own Folder")
    manager = ModManager(app_state, feedback_service)

    manager.delete_mod_files(SimpleNamespace(id="own_mod", name="Own", folder_path=folder))

    assert not os.path.exists(folder)


def test_unreadable_metadata_is_never_written_back(app_state, feedback_service, monkeypatch):
    _installed(app_state, "new_mod")
    save_json(app_state.mods_metadata_path, {"kept": {"playtime_hours": 3}})
    manager = ModManager(app_state, feedback_service)
    real_open = open

    def locked_open(path, *args, **kwargs):
        if os.fspath(path) == app_state.mods_metadata_path and "w" not in (args[0] if args else kwargs.get("mode", "r")):
            raise PermissionError(13, "locked", path)
        return real_open(path, *args, **kwargs)

    monkeypatch.setattr("builtins.open", locked_open)
    manager.get_installed_mods_list()
    manager.add_playtime_hours(["kept"], 1.0)
    monkeypatch.undo()

    assert load_json(app_state.mods_metadata_path) == {"kept": {"playtime_hours": 3}}


def test_listing_keeps_metadata_of_mods_whose_config_failed_to_load(app_state, feedback_service):
    folder = _installed(app_state, "broken_mod")
    with open(os.path.join(folder, "mod_config.json"), "w", encoding="utf-8") as file:
        file.write("{")
    save_json(app_state.mods_metadata_path, {"broken_mod": {"playtime_hours": 5}})
    manager = ModManager(app_state, feedback_service)

    manager.get_installed_mods_list()

    assert load_json(app_state.mods_metadata_path)["broken_mod"] == {"playtime_hours": 5}


def test_switching_in_a_saved_version_forgets_the_gamebanana_file(app_state, monkeypatch):
    monkeypatch.setattr("time.time", lambda: 500.0)
    manager = ModManager.__new__(ModManager)
    manager.app_state = app_state
    with open(app_state.mods_metadata_path, "w", encoding="utf-8") as file:
        json.dump(
            {
                "gb_mod_1": {
                    "playtime_hours": 1.5,
                    "gamebanana_file_id": 3,
                    "gamebanana_file_timestamp": 30,
                    "gamebanana_file_version": "2.0",
                    "gamebanana_file_name": "mod.zip",
                    "gamebanana_installed_at": 40,
                }
            },
            file,
        )

    manager.forget_gamebanana_file("gb_mod_1")
    manager.forget_gamebanana_file("local_mod")

    with open(app_state.mods_metadata_path, encoding="utf-8") as file:
        assert json.load(file) == {
            "gb_mod_1": {"playtime_hours": 1.5, "gamebanana_installed_at": 500, "gamebanana_file_version": ""}
        }
