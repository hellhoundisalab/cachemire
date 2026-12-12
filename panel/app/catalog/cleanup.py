"""What could go (the Cleanup section), from the last scan, the usage counts and the pins.
Nothing is deleted here: each finding links to its item, whose delete shows what it frees.

  unused       cached a while ago and not used since (90 days, or since counting started)
  twice        the same image (platform manifest) under two upstreams: two copies on disk
  oldtags      a repository's other tags, not used in 30 days
  nomachine    files and platforms none of the configured machines runs (macOS x86 wheels, s390x images)
  pickles      pickle weights next to safetensors in the same Hugging Face revision
  oldrevs      Hugging Face revisions other than main
  partial      downloads that stopped half way, a week or more ago
"""
import time

DAY = 86400 * 1000
GROUPS = {
    "unused": ("Not used", "history", "Cached, and not pulled, installed or downloaded since"),
    "twice": ("Cached twice", "copy", "The same image under two upstreams: two copies on disk (the same digest)"),
    "oldtags": ("Older tags", "sell", "A repository's other tags, not used in 30 days (they share layers: the delete preview says what goes)"),
    "nomachine": ("No configured machine runs it", "desktop_windows", "Files and platforms for none of the configured machines (PC, Linux servers, Mac arm64)"),
    "pickles": ("Pickle weights next to safetensors", "warn", "The same weights twice: the safetensors file is enough, and pickles can run code"),
    "oldrevs": ("Old Hugging Face revisions", "commit", "Revisions other than main"),
    "partial": ("Half-finished downloads", "st_part", "A platform or file only partly here, and nothing has added to it for a week"),
}


def findings(tree: dict, since, pinned, now=None) -> dict:
    """{groups: [{key, title, glyph, why, total, items: [{path, name, sub, size, used, fetched}]}], window}"""
    now = now or int(time.time() * 1000)
    out = {k: [] for k in GROUPS}
    counted = (now - since) // DAY if since else 0
    window = min(90, counted)

    def kept(path):
        return any(tuple(path[:i]) in pinned for i in range(2, len(path) + 1))

    def add(group, path, n, sub, size):
        if size and not kept(path):
            out[group].append({"path": path, "name": n.get("repoId") or n["name"], "sub": sub, "size": size,
                               "used": n.get("used"), "fetched": n.get("fetched")})

    digests = {}

    def walk(n, path):
        t = n["type"]
        old = n.get("fetched") and n["fetched"] < now - window * DAY
        if window >= 7 and t in ("tag", "version", "hfrepo") and old and (not n.get("used") or n["used"] < now - window * DAY):
            add("unused", path, n, f"{path[1]} · cached {_ago(now, n['fetched'])}, not used in {window} days", n["size"] or 0)
        if t == "repo" and path[0] == "containers":
            tags = sorted(n["children"] or [], key=lambda c: max(c.get("used") or 0, c.get("fetched") or 0), reverse=True)
            for c in tags[1:]:
                if not c.get("used") or c["used"] < now - 30 * DAY:
                    add("oldtags", path + [c["key"]], c, f"{path[1]}/{n['name']} · newest is {tags[0]['name']}", c["size"] or 0)
        if t == "platform" and n["state"] == "full":
            if path[0] == "containers" and (n["info"] or {}).get("digest"):
                digests.setdefault(n["info"]["digest"], []).append((path, n))
            if not n.get("offers"):
                add("nomachine", path, n, f"{path[2]}:{path[3]} · {n['name']}", n["size"] or 0)
        if t == "file" and n["state"] == "full" and not n.get("runs"):
            d = n.get("dist") or {}
            add("nomachine", path, n, f"{path[2]} {path[3]} · {d.get('plat', '')}", n["size"] or 0)
        if t == "rev":
            files = n["children"] or []
            if any(f["name"].endswith(".safetensors") and f["state"] == "full" for f in files):
                for f in files:
                    if f.get("pickle") and f["state"] == "full":
                        add("pickles", path + [f["key"]], f, f"{path[1]}/{path[2]} @ {n['name']} · {f['name']}", f["size"] or 0)
            if not n.get("main") and n["size"]:
                add("oldrevs", path, n, f"{path[1]}/{path[2]} @ {n['name']}", n["size"])
        # one platform or one file that stopped half way (a tag with only some platforms pulled, or a
        # repo with only some files, is how they are used, not unfinished)
        if t in ("platform", "hffile") and n["state"] == "part" and (n.get("fetched") or 0) < now - 7 * DAY:
            add("partial", path, n, " / ".join(path[1:-1]) + f" · {n['name']}", n["size"] or 0)
        for c in n["children"] or []:
            walk(c, path + [c["key"]])

    for c in tree["children"] or []:
        if c["key"] != "local":  # Not a refillable cache.
            walk(c, [c["key"]])
    for d, copies in digests.items():
        ups = {p[1] for p, _ in copies}
        if len(ups) > 1:
            for p, n in copies[1:]:
                add("twice", p, n, f"also in {', '.join(sorted(u for u in ups if u != p[1]))}", n["size"] or 0)
    groups = []
    for k, (title, glyph, why) in GROUPS.items():
        items = sorted(out[k], key=lambda i: -i["size"])
        if items:
            groups.append({"key": k, "title": title, "glyph": glyph, "why": why if k != "unused" else f"{why} ({window} days)",
                           "total": sum(i["size"] for i in items), "items": items[:300], "count": len(items)})
    return {"groups": groups, "window": window, "counted": counted}


def _ago(now: int, t: int) -> str:
    days = (now - t) // DAY
    return f"{days} days ago" if days >= 2 else "lately"
