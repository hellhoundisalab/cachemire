"""Open problems (the warnings/errors glyph): a cache service down, scan errors, disk or LRU nearly
full. The same problem updates its row (first/last seen, count) instead of adding one, and resolves
by itself when its condition clears; resolved ones are kept 7 days. In memory: a restart starts
from what the next checks find.
"""
import time

KEEP_RESOLVED = 7 * 86400 * 1000


def now_ms() -> int:
    return int(time.time() * 1000)


class Problems:
    def __init__(self):
        self.open = {}         # id -> problem
        self.resolved = []
        self.changed = None    # set by main: called with True when something new arrived

    def report(self, pid: str, sev: str, kind: str, title: str, source: str, message: str = "", request: str = "", path=None, actions=("ack",), job=None) -> None:
        t = now_ms()
        p = self.open.get(pid)
        if p:
            fresh = p["ack"] or p["title"] != title
            p.update(last=t, title=title, message=message, request=request, sev=sev)
            if fresh:
                p["count"] += 1
                p["ack"] = False
                self._changed(True)
            return
        self.open[pid] = {"id": pid, "sev": sev, "kind": kind, "title": title, "source": source, "message": message,
                          "request": request, "path": path, "actions": list(actions), "first": t, "last": t, "count": 1, "ack": False, "job": job}
        self._changed(True)

    def clear(self, pid: str) -> None:
        p = self.open.pop(pid, None)
        if p:
            p["resolved"] = now_ms()
            self.resolved.insert(0, p)
            self._changed(False)

    def sync(self, prefix: str, current: dict) -> None:
        """Problems of one source (e.g. "scan:"): the ones in `current` stay or arrive, the rest resolve."""
        for pid in [k for k in self.open if k.startswith(prefix) and k not in current]:
            self.clear(pid)
        for pid, args in current.items():
            self.report(pid, **args)

    def ack(self, pid: str) -> bool:
        p = self.open.get(pid)
        if p:
            p["ack"] = True
            self._changed(False)
        return bool(p)

    def listing(self) -> dict:
        cutoff = now_ms() - KEEP_RESOLVED
        self.resolved = [p for p in self.resolved if p["resolved"] > cutoff]
        return {"open": [p for p in self.open.values() if not p["ack"]], "resolved": self.resolved[:100]}

    def _changed(self, new: bool) -> None:
        if self.changed:
            self.changed(new)
