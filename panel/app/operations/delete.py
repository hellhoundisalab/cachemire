"""Deletes: what goes, what it frees, and doing it with the owning service quiet.

Containers: the proxies' delete API is off, so the panel edits the storage itself while that one
registry container is stopped: it removes the repository (or the tag, and the manifest revisions
no other tag needs), then garbage-collects: marks every blob reachable from the remaining manifest
revisions (by-digest pulls stay) and removes the rest. local/ the same (permanent there).
Python: devpi's own API as root (mirror indexes are not volatile: ?force), so its database agrees.
Hugging Face: Olah has no delete API: with Olah stopped, the repo's api/ and files/ entries go and
its entries in the LFS/Xet indexes are pruned.
"""
import base64
import json
import os
import shutil
from contextlib import nullcontext
from pathlib import Path

import httpx

from ..runtime.docker import BY_REGISTRY, Quiet

# ---------- registry storage ----------

def _v2(data: Path, up: str) -> Path:
    return data / "registry" / up / "docker" / "registry" / "v2"


def _blob(v2: Path, digest: str) -> Path:
    algo, hexd = digest.split(":", 1)
    return v2 / "blobs" / algo / hexd[:2] / hexd / "data"


def _read(v2: Path, digest: str):
    try:
        return json.loads(_blob(v2, digest).read_bytes())
    except (OSError, ValueError):
        return None


def _repos(v2: Path):
    base = v2 / "repositories"
    out = []
    if base.is_dir():
        for dirpath, dirnames, _ in os.walk(base):
            if "_manifests" in dirnames:
                out.append(Path(dirpath).relative_to(base).as_posix())
            dirnames[:] = [d for d in dirnames if not d.startswith("_")]
    return out


def _links(d: Path):
    """Digests of the link folders under .../sha256/<hex>/."""
    if not d.is_dir():
        return []
    return ["sha256:" + h for h in os.listdir(d)]


def _expand(v2: Path, digests) -> set:
    """Manifests and everything they reference (index -> platform manifests -> config, layers)."""
    out, todo = set(), list(digests)
    while todo:
        d = todo.pop()
        if d in out:
            continue
        out.add(d)
        m = _read(v2, d)
        if not isinstance(m, dict):
            continue
        for e in m.get("manifests") or []:
            todo.append(e["digest"])
        if m.get("config"):
            out.add(m["config"]["digest"])
        for l in m.get("layers") or []:
            out.add(l["digest"])
    return out


def _tag_digest(v2: Path, repo: str, tag: str):
    try:
        return (v2 / "repositories" / repo / "_manifests" / "tags" / tag / "current" / "link").read_text().strip()
    except OSError:
        return None


def plan_tag(v2: Path, repo: str, tag: str) -> set:
    """Manifest revisions that go with a tag: its manifest (and an index's platform manifests),
    unless another tag of the repository still needs them."""
    d = _tag_digest(v2, repo, tag)
    if not d:
        return set()
    tags = v2 / "repositories" / repo / "_manifests" / "tags"
    others = [_tag_digest(v2, repo, t) for t in os.listdir(tags) if t != tag] if tags.is_dir() else []
    needed = _expand(v2, [o for o in others if o])
    revs = set(_links(v2 / "repositories" / repo / "_manifests" / "revisions" / "sha256"))
    return {x for x in _expand(v2, [d]) if x in revs and x not in needed}


def mark(v2: Path, drop_repos=(), drop_revisions=()) -> set:
    """Every blob reachable from the manifest revisions that stay."""
    marked = set()
    drop_repos, drop_revisions = set(drop_repos), set(drop_revisions)
    for repo in _repos(v2):
        if repo in drop_repos:
            continue
        revs = [d for d in _links(v2 / "repositories" / repo / "_manifests" / "revisions" / "sha256") if (repo, d) not in drop_revisions]
        marked |= _expand(v2, revs)
    return marked


def blob_sizes(v2: Path) -> dict:
    out = {}
    base = v2 / "blobs" / "sha256"
    if base.is_dir():
        for two in os.listdir(base):
            for h in os.listdir(base / two):
                try:
                    out["sha256:" + h] = (base / two / h / "data").stat().st_size
                except OSError:
                    out["sha256:" + h] = 0
    return out


def preview_registry(data: Path, up: str, repo: str, tag=None) -> dict:
    """What a delete would free (blobs nothing else references) and what stays shared."""
    v2 = _v2(data, up)
    if tag:
        revs = plan_tag(v2, repo, tag)
        mine = _expand(v2, [_tag_digest(v2, repo, tag)] if _tag_digest(v2, repo, tag) else [])
        after = mark(v2, drop_revisions={(repo, r) for r in revs})
    else:
        mine = _expand(v2, _links(v2 / "repositories" / repo / "_manifests" / "revisions" / "sha256"))
        after = mark(v2, drop_repos={repo})
    sizes = blob_sizes(v2)
    freed = sum(sizes.get(d, 0) for d in mine if d not in after)
    shared = sum(sizes.get(d, 0) for d in mine if d in after)
    return {"freed": freed, "shared": shared}


def gc(v2: Path, log=lambda s: None) -> int:
    """Removes blobs no remaining revision reaches, and layer links to them. Returns bytes freed.
    Only with the registry stopped."""
    keep = mark(v2)
    for repo in _repos(v2):
        layers = v2 / "repositories" / repo / "_layers" / "sha256"
        for d in _links(layers):
            if d not in keep:
                shutil.rmtree(layers / d[7:], ignore_errors=True)
    freed, n = 0, 0
    for d, size in blob_sizes(v2).items():
        if d not in keep:
            shutil.rmtree(_blob(v2, d).parent, ignore_errors=True)
            freed += size
            n += 1
    base = v2 / "blobs" / "sha256"
    if base.is_dir():
        for two in os.listdir(base):
            try:
                os.rmdir(base / two)                 # only when empty
            except OSError:
                pass
    log(f"garbage collection: {n} blobs, {freed} bytes")
    return freed


def remove_tag(v2: Path, repo: str, tag: str, log=lambda s: None) -> None:
    revs = plan_tag(v2, repo, tag)
    shutil.rmtree(v2 / "repositories" / repo / "_manifests" / "tags" / tag, ignore_errors=True)
    for d in revs:
        shutil.rmtree(v2 / "repositories" / repo / "_manifests" / "revisions" / "sha256" / d[7:], ignore_errors=True)
    log(f"removed tag {repo}:{tag} and {len(revs)} manifest revisions")


def remove_repo(v2: Path, repo: str, log=lambda s: None) -> None:
    base = v2 / "repositories"
    shutil.rmtree(base / repo, ignore_errors=True)
    parent = (base / repo).parent
    while parent != base:
        try:
            parent.rmdir()
        except OSError:
            break
        parent = parent.parent
    log(f"removed repository {repo}")


async def delete_registry(job, data: Path, docker, up: str, repo: str, tag=None, quiet=None) -> int:
    """quiet: what keeps the store still (a custom upstream: the pull-through's lock), else the
    upstream's registry container is stopped."""
    v2 = _v2(data, up)
    async with (quiet or Quiet(docker, BY_REGISTRY[up], job)):
        it = job.item("remove, then garbage-collect", 2)
        if tag:
            remove_tag(v2, repo, tag, job.log)
        else:
            remove_repo(v2, repo, job.log)
        it.add(1)
        freed = gc(v2, job.log)
        it.add(1)
    job.unit = "items"
    return freed


# ---------- hugging face (Olah) ----------

def _hf_dirs(data: Path, kind: str, repo_id: str):
    base = data / "olah" / "repos"
    return base / "api" / kind / repo_id, base / "files" / kind / repo_id


def prune_lfs_index(data: Path, kind: str, repo_id: str, log=lambda s: None) -> None:
    """Drop this repo from Olah's LFS/Xet indexes (JSON per object); an object nobody refers to goes."""
    org, _, name = repo_id.rpartition("/")
    base = data / "olah" / "repos" / "lfs"
    n = 0
    for sub, key in (("object_index", "repos"), ("xet_index", "refs")):
        for dirpath, _, files in os.walk(base / sub):
            for f in files:
                if not f.endswith(".json"):
                    continue
                p = Path(dirpath) / f
                try:
                    doc = json.loads(p.read_text())
                except (OSError, ValueError):
                    continue
                refs = doc.get(key) or []
                kept = [r for r in refs if not (len(r) >= 3 and r[0] == kind and "/".join(x for x in r[1:3] if x) == repo_id)]
                if len(kept) == len(refs):
                    continue
                n += 1
                if kept:
                    doc[key] = kept
                    p.write_text(json.dumps(doc))
                else:
                    p.unlink(missing_ok=True)
                    Path(str(p) + ".lock").unlink(missing_ok=True)
    log(f"LFS/Xet index: {n} entries changed")


async def delete_hf(job, data: Path, docker, kind: str, repo_id: str, rev=None, file=None, selected=None, guard=nullcontext) -> None:
    api, files = _hf_dirs(data, kind, repo_id)
    async with Quiet(docker, "cache-olah", job):
        for directory in (api, files, files / 'resolve' / rev if rev else files):
            if directory.resolve() != directory.absolute() or not directory.absolute().is_relative_to((data / 'olah/repos').absolute()):
                raise ValueError('unsafe Olah directory')
        entries = None
        if file is not None or selected is not None:
            root = (files / "resolve" / rev).absolute()
            if root.resolve() != root or not root.is_relative_to((data / "olah/repos/files").absolute()):
                raise ValueError("unsafe Olah revision directory")
            entries = []
            for name in selected if selected is not None else [file]:
                target = root / name
                if target == root or target.resolve() != target or not target.is_relative_to(root):
                    raise ValueError(f"unsafe Olah file: {name}")
                if target.exists() and not (target / "meta.bin").is_file():
                    raise ValueError(f"not an Olah file entry: {name}")
                entries.append((name, target))
        with guard():
            if entries is not None:
                for name, target in entries:
                    if target.exists():
                        shutil.rmtree(target)
                        job.log(f"removed {repo_id}@{rev[:7]} {name}")
            elif rev:
                shutil.rmtree(files / "resolve" / rev)
                job.log(f"removed {repo_id}@{rev[:7]}")
            else:
                if files.exists():
                    shutil.rmtree(files)
                if api.exists():
                    shutil.rmtree(api)
                prune_lfs_index(data, kind, repo_id, job.log)
                job.log(f"removed {repo_id}")


# ---------- python (devpi) ----------

async def delete_devpi(job, devpi: str, password: str, index: str, project: str, version=None, rel=None) -> None:
    if not password:
        raise ValueError("DEVPI_ROOT_PASSWORD is not set for the panel")
    auth = "Basic " + base64.b64encode(f"root:{password}".encode()).decode()
    if rel:
        url = f"{devpi}/root/{index}/{rel}"
    elif version:
        url = f"{devpi}/root/{index}/{project}/{version}"
    else:
        url = f"{devpi}/root/{index}/{project}"
    async with httpx.AsyncClient(timeout=120, trust_env=False) as c:
        r = await c.request("DELETE", url, params={"force": ""}, headers={"Authorization": auth, "Accept": "application/json"})
    if r.status_code not in (200, 204):
        raise ValueError(f"devpi: {r.status_code} {r.text[:300]}")
    job.log(f"devpi: {r.status_code} DELETE {url.replace(devpi, '')}")
