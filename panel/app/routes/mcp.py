"""The panel as an MCP server, for AI clients (Claude Code and the like).

  POST https://cachemire.example.invalid/mcp/   JSON-RPC 2.0, MCP over streamable HTTP, stateless: every
                                        answer is plain JSON (no SSE stream, no session id)
  X-API-Key: <PANEL_MCP_KEY>            (or Authorization: Bearer <key>); no key set: no MCP

Everything the page can do, through the same code: read (search, items, usage, cleanup, security,
upstreams, proxies, jobs), start jobs (add, download, index only, rescan, OSV, image scans,
details), change things (pins, notes, upstreams, proxies, groups, rules, routes, machine names)
and delete (a preview first; the delete wants the name typed, as on the page). Account logins
stay out: neither readable nor settable here. Tools carry MCP's readOnly / destructive hints.
"""
import hmac
import json
import tomllib
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path

from ..catalog import model
from ..catalog.cleanup import findings
from ..operations.actions import Refused

VERSION = "2025-06-18"
SUPPORTED = ("2025-06-18", "2025-03-26", "2024-11-05")
INSTRUCTIONS = """Cachemire internal caches: container images ({cfg.public_registry_host}/<upstream>/..., Docker Hub
also unprefixed), Python packages (devpi, {cfg.public_pypi_url}/root/<index>/+simple/), Hugging Face (Olah,
{cfg.public_hf_url}), local images (local/). Items are addressed by their tree path, a list of keys:
["containers", "docker.io", "library/python", "3.12-slim"], ["python", "pypi", "fastapi", "0.115.0"],
["hf", "google", "owlv2-base-patch16-ensemble"], ["local", "local/hole", "v1.0.0"]. Use search to find paths.
Viewing never touches the internet; jobs (add, download, scans, details) do. Deleting: call delete without
confirm for a preview, then again with the name it asks for."""

S_PATH = {"type": "array", "items": {"type": "string"}, "description": "tree path, e.g. [\"containers\", \"docker.io\", \"library/python\", \"3.12-slim\"]"}


def tool(name, desc, props=None, required=(), read=False, destructive=False):
    return {"name": name, "description": desc,
            "inputSchema": {"type": "object", "properties": props or {}, "required": list(required), "additionalProperties": False},
            "annotations": {"readOnlyHint": read, "destructiveHint": destructive, "idempotentHint": read, "openWorldHint": not read}}


TOOLS = [
    # ---------- reading ----------
    tool("summary", "The caches at a glance: sizes, items, health, disk, last scan, open problems, counted use.", read=True),
    tool("search", "Search all caches by name, tag, description, licence, task; 'runs on mac|pc|linux' narrows by machine.",
         {"query": {"type": "string"}}, ["query"], read=True),
    tool("get_item", "One item with its details, children (two levels), usage, pin and note, security findings, online details and how it was added.",
         {"path": S_PATH}, ["path"], read=True),
    tool("list_children", "The children of a tree node (one column of the page): name, size, state, runs on, flags.",
         {"path": S_PATH}, ["path"], read=True),
    tool("cleanup", "What could go: not used, cached twice, older tags, no machine runs it, pickles next to safetensors, old revisions, half-finished.", read=True),
    tool("problems", "Open problems and warnings (services down, failed jobs, disk, scan errors).", read=True),
    tool("jobs", "Running, queued and recent jobs (prefetch, delete, scans, ...).", read=True),
    tool("get_job", "One job with its log and parameters.", {"id": {"type": "integer"}}, ["id"], read=True),
    tool("upstreams", "The built-in upstreams and our own (custom Python indexes and registries), their state and route.", read=True),
    tool("proxies", "The egress: proxies (no secrets), groups, rules, live state, failovers.", read=True),
    # ---------- jobs ----------
    tool("add", "Add a new image, Python requirements or Hugging Face repo to its cache, downloaded or index_only (card in the tree, Download later). "
         "container: ref (e.g. nginx:1.29, ghcr.io/o/x:tag, nexus.work/team/app:1), platforms. python: requirements (lines), index (pypi, pytorch-cu128, ...), "
         "python (3.12), platform (linux|windows|mac). hf: repo (org/name), revision, include/exclude patterns, dataset.",
         {"kind": {"type": "string", "enum": ["container", "python", "hf"]}, "ref": {"type": "string"}, "platforms": {"type": "array", "items": {"type": "string"}},
          "requirements": {"type": "string"}, "index": {"type": "string"}, "python": {"type": "string"}, "platform": {"type": "string"},
          "repo": {"type": "string"}, "revision": {"type": "string"}, "include": {"type": "array", "items": {"type": "string"}},
          "exclude": {"type": "array", "items": {"type": "string"}}, "dataset": {"type": "boolean"}, "index_only": {"type": "boolean"}}, ["kind"]),
    tool("download", "Download (the rest of) an item already in the tree, with what it was added with; all: every file of a Hugging Face repo.",
         {"path": S_PATH, "all": {"type": "boolean"}}, ["path"]),
    tool("rescan", "Scan all caches now (reads local disk only)."),
    tool("check_python_vulnerabilities", "Check every cached Python version against OSV (a job)."),
    tool("scan_image", "Scan an image tag or platform with Trivy (a job; reads it from the cache by digest).", {"path": S_PATH}, ["path"]),
    tool("refresh_details", "Fetch the online details of a repository, project or model now (a job).", {"path": S_PATH}, ["path"]),
    tool("cancel_job", "Cancel a queued or running job.", {"id": {"type": "integer"}}, ["id"]),
    tool("retry_job", "Run a failed, stalled or cancelled job again.", {"id": {"type": "integer"}}, ["id"]),
    # ---------- changes ----------
    tool("set_mark", "Pin (keep: no deletes, out of Olah's LRU) or unpin an item, and/or set its note (empty: none).",
         {"path": S_PATH, "pinned": {"type": "boolean"}, "note": {"type": "string"}}, ["path"]),
    tool("name_machine", "Name a client address in the usage lists (empty: its DNS name).", {"ip": {"type": "string"}, "name": {"type": "string"}}, ["ip"]),
    tool("add_upstream", "Add our own upstream: a Python index (devpi mirror root/<name>) or a container registry (name with a dot, e.g. nexus.work). "
         "A login is checked online and stored sealed; prefer read-only tokens.",
         {"name": {"type": "string"}, "kind": {"type": "string", "enum": ["python", "registry"]}, "url": {"type": "string"},
          "user": {"type": "string"}, "token": {"type": "string"}, "notes": {"type": "string"}}, ["name", "kind", "url"]),
    tool("update_upstream", "Change one of our upstreams: url, login (token empty: keep it), notes, enabled.",
         {"name": {"type": "string"}, "url": {"type": "string"}, "user": {"type": "string"}, "token": {"type": "string"},
          "clear_login": {"type": "boolean"}, "notes": {"type": "string"}, "enabled": {"type": "boolean"}}, ["name"]),
    tool("check_upstream", "Check one of our upstreams online now.", {"name": {"type": "string"}}, ["name"]),
    tool("set_route", "Which proxy or group an upstream's downloads take (its own egress rule, first); target empty: as the rules say.",
         {"upstream": {"type": "string", "description": "egress name: Docker Hub, GHCR, Quay, MCR, Forgejo, PyPI, PyTorch, Hugging Face, or ours"},
          "target": {"type": "string"}}, ["upstream"]),
    tool("add_proxy", "Add egress proxies: a link (vless://, trojan://, ss://, vmess://, hysteria2://, socks5://, http://) or a subscription URL; "
         "or type openvpn with ovpn (config text, certificates inline) and user/password if it asks.",
         {"link": {"type": "string"}, "name": {"type": "string"}, "type": {"type": "string"}, "ovpn": {"type": "string"},
          "user": {"type": "string"}, "password": {"type": "string"}, "notes": {"type": "string"}}),
    tool("update_proxy", "Turn a proxy on or off, or change its notes.", {"name": {"type": "string"}, "enabled": {"type": "boolean"}, "notes": {"type": "string"}}, ["name"]),
    tool("check_proxy", "Latency through a proxy now, and the groups holding it.", {"name": {"type": "string"}}, ["name"]),
    tool("save_group", "Create or change a group: mode fallback|url-test|select, ordered members (proxies, groups, direct), health URL.",
         {"name": {"type": "string"}, "mode": {"type": "string"}, "members": {"type": "array", "items": {"type": "string"}}, "url": {"type": "string"}},
         ["name", "mode", "members"]),
    tool("set_rules", "Replace the egress rules: [{kind: upstream|host|default, match, target}], first match wins, default last.",
         {"rules": {"type": "array", "items": {"type": "object"}}}, ["rules"]),
    # ---------- deletes ----------
    tool("delete", "Delete an item from its cache. Without confirm: a preview (what it frees, what to type). With confirm = that name: the delete job.",
         {"path": S_PATH, "confirm": {"type": "string"}, "native_exports": {"type": "array", "items": {"type": "array", "items": {"type": "string"}}}}, ["path"], destructive=True),
    tool("remove_upstream", "Remove one of our upstreams. A Python index goes with its files; a registry's images stay unless purge.",
         {"name": {"type": "string"}, "purge": {"type": "boolean"}}, ["name"], destructive=True),
    tool("delete_proxy", "Delete a proxy (refused while a group or rule uses it).", {"name": {"type": "string"}}, ["name"], destructive=True),
    tool("delete_group", "Delete a group (refused while used).", {"name": {"type": "string"}}, ["name"], destructive=True),
]
BY_NAME = {t["name"]: t for t in TOOLS}


def _panel_version():
    try:
        return version("cachemire-panel")
    except PackageNotFoundError:  # Running directly from a source checkout.
        with (Path(__file__).resolve().parents[2] / "pyproject.toml").open("rb") as project:
            return tomllib.load(project)["project"]["version"]


class McpError(Exception):
    pass


class Mcp:
    def __init__(self, panel, views):
        self.p, self.views = panel, views

    # ---------- the protocol ----------

    def authorized(self, headers) -> bool:
        key = self.p.cfg.mcp_key
        got = headers.get("x-api-key") or ""
        auth = headers.get("authorization") or ""
        if not got and auth.lower().startswith("bearer "):
            got = auth[7:]
        return bool(key) and hmac.compare_digest(got.encode(), key.encode())

    async def handle(self, msg):
        """One JSON-RPC message (or a batch): the answer, or None for a notification."""
        if isinstance(msg, list):
            out = [a for a in [await self.handle(m) for m in msg] if a is not None]
            return out or None
        if not isinstance(msg, dict) or msg.get("jsonrpc") != "2.0" or "method" not in msg:
            return {"jsonrpc": "2.0", "id": None, "error": {"code": -32600, "message": "not a JSON-RPC request"}}
        mid, method, params = msg.get("id"), msg["method"], msg.get("params") or {}
        if mid is None:
            return None                                      # notifications (initialized, cancelled): nothing to say
        try:
            result = await self.method(method, params)
        except McpError as e:
            return {"jsonrpc": "2.0", "id": mid, "error": {"code": -32602, "message": str(e)}}
        return {"jsonrpc": "2.0", "id": mid, "result": result}

    async def method(self, method, params):
        if method == "initialize":
            v = params.get("protocolVersion")
            return {"protocolVersion": v if v in SUPPORTED else VERSION, "capabilities": {"tools": {"listChanged": False}},
                    "serverInfo": {"name": "cachemire", "title": "Cachemire", "version": _panel_version()}, "instructions": INSTRUCTIONS}
        if method == "ping":
            return {}
        if method == "tools/list":
            return {"tools": TOOLS}
        if method == "tools/call":
            name, args = params.get("name"), params.get("arguments") or {}
            if name not in BY_NAME:
                raise McpError(f"no tool {name!r}")
            try:
                out = await getattr(self, "t_" + name)(**args)
                return {"content": [{"type": "text", "text": json.dumps(out, ensure_ascii=False, default=str)}], "isError": False}
            except TypeError as e:
                return _err(f"arguments: {e}")
            except (Refused, ValueError, LookupError) as e:
                return _err(str(e))
        raise McpError(f"no method {method!r}")

    # ---------- helpers ----------

    def tree(self):
        if not self.p.tree:
            raise ValueError("the first scan is still running")
        return self.p.tree

    def node(self, path):
        n = model.find(self.tree(), [str(x) for x in path])
        if n is None:
            raise LookupError(f"not in the last scan: {path} (search for it)")
        return n

    def job(self, j):
        v = j.view() if hasattr(j, "view") else j
        return {k: v.get(k) for k in ("id", "kind", "state", "title", "path", "error", "note")}

    def submit(self, body):
        return self.job(self.p.actions.submit(body))

    # ---------- reading ----------

    async def t_summary(self):
        caches = []
        for c in self.tree()["children"]:
            h = self.p.health.get(c["key"]) or {}
            caches.append({"key": c["key"], "name": c["name"], "size": c["size"], "items": c["info"].get("items"), "healthy": h.get("ok", True),
                           "last": c["info"].get("last")})
        return {"caches": caches, "disk": self.p.disk(), "scanned": self.p.scanned, "problems": len(self.p.problems.listing()["open"]),
                "useCountedSince": self.p.usage.since()}

    async def t_search(self, query):
        return [{k: h.get(k) for k in ("path", "name", "type", "size", "state", "runs", "desc", "cache", "used", "pinned", "newer", "sec")}
                for h in model.search(self.tree(), query, limit=40)]

    async def t_get_item(self, path):
        n = self.node(path)
        out = model.subtree(n, 0 if n["type"] in ("root", "cache") else 2)
        p = [str(x) for x in path]
        if len(p) >= 2:
            out["usage"] = self.p.usage.of(p)
            out["mark"] = self.p.marks.get(p)
            out["security"] = self.p.security.of(n, p)
            out["want"] = self.p.actions.wanted(p)
        if len(p) >= 3 and p[0] in ("containers", "python", "hf"):
            out["details"] = self.p.details.of(p)
        if n["type"] == "hfrepo" and out.get("info", {}).get("card"):
            out["info"]["card"] = out["info"]["card"][:3000]
        return out

    async def t_list_children(self, path):
        n = self.node(path)
        return [{k: v for k, v in model.summary(c).items() if k in ("key", "name", "type", "size", "state", "runs", "flags", "fetched", "used", "uses",
                                                                    "pinned", "note", "newer", "sec", "desc", "leaf", "n")} for c in n["children"] or []]

    async def t_cleanup(self):
        pinned = {tuple(k.split("\t")) for k, m in self.p.marks.all().items() if m["pinned"]}
        return findings(self.tree(), self.p.usage.since(), pinned)

    async def t_problems(self):
        return self.p.problems.listing()

    async def t_jobs(self):
        return {"active": [self.job(j) for j in self.p.jobs.active()], "recent": [self.job(j) for j in self.p.jobs.history(30)]}

    async def t_get_job(self, id):
        j = self.p.jobs.get(int(id))
        if not j:
            raise LookupError(f"no job {id}")
        return {k: j.get(k) for k in ("id", "kind", "state", "title", "path", "error", "note", "done", "total", "params", "log", "created", "ended")}

    async def t_upstreams(self):
        return self.views["upstreams"]()

    async def t_proxies(self):
        return self.p.egress.view()

    # ---------- jobs ----------

    async def t_add(self, kind, index_only=False, **a):
        only = {"only": "index"} if index_only else {}
        if kind == "container":
            return self.submit({"kind": "prefetch-container", "ref": a.get("ref", ""), "platforms": a.get("platforms") or ["linux/amd64"], **only})
        if kind == "python":
            return self.submit({"kind": "prefetch-python", "requirements": a.get("requirements", ""), "index": a.get("index") or "pypi",
                                "python": a.get("python") or "3.12", "platform": a.get("platform") or "linux", **only})
        if kind == "hf":
            return self.submit({"kind": "prefetch-hf", "repo": a.get("repo", ""), "revision": a.get("revision") or "main", "include": a.get("include") or [],
                                "exclude": a.get("exclude") or [], "type": "datasets" if a.get("dataset") else "models", **only})
        raise ValueError("kind: container, python or hf")

    async def t_download(self, path, all=False):
        return self.submit({"kind": "download", "path": [str(x) for x in path], "all": bool(all)})

    async def t_rescan(self):
        return self.submit({"kind": "rescan"})

    async def t_check_python_vulnerabilities(self):
        return self.submit({"kind": "osv"})

    async def t_scan_image(self, path):
        return self.submit({"kind": "scan-image", "path": [str(x) for x in path]})

    async def t_refresh_details(self, path):
        return self.submit({"kind": "details", "path": [str(x) for x in path]})

    async def t_cancel_job(self, id):
        return {"cancelled": self.p.jobs.cancel(int(id))}

    async def t_retry_job(self, id):
        j = self.p.jobs.retry(int(id))
        if not j:
            raise ValueError("nothing to retry")
        return self.job(j)

    # ---------- changes ----------

    async def t_set_mark(self, path, pinned=None, note=None):
        p = [str(x) for x in path]
        self.node(p)
        out = self.p.marks.set(p, pinned, note)
        self.p.marks.annotate(self.p.tree)
        self.p.emit("scan", {"scanning": False, "scanned": self.p.scanned})
        return out

    async def t_name_machine(self, ip, name=""):
        self.p.usage.set_name(ip, name)
        return {"ip": ip, "name": name}

    async def t_add_upstream(self, name, kind, url, user="", token="", notes=""):
        res = await self.p.upstreams.save(name, {"kind": kind, "url": url, "user": user, "token": token, "notes": notes}, new=True)
        return {"check": res, "upstreams": self.views["upstreams"]()["upstreams"]}

    async def t_update_upstream(self, name, enabled=None, clear_login=False, **a):
        r = self.p.upstreams.get(name)
        if not r:
            raise LookupError(f"no upstream {name}")
        res = None
        if any(k in a for k in ("url", "user", "token", "notes")) or clear_login:
            body = {"url": a.get("url") or r["url"], "user": a.get("user", r["user"]), "token": a.get("token", ""), "clearLogin": clear_login}
            if "notes" in a:
                body["notes"] = a["notes"]
            res = await self.p.upstreams.save(name, body, new=False)
        if enabled is not None:
            self.p.upstreams.enable(name, bool(enabled))
        return {"check": res, "upstream": next(u for u in self.p.upstreams.view() if u["name"] == name)}

    async def t_check_upstream(self, name):
        return await self.p.upstreams.recheck(name)

    async def t_set_route(self, upstream, target=""):
        await self.p.egress.set_route(upstream, target)
        return {"rules": self.p.egress.rules()}

    async def t_add_proxy(self, link="", name="", type="", ovpn="", user="", password="", notes=""):
        if type == "openvpn":
            body = {"type": "openvpn", "name": name, "notes": notes, "options": {"username": user},
                    "secret": {"ovpn": ovpn, **({"password": password} if password else {})}}
        elif link:
            body = {"link": link, "name": name, "notes": notes}
        else:
            raise ValueError("a link (or a subscription URL), or type openvpn with ovpn")
        added = await self.p.egress.install_proxy(body)
        return {"added": added}

    async def t_update_proxy(self, name, enabled=None, notes=None):
        body = {k: v for k, v in (("enabled", enabled), ("notes", notes)) if v is not None}
        await self.p.egress.update_proxy(name, body)
        return {"ok": True}

    async def t_check_proxy(self, name):
        if not self.p.egress.enabled:
            raise ValueError("no egress here")
        return await self.p.egress.check(name)

    async def t_save_group(self, name, mode, members, url=""):
        new = name not in {g["name"] for g in self.p.egress.groups()}
        await self.p.egress.save_group(name, {"mode": mode, "members": members, "url": url}, new)
        return {"groups": self.p.egress.groups()}

    async def t_set_rules(self, rules):
        await self.p.egress.save_rules(rules)
        return {"rules": self.p.egress.rules()}

    # ---------- deletes ----------

    async def t_delete(self, path, confirm="", native_exports=None):
        p = [str(x) for x in path]
        if not confirm:
            pv = self.p.actions.preview(p)
            return {"preview": True, **pv, "next": f"repeat with native_exports from preview and confirm = {pv['confirm']!r}"}
        return self.submit({"kind": "delete", "path": p, "confirm": confirm, "native_exports": native_exports or []})

    async def t_remove_upstream(self, name, purge=False):
        out = await self.p.upstreams.remove(name)
        if purge and out["kind"] == "registry":
            out["job"] = self.p.jobs.submit("purge-upstream", {"name": name}, f"Delete what {name} cached", "containers", ["containers", name]).id
        return out

    async def t_delete_proxy(self, name):
        await self.p.egress.delete_proxy(name)
        return {"deleted": name}

    async def t_delete_group(self, name):
        await self.p.egress.delete_group(name)
        return {"deleted": name}


def _err(text):
    return {"content": [{"type": "text", "text": text}], "isError": True}
