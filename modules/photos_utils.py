
#!/usr/bin/env python3
"""
photos_utils.py

Apple Photos session validation, settings selection, dependency
management, argument construction and export operations.
"""

import os
import re

from pathlib import Path
from typing import Callable, Optional

from modules.dialog_utils import select_options, show_dialog
from modules.process_utils import run_command
from modules.session_utils import read_session


# ---------------------------------------------------------------------
# CONSTANTS
# ---------------------------------------------------------------------

ENABLED            = "Enabled"
DISABLED           = "Disabled"
RUNNING            = "RUNNING"
COMPLETED          = "COMPLETED"
COMPLETED_ERRORS   = "COMPLETED WITH ERRORS"
CHECK_REPORT       = "FINISHED - CHECK REPORT"
NEW_EXPORT         = "New Export"
RESUME_EXPORT      = "Resume Export"
UV_EXECUTABLE      = "uv"
OSXPHOTOS_PACKAGE  = "osxphotos"
OSXPHOTOS_COMMAND  = "export"
UV_ENVIRONMENT_KEY = "MACOSTOOLS_UV"
UV_BIN_KEY         = "UV_TOOL_BIN_DIR"
REPORT_EXTENSION   = ".csv"
REPORT_ENCODING    = "utf-8"

VALID_SETTING_VALUES = (
    ENABLED,
    DISABLED,
)

REQUIRED_SESSION_FIELDS = (
    "status",
    "started_at",
    "last_run",
)

CAFFEINATE_ARGUMENTS = [
    "-dims",
]

INSTALL_ARGUMENTS = [
    "tool",
    "install",
    "--python",
]

EXPORT_ENVIRONMENT = {
    "PYTHONUNBUFFERED": "1",
    "NO_COLOR": "1",
}


# ---------------------------------------------------------------------
# SESSION LOADING
# ---------------------------------------------------------------------

def load_export_session(session: Path) -> dict:
    """Read a previous export session if one exists."""
    if not session.is_file():
        return {
            "saved": None,
            "invalid": False,
        }
    try:
        saved = read_session(session)
    except (OSError, ValueError, TypeError):
        return {
            "saved": None,
            "invalid": True,
        }
    return {
        "saved": saved,
        "invalid": False,
    }


# ---------------------------------------------------------------------
# SESSION VALIDATION
# ---------------------------------------------------------------------

def validate_session(
    data: dict,
    organisation_choices: dict,
    version_choices: dict,
    media_choices: dict,
) -> dict:
    """Validate the previous export session against configured options."""
    saved = data["saved"]
    invalid = {
        "saved": None,
        "invalid": True,
    }
    if data["invalid"]:
        return invalid
    if saved is None:
        return data
    if not isinstance(saved, dict):
        return invalid
    organisation = saved.get("organisation")
    versions = saved.get("versions")
    media = saved.get("media")
    cloud = saved.get("download_missing")
    update = saved.get("incremental_export")
    if not isinstance(organisation, str):
        return invalid
    if not isinstance(versions, str):
        return invalid
    if not isinstance(media, str):
        return invalid
    if organisation not in organisation_choices:
        return invalid
    if versions not in version_choices:
        return invalid
    if media not in media_choices:
        return invalid
    if cloud not in VALID_SETTING_VALUES:
        return invalid
    if update not in VALID_SETTING_VALUES:
        return invalid
    for key in REQUIRED_SESSION_FIELDS:
        value = saved.get(key)
        if not isinstance(value, str):
            return invalid
        if not value:
            return invalid
    return {
        "saved": saved,
        "invalid": False,
    }


# ---------------------------------------------------------------------
# EXPORT SETTINGS
# ---------------------------------------------------------------------

def select_settings(
    destination: Path,
    saved: Optional[dict],
    invalid_session: bool,
    application_name: str,
    organisation_choices: dict,
    version_choices: dict,
    media_choices: dict,
    settings_options: list[str],
    download_missing: bool,
    incremental_export: bool,
) -> dict:
    """Resume previous settings or select a new export configuration."""
    if invalid_session:
        message = (
            "The previous export session could not be read or "
            "contains invalid settings.\n\n"
            "Start a new export configuration?"
        )
        show_dialog(
            application_name,
            message,
            NEW_EXPORT,
            ["Cancel", NEW_EXPORT],
        )
    if saved is not None:
        status = saved["status"]
        if status == RUNNING:
            status = (
                "INTERRUPTED "
                "(previous run did not record an end)"
            )
        message = (
            "Previous export detected\n\n"
            f'Last started: {saved["started_at"]}\n'
            f'Last updated: {saved["last_run"]}\n'
            f"Status: {status}\n\n"
            f'Organisation: {saved["organisation"]}\n'
            f'Versions: {saved["versions"]}\n'
            f'Media: {saved["media"]}\n'
            f'iCloud downloads: {saved["download_missing"]}\n'
            f'Incremental export: {saved["incremental_export"]}\n\n'
            f"Destination:\n{destination}"
        )
        if saved["incremental_export"] == DISABLED:
            message += (
                "\n\nResume enables incremental export "
                "to avoid re-exporting unchanged files."
            )
        choice = show_dialog(
            application_name,
            message,
            RESUME_EXPORT,
            ["Cancel", NEW_EXPORT, RESUME_EXPORT],
        )
        if choice == RESUME_EXPORT:
            data = saved.copy()
            data["operation"] = RESUME_EXPORT
            data["previous_run"] = saved["started_at"]
            data["incremental_export"] = ENABLED
            return data
    organisation_options = list(organisation_choices)
    organisation = select_options(
        application_name,
        "Select export organisation:",
        "single",
        1,
        organisation_options,
    )
    version_options = list(version_choices)
    versions = select_options(
        application_name,
        "Select photograph and video versions:",
        "single",
        1,
        version_options,
    )
    media_options = list(media_choices)
    media = select_options(
        application_name,
        "Select media type:",
        "single",
        1,
        media_options,
    )
    if len(settings_options) != 2:
        raise ValueError("Exactly two additional export settings are required.")
    if settings_options[0] == settings_options[1]:
        raise ValueError("Export settings must have distinct names.")
    default_options = []
    other_options = []
    if download_missing:
        default_options.append(settings_options[0])
    else:
        other_options.append(settings_options[0])
    if incremental_export:
        default_options.append(settings_options[1])
    else:
        other_options.append(settings_options[1])
    ordered_options = default_options + other_options
    default_count = len(default_options)
    settings = select_options(
        application_name,
        "Select additional export settings. "
        "Hold Command to select multiple options:",
        "multiple",
        default_count,
        ordered_options,
    )
    cloud = DISABLED
    update = DISABLED
    if settings_options[0] in settings:
        cloud = ENABLED
    if settings_options[1] in settings:
        update = ENABLED
    data = {
        "organisation": organisation,
        "versions": versions,
        "media": media,
        "download_missing": cloud,
        "incremental_export": update,
        "operation": NEW_EXPORT,
        "previous_run": "None",
    }
    return data


# ---------------------------------------------------------------------
# EXPORT CONFIRMATION
# ---------------------------------------------------------------------

def confirm_export(
    application_name: str,
    destination: Path,
    data: dict,
    saved: Optional[dict],
) -> bool:
    """Display the selected export configuration for confirmation."""
    message = (
        f'Operation: {data["operation"]}\n'
        f'Export Organisation: {data["organisation"]}\n'
        f'Export Versions: {data["versions"]}\n'
        f'Media Type: {data["media"]}\n'
        f'iCloud Downloads: {data["download_missing"]}\n'
        f'Incremental Export: {data["incremental_export"]}\n\n'
        f"Destination:\n{destination}"
    )
    if saved is not None:
        if data["organisation"] != saved["organisation"]:
            message += (
                "\n\nWARNING: The previous export used a "
                "different folder organisation. Existing "
                "exported files will remain in the destination."
            )
    show_dialog(
        application_name,
        message,
        "Start Export",
        ["Cancel", "Start Export"],
    )
    return True


# ---------------------------------------------------------------------
# EXPORT ARGUMENTS
# ---------------------------------------------------------------------

def build_export_arguments(
    data: dict,
    organisation_choices: dict,
    version_choices: dict,
    media_choices: dict,
    cloud_arguments: list[str],
    update_arguments: list[str],
) -> list[str]:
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
    if cloud == ENABLED:
        arguments.extend(cloud_arguments)
    if update == ENABLED:
        arguments.extend(update_arguments)
    return arguments


# ---------------------------------------------------------------------
# DEPENDENCY PATHS
# ---------------------------------------------------------------------

def dependency_paths(bin_directory: str) -> dict:
    """Resolve the current user's managed tool paths."""
    home = Path.home()
    binary = home / bin_directory
    default_uv = binary / UV_EXECUTABLE
    default_path = str(default_uv)
    uv_path = os.environ.get(
        UV_ENVIRONMENT_KEY,
        default_path,
    )
    uv = Path(uv_path)
    osxphotos = binary / OSXPHOTOS_PACKAGE
    return {
        "binary": binary,
        "osxphotos": osxphotos,
        "uv": uv,
    }


# ---------------------------------------------------------------------
# DEPENDENCY INSTALLATION
# ---------------------------------------------------------------------

def ensure_osxphotos(
    binary: Path,
    osxphotos: Path,
    uv: Path,
    python_version: str,
    log: Callable[[str], None],
) -> int:
    """Install OSXPhotos if its executable is unavailable."""
    log("Checking OSXPhotos installation...")
    installed = os.access(osxphotos, os.X_OK)
    if installed:
        return 0
    log("Installing OSXPhotos...")
    environment = os.environ.copy()
    environment[UV_BIN_KEY] = str(binary)
    command = [str(uv)]
    command.extend(INSTALL_ARGUMENTS)
    command.append(python_version)
    command.append(OSXPHOTOS_PACKAGE)
    code = run_command(
        command,
        log,
        environment,
    )
    return code


def verify_osxphotos(
    osxphotos: Path,
    log: Callable[[str], None],
) -> int:
    """Verify the installed OSXPhotos executable."""
    available = os.access(osxphotos, os.X_OK)
    if not available:
        raise RuntimeError("OSXPhotos executable is unavailable.")
    command = [
        str(osxphotos),
        "--version",
    ]
    code = run_command(command, log)
    return code


# ---------------------------------------------------------------------
# EXPORT REPORT
# ---------------------------------------------------------------------

def export_report(
    logs: Path,
    suffix: str,
    report_prefix: str,
) -> Path:
    """Return the CSV report path for the current export."""
    if not report_prefix:
        raise ValueError("Report prefix cannot be empty.")
    if any(character in report_prefix for character in ("/", "\n", "\r", "\0")):
        raise ValueError("Invalid report prefix.")
    filename = f"{report_prefix}_{suffix}{REPORT_EXTENSION}"
    report = logs / filename
    if report.exists() or report.is_symlink():
        raise ValueError("Export report path already exists.")
    return report


# ---------------------------------------------------------------------
# EXPORT SESSION DATA
# ---------------------------------------------------------------------

def export_session_data(
    data: dict,
    destination: Path,
) -> dict:
    """Prepare export settings for persistent storage."""
    result = data.copy()
    result["destination"] = str(destination) + "/"
    return result


# ---------------------------------------------------------------------
# EXPORT DESCRIPTION
# ---------------------------------------------------------------------

def describe_export(
    data: dict,
    destination: Path,
    report: Path,
    log: Callable[[str], None],
) -> None:
    """Log the confirmed export configuration."""
    message = (
        "APPLE PHOTOS EXPORT\n"
        f'Started: {data["started_at"]}\n'
        f'Operation: {data["operation"]}\n'
        f'Previous run: {data["previous_run"]}\n'
        f"Destination: {destination}\n"
        f'Organisation: {data["organisation"]}\n'
        f'Versions: {data["versions"]}\n'
        f'Media Type: {data["media"]}\n'
        f'iCloud Downloads: {data["download_missing"]}\n'
        f'Incremental Export: {data["incremental_export"]}\n'
        f"Export report: {report}"
    )
    log(message)


# ---------------------------------------------------------------------
# EXPORT EXECUTION
# ---------------------------------------------------------------------

def run_export(
    destination: Path,
    arguments: list[str],
    report: Path,
    log: Callable[[str], None],
    osxphotos: Path,
    caffeinate: str,
    export_arguments: list[str],
) -> int:
    """Execute the configured export and return its exit status."""
    log(
        "STARTING PHOTO EXPORT\n"
        "Press Control+C to stop the export."
    )
    environment = os.environ.copy()
    environment.update(EXPORT_ENVIRONMENT)
    command = [caffeinate]
    command.extend(CAFFEINATE_ARGUMENTS)
    command.extend([
        str(osxphotos),
        OSXPHOTOS_COMMAND,
        str(destination),
    ])
    command.extend(arguments)
    command.extend(export_arguments)
    command.append(str(report))
    code = run_command(
        command,
        log,
        environment,
    )
    return code


# ---------------------------------------------------------------------
# EXPORT STATUS
# ---------------------------------------------------------------------

def export_status(
    progress: Path,
    report: Path,
    summary_pattern: str,
    error_pattern: str,
    success_pattern: str,
) -> tuple[str, str]:
    """Determine completion status from the progress log and CSV report."""
    summary = ""
    with progress.open(encoding=REPORT_ENCODING) as stream:
        for line in stream:
            match = re.search(summary_pattern, line)
            if match:
                summary = line.strip()
    errors = re.search(error_pattern, summary)
    if errors:
        return COMPLETED_ERRORS, summary
    success = re.search(success_pattern, summary)
    report_exists = report.is_file()
    if success and report_exists:
        report_info = report.stat()
        if report_info.st_size > 0:
            return COMPLETED, summary
    return CHECK_REPORT, summary


# ---------------------------------------------------------------------
# EXPORT FINALISATION
# ---------------------------------------------------------------------

def export_completion_details(
    outcome: dict,
    report: Path,
    summary: str,
) -> str:
    """Return export-specific information for session finalisation."""
    extra = f"{summary}\nCSV report: {report}"
    available = False
    try:
        if report.is_file():
            info = report.stat()
            available = info.st_size > 0
    except OSError:
        pass
    if not available:
        extra += "\nCSV report unavailable or incomplete."
    error = outcome.get("error")
    if error:
        extra += f"\nERROR: {error}"
    return extra
