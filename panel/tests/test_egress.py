"""Share links, rules, the mihomo config, applying it (with rollback), watching it, the API."""
import asyncio
import base64
import json

import httpx
import pytest
from app.config import Config
from app.main import create_app
from app.network import egress as eg
from app.network.egress import (
    Egress,
    Vault,
    host_matches,
    links_from_subscription,
    match,
    parse_link,
)
from app.runtime.problems import Problems
from app.runtime.store import Store
from fastapi.testclient import TestClient

from .fixturetree import build

KEY = "test-master-key"


def test_links():
    v = parse_link("vless://11111111-2222-3333-4444-555555555555@at.viviaso.ru:443?type=tcp&security=tls&sni=at.viviaso.ru&fp=chrome&flow=xtls-rprx-vision#vienna%20exit")
    assert (v["type"], v["server"], v["port"], v["name"]) == ("vless", "at.viviaso.ru", 443, "vienna exit")
    assert v["options"]["tls"] and v["options"]["flow"] == "xtls-rprx-vision" and v["secret"] == {"uuid": "11111111-2222-3333-4444-555555555555"}
    r = parse_link("vless://u@h.example:8443?type=tcp&security=reality&sni=www.microsoft.com&pbk=PUB&sid=ab12#r")
    assert r["options"]["reality-opts"] == {"public-key": "PUB", "short-id": "ab12"}
    t = parse_link("trojan://pw@t.example:443?sni=t.example&type=ws&path=%2Fws#tr")
    assert t["secret"] == {"password": "pw"} and t["options"]["ws-opts"]["path"] == "/ws"
    ss = parse_link("ss://" + base64.urlsafe_b64encode(b"chacha20-ietf-poly1305:secret").decode().rstrip("=") + "@ss.example:8388#ss1")
    assert ss["options"]["cipher"] == "chacha20-ietf-poly1305" and ss["secret"] == {"password": "secret"}
    legacy = parse_link("ss://" + base64.b64encode(b"aes-256-gcm:pw@1.2.3.4:8388").decode() + "#old")
    assert (legacy["server"], legacy["port"]) == ("1.2.3.4", 8388)
    vm = parse_link("vmess://" + base64.b64encode(json.dumps({"ps": "vm", "add": "v.example", "port": "443", "id": "uuid-1", "net": "ws", "tls": "tls", "path": "/x", "host": "v.example"}).encode()).decode())
    assert vm["options"]["ws-opts"]["path"] == "/x" and vm["secret"] == {"uuid": "uuid-1"}
    hy = parse_link("hysteria2://pw@hy.example:443?sni=hy.example&obfs=salamander&obfs-password=o#hy")
    assert hy["secret"] == {"password": "pw", "obfs-password": "o"}
    s5 = parse_link("socks5://user:pw@localhost:3141#pc")
    assert s5["options"]["username"] == "user" and s5["secret"] == {"password": "pw"}
    with pytest.raises(ValueError):
        parse_link("wireguard://x")
    sub = base64.b64encode(b"vless://u@a.example:443#a\ntrojan://p@b.example:443#b\n").decode()
    assert len(links_from_subscription(sub)) == 2


def test_rules_match_like_mihomo():
    assert host_matches("*.hf.co", "cdn-lfs.hf.co") and host_matches("*.hf.co", "hf.co") and not host_matches("*.hf.co", "xhf.co")
    assert host_matches("cdn-lfs*.huggingface.co", "cdn-lfs-us-1.huggingface.co") and not host_matches("cdn-lfs*.huggingface.co", "a.cdn-lfs.huggingface.co")
    rules = [{"kind": "host", "match": "us.aws.cdn.hf.co", "target": "eu-exit"}, {"kind": "upstream", "match": "Hugging Face", "target": "hf-cdn"},
             {"kind": "default", "match": "", "target": "direct"}]
    assert match(rules, "us.aws.cdn.hf.co")[1] == "eu-exit"
    assert match(rules, "cas-bridge.xethub.hf.co")[1] == "hf-cdn"
    assert match(rules, "pypi.org")[1] == "direct"


def test_vault():
    v = Vault(KEY)
    blob = v.seal({"uuid": "plain-uuid-value"})
    assert "plain-uuid-value" not in blob and "plain" not in base64.b64decode(blob).decode("latin-1")
    assert v.open(blob) == {"uuid": "plain-uuid-value"}
    with pytest.raises(Exception):
        Vault("other").open(blob)
    with pytest.raises(ValueError):
        Vault("").seal({"password": "p"})
    assert Vault("").seal({}) == ""


def egress(tmp_path, url="") -> Egress:
    cfg = Config(data=tmp_path, state=tmp_path / "state", egress_url=url, secret_key=KEY, dev=True, host="127.0.0.1", oidc_issuer="")
    return Egress(cfg, Store(tmp_path / "state" / "panel.db"), Problems(), lambda *a: None)


def test_the_first_config_sends_everything_direct(tmp_path):
    e = egress(tmp_path)
    e.ensure_file()
    conf = json.loads((tmp_path / "state" / "egress" / "config.yaml").read_text())
    assert conf["rules"] == ["MATCH,DIRECT"] and conf["proxies"] == [] and conf["mixed-port"] == 7890
    assert conf["secret"] == e.controller and len(e.controller) > 20


def test_render(tmp_path):
    e = egress(tmp_path)
    asyncio.run(e.add_proxy({"link": "vless://uuid-v@at.viviaso.ru:443?security=tls&sni=at.viviaso.ru&flow=xtls-rprx-vision#vienna"}))
    asyncio.run(e.add_proxy({"link": "socks5://localhost:3141#pc"}))
    asyncio.run(e.update_proxy("pc", {"enabled": False}))
    asyncio.run(e.save_group("hf-cdn", {"mode": "fallback", "members": ["direct", "vienna", "pc"], "url": "https://huggingface.co/api/whoami-v2"}, True))
    asyncio.run(e.save_rules([{"kind": "host", "match": "us.aws.cdn.hf.co", "target": "vienna"}, {"kind": "upstream", "match": "Hugging Face", "target": "hf-cdn"},
                              {"kind": "default", "target": "direct"}]))
    conf = e.render()
    assert [p["name"] for p in conf["proxies"]] == ["vienna"]                  # pc is disabled
    assert conf["proxies"][0]["uuid"] == "uuid-v" and conf["proxies"][0]["flow"] == "xtls-rprx-vision"
    g = conf["proxy-groups"][0]
    assert g["proxies"] == ["DIRECT", "vienna"] and g["type"] == "fallback" and g["url"].endswith("whoami-v2")
    assert conf["rules"] == ["DOMAIN,us.aws.cdn.hf.co,vienna", "DOMAIN,huggingface.co,hf-cdn", "DOMAIN-SUFFIX,huggingface.co,hf-cdn",
                             "DOMAIN-SUFFIX,hf.co,hf-cdn", "MATCH,DIRECT"]
    # the stored record keeps the secret sealed; the view never carries it
    with e.store.lock:
        sealed = e.store.db.execute("SELECT secret FROM proxies WHERE name = 'vienna'").fetchone()[0]
    assert "uuid-v" not in sealed
    v = e.view()
    assert "uuid-v" not in json.dumps(v) and next(p for p in v["proxies"] if p["name"] == "vienna")["loginSet"]
    with pytest.raises(ValueError, match="used by"):
        asyncio.run(e.delete_proxy("vienna"))
    with pytest.raises(ValueError, match="unknown proxy or group"):
        asyncio.run(e.save_rules([{"kind": "default", "target": "nowhere"}]))
    with pytest.raises(ValueError, match="unknown member"):
        asyncio.run(e.save_group("g2", {"mode": "fallback", "members": ["ghost"]}, True))


class Mihomo:
    """A fake mihomo controller: configs, delays, proxies, connections."""

    def __init__(self, alive=True, refuse=False):
        self.configs, self.alive, self.refuse = [], alive, refuse
        self.proxies = {"hf-cdn": {"type": "Fallback", "now": "vienna"}, "vienna": {"alive": True, "history": [{"delay": 61}]}}
        self.conns = []
        self.seen = []

    def handler(self, req: httpx.Request) -> httpx.Response:
        assert req.headers["authorization"].startswith("Bearer ")
        p = req.url.path
        self.seen.append(p)
        if p == "/configs" and req.method == "PUT":
            if self.refuse:
                return httpx.Response(400, json={"message": "proxy 0: missing uuid"})
            self.configs.append(json.loads(json.loads(req.content)["payload"]))
            return httpx.Response(204)
        if p.endswith("/delay"):
            return httpx.Response(200, json={"delay": 42}) if self.alive else httpx.Response(504, json={"message": "Timeout"})
        if p == "/version":
            return httpx.Response(200, json={"version": "v1.19.33"})
        if p == "/proxies":
            return httpx.Response(200, json={"proxies": self.proxies})
        if p == "/connections":
            return httpx.Response(200, json={"connections": self.conns})
        return httpx.Response(404)


@pytest.fixture()
def mihomo(monkeypatch):
    m = Mihomo()
    real = httpx.AsyncClient
    monkeypatch.setattr(eg.httpx, "AsyncClient", lambda **kw: real(transport=httpx.MockTransport(m.handler), **{k: v for k, v in kw.items() if k != "proxy"}))
    return m


def test_apply_keeps_a_good_config_and_rolls_back_a_dead_one(tmp_path, mihomo):
    e = egress(tmp_path, "http://egress:9090")
    asyncio.run(e.add_proxy({"link": "vless://u@a.example:443?security=tls#a"}))
    asyncio.run(e.apply())
    assert mihomo.configs[-1]["proxies"][0]["name"] == "a"
    good = mihomo.configs[-1]
    mihomo.alive = False
    asyncio.run(e.add_proxy({"link": "vless://u@b.example:443?security=tls#b"}))
    with pytest.raises(ValueError, match="rolled back"):
        asyncio.run(e.apply())
    assert mihomo.configs[-1] == good and "egress:rollback" in e.problems.open
    mihomo.refuse = True
    with pytest.raises(ValueError, match="missing uuid"):
        asyncio.run(e.apply(check=False))


def test_poll_sees_failover_and_throughput(tmp_path, mihomo):
    e = egress(tmp_path, "http://egress:9090")
    asyncio.run(e.add_proxy({"link": "vless://u@at.example:443?security=tls#vienna"}))
    asyncio.run(e.save_group("hf-cdn", {"mode": "fallback", "members": ["direct", "vienna"]}, True))
    mihomo.proxies["hf-cdn"]["now"] = "DIRECT"
    asyncio.run(e.poll())
    assert e.groups_now["hf-cdn"] == "direct" and not e.failovers
    mihomo.proxies["hf-cdn"]["now"] = "vienna"
    mihomo.conns = [{"id": "c1", "chains": ["vienna", "hf-cdn"], "upload": 100, "download": 5000}]
    asyncio.run(e.poll())
    assert e.failovers[0]["from"] == "direct" and e.failovers[0]["to"] == "vienna"
    assert "failover:hf-cdn" in e.problems.open
    assert e.live["vienna"]["conns"] == 1 and e.live["vienna"]["today"] == 5100 and e.live["vienna"]["delay"] == 61
    assert e.route("cas-bridge.xethub.hf.co") == "direct"                      # no rule sends HF anywhere yet
    asyncio.run(e.save_rules([{"kind": "upstream", "match": "Hugging Face", "target": "hf-cdn"}, {"kind": "default", "target": "direct"}]))
    assert e.route("huggingface.co") == "hf-cdn → vienna"


def test_check_now_runs_the_groups_health_checks(tmp_path, mihomo):
    e = egress(tmp_path, "http://egress:9090")
    asyncio.run(e.add_proxy({"link": "vless://u@at.example:443?security=tls#vienna"}))
    asyncio.run(e.save_group("hf-cdn", {"mode": "fallback", "members": ["vienna", "direct"], "url": "http://hf.example/"}, True))
    asyncio.run(e.save_group("other", {"mode": "select", "members": ["direct"]}, True))
    out = asyncio.run(e.check("vienna"))
    assert out["delay"] == 42 and list(out["groups"]) == ["hf-cdn"]
    assert "/proxies/vienna/delay" in mihomo.seen and "/group/hf-cdn/delay" in mihomo.seen and "/group/other/delay" not in mihomo.seen


def test_api(tmp_path):
    data = build(tmp_path / "cache")
    cfg = Config(data=data, state=tmp_path / "state", olah_config=data / "olah-configs.toml", dev=True, host="127.0.0.1", oidc_issuer="",
                 no_health=True, scan_every=3600, secret_key=KEY)
    app = create_app(cfg, background=False)
    with TestClient(app, base_url="http://127.0.0.1", headers={"X-Panel": "1"}) as c:
        c.get("/auth/dev-login?user=max&groups=admins", follow_redirects=False)
        r = c.post("/api/proxies", json={"link": "trojan://secret-pw@t.example:443?sni=t.example#tr"})
        assert r.status_code == 200 and r.json()["result"] == ["tr"]
        body = c.get("/api/proxies").text
        assert "secret-pw" not in body and '"loginSet":true' in body.replace(" ", "")
        assert c.put("/api/groups/eu-exit", json={"mode": "fallback", "members": ["tr", "direct"], "new": True}).status_code == 200
        assert c.put("/api/rules", json={"rules": [{"kind": "host", "match": "*.cloudfront.net", "target": "eu-exit"}]}).status_code == 200
        t = c.post("/api/rules/test", json={"url": "https://d1.cloudfront.net/x"}).json()["result"]
        assert t["target"] == "eu-exit" and t["rule"]["match"] == "*.cloudfront.net"
        assert c.delete("/api/proxies/tr").status_code == 400                        # in a group
        assert c.put("/api/rules", json={"rules": [{"kind": "host", "match": "bad host!", "target": "direct"}]}).status_code == 400
        assert c.post("/api/proxies", json={"type": "vless", "server": "", "port": 1}).status_code == 400


def test_disabled_proxy_renders_reject(tmp_path, mihomo):
    e = egress(tmp_path, "http://egress:9090")
    asyncio.run(e.add_proxy({"link": "vless://u@a.example:443?security=tls#a"}))
    asyncio.run(e.update_proxy("a", {"enabled": False}))
    asyncio.run(e.save_rules([{"kind": "default", "target": "a"}]))
    conf = e.render()
    assert conf["rules"] == ["MATCH,REJECT"]


def test_fallback_group_with_direct_includes_direct(tmp_path, mihomo):
    e = egress(tmp_path, "http://egress:9090")
    asyncio.run(e.add_proxy({"link": "vless://u@a.example:443?security=tls#a"}))
    asyncio.run(e.save_group("g1", {"mode": "fallback", "members": ["direct"], "url": "https://example.com"}, True))
    asyncio.run(e.save_rules([{"kind": "default", "target": "g1"}]))
    conf = e.render()
    assert conf["proxy-groups"][0]["proxies"] == ["DIRECT"]
    assert "MATCH,g1" in conf["rules"]


def test_controller_error_rolls_back_to_previous_config(tmp_path, mihomo):
    e = egress(tmp_path, "http://egress:9090")
    asyncio.run(e.add_proxy({"link": "vless://u@a.example:443?security=tls#a"}))
    asyncio.run(e.apply())
    good = mihomo.configs[-1]
    asyncio.run(e.add_proxy({"link": "vless://u@b.example:443?security=tls#b"}))
    mihomo.refuse = True
    with pytest.raises(ValueError, match="missing uuid"):
        asyncio.run(e.apply(check=True))
    assert mihomo.configs[-1] == good  # rollback preserved
    assert "egress:rollback" not in e.problems.open  # rollback is internal; no alert unless health fails



def test_first_failed_install_preserves_existing_file_without_pconfig(tmp_path, mihomo):
    e = egress(tmp_path, "http://egress:9090")
    path = e.dir / "config.yaml"
    previous = {**e.render(), "rules": ["DOMAIN,private.example,REJECT", "MATCH,DIRECT"]}
    e.write_file(previous)
    raw = path.read_bytes()
    mihomo.alive = False
    with pytest.raises(ValueError, match="rolled back"):
        asyncio.run(e.install_proxy({"type": "http", "name": "dead", "server": "localhost", "port": 1}))
    assert mihomo.configs[-1] == previous and path.read_bytes() == raw
    assert e.status["applied"] is None and e.store.db.execute("SELECT * FROM pconfig").fetchone() is None
    assert [p["name"] for p in e.proxies()] == ["direct"]
