
#!/usr/bin/env python3
"""
FileFolderCopyConstants.py

Configuration validation, actions and pipeline definitions
for the File and Folder Copy utility.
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
    select_single_destination,
)

from modules.copy_utils import (
    load_copy_session,
    validate_copy_session,
    select_copy_settings,
    build_copy_arguments,
    check_sources,
    confirm_copy,
    copy_session_data,
    describe_copy,
    run_copy,
    copy_completion_details,
)


# ---------------------------------------------------------------------
# CONFIG PATHS
# ---------------------------------------------------------------------

CONFIG_PATH = "config/FileFolderCopyConfig.json"
TOOL_TYPE   = "File and Folder Copy"
CONFIG_DOC  = "doc/FileFolderCopyDoc.json"


# ---------------------------------------------------------------------
# VALIDATION CONFIG
# ---------------------------------------------------------------------

VALIDATION_CONFIG = {
    "required_job_fields": {
        "log_folder_name": str,
        "session_file_name": str,
        "lock_file_name": str,
        "log_prefix": str,
        "destination_prompt": str,
        "minimum_source_count": int,
        "maximum_source_count": int,
        "default_copy_arguments": list,
        "copy_options": dict,
        "source_options": list,
        "audit_pattern": str,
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

RSYNC      = "/usr/bin/rsync"
CAFFEINATE = "/usr/bin/caffeinate"
OSASCRIPT  = "/usr/bin/osascript"

REQUIRED_COMMANDS = (
    RSYNC,
    CAFFEINATE,
    OSASCRIPT,
)


# ---------------------------------------------------------------------
# APPLICATION CONSTANTS
# ---------------------------------------------------------------------

APPLICATION_NAME = "FileFolderCopy"
COMPLETION_LABEL = "FILE_FOLDER_COPY_COMPLETE"


# ---------------------------------------------------------------------
# ACTIONS
# ---------------------------------------------------------------------

ACTIONS: Dict[str, Dict[str, Any]] = {
    "_meta": {
        "title": "File and Folder Copy",
    },

    "Copy Files and Folders": {
        "verb": "copy_files_and_folders",
        "prompt": "Copy selected files and folders? [y/n]: ",
        "execute_state": "COPY",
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
        "fn": select_single_destination,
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
# PIPELINE - SELECT SOURCES
# ---------------------------------------------------------------------

SELECT_SOURCES_PRE = [
    {
        "phase": "pre",
        "fn": load_copy_session,
        "args": [
            "ctx.session",
        ],
        "result": "saved_session",
    },
    {
        "phase": "pre",
        "fn": validate_copy_session,
        "args": [
            "ctx.saved_session",
            "ctx.paths.destination",
            "meta.copy_options",
            "meta.log_folder_name",
            "meta.minimum_source_count",
            "meta.maximum_source_count",
        ],
        "result": "previous",
    },
    {
        "phase": "pre",
        "fn": select_copy_settings,
        "args": [
            "ctx.paths.destination",
            "ctx.previous.saved",
            "ctx.previous.invalid",
            APPLICATION_NAME,
            "meta.copy_options",
            "meta.source_options",
            "meta.log_folder_name",
            "meta.minimum_source_count",
            "meta.maximum_source_count",
        ],
        "result": "settings",
    },
    {
        "phase": "pre",
        "fn": build_copy_arguments,
        "args": [
            "ctx.settings.mode",
            "meta.copy_options",
            "meta.default_copy_arguments",
        ],
        "result": "arguments",
    },
    {
        "phase": "pre",
        "fn": check_sources,
        "args": [
            "ctx.settings.sources",
            "ctx.paths.destination",
            "meta.log_folder_name",
        ],
        "result": "sources_valid",
    },
    {
        "phase": "pre",
        "fn": confirm_copy,
        "args": [
            APPLICATION_NAME,
            "ctx.paths.destination",
            "ctx.sources_valid",
            "ctx.settings.mode",
        ],
        "result": "confirmation",
    },
]


# ---------------------------------------------------------------------
# PIPELINE - PREPARE COPY
# ---------------------------------------------------------------------

PREPARE_COPY_PRE = [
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
        "fn": copy_session_data,
        "args": [
            "ctx.paths.destination",
            "ctx.sources_valid",
            "ctx.settings.mode",
        ],
        "result": "session_data",
    },
]


# ---------------------------------------------------------------------
# PIPELINE - EXECUTE COPY
# ---------------------------------------------------------------------

COPY_EXEC = [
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
        "fn": describe_copy,
        "args": [
            "ctx.running_session",
            "ctx.logs.final_log",
        ],
        "result": "description",
    },
    {
        "phase": "exec",
        "fn": run_copy,
        "args": [
            "ctx.sources_valid",
            "ctx.paths.destination",
            "ctx.arguments",
            "ctx.logs.log",
            "meta.log_folder_name",
            CAFFEINATE,
            RSYNC,
        ],
        "result": "copy_code",
        "exit_code": True,
    },
]


# ---------------------------------------------------------------------
# PIPELINE - CLEANUP
# ---------------------------------------------------------------------

COPY_CLEANUP = [
    {
        "phase": "cleanup",
        "fn": copy_completion_details,
        "args": [
            "ctx.outcome",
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
    "COPY": {
        "pipeline": [
            *SELECT_DESTINATION_PRE,
            *SELECT_SOURCES_PRE,
            *PREPARE_COPY_PRE,
            *COPY_EXEC,
            *COPY_CLEANUP,
        ],
        "label": COMPLETION_LABEL,
    },

    "SHOW_CONFIG_DOC": {
        "pipeline": [
            *SHOW_CONFIG_DOC_EXEC,
        ],
        "label": "DONE",
    },
}
