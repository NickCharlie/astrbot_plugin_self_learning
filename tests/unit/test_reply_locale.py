"""Session-language reply rendering and logger attribution.

Both behaviours exist for AstrBot v4.30: replies follow the session locale via
``Context.get_locale()``, and log records are tagged through the framework's
``astrbot.plugin.<name>`` namespace.
"""

import logging

import pytest

from self_learning_EterU.utils.logging_utils import get_astrbot_logger
from self_learning_EterU.utils.reply_locale import ReplyTranslator, render


def test_render_switches_language_and_keeps_numbers():
    zh = render("affection.user_rank", "zh-CN", rank=1, user_id="42", affection_level=9)
    en = render("affection.user_rank", "en-US", rank=1, user_id="42", affection_level=9)
    assert zh != en
    assert "42" in zh and "42" in en
    # 数值格式占位符在两种语言里都要正常格式化
    assert "1.5" in render("rag.cleared_all", "en-US", cleared=2, freed_mb=1.5)


def test_render_degrades_instead_of_raising():
    """未知 key、未知语言、缺参数都不能让命令处理抛异常。"""
    assert render("nope.key") == "nope.key"
    assert render("status.stopped", "ja-JP") == "已停止"
    # 缺 {} 参数时返回原模板，而不是抛 KeyError
    assert "{group_id}" in render("learning.stopped")


@pytest.mark.asyncio
async def test_translator_uses_session_locale():
    class Ctx:
        async def get_locale(self, umo=None):
            assert umo == "aiocqhttp:GroupMessage:1"
            return "en-US"

    event = type("E", (), {"unified_msg_origin": "aiocqhttp:GroupMessage:1"})()
    t = await ReplyTranslator.for_event(Ctx(), event)
    assert t.locale == "en-US"
    assert t("learning.stopped", group_id=1).startswith("Auto learning stopped")


def test_plugin_logger_uses_framework_namespace():
    """日志必须落在 astrbot.plugin.<插件名> 下，否则 WebUI 归属会串到别的插件。"""
    assert get_astrbot_logger().name == "astrbot.plugin.astrbot_plugin_self_learning"
    assert (
        get_astrbot_logger("monitoring.trace").name
        == "astrbot.plugin.astrbot_plugin_self_learning.monitoring.trace"
    )
    # 历史调用点传入的 self_learning.<x> 前缀仍然兼容
    assert (
        get_astrbot_logger("self_learning.config").name
        == "astrbot.plugin.astrbot_plugin_self_learning.config"
    )
    assert isinstance(get_astrbot_logger(), logging.Logger)
