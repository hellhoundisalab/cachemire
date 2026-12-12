"""Hugging Face: what Olah (0.5.x, cache format v10) keeps under olah/repos/, read from disk.

  api/{models,datasets}/<org>/<repo>/revision/<rev>/meta_get.json(.body)   the Hub's repo info (file list,
                                                                          tags, cardData), as fetched
  api/.../paths-info/<commit>/<file>/paths-info_post.json.body           sizes of single files
  files/{models,datasets}/<org>/<repo>/resolve/<commit>/<file>/meta.bin  header: block size, file size, etag
  files/.../<file>/blocks/block_%08d.bin                                  the content, 64 MiB blocks

A file is cached when every block is there; Olah counts a block as present when its file is not
empty. Everything Olah-specific is in this module, so a new Olah only touches it.
"""
import gzip
import json
import os
import re
import struct
from pathlib import Path

from ..catalog.model import ALL, finish, is_nc, is_pickle, node

HEADER = "<4sHHIQQBIH8s"          # magic version flags header_size block_size file_size compression chunk_size etag_len reserved
HEADER_SIZE = struct.calcsize(HEADER)
WEIGHTS = re.compile(r"\.(safetensors|bin|pt|pth|ckpt|gguf|onnx|onnx\.data|msgpack|h5)$")
DTYPE_BYTES = {"F64": 8, "F32": 4, "F16": 2, "BF16": 2, "I64": 8, "I32": 4, "I16": 2, "I8": 1, "U8": 1, "BOOL": 1, "F8_E4M3": 1, "F8_E5M2": 1}


def read_header(meta: Path):
    """(block_size, file_size, compression) from meta.bin, or None."""
    try:
        raw = meta.read_bytes()[:HEADER_SIZE]
        magic, version, _, _, block, size, comp, _, _, _ = struct.unpack(HEADER, raw)
    except (OSError, struct.error):
        return None
    if magic != b"OLAH":
        return None
    return block, size, comp


def read_answer(path: Path):
    """A cached Hub API answer: the body sidecar (gzip or plain JSON)."""
    body = Path(str(path) + ".body")
    try:
        raw = body.read_bytes()
    except OSError:
        return None
    if raw[:2] == b"\x1f\x8b":
        try:
            raw = gzip.decompress(raw)
        except OSError:
            return None
    try:
        return json.loads(raw)
    except ValueError:
        return None


def cached_file(entry: Path):
    """One file's cache entry: (file size, bytes here, complete, compression, first-cached ms)."""
    h = read_header(entry / "meta.bin")
    if not h:
        return None
    block, size, comp = h
    have, nblocks, first = 0, 0, None
    blocks = entry / "blocks"
    try:
        for name in os.listdir(blocks):
            if not (name.startswith("block_") and name.endswith(".bin")):
                continue
            s = os.stat(blocks / name)
            if s.st_size > 0:
                nblocks += 1
                have += s.st_size
                first = s.st_mtime if first is None else min(first, s.st_mtime)
    except OSError:
        pass
    need = (size + block - 1) // block if block else 0
    complete = size > 0 and nblocks >= need
    if complete and comp == 0:
        have = size
    return size, min(have, size) if comp == 0 else have, complete, comp, int(first * 1000) if first else None


def read_content(entry: Path, limit: int):
    """The first `limit` bytes of an uncompressed cached file (None if not there)."""
    h = read_header(entry / "meta.bin")
    if not h or h[2] != 0:
        return None
    block, size, _ = h
    out, i = b"", 0
    while len(out) < min(limit, size):
        try:
            out += (entry / "blocks" / f"block_{i:08d}.bin").read_bytes()[: limit - len(out)]
        except OSError:
            return None
        i += 1
    return out


def safetensors_params(entry: Path):
    """{dtype: parameter count} from a safetensors header (the first bytes of block 0)."""
    head = read_content(entry, 8)
    if not head or len(head) < 8:
        return None
    n = struct.unpack("<Q", head)[0]
    if n > 50_000_000:
        return None
    raw = read_content(entry, 8 + n)
    if not raw or len(raw) < 8 + n:
        return None
    try:
        tensors = json.loads(raw[8:])
    except ValueError:
        return None
    out = {}
    for name, t in tensors.items():
        if name == "__metadata__":
            continue
        count = 1
        for d in t.get("shape", []):
            count *= d
        out[t.get("dtype", "?")] = out.get(t.get("dtype", "?"), 0) + count
    return out


def _fmt_params(n: int) -> str:
    for div, unit in ((1e9, "B"), (1e6, "M"), (1e3, "K")):
        if n >= div:
            v = n / div
            return f"{v:.2f} {unit}" if v < 10 else f"{v:.0f} {unit}" if v >= 100 else f"{v:.1f} {unit}"
    return str(n)


def _front_matter(text: str):
    """README.md: the card text without its YAML header."""
    if text.startswith("---"):
        end = text.find("\n---", 3)
        if end > 0:
            return text[end + 4:].lstrip()
    return text


def _repo_dirs(base: Path):
    """(org, repo, path) under api/<type> or files/<type>; repos without an org (gpt2) too."""
    out = []
    if not base.is_dir():
        return out
    markers = {"revision", "paths-info", "tree", "resolve"}
    for a in sorted(os.listdir(base)):
        pa = base / a
        if not pa.is_dir():
            continue
        if markers & set(os.listdir(pa)):
            out.append((None, a, pa))
            continue
        for b in sorted(os.listdir(pa)):
            if (pa / b).is_dir():
                out.append((a, b, pa / b))
    return out


def scan_repo(kind: str, org, name: str, api: Path, files: Path, store) -> dict:
    repo_id = f"{org}/{name}" if org else name
    revs = {}
    main_sha = None
    if api and (api / "revision").is_dir():
        for rev in os.listdir(api / "revision"):
            info = read_answer(api / "revision" / rev / "meta_get.json")
            if not info:
                continue
            sha = info.get("sha") or rev
            revs.setdefault(sha, info)
            if rev == "main":
                main_sha = sha
    commits = set(revs)
    if files and (files / "resolve").is_dir():
        commits |= {c for c in os.listdir(files / "resolve") if (files / "resolve" / c).is_dir()}
    info = revs.get(main_sha) or (next(iter(revs.values())) if revs else {})

    rev_nodes, everything = [], []
    for sha in sorted(commits, key=lambda c: (c != main_sha, c)):
        listed = [s["rfilename"] for s in (revs.get(sha) or {}).get("siblings") or [] if s.get("rfilename")]
        entries = {}
        base = files / "resolve" / sha if files else None
        if base and base.is_dir():
            for dirpath, dirnames, fnames in os.walk(base):
                if "meta.bin" in fnames:
                    entries[Path(dirpath).relative_to(base).as_posix()] = Path(dirpath)
                    dirnames[:] = []
        fnodes = []
        for f in sorted(set(listed) | set(entries), key=lambda x: (x.count("/"), x)):
            entry = entries.get(f)
            c = store.memo("hf:" + str(entry), _sig(entry), lambda e=entry: cached_file(e)) if entry else None
            full = c[0] if c else _paths_info_size(api, sha, f)
            have = c[1] if c else 0
            state = "full" if c and c[2] else "part" if have else "none"
            fnodes.append(node(f, f, "hffile", "draft", info={"revision": sha, "kind": kind}, size=have, full=full, state=state, pickle=is_pickle(f),
                               runs=ALL.copy() if state == "full" else [], fetched=c[4] if c else None))
            if c:
                everything.append((f, entry, c))
        rn = node(sha[:12], sha[:7], "rev", "commit", children=fnodes, main=sha == main_sha, info={"rev": sha})
        rn["count"] = len(fnodes)
        rn["cached"] = sum(1 for x in fnodes if x["state"] == "full")
        rn["total"] = sum(x["full"] or 0 for x in fnodes)
        rn["size"] = sum(x["size"] for x in fnodes)
        rn["runs"] = ALL.copy()
        rn["state"] = "full" if rn["count"] and rn["cached"] == rn["count"] else "none" if not rn["size"] else "part"
        rev_nodes.append(finish(rn))

    n = node(name, name, "hfrepo", "neurology", repoId=repo_id, children=rev_nodes, runs=ALL.copy())
    if rev_nodes:
        main = rev_nodes[0]
        n["cached"], n["count"], n["total"] = main["cached"], main["count"], main["total"]
    n["info"] = repo_info(info, everything, store)
    n["info"]["kind"] = kind
    n["desc"] = n["info"].get("task") or ""
    if any(is_pickle(f) and c[2] for f, _, c in everything):
        n["flags"].append("pickle")
    if is_nc(n["info"].get("license")):
        n["flags"].append("nc")
    return finish(n)


def _sig(entry: Path) -> str:
    """Changes when blocks arrive or the header is rewritten."""
    try:
        parts = [str(os.stat(entry / "meta.bin").st_mtime_ns)]
        blocks = entry / "blocks"
        parts.append(str(os.stat(blocks).st_mtime_ns))
        parts.append(str(len(os.listdir(blocks))))
        return ":".join(parts)
    except OSError:
        return "?"


def _paths_info_size(api, sha: str, f: str):
    if not api:
        return None
    ans = read_answer(api / "paths-info" / sha / f / "paths-info_post.json")
    if isinstance(ans, list):
        for item in ans:
            if item.get("path") == f:
                return (item.get("lfs") or {}).get("size") or item.get("size")
    return None


def repo_info(info: dict, cached: list, store) -> dict:
    """The detail fields, from the Hub's cached answer and from cached files (README, config, headers)."""
    tags = info.get("tags") or []
    card = info.get("cardData") or {}
    out = {
        "author": info.get("author") or "",
        "task": info.get("pipeline_tag") or card.get("pipeline_tag") or "",
        "library": info.get("library_name") or card.get("library_name") or "",
        "license": card.get("license") or next((t[8:] for t in tags if t.startswith("license:")), ""),
        "gated": bool(info.get("gated")),
        "created": (info.get("createdAt") or "")[:10],
        "modified": (info.get("lastModified") or "")[:10],
        "arxiv": [t[6:] for t in tags if t.startswith("arxiv:")],
    }
    lang = card.get("language")
    if lang:
        lang = lang if isinstance(lang, list) else [lang]
        out["languages"] = f"{len(lang)} languages: {', '.join(lang[:10])}{', …' if len(lang) > 10 else ''}" if len(lang) > 3 else ", ".join(lang)
    base = card.get("base_model")
    if not base:
        base = next((t.split(":", 2)[-1] for t in tags if t.startswith("base_model:") and t.count(":") >= 2), None)
    if base:
        out["base"] = base if isinstance(base, str) else ", ".join(base)
    out = {k: v for k, v in out.items() if v not in ("", [], None, False)}

    by_name = {f: (e, c) for f, e, c in cached}
    readme = by_name.get("README.md")
    if readme and readme[1][2]:
        raw = read_content(readme[0], 128 * 1024)
        if raw:
            out["card"] = _front_matter(raw.decode("utf-8", "replace"))[:100_000]
    cfg = by_name.get("config.json")
    if cfg and cfg[1][2]:
        try:
            c = json.loads(read_content(cfg[0], 256 * 1024) or b"{}")
            arch = [str(c[k]) for k in ("model_type",) if c.get(k)]
            for k, label in (("num_hidden_layers", "layers"), ("hidden_size", "hidden"), ("max_position_embeddings", "context")):
                if c.get(k):
                    arch.append(f"{label} {c[k]}")
            if arch:
                out["arch"] = " · ".join(arch)
        except ValueError:
            pass
    # parameters from the safetensors headers of the cached weight files
    params, shards, all_shards = {}, 0, 0
    for f, e, c in cached:
        if f.endswith(".safetensors"):
            all_shards += 1
            p = store.memo("st:" + str(e), _sig(e), lambda e=e: safetensors_params(e))
            if p:
                shards += 1
                for k, v in p.items():
                    params[k] = params.get(k, 0) + v
    weights = sum(c[0] for f, _, c in cached if WEIGHTS.search(f) and c[2])
    if params:
        total = sum(params.values())
        nbytes = sum(v * DTYPE_BYTES.get(k, 2) for k, v in params.items())
        out["params"] = {"total": _fmt_params(total), "dtype": " · ".join(sorted(params, key=lambda k: -params[k])).lower(),
                         "weights": nbytes, "from": f"{shards} safetensors file{'s' if shards > 1 else ''}"}
    elif weights:
        out["params"] = {"total": "", "dtype": "", "weights": weights, "from": "file sizes"}
    return out


def olah_limit(config: Path):
    """cache-size-limit from olah/configs.toml, in bytes."""
    try:
        m = re.search(r'cache-size-limit\s*=\s*"(\d+)\s*([KMGT]?B)"', config.read_text(encoding="utf-8"))
    except OSError:
        return None
    if not m:
        return None
    return int(m.group(1)) * {"B": 1, "KB": 1e3, "MB": 1e6, "GB": 1e9, "TB": 1e12}[m.group(2)]


def scan_olah(data: Path, store, errors: list) -> dict:
    root = data / "olah" / "repos"
    orgs = {}
    for kind in ("models", "datasets"):
        api_dirs = {(o, r): p for o, r, p in _repo_dirs(root / "api" / kind)}
        file_dirs = {(o, r): p for o, r, p in _repo_dirs(root / "files" / kind)}
        for org, name in sorted(set(api_dirs) | set(file_dirs), key=lambda x: (x[0] or "", x[1])):
            try:
                n = scan_repo(kind, org, name, api_dirs.get((org, name)), file_dirs.get((org, name)), store)
            except Exception as e:                        # one odd repo must not stop the scan
                errors.append({"kind": "scan", "key": f"hf/{org}/{name}", "title": "Unreadable Hugging Face repo", "message": f"{org}/{name}: {e}"})
                continue
            if not n["children"]:
                continue
            o = org or name
            orgs.setdefault(o, node(o, o, "org", "apartment", children=[]))["children"].append(n)
    store.commit()
    for o in orgs.values():
        o["children"].sort(key=lambda n: -(n["size"] or 0))
        finish(o)
    total = 0
    for dirpath, _, files in os.walk(root):
        for f in files:
            try:
                total += os.stat(os.path.join(dirpath, f)).st_size
            except OSError:
                pass
    kids = sorted(orgs.values(), key=lambda o: -(o["size"] or 0))
    return finish(node("hf", "Hugging Face", "cache", "neurology", children=kids, size=total))
