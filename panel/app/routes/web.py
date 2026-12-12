from fastapi import Request
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles


def register(app, panel, cfg, web_root):
    # ---------- the page ----------

    def shell():
        return FileResponse(web_root / "index.html", headers={"Cache-Control": "no-cache"})

    app.get("/", include_in_schema=False)(shell)
    for prefix in ("/tree", "/jobs", "/proxies", "/accounts", "/setup", "/upstreams", "/cleanup"):
        app.get(prefix, include_in_schema=False)(shell)
        app.get(prefix + "/{rest:path}", include_in_schema=False)(shell)
    app.mount("/assets", StaticFiles(directory=web_root), name="assets")

    # ---------- login ----------

    @app.get("/auth/login")
    async def login(request: Request):
        return await panel.auth.login(request)

    @app.get("/auth/callback")
    async def callback(request: Request):
        return await panel.auth.callback(request)

    @app.get("/auth/dev-login")
    async def dev_login(request: Request):
        return panel.auth.dev_login(request)

    @app.post("/auth/logout")
    async def logout(request: Request):
        return panel.auth.logout(request)

    @app.get("/api/me")
    def me(request: Request):
        u = request.state.user
        return {"user": u["u"], "name": u["n"], "groups": u["g"], "dev": cfg.dev, "no_auth": cfg.no_auth}
