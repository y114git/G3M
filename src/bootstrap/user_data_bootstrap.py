"""Prepares user-data paths needed during bootstrap."""

from __future__ import annotations

import contextlib
import logging
import os
import shutil
import tempfile

from PyQt6.QtWidgets import QFileDialog, QMessageBox

from bootstrap.user_data_locator import (
    UserDataLocatorError,
    clear_selected_user_data_root,
    read_selected_user_data_root,
    write_selected_user_data_root,
)
from services.localization_service import tr
from utils.path_utils import (
    get_default_user_data_root,
    get_legacy_user_data_root,
    set_user_data_root_override,
)

logger = logging.getLogger(__name__)

# left in the new data folder when copying the legacy data failed, so the next start offers it again
_MIGRATION_PENDING_MARKER = ".legacy-migration-pending"


class UserDataRootUnavailableError(RuntimeError):
    """Raised when the configured data directory cannot be used."""


def _ask_unavailable_root_action(error: Exception) -> tuple[str, str]:
    box = QMessageBox()
    box.setIcon(QMessageBox.Icon.Warning)
    box.setWindowTitle(tr("data_root.unavailable_title"))
    box.setText(tr("data_root.unavailable_message", error=str(error)))
    retry_button = box.addButton(
        tr("data_root.retry"), QMessageBox.ButtonRole.AcceptRole
    )
    choose_button = box.addButton(
        tr("data_root.choose_another"), QMessageBox.ButtonRole.ActionRole
    )
    default_button = box.addButton(
        tr("data_root.use_default"), QMessageBox.ButtonRole.DestructiveRole
    )
    box.addButton(QMessageBox.StandardButton.Cancel)
    box.exec()
    clicked = box.clickedButton()
    if clicked is retry_button:
        return "retry", ""
    if clicked is choose_button:
        selected = QFileDialog.getExistingDirectory(
            None, tr("data_root.select_directory")
        )
        return ("choose", selected) if selected else ("cancel", "")
    if clicked is default_button:
        return "default", ""
    return "cancel", ""


def _ask_user_data_migration_choice(legacy_root: str, target_root: str) -> bool:
    message_box = QMessageBox()
    message_box.setIcon(QMessageBox.Icon.Question)
    message_box.setWindowTitle(tr("startup.user_data_migration_title"))
    message_box.setText(
        tr(
            "startup.user_data_migration_message",
            legacy_root=legacy_root,
            target_root=target_root,
        )
    )
    message_box.setInformativeText(tr("startup.user_data_migration_details"))
    migrate_button = message_box.addButton(
        tr("startup.user_data_migration_move"), QMessageBox.ButtonRole.YesRole
    )
    message_box.addButton(tr("startup.user_data_migration_fresh"), QMessageBox.ButtonRole.NoRole)
    message_box.setDefaultButton(migrate_button)
    message_box.exec()
    return message_box.clickedButton() is migrate_button


def _use_user_data_root(path: str) -> str:
    os.makedirs(path, exist_ok=True)
    set_user_data_root_override(path)
    return path


def _move_missing_entries(source_root: str, target_root: str) -> None:
    for entry in os.listdir(source_root):
        source_path = os.path.join(source_root, entry)
        target_path = os.path.join(target_root, entry)
        if not os.path.lexists(target_path):
            os.rename(source_path, target_path)
        elif (
            os.path.isdir(source_path)
            and not os.path.islink(source_path)
            and os.path.isdir(target_path)
            and not os.path.islink(target_path)
        ):
            _move_missing_entries(source_path, target_path)


def _migrate_legacy_root(legacy_root: str, target_root: str) -> None:
    """Copy the legacy data beside the target and move it in only once the whole copy worked."""
    parent = os.path.dirname(target_root)
    os.makedirs(parent, exist_ok=True)
    staging = tempfile.mkdtemp(prefix=".g3m-migration-", dir=parent)
    try:
        shutil.copytree(legacy_root, staging, symlinks=True, dirs_exist_ok=True)
        if not os.path.exists(target_root):
            os.rename(staging, target_root)
            return
        # an earlier attempt failed and the user has worked in a clean folder since: keep what is there
        _move_missing_entries(staging, target_root)
        with contextlib.suppress(FileNotFoundError):
            os.remove(os.path.join(target_root, _MIGRATION_PENDING_MARKER))
    finally:
        shutil.rmtree(staging, ignore_errors=True)


def _safe_warning(title: str, message: str) -> None:
    try:
        QMessageBox.warning(None, title, message)
    except Exception:
        logger.exception("Failed to show user data bootstrap warning")


def _validate_selected_root(path: str) -> str:
    if not os.path.isdir(path):
        raise UserDataRootUnavailableError(
            f"The configured G3M data location is not available: {path}"
        )
    probe_path = ""
    try:
        descriptor, probe_path = tempfile.mkstemp(prefix=".g3m-write-test-", dir=path)
        os.close(descriptor)
        os.unlink(probe_path)
        probe_path = ""
    except OSError as error:
        raise UserDataRootUnavailableError(
            f"The configured G3M data location is not writable: {path}"
        ) from error
    finally:
        if probe_path:
            with contextlib.suppress(OSError):
                os.unlink(probe_path)
    set_user_data_root_override(path)
    return path


def resolve_user_data_root_with_migration(*, interactive: bool = True) -> str:
    g3m_root = get_default_user_data_root()
    legacy_root = get_legacy_user_data_root()

    while True:
        try:
            selected_root = read_selected_user_data_root(g3m_root)
            if selected_root is not None:
                return _validate_selected_root(selected_root)
            break
        except (UserDataLocatorError, UserDataRootUnavailableError) as error:
            if not interactive:
                raise
            action, selected_path = _ask_unavailable_root_action(error)
            if action == "retry":
                continue
            if action == "choose" and selected_path:
                try:
                    _validate_selected_root(selected_path)
                    write_selected_user_data_root(g3m_root, selected_path)
                except (OSError, UserDataLocatorError, UserDataRootUnavailableError) as choose_error:
                    # the folder picked instead is unusable too: say why and ask again
                    _safe_warning(
                        tr("data_root.unavailable_title"),
                        tr("data_root.unavailable_message", error=str(choose_error)),
                    )
                continue
            if action == "default":
                clear_selected_user_data_root(g3m_root)
                break
            raise UserDataRootUnavailableError(
                f"G3M cannot start without an available data location: {error}"
            ) from error

    pending_marker = os.path.join(g3m_root, _MIGRATION_PENDING_MARKER)
    if os.path.exists(g3m_root) and not os.path.exists(pending_marker):
        return _use_user_data_root(g3m_root)

    if os.path.exists(legacy_root) and interactive:
        if _ask_user_data_migration_choice(legacy_root, g3m_root):
            try:
                _migrate_legacy_root(legacy_root, g3m_root)
            except OSError as error:
                logger.error(
                    "Failed to copy legacy data into %s: %s",
                    g3m_root,
                    error,
                    exc_info=True,
                )
                try:
                    os.makedirs(g3m_root, exist_ok=True)
                    with open(pending_marker, "w", encoding="utf-8"):
                        pass
                except OSError:
                    logger.warning("Could not mark the legacy data migration for a retry", exc_info=True)
                _safe_warning(
                    tr("startup.user_data_migration_failed_title"),
                    tr(
                        "startup.user_data_migration_failed_message",
                        error=str(error),
                    ),
                )
        else:
            with contextlib.suppress(FileNotFoundError):
                os.remove(pending_marker)

    return _use_user_data_root(g3m_root)
