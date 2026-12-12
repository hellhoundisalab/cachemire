"""Last used, and by whom. Caddy writes one JSON access log for the cache hosts
(${CACHE_DATA}/caddy/logs/access.log, rolled by Caddy); the panel reads what is new every 30 s
and keeps, per item and client, how often and when it was last used.

  registry / hub       GET/HEAD /v2/<upstream>/<repo>/manifests/<tag>   a pull of that tag
                       (by digest: the repository was used; hub.: Docker Hub without a prefix)
  pypi                 /root/<index>/+f/.../<file>                      a use of that version
                       /root/<index>/+simple/<project>/                 the project was asked for
  hf                   .../<org>/<repo>/resolve/<rev>/<file>, /api/...  a use of that repo

Machines: a name per address, kept in the panel; else the address's reverse DNS name. Nothing
here asks the cachemire for anything.
"""
import json
import logging
import os
import re
import socket
import time
from pathlib import Path
from urllib.parse import urlsplit

from ..catalog.model import normalize, parse_dist

log = logging.getLogger("panel.usage")
SEP = "\t"
MANIFEST = re.compile(r"^/v2/(.+)/manifests/([^/?]+)")
DIGEST = re.compile(r"^sha256:[0-9a-f]{64}$")
BUILTIN = ("docker.io", "ghcr.io", "lscr.io", "quay.io", "data.forgejo.org", "mcr.microsoft.com", "local")


def endpoint_hosts(cfg):
    hosts = {}
    for value, kind in ((cfg.public_registry_host, "registry"), (cfg.public_pypi_url, "pypi"),
                        (cfg.public_hf_url, "hf")):
        url = urlsplit(value if "://" in value else "//" + value)
        authority = url.netloc.lower()
        hosts[authority] = kind
        default = {"http": 80, "https": 443}.get(url.scheme)
        if default and url.port in (None, default):
            bare = authority if url.port is None else authority.rsplit(":", 1)[0]
            hosts[bare] = hosts[f"{bare}:{default}"] = kind
    return hosts


def item_for(host: str, uri: str, registries=(), *, hosts):
    """(tree path of the item, counts as a use) for one request, or (None, False)."""
    kind = hosts.get(host.lower())
    path = uri.split("?", 1)[0]
    if kind in ("registry", "hub"):
        m = MANIFEST.match(path)
        if not m:
            return None, False
        name, ref = m.group(1), m.group(2)
        if kind == "hub":
            up, repo = "docker.io", name
        else:
            first, _, rest = name.partition("/")
            if first == "local":
                up, repo = "local", name
            elif first in BUILTIN or first in registries or "." in first:
                up, repo = ("ghcr.io" if first == "lscr.io" else first), rest
            else:
                up, repo = "docker.io", name                      # Docker Hub without its prefix
        if up == "docker.io" and "/" not in repo:
            repo = "library/" + repo
        if not repo:
            return None, False
        base = ["local", repo] if up == "local" else ["containers", up, repo]
        if DIGEST.match(ref):
            return base, False
        return base + [ref], True
    if kind == "pypi":
        parts = [p for p in path.split("/") if p]
        if len(parts) >= 4 and parts[0] == "root" and parts[2] == "+f":
            d = parse_dist(parts[-1])
            if d:
                return ["python", parts[1], normalize(d["project"]), d["version"]], True
        if len(parts) >= 4 and parts[0] == "root" and parts[2] == "+simple":
            return ["python", parts[1], normalize(parts[3])], False
        return None, False
    if kind == "hf":
        parts = [p for p in path.split("/") if p]
        if parts and parts[0] == "api":
            parts = parts[1:]
        if parts and parts[0] in ("models", "datasets", "spaces"):
            parts = parts[1:]
        if "resolve" in parts:
            i = parts.index("resolve")
            repo = parts[:i]
            if 1 <= len(repo) <= 2:
                return ["hf", repo[0], repo[-1]], True
        elif len(parts) >= 2 and ("revision" in parts or "tree" in parts or "paths-info" in parts):
            i = next(k for k, p in enumerate(parts) if p in ("revision", "tree", "paths-info"))
            repo = parts[:i]
            if 1 <= len(repo) <= 2:
                return ["hf", repo[0], repo[-1]], False
        return None, False
    return None, False


class Usage:
    def __init__(self, cfg, store):
        self.hosts = endpoint_hosts(cfg)
        self.file = Path(cfg.usage_log) if cfg.usage_log else cfg.data / "caddy" / "logs" / "access.log"
        self.store = store
        self.names = {}             # ip -> (name, looked up at)
        self.registries = ()
        with store.lock:
            store.db.executescript("""
                CREATE TABLE IF NOT EXISTS usage (key TEXT, client TEXT, n INTEGER, last INTEGER, PRIMARY KEY (key, client));
                CREATE TABLE IF NOT EXISTS usage_pos (id INTEGER PRIMARY KEY CHECK (id = 1), inode INTEGER, offset INTEGER);
                CREATE TABLE IF NOT EXISTS machines (ip TEXT PRIMARY KEY, name TEXT);
            """)
            store.db.commit()

    # ---------- reading the log ----------

    def read(self) -> int:
        """What Caddy wrote since the last read (a new file after a roll: from its start)."""
        try:
            st = os.stat(self.file)
        except OSError:
            return 0
        with self.store.lock:
            row = self.store.db.execute("SELECT inode, offset FROM usage_pos WHERE id = 1").fetchone()
        inode, offset = row if row else (None, 0)
        if inode != st.st_ino or st.st_size < offset:
            offset = 0
        seen = {}
        with open(self.file, "rb") as f:
            f.seek(offset)
            for raw in f:
                if not raw.endswith(b"\n"):
                    break                                  # half a line: next time
                offset += len(raw)
                try:
                    e = json.loads(raw)
                except ValueError:
                    continue
                req = e.get("request") or {}
                if req.get("method") not in ("GET", "HEAD") or not (200 <= int(e.get("status") or 0) < 400):
                    continue
                path, counts = item_for(req.get("host", ""), req.get("uri", ""), self.registries, hosts=self.hosts)
                if not path:
                    continue
                client = req.get("client_ip") or req.get("remote_ip") or "?"
                t = int(float(e.get("ts") or time.time()) * 1000)
                k = (SEP.join(path), client)
                n, last = seen.get(k, (0, 0))
                seen[k] = (n + (1 if counts else 0), max(last, t))
        with self.store.lock:
            for (key, client), (n, last) in seen.items():
                self.store.db.execute("""INSERT INTO usage (key, client, n, last) VALUES (?, ?, ?, ?)
                                         ON CONFLICT (key, client) DO UPDATE SET n = n + excluded.n, last = max(last, excluded.last)""",
                                      (key, client, n, last))
            self.store.db.execute("INSERT OR REPLACE INTO usage_pos (id, inode, offset) VALUES (1, ?, ?)", (st.st_ino, offset))
            self.store.db.commit()
        return len(seen)

    # ---------- machines ----------

    def name(self, ip: str) -> str:
        with self.store.lock:
            row = self.store.db.execute("SELECT name FROM machines WHERE ip = ?", (ip,)).fetchone()
        if row and row[0]:
            return row[0]
        have = self.names.get(ip)
        if have and have[1] > time.time() - 86400:
            return have[0]
        try:
            n = socket.gethostbyaddr(ip)[0].split(".")[0]
        except (OSError, UnicodeError):
            n = ""
        self.names[ip] = (n, time.time())
        return n

    def set_name(self, ip: str, name: str) -> None:
        if not re.fullmatch(r"[0-9a-fA-F:.]{3,45}", ip):
            raise ValueError("not an address")
        name = (name or "").strip()[:40]
        with self.store.lock:
            if name:
                self.store.db.execute("INSERT OR REPLACE INTO machines (ip, name) VALUES (?, ?)", (ip, name))
            else:
                self.store.db.execute("DELETE FROM machines WHERE ip = ?", (ip,))
            self.store.db.commit()

    # ---------- answers ----------

    def of(self, path: list) -> dict:
        """An item and everything under it: last use, uses, and per client."""
        key = SEP.join(path)
        with self.store.lock:
            rows = self.store.db.execute("SELECT client, sum(n), max(last) FROM usage WHERE key = ? OR key LIKE ? GROUP BY client ORDER BY max(last) DESC",
                                         (key, key.replace("%", "\\%").replace("_", "\\_") + SEP + "%")).fetchall() if path else []
        clients = [{"ip": ip, "name": self.name(ip), "n": n or 0, "last": last} for ip, n, last in rows]
        return {"last": max((c["last"] for c in clients), default=None), "n": sum(c["n"] for c in clients), "clients": clients,
                "since": self.since()}

    def since(self):
        """When the panel started counting (the oldest use it knows)."""
        with self.store.lock:
            row = self.store.db.execute("SELECT min(last) FROM usage").fetchone()
        return row[0] if row else None

    def annotate(self, tree: dict) -> None:
        """used (last use, ms) and uses (count) on every node, rolled up from what was used."""
        with self.store.lock:
            rows = self.store.db.execute("SELECT key, sum(n), max(last) FROM usage GROUP BY key").fetchall()
        by = {k: (n or 0, last) for k, n, last in rows}

        def walk(n, path):
            n_uses, n_last = by.get(SEP.join(path), (0, None)) if path else (0, None)
            for c in n["children"] or []:
                u, l = walk(c, path + [c["key"]])
                n_uses += u
                n_last = max(x for x in (n_last, l) if x) if (n_last or l) else None
            n["uses"], n["used"] = n_uses, n_last
            return n_uses, n_last
        walk(tree, [])
