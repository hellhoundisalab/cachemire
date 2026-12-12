"""
Scoped read-only S3 gateway for model buckets.
"""

import json
import os
import secrets
from pathlib import Path
from typing import Dict, List, Optional


class ScopedBucketGateway:
    def __init__(self, buckets_root: str):
        self.buckets_root = Path(buckets_root).resolve()
        # In real implementation, this would read from a credentials store (e.g. DB, file)
        # For now, we simulate with in-memory structure
        self.buckets: Dict[str, Dict] = {}
        
    def issue_credentials(self, bucket_name: str, user_id: str) -> Dict[str, str]:
        """
        Issue read-only credentials for a specific bucket.
        Returns: {"access_key", "secret_key", "bucket", "revoked": bool}
        """
        if not (self.buckets_root / bucket_name).exists():
            raise FileNotFoundError(f"Bucket not found: {bucket_name}")
        
        # Generate unique cryptographically random keys on every issue/reissue
        access_key = "AKIA" + secrets.token_hex(8).upper()
        secret_key = secrets.token_hex(20)
        
        self.buckets[bucket_name] = {
            "access_key": access_key,
            "secret_key": secret_key,
            "bucket": bucket_name,
            "revoked": False,
            "user_id": user_id
        }
        
        return {
            "access_key": access_key,
            "secret_key": secret_key,
            "bucket": bucket_name,
            "revoked": False  # type: ignore
        }
    
    def revoke_credentials(self, bucket_name: str):
        """
        Revoke all credentials for a bucket.
        """
        if bucket_name in self.buckets:
            self.buckets[bucket_name]["revoked"] = True
    
    def authorize_request(self, access_key: str, secret_key: str, bucket_name: str, method: str, path: str) -> bool:
        """
        Check if request is authorized.
        
        Returns True if authorized, False if rejected.
        """
        
        # Find bucket by access_key
        bucket_info = None
        for name, info in self.buckets.items():
            if info["access_key"] == access_key and info["secret_key"] == secret_key:
                bucket_info = info
                break
        
        if not bucket_info:
            return False  # Invalid credentials
        
        if bucket_info["revoked"]:
            return False  # Revoked
        
        if bucket_info["bucket"] != bucket_name:
            return False  # Cross-bucket access
        
        # Allow only read operations
        allowed_methods = ["GET", "HEAD", "LIST", "Range GET"]
        if method not in allowed_methods:
            return False
        
        # Validate path: must be within bucket
        if ".." in path or path.startswith("/"):
            return False
        
        return True
    
    def get_bucket_path(self, bucket_name: str) -> Optional[Path]:
        """
        Return the local path to the bucket, if it exists.
        """
        path = self.buckets_root / bucket_name
        if path.exists():
            return path
        return None

    def list_buckets(self) -> List[str]:
        """List published bucket directories."""
        if not self.buckets_root.exists():
            return []
        return sorted(p.name for p in self.buckets_root.iterdir() if p.is_dir())

    def read_manifest(self, bucket_name: str) -> Optional[Dict]:
        """Read export-manifest.json for a bucket (never contains credentials)."""
        manifest_path = self.buckets_root / bucket_name / "export-manifest.json"
        if not manifest_path.exists():
            return None
        return json.loads(manifest_path.read_text(encoding="utf-8"))
