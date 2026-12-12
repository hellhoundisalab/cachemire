"""Prefetch: the panel is the client, downloading *through* a cache so the cache keeps it.
Reading each stream is where the progress comes from.

  container   image reference + platforms -> manifests and blobs through the right reg-*:5000
  python      requirement lines -> uv pip compile against devpi -> one file per pin through devpi
  hf          org/repo, revision, include/exclude patterns -> file by file through Olah
              (not snapshot_download: Olah's paginated listing breaks it)
  copy        an image from a cache into local/ (a copy that does not depend on the upstream)

With only: "index" a prefetch fetches just what the card needs, so the entity shows in the tree
without its big parts: an image's manifests and configs, a project's simple page, a Hugging Face
repo's info, file sizes and its small README.md and config.json.
"""
import asyncio
import fnmatch
import json
import os
import re
from urllib.parse import quote, urljoin, urlsplit

import httpx

from ..catalog.model import normalize, parse_dist
from ..registry import oci

PLATFORMS = {  # what uv calls the machines (spec: cp312 manylinux x86_64 by default; Windows for the PC)
    "linux": "x86_64-manylinux_2_28",
    "windows": "x86_64-pc-windows-msvc",
    "mac": "aarch64-apple-darwin",
}


def client(**kw) -> httpx.AsyncClient:
    # in the stack network only: no proxy from the environment, generous timeouts for big blobs
    return httpx.AsyncClient(timeout=httpx.Timeout(60, read=300), trust_env=False, follow_redirects=True, **kw)


# ---------- containers ----------

async def plan_image(reg: oci.Registry, name: str, ref: str, platforms: list):
    """[(manifest digest, media type, raw, [(blob digest, size)...], platform)] for the wanted platforms."""
    mt, raw, digest = await reg.manifest(name, ref)
    m = json.loads(raw)
    out = []
    if mt in oci.INDEX_TYPES or "manifests" in m:
        entries = [e for e in m.get("manifests", []) if (e.get("platform") or {}).get("os") not in (None, "unknown")]
        chosen = [e for e in entries if any(oci.plat_matches(e["platform"], p) for p in platforms)]
        if not chosen:
            offered = ", ".join(oci.plat_name(e["platform"]) for e in entries)
            raise ValueError(f"{name}:{ref} has none of {', '.join(platforms)} (offered: {offered})")
        for e in chosen:
            pmt, praw, pdig = await reg.manifest(name, e["digest"])
            pm = json.loads(praw)
            blobs = [(pm["config"]["digest"], pm["config"].get("size", 0))] + [(l["digest"], l.get("size", 0)) for l in pm.get("layers", [])]
            out.append((pdig, pmt, praw, blobs, oci.plat_name(e["platform"])))
        return (digest, mt, raw), out
    blobs = [(m["config"]["digest"], m["config"].get("size", 0))] + [(l["digest"], l.get("size", 0)) for l in m.get("layers", [])]
    return None, [(digest, mt, raw, blobs, "single")]


async def run_container(job) -> None:
    p = job.params
    host, name, ref = oci.parse_ref(p["ref"])
    platforms = p.get("platforms") or ["linux/amd64"]
    job.proxy = p.get("proxy") or "direct"
    base, name = oci.endpoint(host, name)
    async with client() as c:
        reg = oci.Registry(base, c)
        job.log(f"{host}/{name}:{ref} via {reg.url}")
        _, plats = await plan_image(reg, name, ref, platforms)
        job.listed()
        if p.get("only") == "index":
            # the manifests are cached by now; each platform's config gives the card its details
            for _, _, _, blobs, plat in plats:
                d, size = blobs[0]
                it = job.item(f"{plat} · config", size)
                await reg.blob(name, d, it)
                it.finish()
            job.log(f"indexed {len(plats)} platform{'s' if len(plats) > 1 else ''}, no layers")
            return
        items = {}
        for _, _, _, blobs, plat in plats:
            for d, size in blobs:
                if d not in items:
                    items[d] = job.item(f"{plat} · {d[7:19]}", size)
        sem = asyncio.Semaphore(3)

        async def one(d, it):
            async with sem:
                await reg.blob(name, d, it)
                it.finish()
        await asyncio.gather(*(one(d, it) for d, it in items.items()))
        job.log(f"{len(items)} blobs, {sum(i.done for i in job.items)} bytes")


async def run_copy(job) -> None:
    """A public image into local/<name>:<tag>, blob by blob through the panel."""
    p = job.params
    host, name, ref = oci.parse_ref(p["ref"])
    dest = "local/" + re.sub(r"^local/", "", p["name"].strip("/"))
    tag = p.get("tag") or "latest"
    platforms = p.get("platforms") or ["linux/amd64"]
    base, name = oci.endpoint(host, name)
    async with client() as c:
        src, dst = oci.Registry(base, c), oci.Registry(oci.LOCAL, c)
        index, plats = await plan_image(src, name, ref, platforms)
        for pdig, pmt, praw, blobs, plat in plats:
            for d, size in blobs:
                it = job.item(f"{plat} · {d[7:19]}", size)
                queue = asyncio.Queue(maxsize=8)

                async def pump(d=d, it=it, queue=queue):
                    async def sink(chunk):
                        await queue.put(chunk)
                    try:
                        await src.blob(name, d, it, sink)
                    finally:
                        await queue.put(None)

                async def chunks(queue=queue):
                    while (chunk := await queue.get()) is not None:
                        yield chunk
                reader = asyncio.create_task(pump())
                await dst.push_blob(dest, d, size, chunks())
                await reader
                it.finish()
            await dst.put_manifest(dest, pdig, pmt, praw)
        if index and len(plats) > 1:
            # a new index with only the copied platforms
            m = json.loads(index[2])
            keep = {d for d, *_ in plats}
            m["manifests"] = [e for e in m["manifests"] if e["digest"] in keep]
            raw = json.dumps(m).encode()
            await dst.put_manifest(dest, tag, index[1], raw)
        else:
            pdig, pmt, praw, _, _ = plats[0]
            await dst.put_manifest(dest, tag, pmt, praw)
        job.log(f"copied to {dest}:{tag}")


# ---------- python ----------

def _tags(s: str) -> set:
    return set(s.split("."))


def wheel_fits(filename: str, py: str, plat: str):
    """A rank (higher is better) if the file installs on Python `py` (3.12) on `plat`, else None."""
    d = parse_dist(filename)
    if not d:
        return None
    if d["kind"] == "sdist":
        return 0
    major, minor = py.split(".")[:2]
    cp = f"cp{major}{minor}"
    pys, abis, plats = _tags(d["py"]), _tags(d["abi"]), _tags(d["plat"])
    if cp in pys and (cp in abis or "abi3" in abis or "none" in abis):
        py_rank = 3
    elif "abi3" in abis and any(re.fullmatch(r"cp3(\d+)", t) and int(t[3:]) <= int(minor) for t in pys):
        py_rank = 2
    elif pys & {f"py{major}", f"py{major}{minor}", "py2.py3"} or any(t.startswith(f"py{major}") for t in pys):
        py_rank = 1
    else:
        return None
    if "any" in plats:
        plat_rank = 1
    elif plat == "linux" and any(re.search(r"(many)?linux.*_x86_64$", t) for t in plats):
        plat_rank = 2
    elif plat == "windows" and "win_amd64" in plats:
        plat_rank = 2
    elif plat == "mac" and any(re.search(r"macosx_\d+_\d+_(arm64|universal2)$", t) for t in plats):
        plat_rank = 2
    else:
        return None
    return py_rank * 10 + plat_rank


async def compile_pins(devpi: str, index: str, lines: str, py: str, plat: str, job):
    """uv pip compile against devpi: exact pins for the requirements and their dependencies."""
    args = ["uv", "pip", "compile", "-", "--python-version", py, "--python-platform", PLATFORMS[plat],
            "--index-url", f"{devpi}/root/pypi/+simple/", "--no-header", "--no-annotate", "--quiet"]
    if index != "pypi":
        # uv asks an --extra-index-url first: a PyTorch index wins for what it has (torch and
        # friends), the rest comes from PyPI
        args += ["--extra-index-url", f"{devpi}/root/{index}/+simple/"]
    env = {**os.environ, "UV_CACHE_DIR": "/tmp/uv-cache", "UV_NO_CONFIG": "1"}
    for k in ("UV_INDEX_URL", "UV_DEFAULT_INDEX", "PIP_INDEX_URL"):
        env.pop(k, None)
    job.log("uv pip compile " + " ".join(a for a in args[3:] if a != "--quiet"))
    proc = await asyncio.create_subprocess_exec(*args, stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE,
                                                stderr=asyncio.subprocess.PIPE, env=env)
    out, err = await asyncio.wait_for(proc.communicate(lines.encode()), timeout=900)
    if proc.returncode != 0:
        for line in err.decode(errors="replace").strip().splitlines()[-8:]:
            job.log(line)
        raise ValueError("could not resolve: " + (err.decode(errors="replace").strip().splitlines() or ["uv failed"])[-1][:300])
    pins = []
    for line in out.decode().splitlines():
        line = line.split("#")[0].strip()
        m = re.match(r"^([A-Za-z0-9][A-Za-z0-9._-]*)(\[[^\]]*\])?==([^\s;]+)", line)
        if m:
            pins.append((m.group(1), m.group(3)))
    return pins


LINK = re.compile(r'<a\s+[^>]*href="([^"]+)"[^>]*>([^<]+)</a>', re.I)


async def simple_files(c: httpx.AsyncClient, devpi: str, index: str, project: str):
    """(filename, absolute URL inside the stack) from devpi's simple page."""
    page = f"{devpi}/root/{index}/+simple/{normalize(project)}/"
    r = await c.get(page)
    if r.status_code == 404:
        return []
    r.raise_for_status()
    out = []
    for href, text in LINK.findall(r.text):
        url = urljoin(page, href.replace("&amp;", "&")).split("#")[0]
        # links can carry the public outside URL: fetch inside the stack instead
        parts = urlsplit(url)
        url = devpi + parts.path + (f"?{parts.query}" if parts.query else "")
        out.append((text.strip(), url))
    return out


async def index_python(job, devpi: str) -> None:
    """The simple page of each named project (no resolving): devpi lists it as requested."""
    p = job.params
    index = p.get("index") or "pypi"
    job.unit = "items"
    names = [re.match(r"[A-Za-z0-9][A-Za-z0-9._-]*", l).group(0) for l in p["requirements"].splitlines() if re.match(r"[A-Za-z0-9]", l)]
    async with client() as c:
        for name in names:
            it = job.item(name, 1)
            found = await simple_files(c, devpi, index, name)
            if not found and index != "pypi":
                found = await simple_files(c, devpi, "pypi", name)
            if not found:
                raise ValueError(f"{name}: no such project on {index}")
            job.log(f"{name}: {len(found)} files listed")
            it.add(1)
            it.finish()


async def run_python(job, devpi: str) -> None:
    p = job.params
    if p.get("only") == "index":
        return await index_python(job, devpi)
    index = p.get("index") or "pypi"
    py = p.get("python") or "3.12"
    plat = p.get("platform") or "linux"
    pins = await compile_pins(devpi, index, p["requirements"], py, plat, job)
    job.listed()                                 # resolving asked devpi for every project
    job.log(f"{len(pins)} pins: " + ", ".join(f"{n}=={v}" for n, v in pins)[:900])
    async with client() as c:
        chosen = []
        for name, version in pins:
            files = []
            for ix in ([index, "pypi"] if index != "pypi" else ["pypi"]):
                files = [(f, u) for f, u in await simple_files(c, devpi, ix, name) if (parse_dist(f) or {}).get("version") == version]
                if files:
                    break
            ranked = sorted(((wheel_fits(f, py, plat), f, u) for f, u in files), key=lambda x: -(x[0] if x[0] is not None else -1))
            ranked = [x for x in ranked if x[0] is not None]
            if not ranked:
                job.log(f"{name}=={version}: no file for Python {py} on {plat}")
                continue
            chosen.append((ranked[0][1], ranked[0][2]))
        items = [(job.item(f), u) for f, u in chosen]
        sem = asyncio.Semaphore(2)

        async def one(it, url):
            async with sem:
                async with c.stream("GET", url) as r:
                    r.raise_for_status()
                    if r.headers.get("content-length"):
                        it.total = int(r.headers["content-length"])
                    async for chunk in r.aiter_bytes(1 << 20):
                        it.add(len(chunk))
                it.finish()
        await asyncio.gather(*(one(it, u) for it, u in items))


# ---------- hugging face ----------

async def hf_listing(c, olah, kind, repo, revision):
    r = await c.get(f"{olah}/api/{kind}/{repo}/revision/{quote(revision, safe='')}")
    if r.status_code in (401, 403):
        raise ValueError(f"{repo}: gated or private. Check the token in Accounts and accept the licence on Hugging Face.")
    if r.status_code == 404:
        raise ValueError(f"{repo}@{revision}: not found")
    r.raise_for_status()
    info = r.json()
    files = [{"name": s["rfilename"], "size": s.get("size")} for s in info.get("siblings") or []]
    return {"revision": info.get("sha") or revision, "files": files}


async def hf_sizes(c, olah, kind, repo, sha, names):
    sizes = {}
    for offset in range(0, len(names), 500):
        try:
            r = await c.post(f"{olah}/api/{kind}/{repo}/paths-info/{quote(sha, safe='')}",
                             data={"paths": names[offset:offset + 500], "expand": "true"})
            if r.status_code == 200:
                for x in r.json():
                    sizes[x["path"]] = (x.get("lfs") or {}).get("size") or x.get("size")
        except (httpx.HTTPError, ValueError):
            pass  # sizes are optional
    return sizes


async def run_hf(job, olah: str, cached, token: str = "") -> None:
    """Every wanted file of a repo, one by one through Olah (Content-Length for the totals); with the
    Hugging Face account's token when one is set (gated and private repos)."""
    p = job.params
    repo, kind, rev = p["repo"].strip("/"), p.get("type") or "models", p.get("revision") or "main"
    include = [x for x in (p.get("include") or []) if x] or ["*"]
    exclude = [x for x in (p.get("exclude") or []) if x]
    prefix = "" if kind == "models" else f"{kind}/"
    async with client(headers={"Authorization": f"Bearer {token}"} if token else None) as c:
        listing = await hf_listing(c, olah, kind, repo, rev)
        sha = listing["revision"]
        names = [f["name"] for f in listing["files"]]
        if "files" in p:
            wanted = p["files"]
            if not wanted or set(wanted).difference(names):
                raise ValueError("The selected files are missing from this revision")
        else:
            wanted = [n for n in names if any(fnmatch.fnmatch(n, pat) for pat in include) and not any(fnmatch.fnmatch(n, pat) for pat in exclude)]
        have = cached(repo, sha)
        if p.get("only") == "index":
            # sizes for every file, and the small files the card is made of
            wanted = [n for n in ("README.md", "config.json") if n in names]
        todo = [n for n in wanted if n not in have]
        job.log(f"{repo}@{sha[:7]}: {len(wanted)} files wanted, {len(wanted) - len(todo)} already cached")
        sizes = await hf_sizes(c, olah, kind, repo, sha, names if p.get("only") == "index" else todo)
        job.listed()                             # the repo info and the sizes are in Olah now
        items = [(job.item(n, sizes.get(n)), n) for n in todo]
        for it, n in items:                      # one at a time: Olah and the CDN like it better
            async with c.stream("GET", f"{olah}/{prefix}{repo}/resolve/{sha}/{quote(n)}") as fr:
                if fr.status_code >= 400:
                    raise ValueError(f"{n}: {fr.status_code} from Olah")
                if fr.headers.get("content-length"):
                    it.total = int(fr.headers["content-length"])
                async for chunk in fr.aiter_bytes(1 << 20):
                    it.add(len(chunk))
            it.finish()
            job.log(f"{n}: {it.done} bytes")
