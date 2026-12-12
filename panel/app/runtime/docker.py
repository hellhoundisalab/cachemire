"""Starting and stopping cache containers (deletes need the store quiet), through a socket proxy
that allows only container list, start and stop; and only for the containers named here."""
import httpx

ALLOWED = {"cache-reg-hub", "cache-reg-ghcr", "cache-reg-quay", "cache-reg-forgejo", "cache-reg-mcr", "cache-reg-local",
           "cache-olah", "cache-devpi", "cache-vpn"}
BY_REGISTRY = {"docker.io": "cache-reg-hub", "ghcr.io": "cache-reg-ghcr", "quay.io": "cache-reg-quay",
               "data.forgejo.org": "cache-reg-forgejo", "mcr.microsoft.com": "cache-reg-mcr", "local": "cache-reg-local"}


class Docker:
    def __init__(self, url: str):
        self.url = url.rstrip("/")

    def _check(self, name: str) -> None:
        if name not in ALLOWED:
            raise ValueError(f"{name}: not a cache container the panel may stop")

    async def stop(self, name: str) -> None:
        self._check(name)
        async with httpx.AsyncClient(timeout=60, trust_env=False) as c:
            r = await c.post(f"{self.url}/containers/{name}/stop", params={"t": 20})
            if r.status_code not in (204, 304):
                raise ValueError(f"stop {name}: {r.status_code} {r.text[:200]}")

    async def start(self, name: str) -> None:
        self._check(name)
        async with httpx.AsyncClient(timeout=60, trust_env=False) as c:
            r = await c.post(f"{self.url}/containers/{name}/start")
            if r.status_code not in (204, 304):
                raise ValueError(f"start {name}: {r.status_code} {r.text[:200]}")


class Quiet:
    """async with Quiet(docker, name, job): the container is stopped inside, started again after
    (also when the work fails)."""

    def __init__(self, docker, name: str, job):
        self.docker, self.name, self.job = docker, name, job

    async def __aenter__(self):
        if self.docker:
            self.job.log(f"stopping {self.name}")
            await self.docker.stop(self.name)
        return self

    async def __aexit__(self, *exc):
        if self.docker:
            self.job.log(f"starting {self.name}")
            await self.docker.start(self.name)
        return False
