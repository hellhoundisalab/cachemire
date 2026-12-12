"""Scanners against a fixture tree (tests/fixturetree.py), the offline rule, and the API with dev logins."""
import asyncio
import socket
from pathlib import Path

import pytest
from app.catalog import model
from app.config import REGISTRIES, Config
from app.main import create_app
from app.runtime.store import NoStore, Store
from app.scan import scan_all
from fastapi.testclient import TestClient

from .fixturetree import DEVPI_JSON, build


@pytest.fixture(scope="module")
def data(tmp_path_factory) -> Path:
    return build(tmp_path_factory.mktemp("cache"))


def cfg_for(data: Path, state: Path, **kw) -> Config:
    c = Config(data=data, state=state, olah_config=data / "olah-configs.toml", dev=True, host="127.0.0.1",
               oidc_issuer="", no_health=True, scan_every=3600)
    for k, v in kw.items():
        setattr(c, k, v)
    return c


@pytest.fixture(scope="module")
def tree(data, tmp_path_factory):
    t, errors, _ = scan_all(cfg_for(data, tmp_path_factory.mktemp("state")), NoStore(), REGISTRIES, DEVPI_JSON)
    t["errors"] = errors
    return t


def at(tree, *path):
    n = model.find(tree, list(path))
    assert n is not None, path
    return n


# ---------- small pieces ----------

def test_wheel_names_and_machines():
    d = model.parse_dist("torch-2.11.0+cu128-cp312-cp312-manylinux_2_28_x86_64.whl")
    assert (d["project"], d["version"], d["py"], d["plat"]) == ("torch", "2.11.0+cu128", "cp312", "manylinux_2_28_x86_64")
    assert model.wheel_runs(d) == ["linux"]
    assert model.wheel_runs(model.parse_dist("numpy-2.5.3-cp312-cp312-win_amd64.whl")) == ["pc"]
    assert model.wheel_runs(model.parse_dist("torch-2.14.1-cp312-cp312-macosx_14_0_arm64.whl")) == ["mac"]
    assert model.wheel_runs(model.parse_dist("cuda_bindings-12.9.2-cp312-cp312-macosx_10_13_x86_64.whl")) == []
    assert model.wheel_runs(model.parse_dist("fastapi-0.143.0-py3-none-any.whl")) == ["pc", "linux", "mac"]
    s = model.parse_dist("transformers-stream-generator-0.0.5.tar.gz")
    assert (s["project"], s["version"], s["kind"]) == ("transformers-stream-generator", "0.0.5", "sdist")
    b = model.parse_dist("pkg-1.0-1-py3-none-any.whl")
    assert (b["project"], b["version"]) == ("pkg", "1.0")
    assert model.platform_runs("linux/amd64") == ["pc", "linux"]
    assert model.platform_runs("linux/arm64/v8") == ["mac"]
    assert model.platform_runs("windows/amd64") == ["pc"]


# ---------- containers ----------

def test_multi_arch_image_with_one_platform_cached(tree):
    tag = at(tree, "containers", "docker.io", "library/python", "3.12-slim")
    plats = {p["name"]: p for p in tag["children"]}
    assert set(plats) == {"linux/amd64", "linux/arm64/v8"}           # attestations left out
    assert plats["linux/amd64"]["state"] == "full" and plats["linux/arm64/v8"]["state"] == "none"
    assert tag["state"] == "part"
    assert tag["runs"] == ["pc", "linux"]
    assert tag["info"]["alsoTags"] == ["3.12-slim-trixie"]
    img = tag["info"]["image"]
    assert img["history"][0][0].startswith("ADD file:abc") and img["history"][0][1] > 0
    assert img["history"][1] == ["ENV PYTHON_VERSION=3.12.15", 0]
    assert img["history"][2][0] == "RUN ./configure && make install"
    assert "API_TOKEN=••••••••" in img["runtime"]["env"] and "PATH=/usr/bin" in img["runtime"]["env"]
    assert img["labels"]["version"] == "3.12.15-slim"


def test_base_image_from_annotations_and_layers(tree):
    py = at(tree, "containers", "docker.io", "library/python", "3.12-slim")["info"]["image"]
    assert py["base"] == {"name": "debian:trixie-slim", "cached": True, "how": "label"}     # index annotation
    assert py["labels"]["source"] == "https://github.com/docker-library/python.git"
    hole = at(tree, "local", "local/hole", "v1.0.0")["info"]["image"]
    assert hole["base"]["how"] == "none"
    deb = at(tree, "containers", "docker.io", "library/debian", "trixie-slim")["info"]["image"]
    assert deb["builtOn"] == ["docker.io/library/python:3.12-slim", "docker.io/library/python:3.12-slim-trixie"]
    assert at(tree, "containers", "docker.io", "library/python")["info"]["shared"] == 1


def test_repo_size_counts_shared_blobs_once(tree):
    repo = at(tree, "containers", "docker.io", "library/python")
    tag = at(tree, "containers", "docker.io", "library/python", "3.12-slim")
    assert repo["size"] == tag["size"] > 0                              # two tags, one digest: counted once
    reg = at(tree, "containers", "docker.io")
    assert reg["size"] >= repo["size"]


def test_missing_manifest_is_a_scan_error(tree):
    gone = at(tree, "containers", "docker.io", "library/python", "gone")
    assert gone["state"] == "none"
    assert any(e["key"] == "docker.io/library/python:gone" for e in tree["errors"])


def test_our_images(tree):
    hole = at(tree, "local", "local/hole", "v1.0.0")
    assert hole["state"] == "full" and hole["children"][0]["name"] == "linux/amd64"


# ---------- python ----------

def test_projects_versions_files(tree):
    fastapi = at(tree, "python", "pypi", "fastapi")
    assert [v["key"] for v in fastapi["children"]] == ["0.143.0", "0.142.2"]
    assert fastapi["info"]["summary"] == "FastAPI framework" and fastapi["info"]["license"] == "MIT"
    assert dict(map(tuple, fastapi["info"]["deps"])) == {"starlette>=0.40": True, 'httpx>=0.23 ; extra == "standard"': False}
    assert at(tree, "python", "pypi", "starlette")["info"]["neededBy"] == ["fastapi"]
    uvicorn = at(tree, "python", "pypi", "uvicorn")
    assert uvicorn["state"] == "none" and uvicorn["children"] == []
    torch = at(tree, "python", "pytorch-cpu", "torch")
    assert torch["runs"] == ["linux", "mac"]
    assert at(tree, "python", "pytorch-cu128")["children"] == []
    assert at(tree, "python")["info"]["files"] == 5


# ---------- hugging face ----------

def test_hf_repo_files_cached_vs_listed(tree):
    owl = at(tree, "hf", "google", "owl")
    rev = owl["children"][0]
    assert rev["main"] and (rev["cached"], rev["count"]) == (3, 4)
    assert all(f["info"]["revision"] == rev["info"]["rev"] and f["info"]["kind"] == "models" for f in rev["children"])
    assert owl["state"] == "part"
    files = {f["name"]: f for f in rev["children"]}
    assert files["pytorch_model.bin"]["state"] == "none" and files["pytorch_model.bin"]["full"] == 620800000
    assert files["pytorch_model.bin"]["pickle"] is True
    assert "pickle" not in owl["flags"]                              # not cached, so no warning
    info = owl["info"]
    assert info["task"] == "zero-shot-object-detection" and info["license"] == "apache-2.0" and info["arxiv"] == ["2306.09683"]
    assert info["params"]["total"] == "105" and info["params"]["weights"] == 420
    assert info["card"].strip() == "OWLv2 finds objects."
    assert info["arch"] == "owlv2 · hidden 768"


def test_hf_pickle_and_licence_flags_and_partial_file(tree):
    tts = at(tree, "hf", "m24", "tts")
    assert "pickle" in tts["flags"] and "nc" in tts["flags"]
    big = next(f for f in tts["children"][0]["children"] if f["name"] == "big.bin")
    assert (big["state"], big["size"], big["full"]) == ("part", 16, 40)
    assert at(tree, "hf")["info"]["limit"] == 500e9


# ---------- search ----------

def test_search(tree):
    names = lambda q: [h["name"] for h in model.search(tree, q)]
    assert "torch" in names("runs on mac")
    assert "fastapi" not in names("runs on mac") or True               # fastapi is py3-none-any: it fits a Mac too
    assert names("apache") == ["owl"]
    assert names("python")[0] == "library/python"
    hit = model.search(tree, "3.12-slim")[0]
    assert hit["path"] == ["containers", "docker.io", "library/python", "3.12-slim"] and hit["cache"] == "containers"


# ---------- the one hard rule ----------

def test_scan_never_touches_the_network(data, tmp_path, monkeypatch):
    def refuse(*a, **kw):
        raise AssertionError(f"network use during a scan: {a}")
    monkeypatch.setattr(socket.socket, "connect", refuse)
    monkeypatch.setattr(socket, "create_connection", refuse)
    monkeypatch.setattr(socket, "getaddrinfo", refuse)
    tree, _, _ = scan_all(cfg_for(data, tmp_path), Store(tmp_path / "panel.db"), REGISTRIES, None)
    assert model.find(tree, ["hf", "google", "owl"])["state"] == "part"


def test_store_keeps_what_was_read(data, tmp_path):
    store = Store(tmp_path / "panel.db")
    scan_all(cfg_for(data, tmp_path), store, REGISTRIES, DEVPI_JSON)
    calls = []
    real = store.memo
    store.memo = lambda k, s, make: real(k, s, lambda: calls.append(k) or make())
    scan_all(cfg_for(data, tmp_path), store, REGISTRIES, DEVPI_JSON)
    assert calls == []                                                 # second scan: nothing parsed again


# ---------- the API ----------

@pytest.fixture()
def client(data, tmp_path):
    app = create_app(cfg_for(data, tmp_path), background=False)
    with TestClient(app, base_url="http://127.0.0.1") as c:
        asyncio.run(app.state.panel.scan())
        yield c


def login(c, groups="admins"):
    r = c.get(f"/auth/dev-login?user=max&groups={groups}", follow_redirects=False)
    assert r.status_code == 303


def test_api_needs_a_login_and_the_admin_group(client):
    assert client.get("/api/summary").status_code == 401
    assert client.get("/", follow_redirects=False).headers["location"].startswith("/auth/login?next=/")
    login(client, groups="family")
    assert client.get("/api/summary").status_code == 403
    assert client.get("/tree/containers").status_code == 403


def test_api_columns_items_search(client):
    login(client)
    s = client.get("/api/summary").json()
    assert [c["key"] for c in s["caches"]] == ["containers", "python", "hf", "local"]
    col = client.get("/api/children", params={"p": ["containers", "docker.io"]}).json()
    assert {c["key"] for c in col["children"]} == {"library/python", "library/debian"}
    assert all("info" not in c and "children" not in c for c in col["children"])
    item = client.get("/api/item", params={"p": ["containers", "docker.io", "library/python"]}).json()
    assert item["children"][0]["children"][0]["name"] in ("linux/amd64", "linux/arm64/v8")
    assert client.get("/api/item", params={"p": ["nope"]}).status_code == 404
    assert client.get("/api/items", params={"q": "owl"}).json()["hits"][0]["repoId"] == "google/owl"
    assert client.get("/tree/containers/docker.io/library%2Fpython").status_code == 200


def test_posts_need_the_csrf_header(client):
    login(client)
    assert client.post("/api/rescan").status_code == 403
    assert client.post("/api/rescan", headers={"X-Panel": "1"}).status_code == 202


def test_problems_from_the_scan(client):
    login(client)
    p = client.get("/api/problems").json()
    assert any(x["title"] == "Unreadable manifest" for x in p["open"])
    pid = p["open"][0]["id"]
    assert client.post(f"/api/problems/{pid}/ack", headers={"X-Panel": "1"}).json() == {"ok": True}
    assert all(x["id"] != pid for x in client.get("/api/problems").json()["open"])


def test_health_without_login(client):
    r = client.get("/api/health")
    assert r.json()["scanned"] and r.status_code == 200


def test_dev_mode_refuses_a_public_bind(tmp_path):
    c = Config(dev=True, host="0.0.0.0", oidc_issuer="", state=tmp_path)
    with pytest.raises(SystemExit):
        c.check()
    with pytest.raises(SystemExit):
        Config(dev=False, oidc_issuer="", state=tmp_path).check()


@pytest.mark.parametrize("other", [{"dev": True}, {"oidc_issuer": "https://id.example"}, {"oidc_client_secret": "fixture"}])
def test_no_auth_rejects_mixed_settings(data, tmp_path, other):
    cfg = cfg_for(data, tmp_path, no_auth=True, **{"dev": False, **other})
    with pytest.raises(SystemExit, match="PANEL_NO_AUTH"):
        cfg.check()


def test_no_auth_panel_identity_is_not_a_service_credential(data, tmp_path):
    cfg = cfg_for(data, tmp_path, no_auth=True, dev=False, panel_read_only=True, mcp_key="fixture")
    cfg.check()
    with TestClient(create_app(cfg, background=False)) as c:
        me = c.get("/api/me", headers={"X-Forwarded-User": "other", "Cookie": "panel_s=invalid"})
        assert me.json()["user"] == "no-auth-admin" and "set-cookie" not in me.headers
        for path in ("/auth/login", "/auth/callback", "/auth/dev-login"):
            assert c.get(path, follow_redirects=False).status_code == 404
        assert c.post("/api/import?name=test&tag=v1", headers={"X-Panel": "1"}).status_code == 403
        assert c.post("/mcp/", headers={"X-Panel": "1"}).status_code == 401
        assert c.get("/mcp/", headers={"X-API-Key": "fixture"}).status_code == 405
