import threading
from unittest.mock import Mock

import pytest
from PyQt6 import sip
from PyQt6.QtCore import QCoreApplication, QEvent

from config.config import NETWORK_SEMAPHORE_LIMIT
from ui.utils.image_loader import ImageLoaderRunnable, get_image_loader_pool
from workers import WorkerSignals


def test_image_loader_pool_is_bounded():
    assert get_image_loader_pool().maxThreadCount() == NETWORK_SEMAPHORE_LIMIT


def test_duplicate_image_load_times_out_without_waiting_indefinitely(monkeypatch):
    url = "https://example.com/icon.png"
    signals = Mock()
    event = Mock()
    event.wait.return_value = False
    monkeypatch.setattr("ui.utils.image_loader.get_from_cache", lambda _url: None)
    with ImageLoaderRunnable._in_flight_lock:
        ImageLoaderRunnable._in_flight = {url}
        ImageLoaderRunnable._in_flight_events = {url: event}
        ImageLoaderRunnable._in_flight_results = {}
        ImageLoaderRunnable._in_flight_waiters = {}
    try:
        ImageLoaderRunnable(url, signals).run()

        event.wait.assert_called_once_with(15)
        signals.error.emit.assert_called_once_with(url, "network:Timeout")
    finally:
        with ImageLoaderRunnable._in_flight_lock:
            ImageLoaderRunnable._in_flight.clear()
            ImageLoaderRunnable._in_flight_events.clear()
            ImageLoaderRunnable._in_flight_results.clear()
            ImageLoaderRunnable._in_flight_waiters.clear()


def test_signals_of_a_finished_load_are_deleted_on_the_ui_thread_not_the_worker(qapp):
    signals = WorkerSignals()
    errors = []
    signals.error.connect(lambda _url, message: errors.append(message))
    worker = threading.Thread(target=ImageLoaderRunnable("not a url", signals).run)
    worker.start()
    worker.join()

    # The worker gave the object to Qt instead of deleting it: the queued error still arrives, then the UI thread deletes it.
    assert not sip.isdeleted(signals)
    assert not sip.ispyowned(signals)
    QCoreApplication.sendPostedEvents()
    assert errors == ["invalid_url"]
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete.value)
    assert sip.isdeleted(signals)


def test_signals_of_a_finished_rich_text_image_fetch_are_deleted_on_the_ui_thread(qapp, monkeypatch):
    from ui.common import rich_html

    def offline():
        raise ConnectionError("offline")

    monkeypatch.setattr(rich_html, "get_session", offline)
    signals = rich_html._ImageSignals()
    worker = threading.Thread(target=rich_html._ImageFetchRunnable("https://example.com/a.png", signals).run)
    worker.start()
    worker.join()

    assert not sip.ispyowned(signals)
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete.value)
    assert sip.isdeleted(signals)


@pytest.mark.parametrize("replace", [True, False])
def test_queued_images_only_reach_current_rich_text(qtbot, monkeypatch, tmp_path, replace):
    from PyQt6.QtGui import QImage
    from PyQt6.QtWidgets import QTextBrowser

    from ui.common import rich_html

    browser = QTextBrowser()
    qtbot.addWidget(browser)
    jobs = []
    monkeypatch.setattr(rich_html.background_operations, "start_runnable", lambda _, job: jobs.append(job))
    rich_html.load_remote_images(browser, '<img src="https://example.invalid/old.png">')
    cache = Mock()
    monkeypatch.setattr(rich_html, "_cache_image", cache)
    image = QImage(8, 8, QImage.Format.Format_RGB32)
    image.fill(0)
    path = tmp_path / "old.png"
    assert image.save(str(path))
    signals = jobs[0].signals
    worker = threading.Thread(target=signals.loaded.emit, args=("https://example.invalid/old.png", path.read_bytes()))
    worker.start()
    worker.join()
    if replace:
        rich_html.load_remote_images(browser, "New description")
    QCoreApplication.sendPostedEvents(None, QEvent.Type.MetaCall)
    assert cache.call_count == (0 if replace else 1)
