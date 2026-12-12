import httpx
from fastapi import Request
from fastapi.responses import JSONResponse

from ..runtime.problems import now_ms


def register(app, panel):
    async def account_do(fn):
        try:
            out = await fn()
        except ValueError as e:
            return JSONResponse({"error": str(e)}, status_code=400)
        return {"ok": True, "result": out, "accounts": panel.accounts.view()}

    @app.put("/api/accounts/{key}")
    async def account_save(key: str, request: Request):
        body = await request.json()
        return await account_do(lambda: panel.accounts.save(key, body.get("user") or "", body.get("token") or ""))

    @app.post("/api/accounts/{key}/check")
    async def account_check(key: str):
        return await account_do(lambda: panel.accounts.recheck(key))

    @app.delete("/api/accounts/{key}")
    async def account_remove(key: str):
        return await account_do(lambda: panel.accounts.remove(key))

    @app.post("/api/accounts/dockerhub/allowance")
    async def dockerhub_check():
        """Docker's documented probe (a HEAD on ratelimitpreview/test costs no pull): online, on request,
        with the stored login when there is one (its own limit)."""
        login = panel.accounts.login("dockerhub")
        try:
            async with httpx.AsyncClient(timeout=15) as c:
                t = await c.get("https://auth.docker.io/token", params={"service": "registry.docker.io", "scope": "repository:ratelimitpreview/test:pull"},
                                auth=login)
                t.raise_for_status()
                r = await c.head("https://registry-1.docker.io/v2/ratelimitpreview/test/manifests/latest",
                                 headers={"Authorization": f'Bearer {t.json()["token"]}'})
        except (httpx.HTTPError, ValueError, KeyError) as e:
            return JSONResponse({"error": f"Docker Hub not reachable from the server: {e}"}, status_code=502)
        limit = r.headers.get("ratelimit-limit", "").split(";")[0]
        left = r.headers.get("ratelimit-remaining", "").split(";")[0]
        window = (r.headers.get("ratelimit-limit", "").split("w=") + [""])[1]
        return {"limit": limit, "remaining": left, "window": window, "checked": now_ms(), "as": login[0] if login else None}
