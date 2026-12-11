
#!/bin/bash
# Launch MacOSTools with managed Python on macOS, or local Python for previews.

set -e
set -o pipefail


# ---------------------------------------------------------------------
# CONSTANTS
# ---------------------------------------------------------------------

readonly PYTHON_VERSION=3.13
readonly BIN_DIRECTORY="$HOME/.local/bin"
readonly UV="$BIN_DIRECTORY/uv"

SCRIPT_DIRECTORY=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)
readonly SCRIPT_DIRECTORY

export PYTHONDONTWRITEBYTECODE=1

cd "$SCRIPT_DIRECTORY"


# ---------------------------------------------------------------------
# PREVIEW MODE
# ---------------------------------------------------------------------

if [[ "$(uname -s)" != Darwin ]]; then
    exec python3 "$SCRIPT_DIRECTORY/MacOSLoader.py" "$@"
fi

for argument in "$@"; do
    case "$argument" in
        --plan|--plan=*|--plan-only)
            exec python3 "$SCRIPT_DIRECTORY/MacOSLoader.py" "$@"
            ;;
    esac
done


# ---------------------------------------------------------------------
# UV INSTALLATION
# ---------------------------------------------------------------------

if [[ ! -x "$UV" ]]; then
    echo "Installing uv into the current user account..."
    /usr/bin/curl -LsSf https://astral.sh/uv/install.sh | \
        env UV_INSTALL_DIR="$BIN_DIRECTORY" UV_NO_MODIFY_PATH=1 /bin/sh
fi


# ---------------------------------------------------------------------
# PYTHON INSTALLATION
# ---------------------------------------------------------------------

"$UV" python install "$PYTHON_VERSION"

export MACOSTOOLS_UV="$UV"


# ---------------------------------------------------------------------
# LAUNCH APPLICATION
# ---------------------------------------------------------------------

exec "$UV" run \
    --no-project \
    --python "$PYTHON_VERSION" \
    --managed-python \
    "$SCRIPT_DIRECTORY/MacOSLoader.py" "$@"
