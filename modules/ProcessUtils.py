# ============================================================
# Module:       ProcessUtils
# Description:  Process locking and live command execution.
# ============================================================

import fcntl
import os
import signal
import subprocess
from pathlib import Path


def acquire_lock(application, filename):
    directory = Path.home() / 'Library/Application Support' / application
    directory.mkdir(parents=True, exist_ok=True)
    descriptor = os.open(directory / filename, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
    try:
        fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        os.close(descriptor)
        raise RuntimeError('An operation is already running or the lock is unavailable')
    return descriptor


def run_command(arguments, log, environment=None):
    process = subprocess.Popen(arguments, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors='replace', bufsize=1, env=environment, start_new_session=True)
    try:
        for line in process.stdout:
            log(line.rstrip('\n'))
        return process.wait()
    except BaseException:
        if process.poll() is None:
            os.killpg(process.pid, signal.SIGINT)
            try:
                process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                os.killpg(process.pid, signal.SIGKILL)
                process.wait()
        raise
    finally:
        process.stdout.close()


def interrupt(signum, frame):
    raise KeyboardInterrupt()


def configure_signals():
    signal.signal(signal.SIGTERM, interrupt)
    signal.signal(signal.SIGHUP, interrupt)
