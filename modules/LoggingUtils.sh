#!/bin/bash

# ============================================================
# Module:       LoggingUtils
# Description:  Generic progress and audit log utilities.
# ============================================================

# Create a unique log timestamp
get_log_timestamp() {
    /bin/date +%Y-%m-%d_%H-%M-%S
}

# Filter a live stream into an audit log
filter_audit() {
    local audit_log="$1" pattern="$2"
    AUDIT_LOG="$audit_log" AUDIT_PATTERN="$pattern" /usr/bin/awk '{
        print
        fflush()
        if (tolower($0) ~ ENVIRON["AUDIT_PATTERN"]) {
            print >> ENVIRON["AUDIT_LOG"]
            fflush(ENVIRON["AUDIT_LOG"])
        }
    }'
}
