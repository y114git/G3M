"""UI test: no label or button text in the diagnostics dialog is cut off."""

from types import SimpleNamespace

import pytest
from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QAbstractButton, QLabel


@pytest.mark.parametrize("language", ["ru", "es", "en"])
@pytest.mark.parametrize("scale", [1, 2])
def test_diagnostics_texts_fit_at_minimum_window(qapp, monkeypatch, language, scale):
    """Every visible label and button text fits its widget at 100% and 200%."""
    from services.localization_service import localization_service, tr
    from services.mod_diagnostics_service import (
        DiagnosticIssue,
        DiagnosticsReport,
        DiagnosticsSummary,
    )
    from ui.dialogs.mod_diagnostics_dialog import ModDiagnosticsDialog

    previous = localization_service.get_current_language()
    localization_service.load_language(language)
    monkeypatch.setattr(ModDiagnosticsDialog, "_load_initial_mods", lambda self: None)
    monkeypatch.setattr(ModDiagnosticsDialog, "_run_analysis", lambda self: None)
    font = qapp.font()
    base_size = font.pointSizeF()
    font.setPointSizeF(base_size * scale)
    qapp.setFont(font)
    try:
        dialog = ModDiagnosticsDialog(SimpleNamespace(local_config={}), SimpleNamespace(), SimpleNamespace())
        dialog.resize(900 * scale, 600 * scale)
        issues = tuple(
            DiagnosticIssue(severity, tr("problems.diag.file_conflict"), "text", ("A", "B"))
            for severity in ("error", "warning", "info")
        )
        dialog._on_report_ready(DiagnosticsReport(DiagnosticsSummary(12, 3, 4, 5, 6, 7), (), (), issues))
        dialog.show()
        qapp.processEvents()

        cut = []
        for widget in dialog.findChildren((QLabel, QAbstractButton)):
            text = widget.text()
            if not widget.isVisible() or not text:
                continue
            metrics = widget.fontMetrics()
            if isinstance(widget, QLabel) and widget.wordWrap():
                needed = metrics.boundingRect(0, 0, widget.width(), 100000, Qt.TextFlag.TextWordWrap.value, text).height()
                if needed > widget.height() + 2:
                    cut.append((text, needed, widget.height()))
            else:
                needed = max(metrics.horizontalAdvance(line) for line in text.split("\n"))
                if isinstance(widget, QAbstractButton):
                    needed += 16 * scale
                if needed > widget.width():
                    cut.append((text, needed, widget.width()))
        assert cut == []
        dialog.close()
    finally:
        font.setPointSizeF(base_size)
        qapp.setFont(font)
        localization_service.load_language(previous)
