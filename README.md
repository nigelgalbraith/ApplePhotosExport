# MacOSBashTools

Independent macOS Bash utilities with native selection dialogs, live Terminal progress, resumable operations and shared reusable modules.

## Directory Structure

```text
MacOSBashTools/
├── ApplePhotosExport.sh
├── FileFolderCopy.sh
├── modules/
│   ├── DialogUtils.sh
│   ├── PathUtils.sh
│   ├── SessionUtils.sh
│   ├── LoggingUtils.sh
│   └── ProcessUtils.sh
├── LICENSE
└── README.md
```

## Requirements

- macOS with `/bin/bash`, `osascript`, Perl with JSON::PP and `caffeinate`.
- A writable destination with sufficient free space.
- Appropriate macOS privacy permissions for Terminal and the selected files or Photos library.
- ApplePhotosExport requires an Apple Photos library and internet access for initial dependency installation and optional iCloud downloads.
- FileFolderCopy requires the system `/usr/bin/rsync`; no additional installation is performed.

The tools are intended for macOS, not Windows or Linux. Linux can be used for shell syntax checks and some filesystem and JSON tests.

## Running the Utilities

1. Extract the archive.
2. Open Terminal on the Mac.
3. Type `cd ` (including the space), drag the extracted `MacOSBashTools` folder into Terminal, and press Return.
4. Run the desired command below.

### ApplePhotosExport

```bash
/bin/bash ApplePhotosExport.sh
```

### FileFolderCopy

```bash
/bin/bash FileFolderCopy.sh
```

Both programs run independently. Keep the shared `modules` folder alongside the application scripts. No application compilation, standalone AppleScript launcher or build script is required. Terminal stays open for progress and errors. Approve relevant macOS access prompts if required.

## ApplePhotosExport

Exports photographs and videos using [OSXPhotos](https://github.com/RhetTbull/osxphotos). Missing dependencies are installed through [uv](https://github.com/astral-sh/uv), using Python 3.13. Homebrew is not required.

### Export Organisation

| Option | Example |
|---|---|
| By Album | Family/IMG_1234.JPG |
| Preserve Folder and Album Hierarchy | Family/Christmas/IMG_1234.JPG |
| By Year | 2024/IMG_1234.JPG |
| By Year and Month | 2024/06/IMG_1234.JPG |
| By Year, Month and Day | 2024/06/15/IMG_1234.JPG |
| All Photos - Single Folder | IMG_1234.JPG |
| Unassigned Photos Only | IMG_1234.JPG |

### Export Versions and Media

- Originals Only; Edited Versions Where Available; Originals and Edited Versions.
- Photos and Videos; Photos Only; Videos Only.
- Download Missing iCloud Originals and Incremental Export are selected by default for new exports.

### Usage

Select the destination first. Choose New Export or Resume Export if a saved session exists. For a new export, select organisation, versions, media and additional settings, then confirm. Resume restores the saved export configuration and enables incremental export.

The original export argument construction, dependencies and session format from the supplied Bash application are retained.

### Logs and Session Files

```text
SelectedDestination/
├── ExportLogs/
│   ├── ExportSession.json
│   ├── ExportProgress_<timestamp>_<pid>.txt
│   ├── ExportAudit_<timestamp>_<pid>.txt
│   └── ExportReport_<timestamp>_<pid>.csv
└── .osxphotos_export.db
```

Exported files and folders also appear in the destination. Do not delete the session file or OSXPhotos database when resuming. Use separate destinations for different organisation methods. Photos belonging to multiple albums can appear in multiple folders. Review reports for missing photos and errors.

## FileFolderCopy

Copies multiple source files and folders from different locations or drives into one destination. Selected folder names and internal hierarchies are retained. It is a copy utility, not a move or deletion synchronisation tool.

### Usage

1. Select one destination folder.
2. If a session exists, choose New Copy or Resume Copy.
3. For a new copy, use Add Files or Add Folders repeatedly to select sources. Multiple selections in each chooser are supported.
4. View Selected Sources or Remove Selected Sources as needed, then choose Continue.
5. Select the copy mode and review the source and destination summary.
6. Confirm Start Copy. Terminal displays rsync progress and a final summary.

### Copy Modes

| Mode | Behaviour |
|---|---|
| Skip Existing Files (default) | Transfer missing files; existing directories can still have metadata updated. |
| Update Changed Files | Transfer new files and files whose size or modification time differs. Not a checksum comparison. |
| Overwrite Existing Files | Retransfer source files even if size and modification time match. |

Update and Overwrite can replace destination file contents. No mode deletes extra destination files. Existing incompatible file/folder types and unsafe links are rejected rather than automatically replaced.

Example: selecting Documents, Pictures and Accounts.xlsx produces:

```text
SelectedDestination/
├── Documents/
├── Pictures/
├── Accounts.xlsx
└── CopyLogs/
    ├── CopySession.json
    ├── CopyProgress_<timestamp>_<pid>.txt
    └── CopyAudit_<timestamp>_<pid>.txt
```

### Safety and Limitations

- Rejects overlapping sources and destinations, duplicate source names (including conservative case/Unicode comparisons), and unsafe existing target entries.
- Symbolic links and special files inside source trees are rejected. Existing target symlinks and hardlinked regular files at matching paths are rejected.
- Paths selected in dialogs cannot contain line breaks. The filesystem root is not accepted as a destination or source.
- `CopyLogs` is reserved for session and log data.
- Uses rsync archive mode without preserving owner/group or special files. File permissions and modification times are requested; macOS extended attributes, ACLs, resource forks and creation dates are not guaranteed. This is not a complete system backup tool.
- Keep drives connected; do not modify source or destination trees during copying. Validation is not protection against concurrent filesystem changes.
- A failed source stops the operation; earlier completed copies remain. No automatic rollback is performed.

## Stopping and Restarting

Press **Control+C** in Terminal. Run the same script again, choose the same destination, then select Resume Export or Resume Copy.

FileFolderCopy reuses the saved source list and copy mode. It reruns the copy from the saved sources: Skip and Update avoid retransferring qualifying completed files; Overwrite retransfers files. Resume is not guaranteed to continue a partially transferred file byte-for-byte. Incomplete temporary transfers are not intentionally retained.

Both tools use per-user, per-application process locks, timestamped logs and sleep prevention during their underlying operations. Do not run different utilities against the same destination concurrently.

## Development and Testing

Bash is the main language. Shared modules provide generic dialog, path, session, logging and process functions. AppleScript is used only through `osascript` for dialogs. Each main script contains its own configuration and application-specific logic.

The release has been checked for Bash syntax and selected filesystem, session and rsync behaviours on Linux. Native macOS dialogs, the system rsync version, Photos access, actual export, sleep prevention and end-to-end macOS execution have not been tested. Keep the original export utility and test with disposable data and a new destination before using either tool on important files.

## License and Disclaimer

See LICENSE. Provided as-is, without warranty. Maintain verified backups, and verify copied or exported data before removing originals. ApplePhotosExport is independent and is not affiliated with Apple Inc.
