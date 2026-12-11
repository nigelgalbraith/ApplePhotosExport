
#!/usr/bin/env python3
"""
package_utils.py

Generic macOS package checking and installation using Homebrew.
"""

import shutil
import subprocess


# ---------------------------------------------------------------------
# CONSTANTS
# ---------------------------------------------------------------------

PACKAGE_MANAGER = "brew"

PACKAGE_MANAGER_PATHS = (
    "/opt/homebrew/bin/brew",
    "/usr/local/bin/brew",
)

CHECK_ARGUMENTS = (
    "list",
    "--versions",
)

INSTALL_ARGUMENTS = (
    "install",
)


# ---------------------------------------------------------------------
# PACKAGE MANAGER
# ---------------------------------------------------------------------

def get_package_manager() -> str | None:
    """Locate Homebrew on Apple Silicon or Intel macOS."""
    executable = shutil.which(PACKAGE_MANAGER)
    if executable:
        return executable
    for path in PACKAGE_MANAGER_PATHS:
        executable = shutil.which(path)
        if executable:
            return executable
    return None


# ---------------------------------------------------------------------
# PACKAGE CHECKING
# ---------------------------------------------------------------------

def check_package(package: str) -> bool:
    """Check whether a Homebrew package is installed."""
    executable = get_package_manager()
    if not executable:
        return False
    arguments = [
        executable,
        *CHECK_ARGUMENTS,
        package,
    ]
    try:
        result = subprocess.run(
            arguments,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=False,
        )
    except OSError:
        return False
    return result.returncode == 0


# ---------------------------------------------------------------------
# PACKAGE INSTALLATION
# ---------------------------------------------------------------------

def ensure_dependencies_installed(packages: list[str]) -> bool:
    """Install the supplied Homebrew packages."""
    if not packages:
        return True
    executable = get_package_manager()
    if not executable:
        print("[ERROR] Homebrew is required but is not installed.")
        print("Installation instructions: https://brew.sh/")
        return False
    arguments = [
        executable,
        *INSTALL_ARGUMENTS,
        "--",
        *packages,
    ]
    try:
        result = subprocess.run(
            arguments,
            check=False,
        )
    except OSError as error:
        print(f"[ERROR] Package installation failed: {error}")
        return False
    return result.returncode == 0
