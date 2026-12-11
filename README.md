
# MacOSTools

A collection of macOS IT utilities. One Bash launcher manages a
user-local Python 3.13 runtime using uv. The applications and shared
modules are written in Python.

## Structure

```text
MacOSTools/
├── MacOSTools.sh
├── MacOSLoader.py
├── config/
│   ├── ApplePhotosExportConfig.json
│   └── FileFolderCopyConfig.json
├── constants/
│   ├── __init__.py
│   ├── ApplePhotosExportConstants.py
│   └── FileFolderCopyConstants.py
├── doc/
│   ├── ApplePhotosExportDoc.json
│   └── FileFolderCopyDoc.json
├── modules/
│   ├── __init__.py
│   ├── system_utils.py
│   ├── json_utils.py
│   ├── package_utils.py
│   ├── display_utils.py
│   ├── state_machine_utils.py
│   ├── dialog_utils.py
│   ├── path_utils.py
│   ├── session_utils.py
│   ├── logging_utils.py
│   ├── process_utils.py
│   ├── photos_utils.py
│   └── copy_utils.py
├── tests/
├── LICENSE
└── README.md
```

## Requirements

- A compatible macOS release.
- Terminal and Bash.
- Native macOS osascript and caffeinate utilities.
- rsync for File and Folder Copy.
- Internet access for initial dependency installation.
- Appropriate Photos, Automation and filesystem permissions.

Python 3.13 and uv are installed into the current user's account
when required.

Homebrew is supported for utilities requiring additional system
packages. It is not required by the current utilities.

Administrator privileges are not normally required.

Compatibility with every macOS release is not guaranteed.

## Usage

Extract the archive, open Terminal in the extracted directory and run:

```bash
/bin/bash MacOSTools.sh
```

The launcher sets the working directory to the project directory.

### Main menu

```text
1) Apple Photos Export utility
2) File and Folder Copy utility
3) Exit
```

Each utility provides its own action menu.

### Apple Photos Export menu

```text
1) Export Photos
2) Show config help
3) Cancel
```

### File and Folder Copy menu

```text
1) Copy Files and Folders
2) Show config help
3) Cancel
```

The main menu returns when a utility is closed.

## Dependency management

The Bash launcher installs uv into `~/.local/bin` if it is missing
and requests managed Python 3.13.

Apple Photos Export installs OSXPhotos separately using uv when
required.

Additional Homebrew dependencies may be declared in each
application's constants file using `DEPENDENCIES`.

The loader checks declared packages, installs missing packages
and verifies their installation.

When `DEPENDENCIES` is empty, package installation is skipped.

Homebrew itself is not automatically installed.

Installed dependencies remain in the current user's account
or their respective installation locations after use.

Review dependencies and obtain customer approval before installing
software on customer computers.

## Configuration

Application settings are stored in JSON configuration files.

| Utility | Configuration |
|---|---|
| Apple Photos Export | config/ApplePhotosExportConfig.json |
| File and Folder Copy | config/FileFolderCopyConfig.json |

Each configuration contains one or more named groups.

The current Apple Photos Export and File and Folder Copy actions
automatically use the first configured group.

The generic loader also supports group selection for future
utilities that require it.

Configuration files are validated before application actions
are executed.

Configurable values include:

- Log directory names.
- Session filenames.
- Lock filenames.
- Log filename prefixes.
- Destination selection prompts.
- Application options.
- Command arguments.
- Logging patterns.

Application configuration values are separate from fixed
implementation constants.

### Configuration documentation

Each configuration has a corresponding documentation file.

| Utility | Documentation |
|---|---|
| Apple Photos Export | doc/ApplePhotosExportDoc.json |
| File and Folder Copy | doc/FileFolderCopyDoc.json |

Documentation files contain:

- `FIXED_FIELDS`: Required configuration field names.
- `EDITABLE_FIELDS`: Fields and groups that may be edited.
- `EXAMPLE`: Example configuration.
- `DESCRIPTION`: Configuration field descriptions.

Select `Show config help` from the relevant utility menu
to display its configuration documentation during native execution.

## Apple Photos Export

Select a destination, then choose New Export or Resume Export
if a saved session exists.

For a new export, select organisation, versions, media and
additional settings, then confirm.

### Organisation

| Organisation | Example |
|---|---|
| By Album | Family/IMG_1234.JPG |
| Preserve Folder and Album Hierarchy | Family/Christmas/IMG_1234.JPG |
| By Year | 2024/IMG_1234.JPG |
| By Year and Month | 2024/06/IMG_1234.JPG |
| By Year, Month and Day | 2024/06/15/IMG_1234.JPG |
| All Photos - Single Folder | IMG_1234.JPG |
| Unassigned Photos Only | IMG_1234.JPG |

### Versions

- Originals Only.
- Edited Versions Where Available.
- Originals and Edited Versions.

### Media

- Photos and Videos.
- Photos Only.
- Videos Only.

### Additional settings

- Download Missing iCloud Originals.
- Incremental Export.

Both settings are enabled by default and can be configured
in the application JSON file.

Resume reuses saved settings and enables incremental export.

The original Photos library is not intentionally modified.
iCloud downloads may populate local originals.

Use separate destinations for different organisation methods.

Photos in multiple albums may appear in multiple exported folders.

### Export logs and sessions

The default log directory is `ExportLogs/` inside the selected
destination.

It contains:

- `ExportSession.json`
- `ExportProgress_*.txt`
- `ExportAudit_*.txt`
- `ExportReport_*.csv`

The CSV report is generated by OSXPhotos.

Retain the session file and `.osxphotos_export.db` for resume.

Review the export summary and CSV report for missing files
or errors.

## File and Folder Copy

Select a single destination.

Choose New Copy or Resume Copy if a saved session exists.

Add files and folders from multiple locations, view or remove
selections, then choose Continue.

Select a copy mode and confirm.

Selected folder names and their internal directory hierarchy
are retained.

### Source selection

- Add Files.
- Add Folders.
- View Selected Sources.
- Remove Selected Sources.
- Continue.

The minimum and maximum number of selected sources are
controlled by the application configuration.

### Copy modes

| Mode | Behaviour |
|---|---|
| Skip Existing Files | Copy missing files without replacing existing files |
| Update Changed Files | Use rsync's normal size and modification-time comparison |
| Overwrite Existing Files | Force transfers even when size and modification time match |

The default configuration does not delete source files
or perform destination synchronisation deletions.

Overwrite and update operations can replace destination files.

Source overlaps, duplicate names, symbolic links, incompatible
targets and unsafe hard-linked destination files are checked
before copying.

Paths containing line breaks are unsupported.

This utility is not a complete system backup. Metadata
preservation depends on rsync and the destination filesystem.

Review configured rsync arguments before performing a copy.

### Copy logs and sessions

The default log directory is `CopyLogs/` inside the selected
destination.

It contains:

- `CopySession.json`
- `CopyProgress_*.txt`
- `CopyAudit_*.txt`

Previous numbered source fields are supported.

New sessions also include a native JSON sources list.

Resume validates the saved destination, sources and copy mode
before repeating the saved operation.

## Stopping and restarting

Press Control+C in Terminal to interrupt an operation.

Relaunch the relevant utility, select the same destination
and choose Resume when available.

Do not disconnect drives during operation.

Both utilities use:

- Per-user application locks.
- Live progress reporting.
- Progress and audit logs.
- Persistent JSON sessions.
- caffeinate during transfers.

Verify output before deleting original data.

Keep existing backups.

## Architecture

The project separates application configuration, constants,
operational functions and workflow execution.

### Bash launcher

`MacOSTools.sh` manages the Python runtime and starts the loader.

It contains no application-specific workflow logic.

### Loader

`MacOSLoader.py` provides the generic state machine.

Its responsibilities include:

- Application selection.
- User account verification.
- Dependency checking.
- Dependency installation.
- Configuration loading.
- Required field validation.
- Secondary configuration validation.
- Action selection.
- Group selection.
- Pipeline preparation.
- Plan display.
- Confirmation.
- Pipeline execution.
- Cleanup and finalisation.

The loader does not contain Apple Photos Export or File and
Folder Copy operational logic.

### Application constants

Application constants define:

- Configuration and documentation paths.
- Configuration validation rules.
- Required user accounts.
- Package dependencies.
- Menu actions.
- Plan display columns.
- Fixed implementation constants.
- Pipeline steps and execution states.

Configurable application settings are obtained from JSON
configuration files.

### Operational modules

Operational modules provide reusable functions.

| Module | Responsibility |
|---|---|
| system_utils.py | Account verification and path expansion |
| json_utils.py | JSON loading and configuration validation |
| package_utils.py | Homebrew package checking and installation |
| display_utils.py | Console menus, formatting and configuration help |
| state_machine_utils.py | Constants loading and pipeline execution |
| dialog_utils.py | Native macOS graphical dialogs |
| path_utils.py | Filesystem path and copy safety validation |
| session_utils.py | Persistent JSON session management |
| logging_utils.py | Progress logging, audit logging and session finalisation |
| process_utils.py | Process execution, signals, executable checks and application locks |
| photos_utils.py | Apple Photos Export operations |
| copy_utils.py | File and Folder Copy operations |

Operational modules do not import application constants.

Shared utility functions may be imported where required.

Application workflow sequencing is defined by pipelines rather
than being embedded inside operational functions.

## Pipeline execution

Pipelines are defined in the application constants files.

Each pipeline consists of three phases:

| Phase | Purpose |
|---|---|
| pre | Selection, validation and preparation |
| exec | Execution of the selected operation |
| cleanup | Session finalisation and resource release |

Each pipeline step specifies:

| Field | Purpose |
|---|---|
| phase | Pipeline phase |
| fn | Function to execute |
| args | Arguments passed to the function |
| result | Runtime context key receiving the return value |
| when | Optional execution condition |
| exit_code | Optional integer exit-code validation |

Functions return values that are stored in the runtime context
and passed to subsequent functions.

### Argument resolution

Pipeline arguments support:

- `job`: Current job or group identifier.
- `meta`: Current configuration dictionary.
- `ctx`: Current runtime context.
- `meta.name`: Configuration field.
- `meta.name.field`: Nested configuration field.
- `ctx.name`: Previous function result.
- `ctx.name.field`: Nested function result.
- `?name`: Optional configuration field.
- Literal arguments.

Bare argument names may resolve runtime context or configuration
values. Explicit references are preferred for clarity.

### Execution conditions

The optional `when` field controls whether a step executes.

Named conditions are evaluated using the truthiness of their
resolved values.

A list of conditions requires all conditions to evaluate as true.

### Return values

Normal function return values are stored as runtime data.

When `exit_code` is enabled, the function must return an integer
exit status.

A zero exit status indicates success.

A nonzero exit status indicates failure or interruption.

Normal pipeline phases use fail-fast execution.

Cleanup attempts eligible steps even after an operation fails
or is cancelled.

Session finalisation and lock release are separate cleanup steps.

## Command-line arguments

| Argument | Purpose |
|---|---|
| --constants | Select a constants module |
| --config | Override the configuration file path |
| --action | Select an application action by title |
| --yes | Automatically confirm loader-level prompts |
| --plan-only | Display a pipeline without executing it |
| --plan | Preview a utility using its main menu number |

Native application confirmation dialogs are not bypassed
by `--yes`.

### Examples

Preview Apple Photos Export:

```bash
bash MacOSTools.sh --plan 1
```

Preview File and Folder Copy:

```bash
bash MacOSTools.sh --plan 2
```

Select a specific constants module:

```bash
bash MacOSTools.sh \
    --constants constants.ApplePhotosExportConstants
```

Select a configuration and action:

```bash
bash MacOSTools.sh \
    --constants constants.FileFolderCopyConstants \
    --config config/FileFolderCopyConfig.json \
    --action "Copy Files and Folders"
```

## Development and testing

On Linux, the launcher uses the existing Python installation
and displays pipeline previews without invoking native macOS
utilities or installing dependencies.

Preview mode is also available on macOS using `--plan`
or `--plan-only`.

Use Python 3.10 or newer for preview.

The managed production runtime is Python 3.13.

### Syntax checks

```bash
bash -n MacOSTools.sh
python3 -m compileall MacOSLoader.py constants modules
```

### Pipeline previews

```bash
bash MacOSTools.sh --plan 1
bash MacOSTools.sh --plan 2
```

Preview mode displays pipeline function names and result keys.

It does not execute operational functions, native dialogs
or configuration-help pipelines.

The tests directory is reserved for future automated tests.

Native dialogs, Homebrew package installation, actual OSXPhotos
exports and macOS rsync transfers require verification on a Mac.

The current implementation has not been certified for production use.

## License

See LICENSE.
