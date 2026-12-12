"""Explicit integration test: run only inside a disposable --network none container."""
import asyncio
import json
import subprocess

import httpx
import pytest

from .test_egress import egress


def test_mihomo_routes(tmp_path):
    asyncio.run(scenario(tmp_path))


async def scenario(tmp_path):
    seen, exits = [], []

    async def origin(reader, writer):
        request = await reader.readuntil(b'\r\n\r\n')
        seen.append(request.split()[1])
        writer.write(b'HTTP/1.1 200 OK\r\nContent-Length: 0\r\nConnection: close\r\n\r\n')
        await writer.drain()
        writer.close()

    upstream = await asyncio.start_server(origin, '127.0.0.1', 0)
    port = upstream.sockets[0].getsockname()[1]

    async def exit_proxy(reader, writer):
        header = await reader.readuntil(b'\r\n\r\n')
        assert header.split()[:2] == [b'CONNECT', f'127.0.0.1:{port}'.encode()]
        rr, ww = await asyncio.open_connection('127.0.0.1', port)
        writer.write(b'HTTP/1.1 200 OK\r\n\r\n')
        await writer.drain()
        req = await reader.readuntil(b'\r\n\r\n')
        exits.append(req.split()[1])
        ww.write(req)
        await ww.drain()
        writer.write(await rr.read())
        await writer.drain()
        ww.close()
        writer.close()

    exit_server = await asyncio.start_server(exit_proxy, '127.0.0.1', 0)
    url = f'http://127.0.0.1:{port}'
    e = egress(tmp_path, 'http://127.0.0.1:9090')
    e.cfg.egress_check_url = url + '/health'
    path = e.dir / 'config.yaml'

    async def start():
        proc = subprocess.Popen(['/tmp/mihomo', '-d', str(e.dir), '-f', str(path)])
        try:
            async with httpx.AsyncClient(trust_env=False) as c:
                for _ in range(100):
                    assert proc.poll() is None
                    try:
                        (await c.get(e.cfg.egress_url + '/version', headers=e._headers())).raise_for_status()
                        return proc
                    except httpx.ConnectError:
                        await asyncio.sleep(.05)
            raise AssertionError('controller did not start')
        except BaseException:
            proc.terminate()
            proc.wait(timeout=5)
            raise

    async def observe(label, via_exit):
        async with httpx.AsyncClient(proxy='http://127.0.0.1:7890', trust_env=False) as c:
            (await c.get(url + '/' + label)).raise_for_status()
        token = ('/' + label).encode()
        assert token in seen and (token in exits) == via_exit

    proc = await start()
    try:
        await observe('initial', False)
        original = path.read_bytes()
        with pytest.raises(ValueError, match='rolled back'):
            await e.install_proxy({'type': 'http', 'name': 'dead', 'server': '127.0.0.1', 'port': 1})
        assert path.read_bytes() == original and len(e.proxies()) == 1
        await observe('first-rollback', False)
        await e.install_proxy({'type': 'http', 'name': 'exit', 'server': '127.0.0.1', 'port': exit_server.sockets[0].getsockname()[1]})
        proxied = [{'kind': 'default', 'match': '', 'target': 'exit'}]
        await e.save_rules(proxied)
        await observe('changed', True)
        # Both edits read and modify the rule list. Neither may erase the other.
        await asyncio.gather(e.set_route('PyPI', 'exit'), e.set_route('GHCR', 'exit'))
        assert {r['match'] for r in e.rules()} == {'PyPI', 'GHCR', ''}
        assert json.loads(path.read_bytes()) == e.render()
        await e.save_rules(proxied)
        stamp, saved = e.status['applied'], path.read_bytes()
        e.cfg.egress_check_url = 'http://127.0.0.1:1/fail'
        with pytest.raises(ValueError, match='rolled back'):
            await e.save_rules([{'kind': 'default', 'target': 'direct'}])
        await observe('rule-rollback', True)
        with pytest.raises(ValueError, match='mihomo refused'):
            await e.install_proxy({'type': 'ss', 'name': 'invalid', 'server': '127.0.0.1', 'port': 2})
        proc.terminate()
        proc.wait(timeout=5)
        with pytest.raises(httpx.ConnectError):
            await e.save_rules([{'kind': 'default', 'target': 'direct'}])
        assert e.status['ok'] is False and path.read_bytes() == saved
        e = egress(tmp_path, e.cfg.egress_url)
        proc = await start()
        await e.poll()
        assert e.rules() == proxied and e.status['ok'] and e.status['applied'] == stamp
        assert json.loads(saved) == e.render()
        await observe('restart', True)
    finally:
        proc.terminate()
        proc.wait(timeout=5)
        upstream.close()
        exit_server.close()
