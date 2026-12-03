"""Native-safe lifetime handling for QThread wrappers."""

import contextlib
import logging

from PyQt6 import sip
from PyQt6.QtCore import QThread

from services.background_operations import background_operations

logger = logging.getLogger(__name__)


def safe_emit(owner: str, signal, *args, emitter=None) -> None:
    try:
        (emitter or signal.emit)(*args)
    except Exception as e:
        logger.warning("%s: failed to emit signal: %s", owner, e, exc_info=True)


class ManagedQThread(QThread):
    """QThread whose Python wrapper is retained for its entire native run."""

    def start(self, priority=QThread.Priority.InheritPriority) -> None:
        background_operations.retain_thread(self)
        try:
            super().start(priority)
        except Exception:
            background_operations.release_thread(self)
            raise


def release_on_owner_thread(obj) -> None:
    """Hand a QObject to Qt for deletion on the thread it lives in.

    A pool worker that drops the last Python reference to a signals object made on the
    UI thread deletes it on the worker thread, while the UI thread may still be
    delivering its queued signals: a native access violation. deleteLater runs after
    the signals already posted.
    """
    if obj is None:
        return
    with contextlib.suppress(RuntimeError, TypeError):
        sip.transferto(obj, None)  # pyright: ignore[reportArgumentType]  # sip accepts None: C++ takes ownership
        obj.deleteLater()


def retire_qthread(thread) -> None:
    """Delete a thread only after its native run method has returned."""
    background_operations.retire_thread(thread)
