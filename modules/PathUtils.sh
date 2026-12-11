#!/bin/bash

# ============================================================
# Module:       PathUtils
# Description:  Filesystem validation and directory creation.
# ============================================================

# Create directory
create_directory() {
    /bin/mkdir -p -- "$1"
}

# Validate writable directory
validate_writable_directory() {
    [[ -d "$1" && -w "$1" ]]
}

# Resolve an existing path without following a trailing separator blindly
resolve_existing_path() {
    /usr/bin/perl -MCwd=abs_path -e 'my $p=shift; die q(Path unavailable) unless -e $p; my $r=abs_path($p); die q(Cannot resolve path) unless defined $r; die q(Line breaks unsupported) if $r =~ /[\r\n]/; print $r;' -- "$1"
}

# Test whether paths are equal or one contains the other
paths_overlap() {
    local first="${1%/}" second="${2%/}"
    [[ "$first" == "$second" || "$first/" == "$second/"* || "$second/" == "$first/"* ]]
}

# Compare names conservatively across case-insensitive and normalising filesystems
normalise_path_name() {
    /usr/bin/perl -MEncode -MUnicode::Normalize -e 'my $s=Encode::decode(q(UTF-8),shift,Encode::FB_CROAK); print Encode::encode(q(UTF-8),Unicode::Normalize::NFD(lc Unicode::Normalize::NFD($s)));' -- "$1"
}

# Reject incompatible existing entries and unsafe destination links
validate_copy_tree() {
    /usr/bin/perl -MFile::Find -MEncode -MUnicode::Normalize -e '
        my ($source,$target)=@ARGV;
        local $SIG{__WARN__}=sub { die @_ };
        my %names;
        find({no_chdir=>1, wanted=>sub {
            my $p=$File::Find::name;
            my $relative=substr($p,length($source));
            my $q=$target.$relative;
            my $key=Unicode::Normalize::NFD(lc Unicode::Normalize::NFD(Encode::decode(q(UTF-8),$relative,Encode::FB_CROAK)));
            die qq(Conflicting source names: $p\n) if $names{$key}++;
            my @s=lstat($p); die qq(Cannot inspect source: $p\n) unless @s;
            die qq(Unsupported source type: $p\n) unless -f _ || -d _;
            my $source_type=$s[2]&0170000;
            my @d=lstat($q);
            return unless @d;
            die qq(Unsafe destination entry: $q\n) if -l _ || ($d[2]&0170000)!=$source_type || (($d[2]&0170000)==0100000 && $d[3]>1);
            die qq(Source and destination are the same file: $p\n) if $s[0]==$d[0] && $s[1]==$d[1];
        }},$source);
    ' -- "$1" "$2"
}
