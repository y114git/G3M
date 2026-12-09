"""Shared signal helpers for worker classes."""

from PyQt6.QtCore import QObject, pyqtSignal


class WorkerSignals(QObject):
    finished = pyqtSignal()
    error = pyqtSignal(str, str)
    result = pyqtSignal(object)
    progress = pyqtSignal(int)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
