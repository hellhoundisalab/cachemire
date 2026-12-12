"""The OpenVPN slot. What the panel lets through from an .ovpn, and what it hands
cache-vpn and mihomo (the tunnel itself runs in compose.test.yml: vpn and vpn-server)."""
import asyncio

import pytest
from app.network import vpn
from app.network.egress import Egress
from app.runtime.problems import Problems
from app.runtime.store import Store

from .test_manage import cfg_for

OVPN = """client
dev tun
proto udp
remote vpn.example.com 1194
remote 203.0.113.7 443 tcp
auth-user-pass /etc/openvpn/creds.txt
script-security 2
up /etc/openvpn/up.sh
plugin /usr/lib/evil.so
<ca>
-----BEGIN CERTIFICATE-----
up /not/a/directive/inside/a/block
-----END CERTIFICATE-----
</ca>
"""


def test_clean_drops_scripts_and_keeps_inline_blocks():
    out, info = vpn.clean(OVPN)
    assert "up.sh" not in out and "evil.so" not in out and "creds.txt" not in out
    assert "# removed by the panel: script-security" in out
    assert "up /not/a/directive/inside/a/block" in out                  # block content stays as it is
    assert info == {"remotes": [{"host": "vpn.example.com", "port": 1194, "proto": ""}, {"host": "203.0.113.7", "port": 443, "proto": "tcp"}],
                    "login": True}
    _, inline = vpn.clean(OVPN.replace("auth-user-pass /etc/openvpn/creds.txt", "auth-user-pass") + "<auth-user-pass>\nbob\npw\n</auth-user-pass>\n")
    assert inline["login"] is False


@pytest.mark.parametrize("bad, why", [
    ("client\nremote x 1194\nca ca.crt\n", "points to a file"),
    ("client\ndev tap\nremote x 1194\n", "tap"),
    ("client\ndev tun\n", "no 'remote'"),
    ("dev tun\nremote x 1194\n", "not a client"),
    ("client\nremote x 1194\n<ca>\nabc\n", "not closed"),
])
def test_clean_refuses_what_cannot_work(bad, why):
    with pytest.raises(ValueError, match=why):
        vpn.clean(bad)


class FakeDocker:
    def __init__(self):
        self.calls = []

    async def stop(self, name):
        self.calls.append(("stop", name))

    async def start(self, name):
        self.calls.append(("start", name))


def test_the_slot_gets_its_files_and_mihomo_a_socks5_proxy(tmp_path):
    cfg = cfg_for(tmp_path / "cache", tmp_path / "state")
    cfg.secret_key = "test-only"
    eg = Egress(cfg, Store(tmp_path / "panel.db"), Problems(), lambda *a: None)
    d = FakeDocker()
    eg.vpn = vpn.Vpn(cfg, d)

    async def go():
        with pytest.raises(ValueError, match="user and password"):
            await eg.add_proxy({"type": "openvpn", "name": "work", "secret": {"ovpn": OVPN}})
        await eg.add_proxy({"type": "openvpn", "name": "work", "options": {"username": "bob"}, "secret": {"ovpn": OVPN, "password": "pw"}})
        with pytest.raises(ValueError, match="one OpenVPN slot"):
            await eg.add_proxy({"type": "openvpn", "name": "two", "options": {"username": "x"}, "secret": {"ovpn": OVPN, "password": "y"}})
        files = tmp_path / "state" / "vpn"
        assert (files / "auth.txt").read_text() == "bob\npw\n" and "up.sh" not in (files / "client.ovpn").read_text()
        assert d.calls == [("stop", "cache-vpn"), ("start", "cache-vpn")]
        conf = eg.render()
        assert conf["proxies"] == [{"name": "work", "type": "socks5", "server": "cache-vpn", "port": 1080, "udp": False}]
        view = [p for p in eg.view()["proxies"] if p["name"] == "work"][0]
        assert "pw" not in str(view) and "BEGIN CERT" not in str(view) and view["vpn"]["state"] == "unknown"
        # the same files again: no restart; turned off: the container idles
        await eg.sync_vpn()
        assert len(d.calls) == 2
        await eg.update_proxy("work", {"enabled": False})
        assert (files / "client.ovpn").read_text() == "" and len(d.calls) == 4
        # a new password only: the stored config stays
        await eg.update_proxy("work", {"enabled": True})
        await eg.update_proxy("work", {"secret": {"password": "new"}})
        assert (files / "auth.txt").read_text() == "bob\nnew\n" and "remote vpn.example.com" in (files / "client.ovpn").read_text()
        await eg.delete_proxy("work")
        assert (files / "client.ovpn").read_text() == ""
    asyncio.run(go())
