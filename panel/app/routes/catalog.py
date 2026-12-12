import asyncio
import json

from fastapi import Query, Request
from fastapi.responses import JSONResponse, StreamingResponse

from ..catalog import model
from ..catalog.cleanup import findings
from ..runtime.problems import now_ms

_PATH_QUERY = Query(default_factory=list, json_schema_extra={"default": []})


def tree_or_503(panel):
    if panel.tree is None:
        return None, JSONResponse({"error": "first scan running"}, status_code=503)
    return panel.tree, None


def register(app, panel, cfg):
    def with_health(s: dict) -> dict:
        h = panel.health.get(s["key"])
        if s.get("type") == "cache" and h:
            s = dict(s, health=h, down=not h["ok"], downSince=h.get("since"))
        return s

    @app.get("/api/summary")
    def summary():
        caches = []
        if panel.tree:
            for c in panel.tree["children"]:
                s = with_health(model.summary(c))
                s["info"] = c["info"]
                caches.append(s)
        return {"scanned": panel.scanned, "scanning": panel.scanning, "took": panel.took, "every": cfg.scan_every,
                "disk": panel.disk(), "caches": caches, "accounts": panel.accounts.view(),
                "exportMode": panel.cfg.export_mode,
                "exportEnabled": bool(panel.cfg.export_enabled),
                "s3Endpoint": panel.cfg.s3_endpoint or (f"{panel.cfg.public_url or f'http://127.0.0.1:{panel.cfg.port}'}/s3" if panel.cfg.export_enabled else ""),
                "publicLocalRegistryHost": panel.cfg.public_local_registry_host,
                "publicRegistryHost": panel.cfg.public_registry_host,
                "publicPypiUrl": panel.cfg.public_pypi_url,
                "publicHfUrl": panel.cfg.public_hf_url}

    @app.get("/api/children")
    def children(p: list[str] = _PATH_QUERY):
        tree, err = tree_or_503(panel)
        if err:
            return err
        n = model.find(tree, p)
        if n is None:
            return JSONResponse({"error": "not found"}, status_code=404)
        return {"node": with_health(model.summary(n)), "children": [with_health(model.summary(c)) for c in n["children"] or []]}

    @app.get("/api/item")
    def item(p: list[str] = _PATH_QUERY):
        tree, err = tree_or_503(panel)
        if err:
            return err
        n = model.find(tree, p)
        if n is None:
            return JSONResponse({"error": "not found"}, status_code=404)
        out = model.subtree(n, 0 if n["type"] in ("root", "cache") else 2)
        out["want"] = panel.actions.wanted(p)          # what the entity was added with (its Download button)
        if len(p) >= 2:
            out["usage"] = panel.usage.of(p)
            out["mark"] = panel.marks.get(p)
            out["security"] = panel.security.of(n, p)
            if len(p) >= 3 and p[0] in ("containers", "python", "hf"):
                out["details"] = panel.details.of(p)
        return with_health(out)

    @app.get("/api/items")
    def items(q: str = ""):
        tree, err = tree_or_503(panel)
        if err:
            return err
        return {"hits": model.search(tree, q)}

    @app.get("/api/problems")
    def problems():
        return panel.problems.listing()

    @app.post("/api/problems/{pid:path}/ack")              # ids carry "/" (scan:docker.io/library/x:tag)
    def ack(pid: str):
        if not panel.problems.ack(pid):
            return JSONResponse({"error": "not found"}, status_code=404)
        return {"ok": True}

    @app.post("/api/rescan")
    def rescan():
        panel.scan_now.set()
        return JSONResponse({"ok": True}, status_code=202)

    @app.get("/api/events")
    async def events(request: Request):
        q = asyncio.Queue()
        panel.listeners.add(q)

        async def stream():
            try:
                yield f"event: hello\ndata: {json.dumps({'scanned': panel.scanned})}\n\n"
                while True:
                    try:
                        kind, data = await asyncio.wait_for(q.get(), timeout=20)
                        yield f"event: {kind}\ndata: {json.dumps(data)}\n\n"
                    except asyncio.TimeoutError:
                        yield ": keepalive\n\n"
                    if await request.is_disconnected():
                        break
            finally:
                panel.listeners.discard(q)

        return StreamingResponse(stream(), media_type="text/event-stream", headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


def register_maintenance(app, panel):
    @app.get("/api/cleanup")
    def cleanup():
        tree, err = tree_or_503(panel)
        if err:
            return err
        pinned = {tuple(k.split("\t")) for k, m in panel.marks.all().items() if m["pinned"]}
        return findings(tree, panel.usage.since(), pinned)

    @app.put("/api/marks")
    async def mark(request: Request):
        """A pin (keep it) or a note on an item: {path, pinned?, note?}."""
        body = await request.json()
        path = [str(x) for x in body.get("path") or []]
        if not panel.tree or model.find(panel.tree, path) is None:
            return JSONResponse({"error": "not in the last scan"}, status_code=404)
        try:
            out = panel.marks.set(path, body.get("pinned"), body.get("note"))
        except ValueError as e:
            return JSONResponse({"error": str(e)}, status_code=400)
        panel.marks.annotate(panel.tree)
        panel.emit("scan", {"scanning": False, "scanned": panel.scanned})
        return out

    @app.put("/api/machines/{ip}")
    async def machine_name(ip: str, request: Request):
        try:
            panel.usage.set_name(ip, (await request.json()).get("name") or "")
        except ValueError as e:
            return JSONResponse({"error": str(e)}, status_code=400)
        return {"ok": True}


def register_health(app, panel, cfg):
    @app.get("/api/health")
    def health():
        age = (now_ms() - panel.scanned) / 1000 if panel.scanned else None
        services = {k: v["ok"] for k, v in panel.health.items()}
        if panel.egress.enabled:
            services["egress"] = panel.egress.status.get("ok") is not False
        ok = age is not None and age < 3 * cfg.scan_every + 120 and all(services.values())
        return JSONResponse({"ok": ok, "scanned": panel.scanned, "scanAge": age, "services": services}, status_code=200 if ok else 503)
