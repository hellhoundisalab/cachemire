from uuid import uuid4

import anyio
import httpx
from fastapi import Query, Request
from fastapi.responses import JSONResponse

from ..operations.actions import Refused

_PATH_QUERY = Query(default=[])
_FILE_QUERY = Query(default=[])


def register(app, panel, cfg):
    # ---------- jobs ----------

    @app.get("/api/jobs")
    def jobs_list():
        return {"active": panel.jobs.active(), "history": panel.jobs.history(), "others": panel.others.items}

    @app.get("/api/jobs/{jid}")
    def job_get(jid: int):
        j = panel.jobs.get(jid)
        return j if j else JSONResponse({"error": "not found"}, status_code=404)

    @app.post("/api/jobs")
    async def job_new(request: Request):
        try:
            body = await request.json()
            j = panel.actions.submit(body if isinstance(body, dict) else {})
        except (Refused, ValueError) as e:
            return JSONResponse({"error": str(e)}, status_code=400)
        return j.view()

    @app.delete("/api/jobs/{jid}")
    def job_cancel(jid: int):
        return {"ok": panel.jobs.cancel(jid)}

    @app.post("/api/jobs/order")
    async def job_order(request: Request):
        body = await request.json()
        panel.jobs.reorder([int(x) for x in body.get("ids", [])])
        return {"ok": True}

    @app.post("/api/jobs/{jid}/{what}")
    def job_do(jid: int, what: str):
        if what == "retry":
            j = panel.jobs.retry(jid)
            return j.view() if j else JSONResponse({"error": "nothing to retry"}, status_code=400)
        if what == "dismiss":
            return {"ok": panel.jobs.dismiss(jid)}
        if what == "top":
            panel.jobs.to_top(jid)
            return {"ok": True}
        return JSONResponse({"error": "unknown"}, status_code=404)

    @app.get("/api/delete-preview")
    def delete_preview(p: list[str] = _PATH_QUERY, file: list[str] = _FILE_QUERY):
        try:
            return panel.actions.preview(p, file or None)
        except (Refused, ValueError) as e:
            return JSONResponse({"error": str(e)}, status_code=400)

    @app.post("/api/hf/files")
    async def hf_files(request: Request):
        """User-requested metadata lookup for the Add dialog."""
        try:
            return await panel.actions.list_hf_files(await request.json())
        except ValueError as e:
            return JSONResponse({"error": str(e)}, status_code=400)
        except httpx.HTTPError:
            return JSONResponse({"error": "Olah could not list this revision. Try again."}, status_code=502)

    @app.post("/api/import")
    async def import_(request: Request, name: str = "", tag: str = ""):
        """The body is the archive itself (no multipart: it can be gigabytes), streamed to /state."""
        if cfg.is_read_only("local"):
            return JSONResponse({"error": "read-only storage"}, status_code=403)
        uploads = cfg.state / "uploads"
        await anyio.Path(uploads).mkdir(parents=True, exist_ok=True)
        path = uploads / f"{uuid4().hex}.tar"
        created = submitted = False
        n = 0
        try:
            f = await anyio.open_file(path, "xb")
            created = True
            try:
                async for chunk in request.stream():
                    n += len(chunk)
                    if n > cfg.max_upload:
                        raise ValueError(f"larger than {cfg.max_upload // 10**9} GB")
                    await f.write(chunk)
            finally:
                with anyio.CancelScope(shield=True):
                    await f.aclose()
            j = panel.actions.submit_import(path, name, tag)
            submitted = True
        except (Refused, ValueError) as e:
            return JSONResponse({"error": str(e)}, status_code=400)
        finally:
            if created and not submitted:
                with anyio.CancelScope(shield=True):
                    await anyio.Path(path).unlink(missing_ok=True)
        return j.view()
