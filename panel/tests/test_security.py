"""Known vulnerabilities: OSV for Python versions, Trivy (cache-trivy) for images."""
import asyncio

import httpx
from app.catalog import security
from app.catalog.security import Security
from app.operations import jobs as jobsmod

from .test_manage import client, data  # noqa: F401 (fixtures)


def fake_client(handler):
    return lambda **kw: httpx.AsyncClient(transport=httpx.MockTransport(handler), **{k: v for k, v in kw.items() if k != "trust_env"})


def test_osv_and_trivy_end_up_on_the_tree(client, monkeypatch):
    panel = client.app_.state.panel

    def osv(req):
        if req.url.path.endswith("/querybatch"):
            qs = __import__("json").loads(req.content)["queries"]
            return httpx.Response(200, json={"results": [{"vulns": [{"id": "GHSA-1"}]} if q["package"]["name"] == "torch" else {} for q in qs]})
        if req.url.path.endswith("/vulns/GHSA-1"):
            return httpx.Response(200, json={"id": "GHSA-1", "summary": "bad", "database_specific": {"severity": "HIGH"},
                                             "affected": [{"package": {"name": "torch"}, "ranges": [{"events": [{"introduced": "0"}, {"fixed": "2.9.1"}]}]}]})
        return httpx.Response(404)

    monkeypatch.setattr(security, "_client", fake_client(osv))
    job = jobsmod.Job(1, "osv", {}, "t", "", None, 0)
    asyncio.run(panel.security.osv(job, panel.tree))
    panel.security.annotate(panel.tree)
    v = client.get("/api/item", params={"p": ["python", "pytorch-cpu", "torch", "2.8.0"]}).json()
    assert v["security"]["osv"]["vulns"][0] == {"id": "GHSA-1", "summary": "bad", "severity": "HIGH", "fixed": "2.9.1", "aliases": []}
    assert v["sec"] == {"HIGH": 1}
    assert client.get("/api/item", params={"p": ["python", "pypi", "fastapi", "0.143.0"]}).json()["security"]["osv"]["vulns"] == []

    asked = []

    def trivy(req):
        asked.append(req.url.params["ref"])
        return httpx.Response(200, json={"Results": [{"Target": "x", "Vulnerabilities": [
            {"VulnerabilityID": "CVE-1", "PkgName": "zlib", "InstalledVersion": "1", "FixedVersion": "2", "Severity": "CRITICAL", "Title": "t"}]}]})

    monkeypatch.setattr(security, "_client", fake_client(trivy))
    job = jobsmod.Job(2, "scan-image", {}, "t", "", None, 0)
    path = ["containers", "docker.io", "library/python", "3.12-slim"]
    asyncio.run(panel.security.scan(job, panel.tree, path))
    assert asked and asked[0].startswith("reg-hub:5000/library/python@sha256:")              # by digest, from the cache itself
    panel.security.annotate(panel.tree)
    t = client.get("/api/item", params={"p": path}).json()
    assert t["sec"] == {"CRITICAL": 1} and t["security"]["trivy"]["scans"][0]["vulns"][0]["pkg"] == "zlib"
    # only fully cached platforms; a tag's scan job is refused for a repo
    assert client.post("/api/jobs", json={"kind": "scan-image", "path": path[:3]}).status_code == 400
