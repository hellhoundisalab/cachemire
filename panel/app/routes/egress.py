import httpx
from fastapi import Request
from fastapi.responses import JSONResponse


def register(app, panel):
    # ---------- proxies ----------

    async def egress_do(fn):
        try:
            out = await fn()
        except (ValueError, httpx.HTTPError) as e:
            return JSONResponse({"error": str(e)}, status_code=400)
        return {"ok": True, "result": out, **panel.egress.view()}

    @app.get("/api/proxies")
    def proxies():
        return panel.egress.view()

    @app.post("/api/proxies")
    async def proxy_add(request: Request):
        body = await request.json()

        return await egress_do(lambda: panel.egress.install_proxy(body))

    @app.put("/api/proxies/{name}")
    async def proxy_update(name: str, request: Request):
        body = await request.json()
        return await egress_do(lambda: panel.egress.update_proxy(name, body))

    @app.delete("/api/proxies/{name}")
    async def proxy_delete(name: str):
        return await egress_do(lambda: panel.egress.delete_proxy(name))

    @app.post("/api/proxies/{name}/check")
    async def proxy_check(name: str):
        async def go():
            if not panel.egress.enabled:
                raise ValueError("no egress here")
            return await panel.egress.check(name)
        return await egress_do(go)

    @app.put("/api/groups/{name}")
    async def group_save(name: str, request: Request):
        body = await request.json()
        return await egress_do(lambda: panel.egress.save_group(name, body, bool(body.get("new"))))

    @app.delete("/api/groups/{name}")
    async def group_delete(name: str):
        return await egress_do(lambda: panel.egress.delete_group(name))

    @app.put("/api/rules")
    async def rules_save(request: Request):
        body = await request.json()
        return await egress_do(lambda: panel.egress.save_rules(body.get("rules") or []))

    @app.post("/api/rules/test")
    async def rules_test(request: Request):
        body = await request.json()
        return await egress_do(lambda: panel.egress.test(body.get("url") or ""))
