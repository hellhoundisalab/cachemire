"""Custom upstreams, added in the panel without code changes or deploys.

  python     a devpi mirror index root/<name> with that mirror_url, created and changed through
             devpi's API as root. The login goes into the mirror_url's user part (devpi keeps it in
             its database: ${CACHE_DATA}/devpi holds that secret too); Caddy never lets the index
             config (GET /root, /root/<name>) out, where devpi would show it.
  registry   the panel's own read-only pull-through proxy (pullthrough.py), storage in
             registry/<name>/ in the same layout as the Distribution proxies, so the scanner and the
             deletes treat it like any other upstream.

A record: name (part of the client URL), kind, base URL, login (sealed with PANEL_SECRET_KEY,
write-only), notes, on/off, the last check. Disabled: the registry answers 404, devpi's gate too.
"""
import base64
import re
import time
from urllib.parse import quote, urlsplit, urlunsplit

import httpx

KINDS = ("python", "registry")
NAME = re.compile(r"^[a-z][a-z0-9-]{1,30}$")
# a registry's name is the first path segment clients pull with, so it has a dot like a registry
# host (docker.io, ghcr.io): Docker Hub namespaces never have one, and localhost:5000/
# library/python (Docker Hub without its prefix) must keep reaching reg-hub
REG_NAME = re.compile(r"^(?=.{4,63}$)[a-z0-9]+(?:-[a-z0-9]+)*(?:\.[a-z0-9]+(?:-[a-z0-9]+)*)+$")
RESERVED = {"local", "pypi", "root", "v2", "library", "simple", "docker.io", "ghcr.io", "lscr.io", "quay.io",
            "data.forgejo.org", "mcr.microsoft.com"}
TOKEN_HINT = {"python": "a read-only token (for PyPI-style tokens the user is __token__)",
              "registry": "a read-only token or password (pull only)"}


def clean_url(kind: str, url: str) -> str:
    """The base URL as stored: https only (or http), no login in it; a registry without /v2."""
    url = (url or "").strip()
    parts = urlsplit(url)
    if parts.scheme not in ("https", "http") or not parts.hostname:
        raise ValueError("a URL starting with https://")
    if parts.username or parts.password:
        raise ValueError("put the login into its own fields, not into the URL")
    path = parts.path
    if kind == "registry":
        path = re.sub(r"/v2/?$", "", path).rstrip("/")
    elif not path.endswith("/"):
        path += "/"
    return urlunsplit((parts.scheme, parts.netloc, path, "", ""))


def with_login(url: str, login) -> str:
    """The mirror_url devpi gets: the login in the user part."""
    if not login:
        return url
    parts = urlsplit(url)
    user, token = login
    return urlunsplit((parts.scheme, f"{quote(user, safe='')}:{quote(token, safe='')}@{parts.netloc}", parts.path, "", ""))


def without_login(url: str) -> str:
    """Any URL that may carry a login (devpi's mirror_url), safe to show."""
    parts = urlsplit(url or "")
    if not parts.username and not parts.password:
        return url or ""
    return urlunsplit((parts.scheme, parts.hostname + (f":{parts.port}" if parts.port else ""), parts.path, parts.query, ""))


def client(**kw) -> httpx.AsyncClient:
    """Out to the internet: through the egress (the environment's proxy), like the caches."""
    return httpx.AsyncClient(timeout=httpx.Timeout(20, read=300), follow_redirects=True, trust_env=True, **kw)


class Remote:
    """An upstream registry's read API with its login: anonymous, Basic, or the Bearer token flow
    (WWW-Authenticate: Bearer realm=..,service=..,scope=.. -> a token for the scope, cached)."""

    def __init__(self, url: str, login=None):
        self.url, self.login = url.rstrip("/"), login
        self.tokens = {}            # scope -> (token, expires)
        self.basic = False

    def _basic(self) -> str:
        return "Basic " + base64.b64encode(f"{self.login[0]}:{self.login[1]}".encode()).decode()

    async def _token(self, c: httpx.AsyncClient, challenge: str, scope: str) -> str:
        params = dict(re.findall(r'(\w+)="([^"]*)"', challenge))
        realm = params.pop("realm", "")
        if not realm:
            raise ValueError("the registry asked for a token without saying where to get it")
        q = {"service": params.get("service", "")} if params.get("service") else {}
        if scope or params.get("scope"):
            q["scope"] = scope or params["scope"]
        r = await c.get(realm, params=q, headers={"Authorization": self._basic()} if self.login else {})
        if r.status_code in (401, 403):
            raise PermissionError("the registry rejected the login" if self.login else "the registry wants a login")
        r.raise_for_status()
        j = r.json()
        tok = j.get("token") or j.get("access_token")
        if not tok:
            raise ValueError("no token in the registry's answer")
        self.tokens[scope] = (tok, time.time() + max(30, int(j.get("expires_in") or 60)) - 15)
        return tok

    async def send(self, c: httpx.AsyncClient, method: str, path: str, scope: str = "", headers=None, stream: bool = False):
        """A request with whatever login the registry asks for (one retry after its challenge)."""
        h = dict(headers or {})
        tok = self.tokens.get(scope)
        if tok and tok[1] > time.time():
            h["Authorization"] = f"Bearer {tok[0]}"
        elif self.basic and self.login:
            h["Authorization"] = self._basic()
        url = self.url + path
        r = await c.send(c.build_request(method, url, headers=h), stream=stream)
        if r.status_code != 401:
            return r
        challenge = r.headers.get("www-authenticate", "")
        await r.aclose()
        if challenge.lower().startswith("bearer"):
            h["Authorization"] = f"Bearer {await self._token(c, challenge, scope)}"
        elif challenge.lower().startswith("basic") and self.login:
            self.basic = True
            h["Authorization"] = self._basic()
        else:
            raise PermissionError("the registry wants a login" if not self.login else "the registry rejected the login")
        r = await c.send(c.build_request(method, url, headers=h), stream=stream)
        if r.status_code == 401:
            await r.aclose()
            raise PermissionError("the registry rejected the login")
        return r


async def check(kind: str, url: str, login) -> dict:
    """One cheap request with the login: {ok: True/False/None (unreachable), note}."""
    try:
        async with client() as c:
            if kind == "registry":
                r = await Remote(url, login).send(c, "GET", "/v2/")
                if r.status_code == 200:
                    return {"ok": True, "note": "the registry answers" + (" and accepted the login" if login else "")}
                if r.status_code == 404:
                    return {"ok": False, "note": "no registry API at this URL (GET /v2/ is 404)"}
                return {"ok": None, "note": f"unexpected answer {r.status_code}"}
            auth = {"Authorization": "Basic " + base64.b64encode(f"{login[0]}:{login[1]}".encode()).decode()} if login else {}
            async with c.stream("GET", url, headers=auth) as r:
                code = r.status_code
            if code == 200:
                return {"ok": True, "note": "the index answers" + (" and accepted the login" if login else "")}
            if code in (401, 403):
                return {"ok": False, "note": "rejected: wrong user or token" if login else "the index wants a login"}
            if code == 404:
                return {"ok": False, "note": "nothing at this URL (404): a simple index ends in /simple/"}
            return {"ok": None, "note": f"unexpected answer {code}"}
    except PermissionError as e:
        return {"ok": False, "note": str(e)}
    except (httpx.HTTPError, ValueError) as e:
        return {"ok": None, "note": f"not reachable from the server: {type(e).__name__}"}


class Devpi:
    """devpi's API as root, for the mirror indexes of custom Python upstreams."""

    def __init__(self, url: str, password: str):
        self.url, self.password = url.rstrip("/"), password

    def _c(self) -> httpx.AsyncClient:
        if not self.password:
            raise ValueError("DEVPI_ROOT_PASSWORD is not set for the panel")
        auth = "Basic " + base64.b64encode(f"root:{self.password}".encode()).decode()
        return httpx.AsyncClient(timeout=60, trust_env=False, headers={"Authorization": auth, "Accept": "application/json", "Content-Type": "application/json"})

    async def indexes(self) -> set:
        async with self._c() as c:
            r = await c.get(f"{self.url}/root")
            r.raise_for_status()
            return set(r.json()["result"]["indexes"])

    async def create(self, name: str, mirror_url: str) -> None:
        async with self._c() as c:
            r = await c.put(f"{self.url}/root/{name}", json={"type": "mirror", "mirror_url": mirror_url, "volatile": False,
                                                             "mirror_no_project_list": True})
            if r.status_code not in (200, 201):
                raise ValueError(f"devpi did not create root/{name}: {r.status_code} {_msg(r)}")

    async def _patch(self, c, name: str, **change) -> None:
        r = await c.get(f"{self.url}/root/{name}")
        r.raise_for_status()
        cfg = r.json()["result"]
        cfg.pop("projects", None)
        cfg.update(change)
        r = await c.patch(f"{self.url}/root/{name}", json=cfg)
        if r.status_code != 200:
            raise ValueError(f"devpi did not change root/{name}: {r.status_code} {_msg(r)}")

    async def set_url(self, name: str, mirror_url: str) -> None:
        async with self._c() as c:
            await self._patch(c, name, mirror_url=mirror_url)

    async def delete(self, name: str) -> None:
        """A mirror index can only go once it is volatile; its cached files go with it."""
        async with self._c() as c:
            await self._patch(c, name, volatile=True)
            r = await c.delete(f"{self.url}/root/{name}")
            if r.status_code not in (200, 201, 204):
                raise ValueError(f"devpi did not delete root/{name}: {r.status_code} {_msg(r)}")


def _msg(r: httpx.Response) -> str:
    try:
        return r.json().get("message", "")[:200]
    except ValueError:
        return r.text[:200]


class Upstreams:
    def __init__(self, cfg, store, vault, devpi: Devpi):
        self.cfg, self.store, self.vault, self.devpi = cfg, store, vault, devpi
        self.remotes = {}
        self.changed = lambda: None          # main: the egress targets, a rescan
        with store.lock:
            store.db.execute("""CREATE TABLE IF NOT EXISTS upstreams (name TEXT PRIMARY KEY, kind TEXT, url TEXT, user TEXT,
                                secret TEXT, notes TEXT, enabled INTEGER, created INTEGER, checked INTEGER, ok INTEGER, note TEXT)""")
            store.db.commit()

    # ---------- reading ----------

    def _rows(self, where: str = "", args=()) -> list:
        with self.store.lock:
            rows = self.store.db.execute(f"SELECT name, kind, url, user, secret, notes, enabled, created, checked, ok, note FROM upstreams {where} ORDER BY name", args).fetchall()
        return [dict(zip(("name", "kind", "url", "user", "secret", "notes", "enabled", "created", "checked", "ok", "note"), r)) for r in rows]

    def get(self, name: str):
        rows = self._rows("WHERE name = ?", (name,))
        return rows[0] if rows else None

    def view(self) -> list:
        """What the page sees: never the secret."""
        out = []
        for r in self._rows():
            out.append({"name": r["name"], "kind": r["kind"], "url": r["url"], "user": r["user"] or "", "loginSet": bool(r["secret"]),
                        "notes": r["notes"] or "", "enabled": bool(r["enabled"]), "created": r["created"], "checked": r["checked"],
                        "ok": None if r["ok"] is None else bool(r["ok"]), "note": r["note"] or "",
                        "client": client_line(r["kind"], r["name"])})
        return out

    def names(self, kind: str, enabled_only: bool = False) -> list:
        return [r["name"] for r in self._rows() if r["kind"] == kind and (r["enabled"] or not enabled_only)]

    def login(self, r: dict):
        if not r or not r["secret"]:
            return None
        s = self.vault.open(r["secret"])
        return (r["user"] or "", s.get("token", "")) if s.get("token") else None

    def remote(self, name: str):
        """The Remote for an enabled registry upstream (kept: it caches tokens), or None."""
        r = self.get(name)
        if not r or r["kind"] != "registry" or not r["enabled"]:
            return None
        key = (r["url"], r["user"], r["secret"])
        have = self.remotes.get(name)
        if not have or have[0] != key:
            have = self.remotes[name] = (key, Remote(r["url"], self.login(r)))
        return have[1]

    def hosts(self) -> dict:
        """name -> [host] for the egress rules (an upstream is a target there too)."""
        return {r["name"]: [urlsplit(r["url"]).hostname] for r in self._rows()}

    # ---------- changing ----------

    async def save(self, name: str, body: dict, new: bool) -> dict:
        name = (name or "").strip().lower()
        old = self.get(name)
        if new:
            kind = body.get("kind")
            if kind not in KINDS:
                raise ValueError("kind: python or registry")
            if kind == "registry" and (not REG_NAME.match(name) or name in RESERVED):
                raise ValueError("a name with a dot, like a registry host: nexus.work, friend.reg (lowercase letters, digits, dashes)")
            if kind == "python" and (not NAME.match(name) or name in RESERVED or name.startswith("pytorch")):
                raise ValueError("a name of lowercase letters, digits and dashes (2–31), not pypi, local or pytorch-…")
            if old:
                raise ValueError(f"{name} exists already")
        else:
            if not old:
                raise ValueError(f"no upstream {name}")
            kind = old["kind"]
        url = clean_url(kind, body.get("url") or (old or {}).get("url") or "")
        user = (body.get("user") or "").strip()
        token = (body.get("token") or "").strip()
        keep = old and not token and not body.get("clearLogin")
        login = self.login(old) if keep else (user, token) if token else None
        if login and keep:
            login = (user or login[0], login[1])
        if token and not user:
            raise ValueError("the user name (for a token alone, e.g. __token__ or the account name)")
        if login and not self.vault.key:
            raise ValueError("PANEL_SECRET_KEY is not set: logins cannot be stored")
        res = await check(kind, url, login)
        if res["ok"] is False:
            raise ValueError(res["note"])
        if kind == "python":
            if new:
                if name in await self.devpi.indexes():
                    raise ValueError(f"devpi has an index root/{name} already")
                await self.devpi.create(name, with_login(url, login))
            elif url != old["url"] or login != self.login(old):
                await self.devpi.set_url(name, with_login(url, login))
        now = int(time.time() * 1000)
        with self.store.lock:
            self.store.db.execute("""INSERT OR REPLACE INTO upstreams (name, kind, url, user, secret, notes, enabled, created, checked, ok, note)
                                     VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                                  (name, kind, url, login[0] if login else "", self.vault.seal({"token": login[1]}) if login else "",
                                   (body.get("notes") if "notes" in body else (old or {}).get("notes")) or "",
                                   1 if (old is None or old["enabled"]) else 0, (old or {}).get("created") or now,
                                   now, None if res["ok"] is None else int(res["ok"]), res["note"]))
            self.store.db.commit()
        self.changed()
        return res

    async def recheck(self, name: str) -> dict:
        r = self.get(name)
        if not r:
            raise ValueError(f"no upstream {name}")
        res = await check(r["kind"], r["url"], self.login(r))
        with self.store.lock:
            self.store.db.execute("UPDATE upstreams SET checked = ?, ok = ?, note = ? WHERE name = ?",
                                  (int(time.time() * 1000), None if res["ok"] is None else int(res["ok"]), res["note"], name))
            self.store.db.commit()
        return res

    def enable(self, name: str, on: bool) -> None:
        if not self.get(name):
            raise ValueError(f"no upstream {name}")
        with self.store.lock:
            self.store.db.execute("UPDATE upstreams SET enabled = ? WHERE name = ?", (1 if on else 0, name))
            self.store.db.commit()
        self.changed()

    async def remove(self, name: str) -> dict:
        """The record; a Python index goes from devpi with its files. A registry's storage stays
        for the caller to delete (a job) if asked."""
        r = self.get(name)
        if not r:
            raise ValueError(f"no upstream {name}")
        if r["kind"] == "python":
            if name in await self.devpi.indexes():
                await self.devpi.delete(name)
        with self.store.lock:
            self.store.db.execute("DELETE FROM upstreams WHERE name = ?", (name,))
            self.store.db.commit()
        self.remotes.pop(name, None)
        self.changed()
        return {"kind": r["kind"]}

    # ---------- devpi's gate (Caddy forward_auth for pypi.example.invalid) ----------

    def gate(self, path: str) -> bool:
        """May this request through to devpi? Not the index or user config (devpi shows the
        mirror_url there, login included), not a disabled custom index."""
        parts = [p for p in path.split("?", 1)[0].split("/") if p]
        if 1 <= len(parts) <= 2 and not parts[-1].startswith("+"):
            return False
        if len(parts) >= 2 and parts[0] == "root":
            r = self.get(parts[1])
            if r and r["kind"] == "python" and not r["enabled"]:
                return False
        return True


def client_line(kind: str, name: str) -> str:
    from ..config import Config
    cfg = Config()
    return f"{cfg.public_pypi_url}/root/{name}/+simple/" if kind == "python" else f"{cfg.public_registry_host}/{name}/"
