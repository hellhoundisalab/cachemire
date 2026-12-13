"""Run from any directory: python -B tests/compose_smoke.py (Docker Compose required)."""
import hashlib
import json
import os
import secrets
import subprocess
import sys
import tempfile
from functools import partial
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'panel' / 'tests'))
from fixturetree import Reg, image


def snapshot(root):
    return {p.relative_to(root): (p.stat().st_mtime_ns, hashlib.sha256(p.read_bytes()).digest() if p.is_file() else None)
            for p in [root, *root.rglob('*')]}


def registry_health(compose):
    compose('up', '-d', '--no-build', 'reg-hub', 'panel')
    probe = """import sys,time,httpx
with httpx.Client(base_url='http://127.0.0.1:8097',trust_env=False, follow_redirects=True) as c:
    for _ in range(90):
        try:
            c.get('/auth/dev-login?user=admin&groups=admins').raise_for_status()
            break
        except httpx.ConnectError:
            time.sleep(.5)
    else: raise AssertionError('panel did not become ready')
    target = sys.argv[1] == 'up'
    disabled = {'python', 'hf', 'local'}
    required = disabled | {'containers'}
    expected_problems = set() if target else {'health:containers'}
    for _ in range(90):
        caches = c.get('/api/summary').raise_for_status().json().get('caches', [])
        statuses = {x['key']: x.get('health') or {} for x in caches}
        problems = {p['id'] for p in c.get('/api/problems').raise_for_status().json()['open'] if p['id'].startswith('health:')}
        if (required == statuses.keys() and statuses['containers'].get('ok') is target
                and all(statuses[k].get('enabled') is False and statuses[k].get('ok') is True for k in disabled)
                and problems == expected_problems):
            print(sys.argv[1], statuses['containers'], problems); break
        time.sleep(.5)
    else: raise AssertionError((statuses, problems))
"""
    for state, action in [('up', None), ('down', 'stop'), ('up', 'start')]:
        if action: compose(action, 'reg-hub')
        print(compose('exec', '-T', 'panel', 'python', '-', state, data=probe).stdout.strip(), flush=True)


def report_demo_failure(compose):
    for args in [('ps', '-a'), ('logs', '--no-color', '--tail', '80')]:
        print('demo compose', *args, file=sys.stderr)
        try:
            result = compose(*args, check=False)
            print(f'exit {result.returncode}', result.stdout, result.stderr, sep='\n', file=sys.stderr)
        except Exception as exc:
            print(f'diagnostic failed: {exc}', file=sys.stderr)


def run(tmp, project, tag):
    env = {k: v for k, v in os.environ.items() if not k.startswith(('PANEL_', 'CACHEMIRE_', 'COMPOSE_'))}
    empty = tmp / 'empty.env'
    empty.touch()
    cache = tmp / 'cache'
    env.update(CACHE_DATA=str(cache), PANEL_OIDC_ISSUER='http://127.0.0.1:17777', PANEL_PUBLIC_URL='http://127.0.0.1:8097',
               PANEL_OIDC_CLIENT_ID='test-panel', PANEL_OIDC_CLIENT_SECRET=secrets.token_urlsafe(), PANEL_ADMIN_GROUP='test-admins')
    override = tmp / 'override.yml'
    failures = []
    for mode, file in [('base', 'compose.yml'), ('attach', 'compose.attach.yml'), ('noauth', 'compose.noauth.yml'), ('demo', 'compose.demo.yml')]:
        cmd = ['docker', 'compose', '--env-file', str(empty), '-p', project+'-'+mode, '-f', str(ROOT/file)]
        def compose(*args, extra=(), settings=env, check=True, data=None):
            return subprocess.run([*cmd, *extra, *args], env=settings, check=check, capture_output=True, input=data, text=True)
        model = json.loads(compose('config', '--format', 'json').stdout)
        panel = model['services']['panel']
        if mode == 'noauth':
            assert panel['environment']['PANEL_NO_AUTH'] == 'true'
            assert not panel['environment'].get('PANEL_OIDC_ISSUER')
            assert all(p['host_ip']=='127.0.0.1' for s in model['services'].values() for p in s.get('ports', []))
        elif mode != 'demo':
            assert panel['environment']['PANEL_DEV'] == 'false'
            for key in ('PANEL_OIDC_ISSUER','PANEL_OIDC_CLIENT_ID','PANEL_OIDC_CLIENT_SECRET','PANEL_PUBLIC_URL'):
                settings = {**env, key: ''}
                r = compose('up','--no-start','panel',settings=settings,check=False)
                assert r.returncode and key in r.stderr
        else:
            assert panel['environment']['PANEL_DEV'] == 'true' and not panel['environment']['PANEL_OIDC_ISSUER']
            assert all(p['host_ip']=='127.0.0.1' for s in model['services'].values() for p in s.get('ports', []))
        if mode == 'attach':
            assert set(model['services']) == {'panel'}
            mounts = {v['target']: v for v in panel['volumes']}
            assert set(mounts)=={'/cache','/state'} and mounts['/cache']['read_only'] and not mounts['/cache']['bind'].get('create_host_path')
            assert mounts['/state']['type']=='volume' and not mounts['/state'].get('read_only')
        print(project, mode, 'config OK', flush=True)
        # Only override the image name, host port and IPAM to avoid existing tags/ports/subnets.
        net = 'internal' if mode in ('base','noauth') else 'default'
        demo = ''
        if mode == 'demo':
            config = tmp / 'health-backends.json'
            config.write_text(json.dumps({'backends': [{
                'id': 'docker.io', 'kind': 'distribution', 'enabled': True,
                'storage_root': '/cache/registry/docker.io', 'internal_url': 'http://reg-hub:5000',
                'public_url': 'http://localhost:5000', 'upstream_url': 'http://upstream:5000',
            }]}))
            demo = ('    depends_on: !reset {}\n'
                    '    volumes:\n'
                    f'      - {json.dumps(config.as_posix() + ":/demo-backends.json:ro")}\n'
                    '  reg-hub:\n    ports: !override []\n'
                    '    depends_on: !override {upstream: {condition: service_healthy}}\n')
        override.write_text(f'services:\n  panel:\n    image: {tag}\n    ports: !override []\n'
                            f'{demo}networks:\n  {net}:\n    ipam: !reset {{}}\n')
        extra = ['-f',str(override)]
        try:
            if mode=='demo':
                registry_health(partial(compose, extra=extra))
                continue
            if mode=='base':
                compose('build','panel',extra=extra)
            if mode=='attach':
                launch = [sys.executable, str(ROOT/'deploy'/'attach.py'), '--env-file', str(empty),
                          '-p', project+'-attach', *extra, '--no-build']
                r = subprocess.run(launch, env=env, capture_output=True, text=True)
                if not r.returncode or 'CACHE_DATA must be an existing host directory:' not in r.stderr or cache.exists():
                    failures.append('Attach did not reject the missing host cache directory with its preflight check')
                compose('down', '-v', extra=extra)
                reg = Reg(cache/'registry'/'docker.io')
                reg.tag('sample/tiny','fixture-tag', image(reg,[b'sample'],[])[0])
                before = snapshot(cache)
                subprocess.run(launch, env=env, check=True)
            else:
                compose('up','-d','--no-deps','--no-build','panel',extra=extra)
            driver = Path(__file__).with_name('panel_probe.py').read_text()
            result = compose('exec','-T','panel','python','-',mode,extra=extra,data=driver,check=False)
            assert not result.returncode, result.stderr
            print(result.stdout.strip(), flush=True)
            if mode=='attach':
                assert snapshot(cache)==before
                print('attached tree, hashes and mtimes unchanged')
        except Exception:
            if mode == 'demo':
                report_demo_failure(partial(compose, extra=extra))
            raise
        finally:
            failed = sys.exc_info()[0] is not None
            try:
                compose('down', '-v', extra=extra)
            except Exception as exc:
                if not failed:
                    raise
                print(f'Compose cleanup also failed: {exc}', file=sys.stderr)
    if failures:
        raise AssertionError('; '.join(failures))


if __name__ == '__main__':
    project = 'cachemire-check-' + secrets.token_hex(6)
    tag = project + ':test'
    try:
        with tempfile.TemporaryDirectory() as tmp:
            run(Path(tmp), project, tag)
    except subprocess.CalledProcessError as exc:
        print(exc.stderr or exc.stdout, file=sys.stderr)
        raise
    finally:
        failed = sys.exc_info()[0] is not None
        try:
            if subprocess.run(['docker', 'image', 'inspect', tag], capture_output=True).returncode == 0:
                subprocess.run(['docker', 'image', 'rm', tag], check=True)
        except Exception as exc:
            if not failed:
                raise
            print(f'Image cleanup also failed: {exc}', file=sys.stderr)
