"""Writes a tiny copy of /Volume4/cache's layout (registry, devpi, olah) into a directory.

  registry/docker.io: library/debian:trixie-slim (one layer), library/python:3.12-slim (an index:
      linux/amd64 cached on top of debian's layer, linux/arm64 offered but not pulled), a tag whose
      manifest blob is missing
  registry/local: local/hole:v1.0.0
  devpi: root/pypi (fastapi needing starlette (cached) and httpx (not); uvicorn requested, no file),
      root/pytorch-cpu (torch for Linux and for a Mac)
  olah: google/owl (3 files listed, 2 cached, a safetensors header with 105 parameters),
      m24/tts (a cached pickle file, a non-commercial licence)
"""
import gzip
import hashlib
import io
import json
import struct
import zipfile
from pathlib import Path

OLAH_HEADER = "<4sHHIQQBIH8s"
SHA = "cfd3195ba4ea9592eec887ded089f4c08eff231d"


class Reg:
    def __init__(self, root: Path):
        self.v2 = root / "docker" / "registry" / "v2"

    def blob(self, data: bytes) -> str:
        d = "sha256:" + hashlib.sha256(data).hexdigest()
        p = self.v2 / "blobs" / "sha256" / d[7:9] / d[7:] / "data"
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data)
        return d

    def digest_only(self, data: bytes) -> str:
        """A blob the registry knows about but never fetched."""
        return "sha256:" + hashlib.sha256(data).hexdigest()

    def tag(self, repo: str, tag: str, digest: str) -> None:
        """A tag, plus what Distribution writes beside it: a revision link per manifest it holds
        (an index's platform manifests too) and a layer link per blob."""
        r = self.v2 / "repositories" / repo
        link = r / "_manifests" / "tags" / tag / "current" / "link"
        link.parent.mkdir(parents=True, exist_ok=True)
        link.write_text(digest)
        todo = [digest]
        while todo:
            d = todo.pop()
            p = self.v2 / "blobs" / "sha256" / d[7:9] / d[7:] / "data"
            if not p.exists():
                continue
            m = json.loads(p.read_bytes())
            self._link(r / "_manifests" / "revisions", d)
            todo += [e["digest"] for e in m.get("manifests", [])]
            for b in ([m["config"]] if m.get("config") else []) + m.get("layers", []):
                if (self.v2 / "blobs" / "sha256" / b["digest"][7:9] / b["digest"][7:] / "data").exists():
                    self._link(r / "_layers", b["digest"])

    @staticmethod
    def _link(base: Path, digest: str) -> None:
        p = base / "sha256" / digest[7:] / "link"
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(digest)


def image(reg: Reg, layers: list, history: list, arch="amd64", labels=None, store=True):
    """A platform manifest + config; returns (manifest digest, manifest bytes)."""
    config = json.dumps({
        "architecture": arch, "os": "linux", "created": "2026-10-06T01:55:50Z",
        "config": {"Env": ["PATH=/usr/bin", "API_TOKEN=abc"], "Cmd": ["python3"], "Labels": labels or {}},
        "history": history, "rootfs": {"type": "layers", "diff_ids": []},
    }).encode()
    cd = reg.blob(config) if store else reg.digest_only(config)
    ls = [{"mediaType": "application/vnd.oci.image.layer.v1.tar+gzip", "digest": reg.blob(l) if store else reg.digest_only(l), "size": len(l)} for l in layers]
    m = json.dumps({"schemaVersion": 2, "mediaType": "application/vnd.oci.image.manifest.v1+json",
                    "config": {"digest": cd, "size": len(config)}, "layers": ls}).encode()
    return (reg.blob(m) if store else reg.digest_only(m)), m


def wheel(path: Path, name: str, version: str, summary: str, requires=(), lic="MIT", pyreq=">=3.9"):
    path.parent.mkdir(parents=True, exist_ok=True)
    meta = [f"Metadata-Version: 2.4", f"Name: {name}", f"Version: {version}", f"Summary: {summary}",
            f"License-Expression: {lic}", f"Requires-Python: {pyreq}", "Project-URL: Source, https://example.org/src"]
    meta += [f"Requires-Dist: {r}" for r in requires]
    with zipfile.ZipFile(path, "w") as z:
        z.writestr(f"{name}-{version}.dist-info/METADATA", "\n".join(meta) + "\n")
        z.writestr(f"{name}/__init__.py", "x = 1\n" * 50)


def olah_file(base: Path, rel: str, content: bytes, block=64 * 1024 * 1024, cached=True):
    d = base / rel
    (d / "blocks").mkdir(parents=True, exist_ok=True)
    etag = b'"e1"'
    hdr = struct.pack(OLAH_HEADER, b"OLAH", 10, 1, 117, block, len(content), 0, 1 << 20, len(etag), b"\0" * 8) + etag
    (d / "meta.bin").write_bytes(hdr)
    (d / "meta.lock").write_bytes(b"")
    if cached:
        for i in range(0, len(content), block):
            (d / "blocks" / f"block_{i // block:08d}.bin").write_bytes(content[i:i + block])


def olah_answer(path: Path, body: dict, gz=True):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"status_code": 200, "headers": {"content-encoding": "gzip" if gz else ""}}))
    raw = json.dumps(body).encode()
    Path(str(path) + ".body").write_bytes(gzip.compress(raw) if gz else raw)


def safetensors() -> bytes:
    header = json.dumps({"__metadata__": {"format": "pt"}, "w": {"dtype": "F32", "shape": [10, 10], "data_offsets": [0, 400]},
                         "b": {"dtype": "F32", "shape": [5], "data_offsets": [400, 420]}}).encode()
    return struct.pack("<Q", len(header)) + header + b"\0" * 420


def build(root: Path) -> Path:
    # ---- containers ----
    hub = Reg(root / "registry" / "docker.io")
    base_layer = b"debian-rootfs" * 1000
    deb, _ = image(hub, [base_layer], [{"created_by": "/bin/sh -c #(nop) ADD file:abc in / "}, {"created_by": "/bin/sh -c #(nop)  CMD [\"bash\"]", "empty_layer": True}])
    hub.tag("library/debian", "trixie-slim", deb)
    py_layer = b"python-install" * 500
    amd, amd_bytes = image(hub, [base_layer, py_layer], [
        {"created_by": "/bin/sh -c #(nop) ADD file:abc in / "},
        {"created_by": "ENV PYTHON_VERSION=3.12.15", "empty_layer": True},
        {"created_by": "RUN /bin/sh -c ./configure && make install # buildkit"},
    ], labels={"org.opencontainers.image.version": "3.12.15-slim", "org.opencontainers.image.description": "Python"})
    arm, arm_bytes = image(hub, [b"arm-rootfs", b"arm-python"], [], arch="arm64", store=False)
    index = json.dumps({"schemaVersion": 2, "mediaType": "application/vnd.oci.image.index.v1+json", "manifests": [
        {"digest": amd, "size": len(amd_bytes), "platform": {"architecture": "amd64", "os": "linux"},
         "annotations": {"org.opencontainers.image.base.name": "debian:trixie-slim", "org.opencontainers.image.source": "https://github.com/docker-library/python.git"}},
        {"digest": arm, "size": len(arm_bytes), "platform": {"architecture": "arm64", "os": "linux", "variant": "v8"}},
        {"digest": "sha256:" + "0" * 64, "size": 800, "platform": {"architecture": "unknown", "os": "unknown"}},
    ]}).encode()
    idx = hub.blob(index)
    hub.tag("library/python", "3.12-slim", idx)
    hub.tag("library/python", "3.12-slim-trixie", idx)
    hub.tag("library/python", "gone", "sha256:" + "f" * 64)

    local = Reg(root / "registry" / "local")
    hole, _ = image(local, [b"hole-binary" * 100], [{"created_by": "COPY hole /hole # buildkit"}])
    local.tag("local/hole", "v1.0.0", hole)

    # ---- python ----
    f = root / "devpi" / "server" / "+files" / "root"
    wheel(f / "pypi" / "+f" / "aa" / "bbbb" / "fastapi-0.143.0-py3-none-any.whl", "fastapi", "0.143.0", "FastAPI framework",
          requires=["starlette>=0.40", "httpx>=0.23 ; extra == \"standard\""])
    wheel(f / "pypi" / "+f" / "aa" / "cccc" / "fastapi-0.142.2-py3-none-any.whl", "fastapi", "0.142.2", "FastAPI framework", requires=["starlette>=0.40"])
    wheel(f / "pypi" / "+f" / "dd" / "eeee" / "starlette-1.7.0-py3-none-any.whl", "starlette", "1.7.0", "The little ASGI library", lic="BSD-3-Clause")
    wheel(f / "pytorch-cpu" / "+f" / "11" / "2222" / "torch-2.8.0+cpu-cp312-cp312-manylinux_2_28_x86_64.whl", "torch", "2.8.0+cpu", "Tensors", lic="BSD-3-Clause")
    wheel(f / "pytorch-cpu" / "+f" / "11" / "3333" / "torch-2.8.0-cp312-none-macosx_11_0_arm64.whl", "torch", "2.8.0", "Tensors", lic="BSD-3-Clause")
    (root / "devpi" / "server" / ".sqlite").write_bytes(b"\0" * 1000)

    # ---- hugging face ----
    o = root / "olah" / "repos"
    olah_answer(o / "api" / "models" / "google" / "owl" / "revision" / "main" / "meta_get.json", {
        "id": "google/owl", "sha": SHA, "author": "google", "pipeline_tag": "zero-shot-object-detection", "library_name": "transformers",
        "tags": ["license:apache-2.0", "arxiv:2306.09683"], "cardData": {"license": "apache-2.0"},
        "createdAt": "2023-10-13T00:00:00.000Z",
        "siblings": [{"rfilename": "config.json"}, {"rfilename": "model.safetensors"}, {"rfilename": "pytorch_model.bin"}, {"rfilename": "README.md"}],
    })
    olah_answer(o / "api" / "models" / "google" / "owl" / "paths-info" / SHA / "pytorch_model.bin" / "paths-info_post.json",
                [{"type": "file", "path": "pytorch_model.bin", "size": 134, "lfs": {"size": 620800000}}], gz=False)
    fb = o / "files" / "models" / "google" / "owl" / "resolve" / SHA
    olah_file(fb, "config.json", json.dumps({"model_type": "owlv2", "hidden_size": 768}).encode())
    olah_file(fb, "model.safetensors", safetensors())
    olah_file(fb, "README.md", b"---\nlicense: apache-2.0\n---\nOWLv2 finds objects.\n")

    olah_answer(o / "api" / "models" / "m24" / "tts" / "revision" / "main" / "meta_get.json", {
        "id": "m24/tts", "sha": "9e6c8d1f2a33b4c7e5d0f18a2b6c4e9d7f1a3b05", "cardData": {"license": "cc-by-nc-4.0"},
        "siblings": [{"rfilename": "model.pt"}],
    }, gz=False)
    olah_file(o / "files" / "models" / "m24" / "tts" / "resolve" / "9e6c8d1f2a33b4c7e5d0f18a2b6c4e9d7f1a3b05", "model.pt", b"PK-pickle" * 100)
    # a big file only partly here: 3 blocks of 16 bytes needed, 1 present
    olah_file(o / "files" / "models" / "m24" / "tts" / "resolve" / "9e6c8d1f2a33b4c7e5d0f18a2b6c4e9d7f1a3b05", "big.bin", b"x" * 40, block=16, cached=False)
    (o / "files" / "models" / "m24" / "tts" / "resolve" / "9e6c8d1f2a33b4c7e5d0f18a2b6c4e9d7f1a3b05" / "big.bin" / "blocks" / "block_00000000.bin").write_bytes(b"x" * 16)

    (root / "olah-configs.toml").write_text('[basic]\ncache-size-limit = "500GB"\n')
    return root


DEVPI_JSON = {
    "pypi": {"mirror_url": "https://pypi.org/simple/", "projects": ["fastapi", "starlette", "uvicorn"]},
    "pytorch-cpu": {"mirror_url": "https://download.pytorch.org/whl/cpu/", "projects": ["torch"]},
    "pytorch-cu128": {"mirror_url": "https://download.pytorch.org/whl/cu128/", "projects": []},
}
