"""Administrative export lifecycle. The panel exclusively owns its private state root."""
import hashlib
import json
import os
import re
import shutil
import tempfile
import uuid
from contextlib import ExitStack, contextmanager
from pathlib import Path

from .native_reads import MANIFEST, parts, regular, root, walk
from .planner import plan_export, source


def bucket_name(value):
    if not isinstance(value, str) or not re.fullmatch(r'[a-z0-9][a-z0-9-]{1,61}[a-z0-9]', value):
        raise ValueError('bucket must be 3-63 lowercase letters, digits or hyphens')
    return value


class ExportBuilder:
    def __init__(self, export_root):
        self.base = Path(export_root).absolute()
        self.buckets = self.base / 'buckets'
        self.owners = self.base / 'owners'
        for directory in (self.base, self.buckets, self.owners):
            directory.mkdir(mode=0o700, parents=True, exist_ok=True)
            with ExitStack() as stack:
                root(stack, directory)

    @contextmanager
    def locked(self, bucket):
        import fcntl
        bucket_name(bucket)
        with ExitStack() as stack:
            directory = root(stack, self.base)
            fcntl.flock(directory, fcntl.LOCK_EX)
            yield

    def available(self, bucket):
        bucket_name(bucket)
        if os.path.lexists(self.buckets/bucket) or os.path.lexists(self.owners/bucket):
            raise ValueError('bucket already exists or is reserved')

    def prepare(self, cfg, body, creating=False):
        path = source(cfg, body)
        if creating or 'bucket' in body:
            self.available(body.get('bucket'))
        mode = os.getenv('PANEL_EXPORT_MODE', '').strip().lower()
        if mode == 's3' or (mode != 'native' and (os.getenv('PANEL_S3_URL') or os.getenv('PANEL_S3_INTERNAL_URL'))):
            raise ValueError('remote publication disabled: exclusive ownership cannot be verified')
        if path.is_relative_to(self.base) or self.base.is_relative_to(path):
            raise ValueError('overlapping source and export directories')
        return path, plan_export(path, body['revision'], body.get('selection', 'all'))

    def owned(self, bucket, expected=None):
        bucket_name(bucket)
        with ExitStack() as stack:
            fd = root(stack, self.buckets/bucket)
            owner, _ = regular(stack, root(stack, self.owners), bucket)
            mf, _ = regular(stack, fd, MANIFEST)
            with os.fdopen(owner, closefd=False) as stream:
                record = json.load(stream)
            with os.fdopen(mf, 'rb', closefd=False) as stream:
                raw = stream.read()
                manifest = json.loads(raw)
            st = os.fstat(fd)
            if (not isinstance(manifest, dict) or manifest.get('bucket') != bucket or
                    not isinstance(record, list) or record[:4] != [bucket, manifest.get('export_id'), st.st_dev, st.st_ino] or
                    record[4:] not in ([], [hashlib.sha256(raw).hexdigest()]) or
                    (expected is not None and manifest['export_id'] != expected)):
                raise ValueError('not the confirmed managed export')
            return manifest

    def build(self, cfg, body, gateway, progress=None):
        bucket = body.get('bucket')
        with self.locked(bucket):
            path, plan = self.prepare(cfg, body, creating=True)
            if plan.missing_files:
                raise ValueError('source revision is incomplete')
            ident = uuid.uuid4().hex
            with tempfile.TemporaryDirectory(dir=self.base) as tmp, ExitStack() as stack:
                stage = Path(tmp)/'payload'
                stage.mkdir()
                fd = root(stack, path)
                for entry in plan.files:
                    if entry.get('olah_blocks'):
                        continue  # Native reads reopen all components without following links.
                    key = entry['path']
                    *dirs, name = parts(key)
                    dest = stage/key
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    with ExitStack() as local:
                        src, _ = regular(local, walk(local, fd, dirs), name)
                        with os.fdopen(src, 'rb', closefd=False) as inp, dest.open('xb') as out:
                            shutil.copyfileobj(inp, out)
                    if dest.stat().st_size != entry['size']:
                        raise ValueError('source changed during export')
                    with dest.open('rb') as inp:
                        entry['sha256'] = hashlib.file_digest(inp, 'sha256').hexdigest()
                    if progress:
                        progress(key, entry['size'])
                manifest = {'bucket': bucket, 'export_id': ident, 'commit_sha': plan.commit_sha,
                                'files': plan.files, 'total_size': plan.total_size}
                (stage/MANIFEST).write_text(json.dumps(manifest), encoding='utf8')
                st = stage.stat()
                # A crash between reservation and publish leaves an unavailable name, never an adopted directory.
                with (self.owners/bucket).open('x') as stream:
                    json.dump([bucket, ident, st.st_dev, st.st_ino, hashlib.sha256((stage/MANIFEST).read_bytes()).hexdigest()], stream)
                import ctypes
                libc = ctypes.CDLL(None, use_errno=True)
                if libc.renameat2(-100, os.fsencode(stage), -100, os.fsencode(self.buckets/bucket), 1):
                    (self.owners/bucket).unlink()
                    raise ValueError('exclusive publish failed')
                return manifest, gateway.issue_credentials(bucket, 'admin')

    def delete_export(self, bucket, confirmation, ident, gateway):
        with self.locked(bucket):
            if confirmation != bucket or not isinstance(ident, str) or not ident:
                raise ValueError('confirm bucket and export_id')
            self.remove_owned(bucket, ident, gateway)

    def remove_owned(self, bucket, ident, gateway):
        """Caller holds the lifecycle lock, including throughout source deletion."""
        self.owned(bucket, ident)
        gateway.revoke_credentials(bucket)
        shutil.rmtree(self.buckets/bucket)
        (self.owners/bucket).unlink()
