"""Regression coverage for the current patch backend adapter."""

import io
import os
from pathlib import Path
from unittest.mock import Mock

import pytest

from adapters.g3mtool_adapter import G3MToolManager


@pytest.mark.parametrize("fail_callback", [False, True])
def test_output_collection_preserves_text_after_callback_error(fail_callback):
    manager = object.__new__(G3MToolManager)
    text = "Applying patch: 10%\rApplying patch: 50%\n" + "output\n" * 10_000 + "Applying patch: 100%"
    stream = io.StringIO(text)
    chunks = []
    callback = Mock(side_effect=RuntimeError("closed view") if fail_callback else None)

    manager._stream_output(stream, chunks, callback)

    assert "".join(chunks) == text
    assert stream.read() == ""
    assert callback.call_count == (1 if fail_callback else 3)


def test_execute_separates_child_arguments_from_host_options(monkeypatch):
    manager = G3MToolManager(Mock(local_config={"custom_xdelta_path": "delta.exe"}))
    monkeypatch.setattr(manager, "refresh_executable", lambda: "G3MTool.exe")
    manager._run = Mock(return_value=(0, "", ""))

    manager.execute("script.csx", ["--output", "payload"], output_path="actual.win")

    assert manager._run.call_args.args[0] == [
        "G3MTool.exe",
        "execute",
        "script.csx",
        "--output",
        "actual.win",
        "--xdelta-path",
        "delta.exe",
        "--",
        "--output",
        "payload",
    ]


@pytest.mark.parametrize(
    ("method_name", "paths", "action"),
    [
        ("batch_apply_patches", ["one.g3mpatch"], "apply"),
        ("batch_create_patches", ["modified.win"], "create"),
    ],
)
def test_batch_commands_keep_their_original_arguments(method_name, paths, action):
    manager = object.__new__(G3MToolManager)
    manager._run_command = Mock(return_value=(0, "", ""))

    getattr(manager, method_name)(
        "original.win",
        paths,
        "output",
        continue_on_error=True,
        include_xdelta_fallback=True,
    )

    assert manager._run_command.call_args.args[0] == [
        "patch",
        "batch",
        action,
        "original.win",
        *paths,
        "--out-dir",
        "output",
        "--continue-on-error",
        "--xdelta-fallback",
    ]


@pytest.mark.parametrize(
    ("method_name", "input_path", "action"),
    [
        ("xpatch_apply", "patch.xdelta", "apply"),
        ("xpatch_create", "modified.win", "create"),
    ],
)
def test_xpatch_commands_keep_their_original_arguments(
    method_name, input_path, action
):
    manager = object.__new__(G3MToolManager)
    manager._run_command = Mock(return_value=(0, "", ""))

    getattr(manager, method_name)("original.win", input_path, "output.win")

    assert manager._run_command.call_args.args[0] == [
        "xpatch",
        action,
        "original.win",
        input_path,
        "output.win",
    ]


def test_cancelling_a_patch_cleans_its_files_and_keeps_the_bundle_cache(tmp_path, monkeypatch):
    import sys
    import tempfile

    root = tmp_path / "temp"
    root.mkdir()
    monkeypatch.setattr(tempfile, "tempdir", str(root))
    monkeypatch.delenv("DOTNET_BUNDLE_EXTRACT_BASE_DIR", raising=False)
    monkeypatch.chdir(tmp_path)
    (tmp_path / "xpatch").write_text(
        "import os, time\nfrom pathlib import Path\n"
        "folder = Path(os.environ['TMP' if os.name == 'nt' else 'TMPDIR'])\n"
        "(folder / 'original').write_bytes(b'work')\n"
        "Path('ready').write_text(str(folder) + '\\n' + os.environ.get('DOTNET_BUNDLE_EXTRACT_BASE_DIR', ''), encoding='utf-8')\n"
        "time.sleep(30)\n"
    )
    manager = G3MToolManager(Mock(local_config={}))
    manager.is_cancelled = (tmp_path / "ready").exists
    result, _, _ = manager._run([sys.executable, "xpatch"])
    assert result != 0
    work, bundle = (tmp_path / "ready").read_text(encoding="utf-8").split("\n")
    assert Path(work).parent == root
    assert not Path(work).exists()
    assert bundle == (str(root / ".net") if os.name == "nt" else "")


def test_cancel_kills_a_running_command_at_once():
    import sys
    import time

    manager = G3MToolManager(Mock(local_config={}))
    started = time.monotonic()
    manager.is_cancelled = lambda: time.monotonic() - started > 0.5

    returncode, _, _ = manager._run([sys.executable, "-c", "import time; time.sleep(60)"])

    assert returncode != 0
    assert time.monotonic() - started < 10


def test_a_failing_cancel_check_still_stops_the_command():
    import sys
    import time

    manager = G3MToolManager(Mock(local_config={}))
    manager.is_cancelled = Mock(side_effect=RuntimeError("closed"))
    started = time.monotonic()

    returncode, _, _ = manager._run([sys.executable, "-c", "import time; time.sleep(60)"])

    assert returncode != 0
    assert time.monotonic() - started < 10
