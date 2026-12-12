"""Other clients' downloads in flight: files growing in the caches right now.

  registry   repositories/<name>/_uploads/<id>/data   a layer the proxy is fetching for someone
  Olah       files/.../resolve/<rev>/<file>/blocks/    blocks written in the last seconds

No total is known there, so the page shows bytes and speed only. Reads directory listings, every
few seconds, and only while someone has the page open.
"""
import os
import time
from pathlib import Path

RECENT = 15          # seconds: a block written this recently means the file is still arriving


class Others:
    def __init__(self, data: Path):
        self.data = data
        self.seen = {}       # key -> (time, bytes, speed)
        self.items = []

    def poll(self, tree, busy_names: set) -> list:
        now = time.time()
        found = {}
        if tree:
            for cache in tree["children"]:
                if cache["key"] == "containers":
                    for reg in cache["children"] or []:
                        self._uploads(self.data / "registry" / reg["key"], reg["key"], [r["key"] for r in reg["children"] or []], found, busy_names)
                elif cache["key"] == "local":
                    self._uploads(self.data / "registry" / "local", "local", [r["key"] for r in cache["children"] or []], found, busy_names)
        self._olah(found, busy_names, now)
        out = []
        for key, (title, where, cache, size) in found.items():
            t0, b0, speed = self.seen.get(key, (now, size, 0.0))
            inst = (size - b0) / (now - t0) if now > t0 else 0
            speed = inst if not speed else 0.5 * inst + 0.5 * speed
            self.seen[key] = (now, size, speed)
            out.append({"id": key, "title": title, "where": where, "cache": cache, "done": size, "speed": round(max(0, speed))})
        for key in [k for k in self.seen if k not in found]:
            del self.seen[key]
        self.items = out
        return out

    def _uploads(self, root: Path, up: str, repos: list, found: dict, busy: set) -> None:
        base = root / "docker" / "registry" / "v2" / "repositories"
        for repo in repos:
            if repo in busy:
                continue
            up_dir = base / repo / "_uploads"
            try:
                ids = os.listdir(up_dir)
            except OSError:
                continue
            for i in ids:
                try:
                    size = os.stat(up_dir / i / "data").st_size
                except OSError:
                    continue
                found[f"reg:{up}:{repo}:{i}"] = (f"{up}/{repo} · a layer", f"registry/{up} · _uploads", "local" if up == "local" else "containers", size)

    def _olah(self, found: dict, busy: set, now: float) -> None:
        base = self.data / "olah" / "repos" / "files"
        if not base.is_dir():
            return
        for dirpath, dirnames, files in os.walk(base):
            if os.path.basename(dirpath) != "blocks":
                continue
            dirnames[:] = []
            newest, total = 0, 0
            for f in files:
                try:
                    s = os.stat(os.path.join(dirpath, f))
                except OSError:
                    continue
                total += s.st_size
                newest = max(newest, s.st_mtime)
            if now - newest > RECENT:
                continue
            rel = Path(dirpath).parent.relative_to(base).as_posix()          # models/org/repo/resolve/<sha>/<file>
            parts = rel.split("/")
            if "resolve" not in parts:
                continue
            k = parts.index("resolve")
            repo, file = "/".join(parts[1:k]), "/".join(parts[k + 2:])
            if file in busy or f"{repo}/{file}" in busy:
                continue
            found[f"hf:{rel}"] = (f"{repo} · {file}", "olah · blocks arriving", "hf", total)
