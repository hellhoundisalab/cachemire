"""The remote store accepts object operations only."""
import hashlib
import json
import re

import pytest
from app.config import Config
from app.export.native_reads import MANIFEST
from app.export.s3_client import ExternalExports
from app.main import create_app
from botocore.exceptions import ClientError
from fastapi.testclient import TestClient


class Objects:
    def __init__(self):
        self.data = {}
        self.deleted = []
        self.collide = False

    def put_object(self, *, Bucket, Key, Body, Metadata, IfNoneMatch):
        assert Bucket == 'private-fixture' and IfNoneMatch == '*'
        if self.collide:
            self.data[Key] = (b'foreign', {}, 'other-etag')
            self.collide = False
        if Key in self.data:
            raise ClientError({'Error': {'Code': 'PreconditionFailed'},
                               'ResponseMetadata': {'HTTPStatusCode': 412}}, 'PutObject')
        payload = Body.read()
        etag = '"' + hashlib.sha256(payload).hexdigest() + '"'
        self.data[Key] = (payload, Metadata, etag)
        return {'ETag': etag}

    def head_object(self, *, Bucket, Key):
        assert Bucket == 'private-fixture'
        if Key not in self.data:
            raise ClientError({'Error': {'Code': 'NotFound'}, 'ResponseMetadata': {'HTTPStatusCode': 404}}, 'HeadObject')
        payload, meta, tag = self.data[Key]
        return {'ETag': tag, 'Metadata': meta, 'ContentLength': len(payload)}

    def delete_object(self, *, Bucket, Key, IfMatch):
        assert Bucket == 'private-fixture' and self.data[Key][2] == IfMatch
        self.deleted.append(Key)
        del self.data[Key]
        return {}


BODY = {'model': 'demo/model', 'revision': 'commit123', 'selection': 'all'}
HEADERS = {'X-Panel': '1'}


@pytest.fixture
def setup(tmp_path, monkeypatch):
    cfg = Config(dev=True, data=tmp_path/'data', state=tmp_path/'state', no_health=True,
                 export_mode='s3', export_enabled=True, export_root=str(tmp_path/'exports'),
                 s3_url='http://s3.test', s3_endpoint='https://reader.test', s3_bucket='private-fixture',
                 s3_access_key='fixture-publisher', s3_secret_key='fixture-secret')
    cfg.state.mkdir()
    model = cfg.data/'olah/repos/files/models/demo/model/resolve/commit123/weights.gguf'
    model.parent.mkdir(parents=True)
    model.write_bytes(b'model')
    remote = Objects()

    def connect(name, **kwargs):
        assert name == 's3'
        assert kwargs['aws_access_key_id'] == cfg.s3_access_key
        assert kwargs['aws_secret_access_key'] == cfg.s3_secret_key
        return remote

    monkeypatch.setattr('app.export.s3_client.boto3.client', connect)
    return cfg, remote, model


def test_external_api_delete_exact_export_after_restart(setup):
    cfg, remote, model = setup
    with TestClient(create_app(cfg)) as client:
        client.get('/auth/dev-login?user=admin&groups=admins')
        assert client.get('/api/summary').json()['exportMode'] == 's3'
        for field in ('bucket', 'prefix', 'export_id', 'remote_bucket'):
            assert client.post('/api/exports', headers=HEADERS, json={**BODY, field: 'chosen'}).status_code == 400
        ids = []
        for _ in range(2):
            res = client.post('/api/exports', headers=HEADERS, json=BODY)
            assert res.status_code == 200, res.text
            response = res.json()
            assert 'credentials' not in response and cfg.s3_secret_key not in res.text
            m = response['manifest']
            ident = m['export_id']
            assert re.fullmatch('[0-9a-f]{32}', ident)
            assert m['prefix'] == ident+'/' and m['remote_bucket'] == cfg.s3_bucket
            assert remote.data[ident+'/weights.gguf'][0] == model.read_bytes()
            assert json.loads(remote.data[ident+'/'+MANIFEST][0]) == m
            ids.append(ident)
    a, b = ids
    assert a != b
    foreign = a+'/unrecorded'
    remote.data[foreign] = (b'keep', {}, 'etag')
    with TestClient(create_app(cfg)) as client:
        client.get('/auth/dev-login?user=admin&groups=admins')
        listing = client.get('/api/exports')
        assert {e['bucket'] for e in listing.json()} == {a,b}
        assert cfg.s3_secret_key not in listing.text
        route = '/api/exports/'+a
        for op in ('reissue', 'revoke'):
            assert client.post(route+'/'+op, headers=HEADERS, json={'export_id': a}).status_code == 404
        for confirm, expected in ((b,a), (a,b)):
            assert client.request('DELETE', route, headers=HEADERS, json={'confirm':confirm,'export_id':expected}).status_code == 400
        assert remote.deleted == []
        assert client.request('DELETE', route, headers=HEADERS, json={'confirm':a,'export_id':a}).status_code == 200
    assert set(remote.deleted) == {a+'/weights.gguf', a+'/'+MANIFEST}
    assert set(remote.data) == {b+'/weights.gguf', b+'/'+MANIFEST, foreign}
    assert model.read_bytes() == b'model'


def test_collision_is_never_adopted(setup):
    cfg, remote, _ = setup
    backend = ExternalExports(cfg)
    remote.collide = True
    with pytest.raises(ValueError):
        backend.build(cfg, BODY)
    [entry] = backend.list_exports()
    ident = entry['bucket']
    assert entry['manifest']['status'] == 'incomplete'
    backend.delete_export(ident, ident, ident)
    assert remote.deleted == [] and remote.data[ident+'/weights.gguf'][0] == b'foreign'


def test_replacement_and_changed_destination_fail_closed(setup):
    cfg, remote, _ = setup
    backend = ExternalExports(cfg)
    manifest, _ = backend.build(cfg, BODY)
    ident = manifest['export_id']
    cfg.s3_url = 'http://other.test'
    other = ExternalExports(cfg)
    assert other.list_exports() == []
    with pytest.raises(ValueError):
        other.delete_export(ident, ident, ident)
    assert remote.deleted == []
    key = ident+'/weights.gguf'
    payload, _, etag = remote.data[key]
    remote.data[key] = (payload, {}, etag)
    with pytest.raises(ValueError):
        backend.delete_export(ident, ident, ident)
    assert key not in remote.deleted and key in remote.data
    assert backend.list_exports()[0]['manifest']['status'] == 'deleting'


def test_queued_export_bound_before_runner_and_restart(setup):
    cfg, remote, model = setup
    with TestClient(create_app(cfg, background=False)) as client:
        client.get('/auth/dev-login?user=admin&groups=admins')
        res = client.post('/api/exports', headers=HEADERS, json={**BODY, 'async': True})
        assert res.status_code == 202
        ident, jid = res.json()['export_id'], res.json()['job_id']
        assert remote.data == {}
    with TestClient(create_app(cfg, background=False)) as client:
        client.get('/auth/dev-login?user=admin&groups=admins')
        job = client.get(f'/api/jobs/{jid}').json()
        assert job['state'] == 'queued' and job['params']['export_id'] == ident
        model.write_bytes(b'other')
        backend = client.app.state.panel.export_builder
        with pytest.raises(ValueError, match='digest changed'):
            backend.build(cfg, job['params'], ident=ident)
        assert remote.data == {} and len(backend.list_exports()) == 1


def test_retry_adopts_only_matching_completed_put(setup, monkeypatch):
    cfg, remote, model = setup
    backend = ExternalExports(cfg)
    ident = backend.reserve(cfg, BODY)
    original = remote.put_object
    def lost_reply(**kw):
        original(**kw)
        raise OSError('lost reply')
    monkeypatch.setattr(remote, 'put_object', lost_reply)
    with pytest.raises(OSError):
        backend.build(cfg, BODY, ident=ident)
    monkeypatch.setattr(remote, 'put_object', original)
    manifest, _ = ExternalExports(cfg).build(cfg, BODY, ident=ident)
    assert manifest['files'][0]['sha256'] == hashlib.sha256(model.read_bytes()).hexdigest()
    assert set(remote.data) == {ident+'/weights.gguf', ident+'/'+MANIFEST}
