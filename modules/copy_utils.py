
#!/usr/bin/env python3
"""
copy_utils.py

File and folder selection, session restoration, copy validation,
argument construction and rsync operations.
"""

import os

from pathlib import Path
from typing import Callable, Optional

from modules.dialog_utils import (
    Cancelled,
    select_paths,
    select_options,
    show_dialog,
    show_error,
)

from modules.path_utils import (
    validate_source,
    validate_copy_tree,
)

from modules.session_utils import read_session
from modules.process_utils import run_command


# ---------------------------------------------------------------------
# CONSTANTS
# ---------------------------------------------------------------------

NEW_COPY    = "New Copy"
RESUME_COPY = "Resume Copy"

ADD_FILES      = "Add Files"
ADD_FOLDERS    = "Add Folders"
VIEW_SOURCES   = "View Selected Sources"
REMOVE_SOURCES = "Remove Selected Sources"
CONTINUE       = "Continue"

CAFFEINATE_ARGUMENTS = [
    "-dims",
]


# ---------------------------------------------------------------------
# SOURCE SELECTION
# ---------------------------------------------------------------------

def select_sources(
    destination: Path,
    application_name: str,
    log_folder_name: str,
    options: list[str],
    minimum_count: int,
    maximum_count: int,
) -> list[Path]:
    """Select and validate source files and folders."""
    if minimum_count < 1 or maximum_count < minimum_count:
        raise ValueError("Invalid source count limits.")
    sources = []
    while True:
        count = len(sources)
        prompt = f"Select an operation ({count} sources selected):"
        choice = select_options(
            application_name,
            prompt,
            "single",
            1,
            options,
        )
        if choice in (ADD_FILES, ADD_FOLDERS):
            if count >= maximum_count:
                show_error(
                    application_name,
                    f"Maximum of {maximum_count} sources reached.",
                )
                continue
            kind = "files" if choice == ADD_FILES else "folders"
            try:
                selected = select_paths(
                    kind,
                    f"Select source {kind}:",
                )
            except Cancelled:
                continue
            for value in selected:
                if len(sources) >= maximum_count:
                    show_error(
                        application_name,
                        f"Maximum of {maximum_count} sources reached.",
                    )
                    break
                try:
                    source = validate_source(
                        value,
                        destination,
                        sources,
                        log_folder_name,
                    )
                    sources.append(source)
                except (OSError, ValueError) as error:
                    show_error(
                        application_name,
                        f"{value}: {error}",
                    )
        elif choice == CONTINUE:
            if minimum_count <= len(sources) <= maximum_count:
                return sources
            show_error(
                application_name,
                f"Select at least {minimum_count} source(s).",
            )
        elif not sources:
            show_error(
                application_name,
                "No sources selected.",
            )
        elif choice == VIEW_SOURCES:
            values = [str(source) for source in sources]
            summary = "\n".join(values)
            show_dialog(
                application_name,
                summary,
                "OK",
                ["OK"],
            )
        elif choice == REMOVE_SOURCES:
            try:
                options_to_remove = [
                    str(source) for source in sources
                ]
                selected = select_options(
                    application_name,
                    "Select a source to remove:",
                    "single",
                    1,
                    options_to_remove,
                )
                selected_source = Path(selected)
                sources.remove(selected_source)
            except Cancelled:
                continue
        else:
            raise ValueError(f"Unknown source operation: {choice}")


# ---------------------------------------------------------------------
# SESSION LOADING
# ---------------------------------------------------------------------

def load_copy_session(session: Path) -> dict:
    """Read a previous copy session if one exists."""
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
# SESSION RESTORATION
# ---------------------------------------------------------------------

def restore_sources(
    data: dict,
    destination: Path,
    copy_options: dict,
    log_folder_name: str,
    minimum_count: int,
    maximum_count: int,
) -> list[Path]:
    """Restore and validate saved source paths."""
    destination_value = str(destination)
    if data.get("destination") != destination_value:
        raise ValueError("Saved destination does not match.")
    if data.get("copy_mode") not in copy_options:
        raise ValueError("Invalid saved copy mode.")
    values = data.get("sources")
    if values is None:
        count = int(data["source_count"])
        if not minimum_count <= count <= maximum_count:
            raise ValueError("Invalid saved source count.")
        values = [
            data[f"source_{index}"]
            for index in range(count)
        ]
    if not isinstance(values, list):
        raise ValueError("Invalid saved sources.")
    count = len(values)
    if not minimum_count <= count <= maximum_count:
        raise ValueError("Invalid saved source count.")
    sources = []
    for value in values:
        if not isinstance(value, str):
            raise ValueError("Invalid saved source path.")
        source = validate_source(
            value,
            destination,
            sources,
            log_folder_name,
        )
        sources.append(source)
    return sources


def validate_copy_session(
    data: dict,
    destination: Path,
    copy_options: dict,
    log_folder_name: str,
    minimum_count: int,
    maximum_count: int,
) -> dict:
    """Validate a previous copy session and restore its sources."""
    saved = data["saved"]
    invalid = {
        "saved": None,
        "invalid": True,
    }
    if minimum_count < 1 or maximum_count < minimum_count:
        raise ValueError("Invalid source count limits.")
    if data["invalid"]:
        return invalid
    if saved is None:
        return data
    try:
        sources = restore_sources(
            saved,
            destination,
            copy_options,
            log_folder_name,
            minimum_count,
            maximum_count,
        )
    except (OSError, ValueError, TypeError, KeyError):
        return invalid
    return {
        "saved": {
            "sources": sources,
            "mode": saved["copy_mode"],
        },
        "invalid": False,
    }


# ---------------------------------------------------------------------
# COPY SETTINGS
# ---------------------------------------------------------------------

def select_copy_settings(
    destination: Path,
    saved: Optional[dict],
    invalid_session: bool,
    application_name: str,
    copy_options: dict,
    source_options: list[str],
    log_folder_name: str,
    minimum_count: int,
    maximum_count: int,
) -> dict:
    """Select new copy settings or resume a validated session."""
    choice = NEW_COPY
    if invalid_session:
        message = (
            "The previous copy session could not be read "
            "or contains unavailable or invalid sources.\n\n"
            "Start a new copy configuration?"
        )
        show_dialog(
            application_name,
            message,
            NEW_COPY,
            ["Cancel", NEW_COPY],
        )
    if saved is not None:
        message = (
            "A previous copy session exists.\n\n"
            f'Copy mode: {saved["mode"]}\n'
            f'Sources: {len(saved["sources"])}\n\n'
            f"Destination:\n{destination}\n\n"
            "Resume the saved sources and copy mode?"
        )
        choice = show_dialog(
            application_name,
            message,
            RESUME_COPY,
            ["Cancel", NEW_COPY, RESUME_COPY],
        )
    if choice == RESUME_COPY:
        return saved
    sources = select_sources(
        destination,
        application_name,
        log_folder_name,
        source_options,
        minimum_count,
        maximum_count,
    )
    options = list(copy_options)
    mode = select_options(
        application_name,
        "Select copy mode:",
        "single",
        1,
        options,
    )
    return {
        "sources": sources,
        "mode": mode,
    }


# ---------------------------------------------------------------------
# COPY CONFIRMATION
# ---------------------------------------------------------------------

def confirm_copy(
    application_name: str,
    destination: Path,
    sources: list[Path],
    mode: str,
) -> str:
    """Display selected sources and request confirmation."""
    values = [str(source) for source in sources]
    summary = "\n".join(values)
    message = (
        f"Copy mode: {mode}\n\n"
        f"Destination:\n{destination}\n\n"
        f"Sources:\n{summary}"
    )
    result = show_dialog(
        application_name,
        message,
        "Start Copy",
        ["Cancel", "Start Copy"],
    )
    return result


# ---------------------------------------------------------------------
# COPY ARGUMENTS
# ---------------------------------------------------------------------

def build_copy_arguments(
    mode: str,
    copy_options: dict,
    default_arguments: list[str],
) -> list[str]:
    """Build rsync arguments for the selected copy mode."""
    if mode not in copy_options:
        raise ValueError("Invalid copy mode.")
    arguments = default_arguments.copy()
    mode_arguments = copy_options[mode]
    arguments.extend(mode_arguments)
    return arguments


# ---------------------------------------------------------------------
# SOURCE VALIDATION
# ---------------------------------------------------------------------

def check_sources(
    sources: list[Path],
    destination: Path,
    log_folder_name: str,
) -> list[Path]:
    """Validate source trees and destination conflicts."""
    if not sources:
        raise ValueError("No sources selected.")
    checked = []
    for source in sources:
        valid = validate_source(
            source,
            destination,
            checked,
            log_folder_name,
        )
        target = destination / valid.name
        validate_copy_tree(valid, target)
        checked.append(valid)
    return checked


# ---------------------------------------------------------------------
# COPY SESSION DATA
# ---------------------------------------------------------------------

def copy_session_data(
    destination: Path,
    sources: list[Path],
    mode: str,
) -> dict:
    """Build a copy session with current and legacy source fields."""
    values = [str(source) for source in sources]
    count = len(values)
    data = {
        "destination": str(destination),
        "copy_mode": mode,
        "sources": values,
        "source_count": str(count),
    }
    for index, value in enumerate(values):
        data[f"source_{index}"] = value
    return data


# ---------------------------------------------------------------------
# COPY DESCRIPTION
# ---------------------------------------------------------------------

def describe_copy(
    data: dict,
    log: Callable[[str], None],
) -> None:
    """Log the confirmed copy settings."""
    message = (
        "FILE AND FOLDER COPY\n"
        f'Started: {data["started_at"]}\n'
        f'Destination: {data["destination"]}\n'
        f'Copy mode: {data["copy_mode"]}\n'
        "Press Control+C to stop the copy."
    )
    log(message)


# ---------------------------------------------------------------------
# COPY EXECUTION
# ---------------------------------------------------------------------

def run_copy(
    sources: list[Path],
    destination: Path,
    arguments: list[str],
    log: Callable[[str], None],
    log_folder_name: str,
    caffeinate: str,
    rsync: str,
) -> int:
    """Copy each source and return the first nonzero exit status."""
    for source in sources:
        log(f"Copying: {source}")
        if not destination.is_dir():
            raise OSError("Destination unavailable.")
        if not os.access(destination, os.W_OK | os.X_OK):
            raise OSError("Destination is not writable.")
        valid = validate_source(
            source,
            destination,
            [],
            log_folder_name,
        )
        target = destination / valid.name
        validate_copy_tree(valid, target)
        source_value = str(valid)
        destination_value = str(destination) + "/"
        command = [caffeinate]
        command.extend(CAFFEINATE_ARGUMENTS)
        command.append(rsync)
        command.extend(arguments)
        command.extend([
            "--",
            source_value,
            destination_value,
        ])
        code = run_command(command, log)
        if code != 0:
            log(f"ERROR: rsync exited with status {code}")
            return code
        log(f"Completed source: {source}")
    return 0


# ---------------------------------------------------------------------
# COPY FINALISATION
# ---------------------------------------------------------------------

def copy_completion_details(outcome: dict) -> str:
    """Return copy-specific information for session finalisation."""
    error = outcome.get("error")
    if error:
        return f"ERROR: {error}"
    return ""
