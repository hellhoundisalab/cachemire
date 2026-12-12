import hashlib
import hmac
import os
import re
import xml.etree.ElementTree as ET
from contextlib import ExitStack
from datetime import datetime, timedelta, timezone
from typing import Optional

from fastapi import Request, Response
from fastapi.responses import StreamingResponse
from fastapi.routing import APIRouter

from .native_reads import MANIFEST, bucket_files, olah_blocks, parts, regular, walk

_SIGV4_MAX_SKEW = timedelta(minutes=15)


def _utc_now():
    return datetime.now(timezone.utc)


def _xml_error(code: str, message: str, status: int) -> Response:
    content = f"""<?xml version="1.0" encoding="UTF-8"?>
<Error>
  <Code>{code}</Code>
  <Message>{message}</Message>
</Error>"""
    return Response(content=content, media_type="application/xml", status_code=status)


def verify_sigv4(request: Request, bucket: str, gateway) -> bool:
    auth_header = request.headers.get("Authorization")
    if not auth_header or not auth_header.startswith("AWS4-HMAC-SHA256 "):
        return False

    try:
        fields = {}
        for part in auth_header[len("AWS4-HMAC-SHA256 "):].split(","):
            k, v = part.strip().split("=", 1)
            fields[k.strip()] = v.strip()
        credential_part = fields["Credential"]
        signed_headers_part = fields["SignedHeaders"]
        signature_part = fields["Signature"]

        access_key, date_only, region, service, _ = credential_part.split("/")

        stored_sk = None
        ro_ak = os.environ.get("PANEL_S3_RO_ACCESS_KEY", "").strip()
        ro_sk = os.environ.get("PANEL_S3_RO_SECRET_KEY", "").strip()
        if ro_ak and ro_sk and access_key == ro_ak:
            stored_sk = ro_sk
        elif bucket in gateway.buckets:
            bucket_info = gateway.buckets[bucket]
            revoked = bucket_info["revoked"] if isinstance(bucket_info, dict) else bucket_info.revoked
            stored_ak = bucket_info["access_key"] if isinstance(bucket_info, dict) else bucket_info.access_key
            if not revoked and stored_ak == access_key:
                stored_sk = bucket_info["secret_key"] if isinstance(bucket_info, dict) else bucket_info.secret_key
        if not stored_sk:
            return False

        method = request.method
        canonical_uri = request.url.path
        query_params = sorted(p for p in request.url.query.split("&") if p)
        canonical_query_string = "&".join(query_params)

        signed_list = [h.strip().lower() for h in signed_headers_part.split(";") if h.strip()]
        hdr_map = {k.lower(): v.strip() for k, v in request.headers.items()}
        canonical_headers = "".join(f"{h}:{hdr_map.get(h, '')}\n" for h in signed_list)
        content_sha256 = hdr_map.get("x-amz-content-sha256", "UNSIGNED-PAYLOAD")

        canonical_request = f"{method}\n{canonical_uri}\n{canonical_query_string}\n{canonical_headers}\n{';'.join(signed_list)}\n{content_sha256}"

        dates = request.headers.getlist("x-amz-date")
        if len(dates) != 1 or "x-amz-date" not in signed_list:
            return False
        amz_date = dates[0]
        if not re.fullmatch(r"[0-9]{8}T[0-9]{6}Z", amz_date) or amz_date[:8] != date_only:
            return False
        signed_at = datetime.strptime(amz_date, "%Y%m%dT%H%M%SZ").replace(tzinfo=timezone.utc)
        if abs(_utc_now() - signed_at) > _SIGV4_MAX_SKEW:
            return False

        k_date = hmac.new(("AWS4" + stored_sk).encode("utf-8"), date_only.encode("utf-8"), hashlib.sha256).digest()
        k_region = hmac.new(k_date, region.encode("utf-8"), hashlib.sha256).digest()
        k_service = hmac.new(k_region, service.encode("utf-8"), hashlib.sha256).digest()
        k_signing = hmac.new(k_service, b"aws4_request", hashlib.sha256).digest()

        string_to_sign = f"AWS4-HMAC-SHA256\n{amz_date}\n{date_only}/{region}/{service}/aws4_request\n{hashlib.sha256(canonical_request.encode('utf-8')).hexdigest()}"
        signature = hmac.new(k_signing, string_to_sign.encode("utf-8"), hashlib.sha256).hexdigest()
        return hmac.compare_digest(signature, signature_part)
    except Exception:
        return False


class _ObjectStream(StreamingResponse):
    async def __call__(self, scope, receive, send):
        try:
            await super().__call__(scope, receive, send)
        finally:
            self.resources.close()


def create_s3_router(gateway, buckets_root: str, olah_root=None) -> APIRouter:
    router = APIRouter()

    @router.get("")
    @router.get("/")
    async def list_buckets_s3(request: Request):
        ro_ak = os.environ.get("PANEL_S3_RO_ACCESS_KEY", "").strip()
        ro_sk = os.environ.get("PANEL_S3_RO_SECRET_KEY", "").strip()
        names = gateway.list_buckets() if hasattr(gateway, "list_buckets") else (
            sorted(d for d in os.listdir(buckets_root) if os.path.isdir(os.path.join(buckets_root, d)))
            if os.path.isdir(buckets_root) else []
        )
        allowed = []
        if ro_ak and ro_sk and verify_sigv4(request, "*", gateway):
            allowed = names
        else:
            for b in names:
                if verify_sigv4(request, b, gateway):
                    allowed.append(b)
        if not allowed and not (ro_ak and ro_sk and verify_sigv4(request, "*", gateway)):
            return _xml_error("AccessDenied", "Access Denied", 403)
        root = ET.Element("ListAllMyBucketsResult", xmlns="http://s3.amazonaws.com/doc/2006-03-01/")
        owner = ET.SubElement(root, "Owner")
        ET.SubElement(owner, "ID").text = "cachemire"
        ET.SubElement(owner, "DisplayName").text = "cachemire"
        buckets_el = ET.SubElement(root, "Buckets")
        for b in allowed:
            bel = ET.SubElement(buckets_el, "Bucket")
            ET.SubElement(bel, "Name").text = b
            ET.SubElement(bel, "CreationDate").text = datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ")
        return Response(content=ET.tostring(root, encoding="utf-8", xml_declaration=True), media_type="application/xml")

    @router.get("/{bucket}")
    @router.get("/{bucket}/")
    async def list_objects(bucket: str, request: Request, prefix: Optional[str] = "", delimiter: Optional[str] = ""):
        if not verify_sigv4(request, bucket, gateway):
            return _xml_error("AccessDenied", "Access Denied", 403)
        
        try:
            with ExitStack() as stack:
                _, raw_files = bucket_files(stack, buckets_root, bucket)
        except (OSError, ValueError, RecursionError):
            return _xml_error("NoSuchBucket", "Bucket unavailable", 404)
        objects = [
            obj for obj in raw_files
            if isinstance(obj, dict) and (obj.get("path") or obj.get("key", "")).startswith(prefix or "")
        ]

        root = ET.Element("ListBucketResult")
        ET.SubElement(root, "Name").text = bucket
        ET.SubElement(root, "Prefix").text = prefix or ""
        ET.SubElement(root, "Delimiter").text = delimiter or ""
        ET.SubElement(root, "MaxKeys").text = "1000"
        ET.SubElement(root, "IsTruncated").text = "false"

        for obj in objects[:1000]:
            k = obj.get("path") or obj.get("key", "")
            contents = ET.SubElement(root, "Contents")
            ET.SubElement(contents, "Key").text = k
            ET.SubElement(contents, "LastModified").text = obj.get("last_modified", "")
            ET.SubElement(contents, "ETag").text = f'"{obj.get("sha256", "")[:32]}"'
            ET.SubElement(contents, "Size").text = str(obj.get("size", 0))
            ET.SubElement(contents, "StorageClass").text = "STANDARD"

        xml_str = ET.tostring(root, encoding="utf-8")
        return Response(content=xml_str, media_type="application/xml")

    @router.api_route("/{bucket}/{key:path}", methods=["GET", "HEAD"])
    async def object_response(bucket: str, key: str, request: Request):
        if not verify_sigv4(request, bucket, gateway):
            return _xml_error("AccessDenied", "Access Denied", 403)
        with ExitStack() as stack:
            try:
                names = parts(key)
                directory, files = bucket_files(stack, buckets_root, bucket)
                matches = [e for e in files if (e.get("path") or e.get("key")) == key]
                if len(matches) != 1 or key == MANIFEST:
                    raise ValueError("not an exported object")
                entry = matches[0]
                if "olah_dir" in entry or entry.get("olah_blocks") and "block_size" in entry:
                    blocks = olah_blocks(stack, olah_root, entry, names)
                    size, width = entry.get("size"), entry.get("block_size")
                    if type(size) is not int or size < 0 or type(width) is not int or width <= 0:
                        raise ValueError("invalid Olah dimensions")
                    etag = (entry.get("sha256") or hashlib.md5(key.encode()).hexdigest())[:32]
                else:
                    blocks = None
                    fd, info = regular(stack, walk(stack, directory, names[:-1]), names[-1])
                    size = info.st_size
                    etag = hashlib.md5(str(info.st_mtime).encode()).hexdigest()

                start, end = 0, size - 1
                headers = {"ETag": f'"{etag}"', "Accept-Ranges": "bytes"}
                status = 200
                if request.method == "GET" and "range" in request.headers:
                    m = re.fullmatch(r"bytes=([0-9]*)-([0-9]*)", request.headers["range"])
                    if not m or not any(m.groups()):
                        return _xml_error("InvalidRange", "Invalid range", 416)
                    left, right = m.groups()
                    start = int(left) if left else max(0, size - int(right))
                    end = min(size - 1, int(right)) if left and right else size - 1
                    if start > end:
                        return _xml_error("InvalidRange", "Invalid range", 416)
                    status = 206
                    headers["Content-Range"] = f"bytes {start}-{end}/{size}"
                headers["Content-Length"] = str(end - start + 1)
                segments = []
                if blocks is None:
                    segments.append((fd, start, end - start + 1))
                elif size:
                    for idx in range(start // width, end // width + 1):
                        fd, info = regular(stack, blocks, f"block_{idx:08d}.bin")
                        base = idx * width
                        if info.st_size != min(width, size - base):
                            raise ValueError("invalid block size")
                        offset = max(0, start - base)
                        segments.append((fd, offset, min(width, end - base + 1) - offset))
                if request.method == "HEAD":
                    return Response(headers=headers)

                def chunks():
                    for fd, pos, remaining in segments:
                        while remaining:
                            chunk = os.pread(fd, min(65536, remaining), pos)
                            if not chunk:
                                raise OSError("export changed during read")
                            yield chunk
                            pos += len(chunk)
                            remaining -= len(chunk)

                response = _ObjectStream(chunks(), status_code=status, headers=headers,
                                         media_type="application/octet-stream")
                response.resources = stack.pop_all()
                return response
            except (ValueError, OSError, TypeError, KeyError, RecursionError):
                return _xml_error("NoSuchKey", "Object unavailable", 404)

    # Block all write/delete operations
    @router.put("/{bucket}")
    @router.put("/{bucket}/{key:path}")
    @router.post("/{bucket}")
    @router.post("/{bucket}/{key:path}")
    @router.delete("/{bucket}")
    @router.delete("/{bucket}/{key:path}")
    async def blocked_operation(bucket: str, key: Optional[str] = None, request: Request = None) -> Response:
        return _xml_error("AccessDenied", "Access Denied: Read-only S3 endpoint", 403)
    
    return router
