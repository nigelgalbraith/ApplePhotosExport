
#!/usr/bin/env python3
"""
dialog_utils.py

Native macOS file selection, folder selection, option selection,
confirmation and error dialogs.
"""

import subprocess


# ---------------------------------------------------------------------
# CONSTANTS
# ---------------------------------------------------------------------

OSASCRIPT          = "/usr/bin/osascript"
CANCELLATION_CODE  = "(-128)"
PROCESS_ENCODING   = "utf-8"

SELECTION_MODES = (
    "single",
    "multiple",
)

PATH_SELECTION_TYPES = (
    "files",
    "folders",
    "destination",
)


# ---------------------------------------------------------------------
# EXCEPTIONS
# ---------------------------------------------------------------------

class Cancelled(Exception):
    """Indicate that the user cancelled a native dialog."""
    pass


# ---------------------------------------------------------------------
# DIALOG EXECUTION
# ---------------------------------------------------------------------

def run_dialog(script: str, arguments: list[str]) -> str:
    """Execute an AppleScript dialog and translate cancellation."""
    command = [OSASCRIPT, "-", *arguments]
    result = subprocess.run(
        command,
        input=script,
        text=True,
        encoding=PROCESS_ENCODING,
        capture_output=True,
    )
    if result.returncode != 0:
        if CANCELLATION_CODE in result.stderr:
            raise Cancelled()
        message = result.stderr.strip()
        raise RuntimeError(message)
    output = result.stdout.rstrip("\n")
    return output


# ---------------------------------------------------------------------
# FOLDER SELECTION
# ---------------------------------------------------------------------

def select_folder(prompt: str) -> str:
    """Prompt for one destination folder."""
    script = """
on run argv
    set selectedFolder to choose folder with prompt (item 1 of argv)
    return POSIX path of selectedFolder
end run
"""
    result = run_dialog(script, [prompt])
    return result


# ---------------------------------------------------------------------
# OPTION SELECTION
# ---------------------------------------------------------------------

def select_options(
    title: str,
    prompt: str,
    mode: str,
    default_count: int,
    options: list[str],
) -> str | list[str]:
    """Prompt for single or multiple options."""
    if mode not in SELECTION_MODES:
        raise ValueError(f"Invalid selection mode: {mode}")
    if not options:
        raise ValueError("No selection options supplied.")
    if not 0 <= default_count <= len(options):
        raise ValueError("Invalid default selection count.")
    if mode == "single" and default_count > 1:
        raise ValueError("Single selection permits only one default option.")
    script = """
on run argv
    set dialogTitle to item 1 of argv
    set dialogPrompt to item 2 of argv
    set selectionMode to item 3 of argv
    set defaultCount to (item 4 of argv) as integer
    set optionList to items 5 thru -1 of argv
    set defaults to {}
    if defaultCount > 0 then
        set defaults to items 1 thru defaultCount of optionList
    end if
    if selectionMode is "multiple" then
        set selectedItems to choose from list optionList ¬
            with title dialogTitle ¬
            with prompt dialogPrompt ¬
            default items defaults ¬
            OK button name "Continue" ¬
            cancel button name "Cancel" ¬
            with multiple selections allowed ¬
            and empty selection allowed
    else
        set selectedItems to choose from list optionList ¬
            with title dialogTitle ¬
            with prompt dialogPrompt ¬
            default items defaults ¬
            OK button name "Continue" ¬
            cancel button name "Cancel"
    end if
    if selectedItems is false then error number -128
    set AppleScript's text item delimiters to linefeed
    return selectedItems as text
end run
"""
    arguments = [
        title,
        prompt,
        mode,
        str(default_count),
        *options,
    ]
    result = run_dialog(script, arguments)
    if mode == "multiple":
        selections = result.splitlines()
        return selections
    return result


# ---------------------------------------------------------------------
# CONFIRMATION DIALOGS
# ---------------------------------------------------------------------

def show_dialog(
    title: str,
    message: str,
    default: str,
    buttons: list[str],
) -> str:
    """Display a native confirmation dialog."""
    if not 1 <= len(buttons) <= 3:
        raise ValueError("A dialog requires between one and three buttons.")
    if default not in buttons:
        raise ValueError("Default button is not in the button list.")
    script = """
on run argv
    set dialogTitle to item 1 of argv
    set dialogMessage to item 2 of argv
    set defaultButton to item 3 of argv
    set buttonList to items 4 thru -1 of argv
    if buttonList contains "Cancel" then
        set resultDialog to display dialog dialogMessage ¬
            with title dialogTitle ¬
            buttons buttonList ¬
            default button defaultButton ¬
            cancel button "Cancel"
    else
        set resultDialog to display dialog dialogMessage ¬
            with title dialogTitle ¬
            buttons buttonList ¬
            default button defaultButton
    end if
    return button returned of resultDialog
end run
"""
    arguments = [
        title,
        message,
        default,
        *buttons,
    ]
    result = run_dialog(script, arguments)
    return result


# ---------------------------------------------------------------------
# ERROR DIALOGS
# ---------------------------------------------------------------------

def show_error(title: str, message: str) -> str:
    """Display a native error dialog."""
    script = """
on run argv
    display dialog (item 2 of argv) ¬
        with title (item 1 of argv) ¬
        buttons {"OK"} ¬
        default button "OK"
end run
"""
    result = run_dialog(script, [title, message])
    return result


# ---------------------------------------------------------------------
# FILE AND FOLDER SELECTION
# ---------------------------------------------------------------------

def select_paths(kind: str, prompt: str) -> list[str]:
    """Select files or folders using native dialogs."""
    if kind not in PATH_SELECTION_TYPES:
        raise ValueError(f"Invalid path selection type: {kind}")
    script = """
on run argv
    set selectionType to item 1 of argv
    set dialogPrompt to item 2 of argv
    if selectionType is "files" then
        set selectedItems to choose file ¬
            with prompt dialogPrompt ¬
            with multiple selections allowed
    else if selectionType is "destination" then
        set selectedItems to {(choose folder with prompt dialogPrompt)}
    else
        set selectedItems to choose folder ¬
            with prompt dialogPrompt ¬
            with multiple selections allowed
    end if
    set selectedPaths to {}
    repeat with selectedItem in selectedItems
        set selectedPath to POSIX path of (contents of selectedItem)
        if selectedPath contains linefeed or selectedPath contains return then
            error "Paths containing line breaks are not supported."
        end if
        set end of selectedPaths to selectedPath
    end repeat
    set AppleScript's text item delimiters to linefeed
    return selectedPaths as text
end run
"""
    result = run_dialog(script, [kind, prompt])
    paths = result.split("\n") if result else []
    return paths


def select_single_destination(prompt: str) -> str:
    """Choose exactly one destination folder."""
    selected = select_paths("destination", prompt)
    if len(selected) != 1:
        raise ValueError("Select exactly one destination.")
    destination = selected[0]
    return destination
