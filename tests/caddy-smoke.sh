#!/usr/bin/env bash
# Disposable registry -> Distribution pull-through -> Caddy -> usage SQLite check.
set -euo pipefail
cd "$(dirname "$0")/.."
export MSYS_NO_PATHCONV=1
project="cachemire-caddy-test-$(python -c 'import uuid; print(uuid.uuid4().hex[:12])')"
ROOT=$(pwd -W 2>/dev/null || pwd)
export ROOT
export TEST_PANEL_IMAGE=${TEST_PANEL_IMAGE:-$project-panel}
if [[ $TEST_PANEL_IMAGE == "$project-panel" ]]; then docker build -qt "$TEST_PANEL_IMAGE" panel; fi
spec='services:
  upstream:
    image: registry:3.1.2
    environment: {OTEL_TRACES_EXPORTER: none}
  reg-hub:
    image: registry:3.1.2
    environment: {REGISTRY_PROXY_REMOTEURL: "http://upstream:5000", NO_PROXY: "*", HTTP_PROXY: "", HTTPS_PROXY: "", OTEL_TRACES_EXPORTER: none}
  caddy:
    image: caddy:2.11.9-alpine
    environment: {CADDY_LISTEN: 0.0.0.0, CADDY_OCI_HOST: mirror.test, CADDY_PORT: "9184"}
    volumes: ["${ROOT}/deploy/caddy/Caddyfile:/etc/caddy/Caddyfile:ro", "logs:/logs"]
  check:
    image: ${TEST_PANEL_IMAGE}
    entrypoint: [python]
    environment: {PYTHONPATH: /srv, PANEL_PUBLIC_REGISTRY_HOST: "mirror.test:9184", PANEL_USAGE_LOG: /logs/access.log}
    volumes: ["${ROOT}/panel:/srv:ro", "logs:/logs:ro"]
volumes: {logs: {}}'
compose() { docker compose --env-file .env.example -p "$project" -f - "$@" <<<"$spec"; }
cleanup() { compose down -v; if [[ $TEST_PANEL_IMAGE == "$project-panel" ]]; then docker image rm "$TEST_PANEL_IMAGE"; fi; }
trap cleanup EXIT
compose up -d upstream reg-hub caddy
compose run --rm check /srv/tests/seed_upstream.py http://upstream:5000
compose run --rm check -c '
import http.client, json
from pathlib import Path
from app.catalog.usage import Usage
from app.config import Config
from app.runtime.store import Store
conn = http.client.HTTPConnection("caddy", 9184, timeout=15)
def request(method, path, host="mirror.test:9184"):
    conn.request(method, path, headers={"Host": host, "Accept": "application/vnd.oci.image.index.v1+json"})
    r = conn.getresponse(); return r.status, r.read()
status, body = request("GET", "/v2/docker.io/seed/demo/manifests/1?private=omit")
assert status == 200 and len(json.loads(body)["manifests"]) == 2, (status, body)
for method, path, host in [("POST", "/v2/seed/demo/blobs/uploads/", "mirror.test:9184"), ("GET", "/gate", "mirror.test:9184"), ("GET", "/api/item", "panel.test"), ("GET", "/root/pypi", "pypi.localhost")]:
    assert request(method, path, host)[0] == 404
u = Usage(Config(), Store(Path("/tmp/test.db"))); u.name = lambda ip: ""
assert u.read() == 1 and u.of(["containers", "docker.io", "seed/demo", "1"])["n"] == 1
assert "private=omit" not in u.file.read_text()
print("OCI manifest, blocked routes, filtered log and usage attribution: OK")'
compose logs --no-log-prefix upstream | rg 'http.request.method=GET.*http.request.uri="?/v2/seed/demo/manifests/1' >/dev/null
