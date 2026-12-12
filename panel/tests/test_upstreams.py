"""Custom upstreams. The records and their logins, devpi's gate, the token flow, and the
pull-through against a fake registry that wants a Bearer token (what it stores is what the scanner
and the garbage collection read)."""
import asyncio
import hashlib
import json
import re

import httpx
import pytest
from app.main import create_app
from app.operations import delete
from app.origins import upstreams
from app.origins.upstreams import Remote, clean_url, with_login, without_login
from app.registry import oci, pullthrough
from app.runtime.store import Store
from app.scan.registry import scan_storage
from fastapi.testclient import TestClient

from .fixturetree import build
from .test_manage import FakeRegistry, cfg_for, multiarch

# ---------- URLs and logins ----------

def test_urls_and_logins():
    assert clean_url("python", "https://nexus.example.com/repository/pypi/simple") == "https://nexus.example.com/repository/pypi/simple/"
    assert clean_url("registry", "https://reg.example.com/v2/") == "https://reg.example.com"
    for bad in ("ftp://x", "nexus.example.com", "https://bob:pw@nexus.example.com/simple/"):
        with pytest.raises(ValueError):
            clean_url("python", bad)
    u = with_login("https://nexus.example.com/simple/", ("bob@work", "p:w/d"))
    assert u == "https://bob%40work:p%3Aw%2Fd@nexus.example.com/simple/"
    assert without_login(u) == "https://nexus.example.com/simple/" and without_login("https://pypi.org/simple/") == "https://pypi.org/simple/"


class Rows:
    """Upstreams' read side, enough for the gate and the pull-through."""

    def __init__(self, rows, remotes=None):
        self.rows, self.remotes = rows, remotes or {}

    def get(self, name):
        return self.rows.get(name)

    def remote(self, name):
        r = self.rows.get(name)
        return self.remotes.get(name) if r and r["enabled"] else None

    gate = upstreams.Upstreams.gate


def test_devpi_gate_hides_the_config_and_disabled_indexes():
    up = Rows({"work": {"kind": "python", "enabled": 0}, "friend": {"kind": "python", "enabled": 1}})
    allowed = lambda p: upstreams.Upstreams.gate(up, p)
    assert not allowed("/root") and not allowed("/root/") and not allowed("/root/friend") and not allowed("/root/pypi/")
    assert allowed("/root/friend/+simple/numpy/") and allowed("/root/friend/+f/aa/bb/x.whl") and allowed("/+api")
    assert not allowed("/root/work/+simple/numpy/")


# ---------- an upstream registry that wants a token ----------

class TokenRegistry(FakeRegistry):
    """Bearer token flow: /v2/... answers 401 with a challenge; /token gives "T" for bob:pw."""

    def __init__(self, login=("bob", "pw")):
        super().__init__()
        self.login, self.calls, self.served, self.offline, self.corrupt = login, [], [], False, set()

    def handler(self, req: httpx.Request) -> httpx.Response:
        if self.offline:
            raise httpx.ConnectError("offline", request=req)
        self.calls.append((req.method, req.url.path))
        if req.url.path == "/token":
            want = "Basic " + __import__("base64").b64encode(f"{self.login[0]}:{self.login[1]}".encode()).decode()
            if req.headers.get("authorization") != want:
                return httpx.Response(401)
            return httpx.Response(200, json={"token": "T", "expires_in": 300})
        if req.headers.get("authorization") != "Bearer T":
            return httpx.Response(401, headers={"WWW-Authenticate": 'Bearer realm="https://up.example/token",service="up",scope="repository:x:pull"'})
        self.served.append((req.method, req.url.path))
        m = re.match(r"^/v2/(.+)/blobs/(sha256:.+)$", req.url.path)
        if m and m.group(2) in self.corrupt:
            return httpx.Response(200, content=b"not the bytes")
        return super().handler(req)


def test_remote_gets_and_keeps_a_token():
    up = TokenRegistry()

    async def go():
        async with httpx.AsyncClient(transport=httpx.MockTransport(up.handler)) as c:
            r = Remote("https://up.example", ("bob", "pw"))
            assert (await r.send(c, "GET", "/v2/")).status_code == 404       # FakeRegistry has no /v2/ route: past the auth
            await r.send(c, "GET", "/v2/")
            with pytest.raises(PermissionError, match="rejected"):
                await Remote("https://up.example", ("bob", "nope")).send(c, "GET", "/v2/")
    asyncio.run(go())
    assert sum(1 for c in up.calls if c[1] == "/token") == 2                    # one for bob:pw (kept), one rejected


@pytest.fixture()
def pull(tmp_path, monkeypatch):
    up = TokenRegistry()
    plats = multiarch(up)
    monkeypatch.setattr(pullthrough, "client", lambda **kw: httpx.AsyncClient(transport=httpx.MockTransport(up.handler), **kw))
    rows = Rows({"friend.reg": {"kind": "registry", "enabled": 1}}, {"friend.reg": Remote("https://up.example", ("bob", "pw"))})
    pt = pullthrough.PullThrough(tmp_path / "data", rows)
    return pt, up, plats, tmp_path / "data"


def test_pull_through_serves_and_keeps_an_image(pull):
    pt, up, plats, data = pull
    with TestClient(pt.app()) as c:
        r = c.get("/v2/friend.reg/library/alpine/manifests/3.22", headers={"Accept": oci.ACCEPT})
        assert r.status_code == 200 and r.headers["content-type"] == "application/vnd.oci.image.index.v1+json"
        index = r.json()
        amd = next(e["digest"] for e in index["manifests"] if e["platform"]["architecture"] == "amd64")
        m = c.get(f"/v2/friend.reg/library/alpine/manifests/{amd}").json()
        for d in [m["config"]["digest"]] + [l["digest"] for l in m["layers"]]:
            b = c.get(f"/v2/friend.reg/library/alpine/blobs/{d}")
            assert b.status_code == 200 and "sha256:" + hashlib.sha256(b.content).hexdigest() == d
        before = len(up.calls)
        assert c.head(f"/v2/friend.reg/library/alpine/blobs/{m['layers'][0]['digest']}").headers["content-length"] == str(len(up.blobs[m["layers"][0]["digest"]]))
        c.get(f"/v2/friend.reg/library/alpine/blobs/{m['layers'][0]['digest']}")
        assert len(up.calls) == before                                          # from disk now
        # the tag is asked upstream again (a HEAD), the bytes come from disk
        c.get("/v2/friend.reg/library/alpine/manifests/3.22")
        assert up.calls[-1] == ("HEAD", "/v2/library/alpine/manifests/3.22")
        # upstream gone: the last known digest
        up.offline = True
        assert c.get("/v2/friend.reg/library/alpine/manifests/3.22").json() == index
        assert c.get("/v2/friend.reg/library/alpine/manifests/nope").status_code == 502
        up.offline = False
        assert c.put("/v2/friend.reg/library/alpine/manifests/x").status_code == 405
        assert c.get("/v2/nobody/x/manifests/1").json()["errors"][0]["code"] == "NAME_UNKNOWN"
        assert c.get("/v2/friend.reg/library/alpine/manifests/9.99").status_code == 404
    # what the scanner and the garbage collection make of it
    repos, _ = scan_storage(data / "registry" / "friend.reg", Store(data.parent / "panel.db"), [], [], "friend.reg", own=False)
    tag = repos[0]["children"][0]
    states = {p["name"]: p["state"] for p in tag["children"]}
    assert repos[0]["name"] == "library/alpine" and states == {"linux/amd64": "full", "linux/arm64/v8": "none"}
    v2 = data / "registry" / "friend.reg" / "docker" / "registry" / "v2"
    assert delete.gc(v2) == 0
    delete.remove_repo(v2, "library/alpine")
    assert delete.gc(v2) > 0 and delete.blob_sizes(v2) == {}


def test_one_download_for_two_pulls_and_bad_bytes_are_not_kept(pull):
    pt, up, plats, data = pull
    layer = json.loads(up.manifests[("library/alpine", plats["amd64"])][1])["layers"][0]["digest"]

    async def go():
        transport = httpx.ASGITransport(app=pt.app())
        async with httpx.AsyncClient(transport=transport, base_url="http://pull") as c:
            a, b = await asyncio.gather(*(c.get(f"/v2/friend.reg/library/alpine/blobs/{layer}") for _ in range(2)))
            assert a.content == b.content == up.blobs[layer]
            up.corrupt.add(plats["arm64"])
            bad = await c.get(f"/v2/friend.reg/library/alpine/blobs/{plats['arm64']}")
            return bad
    try:
        asyncio.run(go())
    except (httpx.HTTPError, ValueError, RuntimeError):
        pass                                                   # the bad stream breaks off mid-way
    assert up.served.count(("GET", f"/v2/library/alpine/blobs/{layer}")) == 1
    st = pt.storage("friend.reg")
    assert st.has(layer) and not st.has(plats["arm64"])
    assert not list((data / "registry" / "friend.reg" / "_partial").iterdir())


# ---------- the API ----------

@pytest.fixture()
def api(tmp_path, monkeypatch):
    calls = []

    async def ok(kind, url, login):
        calls.append(("check", kind, url, login))
        return {"ok": True, "note": "fine"}

    class FakeDevpi:
        def __init__(self, *a):
            pass

        async def indexes(self):
            return {"pypi"}

        async def create(self, name, mirror_url):
            calls.append(("create", name, mirror_url))

        async def set_url(self, name, mirror_url):
            calls.append(("set_url", name, mirror_url))

        async def delete(self, name):
            calls.append(("delete", name))

    monkeypatch.setattr(upstreams, "check", ok)
    from app.runtime import panel as runtime
    monkeypatch.setattr(runtime, "Devpi", FakeDevpi)
    cfg = cfg_for(build(tmp_path / "cache"), tmp_path / "state")
    cfg.secret_key = "test-only"
    app = create_app(cfg, background=False)
    with TestClient(app, base_url="http://127.0.0.1", headers={"X-Panel": "1"}) as c:
        asyncio.run(app.state.panel.scan())
        assert c.get("/auth/dev-login?user=max&groups=admins", follow_redirects=False).status_code == 303
        c.calls, c.panel = calls, app.state.panel
        yield c
    oci.CUSTOM.clear()


def test_adding_changing_and_removing_upstreams(api):
    r = api.post("/api/upstreams", json={"name": "Work-Nexus", "kind": "python", "url": "https://nexus.example.com/simple",
                                          "user": "bob", "token": "s3cret", "notes": "work"})
    assert r.status_code == 200, r.text
    assert ("create", "work-nexus", "https://bob:s3cret@nexus.example.com/simple/") in api.calls
    listing = api.get("/api/upstreams").text
    assert "s3cret" not in listing and json.loads(listing)["upstreams"][0]["loginSet"] is True
    assert api.post("/api/upstreams", json={"name": "pypi", "kind": "python", "url": "https://x.example/simple/"}).status_code == 400
    assert api.post("/api/upstreams", json={"name": "a.b", "kind": "python", "url": "https://x.example/simple/"}).status_code == 400
    # a registry without a dot would take Docker Hub's unprefixed namespaces (library/python)
    for bad in ("library", "friend", "docker.io"):
        assert api.post("/api/upstreams", json={"name": bad, "kind": "registry", "url": "https://x.example"}).status_code == 400, bad
    # a new URL keeps the stored login
    api.put("/api/upstreams/work-nexus", json={"url": "https://nexus2.example.com/simple/", "user": "bob"})
    assert api.calls[-1] == ("set_url", "work-nexus", "https://bob:s3cret@nexus2.example.com/simple/")
    # off: devpi's gate says no
    api.post("/api/upstreams/work-nexus/enable", json={"on": False})
    assert not api.panel.upstreams.gate("/root/work-nexus/+simple/x/")
    assert api.delete("/api/upstreams/work-nexus").status_code == 200 and ("delete", "work-nexus") not in api.calls  # not in devpi's list
    assert api.get("/api/upstreams").json()["upstreams"] == []


def test_a_registry_upstream_takes_prefetches_and_its_cache_can_go(api):
    assert api.post("/api/upstreams", json={"name": "friend.reg", "kind": "registry", "url": "https://registry.invalid/v2/"}).status_code == 200
    assert oci.CUSTOM == {"friend.reg": "http://127.0.0.1:8098"}
    assert oci.parse_ref("friend.reg/owner/app:1") == ("friend.reg", "owner/app", "1")
    assert oci.parse_ref("library/python:3.13-slim")[0] == "docker.io"          # still Docker Hub
    assert oci.endpoint("friend.reg", "owner/app") == ("http://127.0.0.1:8098", "friend.reg/owner/app")
    j = api.post("/api/jobs", json={"kind": "prefetch-container", "ref": "friend.reg/owner/app:1", "platforms": ["linux/amd64"]}).json()
    assert j["path"] == ["containers", "friend.reg", "owner/app", "1"]
    api.panel.jobs.cancel(j["id"])
    # something it cached, then removed with its cache
    (api.panel.cfg.data / "registry" / "friend.reg" / "docker" / "registry" / "v2" / "blobs").mkdir(parents=True)
    r = api.delete("/api/upstreams/friend.reg", params={"purge": True}).json()
    assert r["result"]["job"] and oci.CUSTOM == {}
    assert api.get(f'/api/jobs/{r["result"]["job"]}').json()["kind"] == "purge-upstream"
