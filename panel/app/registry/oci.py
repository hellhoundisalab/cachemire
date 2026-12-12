"""The OCI distribution API, as a client of the stack's own registries (reg-*:5000, reg-local:5000).

Fetching through a proxy registry makes it keep what it served; reading a blob to its end is what
caches it. Pushes go to reg-local directly on the stack network (Caddy's password guards only the
public cr. name).
"""
import hashlib
import json
import re

import httpx

from ..config import REGISTRIES

ACCEPT = "application/vnd.oci.image.index.v1+json, application/vnd.docker.distribution.manifest.list.v2+json, application/vnd.oci.image.manifest.v1+json, application/vnd.docker.distribution.manifest.v2+json"
INDEX_TYPES = {"application/vnd.oci.image.index.v1+json", "application/vnd.docker.distribution.manifest.list.v2+json"}
ALIASES = {"lscr.io": "ghcr.io", "registry-1.docker.io": "docker.io", "index.docker.io": "docker.io"}
LOCAL = "http://reg-local:5000"
# custom registry upstreams, name -> the panel's own pull-through (set by the panel)
CUSTOM = {}


def parse_ref(ref: str):
    """'nginx:1.29', 'ghcr.io/owner/x:tag', 'localhost:5000/ghcr.io/o/x@sha256:..',
    'work-nexus/team/app:1' (a custom upstream's name first) -> (upstream folder, repository, tag or digest)."""
    ref = ref.strip()
    ref = re.sub(r"^(https?://)", "", ref)
    ref = re.sub(r"^localhost:5000(:8443)?/", "", ref)
    digest = None
    if "@" in ref:
        ref, digest = ref.split("@", 1)
    first = ref.split("/", 1)[0]
    if "/" in ref and ("." in first or ":" in first or first == "localhost" or first == "local" or first in CUSTOM):
        host, rest = ref.split("/", 1)
    else:
        host, rest = "docker.io", ref
    host = ALIASES.get(host, host)
    tag = None
    m = re.match(r"^(.*?)(?::([\w][\w.-]{0,127}))?$", rest)
    name, tag = m.group(1), m.group(2)
    if host == "docker.io" and "/" not in name:
        name = "library/" + name
    if host == "local":
        name = "local/" + name
    if host not in REGISTRIES and host != "local" and host not in CUSTOM:
        raise ValueError(f"no cache for {host} (known: {', '.join([*REGISTRIES, *CUSTOM])}, local)")
    return host, name, digest or tag or "latest"


def endpoint(host: str, name: str):
    """(base URL, repository as that server names it): a custom upstream's repositories sit under
    its name on the panel's pull-through."""
    if host in CUSTOM:
        return CUSTOM[host], f"{host}/{name}"
    return (LOCAL if host == "local" else REGISTRIES[host][0]), name


def plat_name(p: dict) -> str:
    s = f'{p.get("os", "?")}/{p.get("architecture", "?")}'
    return s + (f'/{p["variant"]}' if p.get("variant") else "")


def plat_matches(p: dict, wanted: str) -> bool:
    """'linux/arm64' matches linux/arm64/v8 too."""
    name = plat_name(p)
    return name == wanted or name.startswith(wanted + "/")


class Registry:
    def __init__(self, url: str, client: httpx.AsyncClient):
        self.url, self.c = url.rstrip("/"), client

    async def manifest(self, name: str, ref: str):
        """(media type, raw bytes, digest)."""
        r = await self.c.get(f"{self.url}/v2/{name}/manifests/{ref}", headers={"Accept": ACCEPT})
        if r.status_code == 404:
            raise ValueError(f"{name}:{ref} not found upstream")
        r.raise_for_status()
        raw = r.content
        digest = r.headers.get("Docker-Content-Digest") or "sha256:" + hashlib.sha256(raw).hexdigest()
        mt = r.headers.get("Content-Type", "").split(";")[0] or json.loads(raw).get("mediaType", "")
        return mt, raw, digest

    async def blob(self, name: str, digest: str, item=None, sink=None) -> int:
        """Reads a blob to its end (that is what makes a proxy keep it); sink gets the chunks."""
        n = 0
        async with self.c.stream("GET", f"{self.url}/v2/{name}/blobs/{digest}") as r:
            r.raise_for_status()
            async for chunk in r.aiter_bytes(1 << 20):
                n += len(chunk)
                if item:
                    item.add(len(chunk))
                if sink:
                    await sink(chunk)
        return n

    async def has_blob(self, name: str, digest: str) -> bool:
        r = await self.c.head(f"{self.url}/v2/{name}/blobs/{digest}")
        return r.status_code == 200

    async def push_blob(self, name: str, digest: str, size: int, chunks) -> None:
        """Monolithic upload: POST to start, PUT with the bytes and the digest."""
        if await self.has_blob(name, digest):
            return
        r = await self.c.post(f"{self.url}/v2/{name}/blobs/uploads/")
        if r.status_code not in (202, 201):
            raise ValueError(f"upload start for {name}: {r.status_code} {r.text[:200]}")
        loc = r.headers["Location"]
        if loc.startswith("/"):
            loc = self.url + loc
        sep = "&" if "?" in loc else "?"
        r = await self.c.put(f"{loc}{sep}digest={digest}", content=chunks, headers={"Content-Type": "application/octet-stream", "Content-Length": str(size)})
        if r.status_code != 201:
            raise ValueError(f"upload of {digest[:19]}… to {name}: {r.status_code} {r.text[:200]}")

    async def put_manifest(self, name: str, ref: str, media_type: str, raw: bytes) -> None:
        r = await self.c.put(f"{self.url}/v2/{name}/manifests/{ref}", content=raw, headers={"Content-Type": media_type})
        if r.status_code not in (201, 200):
            raise ValueError(f"manifest {name}:{ref}: {r.status_code} {r.text[:200]}")
