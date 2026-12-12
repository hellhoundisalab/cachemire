"""Push seed/demo:1 for linux/amd64 and linux/arm64 to the upstream registry for compose.demo.yml."""
import asyncio
import gzip
import hashlib
import io
import json
import sys
import tarfile

import httpx

sys.path.insert(0, '/srv')
from app.registry.oci import Registry


async def main(url: str) -> None:
    async with httpx.AsyncClient(timeout=30, trust_env=False) as c:
        for _ in range(30):
            try:
                if (await c.get(f"{url}/v2/")).status_code == 200:
                    break
            except httpx.HTTPError:
                pass
            await asyncio.sleep(1)
        reg = Registry(url, c)
        if "--catalog" in sys.argv:
            from fixtures import IMAGE_TAGS
        else:
            IMAGE_TAGS = [("seed/demo", "1")]
        for repo, tag in IMAGE_TAGS:
            if repo == 'demo/weather-atlas':
                payload = f"season,rain_mm\n{tag},{42 if tag == 'spring' else 18}\n".encode()
            else:
                payload = f'Synthetic Cachemire fixture: {repo}:{tag}\n'.encode()
            await seed(reg, repo, tag, payload)


async def seed(reg, repo, tag, payload):
    entries = []
    for arch in ("amd64", "arm64"):
        # Create minimal tar archive with demo.txt
        tar_buffer = io.BytesIO()
        with tarfile.open(fileobj=tar_buffer, mode='w') as tar:
            demo_data = payload
            tarinfo = tarfile.TarInfo(name="demo.txt")
            tarinfo.size = len(demo_data)
            tar.addfile(tarinfo, io.BytesIO(demo_data))
        raw_tar = tar_buffer.getvalue()
        diff_id = "sha256:" + hashlib.sha256(raw_tar).hexdigest()

        # Gzip the tar
        gzip_buffer = io.BytesIO()
        with gzip.GzipFile(fileobj=gzip_buffer, mode='wb', mtime=0) as gz:
            gz.write(raw_tar)
        layer = gzip_buffer.getvalue()

        # Build config with layers
        cfg = json.dumps({"architecture": arch, "os": "linux", "config": {"Cmd": ["/demo.txt"], "Labels": {"org.opencontainers.image.description": "a demo image for the panel's tests"}},
                          "rootfs": {"type": "layers", "diff_ids": [diff_id]},
                          "history": [{"created_by": "ADD demo.txt /"}]}).encode()
        ld = "sha256:" + hashlib.sha256(layer).hexdigest()
        cd = "sha256:" + hashlib.sha256(cfg).hexdigest()

        async def one(b=layer):
            yield b
        await reg.push_blob(repo, ld, len(layer), one())

        async def two(b=cfg):
            yield b
        await reg.push_blob(repo, cd, len(cfg), two())
        m = json.dumps({"schemaVersion": 2, "mediaType": "application/vnd.oci.image.manifest.v1+json",
                        "config": {"mediaType": "application/vnd.oci.image.config.v1+json", "digest": cd, "size": len(cfg)},
                        "layers": [{"mediaType": "application/vnd.oci.image.layer.v1.tar+gzip", "digest": ld, "size": len(layer)}]}).encode()
        md = "sha256:" + hashlib.sha256(m).hexdigest()
        await reg.put_manifest(repo, md, "application/vnd.oci.image.manifest.v1+json", m)
        entries.append({"mediaType": "application/vnd.oci.image.manifest.v1+json", "digest": md, "size": len(m), "platform": {"os": "linux", "architecture": arch}})
    idx = json.dumps({"schemaVersion": 2, "mediaType": "application/vnd.oci.image.index.v1+json", "manifests": entries}).encode()
    await reg.put_manifest(repo, tag, "application/vnd.oci.image.index.v1+json", idx)
    print(f"seeded {repo}:{tag} sha256:" + hashlib.sha256(idx).hexdigest())


asyncio.run(main(sys.argv[1] if len(sys.argv) > 1 else "http://upstream:5000"))
