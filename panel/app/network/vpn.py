"""The OpenVPN slot of the egress. mihomo has no OpenVPN client, so a container of its own
(vpn/, cache-vpn) runs OpenVPN and serves SOCKS5 on :1080 whose traffic leaves only through the
tunnel; mihomo uses it like any socks5 proxy (an "openvpn" proxy in the panel).

The panel writes ${CACHE_DATA}/panel/vpn/client.ovpn (cleaned: no scripts, plugins or file
references; certificates inline) and auth.txt (user and password, when given), both 0600, and
restarts cache-vpn through the socket proxy. The container answers in vpn/state and vpn/log.
One slot: one OpenVPN connection at a time.
"""
import os
import re

# what runs code or reaches outside the one file: never kept
DROP = {"up", "down", "route-up", "route-pre-down", "ipchange", "client-connect", "client-disconnect", "learn-address",
        "auth-user-pass-verify", "tls-verify", "script-security", "plugin", "management", "management-client",
        "management-hold", "management-query-passwords", "log", "log-append", "status", "daemon", "cd", "chroot",
        "user", "group", "writepid", "syslog", "dev-node", "iproute", "ifconfig-noexec", "route-noexec",
        "tls-export-cert", "auth-user-pass", "askpass", "echo", "machine-readable-output", "show-net"}
# certificates and keys: inline blocks only (<ca>...</ca>)
FILES = {"ca", "cert", "key", "tls-auth", "tls-crypt", "tls-crypt-v2", "pkcs12", "extra-certs", "secret", "dh",
         "crl-verify", "http-proxy-user-pass", "config", "capath"}


def clean(text: str):
    """(the config as cache-vpn gets it, {remotes, login: the server asks for a user}). Refuses
    what cannot work there: file references, tap, no remote."""
    out, remotes, wants, inline_auth, block, is_client = [], [], False, False, None, False
    for raw in (text or "").replace("\r\n", "\n").split("\n"):
        line = raw.strip()
        if block:
            out.append(raw.rstrip())
            if line.lower() == f"</{block}>":
                block = None
            continue
        m = re.match(r"^<([a-z0-9-]+)>$", line, re.I)
        if m:
            block = m.group(1).lower()
            out.append(line)
            inline_auth = inline_auth or block == "auth-user-pass"       # the login is in the file itself
            continue
        if not line or line[0] in "#;":
            out.append(line)
            continue
        words = line.split()
        key, args = words[0].lower(), words[1:]
        if key == "auth-user-pass":
            wants = True                            # the panel passes its own file (a path here is dropped)
        if key in DROP:
            out.append(f"# removed by the panel: {key}")
            continue
        if key in FILES and args and args[0] != "[inline]":
            raise ValueError(f"'{key} {args[0]}' points to a file: the config must carry it inline (<{key}>…</{key}>)")
        if key == "dev" and args and args[0].startswith("tap"):
            raise ValueError("dev tap: only tun configs work here")
        if key in ("client", "pull", "tls-client"):
            is_client = True
        if key == "remote" and args:
            remotes.append({"host": args[0], "port": int(args[1]) if len(args) > 1 and args[1].isdigit() else 1194,
                            "proto": args[2] if len(args) > 2 else ""})
        out.append(line)
    if block:
        raise ValueError(f"<{block}> is not closed")
    if not remotes:
        raise ValueError("no 'remote' line: not a client config for a server")
    if not is_client:
        raise ValueError("not a client config ('client' is missing)")
    return "\n".join(out).strip() + "\n", {"remotes": remotes, "login": wants and not inline_auth}


class Vpn:
    def __init__(self, cfg, docker):
        self.dir = cfg.state / "vpn"
        self.docker = docker
        self.host, self.port, self.container = cfg.vpn_host, 1080, "cache-vpn"

    def _write(self, name: str, text: str) -> None:
        self.dir.mkdir(parents=True, exist_ok=True)
        tmp = self.dir / f".{name}.tmp"
        tmp.write_text(text, encoding="utf-8")
        try:
            tmp.chmod(0o600)
        except OSError:
            pass
        os.replace(tmp, self.dir / name)

    def _read(self, name: str) -> str:
        try:
            return (self.dir / name).read_text(encoding="utf-8")
        except OSError:
            return ""

    async def sync(self, proxy) -> bool:
        """The files for the openvpn proxy (enabled), or none; a restart when they changed."""
        ovpn, auth = "", ""
        if proxy and proxy["enabled"]:
            s = proxy.get("secret") or {}
            ovpn = s.get("ovpn", "")
            user = (proxy.get("options") or {}).get("username", "")
            if user and s.get("password"):
                auth = f"{user}\n{s['password']}\n"
        if self._read("client.ovpn") == ovpn and self._read("auth.txt") == auth:
            return False
        self._write("client.ovpn", ovpn)
        self._write("auth.txt", auth)
        await self.restart()
        return True

    async def restart(self) -> None:
        if self.docker:
            await self.docker.stop(self.container)
            await self.docker.start(self.container)

    def status(self) -> dict:
        """What cache-vpn last said: state (off, connecting, up, down), since (ms), why, the log."""
        words = self._read("state").strip().split(" ", 2)
        st = {"state": words[0] if words and words[0] else "unknown", "since": None, "why": ""}
        if len(words) > 1 and words[1].isdigit():
            st["since"] = int(words[1]) * 1000
        if len(words) > 2:
            st["why"] = words[2][:300]
        st["log"] = self._read("log").splitlines()[-40:]
        try:
            st["seen"] = int((self.dir / "state").stat().st_mtime * 1000)
        except OSError:
            st["seen"] = None
        return st
