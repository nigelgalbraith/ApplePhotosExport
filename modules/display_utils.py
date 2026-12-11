
#!/usr/bin/env python3
"""
display_utils.py

Console formatting, table printing, configuration help
and interactive prompts for CLI utilities.
"""

import os
import getpass
import json

from io import StringIO
from contextlib import redirect_stdout
from typing import Dict, Any, Optional
from pathlib import Path
from pydoc import pager

from modules.system_utils import expand_path


# ---------------------------------------------------------------------
# FILE CONSTANTS
# ---------------------------------------------------------------------

MAX_COL_WIDTH = 60


# ---------------------------------------------------------------------
# HELPERS
# ---------------------------------------------------------------------

def dict_to_lines(d: dict) -> list[str]:
    """Convert a dictionary into readable lines."""
    lines: list[str] = []
    for k, v in d.items():
        lines.append(str(k))
        if isinstance(v, dict):
            for sk, sv in v.items():
                lines.append(f"  {sk}: {sv}")
        elif isinstance(v, list):
            lines.extend(f"  - {x}" for x in v)
        else:
            lines.append(f"  {v}")
    return lines


def format_value_lines(val):
    """Return display lines for a value, dictionary or list."""
    if isinstance(val, dict):
        return dict_to_lines(val)
    if isinstance(val, list):
        out = []
        for v in val:
            if isinstance(v, dict):
                out.extend(dict_to_lines(v))
            else:
                out.append(str(v))
        return out
    return [str(val)]


def value_display_len(v):
    """Return the maximum display line length for a value."""
    if isinstance(v, dict):
        return max(
            (len(line) for line in dict_to_lines(v)),
            default=0,
        )
    if isinstance(v, list):
        max_len = 0
        for x in v:
            if isinstance(x, dict):
                lines = dict_to_lines(x)
                length = max((len(line) for line in lines), default=0)
                max_len = max(max_len, length)
            else:
                max_len = max(max_len, len(str(x)))
        return max_len
    return len(str(v))


def compute_col_widths(items, field_names, pad=2):
    """Compute padded column widths for dictionary table output."""
    widths = []
    for field in field_names:
        max_len = max(
            value_display_len(item.get(field, ""))
            for item in items
        ) if items else 0
        width = max(len(field), max_len) + pad
        widths.append(min(width, MAX_COL_WIDTH))
    return widths


def truncate_to_width(s, width):
    """Return a string truncated to the specified width."""
    s = str(s)
    if len(s) > width:
        return s[:max(0, width - 3)] + "..."
    return s


def build_header(label, field_names, col_widths):
    """Print a section header and aligned column headings."""
    print(f"\n{label.upper()}:")
    print(
        "  " + "  ".join(
            f"{name:<{col_widths[i]}}"
            for i, name in enumerate(field_names)
        ),
    )
    print("  " + "  ".join("-" * w for w in col_widths))


def wrap_in_box(
    val: Any,
    title: str | None = None,
    indent: int = 2,
    pad: int = 1,
) -> str:
    """Return a string wrapped in an ASCII box."""
    lines = format_value_lines(val)
    if title:
        lines.insert(0, f"[ {title} ]")
    content_width = max(
        (len(line) for line in lines),
        default=0,
    )
    inner_lines = [
        (" " * pad) + line.ljust(content_width) + (" " * pad)
        for line in lines
    ]
    inner_width = len(inner_lines[0]) if inner_lines else pad * 2
    border = "+" + "-" * inner_width + "+"
    prefix = " " * indent
    out = (
        [prefix + border]
        + [f"{prefix}|{line}| " for line in inner_lines]
        + [prefix + border]
    )
    return "\n".join(out)


# ---------------------------------------------------------------------
# DISPLAY OPERATIONS
# ---------------------------------------------------------------------

def print_dict_table(items, field_names, label):
    """Print a dictionary table with multiline cells."""
    if not items:
        print(f"\n{label.upper()}: (None)")
        return True
    col_widths = compute_col_widths(items, field_names)
    build_header(label, field_names, col_widths)
    for item in items:
        blocks = []
        for i, field in enumerate(field_names):
            raw_lines = format_value_lines(item.get(field, ""))
            cell_lines = [
                f"{truncate_to_width(line, col_widths[i]):<{col_widths[i]}}"
                for line in raw_lines
            ]
            blocks.append(cell_lines)
        max_lines = max(
            (len(block) for block in blocks),
            default=0,
        )
        for j in range(max_lines):
            row_parts = [
                blocks[i][j]
                if j < len(blocks[i])
                else " " * col_widths[i]
                for i in range(len(field_names))
            ]
            print("  " + "  ".join(row_parts))
    print()
    return True


def print_router_dictionary(items, label):
    """Display non-null settings and callable operations."""
    print(f"\n{label.upper()}:")
    if not items:
        print("  (None)")
        return True
    pending = [(iter(items.items()), 2)]
    while pending:
        iterator, indent = pending[-1]
        try:
            key, value = next(iterator)
        except StopIteration:
            pending.pop()
            continue
        if value is None:
            continue
        if isinstance(value, dict):
            print(f"{' ' * indent}{key}:")
            pending.append((iter(value.items()), indent + 2))
        elif isinstance(value, list):
            print(f"{' ' * indent}{key}:")
            for item in value:
                if isinstance(item, dict):
                    print(f"{' ' * (indent + 2)}-")
                    lines = dict_to_lines(item)
                    for line in lines:
                        print(f"{' ' * (indent + 4)}{line}")
                elif item is not None:
                    print(f"{' ' * (indent + 2)}- {item}")
        else:
            name = value.__name__ if callable(value) else value
            print(f"{' ' * indent}{key}: {name}")
    return True


def format_status_summary(
    status_dict: Dict[str, Any],
    label: str = "Item",
    count_keys: Optional[list] = None,
    labels: Optional[Dict[Any, str]] = None,
) -> str:
    """Return a formatted status table and counts summary."""
    labels = labels or {
        True: "INSTALLED",
        False: "NOT INSTALLED",
    }
    non_spacer_items = [
        (key, value)
        for key, value in status_dict.items()
        if str(key).strip() != ""
    ]
    max_item_len = max(
        [len(label)]
        + [len(str(item)) for item, _ in non_spacer_items],
        default=len(label),
    )
    col_width = max_item_len + 4
    lines: list[str] = []
    title = f"{label} Status Summary"
    lines.append(f"\n{title}\n" + "-" * len(title))
    lines.append(f"{label:<{col_width}}Status")
    lines.append(f"{'-' * len(label):<{col_width}}------")
    for item, status in status_dict.items():
        if str(item).strip() == "":
            lines.append("")
            continue
        display_status = labels.get(status, str(status))
        lines.append(f"{item:<{col_width}}{display_status}")
    counts: Dict[str, int] = {}
    for _, status in non_spacer_items:
        display_status = labels.get(status, str(status))
        counts[display_status] = counts.get(display_status, 0) + 1
    lines.append("\nSummary:\n--------")
    display_keys = count_keys if count_keys else sorted(counts.keys())
    for key in display_keys:
        lines.append(f"{key:<13}: {counts.get(key, 0)}")
    lines.append(f"Total        : {sum(counts.values())}")
    return "\n".join(lines)


# ---------------------------------------------------------------------
# CONFIGURATION DISPLAY
# ---------------------------------------------------------------------

def display_example(example: Any) -> None:
    """Print the EXAMPLE section of a configuration document."""
    print("\nEXAMPLE")
    print("-------")
    if example is None:
        print("[WARN] No EXAMPLE section found.")
        return
    print(json.dumps(example, indent=2, ensure_ascii=False))


def display_description(description: dict[str, Any]) -> None:
    """Print DESCRIPTION as a collapsed dot-path hierarchy."""
    print("\nDESCRIPTION")
    print("-----------")
    if not isinstance(description, dict):
        print("[ERROR] DESCRIPTION is not a dict.")
        return
    desc_key = "__DESC__"
    tree: dict[str, Any] = {}
    for key, text in description.items():
        if not isinstance(key, str):
            continue
        parts = key.split(".")
        node = tree
        for part in parts:
            node = node.setdefault(part, {})
        node[desc_key] = str(text)
    stack: list[tuple[dict[str, Any], list[str], int, int, bool]] = [
        (tree, sorted(tree.keys()), 0, 0, False),
    ]
    while stack:
        node, keys, idx, depth, printed_desc = stack[-1]
        if not printed_desc and desc_key in node:
            stack[-1] = (node, keys, idx, depth, True)
            print(f"{'  ' * (depth + 1)}{node[desc_key]}")
            continue
        if idx >= len(keys):
            stack.pop()
            continue
        key = keys[idx]
        stack[-1] = (
            node,
            keys,
            idx + 1,
            depth,
            printed_desc,
        )
        if key == desc_key:
            continue
        indent = "  " * depth
        arrow = "↳ " if depth > 0 else ""
        print(f"{indent}{arrow}{key}")
        child = node.get(key)
        if isinstance(child, dict):
            stack.append(
                (
                    child,
                    sorted(child.keys()),
                    0,
                    depth + 1,
                    False,
                ),
            )


# ---------------------------------------------------------------------
# INTERACTIVE INPUT
# ---------------------------------------------------------------------

def confirm(
    prompt: str = "Proceed? [y/n]: ",
    *,
    valid_yes: tuple[str, ...] = ("y", "yes"),
    valid_no: tuple[str, ...] = ("n", "no"),
) -> bool:
    """Prompt repeatedly for a valid yes or no answer."""
    yes = tuple(value.lower() for value in valid_yes)
    no = tuple(value.lower() for value in valid_no)
    while True:
        response = input(prompt).strip().lower()
        if response in yes:
            return True
        if response in no:
            return False
        print(
            f"Invalid input. Please enter one of: "
            f"{', '.join(valid_yes + valid_no)}.",
        )


def select_from_list(
    title: str,
    options: list[str],
    allow_all: bool = False,
    *,
    retry_invalid: bool = False,
) -> str | list[str] | None:
    """Render a numbered menu and return the selected option."""
    if not options:
        return None
    print(f"\n{title}:")
    for index, option in enumerate(options, start=1):
        print(f"{index}) {option}")
    selection_count = len(options) + int(allow_all)
    if allow_all:
        print(f"{selection_count}) All")
    while True:
        prompt = (
            f"Enter your selection (1-{selection_count}, Q to cancel): "
            if allow_all
            else f"Enter your selection (1-{selection_count}): "
        )
        choice = input(prompt).strip()
        if allow_all and choice.lower() == "q":
            return None
        try:
            index = int(choice)
        except ValueError:
            index = 0
        if allow_all and index == selection_count:
            return list(options)
        if 1 <= index <= len(options):
            return options[index - 1]
        if not retry_invalid:
            return None
        print("Invalid selection.")


def pick_constants_interactively(
    choices: dict[str, tuple[str, Optional[int]]],
) -> str:
    """Select a constants module using the configured UID rules."""
    current_uid = os.geteuid()
    current_user = getpass.getuser()
    allowed = {
        label: module
        for label, (module, uid) in choices.items()
        if (
            uid is None
            or uid == current_uid
            or (
                isinstance(uid, int)
                and uid >= 1000
                and current_uid >= 1000
            )
        )
    }
    disallowed = {
        label: (module, uid)
        for label, (module, uid) in choices.items()
        if label not in allowed
    }
    if disallowed:
        disallowed_lines = [
            f"[{'root only' if uid == 0 else f'uid {uid}+ only'}] {label}"
            for label, (_, uid) in disallowed.items()
        ]
        message = wrap_in_box(
            disallowed_lines,
            title="Programs not available for this user",
            indent=2,
        )
        print(message)
    if not allowed:
        raise SystemExit(
            f"[FATAL] No utilities available for user "
            f"'{current_user}' (uid {current_uid})",
        )
    options = list(allowed.keys()) + ["Exit"]
    print("\nChoose a utility")
    for index, option in enumerate(options, start=1):
        print(f"{index}) {option}")
    choice = input(
        f"Enter your selection (1-{len(options)}): "
    ).strip()
    if not choice.isdigit():
        raise SystemExit("Invalid selection.")
    index = int(choice)
    if not 1 <= index <= len(options):
        raise SystemExit("Invalid selection.")
    selection = options[index - 1]
    if selection == "Exit":
        raise SystemExit("Exited by user.")
    return allowed[selection]


# ---------------------------------------------------------------------
# CONFIGURATION HELP
# ---------------------------------------------------------------------

def display_config_doc(doc_path: str) -> bool:
    """Load and display a JSON configuration help document."""
    expanded = expand_path(doc_path)
    path = Path(expanded)
    if not path.is_file():
        print(f"[ERROR] Config doc not found: {path}")
        return False
    try:
        content = path.read_text(encoding="utf-8")
        data = json.loads(content)
    except (OSError, ValueError) as error:
        print(f"[ERROR] Failed to read config doc '{path}': {error!r}")
        return False
    if not isinstance(data, dict):
        print(f"[ERROR] Invalid config document: {path}")
        return False
    print()
    print(f"Config Help: {path.name}")
    print("-" * (13 + len(path.name)))
    if "EXAMPLE" in data:
        display_example(data["EXAMPLE"])
    else:
        print("\nEXAMPLE")
        print("-------")
        print("[WARN] No EXAMPLE section found.")
    if "DESCRIPTION" in data:
        display_description(data["DESCRIPTION"])
    else:
        print("\nDESCRIPTION")
        print("-----------")
        print("[WARN] No DESCRIPTION section found.")
    print()
    return True


def format_config_help(doc_path: str) -> list[str]:
    """Return formatted configuration help output lines."""
    expanded = expand_path(doc_path)
    path = Path(expanded)
    if not path.is_file():
        return [
            f"[WARN] No config help found at: {doc_path}"
        ]
    try:
        content = path.read_text(encoding="utf-8")
        data = json.loads(content)
    except (OSError, ValueError) as error:
        return [
            f"[WARN] Failed to read config help '{doc_path}': {error!r}"
        ]
    if not isinstance(data, dict):
        return [
            f"[WARN] Invalid config document: {doc_path}"
        ]
    lines: list[str] = []
    lines.append(f"Config Help: {path.name}")
    lines.append("-" * (13 + len(path.name)))
    buffer = StringIO()
    with redirect_stdout(buffer):
        display_example(data.get("EXAMPLE"))
        display_description(data.get("DESCRIPTION"))
    captured = buffer.getvalue().splitlines()
    while captured and captured[0].strip() == "":
        captured.pop(0)
    lines.extend(captured)
    return lines


# ---------------------------------------------------------------------
# README DISPLAY
# ---------------------------------------------------------------------

def display_readme(readme_path: str) -> bool:
    """Display a README file in the terminal."""
    path = Path(readme_path).expanduser()
    if not path.is_file():
        print(f"README not found: {path}")
        return False
    try:
        content = path.read_text(encoding="utf-8")
        pager(content)
        return True
    except OSError as error:
        print(f"Failed to display README: {error}")
        return False


# ---------------------------------------------------------------------
# TEXT LIST DISPLAY
# ---------------------------------------------------------------------

def display_text_list(
    title: str,
    lines: list[str],
    max_lines: int,
) -> bool:
    """Display a limited number of lines from a text list."""
    rows = [
        {"Title": line}
        for line in lines[:max_lines]
    ]
    print_dict_table(
        rows,
        ["Title"],
        title,
    )
    if len(lines) > max_lines:
        print(f"Showing {max_lines} of {len(lines)} entries.")
    else:
        print(f"Total entries: {len(lines)}")
    return True
