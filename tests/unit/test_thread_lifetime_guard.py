import gc
import threading
import uuid
from types import SimpleNamespace
from typing import Any, cast

import pytest
from PyQt6 import sip
from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QWidget

from services.background_operations import background_operations
from ui.utils.thread_lifetime import ManagedQThread, retire_qthread


class _Signal:
    def __init__(self) -> None:
        self.callback = None

    def connect(self, callback) -> None:
        self.callback = callback


class _Thread:
    def __init__(self, running: bool) -> None:
        self.finished = _Signal()
        self.running = running
        self.deleted = False

    def isRunning(self):  # noqa: N802
        return self.running

    def deleteLater(self):  # noqa: N802
        self.deleted = True


def test_running_thread_is_retained_until_native_finished():
    thread = _Thread(running=True)

    retire_qthread(thread)

    assert thread.deleted is False
    assert thread.finished.callback is not None
    thread.running = False
    thread.finished.callback()
    assert thread.deleted is True


def test_finished_thread_is_deleted_immediately():
    thread = _Thread(running=False)

    retire_qthread(thread)

    assert thread.deleted is True


def test_thread_finishing_during_signal_registration_is_deleted():
    thread = _Thread(running=True)
    original_connect = thread.finished.connect

    def connect_and_finish(callback):
        original_connect(callback)
        thread.running = False

    thread.finished.connect = connect_and_finish

    retire_qthread(thread)

    assert thread.deleted is True


@pytest.mark.parametrize("retire_before_delete", [False, True])
def test_native_running_thread_survives_parent_deletion(qtbot, retire_before_delete):
    started = threading.Event()
    finish = threading.Event()

    class Worker(ManagedQThread):
        def run(self):
            started.set()
            finish.wait(5)

    parent = QWidget()
    thread = Worker(parent)
    thread.start()
    try:
        assert started.wait(2)
        if retire_before_delete:
            retire_qthread(thread)
        assert thread.parent() is None
        sip.delete(parent)
        assert not sip.isdeleted(thread)
    finally:
        finish.set()
        assert thread.wait(2000)
    qtbot.waitUntil(lambda: id(thread) not in background_operations._threads)
    if not retire_before_delete:
        retire_qthread(thread)
    qtbot.waitUntil(lambda: sip.isdeleted(thread))


def test_queued_finish_cannot_release_a_restarted_thread(qapp):
    finish = threading.Event()

    class Worker(ManagedQThread):
        def run(self):
            finish.wait(5)

    thread = Worker()
    finish.set()
    thread.start()
    assert thread.wait(2000)
    finish.clear()
    thread.start()
    try:
        qapp.processEvents()
        assert thread.isRunning()
        assert id(thread) in background_operations._threads
    finally:
        finish.set()
        assert thread.wait(2000)
        qapp.processEvents()
    assert id(thread) not in background_operations._threads


def test_overlay_shutdown_keeps_registry_finish_connected(qtbot):
    from ui.widgets.mod_details_overlay import ModDetailsOverlay

    thread = ManagedQThread()
    thread.start()
    ModDetailsOverlay._stop_thread(thread)
    qtbot.waitUntil(lambda: sip.isdeleted(thread))
    assert id(thread) not in background_operations._threads


def test_catalog_shutdown_keeps_registry_finish_connected(qtbot):
    from controllers.catalog_controller import CatalogController

    finish = threading.Event()
    controller = CatalogController.__new__(CatalogController)
    controller.catalog_service = SimpleNamespace(refresh_catalog=lambda: finish.wait(5))
    controller._catalog_worker = None
    controller._start_catalog_load()
    worker = cast(Any, controller)._catalog_worker
    try:
        controller.shutdown()
    finally:
        finish.set()
    qtbot.waitUntil(lambda: sip.isdeleted(worker))


def test_dialog_request_returns_when_its_window_closes(qtbot):
    from ui.utils.gui_thread import GuiThreadCall

    owner = QWidget()
    call = GuiThreadCall(owner)
    results = []
    queued = threading.Event()
    cast(Any, call)._requested.connect(queued.set, Qt.ConnectionType.DirectConnection)
    thread = threading.Thread(target=lambda: results.append(call.call(lambda: True)))
    thread.start()
    assert queued.wait(2)
    sip.delete(owner)
    qtbot.waitUntil(lambda: bool(results))
    thread.join(2)
    assert results == [None]


def test_changelog_worker_is_deleted_on_its_thread(qtbot):
    from ui.dialogs.changelog_dialog import ChangelogDialog

    dialog = ChangelogDialog(source="Changes")
    qtbot.addWidget(dialog)
    worker = cast(Any, dialog)._worker
    qtbot.waitUntil(lambda: dialog._thread is None)
    assert sip.isdeleted(worker)


@pytest.mark.parametrize("send_link", [True, False])
def test_one_click_socket_survives_collection_until_disconnect(qtbot, monkeypatch, send_link):
    from PyQt6.QtNetwork import QLocalSocket

    from app.startup import SingleInstanceServer

    # macOS allows 103 characters for a socket path, the test folder is longer.
    monkeypatch.delenv("TMPDIR")
    links = []
    signals = SimpleNamespace(url_received_signal=SimpleNamespace(emit=links.append))
    server = SingleInstanceServer(signals)
    assert server.listen(f"g3m-test-{uuid.uuid4().hex}")
    client = QLocalSocket()
    try:
        client.connectToServer(server.serverName())
        qtbot.waitUntil(lambda: bool(server.findChildren(QLocalSocket)))
        gc.collect()
        if send_link:
            client.write(b"g3m://https://example.com/mod.zip")
            qtbot.waitUntil(lambda: bool(links))
        else:
            client.abort()
        qtbot.waitUntil(lambda: not server.findChildren(QLocalSocket))
    finally:
        client.abort()
        server.close()
    assert links == (["g3m://https://example.com/mod.zip"] if send_link else [])
