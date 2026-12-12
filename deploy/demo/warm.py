"""Read fixtures through the three actual caches before starting the panel."""
import base64
import os
import time
from urllib.parse import unquote, urlsplit

import httpx
from fixtures import IMAGE_TAGS, MODELS, WHEELS

DEVPI = 'http://devpi:3141'
MIRROR = 'http://fixtures:8000/simple/'
OLAH = 'http://olah:8090'
REG = 'http://reg-hub:5000/v2'


def warm(c):
    auth = c.post(DEVPI + '/+login', json={'user': 'root', 'password': os.environ['DEVPI_ROOT_PASSWORD']}).raise_for_status().json()['result']['password']
    headers = {'X-Devpi-Auth': base64.b64encode(('root:' + auth).encode()).decode()}
    index = DEVPI + '/root/pypi'
    current = c.get(index)
    settings = {'mirror_url': MIRROR, 'mirror_no_project_list': True}
    if current.status_code == 404:
        c.put(index, json={'type': 'mirror', **settings}, headers=headers).raise_for_status()
    else:
        config = current.raise_for_status().json()['result']
        if config['type'] != 'mirror':
            raise ValueError('Refusing to replace non-mirror root/pypi')
        if any(config.get(k) != v for k, v in settings.items()):
            c.patch(index, json=settings, headers=headers).raise_for_status()
    for (package, version), (name, data) in WHEELS.items():
        project = c.get(index + f'/{package}/{version}').raise_for_status().json()['result']
        path, = [urlsplit(link['href']).path for link in project['+links'] if unquote(urlsplit(link['href']).path).endswith('/' + name)]
        if c.get(DEVPI + path, headers={'Accept': 'application/octet-stream'}).raise_for_status().content != data:
            raise ValueError(f'Wheel content mismatch: {name}')
    for repo, (sha, files) in MODELS.items():
        meta = c.get(f'{OLAH}/api/models/{repo}/revision/main').raise_for_status().json()
        if meta['sha'] != sha:
            raise ValueError(f'Model revision mismatch: {repo}')
        for name, data in files.items():
            if c.get(f'{OLAH}/{repo}/resolve/main/{name}').raise_for_status().content != data:
                raise ValueError(f'Model file mismatch: {repo}/{name}')
    headers = {'Accept': 'application/vnd.oci.image.index.v1+json, application/vnd.oci.image.manifest.v1+json'}
    for repo, tag in IMAGE_TAGS:
        base = f'{REG}/{repo}'
        entries = c.get(base + '/manifests/' + tag, headers=headers).raise_for_status().json()['manifests']
        for entry in entries:
            manifest = c.get(base + '/manifests/' + entry['digest'], headers=headers).raise_for_status().json()
            for blob in [manifest['config'], *manifest['layers']]:
                c.get(base + '/blobs/' + blob['digest']).raise_for_status()


with httpx.Client(timeout=15, follow_redirects=True, trust_env=False, headers={'Accept': 'application/json'}) as client:
    for attempt in range(45):
        try:
            warm(client)
            break
        except (httpx.TransportError, httpx.HTTPStatusError) as exc:
            if attempt == 44:
                raise
            print(f'Waiting for demo backend: {exc}', flush=True)
            time.sleep(2)
    print(f'Demo caches ready: {len(IMAGE_TAGS)} image tags, {len(WHEELS)} wheels, {len(MODELS)} model layouts', flush=True)
