
#!/usr/bin/env python3
"""
state_machine_utils.py

Small utilities used by the state machine: constants loading, CLI parsing,
argument resolution, step conditions, and pipeline execution.

Supports preparation, execution and cleanup phases. Pipeline steps may
optionally enable fail-fast execution and command exit-code validation.
"""

from __future__ import annotations

import argparse
import importlib
from typing import Any, Dict, List, Optional


# ---------------------------------------------------------------------
# COMMAND LINE ARGUMENTS
# ---------------------------------------------------------------------

def load_constants_from_module(module_path: str, required: list[str]):
    """Import a constants module and return a namespace-like object of uppercase attributes"""
    mod = importlib.import_module(module_path)
    consts = {name: getattr(mod, name) for name in dir(mod) if name.isupper()}
    missing = [n for n in required if n not in consts]
    if missing:
        raise SystemExit(
            f"[FATAL] Constants module '{module_path}' is missing: {', '.join(missing)}",
        )
    return type("Constants", (), consts)()


def parse_args_early() -> argparse.Namespace:
    """Parse only the --constants flag early, before full constants-dependent parsing"""
    p = argparse.ArgumentParser(add_help=False)
    p.add_argument("--constants", help="Python module path for constants (e.g. constants.DebConstants)")
    return p.parse_known_args()[0]


def parse_args(consts: Any) -> argparse.Namespace:
    """Parse CLI flags for non-interactive state machine operation"""
    p = argparse.ArgumentParser(description="Installer state machine")
    p.add_argument("--yes", "-y", action="store_true", help="Auto-confirm prompts (non-interactive).")
    action_choices = [k for k in consts.ACTIONS.keys() if k != "_meta"]
    if "Cancel" in action_choices:
        action_choices = [c for c in action_choices if c != "Cancel"] + ["Cancel"]
    p.add_argument(
        "--action", choices=action_choices,
        help="Action to perform non-interactively.",
    )
    p.add_argument("--targets", help="Comma-separated list of job names to operate on (used with --action).")
    p.add_argument("--status", action="store_true", help="Status-only: show installed/uninstalled summary and exit.")
    p.add_argument("--plan-only", action="store_true", help="Print the execution plan and exit without making changes.")
    p.add_argument(
        "--constants", default="constants.DebConstants",
        help="Python module path for constants (e.g. constants.DebConstants)",
    )
    return p.parse_args()


# ---------------------------------------------------------------------
# ARGUMENT RESOLUTION AND CONDITIONS
# ---------------------------------------------------------------------

def resolve_arg(spec: Any, job: str, meta: Dict[str, Any], ctx: Dict[str, Any]) -> Any:
    """Resolve pipeline arguments, including nested metadata and context."""
    if callable(spec):
        return spec(job, meta, ctx)
    if isinstance(spec, str):
        if spec == "job":
            return job
        if spec == "meta":
            return meta
        if spec == "ctx":
            return ctx
        if spec.startswith("?"):
            return meta.get(spec[1:])
        if spec in ctx:
            return ctx[spec]
        if spec.startswith("meta.") or spec.startswith("ctx."):
            value = meta if spec.startswith("meta.") else ctx
            for key in spec.split(".")[1:]:
                if not isinstance(value, dict) or key not in value:
                    return None
                value = value[key]
            return value
        if spec in meta:
            return meta[spec]
    return spec


def check_when(cond: Any, job: str, meta: Dict[str, Any], ctx: Dict[str, Any]) -> bool:
    """Evaluate pipeline conditions using lists for AND and strings for OR."""
    if cond is None:
        return True
    if callable(cond):
        return bool(cond(job, meta, ctx))
    if isinstance(cond, list):
        return all(check_when(part, job, meta, ctx) for part in cond)
    if isinstance(cond, str):
        if " or " in cond:
            return any(check_when(part.strip(), job, meta, ctx) for part in cond.split(" or "))
        valid = cond in ("job", "meta") or cond in ctx or cond in meta or cond.startswith("meta.")
        result = valid and bool(resolve_arg(cond, job, meta, ctx))
        if result:
            print(f"[OK] Condition met: {cond}")
        else:
            print(f"[SKIP] Condition not met: {cond}")
        return result
    return bool(cond)


# ---------------------------------------------------------------------
# PIPELINE EXECUTION
# ---------------------------------------------------------------------

def run_pipeline_steps(
    job: Optional[str], meta: Dict[str, Any], pipeline: List[Dict[str, Any]],
    *, phase: str, label: str, ctx: Dict[str, Any],
    fail_fast: bool = False,
    interruption_codes: tuple = (),
    cancelled_exception: Optional[type[Exception]] = None,
) -> bool:
    """Execute one phase; ctx belongs to one run and is shared across phases.

    Preparation and execution retain the original continue-on-error behaviour
    unless fail_fast is enabled. Cleanup always attempts all eligible steps.

    Only exceptions and explicitly marked non-zero command exit codes indicate
    failure. Other returned values are ordinary pipeline data.
    """
    valid_phases = ("pre", "exec", "cleanup")
    if phase not in valid_phases:
        raise ValueError(f"Unknown pipeline phase: {phase!r}")
    for step in pipeline:
        if step.get("phase") not in valid_phases:
            raise ValueError("Every pipeline step requires phase pre, exec or cleanup.")
    history = ctx.setdefault("steps", [])
    scheduled = []
    for step in pipeline:
        if step.get("phase") != phase:
            continue
        entry = {
            "step": getattr(step.get("fn"), "__name__", "pipeline step"),
            "phase": phase,
            "status": "pending",
            "result_key": step.get("result"),
        }
        history.append(entry)
        scheduled.append((step, entry))
    phase_success = True
    stopped = False
    for step, entry in scheduled:
        if stopped:
            entry.update(status="skipped", reason="Previous pipeline step failed")
            continue
        try:
            fn = step["fn"]
            if not callable(fn):
                raise TypeError("Pipeline step requires callable 'fn'.")
            if not isinstance(step["args"], list):
                raise TypeError("Pipeline step 'args' must be a list.")
            key = step["result"]
            if not isinstance(key, str) or not key or key == "steps":
                raise ValueError("Pipeline step requires a non-reserved result key.")
            eligible = check_when(step.get("when"), job, meta, ctx)
            if not eligible:
                entry.update(
                    status="skipped",
                    reason="when condition was false (dependency unavailable or condition unmet)",
                )
                continue
            entry["status"] = "running"
            args = [resolve_arg(a, job, meta, ctx) for a in step["args"]]
            value = fn(*args)
            ctx[key] = value
            entry["status"] = "success"
            # Validate explicitly marked command exit codes
            if step.get("exit_code", False):
                if type(value) is not int:
                    raise TypeError("Pipeline command requires an integer exit code.")
                if value != 0:
                    status = "INTERRUPTED" if value in interruption_codes else "FAILED"
                    entry.update(
                        status="failed",
                        error=f"Command exited with status {value}",
                        exit_code=value,
                    )
                    previous_outcome = ctx.get("outcome", {})
                    if phase != "cleanup" or previous_outcome.get("code", 0) == 0:
                        ctx["outcome"] = {"status": status, "code": value}
                    phase_success = False
                    print(f"[ERROR] {entry['step']} failed → exit status {value}")
                    if fail_fast and phase != "cleanup":
                        stopped = True
        except KeyboardInterrupt:
            if not fail_fast and phase != "cleanup":
                raise
            entry.update(status="interrupted", error="Interrupted by user")
            previous_outcome = ctx.get("outcome", {})
            if phase != "cleanup" or previous_outcome.get("code", 0) == 0:
                ctx["outcome"] = {"status": "INTERRUPTED", "code": 130}
            phase_success = False
            if phase != "cleanup":
                stopped = True
        except Exception as exc:
            cancelled = cancelled_exception is not None and isinstance(exc, cancelled_exception)
            message = (
                f"File not found: {exc.filename}"
                if isinstance(exc, FileNotFoundError) and exc.filename else str(exc)
            )
            if cancelled:
                entry.update(status="cancelled", reason="Cancelled by user")
                previous_outcome = ctx.get("outcome", {})
                if phase != "cleanup" or previous_outcome.get("code", 0) == 0:
                    ctx["outcome"] = {"status": "CANCELLED", "code": 0}
                print("[INFO] Cancelled by user.")
            else:
                entry.update(
                    status="failed",
                    error=message,
                    error_type=type(exc).__name__,
                )
                if "outcome" in ctx:
                    previous_outcome = ctx["outcome"]
                    if phase != "cleanup" or previous_outcome.get("code", 0) == 0:
                        ctx["outcome"] = {"status": "FAILED", "code": 1, "error": message}
                if not getattr(exc, "reported", False):
                    print(f"[ERROR] {entry['step']} failed → {message}")
            phase_success = False
            if phase != "cleanup" and (fail_fast or cancelled):
                stopped = True
    if phase == "cleanup":
        success = phase_success
    else:
        success = not any(
            s["status"] in ("failed", "cancelled", "interrupted")
            for s in history
        )
    suffix = f" ({phase})" if phase != "exec" else ""
    print(f"{label}{suffix}: {'Success' if success else 'Failed'}")
    return success
