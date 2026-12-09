"""Resolve available GameBanana updates without blocking the UI."""

from __future__ import annotations

import logging
import os
import re
from typing import Any

from PyQt6.QtCore import pyqtSignal

from adapters.gamebanana_adapter import GameBananaAPI
from ui.utils.thread_lifetime import ManagedQThread

logger = logging.getLogger(__name__)


class ResolveGameBananaUpdatesThread(ManagedQThread):
    """Find newer download files for the supplied installed GameBanana mods."""

    result_ready = pyqtSignal(list)

    def __init__(self, candidates: list[dict[str, Any]], parent=None) -> None:
        super().__init__(parent)
        self._candidates = candidates
        self._cancelled = False

    def cancel(self) -> None:
        self._cancelled = True
        self.requestInterruption()

    def run(self) -> None:
        api = GameBananaAPI()
        updates: list[dict[str, Any]] = []
        for candidate in self._candidates:
            if self._cancelled or self.isInterruptionRequested():
                return
            mod_id = candidate.get("id")
            game = candidate.get("game")
            if not isinstance(mod_id, str) or not isinstance(game, str):
                continue
            try:
                resolutions = api.resolve_mod_update_downloads(mod_id, game)
            except Exception:
                logger.debug("Failed to resolve GameBanana update for %s", mod_id, exc_info=True)
                continue
            newer_resolutions, ambiguous = self._newer_resolutions(candidate, resolutions)
            if not newer_resolutions:
                continue
            updates.append(
                {
                    **candidate,
                    "resolved": newer_resolutions[0],
                    "resolutions": newer_resolutions,
                    "ambiguous": ambiguous,
                }
            )
        if not self._cancelled and not self.isInterruptionRequested():
            self.result_ready.emit(updates)

    @staticmethod
    def _newer_resolutions(
        candidate: dict[str, Any], resolutions: list[dict[str, Any]]
    ) -> tuple[list[dict[str, Any]], bool]:
        """Pick the files that update the installed one, and whether a person has to choose.

        The installed file is known by its GameBanana id. Its own version decides when both
        files have one, otherwise upload times do. A mod with no known file (installed by an
        older G3M, or rolled back) only takes files uploaded after its files were put in place.
        """
        files = [
            (resolution, metadata)
            for resolution in resolutions
            if isinstance(metadata := resolution.get("metadata"), dict)
        ]
        installed_id = str(candidate.get("file_id") or "")
        installed = next(
            (
                metadata
                for _, metadata in files
                if installed_id and str(metadata.get("gb_file_id") or "") == installed_id
            ),
            None,
        )
        if installed is not None:
            installed_version = _file_version(installed)
            installed_timestamp = GameBananaAPI._safe_int(installed.get("timestamp"))
            installed_name = installed.get("file_name")
        else:
            # markers from before 3.4.8 have no file version: the mod's own version stands in
            installed_version = str(
                candidate["file_version"] if "file_version" in candidate else candidate.get("version") or ""
            ).strip()
            installed_timestamp = GameBananaAPI._safe_int(candidate.get("file_timestamp"))
            installed_name = candidate.get("file_name")
        installed_at = GameBananaAPI._safe_int(candidate.get("installed_at"))

        def is_newer(metadata: dict[str, Any]) -> bool:
            version = _file_version(metadata)
            if version and installed_version:
                # the same version is never an update, whichever package it is
                return GameBananaAPI.gamebanana_version_key(version) > GameBananaAPI.gamebanana_version_key(installed_version)
            timestamp = GameBananaAPI._safe_int(metadata.get("timestamp"))
            if timestamp is None:
                return False
            if installed_timestamp is not None:
                return timestamp > installed_timestamp
            # a file uploaded after the install cannot be the installed one
            return installed_at is not None and timestamp > installed_at

        newer = [
            entry
            for entry in files
            if str(entry[1].get("gb_file_id") or "") != installed_id and is_newer(entry[1])
        ]
        variant = _variant(installed_name) if installed_name else None
        if variant is not None and any(_variant(m.get("file_name")) == variant for _, m in files):
            # versions are compared within the installed file's name: platforms can have their own
            same = _latest([entry for entry in newer if _variant(entry[1].get("file_name")) == variant])
            others = _latest(newer)
            if same or not any(_file_version(m) for _, m in others):
                # unversioned files of another name are other downloads of the page, not updates
                return [resolution for resolution, _ in same], False
            # a newer release under other file names only: the person picks the file
            return [resolution for resolution, _ in others], True
        ambiguous = len({_variant(m.get("file_name")) for _, m in files}) > 1
        # no installed variant to follow: each file name keeps its own latest release
        return [resolution for resolution, _ in _latest_per_variant(newer)], ambiguous


def _file_version(metadata: dict[str, Any]) -> str:
    if "file_version" in metadata:
        return str(metadata.get("file_version") or "").strip()
    return str(metadata.get("version") or "").strip()


def _variant(file_name: Any) -> str:
    """The file name without its version, so "Mod_v1.2_Linux.zip" pairs with "Mod_v1.3_Linux.zip".

    Only versions ("v2", "1.2", "v1.2.3") are dropped; other numbers such as "Ch1", "x64",
    "64bit" or "1080p" stay and keep those files apart.
    """
    stem = os.path.splitext(str(file_name or ""))[0].casefold()
    stem = re.sub(r"(?<![^\W_])v?\d+(?:\.\d+)+(?![^\W_])|(?<![^\W_])v\d+(?![^\W_])", "", stem)
    return re.sub(r"[\W_]+", "", stem)


def _timestamp(entry: tuple[dict[str, Any], dict[str, Any]]) -> tuple[int, int]:
    metadata = entry[1]
    return (
        GameBananaAPI._safe_int(metadata.get("timestamp")) or 0,
        GameBananaAPI._safe_int(metadata.get("gb_file_id")) or 0,
    )


def _latest_per_variant(
    entries: list[tuple[dict[str, Any], dict[str, Any]]],
) -> list[tuple[dict[str, Any], dict[str, Any]]]:
    groups: dict[str, list[tuple[dict[str, Any], dict[str, Any]]]] = {}
    for entry in entries:
        groups.setdefault(_variant(entry[1].get("file_name")), []).append(entry)
    return sorted((entry for group in groups.values() for entry in _latest(group)), key=_timestamp, reverse=True)


def _latest(
    entries: list[tuple[dict[str, Any], dict[str, Any]]],
) -> list[tuple[dict[str, Any], dict[str, Any]]]:
    """Keep the newest release: every file at the highest version plus later unversioned uploads,
    or the newest upload of each file name when nothing is versioned."""

    versioned = [entry for entry in entries if _file_version(entry[1])]
    if versioned:
        top = max(GameBananaAPI.gamebanana_version_key(_file_version(entry[1])) for entry in versioned)
        latest = [entry for entry in versioned if GameBananaAPI.gamebanana_version_key(_file_version(entry[1])) == top]
        newest = max(_timestamp(entry)[0] for entry in latest)
        latest += [
            entry
            for entry in entries
            if not _file_version(entry[1]) and _timestamp(entry)[0] > newest
        ]
    else:
        by_variant: dict[str, tuple[dict[str, Any], dict[str, Any]]] = {}
        for entry in entries:
            key = _variant(entry[1].get("file_name"))
            if key not in by_variant or _timestamp(entry) > _timestamp(by_variant[key]):
                by_variant[key] = entry
        latest = list(by_variant.values())
    return sorted(latest, key=_timestamp, reverse=True)
