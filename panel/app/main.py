"""Compose the panel HTTP application."""
from pathlib import Path
from urllib.parse import quote

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, RedirectResponse

from .config import Config
from .routes import accounts, catalog, egress, exports, jobs, upstreams, web
from .routes.auth import CSRF_HEADER, no_access
from .runtime.lifecycle import panel_lifespan
from .runtime.panel import Panel

WEB = Path(__file__).resolve().parent / "web"
if not WEB.is_dir():  # Source checkout or development bind mount.
    WEB = WEB.parent.parent / "web"


def create_app(cfg: Config | None = None, background: bool = True) -> FastAPI:
    cfg = cfg or Config()
    panel = Panel(cfg)

    app = FastAPI(lifespan=panel_lifespan(panel, background), docs_url=None, redoc_url=None, openapi_url=None)
    app.state.panel = panel

    @app.middleware("http")
    async def guard(request: Request, call_next):
        if request.url.path in ("/mcp", "/mcp/", "/s3") or request.url.path.startswith("/s3/"):
            return await call_next(request)               # own auth (API key / AWS SigV4), no session
        if request.method not in ("GET", "HEAD", "OPTIONS") and not request.headers.get(CSRF_HEADER):
            return JSONResponse({"error": "missing X-Panel header"}, status_code=403)
        path = request.url.path
        if cfg.no_auth and path.startswith("/auth/"):
            return JSONResponse({"error": "No login session in no-auth mode"}, status_code=404)
        open_ = path.startswith(("/auth/", "/assets/")) or path == "/api/health"
        if not open_:
            user = panel.auth.user(request)
            if path.startswith("/api/"):
                if not user:
                    return JSONResponse({"error": "login"}, status_code=401)
                if not panel.auth.is_admin(user):
                    return JSONResponse({"error": "admins only"}, status_code=403)
            else:
                if not user:
                    # the raw path: keys keep their %2F (library%2Fpython is one tree level)
                    raw = request.scope.get("raw_path", b"").decode("latin-1") or path
                    nxt = raw + (f"?{request.url.query}" if request.url.query else "")
                    return RedirectResponse(f"/auth/login?next={quote(nxt, safe='/')}", status_code=303)
                if not panel.auth.is_admin(user):
                    return no_access(user)
            request.state.user = user
        resp = await call_next(request)
        resp.headers["Content-Security-Policy"] = "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; script-src 'self'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'"
        resp.headers["X-Content-Type-Options"] = "nosniff"
        resp.headers["Referrer-Policy"] = "same-origin"
        return resp

    web.register(app, panel, cfg, WEB)
    exports.register(app, panel, cfg)
    catalog.register(app, panel, cfg)
    jobs.register(app, panel, cfg)
    upstreams.register(app, panel, cfg)
    catalog.register_maintenance(app, panel)
    accounts.register(app, panel)
    egress.register(app, panel)
    catalog.register_health(app, panel, cfg)
    return app
