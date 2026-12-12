"""Tiny, immutable upstreams for the demo (never contact a public service)."""
import base64
import hashlib
import io
import json
import re
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, unquote, urlsplit

MODEL = b'{"model_type":"bert","hidden_size":8,"num_hidden_layers":1}\n'
REV = hashlib.sha1(b'demo/tiny revision 1').hexdigest()
FILES = {'config.json': MODEL, 'vocab.txt': b'[PAD]\n[UNK]\ncloud\nrain\nsun\n',
         'README.md': b'# Tiny weather vocabulary\nSynthetic tokenizer sample; no trained weights.\n'}
MODELS = {'demo/tiny': (REV, FILES)}
for slug in ('qwen-35b-layout', 'qwen-coder-layout', 'gemma-9b-layout', 'gemma-27b-layout',
             'unsloth-qwen-layout', 'unsloth-gemma-layout'):
    repo = 'demo/' + slug
    card = f'# {slug}\nSynthetic Cachemire layout, not a model release. No weights.\n'.encode()
    files = {'README.md': card, 'config.json': json.dumps({'fixture': slug, 'synthetic': True}).encode(),
             'tokenizer_config.json': b'{"synthetic":true}\n'}
    MODELS[repo] = hashlib.sha1(card).hexdigest(), files

SELECTED_MODEL = 'Qwen/Qwen3.5-35B-A3B'
MODEL_CARDS = {
    SELECTED_MODEL: 'A mixture-of-experts layout: the name distinguishes total size (35B) from active size (A3B).',
    'Qwen/Qwen2.5-Coder-7B': 'A code-oriented layout for comparing siblings in the Qwen namespace.',
    'google/gemma-2-9b': 'The smaller of two Gemma layouts for browsing a model family by size.',
    'google/gemma-2-27b': 'A larger Gemma sibling with the same small metadata footprint.',
    'unsloth/gemma-2-9b-bnb-4bit': 'A four-bit naming example for comparing a derivative with its base layout.',
    'unsloth/Qwen3.5-35B-A3B-bnb-4bit': 'A quantized-variant naming example for the expert model layout.',
    'ggml-org/gemma-2-9b-GGUF': 'A GGUF conversion layout for the smaller Gemma sibling.',
    'ggml-org/Qwen3.5-35B-A3B-GGUF': 'A GGUF conversion layout for comparing the expert model across organizations.',
}
for repo, description in MODEL_CARDS.items():
    files = {
        'README.md': (f'# {repo}\n\n{description}\n\nSynthetic Cachemire catalog entry, not an upstream release. '
                      'Only metadata and a sample vocabulary are included; there are no weights.\n').encode(),
        'config.json': json.dumps({'fixture': repo, 'synthetic': True}).encode(),
        'tokenizer_config.json': b'{"synthetic":true,"unk_token":"[UNK]"}\n',
        'vocab.txt': FILES['vocab.txt'],
    }
    digest = hashlib.sha1()
    for name, data in sorted(files.items()):
        digest.update(name.encode() + b'\0' + data + b'\0')
    MODELS[repo] = digest.hexdigest(), files

IMAGE_TAGS = [('seed/demo', '1'), ('demo/weather-atlas', 'spring'), ('demo/weather-atlas', 'summer')]
IMAGE_TAGS += [('demo/' + repo, tag) for repo, tag in (
    ('alpine', '3.21'), ('alpine', '3.22'), ('nginx', 'stable'), ('nginx', 'alpine'),
    ('redis', '7-alpine'), ('redis', '7-bookworm'), ('postgres', '17'), ('postgres', '16-alpine'),
    ('python', '3.13-slim'), ('python', '3.12-alpine'), ('ubuntu', '24.04'), ('ubuntu', '22.04'))]
IMAGE_ARCHES = {key: ('amd64', 'arm64') for key in IMAGE_TAGS}


def wheel(project, version):
    module = project.replace('-', '_')
    dist = f'{module}-{version}.dist-info'
    files = {f'{module}/__init__.py': f'__version__ = "{version}"\n'.encode(),
             f'{dist}/METADATA': f'Metadata-Version: 2.1\nName: {project}\nVersion: {version}\nSummary: Synthetic Cachemire demo fixture\n'.encode(),
             f'{dist}/WHEEL': b'Wheel-Version: 1.0\nGenerator: cachemire\nRoot-Is-Purelib: true\nTag: py3-none-any\n'}
    if project == 'cachemire-demo':  # Preserve the three original, already-cached wheels.
        files[f'{dist}/METADATA'] = files[f'{dist}/METADATA'].split(b'Summary:')[0]
    rows = []
    for path, body in files.items():
        digest = base64.urlsafe_b64encode(hashlib.sha256(body).digest()).rstrip(b'=').decode()
        rows.append(f'{path},sha256={digest},{len(body)}\n')
    files[f'{dist}/RECORD'] = (''.join(rows) + f'{dist}/RECORD,,\n').encode()
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, 'w') as archive:
        for path, body in files.items():
            entry = zipfile.ZipInfo(path)
            entry.create_system = 3  # Match the original Unix wheel bytes on every host.
            archive.writestr(entry, body)
    return buf.getvalue()


PROJECTS = {'cachemire-demo': ('1.0.0', '1.1.0', '2.0.0')}
for component in ('torch', 'torchvision', 'torchaudio'):
    PROJECTS['cachemire-demo-' + component] = tuple(f'{v}+{flavor}' for v in ('0.1.0', '0.2.0')
                                                    for flavor in ('cpu', 'cu124', 'cu128'))
WHEELS = {}
ROUTES = {'/simple/': ('text/html', ''.join(f'<a href="{p}/">{p}</a>\n' for p in PROJECTS).encode())}
for project, versions in PROJECTS.items():
    links = []
    for version in versions:
        name = f"{project.replace('-', '_')}-{version}-py3-none-any.whl"
        data = wheel(project, version)
        WHEELS[project, version] = name, data
        ROUTES['/packages/' + name] = ('application/octet-stream', data)
        links.append(f'<a href="/packages/{name}#sha256={hashlib.sha256(data).hexdigest()}">{name}</a>')
    ROUTES[f'/simple/{project}/'] = 'text/html', '\n'.join(links).encode()

PATH_INFO = {}
COMMITS = {}
for repo, (sha, files) in MODELS.items():
    base = '/api/models/' + repo
    meta = json.dumps({'id': repo, 'modelId': repo, 'sha': sha, 'private': False, 'gated': False,
                       'lastModified': '2024-01-01T00:00:00Z', 'siblings': [
                           {'rfilename': n, 'size': len(d)} for n, d in files.items()]}).encode()
    ROUTES[base] = 'application/json', meta
    for rev in ('main', sha):
        ROUTES[f'{base}/revision/{rev}'] = 'application/json', meta
        PATH_INFO[f'{base}/paths-info/{rev}'] = files
        for name, data in files.items():
            path = f'/{repo}/resolve/{rev}/{name}'
            COMMITS[path] = sha
            ROUTES[path] = ('application/json' if name.endswith('.json') else 'text/plain', data)


class Handler(BaseHTTPRequestHandler):
    def respond(self):
        path = unquote(urlsplit(self.path).path)
        entry = ROUTES.get(path)
        if entry is None:
            return self.send_error(404)
        mime, body = entry
        start, end = 0, len(body) - 1
        partial = self.headers.get('Range')
        if partial:
            m = re.fullmatch(r'bytes=(\d+)-(\d*)', partial)
            if not m:
                return self.send_error(416)
            start = int(m[1])
            end = min(int(m[2]), end) if m[2] else end
            if start > end:
                return self.send_error(416)
        self.send_response(206 if partial else 200)
        if partial:
            self.send_header('Content-Range', f'bytes {start}-{end}/{len(body)}')
        self.send_header('Content-Length', str(end - start + 1))
        self.send_header('ETag', '"' + hashlib.sha256(body).hexdigest() + '"')
        if path in COMMITS:
            self.send_header('X-Repo-Commit', COMMITS[path])
        self.send_header('Content-Type', mime)
        self.end_headers()
        if self.command == 'GET':
            self.wfile.write(body[start:end + 1])

    def do_POST(self):
        files = PATH_INFO.get(urlsplit(self.path).path)
        if files is None:
            return self.send_error(404)
        if self.headers.get_content_type() != 'application/x-www-form-urlencoded':
            return self.send_error(415)
        length = self.headers.get('Content-Length', '')
        if not re.fullmatch(r'[0-9]{1,4}', length) or int(length) > 4096:
            return self.send_error(400)
        paths = parse_qs(self.rfile.read(int(length))).get(b'paths', [])
        entries = [{'type': 'file', 'path': name, 'size': len(data),
                    'oid': hashlib.sha1(b'blob %d\0' % len(data) + data).hexdigest()}
                   for name, data in files.items() if name.encode() in paths]
        body = json.dumps(entries).encode()
        self.send_response(200)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    do_HEAD = do_GET = respond


if __name__ == '__main__':
    ThreadingHTTPServer(('', 8000), Handler).serve_forever()
