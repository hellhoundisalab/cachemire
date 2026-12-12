import httpx
from fastapi import Request
from fastapi.responses import JSONResponse, Response

from ..catalog import model
from ..network.egress import CACHE_UPSTREAM, UPSTREAMS
from ..origins.upstreams import client_line
from ..routes.mcp import Mcp


def register(app, panel, cfg):
    # ---------- custom upstreams ----------

    def upstreams_view() -> dict:
        builtin = [{"name": host, "kind": "registry", "url": up, "client": f"{panel.cfg.public_registry_host}/{host}/"} for host, (_, up) in panel.cfg.registries.items()]
        py = model.find(panel.tree, ["python"]) if panel.tree else None
        mine = set(panel.upstreams.names("python"))
        for ix in (py or {}).get("children") or []:
            if ix["key"] not in mine:
                builtin.append({"name": ix["key"], "kind": "python", "url": ix["info"].get("upstream", ""), "client": client_line("python", ix["key"])})
        builtin.append({"name": "Hugging Face", "kind": "hf", "url": "https://huggingface.co", "client": panel.cfg.public_hf_url})
        # each one's name in the egress rules, and where its traffic goes now
        for b in builtin:
            b["egress"] = CACHE_UPSTREAM.get(b["name"]) or ("Hugging Face" if b["kind"] == "hf" else
                                                            "PyTorch" if b["name"].startswith("pytorch") else "PyPI")
        ups = panel.upstreams.view()
        for u in ups:
            u["egress"] = u["name"]
        for x in builtin + ups:
            hosts = UPSTREAMS.get(x["egress"]) or []
            x["route"] = panel.egress.route(hosts[0]) if hosts and panel.egress.enabled else ""
        for u in ups:
            # what it cached, from the last scan
            n = model.find(panel.tree, ["python" if u["kind"] == "python" else "containers", u["name"]]) if panel.tree else None
            u["cached"] = {"size": n["size"] or 0, "items": len(n["children"] or [])} if n else None
        return {"upstreams": ups, "builtin": builtin, "canStoreLogins": bool(panel.egress.vault.key)}

    async def upstream_do(fn):
        try:
            out = await fn()
        except (ValueError, httpx.HTTPError) as e:
            return JSONResponse({"error": str(e)}, status_code=400)
        return {"ok": True, "result": out, **upstreams_view()}

    @app.get("/api/upstreams")
    def upstreams_list():
        return upstreams_view()

    # ---------- MCP ----------

    mcp = Mcp(panel, {"upstreams": upstreams_view})

    @app.api_route("/mcp", methods=["GET", "POST", "DELETE"], include_in_schema=False)
    @app.api_route("/mcp/", methods=["GET", "POST", "DELETE"], include_in_schema=False)
    async def mcp_endpoint(request: Request):
        """MCP over streamable HTTP, stateless: POST a JSON-RPC message, get JSON back."""
        if not cfg.mcp_key:
            return JSONResponse({"error": "no MCP here (PANEL_MCP_KEY is not set)"}, status_code=404)
        if not mcp.authorized(request.headers):
            return JSONResponse({"error": "X-API-Key"}, status_code=401, headers={"WWW-Authenticate": 'Bearer realm="caches-mcp"'})
        origin = request.headers.get("origin")
        own = cfg.public_url or f"{request.url.scheme}://{request.headers.get('host', '')}"
        if origin and origin.rstrip("/") != own:
            return JSONResponse({"error": "origin"}, status_code=403)          # no browser page on another site
        if request.method != "POST":
            return JSONResponse({"error": "POST JSON-RPC here (no SSE stream)"}, status_code=405, headers={"Allow": "POST"})
        try:
            msg = await request.json()
        except ValueError:
            return JSONResponse({"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "parse error"}}, status_code=400)
        out = await mcp.handle(msg)
        return JSONResponse(out) if out is not None else Response(status_code=202)

    @app.post("/api/upstreams")
    async def upstream_add(request: Request):
        body = await request.json()
        return await upstream_do(lambda: panel.upstreams.save(body.get("name") or "", body, new=True))

    @app.put("/api/upstreams/{name}")
    async def upstream_save(name: str, request: Request):
        body = await request.json()
        return await upstream_do(lambda: panel.upstreams.save(name, body, new=False))

    @app.post("/api/upstreams/{name}/check")
    async def upstream_check(name: str):
        return await upstream_do(lambda: panel.upstreams.recheck(name))

    @app.post("/api/upstreams/{name}/enable")
    async def upstream_enable(name: str, request: Request):
        on = bool((await request.json()).get("on"))

        async def go():
            panel.upstreams.enable(name, on)
            return {"enabled": on}
        return await upstream_do(go)

    @app.delete("/api/upstreams/{name}")
    async def upstream_remove(name: str, purge: bool = False):
        async def go():
            out = await panel.upstreams.remove(name)
            if purge and out["kind"] == "registry":
                out["job"] = panel.jobs.submit("purge-upstream", {"name": name}, f"Delete what {name} cached", "containers", ["containers", name]).id
            return out
        return await upstream_do(go)
