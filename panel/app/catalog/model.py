"""The tree every view is cut from: plain dict nodes (what /api/children and /api/item return).

A node: key, name, type, glyph, acc (the cache's accent), size (bytes on disk), state (full | part |
none: cached, partly, known but not cached), runs (machines it fits: pc, linux, mac), flags, fetched
(ms, first cached), info (the detail fields), children (a list, or None for a leaf). Some types carry
a little more: platform (offered, offers), hffile (full, pickle), file (dist), rev (cached, count,
total), hfrepo (repoId).
"""
import re

ALL = ["pc", "linux", "mac"]

# what the client knows as accents (app.css) and glyphs (app.js ICONS)
ACC = {"containers": "ctr", "python": "py", "hf": "hf", "local": "own"}


def node(key, name, type_, glyph, **kw):
    n = {"key": str(key), "name": name, "type": type_, "glyph": glyph, "size": None, "state": None,
         "runs": None, "flags": [], "info": {}, "children": None}
    n.update(kw)
    return n


def platform_runs(p: str) -> list:
    """Machines a container platform runs on: a Mac needs arm64, Windows containers a Windows host."""
    if p == "linux/amd64":
        return ["pc", "linux"]
    if p.startswith("linux/arm64"):
        return ["mac"]
    if p.startswith("windows/amd64"):
        return ["pc"]
    return []


def parse_dist(filename: str):
    """A wheel or sdist file name: project, version, python/abi/platform tags (None if neither)."""
    if filename.endswith(".whl"):
        parts = filename[:-4].split("-")
        if len(parts) < 5:
            return None
        plat, abi, py = parts[-1], parts[-2], parts[-3]
        # an optional build tag sits between version and python tag
        rest = parts[:-3]
        if len(rest) >= 3 and rest[-1][:1].isdigit() and rest[-2][:1].isdigit():
            rest = rest[:-1]
        return {"project": "-".join(rest[:-1]), "version": rest[-1], "py": py, "abi": abi, "plat": plat, "kind": "wheel"}
    m = re.match(r"^(.+)-([^-]+)\.(tar\.gz|zip|tar\.bz2)$", filename)
    if not m:
        return None
    return {"project": m.group(1), "version": m.group(2), "py": "source", "abi": "", "plat": "source", "kind": "sdist"}


def wheel_runs(d: dict) -> list:
    """Machines a Python file fits, from its platform tag (a source file builds anywhere)."""
    if d["kind"] == "sdist" or d["plat"] == "any":
        return ALL.copy()
    plat, runs = d["plat"], []
    if "win_amd64" in plat:
        runs.append("pc")
    if "linux" in plat and "x86_64" in plat:
        runs.append("linux")
    if re.search(r"macosx_\d+_\d+_(arm64|universal2)", plat):
        runs.append("mac")
    return runs


def normalize(name: str) -> str:
    """PEP 503 project name."""
    return re.sub(r"[-_.]+", "-", name).lower()


def version_key(v: str):
    """Sorts versions well enough for display (newest first with reverse=True)."""
    out = []
    for part in re.split(r"[.+-]", v):
        out.append((0, int(part), "") if part.isdigit() else (1, 0, part))
    return out


def is_pickle(name: str) -> bool:
    """Formats that can run code when loaded."""
    return bool(re.search(r"\.(pt|pth|pkl|ckpt)$", name) or re.search(r"pytorch_model[^/]*\.bin$", name))


def is_nc(lic) -> bool:
    return bool(re.search(r"-nc|non-commercial|research", str(lic or ""), re.I))


def finish(n: dict) -> dict:
    """Size, "runs on" and state from the children where the scanner did not set them."""
    kids = n["children"] or []
    if n["size"] is None:
        n["size"] = sum(c["size"] or 0 for c in kids)
    if n["runs"] is None:
        seen = []
        for c in kids:
            for m in c.get("runs") or []:
                if m not in seen:
                    seen.append(m)
        n["runs"] = [m for m in ALL if m in seen]
    if n["state"] is None and kids:
        states = {c["state"] or "full" for c in kids}
        n["state"] = "full" if states == {"full"} else "none" if states == {"none"} else "part"
    if n.get("fetched") is None and kids:
        times = [c.get("fetched") for c in kids if c.get("fetched")]
        n["fetched"] = min(times) if times else None
    return n


def summary(n: dict) -> dict:
    """A node without its subtree: one row of a column."""
    s = {k: v for k, v in n.items() if k not in ("children", "info")}
    s["leaf"] = n["children"] is None
    s["n"] = len(n["children"] or [])
    return s


def subtree(n: dict, depth: int) -> dict:
    """A node with its details and its children down to depth (what a detail pane needs)."""
    out = {k: v for k, v in n.items() if k != "children"}
    out["leaf"] = n["children"] is None
    if n["children"] is not None:
        out["children"] = [subtree(c, depth - 1) if depth > 0 else summary(c) for c in n["children"]]
    return out


def find(root: dict, path: list):
    n = root
    for k in path:
        nxt = None
        for c in n["children"] or []:
            if c["key"] == k:
                nxt = c
                break
        if nxt is None:
            return None
        n = nxt
    return n


SEARCHABLE = {"registry", "index", "org", "repo", "tag", "project", "version", "hfrepo"}
RUNS_WORDS = {"mac": "mac", "pc": "pc", "windows": "pc", "linux": "linux", "nuc": "linux", "nas": "linux"}


def search(root: dict, q: str, limit: int = 60) -> list:
    """Names, tags, packages, models, licences, tasks, "runs on mac"; best first."""
    q = q.strip().lower()
    if not q:
        return []
    runs = None
    m = re.search(r"runs on (mac|pc|windows|linux|nuc|nas)", q)
    if m:
        runs = RUNS_WORDS[m.group(1)]
        q = q.replace(m.group(0), "").strip()
    words = q.split()
    hits = []

    def visit(n, path, cache):
        if n["type"] in SEARCHABLE:
            info = n["info"]
            hay = " ".join(str(x) for x in (
                n.get("repoId") or n["name"], f'{path[-2] if len(path) > 1 else ""}:{n["name"]}' if n["type"] == "tag" else "",
                n.get("desc"), info.get("license"), info.get("task"), info.get("library"), info.get("summary"), n["type"],
            ) if x).lower()
            if (not runs or runs in (n.get("runs") or [])) and all(w in hay for w in words):
                score = (2 if words and n["name"].lower().startswith(words[0]) else 0) \
                    + (1 if n["type"] in ("repo", "project", "hfrepo") else 0) - 0.1 * len(path)
                hits.append((score, n, path, cache))
        for c in n["children"] or []:
            visit(c, path + [c["key"]], cache or c["key"])

    for c in root["children"]:
        visit(c, [c["key"]], c["key"])
    hits.sort(key=lambda h: -h[0])
    out = []
    for _, n, path, cache in hits[:limit]:
        s = summary(n)
        s["path"] = path
        s["cache"] = cache
        s["parentName"] = find(root, path[:-1])["name"] if len(path) > 1 else ""
        out.append(s)
    return out
