"""python -m app: check the settings, then serve the panel and its pull-through, one process."""
import asyncio
import logging

import uvicorn

from .config import Config
from .main import create_app

cfg = Config()
cfg.check()
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
logging.getLogger("httpx").setLevel(logging.WARNING)   # one line per health check otherwise
app = create_app(cfg)


async def main() -> None:
    panel = uvicorn.Server(uvicorn.Config(app, host=cfg.host, port=cfg.port, access_log=False, proxy_headers=True, forwarded_allow_ips="*"))
    pull = uvicorn.Server(uvicorn.Config(app.state.panel.pull.app(), host=cfg.host, port=cfg.pull_port, access_log=False))
    pull.install_signal_handlers = lambda: None          # the panel's server owns Ctrl+C / SIGTERM
    task = asyncio.create_task(pull.serve())
    await panel.serve()
    pull.should_exit = True
    await task


asyncio.run(main())
