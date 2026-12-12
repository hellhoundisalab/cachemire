from pathlib import Path

import pytest
from app.installation.capabilities import BackendSpec, can_op, load_installation_config

EXAMPLE_CONFIG = Path(__file__).resolve().parents[1] / "cachemire.example.yaml"


def test_load_config_valid_yaml():
    backends = load_installation_config(EXAMPLE_CONFIG)
    by_id = {backend.id: backend for backend in backends}
    assert {"dockerhub", "local-cache", "devpi", "public-pypi"} <= by_id.keys()
    assert by_id["dockerhub"].kind == "distribution"
    assert by_id["dockerhub"].read_only is False
    assert "write" in by_id["dockerhub"].allowed_ops
    assert by_id["local-cache"].read_only is True
    assert by_id["local-cache"].allowed_ops == {"read", "scan"}


def test_load_config_invalid_kind(tmp_path):
    invalid_yaml = """
backends:
  - id: bad
    kind: invalid-kind
    storage_root: /tmp
    internal_url: http://localhost
    public_url: http://localhost
"""
    path = tmp_path / "invalid.yaml"
    path.write_text(invalid_yaml, encoding="utf-8")
    with pytest.raises(ValueError, match="invalid kind 'invalid-kind'"):
        load_installation_config(path)


def test_load_config_missing_required_field(tmp_path):
    invalid_yaml = """
backends:
  - id: bad
    kind: distribution
    storage_root: /tmp
    # missing internal_url
    public_url: http://localhost
"""
    path = tmp_path / "invalid.yaml"
    path.write_text(invalid_yaml, encoding="utf-8")
    with pytest.raises(ValueError, match="missing required field 'internal_url'"):
        load_installation_config(path)


def test_load_config_read_only_with_disallowed_ops(tmp_path):
    invalid_yaml = """
backends:
  - id: bad
    kind: distribution
    storage_root: /tmp
    internal_url: http://localhost
    public_url: http://localhost
    read_only: true
    allowed_ops:
      - read
      - write
"""
    path = tmp_path / "invalid.yaml"
    path.write_text(invalid_yaml, encoding="utf-8")
    with pytest.raises(ValueError, match="read_only=True but allowed_ops includes disallowed operations"):
        load_installation_config(path)


def test_can_op_read_only_allowed():
    spec = BackendSpec(
        id="test",
        kind="local",
        storage_root=Path("/tmp"),
        internal_url="http://localhost",
        public_url="http://localhost",
        read_only=True
    )
    assert can_op(spec, "read") is True
    assert can_op(spec, "scan") is True
    assert can_op(spec, "write") is False
    assert can_op(spec, "delete") is False
    assert can_op(spec, "prefetch") is False


def test_can_op_normal_allowed():
    spec = BackendSpec(
        id="test",
        kind="local",
        storage_root=Path("/tmp"),
        internal_url="http://localhost",
        public_url="http://localhost",
        read_only=False,
        allowed_ops={"read", "write", "delete"}
    )
    assert can_op(spec, "read") is True
    assert can_op(spec, "write") is True
    assert can_op(spec, "delete") is True
    assert can_op(spec, "scan") is False


def test_can_op_empty_allowed_ops():
    spec = BackendSpec(
        id="test",
        kind="local",
        storage_root=Path("/tmp"),
        internal_url="http://localhost",
        public_url="http://localhost",
        allowed_ops=set()
    )
    assert can_op(spec, "read") is False
    assert can_op(spec, "write") is False


def test_can_op_global_read_only(monkeypatch):
    from app.config import Config

    monkeypatch.setenv("PANEL_READ_ONLY", "true")
    cfg = Config()
    for kind in ("distribution", "devpi", "olah", "local"):
        assert cfg.is_read_only(kind)


def test_public_url_propagates():
    backends = load_installation_config(EXAMPLE_CONFIG)
    for backend in backends:
        if backend.id == "dockerhub":
            assert backend.public_url == "https://registry-1.docker.io"
        elif backend.id == "public-pypi":
            assert backend.public_url == "https://pypi.org"