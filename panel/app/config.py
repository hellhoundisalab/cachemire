"""Settings, all from the environment (compose.yml sets them; panel.env holds the secrets)."""
import os
from dataclasses import dataclass, field
from pathlib import Path

from .installation.capabilities import BackendSpec, load_installation_config


def _env(name: str, default: str = "") -> str:
    """A value, or the contents of the file named by NAME_FILE (Docker secrets style)."""
    path = os.environ.get(name + "_FILE")
    if path:
        return Path(path).read_text(encoding="utf-8").strip()
    return os.environ.get(name, default)


def _bool(name: str) -> bool:
    return _env(name).strip().lower() in ("1", "true", "yes", "on")


# Upstream registries: the folder under registry/, the container that serves it, its upstream.
REGISTRIES = {
    "docker.io": ("http://reg-hub:5000", "https://registry-1.docker.io"),
    "ghcr.io": ("http://reg-ghcr:5000", "https://ghcr.io"),
    "quay.io": ("http://reg-quay:5000", "https://quay.io"),
    "data.forgejo.org": ("http://reg-forgejo:5000", "https://data.forgejo.org"),
    "mcr.microsoft.com": ("http://reg-mcr:5000", "https://mcr.microsoft.com"),
}


@dataclass
class Config:
    data: Path = field(default_factory=lambda: Path(_env("PANEL_DATA", "/cache")))
    state: Path = field(default_factory=lambda: Path(_env("PANEL_STATE", "/state")))
    host: str = field(default_factory=lambda: _env("PANEL_HOST", "0.0.0.0"))
    port: int = field(default_factory=lambda: int(_env("PANEL_PORT", "8097")))
    public_url: str = field(default_factory=lambda: _env("PANEL_PUBLIC_URL").rstrip("/"))
    oidc_issuer: str = field(default_factory=lambda: _env("PANEL_OIDC_ISSUER").rstrip("/"))
    oidc_client_id: str = field(default_factory=lambda: _env("PANEL_OIDC_CLIENT_ID", "caches"))
    oidc_client_secret: str = field(default_factory=lambda: _env("PANEL_OIDC_CLIENT_SECRET"))
    admin_group: str = field(default_factory=lambda: _env("PANEL_ADMIN_GROUP", "admins"))
    logout_url: str = field(default_factory=lambda: _env("PANEL_LOGOUT_URL", "/"))
    session_key: str = field(default_factory=lambda: _env("PANEL_SESSION_KEY"))
    session_hours: int = 12
    no_auth: bool = field(default_factory=lambda: _env("PANEL_NO_AUTH") == "true")
    dev: bool = field(default_factory=lambda: _bool("PANEL_DEV"))
    devpi_url: str = field(default_factory=lambda: _env("PANEL_DEVPI_URL", "http://devpi:3141").rstrip("/"))
    olah_url: str = field(default_factory=lambda: _env("PANEL_OLAH_URL", "http://olah:8090").rstrip("/"))
    olah_config: Path = field(default_factory=lambda: Path(_env("PANEL_OLAH_CONFIG", "/olah/configs.toml")))
    scan_every: int = field(default_factory=lambda: int(_env("PANEL_SCAN_EVERY", "600")))
    health_every: int = 30
    # a service whose health check is off (tests, a machine without that cache)
    no_health: bool = field(default_factory=lambda: _bool("PANEL_NO_HEALTH"))
    # deletes stop one cache container for a moment, through a socket proxy that allows
    # only list/start/stop (empty: deletes run without stopping anything, for tests)
    docker_url: str = field(default_factory=lambda: _env("PANEL_DOCKER_URL"))
    devpi_password: str = field(default_factory=lambda: _env("DEVPI_ROOT_PASSWORD"))
    max_upload: int = field(default_factory=lambda: int(_env("PANEL_MAX_UPLOAD_GB", "20")) * 10**9)
    # the egress (mihomo): its REST controller and its proxy port; empty = no egress (tests)
    egress_url: str = field(default_factory=lambda: _env("PANEL_EGRESS_URL").rstrip("/"))
    egress_check_url: str = field(default_factory=lambda: _env("PANEL_EGRESS_CHECK_URL", "https://www.gstatic.com/generate_204"))
    egress_proxy: str = field(default_factory=lambda: _env("PANEL_EGRESS_PROXY", "http://egress:7890"))
    # the master key for logins stored in the panel (proxies, accounts, custom upstreams)
    secret_key: str = field(default_factory=lambda: _env("PANEL_SECRET_KEY"))
    # the pull-through for custom registries, and Caddy's gate for devpi: a second port,
    # only on the stack network (no login there: clients pull anonymously, read-only)
    pull_port: int = field(default_factory=lambda: int(_env("PANEL_PULL_PORT", "8098")))
    # the OpenVPN slot's container (mihomo reaches it as socks5 there, port 1080)
    vpn_host: str = field(default_factory=lambda: _env("PANEL_VPN_HOST", "cache-vpn"))
    # image scans (cache-trivy; empty: none) and how it reaches the pull-through
    trivy_url: str = field(default_factory=lambda: _env("PANEL_TRIVY_URL", "http://cache-trivy:8080").rstrip("/"))
    pull_host: str = field(default_factory=lambda: _env("PANEL_PULL_HOST", "cache-panel:8098"))
    # the MCP server's key (X-API-Key on /mcp/); empty: no MCP
    mcp_key: str = field(default_factory=lambda: _env("PANEL_MCP_KEY"))
    public_local_registry_host: str = field(default_factory=lambda: _env("PANEL_PUBLIC_LOCAL_REGISTRY_HOST", "localhost:5001"))
    public_registry_host: str = field(default_factory=lambda: _env("PANEL_PUBLIC_REGISTRY_HOST", "localhost:5000"))
    public_pypi_url: str = field(default_factory=lambda: _env("PANEL_PUBLIC_PYPI_URL", "http://localhost:3141").rstrip("/"))
    public_hf_url: str = field(default_factory=lambda: _env("PANEL_PUBLIC_HF_URL", "http://localhost:8090").rstrip("/"))
    usage_log: str = field(default_factory=lambda: _env("PANEL_USAGE_LOG"))
    # declarative config
    cachemire_config: Path = field(default_factory=lambda: Path(_env("CACHEMIRE_CONFIG")) if _env("CACHEMIRE_CONFIG") else None)
    panel_read_only: bool = field(default_factory=lambda: _bool("PANEL_READ_ONLY"))
    export_mode: str = field(default_factory=lambda: (_env("PANEL_EXPORT_MODE") or "off").strip().lower())
    export_root: str = field(default_factory=lambda: str(Path(_env("PANEL_STATE", "/state")) / "exports") if not _env("PANEL_EXPORT_ROOT") else _env("PANEL_EXPORT_ROOT"))
    s3_url: str = field(default_factory=lambda: (_env("PANEL_S3_URL") or _env("PANEL_S3_INTERNAL_URL")).rstrip("/"))
    s3_endpoint: str = field(default_factory=lambda: (_env("PANEL_S3_PUBLIC_URL") or _env("PANEL_S3_ENDPOINT") or _env("PANEL_S3_URL")).rstrip("/"))
    s3_bucket: str = field(default_factory=lambda: _env("PANEL_S3_BUCKET"))
    s3_access_key: str = field(default_factory=lambda: _env("PANEL_S3_ACCESS_KEY"), repr=False)
    s3_secret_key: str = field(default_factory=lambda: _env("PANEL_S3_SECRET_KEY"), repr=False)
    export_enabled: bool = field(default_factory=lambda: (_env("PANEL_EXPORT_MODE") or "off").strip().lower() in ("native", "s3"))
    registries_env: str = field(default_factory=lambda: _env("PANEL_REGISTRIES"))

    @property
    def pull_url(self) -> str:
        """How the panel reaches its own pull-through (prefetch through a custom registry)."""
        return f"http://127.0.0.1:{self.pull_port}"

    def check(self) -> None:
        """Refuses settings that would open the panel to everyone."""
        if self.no_auth:
            if self.dev or self.oidc_issuer or self.oidc_client_secret:
                raise SystemExit("PANEL_NO_AUTH cannot be combined with dev login or OIDC")
        elif self.dev:
            if self.host not in ("127.0.0.1", "localhost", "::1") and not os.getenv("PANEL_DEV_CONTAINER"):
                raise SystemExit("PANEL_DEV=true needs PANEL_HOST=127.0.0.1 (dev logins are for this machine only). Use PANEL_DEV_CONTAINER=true to allow 0.0.0.0 in Docker.")
            if self.oidc_issuer:
                raise SystemExit("PANEL_DEV=true and PANEL_OIDC_ISSUER together: pick one")
        elif not (self.oidc_issuer and self.oidc_client_secret):
            raise SystemExit("PANEL_OIDC_ISSUER and PANEL_OIDC_CLIENT_SECRET are required (or PANEL_DEV=true locally)")

        if self.cachemire_config and not self.cachemire_config.exists():
            raise ValueError(f"CACHEMIRE_CONFIG points to non-existent file: {self.cachemire_config}")

    @property
    def registries(self) -> dict[str, tuple[str, str]]:
        """Returns configured registry mappings: internal_url -> upstream_url.
        If cachemire_config is set and has enabled distribution backends, use those.
        Else if PANEL_REGISTRIES is set, filter REGISTRIES to those hosts.
        Else return all of REGISTRIES."""
        if self.cachemire_config and self.cachemire_config.exists():
            backends = load_installation_config(self.cachemire_config)
            enabled_dist = [b for b in backends if b.enabled and b.kind == "distribution"]
            if enabled_dist:
                return {b.id: (b.internal_url.rstrip("/"), b.upstream_url.rstrip("/") or "https://registry-1.docker.io") for b in enabled_dist}
        if self.registries_env:
            hosts = [h.strip() for h in self.registries_env.split(",") if h.strip()]
            return {h: REGISTRIES[h] for h in hosts if h in REGISTRIES}
        return dict(REGISTRIES)

    def is_read_only(self, backend_kind: str) -> bool:
        """Returns True if the backend is in read-only mode (from config or global PANEL_READ_ONLY)."""
        if self.panel_read_only:
            return True
        if not self.cachemire_config:
            return False
        backends = load_installation_config(self.cachemire_config)
        for b in backends:
            if b.kind == backend_kind and b.read_only:
                return True
        return False
