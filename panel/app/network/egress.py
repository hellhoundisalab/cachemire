"""Proxies: every cache downloads through one egress (mihomo, service `egress`), and the panel
owns its configuration: a registry of proxies, groups with failover, and rules (by upstream or by
destination host). A change is rendered, applied through mihomo's REST controller and kept only if
mihomo takes it; a config after which no proxy answers is rolled back.

  proxies   name, type (direct, http, socks5, vless, trojan, ss, vmess, hysteria2), server, port and
            the type's options; the secret parts (uuid, password, ...) encrypted with PANEL_SECRET_KEY,
            never shown again
  groups    an ordered list of proxies: fallback (first healthy wins), url-test (lowest latency) or
            select (pinned by hand), with a health-check URL
  rules     first match wins: upstream (Docker Hub, PyPI, ... -> the hosts it uses), host pattern,
            default

mihomo reads YAML; the config is written as JSON, which is YAML too.
"""
import asyncio
import base64
import hashlib
import json
import logging
import os
import re
import secrets
import time
from functools import wraps
from urllib.parse import parse_qs, unquote, urlsplit

import httpx
import yaml

log = logging.getLogger("panel.egress")

TYPES = ("direct", "http", "socks5", "vless", "trojan", "ss", "vmess", "hysteria2", "openvpn")
SECRET_KEYS = ("uuid", "password", "obfs-password", "private-key", "pre-shared-key", "ovpn")
MODES = ("fallback", "url-test", "select")
NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,40}$")

# what each upstream reaches, redirects included (blob storage, CDNs, Xet)
UPSTREAMS = {
    "Docker Hub": ["registry-1.docker.io", "auth.docker.io", "production.cloudflare.docker.com", "*.r2.cloudflarestorage.com"],
    "GHCR": ["ghcr.io", "pkg-containers.githubusercontent.com"],
    "Quay": ["quay.io", "*.quay.io", "quay-registry.s3.amazonaws.com"],
    "MCR": ["mcr.microsoft.com", "*.data.mcr.microsoft.com"],
    "Forgejo": ["data.forgejo.org", "code.forgejo.org"],
    "PyPI": ["pypi.org", "files.pythonhosted.org"],
    "PyTorch": ["download.pytorch.org", "download-r2.pytorch.org"],
    "Hugging Face": ["huggingface.co", "*.huggingface.co", "*.hf.co"],
}
CUSTOM_TARGETS = set()


def set_custom(hosts: dict) -> None:
    """each custom upstream is a rule target with its host (name -> [host])."""
    for k in CUSTOM_TARGETS - set(hosts):
        UPSTREAMS.pop(k, None)
    for k, v in hosts.items():
        if k not in UPSTREAMS or k in CUSTOM_TARGETS:
            UPSTREAMS[k] = v
    CUSTOM_TARGETS.clear()
    CUSTOM_TARGETS.update(k for k in hosts if UPSTREAMS.get(k) == hosts[k])


CACHE_UPSTREAM = {"docker.io": "Docker Hub", "ghcr.io": "GHCR", "quay.io": "Quay", "mcr.microsoft.com": "MCR", "data.forgejo.org": "Forgejo"}


# ---------- secrets ----------

class Vault:
    """AES-GCM with a key from PANEL_SECRET_KEY (the vault's master key for logins)."""

    def __init__(self, master: str):
        self.key = hashlib.sha256(master.encode()).digest() if master else None

    def seal(self, data: dict) -> str:
        if not data:
            return ""
        if not self.key:
            raise ValueError("PANEL_SECRET_KEY is not set: the panel cannot store a login")
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM
        nonce = os.urandom(12)
        return base64.b64encode(nonce + AESGCM(self.key).encrypt(nonce, json.dumps(data).encode(), b"panel-proxy")).decode()

    def open(self, blob: str) -> dict:
        if not blob:
            return {}
        if not self.key:
            raise ValueError("PANEL_SECRET_KEY is not set: stored logins cannot be read")
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM
        raw = base64.b64decode(blob)
        return json.loads(AESGCM(self.key).decrypt(raw[:12], raw[12:], b"panel-proxy"))


# ---------- links ----------

def _q(qs: dict, k: str, default=""):
    return (qs.get(k) or [default])[0]


def _b64(s: str) -> str:
    s = s.strip().replace("-", "+").replace("_", "/")
    return base64.b64decode(s + "=" * (-len(s) % 4)).decode()


def parse_link(link: str) -> dict:
    """A share link -> {name, type, server, port, options, secret}. Raises ValueError."""
    link = link.strip()
    scheme = link.split("://", 1)[0].lower()
    if scheme == "vmess":
        j = json.loads(_b64(link[8:]))
        opts = {"alterId": int(j.get("aid") or 0), "cipher": j.get("scy") or "auto", "network": j.get("net") or "tcp",
                "tls": j.get("tls") == "tls", "servername": j.get("sni") or j.get("host") or ""}
        if opts["network"] == "ws":
            opts["ws-opts"] = {"path": j.get("path") or "/", "headers": {"Host": j.get("host")} if j.get("host") else {}}
        return {"name": j.get("ps") or j.get("add"), "type": "vmess", "server": j["add"], "port": int(j["port"]), "options": opts, "secret": {"uuid": j["id"]}}
    u = urlsplit(link)
    name = unquote(u.fragment) or u.hostname or ""
    qs = parse_qs(u.query)
    if scheme == "ss":
        if u.username and not u.password and "@" in link:
            method, _, pw = _b64(unquote(u.username)).partition(":")          # SIP002: base64(method:password)@host:port
            server, port = u.hostname, u.port
        else:
            inner = _b64(link[5:].split("#")[0].split("?")[0])                # legacy: base64(method:password@host:port)
            cred, _, hp = inner.rpartition("@")
            method, _, pw = cred.partition(":")
            server, _, port = hp.rpartition(":")
        return {"name": name, "type": "ss", "server": server, "port": int(port), "options": {"cipher": method, "udp": True}, "secret": {"password": pw}}
    if scheme in ("socks", "socks5", "http", "https"):
        opts = {"tls": scheme == "https"} if scheme in ("http", "https") else {"udp": True}
        if u.username:
            opts["username"] = unquote(u.username)
        return {"name": name, "type": "http" if scheme in ("http", "https") else "socks5", "server": u.hostname,
                "port": u.port or (443 if scheme == "https" else 1080 if scheme.startswith("socks") else 80), "options": opts,
                "secret": {"password": unquote(u.password)} if u.password else {}}
    if not u.hostname or not u.port:
        raise ValueError("the link has no server:port")
    net = _q(qs, "type", "tcp")
    if scheme == "vless":
        sec = _q(qs, "security", "none")
        opts = {"network": net, "udp": True, "tls": sec in ("tls", "reality"), "servername": _q(qs, "sni"),
                "client-fingerprint": _q(qs, "fp", "chrome")}
        if _q(qs, "flow"):
            opts["flow"] = _q(qs, "flow")
        if sec == "reality":
            opts["reality-opts"] = {"public-key": _q(qs, "pbk"), "short-id": _q(qs, "sid")}
        _transport(opts, net, qs)
        return {"name": name, "type": "vless", "server": u.hostname, "port": u.port, "options": opts, "secret": {"uuid": unquote(u.username or "")}}
    if scheme == "trojan":
        opts = {"network": net, "udp": True, "sni": _q(qs, "sni") or u.hostname, "client-fingerprint": _q(qs, "fp", "chrome")}
        _transport(opts, net, qs)
        return {"name": name, "type": "trojan", "server": u.hostname, "port": u.port, "options": opts, "secret": {"password": unquote(u.username or "")}}
    if scheme in ("hysteria2", "hy2"):
        opts = {"sni": _q(qs, "sni") or u.hostname, "skip-cert-verify": _q(qs, "insecure") == "1"}
        sec = {"password": unquote(u.username or "")}
        if _q(qs, "obfs"):
            opts["obfs"] = _q(qs, "obfs")
            sec["obfs-password"] = _q(qs, "obfs-password")
        return {"name": name, "type": "hysteria2", "server": u.hostname, "port": u.port, "options": opts, "secret": sec}
    raise ValueError(f"unknown link type {scheme}://")


def _transport(opts: dict, net: str, qs: dict) -> None:
    if net == "ws":
        opts["ws-opts"] = {"path": _q(qs, "path", "/"), **({"headers": {"Host": _q(qs, "host")}} if _q(qs, "host") else {})}
    elif net == "grpc":
        opts["grpc-opts"] = {"grpc-service-name": _q(qs, "serviceName")}
    elif net in ("xhttp", "splithttp"):
        opts["network"] = "xhttp"
        opts["xhttp-opts"] = {"path": _q(qs, "path", "/"), **({"host": _q(qs, "host")} if _q(qs, "host") else {})}


def links_from_subscription(text: str) -> list:
    """A subscription body: share links, one per line, often base64 as a whole."""
    t = text.strip()
    if "://" not in t:
        try:
            t = _b64(t)
        except (ValueError, UnicodeDecodeError):
            return []
    return [l.strip() for l in t.splitlines() if "://" in l]


def safe_name(name: str, taken) -> str:
    base = re.sub(r"[^A-Za-z0-9_.-]+", "-", name or "proxy").strip("-.")[:30] or "proxy"
    n, i = base, 2
    while n.lower() in {t.lower() for t in taken} or n.lower() in ("direct", "reject"):
        n, i = f"{base}-{i}", i + 1
    return n


# ---------- rules ----------

def host_rule(pattern: str):
    """A host pattern as a mihomo rule kind + payload."""
    p = pattern.strip().lower()
    if p.startswith("*.") and "*" not in p[2:]:
        return "DOMAIN-SUFFIX", p[2:]
    if "*" in p:
        return "DOMAIN-WILDCARD", p
    return "DOMAIN", p


def host_matches(pattern: str, host: str) -> bool:
    kind, p = host_rule(pattern)
    host = host.lower()
    if kind == "DOMAIN":
        return host == p
    if kind == "DOMAIN-SUFFIX":
        return host == p or host.endswith("." + p)
    return re.fullmatch(re.escape(p).replace(r"\*", "[^.]*"), host) is not None


def match(rules: list, host: str):
    """(rule, target) for a host, as mihomo will pick it: first match wins."""
    for r in rules:
        if r["kind"] == "default":
            return r, r["target"]
        pats = UPSTREAMS.get(r["match"], []) if r["kind"] == "upstream" else [r["match"]]
        if any(host_matches(p, host) for p in pats):
            return r, r["target"]
    return None, "direct"


# ---------- the registry ----------

def serialized(method):
    @wraps(method)
    async def run(self, *args, **kwargs):
        async with self._changes:
            return await method(self, *args, **kwargs)
    return run


class Egress:
    def __init__(self, cfg, store, problems, emit):
        self.cfg, self.store, self.problems, self.emit = cfg, store, problems, emit
        self._changes = asyncio.Lock()
        self.vault = Vault(cfg.secret_key)
        self.dir = cfg.state / "egress"
        self.status = {"ok": None, "version": None, "applied": None, "error": ""}
        self.live = {}            # proxy -> {alive, delay, conns, speed, today, spark}
        self.groups_now = {}
        self.failovers = []
        self._last = {}           # connection id -> bytes seen
        self._day = time.strftime("%Y-%m-%d")
        with store.lock:
            store.db.executescript("""
                CREATE TABLE IF NOT EXISTS proxies (name TEXT PRIMARY KEY, type TEXT, server TEXT, port INTEGER, options TEXT,
                    secret TEXT, notes TEXT DEFAULT '', enabled INTEGER DEFAULT 1, created INTEGER);
                CREATE TABLE IF NOT EXISTS pgroups (name TEXT PRIMARY KEY, mode TEXT, members TEXT, url TEXT, pos INTEGER);
                CREATE TABLE IF NOT EXISTS prules (pos INTEGER PRIMARY KEY, kind TEXT, match TEXT, target TEXT);
                CREATE TABLE IF NOT EXISTS pconfig (id INTEGER PRIMARY KEY CHECK (id = 1), good TEXT, applied INTEGER);
            """)
            if not store.db.execute("SELECT 1 FROM prules").fetchone():
                store.db.execute("INSERT INTO prules (pos, kind, match, target) VALUES (0, 'default', '', 'direct')")
            store.db.commit()
            row = store.db.execute("SELECT applied FROM pconfig WHERE id = 1").fetchone()
        self.status["applied"] = row[0] if row else None
        self.controller = self._controller_secret()
        self.ensure_file()
        self.vpn = None            # the OpenVPN slot (vpn.Vpn), set by the panel

    @property
    def enabled(self) -> bool:
        return bool(self.cfg.egress_url)

    def _controller_secret(self) -> str:
        p = self.cfg.state / "egress-controller.key"
        try:
            return p.read_text().strip()
        except OSError:
            key = secrets.token_urlsafe(24)
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(key)
            return key

    # ---------- reading ----------

    def proxies(self, with_secret=False) -> list:
        with self.store.lock:
            rows = self.store.db.execute("SELECT name, type, server, port, options, secret, notes, enabled FROM proxies ORDER BY created").fetchall()
        out = [{"name": "direct", "type": "direct", "server": "", "port": 0, "options": {}, "notes": "direct route without a proxy",
                "enabled": True, "loginSet": False, "builtin": True}]
        for name, typ, server, port, options, secret, notes, enabled in rows:
            p = {"name": name, "type": typ, "server": server, "port": port, "options": json.loads(options or "{}"), "notes": notes or "",
                 "enabled": bool(enabled), "loginSet": bool(secret)}
            if with_secret:
                p["secret"] = self.vault.open(secret)
            out.append(p)
        return out

    def groups(self) -> list:
        with self.store.lock:
            rows = self.store.db.execute("SELECT name, mode, members, url FROM pgroups ORDER BY pos, name").fetchall()
        return [{"name": n, "mode": m, "members": json.loads(mem), "url": url, "now": self.groups_now.get(n)} for n, m, mem, url in rows]

    def rules(self) -> list:
        with self.store.lock:
            rows = self.store.db.execute("SELECT kind, match, target FROM prules ORDER BY pos").fetchall()
        return [{"kind": k, "match": m, "target": t} for k, m, t in rows]

    def view(self) -> dict:
        ps = self.proxies()
        for p in ps:
            p["live"] = self.live.get(p["name"], {})
            if p["type"] == "openvpn" and self.vpn:
                p["vpn"] = self.vpn.status()
            p["usedBy"] = [g["name"] for g in self.groups() if p["name"] in g["members"]] + \
                          [f'rule {i + 1}' for i, r in enumerate(self.rules()) if r["target"] == p["name"]]
        return {"proxies": ps, "groups": self.groups(), "rules": self.rules(), "upstreams": UPSTREAMS, "status": self.status,
                "failovers": self.failovers[:30], "enabled": self.enabled, "canStoreLogins": bool(self.vault.key)}

    def targets(self) -> set:
        return {"direct"} | {p["name"] for p in self.proxies()} | {g["name"] for g in self.groups()}

    def route(self, host: str) -> str:
        """Where a host's traffic goes now: 'direct', 'vienna', 'hf-cdn → vienna'."""
        _, target = match(self.rules(), host)
        now = self.groups_now.get(target)
        return f"{target} → {now}" if now else target

    # ---------- the mihomo config ----------

    def render(self, proxies=None, groups=None, rules=None) -> dict:
        proxies = proxies if proxies is not None else self.proxies(with_secret=True)
        groups = groups if groups is not None else self.groups()
        rules = rules if rules is not None else self.rules()
        enabled = {p["name"] for p in proxies if p["enabled"]}
        ref = lambda n: "DIRECT" if n == "direct" else n
        out_proxies = []
        for p in proxies:
            if p["type"] == "direct" or p["name"] not in enabled:
                continue
            if p["type"] == "openvpn":
                # mihomo reaches it as socks5 on the cache-vpn container; the tunnel is that container's
                out_proxies.append({"name": p["name"], "type": "socks5", "server": p["server"], "port": p["port"], "udp": False})
                continue
            out_proxies.append({"name": p["name"], "type": p["type"], "server": p["server"], "port": p["port"], **p["options"], **p.get("secret", {})})
        gnames = {g["name"] for g in groups}
        out_groups = []
        for g in groups:
            members = ["DIRECT" if m == "direct" else m for m in g["members"] if m == "direct" or m in enabled]
            if not members:
                members = ["REJECT"]
            grp = {"name": g["name"], "type": g["mode"], "proxies": members}
            if g["mode"] in ("fallback", "url-test"):
                grp.update(url=g["url"] or "https://www.gstatic.com/generate_204", interval=300, timeout=5000, lazy=False)
            out_groups.append(grp)
        valid = {"DIRECT", "REJECT", "DNS", "BLOCK"} | enabled | gnames
        out_rules = []
        for r in rules:
            t = r["target"]
            if t == "direct":
                t = "DIRECT"
            elif t in gnames:
                # Group names are preserved as-is in rules
                t = t
            elif t not in valid:
                t = "REJECT"
            else:
                t = "DIRECT" if t == "direct" else t
            if r["kind"] == "default":
                out_rules.append(f"MATCH,{t}")
                break
            pats = UPSTREAMS.get(r["match"], []) if r["kind"] == "upstream" else [r["match"]]
            for pat in pats:
                kind, payload = host_rule(pat)
                out_rules.append(f"{kind},{payload},{t}")
        if not out_rules or not out_rules[-1].startswith("MATCH,"):
            out_rules.append("MATCH,DIRECT")
        return {
            "mixed-port": 7890, "allow-lan": True, "bind-address": "*", "mode": "rule", "log-level": "warning", "ipv6": False,
            "external-controller": "0.0.0.0:9090", "secret": self.controller,
            "geodata-mode": False, "geo-auto-update": False, "unified-delay": True, "tcp-concurrent": True,
            "profile": {"store-selected": True},
            "proxies": out_proxies, "proxy-groups": out_groups, "rules": out_rules,
        }

    def write_file(self, conf: dict) -> None:
        self.dir.mkdir(parents=True, exist_ok=True)
        self._replace_file(json.dumps(conf, indent=1).encode())

    def _replace_file(self, content):
        tmp = self.dir / "config.yaml.tmp"
        tmp.write_bytes(content)
        try:
            tmp.chmod(0o600)
        except OSError:
            pass
        os.replace(tmp, self.dir / "config.yaml")

    def ensure_file(self) -> None:
        """mihomo waits for its config: the first one (everything direct) comes from here."""
        if not (self.dir / "config.yaml").exists():
            with self.store.lock:
                row = self.store.db.execute("SELECT good FROM pconfig WHERE id=1").fetchone()
            self.write_file(json.loads(row[0]) if row else self.render())

    def _headers(self):
        return {"Authorization": f"Bearer {self.controller}"}

    async def _put(self, conf: dict) -> None:
        async with httpx.AsyncClient(timeout=20, trust_env=False) as c:
            r = await c.put(f"{self.cfg.egress_url}/configs", params={"force": "true"}, headers=self._headers(),
                            json={"path": "", "payload": json.dumps(conf)})
        if r.status_code not in (200, 204):
            try:
                msg = r.json().get("message") or r.text
            except ValueError:
                msg = r.text
            raise ValueError(f"mihomo refused the config: {msg[:300]}")

    @serialized
    async def apply(self, proxies=None, groups=None, rules=None, check=True) -> dict:
        return await self._apply(proxies, groups, rules, check)

    async def _apply(self, proxies=None, groups=None, rules=None, check=True, persist=None):
        conf = self.render(proxies, groups, rules)
        path = self.dir / "config.yaml"
        previous = path.read_bytes()
        baseline = yaml.safe_load(previous)
        if not isinstance(baseline, dict) or not baseline.get("rules"):
            raise ValueError("cannot establish previous egress configuration")
        stamp = int(time.time() * 1000)
        accepted = written = False
        try:
            if self.enabled:
                await self._put(conf)
                accepted = True
                if rules is not None and check:
                    targets = {r.rsplit(",", 1)[1] for r in conf["rules"]} - {"DIRECT", "REJECT"}
                    for target in sorted(targets):
                        if await self.delay(target, self.cfg.egress_check_url) is None:
                            raise ValueError(f"route {target} failed its health check")
                if check and conf["proxies"] and not any((await self.check_all(conf)).values()):
                    raise ValueError("no proxy answered with the new config")
            self.write_file(conf)
            written = True
            with self.store.lock:
                with self.store.db:
                    if persist:
                        persist(self.store.db)
                    if self.enabled:
                        self.store.db.execute("INSERT OR REPLACE INTO pconfig VALUES (1, ?, ?)", (json.dumps(conf), stamp))
        except BaseException as exc:
            if written:
                self._replace_file(previous)
            if accepted:
                try:
                    await self._put(baseline)
                except Exception as restore:
                    self.status.update(ok=False, error="controller rollback unconfirmed")
                    raise ValueError("controller rollback unconfirmed") from restore
                self.problems.report("egress:rollback", "error", "Egress config rejected", "Previous config restored",
                                     "egress", message=str(exc), actions=("ack",))
                if isinstance(exc, ValueError):
                    raise ValueError(f"{exc}: rolled back") from exc
            if isinstance(exc, httpx.HTTPError):
                self.status.update(ok=False, error="controller change unconfirmed")
            raise
        if self.enabled:
            self.problems.clear("egress:rollback")
            self.status.update(ok=True, applied=stamp, error="")
            self.emit("egress", {"applied": True})
        return self.status

    async def check_all(self, conf=None) -> dict:
        conf = conf or self.render()
        out = {}
        for p in conf["proxies"]:
            out[p["name"]] = (await self.delay(p["name"], self.cfg.egress_check_url)) is not None
        return out

    async def delay(self, name: str, url="https://www.gstatic.com/generate_204"):
        """mihomo's own delay test through one proxy, in ms (None: no answer)."""
        target = "DIRECT" if name == "direct" else name
        try:
            async with httpx.AsyncClient(timeout=12, trust_env=False) as c:
                r = await c.get(f"{self.cfg.egress_url}/proxies/{target}/delay", params={"url": url, "timeout": 6000}, headers=self._headers())
            return r.json().get("delay") if r.status_code == 200 else None
        except (httpx.HTTPError, ValueError):
            return None

    async def check(self, name: str) -> dict:
        """'Check now': the proxy itself, then every group holding it on the group's own URL (mihomo
        keeps liveness per test URL, so only the group's check moves a fallback group)."""
        out = {"delay": await self.delay(name), "groups": {}}
        for g in self.groups():
            if name not in g["members"]:
                continue
            try:
                async with httpx.AsyncClient(timeout=15, trust_env=False) as c:
                    r = await c.get(f"{self.cfg.egress_url}/group/{g['name']}/delay", headers=self._headers(),
                                    params={"url": g["url"] or "https://www.gstatic.com/generate_204", "timeout": 5000})
                out["groups"][g["name"]] = r.json() if r.status_code == 200 else {}
            except (httpx.HTTPError, ValueError):
                out["groups"][g["name"]] = {}
        await self.poll()
        return out

    # ---------- changes from the page ----------

    def _check_target(self, t: str, extra=()) -> None:
        if t not in self.targets() | set(extra):
            raise ValueError(f"unknown proxy or group {t!r}")

    @serialized
    async def install_proxy(self, body):
        added = await self.add_proxy(body)
        try:
            await self._apply(check=body.get("type") != "openvpn")
        except BaseException:
            with self.store.lock:
                with self.store.db:
                    self.store.db.executemany("DELETE FROM proxies WHERE name=?", [(n,) for n in added])
            if body.get("type") == "openvpn":
                await self.sync_vpn()
            raise
        return added

    async def add_proxy(self, body: dict) -> list:
        """From a link, a subscription URL, or fields. Returns the names added."""
        recs = []
        if body.get("link"):
            text = body["link"].strip()
            if re.match(r"^https?://", text) and not re.search(r"@", text.split("?")[0]):
                async with httpx.AsyncClient(timeout=20, follow_redirects=True) as c:      # through the egress (environment)
                    r = await c.get(text)
                r.raise_for_status()
                links = links_from_subscription(r.text)
                if not links:
                    raise ValueError("the subscription has no links the panel understands")
            else:
                links = [l for l in text.splitlines() if l.strip()]
            recs = [parse_link(l) for l in links]
        elif body.get("type") == "openvpn":
            recs = [self._openvpn(body)]
        else:
            typ = body.get("type")
            if typ not in TYPES or typ == "direct":
                raise ValueError("type: http, socks5, vless, trojan, ss, vmess or hysteria2 (or paste a link)")
            opts = body.get("options") or {}
            secret = {k: v for k, v in (body.get("secret") or {}).items() if k in SECRET_KEYS and v}
            recs = [{"name": body.get("name"), "type": typ, "server": body.get("server"), "port": int(body.get("port") or 0), "options": opts, "secret": secret}]
        added = []
        taken = [p["name"] for p in self.proxies()]
        for rec in recs:
            if not rec["server"] or not (0 < int(rec["port"]) < 65536):
                raise ValueError("server and port are required")
            name = safe_name(body.get("name") if len(recs) == 1 and body.get("name") else rec["name"], taken + added)
            sealed = self.vault.seal(rec["secret"])
            with self.store.lock:
                self.store.db.execute("INSERT INTO proxies (name, type, server, port, options, secret, notes, enabled, created) VALUES (?, ?, ?, ?, ?, ?, ?, 1, ?)",
                                      (name, rec["type"], rec["server"], int(rec["port"]), json.dumps(rec["options"]), sealed, body.get("notes") or "", int(time.time() * 1000)))
                self.store.db.commit()
            added.append(name)
        log.info("proxies added: %s", ", ".join(added))
        if any(r["type"] == "openvpn" for r in recs):
            await self.sync_vpn()
        return added

    def _openvpn(self, body: dict, old=None) -> dict:
        """The record of the one OpenVPN slot, from a pasted .ovpn (cleaned) and a login."""
        from ..network.vpn import clean
        if not self.vpn:
            raise ValueError("no OpenVPN slot here")
        other = next((p for p in self.proxies() if p["type"] == "openvpn" and (not old or p["name"] != old["name"])), None)
        if other:
            raise ValueError(f"one OpenVPN slot, and {other['name']} has it: change or delete that one")
        sec = body.get("secret") or {}
        text = sec.get("ovpn") or ""
        if old and not text:
            text = old["secret"].get("ovpn", "")
        ovpn, info = clean(text)
        if "options" in body:
            user = ((body.get("options") or {}).get("username") or "").strip()
        else:
            user = (old or {}).get("options", {}).get("username", "")
        password = sec.get("password") or ((old or {}).get("secret") or {}).get("password", "")
        if info["login"] and not (user and password):
            raise ValueError("this server asks for a user and password (auth-user-pass): fill both in")
        name = body.get("name") or (old or {}).get("name") or f"openvpn-{info['remotes'][0]['host'].split('.')[0]}"
        return {"name": name, "type": "openvpn", "server": self.vpn.host, "port": self.vpn.port,
                "options": {"username": user, "remotes": info["remotes"]} if user else {"remotes": info["remotes"]},
                "secret": {"ovpn": ovpn, **({"password": password} if password else {})}}

    async def sync_vpn(self) -> None:
        """cache-vpn gets the files of the openvpn proxy (or none), restarted when they changed."""
        if self.vpn:
            p = next((p for p in self.proxies(with_secret=True) if p["type"] == "openvpn"), None)
            await self.vpn.sync(p)

    @serialized
    async def update_proxy(self, name: str, body: dict) -> None:
        cur = next((p for p in self.proxies(with_secret=True) if p["name"] == name), None)
        if not cur or cur.get("builtin"):
            raise ValueError("no such proxy (direct cannot be changed)")
        if cur["type"] == "openvpn" and (body.get("secret") or "options" in body):
            rec = self._openvpn({**body, "name": name}, old=cur)
            body = {**body, "options": rec["options"], "secret": rec["secret"]}
        fields, args = [], []
        for k in ("notes", "enabled", "server", "port"):
            if k in body:
                fields.append(f"{k} = ?")
                args.append(int(bool(body[k])) if k == "enabled" else body[k])
        if body.get("options") is not None:
            fields.append("options = ?")
            args.append(json.dumps(body["options"]))
        new_secret = {k: v for k, v in (body.get("secret") or {}).items() if k in SECRET_KEYS and v}
        if new_secret:
            fields.append("secret = ?")
            args.append(self.vault.seal(new_secret))
        if not fields:
            return
        with self.store.lock:
            before = self.store.db.execute("SELECT * FROM proxies WHERE name = ?", (name,)).fetchone()
            self.store.db.execute(f"UPDATE proxies SET {', '.join(fields)} WHERE name = ?", (*args, name))
            self.store.db.commit()
        try:
            await self._apply(check=cur["type"] != "openvpn")      # a tunnel takes a moment to come up
        except Exception:
            with self.store.lock:
                self.store.db.execute("INSERT OR REPLACE INTO proxies VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)", before)
                self.store.db.commit()
            raise
        if cur["type"] == "openvpn":
            await self.sync_vpn()

    @serialized
    async def delete_proxy(self, name: str) -> None:
        used = [g["name"] for g in self.groups() if name in g["members"]] + [f"rule {i + 1}" for i, r in enumerate(self.rules()) if r["target"] == name]
        if used:
            raise ValueError(f"{name} is used by {', '.join(used)}: take it out there first")
        with self.store.lock:
            self.store.db.execute("DELETE FROM proxies WHERE name = ?", (name,))
            self.store.db.commit()
        await self._apply(check=False)
        await self.sync_vpn()

    @serialized
    async def save_group(self, name: str, body: dict, new: bool) -> None:
        if not NAME.match(name or "") or name.lower() in ("direct", "reject"):
            raise ValueError("a group name: letters, digits, . _ -")
        mode = body.get("mode") or "fallback"
        members = [m for m in body.get("members") or [] if m]
        if mode not in MODES or not members:
            raise ValueError("mode fallback, url-test or select, and at least one member")
        names = {p["name"] for p in self.proxies()}
        groups = self.groups()
        if new and (name in names or any(g["name"] == name for g in groups)):
            raise ValueError(f"{name} exists already")
        allowed = names | {g["name"] for g in groups if g["name"] != name}
        for m in members:
            if m not in allowed:
                raise ValueError(f"unknown member {m!r}")
        url = (body.get("url") or "").strip()
        if url and not url.startswith(("http://", "https://")):
            raise ValueError("the health-check URL must be http(s)://")
        cand = [g for g in groups if g["name"] != name] + [{"name": name, "mode": mode, "members": members, "url": url}]
        await self._apply(groups=cand)
        with self.store.lock:
            pos = self.store.db.execute("SELECT COALESCE(MAX(pos), 0) + 1 FROM pgroups").fetchone()[0]
            self.store.db.execute("INSERT INTO pgroups (name, mode, members, url, pos) VALUES (?, ?, ?, ?, ?) "
                                  "ON CONFLICT(name) DO UPDATE SET mode = excluded.mode, members = excluded.members, url = excluded.url",
                                  (name, mode, json.dumps(members), url, pos))
            self.store.db.commit()

    @serialized
    async def delete_group(self, name: str) -> None:
        used = [f"rule {i + 1}" for i, r in enumerate(self.rules()) if r["target"] == name] + [g["name"] for g in self.groups() if name in g["members"]]
        if used:
            raise ValueError(f"{name} is used by {', '.join(used)}")
        with self.store.lock:
            self.store.db.execute("DELETE FROM pgroups WHERE name = ?", (name,))
            self.store.db.commit()
        await self._apply(check=False)

    @serialized
    async def set_route(self, upstream, target):
        if upstream not in UPSTREAMS:
            raise ValueError(f"unknown upstream {upstream!r}")
        rules = [r for r in self.rules() if not (r["kind"] == "upstream" and r["match"] == upstream)]
        if target:
            rules.insert(0, {"kind": "upstream", "match": upstream, "target": target})
        await self._save_rules(rules)

    @serialized
    async def save_rules(self, rules: list) -> None:
        await self._save_rules(rules)

    async def _save_rules(self, rules):
        clean = []
        for r in rules:
            kind = r.get("kind")
            if kind not in ("upstream", "host", "default"):
                raise ValueError("a rule is by upstream, by host or the default")
            m = (r.get("match") or "").strip()
            if kind == "upstream" and m not in UPSTREAMS:
                raise ValueError(f"unknown upstream {m!r}")
            if kind == "host" and not re.fullmatch(r"[a-z0-9*][a-z0-9*.-]*", m.lower()):
                raise ValueError(f"host pattern {m!r}: letters, digits, dots, dashes and *")
            self._check_target(r.get("target"))
            clean.append({"kind": kind, "match": "" if kind == "default" else m, "target": r["target"]})
            if kind == "default":
                break
        if not clean or clean[-1]["kind"] != "default":
            clean.append({"kind": "default", "match": "", "target": "direct"})
        def persist(db):
            db.execute("DELETE FROM prules")
            db.executemany("INSERT INTO prules VALUES (?, ?, ?, ?)",
                           [(i, r["kind"], r["match"], r["target"]) for i, r in enumerate(clean)])

        await self._apply(rules=clean, persist=persist)

    async def test(self, url: str) -> dict:
        """Which rule and proxy a URL takes, and one HEAD through the egress."""
        host = urlsplit(url).hostname
        if not host:
            raise ValueError("a URL, e.g. https://huggingface.co/api/whoami-v2")
        rule, target = match(self.rules(), host)
        out = {"host": host, "rule": rule, "target": target, "now": self.groups_now.get(target)}
        if self.enabled:
            t0 = time.time()
            try:
                async with httpx.AsyncClient(proxy=self.cfg.egress_proxy, timeout=15, trust_env=False) as c:
                    r = await c.head(url)
                out.update(status=r.status_code, ms=round((time.time() - t0) * 1000))
            except httpx.HTTPError as e:
                out.update(status=None, error=f"{type(e).__name__}: {e}"[:200])
        return out

    # ---------- watching mihomo ----------

    async def poll(self) -> None:
        """Health, current group choices, connections and throughput per proxy (every few seconds)."""
        if not self.enabled:
            return
        try:
            async with httpx.AsyncClient(timeout=5, trust_env=False) as c:
                v = await c.get(f"{self.cfg.egress_url}/version", headers=self._headers())
                v.raise_for_status()
                px = (await c.get(f"{self.cfg.egress_url}/proxies", headers=self._headers())).json().get("proxies", {})
                conns = (await c.get(f"{self.cfg.egress_url}/connections", headers=self._headers())).json().get("connections") or []
        except (httpx.HTTPError, ValueError) as e:
            was = self.status.get("ok")
            self.status.update(ok=False, error=f"egress not answering: {type(e).__name__}")
            self.problems.report("egress:down", "error", "Egress down", "The egress (mihomo) is not answering: the caches cannot reach upstream",
                                 "egress", message=str(e)[:300], actions=("ack",))
            if was is not False:
                self.emit("egress", {"ok": False})
            return
        self.status.update(ok=True, version=v.json().get("version"), error="")
        self.problems.clear("egress:down")
        names = {p["name"] for p in self.proxies()}
        groups = {g["name"]: g for g in self.groups()}
        # failover: a group no longer on its first member
        for gname, g in groups.items():
            now = (px.get(gname) or {}).get("now")
            if not now:
                continue
            now = "direct" if now == "DIRECT" else now
            before = self.groups_now.get(gname)
            self.groups_now[gname] = now
            if before and before != now:
                self.failovers.insert(0, {"t": int(time.time() * 1000), "group": gname, "from": before, "to": now})
                del self.failovers[50:]
                log.info("failover %s: %s -> %s", gname, before, now)
                self.emit("egress", {"failover": gname})
            first = g["members"][0] if g["members"] else None
            if g["mode"] == "fallback" and first and now != first:
                self.problems.report(f"failover:{gname}", "warning", "Proxy failover", f"{gname}: {first} failed, using {now}", "egress",
                                     message=f"The group {gname} switched from {first} to {now}.", actions=("ack",))
            else:
                self.problems.clear(f"failover:{gname}")
        # throughput by the proxy that carried each connection
        day = time.strftime("%Y-%m-%d")
        if day != self._day:
            self._day = day
            for s in self.live.values():
                s["today"] = 0
        delta, count, seen = {}, {}, {}
        for c in conns:
            chains = c.get("chains") or ["DIRECT"]
            p = "direct" if chains[0] == "DIRECT" else chains[0]
            b = (c.get("upload") or 0) + (c.get("download") or 0)
            seen[c["id"]] = b
            delta[p] = delta.get(p, 0) + max(0, b - self._last.get(c["id"], 0))
            count[p] = count.get(p, 0) + 1
        self._last = seen
        for name in ["direct", *names]:
            s = self.live.setdefault(name, {"alive": None, "delay": None, "conns": 0, "speed": 0, "today": 0, "spark": [], "t": time.time()})
            info = px.get("DIRECT" if name == "direct" else name) or {}
            hist = info.get("history") or []
            if name != "direct":
                s["alive"] = info.get("alive")
                s["delay"] = hist[-1].get("delay") if hist else None
            else:
                s["alive"] = True
            dt = max(0.5, time.time() - s["t"])
            s["t"] = time.time()
            s["speed"] = round(delta.get(name, 0) / dt)
            s["today"] += delta.get(name, 0)
            s["conns"] = count.get(name, 0)
            s["spark"] = (s["spark"] + [s["speed"]])[-300:]
            used = any(name in g["members"] for g in groups.values()) or any(r["target"] == name for r in self.rules())
            if name != "direct" and used and s["alive"] is False:
                self.problems.report(f"proxy:{name}", "warning", "Proxy down", f"{name} is not answering its health check", "egress", actions=("ack",))
            else:
                self.problems.clear(f"proxy:{name}")
