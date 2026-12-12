"""Read-only inspection of native exports. Call under the builder's lifecycle lock."""
import hashlib
import os
import struct
from contextlib import ExitStack
from pathlib import Path

from ..scan.olah import HEADER, HEADER_SIZE
from .native_reads import MANIFEST, parts, regular, root, walk
from .planner import source_root


def entries(cfg, manifest):
    seen = set()
    result = []
    for item in manifest['files']:
        key, size = item['path'], item['size']
        names = parts(key)
        if names[0] == MANIFEST or key in seen or type(size) is not int or size < 0:
            raise ValueError('invalid manifest entry')
        seen.add(key)
        location = None
        if 'olah_dir' in item or 'olah_blocks' in item:
            hint = item['olah_dir']
            base = source_root(cfg)
            path = parts(Path(hint).relative_to(base).as_posix())
            prefix = path[:-len(names)]
            if (item['olah_blocks'] is not True or type(item['block_size']) is not int or item['block_size'] <= 0 or
                    len(prefix) not in (4, 5) or prefix[0] not in ('models', 'datasets') or prefix[-2] != 'resolve' or
                    prefix[-1] != manifest['commit_sha'] or path[len(prefix):] != names or str(base.joinpath(*path)) != hint):
                raise ValueError('invalid source reference')
            location = prefix[0], '/'.join(prefix[1:-2]), prefix[-1], key
        elif not isinstance(item['sha256'], str) or len(item['sha256']) != 64:
            raise ValueError('invalid copied object digest')
        result.append((item, location))
    if not isinstance(manifest['files'], list) or sum(e['size'] for e, _ in result) != manifest['total_size']:
        raise ValueError('invalid manifest totals')
    return result


def check_payload(builder, bucket, refs):
    """Never recursively remove unmanifested contents, even in an owned directory."""
    files = {MANIFEST, *(item['path'] for item, loc in refs if not loc)}
    dirs = {str(parent) for key in files for parent in Path(key).parents}
    def visit(fd, prefix):
        for name in os.listdir(fd):
            key = prefix + name
            with ExitStack() as local:
                if key in files:
                    regular(local, fd, name)
                elif key in dirs:
                    visit(walk(local, fd, [name]), key + '/')
                else:
                    raise ValueError('unexpected bucket contents')
    with ExitStack() as stack:
        visit(root(stack, builder.buckets/bucket), '')


def dependencies(builder, cfg, op):
    selected = op.get('files', [op['file']] if 'file' in op else None)
    found = []
    for bucket in sorted(os.listdir(builder.owners)):
        try:
            manifest = builder.owned(bucket)
            refs = entries(cfg, manifest)
        except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
            raise ValueError(f'cannot establish dependencies for {bucket}; inspect native exports') from exc
        if any(loc and loc[:2] == (op['kind'], op['repo']) and (not op.get('rev') or loc[2] == op['rev']) and
               (selected is None or loc[3] in selected) for _, loc in refs):
            check_payload(builder, bucket, refs)
            found.append([bucket, manifest['export_id']])
    return found


def inspect_bucket(builder, cfg, bucket):
    row = {'bucket': bucket, 'status': 'unknown'}
    try:
        manifest = builder.owned(bucket)
        refs = entries(cfg, manifest)
        check_payload(builder, bucket, refs)
        row['export_id'] = manifest['export_id']
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return row
    try:
        for item, loc in refs:
            with ExitStack() as stack:
                if loc:
                    directory = root(stack, Path(item['olah_dir']))
                    fd, _ = regular(stack, directory, 'meta.bin')
                    magic, _, _, _, width, size, compression, *_ = struct.unpack(HEADER, os.read(fd, HEADER_SIZE))
                    if (magic, width, size, compression) != (b'OLAH', item['block_size'], item['size'], 0):
                        raise ValueError('Olah header mismatch')
                    blocks = walk(stack, directory, ['blocks'])
                    for i in range((size + width - 1) // width):
                        with ExitStack() as one:
                            _, st = regular(one, blocks, f'block_{i:08d}.bin')
                            if st.st_size != min(width, size - i * width):
                                raise ValueError('block length mismatch')
                else:
                    *dirs, name = parts(item['path'])
                    fd, st = regular(stack, walk(stack, root(stack, builder.buckets/bucket), dirs), name)
                    with os.fdopen(fd, 'rb', closefd=False) as inp:
                        if st.st_size != item['size'] or hashlib.file_digest(inp, 'sha256').hexdigest() != item['sha256']:
                            raise ValueError('object mismatch')
        row['status'] = 'healthy'
    except FileNotFoundError:
        row['status'] = 'missing'
    except (ValueError, struct.error):
        row['status'] = 'corrupt'
    except OSError:
        pass  # Permission errors and unsafe/unreadable paths are not grounds for deletion.
    return row


def scan(builder, cfg):
    with builder.locked('scan'):
        return [inspect_bucket(builder, cfg, b) for b in sorted(set(os.listdir(builder.owners)) | set(os.listdir(builder.buckets)))]


def repair(builder, cfg, body, gateway):
    bucket = body['bucket']
    with builder.locked(bucket):
        current = inspect_bucket(builder, cfg, bucket)
        if (cfg.is_read_only('olah') or body.get('confirm') != bucket or current['status'] not in ('missing', 'corrupt') or
                body.get('status') != current['status'] or body.get('export_id') != current['export_id']):
            raise ValueError('repair refused; scan again')
        builder.remove_owned(bucket, current['export_id'], gateway)
    return {'removed': bucket}
