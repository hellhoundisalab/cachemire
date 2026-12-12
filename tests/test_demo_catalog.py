"""Offline demo contracts: python -B -m unittest discover -s tests -p test_demo_catalog.py"""
import base64
import csv
import hashlib
import io
import json
import tomllib
import unittest
import zipfile
from collections import defaultdict
from email.parser import BytesParser
from html.parser import HTMLParser
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
from pathlib import Path
from threading import Thread
from urllib.parse import quote, urlencode, urlsplit

from deploy.demo import fixtures
from demo_smoke import WHEEL_SHA


class Links(HTMLParser):
    def __init__(self, body):
        super().__init__()
        self.hrefs = []
        self.feed(body.decode())

    def handle_starttag(self, tag, attrs):
        if tag == 'a':
            self.hrefs.append(dict(attrs)['href'])


class QuietHandler(fixtures.Handler):
    def log_message(self, *args):
        pass


class DemoCatalog(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        server = ThreadingHTTPServer(('127.0.0.1', 0), QuietHandler)
        cls.address = server.server_address
        worker = Thread(target=server.serve_forever, daemon=True)
        worker.start()
        cls.addClassCleanup(server.server_close)
        cls.addClassCleanup(worker.join)
        cls.addClassCleanup(server.shutdown)

    def request(self, path, *, method='GET', status=200, **kwargs):
        client = HTTPConnection(*self.address, timeout=5)
        try:
            client.request(method, path, **kwargs)
            result = client.getresponse()
            self.assertEqual(result.status, status, path)
            return result.headers, result.read()
        finally:
            client.close()

    def test_legacy_smoke_inputs(self):
        name = 'cachemire_demo-1.0.0-py3-none-any.whl'
        self.assertEqual(hashlib.sha256(self.request('/packages/' + name)[1]).hexdigest(), WHEEL_SHA)
        self.assertEqual(self.request('/demo/tiny/resolve/main/config.json')[1],
                         b'{"model_type":"bert","hidden_size":8,"num_hidden_layers":1}\n')
        self.assertIn(('seed/demo', '1'), fixtures.IMAGE_TAGS)

    def test_simple_index_and_wheel_integrity(self):
        projects = Links(self.request('/simple/')[1]).hrefs
        self.assertCountEqual(projects, [p + '/' for p in fixtures.PROJECTS])
        for component in ('torch', 'torchvision', 'torchaudio'):
            versions = fixtures.PROJECTS['cachemire-demo-' + component]
            self.assertTrue({'cpu', 'cu124', 'cu128'} <= {v.split('+')[-1] for v in versions})
            self.assertGreaterEqual(len({v.split('+')[0] for v in versions}), 2)
        for project, versions in fixtures.PROJECTS.items():
            found = []
            for href in Links(self.request('/simple/' + project + '/')[1]).hrefs:
                with self.subTest(project=project, href=href):
                    link = urlsplit(href)
                    self.assertFalse(link.netloc or link.scheme)
                    data = self.request(quote(link.path, safe='/'))[1]
                    self.assertEqual(link.fragment, 'sha256=' + hashlib.sha256(data).hexdigest())
                    with zipfile.ZipFile(io.BytesIO(data)) as archive:
                        metadata, = (n for n in archive.namelist() if n.endswith('/METADATA'))
                        meta = BytesParser().parsebytes(archive.read(metadata))
                        self.assertEqual(meta['Name'], project)
                        found.append(meta['Version'])
                        self.assertEqual(link.path, f"/packages/{project.replace('-', '_')}-{meta['Version']}-py3-none-any.whl")
                        record = metadata.rsplit('/', 1)[0] + '/RECORD'
                        rows = list(csv.reader(archive.read(record).decode().splitlines()))
                        self.assertCountEqual([row[0] for row in rows], archive.namelist())
                        for path, digest, size in rows:
                            if path == record:
                                self.assertEqual((digest, size), ('', ''))
                                continue
                            body = archive.read(path)
                            encoded = base64.urlsafe_b64encode(hashlib.sha256(body).digest()).rstrip(b'=').decode()
                            self.assertEqual((digest, size), ('sha256=' + encoded, str(len(body))))
            self.assertCountEqual(found, versions)

    def test_olah_allow_patterns_match_model_namespaces(self):
        config = Path(fixtures.__file__).with_name('olah.toml')
        with config.open('rb') as stream:
            access = tomllib.load(stream)['accessibility']
        expected = {repo.split('/', 1)[0] + '/*' for repo in fixtures.MODELS}
        for section in ('proxy', 'cache'):
            with self.subTest(section=section):
                allowed = [rule['repo'] for rule in access[section] if rule.get('allow') is True]
                self.assertCountEqual(allowed, expected)

    def test_model_revisions_and_files(self):
        self.assertIn('Qwen/Qwen3.5-35B-A3B', fixtures.MODELS)
        self.assertTrue({'Qwen', 'google', 'unsloth', 'ggml-org'} <= {repo.split('/')[0] for repo in fixtures.MODELS})
        for repo, (sha, files) in fixtures.MODELS.items():
            with self.subTest(repo=repo):
                api = '/api/models/' + repo
                meta = json.loads(self.request(api + '/revision/main')[1])
                self.assertEqual((meta['id'], meta['sha']), (repo, sha))
                self.assertEqual(json.loads(self.request(api + '/revision/' + sha)[1]), meta)
                sizes = {e['rfilename']: e['size'] for e in meta['siblings']}
                self.assertEqual(sizes, {name: len(data) for name, data in files.items()})
                entries = json.loads(self.request(api + '/paths-info/' + sha, method='POST',
                    headers={'Content-Type': 'application/x-www-form-urlencoded'},
                    body=urlencode({'paths': list(files)}, doseq=True))[1])
                self.assertCountEqual([e['path'] for e in entries], files.keys())
                for entry in entries:
                    name = entry['path']
                    headers, data = self.request(f'/{repo}/resolve/{sha}/{name}')
                    self.assertEqual(headers['X-Repo-Commit'], sha)
                    self.assertEqual(data, files[name])
                    self.assertEqual(entry['size'], len(data))
                    self.assertEqual(entry['oid'], hashlib.sha1(b'blob %d\0' % len(data) + data).hexdigest())

    def test_model_http_reads(self):
        path = '/Qwen/Qwen3.5-35B-A3B/resolve/main/config.json'
        headers, body = self.request(path)
        info, empty = self.request(path, method='HEAD')
        self.assertEqual((empty, int(info['Content-Length']), info['ETag']), (b'', len(body), headers['ETag']))
        info, part = self.request(path, status=206, headers={'Range': 'bytes=1-3'})
        self.assertEqual((part, info['Content-Range']), (body[1:4], f'bytes 1-3/{len(body)}'))
        self.request(path, status=416, headers={'Range': f'bytes={len(body)}-'})
        self.request(path + '.missing', status=404)

    def test_image_catalog(self):
        tags = defaultdict(set)
        for repo, tag in fixtures.IMAGE_TAGS:
            self.assertNotIn(tag, tags[repo])
            tags[repo].add(tag)
            self.assertTrue({'amd64', 'arm64'} <= set(fixtures.IMAGE_ARCHES[repo, tag]))
        for name in ('alpine', 'nginx', 'redis', 'postgres', 'python', 'ubuntu'):
            self.assertGreaterEqual(len(tags['demo/' + name]), 2, name)
