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

# ============================================================
# Configuration
# ============================================================

APPLICATION_NAME = 'FileFolderCopy'
LOG_FOLDER_NAME = 'CopyLogs'
SESSION_FILE_NAME = 'CopySession.json'
COPY_OPTIONS = [
    'Skip Existing Files',
    'Update Changed Files',
    'Overwrite Existing Files'
]
SOURCE_OPTIONS = [
    'Add Files', 'Add Folders', 'View Selected Sources',
    'Remove Selected Sources', 'Continue'
]
DEFAULT_COPY_ARGUMENTS = [
    '-a', '--no-owner', '--no-group', '--no-devices', '--no-specials',
    '--progress', '--itemize-changes', '--stats'
]
LOCK_FILE_NAME = 'Copy.lock'
OSASCRIPT = '/usr/bin/osascript'
MINIMUM_SOURCE_COUNT = 1
MAXIMUM_SOURCE_COUNT = 99999
INTERRUPTION_CODES = (129, 130, 143, -2, -15, -1)
RSYNC = '/usr/bin/rsync'
CAFFEINATE = '/usr/bin/caffeinate'
AUDIT_PATTERN = (
    r'^copying:|^completed source:|^started:|^destination:|^copy mode:|'
    r'error|failed|warning|^[<>ch.][fdlsD][^ ]* |'
    r'^number of |^total |^sent |^received '
)


# ============================================================
# Functions
# ============================================================

# Select source files and folders
def select_sources(destination, application_name, log_folder_name, options):
    sources = []
    while True:
        count = len(sources)
        prompt = f'Select an operation ({count} sources selected):'
        choice = select_options(application_name, prompt, 'single', 1, options)
        if choice in options[:2]:
            kind = 'files' if choice == 'Add Files' else 'folders'
            try:
                selected = select_paths(kind, f'Select source {kind}:')
            except Cancelled:
                continue
            for value in selected:
                try:
                    source = validate_source(value, destination, sources, log_folder_name)
                    sources.append(source)
                except (OSError, ValueError) as error:
                    show_error(application_name, f'{value}: {error}')
        elif choice == 'Continue':
            if sources:
                return sources
            show_error(application_name, 'Select at least one source.')
        elif not sources:
            show_error(application_name, 'No sources selected.')
        elif choice == 'View Selected Sources':
            values = [str(source) for source in sources]
            summary = '\n'.join(values)
            show_dialog(application_name, summary, 'OK', ['OK'])
        elif choice == 'Remove Selected Sources':
            try:
                options_to_remove = [str(source) for source in sources]
                selected = select_options(application_name, 'Select a source to remove:', 'single', 1, options_to_remove)
                selected_source = Path(selected)
                sources.remove(selected_source)
            except Cancelled:
                continue


# Restore source paths from a previous session
def restore_sources(data, destination, copy_options, log_folder_name, minimum_count, maximum_count):
    destination_value = str(destination)
    if data['destination'] != destination_value or data['copy_mode'] not in copy_options:
        raise ValueError('Invalid previous session')
    values = data.get('sources')
    if values is None:
        count = int(data['source_count'])
        if not minimum_count <= count <= maximum_count:
            raise ValueError('Invalid source count')
        values = [data[f'source_{index}'] for index in range(count)]
    if not isinstance(values, list) or not values:
        raise ValueError('Invalid saved sources')
    for value in values:
        if not isinstance(value, str):
            raise ValueError('Invalid saved source path')
    sources = []
    for value in values:
        source = validate_source(value, destination, sources, log_folder_name)
        sources.append(source)
    return sources


# Build rsync copy arguments
def build_copy_arguments(mode, copy_options, default_arguments):
    if mode not in copy_options:
        raise ValueError('Invalid copy mode')
    arguments = default_arguments.copy()
    if mode == copy_options[0]:
        arguments.append('--ignore-existing')
    elif mode == copy_options[2]:
        arguments.append('--ignore-times')
    return arguments


# Validate source and destination paths
def check_sources(sources, destination, log_folder_name):
    checked = []
    for source in sources:
        valid = validate_source(source, destination, checked, log_folder_name)
        target = destination / valid.name
        validate_copy_tree(valid, target)
        checked.append(valid)


# Execute file and folder copy operations
def run_copy(sources, destination, arguments, log, log_folder_name, caffeinate, rsync):
    for source in sources:
        log(f'Copying: {source}')
        if not destination.is_dir() or not os.access(destination, os.W_OK):
            raise OSError('Destination unavailable')
        check_sources([source], destination, log_folder_name)
        source_value = str(source)
        destination_value = str(destination) + '/'
        command = [caffeinate, '-dims', rsync, *arguments, '--', source_value, destination_value]
        code = run_command(command, log)
        if code:
            log(f'ERROR: rsync exited with status {code}')
            return code
        log(f'Completed source: {source}')
    return 0


# ============================================================
# Main execution
# ============================================================

def main():
    os.umask(0o077)
    configure_signals()
    if sys.platform != 'darwin':
        raise RuntimeError('FileFolderCopy requires macOS')
    for command in (RSYNC, CAFFEINATE, OSASCRIPT):
        if not os.access(command, os.X_OK):
            raise RuntimeError(f'Required utility unavailable: {command}')
    lock = acquire_lock(APPLICATION_NAME, LOCK_FILE_NAME)
    try:
        selected = select_paths('destination', 'Select the copy destination:')
        if len(selected) != 1:
            raise ValueError('Select exactly one destination')
        destination, logs = validate_destination(selected[0], LOG_FOLDER_NAME)
        session = logs / SESSION_FILE_NAME
        if session.is_symlink():
            raise ValueError('Unsafe session file')
        choice = 'New Copy'
        if session.is_file():
            message = (
                'A previous copy session exists. '
                'Resume the saved sources and copy mode?'
            )
            choice = show_dialog(
                APPLICATION_NAME, message, 'Resume Copy',
                ['Cancel', 'New Copy', 'Resume Copy']
            )
        if choice == 'Resume Copy':
            saved = read_session(session)
            sources = restore_sources(saved, destination, COPY_OPTIONS, LOG_FOLDER_NAME,
                                      MINIMUM_SOURCE_COUNT, MAXIMUM_SOURCE_COUNT)
            mode = saved['copy_mode']
        else:
            sources = select_sources(destination, APPLICATION_NAME, LOG_FOLDER_NAME, SOURCE_OPTIONS)
            mode = select_options(APPLICATION_NAME, 'Select copy mode:', 'single', 1, COPY_OPTIONS)
        arguments = build_copy_arguments(mode, COPY_OPTIONS, DEFAULT_COPY_ARGUMENTS)
        values = [str(source) for source in sources]
        summary = '\n'.join(values)
        message = f'Copy mode: {mode}\n\nDestination:\n{destination}\n\nSources:\n{summary}'
        show_dialog(APPLICATION_NAME, message, 'Start Copy', ['Cancel', 'Start Copy'])
        check_sources(sources, destination, LOG_FOLDER_NAME)
        if logs.is_symlink() or session.is_symlink() or not os.access(logs, os.W_OK):
            raise ValueError('Unsafe or unavailable log directory')
        progress, audit, suffix = log_paths(logs, 'Copy')
        log = partial(write_log, progress=progress, audit=audit, pattern=AUDIT_PATTERN)
        final_log = partial(write_log, progress=progress, audit=audit)
        started = monotonic()
        now = timestamp()
        source_count = len(values)
        data = {
            'started_at': now,
            'last_run': now,
            'status': 'RUNNING',
            'destination': str(destination),
            'copy_mode': mode,
            'sources': values,
            'source_count': str(source_count)
        }
        for index, value in enumerate(values):
            data[f'source_{index}'] = value
        write_session(session, data)
        status, code = 'FAILED', 1
        try:
            message = (
                'FILE AND FOLDER COPY\n'
                f'Started: {now}\n'
                f'Destination: {destination}\n'
                f'Copy mode: {mode}\n'
                'Press Control+C to stop the copy.'
            )
            final_log(message)
            code = run_copy(sources, destination, arguments, log, LOG_FOLDER_NAME, CAFFEINATE, RSYNC)
            if code == 0:
                status = 'COMPLETED'
            elif code in INTERRUPTION_CODES:
                status = 'INTERRUPTED'
        except KeyboardInterrupt:
            status, code = 'INTERRUPTED', 130
        except (OSError, ValueError, RuntimeError) as error:
            final_log(f'ERROR: {error}')
            code = 1
        finally:
            code = finish_session(session, data, status, code, started, final_log, progress, audit)
        return code
    finally:
        os.close(lock)


# ============================================================
# Application entry point
# ============================================================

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
