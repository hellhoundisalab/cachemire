"""Deletes and the garbage collection, the job engine, import, copy and prefetch (against an
in-memory registry and a fake Olah), and the API's rules for them."""
import asyncio
import hashlib
import io
import json
import re
import tarfile
import time
from pathlib import Path

import httpx
import pytest
from app.config import REGISTRIES, Config
from app.main import create_app
from app.operations import delete, prefetch
from app.operations import jobs as jobsmod
from app.operations.importer import Archive, run_import
from app.operations.jobs import Jobs
from app.runtime.problems import Problems
from app.runtime.store import Store
from fastapi.testclient import TestClient

from .fixturetree import Reg, build, image


def cfg_for(data: Path, state: Path) -> Config:
    return Config(data=data, state=state, olah_config=data / "olah-configs.toml", dev=True, host="127.0.0.1",
                  oidc_issuer="", no_health=True, scan_every=3600)


@pytest.fixture()
def data(tmp_path) -> Path:
    return build(tmp_path / "cache")


def v2(data, up="docker.io"):
    return data / "registry" / up / "docker" / "registry" / "v2"


def blobs(data, up="docker.io") -> set:
    return set(delete.blob_sizes(v2(data, up)))


# ---------- garbage collection and registry deletes ----------

def test_gc_on_an_intact_registry_frees_nothing(data):
    before = blobs(data)
    assert delete.gc(v2(data)) == 0
    assert blobs(data) == before


def test_deleting_a_tag_that_shares_its_digest_frees_nothing(data):
    p = delete.preview_registry(data, "docker.io", "library/python", "3.12-slim-trixie")
    assert p["freed"] == 0 and p["shared"] > 0
    delete.remove_tag(v2(data), "library/python", "3.12-slim-trixie")
    assert delete.gc(v2(data)) == 0
    assert (v2(data) / "repositories/library/python/_manifests/tags/3.12-slim").is_dir()


def test_deleting_a_repo_keeps_layers_others_use(data):
    debian_layer = "sha256:" + hashlib.sha256(b"debian-rootfs" * 1000).hexdigest()
    p = delete.preview_registry(data, "docker.io", "library/debian")
    delete.remove_repo(v2(data), "library/debian")
    freed = delete.gc(v2(data))
    assert freed == p["freed"] > 0
    assert debian_layer in blobs(data)                                   # python is built on it
    assert p["shared"] == len(b"debian-rootfs" * 1000)
    assert not (v2(data) / "repositories/library/debian").exists()
    assert (v2(data) / "repositories/library").is_dir()                  # python still lives there


def test_deleting_the_last_tag_frees_the_image_but_not_the_base(data):
    debian_layer = "sha256:" + hashlib.sha256(b"debian-rootfs" * 1000).hexdigest()
    py_layer = "sha256:" + hashlib.sha256(b"python-install" * 500).hexdigest()
    delete.remove_tag(v2(data), "library/python", "3.12-slim")
    assert delete.gc(v2(data)) == 0                                       # -trixie still points at it
    p = delete.preview_registry(data, "docker.io", "library/python", "3.12-slim-trixie")
    delete.remove_tag(v2(data), "library/python", "3.12-slim-trixie")
    assert delete.gc(v2(data)) == p["freed"] > 0
    left = blobs(data)
    assert py_layer not in left and debian_layer in left
    # the layer link of the gone layer is gone too, the base layer's stays
    layers = v2(data) / "repositories/library/python/_layers/sha256"
    assert not (layers / py_layer[7:]).exists() and (layers / debian_layer[7:]).exists()


def test_by_digest_pulls_survive_a_gc(data):
    """A manifest without a tag (pulled by digest) has a revision link: it stays."""
    repo = v2(data) / "repositories/library/python/_manifests"
    digest = (repo / "tags/3.12-slim/current/link").read_text()
    for t in ("3.12-slim", "3.12-slim-trixie", "gone"):
        import shutil
        shutil.rmtree(repo / "tags" / t)
    assert delete.gc(v2(data)) == 0
    assert digest in blobs(data)


# ---------- hugging face ----------

def test_hf_delete_prunes_the_lfs_index(data):
    o = data / "olah" / "repos" / "lfs"
    (o / "object_index" / "aa").mkdir(parents=True)
    (o / "object_index" / "aa" / "x.json").write_text(json.dumps({"content_hash": "x", "repos": [["models", "google", "owl"]]}))
    (o / "object_index" / "aa" / "y.json").write_text(json.dumps({"content_hash": "y", "repos": [["models", "google", "owl"], ["models", "m24", "tts"]]}))
    job = jobsmod.Job(1, "delete", {}, "t", "hf", None, 0)
    asyncio.run(delete.delete_hf(job, data, None, "models", "google/owl"))
    assert not (data / "olah/repos/files/models/google/owl").exists()
    assert not (data / "olah/repos/api/models/google/owl").exists()
    assert not (o / "object_index/aa/x.json").exists()
    assert json.loads((o / "object_index/aa/y.json").read_text())["repos"] == [["models", "m24", "tts"]]


# ---------- the job engine ----------

def engine(tmp_path, runners):
    store = Store(tmp_path / "panel.db")
    events = []
    return Jobs(store, lambda k, d: events.append((k, d)), Problems(), runners), events, store


def test_jobs_run_two_at_a_time_in_order(tmp_path):
    started, gate = [], asyncio.Event()

    async def slow(job):
        started.append(job.title)
        job.item("x", 10).add(10)
        await gate.wait()

    async def main():
        js, _, _ = engine(tmp_path, {"k": slow})
        a, b, c = (js.submit("k", {}, t) for t in "abc")
        sched = asyncio.create_task(js.scheduler())
        await asyncio.sleep(0.05)
        assert started == ["a", "b"] and c.state == "queued"
        js.to_top(c.id)
        gate.set()
        await asyncio.sleep(1.2)
        sched.cancel()
        return a, b, c

    a, b, c = asyncio.run(main())
    assert started == ["a", "b", "c"] and {a.state, b.state, c.state} == {"done"}


def test_failed_jobs_report_and_retry(tmp_path):
    calls = []

    async def flaky(job):
        calls.append(1)
        if len(calls) == 1:
            raise ValueError("404 from upstream")

    async def main():
        js, _, _ = engine(tmp_path, {"k": flaky})
        j = js.submit("k", {"a": 1}, "torch 2.9.1")
        sched = asyncio.create_task(js.scheduler())
        await asyncio.sleep(0.05)
        assert j.state == "failed" and j.error == "404 from upstream"
        assert js.problems.open[f"job:{j.id}"]["sev"] == "error"
        j2 = js.retry(j.id)
        await asyncio.sleep(1.2)
        sched.cancel()
        return j2, js

    j2, js = asyncio.run(main())
    assert j2.state == "done" and j2.params == {"a": 1} and not any(k.startswith("job:") for k in js.problems.open)


def test_stalls_and_cancel(tmp_path, monkeypatch):
    monkeypatch.setattr(jobsmod, "STALL_AFTER", 0.3)

    async def hangs(job):
        job.item("model.bin", 100).add(10)
        await asyncio.sleep(30)

    async def main():
        js, events, _ = engine(tmp_path, {"k": hangs})
        j = js.submit("k", {}, "model.bin")
        tasks = [asyncio.create_task(js.scheduler()), asyncio.create_task(js.ticker(lambda: []))]
        await asyncio.sleep(1.2)
        stalled = j.state
        js.cancel(j.id)
        await asyncio.sleep(0.05)
        for t in tasks:
            t.cancel()
        return stalled, j, events, js

    stalled, j, events, js = asyncio.run(main())
    assert stalled == "stalled" and j.state == "cancelled"
    assert any(k == "progress" for k, _ in events)
    assert not js.problems.open                                         # the stall cleared with the job


def test_a_restart_fails_running_jobs_and_keeps_queued_ones(tmp_path):
    store = Store(tmp_path / "panel.db")
    js = Jobs(store, lambda *a: None, Problems(), {"k": None})
    a, b = js.submit("k", {}, "a"), js.submit("k", {}, "b")
    a.state = "running"
    js._save(a)
    again = Jobs(Store(tmp_path / "panel.db"), lambda *a: None, Problems(), {"k": None})
    assert [j.title for j in again.jobs.values()] == ["b"]
    assert again.get(a.id)["state"] == "failed" and again.get(a.id)["error"] == "panel restarted"


# ---------- an in-memory registry and a fake Olah ----------

class FakeRegistry:
    """Enough of the distribution API for pulls and monolithic pushes."""

    def __init__(self):
        self.blobs, self.manifests = {}, {}
        self.n = 0

    def add_blob(self, data: bytes) -> str:
        d = "sha256:" + hashlib.sha256(data).hexdigest()
        self.blobs[d] = data
        return d

    def add_manifest(self, name, ref, m: dict) -> str:
        raw = json.dumps(m).encode()
        d = "sha256:" + hashlib.sha256(raw).hexdigest()
        self.manifests[(name, d)] = (m["mediaType"], raw)
        self.manifests[(name, ref)] = (m["mediaType"], raw)
        return d

    def handler(self, req: httpx.Request) -> httpx.Response:
        path = req.url.path
        if m := re.match(r"^/v2/(.+)/manifests/(.+)$", path):
            name, ref = m.groups()
            if req.method == "PUT":
                raw = req.read()
                d = "sha256:" + hashlib.sha256(raw).hexdigest()
                self.manifests[(name, ref)] = self.manifests[(name, d)] = (req.headers["content-type"], raw)
                return httpx.Response(201)
            if (name, ref) not in self.manifests:
                return httpx.Response(404)
            mt, raw = self.manifests[(name, ref)]
            return httpx.Response(200, content=raw, headers={"Content-Type": mt, "Docker-Content-Digest": "sha256:" + hashlib.sha256(raw).hexdigest()})
        if m := re.match(r"^/v2/(.+)/blobs/uploads/$", path):
            self.n += 1
            return httpx.Response(202, headers={"Location": f"/v2/{m.group(1)}/blobs/uploads/u{self.n}"})
        if re.match(r"^/v2/(.+)/blobs/uploads/u\d+$", path):
            data = req.read()
            d = req.url.params["digest"]
            assert "sha256:" + hashlib.sha256(data).hexdigest() == d, "pushed bytes do not match the digest"
            self.blobs[d] = data
            return httpx.Response(201)
        if m := re.match(r"^/v2/(.+)/blobs/(sha256:.+)$", path):
            d = m.group(2)
            if d not in self.blobs:
                return httpx.Response(404)
            return httpx.Response(200, content=b"" if req.method == "HEAD" else self.blobs[d])
        return httpx.Response(404)


def multiarch(reg: FakeRegistry, name="library/alpine", tag="3.22"):
    plats = {}
    for arch in ("amd64", "arm64"):
        cfg = reg.add_blob(json.dumps({"architecture": arch, "os": "linux"}).encode())
        layer = reg.add_blob(f"{arch}-rootfs".encode() * 100)
        plats[arch] = reg.add_manifest(name, f"m-{arch}", {"schemaVersion": 2, "mediaType": "application/vnd.oci.image.manifest.v1+json",
                                                           "config": {"digest": cfg, "size": 30}, "layers": [{"digest": layer, "size": 1000}]})
    reg.add_manifest(name, tag, {"schemaVersion": 2, "mediaType": "application/vnd.oci.image.index.v1+json", "manifests": [
        {"digest": plats["amd64"], "platform": {"os": "linux", "architecture": "amd64"}},
        {"digest": plats["arm64"], "platform": {"os": "linux", "architecture": "arm64", "variant": "v8"}},
        {"digest": "sha256:" + "0" * 64, "platform": {"os": "unknown", "architecture": "unknown"}}]})
    return plats


@pytest.fixture()
def registries(monkeypatch):
    """One fake registry per host the client talks to."""
    regs = {}

    def handler(req):
        return regs.setdefault(req.url.host, FakeRegistry()).handler(req)

    monkeypatch.setattr(prefetch, "client", lambda **kw: httpx.AsyncClient(transport=httpx.MockTransport(handler), **kw))
    import app.operations.importer as importer
    monkeypatch.setattr(importer, "client", lambda **kw: httpx.AsyncClient(transport=httpx.MockTransport(handler), **kw))
    return regs


def job(params, kind="k"):
    return jobsmod.Job(1, kind, params, "t", "", None, 0)


def test_container_prefetch_reads_the_wanted_platform(registries):
    hub = registries.setdefault("reg-hub", FakeRegistry())
    multiarch(hub)
    j = job({"ref": "alpine:3.22", "platforms": ["linux/arm64"]})
    asyncio.run(prefetch.run_container(j))
    assert len(j.items) == 2 and all(i.done == i.total > 0 for i in j.items) and all("arm64" in i.name for i in j.items)
    with pytest.raises(ValueError, match="has none of linux/s390x"):
        asyncio.run(prefetch.run_container(job({"ref": "alpine:3.22", "platforms": ["linux/s390x"]})))


def test_copy_into_local(registries):
    hub = registries.setdefault("reg-hub", FakeRegistry())
    plats = multiarch(hub)
    asyncio.run(prefetch.run_copy(job({"ref": "docker.io/library/alpine:3.22", "name": "alpine-pinned", "tag": "v1", "platforms": ["linux/amd64"]})))
    local = registries["reg-local"]
    mt, raw = local.manifests[("local/alpine-pinned", "v1")]
    assert "sha256:" + hashlib.sha256(raw).hexdigest() == plats["amd64"]
    assert all(l["digest"] in local.blobs for l in json.loads(raw)["layers"])


def archive_docker_save(path: Path):
    layer = io.BytesIO()
    with tarfile.open(fileobj=layer, mode="w") as t:
        info = tarfile.TarInfo("app/hello")
        info.size = 5
        t.addfile(info, io.BytesIO(b"hello"))
    files = {"cfg.json": json.dumps({"architecture": "amd64", "os": "linux", "rootfs": {"type": "layers"}}).encode(),
             "abc/layer.tar": layer.getvalue(),
             "manifest.json": json.dumps([{"Config": "cfg.json", "RepoTags": ["x:1"], "Layers": ["abc/layer.tar"]}]).encode()}
    with tarfile.open(path, "w") as t:
        for n, b in files.items():
            info = tarfile.TarInfo(n)
            info.size = len(b)
            t.addfile(info, io.BytesIO(b))


def archive_oci(path: Path):
    files = {}

    def blob(b: bytes) -> str:
        d = "sha256:" + hashlib.sha256(b).hexdigest()
        files[f"blobs/sha256/{d[7:]}"] = b
        return d
    cfg = blob(b'{"architecture":"amd64","os":"linux"}')
    layer = blob(b"layer-bytes" * 50)
    man = json.dumps({"schemaVersion": 2, "mediaType": "application/vnd.oci.image.manifest.v1+json",
                      "config": {"mediaType": "application/vnd.oci.image.config.v1+json", "digest": cfg, "size": 37},
                      "layers": [{"mediaType": "application/vnd.oci.image.layer.v1.tar+gzip", "digest": layer, "size": 550}]}).encode()
    md = blob(man)
    att = blob(json.dumps({"schemaVersion": 2, "mediaType": "application/vnd.oci.image.manifest.v1+json", "config": {"digest": cfg, "size": 37}, "layers": []}).encode())
    idx = json.dumps({"schemaVersion": 2, "mediaType": "application/vnd.oci.image.index.v1+json", "manifests": [
        {"mediaType": "application/vnd.oci.image.manifest.v1+json", "digest": md, "size": len(man), "platform": {"os": "linux", "architecture": "amd64"}},
        # docker save lists other platforms too, without their blobs
        {"mediaType": "application/vnd.oci.image.manifest.v1+json", "digest": "sha256:" + "e" * 64, "size": 500, "platform": {"os": "linux", "architecture": "arm64"}},
        {"mediaType": "application/vnd.oci.image.manifest.v1+json", "digest": att, "size": 10, "platform": {"os": "unknown", "architecture": "unknown"},
         "annotations": {"vnd.docker.reference.type": "attestation-manifest"}}]}).encode()
    ix = blob(idx)
    files["index.json"] = json.dumps({"schemaVersion": 2, "manifests": [{"mediaType": "application/vnd.oci.image.index.v1+json", "digest": ix, "size": len(idx)}]}).encode()
    files["oci-layout"] = b'{"imageLayoutVersion":"1.0.0"}'
    with tarfile.open(path, "w") as t:
        for n, b in files.items():
            info = tarfile.TarInfo(n)
            info.size = len(b)
            t.addfile(info, io.BytesIO(b))
    return md


def test_import_a_docker_save_archive(registries, tmp_path):
    p = tmp_path / "x.tar"
    archive_docker_save(p)
    j = job({"upload": str(p), "name": "Hole", "tag": "v9"})
    asyncio.run(run_import(j))
    local = registries["reg-local"]
    mt, raw = local.manifests[("local/hole", "v9")]
    m = json.loads(raw)
    assert m["layers"][0]["mediaType"] == "application/vnd.oci.image.layer.v1.tar" and m["layers"][0]["digest"] in local.blobs
    assert not p.exists()                                                # the upload is removed


def test_import_an_oci_archive_leaves_attestations_out(registries, tmp_path):
    p = tmp_path / "y.tar"
    md = archive_oci(p)
    blobs_, manifests = Archive(p).plan()
    assert len(manifests) == 2 and manifests[0][0] == md                # the platform manifest, then the index
    assert len(json.loads(manifests[1][2])["manifests"]) == 1
    asyncio.run(run_import(job({"upload": str(p), "name": "tool", "tag": "1"})))
    assert ("local/tool", "1") in registries["reg-local"].manifests


def test_hf_prefetch_skips_cached_files(monkeypatch):
    got = []

    def olah(req: httpx.Request):
        p = req.url.path
        if p == "/api/models/google/owl/revision/main":
            return httpx.Response(200, json={"sha": "abc1234", "siblings": [{"rfilename": f} for f in ("config.json", "model.safetensors", "pytorch_model.bin", "onnx/model.onnx")]})
        if p.endswith("/paths-info/abc1234"):
            return httpx.Response(200, json=[{"path": "model.safetensors", "size": 9, "lfs": {"size": 2000}}])
        if p.startswith("/google/owl/resolve/abc1234/"):
            got.append(p.rsplit("/abc1234/", 1)[1])
            return httpx.Response(200, content=b"x" * 2000)
        return httpx.Response(404)

    monkeypatch.setattr(prefetch, "client", lambda **kw: httpx.AsyncClient(transport=httpx.MockTransport(olah), **kw))
    j = job({"repo": "google/owl", "type": "models", "revision": "main", "include": ["*.json", "*.safetensors"], "exclude": []})
    asyncio.run(prefetch.run_hf(j, "http://olah:8090", lambda repo, sha: {"config.json"}))
    assert got == ["model.safetensors"] and j.items[0].total == 2000 and j.items[0].done == 2000


def test_wheel_choice():
    fits = prefetch.wheel_fits
    assert fits("numpy-2.5.3-cp312-cp312-manylinux_2_27_x86_64.manylinux_2_28_x86_64.whl", "3.12", "linux") == 32
    assert fits("numpy-2.5.3-cp312-cp312-win_amd64.whl", "3.12", "linux") is None
    assert fits("numpy-2.5.3-cp312-cp312-win_amd64.whl", "3.12", "windows") == 32
    assert fits("numpy-2.5.3-cp313-cp313-manylinux_2_28_x86_64.whl", "3.12", "linux") is None
    assert fits("hf_xet-1.3.2-cp37-abi3-manylinux_2_17_x86_64.manylinux2014_x86_64.whl", "3.12", "linux") == 22
    assert fits("fastapi-0.143.0-py3-none-any.whl", "3.12", "mac") == 11
    assert fits("torch-2.14.1-cp312-cp312-macosx_14_0_arm64.whl", "3.12", "mac") == 32
    assert fits("pkg-1.0.tar.gz", "3.12", "linux") == 0


def test_simple_page_links_stay_inside_the_stack():
    page = '<a href="../../+f/aa/bb/fastapi-0.143.0-py3-none-any.whl#sha256=x">fastapi-0.143.0-py3-none-any.whl</a>' \
           '<a href="https://localhost:5000:8443/root/pypi/+f/cc/dd/fastapi-0.142.2.tar.gz">fastapi-0.142.2.tar.gz</a>'

    async def go():
        t = httpx.MockTransport(lambda r: httpx.Response(200, text=page))
        async with httpx.AsyncClient(transport=t) as c:
            return await prefetch.simple_files(c, "http://devpi:3141", "pypi", "FastAPI")
    files = asyncio.run(go())
    assert files == [("fastapi-0.143.0-py3-none-any.whl", "http://devpi:3141/root/pypi/+f/aa/bb/fastapi-0.143.0-py3-none-any.whl"),
                     ("fastapi-0.142.2.tar.gz", "http://devpi:3141/root/pypi/+f/cc/dd/fastapi-0.142.2.tar.gz")]


def test_parse_ref():
    from app.registry.oci import parse_ref
    assert parse_ref("nginx:1.29") == ("docker.io", "library/nginx", "1.29")
    assert parse_ref("localhost:5000/ghcr.io/open-webui/open-webui:main") == ("ghcr.io", "open-webui/open-webui", "main")
    assert parse_ref("lscr.io/linuxserver/sonarr") == ("ghcr.io", "linuxserver/sonarr", "latest")
    assert parse_ref("python@sha256:" + "a" * 64)[2] == "sha256:" + "a" * 64
    with pytest.raises(ValueError):
        parse_ref("example.com/x:1")


# ---------- the API ----------

@pytest.fixture()
def client(data, tmp_path, request):
    cfg = cfg_for(data, tmp_path / "state")
    cfg.no_auth = getattr(request, "param", False)
    cfg.dev = not cfg.no_auth
    app = create_app(cfg, background=False)
    with TestClient(app, base_url="http://127.0.0.1", headers={"X-Panel": "1"}) as c:
        asyncio.run(app.state.panel.scan())
        if not cfg.no_auth:
            assert c.get("/auth/dev-login?user=max&groups=admins", follow_redirects=False).status_code == 303
        c.app_ = app
        yield c


@pytest.mark.parametrize("client", [False, True], indirect=True, ids=["dev", "noauth"])
def test_delete_needs_the_typed_name(client):
    p = client.get("/api/delete-preview", params={"p": ["containers", "docker.io", "library/debian"]}).json()
    assert p["confirm"] == "library/debian" and p["freed"] > 0 and p["shared"] > 0 and not p["permanent"]
    r = client.post("/api/jobs", json={"kind": "delete", "path": ["containers", "docker.io", "library/debian"], "confirm": "debian"})
    assert r.status_code == 400 and "library/debian" in r.json()["error"]
    r = client.post("/api/jobs", json={"kind": "delete", "path": ["containers", "docker.io", "library/debian"], "confirm": "library/debian"})
    assert r.status_code == 200 and r.json()["state"] == "queued"
    assert client.get("/api/delete-preview", params={"p": ["local", "local/hole"]}).json()["permanent"] is True
    assert client.get("/api/delete-preview", params={"p": ["containers", "docker.io", "library/python", "3.12-slim", "linux/amd64"]}).status_code == 400


def test_job_requests_are_checked(client):
    bad = [{"kind": "prefetch-container", "ref": ""}, {"kind": "prefetch-container", "ref": "example.com/x"},
           {"kind": "prefetch-container", "ref": "local/hole:v1"}, {"kind": "prefetch-python", "requirements": "# only a comment"},
           {"kind": "prefetch-hf", "repo": "../etc"}, {"kind": "nope"}]
    for b in bad:
        assert client.post("/api/jobs", json=b).status_code == 400, b
    j = client.post("/api/jobs", json={"kind": "prefetch-container", "ref": "python:3.12-slim", "platforms": ["linux/arm64"]}).json()
    assert j["title"] == "docker.io/library/python:3.12-slim · arm64" and j["path"] == ["containers", "docker.io", "library/python", "3.12-slim"]
    assert any(x["id"] == j["id"] for x in client.get("/api/jobs").json()["active"])
    assert client.delete(f'/api/jobs/{j["id"]}').json() == {"ok": True}
    # the job sits where its download lands, not on the node the dialog was opened from
    h = client.post("/api/jobs", json={"kind": "prefetch-hf", "repo": "https://huggingface.co/google/owl", "include": ["*.json"],
                                       "path": ["hf", "google", "other-repo"]}).json()
    assert h["path"] == ["hf", "google", "owl"]


def test_hf_picker_lists_metadata_and_downloads_exact_files(client, monkeypatch):
    selected = "nested/model[4] #1.gguf"
    names = [selected, "nested/model4 #1.gguf", "other.gguf"]
    fetched = []

    def olah(req):
        path = req.url.path
        if path in ("/api/datasets/org/demo/revision/main", "/api/datasets/org/demo/revision/abc1234"):
            return httpx.Response(200, json={"sha": "abc1234", "siblings": [{"rfilename": n} for n in names]})
        if path.endswith("/paths-info/abc1234"):
            return httpx.Response(200, json=[{"path": n, "size": 3} for n in names])
        if path.startswith("/datasets/org/demo/resolve/abc1234/"):
            fetched.append(path.split("/abc1234/")[1])
            return httpx.Response(200, content=b"abc")
        return httpx.Response(404)

    monkeypatch.setattr(prefetch, "client", lambda **kw: httpx.AsyncClient(transport=httpx.MockTransport(olah), **kw))
    target = {"repo": "org/demo", "type": "datasets"}
    listing = client.post("/api/hf/files", json=target).json()
    assert listing == {"revision": "abc1234", "files": [{"name": n, "size": 3} for n in names]}
    assert not fetched
    body = {**target, "kind": "prefetch-hf", "revision": listing["revision"]}
    for files in ([], "../file", ["../file"]):
        assert client.post("/api/jobs", json={**body, "files": files}).status_code == 400
    actions = client.app_.state.panel.actions
    j = actions.submit({**body, "files": [selected]})
    asyncio.run(actions.runners()[j.kind](j))
    assert fetched == [selected]
    missing = actions.submit({**body, "files": ["gone.gguf"]})
    with pytest.raises(ValueError, match="missing"):
        asyncio.run(actions.runners()[missing.kind](missing))
    assert fetched == [selected]
    fetched.clear()
    all_files = actions.submit(body)
    asyncio.run(actions.runners()[all_files.kind](all_files))
    assert fetched == names


def test_hf_bulk_delete_checks_selection_and_stops_once(client, data):
    panel = client.app_.state.panel
    repo = ["hf", "google", "owl"]
    rev = panel.actions.node(repo)["children"][0]
    path = [*repo, rev["key"]]
    files = ["config.json", "model.safetensors"]
    body = {"kind": "delete", "path": path, "files": files, "confirm": "owl@" + rev["name"]}
    for invalid in ({"files": []}, {"confirm": ""}, {"files": ["../owl"]}, {"files": ["pytorch_model.bin"]}):
        assert client.post("/api/jobs", json={**body, **invalid}).status_code == 400
    j = panel.actions.submit(body)
    panel.marks.set([*path, files[1]], pinned=True)
    assert client.post("/api/jobs", json=body).status_code == 400
    with pytest.raises(ValueError, match="pinned"):
        asyncio.run(panel.actions.run_delete(j))
    panel.marks.set([*path, files[1]], pinned=False)

    calls = []
    class Docker:
        async def stop(self, name):
            calls.append(("stop", name))

        async def start(self, name):
            calls.append(("start", name))

    panel.docker = Docker()
    asyncio.run(panel.actions.run_delete(j))
    assert calls == [("stop", "cache-olah"), ("start", "cache-olah")]
    asyncio.run(panel.scan())
    states = {f["name"]: f["state"] for f in panel.actions.node(path)["children"]}
    assert states == {"README.md": "full", "config.json": "none", "model.safetensors": "none", "pytorch_model.bin": "none"}


def test_hf_card_resumes_exact_selection_or_downloads_other_files(client):
    actions = client.app_.state.panel.actions
    path = ["hf", "google", "owl"]
    rev = actions.node(path)["children"][0]
    actions.submit({"kind": "prefetch-hf", "repo": "google/owl", "revision": rev["info"]["rev"], "files": ["config.json"]})
    assert actions.submit({"kind": "download", "path": path}).params["files"] == ["config.json"]
    j = actions.submit({"kind": "download", "path": [*path, rev["key"]], "files": ["model.safetensors"]})
    assert j.params["revision"] == rev["info"]["rev"] and j.params["files"] == ["model.safetensors"]
    assert actions.wanted(path)["files"] == ["config.json"]
    assert "files" not in actions.submit({"kind": "download", "path": path, "all": True}).params


def test_import_upload(client, tmp_path):
    p = tmp_path / "x.tar"
    archive_docker_save(p)
    r = client.post("/api/import", params={"name": "BAD NAME", "tag": "v1"}, content=p.read_bytes())
    assert r.status_code == 400
    r = client.post("/api/import", params={"name": "hole", "tag": "v2"}, content=p.read_bytes())
    assert r.status_code == 200 and r.json()["title"] == "Import local/hole:v2"
    assert len(list((client.app_.state.panel.cfg.state / "uploads").iterdir())) == 1


# ---------- add (index only) and the card's download ----------

def test_index_only_fetches_manifests_and_configs_not_layers(registries):
    hub = registries.setdefault("reg-hub", FakeRegistry())
    multiarch(hub)
    asked = []
    blob = hub.handler

    def spy(req):
        asked.append(req.url.path)
        return blob(req)
    hub.handler = spy
    j = job({"ref": "alpine:3.22", "platforms": ["linux/amd64"], "only": "index"})
    asyncio.run(prefetch.run_container(j))
    assert [i.name for i in j.items] == ["linux/amd64 · config"] and j.items[0].done == j.items[0].total > 0
    assert sum("/blobs/" in p for p in asked) == 1                      # the config, no layer


def test_index_only_hf_gets_sizes_and_the_card_files(monkeypatch):
    got, sized = [], []

    def olah(req: httpx.Request):
        p = req.url.path
        if p == "/api/models/google/owl/revision/main":
            return httpx.Response(200, json={"sha": "abc1234", "siblings": [{"rfilename": f} for f in ("config.json", "model.safetensors", "README.md")]})
        if p.endswith("/paths-info/abc1234"):
            sized.append(req.read().decode())
            return httpx.Response(200, json=[])
        if p.startswith("/google/owl/resolve/abc1234/"):
            got.append(p.rsplit("/abc1234/", 1)[1])
            return httpx.Response(200, content=b"{}")
        return httpx.Response(404)

    monkeypatch.setattr(prefetch, "client", lambda **kw: httpx.AsyncClient(transport=httpx.MockTransport(olah), **kw))
    j = job({"repo": "google/owl", "type": "models", "revision": "main", "include": ["*.safetensors"], "exclude": [], "only": "index"})
    asyncio.run(prefetch.run_hf(j, "http://olah:8090", lambda repo, sha: set()))
    assert sorted(got) == ["README.md", "config.json"] and "model.safetensors" in sized[0]


def test_index_only_python_asks_the_simple_page(monkeypatch):
    pages = []

    def devpi(req: httpx.Request):
        pages.append(req.url.path)
        if req.url.path == "/root/pypi/+simple/fastapi/":
            return httpx.Response(200, text='<a href="../../+f/aa/fastapi-0.143.0-py3-none-any.whl#sha256=x">fastapi-0.143.0-py3-none-any.whl</a>')
        return httpx.Response(404)

    monkeypatch.setattr(prefetch, "client", lambda **kw: httpx.AsyncClient(transport=httpx.MockTransport(devpi), **kw))
    j = job({"requirements": "fastapi[standard]==0.143.0", "index": "pypi", "only": "index"})
    asyncio.run(prefetch.run_python(j, "http://devpi:3141"))
    assert pages == ["/root/pypi/+simple/fastapi/"] and j.unit == "items" and j.items[0].done == 1
    with pytest.raises(ValueError, match="no such project"):
        asyncio.run(prefetch.run_python(job({"requirements": "nope", "index": "pypi", "only": "index"}), "http://devpi:3141"))


def test_an_indexed_platform_is_not_a_started_download(tmp_path):
    from app.scan.registry import scan_storage
    reg = Reg(tmp_path / "r")
    m, _ = image(reg, [b"layer-1", b"layer-2"], [], store=True)
    for d in ("layer-1", "layer-2"):                                      # the config stays, the layers go
        p = reg.v2 / "blobs" / "sha256"
        h = hashlib.sha256(d.encode()).hexdigest()
        (p / h[:2] / h / "data").unlink()
    reg.tag("x/y", "1", m)
    repos, _ = scan_storage(tmp_path / "r", Store(tmp_path / "panel.db"), [], [], "docker.io", own=False)
    plat = repos[0]["children"][0]["children"][0]
    assert plat["state"] == "none" and plat["runs"] == [] and "image" in plat["info"]       # details from the config


def test_the_card_downloads_what_the_entity_was_added_with(client):
    jobs = client.app_.state.panel.jobs
    a = client.post("/api/jobs", json={"kind": "prefetch-hf", "repo": "google/owl", "include": ["*.bin"], "only": "index"}).json()
    assert a["title"].startswith("Index google/owl") and a["only"] == "index"
    jobs.cancel(a["id"])
    item = client.get("/api/item", params={"p": ["hf", "google", "owl"]}).json()
    assert item["want"]["include"] == ["*.bin"] and item["want"]["only"] == "index"
    d = client.post("/api/jobs", json={"kind": "download", "path": ["hf", "google", "owl"]}).json()
    p = client.get(f'/api/jobs/{d["id"]}').json()["params"]
    assert p["include"] == ["*.bin"] and "only" not in p and p["via"] == "download"
    jobs.cancel(d["id"])
    # one file from the card: that file only, and the remembered add stays as it was
    rev = client.get("/api/item", params={"p": ["hf", "google", "owl"]}).json()["children"][0]["key"]
    f = client.post("/api/jobs", json={"kind": "download", "path": ["hf", "google", "owl", rev, "pytorch_model.bin"]}).json()
    assert client.get(f'/api/jobs/{f["id"]}').json()["params"]["files"] == ["pytorch_model.bin"]
    jobs.cancel(f["id"])
    assert client.get("/api/item", params={"p": ["hf", "google", "owl"]}).json()["want"]["include"] == ["*.bin"]
    e = client.post("/api/jobs", json={"kind": "download", "path": ["hf", "google", "owl"], "all": True}).json()
    assert client.get(f'/api/jobs/{e["id"]}').json()["params"]["include"] == []
    jobs.cancel(e["id"])
    # a tag never added here: linux/amd64 and what was started
    t = client.post("/api/jobs", json={"kind": "download", "path": ["containers", "docker.io", "library/python", "3.12-slim", "linux/arm64/v8"]}).json()
    assert client.get(f'/api/jobs/{t["id"]}').json()["params"]["platforms"] == ["linux/arm64/v8"]
    jobs.cancel(t["id"])
    assert client.post("/api/jobs", json={"kind": "download", "path": ["containers", "docker.io", "library/python"]}).status_code == 400


# ---------- pins and notes ----------

@pytest.mark.parametrize("client", [False, True], indirect=True, ids=["dev", "noauth"])
def test_a_pin_blocks_deletes_above_and_below(client):
    tag = ["containers", "docker.io", "library/python", "3.12-slim"]
    assert client.put("/api/marks", json={"path": tag, "pinned": True, "note": "base of everything"}).json() == {"pinned": True, "note": "base of everything"}
    item = client.get("/api/item", params={"p": tag}).json()
    assert item["pinned"] and item["note"] == "base of everything" and item["mark"]["pinned"]
    for p, confirm in ((tag, "library/python:3.12-slim"), (tag[:3], "library/python")):
        r = client.post("/api/jobs", json={"kind": "delete", "path": p, "confirm": confirm})
        assert r.status_code == 400 and "pinned" in r.json()["error"], p
    assert client.post("/api/jobs", json={"kind": "delete", "path": ["containers", "docker.io", "library/debian"], "confirm": "library/debian"}).status_code == 200
    client.put("/api/marks", json={"path": tag, "pinned": False, "note": ""})
    assert client.post("/api/jobs", json={"kind": "delete", "path": tag, "confirm": "library/python:3.12-slim"}).status_code == 200


def test_pinned_hf_files_stay_fresh_for_olahs_lru(client):
    import os
    panel = client.app_.state.panel
    panel.marks.set(["hf", "google", "owl"], pinned=True)
    entry = next(panel.cfg.data.glob("olah/repos/files/models/google/owl/resolve/*/config.json"))
    os.utime(entry / "meta.lock", (1_000_000, 1_000_000))          # what Olah orders its LRU by
    assert panel.marks.touch_pinned_hf(panel.tree) >= 3
    assert (entry / "meta.lock").stat().st_mtime > 1_000_000


def test_cleanup_findings(client):
    from app.catalog.cleanup import findings
    panel = client.app_.state.panel
    tree = panel.tree
    later = int(time.time() * 1000) + 100 * 86400 * 1000
    got = {g["key"]: g for g in findings(tree, since=int(time.time() * 1000), pinned=set(), now=later)["groups"]}
    assert all(i["path"][0] != "local" for g in got.values() for i in g["items"])
    unused = {tuple(i["path"]) for i in got["unused"]["items"]}
    assert ("containers", "docker.io", "library/python", "3.12-slim") in unused and ("hf", "google", "owl") in unused
    assert [i["path"][-1] for i in got["oldtags"]["items"] if i["path"][2] == "library/python"]       # the other tags
    assert [i["path"] for i in got["partial"]["items"]] == [["hf", "m24", "tts", "9e6c8d1f2a33", "big.bin"]]   # big.bin, half there
    # a pin keeps an item (and what is under it) out
    pinned = {("containers", "docker.io", "library/python")}
    again = {g["key"]: g for g in findings(tree, since=int(time.time() * 1000), pinned=pinned, now=later)["groups"]}
    assert not any(i["path"][2] == "library/python" for k in ("unused", "oldtags") for i in again.get(k, {"items": []})["items"] if i["path"][0] == "containers")
    # counting just started: no "not used" yet
    assert "unused" not in {g["key"] for g in findings(tree, since=later - 3 * 86400 * 1000, pinned=set(), now=later)["groups"]}
    assert client.get("/api/cleanup").status_code == 200
