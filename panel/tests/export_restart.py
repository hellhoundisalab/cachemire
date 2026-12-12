"""Disposable integration driver. Run via tests/export_restart.sh, never on a deployment."""
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import boto3
import httpx
from botocore.config import Config
from botocore.exceptions import EndpointConnectionError


def until(fn, timeout=90):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if result := fn():
            return result
        time.sleep(.025)
    raise AssertionError(f'timed out: {fn}')


def main(base):
    bucket = 'retry-fixture'
    url = 'http://fixture:9000'
    s3 = boto3.client('s3', endpoint_url=url, aws_access_key_id='testpublisher',
                      aws_secret_access_key='disposable-secret', region_name='us-east-1',
                      config=Config(retries={'total_max_attempts': 1}))
    def ready():
        try:
            return s3.list_buckets()
        except EndpointConnectionError:
            return False
    until(ready)
    s3.create_bucket(Bucket=bucket)
    env = dict(os.environ, PANEL_HOST='127.0.0.1', PANEL_DEV='1', PANEL_NO_HEALTH='1',
               PANEL_DATA=str(base/'data'), PANEL_STATE=str(base/'state'), PANEL_EXPORT_MODE='s3',
               PANEL_S3_BUCKET=bucket, PANEL_S3_URL=url, PANEL_S3_ACCESS_KEY='testpublisher',
               PANEL_S3_SECRET_KEY='disposable-secret')
    weights = base/'data/olah/repos/files/models/demo/model/resolve/commit123/weights.gguf'
    weights.parent.mkdir(parents=True)
    with weights.open('wb') as out:
        out.truncate(128 * 1024**2 + 1)
    with weights.open('rb') as src:
        expected = hashlib.file_digest(src, 'sha256').hexdigest()
    api = httpx.Client(base_url='http://127.0.0.1:8097', headers={'X-Panel': '1'}, timeout=90)
    def login():
        try:
            return api.get('/auth/dev-login?user=admin&groups=admins').status_code in (302, 303)
        except httpx.ConnectError:
            return False
    def uploads():
        return s3.list_multipart_uploads(Bucket=bucket).get('Uploads', [])
    def start():
        return subprocess.Popen([sys.executable, '-m', 'app'], env=env)
    proc = start()
    try:
        until(login)
        res = api.post('/api/exports', json={'model': 'demo/model', 'revision': 'commit123', 'async': True})
        assert res.status_code == 202, res.text
        jid, ident = res.json()['job_id'], res.json()['export_id']
        [upload] = until(uploads)
        key = ident + '/weights.gguf'
        assert upload['Key'] == key
        parts = until(lambda: s3.list_parts(Bucket=bucket, Key=key, UploadId=upload['UploadId']).get('Parts'))
        proc.kill()
        proc.wait(timeout=10)
        assert [u['UploadId'] for u in uploads()] == [upload['UploadId']]
        proc = start()
        until(login)
        orig = api.get(f'/api/jobs/{jid}').raise_for_status().json()
        assert orig['params']['export_id'] == ident and orig['error'] == 'panel restarted'
        retry = api.post(f'/api/jobs/{jid}/retry').raise_for_status().json()['id']
        def finished():
            job = api.get(f'/api/jobs/{retry}').raise_for_status().json()
            assert job['state'] != 'failed', job
            return job if job['state'] == 'done' else None
        assert until(finished)['params']['export_id'] == ident
        [export] = api.get('/api/exports').raise_for_status().json()
        manifest = export['manifest']
        mk = ident+'/export-manifest.json'
        assert manifest == json.loads(s3.get_object(Bucket=bucket, Key=mk)['Body'].read())
        assert manifest['status'] == 'published' and manifest['export_id'] == ident
        assert {o['Key'] for o in s3.list_objects_v2(Bucket=bucket)['Contents']} == {key, mk}
        with s3.get_object(Bucket=bucket, Key=key)['Body'] as body:
            actual = hashlib.sha256()
            while block := body.read(1024**2):
                actual.update(block)
        assert actual.hexdigest() == expected == manifest['files'][0]['sha256']
        assert uploads() == []
        print(f'jobs={jid}->{retry} export={ident} bytes={weights.stat().st_size} parts_before_kill={len(parts)} sha256={expected} prefixes=1 uploads=0')
    finally:
        proc.kill()
        proc.wait(timeout=10)
        api.close()


if __name__ == '__main__':
    with tempfile.TemporaryDirectory() as tmp:
        main(Path(tmp))
