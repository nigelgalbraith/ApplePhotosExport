# ============================================================
# Application:  FileFolderCopy
# Description:  Copy multiple files and folders to one destination.
# ============================================================

import os
import sys
from functools import partial
from pathlib import Path
from time import monotonic
from modules.DialogUtils import Cancelled, select_paths, select_options, show_dialog, show_error
from modules.PathUtils import validate_destination, validate_source, validate_copy_tree
from modules.SessionUtils import read_session, write_session
from modules.LoggingUtils import timestamp, log_paths, write_log, finish_session
from modules.ProcessUtils import acquire_lock, configure_signals, run_command

# Configuration
APPLICATION_NAME = 'FileFolderCopy'
LOG_FOLDER_NAME = 'CopyLogs'
SESSION_FILE_NAME = 'CopySession.json'
COPY_OPTIONS = ['Skip Existing Files', 'Update Changed Files', 'Overwrite Existing Files']
RSYNC = '/usr/bin/rsync'
CAFFEINATE = '/usr/bin/caffeinate'
AUDIT_PATTERN = r'^copying:|^completed source:|^started:|^destination:|^copy mode:|error|failed|warning|^[<>ch.][fdlsD][^ ]* |^number of |^total |^sent |^received '


def select_sources(destination):
    sources = []
    options = ['Add Files', 'Add Folders', 'View Selected Sources', 'Remove Selected Sources', 'Continue']
    while True:
        choice = select_options(APPLICATION_NAME, f'Select an operation ({len(sources)} sources selected):', 'single', 1, options)
        if choice in options[:2]:
            kind = 'files' if choice == 'Add Files' else 'folders'
            try:
                selected = select_paths(kind, f'Select source {kind}:')
            except Cancelled:
                continue
            for value in selected:
                try:
                    source = validate_source(value, destination, sources, LOG_FOLDER_NAME)
                    sources.append(source)
                except (OSError, ValueError) as error:
                    show_error(APPLICATION_NAME, f'{value}: {error}')
        elif choice == 'Continue':
            if sources:
                return sources
            show_error(APPLICATION_NAME, 'Select at least one source.')
        elif not sources:
            show_error(APPLICATION_NAME, 'No sources selected.')
        elif choice == 'View Selected Sources':
            summary = '\n'.join(map(str, sources))
            show_dialog(APPLICATION_NAME, summary, 'OK', ['OK'])
        elif choice == 'Remove Selected Sources':
            try:
                options_to_remove = list(map(str, sources))
                selected = select_options(APPLICATION_NAME, 'Select a source to remove:', 'single', 1, options_to_remove)
                sources.remove(Path(selected))
            except Cancelled:
                continue


def restore_sources(data, destination):
    if data['destination'] != str(destination) or data['copy_mode'] not in COPY_OPTIONS:
        raise ValueError('Invalid previous session')
    values = data.get('sources')
    if values is None:
        count = int(data['source_count'])
        if not 1 <= count <= 99999:
            raise ValueError('Invalid source count')
        values = [data[f'source_{index}'] for index in range(count)]
    if not isinstance(values, list) or not values or not all(isinstance(value, str) for value in values):
        raise ValueError('Invalid saved sources')
    sources = []
    for value in values:
        source = validate_source(value, destination, sources, LOG_FOLDER_NAME)
        sources.append(source)
    return sources


def build_copy_arguments(mode):
    if mode not in COPY_OPTIONS:
        raise ValueError('Invalid copy mode')
    arguments = ['-a', '--no-owner', '--no-group', '--no-devices', '--no-specials', '--progress', '--itemize-changes', '--stats']
    if mode == COPY_OPTIONS[0]:
        arguments.append('--ignore-existing')
    elif mode == COPY_OPTIONS[2]:
        arguments.append('--ignore-times')
    return arguments


def check_sources(sources, destination):
    checked = []
    for source in sources:
        valid = validate_source(source, destination, checked, LOG_FOLDER_NAME)
        target = destination / valid.name
        validate_copy_tree(valid, target)
        checked.append(valid)


def run_copy(sources, destination, arguments, log):
    for source in sources:
        log(f'Copying: {source}')
        if not destination.is_dir() or not os.access(destination, os.W_OK):
            raise OSError('Destination unavailable')
        check_sources([source], destination)
        command = [CAFFEINATE, '-dims', RSYNC, *arguments, '--', str(source), str(destination) + '/']
        code = run_command(command, log)
        if code:
            log(f'ERROR: rsync exited with status {code}')
            return code
        log(f'Completed source: {source}')
    return 0


def main():
    os.umask(0o077)
    configure_signals()
    if sys.platform != 'darwin':
        raise RuntimeError('FileFolderCopy requires macOS')
    for command in (RSYNC, CAFFEINATE, '/usr/bin/osascript'):
        if not os.access(command, os.X_OK):
            raise RuntimeError(f'Required utility unavailable: {command}')
    lock = acquire_lock(APPLICATION_NAME, 'Copy.lock')
    try:
        return execute_copy()
    finally:
        os.close(lock)


def execute_copy():
    selected = select_paths('destination', 'Select the copy destination:')
    if len(selected) != 1:
        raise ValueError('Select exactly one destination')
    destination, logs = validate_destination(selected[0], LOG_FOLDER_NAME)
    session = logs / SESSION_FILE_NAME
    if session.is_symlink():
        raise ValueError('Unsafe session file')
    choice = 'New Copy'
    if session.is_file():
        choice = show_dialog(APPLICATION_NAME, 'A previous copy session exists. Resume the saved sources and copy mode?', 'Resume Copy', ['Cancel', 'New Copy', 'Resume Copy'])
    if choice == 'Resume Copy':
        saved = read_session(session)
        sources = restore_sources(saved, destination)
        mode = saved['copy_mode']
    else:
        sources = select_sources(destination)
        mode = select_options(APPLICATION_NAME, 'Select copy mode:', 'single', 1, COPY_OPTIONS)
    arguments = build_copy_arguments(mode)
    summary = '\n'.join(map(str, sources))
    message = f'Copy mode: {mode}\n\nDestination:\n{destination}\n\nSources:\n{summary}'
    show_dialog(APPLICATION_NAME, message, 'Start Copy', ['Cancel', 'Start Copy'])
    check_sources(sources, destination)
    if logs.is_symlink() or session.is_symlink() or not os.access(logs, os.W_OK):
        raise ValueError('Unsafe or unavailable log directory')
    progress, audit, suffix = log_paths(logs, 'Copy')
    log = partial(write_log, progress=progress, audit=audit, pattern=AUDIT_PATTERN)
    final_log = partial(write_log, progress=progress, audit=audit)
    started = monotonic()
    now = timestamp()
    values = list(map(str, sources))
    data = {'started_at': now, 'last_run': now, 'status': 'RUNNING', 'destination': str(destination), 'copy_mode': mode, 'sources': values, 'source_count': str(len(values))}
    for index, value in enumerate(values):
        data[f'source_{index}'] = value
    write_session(session, data)
    status, code = 'FAILED', 1
    try:
        final_log(f'FILE AND FOLDER COPY\nStarted: {now}\nDestination: {destination}\nCopy mode: {mode}\nPress Control+C to stop the copy.')
        code = run_copy(sources, destination, arguments, log)
        if code == 0:
            status = 'COMPLETED'
        elif code in (129, 130, 143, -2, -15, -1):
            status = 'INTERRUPTED'
    except KeyboardInterrupt:
        status, code = 'INTERRUPTED', 130
    except (OSError, ValueError, RuntimeError) as error:
        final_log(f'ERROR: {error}')
        code = 1
    finally:
        code = finish_session(session, data, status, code, started, final_log, progress, audit)
    return code


if __name__ == '__main__':
    try:
        result = main()
    except Cancelled:
        result = 0
    except KeyboardInterrupt:
        result = 130
    except (OSError, ValueError, RuntimeError, KeyError, TypeError) as error:
        print(f'ERROR: {error}', file=sys.stderr)
        result = 1
    sys.exit(result)
