"""Jobs: every action (prefetch, import, delete, rescan) is a job in SQLite with its progress.

Two run at a time (the NAS and the VPN link are the bottleneck); the rest queue in their order,
which the page can change. A stalled job (no bytes for 2 minutes) keeps running, does not hold a
slot, and shows Retry; bytes flowing again make it running again. Progress goes out over SSE about
twice a second while anything is active. A restart marks running jobs failed ("panel restarted").
"""
import asyncio
import json
import logging
import time

log = logging.getLogger("panel.jobs")

SLOTS = 2
STALL_AFTER = 120          # seconds without a byte
KEEP_DONE = 30 * 60 * 1000  # done/failed jobs stay in the activity view this long (ms)


def now_ms() -> int:
    return int(time.time() * 1000)


class Cancelled(Exception):
    pass


class Item:
    """One file or layer of a job, with its own bar."""

    def __init__(self, job, name: str, total=None):
        self.job, self.name, self.total, self.done = job, name, total, 0

    def add(self, n: int) -> None:
        self.done += n
        self.job.moved()

    def finish(self) -> None:
        if self.total is None or self.done > self.total:
            self.total = self.done
        self.job.moved()

    def view(self) -> dict:
        return {"name": self.name, "total": self.total, "done": self.done}


class Job:
    def __init__(self, id_: int, kind: str, params: dict, title: str, cache: str, path, order: float):
        self.id, self.kind, self.params, self.title, self.cache, self.path = id_, kind, params, title, cache, path
        self.state = "queued"
        self.order = order
        self.items = []
        self.unit = "bytes"
        self.proxy = params.get("proxy") or "direct"
        self.created = now_ms()
        self.started = self.ended = None
        self.error = ""
        self.note = ""
        self.lines = []
        self.last_byte = time.time()
        self.speed = 0.0
        self.hist = []
        self._mark = (time.time(), 0)
        self.task = None
        self.dismissed = False
        self.on_listed = None

    # ---------- for the runners ----------

    def item(self, name: str, total=None) -> Item:
        it = Item(self, name, total)
        self.items.append(it)
        return it

    def moved(self) -> None:
        self.last_byte = time.time()
        if self.state == "stalled":
            self.state = "running"

    def listed(self) -> None:
        """What the job fetches is known to its cache now (manifests, simple pages, repo info):
        a rescan puts its card in the tree while the download goes on."""
        if self.on_listed:
            self.on_listed()

    def log(self, line: str) -> None:
        self.lines.append(time.strftime("%H:%M:%S ") + line)
        del self.lines[:-200]

    # ---------- numbers ----------

    def done(self) -> int:
        return sum(i.done for i in self.items)

    def total(self):
        known = [i.total for i in self.items if i.total is not None]
        return sum(known) if known else None

    def tick(self) -> None:
        """Speed over the last half second, kept for the sparkline."""
        t, d = time.time(), self.done()
        t0, d0 = self._mark
        if t - t0 >= 0.4:
            inst = max(0.0, (d - d0) / (t - t0))
            self.speed = inst if self.speed == 0 else 0.6 * inst + 0.4 * self.speed
            self._mark = (t, d)
            if self.state in ("running", "stalled"):
                self.hist.append(round(self.speed))
                del self.hist[:-120]

    def view(self, full: bool = False) -> dict:
        v = {"id": self.id, "kind": self.kind, "state": self.state, "title": self.title, "cache": self.cache, "path": self.path,
             "unit": self.unit, "proxy": self.proxy, "created": self.created, "started": self.started, "ended": self.ended,
             "done": self.done(), "total": self.total(), "speed": round(self.speed), "error": self.error, "note": self.note,
             "order": self.order, "stalledFor": round(time.time() - self.last_byte) if self.state == "stalled" else 0,
             "hist": self.hist[-60:], "files": [i.view() for i in self.items[:400]], "only": self.params.get("only") or ""}
        if full:
            v["log"] = self.lines[-80:]
            v["params"] = {k: x for k, x in self.params.items() if k not in ("upload",)}
        return v


class Jobs:
    def __init__(self, store, emit, problems, runners: dict, after=None, allowed=None):
        self.allowed = allowed
        self.store, self.emit, self.problems, self.runners, self.after = store, emit, problems, runners, after
        self.route = None          # job -> the proxy (or group) that carries its downloads
        self.jobs = {}
        self.wake = asyncio.Event()
        with store.lock:
            store.db.executescript("""
                CREATE TABLE IF NOT EXISTS jobs (id INTEGER PRIMARY KEY AUTOINCREMENT, kind TEXT, state TEXT, title TEXT, cache TEXT,
                    path TEXT, params TEXT, created INTEGER, started INTEGER, ended INTEGER, done INTEGER, total INTEGER, error TEXT, log TEXT);
            """)
            # a restart ends what was running
            store.db.execute("UPDATE jobs SET state = 'failed', error = 'panel restarted', ended = ? WHERE state IN ('running', 'stalled')", (now_ms(),))
            rows = store.db.execute("SELECT id, kind, title, cache, path, params, created, state FROM jobs WHERE state = 'queued' ORDER BY id").fetchall()
            store.db.commit()
        for i, (id_, kind, title, cache, path, params, created, _) in enumerate(rows):
            j = Job(id_, kind, json.loads(params), title, cache, json.loads(path) if path else None, i)
            j.created = created
            self.jobs[id_] = j

    # ---------- the page's actions ----------

    def submit(self, kind: str, params: dict, title: str, cache: str = "", path=None, first: bool = False) -> Job:
        if self.allowed and not self.allowed(kind):
            raise ValueError("read-only storage")
        if kind not in self.runners:
            raise ValueError(f"unknown job kind {kind}")
        with self.store.lock:
            cur = self.store.db.execute("INSERT INTO jobs (kind, state, title, cache, path, params, created) VALUES (?, 'queued', ?, ?, ?, ?, ?)",
                                        (kind, title, cache, json.dumps(path) if path else None, json.dumps(params), now_ms()))
            self.store.db.commit()
        orders = [j.order for j in self.jobs.values() if j.state == "queued"]
        order = (min(orders) - 1 if orders else 0) if first else (max(orders) + 1 if orders else 0)
        j = Job(cur.lastrowid, kind, params, title, cache, path, order)
        self.jobs[j.id] = j
        log.info("job %d queued: %s", j.id, title)
        self.changed(j)
        self.wake.set()
        return j

    def cancel(self, jid: int) -> bool:
        j = self.jobs.get(jid)
        if not j or j.state not in ("queued", "running", "stalled"):
            return False
        if j.task and not j.task.done():
            j.task.cancel()
        else:
            self._end(j, "cancelled")
        return True

    def retry(self, jid: int):
        j = self.jobs.get(jid) or self._load(jid)
        if not j or j.state in ("queued", "running") or (self.allowed and not self.allowed(j.kind)):
            return None
        if j.kind == 'export-s3' or (j.kind == 'delete' and j.params.get('what') == 'olah'):
            validate = getattr(self, 'validate_export' if j.kind == 'export-s3' else 'validate_olah_delete', None)
            if not validate:
                return None
            try:
                validate(j.params)
            except (OSError, ValueError, TypeError, KeyError):
                return None
        if j.task and not j.task.done():
            j.task.cancel()
        self.problems.clear(f"job:{jid}")
        self.problems.clear(f"stall:{jid}")
        j.dismissed = True
        return self.submit(j.kind, j.params, j.title, j.cache, j.path, first=True)

    def dismiss(self, jid: int) -> bool:
        j = self.jobs.get(jid)
        if not j:
            return False
        j.dismissed = True
        self.problems.ack(f"job:{jid}")
        self.emit("jobs", {"changed": jid})
        return True

    def reorder(self, ids: list) -> None:
        for i, jid in enumerate(ids):
            j = self.jobs.get(jid)
            if j and j.state == "queued":
                j.order = i
        self.emit("jobs", {"changed": None})

    def to_top(self, jid: int) -> None:
        j = self.jobs.get(jid)
        if j and j.state == "queued":
            j.order = min(x.order for x in self.jobs.values() if x.state == "queued") - 1
            self.emit("jobs", {"changed": jid})

    # ---------- views ----------

    def active(self) -> list:
        """Running, stalled, queued, and what ended in the last 30 minutes (failed until dismissed)."""
        cutoff = now_ms() - KEEP_DONE
        out = []
        for j in self.jobs.values():
            if j.dismissed and j.state not in ("running", "stalled", "queued"):
                continue
            if j.state in ("done", "cancelled") and (j.ended or 0) < cutoff:
                continue
            out.append(j.view())
        return sorted(out, key=lambda v: (v["state"] != "running" and v["state"] != "stalled", v["order"] if v["state"] == "queued" else -v["id"]))

    def history(self, limit: int = 100) -> list:
        with self.store.lock:
            rows = self.store.db.execute("SELECT id, kind, state, title, cache, path, created, started, ended, done, total, error FROM jobs ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
        out = []
        for r in rows:
            live = self.jobs.get(r[0])
            if live:
                out.append(live.view())
                continue
            out.append({"id": r[0], "kind": r[1], "state": r[2], "title": r[3], "cache": r[4], "path": json.loads(r[5]) if r[5] else None,
                        "created": r[6], "started": r[7], "ended": r[8], "done": r[9] or 0, "total": r[10], "error": r[11] or "", "files": [], "hist": []})
        return out

    def get(self, jid: int):
        j = self.jobs.get(jid) or self._load(jid)
        return j.view(full=True) if j else None

    def _load(self, jid: int):
        with self.store.lock:
            r = self.store.db.execute("SELECT id, kind, title, cache, path, params, created, started, ended, state, error, log, done, total FROM jobs WHERE id = ?", (jid,)).fetchone()
        if not r:
            return None
        j = Job(r[0], r[1], json.loads(r[5]), r[2], r[3], json.loads(r[4]) if r[4] else None, 0)
        j.created, j.started, j.ended, j.state, j.error = r[6], r[7], r[8], r[9], r[10] or ""
        j.lines = json.loads(r[11]) if r[11] else []
        it = j.item("total", r[13])
        it.done = r[12] or 0
        return j

    # ---------- running ----------

    def changed(self, j: Job) -> None:
        self.emit("jobs", {"changed": j.id, "state": j.state})

    def _save(self, j: Job) -> None:
        with self.store.lock:
            self.store.db.execute("UPDATE jobs SET state = ?, started = ?, ended = ?, done = ?, total = ?, error = ?, log = ? WHERE id = ?",
                                  (j.state, j.started, j.ended, j.done(), j.total(), j.error, json.dumps(j.lines[-80:]), j.id))
            self.store.db.commit()

    def _end(self, j: Job, state: str, error: str = "") -> None:
        j.state, j.ended, j.error = state, now_ms(), error
        j.speed = 0
        self._save(j)
        log.info("job %d %s%s", j.id, state, f": {error}" if error else "")
        if state == "failed":
            self.problems.report(f"job:{j.id}", "error", "Job failed", f"{j.title}: {error}"[:160], f"job · {j.cache or j.kind}",
                                 message=error, request="\n".join(j.lines[-6:]), path=j.path, actions=("retry", "open", "ack"), job=j.id)
        self.problems.clear(f"stall:{j.id}")
        self.changed(j)
        if self.after and state == "done":
            self.after(j)

    async def _run(self, j: Job) -> None:
        j.state, j.started = "running", now_ms()
        if self.route:
            try:
                j.proxy = self.route(j) or j.proxy
            except Exception:
                pass
        j.last_byte = time.time()
        j.on_listed = (lambda: self.after(j)) if self.after else None
        self._save(j)
        self.changed(j)
        try:
            if self.allowed and not self.allowed(j.kind):
                raise ValueError("read-only storage")
            await self.runners[j.kind](j)
        except asyncio.CancelledError:
            self._end(j, "cancelled")
            return
        except Exception as e:                                  # a job's failure is the job's, not the panel's
            log.exception("job %d failed", j.id)
            j.log(f"failed: {e}")
            self._end(j, "failed", str(e) or type(e).__name__)
            return
        self._end(j, "done")

    async def scheduler(self) -> None:
        while True:
            busy = [j for j in self.jobs.values() if j.state == "running"]
            queued = sorted((j for j in self.jobs.values() if j.state == "queued"), key=lambda j: j.order)
            active_hf = [j for j in self.jobs.values() if j.cache == "hf" and j.state in ("running", "stalled")]
            for j in queued:
                if len(busy) >= SLOTS:
                    break
                # Deletion stops Olah. Keep it exclusive even if a download has stalled.
                if j.cache == "hf":
                    if any(j.kind == "delete" or other.kind == "delete" for other in active_hf):
                        continue
                    active_hf.append(j)
                j.task = asyncio.create_task(self._run(j))
                busy.append(j)
            self.wake.clear()
            try:
                await asyncio.wait_for(self.wake.wait(), timeout=1)
            except asyncio.TimeoutError:
                pass

    async def ticker(self, others) -> None:
        """Speeds, stalls and the progress event, twice a second while anything moves."""
        while True:
            await asyncio.sleep(0.5)
            live = [j for j in self.jobs.values() if j.state in ("running", "stalled")]
            for j in live:
                j.tick()
                if j.state == "running" and j.unit == "bytes" and time.time() - j.last_byte > STALL_AFTER:
                    j.state = "stalled"
                    j.log(f"no bytes for {STALL_AFTER} s")
                    self.problems.report(f"stall:{j.id}", "warning", "Download stalled", f"{j.title}: stalled", f"job · {j.cache}",
                                         message="No bytes received for 2 minutes. Retry the download.",
                                         path=j.path, actions=("retry", "open", "ack"), job=j.id)
                    self.changed(j)
                    self.wake.set()
            o = others()
            if live or o:
                self.emit("progress", {"jobs": [j.view() for j in live], "others": o})
