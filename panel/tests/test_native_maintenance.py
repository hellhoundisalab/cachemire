"""Disposable integration: real Olah layout, native publications and panel job runner."""
import asyncio
from pathlib import Path

import pytest
from app.main import create_app
from fastapi.testclient import TestClient

from .fixturetree import SHA, build, olah_file
from .test_manage import cfg_for


@pytest.fixture
def native(tmp_path):
    cfg = cfg_for(build(tmp_path/'cache'), tmp_path/'state')
    cfg.export_enabled, cfg.export_mode, cfg.export_root = True, 'native', str(tmp_path/'exports')
    app = create_app(cfg, background=False)
    with TestClient(app, headers={'X-Panel': '1'}) as c:
        assert c.get('/api/exports/native/scan').status_code == 401
        c.get('/auth/dev-login?user=test&groups=admins', follow_redirects=False)
        panel = app.state.panel
        asyncio.run(panel.scan())
        yield c, panel


def publish(c, bucket, model='google/owl', revision=SHA):
    r = c.post('/api/exports', json=dict(bucket=bucket, model=model, revision=revision))
    assert r.status_code == 200, r.text
    return r.json()['manifest']['export_id']


def test_source_delete_preview_execution_and_retry(native):
    c, panel = native
    base = panel.cfg.data/'olah/repos/files/models'
    for model, rev, bucket in [('other/owl', SHA, 'other-model'), ('google/owl', 'another', 'other-rev')]:
        olah_file(base/model/'resolve'/rev, 'config.json', b'stay')
        publish(c, bucket, model, rev)
    ident = publish(c, 'dependent')
    path = ['hf', 'google', 'owl', SHA[:12]]
    def preview():
        r = c.get('/api/delete-preview', params=[*[("p", p) for p in path], ('file', 'config.json')])
        assert r.status_code == 200, r.text
        return r.json()
    plan = preview()
    assert plan['native_exports'] == [['dependent', ident]] and 'dependent' in plan['note']
    body = dict(kind='delete', files=['config.json'], path=path, confirm=plan['confirm'])
    assert c.post('/api/jobs', json=body).status_code == 400
    body['native_exports'] = plan['native_exports']
    queued = panel.actions.submit(body)
    publish(c, 'late-export')
    with pytest.raises(ValueError, match='preview again'):
        asyncio.run(panel.actions.run_delete(queued))
    queued.state = 'failed'
    assert panel.jobs.retry(queued.id) is None
    assert (base/'google/owl/resolve'/SHA/'config.json').exists()
    body['native_exports'] = preview()['native_exports']
    job = panel.actions.submit(body)
    panel.marks.set(path, pinned=True)
    with pytest.raises(ValueError, match='pinned'):
        asyncio.run(panel.actions.run_delete(job))
    panel.marks.set(path, pinned=False)
    asyncio.run(panel.actions.run_delete(job))
    assert not (base/'google/owl/resolve'/SHA/'config.json').exists()
    assert (base/'google/owl/resolve'/SHA/'model.safetensors').exists()
    assert {r['bucket'] for r in c.get('/api/exports').json()} == {'other-model', 'other-rev'}
    assert all(r['status'] == 'healthy' for r in c.get('/api/exports/native/scan').json())
    assert panel.scoped_bucket_gateway.buckets['dependent']['revoked']


def test_scan_repair_requires_fresh_owned_damage(native):
    c, panel = native
    cfg = panel.cfg
    ident = publish(c, 'broken')
    foreign = Path(cfg.export_root)/'buckets'/'foreign'
    foreign.mkdir()
    (foreign/'keep').write_text('never touch')
    def scan():
        return {r['bucket']: r for r in c.get('/api/exports/native/scan').json()}
    def repair(row, confirm='broken'):
        return c.post('/api/exports/native/repair', json={**row, 'confirm': confirm}).status_code
    assert scan()['broken']['status'] == 'healthy'
    block = cfg.data/'olah/repos/files/models/google/owl/resolve'/SHA/'config.json/blocks/block_00000000.bin'
    original = block.read_bytes()
    block.unlink()
    missing = scan()['broken']
    assert missing == dict(bucket='broken', export_id=ident, status='missing')
    block.write_bytes(b'bad')
    assert repair(missing) == 400
    corrupt = scan()['broken']
    assert corrupt['status'] == 'corrupt'
    block.write_bytes(original)
    assert repair(corrupt) == 400
    block.unlink()
    cfg.panel_read_only = True
    assert scan()['broken'] == missing and repair(missing) != 200
    cfg.panel_read_only = False
    assert repair(missing, '') == 400
    assert repair({**missing, 'export_id': 'old'}) == 400
    assert repair(missing) == 200
    assert not block.exists() and panel.scoped_bucket_gateway.buckets['broken']['revoked']
    unknown = scan()['foreign']
    assert unknown['status'] == 'unknown' and repair(unknown, 'foreign') == 400
    assert (foreign/'keep').read_text() == 'never touch'
    assert 'Check native exports' in c.get('/assets/app.js').text
