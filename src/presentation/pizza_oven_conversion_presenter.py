"""Presents Pizza Oven conversion workflows."""

from __future__ import annotations

import logging
import os
import shutil

from PyQt6.QtWidgets import QDialog, QMessageBox

from config.config import UI_COLORS
from models.game_modes import get_game
from services.game_detection_service import is_valid_game_path
from services.localization_service import tr
from ui.common.dialog_theme import DynamicMessageBox
from workers.install.pizza_oven_conversion_worker import PizzaOvenConversionWorker

logger = logging.getLogger(__name__)


class PizzaOvenConversionPresenter:
    """UI orchestration for PizzaOven conversion from manual-install fallbacks."""

    def __init__(
        self,
        app_state,
        feedback_service,
        settings_service,
        mod_service,
        conversion_service,
        parent=None,
    ) -> None:
        self.app_state = app_state
        self.feedback_service = feedback_service
        self.settings_service = settings_service
        self.mod_service = mod_service
        self.conversion_service = conversion_service
        self.parent = parent
        self._active_workers: set[PizzaOvenConversionWorker] = set()

    def _safe_update_status(self, message: str, color: str) -> None:
        try:
            self.feedback_service.update_status(message, color)
        except Exception:
            logger.warning("PizzaOven conversion status feedback failed", exc_info=True)

    def _safe_show_message(self, level: str, title: str, message: str) -> None:
        try:
            self.feedback_service.show_message(level, title, message)
        except Exception:
            logger.warning("PizzaOven conversion toast feedback failed", exc_info=True)

    @staticmethod
    def _safe_information(parent, title: str, message: str) -> None:
        try:
            QMessageBox.information(parent, title, message)
        except Exception:
            logger.warning("PizzaOven conversion information dialog failed", exc_info=True)

    @staticmethod
    def _safe_warning(parent, title: str, message: str) -> None:
        try:
            QMessageBox.warning(parent, title, message)
        except Exception:
            logger.warning("PizzaOven conversion warning dialog failed", exc_info=True)

    @property
    def is_converting(self) -> bool:
        return bool(self._active_workers)

    def should_offer_conversion(
        self, prepared_path: str, gamebanana_metadata: dict | None = None
    ) -> bool:
        try:
            if gamebanana_metadata:
                raw_game = gamebanana_metadata.get("game")
                if raw_game:
                    game_value = str(raw_game).strip().lower()
                    if game_value != "pizzatower":
                        return False
            return self.conversion_service.inspect_source(prepared_path).eligible
        except Exception as e:
            logger.debug("PO inspection failed for %s: %s", prepared_path, e, exc_info=True)
            return False

    def try_auto_install(
        self,
        parent,
        *,
        prepared_path: str,
        source_file_path: str | None,
        initial_game_type: str | None,
        gamebanana_metadata: dict | None,
        target_mods_dir: str | None,
    ) -> bool:
        """Install without asking when every file sets itself up; False leaves the manual choice to the user."""
        if self.should_offer_conversion(prepared_path, gamebanana_metadata):
            return False  # Pizza Oven mods are offered a conversion instead
        try:
            from ui.dialogs.manual_install.auto import auto_manual_install

            installed = auto_manual_install(
                parent,
                prepared_path,
                gamebanana_metadata=gamebanana_metadata or {},
                source_file_path=source_file_path,
                initial_game_type=initial_game_type or self._current_game_type(),
                target_mods_dir=target_mods_dir,
            )
        except Exception as error:
            logger.warning("Automatic installation was skipped: %s", error)
            return False
        logger.info(
            "Automatic installation of %s: %s",
            os.path.basename(source_file_path or prepared_path),
            "installed" if installed else "needs manual installation",
        )
        return installed

    def prompt_with_manual_options(
        self,
        parent,
        *,
        error_title: str,
        error_text: str,
        informative_text: str,
        prepared_path: str,
        source_file_path: str | None,
        temp_dir: str | None,
        initial_game_type: str | None = None,
        gamebanana_metadata: dict | None = None,
        on_success=None,
        target_mods_dir: str | None = None,
    ) -> bool:
        resolved_game_type = initial_game_type or self._current_game_type()
        while True:
            msg_box = DynamicMessageBox(parent)
            msg_box.setIcon(QMessageBox.Icon.Information)
            msg_box.setWindowTitle(error_title)
            msg_box.setText(error_text)
            msg_box.setInformativeText(informative_text)
            manual_install_btn = msg_box.addButton(
                tr("ui.manual_install"), QMessageBox.ButtonRole.AcceptRole
            )
            po_convert_btn = None
            if self.should_offer_conversion(prepared_path, gamebanana_metadata):
                po_convert_btn = msg_box.addButton(
                    tr("ui.po_convert"), QMessageBox.ButtonRole.ActionRole
                )
            msg_box.addButton(tr("dialogs.cancel"), QMessageBox.ButtonRole.RejectRole)
            msg_box.setDefaultButton(manual_install_btn)
            msg_box.apply_theme()
            msg_box.exec()

            clicked = msg_box.clickedButton()
            if clicked == manual_install_btn:
                accepted = self.open_manual_install_dialog(
                    parent,
                    prepared_path=prepared_path,
                    source_file_path=source_file_path,
                    temp_dir=temp_dir,
                    initial_game_type=resolved_game_type,
                    gamebanana_metadata=gamebanana_metadata or {},
                    on_success=on_success,
                    target_mods_dir=target_mods_dir,
                )
                if not accepted and temp_dir:
                    shutil.rmtree(temp_dir, ignore_errors=True)
                return accepted
            if po_convert_btn is not None and clicked == po_convert_btn:
                if self._run_conversion_flow(
                    parent,
                    prepared_path=prepared_path,
                    source_file_path=source_file_path,
                    temp_dir=temp_dir,
                    gamebanana_metadata=gamebanana_metadata or {},
                    on_success=on_success,
                    target_mods_dir=target_mods_dir,
                ):
                    return True
                continue
            if temp_dir:
                shutil.rmtree(temp_dir, ignore_errors=True)
            return False

    def open_manual_install_dialog(
        self,
        parent,
        *,
        prepared_path: str,
        source_file_path: str | None,
        temp_dir: str | None,
        initial_game_type: str | None,
        gamebanana_metadata: dict,
        on_success=None,
        target_mods_dir: str | None = None,
    ) -> bool:
        from ui.dialogs.manual_install.dialog import ManualModInstallDialog

        dialog = ManualModInstallDialog(
            parent,
            prepared_path,
            gamebanana_metadata=gamebanana_metadata,
            source_file_path=source_file_path,
            initial_game_type=initial_game_type or self._current_game_type(),
            target_mods_dir=target_mods_dir,
        )
        dialog.temp_dir_to_cleanup = None
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return False
        if temp_dir:
            shutil.rmtree(temp_dir, ignore_errors=True)
        message = self._saved_mod_message(dialog.saved_config)
        if on_success:
            on_success()
        else:
            self._refresh_mods()
            self._safe_update_status(message, UI_COLORS["status_success"])
        self._safe_information(
            parent,
            tr("dialogs.success"),
            message,
        )
        return True

    @staticmethod
    def _saved_mod_message(saved_config: dict[str, object]) -> str:
        mod_name = str(saved_config.get("name") or "").strip()
        if not mod_name:
            return tr("dialogs.mod_created_successfully")
        game_id = str(saved_config.get("game") or "")
        game_def = get_game(game_id)
        game_name = game_def.display_label if game_def else game_id
        files = saved_config.get("files")
        modifies_game = isinstance(files, list) and any(
            isinstance(entry, dict) and entry.get("type") not in (None, "", "info")
            for entry in files
        )
        key = (
            "dialogs.manual_install_saved"
            if modifies_game
            else "dialogs.manual_install_saved_no_changes"
        )
        return tr(key, name=mod_name, game=game_name)

    def _run_conversion_flow(
        self,
        parent,
        *,
        prepared_path: str,
        source_file_path: str | None,
        temp_dir: str | None,
        gamebanana_metadata: dict,
        on_success=None,
        target_mods_dir: str | None = None,
    ) -> bool:
        from ui.dialogs.pizza_oven_conversion_dialog import PizzaOvenConversionDialog

        dialog = PizzaOvenConversionDialog(parent)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return False
        game_path = self._ensure_valid_pizzatower_path(parent)
        if not game_path:
            return False
        worker = PizzaOvenConversionWorker(
            self.conversion_service,
            prepared_path,
            target_mods_dir or self.app_state.mods_dir,
            game_path,
            source_file_path=source_file_path,
            gamebanana_metadata=gamebanana_metadata,
            parent=parent,
        )
        self._active_workers.add(worker)
        self.app_state.is_installing = True
        self.app_state.progress_bar_visible = True
        self.app_state.progress_bar_value = 0
        self.app_state.current_task = worker
        worker.progress.connect(lambda value: setattr(self.app_state, "progress_bar_value", value))
        worker.status.connect(self._safe_update_status)
        worker.conversion_finished.connect(
            lambda success, payload, result, temp=temp_dir, cb=on_success, w=worker: self._on_conversion_finished(
                parent,
                success,
                payload,
                result,
                temp,
                cb,
                w,
            )
        )
        worker.start()
        return True

    def _ensure_valid_pizzatower_path(self, parent) -> str | None:
        from models.game_modes import get_game

        game = get_game("pizzatower")
        if not game:
            return None
        existing = game.get_game_path(self.app_state.local_config)
        if existing and is_valid_game_path(
            existing, skip_data_check=False, game_type="pizzatower"
        ):
            try:
                self.conversion_service.validate_game_path(existing)
                return existing
            except Exception:
                logger.debug(
                    "Stored Pizza Tower path failed PO conversion validation: %s",
                    existing,
                    exc_info=True,
                )
        while True:
            previous_game_mode = self.app_state.game_mode
            self.app_state.game_mode = game
            try:
                prompted = self.settings_service.prompt_for_game_path(is_initial=False)
            finally:
                self.app_state.game_mode = previous_game_mode
            if not prompted:
                return None
            updated = game.get_game_path(self.app_state.local_config)
            if updated and is_valid_game_path(
                updated, skip_data_check=False, game_type="pizzatower"
            ):
                try:
                    self.conversion_service.validate_game_path(updated)
                    return updated
                except Exception:
                    logger.debug(
                        "Prompted Pizza Tower path failed PO conversion validation: %s",
                        updated,
                        exc_info=True,
                    )
            self._safe_warning(
                parent,
                tr("errors.error"),
                tr("dialogs.po_convert_invalid_game_path"),
            )

    def _current_game_type(self) -> str | None:
        game_mode = getattr(self.app_state, "game_mode", None)
        return getattr(game_mode, "game_id", None)

    def _on_conversion_finished(
        self,
        parent,
        success: bool,
        payload: str,
        result,
        temp_dir: str | None,
        on_success,
        worker: PizzaOvenConversionWorker,
    ) -> None:
        self.app_state.reset_install_state()
        self._active_workers.discard(worker)
        worker.deleteLater()
        if temp_dir:
            shutil.rmtree(temp_dir, ignore_errors=True)
        if not success:
            self._safe_show_message(
                "error",
                tr("errors.error"),
                tr("errors.po_convert_failed", error=payload),
            )
            return
        if on_success:
            on_success()
        else:
            self._refresh_mods()
        mod_name = result.mod_dir if hasattr(result, "mod_dir") else payload
        display_name = self._display_mod_name(mod_name)
        success_message = tr("status.po_convert_success", mod_name=display_name)
        self._safe_update_status(success_message, "status_success")
        self._safe_information(
            parent,
            tr("dialogs.success"),
            success_message,
        )

    def _refresh_mods(self) -> None:
        self.mod_service.invalidate_mods_cache()
        self.mod_service.load_local_mods()
        self.mod_service.mod_list_updated.emit()

    @staticmethod
    def _display_mod_name(mod_dir: str) -> str:
        return os.path.basename(mod_dir.rstrip("\\/"))
