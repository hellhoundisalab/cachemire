"""Login uses the configured OIDC provider (authorization code + PKCE). The panel stores the
session in a signed cookie and checks admin group membership independently of provider policy.
PANEL_DEV=true replaces the provider with a picker of fake accounts (localhost only, see config.check).

The ID token comes straight from the token endpoint over TLS, so its issuer, audience, nonce and
expiry are checked but not its signature (OIDC Core 3.1.3.7 allows that for this channel).
For names and groups, the panel prefers UserInfo claims and falls back to ID token claims.
"""
import base64
import hashlib
import html
import json
import logging
import secrets
import time
from urllib.parse import quote, urlencode

import httpx
from fastapi import Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from itsdangerous import BadSignature, URLSafeTimedSerializer

log = logging.getLogger("panel.auth")

SESSION_COOKIE = "panel_s"
FLOW_COOKIE = "panel_o"
CSRF_HEADER = "x-panel"


def _b64(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


def load_key(cfg) -> str:
    """PANEL_SESSION_KEY, else a key made once and kept in /state (logins survive restarts)."""
    if cfg.session_key:
        return cfg.session_key
    path = cfg.state / "session.key"
    try:
        return path.read_text().strip()
    except OSError:
        key = secrets.token_urlsafe(48)
        cfg.state.mkdir(parents=True, exist_ok=True)
        path.write_text(key)
        try:
            path.chmod(0o600)
        except OSError:
            pass
        return key


class Auth:
    def __init__(self, cfg):
        self.cfg = cfg
        key = load_key(cfg)
        self.sessions = URLSafeTimedSerializer(key, salt="session")
        self.flows = URLSafeTimedSerializer(key, salt="flow")
        self._meta = None

    # ---------- sessions ----------

    def user(self, request: Request):
        """{u, n, g} of the logged-in user, or None."""
        if self.cfg.no_auth:
            return {"u": "no-auth-admin", "n": "Administrator (no authentication)", "g": [self.cfg.admin_group]}
        raw = request.cookies.get(SESSION_COOKIE)
        if not raw:
            return None
        try:
            return self.sessions.loads(raw, max_age=self.cfg.session_hours * 3600)
        except BadSignature:
            return None

    def is_admin(self, user) -> bool:
        return bool(user) and self.cfg.admin_group in (user.get("g") or [])

    def _secure(self, request: Request) -> bool:
        return (self.cfg.public_url or str(request.base_url)).startswith("https://")

    def _start(self, request: Request, who: dict, next_url: str):
        log.info("login user=%s groups=%s", who["u"], ",".join(who["g"]))
        resp = RedirectResponse(quote(next_url, safe="/%?=&"), status_code=303)
        resp.set_cookie(SESSION_COOKIE, self.sessions.dumps(who), max_age=self.cfg.session_hours * 3600,
                        httponly=True, secure=self._secure(request), samesite="lax", path="/")
        resp.delete_cookie(FLOW_COOKIE, path="/")
        return resp

    def logout(self, request: Request):
        resp = JSONResponse({"redirect": self.cfg.logout_url})
        resp.delete_cookie(SESSION_COOKIE, path="/")
        return resp

    # ---------- OIDC ----------

    def _redirect_uri(self, request: Request) -> str:
        base = self.cfg.public_url or str(request.base_url).rstrip("/")
        return f"{base}/auth/callback"

    async def metadata(self) -> dict:
        """Discovery, lazily: the panel starts while the provider is down."""
        if self._meta is None:
            async with httpx.AsyncClient(timeout=15) as c:
                r = await c.get(f"{self.cfg.oidc_issuer}/.well-known/openid-configuration")
                r.raise_for_status()
                self._meta = r.json()
        return self._meta

    async def login(self, request: Request):
        nxt = _safe_next(request.query_params.get("next"))
        if self.cfg.dev:
            return dev_picker(nxt)
        try:
            meta = await self.metadata()
        except (httpx.HTTPError, ValueError) as e:
            return auth_error(f"OIDC discovery at {self.cfg.oidc_issuer}: {e}")
        verifier = _b64(secrets.token_bytes(32))
        flow = {"state": _b64(secrets.token_bytes(16)), "nonce": _b64(secrets.token_bytes(16)), "pkce": verifier, "next": nxt}
        url = meta["authorization_endpoint"] + "?" + urlencode({
            "response_type": "code", "client_id": self.cfg.oidc_client_id, "redirect_uri": self._redirect_uri(request),
            "scope": "openid profile email groups", "state": flow["state"], "nonce": flow["nonce"],
            "code_challenge": _b64(hashlib.sha256(verifier.encode()).digest()), "code_challenge_method": "S256",
        })
        resp = RedirectResponse(url, status_code=303)
        resp.set_cookie(FLOW_COOKIE, self.flows.dumps(flow), max_age=600, httponly=True, secure=self._secure(request), samesite="lax", path="/")
        return resp

    async def callback(self, request: Request):
        q = request.query_params
        if q.get("error"):
            return auth_error(f'{q.get("error")}: {q.get("error_description", "")}')
        try:
            flow = self.flows.loads(request.cookies.get(FLOW_COOKIE, ""), max_age=600)
        except BadSignature:
            return RedirectResponse("/auth/login", status_code=303)
        if not q.get("code") or q.get("state") != flow["state"]:
            return auth_error("state mismatch: start the login again")
        try:
            who = await self._finish(request, q["code"], flow)
        except (httpx.HTTPError, ValueError, KeyError) as e:
            return auth_error(str(e))
        return self._start(request, who, flow["next"])

    async def _finish(self, request: Request, code: str, flow: dict) -> dict:
        meta = await self.metadata()
        basic = base64.b64encode(f"{quote(self.cfg.oidc_client_id, safe='')}:{quote(self.cfg.oidc_client_secret, safe='')}".encode()).decode()
        async with httpx.AsyncClient(timeout=15) as c:
            r = await c.post(meta["token_endpoint"], headers={"Authorization": f"Basic {basic}", "Accept": "application/json"}, data={
                "grant_type": "authorization_code", "code": code, "redirect_uri": self._redirect_uri(request), "code_verifier": flow["pkce"],
            })
            if r.status_code != 200:
                raise ValueError(f"token exchange: {r.status_code} {r.text[:200]}")
            token = r.json()
            claims = _claims(token["id_token"])
            aud = claims.get("aud")
            if claims.get("iss") != meta["issuer"] or self.cfg.oidc_client_id not in (aud if isinstance(aud, list) else [aud]):
                raise ValueError("ID token for another issuer or client")
            if claims.get("nonce") != flow["nonce"] or claims.get("exp", 0) < time.time():
                raise ValueError("ID token nonce or expiry wrong")
            info = {}
            if meta.get("userinfo_endpoint"):
                u = await c.get(meta["userinfo_endpoint"], headers={"Authorization": f'Bearer {token["access_token"]}', "Accept": "application/json"})
                if u.status_code == 200:
                    info = u.json()
                else:
                    log.warning("userinfo answered %s", u.status_code)
        name = info.get("preferred_username") or claims.get("preferred_username") or claims["sub"]
        groups = info.get("groups") or claims.get("groups") or []
        return {"u": str(name)[:64], "n": str(info.get("name") or claims.get("name") or name)[:80], "g": [str(g) for g in groups]}

    def dev_login(self, request: Request):
        q = request.query_params
        user = (q.get("user") or "").strip()[:64]
        if not self.cfg.dev or not user:
            return HTMLResponse("not found", status_code=404)
        groups = [g.strip() for g in (q.get("groups") or "").split(",") if g.strip()]
        return self._start(request, {"u": user, "n": user, "g": groups}, _safe_next(q.get("next")))


def _claims(id_token: str) -> dict:
    payload = id_token.split(".")[1]
    return json.loads(base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4)))


def _safe_next(nxt) -> str:
    """Only a path on this site (no //host or scheme)."""
    if not nxt or not nxt.startswith("/") or nxt.startswith("//") or "\\" in nxt:
        return "/"
    return nxt


PAGE = """<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{title}</title><link rel="stylesheet" href="/assets/app.css"><script src="/assets/theme.js"></script></head>
<body class="plain"><main class="plain-main">{body}</main></body></html>"""


def page(title: str, body: str, status: int = 200) -> HTMLResponse:
    return HTMLResponse(PAGE.format(title=html.escape(title), body=body), status_code=status)


def auth_error(msg: str):
    log.warning("login failed: %s", msg)
    return page("login failed", f"<h1>Login failed</h1><pre>{html.escape(msg)}</pre><p><a href=\"/auth/login\">Try again</a></p>", 502)


def no_access(user: dict):
    return page("no access", f"<h1>No access</h1><p>{html.escape(user.get('u', ''))} is not in the admins group.</p>"
                "<p><button class=\"pbtn\" id=\"logout\">Log out</button></p><script src=\"/assets/logout.js\"></script>", 403)


def dev_picker(nxt: str):
    rows = "".join(
        f'<li><a href="/auth/dev-login?user={u}&amp;groups={g}&amp;next={quote(nxt)}">{u}</a> <small>{g or "no groups"}</small></li>'
        for u, g in (("admin", "admins"), ("viewer", ""))
    )
    return page("dev login", f"<h1>Dev login</h1><p>PANEL_DEV is on: pick an account (no password).</p><ul>{rows}</ul>")
