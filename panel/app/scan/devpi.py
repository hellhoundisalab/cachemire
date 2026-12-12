"""Python packages: the files devpi keeps (devpi/server/+files/root/<index>/...), read from disk.

The index list and each mirror's requested projects come from devpi's own JSON (GET /root and
/root/<index>: local, because the mirrors have mirror_no_project_list). Never a project's JSON page
on a mirror: that refreshes it from PyPI. METADATA is read out of the wheel (a zip) or PKG-INFO out
of the sdist, once per file.
"""
import email.parser
import os
import re
import tarfile
import zipfile
from pathlib import Path

from ..catalog.model import finish, node, normalize, parse_dist, version_key, wheel_runs

PAGES = {"pypi": "https://pypi.org"}


def read_metadata(path: Path) -> dict:
    """Core metadata of a wheel or sdist ({} when unreadable)."""
    raw = None
    try:
        if path.name.endswith(".whl"):
            with zipfile.ZipFile(path) as z:
                name = next((n for n in z.namelist() if n.endswith(".dist-info/METADATA")), None)
                raw = z.read(name) if name else None
        elif path.name.endswith((".tar.gz", ".tar.bz2")):
            with tarfile.open(path, "r:*") as t:
                for m in t:
                    if m.isfile() and m.name.count("/") == 1 and m.name.endswith("/PKG-INFO"):
                        raw = t.extractfile(m).read()
                        break
        elif path.name.endswith(".zip"):
            with zipfile.ZipFile(path) as z:
                name = next((n for n in z.namelist() if n.count("/") == 1 and n.endswith("/PKG-INFO")), None)
                raw = z.read(name) if name else None
    except (OSError, zipfile.BadZipFile, tarfile.TarError, EOFError):
        return {}
    if not raw:
        return {}
    msg = email.parser.BytesParser().parsebytes(raw, headersonly=True)
    # non-ASCII values come back as email.header.Header objects
    one = lambda k: str(msg.get(k) or "").strip()
    many = lambda k: [str(v) for v in msg.get_all(k) or []]
    lic = one("License-Expression")
    if not lic:
        short = one("License")
        lic = short if short and "\n" not in short and len(short) < 60 else ""
    if not lic:
        for c in many("Classifier"):
            if c.startswith("License ::"):
                lic = c.split("::")[-1].strip()
    urls = {}
    for u in many("Project-URL"):
        k, _, v = u.partition(",")
        if v.strip():
            urls[k.strip()] = v.strip()
    if one("Home-page") and "Homepage" not in urls:
        urls["Homepage"] = one("Home-page")
    return {
        "summary": one("Summary"),
        "license": lic,
        "requiresPython": one("Requires-Python"),
        "author": (one("Author") or one("Author-email") or one("Maintainer")).split("<")[0].strip().strip('"'),
        "urls": urls,
        "requires": many("Requires-Dist"),
    }


def _req_name(req: str) -> str:
    m = re.match(r"\s*([A-Za-z0-9][A-Za-z0-9._-]*)", req)
    return normalize(m.group(1)) if m else ""


def scan_devpi(data: Path, store, errors: list, devpi_json) -> dict:
    """The Python cache: one child per index, projects, versions, files."""
    root = data / "devpi" / "server" / "+files" / "root"
    indexes = {}
    if devpi_json:
        for name, ix in devpi_json.items():
            indexes[name] = {"upstream": ix.get("mirror_url", ""), "requested": ix.get("projects") or []}
    if root.is_dir():
        for name in os.listdir(root):
            if (root / name).is_dir():
                indexes.setdefault(name, {"upstream": "", "requested": []})

    # files per index, grouped by project
    found = {}
    for ix in indexes:
        projects = {}
        for dirpath, _, files in os.walk(root / ix):
            for f in files:
                d = parse_dist(f)
                if not d:
                    continue
                p = Path(dirpath) / f
                try:
                    s = p.stat()
                except OSError:
                    continue
                d.update(file=f, path=p, size=s.st_size, fetched=int(s.st_mtime * 1000), mtime=s.st_mtime,
                         rel=p.relative_to(root / ix).as_posix())
                projects.setdefault(normalize(d["project"]), []).append(d)
        found[ix] = projects
    present = {p for projects in found.values() for p in projects}

    children = []
    for ix in sorted(indexes, key=lambda x: (x != "pypi", x)):
        meta = indexes[ix]
        projects = found.get(ix, {})
        shown = {normalize(r): r for r in meta["requested"]}
        nodes = []
        for key, files in projects.items():
            nodes.append(project_node(key, shown.get(key) or files[0]["project"], files, store, present))
        # requested from this mirror, but no file was ever downloaded
        for key, name in shown.items():
            if key not in projects:
                nodes.append(node(key, name, "project", "package", children=[], size=0, state="none", runs=[], desc="requested, no file cached"))
        nodes.sort(key=lambda n: -(n["size"] or 0))
        page = PAGES.get(ix, "https://pytorch.org/get-started/locally/" if ix.startswith("pytorch") else "")
        n = node(ix, ix, "index", "dns", children=nodes,
                 info={"upstream": meta["upstream"], "page": page, "files": sum(len(f) for f in projects.values())})
        children.append(finish(n))

    # who needs whom, among cached projects
    by_key = {p["key"]: p for ix in children for p in ix["children"]}
    for p in by_key.values():
        for req, cached in p["info"].get("deps", []):
            other = by_key.get(_req_name(req))
            if other and cached:
                needed = other["info"].setdefault("neededBy", [])
                if p["name"] not in needed:
                    needed.append(p["name"])
    store.commit()
    total = 0
    for dirpath, _, files in os.walk(data / "devpi"):
        for f in files:
            try:
                total += os.stat(os.path.join(dirpath, f)).st_size
            except OSError:
                pass
    return finish(node("python", "Python", "cache", "data_object", children=children, size=total))


def project_node(key: str, name: str, files: list, store, present: set) -> dict:
    versions = {}
    for d in files:
        versions.setdefault(d["version"], []).append(d)
    vnodes = []
    for v in sorted(versions, key=version_key, reverse=True):
        fl = sorted(versions[v], key=lambda d: d["file"])
        # one file per version is enough for its metadata; prefer a wheel
        src = next((d for d in fl if d["kind"] == "wheel"), fl[0])
        md = store.memo("meta:" + str(src["path"]), f'{src["size"]}:{src["mtime"]}', lambda p=src["path"]: read_metadata(p))
        deps = [[r, _req_name(r) in present] for r in md.get("requires", [])]
        fnodes = [node(d["file"], d["file"], "file", "draft", size=d["size"], state="full", runs=wheel_runs(d), fetched=d["fetched"],
                       dist={k: d[k] for k in ("py", "abi", "plat", "kind")}, rel=d["rel"]) for d in fl]
        info = {k: md.get(k) for k in ("summary", "license", "requiresPython", "author", "urls") if md.get(k)}
        info["deps"] = deps
        vnodes.append(finish(node(v, v, "version", "tag", children=fnodes, info=info, desc=md.get("summary") or "", lastName=f"{name} {v}")))
    latest = vnodes[0]["info"] if vnodes else {}
    n = node(key, name, "project", "package", children=vnodes, info=dict(latest), desc=latest.get("summary", ""))
    return finish(n)
