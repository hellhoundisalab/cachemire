"""What the page can ask for, as jobs: add (prefetch, or index only), download, copy into local/,
import, delete, rescan.

A request names a tree node (path) or gives the fields of a new entity; this module checks it,
picks the job kind, a title and the node whose row shows the progress ring.

  add        a prefetch job; with only: "index" just what the card needs (manifests and configs, the
             simple page, the repo info and its small files), so the entity shows in the tree
  download   the download of an entity already in the tree, with what it was added with (the last
             add for that entity: platforms, include patterns, Python and platform)
"""
import asyncio
import json
import re
from contextlib import contextmanager, nullcontext
from pathlib import Path

from ..catalog import model
from ..config import REGISTRIES
from ..operations import delete, prefetch
from ..operations.importer import check_target, run_import
from ..operations.prefetch import run_container, run_copy, run_hf, run_python
from ..registry import oci


class Refused(ValueError):
    """A request the panel will not turn into a job (shown to the user as is)."""


def hf_target(body):
    repo = (body.get("repo") or "").strip().strip("/")
    repo = re.sub(r"^https?://(huggingface\.co)/", "", repo)
    kind = body.get("type") or "models"
    if not re.fullmatch(r"[\w.-]+(/[\w.-]+)?", repo) or any(x in (".", "..") for x in repo.split("/")) or kind not in ("models", "datasets"):
        raise Refused("org/repo, e.g. Systran/faster-whisper-large-v3")
    revision = (body.get("revision") or "main").strip()
    if not revision or any(x in ("", ".", "..") for x in revision.split("/")):
        raise Refused("pick a revision")
    return repo, kind, revision


def selected_files(body):
    files = body.get("files")
    if not isinstance(files, list) or not files or any(
        not isinstance(f, str) or "\\" in f or "\x00" in f or any(x in ("", ".", "..") for x in f.split("/")) for f in files
    ):
        raise Refused("select one or more files of the revision")
    return list(dict.fromkeys(files))


def entity(path: list):
    """The path of the entity a node belongs to (where its add job sits): a tag, a project, a repo."""
    n = {"containers": 4, "python": 3, "hf": 3}.get(path[0] if path else "")
    return list(path[:n]) if n and len(path) >= n else None


class Actions:
    def __init__(self, panel):
        self.p = panel
        self.cfg = panel.cfg
        self.olah_delete_lock = asyncio.Lock()

    def runners(self) -> dict:
        cfg = self.cfg
        return {
            "prefetch-container": run_container,
            "prefetch-python": lambda j: run_python(j, cfg.devpi_url),
            "prefetch-hf": lambda j: run_hf(j, cfg.olah_url, self.hf_cached, self.p.accounts.token("hf")),
            "copy": run_copy,
            "import": run_import,
            "delete": self.run_delete,
            "purge-upstream": self.run_purge,
            "osv": lambda j: self.p.security.osv(j, self.p.tree),
            "details": lambda j: self.p.details.run(j, self.p.tree, j.params["paths"]),
            "scan-image": lambda j: self.p.security.scan(j, self.p.tree, j.params["path"], tuple(self.p.upstreams.names("registry"))),
            "rescan": self.run_rescan,
            "export-s3": self.run_export_s3,
        }

    async def list_hf_files(self, body):
        repo, kind, rev = hf_target(body)
        token = self.p.accounts.token("hf")
        async with prefetch.client(headers={"Authorization": f"Bearer {token}"} if token else None) as c:
            listing = await prefetch.hf_listing(c, self.cfg.olah_url, kind, repo, rev)
            missing = [f["name"] for f in listing["files"] if f["size"] is None]
            sizes = await prefetch.hf_sizes(c, self.cfg.olah_url, kind, repo, listing["revision"], missing)
            for f in listing["files"]:
                if f["size"] is None:
                    f["size"] = sizes.get(f["name"])
            return listing

    # ---------- the tree ----------

    def node(self, path: list):
        n = model.find(self.p.tree, path) if self.p.tree else None
        if n is None:
            raise Refused("not in the last scan (rescan?)")
        return n

    def hf_cached(self, repo_id: str, sha: str) -> set:
        """Files of a revision the last scan saw complete (skipped by a prefetch)."""
        org, _, name = repo_id.rpartition("/")
        repo = model.find(self.p.tree, ["hf", org or name, name]) if self.p.tree else None
        if not repo:
            return set()
        for rev in repo["children"] or []:
            if rev["info"].get("rev") == sha:
                return {f["name"] for f in rev["children"] or [] if f["state"] == "full"}
        return set()

    # ---------- requests -> jobs ----------

    def wanted(self, path: list):
        """The params of the last add of the entity at path (index only or not), or None."""
        ent = entity(path)
        if not ent:
            return None
        with self.p.store.lock:
            rows = self.p.store.db.execute("SELECT params FROM jobs WHERE path = ? AND kind LIKE 'prefetch-%' ORDER BY id DESC LIMIT 50",
                                           (json.dumps(ent),)).fetchall()
        # downloads from the card (one file, one platform, everything) do not change what was asked for
        return next((p for p in map(json.loads, (r[0] for r in rows)) if p.get("via") != "download"), None)

    def download_body(self, path: list, everything: bool = False) -> dict:
        """The add request that downloads (the rest of) the entity at path."""
        n = self.node(path)
        cache, t = path[0], n["type"]
        want = dict(self.wanted(path) or {})
        if cache == "containers" and t in ("tag", "platform"):
            host, name, tag = path[1], path[2], path[3]
            if t == "platform":
                plats = ["/".join(n["name"].split("/")[:3])]
            else:
                started = ["/".join(k["name"].split("/")[:3]) for k in n["children"] or [] if k["state"] == "part"]
                plats = list(dict.fromkeys((want.get("platforms") or ["linux/amd64"]) + started))
            return {"kind": "prefetch-container", "ref": f"{host}/{name}:{tag}", "platforms": plats}
        if cache == "python" and t in ("project", "version"):
            proj = self.node(path[:3])
            req = f'{proj["name"]}=={n["key"]}' if t == "version" else want.get("requirements") or proj["name"]
            return {"kind": "prefetch-python", "requirements": req, "index": path[1],
                    "python": want.get("python") or "3.12", "platform": want.get("platform") or "linux"}
        if cache == "hf" and t in ("hfrepo", "rev", "hffile"):
            repo = self.node(path[:3])
            body = {"kind": "prefetch-hf", "repo": repo["repoId"], "type": repo["info"].get("kind", "models"),
                    "revision": want.get("revision") or "main", "include": want.get("include") or [], "exclude": want.get("exclude") or []}
            if everything:
                body["include"], body["exclude"] = [], []
            elif want.get("files"):
                body["files"] = want["files"]
            if t == "rev":
                body["revision"] = n["info"]["rev"]
            elif t == "hffile":
                body.update(revision=self.node(path[:4])["info"]["rev"], files=[n["name"]], include=[], exclude=[])
            return body
        raise Refused("download a tag or platform, a project or version, a Hugging Face repo, revision or file")

    def submit(self, body: dict):
        kind = body.get("kind")
        jobs = self.p.jobs
        if kind == "download":
            target = self.download_body(body.get("path") or [], bool(body.get("all")))
            if "files" in body:
                if target["kind"] != "prefetch-hf" or self.node(body["path"])["type"] != "rev":
                    raise Refused("select files on a Hugging Face revision")
                target.update(files=selected_files(body), include=[], exclude=[])
            return self.submit({**target, "via": "download"})
        only = body.get("only") == "index"
        verb = "Index " if only else ""
        mark = {"only": "index"} if only else {"via": "download"} if body.get("via") == "download" else {}
        if kind == "rescan":
            return jobs.submit("rescan", {}, "Rescan all caches", "")
        if kind == "details":
            path = body.get("path") or []
            if len(path) < 3 or path[0] not in ("containers", "python", "hf"):
                raise Refused("details are about a repository, a project or a model")
            self.node(path[:3])
            return jobs.submit("details", {"paths": [path[:3]]}, f"Details from online · {path[2]}", path[0], path[:3])
        if kind == "osv":
            return jobs.submit("osv", {}, "Check Python packages (OSV)", "python", ["python"])
        if kind == "scan-image":
            path = body.get("path") or []
            n = self.node(path)
            if path[0] not in ("containers", "local") or n["type"] not in ("tag", "platform"):
                raise Refused("scan a tag or a platform of an image")
            tag = path[:4] if path[0] == "containers" else path[:3]
            return jobs.submit("scan-image", {"path": path}, f"Scan {tag[-2]}:{tag[-1]}" + (f" · {n['name']}" if n["type"] == "platform" else ""),
                               path[0], tag)
        if kind == "prefetch-container":
            ref = (body.get("ref") or "").strip()
            if not ref:
                raise Refused("an image reference, e.g. nginx:1.29 or ghcr.io/owner/image:tag")
            try:
                host, name, tag = oci.parse_ref(ref)
            except ValueError as e:
                raise Refused(str(e))
            if host == "local":
                raise Refused("local/ is a local registry, not a cache: nothing to prefetch")
            plats = [p for p in body.get("platforms") or ["linux/amd64"] if re.fullmatch(r"[a-z0-9]+/[a-z0-9]+(/[a-z0-9]+)?", p)]
            if not plats:
                raise Refused("pick at least one platform")
            sep = "@" if tag.startswith("sha256:") else ":"
            title = f"{verb}{host}/{name}{sep}{tag if sep == ':' else tag[:19] + '…'} · {' + '.join(p.split('/', 1)[1] for p in plats)}"
            path = ["containers", host, name, tag]          # what the job fetches, not where it was started
            return jobs.submit(kind, {"ref": f"{host}/{name}{sep}{tag}", "platforms": plats, **mark}, title, "containers", path)
        if kind == "prefetch-python":
            reqs = "\n".join(l.strip() for l in (body.get("requirements") or "").splitlines() if l.strip() and not l.strip().startswith("#"))
            if not reqs:
                raise Refused("one or more requirement lines, e.g. torch==2.9.1")
            index = body.get("index") or "pypi"
            if not re.fullmatch(r"[a-z0-9.-]+", index):
                raise Refused("unknown index")
            py = body.get("python") or "3.12"
            plat = body.get("platform") or "linux"
            if not re.fullmatch(r"3\.\d{1,2}", py) or plat not in ("linux", "windows", "mac"):
                raise Refused("Python 3.x on linux, windows or mac")
            first = re.match(r"[A-Za-z0-9][A-Za-z0-9._-]*", reqs).group(0)
            title = f"{verb}{reqs.splitlines()[0]}{' +' + str(len(reqs.splitlines()) - 1) if len(reqs.splitlines()) > 1 else ''} · {index} · cp{py.replace('.', '')} {plat}"
            path = ["python", index, model.normalize(first)]
            return jobs.submit(kind, {"requirements": reqs, "index": index, "python": py, "platform": plat, **mark}, title, "python", path)
        if kind == "prefetch-hf":
            repo, typ, rev = hf_target(body)
            include = [x.strip() for x in body.get("include") or [] if x.strip()]
            exclude = [x.strip() for x in body.get("exclude") or [] if x.strip()]
            org, _, name = repo.rpartition("/")
            title = f"{verb}{repo}{'@' + rev[:7] if rev != 'main' else ''}{' · ' + ' '.join(include) if include else ''}"
            if "files" in body:
                mark["files"] = selected_files(body)
                title += f" · {len(mark['files'])} selected"
            path = ["hf", org or name, name]
            return jobs.submit(kind, {"repo": repo, "type": typ, "revision": rev, "include": include, "exclude": exclude, **mark}, title, "hf", path)
        if kind == "copy":
            ref = (body.get("ref") or "").strip()
            name, tag = check_target(body.get("name") or "", body.get("tag") or "")
            try:
                oci.parse_ref(ref)
            except ValueError as e:
                raise Refused(str(e))
            plats = body.get("platforms") or ["linux/amd64"]
            return jobs.submit("copy", {"ref": ref, "name": name, "tag": tag, "platforms": plats}, f"Copy {ref} → {name}:{tag}", "local", ["local", name])
        if kind == "delete":
            path = body.get("path") or []
            if "files" in body:
                plan = self.hf_delete_plan(path, selected_files(body))
            else:
                plan = self.delete_plan(path)
            if plan['op']['what'] == 'olah':
                refs = self.native_preview(plan['op'])
                if body.get('native_exports', []) != refs:
                    raise Refused('native exports changed; preview again')
                plan['op']['native_exports'] = refs
            if (body.get("confirm") or "") != plan["confirm"]:
                raise Refused(f'type "{plan["confirm"]}" to confirm')
            title = f'Delete {plan["confirm"]}'
            if "files" in body:
                title += f" · {len(plan['op']['files'])} selected"
            return jobs.submit("delete", {"path": path, **plan["op"]}, title, plan["cache"], path if "files" in body else path[:-1])
        raise Refused(f"unknown job kind {kind!r}")

    def submit_import(self, upload: Path, name: str, tag: str):
        name, tag = check_target(name, tag)
        return self.p.jobs.submit("import", {"upload": str(upload), "name": name, "tag": tag}, f"Import {name}:{tag}", "local", ["local", name])

    # ---------- deletes ----------

    def hf_delete_plan(self, path, files):
        if len(path) != 4 or path[0] != "hf" or self.node(path)["type"] != "rev":
            raise Refused("select files on a Hugging Face revision")
        rev = self.node(path)
        repo = self.node(path[:3])
        cached = {f["name"] for f in rev["children"] if f["state"] != "none"}
        for name in files:
            if name not in cached:
                raise Refused(f"{name} is not cached")
            self.check_unpinned([*path, name])
        op = {"what": "olah", "kind": repo["info"].get("kind", "models"), "repo": repo["repoId"],
              "rev": rev["info"]["rev"], "files": files}
        return {"op": op, "cache": "hf", "confirm": f"{repo['name']}@{rev['name']}"}

    def check_unpinned(self, path):
        pin = self.p.marks.blocking(path)
        if pin:
            raise Refused(f"pinned: {' / '.join(pin[1:])}. Unpin it first")

    def delete_plan(self, path: list) -> dict:
        """What deleting a node means: the operation, what to type to confirm, a warning."""
        if len(path) < 2:
            raise Refused("pick a repository, tag, project, version, file or Hugging Face repo")
        n = self.node(path)
        self.check_unpinned(path)
        cache, t = path[0], n["type"]
        word = n.get("repoId") or n["name"]
        if cache in ("containers", "local"):
            up = path[1] if cache == "containers" else "local"
            rest = path[2:] if cache == "containers" else path[1:]
            if t == "repo":
                op = {"what": "registry", "up": up, "repo": rest[0]}
            elif t == "tag":
                op = {"what": "registry", "up": up, "repo": rest[0], "tag": rest[1]}
                word = f"{rest[0]}:{rest[1]}"
            else:
                raise Refused("delete a repository or a tag (platforms share their tag)")
        elif cache == "python":
            index = path[1]
            if t == "project":
                op = {"what": "devpi", "index": index, "project": n["key"]}
            elif t == "version":
                op = {"what": "devpi", "index": index, "project": path[2], "version": n["key"]}
                word = f"{path[2]} {n['key']}"
            elif t == "file" and n.get("rel"):
                op = {"what": "devpi", "index": index, "project": path[2], "rel": n["rel"]}
            else:
                raise Refused("delete a project, a version or a file")
        elif cache == "hf":
            repo = model.find(self.p.tree, path[:3])
            if not repo or repo["type"] != "hfrepo":
                raise Refused("delete a repo, a revision or a file")
            op = {"what": "olah", "kind": repo["info"].get("kind", "models"), "repo": repo["repoId"]}
            if t == "rev":
                op["rev"] = n["info"]["rev"]
                word = f'{repo["repoId"]}@{n["name"]}'
            elif t == "hffile":
                op["rev"] = model.find(self.p.tree, path[:4])["info"]["rev"]
                op["file"] = n["name"]
            elif t != "hfrepo":
                raise Refused("delete a repo, a revision or a file")
        else:
            raise Refused("this cache has nothing to delete here")
        return {"op": op, "confirm": word, "cache": cache, "permanent": cache == "local"}

    def native_builder(self):
        if self.cfg.export_enabled and self.cfg.export_mode != 's3':
            return self.p.export_builder
        # A previous native installation may still have live references.
        if (Path(self.cfg.export_root) / 'owners').exists():
            raise Refused('inspect existing native exports in native mode before deleting sources')
        return None

    def native_refs(self, builder, op):
        from ..export.maintenance import dependencies
        from ..export.planner import source_root
        if self.cfg.is_read_only('olah'):
            raise Refused('read-only Olah storage')
        if not op.get('rev') and '/' not in op['repo']:
            # Olah stores unnamespaced repos alongside namespace directories.
            from ..operations.delete import _hf_dirs
            api, files = _hf_dirs(self.cfg.data, op['kind'], op['repo'])
            if ((files.exists() and any(p.name != 'resolve' for p in files.iterdir())) or
                    (api.exists() and any(p.name not in ('revision', 'paths-info') for p in api.iterdir()))):
                raise Refused('ambiguous unnamespaced Olah repository; delete individual revisions instead')
        if builder and source_root(self.cfg) != self.cfg.data / 'olah/repos/files':
            raise Refused('export and delete roots differ')
        return dependencies(builder, self.cfg, op) if builder else []

    def native_preview(self, op):
        builder = self.native_builder()
        with builder.locked('preview') if builder else nullcontext():
            return self.native_refs(builder, op)

    def validate_olah_job(self, op):
        plan = self.hf_delete_plan(op['path'], op['files']) if 'files' in op else self.delete_plan(op['path'])
        if any(op.get(k) != plan['op'].get(k) for k in ('what', 'kind', 'repo', 'rev', 'file', 'files')):
            raise Refused('source changed; preview again')
        if self.native_preview(op) != op.get('native_exports', []):
            raise Refused('native exports changed; preview again')

    @contextmanager
    def source_delete_guard(self, op):
        builder = self.native_builder()
        with builder.locked('delete') if builder else nullcontext():
            for path in ([op['path'] + [name] for name in op['files']] if 'files' in op else [op['path']]):
                self.check_unpinned(path)
            refs = self.native_refs(builder, op)
            if refs != op.get('native_exports', []):
                raise Refused('native exports changed; preview again')
            for bucket, ident in refs:
                builder.remove_owned(bucket, ident, self.p.scoped_bucket_gateway)
            yield

    def preview(self, path: list, files=None) -> dict:
        plan = self.hf_delete_plan(path, selected_files({'files': files})) if files is not None else self.delete_plan(path)
        op = plan["op"]
        n = self.node(path)
        if op["what"] == "registry":
            sizes = delete.preview_registry(self.cfg.data, op["up"], op["repo"], op.get("tag"))
        else:
            sizes = {"freed": n["size"] or 0, "shared": 0}
        why = {"containers": "Downloaded again next time someone pulls it. The registry stops for a few seconds for the garbage collection.",
               "local": "Permanent: deleted local images are not restored from an upstream.",
               "python": "Downloaded again on the next install.",
               "hf": "Downloaded again on next use. Olah stops for the moment of the delete."}[plan["cache"]]
        if op["what"] == "registry" and op["up"] in self.p.upstreams.names("registry"):
            why = "Downloaded again next time someone pulls it (custom upstream: no restart)."
        extra = {}
        if op['what'] == 'olah':
            refs = self.native_preview(op)
            extra['native_exports'] = refs
            if refs:
                why += ' Revokes and removes native exports: ' + ', '.join(b for b, _ in refs)
        return {**sizes, **extra, "confirm": plan["confirm"], "permanent": plan.get("permanent", False), "note": why}

    async def run_delete(self, job) -> None:
        op, cfg = job.params, self.cfg
        job.unit = "items"
        custom = op["what"] == "registry" and op["up"] in self.p.upstreams.names("registry")
        if op["what"] in ("registry", "olah") and not custom and self.p.docker is None and not cfg.no_health:
            # editing a store under a running service could corrupt it
            raise ValueError("PANEL_DOCKER_URL is not set: the panel cannot stop the service for the delete")
        if op["what"] == "registry":
            freed = await delete.delete_registry(job, cfg.data, self.p.docker, op["up"], op["repo"], op.get("tag"),
                                                 quiet=self.p.pull.lock(op["up"]) if custom else None)
            job.note = f"freed {freed}"
        elif op["what"] == "devpi":
            it = job.item("devpi delete", 1)
            await delete.delete_devpi(job, cfg.devpi_url, cfg.devpi_password, op["index"], op["project"], op.get("version"), op.get("rel"))
            it.add(1)
        elif op["what"] == "olah":
            it = job.item("remove from Olah", 1)
            for name in op.get("files", []):
                self.check_unpinned([*op["path"], name])
            async with self.olah_delete_lock:
                self.validate_olah_job(op)
                await delete.delete_hf(job, cfg.data, self.p.docker, op["kind"], op["repo"], op.get("rev"),
                                       op.get("file"), op.get("files"), lambda: self.source_delete_guard(op))
            it.add(1)

    async def run_purge(self, job) -> None:
        """What a removed custom registry cached: its whole storage folder."""
        import shutil
        name = job.params["name"]
        if name in self.p.upstreams.names("registry") or not re.fullmatch(r"[a-z0-9-]+(\.[a-z0-9-]+)+", name) or name in REGISTRIES:
            raise ValueError(f"{name} is still an upstream, or not one of ours")
        job.unit = "items"
        it = job.item(f"registry/{name}", 1)
        async with self.p.pull.lock(name):
            await asyncio.to_thread(shutil.rmtree, self.cfg.data / "registry" / name, True)
        it.add(1)

    async def run_rescan(self, job) -> None:
        job.unit = "items"
        it = job.item("all caches", 1)
        await self.p.scan()
        it.add(1)

    async def run_export_s3(self, job) -> None:
        import asyncio
        if not self.p.cfg.export_enabled:
            raise ValueError('export disabled')
        options = {'ident': job.params['export_id']} if self.p.cfg.export_mode == 's3' else {}
        await asyncio.to_thread(self.p.export_builder.build, self.p.cfg, job.params,
                                self.p.scoped_bucket_gateway,
                                lambda path, size: job.item(path, size).add(size), **options)
