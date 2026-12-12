"""Details from online (mocked): Docker Hub, tag lists through the cache, PyPI, the Hub."""
import asyncio

import httpx
from app.catalog import details
from app.catalog.details import newer_tags
from app.operations import jobs as jobsmod

from .test_manage import client, data  # noqa: F401 (fixtures)


def test_newer_tags_keep_their_kind():
    up = ["3.12-slim", "3.13-slim", "3.13", "3.14-slim-trixie", "3.14-alpine", "3.9-slim", "latest", "3.13.1-slim"]
    assert newer_tags(["3.12-slim", "3.12", "latest", "3.14-slim-trixie"], up) == {"3.12-slim": "3.13-slim", "3.12": "3.13"}
    assert newer_tags(["v1.2.0"], ["v1.10.0", "1.11.0", "v1.9.9"]) == {"v1.2.0": "v1.10.0"}


def test_details_land_on_the_tree(client, monkeypatch):
    panel = client.app_.state.panel

    def web(req):
        h, p = req.url.host, req.url.path
        if h == "hub.docker.com" and p == "/v2/namespaces/library/repositories/python":
            return httpx.Response(200, json={"description": "Python is a language", "star_count": 10, "pull_count": 5_000_000, "last_updated": "2026-10-01T00:00:00Z"})
        if h == "reg-hub" and p == "/v2/library/python/tags/list":
            return httpx.Response(200, json={"tags": ["3.12-slim", "3.13-slim", "3.12-slim-trixie", "3.13-slim-trixie"]})
        if h == "pypi.org" and p == "/pypi/fastapi/json":
            return httpx.Response(200, json={"info": {"summary": "FastAPI", "version": "0.150.0"}, "releases": {"0.150.0": [{"upload_time": "2026-10-20T00:00:00"}]}})
        if h == "huggingface.co" and p == "/api/models/google/owl":
            return httpx.Response(200, json={"likes": 3, "downloads": 100, "sha": "f" * 40, "lastModified": "2026-10-02T00:00:00Z"})
        if h == "pypi.org":
            return httpx.Response(429)
        return httpx.Response(404)

    monkeypatch.setattr(details, "_client", lambda **kw: httpx.AsyncClient(transport=httpx.MockTransport(web), **{k: v for k, v in kw.items() if k != "trust_env"}))
    real_sleep = asyncio.sleep
    monkeypatch.setattr(details.asyncio, "sleep", lambda s: real_sleep(0))
    paths = [["containers", "docker.io", "library/python"], ["python", "pypi", "fastapi"], ["hf", "google", "owl"], ["python", "pypi", "starlette"]]
    job = jobsmod.Job(1, "details", {}, "t", "", None, 0)
    asyncio.run(panel.details.run(job, panel.tree, paths))
    assert job.note == "stopped on 429"                                    # starlette: slow down, the rest next time
    panel.details.annotate(panel.tree)
    repo = client.get("/api/item", params={"p": paths[0]}).json()
    assert repo["newer"] == "3.13-slim-trixie" and repo["details"]["data"]["stars"] == 10
    tag = client.get("/api/item", params={"p": paths[0] + ["3.12-slim"]}).json()
    assert tag["newer"] == "3.13-slim"
    assert client.get("/api/item", params={"p": paths[1]}).json()["newer"] == "0.150.0"
    assert client.get("/api/item", params={"p": paths[2]}).json()["newer"] == "a newer revision"
    assert panel.details.todo(panel.tree, stale=False) and ["python", "pypi", "starlette"] in panel.details.todo(panel.tree, stale=False)
