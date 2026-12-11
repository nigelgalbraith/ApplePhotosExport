#!/bin/bash

# ============================================================
# Module:       DialogUtils
# Description:  Native macOS selection and message dialogs.
# ============================================================

# Select folder
select_folder() {
    /usr/bin/osascript - "$1" <<'APPLESCRIPT'
on run argv
    set selectedFolder to choose folder with prompt (item 1 of argv)
    return POSIX path of selectedFolder
end run
APPLESCRIPT
}

# Select one or more options; output one option per line
select_options() {
    /usr/bin/osascript - "$@" <<'APPLESCRIPT'
on run argv
    set dialogTitle to item 1 of argv
    set dialogPrompt to item 2 of argv
    set selectionMode to item 3 of argv
    set defaultCount to (item 4 of argv) as integer
    set optionList to items 5 thru -1 of argv
    set defaults to items 1 thru defaultCount of optionList
    if selectionMode is "multiple" then
        set selectedItems to choose from list optionList with title dialogTitle with prompt dialogPrompt default items defaults OK button name "Continue" cancel button name "Cancel" with multiple selections allowed and empty selection allowed
    else
        set selectedItems to choose from list optionList with title dialogTitle with prompt dialogPrompt default items defaults OK button name "Continue" cancel button name "Cancel"
    end if
    if selectedItems is false then error number -128
    set AppleScript's text item delimiters to linefeed
    return selectedItems as text
end run
APPLESCRIPT
}

# Display a dialog and return the selected button
show_dialog() {
    /usr/bin/osascript - "$@" <<'APPLESCRIPT'
on run argv
    set dialogTitle to item 1 of argv
    set dialogMessage to item 2 of argv
    set defaultButton to item 3 of argv
    set buttonList to items 4 thru -1 of argv
    if buttonList contains "Cancel" then
        set resultDialog to display dialog dialogMessage with title dialogTitle buttons buttonList default button defaultButton cancel button "Cancel"
    else
        set resultDialog to display dialog dialogMessage with title dialogTitle buttons buttonList default button defaultButton
    end if
    return button returned of resultDialog
end run
APPLESCRIPT
}

# Display an error message
show_error() {
    /usr/bin/osascript - "$1" "$2" <<'APPLESCRIPT'
on run argv
    display dialog (item 2 of argv) with title (item 1 of argv) buttons {"OK"} default button "OK"
end run
APPLESCRIPT
}

# Select multiple files or folders; return one path per line
select_paths() {
    /usr/bin/osascript - "$1" "$2" <<'APPLESCRIPT'
on run argv
    set selectionType to item 1 of argv
    set dialogPrompt to item 2 of argv
    if selectionType is "files" then
        set selectedItems to choose file with prompt dialogPrompt with multiple selections allowed
    else if selectionType is "destination" then
        set selectedItems to {(choose folder with prompt dialogPrompt)}
    else
        set selectedItems to choose folder with prompt dialogPrompt with multiple selections allowed
    end if
    set selectedPaths to {}
    repeat with selectedItem in selectedItems
        set selectedPath to POSIX path of (contents of selectedItem)
        if selectedPath contains linefeed or selectedPath contains return then error "Paths containing line breaks are not supported."
        set end of selectedPaths to selectedPath
    end repeat
    set AppleScript's text item delimiters to linefeed
    return selectedPaths as text
end run
APPLESCRIPT
}
