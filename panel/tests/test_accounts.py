import asyncio

import pytest
from app.config import Config
from app.network.egress import Vault
from app.origins import accounts as ac
from app.origins.accounts import Accounts
from app.runtime.store import Store


class FakeDocker:
    def __init__(self):
        self.calls = []

    async def stop(self, name):
        self.calls.append(("stop", name))

    async def start(self, name):
        self.calls.append(("start", name))


def accounts(tmp_path, key="test-master-key"):
    cfg = Config(data=tmp_path, state=tmp_path / "state", secret_key=key, dev=True, host="127.0.0.1", oidc_issuer="")
    d = FakeDocker()
    return Accounts(cfg, Store(tmp_path / "state" / "panel.db"), Vault(key), d), d


def test_a_registry_login_is_written_for_the_registry_and_restarts_it(tmp_path, monkeypatch):
    async def ok(key, user, token):
        return {"ok": True, "user": user, "note": "accepted"}
    monkeypatch.setattr(ac, "check", ok)
    a, d = accounts(tmp_path)
    a.write_files()
    login = tmp_path / "state" / "registry-login" / "docker.io" / "login.env"
    assert login.read_text() == ""                                  # anonymous until set
    asyncio.run(a.save("dockerhub", "max", "dckr_pat_it's"))
    assert "REGISTRY_PROXY_USERNAME=max" in login.read_text() and "'dckr_pat_it'\"'\"'s'" in login.read_text()
    assert d.calls == [("stop", "cache-reg-hub"), ("start", "cache-reg-hub")]
    v = {x["key"]: x for x in a.view()}
    assert v["dockerhub"]["state"] == "set" and v["dockerhub"]["account"] == "max" and v["dockerhub"]["ok"] is True
    assert "dckr_pat" not in str(a.view()) and v["ghcr"]["state"] == "none" and v["free"]["state"] == "free"
    # a new user name keeps the stored token
    asyncio.run(a.save("dockerhub", "max2", ""))
    assert a.login("dockerhub") == ("max2", "dckr_pat_it's")
    asyncio.run(a.remove("dockerhub"))
    assert login.read_text() == "" and a.login("dockerhub") is None


def test_a_rejected_login_is_not_stored(tmp_path, monkeypatch):
    async def no(key, user, token):
        return {"ok": False, "user": user, "note": "rejected: wrong user or token"}
    monkeypatch.setattr(ac, "check", no)
    a, d = accounts(tmp_path)
    with pytest.raises(ValueError, match="rejected"):
        asyncio.run(a.save("hf", "", "hf_x"))
    assert a.token("hf") == "" and not d.calls
    with pytest.raises(ValueError, match="user name"):
        asyncio.run(a.save("ghcr", "", "ghp_x"))


def test_no_master_key_no_logins(tmp_path):
    a, _ = accounts(tmp_path, key="")
    with pytest.raises(ValueError, match="PANEL_SECRET_KEY"):
        asyncio.run(a.save("hf", "", "hf_x"))
