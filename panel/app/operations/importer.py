"""Import: our own image from a `docker save` / OCI archive into local/<name>:<tag>.

The upload is streamed to /state/uploads first (it can be gigabytes); the job then pushes its blobs
and manifests to reg-local. Both archive kinds are read: an OCI layout (index.json + blobs/, what
Docker 25+ writes) and the classic docker-save one (manifest.json + layer tars, pushed as
uncompressed OCI layers).
"""
import hashlib
import json
import re
import tarfile
from pathlib import Path

from ..operations.prefetch import client
from ..registry import oci

NAME = re.compile(r"^[a-z0-9]+([._-][a-z0-9]+)*(/[a-z0-9]+([._-][a-z0-9]+)*)*$")
TAG = re.compile(r"^[\w][\w.-]{0,127}$")


def check_target(name: str, tag: str):
    name = re.sub(r"^local/", "", name.strip().strip("/").lower())
    if not NAME.match(name) or not TAG.match(tag or ""):
        raise ValueError("name: lowercase letters, digits, . _ - and /; tag: letters, digits, . _ -")
    return "local/" + name, tag


def _sha(f) -> tuple:
    h, n = hashlib.sha256(), 0
    while chunk := f.read(1 << 20):
        h.update(chunk)
        n += len(chunk)
    return "sha256:" + h.hexdigest(), n


class Archive:
    """Blobs and manifests of an image archive, by digest."""

    def __init__(self, path: Path):
        self.tar = tarfile.open(path)
        self.members = {m.name.lstrip("./"): m for m in self.tar.getmembers() if m.isfile()}

    def read(self, name: str) -> bytes:
        return self.tar.extractfile(self.members[name]).read()

    def open(self, name: str):
        return self.tar.extractfile(self.members[name])

    def plan(self):
        """[(name in archive, digest, size)] blobs, then [(digest, media type, raw)] manifests,
        the last one being what the tag points at."""
        if "index.json" in self.members and "oci-layout" in self.members:
            return self._plan_oci()
        if "manifest.json" in self.members:
            return self._plan_docker()
        raise ValueError("not an image archive (no index.json or manifest.json)")

    def _plan_oci(self):
        idx = json.loads(self.read("index.json"))
        blobs, manifests, seen = [], [], set()

        def blob_of(d):
            return f"blobs/{d.replace(':', '/')}"

        def walk(desc):
            if blob_of(desc["digest"]) not in self.members:
                return            # docker save lists every platform of the index, but ships only the local one
            raw = self.read(blob_of(desc["digest"]))
            m = json.loads(raw)
            mt = desc.get("mediaType") or m.get("mediaType")
            if "manifests" in m:
                for e in m["manifests"]:
                    if (e.get("platform") or {}).get("os") in (None, "unknown") and (e.get("annotations") or {}).get("vnd.docker.reference.type"):
                        continue                                  # attestations stay home
                    walk(e)
                m["manifests"] = [e for e in m["manifests"] if any(x[0] == e["digest"] for x in manifests)]
                raw = json.dumps(m).encode()
                manifests.append(("sha256:" + hashlib.sha256(raw).hexdigest(), mt, raw))
                return
            for d in [m["config"]] + m.get("layers", []):
                if d["digest"] not in seen:
                    seen.add(d["digest"])
                    blobs.append((blob_of(d["digest"]), d["digest"], d.get("size") or self.members[blob_of(d["digest"])].size))
            manifests.append((desc["digest"], mt, raw))

        top = idx["manifests"]
        if len(top) == 1:
            walk(top[0])
        else:
            for e in top:
                walk(e)
            raw = json.dumps({"schemaVersion": 2, "mediaType": "application/vnd.oci.image.index.v1+json",
                              "manifests": [{"mediaType": mt, "digest": d, "size": len(r)} for d, mt, r in manifests]}).encode()
            manifests.append(("sha256:" + hashlib.sha256(raw).hexdigest(), "application/vnd.oci.image.index.v1+json", raw))
        return blobs, manifests

    def _plan_docker(self):
        entry = json.loads(self.read("manifest.json"))[0]
        cfg_raw = self.read(entry["Config"])
        cfg_digest = "sha256:" + hashlib.sha256(cfg_raw).hexdigest()
        blobs = [(entry["Config"], cfg_digest, len(cfg_raw))]
        layers = []
        for name in entry["Layers"]:
            d, n = _sha(self.open(name))
            blobs.append((name, d, n))
            layers.append({"mediaType": "application/vnd.oci.image.layer.v1.tar", "digest": d, "size": n})
        raw = json.dumps({"schemaVersion": 2, "mediaType": "application/vnd.oci.image.manifest.v1+json",
                          "config": {"mediaType": "application/vnd.oci.image.config.v1+json", "digest": cfg_digest, "size": len(cfg_raw)},
                          "layers": layers}).encode()
        return blobs, [("sha256:" + hashlib.sha256(raw).hexdigest(), "application/vnd.oci.image.manifest.v1+json", raw)]


async def run_import(job) -> None:
    p = job.params
    name, tag = check_target(p["name"], p["tag"])
    path = Path(p["upload"])
    try:
        arch = Archive(path)
        blobs, manifests = arch.plan()
        job.log(f"{len(blobs)} blobs, {len(manifests)} manifests -> {name}:{tag}")
        items = [(job.item(f"blob {d[7:19]}", size), member, d, size) for member, d, size in blobs]
        async with client() as c:
            reg = oci.Registry(oci.LOCAL, c)
            for it, member, d, size in items:
                f = arch.open(member)

                async def chunks(f=f, it=it):
                    while chunk := f.read(1 << 20):
                        it.add(len(chunk))
                        yield chunk
                await reg.push_blob(name, d, size, chunks())
                it.finish()
            for d, mt, raw in manifests[:-1]:
                await reg.put_manifest(name, d, mt, raw)
            d, mt, raw = manifests[-1]
            await reg.put_manifest(name, tag, mt, raw)
        job.log(f"pushed {name}:{tag} ({d[:19]}…)")
    finally:
        path.unlink(missing_ok=True)
