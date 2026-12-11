# ============================================================
# Module:       DialogUtils
# Description:  Native macOS dialogs.
# ============================================================

import subprocess


class Cancelled(Exception):
    pass


def run_dialog(script, arguments):
    result = subprocess.run(['/usr/bin/osascript', '-', *arguments], input=script, text=True, capture_output=True)
    if result.returncode:
        if '(-128)' in result.stderr:
            raise Cancelled()
        raise RuntimeError(result.stderr.strip())
    return result.stdout.rstrip('\n')


def select_folder(prompt):
    script = """on run argv
    set selectedFolder to choose folder with prompt (item 1 of argv)
    return POSIX path of selectedFolder
end run"""
    result = run_dialog(script, [prompt])
    return result


def select_options(title, prompt, mode, default_count, options):
    script = """on run argv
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
end run"""
    result = run_dialog(script, [title, prompt, mode, str(default_count), *options])
    return result.splitlines() if mode == "multiple" else result


def show_dialog(title, message, default, buttons):
    script = """on run argv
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
end run"""
    result = run_dialog(script, [title, message, default, *buttons])
    return result


def show_error(title, message):
    script = """on run argv
    display dialog (item 2 of argv) with title (item 1 of argv) buttons {"OK"} default button "OK"
end run"""
    result = run_dialog(script, [title, message])
    return result


def select_paths(kind, prompt):
    script = """on run argv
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
end run"""
    result = run_dialog(script, [kind, prompt])
    return result.splitlines()
