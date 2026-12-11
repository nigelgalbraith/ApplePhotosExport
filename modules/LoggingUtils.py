# ============================================================
# Module:       LoggingUtils
# Description:  Session timestamps and permanent logs.
# ============================================================

import os
import re
from datetime import datetime


def timestamp():
    return datetime.now().astimezone().strftime('%Y-%m-%d %H:%M:%S %z')


def log_paths(directory, prefix):
    stamp = datetime.now().strftime('%Y-%m-%d_%H-%M-%S')
    suffix = f'{stamp}_{os.getpid()}'
    progress = directory / f'{prefix}Progress_{suffix}.txt'
    audit = directory / f'{prefix}Audit_{suffix}.txt'
    progress.touch(exist_ok=False)
    audit.touch(exist_ok=False)
    return progress, audit, suffix


def write_log(message, progress, audit, pattern=None):
    print(message, flush=True)
    with progress.open('a', encoding='utf-8') as stream:
        stream.write(message + '\n')
    if pattern is None or re.search(pattern, message, re.IGNORECASE):
        with audit.open('a', encoding='utf-8') as stream:
            stream.write(message + '\n')


def finish_session(session, data, status, code, started, log, progress, audit, extra=''):
    from time import monotonic
    from modules.SessionUtils import write_session
    data['status'] = status
    data['last_run'] = timestamp()
    try:
        write_session(session, data)
    except OSError as error:
        log(f'ERROR: Unable to save final session: {error}')
        code = code or 1
    elapsed = int(monotonic() - started)
    hours, remainder = divmod(elapsed, 3600)
    minutes, seconds = divmod(remainder, 60)
    log(f'\nSESSION SUMMARY\nStarted: {data["started_at"]}\nFinished: {data["last_run"]}\nDuration: {hours:02}:{minutes:02}:{seconds:02}\nStatus: {status}\nExit status: {code}\nSession file: {session}\nAudit log: {audit}\nProgress log: {progress}\n{extra}')
    return code
