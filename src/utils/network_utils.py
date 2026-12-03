"""Network utilities for HTTP requests and downloads."""

import contextlib
import logging
import os
import re
import threading
import time
from pathlib import Path
from urllib.parse import urljoin, urlparse

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

from config.config import (
    DOWNLOAD_CHUNK_SIZE,
    MAX_DOWNLOAD_RETRIES,
    NETWORK_TIMEOUT_LONG,
    NETWORK_TIMEOUT_MEDIUM,
    NETWORK_TIMEOUT_SHORT,
)

logger = logging.getLogger(__name__)

_thread_local = threading.local()
_REDIRECT_STATUS_CODES = frozenset({301, 302, 303, 307, 308})
GAMEBANANA_DOWNLOAD_HOSTS = frozenset({"gamebanana.com"})


def get_session(app_state=None):
    if (
        app_state
        and hasattr(app_state, "network_session")
        and app_state.network_session is not None
    ):
        return app_state.network_session
    session = getattr(_thread_local, "session", None)
    if session is None:
        session = _build_session()
        _thread_local.session = session
    return session


def _build_session():
    from config.config import APP_VERSION, BROWSER_HEADERS

    for n in ("urllib3.connectionpool", "requests"):
        logging.getLogger(n).setLevel(logging.ERROR)
    s = requests.Session()
    h = dict(BROWSER_HEADERS or {})
    h.setdefault("User-Agent", f"G3M/{APP_VERSION}")
    s.headers.update(h)
    r = Retry(
        total=3,
        connect=3,
        read=3,
        backoff_factor=0.3,
        status_forcelist=(429, 500, 502, 503, 504),
        allowed_methods=("HEAD", "GET", "PUT", "DELETE", "OPTIONS", "TRACE", "POST"),
    )
    a = HTTPAdapter(max_retries=r, pool_connections=8, pool_maxsize=32)
    s.mount("http://", a)
    s.mount("https://", a)
    return s


def _safe_basename(name):
    base = name.replace("\\", "/").rstrip("/").rsplit("/", 1)[-1].strip()
    if base in ("", ".", "..") or re.match(r"^[A-Za-z]:", base):
        return ""
    return base


def get_filename_from_url(s, url):
    try:
        from urllib.parse import unquote, urlparse

        h = s.head(url, timeout=NETWORK_TIMEOUT_MEDIUM, allow_redirects=True).headers
        if (cd := h.get("Content-Disposition")) and (
            m := re.search(r"filename\*?=(.+)", cd, re.I)
        ):
            f = m.group(1).strip()
            name = _safe_basename(
                unquote(f[7:], "utf-8")
                if f.lower().startswith("utf-8''")
                else f.strip("\"'")
            )
            if name:
                return name
        p = urlparse(url).path
        if (
            p
            and p != "/"
            and "." in (bn := _safe_basename(unquote(p)))
        ):
            return bn
    except Exception as e:
        logger.debug(
            f"get_filename_from_url: failed to derive filename from headers/url {url}: {e}",
            exc_info=True,
        )
    return _safe_basename(Path(url.split("?", 1)[0]).name) or "file.tmp"


def _validate_trusted_download_url(url: str, allowed_hosts: frozenset[str]) -> None:
    parsed = urlparse(url)
    host = (parsed.hostname or "").casefold()
    if (
        parsed.scheme != "https"
        or not host
        or not any(host == allowed or host.endswith(f".{allowed}") for allowed in allowed_hosts)
    ):
        raise RuntimeError(f"download URL is outside the trusted HTTPS hosts: {url}")


def _download_request(session, method: str, url: str, *, allowed_hosts, **kwargs):
    if not allowed_hosts:
        return getattr(session, method)(url, allow_redirects=True, **kwargs)
    current_url = url
    for _ in range(6):
        _validate_trusted_download_url(current_url, allowed_hosts)
        response = getattr(session, method)(current_url, allow_redirects=False, **kwargs)
        if getattr(response, "status_code", 0) not in _REDIRECT_STATUS_CODES:
            return response
        location = response.headers.get("location")
        with contextlib.suppress(Exception):
            response.close()
        if not location:
            raise RuntimeError("trusted download redirect has no destination")
        current_url = urljoin(current_url, location)
    raise RuntimeError("trusted download exceeded the redirect limit")


def download_file(
    session,
    url,
    tmp_path,
    progress_callback=None,
    total_size=0,
    downloaded_ref=None,
    max_retries=MAX_DOWNLOAD_RETRIES,
    cancel_check=None,
    on_response=None,
    allowed_hosts: frozenset[str] | None = None,
):
    session = session or get_session()
    if downloaded_ref is None:
        downloaded_ref = [0]
    # The size comes from the first full GET: a separate HEAD walks the whole redirect chain again before any byte arrives.
    expected_size = 0
    for attempt in range(1, max_retries + 1):
        if cancel_check and cancel_check():
            raise RuntimeError("download_cancelled")
        try:
            current_size = os.path.getsize(tmp_path) if os.path.exists(tmp_path) else 0
            headers = (
                {"Range": f"bytes={current_size}-"}
                if expected_size and 0 < current_size < expected_size
                else {}
            )
            r = _download_request(
                session,
                "get",
                url,
                allowed_hosts=allowed_hosts,
                stream=True,
                timeout=NETWORK_TIMEOUT_LONG,
                headers=headers,
            )
            r.raise_for_status()
            try:
                if on_response:
                    on_response(r)
            except (TypeError, AttributeError) as e:
                logger.debug(f"download_file: on_response callback failed: {e}")
            mode = (
                "ab"
                if getattr(r, "status_code", 200) == 206 and "Range" in headers
                else "wb"
            )
            if mode == "wb":
                downloaded_ref[0] = 0
            try:
                this_request_expected = int(r.headers.get("content-length", 0))
            except (ValueError, TypeError):
                this_request_expected = 0
            effective_total = total_size or expected_size
            if mode == "wb" and not expected_size:
                expected_size = this_request_expected
            if not effective_total and this_request_expected:
                effective_total = (
                    current_size + this_request_expected
                    if mode == "ab"
                    else this_request_expected
                )
            written_this_request = 0
            with open(tmp_path, mode) as f:
                for chunk in r.iter_content(chunk_size=DOWNLOAD_CHUNK_SIZE):
                    if not chunk:
                        continue
                    if cancel_check and cancel_check():
                        raise RuntimeError("download_cancelled")
                    f.write(chunk)
                    sz = len(chunk)
                    written_this_request += sz
                    downloaded_ref[0] += sz
                    if effective_total > 0 and progress_callback:
                        with contextlib.suppress(TypeError, ZeroDivisionError):
                            progress_callback(
                                int(
                                    min(
                                        100,
                                        max(
                                            0,
                                            downloaded_ref[0] / effective_total * 100,
                                        ),
                                    )
                                )
                            )
            if this_request_expected and written_this_request < this_request_expected:
                raise OSError("connection dropped during download")
            if (
                expected_size
                and (os.path.getsize(tmp_path) if os.path.exists(tmp_path) else 0)
                < expected_size
            ):
                raise OSError("incomplete download")
            return
        except (requests.RequestException, OSError):
            if cancel_check and cancel_check():
                raise RuntimeError("download_cancelled") from None
            if attempt >= max_retries:
                raise
            time.sleep(min(2.0, 0.2 * attempt))


def check_internet_connection(max_attempts=2):
    attempts_remaining = max_attempts
    while attempts_remaining > 0:
        try:
            get_session().get(
                "http://connectivitycheck.gstatic.com", timeout=NETWORK_TIMEOUT_SHORT
            )
            return True
        except requests.RequestException:
            attempts_remaining -= 1
            continue
    return False


def safe_request(method, url, session=None, timeout=None, **kwargs):
    try:
        return getattr(session or get_session(), method.lower())(
            url, timeout=timeout or NETWORK_TIMEOUT_MEDIUM, **kwargs
        )
    except Exception:
        return None


def cloud_function_request(method, url, session=None, timeout=None, **kwargs):
    return safe_request(method, url, session=session, timeout=timeout, **kwargs)
