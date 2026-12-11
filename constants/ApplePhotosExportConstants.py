
#!/usr/bin/env python3
"""
ApplePhotosExportConstants.py

Configuration validation, actions and pipeline definitions
for the Apple Photos Export utility.
"""

from time import monotonic
from typing import Any, Dict

from modules.display_utils import display_config_doc

from modules.path_utils import (
    destination_details,
    validate_log_directory,
)

from modules.session_utils import (
    session_path,
    start_session,
)

from modules.logging_utils import (
    prepare_logs,
    timestamp,
    finish_session,
)

from modules.process_utils import (
    acquire_lock,
    release_lock,
    require_commands,
)

from modules.dialog_utils import (
    select_folder,
)

from modules.photos_utils import (
    load_export_session,
    validate_session,
    select_settings,
    confirm_export,
    build_export_arguments,
    dependency_paths,
    ensure_osxphotos,
    verify_osxphotos,
    export_report,
    export_session_data,
    describe_export,
    run_export,
    export_status,
    export_completion_details,
)


# ---------------------------------------------------------------------
# CONFIG PATHS
# ---------------------------------------------------------------------

CONFIG_PATH = "config/ApplePhotosExportConfig.json"
TOOL_TYPE   = "Apple Photos Export"
CONFIG_DOC  = "doc/ApplePhotosExportDoc.json"


# ---------------------------------------------------------------------
# VALIDATION CONFIG
# ---------------------------------------------------------------------

VALIDATION_CONFIG = {
    "required_job_fields": {
        "python_version": str,
        "bin_directory": str,
        "log_folder_name": str,
        "session_file_name": str,
        "lock_file_name": str,
        "log_prefix": str,
        "report_prefix": str,
        "destination_prompt": str,
        "download_missing": bool,
        "incremental_export": bool,
        "cloud_arguments": list,
        "update_arguments": list,
        "export_arguments": list,
        "organisation_options": dict,
        "version_options": dict,
        "media_options": dict,
        "settings_options": list,
        "audit_pattern": str,
        "summary_pattern": str,
        "error_pattern": str,
        "success_pattern": str,
    },
}


# ---------------------------------------------------------------------
# SECONDARY VALIDATION
# ---------------------------------------------------------------------

SECONDARY_VALIDATION = {}


# ---------------------------------------------------------------------
# USER REQUIREMENTS
# ---------------------------------------------------------------------

REQUIRED_USER = ""


# ---------------------------------------------------------------------
# PLAN CONFIG
# ---------------------------------------------------------------------

PLAN_COLUMN_ORDER = [
    "paths",
    "settings",
    "arguments",
]

OPTIONAL_PLAN_COLUMNS = {}


# ---------------------------------------------------------------------
# DEPENDENCIES
# ---------------------------------------------------------------------

DEPENDENCIES = []

CAFFEINATE = "/usr/bin/caffeinate"
OSASCRIPT  = "/usr/bin/osascript"

REQUIRED_COMMANDS = (
    CAFFEINATE,
    OSASCRIPT,
)


# ---------------------------------------------------------------------
# APPLICATION CONSTANTS
# ---------------------------------------------------------------------

APPLICATION_NAME = "ApplePhotosExport"
COMPLETION_LABEL = "APPLE_PHOTOS_EXPORT_COMPLETE"


# ---------------------------------------------------------------------
# ACTIONS
# ---------------------------------------------------------------------

ACTIONS: Dict[str, Dict[str, Any]] = {
    "_meta": {
        "title": "Apple Photos Export",
    },

    "Export Photos": {
        "verb": "export_photos",
        "prompt": "Export Apple Photos? [y/n]: ",
        "execute_state": "EXPORT",
        "post_state": "MENU_SELECTION",
        "skip_group_select": True,
        "skip_prepare_plan": False,
        "skip_confirm": True,
    },

    "Show config help": {
        "verb": "help",
        "prompt": "Show config help now? [y/n]: ",
        "execute_state": "SHOW_CONFIG_DOC",
        "post_state": "MENU_SELECTION",
        "skip_group_select": True,
        "skip_prepare_plan": True,
        "skip_confirm": True,
        "preview_safe": True,
    },

    "Cancel": {
        "verb": "cancel",
        "prompt": "",
        "execute_state": "FINALIZE",
        "post_state": "FINALIZE",
        "skip_prepare_plan": True,
    },
}


# ---------------------------------------------------------------------
# PIPELINE - SELECT DESTINATION
# ---------------------------------------------------------------------

SELECT_DESTINATION_PRE = [
    {
        "phase": "pre",
        "fn": require_commands,
        "args": [
            REQUIRED_COMMANDS,
        ],
        "result": "dependencies_valid",
    },
    {
        "phase": "pre",
        "fn": acquire_lock,
        "args": [
            APPLICATION_NAME,
            "meta.lock_file_name",
        ],
        "result": "lock",
    },
    {
        "phase": "pre",
        "fn": select_folder,
        "args": [
            "meta.destination_prompt",
        ],
        "result": "selected",
    },
    {
        "phase": "pre",
        "fn": destination_details,
        "args": [
            "ctx.selected",
            "meta.log_folder_name",
        ],
        "result": "paths",
    },
    {
        "phase": "pre",
        "fn": session_path,
        "args": [
            "ctx.paths.logs",
            "meta.session_file_name",
        ],
        "result": "session",
    },
    {
        "phase": "pre",
        "fn": validate_log_directory,
        "args": [
            "ctx.paths.logs",
            "ctx.session",
        ],
        "result": "logs_valid",
    },
]


# ---------------------------------------------------------------------
# PIPELINE - SELECT SETTINGS
# ---------------------------------------------------------------------

SELECT_SETTINGS_PRE = [
    {
        "phase": "pre",
        "fn": load_export_session,
        "args": [
            "ctx.session",
        ],
        "result": "saved_session",
    },
    {
        "phase": "pre",
        "fn": validate_session,
        "args": [
            "ctx.saved_session",
            "meta.organisation_options",
            "meta.version_options",
            "meta.media_options",
        ],
        "result": "previous",
    },
    {
        "phase": "pre",
        "fn": select_settings,
        "args": [
            "ctx.paths.destination",
            "ctx.previous.saved",
            "ctx.previous.invalid",
            APPLICATION_NAME,
            "meta.organisation_options",
            "meta.version_options",
            "meta.media_options",
            "meta.settings_options",
            "meta.download_missing",
            "meta.incremental_export",
        ],
        "result": "settings",
    },
    {
        "phase": "pre",
        "fn": build_export_arguments,
        "args": [
            "ctx.settings",
            "meta.organisation_options",
            "meta.version_options",
            "meta.media_options",
            "meta.cloud_arguments",
            "meta.update_arguments",
        ],
        "result": "arguments",
    },
    {
        "phase": "pre",
        "fn": confirm_export,
        "args": [
            APPLICATION_NAME,
            "ctx.paths.destination",
            "ctx.settings",
            "ctx.previous.saved",
        ],
        "result": "confirmation",
    },
]


# ---------------------------------------------------------------------
# PIPELINE - PREPARE EXPORT
# ---------------------------------------------------------------------

PREPARE_EXPORT_PRE = [
    {
        "phase": "pre",
        "fn": prepare_logs,
        "args": [
            "ctx.paths.logs",
            "meta.log_prefix",
            "meta.audit_pattern",
        ],
        "result": "logs",
    },
    {
        "phase": "pre",
        "fn": export_report,
        "args": [
            "ctx.paths.logs",
            "ctx.logs.suffix",
            "meta.report_prefix",
        ],
        "result": "report",
    },
    {
        "phase": "pre",
        "fn": dependency_paths,
        "args": [
            "meta.bin_directory",
        ],
        "result": "tools",
    },
    {
        "phase": "pre",
        "fn": export_session_data,
        "args": [
            "ctx.settings",
            "ctx.paths.destination",
        ],
        "result": "session_data",
    },
]


# ---------------------------------------------------------------------
# PIPELINE - EXECUTE EXPORT
# ---------------------------------------------------------------------

EXPORT_EXEC = [
    {
        "phase": "exec",
        "fn": timestamp,
        "args": [],
        "result": "now",
    },
    {
        "phase": "exec",
        "fn": monotonic,
        "args": [],
        "result": "started",
    },
    {
        "phase": "exec",
        "fn": start_session,
        "args": [
            "ctx.session",
            "ctx.session_data",
            "ctx.now",
        ],
        "result": "running_session",
    },
    {
        "phase": "exec",
        "fn": describe_export,
        "args": [
            "ctx.running_session",
            "ctx.paths.destination",
            "ctx.report",
            "ctx.logs.final_log",
        ],
        "result": "description",
    },
    {
        "phase": "exec",
        "fn": ensure_osxphotos,
        "args": [
            "ctx.tools.binary",
            "ctx.tools.osxphotos",
            "ctx.tools.uv",
            "meta.python_version",
            "ctx.logs.log",
        ],
        "result": "dependency_code",
        "exit_code": True,
    },
    {
        "phase": "exec",
        "fn": verify_osxphotos,
        "args": [
            "ctx.tools.osxphotos",
            "ctx.logs.log",
        ],
        "result": "verification_code",
        "exit_code": True,
    },
    {
        "phase": "exec",
        "fn": run_export,
        "args": [
            "ctx.paths.destination",
            "ctx.arguments",
            "ctx.report",
            "ctx.logs.log",
            "ctx.tools.osxphotos",
            CAFFEINATE,
            "meta.export_arguments",
        ],
        "result": "export_code",
        "exit_code": True,
    },
    {
        "phase": "exec",
        "fn": export_status,
        "args": [
            "ctx.logs.progress",
            "ctx.report",
            "meta.summary_pattern",
            "meta.error_pattern",
            "meta.success_pattern",
        ],
        "result": "export_result",
    },
]


# ---------------------------------------------------------------------
# PIPELINE - CLEANUP
# ---------------------------------------------------------------------

EXPORT_CLEANUP = [
    {
        "phase": "cleanup",
        "fn": export_completion_details,
        "args": [
            "ctx.outcome",
            "ctx.report",
            "ctx.completion_summary",
        ],
        "when": "running_session",
        "result": "completion_details",
    },
    {
        "phase": "cleanup",
        "fn": finish_session,
        "args": [
            "ctx.session",
            "ctx.running_session",
            "ctx.outcome.status",
            "ctx.outcome.code",
            "ctx.started",
            "ctx.logs.final_log",
            "ctx.logs.progress",
            "ctx.logs.audit",
            "ctx.completion_details",
        ],
        "when": "running_session",
        "result": "final_code",
        "exit_code": True,
    },
    {
        "phase": "cleanup",
        "fn": release_lock,
        "args": [
            "ctx.lock",
        ],
        "when": "lock",
        "result": "lock_released",
    },
]


# ---------------------------------------------------------------------
# PIPELINE - CONFIGURATION HELP
# ---------------------------------------------------------------------

SHOW_CONFIG_DOC_EXEC = [
    {
        "phase": "exec",
        "fn": display_config_doc,
        "args": [
            CONFIG_DOC,
        ],
        "result": "display_config_doc_result",
    },
]


# ---------------------------------------------------------------------
# PIPELINE STATES
# ---------------------------------------------------------------------

PIPELINE_STATES: Dict[str, Dict[str, Any]] = {
    "EXPORT": {
        "pipeline": [
            *SELECT_DESTINATION_PRE,
            *SELECT_SETTINGS_PRE,
            *PREPARE_EXPORT_PRE,
            *EXPORT_EXEC,
            *EXPORT_CLEANUP,
        ],
        "label": COMPLETION_LABEL,
        "completion_key": "export_result",
    },

    "SHOW_CONFIG_DOC": {
        "pipeline": [
            *SHOW_CONFIG_DOC_EXEC,
        ],
        "label": "DONE",
    },
}
