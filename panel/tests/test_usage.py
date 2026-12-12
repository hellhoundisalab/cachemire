"""Caddy's access log -> last used, by whom."""
import json

from app.catalog.usage import Usage
from app.catalog.usage import item_for as classify

from .test_manage import cfg_for


def test_requests_map_to_items():
    hosts = {"registry.example.invalid": "registry", "registry.example.invalid:8443": "registry",
             "pypi.example.invalid": "pypi", "hf.example.invalid": "hf"}
    def item_for(host, uri):
        return classify(host, uri, hosts=hosts)

    assert item_for("registry.example.invalid", "/v2/docker.io/library/python/manifests/3.13-slim") == (["containers", "docker.io", "library/python", "3.13-slim"], True)
    assert item_for("registry.example.invalid:8443", "/v2/library/postgres/manifests/17") == (["containers", "docker.io", "library/postgres", "17"], True)
    assert item_for("registry.example.invalid", "/v2/fireflyiii/core/manifests/v6") == (["containers", "docker.io", "fireflyiii/core", "v6"], True)
    assert item_for("registry.example.invalid", "/v2/lscr.io/linuxserver/sonarr/manifests/4") == (["containers", "ghcr.io", "linuxserver/sonarr", "4"], True)
    assert item_for("registry.example.invalid", "/v2/nexus.work/team/app/manifests/1") == (["containers", "nexus.work", "team/app", "1"], True)
    assert item_for("registry.example.invalid", "/v2/local/hole/manifests/v1.0.0") == (["local", "local/hole", "v1.0.0"], True)
    assert item_for("example.invalid", "/v2/library/alpine/manifests/sha256:" + "a" * 64) == (None, False)
    assert item_for("registry.example.invalid", "/v2/docker.io/library/alpine/blobs/sha256:" + "a" * 64) == (None, False)
    assert item_for("pypi.example.invalid", "/root/pypi/+f/ab/cd/Fast_API-0.143.0-py3-none-any.whl") == (["python", "pypi", "fast-api", "0.143.0"], True)
    assert item_for("pypi.example.invalid", "/root/pytorch-cpu/+simple/Torch/") == (["python", "pytorch-cpu", "torch"], False)
    assert item_for("hf.example.invalid", "/intfloat/e5-small/resolve/main/model.safetensors") == (["hf", "intfloat", "e5-small"], True)
    assert item_for("hf.example.invalid", "/datasets/org/set/resolve/abc/data.parquet") == (["hf", "org", "set"], True)
    assert item_for("hf.example.invalid", "/api/models/google/owl/revision/main") == (["hf", "google", "owl"], False)
    assert item_for("example.invalid", "/api/item") == (None, False)


def line(host, uri, ip, ts, status=200, method="GET"):
    return json.dumps({"ts": ts, "status": status, "request": {"host": host, "uri": uri, "method": method, "client_ip": ip}}) + "\n"


def test_the_log_is_read_once_and_rolled_up(tmp_path):
    cfg = cfg_for(tmp_path / "cache", tmp_path / "state")
    cfg.public_registry_host = "registry.example.invalid"
    from app.runtime.store import Store
    u = Usage(cfg, Store(tmp_path / "panel.db"))
    u.name = lambda ip: {"198.51.100.20": "pc"}.get(ip, "")
    logf = tmp_path / "cache" / "caddy" / "logs" / "access.log"
    logf.parent.mkdir(parents=True)
    logf.write_text(line("registry.example.invalid", "/v2/docker.io/library/python/manifests/3.12-slim", "198.51.100.20", 1000)
                    + line("registry.example.invalid", "/v2/docker.io/library/python/manifests/3.12-slim", "198.51.100.30", 2000, method="HEAD")
                    + line("registry.example.invalid", "/v2/docker.io/library/python/manifests/nope", "198.51.100.20", 3000, status=404)
                    + '{"half a line')
    assert u.read() == 2
    assert u.read() == 0                                              # nothing new
    with open(logf, "a") as f:
        f.write('"}\n' + line("registry.example.invalid", "/v2/docker.io/library/python/manifests/3.12-slim", "198.51.100.20", 5000))
    u.read()
    got = u.of(["containers", "docker.io", "library/python"])
    assert got["n"] == 3 and got["last"] == 5_000_000
    assert [(c["name"], c["n"]) for c in got["clients"]] == [("pc", 2), ("", 1)]
    tree = {"key": "", "children": [{"key": "containers", "children": [{"key": "docker.io", "children": [
        {"key": "library/python", "children": [{"key": "3.12-slim", "children": None}, {"key": "old", "children": None}]}]}]}]}
    u.annotate(tree)
    repo = tree["children"][0]["children"][0]["children"][0]
    assert repo["uses"] == 3 and repo["used"] == 5_000_000 and repo["children"][1]["used"] is None and tree["uses"] == 3


def test_shared_hostname_different_ports(tmp_path):
    from app.catalog.usage import endpoint_hosts
    cfg = cfg_for(tmp_path, tmp_path)
    cfg.public_registry_host = "[::1]:5110"
    cfg.public_pypi_url = "http://[::1]:5111"
    cfg.public_hf_url = "https://Models.Test:443"
    hosts = endpoint_hosts(cfg)
    assert hosts == {"[::1]:5110": "registry", "[::1]:5111": "pypi",
                     "models.test": "hf", "models.test:443": "hf"}
