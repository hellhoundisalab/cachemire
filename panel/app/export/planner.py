"""Plan and copy files through pinned descriptors, never through client paths."""
import json
import os
import re
import stat
import struct
from contextlib import ExitStack
from dataclasses import dataclass
from pathlib import Path

from ..scan.olah import HEADER, HEADER_SIZE
from .native_reads import MANIFEST, parts, regular, root, walk


@dataclass
class ExportPlan:
    commit_sha: str
    files: list
    total_size: int
    free_disk_space: int
    missing_files: list


def source_root(cfg):
    if not cfg.cachemire_config:
        return cfg.data / 'olah/repos/files'
    from ..installation.capabilities import load_installation_config
    roots = [b.storage_root for b in load_installation_config(cfg.cachemire_config)
             if b.enabled and b.kind == 'olah']
    if len(roots) != 1 or not roots[0].is_absolute():
        raise ValueError('one configured absolute Olah root required')
    return roots[0] / 'repos/files'


def source(cfg, body):
    if not cfg.export_enabled or cfg.panel_read_only or not isinstance(body, dict):
        raise ValueError('export unavailable')
    repo, rev = body.get('model'), body.get('revision')
    component = r'[A-Za-z0-9_-][A-Za-z0-9._-]*'
    if not isinstance(repo, str) or not re.fullmatch(component + '(?:/' + component + ')?', repo):
        raise ValueError('local repository id required')
    if not isinstance(rev, str) or not re.fullmatch(component, rev):
        raise ValueError('exact local revision required')
    kind = body.get('kind', 'models')
    if kind not in ('models', 'datasets'):
        raise ValueError('invalid repository type')
    return source_root(cfg).joinpath(kind, *repo.split('/'), 'resolve', rev)


def plan_export(model_dir, revision, selection='all'):
    files, missing, entries = [], [], {}
    if not isinstance(selection, str) or not (selection in ('all', 'safetensors') or re.fullmatch(r'quant:[\w.-]+', selection)):
        raise ValueError('unknown export selection')
    def scan(fd, prefix):
        for name in sorted(os.listdir(fd)):
            if name == '.git':
                continue
            parts(name)
            key = prefix + name
            if key == MANIFEST or key.startswith(MANIFEST + '/'):
                raise ValueError('reserved manifest name')
            mode = os.stat(name, dir_fd=fd, follow_symlinks=False).st_mode
            if stat.S_ISREG(mode):
                entries[key] = None
            elif stat.S_ISDIR(mode):
                with ExitStack() as local:
                    child = walk(local, fd, [name])
                    names = os.listdir(child)
                    if ('meta.bin' in names) != ('blocks' in names):
                        missing.append(key)
                        continue
                    if 'meta.bin' not in names:
                        scan(child, key + '/')
                        continue
                    meta, _ = regular(local, child, 'meta.bin')
                    raw = os.read(meta, HEADER_SIZE)
                    if len(raw) != HEADER_SIZE:
                        missing.append(key); continue
                    magic, _, _, _, block, size, comp, _, _, _ = struct.unpack(HEADER, raw)
                    if magic != b'OLAH' or not block or comp:
                        raise ValueError('unsupported Olah header')
                    blocks = walk(local, child, ['blocks'])
                    names = sorted(os.listdir(blocks))
                    if len(names) != (size + block - 1) // block:
                        missing.append(key); continue
                    for i, n in enumerate(names):
                        with ExitStack() as one:
                            _, info = regular(one, blocks, n)
                            if n != f'block_{i:08d}.bin' or info.st_size != min(block, size-i*block):
                                missing.append(key); break
                    entries[key] = dict(olah_blocks=True, olah_dir=str(Path(model_dir)/key), block_size=block, size=size)
            else:
                raise ValueError('links and special files are not export sources')
    with ExitStack() as stack:
        fd = root(stack, model_dir)
        scan(fd, '')
        selected = set(entries)
        if selection.startswith('quant:'):
            selected = {k for k in entries if k.endswith('.gguf') and selection[6:] in k.split('/')[-1]}
            if not selected:
                raise ValueError('no matching GGUF')
        elif selection == 'safetensors':
            index = 'model.safetensors.index.json'
            selected = {k for k in entries if k in (index, 'config.json', 'tokenizer.json', 'tokenizer_config.json')}
            if any(entries.values()):
                selected.update(k for k in entries if k.endswith('.safetensors'))
            else:
                indexfd, _ = regular(stack, fd, index)
                with os.fdopen(indexfd, closefd=False) as stream:
                    shards = json.load(stream)['weight_map'].values()
                for shard in shards:
                    parts(shard)
                    if shard in entries:
                        selected.add(shard)
                    else:
                        missing.append(shard)
        for k in sorted(selected):
            entry = entries[k]
            if entry is None:
                with ExitStack() as local:
                    *dirs, name = parts(k)
                    _, info = regular(local, walk(local, fd, dirs), name)
                    entry = dict(size=info.st_size)
            files.append(dict(path=k, sha256='', **entry))
        disk = os.fstatvfs(fd)
        return ExportPlan(revision, files, sum(e['size'] for e in files), disk.f_bavail * disk.f_frsize, missing)
