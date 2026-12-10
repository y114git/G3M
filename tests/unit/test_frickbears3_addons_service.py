"""Unit tests for FRICKBEARS3 addon detection, conversion, and apply flows."""

import json
from pathlib import Path

import pytest

from services.frickbears3_addons_service import Frickbears3AddonsService


def _write_text(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def _write_bytes(path: Path, content: bytes = b"x") -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content)


def _write_guard_layout(root: Path, *, full_name: str = "Guard Test") -> None:
    _write_text(
        root / "extras_info.txt",
        json.dumps({"FULL_NAME": full_name, "DESCRIPTION": "Guard description"}),
    )
    _write_text(root / "opening_dialogue.txt", '{"DIALOGUE":["hello"]}')
    for file_name in (
        "icon.png",
        "portrait.png",
        "selection.png",
        "reflection.png",
    ):
        _write_bytes(root / file_name)


def test_frickbears3_service_detects_single_root_addon_layout(tmp_path):
    service = Frickbears3AddonsService()
    extract_dir = tmp_path / "extract"
    guard_root = extract_dir / "Goomba"
    _write_guard_layout(guard_root, full_name="Goomba")

    inspection = service.inspect_extracted_archive(str(extract_dir))

    assert inspection.eligible is True
    assert inspection.entries == [("addons", "Goomba", str(guard_root))]


def test_frickbears3_service_detects_flat_root_addon_layout(tmp_path):
    service = Frickbears3AddonsService()
    extract_dir = tmp_path / "extract"
    _write_guard_layout(extract_dir, full_name="Blox")

    inspection = service.inspect_extracted_archive(str(extract_dir))

    assert inspection.eligible is True
    assert inspection.entries == [("addons", "Blox", str(extract_dir))]


def test_frickbears3_service_rejects_weak_signature(tmp_path):
    service = Frickbears3AddonsService()
    extract_dir = tmp_path / "extract"
    root = extract_dir / "BrokenGuard"
    _write_text(root / "extras_info.txt", json.dumps({"FULL_NAME": "BrokenGuard"}))
    _write_bytes(root / "icon.png")

    inspection = service.inspect_extracted_archive(str(extract_dir))

    assert inspection.eligible is False


def test_frickbears3_service_converts_addon_archive_to_g3m_mod(tmp_path):
    service = Frickbears3AddonsService()
    extract_dir = tmp_path / "extract"
    guard_root = extract_dir / "Goomba"
    _write_guard_layout(guard_root, full_name="Goomba")

    mods_dir = tmp_path / "mods"
    result = service.convert_extracted_archive(
        str(extract_dir),
        str(mods_dir),
        source_file_path="goomba.zip",
        gamebanana_metadata={
            "name": "GOOMBA ~ CUSTOM GUARD",
            "mod_id": 42,
            "game": "frickbears3",
            "icon": "https://images.example.com/goomba.png",
        },
    )

    result_path = Path(result)
    config = json.loads((result_path / "mod_config.json").read_text("utf-8"))
    assert config["config_version"] == "2.0.0"
    assert config["name"] == "GOOMBA ~ CUSTOM GUARD"
    assert config["id"] == "gb_mod_42"
    assert config["game"] == "frickbears3"
    assert config["icon"] == "https://images.example.com/goomba.png"
    assert config["files"] == [
        {
            "source": "${mod_path}/addons/",
            "target": "${game_data_path}/addons/",
            "type": "extract",
        }
    ]
    assert (result_path / "addons" / "Goomba" / "extras_info.txt").exists()
    assert (result_path / "addons" / "Goomba" / "icon.png").exists()


def test_frickbears3_addon_config_gets_the_fb_addon_tag():
    config = Frickbears3AddonsService._build_config_data(
        "Goomba", {"tags": ["Translation", "tag_1", "FB Addon"]}, ["addons"]
    )

    assert config["tags"] == ["FB-Addon", "textedit", "other"]


def _inspect(extract_dir: Path, archive: str = "mod.zip") -> list[tuple[str, str]] | None:
    inspection = Frickbears3AddonsService().inspect_extracted_archive(
        str(extract_dir), source_file_path=archive, game_known=True
    )
    return [(kind, name) for kind, name, _ in inspection.entries] if inspection.eligible else None


def _write_skin(root: Path) -> None:
    _write_text(root / "data.txt", '{"Name": "Skin"}')
    _write_bytes(root / "sprites" / "portrait.png")


def _write_office(root: Path) -> None:
    _write_bytes(root / "wall_front.png")
    _write_bytes(root / "cameras" / "cam01.png")


def test_guards_skins_and_offices_install_from_one_archive_with_a_wrapper_and_a_readme(tmp_path):
    pack = tmp_path / "extract" / "Pack"
    _write_guard_layout(pack / "Addons" / "Mario (Alt)", full_name="Mario Mario")
    _write_skin(pack / "skins" / "01_Golden")
    _write_skin(pack / "skins" / "91_Last")
    _write_office(pack / "offices" / "Castle")
    _write_text(pack / "README.txt", "copy these")
    _write_bytes(pack / "Thumbs.db")

    result = Path(
        Frickbears3AddonsService().convert_extracted_archive(
            str(tmp_path / "extract"), str(tmp_path / "mods"), gamebanana_metadata={"name": "Pack"}
        )
    )

    assert (result / "addons" / "Mario (Alt)" / "icon.png").is_file()  # the game uses the folder name as the guard's name
    assert (result / "skins" / "01_Golden" / "sprites" / "portrait.png").is_file()
    assert (result / "skins" / "91_Last" / "data.txt").is_file()
    assert (result / "offices" / "Castle" / "cameras" / "cam01.png").is_file()
    config = json.loads((result / "mod_config.json").read_text("utf-8"))
    assert [entry["target"] for entry in config["files"]] == [
        "${game_data_path}/addons/",
        "${game_data_path}/offices/",
        "${game_data_path}/skins/",
    ]


def test_a_skin_and_an_office_install_without_their_content_folder(tmp_path):
    _write_skin(tmp_path / "skin" / "07_Foxy")
    _write_office(tmp_path / "office")
    _write_skin(tmp_path / "loose")
    _write_skin(tmp_path / "nightmare" / "122_Nightmare")
    for picture in ("icon", "mask", "minigame", "outside", "portrait", "reflection", "selection", "silhouette"):
        _write_bytes(tmp_path / "pictures" / "Loggo" / f"{picture}.png")

    assert _inspect(tmp_path / "skin") == [("skins", "07_Foxy")]
    assert _inspect(tmp_path / "office", "castle.zip") == [("offices", "castle")]
    assert _inspect(tmp_path / "loose", "07_foxy.zip") == [("skins", "07_foxy")]
    assert _inspect(tmp_path / "nightmare") == [("skins", "122_Nightmare")]
    assert _inspect(tmp_path / "pictures") == [("addons", "Loggo")]


@pytest.mark.parametrize("name", ["Golden", "00_Golden", "92_Golden", "202_Golden", "1_Golden", "01_"])
def test_a_skin_the_game_cannot_number_needs_manual_installation(tmp_path, name):
    _write_skin(tmp_path / "skins" / name)

    assert _inspect(tmp_path) is None


def test_archives_that_would_install_only_partly_need_manual_installation(tmp_path):
    for case in ("data", "broken", "variants"):
        _write_skin(tmp_path / case / "A" / "01_Golden")
    _write_bytes(tmp_path / "data" / "data.win")
    _write_bytes(tmp_path / "broken" / "addons" / "Empty Guard" / "notes.txt")
    _write_skin(tmp_path / "variants" / "B" / "01_golden")

    assert _inspect(tmp_path / "data") is None
    assert _inspect(tmp_path / "broken") is None
    assert _inspect(tmp_path / "variants") is None


@pytest.mark.parametrize(("full_name", "folder"), [("..", "mod"), ("Mr. X.", "Mr. X"), ("a/../b", "a..b")])
def test_the_name_a_loose_guard_declares_stays_inside_the_addons_folder(tmp_path, full_name, folder):
    _write_guard_layout(tmp_path, full_name=full_name)

    assert _inspect(tmp_path) == [("addons", folder)]


def test_a_dropped_guard_folder_keeps_its_name(tmp_path):
    _write_guard_layout(tmp_path / "Mr. Mario", full_name="Mario Mario")

    assert _inspect(tmp_path / "Mr. Mario", str(tmp_path / "Mr. Mario")) == [("addons", "Mr. Mario")]


def test_a_dropped_addons_folder_takes_short_guards(tmp_path):
    _write_text(tmp_path / "addons" / "Minimal" / "extras_info.txt", "{}")
    _write_bytes(tmp_path / "addons" / "Minimal" / "icon.png")

    assert _inspect(tmp_path / "addons", str(tmp_path / "addons")) == [("addons", "Minimal")]


def test_loose_guard_files_beside_content_folders_need_manual_installation(tmp_path):
    _write_guard_layout(tmp_path)
    _write_skin(tmp_path / "skins" / "07_Foxy")

    assert _inspect(tmp_path) is None


def test_weak_signs_count_only_when_the_archive_is_for_frickbears3(tmp_path):
    _write_bytes(tmp_path / "skin" / "01_Forest" / "sprites" / "tree.png")
    _write_bytes(tmp_path / "office" / "tv.png")
    _write_bytes(tmp_path / "office" / "cameras" / "cam01.png")
    service = Frickbears3AddonsService()

    for case in ("skin", "office"):
        assert not service.inspect_extracted_archive(str(tmp_path / case)).eligible
        assert service.inspect_extracted_archive(str(tmp_path / case), game_known=True).eligible
