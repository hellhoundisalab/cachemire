"""Tests for the native read-only S3 endpoint (/s3) with zero-copy Olah block streaming."""
import datetime
import hashlib
import hmac
import json
import struct
from pathlib import Path
from urllib.parse import quote, urlencode

import pytest
from app.config import Config
from app.main import create_app
from app.scan.olah import HEADER
from fastapi.testclient import TestClient


def _make_olah_model(root: Path, filename: str, data: bytes, block_size: int = 1024) -> Path:
    entry = root / filename
    blocks = entry / "blocks"
    blocks.mkdir(parents=True)
    # Write OLAH meta.bin header
    meta = struct.pack(HEADER, b"OLAH", 10, 0, struct.calcsize(HEADER), block_size, len(data), 0, 0, 0, b"\x00" * 8)
    (entry / "meta.bin").write_bytes(meta)
    for idx, off in enumerate(range(0, len(data), block_size)):
        (blocks / f"block_{idx:08d}.bin").write_bytes(data[off : off + block_size])
    return root


def _sigv4_headers(method: str, path: str, query: str, host: str, access_key: str, secret_key: str,
                   *, amz_date=None, datestamp=None) -> dict[str, str]:
    if amz_date is None:
        amz_date = datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    if datestamp is None:
        datestamp = amz_date[:8]
    payload_hash = "UNSIGNED-PAYLOAD"
    canon_uri = quote(path, safe="/-_.~")
    canon_headers = f"host:{host}\nx-amz-content-sha256:{payload_hash}\nx-amz-date:{amz_date}\n"
    signed_headers = "host;x-amz-content-sha256;x-amz-date"
    canon_req = f"{method}\n{canon_uri}\n{query}\n{canon_headers}\n{signed_headers}\n{payload_hash}"
    scope = f"{datestamp}/us-east-1/s3/aws4_request"
    sts = f"AWS4-HMAC-SHA256\n{amz_date}\n{scope}\n{hashlib.sha256(canon_req.encode()).hexdigest()}"

    def _s(k: bytes, m: str) -> bytes:
        return hmac.new(k, m.encode("utf-8"), hashlib.sha256).digest()

    k_signing = _s(_s(_s(_s(("AWS4" + secret_key).encode(), datestamp), "us-east-1"), "s3"), "aws4_request")
    sig = hmac.new(k_signing, sts.encode(), hashlib.sha256).hexdigest()
    return {
        "host": host,
        "x-amz-date": amz_date,
        "x-amz-content-sha256": payload_hash,
        "Authorization": f"AWS4-HMAC-SHA256 Credential={access_key}/{scope}, SignedHeaders={signed_headers}, Signature={sig}",
    }


@pytest.mark.parametrize("stamp,scope,expected", [
    ("20260131T234459Z", None, False),
    ("20260131T234500Z", None, True),
    ("20260201T000000Z", None, True),
    ("20260201T001500Z", None, True),
    ("20260201T001501Z", None, False),
    ("20260201T000000Z", "20260131", False),
    ("20260201T00000Z", None, False),
    ("20260201T000000+0000", None, False),
    ("20260201T000000z", None, False),
    ("20260132T000000Z", None, False),
    ("", "20260201", False),
    (None, "20260201", False),
])
def test_native_sigv4_freshness(monkeypatch, stamp, scope, expected):
    from app.export import s3_server
    from fastapi import Request

    now = datetime.datetime(2026, 2, 1, tzinfo=datetime.timezone.utc)
    monkeypatch.setattr(s3_server, "_utc_now", lambda: now)
    monkeypatch.setenv("PANEL_S3_RO_ACCESS_KEY", "test-key")
    monkeypatch.setenv("PANEL_S3_RO_SECRET_KEY", "test-secret")
    path = "/s3/example"
    headers = _sigv4_headers("GET", path, "", "testserver", "test-key", "test-secret",
                             amz_date=stamp if stamp is not None else scope, datestamp=scope)
    if stamp is None:
        del headers["x-amz-date"]
    request = Request({"type": "http", "method": "GET", "scheme": "http", "path": path,
                       "query_string": b"", "headers": [(k.lower().encode(), v.encode()) for k, v in headers.items()]})
    assert s3_server.verify_sigv4(request, "example", None) is expected


@pytest.mark.parametrize("no_auth", [False, True])
def test_native_s3_zero_copy_olah_range_and_auth(tmp_path, monkeypatch, no_auth):
    monkeypatch.delenv("PANEL_S3_INTERNAL_URL", raising=False)
    raw = bytes(range(256)) * 6  # 1536 bytes -> 2 Olah blocks (1024 + 512)
    model_dir = _make_olah_model(tmp_path / "data/olah/repos/files/models/demo/model/resolve/abc12345", "tiny.Q4_K_M.gguf", raw, block_size=1024)

    export_root = tmp_path / "exports"
    cfg = Config(no_auth=no_auth, dev=not no_auth, data=tmp_path / "data", state=tmp_path / "state", no_health=True)
    cfg.data.mkdir(parents=True, exist_ok=True)
    cfg.state.mkdir(parents=True, exist_ok=True)
    cfg.export_enabled = True
    cfg.export_root = str(export_root)
    cfg.s3_endpoint = ""

    with TestClient(create_app(cfg)) as client:
        # Login and create zero-copy export
        if not no_auth:
            client.get("/auth/dev-login?user=admin&groups=admins", follow_redirects=False)
        res = client.post(
            "/api/exports",
            headers={"X-Panel": "1"},
            json={"model": "demo/model", "revision": "abc12345", "selection": "quant:Q4_K_M", "bucket": "bkt-a"},
        )
        assert res.status_code == 200, res.text
        creds = res.json()["credentials"]
        ak, sk = creds["access_key"], creds["secret_key"]

        # Verify zero-copy: weight file was NOT copied into buckets/bkt-a
        assert (export_root / "buckets" / "bkt-a" / "export-manifest.json").exists()
        assert not (export_root / "buckets" / "bkt-a" / "tiny.Q4_K_M.gguf").exists()

        # ListObjectsV2
        q = urlencode([("list-type", "2")])
        r_list = client.get(f"/s3/bkt-a?{q}", headers=_sigv4_headers("GET", "/s3/bkt-a", q, "testserver", ak, sk))
        assert r_list.status_code == 200, r_list.text
        assert "tiny.Q4_K_M.gguf" in r_list.text

        # HEAD
        r_head = client.head("/s3/bkt-a/tiny.Q4_K_M.gguf", headers=_sigv4_headers("HEAD", "/s3/bkt-a/tiny.Q4_K_M.gguf", "", "testserver", ak, sk))
        assert r_head.status_code == 200
        assert r_head.headers["content-length"] == str(len(raw))
        assert r_head.headers["accept-ranges"] == "bytes"

        # Range GET crossing the 1024-byte Olah block boundary (900..1199 -> 300 bytes)
        hdrs = _sigv4_headers("GET", "/s3/bkt-a/tiny.Q4_K_M.gguf", "", "testserver", ak, sk)
        hdrs["Range"] = "bytes=900-1199"
        r_range = client.get("/s3/bkt-a/tiny.Q4_K_M.gguf", headers=hdrs)
        assert r_range.status_code == 206
        assert r_range.content == raw[900:1200]

        def check_reads(key, expected=None):
            path = f"/s3/bkt-a/{key}"
            for method, ranged in [("HEAD", False), ("GET", False), ("GET", True)]:
                headers = _sigv4_headers(method, path, "", "testserver", ak, sk)
                if ranged:
                    headers["Range"] = "bytes=1-2"
                response = client.request(method, path, headers=headers)
                if expected is None:
                    assert response.status_code == 404
                else:
                    assert response.status_code == (206 if ranged else 200)
                    assert response.content == (b"" if method == "HEAD" else expected[1:3] if ranged else expected)

        bucket = export_root / "buckets/bkt-a"
        manifest = bucket / "export-manifest.json"
        saved = manifest.read_bytes()
        doc = json.loads(saved)
        (bucket / "sub").mkdir()
        (bucket / "sub/sample").write_bytes(b"sample")
        check_reads("sub/sample")  # present, but not exported
        doc["files"].append({"path": "sub/sample"})
        manifest.write_text(json.dumps(doc))
        check_reads("sub/sample", b"sample")
        check_reads("export-manifest.json")
        (bucket / "sub/sample").unlink()
        (bucket / "sub/sample").symlink_to(manifest)
        check_reads("sub/sample")
        (bucket / "sub").rename(bucket / "actual")
        (bucket / "actual/sample").unlink()
        (bucket / "actual/sample").write_bytes(b"sample")
        (bucket / "sub").symlink_to(bucket / "actual", target_is_directory=True)
        check_reads("sub/sample")
        key = "tiny.Q4_K_M.gguf"
        check_reads(key, raw)
        outside = _make_olah_model(tmp_path / "other-model", key, raw)
        doc["files"][0]["olah_dir"] = str(outside / key)
        manifest.write_text(json.dumps(doc))
        check_reads(key)
        manifest.write_bytes(saved)
        block = model_dir / key / "blocks/block_00000000.bin"
        block.unlink()
        block.symlink_to(outside / key / "blocks" / block.name)
        check_reads(key)
        manifest.rename(tmp_path / "saved-manifest")
        manifest.symlink_to(tmp_path / "saved-manifest")
        check_reads(key)
        assert client.get(f"/s3/bkt-a?{q}", headers=_sigv4_headers("GET", "/s3/bkt-a", q, "testserver", ak, sk)).status_code == 404

        # Read-only enforcement: PUT & DELETE rejected with 403 AccessDenied
        r_put = client.put("/s3/bkt-a/evil.bin", content=b"x")
        assert r_put.status_code == 403 and "AccessDenied" in r_put.text
        r_del = client.delete("/s3/bkt-a/tiny.Q4_K_M.gguf")
        assert r_del.status_code == 403 and "AccessDenied" in r_del.text

        # Unauthenticated & cross-bucket rejected
        assert client.get("/s3/bkt-a/tiny.Q4_K_M.gguf").status_code == 403
        assert client.get("/s3/bkt-b/tiny.Q4_K_M.gguf", headers=_sigv4_headers("GET", "/s3/bkt-b/tiny.Q4_K_M.gguf", "", "testserver", ak, sk)).status_code == 403

        manifest.unlink()
        manifest.write_bytes(saved)
        # Revoke key -> subsequent GET rejected
        assert client.post("/api/exports/bkt-a/revoke", headers={"X-Panel": "1"}, json={"export_id": res.json()["manifest"]["export_id"]}).status_code == 200
        assert client.get("/s3/bkt-a/tiny.Q4_K_M.gguf", headers=_sigv4_headers("GET", "/s3/bkt-a/tiny.Q4_K_M.gguf", "", "testserver", ak, sk)).status_code == 403
