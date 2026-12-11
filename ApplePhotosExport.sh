#!/bin/bash

# ============================================================
# Application:  ApplePhotosExport
# Description:  Export Apple Photos using OSXPhotos.
# ============================================================

# FEATURES
#   Native macOS destination folder selection.
#   Native macOS export selection menus.
#   Multiple export organisation methods.
#   Original and edited version selection.
#   Photograph and video filtering.
#   Optional iCloud downloads.
#   Optional incremental exports.
#   Saves export session settings in the destination folder.
#   Offers Resume Export or New Export for existing sessions.
#   Supports independent sessions for different destinations.
#   Prevents simultaneous exports on the same Mac.
#   Automatically installs required dependencies.
#   Displays live progress in Terminal.
#   Saves readable audit logs, full progress logs and CSV reports.
#   Prevents the Mac from sleeping during export.
#
# REQUIREMENTS
#   Compatible macOS and OSXPhotos installation.
#   Built-in Perl with JSON::PP.
#   Writable destination folder.
#   Internet connection for initial installation.
#   No Homebrew required.
#   No administrator password required for installation.
#
# RUN APPLICATION
#   /bin/bash ApplePhotosExport.sh
#
# STOP AND RESTART
#   Press Control+C in Terminal to stop.
#   Run the script again to resume.
#   Select the previous destination folder.
#   Choose Resume Export to reuse saved settings.
#
# SESSION AND LOG FILES
#   All export session settings and logs are stored inside
#   the ExportLogs folder in the selected destination.
#
# IMPORTANT
#   Do not delete the OSXPhotos export database.
#   Do not delete ExportSession.json if resuming an export.
#   Do not run multiple exports simultaneously.
#   Do not disconnect the destination drive during export.
#   Original Apple Photos library is not modified.
#   Use separate destinations for different export methods.
#
# ============================================================

# Shell configuration
set -e
set -o pipefail
umask 077

# Application configuration
readonly APPLICATION_NAME="ApplePhotosExport"
readonly PYTHON_VERSION="3.13"
readonly LOG_FOLDER_NAME="ExportLogs"
readonly SESSION_FILE_NAME="ExportSession.json"
readonly ORGANISATION_OPTIONS=("By Album" "Preserve Folder and Album Hierarchy" "By Year" "By Year and Month" "By Year, Month and Day" "All Photos - Single Folder" "Unassigned Photos Only")
readonly VERSION_OPTIONS=("Originals Only" "Edited Versions Where Available" "Originals and Edited Versions")
readonly MEDIA_OPTIONS=("Photos and Videos" "Photos Only" "Videos Only")
readonly SETTINGS_OPTIONS=("Download Missing iCloud Originals" "Incremental Export")

# Application paths
SCRIPT_DIRECTORY=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)
MODULE_DIRECTORY="$SCRIPT_DIRECTORY/modules"
readonly APPLICATION_DIRECTORY="$HOME/Library/Application Support/$APPLICATION_NAME"
readonly LOCK_PATH="$APPLICATION_DIRECTORY/Export.lock"
readonly BIN_DIRECTORY="$HOME/.local/bin"
readonly UV="$BIN_DIRECTORY/uv"
readonly OSXPHOTOS="$BIN_DIRECTORY/osxphotos"

# Load modules
source "$MODULE_DIRECTORY/DialogUtils.sh"
source "$MODULE_DIRECTORY/PathUtils.sh"
source "$MODULE_DIRECTORY/SessionUtils.sh"
source "$MODULE_DIRECTORY/LoggingUtils.sh"
source "$MODULE_DIRECTORY/ProcessUtils.sh"

# Validate an option against its allowed values
validate_option() {
    local value="$1" option
    shift
    for option in "$@"; do
        if [[ "$value" == "$option" ]]; then
            return 0
        fi
    done
    return 1
}

# Save application-specific session settings
write_session() {
    local state="$1" updated
    updated=$(/bin/date '+%Y-%m-%d %H:%M:%S %z')
    write_json_session "$SESSION" started_at "$STARTED" last_run "$updated" status "$state" \
        destination "$DESTINATION" organisation "$EXPORT_ORGANISATION" \
        versions "$EXPORT_VERSION" media "$EXPORT_MEDIA" \
        download_missing "$CLOUD_STATUS" incremental_export "$UPDATE_STATUS" \
        operation "$OPERATION" previous_run "$PREVIOUS_RUN"
}

# Finalise export session
finish() {
    local rc=$? elapsed
    trap - EXIT INT TERM HUP
    set +e
    elapsed=$(( $(date +%s) - START_SECONDS ))
    if [ "$rc" -eq 130 ] || [ "$rc" -eq 143 ] || [ "$rc" -eq 129 ]; then
        FINAL_STATUS=INTERRUPTED
    fi
    if ! write_session "$FINAL_STATUS"; then
        echo 'WARNING: Could not save final session status.' | tee -a "$PROGRESS_LOG" "$AUDIT_LOG"
    fi
    {
        echo
        echo '========================================'
        echo 'EXPORT SESSION SUMMARY'
        echo '========================================'
        echo "Started: $STARTED"
        echo "Finished: $(date '+%Y-%m-%d %H:%M:%S %z')"
        printf 'Duration: %02d:%02d:%02d\n' "$((elapsed/3600))" "$((elapsed%3600/60))" "$((elapsed%60))"
        echo "Status: $FINAL_STATUS"
        echo "Exit status: $rc"
        if [ -n "${SUMMARY:-}" ]; then
            echo "$SUMMARY"
        fi
        if [ ! -s "$REPORT" ]; then
            echo 'CSV report unavailable or incomplete.'
        fi
        echo
        echo "Session file: $SESSION"
        echo "Audit log: $AUDIT_LOG"
        echo "Progress log: $PROGRESS_LOG"
        echo "CSV report: $REPORT"
    } | tee -a "$PROGRESS_LOG" "$AUDIT_LOG"
    exit "$rc"
}


# Run export
# Run the existing export engine with timestamped readable output
run_export() (
    set -e
    echo '========================================'
    echo 'APPLE PHOTOS EXPORT'
    echo '========================================'
    echo "Started: $STARTED"
    echo "Operation: $OPERATION"
    echo "Previous run: $PREVIOUS_RUN"
    echo "Destination: $DESTINATION"
    echo "Organisation: $EXPORT_ORGANISATION"
    echo "Versions: $EXPORT_VERSION"
    echo "Media Type: $EXPORT_MEDIA"
    echo "iCloud Downloads: $CLOUD_STATUS"
    echo "Incremental Export: $UPDATE_STATUS"
    echo
    echo "Session file: $SESSION"
    echo "Audit log: $AUDIT_LOG"
    echo "Progress log: $PROGRESS_LOG"
    echo "Export report: $REPORT"
    echo
    echo 'Checking OSXPhotos installation...'
    if [ ! -x "$OSXPHOTOS" ]; then
        echo 'Installing OSXPhotos...'
        if [ ! -x "$UV" ]; then
            echo 'Installing UV package manager...'
            /usr/bin/curl -LsSf https://astral.sh/uv/install.sh | env UV_INSTALL_DIR="$BIN_DIRECTORY" /bin/sh
        fi
        export UV_TOOL_BIN_DIR="$BIN_DIRECTORY"
        "$UV" tool install --python "$PYTHON_VERSION" osxphotos
    fi
    "$OSXPHOTOS" --version
    echo
    echo 'STARTING PHOTO EXPORT'
    echo 'Press Control+C to stop the export.'
    echo
    export PYTHONUNBUFFERED=1
    export NO_COLOR=1
    /usr/bin/caffeinate -dims "$OSXPHOTOS" export "$DESTINATION" "${EXPORT_ARGUMENTS[@]}" --verbose --verbose --timestamp --no-progress --theme plain --report "$REPORT"
)

# ============================================================
# Main execution
# ============================================================

# Initialise application
if ! create_directory "$APPLICATION_DIRECTORY"; then
    show_error "$APPLICATION_NAME" "Unable to create application folder."
    exit 1
fi
if ! check_json_support; then
    show_error "$APPLICATION_NAME" "Unable to initialise JSON session support."
    exit 1
fi

# Acquire lock before reading or changing session settings
# The child inherits the lock descriptor for the entire operation.
if [[ "${1:-}" != "--locked" ]]; then
    set +e
    run_with_lock "$LOCK_PATH" /bin/bash "$SCRIPT_DIRECTORY/ApplePhotosExport.sh" --locked
    LOCK_RESULT=$?
    set -e
    if [[ "$LOCK_RESULT" -eq 75 ]]; then
        show_error "$APPLICATION_NAME" "An export is already running, or its lock could not be acquired. Check Terminal before starting another export."
    fi
    exit "$LOCK_RESULT"
fi

# Select destination
DESTINATION=$(select_folder "Select the photo export destination:") || exit 0
LOG_DIRECTORY="${DESTINATION%/}/$LOG_FOLDER_NAME/"
SESSION="${LOG_DIRECTORY}$SESSION_FILE_NAME"
if ! validate_writable_directory "$DESTINATION" || ! create_directory "$LOG_DIRECTORY" || ! validate_writable_directory "$LOG_DIRECTORY"; then
    show_error "$APPLICATION_NAME" "Destination folder error. Select a writable destination."
    exit 1
fi

# Initialise session settings
RESUME_EXPORT=false
OPERATION="New Export"
PREVIOUS_RUN="None"
SAVED_SESSION_AVAILABLE=false

# Read the previous session
if [[ -f "$SESSION" ]]; then
    if SAVED_ORGANISATION=$(read_session_value "$SESSION" organisation) &&
        SAVED_VERSION=$(read_session_value "$SESSION" versions) &&
        SAVED_MEDIA=$(read_session_value "$SESSION" media) &&
        SAVED_CLOUD=$(read_session_value "$SESSION" download_missing) &&
        SAVED_UPDATE=$(read_session_value "$SESSION" incremental_export) &&
        SAVED_STATUS=$(read_session_value "$SESSION" status) &&
        SAVED_STARTED=$(read_session_value "$SESSION" started_at) &&
        SAVED_LAST_RUN=$(read_session_value "$SESSION" last_run) &&
        validate_option "$SAVED_ORGANISATION" "${ORGANISATION_OPTIONS[@]}" &&
        validate_option "$SAVED_VERSION" "${VERSION_OPTIONS[@]}" &&
        validate_option "$SAVED_MEDIA" "${MEDIA_OPTIONS[@]}" &&
        validate_option "$SAVED_CLOUD" Enabled Disabled &&
        validate_option "$SAVED_UPDATE" Enabled Disabled; then
        SAVED_SESSION_AVAILABLE=true
    else
        CHOICE=$(show_dialog "$APPLICATION_NAME" $'The previous export session could not be read or contains invalid settings.\n\nStart a new export configuration?' "New Export" Cancel "New Export") || exit 0
    fi
fi

# Offer to resume the previous export
if [[ "$SAVED_SESSION_AVAILABLE" == true ]]; then
    if [[ "$SAVED_STATUS" == RUNNING ]]; then
        SAVED_STATUS="INTERRUPTED (previous run did not record an end)"
    fi
    SESSION_SUMMARY=$(printf 'Previous export detected\n\nLast started: %s\nLast updated: %s\nStatus: %s\n\nOrganisation: %s\nVersions: %s\nMedia: %s\niCloud downloads: %s\nIncremental export: %s\n\nDestination:\n%s' "$SAVED_STARTED" "$SAVED_LAST_RUN" "$SAVED_STATUS" "$SAVED_ORGANISATION" "$SAVED_VERSION" "$SAVED_MEDIA" "$SAVED_CLOUD" "$SAVED_UPDATE" "$DESTINATION")
    if [[ "$SAVED_UPDATE" == Disabled ]]; then
        SESSION_SUMMARY+=$'\n\nResume enables incremental export to avoid re-exporting unchanged files.'
    fi
    CHOICE=$(show_dialog "$APPLICATION_NAME" "$SESSION_SUMMARY" "Resume Export" Cancel "New Export" "Resume Export") || exit 0
    if [[ "$CHOICE" == "Resume Export" ]]; then
        RESUME_EXPORT=true
        OPERATION="Resume Export"
        PREVIOUS_RUN="$SAVED_STARTED"
        EXPORT_ORGANISATION="$SAVED_ORGANISATION"
        EXPORT_VERSION="$SAVED_VERSION"
        EXPORT_MEDIA="$SAVED_MEDIA"
        CLOUD_STATUS="$SAVED_CLOUD"
        UPDATE_STATUS=Enabled
    fi
fi

# Configure a new export
if [[ "$RESUME_EXPORT" == false ]]; then
    EXPORT_ORGANISATION=$(select_options "$APPLICATION_NAME" "Select export organisation:" single 1 "${ORGANISATION_OPTIONS[@]}") || exit 0
    EXPORT_VERSION=$(select_options "$APPLICATION_NAME" "Select photograph and video versions:" single 1 "${VERSION_OPTIONS[@]}") || exit 0
    EXPORT_MEDIA=$(select_options "$APPLICATION_NAME" "Select media type:" single 1 "${MEDIA_OPTIONS[@]}") || exit 0
    SELECTED_SETTINGS=$(select_options "$APPLICATION_NAME" "Select additional export settings. Hold Command to select multiple options:" multiple 2 "${SETTINGS_OPTIONS[@]}") || exit 0
    CLOUD_STATUS=Disabled
    UPDATE_STATUS=Disabled
    while IFS= read -r SETTING; do
        case "$SETTING" in
            "Download Missing iCloud Originals") CLOUD_STATUS=Enabled ;;
            "Incremental Export") UPDATE_STATUS=Enabled ;;
        esac
    done <<< "$SELECTED_SETTINGS"
fi

# Build export arguments
EXPORT_ARGUMENTS=()
case "$EXPORT_ORGANISATION" in
    "By Album") EXPORT_ARGUMENTS+=(--directory '{album}' --in-album) ;;
    "Preserve Folder and Album Hierarchy") EXPORT_ARGUMENTS+=(--directory '{folder_album}' --in-album) ;;
    "By Year") EXPORT_ARGUMENTS+=(--directory '{created.year}') ;;
    "By Year and Month") EXPORT_ARGUMENTS+=(--directory '{created.year}/{created.mm}') ;;
    "By Year, Month and Day") EXPORT_ARGUMENTS+=(--directory '{created.year}/{created.mm}/{created.dd}') ;;
    "Unassigned Photos Only") EXPORT_ARGUMENTS+=(--not-in-album) ;;
esac
case "$EXPORT_VERSION" in
    "Originals Only") EXPORT_ARGUMENTS+=(--skip-edited) ;;
    "Edited Versions Where Available") EXPORT_ARGUMENTS+=(--skip-original-if-edited) ;;
esac
case "$EXPORT_MEDIA" in
    "Photos Only") EXPORT_ARGUMENTS+=(--only-photos --skip-live) ;;
    "Videos Only") EXPORT_ARGUMENTS+=(--only-movies) ;;
esac
if [[ "$CLOUD_STATUS" == Enabled ]]; then
    EXPORT_ARGUMENTS+=(--download-missing --use-photokit)
fi
if [[ "$UPDATE_STATUS" == Enabled ]]; then
    EXPORT_ARGUMENTS+=(--update)
fi

# Display export summary for new operations
if [[ "$RESUME_EXPORT" == false ]]; then
    EXPORT_SUMMARY=$(printf 'Export Organisation: %s\nExport Versions: %s\nMedia Type: %s\niCloud Downloads: %s\nIncremental Export: %s\n\nDestination:\n%s' "$EXPORT_ORGANISATION" "$EXPORT_VERSION" "$EXPORT_MEDIA" "$CLOUD_STATUS" "$UPDATE_STATUS" "$DESTINATION")
    if [[ "$SAVED_SESSION_AVAILABLE" == true && "$EXPORT_ORGANISATION" != "$SAVED_ORGANISATION" ]]; then
        EXPORT_SUMMARY+=$'\n\nWARNING: The previous export used a different folder organisation. Existing exported files will remain in the destination.'
    fi
    CHOICE=$(show_dialog "$APPLICATION_NAME" "$EXPORT_SUMMARY" "Start Export" Cancel "Start Export") || exit 0
fi

# Validate destination again before starting
if ! validate_writable_directory "$DESTINATION" || ! validate_writable_directory "$LOG_DIRECTORY"; then
    echo 'ERROR: Destination unavailable. Reconnect the drive and retry.'
    exit 1
fi

# Log filenames and timestamps
DATE_STAMP=$(get_log_timestamp)
DATE_STAMP="${DATE_STAMP}_$$"
STARTED=$(date '+%Y-%m-%d %H:%M:%S %z')
START_SECONDS=$(date +%s)
PROGRESS_LOG="${LOG_DIRECTORY}ExportProgress_$DATE_STAMP.txt"
AUDIT_LOG="${LOG_DIRECTORY}ExportAudit_$DATE_STAMP.txt"
REPORT="${LOG_DIRECTORY}ExportReport_$DATE_STAMP.csv"


# Prepare logs and session status
: > "$PROGRESS_LOG"
: > "$AUDIT_LOG"
if ! write_session RUNNING; then
    echo 'ERROR: Unable to save export session.' | tee -a "$PROGRESS_LOG" "$AUDIT_LOG"
    exit 1
fi
FINAL_STATUS=FAILED


# Error and interruption handling
trap finish EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
trap 'exit 129' HUP


# Permanent diagnostic and audit logging
AUDIT_PATTERN='exported|exporting|copied|updated|skipped|missing|error|failed|warning|processed:|elapsed time:|^started:|^operation:|^previous run:|^destination:|^organisation:|^versions:|^media type:|^icloud downloads:|^incremental export:|^checking|^installing|^starting|^apple photos export|^===='
set +e
run_export 2>&1 | /usr/bin/tee -a "$PROGRESS_LOG" | filter_audit "$AUDIT_LOG" "$AUDIT_PATTERN"
PIPE_RESULTS=("${PIPESTATUS[@]}")
set -e

# Check export and logging results
EXPORT_RC=${PIPE_RESULTS[0]}
if [ "$EXPORT_RC" -eq 130 ] || [ "$EXPORT_RC" -eq 143 ] || [ "$EXPORT_RC" -eq 129 ]; then
    exit "$EXPORT_RC"
fi
if [ "${PIPE_RESULTS[1]}" -ne 0 ] || [ "${PIPE_RESULTS[2]}" -ne 0 ]; then
    echo 'ERROR: Log writing failed.'
    exit 1
fi
if [ "$EXPORT_RC" -ne 0 ]; then
    exit "$EXPORT_RC"
fi

# Use the native summary, not a guessed count or exit code alone.
SUMMARY=$(/usr/bin/grep -E 'Processed:.*missing:.*error:' "$PROGRESS_LOG" | /usr/bin/tail -n 1 || true)
if [ -n "$SUMMARY" ]; then
    if printf '%s\n' "$SUMMARY" | /usr/bin/grep -Eq 'missing: [1-9][0-9]*|error: [1-9][0-9]*'; then
        FINAL_STATUS='COMPLETED WITH ERRORS'
    elif printf '%s\n' "$SUMMARY" | /usr/bin/grep -Eq 'missing: 0, error: 0([^0-9]|$)' && [ -s "$REPORT" ]; then
        FINAL_STATUS=COMPLETED
    else
        FINAL_STATUS='FINISHED - CHECK REPORT'
    fi
else
    FINAL_STATUS='FINISHED - CHECK REPORT'
fi
exit 0

