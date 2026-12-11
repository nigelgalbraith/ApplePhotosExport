
#!/usr/bin/env python3
"""
json_utils.py

JSON configuration loading and field validation.
"""

import json

from pathlib import Path
from typing import Any

from modules.system_utils import expand_path


# ---------------------------------------------------------------------
# CONSTANTS
# ---------------------------------------------------------------------

JSON_ENCODING = "utf-8"


# ---------------------------------------------------------------------
# JSON LOADING
# ---------------------------------------------------------------------

def load_json(filename: str | Path) -> Any:
    """Load and return the contents of a JSON file."""
    expanded = expand_path(str(filename))
    path = Path(expanded)
    if not path.is_file():
        raise FileNotFoundError(f"JSON file not found: {path}")
    try:
        with path.open(encoding=JSON_ENCODING) as stream:
            data = json.load(stream)
    except json.JSONDecodeError as error:
        raise ValueError(
            f"Invalid JSON in {path}: "
            f"line {error.lineno}, column {error.colno}: "
            f"{error.msg}"
        ) from error
    return data


# ---------------------------------------------------------------------
# FIELD VALIDATION
# ---------------------------------------------------------------------

def validate_required_fields(
    data: dict,
    required_fields: dict,
) -> dict[str, bool]:
    """Validate required fields and their expected data types."""
    results = {}
    for field, expected in required_fields.items():
        found = False
        valid = True
        for values in data.values():
            if not isinstance(values, dict):
                continue
            found = True
            if field not in values:
                valid = False
                break
            value = values[field]
            types = expected if isinstance(expected, tuple) else (expected,)
            actual_type = type(value)
            if actual_type not in types:
                valid = False
                break
        results[field] = found and valid
    return results
