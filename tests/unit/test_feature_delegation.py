import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest

PACKAGE_ROOT = Path(__file__).resolve().parents[2]
PARENT = PACKAGE_ROOT.parent
if str(PARENT) not in sys.path:
    sys.path.insert(0, str(PARENT))

from astrbot_plugin_self_learning.config import PluginConfig
from astrbot_plugin_self_learning.core.feature_delegation import FeatureDelegation
from astrbot_plugin_self_learning.core.factory import ServiceFactory
from astrbot_plugin_self_learning.services.hooks import llm_hook_handler as llm_hook_module
from astrbot_plugin_self_learning.services.hooks.llm_hook_handler import LLMHookHandler
from astrbot_plugin_self_learning.webui.services.metrics_service import MetricsService


def _star(name, *, root_dir_name=None, active=True, loaded=True, initialized=True):
    return SimpleNamespace(
        name=name,
        display_name=None,
        root_dir_name=root_dir_name,
        module_path=f"data.plugins.{root_dir_name or name}.main",
        activated=active,
        star_cls=object() if loaded else None,
        initialized=initialized,
    )


def _context(*stars):
    return SimpleNamespace(
        get_all_stars=lambda: list(stars),
        get_registered_star=lambda name: next(
            (star for star in stars if str(star.name).lower() == str(name).lower()),
            None,
        ),
    )


def test_feature_delegation_detects_loaded_companion_plugins():
    config = PluginConfig()
    delegation = FeatureDelegation(
        config,
        _context(
            _star("LivingMemory", root_dir_name="astrbot_plugin_livingmemory"),
            _star("astrbot_plugin_group_chat_plus"),
        ),
    )

    assert delegation.should_delegate_memory() is True
    assert delegation.should_delegate_reply() is True
    assert delegation.status()["memory_plugin"] == "LivingMemory"
    assert delegation.status()["reply_plugin"] == "astrbot_plugin_group_chat_plus"


def test_feature_delegation_matches_group_chat_plus_display_name():
    star = _star("renamed_plugin_dir", root_dir_name="renamed_plugin_dir")
    star.display_name = "chat_plus"
    delegation = FeatureDelegation(PluginConfig(), _context(star))

    assert delegation.group_chat_plus_plugin() is star


def test_feature_delegation_uses_registered_star_without_full_scan():
    config = PluginConfig()
    livingmemory = _star("LivingMemory", root_dir_name="astrbot_plugin_livingmemory")
    context = SimpleNamespace(
        get_registered_star=lambda name: livingmemory if name == "LivingMemory" else None
    )

    delegation = FeatureDelegation(config, context)

    assert delegation.should_delegate_memory() is True


def test_feature_delegation_keeps_local_fallback_when_companion_missing_or_disabled():
    config = PluginConfig(delegate_memory_to_livingmemory=False)
    delegation = FeatureDelegation(
        config,
        _context(_star("LivingMemory", root_dir_name="astrbot_plugin_livingmemory")),
    )

    assert delegation.should_delegate_memory() is False

    config = PluginConfig()
    livingmemory = _star("LivingMemory", initialized=False)
    initializer = SimpleNamespace(is_initialized=False)
    livingmemory.star_cls = SimpleNamespace(initializer=initializer)
    delegation = FeatureDelegation(config, _context(livingmemory))
    assert delegation.should_delegate_memory() is False
    livingmemory.initialized = True
    assert delegation.memory_plugin() is livingmemory
    assert delegation.should_delegate_memory() is False
    initializer.is_initialized = True
    assert delegation.should_delegate_memory() is True
    livingmemory.activated = False
    assert delegation.should_delegate_memory() is False


@pytest.mark.asyncio
async def test_llm_hook_handle_returns_without_context_fetches_when_disabled():
    diversity = SimpleNamespace(
        build_diversity_prompt_injection=AsyncMock(return_value="diversity")
    )
    perf_tracker = Mock()
    handler = LLMHookHandler(
        plugin_config=SimpleNamespace(enable_llm_hooks=False),
        diversity_manager=diversity,
        social_context_injector=SimpleNamespace(
            format_complete_context=AsyncMock(return_value="social")
        ),
        v2_integration=SimpleNamespace(
            get_enhanced_context=AsyncMock(return_value={"knowledge_context": "k"})
        ),
        jargon_query_service=SimpleNamespace(
            check_and_explain_jargon=AsyncMock(return_value="jargon")
        ),
        temporary_persona_updater=SimpleNamespace(session_updates={"group-a": ["u"]}),
        perf_tracker=perf_tracker,
        group_id_to_unified_origin={},
        db_manager=SimpleNamespace(
            get_approved_few_shots=AsyncMock(return_value=["few-shot"])
        ),
    )
    req = SimpleNamespace(prompt="你好", system_prompt="", extra_user_content_parts=[])

    await handler.handle(SimpleNamespace(), req)

    diversity.build_diversity_prompt_injection.assert_not_awaited()
    perf_tracker.record.assert_not_called()
    assert req.extra_user_content_parts == []


def test_llm_hook_injects_temp_extra_user_content_without_touching_system_prompt(monkeypatch):
    class FakeTextPart:
        def __init__(self, text):
            self.text = text
            self.temp = False

        def mark_as_temp(self):
            self.temp = True

    monkeypatch.setattr(llm_hook_module, "TextPart", FakeTextPart)
    handler = LLMHookHandler(
        plugin_config=SimpleNamespace(
            llm_hook_injection_target="extra_user_content_parts"
        ),
        diversity_manager=SimpleNamespace(
            get_current_style=lambda: "style",
            get_current_pattern=lambda: "pattern",
        ),
        social_context_injector=None,
        v2_integration=None,
        jargon_query_service=None,
        temporary_persona_updater=None,
        perf_tracker=SimpleNamespace(record=lambda payload: None),
        group_id_to_unified_origin={},
        db_manager=None,
    )
    req = SimpleNamespace(
        prompt="用户消息",
        system_prompt="stable system prompt",
        extra_user_content_parts=[],
    )

    handler._inject(req, ["dynamic context"], 0)

    assert req.system_prompt == "stable system prompt"
    assert len(req.extra_user_content_parts) == 1
    assert req.extra_user_content_parts[0].text == "<context>\ndynamic context\n</context>"
    assert req.extra_user_content_parts[0].temp is True


def test_llm_hook_extra_parts_keep_prompt_prefix_stable(monkeypatch):
    class FakeTextPart:
        def __init__(self, text):
            self.text = text
            self.temp = False

        def mark_as_temp(self):
            self.temp = True

    monkeypatch.setattr(llm_hook_module, "TextPart", FakeTextPart)
    handler = LLMHookHandler(
        plugin_config=SimpleNamespace(
            llm_hook_injection_target="extra_user_content_parts"
        ),
        diversity_manager=SimpleNamespace(
            get_current_style=lambda: "style",
            get_current_pattern=lambda: "pattern",
        ),
        social_context_injector=None,
        v2_integration=None,
        jargon_query_service=None,
        temporary_persona_updater=None,
        perf_tracker=SimpleNamespace(record=lambda payload: None),
        group_id_to_unified_origin={},
        db_manager=None,
    )
    req = SimpleNamespace(
        prompt="stable user prompt",
        system_prompt="stable system prompt",
        extra_user_content_parts=[],
    )

    handler._inject(req, ["first dynamic", "second dynamic"], 0)

    assert req.prompt == "stable user prompt"
    assert req.system_prompt == "stable system prompt"
    assert [part.text for part in req.extra_user_content_parts] == [
        "<context>\nfirst dynamic\n\nsecond dynamic\n</context>"
    ]


def test_llm_hook_v2_memory_changes_only_dynamic_late_section(monkeypatch):
    class FakeTextPart:
        def __init__(self, text):
            self.text = text
            self.temp = False

        def mark_as_temp(self):
            self.temp = True

    monkeypatch.setattr(llm_hook_module, "TextPart", FakeTextPart)
    handler = LLMHookHandler(
        plugin_config=SimpleNamespace(
            llm_hook_injection_target="extra_user_content_parts"
        ),
        diversity_manager=SimpleNamespace(
            get_current_style=lambda: "style",
            get_current_pattern=lambda: "pattern",
        ),
        social_context_injector=None,
        v2_integration=None,
        jargon_query_service=None,
        temporary_persona_updater=None,
        perf_tracker=SimpleNamespace(record=lambda payload: None),
        group_id_to_unified_origin={},
        db_manager=None,
    )

    no_memory_parts = []
    LLMHookHandler._collect_v2({"knowledge_context": "knowledge"}, 1.0, no_memory_parts)
    stable_memory_parts = []
    LLMHookHandler._collect_v2(
        {
            "knowledge_context": "knowledge",
            "related_memories": ["memory-a", "memory-b"],
        },
        1.0,
        stable_memory_parts,
    )
    changed_memory_parts = []
    LLMHookHandler._collect_v2(
        {
            "knowledge_context": "knowledge",
            "related_memories": ["memory-a", "memory-c"],
        },
        1.0,
        changed_memory_parts,
    )

    assert "[Related Memories]" not in no_memory_parts[0]
    assert stable_memory_parts[0] != changed_memory_parts[0]

    req = SimpleNamespace(
        prompt="stable user prompt",
        system_prompt="stable system prompt",
        extra_user_content_parts=[],
    )

    handler._inject(req, stable_memory_parts, 0)

    assert req.prompt == "stable user prompt"
    assert req.system_prompt == "stable system prompt"
    assert "memory-a\nmemory-b" in req.extra_user_content_parts[0].text


def test_llm_hook_v2_memory_dicts_are_deterministically_ordered():
    parts = []
    LLMHookHandler._collect_v2(
        {
            "related_memories": [
                {"id": "m3", "memory": "lower score", "score": 0.2, "created_at": 3},
                {"id": "m2", "memory": "newer tied", "score": 0.9, "created_at": 9},
                {"id": "m1", "memory": "older tied", "score": 0.9, "created_at": 1},
                {"id": "m2-dup", "memory": "newer tied", "score": 1.0, "created_at": 10},
                {"id": "m4", "memory": "", "score": 0.95},
            ]
        },
        1.0,
        parts,
    )

    assert parts == [
        "[Related Memories]\nnewer tied\nolder tied\nlower score"
    ]


def test_llm_hook_v2_memory_sorting_handles_zero_score_and_iso_time():
    parts = []
    LLMHookHandler._collect_v2(
        {
            "related_memories": [
                {
                    "id": "m2",
                    "memory": "older zero score",
                    "score": 0,
                    "created_at": "2026-06-19T00:00:00Z",
                },
                {
                    "id": "m1",
                    "memory": "newer zero score",
                    "score": 0,
                    "created_at": "2026-06-20T00:00:00Z",
                },
                {
                    "id": "m3",
                    "memory": "lower implicit score",
                    "created_at": "2026-06-21T00:00:00Z",
                },
            ]
        },
        1.0,
        parts,
    )

    assert parts == [
        "[Related Memories]\nnewer zero score\nolder zero score\nlower implicit score"
    ]


def test_llm_hook_legacy_prompt_fallback_when_extra_parts_unavailable(monkeypatch):
    monkeypatch.setattr(llm_hook_module, "TextPart", None)
    warnings = []
    monkeypatch.setattr(
        llm_hook_module.logger,
        "warning",
        lambda message, *args, **kwargs: warnings.append(message),
    )
    handler = LLMHookHandler(
        plugin_config=SimpleNamespace(llm_hook_injection_target="prompt"),
        diversity_manager=SimpleNamespace(
            get_current_style=lambda: "style",
            get_current_pattern=lambda: "pattern",
        ),
        social_context_injector=None,
        v2_integration=None,
        jargon_query_service=None,
        temporary_persona_updater=None,
        perf_tracker=SimpleNamespace(record=lambda payload: None),
        group_id_to_unified_origin={},
        db_manager=None,
    )
    req = SimpleNamespace(prompt="user prompt", system_prompt="stable system prompt")

    handler._inject(req, ["legacy context"], 0)

    assert req.system_prompt == "stable system prompt"
    assert req.prompt == "user prompt\n\nlegacy context"
    assert any("extra_user_content_parts" in message for message in warnings)
    assert any("缓存命中率" in message for message in warnings)


@pytest.mark.asyncio
async def test_llm_hook_omits_local_v2_memories_when_livingmemory_delegated():
    v2 = SimpleNamespace(
        get_enhanced_context=AsyncMock(
            return_value={
                "knowledge_context": "knowledge stays local",
                "related_memories": ["local memory should not be injected"],
                "few_shot_examples": ["style example"],
            }
        )
    )
    delegation = SimpleNamespace(should_delegate_memory=lambda: True)
    handler = LLMHookHandler(
        plugin_config=SimpleNamespace(rerank_top_k=5),
        diversity_manager=object(),
        social_context_injector=None,
        v2_integration=v2,
        jargon_query_service=None,
        temporary_persona_updater=None,
        perf_tracker=SimpleNamespace(record=lambda payload: None),
        group_id_to_unified_origin={},
        db_manager=None,
        feature_delegation=delegation,
    )

    result = await handler._fetch_v2("query", "group-a")

    assert result == {
        "knowledge_context": "knowledge stays local",
        "few_shot_examples": ["style example"],
    }


@pytest.mark.asyncio
async def test_llm_hook_keeps_local_v2_memories_when_delegation_not_disabling_local():
    v2 = SimpleNamespace(
        get_enhanced_context=AsyncMock(
            return_value={
                "related_memories": ["local memory remains local"],
            }
        )
    )
    delegation = SimpleNamespace(should_delegate_memory=lambda: False)
    handler = LLMHookHandler(
        plugin_config=SimpleNamespace(rerank_top_k=5),
        diversity_manager=object(),
        social_context_injector=None,
        v2_integration=v2,
        jargon_query_service=None,
        temporary_persona_updater=None,
        perf_tracker=SimpleNamespace(record=lambda payload: None),
        group_id_to_unified_origin={},
        db_manager=None,
        feature_delegation=delegation,
    )

    result = await handler._fetch_v2("query", "group-a")

    assert result == {"related_memories": ["local memory remains local"]}


@pytest.mark.asyncio
async def test_llm_hook_skips_social_context_when_disabled():
    injector = SimpleNamespace(format_complete_context=AsyncMock(return_value="social"))
    handler = LLMHookHandler(
        plugin_config=SimpleNamespace(enable_social_context_injection=False),
        diversity_manager=object(),
        social_context_injector=injector,
        v2_integration=None,
        jargon_query_service=None,
        temporary_persona_updater=None,
        perf_tracker=SimpleNamespace(record=lambda payload: None),
        group_id_to_unified_origin={},
        db_manager=None,
    )

    result = await handler._fetch_social("group-a", "user-a")

    assert result is None
    injector.format_complete_context.assert_not_awaited()


@pytest.mark.asyncio
async def test_metrics_service_falls_back_to_legacy_calculate_metrics():
    legacy = SimpleNamespace(
        calculate_metrics=AsyncMock(return_value={"overall_score": 12, "dimensions": {}, "trends": []})
    )
    service = MetricsService(SimpleNamespace(
        intelligence_metrics_service=legacy,
        database_manager=None,
    ))

    metrics = await service.get_intelligence_metrics("group-a")

    assert metrics["overall_score"] == 12
    legacy.calculate_metrics.assert_awaited_once_with("group-a")


@pytest.mark.asyncio
async def test_service_factory_initialize_all_services_can_skip_local_responder():
    factory = ServiceFactory.__new__(ServiceFactory)
    factory.config = SimpleNamespace(debug_mode=False)
    factory._logger = SimpleNamespace(
        info=lambda *args, **kwargs: None,
        warning=lambda *args, **kwargs: None,
        error=lambda *args, **kwargs: None,
    )
    factory._registry = SimpleNamespace(start_all_services=AsyncMock(return_value=True))
    calls = []

    for name in (
        "create_database_manager",
        "create_temporary_persona_updater",
        "create_message_collector",
        "create_style_analyzer",
        "create_quality_monitor",
        "create_ml_analyzer",
        "create_response_diversity_manager",
        "create_intelligent_responder",
        "create_persona_manager",
        "create_multidimensional_analyzer",
        "create_progressive_learning",
    ):
        setattr(factory, name, lambda name=name: calls.append(name))

    success = await factory.initialize_all_services(skip_intelligent_responder=True)

    assert success is True
    assert "create_intelligent_responder" not in calls


def test_feature_delegation_detects_livinghello_but_keeps_local_reply_by_default():
    config = PluginConfig()
    delegation = FeatureDelegation(
        config,
        _context(_star("LivingHello", root_dir_name="astrbot_plugin_LivingHello")),
    )

    assert delegation.reply_plugin() is not None
    assert delegation.reply_plugin_kind() == "livinghello"
    assert delegation.status()["reply_plugin"] == "LivingHello"
    # 默认不接管，避免升级后静默改变现有行为
    assert delegation.should_delegate_reply() is False


def test_feature_delegation_delegates_reply_to_livinghello_when_enabled():
    config = PluginConfig(delegate_reply_to_livinghello=True)
    delegation = FeatureDelegation(
        config,
        _context(_star("LivingHello", root_dir_name="astrbot_plugin_LivingHello")),
    )

    assert delegation.should_delegate_reply() is True
    assert delegation.status()["reply_plugin_kind"] == "livinghello"


def test_feature_delegation_livinghello_takes_over_when_group_chat_plus_switch_disabled():
    config = PluginConfig(
        delegate_reply_to_group_chat_plus=False,
        delegate_reply_to_livinghello=True,
    )
    delegation = FeatureDelegation(
        config,
        _context(
            _star("LivingHello", root_dir_name="astrbot_plugin_LivingHello"),
            _star("astrbot_plugin_group_chat_plus"),
        ),
    )

    assert delegation.should_delegate_reply() is True
    assert delegation.reply_plugin_kind() == "livinghello"
    status = delegation.status()
    assert status["reply_delegated"] is True
    assert status["reply_plugin"] == "LivingHello"


def test_feature_delegation_reports_detected_target_when_both_switches_disabled():
    config = PluginConfig(
        delegate_reply_to_group_chat_plus=False,
        delegate_reply_to_livinghello=False,
    )
    delegation = FeatureDelegation(
        config,
        _context(
            _star("LivingHello", root_dir_name="astrbot_plugin_LivingHello"),
            _star("astrbot_plugin_group_chat_plus"),
        ),
    )

    assert delegation.should_delegate_reply() is False
    # 检测结果仍用于功能融合页展示，但不应被当成已委托
    assert delegation.reply_plugin_kind() == "group_chat_plus"
    assert delegation.status()["reply_delegated"] is False


def test_feature_delegation_prefers_group_chat_plus_over_livinghello():
    config = PluginConfig(delegate_reply_to_livinghello=True)
    delegation = FeatureDelegation(
        config,
        _context(
            _star("LivingHello", root_dir_name="astrbot_plugin_LivingHello"),
            _star("astrbot_plugin_group_chat_plus"),
        ),
    )

    assert delegation.reply_plugin_kind() == "group_chat_plus"
    assert delegation.status()["reply_plugin"] == "astrbot_plugin_group_chat_plus"


def test_feature_delegation_ignores_inactive_livinghello():
    config = PluginConfig(delegate_reply_to_livinghello=True)
    delegation = FeatureDelegation(
        config,
        _context(_star("LivingHello", root_dir_name="astrbot_plugin_LivingHello", active=False)),
    )

    assert delegation.reply_plugin() is None
    assert delegation.should_delegate_reply() is False
