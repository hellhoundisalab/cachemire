"""Security at a glance.

  Python   OSV (api.osv.dev, through the egress): every cached version, as a job (nightly and on
           request); a vulnerability's details are fetched once and kept.
  images   Trivy in cache-trivy (trivy/), on request: it reads the platform's manifest by digest
           straight from the stack's own registry (reg-*:5000, reg-local, the pull-through), so a
           scan neither asks the upstream nor counts as a pull. Its database comes through the egress.

Results are kept in SQLite with when they were found, and put on the tree (sec: counts by severity).
"""
import json
import time
from urllib.parse import urlsplit

import httpx

from ..catalog.model import find
from ..config import REGISTRIES
from ..registry.oci import LOCAL

OSV = "https://api.osv.dev/v1"
SEVERITIES = ("CRITICAL", "HIGH", "MEDIUM", "LOW", "UNKNOWN")
SEP = "\t"


def _client(**kw) -> httpx.AsyncClient:
    return httpx.AsyncClient(**kw)


def _sev(v: dict) -> str:
    s = ((v.get("database_specific") or {}).get("severity") or "").upper()
    if s == "MODERATE":
        s = "MEDIUM"
    return s if s in SEVERITIES else "UNKNOWN"


def _fixed(v: dict, name: str) -> str:
    for a in v.get("affected") or []:
        if (a.get("package") or {}).get("name", "").lower().replace("_", "-") == name:
            for r in a.get("ranges") or []:
                for e in r.get("events") or []:
                    if e.get("fixed"):
                        return e["fixed"]
    return ""


def counts(vulns: list) -> dict:
    out = {}
    for v in vulns:
        out[v["severity"]] = out.get(v["severity"], 0) + 1
    return out


class Security:
    def __init__(self, cfg, store):
        self.cfg, self.store = cfg, store
        with store.lock:
            store.db.executescript("""
                CREATE TABLE IF NOT EXISTS sec_py (key TEXT PRIMARY KEY, vulns TEXT, checked INTEGER);
                CREATE TABLE IF NOT EXISTS sec_vuln (id TEXT PRIMARY KEY, data TEXT, fetched INTEGER);
                CREATE TABLE IF NOT EXISTS sec_img (digest TEXT PRIMARY KEY, ref TEXT, vulns TEXT, error TEXT, scanned INTEGER);
            """)
            store.db.commit()

    # ---------- Python: OSV ----------

    async def osv(self, job, tree) -> None:
        """Every cached Python version against OSV (batches of 500); details once per vulnerability."""
        versions = []
        py = find(tree, ["python"]) if tree else None
        for ix in (py or {}).get("children") or []:
            for proj in ix["children"] or []:
                for v in proj["children"] or []:
                    versions.append((ix["key"], proj["key"], v["key"]))
        job.unit = "items"
        it = job.item(f"{len(versions)} versions", len(versions))
        found = {}
        async with _client(timeout=60, trust_env=True) as c:
            for i in range(0, len(versions), 500):
                chunk = versions[i:i + 500]
                q = [{"package": {"name": p, "ecosystem": "PyPI"}, "version": ver.split("+")[0]} for _, p, ver in chunk]
                r = await c.post(f"{OSV}/querybatch", json={"queries": q})
                if r.status_code == 429:
                    raise ValueError("OSV asks to slow down (429): next time")
                r.raise_for_status()
                for (ix, p, ver), res in zip(chunk, r.json().get("results") or []):
                    found[(ix, p, ver)] = [v["id"] for v in res.get("vulns") or []]
                it.add(len(chunk))
            ids = sorted({x for ids in found.values() for x in ids})
            known = self._known(ids)
            todo = [x for x in ids if x not in known]
            det = job.item(f"{len(todo)} new vulnerabilities", len(todo))
            for vid in todo:
                r = await c.get(f"{OSV}/vulns/{vid}")
                if r.status_code == 200:
                    with self.store.lock:
                        self.store.db.execute("INSERT OR REPLACE INTO sec_vuln (id, data, fetched) VALUES (?, ?, ?)",
                                              (vid, r.text, int(time.time() * 1000)))
                det.add(1)
            with self.store.lock:
                self.store.db.commit()
        known = self._known(ids)
        now = int(time.time() * 1000)
        with self.store.lock:
            for (ix, p, ver), vids in found.items():
                vulns = []
                for vid in vids:
                    v = known.get(vid) or {}
                    vulns.append({"id": vid, "summary": (v.get("summary") or v.get("details") or "")[:200], "severity": _sev(v),
                                  "fixed": _fixed(v, p), "aliases": [a for a in v.get("aliases") or [] if a.startswith("CVE-")][:3]})
                vulns.sort(key=lambda x: SEVERITIES.index(x["severity"]))
                self.store.db.execute("INSERT OR REPLACE INTO sec_py (key, vulns, checked) VALUES (?, ?, ?)",
                                      (SEP.join(("python", ix, p, ver)), json.dumps(vulns), now))
            self.store.db.commit()
        n = sum(1 for v in found.values() if v)
        job.log(f"{len(versions)} versions checked, {n} with known vulnerabilities, {len(ids)} vulnerabilities")
        job.note = f"{n} versions with vulnerabilities"

    def _known(self, ids) -> dict:
        if not ids:
            return {}
        with self.store.lock:
            rows = self.store.db.execute(f"SELECT id, data FROM sec_vuln WHERE id IN ({','.join('?' * len(ids))})", ids).fetchall()
        return {i: json.loads(d) for i, d in rows}

    # ---------- images: Trivy ----------

    def ref_for(self, path: list, digest: str, custom=()) -> str:
        """Where cache-trivy reads a platform: the stack's own registry, by digest."""
        if path[0] == "local":
            return f"{urlsplit(LOCAL).netloc}/{path[1]}@{digest}"
        up, repo = path[1], path[2]
        if up in REGISTRIES:
            return f"{urlsplit(REGISTRIES[up][0]).netloc}/{repo}@{digest}"
        if up in custom:
            return f"{self.cfg.pull_host}/{up}/{repo}@{digest}"
        raise ValueError(f"no registry for {up}")

    async def scan(self, job, tree, path: list, custom=()) -> None:
        if not self.cfg.trivy_url:
            raise ValueError("no Trivy here (PANEL_TRIVY_URL)")
        node = find(tree, path)
        if not node:
            raise ValueError("not in the last scan")
        plats = [node] if node["type"] == "platform" else [p for p in node["children"] or [] if p["type"] == "platform"]
        plats = [p for p in plats if p["state"] == "full" and (p["info"] or {}).get("digest")]
        if not plats:
            raise ValueError("no fully cached platform to scan")
        job.unit = "items"
        tag_path = path[:4] if path[0] == "containers" else path[:3]
        async with _client(timeout=httpx.Timeout(30, read=1800), trust_env=False) as c:
            for p in plats:
                it = job.item(p["name"], 1)
                digest = p["info"]["digest"]
                ref = self.ref_for(tag_path, digest, custom)
                job.log(f"trivy image {ref}")
                r = await c.get(f"{self.cfg.trivy_url}/cgi-bin/scan", params={"ref": ref})
                try:
                    out = r.json()
                except ValueError:
                    out = {"error": r.text[:500]}
                vulns, err = [], out.get("error", "")
                for res in out.get("Results") or []:
                    for v in res.get("Vulnerabilities") or []:
                        vulns.append({"id": v.get("VulnerabilityID"), "pkg": v.get("PkgName"), "installed": v.get("InstalledVersion"),
                                      "fixed": v.get("FixedVersion") or "", "severity": (v.get("Severity") or "UNKNOWN").upper(),
                                      "summary": (v.get("Title") or "")[:200], "target": res.get("Target", "")})
                vulns.sort(key=lambda x: SEVERITIES.index(x["severity"]) if x["severity"] in SEVERITIES else 9)
                with self.store.lock:
                    self.store.db.execute("INSERT OR REPLACE INTO sec_img (digest, ref, vulns, error, scanned) VALUES (?, ?, ?, ?, ?)",
                                          (digest, ref, json.dumps(vulns[:500]), err[:1000], int(time.time() * 1000)))
                    self.store.db.commit()
                if err:
                    job.log(f"{p['name']}: {err.strip().splitlines()[-1] if err.strip() else 'failed'}")
                    raise ValueError(f"Trivy: {err.strip().splitlines()[-1][:300] if err.strip() else 'failed'}")
                c_ = counts(vulns)
                job.log(f"{p['name']}: " + ", ".join(f"{c_[s]} {s.lower()}" for s in SEVERITIES if c_.get(s)) or f"{p['name']}: nothing known")
                it.add(1)

    # ---------- on the tree, and for a card ----------

    def annotate(self, tree: dict) -> None:
        """sec ({severity: count}) on Python versions and image platforms, rolled up to their parents."""
        with self.store.lock:
            py = dict(self.store.db.execute("SELECT key, vulns FROM sec_py").fetchall())
            img = dict(self.store.db.execute("SELECT digest, vulns FROM sec_img WHERE error = ''").fetchall())

        def walk(n, path):
            mine = None
            if n["type"] == "version" and SEP.join(path) in py:
                mine = counts(json.loads(py[SEP.join(path)]))
            elif n["type"] == "platform" and (n["info"] or {}).get("digest") in img:
                mine = counts(json.loads(img[n["info"]["digest"]]))
            total = dict(mine) if mine is not None else None
            for c in n["children"] or []:
                sub = walk(c, path + [c["key"]])
                if sub is not None:
                    total = total or {}
                    for k, v in sub.items():
                        total[k] = total.get(k, 0) + v
            n["sec"] = total
            return total
        walk(tree, [])

    def of(self, node: dict, path: list) -> dict:
        """A card's security section: OSV for a Python version, Trivy for an image's platforms."""
        out = {}
        if path[0] == "python" and node["type"] == "version":
            with self.store.lock:
                row = self.store.db.execute("SELECT vulns, checked FROM sec_py WHERE key = ?", (SEP.join(path),)).fetchone()
            if row:
                out["osv"] = {"vulns": json.loads(row[0]), "checked": row[1]}
        if path[0] in ("containers", "local") and node["type"] in ("tag", "platform"):
            plats = [node] if node["type"] == "platform" else [p for p in node["children"] or [] if p["type"] == "platform"]
            scans = []
            for p in plats:
                d = (p.get("info") or {}).get("digest")
                if not d:
                    continue
                with self.store.lock:
                    row = self.store.db.execute("SELECT vulns, error, scanned FROM sec_img WHERE digest = ?", (d,)).fetchone()
                if row:
                    scans.append({"platform": p["name"], "vulns": json.loads(row[0]), "error": row[1], "scanned": row[2]})
            out["trivy"] = {"scans": scans, "can": bool(self.cfg.trivy_url)}
        with self.store.lock:
            last = self.store.db.execute("SELECT max(checked) FROM sec_py").fetchone()
        out["osvChecked"] = last[0] if last else None
        return out
