from pathlib import Path
from types import SimpleNamespace
import asyncio
import socket
import sys

import pytest


PACKAGE_ROOT = Path(__file__).resolve().parents[2]
PARENT = PACKAGE_ROOT.parent
if str(PARENT) not in sys.path:
    sys.path.insert(0, str(PARENT))

from astrbot_plugin_self_learning.webui.manager import WebUIManager
from astrbot_plugin_self_learning.webui.server import Server


def _manager() -> WebUIManager:
    return WebUIManager(
        plugin_config=SimpleNamespace(enable_web_interface=True),
        context=SimpleNamespace(),
        factory_manager=object(),
        perf_tracker="perf",
        group_id_to_unified_origin={},
    )


@pytest.mark.unit
@pytest.mark.asyncio
async def test_webui_manager_continues_when_database_start_returns_false():
    class _DatabaseManager:
        def __init__(self):
            self.engine = None
            self.start_calls = 0

        async def start(self):
            self.start_calls += 1
            return False

    manager = _manager()
    database_manager = _DatabaseManager()

    result = await manager._ensure_database_manager_started(database_manager)

    assert result is database_manager
    assert database_manager.start_calls == 1
    assert manager._database_degraded is True
    assert manager._database_start_error == "数据库管理器启动返回 False"


@pytest.mark.unit
@pytest.mark.asyncio
async def test_webui_manager_continues_when_database_start_raises():
    class _DatabaseManager:
        def __init__(self):
            self.engine = None
            self.start_calls = 0

        async def start(self):
            self.start_calls += 1
            raise ConnectionError("connection was closed in the middle of operation")

    manager = _manager()
    database_manager = _DatabaseManager()

    result = await manager._ensure_database_manager_started(database_manager)

    assert result is database_manager
    assert database_manager.start_calls == 1
    assert manager._database_degraded is True
    assert manager._database_start_error == "connection was closed in the middle of operation"


def _reserve_port() -> tuple[socket.socket, int]:
    listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    listener.bind(("127.0.0.1", 0))
    listener.listen(1)
    return listener, listener.getsockname()[1]


@pytest.mark.unit
@pytest.mark.asyncio
async def test_port_probe_runs_off_loop_and_reports_listener_state(monkeypatch):
    import threading
    import time

    from astrbot_plugin_self_learning.webui import server as server_module

    listener, busy_port = _reserve_port()
    server = Server(host="127.0.0.1", port=busy_port)
    probe_threads = []

    def slow_probe(host, port, timeout):
        probe_threads.append(threading.get_ident())
        time.sleep(0.3)
        return False

    monkeypatch.setattr(server_module, "_probe_tcp", slow_probe)
    ticks = 0

    async def ticker():
        nonlocal ticks
        while True:
            await asyncio.sleep(0.01)
            ticks += 1

    ticker_task = asyncio.create_task(ticker())
    try:
        await server._is_port_available(busy_port)
        ticks_during_probe = ticks
        assert probe_threads and probe_threads[0] != threading.get_ident()
        assert ticks_during_probe > 0, "端口探测期间事件循环被阻塞"
        monkeypatch.undo()
        assert await server._is_port_available(busy_port) is False
    finally:
        ticker_task.cancel()
        listener.close()

    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        probe.bind(("127.0.0.1", 0))
        free_port = probe.getsockname()[1]
    assert await server._is_port_available(free_port) is True
    assert await server._verify_tcp() is False
