"""Manage background work for one panel instance."""
import asyncio
from contextlib import asynccontextmanager


def panel_lifespan(panel, background):
    @asynccontextmanager
    async def lifespan(app):
        tasks = [asyncio.create_task(c) for c in (panel.watcher(), panel.scanner(), panel.jobs.scheduler(),
                                                  panel.jobs.ticker(lambda: panel.others.items), panel.watch_others(),
                                                  panel.watch_egress(), panel.watch_usage(), panel.watch_pins(), panel.watch_security(), panel.watch_details())] if background else []
        yield
        for t in tasks:
            t.cancel()

    return lifespan
