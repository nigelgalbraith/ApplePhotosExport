#!/bin/bash
# ============================================================
# Application:  MacOSTools
# Description:  Launch macOS utilities using managed Python.
# ============================================================

set -e
set -o pipefail

# Configuration
readonly PYTHON_VERSION=3.13
SCRIPT_DIRECTORY=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)
readonly SCRIPT_DIRECTORY
readonly BIN_DIRECTORY="$HOME/.local/bin"
readonly UV="$BIN_DIRECTORY/uv"

# Validate platform
if [[ "$(uname -s)" != Darwin ]]; then
    echo 'MacOSTools requires macOS.' >&2
    exit 1
fi

# Main menu
while true; do
    printf '\n================================================\n                  MACOS TOOLS\n================================================\n\n  1. Apple Photos Export\n  2. File and Folder Copy\n\n  0. Exit\n\n'
    read -r -p 'Select an option: ' choice || exit 0
    case "$choice" in
        1) application=ApplePhotosExport ;;
        2) application=FileFolderCopy ;;
        0) exit 0 ;;
        *) echo 'Invalid option.'; continue ;;
    esac
    # Initialise managed Python only when an application is selected
    if [[ ! -x "$UV" ]]; then
        echo 'Installing uv into the current user account...'
        /usr/bin/curl -LsSf https://astral.sh/uv/install.sh | env UV_INSTALL_DIR="$BIN_DIRECTORY" UV_NO_MODIFY_PATH=1 /bin/sh || { echo 'Installation failed.'; continue; }
    fi
    "$UV" python install "$PYTHON_VERSION" || { echo 'Python installation failed.'; continue; }
    export MACOSTOOLS_UV="$UV"
    export PYTHONPATH="$SCRIPT_DIRECTORY"
    export PYTHONDONTWRITEBYTECODE=1
    if "$UV" run --no-project --python "$PYTHON_VERSION" --managed-python "$SCRIPT_DIRECTORY/applications/$application.py"; then
        echo 'Application finished.'
    else
        echo "Application exited with status $?."
    fi
done
