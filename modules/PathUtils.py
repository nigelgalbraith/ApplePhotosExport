# ============================================================
# Module:       PathUtils
# Description:  Filesystem validation and copy safety.
# ============================================================

import os
import stat
import unicodedata
from pathlib import Path


def normalise_name(name):
    return unicodedata.normalize('NFD', name.casefold())


def resolve_path(value):
    path = Path(value)
    resolved = path.resolve(strict=True)
    if '\n' in str(resolved) or '\r' in str(resolved):
        raise ValueError('Paths containing line breaks are unsupported')
    return resolved


def validate_destination(value, log_name):
    destination = resolve_path(value)
    if destination == Path('/') or not destination.is_dir() or not os.access(destination, os.W_OK):
        raise ValueError('Select a writable destination other than the filesystem root')
    logs = destination / log_name
    if logs.is_symlink():
        raise ValueError('Unsafe log directory')
    logs.mkdir(exist_ok=True)
    if not os.access(logs, os.W_OK):
        raise ValueError('Log directory is not writable')
    return destination, logs


def paths_overlap(first, second):
    return first == second or first in second.parents or second in first.parents


def validate_source(value, destination, sources, log_name):
    path = Path(value)
    if path.is_symlink():
        raise ValueError('Symbolic link source')
    source = resolve_path(path)
    if source == Path('/') or not os.access(source, os.R_OK) or not (source.is_file() or source.is_dir()):
        raise ValueError('Unavailable or unsupported source')
    name = normalise_name(source.name)
    if name == normalise_name(log_name) or paths_overlap(source, destination):
        raise ValueError('Source overlaps destination or logs')
    target = destination / source.name
    if target.is_symlink():
        raise ValueError('Symbolic link target')
    if target.exists():
        resolved = target.resolve(strict=True)
        if paths_overlap(source, resolved) or source.samefile(target) or source.is_dir() != target.is_dir():
            raise ValueError('Conflicting destination')
    for other in sources:
        other_name = normalise_name(other.name)
        if paths_overlap(source, other) or source.samefile(other) or name == other_name:
            raise ValueError('Duplicate or overlapping sources')
        other_target = destination / other.name
        if target.exists() and other_target.exists() and target.samefile(other_target):
            raise ValueError('Conflicting destination names')
    return source


def validate_copy_tree(source, target):
    pending = [(source, target)]
    while pending:
        current, output = pending.pop()
        info = current.lstat()
        kind = stat.S_IFMT(info.st_mode)
        if kind not in (stat.S_IFREG, stat.S_IFDIR):
            raise ValueError(f'Unsupported source: {current}')
        try:
            existing = output.lstat()
        except FileNotFoundError:
            existing = None
        if existing is not None:
            if stat.S_IFMT(existing.st_mode) != kind or (kind == stat.S_IFREG and existing.st_nlink > 1):
                raise ValueError(f'Unsafe destination: {output}')
            if (info.st_dev, info.st_ino) == (existing.st_dev, existing.st_ino):
                raise ValueError(f'Source and destination are identical: {current}')
        if kind == stat.S_IFDIR:
            names = set()
            for child in current.iterdir():
                name = normalise_name(child.name)
                if name in names:
                    raise ValueError(f'Conflicting source names: {child}')
                names.add(name)
                pending.append((child, output / child.name))
