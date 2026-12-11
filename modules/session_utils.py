
#!/usr/bin/env python3
"""
session_utils.py

Atomic JSON session storage and session initialisation.
"""

import json
import os
import tempfile

from pathlib import Path


# ---------------------------------------------------------------------
# CONSTANTS
# ---------------------------------------------------------------------

JSON_ENCODING  = "utf-8"
JSON_INDENT    = 2
SESSION_STATUS = "RUNNING"

INVALID_FILENAMES = (
    "",
    ".",
    "..",
)

INVALID_PATH_CHARACTERS = (
    "/",
    "\n",
    "\r",
    "\0",
)


# ---------------------------------------------------------------------
# SESSION PATH
# ---------------------------------------------------------------------

def session_path(logs: Path, filename: str) -> Path:
    """Resolve the session filename and reject unsafe paths."""
    if filename in INVALID_FILENAMES:
        raise ValueError("Invalid session filename.")
    for character in INVALID_PATH_CHARACTERS:
        if character in filename:
            raise ValueError("Invalid session filename.")
    path = logs / filename
    if path.is_symlink():
        raise ValueError("Unsafe session file.")
    return path


# ---------------------------------------------------------------------
# SESSION STORAGE
# ---------------------------------------------------------------------

def read_session(path: Path) -> dict:
    """Read a JSON session object."""
    with path.open(encoding=JSON_ENCODING) as stream:
        data = json.load(stream)
    if not isinstance(data, dict):
        raise ValueError("Invalid session object.")
    return data


def write_session(path: Path, data: dict) -> None:
    """Atomically replace a JSON session file."""
    descriptor, temporary = tempfile.mkstemp(dir=path.parent)
    try:
        with os.fdopen(descriptor, "w", encoding=JSON_ENCODING) as stream:
            json.dump(
                data,
                stream,
                ensure_ascii=False,
                indent=JSON_INDENT,
                sort_keys=True,
            )
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


# ---------------------------------------------------------------------
# SESSION INITIALISATION
# ---------------------------------------------------------------------

def start_session(path: Path, data: dict, now: str) -> dict:
    """Persist a running session and return the stored data."""
    result = data.copy()
    result.update(
        started_at=now,
        last_run=now,
        status=SESSION_STATUS,
    )
    write_session(path, result)
    return result
