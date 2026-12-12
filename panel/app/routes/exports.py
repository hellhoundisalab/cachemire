import asyncio
from pathlib import Path

from fastapi import Request
from fastapi.responses import JSONResponse


def register(app, panel, cfg):
    def export_enabled_check():
        if not panel.cfg.export_enabled:
            return JSONResponse({"error": "not found"}, status_code=404)
        return None

    def export_error(exc):
        return JSONResponse({'error': str(exc)}, status_code=400)

    @app.post('/api/exports/plan')
    async def plan_export_api(request: Request):
        if not cfg.export_enabled:
            return export_enabled_check()
        try:
            _, plan = panel.export_builder.prepare(cfg, await request.json())
            return {"commit_sha": plan.commit_sha, "files": plan.files, "total_size": plan.total_size,
                        "free_space": plan.free_disk_space, "missing_files": plan.missing_files}
        except (OSError, ValueError, KeyError, TypeError) as exc:
            return export_error(exc)

    @app.post('/api/exports')
    async def create_export(request: Request):
        if not cfg.export_enabled:
            return export_enabled_check()
        try:
            body = await request.json()
            if not isinstance(body, dict):
                raise TypeError('object required')
            if body.get('async'):
                params = {k: body[k] for k in ('model','kind','revision','selection','bucket') if k in body}
                extra = {}
                if cfg.export_mode == 's3':
                    ident = await asyncio.to_thread(panel.export_builder.reserve, cfg, body)
                    params['export_id'] = extra['export_id'] = ident
                else:
                    panel.export_builder.prepare(cfg, body, creating=True)
                j = panel.jobs.submit('export-s3', params, f"Export S3: {body['model']}", 'hf')
                return JSONResponse(dict(queued=True, job_id=j.id, bucket=body.get('bucket'), **extra), status_code=202)
            manifest, creds = await asyncio.to_thread(panel.export_builder.build, cfg, body, panel.scoped_bucket_gateway)
            result = {"bucket": manifest['bucket'], "manifest": manifest, "endpoint": cfg.s3_endpoint}
            if creds is not None:
                result['credentials'] = creds
            return result
        except (OSError, ValueError, KeyError, TypeError) as exc:
            return export_error(exc)

    @app.get('/api/exports')
    async def list_exports():
        if not cfg.export_enabled:
            return export_enabled_check()
        result = []
        if cfg.export_mode == 's3':
            return panel.export_builder.list_exports()
        for bucket in panel.scoped_bucket_gateway.list_buckets():
            try:
                result.append({"bucket": bucket, "manifest": panel.export_builder.owned(bucket)})
            except (OSError, ValueError):
                continue
        return result

    @app.get('/api/exports/native/scan')
    def native_scan():
        from ..export.maintenance import scan
        if not cfg.export_enabled or cfg.export_mode == 's3':
            return JSONResponse({'error': 'native exports unavailable'}, status_code=404)
        try:
            return scan(panel.export_builder, cfg)
        except (ValueError, OSError) as exc:
            return export_error(exc)

    @app.post('/api/exports/native/repair')
    async def native_repair(request: Request):
        from ..export.maintenance import repair
        if not cfg.export_enabled or cfg.export_mode == 's3':
            return JSONResponse({'error': 'native exports unavailable'}, status_code=404)
        try:
            return await asyncio.to_thread(repair, panel.export_builder, cfg, await request.json(), panel.scoped_bucket_gateway)
        except (ValueError, OSError, TypeError, KeyError) as exc:
            return export_error(exc)

    @app.post('/api/exports/{bucket}/{operation}')
    async def export_keys(bucket: str, operation: str, request: Request):
        if not cfg.export_enabled or cfg.export_mode == 's3' or operation not in ('reissue', 'revoke'):
            return JSONResponse({'error':'not found'}, status_code=404)
        try:
            body = await request.json()
            with panel.export_builder.locked(bucket):
                panel.export_builder.owned(bucket, body['export_id'] or '')
                panel.scoped_bucket_gateway.revoke_credentials(bucket)
                if operation == 'revoke':
                    return {'ok': True}
                creds = panel.scoped_bucket_gateway.issue_credentials(bucket, 'admin')
                return {"bucket": bucket, "endpoint": cfg.s3_endpoint or f'{cfg.public_url}/s3', "credentials": creds}
        except (OSError, ValueError, KeyError, TypeError) as exc:
            return export_error(exc)

    @app.delete('/api/exports/{bucket}')
    async def delete_export(bucket: str, request: Request):
        if not cfg.export_enabled:
            return export_enabled_check()
        try:
            body = await request.json()
            if cfg.panel_read_only:
                raise ValueError('export unavailable')
            await asyncio.to_thread(panel.export_builder.delete_export, bucket, body['confirm'], body['export_id'], panel.scoped_bucket_gateway)
            return {'ok': True}
        except (OSError, ValueError, KeyError, TypeError) as exc:
            return export_error(exc)

    if cfg.export_enabled and cfg.export_mode != 's3':
        from ..export.s3_server import create_s3_router
        buckets_dir = Path(cfg.export_root) / "buckets"
        buckets_dir.mkdir(parents=True, exist_ok=True)
        from ..export.planner import source_root
        try:
            olah_root = source_root(cfg)
        except ValueError:
            olah_root = None
        app.include_router(create_s3_router(panel.scoped_bucket_gateway, str(buckets_dir), olah_root), prefix="/s3")
