"""Panel state, backend wiring and periodic workers."""
import asyncio
import logging
import shutil
import time

import httpx

from ..catalog import model
from ..catalog.details import Details
from ..catalog.marks import Marks
from ..catalog.security import Security
from ..catalog.usage import Usage
from ..config import Config
from ..installation.capabilities import can_op_read_only, load_installation_config
from ..network.egress import CACHE_UPSTREAM, UPSTREAMS, Egress, set_custom
from ..network.vpn import Vpn
from ..operations.actions import Actions
from ..operations.jobs import Jobs
from ..origins.accounts import Accounts
from ..origins.upstreams import Devpi, Upstreams, without_login
from ..registry import oci
from ..registry.pullthrough import PullThrough
from ..routes.auth import Auth
from ..runtime.docker import Docker
from ..runtime.problems import Problems, now_ms
from ..runtime.store import Store
from ..runtime.watcher import Others
from ..scan import scan_all

log = logging.getLogger("panel")


def mark_custom(tree: dict, ups: list) -> None:
    """Our own upstreams in the tree: their registry or index node says so (and whether it is on)."""
    by = {(u["kind"], u["name"]): u for u in ups}
    for cache, kind in (("containers", "registry"), ("python", "python")):
        c = model.find(tree, [cache])
        for n in (c or {}).get("children") or []:
            u = by.get((kind, n["key"]))
            if u:
                n["info"].update(custom=True, enabled=u["enabled"], upstream=u["url"])
                n["desc"] = "our upstream" + ("" if u["enabled"] else " · off")


class Panel:
    """What the running panel knows: the last scan, the health of each cache service, problems."""

    def __init__(self, cfg: Config):
        self.cfg = cfg
        self.store = Store(cfg.state / "panel.db")
        self.auth = Auth(cfg)
        self.problems = Problems()
        self.problems.changed = lambda new: self.emit("problems", {"new": new})
        self.scanned, self.tree = self.store.load_snapshot()
        self.took = None
        self.scanning = False
        self.scan_now = asyncio.Event()
        self.scan_lock = asyncio.Lock()
        self.health = {}
        self.listeners = set()
        self.docker = Docker(cfg.docker_url) if cfg.docker_url else None
        self.actions = Actions(self)
        self.jobs = Jobs(self.store, self.emit, self.problems, self.actions.runners(), after=self.job_done,
                         allowed=lambda kind: not cfg.panel_read_only or can_op_read_only("scan" if kind == "rescan" else "write"))
        self.others = Others(cfg.data)
        self.egress = Egress(cfg, self.store, self.problems, self.emit)
        self.egress.ensure_file()
        self.egress.vpn = Vpn(cfg, self.docker)
        self.jobs.validate_olah_delete = self.actions.validate_olah_job
        self.jobs.route = self.job_route
        self.accounts = Accounts(cfg, self.store, self.egress.vault, self.docker)
        self.accounts.write_files()
        self.usage = Usage(cfg, self.store)
        self.marks = Marks(self.store, cfg.data)
        self.security = Security(cfg, self.store)
        self.details = Details(cfg, self.store, hf_token=lambda: self.accounts.token("hf"))
        self.upstreams = Upstreams(cfg, self.store, self.egress.vault, Devpi(cfg.devpi_url, cfg.devpi_password))
        self.upstreams.changed = self.upstreams_changed
        self.pull = PullThrough(cfg.data, self.upstreams)
        self.upstreams_changed(rescan=False)
        
        # Lazy initialize export components only when enabled
        self.export_builder = None
        self.scoped_bucket_gateway = None
        
        if self.cfg.export_enabled:
            from ..export import ExportBuilder, ScopedBucketGateway
            if cfg.export_mode == 's3':
                from ..export.s3_client import ExternalExports
                self.export_builder = ExternalExports(cfg)
                self.jobs.validate_export = lambda params: self.export_builder.validate_job(cfg, params)
            else:
                self.export_builder = ExportBuilder(cfg.export_root)
                self.scoped_bucket_gateway = ScopedBucketGateway(str(self.export_builder.buckets))
                self.jobs.validate_export = lambda params: self.export_builder.prepare(cfg, params, creating=True)

    def upstreams_changed(self, rescan: bool = True) -> None:
        """A custom upstream came, went or changed: prefetch, the egress targets, the tree."""
        oci.CUSTOM.clear()
        oci.CUSTOM.update({n: self.cfg.pull_url for n in self.upstreams.names("registry", enabled_only=True)})
        self.usage.registries = tuple(self.upstreams.names("registry"))
        self.details.custom = {n: self.cfg.pull_url for n in self.upstreams.names("registry", enabled_only=True)}
        set_custom(self.upstreams.hosts())
        if rescan:
            self.scan_now.set()
            if self.egress.enabled and any(r["kind"] == "upstream" for r in self.egress.rules()):
                asyncio.create_task(self._reapply())

    async def _reapply(self) -> None:
        try:
            await self.egress.apply()
        except Exception as e:                     # shown on the proxies page; the old config stays
            log.warning("egress re-apply after an upstream change: %s", e)

    def registries(self) -> dict:
        """The built-in registry upstreams and the custom ones (folder -> (served by, upstream))."""
        out = dict(self.cfg.registries)
        for u in self.upstreams.view():
            if u["kind"] == "registry":
                out[u["name"]] = (self.cfg.pull_url, u["url"])
        return out

    def job_route(self, job):
        """Which proxy (or group -> proxy) a job's downloads go through, by its upstream's first host."""
        if not self.egress.enabled:
            return None
        p = job.params
        if job.kind in ("prefetch-container", "copy"):
            first = p["ref"].split("/")[0]
            up = first if first in oci.CUSTOM else CACHE_UPSTREAM.get(first) or "Docker Hub"
        elif job.kind == "prefetch-python":
            index = p.get("index") or "pypi"
            up = index if index in UPSTREAMS else "PyTorch" if index.startswith("pytorch") else "PyPI"
        elif job.kind == "prefetch-hf":
            up = "Hugging Face"
        else:
            return None
        return self.egress.route(UPSTREAMS[up][0])

    async def watch_egress(self) -> None:
        """mihomo's health, choices and throughput every 3 s; live numbers to open pages."""
        if not self.egress.enabled:
            return
        try:
            await self.egress.sync_vpn()           # the OpenVPN slot's files, if the state lost them
        except Exception as e:
            log.warning("OpenVPN slot: %s", e)
        while True:
            try:
                await self.egress.poll()
                if self.listeners:
                    self.emit("egress-live", {"live": {k: {x: v[x] for x in ("alive", "delay", "conns", "speed", "today")} for k, v in self.egress.live.items()},
                                              "now": self.egress.groups_now, "status": self.egress.status,
                                              "vpn": {k: v for k, v in self.egress.vpn.status().items() if k != "log"}})
            except Exception:
                log.exception("watching the egress failed")
            await asyncio.sleep(3)

    async def watch_usage(self) -> None:
        """Caddy's access log, every 30 s: what was used since, rolled up into the tree."""
        while True:
            try:
                if await asyncio.to_thread(self.usage.read) and self.tree:
                    await asyncio.to_thread(self.usage.annotate, self.tree)
                    self.emit("usage", {})
            except Exception:
                log.exception("reading the access log failed")
            await asyncio.sleep(30)

    async def watch_security(self) -> None:
        """OSV for the cached Python versions, nightly (a job like any other)."""
        if self.cfg.panel_read_only:
            return
        await asyncio.sleep(15 * 60)
        while True:
            busy = any(j.kind == "osv" and j.state in ("queued", "running", "stalled") for j in self.jobs.jobs.values())
            if self.tree and not busy:
                self.jobs.submit("osv", {}, "Check Python packages (OSV)", "python", ["python"])
            await asyncio.sleep(24 * 3600)

    async def watch_details(self) -> None:
        """Details from online: hourly for what has none yet, daily for what is a week old."""
        if self.cfg.panel_read_only:
            return
        await asyncio.sleep(5 * 60)
        hours = 0
        while True:
            busy = any(j.kind == "details" and j.state in ("queued", "running", "stalled") for j in self.jobs.jobs.values())
            if self.tree and not busy:
                todo = self.details.todo(self.tree, stale=hours % 24 == 0)
                if todo:
                    self.jobs.submit("details", {"paths": todo}, f"Details from online · {len(todo)} items", "", None)
            hours += 1
            await asyncio.sleep(3600)

    async def watch_pins(self) -> None:
        """Pinned Hugging Face repos stay out of Olah's LRU: their access marker, every 6 hours."""
        if self.cfg.is_read_only("olah"):
            return
        await asyncio.sleep(60)
        while True:
            try:
                n = await asyncio.to_thread(self.marks.touch_pinned_hf, self.tree)
                if n:
                    log.info("pins: %d Hugging Face files kept fresh for Olah's LRU", n)
            except Exception:
                log.exception("touching pinned files failed")
            await asyncio.sleep(6 * 3600)

    def job_done(self, job) -> None:
        """What a job changed shows after a rescan (incremental: well under a second)."""
        if job.kind != "rescan":
            self.scan_now.set()

    async def watch_others(self) -> None:
        while True:
            await asyncio.sleep(3)
            if not self.listeners:
                continue
            busy = set()
            for j in self.jobs.jobs.values():
                if j.state in ("running", "stalled") and j.path:
                    busy.update(j.path[1:])
                    busy.update(i.name for i in j.items)
            try:
                await asyncio.to_thread(self.others.poll, self.tree, busy)
            except Exception:
                log.exception("watching downloads failed")

    # ---------- events ----------

    def emit(self, kind: str, data: dict) -> None:
        for q in list(self.listeners):
            if q.qsize() < 50:
                q.put_nowait((kind, data))

    # ---------- health: each cache service's own endpoint ----------

    def checks(self) -> dict:
        """(name, url, the answers that mean "up") per cache; all local, none asks an upstream."""
        if self.cfg.cachemire_config:
            routes = {"distribution": ("containers", "/v2/", (200, 401)),
                      "local": ("local", "/v2/", (200, 401)),
                      "devpi": ("python", "/+api", (200,)),
                      "olah": ("hf", "/favicon.ico", (200, 404))}
            checks = {}
            for backend in load_installation_config(self.cfg.cachemire_config):
                if backend.enabled:
                    key, path, codes = routes[backend.kind]
                    checks.setdefault(key, []).append((backend.id, backend.internal_url.rstrip("/") + path, codes))
            return checks
        regs = [(url.split("//")[1].split(":")[0], url) for url, _ in self.cfg.registries.values()]
        return {
            "containers": [(host, f"{url}/v2/", (200, 401)) for host, url in regs],
            "python": [("devpi", f"{self.cfg.devpi_url}/+api", (200,))],
            # Olah 0.5.1's start page always fails (a template error) and its /api/health asks
            # huggingface.co; a path its router answers itself proves the process is up
            "hf": [("olah", f"{self.cfg.olah_url}/favicon.ico", (200, 404))],
            "local": [("reg-local", "http://reg-local:5000/v2/", (200, 401))],
        }

    async def check_health(self) -> None:
        targets = {key: probes for key, probes in self.checks().items() if probes}
        for key in {"containers", "python", "hf", "local"} - targets.keys():
            self.health[key] = {"ok": True, "enabled": False, "check": "not configured", "since": None}
            self.problems.clear(f"health:{key}")
        if self.cfg.no_health:
            for key in targets:
                self.health[key] = {"ok": True, "check": "not checked (PANEL_NO_HEALTH)", "since": None}
            return
        async with httpx.AsyncClient(timeout=5, trust_env=False) as c:
            for key, checks in targets.items():
                bad = []
                for name, url, up in checks:
                    try:
                        r = await c.get(url)
                        if r.status_code not in up:
                            bad.append(f"{name}: {r.status_code}")
                    except httpx.HTTPError as e:
                        bad.append(f"{name}: {type(e).__name__}")
                was = self.health.get(key) or {}
                path = checks[0][1].split("/", 3)[-1]
                if bad:
                    since = was.get("since") or now_ms()
                    self.health[key] = {"ok": False, "check": ", ".join(bad), "since": since}
                    self.problems.report(f"health:{key}", "error", "Cache service down", f'{", ".join(b.split(":")[0] for b in bad)} not answering since {time.strftime("%H:%M", time.localtime(since / 1000))}',
                                         f"health · {key}", message=f"Health check failed: {', '.join(bad)}", request=" · ".join(u for _, u, _ in checks), path=[key], actions=("open", "ack"))
                else:
                    self.health[key] = {"ok": True, "check": f"GET /{path} on {', '.join(n for n, _, _ in checks)} · answers", "since": None}
                    self.problems.clear(f"health:{key}")
                if was.get("ok") != self.health[key]["ok"]:
                    self.emit("health", {"key": key})

    # ---------- scans ----------

    async def devpi_indexes(self):
        """devpi's index list and each mirror's requested projects (local JSON, no upstream call)."""
        if self.cfg.no_health:
            return None
        try:
            async with httpx.AsyncClient(timeout=10, trust_env=False, headers={"Accept": "application/json"}) as c:
                r = await c.get(f"{self.cfg.devpi_url}/root")
                r.raise_for_status()
                out = {}
                for name, ix in r.json()["result"]["indexes"].items():
                    p = await c.get(f"{self.cfg.devpi_url}/root/{name}")
                    projects = p.json()["result"].get("projects", []) if p.status_code == 200 else []
                    # a custom index's mirror_url carries its login: never past this point
                    out[name] = {"mirror_url": without_login(ix.get("mirror_url", "")), "projects": projects}
                return out
        except (httpx.HTTPError, ValueError, KeyError) as e:
            log.warning("devpi index list unavailable: %s", e)
            return None

    async def scan(self) -> None:
        async with self.scan_lock:                 # the timer, Rescan and a job's follow-up never overlap
            await self._scan()

    async def _scan(self) -> None:
        self.scanning = True
        self.emit("scan", {"scanning": True})
        try:
            devpi = await self.devpi_indexes()
            tree, errors, took = await asyncio.to_thread(scan_all, self.cfg, self.store, self.registries(), devpi)
            mark_custom(tree, self.upstreams.view())
            await asyncio.to_thread(self.usage.annotate, tree)
            self.marks.annotate(tree)
            self.security.annotate(tree)
            self.details.annotate(tree)
        except Exception:
            log.exception("scan failed")
            self.problems.report("scan:failed", "error", "Scan failed", "The scan stopped with an error", "scan", message="See the panel's log.")
            return
        finally:
            self.scanning = False
        self.tree, self.scanned, self.took = tree, now_ms(), took
        await asyncio.to_thread(self.store.save_snapshot, self.scanned, tree)
        log.info("scan done in %.1f s, %d errors", took, len(errors))
        current = {}
        for e in errors[:40]:
            current[f'scan:{e["key"]}'] = {"sev": "warning", "kind": "Scan error", "title": e["title"], "source": f'scan · {e["key"]}',
                                           "message": e["message"], "actions": ("rescan", "ack")}
        self.problems.clear("scan:failed")
        self.problems.sync("scan:", current)
        self.check_space()
        self.emit("scan", {"scanning": False, "scanned": self.scanned})

    def check_space(self) -> None:
        du = self.disk()
        if du and du["free"] / du["total"] < 0.10:
            self.problems.report("space:disk", "warning", "Disk space low", f'Volume4: {du["free"] // 10**9} GB free', "disk", actions=("ack",))
        else:
            self.problems.clear("space:disk")
        hf = model.find(self.tree, ["hf"]) if self.tree else None
        limit = hf and hf["info"].get("limit")
        if limit and hf["size"] > 0.9 * limit:
            self.problems.report("space:olah", "warning", "Olah near its LRU limit", f'{hf["size"] // 10**9} of {int(limit) // 10**9} GB', "Hugging Face", path=["hf"], actions=("open", "ack"))
        else:
            self.problems.clear("space:olah")

    def disk(self):
        try:
            u = shutil.disk_usage(self.cfg.data)
            return {"total": u.total, "free": u.free}
        except OSError:
            return None

    async def scanner(self) -> None:
        while True:
            await self.scan()
            try:
                await asyncio.wait_for(self.scan_now.wait(), timeout=self.cfg.scan_every)
            except asyncio.TimeoutError:
                pass
            self.scan_now.clear()

    async def watcher(self) -> None:
        while True:
            try:
                await self.check_health()
            except Exception:
                log.exception("health check failed")
            await asyncio.sleep(self.cfg.health_every)
