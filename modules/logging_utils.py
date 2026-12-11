
#!/usr/bin/env python3
"""
logging_utils.py

Session timestamps, progress logs, filtered audit logs
and session finalisation.
"""

import os
import re

from datetime import datetime
from functools import partial
from pathlib import Path
from time import monotonic
from typing import Callable, Optional

from modules.session_utils import write_session


# ---------------------------------------------------------------------
# CONSTANTS
# ---------------------------------------------------------------------

LOG_ENCODING     = "utf-8"
LOG_EXTENSION    = ".txt"
TIMESTAMP_FORMAT = "%Y-%m-%d %H:%M:%S %z"
FILENAME_FORMAT  = "%Y-%m-%d_%H-%M-%S"

SECONDS_PER_HOUR   = 3600
SECONDS_PER_MINUTE = 60

INVALID_PATH_CHARACTERS = (
    "/",
    "\n",
    "\r",
    "\0",
)


# ---------------------------------------------------------------------
# TIMESTAMPS
# ---------------------------------------------------------------------

def timestamp() -> str:
    """Return the local timestamp including its UTC offset."""
    current = datetime.now()
    local = current.astimezone()
    formatted = local.strftime(TIMESTAMP_FORMAT)
    return formatted


# ---------------------------------------------------------------------
# LOG FILES
# ---------------------------------------------------------------------

def log_paths(
    directory: Path,
    prefix: str,
) -> tuple[Path, Path, str]:
    """Create unique progress and audit log files."""
    if not prefix:
        raise ValueError("Log prefix cannot be empty.")
    for character in INVALID_PATH_CHARACTERS:
        if character in prefix:
            raise ValueError("Invalid log prefix.")
    current = datetime.now()
    stamp = current.strftime(FILENAME_FORMAT)
    process_id = os.getpid()
    suffix = f"{stamp}_{process_id}"
    progress = directory / f"{prefix}Progress_{suffix}{LOG_EXTENSION}"
    audit = directory / f"{prefix}Audit_{suffix}{LOG_EXTENSION}"
    progress.touch(exist_ok=False)
    try:
        audit.touch(exist_ok=False)
    except OSError:
        progress.unlink(missing_ok=True)
        raise
    return progress, audit, suffix


# ---------------------------------------------------------------------
# LOG WRITING
# ---------------------------------------------------------------------

def write_log(
    message: str,
    progress: Path,
    audit: Path,
    pattern: Optional[str] = None,
) -> None:
    """Write live progress and optionally filtered audit output."""
    print(message, flush=True)
    with progress.open("a", encoding=LOG_ENCODING) as stream:
        stream.write(message + "\n")
    if pattern is None:
        matched = True
    else:
        matched = re.search(pattern, message, re.IGNORECASE)
    if matched:
        with audit.open("a", encoding=LOG_ENCODING) as stream:
            stream.write(message + "\n")


def prepare_logs(
    directory: Path,
    prefix: str,
    pattern: str,
) -> dict:
    """Create log files and return streaming log callbacks."""
    re.compile(pattern, re.IGNORECASE)
    progress, audit, suffix = log_paths(directory, prefix)
    log = partial(
        write_log,
        progress=progress,
        audit=audit,
        pattern=pattern,
    )
    final_log = partial(
        write_log,
        progress=progress,
        audit=audit,
    )
    return {
        "progress": progress,
        "audit": audit,
        "suffix": suffix,
        "log": log,
        "final_log": final_log,
    }


# ---------------------------------------------------------------------
# SESSION FINALISATION
# ---------------------------------------------------------------------

def finish_session(
    session: Path,
    data: dict,
    status: str,
    code: int,
    started: float,
    log: Callable[[str], None],
    progress: Path,
    audit: Path,
    extra: str = "",
) -> int:
    """Persist the final status and write a session summary."""
    finished = timestamp()
    data["status"] = status
    data["last_run"] = finished
    try:
        write_session(session, data)
    except OSError as error:
        log(f"ERROR: Unable to save final session: {error}")
        code = code or 1
    current = monotonic()
    elapsed = int(current - started)
    hours, remainder = divmod(elapsed, SECONDS_PER_HOUR)
    minutes, seconds = divmod(remainder, SECONDS_PER_MINUTE)
    message = (
        "\nSESSION SUMMARY\n"
        f'Started: {data["started_at"]}\n'
        f'Finished: {data["last_run"]}\n'
        f"Duration: {hours:02}:{minutes:02}:{seconds:02}\n"
        f"Status: {status}\n"
        f"Exit status: {code}\n"
        f"Session file: {session}\n"
        f"Audit log: {audit}\n"
        f"Progress log: {progress}\n"
        f"{extra}"
    )
    log(message)
    return code
