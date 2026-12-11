-- ============================================================
-- Application:  ApplePhotosExport
-- Description:  Export Apple Photos using OSXPhotos.
-- ============================================================
--
-- FEATURES
--   Native macOS destination folder selection.
--   Native macOS export selection menus.
--   Multiple export organisation methods.
--   Original and edited version selection.
--   Photograph and video filtering.
--   Optional iCloud downloads.
--   Optional incremental exports.
--   Saves export session settings in the destination folder.
--   Offers Resume Export or New Export for existing sessions.
--   Supports independent sessions for different destinations.
--   Prevents simultaneous exports on the same Mac.
--   Automatically installs required dependencies.
--   Displays live progress in Terminal.
--   Saves readable audit logs, full progress logs and CSV reports.
--   Prevents the Mac from sleeping during export.
--
-- REQUIREMENTS
--   Compatible macOS and OSXPhotos installation.
--   Built-in Perl with JSON::PP.
--   Writable destination folder.
--   Internet connection for initial installation.
--   No Homebrew required.
--   No administrator password required for installation.
--
-- CREATE STANDALONE APPLICATION
--   1. Paste into Script Editor.
--   2. Click Compile.
--   3. Select File > Export.
--   4. Set File Format to Application.
--   5. Name it ApplePhotosExport.
--   6. Save the application.
--
-- STOP AND RESTART
--   Press Control+C in Terminal to stop.
--   Double-click ApplePhotosExport to resume.
--   Select the previous destination folder.
--   Choose Resume Export to reuse saved settings.
--
-- SESSION AND LOG FILES
--   All export session settings and logs are stored inside
--   the ExportLogs folder in the selected destination.
--
-- IMPORTANT
--   Do not delete the OSXPhotos export database.
--   Do not delete ExportSession.json if resuming an export.
--   Do not run multiple exports simultaneously.
--   Do not disconnect the destination drive during export.
--   Original Apple Photos library is not modified.
--   Use separate destinations for different export methods.
--
-- ============================================================

-- Configuration
property applicationName : "ApplePhotosExport"
property pythonVersion : "3.13"
property logFolderName : "ExportLogs"
property sessionFileName : "ExportSession.json"

-- Application paths
set homePath to POSIX path of (path to home folder)
set applicationFolder to homePath & "Library/Application Support/" & applicationName & "/"
set lockPath to applicationFolder & "Export.lock"

-- Create application folder
try
	do shell script "/bin/mkdir -p " & quoted form of applicationFolder
on error errorMessage
	display dialog "Unable to create application folder:" & return & errorMessage buttons {"OK"} default button "OK" with title applicationName
	return
end try

-- Check JSON support
try
	do shell script "/usr/bin/perl -MJSON::PP -MEncode -e 1"
on error errorMessage
	display dialog "Unable to initialise JSON session support:" & return & errorMessage buttons {"OK"} default button "OK" with title applicationName
	return
end try

-- Check whether an export is already running
set lockCheck to "$^F=1024; open(my $f, q(>>), $ARGV[0]) or die $!; flock($f, 6) or exit 1;"

try
	do shell script "/usr/bin/perl -e " & quoted form of lockCheck & " " & quoted form of lockPath
on error
	display dialog "An export is already running, or its lock could not be opened. Check Terminal before starting another export." buttons {"OK"} default button "OK" with title applicationName
	return
end try

-- Select destination folder
try
	set selectedFolder to choose folder with prompt "Select the photo export destination:"
	set destinationPath to POSIX path of selectedFolder
on error number -128
	return
end try

-- Configure destination paths
set logDirectory to destinationPath & logFolderName & "/"
set sessionPath to logDirectory & sessionFileName

-- Validate destination
try
	do shell script "/bin/test -d " & quoted form of destinationPath
	do shell script "/bin/test -w " & quoted form of destinationPath
	do shell script "/bin/mkdir -p " & quoted form of logDirectory
	do shell script "/bin/test -w " & quoted form of logDirectory
on error errorMessage
	display dialog "Destination folder error:" & return & errorMessage buttons {"OK"} default button "OK" with title applicationName
	return
end try

-- Export options
set organisationOptions to {"By Album", "Preserve Folder and Album Hierarchy", "By Year", "By Year and Month", "By Year, Month and Day", "All Photos - Single Folder", "Unassigned Photos Only"}
set versionOptions to {"Originals Only", "Edited Versions Where Available", "Originals and Edited Versions"}
set mediaOptions to {"Photos and Videos", "Photos Only", "Videos Only"}
set settingsOptions to {"Download Missing iCloud Originals", "Incremental Export"}

-- Initialise session settings
set resumeExport to false
set operationName to "New Export"
set previousRun to "None"
set savedSessionAvailable to false
set sessionExists to false

-- Check for a previous session in the selected destination
try
	do shell script "/bin/test -f " & quoted form of sessionPath
	set sessionExists to true
end try

-- Read the previous session
if sessionExists then
	try
		set savedOrganisation to readSessionValue(sessionPath, "organisation")
		set savedVersion to readSessionValue(sessionPath, "versions")
		set savedMedia to readSessionValue(sessionPath, "media")
		set savedCloud to readSessionValue(sessionPath, "download_missing")
		set savedUpdate to readSessionValue(sessionPath, "incremental_export")
		set savedStatus to readSessionValue(sessionPath, "status")
		set savedStarted to readSessionValue(sessionPath, "started_at")
		set savedLastRun to readSessionValue(sessionPath, "last_run")
		if (organisationOptions contains savedOrganisation) and (versionOptions contains savedVersion) and (mediaOptions contains savedMedia) then
			if (savedCloud is "Enabled" or savedCloud is "Disabled") and (savedUpdate is "Enabled" or savedUpdate is "Disabled") then
				set savedSessionAvailable to true
			end if
		end if
	on error
		set savedSessionAvailable to false
	end try
end if

-- Handle unreadable or invalid session settings
if sessionExists and not savedSessionAvailable then
	try
		display dialog "The previous export session could not be read or contains invalid settings." & return & return & "Start a new export configuration?" buttons {"Cancel", "New Export"} default button "New Export" cancel button "Cancel" with title applicationName
	on error number -128
		return
	end try
end if

-- Offer to resume the previous export
if savedSessionAvailable then
	if savedStatus is "RUNNING" then
		set savedStatus to "INTERRUPTED (previous run did not record an end)"
	end if
	set sessionSummary to "Previous export detected" & return & return
	set sessionSummary to sessionSummary & "Last started: " & savedStarted & return
	set sessionSummary to sessionSummary & "Last updated: " & savedLastRun & return
	set sessionSummary to sessionSummary & "Status: " & savedStatus & return & return
	set sessionSummary to sessionSummary & "Organisation: " & savedOrganisation & return
	set sessionSummary to sessionSummary & "Versions: " & savedVersion & return
	set sessionSummary to sessionSummary & "Media: " & savedMedia & return
	set sessionSummary to sessionSummary & "iCloud downloads: " & savedCloud & return
	set sessionSummary to sessionSummary & "Incremental export: " & savedUpdate & return & return
	set sessionSummary to sessionSummary & "Destination:" & return & destinationPath
	if savedUpdate is "Disabled" then
		set sessionSummary to sessionSummary & return & return & "Resume enables incremental export to avoid re-exporting unchanged files."
	end if
	try
		set startupChoice to display dialog sessionSummary buttons {"Cancel", "New Export", "Resume Export"} default button "Resume Export" cancel button "Cancel" with title applicationName
	on error number -128
		return
	end try
	if button returned of startupChoice is "Resume Export" then
		set resumeExport to true
		set operationName to "Resume Export"
		set previousRun to savedStarted
		set exportOrganisation to savedOrganisation
		set exportVersion to savedVersion
		set exportMedia to savedMedia
		set cloudStatus to savedCloud
		set updateStatus to "Enabled"
	end if
end if

-- Configure a new export only when not resuming
if not resumeExport then
	-- Select export organisation
	set selectedOrganisation to choose from list organisationOptions with title applicationName with prompt "Select export organisation:" default items {"By Album"} OK button name "Continue" cancel button name "Cancel"
	if selectedOrganisation is false then return
	set exportOrganisation to item 1 of selectedOrganisation
	
	-- Select export versions
	set selectedVersion to choose from list versionOptions with title applicationName with prompt "Select photograph and video versions:" default items {"Originals Only"} OK button name "Continue" cancel button name "Cancel"
	if selectedVersion is false then return
	set exportVersion to item 1 of selectedVersion
	
	-- Select media type
	set selectedMedia to choose from list mediaOptions with title applicationName with prompt "Select media type:" default items {"Photos and Videos"} OK button name "Continue" cancel button name "Cancel"
	if selectedMedia is false then return
	set exportMedia to item 1 of selectedMedia
	
	-- Select additional export options
	set selectedSettings to choose from list settingsOptions with title applicationName with prompt "Select additional export settings. Hold Command to select multiple options:" default items settingsOptions OK button name "Continue" cancel button name "Cancel" with multiple selections allowed and empty selection allowed
	if selectedSettings is false then return
	
	set cloudStatus to "Disabled"
	set updateStatus to "Disabled"
	
	if selectedSettings contains "Download Missing iCloud Originals" then
		set cloudStatus to "Enabled"
	end if
	
	if selectedSettings contains "Incremental Export" then
		set updateStatus to "Enabled"
	end if
end if

-- Configure export organisation
set organisationArguments to ""

if exportOrganisation is "By Album" then
	set organisationArguments to "--directory '{album}' --in-album"
else if exportOrganisation is "Preserve Folder and Album Hierarchy" then
	set organisationArguments to "--directory '{folder_album}' --in-album"
else if exportOrganisation is "By Year" then
	set organisationArguments to "--directory '{created.year}'"
else if exportOrganisation is "By Year and Month" then
	set organisationArguments to "--directory '{created.year}/{created.mm}'"
else if exportOrganisation is "By Year, Month and Day" then
	set organisationArguments to "--directory '{created.year}/{created.mm}/{created.dd}'"
else if exportOrganisation is "All Photos - Single Folder" then
	set organisationArguments to ""
else if exportOrganisation is "Unassigned Photos Only" then
	set organisationArguments to "--not-in-album"
end if

-- Configure export versions
set versionArguments to ""

if exportVersion is "Originals Only" then
	set versionArguments to "--skip-edited"
else if exportVersion is "Edited Versions Where Available" then
	set versionArguments to "--skip-original-if-edited"
else if exportVersion is "Originals and Edited Versions" then
	set versionArguments to ""
end if

-- Configure media type
set mediaArguments to ""

if exportMedia is "Photos Only" then
	set mediaArguments to "--only-photos --skip-live"
else if exportMedia is "Videos Only" then
	set mediaArguments to "--only-movies"
end if

-- Configure additional export settings
set cloudArguments to ""
set updateArguments to ""

if cloudStatus is "Enabled" then
	set cloudArguments to "--download-missing --use-photokit"
end if

if updateStatus is "Enabled" then
	set updateArguments to "--update"
end if

-- Build export arguments
set exportArguments to organisationArguments
set exportArguments to exportArguments & " " & versionArguments
set exportArguments to exportArguments & " " & mediaArguments
set exportArguments to exportArguments & " " & cloudArguments
set exportArguments to exportArguments & " " & updateArguments

-- Display export summary for new operations
if not resumeExport then
	set exportSummary to "Export Organisation: " & exportOrganisation
	set exportSummary to exportSummary & return & "Export Versions: " & exportVersion
	set exportSummary to exportSummary & return & "Media Type: " & exportMedia
	set exportSummary to exportSummary & return & "iCloud Downloads: " & cloudStatus
	set exportSummary to exportSummary & return & "Incremental Export: " & updateStatus
	set exportSummary to exportSummary & return & return & "Destination:" & return & destinationPath
	if savedSessionAvailable then
		if exportOrganisation is not savedOrganisation then
			set exportSummary to exportSummary & return & return & "WARNING: The previous export used a different folder organisation. Existing exported files will remain in the destination."
		end if
	end if
	try
		display dialog exportSummary buttons {"Cancel", "Start Export"} default button "Start Export" cancel button "Cancel" with title applicationName
	on error number -128
		return
	end try
end if

-- Create a unique shell launcher for this run
try
	set scriptPath to do shell script "/usr/bin/mktemp " & quoted form of (applicationFolder & "ApplePhotosExport.XXXXXXXX")
on error errorMessage
	display dialog "Unable to create shell script:" & return & errorMessage buttons {"OK"} default button "OK" with title applicationName
	return
end try

-- Build shell script
set scriptLines to {}

-- Shell configuration
set end of scriptLines to "#!/bin/bash"
set end of scriptLines to ""
set end of scriptLines to "set -e"
set end of scriptLines to "set -o pipefail"
set end of scriptLines to ""

-- Application configuration
set end of scriptLines to "# Configuration"
set end of scriptLines to "DESTINATION=" & quoted form of destinationPath
set end of scriptLines to "LOG_DIRECTORY=" & quoted form of logDirectory
set end of scriptLines to "PYTHON_VERSION=" & quoted form of pythonVersion
set end of scriptLines to "BIN_DIRECTORY=\"$HOME/.local/bin\""
set end of scriptLines to "UV=\"$BIN_DIRECTORY/uv\""
set end of scriptLines to "OSXPHOTOS=\"$BIN_DIRECTORY/osxphotos\""
set end of scriptLines to ""

-- Export configuration
set end of scriptLines to "EXPORT_ORGANISATION=" & quoted form of exportOrganisation
set end of scriptLines to "EXPORT_VERSION=" & quoted form of exportVersion
set end of scriptLines to "EXPORT_MEDIA=" & quoted form of exportMedia
set end of scriptLines to "CLOUD_STATUS=" & quoted form of cloudStatus
set end of scriptLines to "UPDATE_STATUS=" & quoted form of updateStatus
set end of scriptLines to ""

-- Session configuration
set end of scriptLines to "SESSION=" & quoted form of sessionPath
set end of scriptLines to "OPERATION=" & quoted form of operationName
set end of scriptLines to "PREVIOUS_RUN=" & quoted form of previousRun
set end of scriptLines to ""

-- Validate destination again before starting
set end of scriptLines to "# Validate destination again before starting"
set end of scriptLines to "umask 077"
set end of scriptLines to "if [ ! -d \"$DESTINATION\" ] || [ ! -w \"$DESTINATION\" ]; then"
set end of scriptLines to "    echo 'ERROR: Destination unavailable. Reconnect the drive and retry.'"
set end of scriptLines to "    exit 1"
set end of scriptLines to "fi"
set end of scriptLines to "mkdir -p \"$LOG_DIRECTORY\""
set end of scriptLines to ""

-- Log filenames and timestamps
set end of scriptLines to "DATE_STAMP=$(date +%Y-%m-%d_%H-%M-%S)_$$"
set end of scriptLines to "STARTED=$(date '+%Y-%m-%d %H:%M:%S %z')"
set end of scriptLines to "START_SECONDS=$(date +%s)"
set end of scriptLines to "PROGRESS_LOG=\"${LOG_DIRECTORY}ExportProgress_$DATE_STAMP.txt\""
set end of scriptLines to "AUDIT_LOG=\"${LOG_DIRECTORY}ExportAudit_$DATE_STAMP.txt\""
set end of scriptLines to "REPORT=\"${LOG_DIRECTORY}ExportReport_$DATE_STAMP.csv\""
set end of scriptLines to ""

-- Save export session using Perl JSON::PP
set end of scriptLines to "# Save the session atomically using Perl JSON::PP"
set end of scriptLines to "write_session() {"
set end of scriptLines to "    local state=\"$1\" temp updated"
set end of scriptLines to "    updated=$(date '+%Y-%m-%d %H:%M:%S %z')"
set end of scriptLines to "    temp=$(mktemp \"${SESSION}.XXXXXXXX\") || return 1"
set end of scriptLines to "    if /usr/bin/perl -MJSON::PP -MEncode -e '"
set end of scriptLines to "        my %session;"
set end of scriptLines to "        while (@ARGV) {"
set end of scriptLines to "            my $key = shift @ARGV;"
set end of scriptLines to "            my $value = shift @ARGV;"
set end of scriptLines to "            $session{$key} = Encode::decode(q(UTF-8), $value, Encode::FB_CROAK);"
set end of scriptLines to "        }"
set end of scriptLines to "        binmode STDOUT, q(:raw) or die $!;"
set end of scriptLines to "        print JSON::PP->new->utf8->pretty->canonical->encode(\\%session) or die $!;"
set end of scriptLines to "        close STDOUT or die $!;"
set end of scriptLines to "    ' -- started_at \"$STARTED\" last_run \"$updated\" status \"$state\" \\"
set end of scriptLines to "         destination \"$DESTINATION\" organisation \"$EXPORT_ORGANISATION\" \\"
set end of scriptLines to "         versions \"$EXPORT_VERSION\" media \"$EXPORT_MEDIA\" \\"
set end of scriptLines to "         download_missing \"$CLOUD_STATUS\" incremental_export \"$UPDATE_STATUS\" \\"
set end of scriptLines to "         operation \"$OPERATION\" previous_run \"$PREVIOUS_RUN\" > \"$temp\" &&"
set end of scriptLines to "       /bin/mv -f \"$temp\" \"$SESSION\"; then"
set end of scriptLines to "        return 0"
set end of scriptLines to "    fi"
set end of scriptLines to "    /bin/rm -f \"$temp\""
set end of scriptLines to "    return 1"
set end of scriptLines to "}"
set end of scriptLines to ""

-- Prepare log files and session status
set end of scriptLines to "# Prepare logs before starting; record real results only"
set end of scriptLines to ": > \"$PROGRESS_LOG\""
set end of scriptLines to ": > \"$AUDIT_LOG\""
set end of scriptLines to "if ! write_session RUNNING; then"
set end of scriptLines to "    echo 'ERROR: Unable to save export session.' | tee -a \"$PROGRESS_LOG\" \"$AUDIT_LOG\""
set end of scriptLines to "    exit 1"
set end of scriptLines to "fi"
set end of scriptLines to "FINAL_STATUS=FAILED"
set end of scriptLines to ""

-- Finalise export session
set end of scriptLines to "finish() {"
set end of scriptLines to "    local rc=$? elapsed"
set end of scriptLines to "    trap - EXIT INT TERM HUP"
set end of scriptLines to "    set +e"
set end of scriptLines to "    elapsed=$(( $(date +%s) - START_SECONDS ))"
set end of scriptLines to "    if [ \"$rc\" -eq 130 ] || [ \"$rc\" -eq 143 ] || [ \"$rc\" -eq 129 ]; then"
set end of scriptLines to "        FINAL_STATUS=INTERRUPTED"
set end of scriptLines to "    fi"
set end of scriptLines to "    if ! write_session \"$FINAL_STATUS\"; then"
set end of scriptLines to "        echo 'WARNING: Could not save final session status.' | tee -a \"$PROGRESS_LOG\" \"$AUDIT_LOG\""
set end of scriptLines to "    fi"
set end of scriptLines to "    {"
set end of scriptLines to "        echo"
set end of scriptLines to "        echo '========================================'"
set end of scriptLines to "        echo 'EXPORT SESSION SUMMARY'"
set end of scriptLines to "        echo '========================================'"
set end of scriptLines to "        echo \"Started: $STARTED\""
set end of scriptLines to "        echo \"Finished: $(date '+%Y-%m-%d %H:%M:%S %z')\""
set end of scriptLines to "        printf 'Duration: %02d:%02d:%02d\\n' \"$((elapsed/3600))\" \"$((elapsed%3600/60))\" \"$((elapsed%60))\""
set end of scriptLines to "        echo \"Status: $FINAL_STATUS\""
set end of scriptLines to "        echo \"Exit status: $rc\""
set end of scriptLines to "        if [ -n \"${SUMMARY:-}\" ]; then"
set end of scriptLines to "            echo \"$SUMMARY\""
set end of scriptLines to "        fi"
set end of scriptLines to "        if [ ! -s \"$REPORT\" ]; then"
set end of scriptLines to "            echo 'CSV report unavailable or incomplete.'"
set end of scriptLines to "        fi"
set end of scriptLines to "        echo"
set end of scriptLines to "        echo \"Session file: $SESSION\""
set end of scriptLines to "        echo \"Audit log: $AUDIT_LOG\""
set end of scriptLines to "        echo \"Progress log: $PROGRESS_LOG\""
set end of scriptLines to "        echo \"CSV report: $REPORT\""
set end of scriptLines to "    } | tee -a \"$PROGRESS_LOG\" \"$AUDIT_LOG\""
set end of scriptLines to "    /bin/rm -f \"$0\""
set end of scriptLines to "    exit \"$rc\""
set end of scriptLines to "}"
set end of scriptLines to ""

-- Error and interruption handling
set end of scriptLines to "trap finish EXIT"
set end of scriptLines to "trap 'exit 130' INT"
set end of scriptLines to "trap 'exit 143' TERM"
set end of scriptLines to "trap 'exit 129' HUP"
set end of scriptLines to ""

-- Run export
set end of scriptLines to "# Run the existing export engine with timestamped readable output"
set end of scriptLines to "run_export() ("
set end of scriptLines to "    set -e"
set end of scriptLines to "    echo '========================================'"
set end of scriptLines to "    echo 'APPLE PHOTOS EXPORT'"
set end of scriptLines to "    echo '========================================'"
set end of scriptLines to "    echo \"Started: $STARTED\""
set end of scriptLines to "    echo \"Operation: $OPERATION\""
set end of scriptLines to "    echo \"Previous run: $PREVIOUS_RUN\""
set end of scriptLines to "    echo \"Destination: $DESTINATION\""
set end of scriptLines to "    echo \"Organisation: $EXPORT_ORGANISATION\""
set end of scriptLines to "    echo \"Versions: $EXPORT_VERSION\""
set end of scriptLines to "    echo \"Media Type: $EXPORT_MEDIA\""
set end of scriptLines to "    echo \"iCloud Downloads: $CLOUD_STATUS\""
set end of scriptLines to "    echo \"Incremental Export: $UPDATE_STATUS\""
set end of scriptLines to "    echo"
set end of scriptLines to "    echo \"Session file: $SESSION\""
set end of scriptLines to "    echo \"Audit log: $AUDIT_LOG\""
set end of scriptLines to "    echo \"Progress log: $PROGRESS_LOG\""
set end of scriptLines to "    echo \"Export report: $REPORT\""
set end of scriptLines to "    echo"

-- Check OSXPhotos installation
set end of scriptLines to "    echo 'Checking OSXPhotos installation...'"
set end of scriptLines to "    if [ ! -x \"$OSXPHOTOS\" ]; then"
set end of scriptLines to "        echo 'Installing OSXPhotos...'"
set end of scriptLines to "        if [ ! -x \"$UV\" ]; then"
set end of scriptLines to "            echo 'Installing UV package manager...'"
set end of scriptLines to "            /usr/bin/curl -LsSf https://astral.sh/uv/install.sh | env UV_INSTALL_DIR=\"$BIN_DIRECTORY\" /bin/sh"
set end of scriptLines to "        fi"
set end of scriptLines to "        export UV_TOOL_BIN_DIR=\"$BIN_DIRECTORY\""
set end of scriptLines to "        \"$UV\" tool install --python \"$PYTHON_VERSION\" osxphotos"
set end of scriptLines to "    fi"
set end of scriptLines to ""

-- Start photo export
set end of scriptLines to "    \"$OSXPHOTOS\" --version"
set end of scriptLines to "    echo"
set end of scriptLines to "    echo 'STARTING PHOTO EXPORT'"
set end of scriptLines to "    echo 'Press Control+C to stop the export.'"
set end of scriptLines to "    echo"
set end of scriptLines to "    export PYTHONUNBUFFERED=1"
set end of scriptLines to "    export NO_COLOR=1"

-- OSXPhotos export command
set exportCommand to "    /usr/bin/caffeinate -dims \"$OSXPHOTOS\" export \"$DESTINATION\""
set exportCommand to exportCommand & " " & exportArguments
set exportCommand to exportCommand & " --verbose --verbose --timestamp --no-progress --theme plain --report \"$REPORT\""
set end of scriptLines to exportCommand
set end of scriptLines to " )"
set end of scriptLines to ""

-- Permanent diagnostic and audit logging
set end of scriptLines to "# Keep complete diagnostics and a readable audit of reported events."
set end of scriptLines to "# Preserve exact OSXPhotos wording, including its error messages."
set end of scriptLines to "set +e"
set end of scriptLines to "export AUDIT_LOG"
set end of scriptLines to "run_export 2>&1 | /usr/bin/tee -a \"$PROGRESS_LOG\" | /usr/bin/awk '"
set end of scriptLines to "{"
set end of scriptLines to "    print"
set end of scriptLines to "    fflush()"
set end of scriptLines to "    line=tolower($0)"
set end of scriptLines to "    if (line ~ /exported|exporting|copied|updated|skipped|missing|error|failed|warning|processed:|elapsed time:|^started:|^operation:|^previous run:|^destination:|^organisation:|^versions:|^media type:|^icloud downloads:|^incremental export:|^checking|^installing|^starting|^apple photos export|^====/) {"
set end of scriptLines to "        print >> ENVIRON[\"AUDIT_LOG\"]"
set end of scriptLines to "        fflush(ENVIRON[\"AUDIT_LOG\"])"
set end of scriptLines to "    }"
set end of scriptLines to "}'"
set end of scriptLines to "PIPE_RESULTS=(\"${PIPESTATUS[@]}\")"
set end of scriptLines to "set -e"
set end of scriptLines to ""

-- Check export and logging results
set end of scriptLines to "EXPORT_RC=${PIPE_RESULTS[0]}"
set end of scriptLines to "if [ \"$EXPORT_RC\" -eq 130 ] || [ \"$EXPORT_RC\" -eq 143 ] || [ \"$EXPORT_RC\" -eq 129 ]; then"
set end of scriptLines to "    exit \"$EXPORT_RC\""
set end of scriptLines to "fi"
set end of scriptLines to "if [ \"${PIPE_RESULTS[1]}\" -ne 0 ] || [ \"${PIPE_RESULTS[2]}\" -ne 0 ]; then"
set end of scriptLines to "    echo 'ERROR: Log writing failed.'"
set end of scriptLines to "    exit 1"
set end of scriptLines to "fi"
set end of scriptLines to "if [ \"$EXPORT_RC\" -ne 0 ]; then"
set end of scriptLines to "    exit \"$EXPORT_RC\""
set end of scriptLines to "fi"
set end of scriptLines to ""

-- Determine completion status using actual OSXPhotos results
set end of scriptLines to "# Use the native summary, not a guessed count or exit code alone."
set end of scriptLines to "SUMMARY=$(/usr/bin/grep -E 'Processed:.*missing:.*error:' \"$PROGRESS_LOG\" | /usr/bin/tail -n 1 || true)"
set end of scriptLines to "if [ -n \"$SUMMARY\" ]; then"
set end of scriptLines to "    if printf '%s\\n' \"$SUMMARY\" | /usr/bin/grep -Eq 'missing: [1-9][0-9]*|error: [1-9][0-9]*'; then"
set end of scriptLines to "        FINAL_STATUS='COMPLETED WITH ERRORS'"
set end of scriptLines to "    elif printf '%s\\n' \"$SUMMARY\" | /usr/bin/grep -Eq 'missing: 0, error: 0([^0-9]|$)' && [ -s \"$REPORT\" ]; then"
set end of scriptLines to "        FINAL_STATUS=COMPLETED"
set end of scriptLines to "    else"
set end of scriptLines to "        FINAL_STATUS='FINISHED - CHECK REPORT'"
set end of scriptLines to "    fi"
set end of scriptLines to "else"
set end of scriptLines to "    FINAL_STATUS='FINISHED - CHECK REPORT'"
set end of scriptLines to "fi"
set end of scriptLines to "exit 0"
set end of scriptLines to ""

-- Join script lines using Unix line endings
set previousDelimiters to AppleScript's text item delimiters
set AppleScript's text item delimiters to linefeed
set scriptContent to scriptLines as text
set AppleScript's text item delimiters to previousDelimiters

-- Save shell script
try
	set writeCommand to "/usr/bin/printf '%s' " & quoted form of scriptContent
	set writeCommand to writeCommand & " > " & quoted form of scriptPath
	do shell script writeCommand
	do shell script "/bin/chmod 700 " & quoted form of scriptPath
	do shell script "/bin/bash -n " & quoted form of scriptPath
on error errorMessage
	display dialog "Unable to create shell script:" & return & errorMessage buttons {"OK"} default button "OK" with title applicationName
	return
end try

-- Acquire the export lock before starting the launcher
-- The inherited file descriptor holds the lock until the process exits
set lockLauncher to "$^F=1024; my $path=shift; open(my $f,q(>>),$path) or die $!; flock($f,6) or die q(Another export is already running.); exec @ARGV or die $!;"
set terminalCommand to "/usr/bin/perl -e " & quoted form of lockLauncher & " " & quoted form of lockPath & " /bin/bash " & quoted form of scriptPath

-- Launch shell script in Terminal
try
	tell application "Terminal"
		activate
		do script terminalCommand
	end tell
on error errorMessage
	display dialog "Unable to launch Terminal:" & return & errorMessage buttons {"OK"} default button "OK" with title applicationName
end try

-- Read a string from the saved JSON session using Perl JSON::PP
on readSessionValue(sessionFile, keyName)
	set perlCode to "my ($file,$key)=@ARGV; open(my $fh,q(<:raw),$file) or die $!; local $/; my $raw=<$fh>; close $fh; my $data=JSON::PP->new->utf8->decode($raw); die q(Invalid session) unless ref($data) eq q(HASH); die q(Invalid session field) unless exists($data->{$key}) && defined($data->{$key}) && !ref($data->{$key}); binmode STDOUT,q(:raw); print Encode::encode(q(UTF-8),$data->{$key});"
	set readCommand to "/usr/bin/perl -MJSON::PP -MEncode -e " & quoted form of perlCode
	set readCommand to readCommand & " -- " & quoted form of sessionFile
	set readCommand to readCommand & " " & quoted form of keyName
	return do shell script readCommand
end readSessionValue