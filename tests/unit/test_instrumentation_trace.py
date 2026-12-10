from unittest.mock import Mock

import pytest

from astrbot.api import logger
from astrbot_plugin_self_learning.services.monitoring import instrumentation
from astrbot_plugin_self_learning.services.monitoring.instrumentation import (
    monitored,
    reset_trace_context,
    set_trace_enabled,
)


@pytest.mark.asyncio
async def test_monitored_traces_through_astrbot_logger_without_debug_mode(monkeypatch):
    assert instrumentation.logger is logger
    debug = Mock()
    monkeypatch.setattr(instrumentation, "logger", Mock(debug=debug))
    monkeypatch.setattr(instrumentation, "_debug_mode", False)
    monkeypatch.setattr(instrumentation, "_trace_enabled", False)
    reset_trace_context()

    @monitored
    async def sample_call():
        return "ok"

    assert await sample_call() == "ok"
    debug.assert_not_called()

    set_trace_enabled(True)
    assert await sample_call() == "ok"
    entry, exit = [call.args[0] % call.args[1:] for call in debug.call_args_list]
    assert "> " in entry and "sample_call" in entry
    assert "< " in exit and "sample_call" in exit
