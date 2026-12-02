"""
Utility functions for Deltarune save management.
This module contains functions that are specific to save file handling
and should not be part of the main launcher codebase.
"""
import os
import re
import tempfile

SAVE_SLOT_FINISH_MAP = {0: 3, 1: 4, 2: 5}


def is_valid_save_path(path: str) -> bool:
    """
    Check if the given path is a valid Deltarune save folder.
    A valid save folder should contain at least one save file matching the pattern filech{chapter}_{slot}.

    Args:
        path: Path to the directory to check

    Returns:
        True if the path contains at least one valid save file, False otherwise
    """
    if not path or not os.path.isdir(path):
        return False
    try:
        save_file_pattern = re.compile(r'^filech\d+_\d+$')
        for entry in os.listdir(path):
            if save_file_pattern.match(entry) and os.path.isfile(os.path.join(path, entry)):
                return True
    except (OSError, PermissionError):
        return False
    return False


SUMMARY_FILE = 'dr.ini'


def summary_section(chapter: int, slot: int) -> str:
    """Name of the dr.ini section that holds the file-select summary of a save (name, time, room)."""
    return f'G{slot}' if chapter == 1 else f'G_{chapter}_{slot}'


def _read_ini_blocks(path: str) -> tuple[list[list], str]:
    # Whole sections are kept as raw lines, so values the game wrote come back byte for byte.
    if not os.path.exists(path):
        return [], '\r\n'
    with open(path, 'rb') as f:
        text = f.read().decode('utf-8', errors='surrogateescape')
    newline = '\r\n' if '\r\n' in text else '\n'
    blocks = [[None, []]]
    for line in text.splitlines(keepends=True):
        match = re.match(r'^\s*\[([^\]]+)\]\s*$', line)
        if match:
            blocks.append([match.group(1), [line]])
        else:
            blocks[-1][1].append(line)
    return blocks, newline


def read_summaries(path: str, names) -> dict[str, list[str]]:
    """The raw lines of the named sections that exist in an ini file."""
    wanted = set(names)
    blocks, _ = _read_ini_blocks(path)
    return {name: lines for name, lines in blocks if name in wanted}


def write_summaries(path: str, updates: dict) -> None:
    """Replaces, adds (lines) or removes (None) whole sections of an ini file and keeps every other section."""
    if not updates:
        return
    if not os.path.exists(path) and all(v is None for v in updates.values()):
        return
    blocks, newline = _read_ini_blocks(path)
    result = []
    written = set()
    for name, lines in blocks:
        if name not in updates:
            result.append(lines)
        elif name not in written:  # a repeated section goes too, so a stale copy cannot be read back
            written.add(name)
            if updates[name] is not None:
                result.append(list(updates[name]))
    for name, new in updates.items():
        if name not in written and new is not None:
            result.append(list(new))
    out = []
    for lines in result:
        if out and lines and not out[-1].endswith(('\n', '\r')):
            out[-1] += newline
        out.extend(lines)
    data = ''.join(out).encode('utf-8', errors='surrogateescape')
    folder = os.path.dirname(path) or '.'
    fd, tmp = tempfile.mkstemp(prefix=os.path.basename(path) + '.', suffix='.tmp', dir=folder)
    try:
        with os.fdopen(fd, 'wb') as f:
            f.write(data)
        os.replace(tmp, path)
    except OSError:
        if os.path.exists(tmp):
            os.remove(tmp)
        raise
