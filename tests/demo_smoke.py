"""Disposable demo: python -B tests/demo_smoke.py (Docker Compose 2.24.4+)."""
import hashlib
import json
import os
import re
import secrets
import socket
import subprocess
import tempfile
from contextlib import ExitStack
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PORTS = {'reg-hub': [5000], 'devpi': [3141], 'olah': [8090], 'panel': [8097, 8098]}


def docker(*args, **kwargs):
    return subprocess.run(['docker', *args], cwd=ROOT, check=True, text=True, **kwargs)


def resources(project):
    label = 'label=com.docker.compose.project=' + project
    return [docker(kind, 'ls', *flags, '--filter', label, stdout=subprocess.PIPE).stdout.strip()
            for kind, flags in [('container', ['-aq']), ('volume', ['-q']), ('network', ['-q'])]]


def verify_registry(ref, digest):
    from urllib.request import ProxyHandler, Request, build_opener
    client = build_opener(ProxyHandler({}))
    endpoint = 'http://' + ref.split('/')[0] + '/v2/seed/demo/'
    def fetch(path, expected):
        request = Request(endpoint + path, headers={'Accept': 'application/vnd.oci.image.index.v1+json, application/vnd.oci.image.manifest.v1+json'})
        with client.open(request, timeout=15) as result:
            data = result.read()
        assert 'sha256:' + hashlib.sha256(data).hexdigest() == expected
        return data
    index = json.loads(fetch('manifests/1', digest))
    for child in index['manifests']:
        manifest = json.loads(fetch('manifests/' + child['digest'], child['digest']))
        for blob in [manifest['config'], *manifest['layers']]:
            fetch('blobs/' + blob['digest'], blob['digest'])


def run(devpi_image=None, panel_image=None, registry_http=False):
    for tag in filter(None, (devpi_image, panel_image)):
        docker('image', 'inspect', '--format', '{{.Id}}', tag)
    project = 'cachemire-demo-check-' + secrets.token_hex(8)
    env = {k: v for k, v in os.environ.items() if not k.startswith(('CACHEMIRE_', 'PANEL_', 'COMPOSE_'))}
    assert not any(resources(project))
    with tempfile.TemporaryDirectory() as tmp:
        override = Path(tmp) / 'smoke.yml'
        # Publish explicit host ports: Docker Desktop's engine may not see
        # loopback ports dynamically assigned by Compose's port forwarder.
        with ExitStack() as held:
            published = {}
            for private in (p for ports in PORTS.values() for p in ports):
                sock = held.enter_context(socket.socket())
                sock.bind(('127.0.0.1', 0))
                published[private] = sock.getsockname()[1]
        lines = ['services:']
        for svc in [*PORTS, 'seed', 'warm']:
            tag = devpi_image if svc == 'devpi' else panel_image if svc in ('panel', 'seed', 'warm') else None
            if svc not in PORTS and not tag:
                continue
            lines.append(f'  {svc}:')
            if svc in PORTS:
                lines.append('    ports: !override')
                lines.extend(f'      - "127.0.0.1:{published[p]}:{p}"' for p in PORTS[svc])
            if tag:
                lines.extend(['    build: !reset null', f'    image: {json.dumps(tag)}', '    pull_policy: never'])
                if svc != 'devpi':
                    lines.extend(['    working_dir: /srv', '    volumes:', '      - ./panel/app:/srv/app:ro',
                                  '      - ./panel/web:/srv/web:ro'])
        override.write_text('\n'.join(lines) + '\nnetworks:\n  default:\n    ipam: !reset {}\n')
        def stack(*args, **kwargs):
            return docker('compose', '--env-file', 'deploy/demo.env', '-p', project, '-f', 'compose.demo.yml',
                          '-f', str(override), *args, env=env, **kwargs)

        images = [project + '-' + svc for svc in ('panel', 'warm', 'seed', 'devpi')]
        for tag in images:
            assert not docker('image', 'ls', '-q', tag, stdout=subprocess.PIPE).stdout.strip()
        print(project, flush=True)
        try:
            previous = None
            for attempt in (1, 2):
                stack('up', '-d', '--build')
                ports = {(s, p): stack('port', s, str(p), stdout=subprocess.PIPE).stdout.strip()
                         for s in PORTS for p in PORTS[s]}
                assert all(addr.startswith('127.0.0.1:') and int(addr.split(':')[1]) != p for (_, p), addr in ports.items())
                print(f'Round {attempt}: {ports}', flush=True)
                ref = ports['reg-hub', 5000] + '/seed/demo:1'
                assert not docker('image', 'ls', '-q', ref, stdout=subprocess.PIPE).stdout.strip()
                digest = re.search(r'seeded seed/demo:1 (sha256:[0-9a-f]{64})', stack('logs', 'seed', stdout=subprocess.PIPE).stdout)[1]
                with tempfile.TemporaryDirectory(dir=tmp) as dest:
                    import sys
                    subprocess.run([sys.executable, '-m', 'pip', '--isolated', '--disable-pip-version-check', 'download',
                                    '--no-cache-dir', '--no-deps', '--only-binary=:all:', '--index-url',
                                    'http://' + ports['devpi', 3141] + '/root/pypi/+simple/', '-d', dest, 'cachemire-demo==1.0.0'],
                                   env={**env, 'PIP_CONFIG_FILE': os.devnull, 'NO_PROXY': '127.0.0.1'}, check=True)
                    wheel = hashlib.sha256((Path(dest) / 'cachemire_demo-1.0.0-py3-none-any.whl').read_bytes()).hexdigest()
                    assert wheel == WHEEL_SHA, wheel
                stack('exec', '-T', 'olah', 'python', '-c', HF_PROBE)
                if registry_http:
                    verify_registry(ref, digest)
                else:
                    try:
                        assert 'Digest: ' + digest in docker('pull', ref, stdout=subprocess.PIPE).stdout
                    finally:
                        if docker('image', 'ls', '-q', ref, stdout=subprocess.PIPE).stdout.strip():
                            docker('image', 'rm', ref)
                stack('exec', '-T', 'panel', 'python', '-', 'demo', digest, input=Path(__file__).with_name('panel_probe.py').read_text())
                assert previous in (None, digest)
                previous = digest
                print(f'Round {attempt}: docker {digest}; pip {wheel}; HF config OK', flush=True)
                if attempt == 1:
                    stack('down')  # Repeat seeding and warming against the same volumes.
        except Exception:
            stack('logs', '--tail', '30', 'warm', 'seed')
            raise
        finally:
            stack('down', '-v')
            for tag in images:
                if docker('image', 'ls', '-q', tag, stdout=subprocess.PIPE).stdout.strip():
                    docker('image', 'rm', tag)
            assert not any(resources(project)), 'Project resources remain'


HF_PROBE = '''from huggingface_hub import hf_hub_download
from pathlib import Path
from tempfile import TemporaryDirectory
with TemporaryDirectory() as cache:
    p = hf_hub_download('demo/tiny', 'config.json', endpoint='http://127.0.0.1:8090', cache_dir=cache)
    assert Path(p).read_bytes() == b'{"model_type":"bert","hidden_size":8,"num_hidden_layers":1}\\n'
'''
WHEEL_SHA = '2359410cb64457a328000932bc23d9f0854252a09d51b0d7b34fcddc96225992'

if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--devpi-image', help='Use an already downloaded devpi image instead of building devpi')
    parser.add_argument('--panel-image', help='Use local panel dependencies with current app and web mounted read-only')
    parser.add_argument('--registry-http', action='store_true', help='Verify manifests and blobs over HTTP instead of docker pull')
    run(**vars(parser.parse_args()))
