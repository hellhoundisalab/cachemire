"""Container images: one Distribution storage tree per upstream (registry/<upstream>/), read from disk.

Never through the registry API: a proxy's /v2/<name>/tags/list or manifest GET asks the upstream.

  docker/registry/v2/repositories/<name...>/_manifests/tags/<tag>/current/link   -> manifest digest
  docker/registry/v2/blobs/sha256/<2 hex>/<hex>/data                              -> manifests, configs, layers

An index (multi-arch) manifest is cached even when only one platform was pulled; a platform is
cached when its manifest, config and layers are all here, started when some layer is.
"""
import json
import os
import re
from pathlib import Path

from ..catalog.model import finish, node, platform_runs

INDEX_TYPES = {"application/vnd.oci.image.index.v1+json", "application/vnd.docker.distribution.manifest.list.v2+json"}
SECRETISH = re.compile(r"(PASS|SECRET|TOKEN|KEY|CREDENTIAL)", re.I)


def _ms(t: float) -> int:
    return int(t * 1000)


class Storage:
    """One registry's storage tree."""

    def __init__(self, root: Path, store):
        self.v2 = root / "docker" / "registry" / "v2"
        self.store = store
        self.sizes = {}

    def blob(self, digest: str) -> Path:
        algo, hexd = digest.split(":", 1)
        return self.v2 / "blobs" / algo / hexd[:2] / hexd / "data"

    def size(self, digest: str):
        """Bytes of a blob that is here, else None."""
        if digest not in self.sizes:
            try:
                self.sizes[digest] = self.blob(digest).stat().st_size
            except (OSError, ValueError):
                self.sizes[digest] = None
        return self.sizes[digest]

    def json(self, digest: str):
        """A manifest or config blob, parsed (kept by digest: blobs never change)."""
        if self.size(digest) is None:
            return None
        return self.store.memo("blob:" + digest, "1", lambda: json.loads(self.blob(digest).read_bytes()))

    def repositories(self):
        """Repository names (nested: library/caddy, owner/sub/image): directories with _manifests/."""
        base = self.v2 / "repositories"
        if not base.is_dir():
            return []
        out = []
        for dirpath, dirnames, _ in os.walk(base):
            if "_manifests" in dirnames:
                out.append(Path(dirpath).relative_to(base).as_posix())
            dirnames[:] = [d for d in dirnames if not d.startswith("_")]
        return sorted(out)

    def tags(self, repo: str):
        """(tag, digest, link mtime in ms) for each tag."""
        tags = self.v2 / "repositories" / repo / "_manifests" / "tags"
        out = []
        if not tags.is_dir():
            return out
        for t in sorted(os.listdir(tags)):
            link = tags / t / "current" / "link"
            try:
                out.append((t, link.read_text().strip(), _ms(link.stat().st_mtime)))
            except OSError:
                continue
        return out

    def total(self) -> int:
        """Bytes in blobs/: what this registry takes on disk."""
        n = 0
        for dirpath, _, files in os.walk(self.v2 / "blobs"):
            for f in files:
                try:
                    n += os.stat(os.path.join(dirpath, f)).st_size
                except OSError:
                    pass
        return n


def _platform_name(p: dict) -> str:
    s = f'{p.get("os", "?")}/{p.get("architecture", "?")}'
    return s + (f'/{p["variant"]}' if p.get("variant") else "")


def _instruction(created_by: str) -> str:
    """history[].created_by as a Dockerfile line."""
    s = (created_by or "").strip()
    s = re.sub(r"^/bin/sh -c #\(nop\)\s*", "", s)
    if s.startswith("/bin/sh -c "):
        s = "RUN " + s[len("/bin/sh -c "):]
    s = re.sub(r"\s*# buildkit$", "", s)
    # BuildKit: "RUN /bin/sh -c cmd", with build args as "RUN |2 A=1 B=2 /bin/sh -c cmd"
    s = re.sub(r"^RUN (\|\d+ (\S+=\S* )*)?/bin/sh -c ", "RUN ", s)
    if not re.match(r"^([A-Z]+\b|#)", s):
        s = "RUN " + s
    return s


def image_info(st: Storage, manifest: dict, config: dict, annotations=None) -> dict:
    """What the detail pane shows about one platform's image: labels, Dockerfile view, runtime.

    OCI keys come from the config's labels and from annotations (the official images put
    base.name, version, source only into the index entry's annotations)."""
    layers = manifest.get("layers") or []
    cfg = config.get("config") or {}
    labels = {**(annotations or {}), **(manifest.get("annotations") or {}), **(cfg.get("Labels") or {})}
    short = {}
    for k, v in labels.items():
        if k.startswith("org.opencontainers.image."):
            short[k[len("org.opencontainers.image."):]] = v
    history, i = [], 0
    for h in config.get("history") or []:
        size = 0
        if not h.get("empty_layer"):
            size = layers[i]["size"] if i < len(layers) else 0
            i += 1
        history.append([_instruction(h.get("created_by", "")), size])
    env = []
    for e in cfg.get("Env") or []:
        k, _, v = e.partition("=")
        env.append(f"{k}=••••••••" if SECRETISH.search(k) and v else e)
    hc = cfg.get("Healthcheck") or {}
    return {
        "labels": short,
        "created": config.get("created"),
        "history": history,
        "layers": [l["digest"] for l in layers],
        "runtime": {
            "cmd": " ".join(cfg.get("Cmd") or []), "entrypoint": " ".join(cfg.get("Entrypoint") or []),
            "workdir": cfg.get("WorkingDir") or "/", "user": cfg.get("User") or "root", "env": env,
            "ports": sorted((cfg.get("ExposedPorts") or {}).keys()), "volumes": sorted((cfg.get("Volumes") or {}).keys()),
            "healthcheck": " ".join(hc.get("Test") or []), "stopsignal": cfg.get("StopSignal") or "",
        },
    }


def scan_platform(st: Storage, digest: str, plat: str, osv, errors: list, where: str, images: list, ref: str, annotations=None) -> dict:
    """One platform of a tag: its manifest, config and layers as far as they are here."""
    key = plat + (f"@{osv}" if osv else "")
    n = node(key, plat, "platform", "oswin" if plat.startswith("windows") else "oslinux", sub=osv, offers=platform_runs(plat))
    m = st.json(digest)
    if m is None:
        n.update(size=0, offered=None, state="none", runs=[])
        return n
    blobs = [m.get("config", {}).get("digest")] + [l["digest"] for l in m.get("layers") or []]
    have = [d for d in blobs if d and st.size(d) is not None]
    n["offered"] = sum(l.get("size", 0) for l in m.get("layers") or []) + (m.get("config") or {}).get("size", 0)
    n["size"] = sum(st.size(d) for d in have) + st.size(digest)
    n["blobs"] = [digest] + have
    complete = len(have) == len(blobs)
    # a manifest and its config alone (an indexed image) is not a start of the download yet
    n["state"] = "full" if complete else "part" if set(have) - set(blobs[:1]) else "none"
    n["runs"] = platform_runs(plat) if complete else []
    config = st.json(m["config"]["digest"]) if m.get("config") and st.size(m["config"]["digest"]) is not None else None
    if config:
        info = image_info(st, m, config, annotations)
        n["info"] = {"image": info, "digest": digest}
        if complete:
            images.append({"ref": ref, "plat": plat, "layers": info["layers"], "node": n})
    elif complete:
        errors.append({"kind": "scan", "key": where, "title": "Unreadable image config", "message": f"{where} {plat}: config blob not readable"})
    return n


def scan_tag(st: Storage, repo: str, tag: str, digest: str, fetched: int, errors: list, images: list, refname: str) -> dict:
    n = node(tag, tag, "tag", "sell", fetched=fetched, lastName=f"{repo}:{tag}")
    n["info"] = {"digest": digest}
    where = f"{refname}:{tag}"
    m = st.json(digest)
    if m is None:
        errors.append({"kind": "scan", "key": where, "title": "Unreadable manifest", "message": f"The tag {where} points to a manifest blob that is missing ({digest[:19]}…). The next pull fetches it again."})
        n.update(children=[], size=0, state="none", runs=[])
        return n
    kids = []
    index = m.get("mediaType") in INDEX_TYPES or "manifests" in m
    if index:
        for e in m.get("manifests") or []:
            p = e.get("platform") or {}
            if p.get("os") in (None, "unknown"):
                continue                       # attestations
            kids.append(scan_platform(st, e["digest"], _platform_name(p), p.get("os.version"), errors, where, images, where, e.get("annotations")))
    else:
        cfg = st.json(m["config"]["digest"]) if m.get("config") else None
        plat = _platform_name(cfg) if cfg else "linux/amd64"
        kids.append(scan_platform(st, digest, plat, (cfg or {}).get("os.version"), errors, where, images, where))
    kids.sort(key=lambda k: (k["state"] == "none", k["name"]))
    n["children"] = kids
    # an index manifest is a blob of its own; a single manifest is already in its platform's size
    n["size"] = sum(k["size"] or 0 for k in kids) + ((st.size(digest) or 0) if index else 0)
    if index:
        n["blobs"] = [digest]
    cached = [k for k in kids if k["state"] == "full"]
    n["cached"], n["count"] = len(cached), len(kids)
    # a cached platform's details, else an indexed one's (its config is here, its layers not yet)
    seen = [k for k in cached if "image" in k["info"]] or [k for k in kids if "image" in k["info"]]
    if seen:
        n["info"]["image"] = seen[0]["info"]["image"]
    return finish(n)


def scan_storage(root: Path, store, errors: list, images: list, prefix: str, own: bool) -> list:
    """The repositories of one registry, as nodes."""
    st = Storage(root, store)
    repos = []
    for name in st.repositories():
        refname = name if own else f"{prefix}/{name}"
        tags = st.tags(name)
        n = node(name, name, "repo", "inventory_2" if own else "deployed_code")
        n["children"] = [scan_tag(st, name, t, d, mt, errors, images, refname) for t, d, mt in tags]
        # same digest, several tags
        by_digest = {}
        for t, d, _ in tags:
            by_digest.setdefault(d, []).append(t)
        for t in n["children"]:
            t["info"]["alsoTags"] = [x for x in by_digest.get(t["info"]["digest"], []) if x != t["key"]]
        blobs = set()
        for t in n["children"]:
            blobs.update(t.pop("blobs", None) or [])
            for p in t["children"] or []:
                blobs.update(p.get("blobs") or [])
        n["size"] = sum(st.size(b) or 0 for b in blobs)
        n["blobset"] = blobs
        first = next((t["info"]["image"] for t in n["children"] if t["info"].get("image")), None)
        if first:
            n["desc"] = first["labels"].get("description") or first["labels"].get("title")
        repos.append(finish(n))
    for r in repos:
        for t in r["children"]:
            for p in t["children"] or []:
                p.pop("blobs", None)
    return repos, st


def link_images(images: list, repos: list) -> None:
    """Base images (the longest cached image whose layers start this one) and the reverse."""
    for im in images:
        best = None
        for other in images:
            ol = other["layers"]
            if 0 < len(ol) < len(im["layers"]) and im["layers"][:len(ol)] == ol and (best is None or len(ol) > len(best["layers"])):
                best = other
        info = im["node"]["info"]["image"]
        label = info["labels"].get("base.name")
        if label:
            info["base"] = {"name": label, "cached": any(o["ref"].endswith(_hub_ref(label)) for o in images), "how": "label"}
        elif best:
            info["base"] = {"name": best["ref"], "cached": True, "how": "layers"}
        else:
            info["base"] = {"name": "", "cached": False, "how": "none"}
        if best:
            built = best["node"]["info"]["image"].setdefault("builtOn", [])
            if im["ref"] not in built:
                built.append(im["ref"])
    # how many other repositories share blobs (layers) with each one
    sets = [(r, r.pop("blobset", set())) for r in repos]
    for r, mine in sets:
        r["info"]["shared"] = sum(1 for o, theirs in sets if o is not r and mine & theirs)


def _hub_ref(name: str) -> str:
    """debian:trixie-slim -> /library/debian:trixie-slim (how a Docker Hub base shows in our refs)."""
    repo = name.split(":")[0]
    if "/" not in repo:
        name = "library/" + name
    return "/" + name if ":" in name else "/" + name + ":latest"


def scan_registries(data: Path, store, errors: list, registries: dict):
    """The containers cache (one child per upstream) and our own images."""
    images, all_repos, regs = [], [], []
    for up, (_, upstream) in registries.items():
        root = data / "registry" / up
        if not root.is_dir():
            continue
        repos, st = scan_storage(root, store, errors, images, up, own=False)
        reg = node(up, up, "registry", "dns", info={"upstream": upstream, "repos": len(repos)})
        reg["children"] = repos
        reg["size"] = st.total()
        regs.append(finish(reg))
        all_repos += repos
    local_repos, local_st = [], None
    if (data / "registry" / "local").is_dir():
        local_repos, local_st = scan_storage(data / "registry" / "local", store, errors, images, "local", own=True)
        all_repos += local_repos
    link_images(images, all_repos)
    containers = node("containers", "Images", "cache", "deployed_code", children=regs, size=sum(r["size"] for r in regs))
    local = node("local", "Local images", "cache", "inventory_2", children=local_repos, size=local_st.total() if local_st else 0)
    return finish(containers), finish(local)
