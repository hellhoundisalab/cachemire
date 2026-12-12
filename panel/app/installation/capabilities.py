from dataclasses import dataclass
from pathlib import Path

try:
    import yaml
except ImportError:
    yaml = None
import json
from typing import List, Optional, Set


@dataclass
class BackendSpec:
    id: str
    kind: str  # "distribution" | "devpi" | "olah" | "local"
    storage_root: Path
    internal_url: str
    public_url: str
    enabled: bool = True
    read_only: bool = False
    lifecycle_target: str = ""
    upstream_url: str = ""
    allowed_ops: Set[str] = None

    def __post_init__(self):
        if self.allowed_ops is None:
            self.allowed_ops = {"read", "scan", "write", "delete", "prefetch", "touch", "gc"}


def load_installation_config(path: Path) -> List[BackendSpec]:
    """
    Load backend configuration from a YAML or JSON file.
    Validates required fields and rejects incompatible modes with clear ValueError.
    """
    if not path.exists():
        raise ValueError(f"Configuration file not found: {path}")

    try:
        with open(path, 'r') as f:
            content = f.read()
            if path.suffix.lower() in ('.yaml', '.yml'):
                if yaml is None:
                    raise ValueError("YAML support is not installed; install PyYAML")
                data = yaml.safe_load(content)
            elif path.suffix.lower() == '.json':
                data = json.loads(content)
            else:
                # Try YAML first, then JSON
                try:
                    if yaml is None:
                        raise ValueError("YAML support is not installed; install PyYAML")
                    data = yaml.safe_load(content)
                except yaml.YAMLError:
                    try:
                        data = json.loads(content)
                    except json.JSONDecodeError:
                        raise ValueError("Configuration file must be YAML or JSON format")

        if not isinstance(data, dict) or 'backends' not in data:
            raise ValueError("Configuration must have a 'backends' top-level key")

        backends = []
        for item in data['backends']:
            if not isinstance(item, dict):
                raise ValueError("Each backend must be a dictionary")

            required_fields = ['id', 'kind', 'storage_root', 'internal_url', 'public_url']
            for field in required_fields:
                if field not in item:
                    raise ValueError(f"Backend {item.get('id', '<unknown>')}: missing required field '{field}'")

            kind = item['kind']
            if kind not in {"distribution", "devpi", "olah", "local"}:
                raise ValueError(f"Backend {item['id']}: invalid kind '{kind}' (must be one of: distribution, devpi, olah, local)")

            # Validate read_only with allowed_ops
            if item.get('read_only', False):
                allowed_ops = set(item.get('allowed_ops', []))
                disallowed = allowed_ops - {"read", "scan"}
                if disallowed:
                    raise ValueError(f"Backend {item['id']}: read_only=True but allowed_ops includes disallowed operations: {disallowed}")

            backend = BackendSpec(
                id=item['id'],
                kind=kind,
                storage_root=Path(item['storage_root']),
                internal_url=item['internal_url'],
                upstream_url=item.get('upstream_url', ''),
                public_url=item['public_url'],
                enabled=item.get('enabled', True),
                read_only=item.get('read_only', False),
                lifecycle_target=item.get('lifecycle_target', ''),
                allowed_ops=set(item.get('allowed_ops', []))
            )
            backends.append(backend)

        return backends

    except yaml.YAMLError as e:
        raise ValueError(f"YAML parsing error in {path}: {e}")
    except json.JSONDecodeError as e:
        raise ValueError(f"JSON parsing error in {path}: {e}")
    except ValueError as e:
        # Re-raise ValueError from our own checks
        raise
    except Exception as e:
        raise ValueError(f"Error loading configuration {path}: {e}")


def can_op_read_only(op: str) -> bool:
    return op in {"read", "scan"}


def can_op(spec: BackendSpec, op: str) -> bool:
    """
    Centralized capability check: returns True if operation is allowed.
    If read_only=True, only "read" and "scan" are allowed.
    """
    if spec.read_only:
        return can_op_read_only(op)
    return op in spec.allowed_ops