
#!/usr/bin/env python3
"""
process_utils.py

Process locking, native executable validation, signal handling
and live command execution.
"""

import fcntl
import os
import signal
import subprocess

from pathlib import Path
from typing import Callable, Optional


# ---------------------------------------------------------------------
# CONSTANTS
# ---------------------------------------------------------------------

APPLICATION_SUPPORT_DIRECTORY = "Library/Application Support"
LOCK_FILE_MODE                = 0o600
PROCESS_TIMEOUT               = 10
PROCESS_ENCODING              = "utf-8"
PROCESS_ERRORS                = "replace"
PROCESS_BUFFER_SIZE           = 1

LOCK_FLAGS = (
    os.O_CREAT |
    os.O_RDWR |
    os.O_NOFOLLOW
)

LOCK_MODE = (
    fcntl.LOCK_EX |
    fcntl.LOCK_NB
)

TERMINATION_SIGNALS = (
    signal.SIGTERM,
    signal.SIGHUP,
)


# ---------------------------------------------------------------------
# PROCESS LOCKING
# ---------------------------------------------------------------------

def acquire_lock(application: str, filename: str) -> int:
    """Acquire a nonblocking exclusive application lock."""
    home = Path.home()
    directory = home / APPLICATION_SUPPORT_DIRECTORY / application
    directory.mkdir(parents=True, exist_ok=True)
    lock_path = directory / filename
    descriptor = os.open(lock_path, LOCK_FLAGS, LOCK_FILE_MODE)
    try:
        fcntl.flock(descriptor, LOCK_MODE)
    except OSError as error:
        os.close(descriptor)
        raise RuntimeError(
            "An operation is already running or the lock is unavailable."
        ) from error
    return descriptor


def release_lock(descriptor: int) -> None:
    """Release an acquired process lock."""
    os.close(descriptor)


# ---------------------------------------------------------------------
# COMMAND VALIDATION
# ---------------------------------------------------------------------

def require_commands(commands: tuple) -> None:
    """Verify all required native executables are available."""
    for command in commands:
        available = os.access(command, os.X_OK)
        if not available:
            raise RuntimeError(f"Required utility unavailable: {command}")


# ---------------------------------------------------------------------
# COMMAND EXECUTION
# ---------------------------------------------------------------------

def run_command(
    arguments: list[str],
    log: Callable[[str], None],
    environment: Optional[dict[str, str]] = None,
) -> int:
    """Stream command output and return the process exit status."""
    process = subprocess.Popen(
        arguments,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        encoding=PROCESS_ENCODING,
        errors=PROCESS_ERRORS,
        bufsize=PROCESS_BUFFER_SIZE,
        env=environment,
        start_new_session=True,
    )
    try:
        for line in process.stdout:
            message = line.rstrip("\n")
            log(message)
        code = process.wait()
        return code
    except BaseException:
        status = process.poll()
        if status is None:
            try:
                os.killpg(process.pid, signal.SIGINT)
            except ProcessLookupError:
                pass
            try:
                process.wait(timeout=PROCESS_TIMEOUT)
            except subprocess.TimeoutExpired:
                try:
                    os.killpg(process.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
                process.wait()
        raise
    finally:
        process.stdout.close()


# ---------------------------------------------------------------------
# SIGNAL HANDLING
# ---------------------------------------------------------------------

def interrupt(signum: int, frame) -> None:
    """Convert a termination signal into a keyboard interruption."""
    raise KeyboardInterrupt()


def configure_signals() -> None:
    """Install interruption handlers for termination and hangup."""
    for termination_signal in TERMINATION_SIGNALS:
        signal.signal(termination_signal, interrupt)
