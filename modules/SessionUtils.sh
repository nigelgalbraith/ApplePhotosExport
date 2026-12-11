#!/bin/bash

# ============================================================
# Module:       SessionUtils
# Description:  Read and atomically write JSON sessions.
# ============================================================

# Check JSON support
check_json_support() {
    /usr/bin/perl -MJSON::PP -MEncode -e 1
}

# Read a string from a JSON session
read_session_value() {
    /usr/bin/perl -MJSON::PP -MEncode -e 'my ($file,$key)=@ARGV; open(my $fh,q(<:raw),$file) or die $!; local $/; my $raw=<$fh>; close $fh; my $data=JSON::PP->new->utf8->decode($raw); die q(Invalid session) unless ref($data) eq q(HASH); die q(Invalid session field) unless exists($data->{$key}) && defined($data->{$key}) && !ref($data->{$key}); binmode STDOUT,q(:raw); print Encode::encode(q(UTF-8),$data->{$key});' -- "$1" "$2"
}

# Write key/value pairs to a JSON session atomically
write_json_session() {
    local session="$1" temp
    shift
    temp=$(/usr/bin/mktemp "${session}.XXXXXXXX") || return 1
    if /usr/bin/perl -MJSON::PP -MEncode -e '
        my %session;
        die q(Invalid key/value pairs) if @ARGV % 2;
        while (@ARGV) {
            my $key = shift @ARGV;
            my $value = shift @ARGV;
            $session{$key} = Encode::decode(q(UTF-8), $value, Encode::FB_CROAK);
        }
        binmode STDOUT, q(:raw) or die $!;
        print JSON::PP->new->utf8->pretty->canonical->encode(\%session) or die $!;
        close STDOUT or die $!;
    ' -- "$@" > "$temp" && /bin/mv -f "$temp" "$session"; then
        return 0
    fi
    /bin/rm -f "$temp"
    return 1
}
