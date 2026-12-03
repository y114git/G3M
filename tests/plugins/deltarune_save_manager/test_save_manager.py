"""Unit tests for Deltarune save manager plugin."""

from __future__ import annotations

import importlib.util
import shutil
import sys
from pathlib import Path
from types import SimpleNamespace

SAVE_MANAGER_PATH = (
    Path(__file__).resolve().parents[3]
    / "catalog"
    / "plugins"
    / "deltarune_save_manager"
    / "save_manager.py"
)


class _PluginSettings:
    def __init__(self) -> None:
        self.data = {}

    def get_config(self, key, default=None):
        return self.data.get(key, default)

    def set_config(self, key, value) -> None:
        self.data[key] = value


class _Feedback:
    def __init__(self) -> None:
        self.messages = []

    def show_message(self, *args, **kwargs) -> None:
        self.messages.append((args, kwargs))

    def ask_question(self, *_args, **_kwargs) -> bool:
        return True


class _SettingsManager:
    def pick_directory(self, *_args, **_kwargs) -> str:
        return ""


def _module():
    name = "_deltarune_save_manager_plugin_tests"
    spec = importlib.util.spec_from_file_location(name, SAVE_MANAGER_PATH)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def _manager(module):
    return module.SaveManager(
        app_state=SimpleNamespace(
            local_config={},
            game_mode=SimpleNamespace(game_id="deltarune", steam_app_id="1671210"),
        ),
        feedback_manager=_Feedback(),
        settings_manager=_SettingsManager(),
        plugin_api=_PluginSettings(),
        parent=None,
    )


def test_apply_collection_rollback_removes_saves_created_in_empty_main_slots(
    tmp_path, monkeypatch
):
    module = _module()
    manager = _manager(module)
    saves = tmp_path / "saves"
    collection = saves / "Collection_0"
    saves.mkdir()
    collection.mkdir()
    (saves / "filech1_2").write_text("existing_main", encoding="utf-8")
    (collection / "filech1_0").write_text("col_slot_0", encoding="utf-8")
    (collection / "filech1_3").write_text("col_fin_0", encoding="utf-8")
    (collection / "filech1_2").write_text("col_slot_2", encoding="utf-8")
    manager.save_path = str(saves)

    real_copy2 = shutil.copy2

    def fail_on_slot_2(src, dst, *args, **kwargs):
        if Path(dst).name == "filech1_2" and Path(dst).parent == saves:
            raise OSError("copy failed")
        return real_copy2(src, dst, *args, **kwargs)

    monkeypatch.setattr(module.shutil, "copy2", fail_on_slot_2)

    assert manager.apply_collection_saves_for_launch(0) == {}
    assert not (saves / "filech1_0").exists()
    assert not (saves / "filech1_3").exists()
    assert (saves / "filech1_2").read_text(encoding="utf-8") == "existing_main"


def test_external_save_import_uses_source_slot_finish_file_and_clears_stale_finish(
    tmp_path, monkeypatch
):
    module = _module()
    manager = _manager(module)
    saves = tmp_path / "saves"
    external = tmp_path / "external"
    saves.mkdir()
    external.mkdir()
    manager.save_path = str(saves)

    monkeypatch.setattr(
        module.QInputDialog,
        "getItem",
        lambda *_args, **_kwargs: (module.tr("dialogs.external_file"), True),
    )

    (external / "filech2_0").write_text("ext_main", encoding="utf-8")
    (external / "filech2_3").write_text("ext_fin", encoding="utf-8")
    monkeypatch.setattr(
        module,
        "get_open_file_name",
        lambda *_args, **_kwargs: (str(external / "filech2_0"), ""),
    )

    assert manager.action_import_export(2, 2, True) is True
    assert (saves / "filech2_2").read_text(encoding="utf-8") == "ext_main"
    assert (saves / "filech2_5").read_text(encoding="utf-8") == "ext_fin"

    (external / "filech2_3").unlink()
    assert manager.action_import_export(2, 2, True) is True
    assert not (saves / "filech2_5").exists()


def test_reindex_collections_preserves_numeric_index_order(tmp_path):
    module = _module()
    manager = _manager(module)
    saves = tmp_path / "saves"
    saves.mkdir()
    (saves / "Zeta_2").mkdir()
    (saves / "Alpha_10").mkdir()
    manager.save_path = str(saves)

    manager._reindex_collections()

    assert manager.list_collections() == ["Zeta_0", "Alpha_1"]


def test_apply_collection_rollback_removes_partial_file_when_copy_fails_on_empty_slot(
    tmp_path, monkeypatch
):
    module = _module()
    manager = _manager(module)
    saves = tmp_path / "saves"
    collection = saves / "Collection_0"
    saves.mkdir()
    collection.mkdir()
    (collection / "filech1_0").write_text("col_slot_0", encoding="utf-8")
    (collection / "filech1_3").write_text("col_fin_0", encoding="utf-8")
    manager.save_path = str(saves)

    real_copy2 = shutil.copy2

    def partial_copy_fail_on_fin(src, dst, *args, **kwargs):
        if Path(dst).name == "filech1_3" and Path(dst).parent == saves:
            Path(dst).write_text("partial", encoding="utf-8")
            raise OSError("disk full")
        return real_copy2(src, dst, *args, **kwargs)

    monkeypatch.setattr(module.shutil, "copy2", partial_copy_fail_on_fin)

    assert manager.apply_collection_saves_for_launch(0) == {}
    assert not (saves / "filech1_0").exists()
    assert not (saves / "filech1_3").exists()

