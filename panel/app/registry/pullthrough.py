"""The read side of the OCI distribution API for custom upstream registries.

Caddy sends every localhost:5000/v2/<name>/... whose first segment has a dot and is not
a built-in upstream here (a name without a dot is Docker Hub without its prefix: reg-hub) (a second port of the panel, only on the stack network). Anonymous, read-only:

  GET/HEAD /v2/<name>/<repo>/manifests/<tag|digest>   a tag is checked upstream on every pull (HEAD,
                                                       like Distribution with TTL 0); unreachable:
                                                       the last known digest; a digest is served
                                                       from disk once it is there
  GET/HEAD /v2/<name>/<repo>/blobs/<digest>            from disk, or streamed to the client while it
                                                       is written; requests for the same blob share
                                                       one download; kept only when the digest checks
  GET      /v2/<name>/<repo>/tags/list                 passed through live (the client asks)
  anything else                                        405 (pushes), 404 NAME_UNKNOWN (no such name)

Storage: registry/<name>/docker/registry/v2/, the Distribution layout (blobs, tag links, manifest
revisions, layer links), so the scanner, the delete preview and the garbage collection are the
ones the built-in upstreams use. A delete holds the upstream's lock: no blob lands meanwhile.
"""
import asyncio
import hashlib
import json
import logging
import os
import re
import uuid
from pathlib import Path

import anyio
import httpx
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, Response, StreamingResponse

from ..origins.upstreams import client
from ..registry.oci import ACCEPT, INDEX_TYPES

log = logging.getLogger("panel.pull")

DIGEST = re.compile(r"^sha256:[0-9a-f]{64}$")
ROUTE = re.compile(r"^([^/]+)/(.+)/(manifests|blobs)/([^/]+)$")
TAGS = re.compile(r"^([^/]+)/(.+)/tags/list$")
REPO = re.compile(r"^[a-z0-9]+(?:(?:[._]|__|-+)[a-z0-9]+)*(?:/[a-z0-9]+(?:(?:[._]|__|-+)[a-z0-9]+)*)*$")


def error(status: int, code: str, message: str) -> JSONResponse:
    return JSONResponse({"errors": [{"code": code, "message": message}]}, status_code=status,
                        headers={"Docker-Distribution-API-Version": "registry/2.0"})


def media_type(raw: bytes, given: str = "") -> str:
    """A manifest's type: the header, else its mediaType field, else its shape (OCI may omit it)."""
    if given and given not in ("application/json", "text/plain", "application/octet-stream"):
        return given
    try:
        m = json.loads(raw)
    except ValueError:
        return given or "application/octet-stream"
    if m.get("mediaType"):
        return m["mediaType"]
    return "application/vnd.oci.image.index.v1+json" if "manifests" in m else "application/vnd.oci.image.manifest.v1+json"


class Storage:
    """One upstream's tree, written the way Distribution writes it."""

    def __init__(self, root: Path):
        self.root = root
        self.v2 = root / "docker" / "registry" / "v2"

    def blob(self, digest: str) -> Path:
        h = digest.split(":", 1)[1]
        return self.v2 / "blobs" / "sha256" / h[:2] / h / "data"

    def has(self, digest: str) -> bool:
        return self.blob(digest).is_file()

    def tmp(self) -> Path:
        d = self.root / "_partial"
        d.mkdir(parents=True, exist_ok=True)
        return d / uuid.uuid4().hex

    def land(self, tmp: Path, digest: str) -> None:
        dest = self.blob(digest)
        dest.parent.mkdir(parents=True, exist_ok=True)
        os.replace(tmp, dest)

    def put(self, digest: str, raw: bytes) -> None:
        t = self.tmp()
        t.write_bytes(raw)
        self.land(t, digest)

    def _link(self, base: Path, digest: str) -> None:
        p = base / "sha256" / digest.split(":", 1)[1] / "link"
        if not p.exists():
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(digest)

    def revision(self, repo: str, digest: str) -> None:
        self._link(self.v2 / "repositories" / repo / "_manifests" / "revisions", digest)

    def layer(self, repo: str, digest: str) -> None:
        self._link(self.v2 / "repositories" / repo / "_layers", digest)

    def tag(self, repo: str, tag: str):
        try:
            return (self.v2 / "repositories" / repo / "_manifests" / "tags" / tag / "current" / "link").read_text().strip()
        except OSError:
            return None

    def set_tag(self, repo: str, tag: str, digest: str) -> None:
        p = self.v2 / "repositories" / repo / "_manifests" / "tags" / tag / "current" / "link"
        if self.tag(repo, tag) == digest:
            return
        p.parent.mkdir(parents=True, exist_ok=True)
        t = p.with_name("link.tmp")
        t.write_text(digest)
        os.replace(t, p)


class Fetch:
    """One upstream download of a blob into a temporary file; any number of readers follow it."""

    def __init__(self, tmp: Path, dest: Path):
        self.dest = dest
        self.tmp, self.size, self.written = tmp, None, 0
        self.ready, self.done = asyncio.Event(), False
        self.error = None
        self.grew = asyncio.Condition()

    async def follow(self):
        """The bytes as they arrive (an open handle survives the move into blobs/)."""
        try:
            f = await anyio.open_file(self.tmp, "rb")
        except FileNotFoundError:
            if self.error:
                raise self.error
            # A fast download may already have renamed the temporary file.
            f = await anyio.open_file(self.dest, "rb")
        try:
            pos = 0
            while True:
                if pos < self.written:
                    chunk = await f.read(min(1 << 20, self.written - pos))
                    pos += len(chunk)
                    yield chunk
                    continue
                if self.error:
                    raise self.error
                if self.done:
                    return
                async with self.grew:
                    if pos >= self.written and not self.done and not self.error:
                        await self.grew.wait()
        finally:
            with anyio.CancelScope(shield=True):
                await f.aclose()


class PullThrough:
    def __init__(self, data: Path, upstreams):
        self.data, self.up = data, upstreams
        self.fetches = {}             # (name, digest) -> Fetch
        self.locks = {}
        self.c = None

    def lock(self, name: str) -> asyncio.Lock:
        return self.locks.setdefault(name, asyncio.Lock())

    def storage(self, name: str) -> Storage:
        return Storage(self.data / "registry" / name)

    def http(self) -> httpx.AsyncClient:
        if self.c is None:
            self.c = client()
        return self.c

    # ---------- manifests ----------

    async def manifest(self, name: str, remote, repo: str, ref: str, accept: str, head: bool) -> Response:
        st = self.storage(name)
        scope = f"repository:{repo}:pull"
        accept = accept or ACCEPT
        digest = ref if DIGEST.match(ref) else None
        if digest and st.has(digest):
            return self._serve_manifest(st, repo, digest, head)
        if not digest:
            try:
                r = await remote.send(self.http(), "HEAD", f"/v2/{repo}/manifests/{ref}", scope, {"Accept": accept})
                await r.aclose()
                if r.status_code == 404:
                    return error(404, "MANIFEST_UNKNOWN", f"{name}/{repo}:{ref} not found upstream")
                if r.status_code >= 500 or r.status_code == 429:
                    raise ValueError(f"upstream answered {r.status_code}")
                if r.status_code == 200 and DIGEST.match(r.headers.get("Docker-Content-Digest", "")):
                    digest = r.headers["Docker-Content-Digest"]
                    if st.has(digest):
                        async with self.lock(name):
                            st.revision(repo, digest)
                            st.set_tag(repo, ref, digest)
                        return self._serve_manifest(st, repo, digest, head)
            except (httpx.HTTPError, PermissionError, ValueError) as e:
                known = st.tag(repo, ref)
                if known and st.has(known):
                    log.warning("%s/%s:%s: upstream not reachable (%s), serving the last known %s", name, repo, ref, e, known[:19])
                    return self._serve_manifest(st, repo, known, head)
                return error(502, "UNAVAILABLE", f"{name}: upstream not reachable ({type(e).__name__})")
        try:
            r = await remote.send(self.http(), "GET", f"/v2/{repo}/manifests/{ref}", scope, {"Accept": accept})
        except (httpx.HTTPError, PermissionError, ValueError) as e:
            return error(502, "UNAVAILABLE", f"{name}: {e}")
        if r.status_code == 404:
            return error(404, "MANIFEST_UNKNOWN", f"{name}/{repo}:{ref} not found upstream")
        if r.status_code != 200:
            return error(502, "UNAVAILABLE", f"{name}: upstream answered {r.status_code}")
        raw = r.content
        got = "sha256:" + hashlib.sha256(raw).hexdigest()
        if digest and got != digest:
            return error(502, "DIGEST_INVALID", f"{name}: the upstream's manifest does not match {digest[:19]}…")
        async with self.lock(name):
            st.put(got, raw)
            st.revision(repo, got)
            if not DIGEST.match(ref):
                st.set_tag(repo, ref, got)
        log.info("%s/%s:%s -> %s (fetched)", name, repo, ref, got[:19])
        return self._serve_manifest(st, repo, got, head, r.headers.get("Content-Type", "").split(";")[0])

    def _serve_manifest(self, st: Storage, repo: str, digest: str, head: bool, given: str = "") -> Response:
        raw = st.blob(digest).read_bytes()
        h = {"Docker-Content-Digest": digest, "Content-Length": str(len(raw)), "Docker-Distribution-API-Version": "registry/2.0"}
        return Response(b"" if head else raw, media_type=media_type(raw, given), headers=h)

    # ---------- blobs ----------

    async def blob(self, name: str, remote, repo: str, digest: str, head: bool) -> Response:
        st = self.storage(name)
        if not DIGEST.match(digest):
            return error(400, "DIGEST_INVALID", "only sha256 digests")
        hdr = {"Docker-Content-Digest": digest, "Docker-Distribution-API-Version": "registry/2.0"}
        if st.has(digest):
            size = st.blob(digest).stat().st_size
            hdr["Content-Length"] = str(size)
            if head:
                return Response(b"", media_type="application/octet-stream", headers=hdr)
            path = st.blob(digest)

            async def disk():
                f = await anyio.open_file(path, "rb")
                try:
                    while chunk := await f.read(1 << 20):
                        yield chunk
                finally:
                    with anyio.CancelScope(shield=True):
                        await f.aclose()
            return StreamingResponse(disk(), media_type="application/octet-stream", headers=hdr)
        key = (name, digest)
        f = self.fetches.get(key)
        if f is None:
            f = self.fetches[key] = Fetch(st.root / "_partial" / uuid.uuid4().hex, st.blob(digest))
            asyncio.create_task(self._download(name, remote, repo, digest, f))
        await f.ready.wait()
        if f.error and not f.written:
            if isinstance(f.error, LookupError):
                return error(404, "BLOB_UNKNOWN", f"{digest[:19]}… not found upstream")
            return error(502, "UNAVAILABLE", f"{name}: {f.error}")
        if f.size is not None:
            hdr["Content-Length"] = str(f.size)
        if head:
            return Response(b"", media_type="application/octet-stream", headers=hdr)
        return StreamingResponse(f.follow(), media_type="application/octet-stream", headers=hdr)

    async def _download(self, name: str, remote, repo: str, digest: str, f: Fetch) -> None:
        st = self.storage(name)
        h = hashlib.sha256()
        try:
            r = await remote.send(self.http(), "GET", f"/v2/{repo}/blobs/{digest}", f"repository:{repo}:pull", stream=True)
            try:
                if r.status_code == 404:
                    raise LookupError(digest)
                if r.status_code != 200:
                    raise ValueError(f"upstream answered {r.status_code}")
                if r.headers.get("Content-Length", "").isdigit():
                    f.size = int(r.headers["Content-Length"])
                await anyio.Path(f.tmp.parent).mkdir(parents=True, exist_ok=True)
                out = await anyio.open_file(f.tmp, "xb")
                try:
                    f.ready.set()
                    async for chunk in r.aiter_bytes(1 << 20):
                        await out.write(chunk)
                        await out.flush()
                        h.update(chunk)
                        f.written += len(chunk)
                        async with f.grew:
                            f.grew.notify_all()
                finally:
                    with anyio.CancelScope(shield=True):
                        await out.aclose()
            finally:
                with anyio.CancelScope(shield=True):
                    await r.aclose()
            if "sha256:" + h.hexdigest() != digest:
                raise ValueError(f"the bytes do not match {digest[:19]}…: not kept")
            async with self.lock(name):
                await anyio.to_thread.run_sync(st.land, f.tmp, digest)
                await anyio.to_thread.run_sync(st.layer, repo, digest)
            log.info("%s/%s: blob %s kept (%d bytes)", name, repo, digest[:19], f.written)
            f.done = True
        except (Exception, asyncio.CancelledError) as e:
            log.warning("%s/%s: blob %s failed: %s", name, repo, digest[:19], e)
            f.error = e if isinstance(e, (LookupError, ValueError)) else ValueError(f"{type(e).__name__}: {e}")
            with anyio.CancelScope(shield=True):
                await anyio.Path(f.tmp).unlink(missing_ok=True)
            if isinstance(e, asyncio.CancelledError):
                raise
        finally:
            f.ready.set()
            with anyio.CancelScope(shield=True):
                async with f.grew:
                    f.grew.notify_all()
            self.fetches.pop((name, digest), None)

    # ---------- tags ----------

    async def tags(self, name: str, remote, repo: str, query: str) -> Response:
        try:
            r = await remote.send(self.http(), "GET", f"/v2/{repo}/tags/list{'?' + query if query else ''}", f"repository:{repo}:pull")
        except (httpx.HTTPError, PermissionError, ValueError) as e:
            return error(502, "UNAVAILABLE", f"{name}: {e}")
        h = {"Docker-Distribution-API-Version": "registry/2.0"}
        if r.headers.get("Link"):
            h["Link"] = r.headers["Link"]
        return Response(r.content, status_code=r.status_code, media_type=r.headers.get("Content-Type", "application/json"), headers=h)

    # ---------- the app ----------

    def app(self) -> FastAPI:
        app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)

        @app.get("/gate")
        def gate(request: Request):
            """Caddy's forward_auth for pypi.example.invalid (custom indexes, devpi's config pages)."""
            ok = self.up.gate(request.headers.get("X-Forwarded-Uri", "/"))
            return Response(status_code=200) if ok else Response("not here", status_code=404)

        @app.api_route("/v2/{path:path}", methods=["GET", "HEAD", "POST", "PUT", "PATCH", "DELETE"])
        async def v2(path: str, request: Request):
            if request.method not in ("GET", "HEAD"):
                return error(405, "UNSUPPORTED", "read-only: a cache of the upstream")
            if not path:
                return JSONResponse({}, headers={"Docker-Distribution-API-Version": "registry/2.0"})
            head = request.method == "HEAD"
            m, t = ROUTE.match(path), TAGS.match(path)
            name = (m or t).group(1) if (m or t) else path.split("/", 1)[0]
            remote = self.up.remote(name)
            if remote is None:
                return error(404, "NAME_UNKNOWN", f"no upstream {name}")
            repo = (m or t).group(2) if (m or t) else ""
            if not REPO.match(repo):
                return error(404, "NAME_INVALID", "not a repository name")
            if t:
                return await self.tags(name, remote, repo, request.url.query)
            if not m:
                return error(404, "NOT_FOUND", "not an API this cache serves")
            if m.group(3) == "manifests":
                return await self.manifest(name, remote, repo, m.group(4), request.headers.get("Accept", ""), head)
            return await self.blob(name, remote, repo, m.group(4), head)

        return app
