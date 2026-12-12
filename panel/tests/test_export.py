"""
Integration and unit tests for export module.
"""

import hashlib
import json
import os
import shutil
import sys
import tempfile
from pathlib import Path

import pytest

sys.path.append(str(Path(__file__).parent.parent.parent))
from app.config import Config
from app.export import ExportBuilder, ScopedBucketGateway, plan_export
from app.main import create_app
from fastapi.testclient import TestClient


def _login(client: TestClient) -> None:
    r = client.get("/auth/dev-login?user=admin&groups=admins", follow_redirects=False)
    assert r.status_code in (302, 303)


def test_export_disabled_returns_404(tmp_path):
    cfg = Config(dev=True, data=tmp_path / "data", state=tmp_path / "state", no_health=True)
    cfg.data.mkdir(parents=True, exist_ok=True)
    cfg.state.mkdir(parents=True, exist_ok=True)
    cfg.export_enabled = False

    with TestClient(create_app(cfg)) as client:
        _login(client)
        response = client.get("/api/summary")
        assert response.status_code == 200
        assert response.json()["exportEnabled"] is False

        response = client.get("/api/exports")
        assert response.status_code == 404


def test_export_api_lifecycle(tmp_path):
    model_dir = tmp_path / "data/olah/repos/files/models/demo/model/resolve/commit123"
    model_dir.mkdir(parents=True)
    (model_dir / "model.Q4_K_M.gguf").write_bytes(b"x" * 1024)

    export_root = tmp_path / "exports"
    cfg = Config(dev=True, data=tmp_path / "data", state=tmp_path / "state", no_health=True)
    cfg.data.mkdir(parents=True, exist_ok=True)
    cfg.state.mkdir(parents=True, exist_ok=True)
    cfg.export_enabled = True
    cfg.export_root = str(export_root)
    cfg.s3_endpoint = "http://127.0.0.1:9000"

    with TestClient(create_app(cfg)) as client:
        _login(client)
        hdr = {"X-Panel": "1"}
        # Summary advertises exportEnabled=True
        summary = client.get("/api/summary")
        assert summary.status_code == 200
        assert summary.json()["exportEnabled"] is True

        # Plan
        plan_resp = client.post("/api/exports/plan", headers=hdr, json={
            "model": "demo/model",
            "revision": "commit123",
            "selection": "all",
        })
        assert plan_resp.status_code == 200
        assert plan_resp.json()["commit_sha"] == "commit123"

        # Create
        create_resp = client.post("/api/exports", headers=hdr, json={
            "model": "demo/model",
            "revision": "commit123",
            "selection": "all",
            "bucket": "test-bucket",
        })
        assert create_resp.status_code == 200
        created = create_resp.json()
        assert created["bucket"] == "test-bucket"
        assert "credentials" in created

        # List (must NOT expose secret_key)
        list_resp = client.get("/api/exports")
        assert list_resp.status_code == 200
        assert "secret_key" not in list_resp.text

        # Revoke
        rev_resp = client.post("/api/exports/test-bucket/revoke", headers=hdr, json={"export_id":created["manifest"]["export_id"]})
        assert rev_resp.status_code == 200

        # Delete
        assert client.delete("/api/exports/test-bucket", headers=hdr).status_code == 400
        del_resp = client.request("DELETE", "/api/exports/test-bucket", headers=hdr, json={"confirm":"test-bucket", "export_id":created["manifest"]["export_id"]})
        assert del_resp.status_code == 200
        assert (model_dir / "model.Q4_K_M.gguf").exists()


def test_select_gguf_and_safetensors():
    # Create temporary test model
    with tempfile.TemporaryDirectory() as tmpdir:
        model_dir = Path(tmpdir)
        
        # Create two GGUF files
        (model_dir / "model.Q4_K_M.gguf").write_bytes(b"a" * 1024)
        (model_dir / "model.Q8_0.gguf").write_bytes(b"b" * 2048)
        
        # Create safetensors index + shards
        (model_dir / "model.safetensors.index.json").write_text(json.dumps({
            "weight_map": {
                "layer1": "model-00001-of-00002.safetensors",
                "layer2": "model-00002-of-00002.safetensors"
            }
        }))
        (model_dir / "model-00001-of-00002.safetensors").write_bytes(b"c" * 512)
        (model_dir / "model-00002-of-00002.safetensors").write_bytes(b"d" * 512)
        (model_dir / "config.json").write_text("{}")
        
        # Test GGUF selection
        plan = plan_export(str(model_dir), "commit123", "quant:Q4_K_M")
        assert len(plan.files) == 1
        assert plan.files[0]["path"] == "model.Q4_K_M.gguf"
        assert plan.files[0]["size"] == 1024
        
        # Test safetensors selection
        plan = plan_export(str(model_dir), "commit123", "safetensors")
        assert len(plan.files) == 4  # index + 2 shards + config.json
        assert any(f["path"] == "model.safetensors.index.json" for f in plan.files)
        assert any(f["path"] == "model-00001-of-00002.safetensors" for f in plan.files)
        assert any(f["path"] == "model-00002-of-00002.safetensors" for f in plan.files)
        assert any(f["path"] == "config.json" for f in plan.files)
        
        # Test missing shard blocks publication
        (model_dir / "model-00001-of-00002.safetensors").unlink()
        plan = plan_export(str(model_dir), "commit123", "safetensors")
        assert len(plan.missing_files) == 1
        


def test_managed_export_race_and_isolation(tmp_path, monkeypatch):
    from concurrent.futures import ThreadPoolExecutor
    cfg = Config(data=tmp_path/'data', state=tmp_path/'state', export_enabled=True)
    builder = ExportBuilder(tmp_path/'exports')
    gateway = ScopedBucketGateway(builder.buckets)
    body = dict(kind='datasets', model='demo/data', revision='v1', bucket='test-data')
    path = cfg.data/'olah/repos/files/datasets/demo/data/resolve/v1'
    path.mkdir(parents=True)
    (path/'tiny').write_bytes(b'data')
    for bad in [dict(model=str(path)), dict(revision='v2'), dict(bucket='not valid')]:
        with pytest.raises((ValueError, OSError)):
            builder.prepare(cfg, body | bad, creating=True)
    (path/'alias').symlink_to(path/'tiny')
    with pytest.raises(ValueError):
        builder.prepare(cfg, body)
    (path/'alias').unlink()
    def create(_):
        try:
            return builder.build(cfg, body, gateway)[0]
        except ValueError:
            return None
    with ThreadPoolExecutor(2) as workers:
        results = list(workers.map(create, range(2)))
    winner, = [item for item in results if item]
    neighbor = builder.buckets/'neighbor'
    neighbor.mkdir()
    (neighbor/'keep').write_bytes(b'keep')
    with pytest.raises((ValueError, OSError)):
        builder.delete_export('neighbor', 'neighbor', winner['export_id'], gateway)
    with pytest.raises(ValueError):
        builder.delete_export(body['bucket'], body['bucket'], 'stale', gateway)
    monkeypatch.setenv('PANEL_S3_URL', 'http://localhost.invalid')
    with pytest.raises(ValueError, match='remote publication disabled'):
        builder.prepare(cfg, body | dict(bucket='other-data'), creating=True)
    builder.delete_export(body['bucket'], body['bucket'], winner['export_id'], gateway)
    assert (neighbor/'keep').read_bytes() == b'keep'
    assert (path/'tiny').read_bytes() == b'data'
