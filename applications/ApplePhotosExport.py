#!/usr/bin/env python3
"""
Apple Photos Export

Export Apple Photos to a selected destination using OSXPhotos.

Operation Overview
------------------
1. Validate the platform and acquire an exclusive application lock.
2. Select the destination and inspect any previous export session.
3. Resume with incremental export or select new export settings.
4. Build arguments, prepare logs and save the running session.
5. Check or install OSXPhotos using uv, then export with caffeinate.
6. Record completion status, CSV report and session summary.
7. Release the application lock.

Requires macOS. Run through the MacOSTools launcher.
"""

import os
import re
import sys

from functools import partial
from pathlib import Path
from time import monotonic

from modules.DialogUtils import (
    Cancelled,
    select_folder,
    select_options,
    show_dialog
)

from modules.PathUtils import (
    validate_destination
)

from modules.SessionUtils import (
    read_session,
    write_session
)

from modules.LoggingUtils import (
    timestamp,
    log_paths,
    write_log,
    finish_session
)

from modules.ProcessUtils import (
    acquire_lock,
    configure_signals,
    run_command
)


# =====================
# CONSTANTS
# =====================

APPLICATION_NAME          = "ApplePhotosExport"
PYTHON_VERSION            = "3.13"
LOG_FOLDER_NAME           = "ExportLogs"
SESSION_FILE_NAME         = "ExportSession.json"
LOCK_FILE_NAME            = "Export.lock"
BIN_DIRECTORY             = ".local/bin"
UV_ENVIRONMENT_KEY        = "MACOSTOOLS_UV"
CAFFEINATE                = "/usr/bin/caffeinate"
CLOUD_ARGUMENTS           = ["--download-missing", "--use-photokit"]
UPDATE_ARGUMENTS          = ["--update"]
EXPORT_ARGUMENTS = [
    "--verbose", "--verbose", "--timestamp", "--no-progress",
    "--theme", "plain", "--report"
]

ORGANISATION_OPTIONS = {
    "By Album": [
        "--directory",
        "{album}",
        "--in-album"
    ],
    "Preserve Folder and Album Hierarchy": [
        "--directory",
        "{folder_album}",
        "--in-album"
    ],
    "By Year": [
        "--directory",
        "{created.year}"
    ],
    "By Year and Month": [
        "--directory",
        "{created.year}/{created.mm}"
    ],
    "By Year, Month and Day": [
        "--directory",
        "{created.year}/{created.mm}/{created.dd}"
    ],
    "All Photos - Single Folder": [],
    "Unassigned Photos Only": [
        "--not-in-album"
    ]
}

VERSION_OPTIONS = {
    "Originals Only": [
        "--skip-edited"
    ],
    "Edited Versions Where Available": [
        "--skip-original-if-edited"
    ],
    "Originals and Edited Versions": []
}

MEDIA_OPTIONS = {
    "Photos and Videos": [],
    "Photos Only": [
        "--only-photos",
        "--skip-live"
    ],
    "Videos Only": [
        "--only-movies"
    ]
}

SETTINGS_OPTIONS = [
    "Download Missing iCloud Originals",
    "Incremental Export"
]

VALID_SETTING_VALUES = (
    "Enabled",
    "Disabled"
)

REQUIRED_SESSION_FIELDS = (
    "status",
    "started_at",
    "last_run"
)

INTERRUPTION_CODES = (
    129,
    130,
    143,
    -1,
    -2,
    -15
)

AUDIT_PATTERN = (
    r"exported|exporting|copied|updated|skipped|"
    r"missing|error|failed|warning|processed:|"
    r"elapsed time:|^started:|^operation:|"
    r"^previous run:|^destination:|"
    r"^organisation:|^versions:|^media type:|"
    r"^icloud downloads:|^incremental export:|"
    r"^checking|^installing|^starting|"
    r"^apple photos export|^===="
)

SUMMARY_PATTERN = (
    r"Processed:.*missing:.*error:"
)

ERROR_PATTERN = (
    r"missing: [1-9][0-9]*|error: [1-9][0-9]*"
)

SUCCESS_PATTERN = (
    r"missing: 0, error: 0([^0-9]|$)"
)


# =====================
# HELPERS
# =====================

# Validate saved export session
def validate_session(data: dict, organisation_choices: dict, version_choices: dict,
                     media_choices: dict, valid_setting_values: tuple,
                     required_session_fields: tuple) -> bool:
    """Check saved export settings and required session fields."""
    if not isinstance(data, dict):
        return False
    organisation = data.get("organisation")
    versions = data.get("versions")
    media = data.get("media")
    cloud = data.get("download_missing")
    update = data.get("incremental_export")
    if not isinstance(organisation, str):
        return False
    if not isinstance(versions, str):
        return False
    if not isinstance(media, str):
        return False
    if organisation not in organisation_choices:
        return False
    if versions not in version_choices:
        return False
    if media not in media_choices:
        return False
    if cloud not in valid_setting_values:
        return False
    if update not in valid_setting_values:
        return False
    for key in required_session_fields:
        value = data.get(key)
        if not isinstance(value, str):
            return False
    return True


# Build OSXPhotos export arguments
def build_export_arguments(data: dict, organisation_choices: dict, version_choices: dict,
                           media_choices: dict, cloud_arguments: list[str],
                           update_arguments: list[str]) -> list[str]:
    """Build OSXPhotos arguments from the selected export settings."""
    organisation = data["organisation"]
    versions = data["versions"]
    media = data["media"]
    cloud = data["download_missing"]
    update = data["incremental_export"]
    arguments = []
    arguments.extend(organisation_choices[organisation])
    arguments.extend(version_choices[versions])
    arguments.extend(media_choices[media])
    if cloud == "Enabled":
        arguments.extend(cloud_arguments)
    if update == "Enabled":
        arguments.extend(update_arguments)
    return arguments


# Determine export completion status
def export_status(progress: Path, report: Path, summary_pattern: str,
                  error_pattern: str, success_pattern: str) -> tuple[str, str]:
    """Determine completion status from the progress log and CSV report."""
    summary = ""
    with progress.open(encoding="utf-8") as stream:
        for line in stream:
            match = re.search(summary_pattern, line)
            if match:
                summary = line.strip()
    errors = re.search(error_pattern, summary)
    if errors:
        return "COMPLETED WITH ERRORS", summary
    success = re.search(success_pattern, summary)
    report_exists = report.is_file()
    if success and report_exists:
        report_info = report.stat()
        if report_info.st_size > 0:
            return "COMPLETED", summary
    return "FINISHED - CHECK REPORT", summary


# Execute OSXPhotos export
def run_export(destination: Path, arguments: list[str], report: Path, log,
               osxphotos: Path, caffeinate: str, export_arguments: list[str]) -> int:
    """Execute the configured export and return its exit status."""
    log(
        "STARTING PHOTO EXPORT\n"
        "Press Control+C to stop the export."
    )
    environment = os.environ.copy()
    environment["PYTHONUNBUFFERED"] = "1"
    environment["NO_COLOR"] = "1"
    command = [
        caffeinate,
        "-dims",
        str(osxphotos),
        "export",
        str(destination)
    ]
    command.extend(arguments)
    command.extend(export_arguments)
    command.append(str(report))
    code = run_command(
        command,
        log,
        environment
    )
    return code


# =====================
# MAIN WORKFLOW
# =====================

def main() -> int:
    """Select, validate, execute and finalise an export session."""
    try:
        os.umask(0o077)
        configure_signals()
        if sys.platform != "darwin":
            raise RuntimeError(
                "ApplePhotosExport requires macOS"
            )
        # Acquire application lock
        lock = acquire_lock(
            APPLICATION_NAME,
            LOCK_FILE_NAME
        )
        try:
            # Select destination
            selected = select_folder(
                "Select the photo export destination:"
            )
            # Validate destination
            destination, logs = validate_destination(
                selected,
                LOG_FOLDER_NAME
            )
            session = logs / SESSION_FILE_NAME
            if session.is_symlink():
                raise ValueError("Unsafe session file")
            # Read and validate the previous session
            saved = None
            invalid_session = False
            if session.is_file():
                try:
                    candidate = read_session(session)
                    valid = validate_session(
                        candidate, ORGANISATION_OPTIONS, VERSION_OPTIONS, MEDIA_OPTIONS,
                        VALID_SETTING_VALUES, REQUIRED_SESSION_FIELDS
                    )
                    if valid:
                        saved = candidate
                    else:
                        invalid_session = True
                except (OSError, ValueError, TypeError):
                    invalid_session = True
            # Select export settings
            choice = "New Export"
            if invalid_session:
                message = (
                    "The previous export session could not be read or contains invalid settings.\n\n"
                    "Start a new export configuration?"
                )
                show_dialog(APPLICATION_NAME, message, "New Export", ["Cancel", "New Export"])
            if saved is not None:
                status = saved["status"]
                if status == "RUNNING":
                    status = (
                        "INTERRUPTED "
                        "(previous run did not record an end)"
                    )
                message = (
                    "Previous export detected\n\n"
                    f'Last started: {saved["started_at"]}\n'
                    f'Last updated: {saved["last_run"]}\n'
                    f'Status: {status}\n\n'
                    f'Organisation: {saved["organisation"]}\n'
                    f'Versions: {saved["versions"]}\n'
                    f'Media: {saved["media"]}\n'
                    f'iCloud downloads: {saved["download_missing"]}\n'
                    f'Incremental export: {saved["incremental_export"]}\n\n'
                    f'Destination:\n{destination}'
                )
                if saved["incremental_export"] == "Disabled":
                    message += (
                        "\n\nResume enables incremental export "
                        "to avoid re-exporting unchanged files."
                    )
                choice = show_dialog(
                    APPLICATION_NAME,
                    message,
                    "Resume Export",
                    ["Cancel", "New Export", "Resume Export"]
                )
                if choice == "Resume Export":
                    data = saved.copy()
                    data["operation"] = "Resume Export"
                    data["previous_run"] = saved["started_at"]
                    data["incremental_export"] = "Enabled"
            if choice != "Resume Export":
                organisation_options = list(ORGANISATION_OPTIONS)
                organisation = select_options(
                    APPLICATION_NAME,
                    "Select export organisation:",
                    "single",
                    1,
                    organisation_options
                )
                version_options = list(VERSION_OPTIONS)
                versions = select_options(
                    APPLICATION_NAME,
                    "Select photograph and video versions:",
                    "single",
                    1,
                    version_options
                )
                media_options = list(MEDIA_OPTIONS)
                media = select_options(
                    APPLICATION_NAME,
                    "Select media type:",
                    "single",
                    1,
                    media_options
                )
                settings = select_options(
                    APPLICATION_NAME,
                    "Select additional export settings. "
                    "Hold Command to select multiple options:",
                    "multiple",
                    2,
                    SETTINGS_OPTIONS
                )
                cloud = "Disabled"
                update = "Disabled"
                if SETTINGS_OPTIONS[0] in settings:
                    cloud = "Enabled"
                if SETTINGS_OPTIONS[1] in settings:
                    update = "Enabled"
                message = (
                    f'Export Organisation: {organisation}\n'
                    f'Export Versions: {versions}\n'
                    f'Media Type: {media}\n'
                    f'iCloud Downloads: {cloud}\n'
                    f'Incremental Export: {update}\n\n'
                    f'Destination:\n{destination}'
                )
                if saved is not None:
                    if organisation != saved["organisation"]:
                        message += (
                            "\n\nWARNING: The previous export used a "
                            "different folder organisation. Existing "
                            "exported files will remain in the destination."
                        )
                show_dialog(
                    APPLICATION_NAME,
                    message,
                    "Start Export",
                    ["Cancel", "Start Export"]
                )
                data = {
                    "organisation": organisation,
                    "versions": versions,
                    "media": media,
                    "download_missing": cloud,
                    "incremental_export": update,
                    "operation": "New Export",
                    "previous_run": "None"
                }
            # Build export arguments
            arguments = build_export_arguments(
                data, ORGANISATION_OPTIONS, VERSION_OPTIONS, MEDIA_OPTIONS,
                CLOUD_ARGUMENTS, UPDATE_ARGUMENTS
            )
            # Resolve dependency paths
            home = Path.home()
            binary = home / BIN_DIRECTORY
            osxphotos = binary / "osxphotos"
            default_uv = binary / "uv"
            default_uv_path = str(default_uv)
            uv_path = os.environ.get(UV_ENVIRONMENT_KEY, default_uv_path)
            uv = Path(uv_path)
            # Validate destination before starting
            unsafe_logs = logs.is_symlink()
            unsafe_session = session.is_symlink()
            writable_logs = os.access(logs, os.W_OK)
            if unsafe_logs or unsafe_session or not writable_logs:
                raise ValueError(
                    "Destination unavailable or unsafe"
                )
            # Configure log files
            progress, audit, suffix = log_paths(
                logs,
                "Export"
            )
            report = logs / f'ExportReport_{suffix}.csv'
            # Configure logging callbacks
            log = partial(
                write_log,
                progress=progress,
                audit=audit,
                pattern=AUDIT_PATTERN
            )
            final_log = partial(
                write_log,
                progress=progress,
                audit=audit
            )
            # Initialise export session
            now = timestamp()
            started = monotonic()
            data["started_at"] = now
            data["last_run"] = now
            data["status"] = "RUNNING"
            data["destination"] = str(destination) + "/"
            write_session(session, data)
            # Initialise export results
            status = "FAILED"
            code = 1
            summary = ""
            try:
                # Display export configuration
                message = (
                    "APPLE PHOTOS EXPORT\n"
                    f'Started: {now}\n'
                    f'Operation: {data["operation"]}\n'
                    f'Previous run: {data["previous_run"]}\n'
                    f'Destination: {destination}\n'
                    f'Organisation: {data["organisation"]}\n'
                    f'Versions: {data["versions"]}\n'
                    f'Media Type: {data["media"]}\n'
                    f'iCloud Downloads: {data["download_missing"]}\n'
                    f'Incremental Export: {data["incremental_export"]}\n'
                    f'Export report: {report}'
                )
                final_log(message)
                # ----- CHECK AND INSTALL OSXPHOTOS -----
                log("Checking OSXPhotos installation...")
                code = 0
                installed = os.access(osxphotos, os.X_OK)
                if not installed:
                    log("Installing OSXPhotos...")
                    environment = os.environ.copy()
                    environment["UV_TOOL_BIN_DIR"] = str(binary)
                    command = [
                        str(uv),
                        "tool",
                        "install",
                        "--python",
                        PYTHON_VERSION,
                        "osxphotos"
                    ]
                    code = run_command(
                        command,
                        log,
                        environment
                    )
                if code == 0:
                    command = [str(osxphotos), "--version"]
                    code = run_command(command, log)
                # ----- EXECUTE EXPORT -----
                if code == 0:
                    code = run_export(destination, arguments, report, log, osxphotos,
                                      CAFFEINATE, EXPORT_ARGUMENTS)
                # Determine export completion status
                if code == 0:
                    status, summary = export_status(
                        progress, report, SUMMARY_PATTERN, ERROR_PATTERN, SUCCESS_PATTERN
                    )
                elif code in INTERRUPTION_CODES:
                    status = "INTERRUPTED"
            except KeyboardInterrupt:
                status = "INTERRUPTED"
                code = 130
            except (OSError, ValueError, RuntimeError) as error:
                final_log(f'ERROR: {error}')
                code = 1
            finally:
                # Prepare final export summary
                extra = (
                    f'{summary}\n'
                    f'CSV report: {report}'
                )
                report_available = report.is_file()
                if report_available:
                    report_info = report.stat()
                    report_available = report_info.st_size > 0
                if not report_available:
                    extra += (
                        "\nCSV report unavailable or incomplete."
                    )
                # Finalise export session
                code = finish_session(
                    session,
                    data,
                    status,
                    code,
                    started,
                    final_log,
                    progress,
                    audit,
                    extra
                )
        finally:
            # Release application lock
            os.close(lock)
        return code
    except Cancelled:
        return 0
    except KeyboardInterrupt:
        return 130
    except (
        OSError,
        ValueError,
        RuntimeError,
        KeyError,
        TypeError
    ) as error:
        print(f'ERROR: {error}', file=sys.stderr)
        return 1


# Run the program
if __name__ == "__main__":
    sys.exit(main())
