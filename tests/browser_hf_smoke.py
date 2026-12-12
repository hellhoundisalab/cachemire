"""Run with Playwright (Chrome channel), huggingface_hub, hf and a local panel image.
Usage: python -B tests/browser_hf_smoke.py PANEL_IMAGE
"""
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote
from uuid import uuid4

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
SHA = 'ab12' * 10
FILE = "nested/sample's data.bin"
DATA = bytes(range(256)) + b'\x00dataset\xff'
DIGEST = hashlib.sha256(DATA).hexdigest()


class Hub(BaseHTTPRequestHandler):
    def serve(self):
        if unquote(self.path) != f'/datasets/example/tiny/resolve/{SHA}/{FILE}':
            self.send_error(404)
            return
        self.send_response(200)
        self.send_header('Content-Length', str(len(DATA)))
        self.send_header('ETag', '"' + DIGEST + '"')
        self.send_header('X-Repo-Commit', SHA)
        self.end_headers()
        if self.command == 'GET':
            self.wfile.write(DATA)
            self.server.gets += 1

    do_GET = do_HEAD = serve


def docker(*args):
    return subprocess.check_output(['docker', *args], text=True).strip()


def check(page, url, exports):
    page.goto(url + '/auth/dev-login?user=tester&groups=admins', wait_until='domcontentloaded')
    page.wait_for_selector('#search-btn')
    assert page.locator('[data-sec="exports"]').count() == int(exports)
    for width in (390, 800, 1280):
        page.set_viewport_size({'width': width, 'height': 900})
        for selector in ('#search-btn', '#prob', '#me', '[data-sec]'):
            for button in page.locator(selector).all():
                assert button.evaluate('''el => { const r = el.getBoundingClientRect();
                    return r.width > 0 && r.left >= 0 && r.right <= innerWidth &&
                    el.contains(document.elementFromPoint(r.x+r.width/2, r.y+r.height/2)); }''')
                button.click(trial=True)
        print('header', width, 'exports', exports, flush=True)
    page.evaluate('p => openPath("tree", p)', ['hf', 'example', 'tiny', SHA[:12], FILE])
    page.wait_for_selector('.sec-use [data-copy]')
    return page.locator('.sec-use [data-copy]').evaluate_all('(els) => els.map(e => e.dataset.copy)')


def run(tmp, server, image):
    endpoint = f'http://127.0.0.1:{server.server_port}'
    meta = tmp/'cache/olah/repos/api/datasets/example/tiny/revision/release/meta_get.json.body'
    meta.parent.mkdir(parents=True)
    meta.write_text(json.dumps({'sha': SHA, 'siblings': [{'rfilename': FILE}]}))
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel='chrome')
        for exports in (False, True):
            name = 'cachemire-browser-' + uuid4().hex[:12]
            docker('run', '-d', '--name', name, '-p', '127.0.0.1::8097', '-e', 'PANEL_DEV=true', '-e', 'PANEL_DEV_CONTAINER=true', '-e', 'PANEL_HOST=0.0.0.0', '-e', 'PANEL_NO_HEALTH=true', '-e', 'PANEL_PUBLIC_HF_URL='+endpoint, '-e', 'PANEL_EXPORT_MODE='+('native' if exports else 'off'), '-v', f'{tmp}/cache:/cache:ro', '-v', f'{ROOT}/panel/app:/srv/app:ro', '-v', f'{ROOT}/panel/web:/srv/web:ro', image)
            try:
                url = 'http://' + docker('port', name, '8097/tcp')
                page = browser.new_page()
                for _ in range(100):
                    try:
                        if page.request.get(url+'/api/me').status == 401:
                            break
                    except Exception:
                        pass
                    time.sleep(.1)
                cli, py = check(page, url, exports)
                page.close()
            finally:
                docker('rm', '-fv', name)
        browser.close()
    for label, cmd in [('cli', [os.environ.get('BASH_EXE', 'bash'), '-c', cli]), ('python', [sys.executable, '-c', py])]:
        env = dict(os.environ, HF_HOME=str(tmp/label), HF_HUB_DISABLE_IMPLICIT_TOKEN='1', HF_HUB_DISABLE_TELEMETRY='1', NO_PROXY='127.0.0.1', HF_HUB_DISABLE_PROGRESS_BARS='1')
        env.pop('HF_TOKEN', None)
        before = server.gets
        result = subprocess.check_output(cmd, text=True, env=env)
        location = result.strip().splitlines()[-1].strip().removeprefix("path: ")
        assert Path(location).read_bytes() == DATA
        assert server.gets > before
        print(label, len(DATA), DIGEST)


if __name__ == '__main__':
    with ThreadingHTTPServer(('127.0.0.1', 0), Hub) as server, tempfile.TemporaryDirectory() as tmp:
        server.gets = 0
        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            run(Path(tmp), server, sys.argv[1])
        finally:
            server.shutdown()
