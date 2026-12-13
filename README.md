# Cachemire

Cachemire is a self-hosted LAN cache and web control plane for container images, Python wheels, and Hugging Face models. Download an artifact once, reuse it across every machine on your network, and inspect cached tags, builds, revisions, background jobs, and egress routing from a single panel.

### How it works

```text
LAN / localhost clients
  ├── docker / OCI  ──▶ :5000  Docker Hub pull-through mirror ──┐
  │                 └─▶ :5001  Local writable OCI registry      │
  ├── pip / uv      ──▶ :3141  devpi simple index cache         ├──▶ Upstream (direct or optional
  ├── HF_ENDPOINT   ──▶ :8090  Olah Hugging Face cache          ┘    mihomo egress / OpenVPN exit)
  └── Browser       ──▶ :8097  Web Panel (inspect, jobs, native /s3)

Optional overlays: Caddy ingress (:8080 / :8098 gate) · Trivy scanning · Externa/Native S3 export
```

![Cache overview with size and backend status for Images, Python and Hugging Face, plus free disk space](docs/images/overview.png)

## Features

- **Container images (OCI mirror & local registry).** OCI Distribution runs two registries: a Docker Hub pull-through mirror (`:5000`) and a separate writable local registry (`:5001`). Browse a tag by platform to see which manifests are cached and copy ready-to-run pull commands. Push private builds to the local registry, not the mirror. The screenshot below shows the sample `demo/python` repository with `3.12-alpine` and `3.13-slim` tags.

  ![The demo/python repository with both tags and a Docker pull command for localhost:5000](docs/images/images.png)

- **Python wheels (devpi).** Point `pip` or `uv` at devpi's simple index (`:3141`) to cache packages on first download and select wheels matching your platform and build variants. The screenshot below shows synthetic `cachemire-demo-torch` wheels with `+cpu`, `+cu124`, and `+cu128` suffixes.

  ![Python index showing synthetic wheel versions and build variants](docs/images/python.png)

- **Hugging Face models & S3 exports (Olah).** Set `HF_ENDPOINT` to Olah (`:8090`) to cache model repositories locally. The panel groups cached files by revision so you can inspect a specific snapshot rather than just a repository name. You can also export a model revision: native S3 serves a read-only export at `/s3` by reading Olah block data in place (zero-copy for those blocks, keeping referenced blocks available) and copying ordinary files into export storage, while RustFS or another S3-compatible store publishes a durable copy independent of the cache under its own prefix in the configured shared bucket. The screenshot below shows the sample `Qwen/Qwen3.5-35B-A3B` layout.

  ![Hugging Face browser showing a model repository, revision and file list](docs/images/hugging-face.png)

- **Per-upstream egress routing (mihomo).** With the mihomo overlay enabled, assign a proxy or group directly on the upstream card. Destination-host rules use the first match. Use `fallback` to prefer the first healthy proxy in an ordered list, `url-test` to choose by latency, or `select` to pin a member. An optional, separately provisioned OpenVPN container provides one tunnel at a time as a SOCKS5 exit; the mihomo overlay does not start it. In the screenshot below, the `demo-fallback` group uses `exit-east`, followed by `exit-west` and `direct`.

  ![Fallback group settings with the ordered members and the registry health-check URL](docs/images/proxies.png)

- **Background jobs & operations.** Prefetch, import, delete, and rescan run as managed jobs. Reorder waiting jobs and follow progress by file or layer. If the panel restarts mid-transfer, the interrupted job is marked failed rather than silently reported as complete. Select **Done** to review finished work, as shown below with three completed image jobs and an empty queue.

  ![Jobs view with three completed image jobs and none running, stalled, queued or failed](docs/images/jobs.png)

## Try the local demo

> **Local demo only.** The demo panel grants administrator access without a password. Keep the ports on loopback. The sample images contain text, the wheels are not PyTorch, and the model layouts contain no weights. Do not use the demo index or artifacts in a real environment.

From the repository root, start the [demo](compose.demo.yml) with Docker (Linux containers) and Compose v2. It uses loopback ports 3141, 5000, 8090, 8097 and 8098. No working `.env` or external artifact accounts are required. The initial build and image downloads need network access; the sample artifacts themselves come from local upstreams.

```sh
docker compose --env-file deploy/demo.env -p cachemire-demo -f compose.demo.yml up -d --build
```

[Sign in to the demo panel](http://127.0.0.1:8097/auth/dev-login?user=admin&groups=admins) to browse a small OCI image, Python wheel and model configuration. This administrator login is for local evaluation only. Images groups the local registry and mirror: either enabled branch makes the group available. A grey section labeled `Disabled in configuration` cannot be opened; an enabled but unreachable backend can still be opened for inspection.

Try the sample artifacts through their cache endpoints:

```sh
docker pull 127.0.0.1:5000/seed/demo:1
python -m pip download --no-deps --no-cache-dir --index-url http://127.0.0.1:3141/root/pypi/+simple/ cachemire-demo==1.0.0
curl -fL http://127.0.0.1:8090/demo/tiny/resolve/main/config.json
```

The demo pre-seeds synthetic sample repositories so you can explore the UI right away: `demo/python` (`3.12-alpine`, `3.13-slim` text-only images), `cachemire-demo-torch` (`0.1.0` and `0.2.0` wheels with `+cpu`, `+cu124`, and `+cu128` suffixes), and layout-only `Qwen/Qwen3.5-35B-A3B`, Gemma, and GGUF entries (no downloadable model weights).

If startup fails, run `docker compose --env-file deploy/demo.env -p cachemire-demo -f compose.demo.yml ps -a`; `seed` and `warm` should exit with code 0. Check `logs warm` with the same Compose options for the failing cache. To free the ports **without deleting cached artifacts or panel state**, run:

```sh
docker compose --env-file deploy/demo.env -p cachemire-demo -f compose.demo.yml down
```

## Run the full stack

The [base Compose file](compose.yml) uses named volumes and binds published ports to loopback by default. Stop the demo first because the ports overlap. Copy [.env.example](.env.example) to `.env` if you do not already have one, then configure:

- `PANEL_PUBLIC_URL`: the panel origin as seen by the browser. Register that origin plus `/auth/callback` as the redirect URI for a confidential OpenID Connect client.
- `PANEL_OIDC_ISSUER`, `PANEL_OIDC_CLIENT_ID`, `PANEL_OIDC_CLIENT_SECRET`: required by base and attach. Configure your identity provider to include the administrator group in `groups`; `PANEL_ADMIN_GROUP` defaults to `admins`.
- `DEVPI_ROOT_PASSWORD`: set a private password before the first start instead of relying on the Compose default. Keep `.env` private.

```sh
docker compose -p cachemire -f compose.yml up -d --build
```

| Service | Default host endpoint | Use |
| --- | --- | --- |
| Panel | `http://127.0.0.1:8097` | Sign in and browse cached artifacts |
| Docker Hub mirror | `127.0.0.1:5000` | Pull an image, e.g. `docker pull 127.0.0.1:5000/library/alpine:3.20` |
| Local registry | `127.0.0.1:5001` | Tag and push your own images |
| devpi | `http://127.0.0.1:3141` | Use `/root/pypi/+simple/` as the pip index |
| Olah | `http://127.0.0.1:8090` | Set `HF_ENDPOINT` for a Hugging Face client |

In the panel, open **Images** and select a mirror or **Local images**. Local images are not refilled after deletion. Existing `/tree/local` links still work. Set `PANEL_PUBLIC_LOCAL_REGISTRY_HOST` to the client-facing local registry (default `localhost:5001`) for both pull and push commands.

For remote clients, configure TLS and access controls at your ingress. Panel login does not authenticate direct registry or mirror traffic. Set `PANEL_PUBLIC_REGISTRY_HOST`, `PANEL_PUBLIC_PYPI_URL`, and `PANEL_PUBLIC_HF_URL` to the addresses clients can reach; these settings do not publish ports. To stop the base stack while retaining data, run `docker compose -p cachemire -f compose.yml down` without `-v`.

## Other deployment modes

These two modes are **standalone**, not overlays on the base stack:

- **Local administrator without OIDC:** `docker compose --env-file .env.example -p cachemire-noauth -f compose.noauth.yml up -d --build` runs the [no-auth stack](compose.noauth.yml). The panel defaults to `http://127.0.0.1:8197`; its cache services still need ports 5000, 5001, 3141, and 8090. Anyone who can reach the panel is an administrator. Do not forward its port or expose it through a public proxy.
- **Inspect existing storage:** Set `CACHE_DATA` to the absolute path of an existing cache root and configure OIDC as for the base stack. Run `python deploy/attach.py -p cachemire-attach` on the Docker host with a local Docker context. The [attach configuration](compose.attach.yml) starts only the panel, mounts the cache read-only at `/cache`, and keeps panel state in a separate writable volume. It does not start or health-check cache services. The default panel port, 8097, must be free.

## Optional services for the base stack

Add an overlay with a second `-f` argument, for example `docker compose -p cachemire -f compose.yml -f compose.trivy.yml up -d --build`. Use the same project name and file selection for subsequent Compose commands.

| Overlay | What it adds |
| --- | --- |
| [compose.egress.yml](compose.egress.yml) | A mihomo proxy for outbound registry mirror, devpi, and Olah traffic. Without this overlay, leave `CACHEMIRE_HTTP_PROXY` and `CACHEMIRE_HTTPS_PROXY` empty for direct access or set them for an existing proxy. |
| [compose.trivy.yml](compose.trivy.yml) | A Trivy scanning service and a volume for its cache. |
| [compose.export.yml](compose.export.yml) | A RustFS endpoint for model exports. Set `S3_ACCESS_KEY` and `S3_SECRET_KEY` for RustFS administration. Provision a separate bucket-scoped panel identity and set `PANEL_S3_ACCESS_KEY` and `PANEL_S3_SECRET_KEY` for it. |

Exports are off by default. For the built-in read-only S3 endpoint at `/s3`, use `PANEL_EXPORT_MODE=native` with `PANEL_S3_RO_ACCESS_KEY` and `PANEL_S3_RO_SECRET_KEY` instead of the RustFS overlay.

## Optional local Caddy ingress

The base stack does not install Caddy. For an OIDC-configured base installation,
run from the project root (use that installation's Compose project name).
Keep `CACHEMIRE_BIND=127.0.0.1`. Do not layer this example onto demo, attach or no-auth.

```sh
docker compose -f compose.yml -f compose.caddy.yml config -q
docker compose -f compose.yml -f compose.caddy.yml up -d --build
docker compose -f compose.yml -f compose.caddy.yml exec caddy caddy validate --config /etc/caddy/Caddyfile
curl --noproxy '*' --resolve oci.localhost:8080:127.0.0.1 http://oci.localhost:8080/v2/
```

Only HTTP on `127.0.0.1:8080` is added. Use three distinct DNS names resolving to loopback:
`oci.localhost:8080` for registry clients, `http://pypi.localhost:8080/root/pypi/+simple/`
for pip and `HF_ENDPOINT=http://hf.localhost:8080` for Hugging Face clients.
Override `CADDY_PORT`, `CADDY_OCI_HOST`, `CADDY_PYPI_HOST` and `CADDY_HF_HOST` before starting;
the overlay passes the same public endpoints to the panel and devpi. This is a local HTTP
example, not public TLS or client authentication. Use HTTPS and an explicit access policy
before allowing remote clients. Do not globally disable container registry TLS checks.

Only GET/HEAD are forwarded. Docker Hub (unprefixed or `docker.io/`) uses the Distribution
pull-through mirror at `reg-hub:5000`; dotted custom registry prefixes use `panel:8098`.
Python simple-index and file requests pass the panel's internal `/gate` before reaching
devpi on 3141. Olah reads reach 8090. The ingress does not forward the panel (8097),
local push registry (5001), controller, Docker API or no-auth login. Base service ports
remain bound according to `CACHEMIRE_BIND`; the proxy is not a firewall for those ports.

**Already running Caddy on the host:** do not start a second Compose Caddy. Keep your
existing global options; copy only the site block from `deploy/caddy/Caddyfile` into
your Caddy configuration. For the default loopback site, replace the four backend
addresses with `127.0.0.1:5000`, `127.0.0.1:8098`, `127.0.0.1:3141`, `127.0.0.1:8090`
respectively (including both occurrences of the pull/gate address). Set the log output
to `/var/log/cachemire/access.log`. On Linux with the packaged caddy service:

```sh
sudo install -d -o caddy -g caddy -m 0750 /var/log/cachemire
sudo -u caddy caddy validate --config /etc/caddy/Caddyfile && sudo systemctl reload caddy
export PANEL_PUBLIC_REGISTRY_HOST=oci.localhost:8080
export PANEL_PUBLIC_PYPI_URL=http://pypi.localhost:8080 PANEL_PUBLIC_HF_URL=http://hf.localhost:8080
docker compose -f compose.yml -f deploy/caddy/compose.host.yml up -d --build
```

If you choose another host log directory, set `CADDY_LOG_DIR` to match. Mount the directory,
not the individual file, so rotation stays visible. Both examples mount logs read-only in
the panel; `PANEL_USAGE_LOG` names the active file inside the panel (default without an override:
`/cache/caddy/logs/access.log`). Give the panel read and traversal permission, not write access.
The shared JSON log omits headers and query strings but retains client IP, time, host and
artifact path. Restrict access to both logs and the panel usage database. Caddy rotates at
10 MiB and retains up to three archives for up to 72 hours; rotation does not erase SQLite
usage history. Backend services have their own logging policies.

Reproduce the isolated upstream and log-attribution check with `bash tests/caddy-smoke.sh`
(Docker Compose, Bash, Python, ripgrep; no published ports or working `.env` required).

## License

Cachemire is distributed under the [MIT License](LICENSE).

*I built Cachemire for my homelab. I wanted downloads to be faster on my LAN and to depend a little less on the internet. It’s vibe-coded, but I make the decisions, check the results myself, and use it at home.*
