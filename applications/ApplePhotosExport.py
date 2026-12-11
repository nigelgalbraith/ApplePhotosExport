# ============================================================
# Application:  ApplePhotosExport
# Description:  Export Apple Photos using OSXPhotos.
# ============================================================

import os
import re
import sys
from functools import partial
from pathlib import Path
from time import monotonic
from modules.DialogUtils import Cancelled, select_folder, select_options, show_dialog
from modules.PathUtils import validate_destination
from modules.SessionUtils import read_session, write_session
from modules.LoggingUtils import timestamp, log_paths, write_log, finish_session
from modules.ProcessUtils import acquire_lock, configure_signals, run_command

# Configuration
APPLICATION_NAME = 'ApplePhotosExport'
PYTHON_VERSION = '3.13'
LOG_FOLDER_NAME = 'ExportLogs'
SESSION_FILE_NAME = 'ExportSession.json'
ORGANISATION_OPTIONS = {'By Album': ['--directory', '{album}', '--in-album'], 'Preserve Folder and Album Hierarchy': ['--directory', '{folder_album}', '--in-album'], 'By Year': ['--directory', '{created.year}'], 'By Year and Month': ['--directory', '{created.year}/{created.mm}'], 'By Year, Month and Day': ['--directory', '{created.year}/{created.mm}/{created.dd}'], 'All Photos - Single Folder': [], 'Unassigned Photos Only': ['--not-in-album']}
VERSION_OPTIONS = {'Originals Only': ['--skip-edited'], 'Edited Versions Where Available': ['--skip-original-if-edited'], 'Originals and Edited Versions': []}
MEDIA_OPTIONS = {'Photos and Videos': [], 'Photos Only': ['--only-photos', '--skip-live'], 'Videos Only': ['--only-movies']}
SETTINGS_OPTIONS = ['Download Missing iCloud Originals', 'Incremental Export']
AUDIT_PATTERN = r'exported|exporting|copied|updated|skipped|missing|error|failed|warning|processed:|elapsed time:|^started:|^operation:|^previous run:|^destination:|^organisation:|^versions:|^media type:|^icloud downloads:|^incremental export:|^checking|^installing|^starting|^apple photos export|^===='


def validate_session(data):
    return (data.get('organisation') in ORGANISATION_OPTIONS and data.get('versions') in VERSION_OPTIONS and data.get('media') in MEDIA_OPTIONS and data.get('download_missing') in ('Enabled', 'Disabled') and data.get('incremental_export') in ('Enabled', 'Disabled') and all(isinstance(data.get(key), str) for key in ('status', 'started_at', 'last_run')))


def select_settings(destination, session):
    saved = None
    if session.is_file():
        try:
            candidate = read_session(session)
            if validate_session(candidate):
                saved = candidate
            else:
                raise ValueError('Invalid session')
        except (OSError, ValueError, TypeError):
            show_dialog(APPLICATION_NAME, 'The previous export session could not be read or contains invalid settings.\n\nStart a new export configuration?', 'New Export', ['Cancel', 'New Export'])
    if saved is not None:
        status = saved['status']
        if status == 'RUNNING':
            status = 'INTERRUPTED (previous run did not record an end)'
        message = f'Previous export detected\n\nLast started: {saved["started_at"]}\nLast updated: {saved["last_run"]}\nStatus: {status}\n\nOrganisation: {saved["organisation"]}\nVersions: {saved["versions"]}\nMedia: {saved["media"]}\niCloud downloads: {saved["download_missing"]}\nIncremental export: {saved["incremental_export"]}\n\nDestination:\n{destination}'
        if saved['incremental_export'] == 'Disabled':
            message += '\n\nResume enables incremental export to avoid re-exporting unchanged files.'
        choice = show_dialog(APPLICATION_NAME, message, 'Resume Export', ['Cancel', 'New Export', 'Resume Export'])
        if choice == 'Resume Export':
            data = saved.copy()
            data.update(operation='Resume Export', previous_run=saved['started_at'], incremental_export='Enabled')
            return data
    organisation = select_options(APPLICATION_NAME, 'Select export organisation:', 'single', 1, list(ORGANISATION_OPTIONS))
    versions = select_options(APPLICATION_NAME, 'Select photograph and video versions:', 'single', 1, list(VERSION_OPTIONS))
    media = select_options(APPLICATION_NAME, 'Select media type:', 'single', 1, list(MEDIA_OPTIONS))
    settings = select_options(APPLICATION_NAME, 'Select additional export settings. Hold Command to select multiple options:', 'multiple', 2, SETTINGS_OPTIONS)
    cloud = 'Enabled' if SETTINGS_OPTIONS[0] in settings else 'Disabled'
    update = 'Enabled' if SETTINGS_OPTIONS[1] in settings else 'Disabled'
    message = f'Export Organisation: {organisation}\nExport Versions: {versions}\nMedia Type: {media}\niCloud Downloads: {cloud}\nIncremental Export: {update}\n\nDestination:\n{destination}'
    if saved is not None and organisation != saved['organisation']:
        message += '\n\nWARNING: The previous export used a different folder organisation. Existing exported files will remain in the destination.'
    show_dialog(APPLICATION_NAME, message, 'Start Export', ['Cancel', 'Start Export'])
    return {'organisation': organisation, 'versions': versions, 'media': media, 'download_missing': cloud, 'incremental_export': update, 'operation': 'New Export', 'previous_run': 'None'}


def build_export_arguments(data):
    arguments = [*ORGANISATION_OPTIONS[data['organisation']], *VERSION_OPTIONS[data['versions']], *MEDIA_OPTIONS[data['media']]]
    if data['download_missing'] == 'Enabled':
        arguments.extend(['--download-missing', '--use-photokit'])
    if data['incremental_export'] == 'Enabled':
        arguments.append('--update')
    return arguments


def export_status(progress, report):
    summary = ''
    with progress.open(encoding='utf-8') as stream:
        for line in stream:
            if re.search(r'Processed:.*missing:.*error:', line):
                summary = line.strip()
    if re.search(r'missing: [1-9][0-9]*|error: [1-9][0-9]*', summary):
        return 'COMPLETED WITH ERRORS', summary
    if re.search(r'missing: 0, error: 0([^0-9]|$)', summary) and report.is_file() and report.stat().st_size:
        return 'COMPLETED', summary
    return 'FINISHED - CHECK REPORT', summary


def run_export(destination, arguments, report, log):
    binary = Path.home() / '.local/bin'
    osxphotos = binary / 'osxphotos'
    uv = Path(os.environ.get('MACOSTOOLS_UV', str(binary / 'uv')))
    log('Checking OSXPhotos installation...')
    if not os.access(osxphotos, os.X_OK):
        log('Installing OSXPhotos...')
        environment = os.environ.copy()
        environment['UV_TOOL_BIN_DIR'] = str(binary)
        command = [str(uv), 'tool', 'install', '--python', PYTHON_VERSION, 'osxphotos']
        code = run_command(command, log, environment)
        if code:
            return code
    code = run_command([str(osxphotos), '--version'], log)
    if code:
        return code
    log('STARTING PHOTO EXPORT\nPress Control+C to stop the export.')
    environment = os.environ.copy()
    environment.update(PYTHONUNBUFFERED='1', NO_COLOR='1')
    command = ['/usr/bin/caffeinate', '-dims', str(osxphotos), 'export', str(destination), *arguments, '--verbose', '--verbose', '--timestamp', '--no-progress', '--theme', 'plain', '--report', str(report)]
    return run_command(command, log, environment)


def main():
    os.umask(0o077)
    configure_signals()
    if sys.platform != 'darwin':
        raise RuntimeError('ApplePhotosExport requires macOS')
    lock = acquire_lock(APPLICATION_NAME, 'Export.lock')
    try:
        return execute_export()
    finally:
        os.close(lock)


def execute_export():
    selected = select_folder('Select the photo export destination:')
    destination, logs = validate_destination(selected, LOG_FOLDER_NAME)
    session = logs / SESSION_FILE_NAME
    if session.is_symlink():
        raise ValueError('Unsafe session file')
    data = select_settings(destination, session)
    arguments = build_export_arguments(data)
    if logs.is_symlink() or session.is_symlink() or not os.access(logs, os.W_OK):
        raise ValueError('Destination unavailable or unsafe')
    progress, audit, suffix = log_paths(logs, 'Export')
    report = logs / f'ExportReport_{suffix}.csv'
    log = partial(write_log, progress=progress, audit=audit, pattern=AUDIT_PATTERN)
    final_log = partial(write_log, progress=progress, audit=audit)
    now = timestamp()
    started = monotonic()
    data.update(started_at=now, last_run=now, status='RUNNING', destination=str(destination) + '/')
    write_session(session, data)
    status, code, summary = 'FAILED', 1, ''
    try:
        final_log(f'APPLE PHOTOS EXPORT\nStarted: {now}\nOperation: {data["operation"]}\nPrevious run: {data["previous_run"]}\nDestination: {destination}\nOrganisation: {data["organisation"]}\nVersions: {data["versions"]}\nMedia Type: {data["media"]}\niCloud Downloads: {data["download_missing"]}\nIncremental Export: {data["incremental_export"]}\nExport report: {report}')
        code = run_export(destination, arguments, report, log)
        if code == 0:
            status, summary = export_status(progress, report)
        elif code in (129, 130, 143, -2, -15, -1):
            status = 'INTERRUPTED'
    except KeyboardInterrupt:
        status, code = 'INTERRUPTED', 130
    except (OSError, ValueError, RuntimeError) as error:
        final_log(f'ERROR: {error}')
        code = 1
    finally:
        extra = f'{summary}\nCSV report: {report}'
        if not report.is_file() or not report.stat().st_size:
            extra += '\nCSV report unavailable or incomplete.'
        code = finish_session(session, data, status, code, started, final_log, progress, audit, extra)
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
