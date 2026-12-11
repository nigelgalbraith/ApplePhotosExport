#!/bin/bash

# ============================================================
# Module:       ProcessUtils
# Description:  Process locking utilities.
# ============================================================

# Execute a command with an exclusive inherited process lock
run_with_lock() {
    /usr/bin/perl -e '$^F=1024; my $path=shift; open(my $f,q(>>),$path) or die $!; flock($f,6) or exit 75; exec @ARGV or die $!;' "$@"
}
