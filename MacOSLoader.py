
#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
MacOSLoader.py

Generic state machine for executing constants-driven macOS utilities.

Application constants define configuration validation, dependencies,
actions and pipelines. Operational functions return values which
are stored in the runtime context and passed to subsequent steps.
"""

from __future__ import annotations

import argparse
import contextlib
import os
import sys

from enum import Enum, auto
from io import StringIO
from typing import Any, Callable, Dict, List, Optional

from modules.system_utils import check_account
from modules.json_utils import load_json, validate_required_fields
from modules.package_utils import check_package, ensure_dependencies_installed
from modules.process_utils import configure_signals
from modules.dialog_utils import Cancelled

from modules.display_utils import (
    select_from_list,
    confirm,
    print_dict_table,
    pick_constants_interactively,
    wrap_in_box,
    format_config_help,
)

from modules.state_machine_utils import (
    load_constants_from_module,
    run_pipeline_steps,
)


# ---------------------------------------------------------------------
# REQUIRED CONSTANTS
# ---------------------------------------------------------------------

REQUIRED_CONSTANTS = [
    "CONFIG_PATH",
    "VALIDATION_CONFIG",
    "SECONDARY_VALIDATION",
    "REQUIRED_USER",
    "ACTIONS",
    "DEPENDENCIES",
    "PLAN_COLUMN_ORDER",
    "OPTIONAL_PLAN_COLUMNS",
    "PIPELINE_STATES",
    "CONFIG_DOC",
    "TOOL_TYPE",
]


# ---------------------------------------------------------------------
# AVAILABLE CONSTANTS
# ---------------------------------------------------------------------

AVAILABLE_CONSTANTS = {
    "Apple Photos Export utility": ("constants.ApplePhotosExportConstants", None),
    "File and Folder Copy utility": ("constants.FileFolderCopyConstants", None),
}


# ---------------------------------------------------------------------
# APPLICATION CONSTANTS
# ---------------------------------------------------------------------

REQUIRED_PLATFORM  = "darwin"
FILE_CREATION_MASK = 0o077
INTERRUPTION_CODES = (129, 130, 143, -1, -2, -15)


# ---------------------------------------------------------------------
# PIPELINE STATES
# ---------------------------------------------------------------------

class State(Enum):
    INITIAL                  = auto()
    DEP_CHECK                = auto()
    DEP_INSTALL              = auto()
    CONFIG_LOADING           = auto()
    JSON_REQUIRED_KEYS_CHECK = auto()
    SECONDARY_VALIDATION     = auto()
    DISPLAY_VERIFICATION     = auto()
    BUILD_ACTIONS            = auto()
    MENU_SELECTION           = auto()
    GROUP_SELECTION          = auto()
    PIPELINE_PRE             = auto()
    PREPARE_PLAN             = auto()
    CONFIRM                  = auto()
    EXECUTE                  = auto()
    CLEANUP                  = auto()
    FINALIZE                 = auto()


# ---------------------------------------------------------------------
# PIPELINE EXECUTION
# ---------------------------------------------------------------------

class StateMachine:
    def __init__(
        self, constants, *,
        auto_yes: bool = False,
        cli_action: Optional[str] = None,
        plan_only: bool = False,
        config_path: Optional[str] = None,
        preview: bool = False,
        file_creation_mask: int,
        interruption_codes: tuple,
    ) -> None:
        """Initialize machine state and fields."""
        self.state                  = State.INITIAL
        self.finalize_msg           = None
        self.auto_yes               = auto_yes
        self.cli_action             = cli_action
        self.plan_only              = plan_only
        self.config_path            = config_path
        self.preview                = preview
        self.action_preview         = preview
        self.file_creation_mask     = file_creation_mask
        self.interruption_codes     = interruption_codes
        self.verification_outcomes  = {}
        self.verification_notes     = []
        self.verification_ok        = True
        self.cfg_groups             = {}
        self.current_action_key     = None
        self.actions                = {}
        self.c                      = constants
        self._pending_pipeline_spec = None
        self._deps_install_list     = []
        self.runtime_ctx            = {}
        self.selected_groups        = []
        self.post_cleanup_state     = State.MENU_SELECTION
        self.exit_code              = 0

    def setup(self, required_user: str) -> None:
        """Initialize process settings and verify the user account."""
        if self.preview:
            print("Preview mode: no native operations will run.")
            self.state = State.CONFIG_LOADING
            return
        os.umask(self.file_creation_mask)
        configure_signals()
        if required_user:
            account_valid = check_account(expected_user=required_user)
            if not account_valid:
                self.finalize_msg = "User account verification failed."
                self.exit_code = 1
                self.state = State.FINALIZE
                return
        self.state = State.DEP_CHECK

    def dep_check(self, deps: List[str]) -> None:
        """Check dependencies and collect missing ones."""
        self._deps_install_list = []
        out = []
        for dep in deps:
            installed = check_package(dep)
            if installed:
                out.append(f"[OK]    {dep} is installed.")
            else:
                out.append(f"[MISS]  {dep} is missing.")
                self._deps_install_list.append(dep)
        if out:
            print("\n  ==> Running Dependency Check")
            message = wrap_in_box(out, title="Dependency Check", indent=2, pad=1)
            print(message)
        self.state = State.DEP_INSTALL if self._deps_install_list else State.CONFIG_LOADING

    def dep_install(self) -> None:
        """Install missing dependencies and verify each installation."""
        if not self._deps_install_list:
            self.state = State.CONFIG_LOADING
            return
        dependencies = ", ".join(self._deps_install_list)
        out = [f"[INSTALL] Attempting batch install: {dependencies}"]
        installed = ensure_dependencies_installed(self._deps_install_list)
        if not installed:
            out.append("[WARN] Batch installer returned False; verifying individually.")
        for dep in self._deps_install_list:
            available = check_package(dep)
            if available:
                out.append(f"[DONE]   Installed: {dep}")
            else:
                out.append(f"[FAIL]   Still missing after install: {dep}")
                self.finalize_msg = f"{dep} still missing after install."
                self.exit_code = 1
                out.append(self.finalize_msg)
                print("\n  ==> Running Dependency Check")
                message = wrap_in_box(out, title="Dependency Install", indent=2, pad=1)
                print(message)
                self.state = State.FINALIZE
                return
        self._deps_install_list = []
        print("\n  ==> Running Dependency Check")
        message = wrap_in_box(out, title="Dependency Install", indent=2, pad=1)
        print(message)
        self.state = State.CONFIG_LOADING

    def load_config(self, config_path: str) -> None:
        """Load JSON configuration and build configuration groups."""
        resolved = self.config_path or config_path
        self.verification_outcomes = {}
        self.verification_notes = []
        self.verification_ok = True
        if not resolved:
            self.cfg_groups = {"Default": {}}
            self.state = State.JSON_REQUIRED_KEYS_CHECK
            return
        loaded = load_json(resolved)
        if not isinstance(loaded, dict) or not loaded:
            self.finalize_msg = f"Loaded config is not a non-empty JSON object: {resolved}"
            self.exit_code = 1
            self.state = State.FINALIZE
            return
        groups: Dict[str, Dict[str, Any]] = {}
        global_cfg: Dict[str, Any] = {}
        global_keys = getattr(self.c, "GLOBAL_CONFIG_KEYS", [])
        global_keys = set(global_keys or [])
        for key in global_keys:
            value = loaded.get(key)
            if isinstance(key, str) and isinstance(value, dict):
                global_cfg[key] = value
        for key, value in loaded.items():
            if not isinstance(key, str) or not isinstance(value, dict):
                continue
            if key in global_keys:
                continue
            merged = dict(value)
            for global_key, global_value in global_cfg.items():
                merged.setdefault(global_key, global_value)
            groups[key] = merged
        if not groups:
            self.finalize_msg = f"No valid groups found in config: {resolved}"
            self.exit_code = 1
            self.state = State.FINALIZE
            return
        self.cfg_groups = groups
        group_names = ", ".join(groups.keys())
        context = {
            "User": self.c.REQUIRED_USER,
            "Config file": resolved,
            "Groups": group_names,
        }
        out_lines = [f"Using group config file: {resolved}"]
        buffer = StringIO()
        with contextlib.redirect_stdout(buffer):
            field_names = list(context.keys())
            print_dict_table([context], field_names=field_names, label="Run Context")
        output = buffer.getvalue()
        out_lines.extend(output.splitlines())
        print("\n  ==> Loading Config")
        message = wrap_in_box(out_lines, indent=2, pad=1)
        print(message)
        self.state = State.JSON_REQUIRED_KEYS_CHECK

    def validate_json_required_keys(
        self, validation_config: Dict, object_type: type = dict,
    ) -> None:
        """Validate required fields against each configuration group."""
        required_fields = (validation_config or {}).get("required_job_fields", {})
        if not required_fields:
            self.state = State.SECONDARY_VALIDATION
            return
        primary_ok = True
        for group_name, group_cfg in self.cfg_groups.items():
            results = validate_required_fields({"cfg": group_cfg}, required_fields)
            for field, expected in required_fields.items():
                types = expected if isinstance(expected, tuple) else (expected,)
                expected_str = " or ".join(t.__name__ for t in types)
                ok = bool(results.get(field, False))
                self.verification_outcomes[f"{group_name}: {field} ({expected_str})"] = ok
                primary_ok = primary_ok and ok
        self.state = State.SECONDARY_VALIDATION if primary_ok else State.DISPLAY_VERIFICATION

    def validate_secondary_keys(self, secondary_validation: Dict) -> None:
        """Validate nested required fields for each configuration group."""
        if not isinstance(secondary_validation, dict) or not secondary_validation:
            self.verification_notes.append("[INFO] No secondary validation rules defined; skipping.")
            self.state = State.DISPLAY_VERIFICATION
            return
        all_ok = True
        for group_name, group_cfg in self.cfg_groups.items():
            for section_key, spec in secondary_validation.items():
                if section_key == "example_config":
                    continue
                section_label = f"{group_name}: Secondary: {section_key}"
                if not isinstance(spec, dict):
                    self.verification_outcomes[f"{section_label} (invalid spec)"] = False
                    all_ok = False
                    continue
                required_fields = spec.get("required_job_fields") or {}
                allow_empty = bool(spec.get("allow_empty", False))
                dynamic_keys = bool(spec.get("dynamic_keys", False))
                if not required_fields:
                    self.verification_outcomes[f"{section_label} (no required_job_fields)"] = False
                    all_ok = False
                    continue
                section_val = group_cfg.get(section_key)
                if section_val is None:
                    self.verification_outcomes[f"{section_label} (missing section)"] = False
                    all_ok = False
                    continue
                if isinstance(section_val, dict):
                    if dynamic_keys:
                        if not section_val and not allow_empty:
                            self.verification_outcomes[f"{section_label} (empty not allowed)"] = False
                            all_ok = False
                            continue
                        for item_key, item in section_val.items():
                            item_label = f"{section_label}.{item_key}"
                            if not isinstance(item, dict):
                                self.verification_outcomes[f"{item_label} (not a dict)"] = False
                                all_ok = False
                                continue
                            for field, expected in required_fields.items():
                                types = expected if isinstance(expected, tuple) else (expected,)
                                expected_str = " or ".join(t.__name__ for t in types)
                                label = f"{item_label}.{field} ({expected_str})"
                                if field not in item:
                                    self.verification_outcomes[label] = False
                                    all_ok = False
                                    continue
                                ok = isinstance(item.get(field), types)
                                self.verification_outcomes[label] = ok
                                all_ok = all_ok and ok
                        continue
                    for field, expected in required_fields.items():
                        types = expected if isinstance(expected, tuple) else (expected,)
                        expected_str = " or ".join(t.__name__ for t in types)
                        label = f"{section_label}.{field} ({expected_str})"
                        if field not in section_val:
                            self.verification_outcomes[label] = False
                            all_ok = False
                            continue
                        ok = isinstance(section_val.get(field), types)
                        self.verification_outcomes[label] = ok
                        all_ok = all_ok and ok
                    continue
                if isinstance(section_val, list):
                    if not section_val:
                        self.verification_outcomes[f"{section_label} (empty list)"] = allow_empty
                        all_ok = all_ok and allow_empty
                        continue
                    for index, item in enumerate(section_val):
                        item_label = f"{section_label}[{index}]"
                        if not isinstance(item, dict):
                            self.verification_outcomes[f"{item_label} (not a dict)"] = False
                            all_ok = False
                            continue
                        for field, expected in required_fields.items():
                            types = expected if isinstance(expected, tuple) else (expected,)
                            expected_str = " or ".join(t.__name__ for t in types)
                            label = f"{item_label}.{field} ({expected_str})"
                            if field not in item:
                                self.verification_outcomes[label] = False
                                all_ok = False
                                continue
                            ok = isinstance(item.get(field), types)
                            self.verification_outcomes[label] = ok
                            all_ok = all_ok and ok
                    continue
                self.verification_outcomes[f"{section_label} (invalid type)"] = False
                all_ok = False
        if not all_ok:
            self.verification_notes.append("[WARN] Secondary validation failed.")
        self.state = State.DISPLAY_VERIFICATION

    def display_verification_outcome(self, config_doc: Optional[str] = None) -> None:
        """Display combined verification results."""
        if self.verification_outcomes:
            self.verification_ok = all(self.verification_outcomes.values())
        else:
            primary_rules = self.c.VALIDATION_CONFIG.get("required_job_fields", {})
            secondary_rules = self.c.SECONDARY_VALIDATION
            self.verification_ok = not primary_rules and not secondary_rules
            if self.verification_ok:
                self.verification_notes.append("[INFO] No configuration validation required.")
            else:
                self.verification_notes.append("[WARN] No verification outcomes were recorded.")
        lines = []
        for key, ok in self.verification_outcomes.items():
            lines.append(f"[{'OK' if ok else 'FAIL'}] {key}")
        lines.extend(self.verification_notes)
        if not self.verification_ok:
            self.finalize_msg = "Verification failed: config does not match the expected structure."
            self.exit_code = 1
            lines.append(self.finalize_msg)
            if config_doc:
                help_lines = format_config_help(config_doc)
                lines.extend(help_lines)
        print("\n  ==> Displaying Verification Outcome")
        message = wrap_in_box(lines, indent=2, pad=1)
        print(message)
        self.state = State.BUILD_ACTIONS if self.verification_ok else State.FINALIZE

    def build_actions(self, base_actions: Dict[str, Dict[str, Any]]) -> None:
        """Build the menu from ACTIONS and validate execution states."""
        actions = dict(base_actions)
        cancel_spec = actions.pop("Cancel", None)
        for title, spec in list(actions.items()):
            exec_key = spec.get("execute_state")
            if exec_key in (None, "FINALIZE"):
                continue
            if exec_key not in self.c.PIPELINE_STATES:
                print(f"[WARN] Action '{title}' has unknown execute_state '{exec_key}'; removing from menu.")
                actions.pop(title, None)
        if cancel_spec is not None:
            actions["Cancel"] = cancel_spec
        self.actions = actions
        self.state = State.MENU_SELECTION

    def select_action(self) -> None:
        """Select an action and resolve its pipeline definition."""
        menu_title = self.actions.get("_meta", {}).get("title", "Select an option")
        options = [key for key in self.actions.keys() if key != "_meta"]
        if self.cli_action:
            if self.cli_action not in options:
                self.finalize_msg = "Invalid CLI action."
                self.exit_code = 1
                self.state = State.FINALIZE
                return
            choice = self.cli_action
        else:
            choice = None
            while choice not in options:
                choice = select_from_list(menu_title, options)
                if choice not in options:
                    print("Invalid selection. Please choose a valid option.")
        self.current_action_key = choice
        spec = self.actions[choice]
        if spec.get("execute_state") == "FINALIZE":
            self.state = State.FINALIZE
            return
        exec_key = spec.get("execute_state")
        pipe_spec = self.c.PIPELINE_STATES.get(exec_key)
        if not pipe_spec or "pipeline" not in pipe_spec:
            self.finalize_msg = f"Unknown execute_state '{exec_key}'."
            self.exit_code = 1
            self.state = State.FINALIZE
            return
        pipeline = pipe_spec.get("pipeline")
        if not isinstance(pipeline, list):
            self.finalize_msg = f"Pipeline for '{exec_key}' must be a list."
            self.exit_code = 1
            self.state = State.FINALIZE
            return
        self._pending_pipeline_spec = pipe_spec
        self.runtime_ctx = {"groups": {}}
        self.selected_groups = []
        self.post_cleanup_state = State.MENU_SELECTION
        preview_safe = spec.get("preview_safe", False) is True
        self.action_preview = self.preview and (self.plan_only or not preview_safe)
        if self.action_preview:
            self.state = State.PREPARE_PLAN
            return
        if spec.get("skip_group_select", False) or len(self.cfg_groups) == 1:
            self.selected_groups = list(self.cfg_groups.keys())[:1]
            self.state = State.PIPELINE_PRE
        else:
            self.state = State.GROUP_SELECTION

    def select_groups(self) -> None:
        """Select the configuration groups to execute."""
        group_names = list(self.cfg_groups.keys())
        if not group_names:
            self.finalize_msg = "No groups available."
            self.exit_code = 1
            self.state = State.FINALIZE
            return
        if len(group_names) == 1:
            self.selected_groups = group_names[:]
            self.state = State.PIPELINE_PRE
            return
        options = group_names + ["All", "Cancel"]
        choice = None
        while choice not in options:
            choice = select_from_list("Select group(s) to run", options)
            if choice not in options:
                print("Invalid selection. Please choose a valid option.")
        if choice == "Cancel":
            self._pending_pipeline_spec = None
            self.state = State.FINALIZE if self.cli_action else State.MENU_SELECTION
            return
        if choice == "All":
            self.selected_groups = group_names[:]
        else:
            self.selected_groups = [choice]
        self.state = State.PIPELINE_PRE

    def run_pipeline_pre(self) -> None:
        """Execute preparation steps for each selected group."""
        spec = self._pending_pipeline_spec or {}
        pipeline = spec.get("pipeline") or []
        label = spec.get("label", "DONE")
        action_spec = self.actions.get(self.current_action_key or "", {})
        pre_steps = [step for step in pipeline if step["phase"] == "pre"]
        group_names = self.selected_groups or list(self.cfg_groups.keys())
        all_ok = True
        for group_name in group_names:
            group_cfg = self.cfg_groups[group_name]
            group_ctx = self.runtime_ctx["groups"].setdefault(
                group_name,
                {
                    "outcome": {
                        "status": "FAILED",
                        "code": 1,
                    },
                    "completion_summary": "",
                },
            )
            if not pre_steps:
                continue
            print(f"\n  ==> Group: {group_name}")
            success = run_pipeline_steps(
                group_name,
                group_cfg,
                pre_steps,
                phase="pre",
                label=label,
                ctx=group_ctx,
                fail_fast=True,
                interruption_codes=self.interruption_codes,
                cancelled_exception=Cancelled,
            )
            all_ok = all_ok and success
            if not success:
                break
        if not all_ok:
            self.state = State.CLEANUP
            return
        self.state = State.CONFIRM if action_spec.get("skip_prepare_plan", False) else State.PREPARE_PLAN

    def prepare_plan(self, key_label: str, plan_columns: List[str]) -> None:
        """Display the execution plan and advance to confirmation."""
        spec = self.actions[self.current_action_key]
        verb = spec.get("verb") or "action"
        if self.action_preview:
            pipeline_spec = self._pending_pipeline_spec or {}
            pipeline = pipeline_spec.get("pipeline") or []
            lines = []
            for step in pipeline:
                phase = step["phase"]
                function_name = step["fn"].__name__
                result_key = step["result"]
                lines.append(f"{phase.upper():8} {function_name} -> {result_key}")
            message = wrap_in_box(lines, title=f"Planned {verb}", indent=2, pad=1)
            print(message)
            self._pending_pipeline_spec = None
            self.state = State.FINALIZE if self.plan_only or self.cli_action else State.MENU_SELECTION
            return
        rows: List[Dict[str, Any]] = []
        columns = ["group"]
        for key in plan_columns:
            if key not in columns:
                columns.append(key)
        group_names = self.selected_groups or list(self.cfg_groups.keys())
        for group_name in group_names:
            group_cfg = self.cfg_groups[group_name]
            group_ctx = self.runtime_ctx["groups"].get(group_name, {})
            row = {"group": group_name}
            for key in plan_columns:
                if key in group_ctx:
                    row[key] = group_ctx[key]
                elif key in group_cfg:
                    row[key] = group_cfg[key]
            rows.append(row)
        buffer = StringIO()
        with contextlib.redirect_stdout(buffer):
            print_dict_table(rows, field_names=columns, label=f"Planned {verb.title()} ({key_label})")
        output = buffer.getvalue()
        out_lines = output.splitlines()
        message = wrap_in_box(out_lines, indent=2, pad=1)
        print(message)
        self.state = State.CONFIRM

    def confirm_action(self) -> None:
        """Confirm the selected action before execution."""
        spec = self.actions[self.current_action_key]
        if spec.get("skip_confirm", False) or self.auto_yes:
            proceed = True
        else:
            prompt = spec.get("prompt") or "Proceed? [y/n]: "
            proceed = confirm(prompt)
        if not proceed:
            print("User cancelled.")
            for group_ctx in self.runtime_ctx["groups"].values():
                group_ctx["outcome"] = {
                    "status": "CANCELLED",
                    "code": 0,
                }
            self.state = State.CLEANUP
            return
        self.state = State.EXECUTE

    def run_pipeline_action(self) -> None:
        """Execute the selected pipeline and determine its post state."""
        spec = self._pending_pipeline_spec or {}
        pipeline = spec.get("pipeline") or []
        label = spec.get("label", "DONE")
        action_spec = self.actions.get(self.current_action_key or "", {})
        post_state_name = action_spec.get("post_state") or "MENU_SELECTION"
        group_names = self.selected_groups or list(self.cfg_groups.keys())
        completion_key = spec.get("completion_key")
        all_ok = True
        for group_name in group_names:
            group_cfg = self.cfg_groups[group_name]
            group_ctx = self.runtime_ctx["groups"][group_name]
            print(f"\n  ==> Group: {group_name}")
            success = run_pipeline_steps(
                group_name,
                group_cfg,
                pipeline,
                phase="exec",
                label=label,
                ctx=group_ctx,
                fail_fast=True,
                interruption_codes=self.interruption_codes,
                cancelled_exception=Cancelled,
            )
            if success:
                status = "COMPLETED"
                if completion_key:
                    status, summary = group_ctx[completion_key]
                    group_ctx["completion_summary"] = summary
                group_ctx["outcome"] = {
                    "status": status,
                    "code": 0,
                }
            else:
                all_ok = False
                break
        if all_ok:
            try:
                self.post_cleanup_state = State[post_state_name]
            except KeyError:
                print(f"[WARN] Unknown post_state '{post_state_name}'.")
                self.post_cleanup_state = State.MENU_SELECTION
        else:
            self.post_cleanup_state = State.MENU_SELECTION
        if self.cli_action:
            self.post_cleanup_state = State.FINALIZE
        self.state = State.CLEANUP

    def cleanup(self) -> None:
        """Finalise sessions and release resources for each started group."""
        spec = self._pending_pipeline_spec or {}
        pipeline = spec.get("pipeline") or []
        label = spec.get("label", "DONE")
        cleanup_steps = [step for step in pipeline if step["phase"] == "cleanup"]
        groups = self.runtime_ctx.get("groups", {})
        for group_name, group_ctx in groups.items():
            group_cfg = self.cfg_groups[group_name]
            if cleanup_steps:
                success = run_pipeline_steps(
                    group_name,
                    group_cfg,
                    cleanup_steps,
                    phase="cleanup",
                    label=label,
                    ctx=group_ctx,
                    interruption_codes=self.interruption_codes,
                    cancelled_exception=Cancelled,
                )
                if not success and group_ctx["outcome"]["code"] == 0:
                    group_ctx["outcome"] = {
                        "status": "FAILED",
                        "code": 1,
                    }
            outcome = group_ctx["outcome"]
            status = outcome["status"]
            code = outcome["code"]
            print(f"{label}: {status} (exit status {code})")
            if code != 0 and self.exit_code == 0:
                self.exit_code = code
        self._pending_pipeline_spec = None
        self.runtime_ctx = {}
        self.selected_groups = []
        self.state = State.FINALIZE if self.cli_action else self.post_cleanup_state

    def main(self) -> int:
        """Run the state machine using the state handler dispatch table."""
        handlers: Dict[State, Callable[[], None]] = {
            State.INITIAL:                  lambda: self.setup(self.c.REQUIRED_USER),
            State.DEP_CHECK:                lambda: self.dep_check(self.c.DEPENDENCIES),
            State.DEP_INSTALL:              self.dep_install,
            State.CONFIG_LOADING:           lambda: self.load_config(self.c.CONFIG_PATH),
            State.JSON_REQUIRED_KEYS_CHECK: lambda: self.validate_json_required_keys(self.c.VALIDATION_CONFIG, dict),
            State.SECONDARY_VALIDATION:     lambda: self.validate_secondary_keys(self.c.SECONDARY_VALIDATION),
            State.DISPLAY_VERIFICATION:     lambda: self.display_verification_outcome(self.c.CONFIG_DOC),
            State.BUILD_ACTIONS:            lambda: self.build_actions(self.c.ACTIONS),
            State.MENU_SELECTION:           self.select_action,
            State.GROUP_SELECTION:          self.select_groups,
            State.PIPELINE_PRE:             self.run_pipeline_pre,
            State.PREPARE_PLAN:             lambda: self.prepare_plan(
                self.c.TOOL_TYPE,
                self.c.OPTIONAL_PLAN_COLUMNS.get(
                    self.current_action_key,
                    self.c.PLAN_COLUMN_ORDER,
                ),
            ),
            State.CONFIRM:                  self.confirm_action,
            State.EXECUTE:                  self.run_pipeline_action,
            State.CLEANUP:                  self.cleanup,
        }
        try:
            while self.state != State.FINALIZE:
                handler = handlers.get(self.state)
                if handler:
                    handler()
                else:
                    self.finalize_msg = "Unknown state encountered."
                    self.exit_code = 1
                    self.state = State.FINALIZE
        except KeyboardInterrupt:
            self.finalize_msg = "Interrupted by user."
            self.exit_code = 130
            self.post_cleanup_state = State.FINALIZE
            for group_ctx in self.runtime_ctx.get("groups", {}).values():
                group_ctx["outcome"] = {
                    "status": "INTERRUPTED",
                    "code": 130,
                }
        except Exception as error:
            self.finalize_msg = f"ERROR: {error}"
            self.exit_code = 1
            self.post_cleanup_state = State.FINALIZE
            for group_ctx in self.runtime_ctx.get("groups", {}).values():
                group_ctx["outcome"] = {
                    "status": "FAILED",
                    "code": 1,
                    "error": str(error),
                }
        finally:
            if self._pending_pipeline_spec is not None and not self.action_preview:
                try:
                    self.cleanup()
                except (Exception, KeyboardInterrupt) as error:
                    print(f"Cleanup failed: {error}")
                    if self.exit_code == 0:
                        self.exit_code = 1
            self.state = State.FINALIZE
            if self.finalize_msg:
                print(self.finalize_msg)
        return self.exit_code


# ---------------------------------------------------------------------
# COMMAND-LINE ARGUMENTS
# ---------------------------------------------------------------------

def parse_args_groups(available_constants: dict) -> argparse.Namespace:
    """Parse command-line arguments."""
    plan_choices = [
        str(index)
        for index in range(1, len(available_constants) + 1)
    ]
    parser = argparse.ArgumentParser(description="MacOSTools")
    parser.add_argument(
        "--constants",
        default=None,
        help="Constants module path.",
    )
    parser.add_argument(
        "--config",
        default=None,
        help="Override the configured JSON path.",
    )
    parser.add_argument(
        "--action",
        default=None,
        help="Action title matching an ACTIONS entry.",
    )
    parser.add_argument(
        "--yes",
        action="store_true",
        help="Auto-confirm prompts.",
    )
    parser.add_argument(
        "--plan-only",
        action="store_true",
        help="Display the pipeline without execution.",
    )
    parser.add_argument(
        "--plan",
        choices=plan_choices,
        help="Preview a utility using its menu number.",
    )
    return parser.parse_args()


# ---------------------------------------------------------------------
# MAIN WORKFLOW
# ---------------------------------------------------------------------

def main() -> int:
    """Load application constants and execute the state machine."""
    args = parse_args_groups(AVAILABLE_CONSTANTS)
    plan_only = args.plan_only or args.plan is not None
    preview = sys.platform != REQUIRED_PLATFORM or plan_only
    while True:
        constants_module = args.constants
        if args.plan:
            available = list(AVAILABLE_CONSTANTS.values())
            selected_index = int(args.plan) - 1
            constants_module = available[selected_index][0]
        if not constants_module:
            try:
                constants_module = pick_constants_interactively(AVAILABLE_CONSTANTS)
            except (EOFError, KeyboardInterrupt):
                return 0
            except SystemExit as error:
                if str(error) == "Exited by user.":
                    return 0
                raise
        constants = load_constants_from_module(
            constants_module,
            REQUIRED_CONSTANTS,
        )
        cli_action = args.action
        if args.plan and not cli_action:
            for title, spec in constants.ACTIONS.items():
                execute_state = spec.get("execute_state")
                if execute_state in constants.PIPELINE_STATES:
                    cli_action = title
                    break
        machine = StateMachine(
            constants,
            auto_yes=args.yes,
            cli_action=cli_action,
            plan_only=plan_only,
            config_path=args.config,
            preview=preview,
            file_creation_mask=FILE_CREATION_MASK,
            interruption_codes=INTERRUPTION_CODES,
        )
        result = machine.main()
        if args.constants or args.action or args.plan or args.plan_only:
            return result
        if result == 130:
            return result


# ---------------------------------------------------------------------
# ENTRY POINT
# ---------------------------------------------------------------------

if __name__ == "__main__":
    sys.exit(main())
