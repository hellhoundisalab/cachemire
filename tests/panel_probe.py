"""Executed on loopback inside the disposable panel container by compose_smoke.py."""
import base64
import errno
import json
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlencode, urlsplit

import httpx

mode = sys.argv[1]
issuer = 'http://127.0.0.1:17777'


class Provider(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        if self.path.startswith('/authorize?'):
            q = parse_qs(urlsplit(self.path).query)
            self.server.nonce = q['nonce'][0]
            self.send_response(302)
            self.send_header('Location', q['redirect_uri'][0] + '?' + urlencode({'state': q['state'][0], 'code': 'fixture'}))
            self.end_headers()
        else:
            assert self.path == '/.well-known/openid-configuration'
            self.reply(dict(issuer=issuer, authorization_endpoint=issuer+'/authorize', token_endpoint=issuer+'/token'))

    def reply(self, value):
        self.send_response(200)
        self.send_header('Content-Type','application/json')
        self.end_headers()
        self.wfile.write(json.dumps(value).encode())

    def do_POST(self):
        assert self.path == '/token'
        claims = dict(iss=issuer, aud='test-panel', exp=time.time()+60, sub='tester', groups=['test-admins'], nonce=self.server.nonce)
        token = base64.urlsafe_b64encode(json.dumps(claims).encode()).decode().rstrip('=')
        self.reply({'id_token':'fixture.'+token+'.', 'access_token':'fixture'})


with httpx.Client(base_url='http://127.0.0.1:8097', trust_env=False) as c:
    for attempt in range(100):
        try:
            if c.get('/api/health').status_code == 200:
                break
        except httpx.ConnectError:
            pass
        time.sleep(.1)
    if mode == 'noauth':
        assert c.get('/').status_code == 200
        assert c.get('/api/me').json()['no_auth'] is True
        assert c.get('/api/summary').status_code == 200
        assert c.post('/api/rescan').status_code == 403
        assert c.post('/api/rescan', headers={'X-Panel': '1'}).status_code == 202
        assert c.post('/auth/logout', headers={'X-Panel': '1'}).status_code == 404
        assert not c.cookies
        print('noauth: anonymous admin, no cookies, CSRF enforced, no logout')
        sys.exit(0)
    assert c.get('/api/summary', headers={'X-Forwarded-User':'admin','X-Panel-No-Auth':'true'}).status_code == 401
    dev = c.get('/auth/dev-login?user=admin&groups=admins')
    if mode == 'demo':
        assert dev.status_code == 303
    else:
        assert dev.status_code == 404
        server = HTTPServer(('127.0.0.1',17777), Provider)
        threading.Thread(target=server.serve_forever,daemon=True).start()
        assert c.get('/auth/login',follow_redirects=True).status_code == 200
    assert c.get('/api/summary').status_code == 200
    print(mode, 'anonymous 401; authenticated 200 via', 'demo login' if mode=='demo' else 'OIDC (dev-login 404)')
    if mode == 'demo':
        expected = sys.argv[2]
        before = c.get('/api/summary').json()['scanned'] or 0
        assert c.post('/api/rescan', headers={'X-Panel': '1'}).status_code == 202
        path = ['containers', 'docker.io', 'seed/demo', '1']
        for _ in range(150):
            state = c.get('/api/summary').raise_for_status().json()
            if not state['scanning'] and (state['scanned'] or 0) > before:
                item = c.get('/api/item', params={'p': path}).raise_for_status().json()
                assert (item['type'], item['key'], item['info']['digest']) == ('tag', '1', expected), item
                break
            time.sleep(.2)
        else:
            raise AssertionError('No completed fresh scan after POST /api/rescan')
        def children(*path):
            item = c.get('/api/item', params={'p': path}).raise_for_status().json()
            return {child['key']: child for child in item['children']}

        tags = children('containers', 'docker.io', 'demo/weather-atlas')
        assert set(tags) == {'spring', 'summer'}
        assert all(tag['cached'] == tag['count'] == 2 for tag in tags.values())
        versions = children('python', 'pypi', 'cachemire-demo')
        assert set(versions) == {'1.0.0', '1.1.0', '2.0.0'}
        for version, entry in versions.items():
            wheel, = entry['children']
            assert wheel['key'] == f'cachemire_demo-{version}-py3-none-any.whl' and wheel['size'] > 0
        revision, = children('hf', 'demo', 'tiny').values()
        assert revision['cached'] == revision['count'] == 3
        assert {file['key'] for file in revision['children']} == {'config.json', 'README.md', 'vocab.txt'}
        print('rescan 202; panel tag seed/demo:1', expected, '; seasonal tags, wheels and HF files verified')
    if mode=='attach':
        headers = {'X-Panel':'1'}
        assert c.post('/api/rescan',headers=headers).status_code == 202
        for attempt in range(100):
            hits = c.get('/api/items?q=fixture-tag').json().get('hits',[])
            if any('fixture-tag' in hit['path'] for hit in hits):
                break
            time.sleep(.1)
        else:
            raise AssertionError('fixture tag not indexed')
        r = c.post('/api/import?name=tiny&tag=v1',headers=headers,content=b'test')
        assert r.status_code == 403
        try:
            Path('/cache/probe').touch()
        except OSError as e:
            assert e.errno == errno.EROFS
        else:
            raise AssertionError('cache mount writable')
        Path('/state/probe').touch()
        print('rescan 202; fixture-tag found; import 403; /cache EROFS; /state writable')
