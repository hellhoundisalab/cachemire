"""The MCP server (/mcp/): the key, the protocol, and tools through the panel's own code."""
import json
import tomllib
from importlib.metadata import version
from pathlib import Path

import pytest

from .test_manage import (
    cfg_for,  # noqa: F401
    data,
)
from .test_manage import client as _client  # noqa: F401 (fixtures)


@pytest.fixture()
def mcp(client, monkeypatch):
    client.app_.state.panel.cfg.mcp_key = "k" * 40
    n = {"id": 0}

    def call(method, params=None, key="k" * 40):
        n["id"] += 1
        r = client.post("/mcp/", json={"jsonrpc": "2.0", "id": n["id"], "method": method, "params": params or {}}, headers={"X-API-Key": key})
        return r

    def tool(name, **args):
        r = call("tools/call", {"name": name, "arguments": args}).json()["result"]
        return r["isError"], (json.loads(r["content"][0]["text"]) if not r["isError"] else r["content"][0]["text"])
    call.tool = tool
    return call


@pytest.fixture()
def client(_client):
    return _client


def test_the_key_and_the_protocol(mcp, client):
    assert mcp("tools/list", key="wrong").status_code == 401
    assert client.post("/mcp/", json={}, headers={"X-API-Key": "k" * 40, "Origin": "https://evil.example"}).status_code in (401, 403)
    init = mcp("initialize", {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "t", "version": "1"}}).json()["result"]
    project = Path(__file__).resolve().parents[1] / "pyproject.toml"
    expected = (tomllib.loads(project.read_text(encoding="utf-8"))["project"]["version"]
                if project.is_file() else version("cachemire-panel"))
    assert init["serverInfo"]["version"] == expected
    assert init["protocolVersion"] == "2025-06-18" and "tools" in init["capabilities"] and "tree path" in init["instructions"]
    note = client.post("/mcp/", json={"jsonrpc": "2.0", "method": "notifications/initialized"}, headers={"X-API-Key": "k" * 40})
    assert note.status_code == 202
    tools = {t["name"]: t for t in mcp("tools/list").json()["result"]["tools"]}
    assert tools["search"]["annotations"]["readOnlyHint"] and tools["delete"]["annotations"]["destructiveHint"]
    assert not any("account" in t for t in tools)                      # logins stay out
    assert client.get("/mcp/", headers={"X-API-Key": "k" * 40}).status_code == 405
    assert mcp("nope").json()["error"]["code"] == -32602


def test_tools_read_start_and_delete(mcp):
    err, hits = mcp.tool("search", query="python")
    assert not err and any(h["path"] == ["containers", "docker.io", "library/python"] for h in hits)
    err, item = mcp.tool("get_item", path=["containers", "docker.io", "library/python", "3.12-slim"])
    assert not err and item["type"] == "tag" and "usage" in item and "security" in item
    err, msg = mcp.tool("get_item", path=["containers", "nowhere"])
    assert err and "not in the last scan" in msg
    err, job = mcp.tool("add", kind="hf", repo="google/owl", include=["*.json"], index_only=True)
    assert not err and job["state"] == "queued" and job["title"].startswith("Index ")
    assert mcp.tool("cancel_job", id=job["id"]) == (False, {"cancelled": True})
    err, pv = mcp.tool("delete", path=["containers", "docker.io", "library/debian"])
    assert not err and pv["preview"] and pv["confirm"] == "library/debian"
    err, msg = mcp.tool("delete", path=["containers", "docker.io", "library/debian"], confirm="debian")
    assert err and "library/debian" in msg
    err, mark = mcp.tool("set_mark", path=["containers", "docker.io", "library/debian"], pinned=True)
    assert not err and mark["pinned"]
    err, msg = mcp.tool("delete", path=["containers", "docker.io", "library/debian"], confirm="library/debian")
    assert err and "pinned" in msg
    err, msg = mcp.tool("search")
    assert err and "arguments" in msg
    err, s = mcp.tool("summary")
    assert not err and {c["key"] for c in s["caches"]} == {"containers", "python", "hf", "local"}
