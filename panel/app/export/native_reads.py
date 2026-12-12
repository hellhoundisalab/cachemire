"""Descriptor-relative, fail-closed native export reads (Linux panel)."""
import json
import os
import stat
from contextlib import ExitStack
from pathlib import Path

MANIFEST = 'export-manifest.json'


def parts(key):
    names = key.split('/')
    if any(n in ('', '.', '..') or '\\' in n or ':' in n or '\0' in n for n in names):
        raise ValueError('invalid export name')
    return names


def walk(stack, parent, names):
    if os.open not in os.supports_dir_fd or not hasattr(os, 'O_NOFOLLOW'):
        raise ValueError('safe lookup unavailable')
    for name in names:
        parent = os.open(name, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=parent)
        stack.callback(os.close, parent)
    return parent


def root(stack, path):
    path = Path(path).absolute()
    if '..' in path.parts:
        raise ValueError('invalid root')
    return walk(stack, None, path.parts)


def regular(stack, directory, name):
    fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=directory)
    stack.callback(os.close, fd)
    info = os.fstat(fd)
    if not stat.S_ISREG(info.st_mode):
        raise ValueError('not a regular file')
    return fd, info


def bucket_files(stack, buckets_root, bucket):
    if len(parts(bucket)) != 1:
        raise ValueError('invalid bucket')
    directory = walk(stack, root(stack, buckets_root), [bucket])
    with ExitStack() as local:
        fd, _ = regular(local, directory, MANIFEST)
        with os.fdopen(fd, encoding='utf-8', closefd=False) as stream:
            manifest = json.load(stream)
    if isinstance(manifest, dict) and manifest.get('bucket', bucket) != bucket:
        raise ValueError('bucket mismatch')
    files = manifest.get('files') if isinstance(manifest, dict) else manifest
    if not isinstance(files, list) or not all(isinstance(e, dict) and isinstance(e.get('path') or e.get('key'), str) for e in files):
        raise ValueError('invalid manifest')
    return directory, files


def olah_blocks(stack, olah_root, entry, names):
    # The legacy absolute hint is never opened. Map only canonical cache paths
    # ending in this exact object key into the configured Olah files root.
    hint = entry['olah_dir']
    if not olah_root or not isinstance(hint, str):
        raise ValueError('no trusted Olah source')
    relative = Path(hint).relative_to(olah_root)
    source = parts(relative.as_posix())
    if (hint != str(Path(olah_root).joinpath(*source)) or
            len(source) < len(names) + 4 or source[0] not in ('models', 'datasets') or
            source[-len(names)-2] != 'resolve' or source[-len(names):] != names):
        raise ValueError('not a cached revision object')
    return walk(stack, root(stack, olah_root), [*source, 'blocks'])
