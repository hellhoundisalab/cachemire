"""Details from online, fetched in the background (never when a page is viewed).

  images        Docker Hub's API (description, stars, pulls) for docker.io; every registry's tag
                list through the cache's own proxy (reg-*, the pull-through): newer tags of the
                same kind as the cached ones (3.12-slim -> 3.13-slim)
  Python        PyPI's JSON: summary, the latest version and its date
  Hugging Face  the Hub's API (with the account's token): likes, downloads, last change, and
                whether main moved on from the cached revision

One job walks the repositories, projects and models that have none (hourly) or old ones
(weekly), gently, and stops on a 429. Kept with when they were fetched; the cards say how old.
"""
import asyncio
import json
import re
import time

import httpx

from ..catalog.model import find, version_key
from ..config import REGISTRIES

SEP = "\t"
WEEK = 7 * 86400 * 1000
VERSIONISH = re.compile(r"^(v?)(\d+(?:\.\d+)*)(.*)$")


def _client(**kw) -> httpx.AsyncClient:
    return httpx.AsyncClient(**kw)


def newer_tags(cached: list, upstream: list) -> dict:
    """cached tag -> the highest upstream tag of the same shape (prefix, parts, suffix), if higher."""
    out = {}
    for t in cached:
        m = VERSIONISH.match(t)
        if not m:
            continue
        pre, num, suf = m.groups()
        parts = num.count(".")
        best, best_key = None, tuple(int(x) for x in num.split("."))
        for u in upstream:
            mu = VERSIONISH.match(u)
            if not mu or mu.group(1) != pre or mu.group(3) != suf or mu.group(2).count(".") != parts:
                continue
            key = tuple(int(x) for x in mu.group(2).split("."))
            if key > best_key:
                best, best_key = u, key
        if best:
            out[t] = best
    return out


def entities(tree: dict) -> list:
    """(path, node) of every repository, project and model the details are about."""
    out = []
    for cache in tree["children"] or []:
        for a in cache["children"] or []:
            for b in a["children"] or []:
                if b["type"] in ("repo", "project", "hfrepo"):
                    out.append(([cache["key"], a["key"], b["key"]], b))
    return out


class Details:
    def __init__(self, cfg, store, hf_token=lambda: ""):
        self.cfg, self.store, self.hf_token = cfg, store, hf_token
        self.custom = {}            # custom registry name -> the pull-through
        with store.lock:
            store.db.execute("CREATE TABLE IF NOT EXISTS details (key TEXT PRIMARY KEY, data TEXT, fetched INTEGER, error TEXT)")
            store.db.commit()

    def all(self) -> dict:
        with self.store.lock:
            rows = self.store.db.execute("SELECT key, data, fetched, error FROM details").fetchall()
        return {k: {"data": json.loads(d or "{}"), "fetched": f, "error": e or ""} for k, d, f, e in rows}

    def todo(self, tree: dict, stale: bool) -> list:
        have = self.all()
        now = int(time.time() * 1000)
        return [p for p, _ in entities(tree) if SEP.join(p) not in have or (stale and have[SEP.join(p)]["fetched"] < now - WEEK)]

    async def run(self, job, tree: dict, paths: list) -> None:
        job.unit = "items"
        it = job.item(f"{len(paths)} items", len(paths))
        async with _client(timeout=30, trust_env=True, follow_redirects=True) as out, \
                _client(timeout=60, trust_env=False) as inside:
            for path in paths:
                node = find(tree, path)
                if not node:
                    it.add(1)
                    continue
                try:
                    data = await self.fetch(out, inside, path, node)
                    err = ""
                except _SlowDown:
                    job.log("asked to slow down (429): the rest next time")
                    job.note = "stopped on 429"
                    return
                except (httpx.HTTPError, ValueError, KeyError) as e:
                    data, err = {}, f"{type(e).__name__}: {e}"[:300]
                with self.store.lock:
                    self.store.db.execute("INSERT OR REPLACE INTO details (key, data, fetched, error) VALUES (?, ?, ?, ?)",
                                          (SEP.join(path), json.dumps(data), int(time.time() * 1000), err))
                    self.store.db.commit()
                it.add(1)
                await asyncio.sleep(0.4)                     # gentle with the public APIs

    async def fetch(self, out, inside, path: list, node: dict) -> dict:
        cache = path[0]
        if cache == "containers":
            up, repo = path[1], path[2]
            data = {}
            if up == "docker.io":
                ns, _, name = repo.partition("/")
                r = _ok(await out.get(f"https://hub.docker.com/v2/namespaces/{ns}/repositories/{name}"))
                if r is not None:
                    j = r.json()
                    data.update(desc=(j.get("description") or "")[:300], stars=j.get("star_count"), pulls=j.get("pull_count"),
                                updated=(j.get("last_updated") or "")[:10], page=f"https://hub.docker.com/{'_' if ns == 'library' else 'r/' + ns}/{name}")
            base = REGISTRIES[up][0] if up in REGISTRIES else self.custom.get(up)
            wire = repo if up in REGISTRIES else f"{up}/{repo}"
            if base:
                tags, url = [], f"{base}/v2/{wire}/tags/list?n=1000"
                for _ in range(3):
                    r = await inside.get(url)
                    if r.status_code != 200:
                        break
                    tags += r.json().get("tags") or []
                    nxt = re.search(r'<([^>]+)>;\s*rel="next"', r.headers.get("Link", ""))
                    if not nxt:
                        break
                    url = base + nxt.group(1) if nxt.group(1).startswith("/") else nxt.group(1)
                cached = [c["key"] for c in node["children"] or []]
                data["newer"] = newer_tags(cached, tags)
                data["tags"] = len(tags)
            return data
        if cache == "python":
            r = _ok(await out.get(f"https://pypi.org/pypi/{path[2]}/json"))
            if r is None:
                return {"missing": True}
            j = r.json()
            info, latest = j.get("info") or {}, (j.get("info") or {}).get("version")
            files = (j.get("releases") or {}).get(latest) or []
            cached = [c["key"].split("+")[0] for c in node["children"] or []]
            newest = max(cached, key=version_key) if cached else None
            return {"desc": (info.get("summary") or "")[:300], "latest": latest,
                    "released": (files[0].get("upload_time") or "")[:10] if files else "",
                    "newer": latest if latest and newest and latest not in cached and version_key(latest) > version_key(newest) else "",
                    "page": info.get("project_url") or f"https://pypi.org/project/{path[2]}/"}
        if cache == "hf":
            kind = (node["info"] or {}).get("kind", "models")
            tok = self.hf_token()
            r = _ok(await out.get(f"https://huggingface.co/api/{kind}/{node['repoId']}", headers={"Authorization": f"Bearer {tok}"} if tok else {}))
            if r is None:
                return {"missing": True}
            j = r.json()
            main = next((c for c in node["children"] or [] if c.get("main")), None)
            sha = j.get("sha") or ""
            return {"likes": j.get("likes"), "downloads": j.get("downloads"), "updated": (j.get("lastModified") or "")[:10],
                    "sha": sha, "moved": bool(main and sha and not sha.startswith(main["info"]["rev"][:12]) and sha != main["info"]["rev"])}
        return {}

    def annotate(self, tree: dict) -> None:
        """newer on repositories, tags, projects and models (what the rows show)."""
        have = self.all()
        for path, n in entities(tree):
            d = (have.get(SEP.join(path)) or {}).get("data") or {}
            if path[0] == "containers":
                newer = d.get("newer") or {}
                n["newer"] = sorted(set(newer.values()))[-1] if newer else ""
                for t in n["children"] or []:
                    t["newer"] = newer.get(t["key"], "")
            elif path[0] == "python":
                n["newer"] = d.get("newer") or ""
            elif path[0] == "hf":
                n["newer"] = "a newer revision" if d.get("moved") else ""

    def of(self, path: list):
        """The details of the item (or the repository / project / model it belongs to)."""
        key = SEP.join(path[:3])
        return self.all().get(key)


class _SlowDown(Exception):
    pass


def _ok(r: httpx.Response):
    if r.status_code == 429:
        raise _SlowDown()
    if r.status_code in (401, 403, 404):           # the Hub answers 401 for a repo that is not there (or private)
        return None
    r.raise_for_status()
    return r
