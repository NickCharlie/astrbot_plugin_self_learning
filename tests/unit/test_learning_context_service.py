"""learning-context 插件服务的契约测试。

服务暴露给别的插件，返回结构、边界校验和缺省降级都必须稳定：
任何一项变化都会在消费方（而不是本插件）里出问题。
"""

import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

PACKAGE_ROOT = Path(__file__).resolve().parents[2]
PARENT = PACKAGE_ROOT.parent
if str(PARENT) not in sys.path:
    sys.path.insert(0, str(PARENT))

from astrbot_plugin_self_learning.services.learning.context_service import LearningContextServiceImpl


def _plugin(*, database=None, jargon=None, jargon_enabled=True, config=True):
    plugin = SimpleNamespace(
        db_manager=database,
        jargon_query_service=jargon,
    )
    if config:
        plugin.plugin_config = SimpleNamespace(enable_jargon_learning=jargon_enabled)
    return plugin


@pytest.mark.asyncio
async def test_get_context_returns_few_shots_and_matching_jargon():
    database = SimpleNamespace(get_approved_few_shots=AsyncMock(return_value=["示例一", "示例二"]))
    jargon = SimpleNamespace(
        check_and_explain_jargon=AsyncMock(return_value="「yyds」: 永远的神")
    )
    service = LearningContextServiceImpl(_plugin(database=database, jargon=jargon))

    result = await service.get_context("group-1", query="yyds 是什么意思", limit=5)

    assert result == {"few_shots": ["示例一", "示例二"], "jargon": "「yyds」: 永远的神"}
    database.get_approved_few_shots.assert_awaited_once_with("group-1", limit=5)
    jargon.check_and_explain_jargon.assert_awaited_once_with(
        text="yyds 是什么意思", chat_id="group-1"
    )


@pytest.mark.asyncio
async def test_get_context_skips_jargon_lookup_without_query():
    jargon = SimpleNamespace(check_and_explain_jargon=AsyncMock(return_value="不应命中"))
    service = LearningContextServiceImpl(_plugin(jargon=jargon))

    result = await service.get_context("group-1")

    assert result["jargon"] is None
    jargon.check_and_explain_jargon.assert_not_awaited()


@pytest.mark.asyncio
async def test_get_context_degrades_when_storage_and_jargon_service_are_missing():
    """生命周期未就绪或黑话学习关闭时，服务返回空上下文而不是抛异常。"""
    service = LearningContextServiceImpl(_plugin(config=False))

    assert await service.get_context("group-1", query="yyds") == {
        "few_shots": [],
        "jargon": None,
    }


@pytest.mark.asyncio
async def test_get_context_skips_jargon_when_learning_disabled():
    jargon = SimpleNamespace(check_and_explain_jargon=AsyncMock(return_value="不应命中"))
    service = LearningContextServiceImpl(_plugin(jargon=jargon, jargon_enabled=False))

    result = await service.get_context("group-1", query="yyds")

    assert result["jargon"] is None
    jargon.check_and_explain_jargon.assert_not_awaited()


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("group_id", "limit"),
    [("", 3), ("   ", 3), ("group-1", 0), ("group-1", 21), ("group-1", "3"), ("group-1", True)],
)
async def test_get_context_rejects_invalid_arguments(group_id, limit):
    service = LearningContextServiceImpl(_plugin())

    with pytest.raises(ValueError):
        await service.get_context(group_id, query="yyds", limit=limit)
