"""One scan of all caches: local state only (disk, plus devpi's local index JSON fetched beforehand)."""
import time
from pathlib import Path

from ..catalog.model import ACC, node
from .devpi import scan_devpi
from .olah import olah_limit, scan_olah
from .registry import scan_registries

HOSTS = {
    "containers": "localhost:5000",
    "python": "localhost:3141",
    "hf": "localhost:8090",
    "local": "localhost:5000/local",
}
DESCS = {
    "containers": "One pull-through registry per upstream",
    "python": "devpi mirrors of PyPI and the PyTorch wheel indexes",
    "hf": "Olah, a Hugging Face mirror with an LRU disk cache",
    "local": "Images stored in the local registry",
}


def _accent(n: dict, acc: str) -> None:
    n["acc"] = acc
    for c in n["children"] or []:
        _accent(c, acc)


def _count(n: dict, types) -> int:
    return (1 if n["type"] in types else 0) + sum(_count(c, types) for c in n["children"] or [])


def _last(n: dict, best=None):
    """The newest thing fetched under a node (tag, version or file of a repo)."""
    t = n.get("fetched")
    if t and n["type"] in ("tag", "version", "hfrepo") and (best is None or t > best[1]):
        best = (n, t)
    for c in n["children"] or []:
        best = _last(c, best)
    return best


def scan_all(cfg, store, registries: dict, devpi_json) -> tuple:
    """(tree, errors, seconds)."""
    t0 = time.time()
    errors = []
    containers, local = scan_registries(cfg.data, store, errors, registries)
    python = scan_devpi(cfg.data, store, errors, devpi_json)
    hf = scan_olah(cfg.data, store, errors)
    caches = [containers, python, hf, local]
    limit = olah_limit(cfg.olah_config)
    for c in caches:
        _accent(c, ACC[c["key"]])
        items = {"containers": ("repo", "repositories"), "local": ("repo", "repositories"),
                 "python": ("project", "projects"), "hf": ("hfrepo", "repos")}[c["key"]]
        last = _last(c)
        c["info"] = {
            "host": {"local": cfg.public_local_registry_host, "containers": cfg.public_registry_host}.get(c["key"], HOSTS[c["key"]]), "desc": DESCS[c["key"]], "own": c["key"] == "local",
            "items": _count(c, {items[0]}), "itemsWord": items[1],
            "last": {"name": _last_name(last[0]), "t": last[1]} if last else None,
        }
        if c["key"] == "python":
            c["info"]["files"] = _count(c, {"file"})
        if c["key"] == "hf" and limit:
            c["info"]["limit"] = limit
        c["desc"] = DESCS[c["key"]]
    root = node("", "caches", "root", "storage", children=caches, size=sum(c["size"] or 0 for c in caches))
    return root, errors, time.time() - t0


def _last_name(n: dict) -> str:
    return n.get("lastName") or n["name"]
