"""Archive detection and G3M conversion for FRICKBEARS3 guards, skins and offices."""

from __future__ import annotations

import json
import os
import re
import shutil
import uuid
from dataclasses import dataclass, field
from typing import Any

from config.config import FB_ADDON_TAG
from utils.file_utils import (
    remove_archive_extension,
    sanitize_filename,
    staged_mod_dir,
)
from utils.mod.config import (
    MOD_CONFIG_VERSION,
    parse_mod_config,
    write_mod_config,
)
from utils.mod.tags import normalize_tags

# The folders the game reads from its data folder: night guards, animatronic skins and offices.
_CONTENT_DIRS = ("addons", "skins", "offices")

_GUARD_FILES = frozenset(
    (
        "opening_dialogue.txt",
        "icon.png",
        "portrait.png",
        "selection.png",
        "reflection.png",
        "silhouette.png",
        "outside.png",
        "mask.png",
        "minigame.png",
    )
)
_OFFICE_FILES = frozenset(
    (
        "wall_left.png",
        "wall_front.png",
        "wall_right.png",
        "wall_back.png",
        "outside_1.png",
        "outside_2.png",
        "door_left.png",
        "door_right.png",
        "clock_hourhand.png",
        "clock_minutehand.png",
        "fan_off.png",
        "fan_on1.png",
        "fan_on2.png",
        "windowblinds_left.png",
        "windowblinds_right.png",
        "tv.png",
        "tv_on.png",
        "hangingdecoration.png",
    )
)
_OFFICE_DIRS = frozenset(("cameras", "tv_animations"))
_SKIN_PARTS = frozenset(("sprites", "sounds", "data.txt", "dialogue.txt"))
# The game finds skins by animatronic number, 01 to 91; the numbers from 100 belong to mods that add animatronics.
_SKIN_NAME = re.compile(r"(0[1-9]|[1-8]\d|9[01]|1\d\d|20[01])_.", re.DOTALL)

# Files an author can add for the reader; anything else outside the recognized folders needs Manual installation.
_EXTRA_FILE_EXTENSIONS = frozenset(
    (".txt", ".md", ".rtf", ".pdf", ".doc", ".docx", ".url", ".png", ".jpg", ".jpeg", ".gif", ".webp", ".ico")
)
_SYSTEM_FILES = frozenset(("thumbs.db", "desktop.ini", ".ds_store"))


@dataclass(slots=True)
class Frickbears3AddonsInspection:
    eligible: bool
    # (content folder, folder name in it, source folder)
    entries: list[tuple[str, str, str]] = field(default_factory=list)
    reason: str = ""


class Frickbears3AddonsService:
    """Detect FRICKBEARS3 guards, skins and offices in an archive and convert them into G3M mods."""

    def inspect_extracted_archive(
        self, extract_dir: str, *, source_file_path: str | None = None, game_known: bool = False
    ) -> Frickbears3AddonsInspection:
        """Find the folders the game reads; ``game_known`` accepts weaker signs, for archives made for FRICKBEARS3."""
        if not extract_dir or not os.path.isdir(extract_dir):
            return Frickbears3AddonsInspection(False, reason="Extracted archive directory does not exist")

        # A folder dropped into G3M already has the name its author gave it.
        source = os.path.normpath(source_file_path) if source_file_path else ""
        is_folder = os.path.isdir(source)
        archive_name = os.path.basename(source) if is_folder else remove_archive_extension(os.path.basename(source)).strip()
        entries: list[tuple[str, str, str]] = []
        pending = [(extract_dir, "", archive_name)]
        while pending:
            path, container, name = pending.pop()
            kind = self._content_kind(path, name, container, game_known)
            if kind:
                if path == extract_dir and any(child.casefold() in _CONTENT_DIRS for child in os.listdir(path)):
                    return Frickbears3AddonsInspection(False, reason="Archive mixes loose files with content folders")
                if path == extract_dir and not is_folder:
                    name = self._loose_folder_name(path, kind, archive_name)
                entries.append((kind, name, path))
                continue
            children = sorted(os.listdir(path))
            if container and children:
                return Frickbears3AddonsInspection(False, reason=f"Folder is not valid in {container}: {name}")
            own_name = name.casefold() if path != extract_dir or is_folder else ""
            for child in children:
                child_path = os.path.join(path, child)
                if child.casefold() in _SYSTEM_FILES or child == "__MACOSX":
                    continue
                if os.path.islink(child_path):
                    return Frickbears3AddonsInspection(False, reason=f"Archive contains a link: {child}")
                if os.path.isdir(child_path):
                    pending.append((child_path, own_name if own_name in _CONTENT_DIRS else "", child))
                elif os.path.splitext(child)[1].casefold() not in _EXTRA_FILE_EXTENSIONS:
                    return Frickbears3AddonsInspection(False, reason=f"Archive contains other files: {child}")

        if not entries:
            return Frickbears3AddonsInspection(False, reason="Archive contains no addon, skin or office")
        if len({(kind, name.casefold()) for kind, name, _ in entries}) != len(entries):
            return Frickbears3AddonsInspection(False, reason="Archive contains several variants of one folder")
        return Frickbears3AddonsInspection(True, entries=sorted(entries))

    def convert_extracted_archive(
        self,
        extract_dir: str,
        mods_dir: str,
        *,
        source_file_path: str | None = None,
        gamebanana_metadata: dict[str, Any] | None = None,
        game_known: bool = False,
    ) -> str:
        inspection = self.inspect_extracted_archive(
            extract_dir, source_file_path=source_file_path, game_known=game_known
        )
        if not inspection.eligible:
            raise ValueError(inspection.reason or "Archive is not a valid FRICKBEARS3 addon")
        if not mods_dir:
            raise ValueError("Mods directory is not configured")

        metadata = dict(gamebanana_metadata or {})
        mod_name = self._resolve_mod_name(
            [name for _, name, _ in inspection.entries],
            source_file_path=source_file_path,
            metadata=metadata,
        )
        config_data = self._build_config_data(
            mod_name, metadata, sorted({kind for kind, _, _ in inspection.entries})
        )
        parse_mod_config(config_data)
        with staged_mod_dir(mods_dir, mod_name, str(config_data["id"])) as staged:
            for kind, name, source in inspection.entries:
                shutil.copytree(source, os.path.join(staged.path, kind, name))

            write_mod_config(os.path.join(staged.path, "mod_config.json"), config_data)
        return staged.final

    @staticmethod
    def _content_kind(path: str, name: str, container: str, game_known: bool) -> str:
        """The content folder this folder goes in, or an empty string when the game would not read it."""
        names = {entry.casefold() for entry in os.listdir(path)}
        kinds = {
            # Some guards come without extras_info.txt; the game then only shows no description for them.
            "addons": len(names & _GUARD_FILES) >= ((1 if container else 2) if "extras_info.txt" in names else 5),
            "skins": bool(_SKIN_NAME.match(name)) and len(names & _SKIN_PARTS) >= (1 if container or game_known else 2),
            "offices": len(names & _OFFICE_FILES) + len(names & _OFFICE_DIRS)
            >= (1 if container else 2 if game_known else 3),
        }
        if container:
            return container if kinds[container] else ""
        return next((kind for kind in _CONTENT_DIRS if kinds[kind]), "")

    @staticmethod
    def _loose_folder_name(path: str, kind: str, archive_name: str) -> str:
        """The folder name for files packed without a folder of their own.

        The game shows the folder name of a guard as its name, so a guard takes the name it declares.
        """
        full_name = ""
        if kind == "addons":
            info = Frickbears3AddonsService._read_extras_info(os.path.join(path, "extras_info.txt"))
            full_name = sanitize_filename(str(info.get("FULL_NAME") or "")).rstrip(". ")  # also keeps ".." out of the path
        return full_name or archive_name or f"FRICKBEARS3 Addon {uuid.uuid4().hex[:8]}"

    @staticmethod
    def _read_extras_info(path: str) -> dict[str, Any]:
        try:
            with open(path, encoding="utf-8-sig", errors="ignore") as handle:
                data = json.load(handle)
        except (OSError, ValueError):
            return {}
        return data if isinstance(data, dict) else {}

    @staticmethod
    def _resolve_mod_name(
        folder_names: list[str],
        *,
        source_file_path: str | None,
        metadata: dict[str, Any],
    ) -> str:
        name = str(metadata.get("name") or "").strip()
        if name:
            return name
        if len(folder_names) == 1:
            return folder_names[0]
        if source_file_path:
            source_name = remove_archive_extension(os.path.basename(source_file_path)).strip()
            if source_name:
                return source_name
        return f"FRICKBEARS3 Addon {uuid.uuid4().hex[:8]}"

    @staticmethod
    def _build_config_data(
        mod_name: str, metadata: dict[str, Any], content_dirs: list[str]
    ) -> dict[str, Any]:
        item_type = str(metadata.get("item_type") or "mod").strip() or "mod"
        gb_mod_id = str(metadata.get("mod_id") or "").strip()
        mod_id = f"gb_{item_type}_{gb_mod_id}" if gb_mod_id else f"local_frickbears3_addon_{uuid.uuid4().hex[:8]}"
        config_data: dict[str, Any] = {
            "config_version": MOD_CONFIG_VERSION,
            "id": mod_id,
            "name": mod_name,
            "game": "frickbears3",
            "version": str(metadata.get("version") or "1.0.0"),
            "authors": [
                str(name).strip()
                for name in metadata.get("authors", [])
                if isinstance(metadata.get("authors"), list)
                if str(name).strip()
            ]
            or ["Unknown"],
            "files": [
                {
                    "source": f"${{mod_path}}/{content_dir}/",
                    "target": f"${{game_data_path}}/{content_dir}/",
                    "type": "extract",
                }
                for content_dir in content_dirs
            ],
        }
        for field_name in ("description", "icon", "homepage"):
            value = metadata.get(field_name)
            if value not in (None, "", [], {}):
                config_data[field_name] = value
        config_data["tags"] = list(
            dict.fromkeys([FB_ADDON_TAG, *normalize_tags(metadata.get("tags"))])
        )
        return config_data
