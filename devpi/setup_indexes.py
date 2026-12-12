"""Make sure one mirror index per configured PyTorch flavour exists (e.g. root/pytorch-cpu).
Talks to the local server directly so it does not depend on external TLS."""
import base64
import json
import os
import time
import urllib.error
import urllib.request

URL = "http://127.0.0.1:3141"


def call(method, path, body=None, auth=None):
    headers = {"Accept": "application/json", "Content-Type": "application/json"}
    if auth:
        headers["X-Devpi-Auth"] = base64.b64encode(f"root:{auth}".encode()).decode()
    req = urllib.request.Request(
        URL + path,
        json.dumps(body).encode() if body is not None else None,
        headers,
        method=method,
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.status, json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        return e.code, {}


for _ in range(60):
    try:
        urllib.request.urlopen(URL + "/+api", timeout=2)
        break
    except OSError:
        time.sleep(2)

password = os.environ.get("DEVPI_ROOT_PASSWORD", "change-me")
status, data = call("POST", "/+login", {"user": "root", "password": password})
if status != 200:
    raise SystemExit(f"devpi setup: root login failed ({status})")
token = data["result"]["password"]
existing = call("GET", "/root")[1]["result"]["indexes"]

for flavour in os.environ.get("PYTORCH_FLAVOURS", "").split():
    name = f"pytorch-{flavour}"
    if name in existing:
        continue
    status, _ = call(
        "PUT",
        f"/root/{name}",
        {
            "type": "mirror",
            "mirror_url": f"https://download.pytorch.org/whl/{flavour}/",
            "volatile": False,
            "mirror_no_project_list": True,
        },
        auth=token,
    )
    print(f"devpi setup: created root/{name} ({status})", flush=True)

for name in ["pypi"] + [f"pytorch-{f}" for f in os.environ.get("PYTORCH_FLAVOURS", "").split()]:
    status, data = call("GET", f"/root/{name}")
    config = data.get("result", {})
    if status == 200 and not config.get("mirror_no_project_list"):
        config.pop("projects", None)
        config["mirror_no_project_list"] = True
        status, _ = call("PATCH", f"/root/{name}", config, auth=token)
        print(f"devpi setup: root/{name} mirror_no_project_list ({status})", flush=True)
