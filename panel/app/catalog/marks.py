"""Pins and notes on tree items (a repository, tag, project, version, Hugging Face repo).

A pin keeps an item: deleting it, something under it or something holding it is refused, and a
pinned Hugging Face repo is re-touched every 6 hours so Olah's LRU never picks it (Olah orders by
the mtime of each file's meta.lock, else meta.bin). A note is free text ("for the OCR experiment").
"""
import os
import time
from pathlib import Path

SEP = "\t"
TYPES = {"repo", "tag", "project", "version", "hfrepo", "rev", "registry", "index", "org"}


class Marks:
    def __init__(self, store, data: Path):
        self.store, self.data = store, data
        with store.lock:
            store.db.execute("CREATE TABLE IF NOT EXISTS marks (key TEXT PRIMARY KEY, pinned INTEGER, note TEXT, updated INTEGER)")
            store.db.commit()

    def all(self) -> dict:
        with self.store.lock:
            rows = self.store.db.execute("SELECT key, pinned, note, updated FROM marks").fetchall()
        return {k: {"pinned": bool(p), "note": n or "", "updated": u} for k, p, n, u in rows}

    def get(self, path: list) -> dict:
        return self.all().get(SEP.join(path)) or {"pinned": False, "note": "", "updated": None}

    def set(self, path: list, pinned=None, note=None) -> dict:
        if len(path) < 2:
            raise ValueError("pin or note an item, not a cache")
        cur = self.get(path)
        pinned = cur["pinned"] if pinned is None else bool(pinned)
        note = cur["note"] if note is None else str(note).strip()[:2000]
        key = SEP.join(path)
        with self.store.lock:
            if not pinned and not note:
                self.store.db.execute("DELETE FROM marks WHERE key = ?", (key,))
            else:
                self.store.db.execute("INSERT OR REPLACE INTO marks (key, pinned, note, updated) VALUES (?, ?, ?, ?)",
                                      (key, int(pinned), note, int(time.time() * 1000)))
            self.store.db.commit()
        return {"pinned": pinned, "note": note}

    def blocking(self, path: list):
        """The pinned item a delete of path would touch (itself, above or below it), or None."""
        key = SEP.join(path)
        for k, m in self.all().items():
            if m["pinned"] and (k == key or k.startswith(key + SEP) or key.startswith(k + SEP)):
                return k.split(SEP)
        return None

    def annotate(self, tree: dict) -> None:
        """pinned / note on the nodes (flags for the rows)."""
        marks = self.all()

        def walk(n, path):
            m = marks.get(SEP.join(path)) if path else None
            n["pinned"] = bool(m and m["pinned"])
            n["note"] = (m or {}).get("note", "")
            for c in n["children"] or []:
                walk(c, path + [c["key"]])
        walk(tree, [])

    def touch_pinned_hf(self, tree: dict) -> int:
        """Olah's LRU access marker on every cached file of pinned Hugging Face repos (and of the
        repos under a pinned organisation). Returns how many files were touched."""
        from ..catalog.model import find
        n = 0
        for key, m in self.all().items():
            path = key.split(SEP)
            if not m["pinned"] or path[0] != "hf" or len(path) < 2:
                continue
            node = find(tree, path) if tree else None
            if not node:
                continue
            repos = [node] if node["type"] == "hfrepo" else [c for c in node["children"] or [] if c["type"] == "hfrepo"] if node["type"] == "org" else []
            if node["type"] in ("rev", "hffile"):
                repos = [find(tree, path[:3])]
            for r in repos:
                kind = r["info"].get("kind", "models")
                base = self.data / "olah" / "repos" / "files" / kind / r["repoId"] / "resolve"
                for dirpath, _, files in os.walk(base):
                    if "meta.bin" in files:
                        marker = Path(dirpath) / ("meta.lock" if "meta.lock" in files else "meta.bin")
                        try:
                            os.utime(marker, None)
                            n += 1
                        except OSError:
                            pass
        return n
