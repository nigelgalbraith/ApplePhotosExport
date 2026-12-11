#!/bin/bash

# ============================================================
# Application:  FileFolderCopy
# Description:  Copy multiple files and folders to one destination.
# ============================================================

# FEATURES
#   Native macOS file and folder selection.
#   Multiple source locations and one destination.
#   Preserves selected folder names and internal hierarchy.
#   Optional resume using saved JSON session settings.
#   Live Terminal progress, audit logs and sleep prevention.
#   Never removes source files or synchronises destination deletions.
#
# REQUIREMENTS
#   macOS with rsync, caffeinate, osascript and Perl JSON::PP.
#   Writable destination with sufficient storage.
#
# RUN APPLICATION
#   /bin/bash FileFolderCopy.sh
#
# STOP AND RESTART
#   Press Control+C in Terminal. Run again and select the same
#   destination, then Resume Copy. Completed files are retained.
# ============================================================

# Shell configuration
set -e
set -o pipefail
umask 077

# Application configuration
readonly APPLICATION_NAME="FileFolderCopy"
readonly LOG_FOLDER_NAME="CopyLogs"
readonly SESSION_FILE_NAME="CopySession.json"
readonly COPY_OPTIONS=("Skip Existing Files" "Update Changed Files" "Overwrite Existing Files")
readonly RSYNC="/usr/bin/rsync"

# Application paths
SCRIPT_DIRECTORY=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)
readonly MODULE_DIRECTORY="$SCRIPT_DIRECTORY/modules"
readonly APPLICATION_DIRECTORY="$HOME/Library/Application Support/$APPLICATION_NAME"
readonly LOCK_PATH="$APPLICATION_DIRECTORY/Copy.lock"

# Load modules
source "$MODULE_DIRECTORY/DialogUtils.sh"
source "$MODULE_DIRECTORY/PathUtils.sh"
source "$MODULE_DIRECTORY/SessionUtils.sh"
source "$MODULE_DIRECTORY/LoggingUtils.sh"
source "$MODULE_DIRECTORY/ProcessUtils.sh"

# Validate copy mode
validate_copy_mode() {
    case "$1" in
        "Skip Existing Files"|"Update Changed Files"|"Overwrite Existing Files") return 0 ;;
        *) return 1 ;;
    esac
}

# Validate source and target paths; print the canonical source
validate_source() {
    local source="$1" destination="$2" target existing resolved name other other_name name_key other_key
    shift 2
    source="${source%/}"
    [[ -n "$source" && ! -L "$source" ]] || return 1
    resolved=$(resolve_existing_path "$source") || return 1
    [[ "$resolved" != / && -r "$resolved" ]] || return 1
    [[ -f "$resolved" || -d "$resolved" ]] || return 1
    name="${resolved##*/}"
    name_key=$(normalise_path_name "$name") || return 1
    [[ "$name_key" != copylogs ]] || return 1
    if paths_overlap "$resolved" "$destination"; then return 1; fi
    target="$destination/$name"
    [[ ! -L "$target" ]] || return 1
    if [[ -e "$target" ]]; then
        existing=$(resolve_existing_path "$target") || return 1
        if paths_overlap "$resolved" "$existing"; then return 1; fi
        if [[ "$resolved" -ef "$target" ]]; then return 1; fi
        if [[ -d "$resolved" && ! -d "$target" ]] || [[ -f "$resolved" && ! -f "$target" ]]; then return 1; fi
    fi
    for other in "$@"; do
        if paths_overlap "$resolved" "$other"; then return 1; fi
        if [[ "$resolved" -ef "$other" ]]; then return 1; fi
        other_name="${other##*/}"
        other_key=$(normalise_path_name "$other_name") || return 1
        if [[ "$name_key" == "$other_key" ]]; then return 1; fi
        if [[ -e "$target" && -e "$destination/$other_name" && "$target" -ef "$destination/$other_name" ]]; then return 1; fi
    done
    printf '%s' "$resolved"
}

# Save session with numbered source fields (compatible with shared JSON utility)
write_session() {
    local state="$1" updated index=0 source
    local fields=()
    updated=$(/bin/date '+%Y-%m-%d %H:%M:%S %z')
    for source in "${SOURCES[@]}"; do
        fields+=("source_$index" "$source")
        index=$((index + 1))
    done
    write_json_session "$SESSION" started_at "$STARTED" last_run "$updated" status "$state" \
        destination "$DESTINATION" copy_mode "$COPY_MODE" source_count "$index" "${fields[@]}"
}

# Finalise copy session
finish() {
    local rc=$? elapsed
    trap - EXIT INT TERM HUP
    set +e
    elapsed=$(( $(date +%s) - START_SECONDS ))
    case "$rc" in 129|130|143) FINAL_STATUS=INTERRUPTED ;; esac
    if ! write_session "$FINAL_STATUS"; then
        echo 'ERROR: Could not save final session status.' | tee -a "$PROGRESS_LOG" "$AUDIT_LOG"
        if [[ "$rc" -eq 0 ]]; then rc=1; fi
    fi
    {
        echo
        echo '========================================'
        echo 'COPY SESSION SUMMARY'
        echo '========================================'
        echo "Started: $STARTED"
        echo "Finished: $(date '+%Y-%m-%d %H:%M:%S %z')"
        printf 'Duration: %02d:%02d:%02d\n' "$((elapsed/3600))" "$((elapsed%3600/60))" "$((elapsed%60))"
        echo "Status: $FINAL_STATUS"
        echo "Exit status: $rc"
        echo "Session file: $SESSION"
        echo "Audit log: $AUDIT_LOG"
        echo "Progress log: $PROGRESS_LOG"
    } | tee -a "$PROGRESS_LOG" "$AUDIT_LOG"
    if [[ $? -ne 0 && "$rc" -eq 0 ]]; then rc=1; fi
    exit "$rc"
}

# Execute copies sequentially and stop at the first failed source
run_copy() {
    local source rc
    echo '========================================'
    echo 'FILE AND FOLDER COPY'
    echo '========================================'
    echo "Started: $STARTED"
    echo "Destination: $DESTINATION"
    echo "Copy mode: $COPY_MODE"
    echo 'Press Control+C to stop the copy.'
    for source in "${SOURCES[@]}"; do
        echo "Copying: $source"
        if ! validate_writable_directory "$DESTINATION"; then
            echo 'ERROR: Destination unavailable.'
            return 1
        fi
        if ! validate_source "$source" "$DESTINATION" >/dev/null; then
            echo 'ERROR: Source or target is no longer safe.'
            return 1
        fi
        if ! validate_copy_tree "$source" "$DESTINATION/${source##*/}"; then
            echo "ERROR: Incompatible or unsafe destination entries."
            return 1
        fi
        /usr/bin/caffeinate -dims "$RSYNC" "${COPY_ARGUMENTS[@]}" -- "$source" "$DESTINATION/"
        rc=$?
        if [[ "$rc" -ne 0 ]]; then
            echo "ERROR: rsync exited with status $rc"
            return "$rc"
        fi
        echo "Completed source: $source"
    done
}

# ============================================================
# Main execution
# ============================================================

# Initialise application
if [[ "$(uname -s)" != Darwin ]]; then
    echo 'ERROR: FileFolderCopy requires macOS.' >&2
    exit 1
fi
if ! create_directory "$APPLICATION_DIRECTORY" || ! check_json_support || [[ ! -x "$RSYNC" || ! -x /usr/bin/caffeinate || ! -x /usr/bin/osascript ]]; then
    show_error "$APPLICATION_NAME" "Unable to initialise required macOS utilities."
    exit 1
fi

# Acquire lock before selecting or changing session settings
if [[ "${1:-}" != --locked ]]; then
    set +e
    run_with_lock "$LOCK_PATH" /bin/bash "$SCRIPT_DIRECTORY/FileFolderCopy.sh" --locked
    LOCK_RESULT=$?
    set -e
    if [[ "$LOCK_RESULT" -eq 75 ]]; then show_error "$APPLICATION_NAME" "A copy is already running, or its lock could not be acquired."; fi
    exit "$LOCK_RESULT"
fi

# Select destination
SELECTED_DESTINATION=$(select_paths destination "Select the copy destination:") || exit 0
if [[ "$SELECTED_DESTINATION" == *$'\n'* ]]; then
    show_error "$APPLICATION_NAME" "Select only one destination folder."
    exit 1
fi
DESTINATION=$(resolve_existing_path "$SELECTED_DESTINATION") || exit 1
if [[ "$DESTINATION" == / ]] || ! validate_writable_directory "$DESTINATION"; then
    show_error "$APPLICATION_NAME" "Select a writable destination other than the filesystem root."
    exit 1
fi
LOG_DIRECTORY="$DESTINATION/$LOG_FOLDER_NAME"
SESSION="$LOG_DIRECTORY/$SESSION_FILE_NAME"
if [[ -L "$LOG_DIRECTORY" || -L "$SESSION" ]] || ! create_directory "$LOG_DIRECTORY" || ! validate_writable_directory "$LOG_DIRECTORY"; then
    show_error "$APPLICATION_NAME" "Invalid or unsafe log directory."
    exit 1
fi

# Initialise session settings
SOURCES=()
RESUME_COPY=false
COPY_MODE=""
if [[ -f "$SESSION" ]]; then
    CHOICE=$(show_dialog "$APPLICATION_NAME" "A previous copy session exists. Resume the saved sources and copy mode?" "Resume Copy" Cancel "New Copy" "Resume Copy") || exit 0
    if [[ "$CHOICE" == "Resume Copy" ]]; then
        RESUME_COPY=true
        SAVED_DESTINATION=$(read_session_value "$SESSION" destination) || exit 1
        COPY_MODE=$(read_session_value "$SESSION" copy_mode) || exit 1
        SOURCE_COUNT=$(read_session_value "$SESSION" source_count) || exit 1
        if [[ "$SAVED_DESTINATION" != "$DESTINATION" || ! "$SOURCE_COUNT" =~ ^[1-9][0-9]{0,4}$ ]] || ! validate_copy_mode "$COPY_MODE"; then
            show_error "$APPLICATION_NAME" "Invalid previous session. Choose New Copy instead."
            exit 1
        fi
        for ((INDEX=0; INDEX<SOURCE_COUNT; INDEX++)); do
            SOURCE=$(read_session_value "$SESSION" "source_$INDEX") || exit 1
            if ! VALID_SOURCE=$(validate_source "$SOURCE" "$DESTINATION" "${SOURCES[@]}"); then
                show_error "$APPLICATION_NAME" "Saved source unavailable or unsafe: $SOURCE"
                exit 1
            fi
            SOURCES+=("$VALID_SOURCE")
        done
    fi
fi

# Select sources for new copies
if [[ "$RESUME_COPY" == false ]]; then
    while true; do
        CHOICE=$(select_options "$APPLICATION_NAME" "Select an operation (${#SOURCES[@]} sources selected):" single 1 "Add Files" "Add Folders" "View Selected Sources" "Remove Selected Sources" Continue) || exit 0
        case "$CHOICE" in
            "Add Files"|"Add Folders")
                if [[ "$CHOICE" == "Add Files" ]]; then SELECTION_TYPE=files; else SELECTION_TYPE=folders; fi
                if SELECTED=$(select_paths "$SELECTION_TYPE" "Select source $SELECTION_TYPE:"); then
                    while IFS= read -r SOURCE; do
                        [[ -n "$SOURCE" ]] || continue
                        if VALID_SOURCE=$(validate_source "$SOURCE" "$DESTINATION" "${SOURCES[@]}"); then
                            SOURCES+=("$VALID_SOURCE")
                        else
                            show_error "$APPLICATION_NAME" "Source unavailable, overlapping, duplicate, or conflicting: $SOURCE"
                        fi
                    done <<< "$SELECTED"
                fi
                ;;
            "View Selected Sources")
                if [[ ${#SOURCES[@]} -gt 0 ]]; then
                    SOURCE_SUMMARY=$(printf '%s\n' "${SOURCES[@]}")
                    show_dialog "$APPLICATION_NAME" "$SOURCE_SUMMARY" OK OK >/dev/null || true
                else
                    show_error "$APPLICATION_NAME" "No sources selected."
                fi
                ;;
            "Remove Selected Sources")
                if [[ ${#SOURCES[@]} -gt 0 ]]; then
                    if REMOVE=$(select_options "$APPLICATION_NAME" "Select a source to remove:" single 1 "${SOURCES[@]}"); then
                        REMAINING=()
                        for SOURCE in "${SOURCES[@]}"; do
                            if [[ "$SOURCE" != "$REMOVE" ]]; then REMAINING+=("$SOURCE"); fi
                        done
                        SOURCES=("${REMAINING[@]}")
                    fi
                fi
                ;;
            Continue)
                if [[ ${#SOURCES[@]} -gt 0 ]]; then break; fi
                show_error "$APPLICATION_NAME" "Select at least one source."
                ;;
        esac
    done
    COPY_MODE=$(select_options "$APPLICATION_NAME" "Select copy mode:" single 1 "${COPY_OPTIONS[@]}") || exit 0
fi

# Configure copy arguments
COPY_ARGUMENTS=(-a --no-owner --no-group --no-devices --no-specials --progress --itemize-changes --stats)
case "$COPY_MODE" in
    "Skip Existing Files") COPY_ARGUMENTS+=(--ignore-existing) ;;
    "Update Changed Files") ;;
    "Overwrite Existing Files") COPY_ARGUMENTS+=(--ignore-times) ;;
    *) exit 1 ;;
esac

# Display confirmation summary
SOURCE_SUMMARY=$(printf '%s\n' "${SOURCES[@]}")
COPY_SUMMARY=$(printf 'Copy mode: %s\n\nDestination:\n%s\n\nSources:\n%s' "$COPY_MODE" "$DESTINATION" "$SOURCE_SUMMARY")
CHOICE=$(show_dialog "$APPLICATION_NAME" "$COPY_SUMMARY" "Start Copy" Cancel "Start Copy") || exit 0
[[ "$CHOICE" == "Start Copy" ]] || exit 0

# Validate all sources again before starting
CHECKED=()
for SOURCE in "${SOURCES[@]}"; do
    if ! VALID_SOURCE=$(validate_source "$SOURCE" "$DESTINATION" "${CHECKED[@]}"); then
        show_error "$APPLICATION_NAME" "Source or target is no longer safe: $SOURCE"
        exit 1
    fi
    if ! validate_copy_tree "$VALID_SOURCE" "$DESTINATION/${VALID_SOURCE##*/}"; then
        show_error "$APPLICATION_NAME" "An unsafe or incompatible entry exists under: $VALID_SOURCE. See Terminal for details."
        exit 1
    fi
    CHECKED+=("$VALID_SOURCE")
done
if [[ -L "$LOG_DIRECTORY" || -L "$SESSION" ]] || ! validate_writable_directory "$LOG_DIRECTORY"; then exit 1; fi

# Log filenames and timestamps
DATE_STAMP=$(get_log_timestamp)
DATE_STAMP="${DATE_STAMP}_$$"
STARTED=$(date '+%Y-%m-%d %H:%M:%S %z')
START_SECONDS=$(date +%s)
PROGRESS_LOG="$LOG_DIRECTORY/CopyProgress_$DATE_STAMP.txt"
AUDIT_LOG="$LOG_DIRECTORY/CopyAudit_$DATE_STAMP.txt"
(set -o noclobber; : > "$PROGRESS_LOG"; : > "$AUDIT_LOG")
write_session RUNNING
FINAL_STATUS=FAILED

# Error and interruption handling
trap finish EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
trap 'exit 129' HUP

# Permanent diagnostic and audit logging
AUDIT_PATTERN='^copying:|^completed source:|^started:|^destination:|^copy mode:|^====|^file and folder copy|error|failed|warning|^[<>ch.][fdlsD][^ ]* |^number of |^total |^sent |^received '
set +e
run_copy 2>&1 | /usr/bin/tee -a "$PROGRESS_LOG" | filter_audit "$AUDIT_LOG" "$AUDIT_PATTERN"
PIPE_RESULTS=("${PIPESTATUS[@]}")
set -e

# Check copy and logging results
COPY_RC=${PIPE_RESULTS[0]}
case "$COPY_RC" in 129|130|143) exit "$COPY_RC" ;; esac
if [[ "${PIPE_RESULTS[1]}" -ne 0 || "${PIPE_RESULTS[2]}" -ne 0 ]]; then
    echo 'ERROR: Log writing failed.'
    exit 1
fi
if [[ "$COPY_RC" -ne 0 ]]; then exit "$COPY_RC"; fi
FINAL_STATUS=COMPLETED
exit 0
