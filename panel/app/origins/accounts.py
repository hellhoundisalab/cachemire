"""Upstream accounts: logins that raise rate limits or unlock gated and private content.

Typed into the panel (write-only), sealed with PANEL_SECRET_KEY like the proxy logins, checked online
when saved and on request, never shown again.

  dockerhub, ghcr   the registry proxy logs in upstream with them: the panel writes
                    ${state}/registry-login/<upstream>/login.env (REGISTRY_PROXY_USERNAME/_PASSWORD,
                    0600), which reg-hub / reg-ghcr source on start, and restarts that registry
  hf                a read token for the panel's own prefetch jobs (sent through Olah, which passes
                    it on); clients bring their own HF_TOKEN
"""
import shlex
import time

import httpx

ACCOUNTS = [
    {"key": "dockerhub", "name": "Docker Hub", "glyph": "deployed_code", "user": True,
     "without": "A low anonymous pull limit per IP, shared by every client behind the cache server",
     "with": "A higher limit even on the free plan; private images",
     "wire": "reg-hub logs in upstream with it (restarted for a few seconds when it changes)",
     "token": "a personal access token with Public Repo Read-only access",
     "link": "https://app.docker.com/settings/personal-access-tokens"},
    {"key": "ghcr", "name": "GHCR", "glyph": "dns", "user": True,
     "without": "Anonymous pulls of public images", "with": "Private images, fewer throttles",
     "wire": "reg-ghcr logs in upstream with it (restarted for a few seconds when it changes)",
     "token": "a classic personal access token with read:packages only",
     "link": "https://github.com/settings/tokens"},
    {"key": "hf", "name": "Hugging Face", "glyph": "neurology", "user": False,
     "without": "Public repos; anonymous rate limits; no gated models",
     "with": "Gated models (after accepting the licence with that account), higher limits, private repos",
     "wire": "the panel's prefetch jobs send it through Olah; clients pass their own HF_TOKEN",
     "token": "a read token",
     "link": "https://huggingface.co/settings/tokens"},
    {"key": "free", "name": "PyPI · PyTorch · quay · mcr · forgejo", "glyph": "check", "free": True,
     "without": "Fine anonymously", "with": "n/a"},
]
BY_KEY = {a["key"]: a for a in ACCOUNTS}
REGISTRY = {"dockerhub": ("docker.io", "cache-reg-hub"), "ghcr": ("ghcr.io", "cache-reg-ghcr")}


async def check(key: str, user: str, token: str) -> dict:
    """One cheap online request with the login: {ok: True/False/None (unreachable), user, note}.
    Goes through the egress (the environment's proxy), like the caches."""
    try:
        async with httpx.AsyncClient(timeout=15) as c:
            if key == "dockerhub":
                r = await c.get("https://auth.docker.io/token", auth=(user, token),
                                params={"service": "registry.docker.io", "scope": "repository:ratelimitpreview/test:pull"})
                if r.status_code == 200:
                    return {"ok": True, "user": user, "note": "Docker Hub accepted the login"}
            elif key == "ghcr":
                r = await c.get("https://api.github.com/user", headers={"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json"})
                if r.status_code == 200:
                    login = r.json().get("login") or user
                    scopes = [s.strip() for s in r.headers.get("x-oauth-scopes", "").split(",") if s.strip()]
                    if scopes and "read:packages" not in scopes and "write:packages" not in scopes:
                        return {"ok": False, "user": login, "note": f"the token lacks read:packages (has: {', '.join(scopes)})"}
                    wide = [s for s in scopes if s not in ("read:packages",)]
                    return {"ok": True, "user": login, "note": f"GitHub accepted the token{'; it can do more than read packages: ' + ', '.join(wide) if wide else ''}"}
            elif key == "hf":
                r = await c.get("https://huggingface.co/api/whoami-v2", headers={"Authorization": f"Bearer {token}"})
                if r.status_code == 200:
                    j = r.json()
                    role = ((j.get("auth") or {}).get("accessToken") or {}).get("role") or ""
                    return {"ok": True, "user": j.get("name") or "", "note": f"Hugging Face accepted the token{f' ({role})' if role else ''}"
                            + ("; it can write: a read token is enough" if role == "write" else "")}
            else:
                raise ValueError("unknown account")
    except httpx.HTTPError as e:
        return {"ok": None, "user": user, "note": f"not reachable from the server: {type(e).__name__}"}
    if r.status_code in (401, 403):
        return {"ok": False, "user": user, "note": "rejected: wrong user or token"}
    return {"ok": None, "user": user, "note": f"unexpected answer {r.status_code}"}


class Accounts:
    def __init__(self, cfg, store, vault, docker):
        self.cfg, self.store, self.vault, self.docker = cfg, store, vault, docker
        self.dir = cfg.state / "registry-login"
        with store.lock:
            store.db.execute("""CREATE TABLE IF NOT EXISTS accounts (key TEXT PRIMARY KEY, user TEXT, secret TEXT,
                                checked INTEGER, ok INTEGER, note TEXT)""")
            store.db.commit()

    def _row(self, key: str):
        with self.store.lock:
            return self.store.db.execute("SELECT user, secret, checked, ok, note FROM accounts WHERE key = ?", (key,)).fetchone()

    def view(self) -> list:
        out = []
        for a in ACCOUNTS:
            v = {k: a[k] for k in a}
            if a.get("free"):
                v["state"] = "free"
            else:
                row = self._row(a["key"])
                v["state"] = "set" if row and row[1] else "none"
                if row:
                    v.update(account=row[0] or "", checked=row[2], ok=None if row[3] is None else bool(row[3]), note=row[4] or "")
            out.append(v)
        return out

    def login(self, key: str):
        """(user, token) or None."""
        row = self._row(key)
        if not row or not row[1]:
            return None
        s = self.vault.open(row[1])
        return (row[0] or "", s.get("token", "")) if s.get("token") else None

    def token(self, key: str) -> str:
        lg = self.login(key)
        return lg[1] if lg else ""

    def write_files(self) -> None:
        """The registries' login files, from what is stored (an empty file: anonymous)."""
        for key, (up, _) in REGISTRY.items():
            d = self.dir / up
            d.mkdir(parents=True, exist_ok=True)
            lg = self.login(key)
            text = "" if not lg else \
                f"export REGISTRY_PROXY_USERNAME={shlex.quote(lg[0])}\nexport REGISTRY_PROXY_PASSWORD={shlex.quote(lg[1])}\n"
            p = d / "login.env"
            if p.exists() and p.read_text() == text:
                continue
            tmp = d / "login.env.tmp"
            tmp.write_text(text)
            try:
                tmp.chmod(0o600)
            except OSError:
                pass
            tmp.replace(p)

    async def _restart(self, key: str) -> str:
        if key not in REGISTRY:
            return ""
        self.write_files()
        name = REGISTRY[key][1]
        if not self.docker:
            return f"{name} not restarted (no Docker access here): restart it to use the login"
        await self.docker.stop(name)
        await self.docker.start(name)
        return f"{name} restarted with the login"

    async def save(self, key: str, user: str, token: str) -> dict:
        a = BY_KEY.get(key)
        if not a or a.get("free"):
            raise ValueError("unknown account")
        if not self.vault.key:
            raise ValueError("PANEL_SECRET_KEY is not set: logins cannot be stored")
        user, token = (user or "").strip(), (token or "").strip()
        old = self.login(key)
        if not token and old:
            token = old[1]                      # only the user name changed
        if not token:
            raise ValueError("the token")
        if a["user"] and not user:
            raise ValueError("the user name")
        res = await check(key, user, token)
        if res["ok"] is False:
            raise ValueError(res["note"])
        with self.store.lock:
            self.store.db.execute("INSERT OR REPLACE INTO accounts (key, user, secret, checked, ok, note) VALUES (?, ?, ?, ?, ?, ?)",
                                  (key, user or res["user"], self.vault.seal({"token": token}), int(time.time() * 1000),
                                   None if res["ok"] is None else int(res["ok"]), res["note"]))
            self.store.db.commit()
        res["restart"] = await self._restart(key)
        return res

    async def recheck(self, key: str) -> dict:
        lg = self.login(key)
        if not lg:
            raise ValueError("no login stored")
        res = await check(key, *lg)
        with self.store.lock:
            self.store.db.execute("UPDATE accounts SET checked = ?, ok = ?, note = ? WHERE key = ?",
                                  (int(time.time() * 1000), None if res["ok"] is None else int(res["ok"]), res["note"], key))
            self.store.db.commit()
        return res

    async def remove(self, key: str) -> dict:
        with self.store.lock:
            self.store.db.execute("DELETE FROM accounts WHERE key = ?", (key,))
            self.store.db.commit()
        return {"restart": await self._restart(key)}
