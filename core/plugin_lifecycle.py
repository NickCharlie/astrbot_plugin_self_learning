"""插件全生命周期编排 — 服务初始化 → 异步启动 → 有序关停"""
import asyncio
from typing import Any, Dict, Optional, TYPE_CHECKING

try:
    from ..utils.logging_utils import get_astrbot_logger
except ImportError:  # 以顶层包（utils.*）导入时退回绝对路径
    from utils.logging_utils import get_astrbot_logger

logger = get_astrbot_logger()

from .factory import FactoryManager
from .feature_delegation import FeatureDelegation
from ..exceptions import SelfLearningError
from ..statics.messages import StatusMessages, LogMessages

if TYPE_CHECKING:
    pass # 避免循环导入


def _astrbot_global_config(plugin: Any, context: Any) -> Any:
    """Return AstrBot's *global* config, not the plugin-scoped one.

    ``plugin.config`` is the per-plugin ``AstrBotConfig`` built from
    ``_conf_schema.json`` (see ``star_manager``); it never contains
    ``provider_settings``. Code that needs AstrBot's own settings (web
    search keys, provider pool, ...) must read ``context.get_config()``
    instead — issue #324.
    """
    getter = getattr(context, "get_config", None)
    if callable(getter):
        try:
            config = getter()
            if config is not None:
                return config
        except Exception as exc:
            logger.warning(f"读取 AstrBot 全局配置失败，回退到插件配置: {exc}")
    # 旧版框架没有 context.get_config()：保留原行为，让调用方自行降级
    return getattr(plugin, "config", None)


def _session_config_resolver(context: Any, umo_map: Dict[str, str]) -> Optional[Any]:
    """Build a ``chat_id → config`` resolver for AstrBot multi-profile routing.

    AstrBot keeps per-session settings in ``abconf_*.json`` profiles, so a
    deployment that only enables web search in a sub-profile has an empty
    default ``provider_settings``. Resolving by UMO lets the jargon web
    definition reuse those keys instead of silently skipping (issue #324).

    Returns ``None`` when the framework cannot resolve per-session config,
    which keeps the client on the default profile.
    """
    getter = getattr(context, "get_config", None)
    if not callable(getter):
        return None

    def resolve(chat_id: str) -> Any:
        umo = umo_map.get(chat_id) if umo_map else None
        # 只有拿到 UMO 才可能命中子配置；否则由调用方回落到默认配置。
        if not umo:
            return None
        try:
            return getter(umo)
        except Exception as exc:
            logger.debug(f"按会话读取 AstrBot 配置失败 (umo={umo}): {exc}")
            return None

    return resolve


class PluginLifecycle:
    """插件全生命周期编排：初始化 → 启动 → 关停

    将 main.py 中的 _initialize_services / _setup_internal_components /
    on_load / terminate 逻辑统一到一处。
    """

    def __init__(self, plugin: Any):
        """
        Args:
            plugin: SelfLearningPlugin 实例（回引，用于设置属性）
        """
        self._plugin = plugin
        self._webui_manager = None # Phase 2 WebUIManager 延迟创建

    # Phase 1: 同步初始化（__init__ 阶段调用）

    def bootstrap(
        self,
        plugin_config: Any,
        context: Any,
        group_id_to_unified_origin: Dict[str, str],
    ) -> None:
        """同步初始化：创建全部服务并注入到 plugin 实例上"""
        p = self._plugin # 简写

        try:
            # ------ 学习样本自定义忽略正则（issue #315）------
            from ..utils.learning_ignore_patterns import (
                configure_learning_ignore_patterns,
            )

            pattern_count = configure_learning_ignore_patterns(
                getattr(plugin_config, "learning_ignore_patterns", None)
            )
            if pattern_count:
                logger.info(f"已启用 {pattern_count} 条自定义学习忽略正则")

            # ------ FactoryManager 初始化 ------
            p.factory_manager = FactoryManager()
            p.factory_manager.initialize_factories(plugin_config, context)
            p.service_factory = p.factory_manager.get_service_factory()
            p.feature_delegation = FeatureDelegation(plugin_config, context)
            p.feature_delegation.log_status()

            # ------ ServiceFactory 创建核心服务 ------
            p.db_manager = p.service_factory.create_database_manager()
            p.message_collector = p.service_factory.create_message_collector()
            p.multidimensional_analyzer = p.service_factory.create_multidimensional_analyzer()
            p.style_analyzer = p.service_factory.create_style_analyzer()
            p.quality_monitor = p.service_factory.create_quality_monitor()
            p.progressive_learning = p.service_factory.create_progressive_learning()
            p.ml_analyzer = p.service_factory.create_ml_analyzer()
            p.persona_manager = p.service_factory.create_persona_manager()
            p.diversity_manager = p.service_factory.create_response_diversity_manager()

            # ------ ComponentFactory 创建高级服务 ------
            component_factory = p.factory_manager.get_component_factory()
            p.advanced_learning = component_factory.create_advanced_learning_service()
            p.enhanced_interaction = component_factory.create_enhanced_interaction_service()
            p.intelligence_enhancement = component_factory.create_intelligence_enhancement_service()
            p.affection_manager = component_factory.create_affection_manager_service()

            # ------ 条件创建：对话目标管理器 ------
            logger.info(
                f"[初始化] enable_goal_driven_chat={plugin_config.enable_goal_driven_chat}"
            )
            if plugin_config.enable_goal_driven_chat:
                try:
                    p.conversation_goal_manager = (
                        component_factory.create_conversation_goal_manager()
                    )
                    logger.info("对话目标管理器已初始化")
                except Exception as e:
                    logger.error(f"创建对话目标管理器失败: {e}", exc_info=True)
                    p.conversation_goal_manager = None
            else:
                p.conversation_goal_manager = None
                logger.info("对话目标管理器未启用")

            # ------ 社交上下文注入器（必须在 intelligent_responder 之前）------
            p.social_context_injector = component_factory.create_social_context_injector()

            # create_social_context_injector() currently reads goal_manager from the
            # factory cache, which may not contain the instance we just created above.
            # Wire it explicitly so social context injection can use conversation goals.
            if (
                getattr(p, "social_context_injector", None)
                and getattr(p, "conversation_goal_manager", None)
            ):
                p.social_context_injector.goal_manager = p.conversation_goal_manager
                logger.info("已将conversation_goal_manager注入social_context_injector")

            # ------ 黑话服务 ------
            from ..services.jargon import (
                JargonQueryService,
                JargonMinerManager,
                JargonStatisticalFilter,
                build_web_definition_service,
            )

            p.jargon_query_service = JargonQueryService(
                db_manager=p.db_manager, cache_ttl=60
            )
            logger.info("黑话查询服务已初始化（带60秒缓存）")

            llm_adapter = p.service_factory.create_framework_llm_adapter()
            p.jargon_web_definition_service = build_web_definition_service(
                llm_adapter=llm_adapter,
                astrbot_config=_astrbot_global_config(p, context),
                plugin_config=plugin_config,
                config_resolver=_session_config_resolver(
                    context, group_id_to_unified_origin
                ),
            )
            if p.jargon_web_definition_service is not None:
                logger.info("黑话联网释义补充已启用（跟随 AstrBot 联网搜索配置）")

            p.jargon_miner_manager = JargonMinerManager(
                llm_adapter=llm_adapter,
                db_manager=p.db_manager,
                config=plugin_config,
                web_definition_service=p.jargon_web_definition_service,
                # 惰性取 background_tasks：此时 _setup_internal_components 尚未执行
                task_tracker=lambda: getattr(p, "background_tasks", None),
            )
            logger.info("黑话挖掘管理器已初始化")

            p.jargon_statistical_filter = JargonStatisticalFilter()
            logger.info("黑话统计预筛器已初始化")

            # ------ V2 架构集成（条件创建）------
            p.v2_integration = None
            logger.info(
                f"[V2] Config check: knowledge_engine='{plugin_config.knowledge_engine}', "
                f"memory_engine='{plugin_config.memory_engine}'"
            )
            if (
                plugin_config.knowledge_engine != "legacy"
                or plugin_config.memory_engine != "legacy"
            ):
                try:
                    from ..services.core_learning import V2LearningIntegration

                    llm_adapter = p.service_factory.create_framework_llm_adapter()
                    p.v2_integration = V2LearningIntegration(
                        config=plugin_config,
                        llm_adapter=llm_adapter,
                        db_manager=p.db_manager,
                        context=context,
                        feature_delegation=getattr(p, "feature_delegation", None),
                    )
                    logger.info(
                        f"V2LearningIntegration initialised "
                        f"(knowledge={plugin_config.knowledge_engine}, "
                        f"memory={plugin_config.memory_engine})"
                    )
                except Exception as exc:
                    logger.warning(
                        f"V2LearningIntegration init failed, v2 features disabled: {exc}"
                    )
                    p.v2_integration = None

            # ------ 依赖后创建的服务 ------
            # 先固定委托目标，再用同一结果做决策与日志，避免注册表在两次查询间变化。
            # 旧 delegation 实现没有 reply_delegation 时退回无参判定。
            reply_kind = None
            reply_delegation_getter = getattr(
                p.feature_delegation, "reply_delegation", None
            )
            if callable(reply_delegation_getter):
                reply_kind, _ = reply_delegation_getter()
            delegated = (
                p.feature_delegation.should_delegate_reply(reply_kind)
                if reply_kind is not None
                else p.feature_delegation.should_delegate_reply()
            )
            if delegated:
                p.intelligent_responder = None
                target = {
                    p.feature_delegation.REPLY_KIND_GROUP_CHAT_PLUS: "Group Chat Plus",
                    p.feature_delegation.REPLY_KIND_LIVINGHELLO: "LivingHello",
                }.get(reply_kind, "外部回复插件")
                if reply_kind == p.feature_delegation.REPLY_KIND_LIVINGHELLO:
                    logger.info(
                        "[功能融合] 已跳过本地 IntelligentResponder，接话判定由 "
                        f"{target} 接管；回复正文仍由宿主默认对话链路生成"
                    )
                else:
                    logger.info(
                        "[功能融合] 已跳过本地 IntelligentResponder，"
                        f"回复决策和生成由 {target} 接管"
                    )
            else:
                p.intelligent_responder = p.service_factory.create_intelligent_responder()
            p.temporary_persona_updater = p.service_factory.create_temporary_persona_updater()

            # ------ group_id 映射表传递 ------
            self._distribute_group_id_mapping(group_id_to_unified_origin)

            # ------ LLM 适配器（状态报告用）------
            p.llm_adapter = p.service_factory.create_framework_llm_adapter()

            # ------ 内部组件（QQ过滤/消息过滤/人格更新/调度器）------
            self._setup_internal_components(plugin_config, context, group_id_to_unified_origin)

            # ------ 提取的服务模块 ------
            from ..services.learning.dialog_analyzer import DialogAnalyzer
            from ..services.learning.realtime_processor import RealtimeProcessor
            from ..services.learning.group_orchestrator import GroupLearningOrchestrator

            try:
                from ..services.hooks.llm_hook_handler import LLMHookHandler
            except ImportError as e:
                logger.warning(
                    f"LLMHookHandler 不可用，LLM 上下文注入将被禁用: {e}",
                    exc_info=True,
                )
                LLMHookHandler = None

            p._dialog_analyzer = DialogAnalyzer(p.factory_manager, p.db_manager)
            p._realtime_processor = RealtimeProcessor(
                plugin_config=plugin_config,
                message_collector=p.message_collector,
                multidimensional_analyzer=p.multidimensional_analyzer,
                persona_manager=p.persona_manager,
                temporary_persona_updater=p.temporary_persona_updater,
                dialog_analyzer=p._dialog_analyzer,
                learning_stats=p.learning_stats,
                factory_manager=p.factory_manager,
                db_manager=p.db_manager,
            )
            p._group_orchestrator = GroupLearningOrchestrator(
                plugin_config=plugin_config,
                message_collector=p.message_collector,
                progressive_learning=p.progressive_learning,
                qq_filter=p.qq_filter,
                db_manager=p.db_manager,
            )
            if LLMHookHandler is not None:
                p._hook_handler = LLMHookHandler(
                    plugin_config=plugin_config,
                    diversity_manager=getattr(p, "diversity_manager", None),
                    social_context_injector=getattr(p, "social_context_injector", None),
                    v2_integration=getattr(p, "v2_integration", None),
                    jargon_query_service=getattr(p, "jargon_query_service", None),
                    temporary_persona_updater=getattr(p, "temporary_persona_updater", None),
                    perf_tracker=p._perf_tracker,
                    group_id_to_unified_origin=group_id_to_unified_origin,
                    db_manager=getattr(p, "db_manager", None),
                    feature_delegation=getattr(p, "feature_delegation", None),
                )
            else:
                p._hook_handler = None

            # ------ 消息处理流水线 ------
            from ..services.learning.message_pipeline import MessagePipeline
            from ..services.state import EmotionLearningGate
            from ..services.learning import ForgettingManager

            # 情绪学习闸门：好感/情绪加权决定单条消息是否进入学习
            p.emotion_gate = EmotionLearningGate(
                config=plugin_config,
                database_manager=p.db_manager,
                affection_manager=p.affection_manager,
            )
            # 三阶段遗忘：周期清理长期未用/被反感的表达与黑话
            p.forgetting_manager = ForgettingManager(
                config=plugin_config,
                database_manager=p.db_manager,
            )

            p._pipeline = MessagePipeline(
                plugin_config=plugin_config,
                message_collector=p.message_collector,
                enhanced_interaction=p.enhanced_interaction,
                jargon_miner_manager=getattr(p, "jargon_miner_manager", None),
                jargon_statistical_filter=getattr(p, "jargon_statistical_filter", None),
                v2_integration=getattr(p, "v2_integration", None),
                realtime_processor=p._realtime_processor,
                group_orchestrator=p._group_orchestrator,
                conversation_goal_manager=getattr(p, "conversation_goal_manager", None),
                affection_manager=p.affection_manager,
                db_manager=p.db_manager,
                emotion_gate=p.emotion_gate,
            )

            # ------ 命令处理器 ------
            from ..services.commands import PluginCommandHandlers, CommandFilter
            from ..services.learning import RememberService

            p.remember_service = RememberService(
                db_manager=p.db_manager,
                embedding_provider=getattr(
                    getattr(p, "v2_integration", None),
                    "_embedding_provider",
                    None,
                ),
                feature_delegation=getattr(p, "feature_delegation", None),
                group_id_to_unified_origin=group_id_to_unified_origin,
                context=context,
                plugin_config=plugin_config,
            )

            p._command_handlers = PluginCommandHandlers(
                plugin_config=plugin_config,
                service_factory=p.service_factory,
                message_collector=p.message_collector,
                persona_manager=p.persona_manager,
                progressive_learning=p.progressive_learning,
                affection_manager=p.affection_manager,
                temporary_persona_updater=p.temporary_persona_updater,
                db_manager=p.db_manager,
                llm_adapter=p.llm_adapter,
                remember_service=p.remember_service,
                v2_integration=getattr(p, "v2_integration", None),
                context=context,
            )
            p._command_filter = CommandFilter()

            # ------ WebUI 管理器 ------
            from ..webui.manager import WebUIManager

            self._webui_manager = WebUIManager(
                plugin_config=plugin_config,
                context=context,
                factory_manager=p.factory_manager,
                perf_tracker=p._perf_tracker,
                group_id_to_unified_origin=group_id_to_unified_origin,
                feature_delegation=getattr(p, "feature_delegation", None),
                astrbot_config=getattr(p, "config", None),
                plugin_instance=p,
                v2_integration=getattr(p, "v2_integration", None),
            )
            need_immediate_start = self._webui_manager.create_server()
            if need_immediate_start:
                _t = asyncio.create_task(self._webui_manager.immediate_start(p.db_manager))
                p.background_tasks.add(_t)
                _t.add_done_callback(p.background_tasks.discard)

            # ------ 自动学习启动（必须在 _group_orchestrator 创建之后）------
            if plugin_config.enable_auto_learning and plugin_config.enable_style_learning:
                _t = asyncio.create_task(p._group_orchestrator.delayed_auto_start_learning())
                p.background_tasks.add(_t)
                _t.add_done_callback(p.background_tasks.discard)

            logger.info(StatusMessages.FACTORY_SERVICES_INIT_COMPLETE)

        except SelfLearningError as sle:
            logger.error(StatusMessages.SERVICES_INIT_FAILED.format(error=sle))
            raise
        except (TypeError, ValueError) as e:
            logger.error(
                StatusMessages.CONFIG_TYPE_ERROR.format(error=e), exc_info=True
            )
            raise SelfLearningError(
                StatusMessages.INIT_FAILED_GENERIC.format(error=str(e))
            ) from e
        except Exception as e:
            logger.error(
                StatusMessages.UNKNOWN_INIT_ERROR.format(error=e), exc_info=True
            )
            raise SelfLearningError(
                StatusMessages.INIT_FAILED_GENERIC.format(error=str(e))
            ) from e

    def _distribute_group_id_mapping(self, group_id_to_unified_origin: Dict[str, str]) -> None:
        """把 group_id→unified_msg_origin 映射表分发给全部人格/学习组件。

        PersonaManagerService 内层的 PersonaUpdater 也必须拿到同一份映射
        （issue #305）：``PersonaUpdater._resolve_umo`` 缺映射时会退回原始
        group_id，而 AstrBot 的 ``get_default_persona_v3`` 对未知 umo 会兜底
        返回内置 default 人格，导致同一批学习的表达模式在绑定人格之外重复
        写入 default 作用域。
        """
        p = self._plugin
        p.temporary_persona_updater.group_id_to_unified_origin = (
            group_id_to_unified_origin
        )
        if p.progressive_learning:
            p.progressive_learning.group_id_to_unified_origin = (
                group_id_to_unified_origin
            )
        if p.persona_manager:
            p.persona_manager.group_id_to_unified_origin = (
                group_id_to_unified_origin
            )
            # PersonaUpdater 是 PersonaManagerService / TemporaryPersonaUpdater
            # 的实际执行者（update_persona_with_style / get_current_persona 都
            # 会重新解析人格），必须与外层组件拿到同一份映射。
            persona_updater = p.service_factory.get_persona_updater()
            if persona_updater is not None:
                persona_updater.group_id_to_unified_origin = (
                    group_id_to_unified_origin
                )
        logger.info("已将 group_id 映射表传递给服务组件")

    def _setup_internal_components(
        self,
        plugin_config: Any,
        context: Any,
        group_id_to_unified_origin: Dict[str, str],
    ) -> None:
        """设置内部组件 — QQ 过滤 / 消息过滤 / 人格更新器 / 学习调度器"""
        p = self._plugin
        component_factory = p.factory_manager.get_component_factory()
        p.component_factory = component_factory

        p.qq_filter = component_factory.create_qq_filter()
        p.message_filter = component_factory.create_message_filter(context)

        persona_backup_manager_instance = p.service_factory.create_persona_backup_manager()
        p.persona_updater = component_factory.create_persona_updater(
            context, persona_backup_manager_instance
        )
        p.persona_updater.feature_delegation = getattr(p, "feature_delegation", None)

        p.persona_updater.group_id_to_unified_origin = group_id_to_unified_origin
        persona_backup_manager_instance.group_id_to_unified_origin = (
            group_id_to_unified_origin
        )

        p.learning_scheduler = component_factory.create_learning_scheduler(p)
        p.background_tasks = set()

        _t = asyncio.create_task(self._delayed_provider_reinitialization())
        p.background_tasks.add(_t)
        _t.add_done_callback(p.background_tasks.discard)

    # Phase 2: 异步启动（on_load 阶段调用）

    async def on_load(self) -> None:
        """异步启动：DB（带重试）+ 服务 + WebUI"""
        p = self._plugin
        plugin_config = p.plugin_config

        logger.info(StatusMessages.ON_LOAD_START)

        # ------ DB 启动（带重试）------
        db_started = False
        max_retries = 3
        retry_delay = 2

        for attempt in range(max_retries):
            try:
                logger.info(f"尝试启动数据库管理器 (第 {attempt + 1}/{max_retries} 次)")
                db_started = await p.db_manager.start()
                if db_started:
                    logger.info(StatusMessages.DB_MANAGER_STARTED)
                    break
                else:
                    logger.warning(
                        f"数据库管理器启动返回 False (尝试 {attempt + 1}/{max_retries})"
                    )
                    if attempt < max_retries - 1:
                        await asyncio.sleep(retry_delay)
            except Exception as e:
                logger.error(
                    f"数据库启动异常 (尝试 {attempt + 1}/{max_retries}): {e}",
                    exc_info=True,
                )
                if attempt < max_retries - 1:
                    await asyncio.sleep(retry_delay)

        if not db_started:
            logger.error(
                StatusMessages.DB_MANAGER_START_FAILED.format(error="所有重试均失败")
            )
            logger.warning("插件将在数据库功能受限的情况下继续运行")

        # ------ 好感度管理服务 ------
        if plugin_config.enable_affection_system and getattr(p, "affection_manager", None):
            try:
                await p.affection_manager.start()
                logger.info("好感度管理服务启动成功")
            except Exception as e:
                logger.error(f"好感度管理服务启动失败: {e}", exc_info=True)

        # ------ 三阶段遗忘周期任务 ------
        if getattr(p, "forgetting_manager", None):
            try:
                await p.forgetting_manager.start()
            except Exception as e:
                logger.error(f"三阶段遗忘任务启动失败: {e}", exc_info=True)

        # ------ 周期学习巡检（opt-in，issue #309）------
        if (
            getattr(plugin_config, "enable_learning_sweep", False)
            and plugin_config.enable_auto_learning
            and plugin_config.enable_style_learning
            and getattr(p, "learning_scheduler", None)
        ):
            p.learning_scheduler.start()
            logger.info(
                "周期学习巡检已启用：每 %s 小时检查一次活跃群组",
                plugin_config.learning_interval_hours,
            )

        # ------ V2 学习集成 ------
        v2_started = False
        if getattr(p, "v2_integration", None):
            try:
                await p.v2_integration.start()
                logger.info("V2LearningIntegration started successfully")
                v2_started = True
            except Exception as e:
                logger.error(f"V2LearningIntegration start failed: {e}", exc_info=True)

            # Pre-warm LightRAG instances for active groups in the background
            # to eliminate the cold-start penalty on the first user query.
            if v2_started and getattr(p, "_group_orchestrator", None):
                async def _warmup_v2() -> None:
                    await asyncio.sleep(5)
                    try:
                        v2 = getattr(p, "v2_integration", None)
                        if v2 is None:
                            return
                        groups = await p._group_orchestrator.get_active_groups()
                        if groups:
                            await v2.warmup(groups)
                    except Exception as exc:
                        logger.debug(f"V2 warmup failed: {exc}")

                _t = asyncio.create_task(_warmup_v2())
                p.background_tasks.add(_t)
                _t.add_done_callback(p.background_tasks.discard)

        # ------ 函数级性能监控 / Trace 日志 ------
        try:
            from ..services.monitoring.instrumentation import (
                set_debug_mode,
                set_trace_enabled,
            )
            set_debug_mode(plugin_config.debug_mode)
            set_trace_enabled(getattr(plugin_config, "log_level", "") == "trace")
            if plugin_config.debug_mode:
                logger.info("函数级性能监控已启用 (debug_mode=True)")
            if getattr(plugin_config, "log_level", "") == "trace":
                logger.info("函数级 Trace 日志已启用 (log_level=trace)")
        except ImportError:
            if plugin_config.debug_mode:
                logger.warning(
                    "prometheus_client 未安装，函数级性能监控不可用。"
                    "安装 prometheus_client 后重启即可启用。"
                )

        # ------ WebUI ------
        if self._webui_manager:
            await self._webui_manager.setup_and_start()

        logger.info(StatusMessages.PLUGIN_LOAD_COMPLETE)

    # Phase 3: 有序关停（terminate 阶段调用）

    async def _safe_step(self, label: str, coro, timeout: float = None) -> None:
        """执行一个关停步骤，超时或异常均不阻塞后续步骤"""
        if timeout is None:
            timeout = self._plugin.plugin_config.shutdown_step_timeout
        try:
            await asyncio.wait_for(coro, timeout=timeout)
            logger.info(f"{label} 完成")
        except asyncio.TimeoutError:
            logger.warning(f"{label} 超时 ({timeout}s)，跳过")
        except Exception as e:
            logger.error(f"{label} 失败: {e}")

    async def shutdown(self) -> None:
        """有序关停所有服务（每步带超时，避免卡死）"""
        p = self._plugin
        try:
            logger.info("开始插件清理工作...")

            # 0. 阻止新消息产生后台任务
            p._shutting_down = True

            # 1. 停止学习任务
            logger.info("停止所有学习任务...")
            if getattr(p, "_group_orchestrator", None):
                await self._safe_step(
                    "停止学习任务",
                    p._group_orchestrator.cancel_all(),
                )

            # 2. 停止学习调度器
            if hasattr(p, "learning_scheduler"):
                await self._safe_step(
                    "停止学习调度器",
                    p.learning_scheduler.stop(),
                )

            # 2.5 取消流水线子任务
            pipeline = getattr(p, "_pipeline", None)
            if pipeline and hasattr(pipeline, "cancel_subtasks"):
                await self._safe_step(
                    "取消流水线子任务",
                    pipeline.cancel_subtasks(),
                )

            # 2.7 停止三阶段遗忘周期任务
            if getattr(p, "forgetting_manager", None):
                await self._safe_step(
                    "停止三阶段遗忘任务",
                    p.forgetting_manager.stop(),
                )

            # 3. 取消后台任务（每个任务单独超时）
            logger.info("取消所有后台任务...")
            _timeout = self._plugin.plugin_config.task_cancel_timeout
            for task in list(getattr(p, "background_tasks", set())):
                try:
                    if not task.done():
                        task.cancel()
                        try:
                            await asyncio.wait_for(task, timeout=_timeout)
                        except (asyncio.CancelledError, asyncio.TimeoutError):
                            pass
                except Exception as e:
                    logger.error(
                        LogMessages.BACKGROUND_TASK_CANCEL_ERROR.format(error=e)
                    )
            if hasattr(p, "background_tasks"):
                p.background_tasks.clear()

            # 4. 停止 V2（在服务工厂之前，确保 buffer flush 可使用完整服务）
            if getattr(p, "v2_integration", None):
                await self._safe_step(
                    "停止 V2LearningIntegration",
                    p.v2_integration.stop(),
                )

            # 5. 停止服务工厂
            if hasattr(p, "factory_manager"):
                await self._safe_step(
                    "清理服务工厂",
                    p.factory_manager.cleanup(),
                )

            # 5.5 重置单例
            try:
                from ..services.state import EnhancedMemoryGraphManager

                EnhancedMemoryGraphManager._instance = None
                EnhancedMemoryGraphManager._initialized = False
                logger.info("MemoryGraphManager 单例已重置")
            except Exception:
                pass

            try:
                from .patterns import SingletonABCMeta

                SingletonABCMeta._instances.clear()
                logger.info("SingletonABCMeta 实例缓存已清理")
            except Exception:
                pass

            # 6. 清理临时人格
            if hasattr(p, "temporary_persona_updater"):
                await self._safe_step(
                    "清理临时人格",
                    p.temporary_persona_updater.cleanup_temp_personas(),
                )

            # 7. 保存状态
            if hasattr(p, "message_collector"):
                await self._safe_step(
                    "保存消息收集器状态",
                    p.message_collector.save_state(),
                )

            # 8. 停止 WebUI
            if self._webui_manager:
                await self._safe_step(
                    "停止 WebUI",
                    self._webui_manager.stop(),
                )

            logger.info(LogMessages.PLUGIN_UNLOAD_SUCCESS)

        except Exception as e:
            logger.error(
                LogMessages.PLUGIN_UNLOAD_CLEANUP_FAILED.format(error=e),
                exc_info=True,
            )

    # 辅助异步方法

    async def _delayed_provider_reinitialization(self) -> None:
        """延迟重新初始化提供商配置，解决重启后配置丢失问题"""
        p = self._plugin
        try:
            await asyncio.sleep(10)

            if getattr(p, "llm_adapter", None):
                p.llm_adapter.initialize_providers(p.plugin_config)
                logger.info("延迟重新初始化提供商配置完成")

                if p.llm_adapter.providers_configured == 0:
                    logger.warning("重新初始化后仍然没有配置任何提供商，请检查配置")
                    await asyncio.sleep(30)
                    p.llm_adapter.initialize_providers(p.plugin_config)
                    logger.info("第二次尝试重新初始化提供商配置")
                else:
                    logger.info(
                        f"成功配置了 {p.llm_adapter.providers_configured} 个提供商"
                    )

            if getattr(p, "v2_integration", None):
                refreshed = await p.v2_integration.refresh_provider_bindings(
                    force=True
                )
                if refreshed:
                    logger.info("V2 Provider 延迟绑定刷新完成")
        except Exception as e:
            logger.error(f"延迟重新初始化提供商配置失败: {e}")

    async def _delayed_start_learning(self, group_id: str) -> None:
        """延迟启动学习服务"""
        p = self._plugin
        try:
            await asyncio.sleep(3)
            feature_delegation = getattr(p, "feature_delegation", None)
            if feature_delegation:
                feature_delegation.log_status()
            skip_responder = bool(
                feature_delegation and feature_delegation.should_delegate_reply()
            )
            await p.service_factory.initialize_all_services(
                skip_intelligent_responder=skip_responder
            )
            await p.progressive_learning.start_learning(group_id)
            logger.info(
                StatusMessages.AUTO_LEARNING_SCHEDULER_STARTED.format(
                    group_id=group_id
                )
            )
        except Exception as e:
            logger.error(
                StatusMessages.LEARNING_SERVICE_START_FAILED.format(
                    group_id=group_id, error=e
                )
            )
