"""插件命令业务逻辑实现 — admin 命令的处理体"""
import time
from typing import Any, AsyncGenerator

try:
    from ...utils.logging_utils import get_astrbot_logger
except ImportError:  # 以顶层包（utils.*）导入时退回绝对路径
    from utils.logging_utils import get_astrbot_logger

logger = get_astrbot_logger()

from ...statics.messages import CommandMessages, LogMessages
from ...utils.persona_selection import get_event_persona_scope
from ...utils.reply_locale import ReplyTranslator


def _on_off(t: ReplyTranslator, enabled: Any) -> str:
    """Render a boolean as a localized on/off label."""
    return t("status.enabled") if enabled else t("status.disabled")


class PluginCommandHandlers:
    """6 个 @filter.command 命令的业务逻辑（从 main.py 提取）"""

    def __init__(
        self,
        plugin_config: Any,
        service_factory: Any,
        message_collector: Any,
        persona_manager: Any,
        progressive_learning: Any,
        affection_manager: Any,
        temporary_persona_updater: Any,
        db_manager: Any,
        llm_adapter: Any,
        remember_service: Any = None,
        v2_integration: Any = None,
        context: Any = None,
    ):
        self._config = plugin_config
        self._service_factory = service_factory
        self._message_collector = message_collector
        self._persona_manager = persona_manager
        self._progressive_learning = progressive_learning
        self._affection_manager = affection_manager
        self._temporary_persona_updater = temporary_persona_updater
        self._db_manager = db_manager
        self._llm_adapter = llm_adapter
        self._remember_service = remember_service
        self._v2_integration = v2_integration
        self._context = context
        self._force_learning_in_progress: set = set()

    async def _t(self, event: Any) -> ReplyTranslator:
        """Translator bound to the session's reply language."""
        return await ReplyTranslator.for_event(self._context, event)

    # learning_status

    async def learning_status(self, event: Any) -> AsyncGenerator:
        """查看学习状态"""
        t = await self._t(event)
        try:
            group_id = event.get_group_id() or event.get_sender_id()

            collector_stats = await self._message_collector.get_statistics(group_id)
            if collector_stats is None:
                collector_stats = {
                    "total_messages": 0,
                    "filtered_messages": 0,
                    "raw_messages": 0,
                    "unprocessed_messages": 0,
                }

            current_persona_info = await self._persona_manager.get_current_persona(group_id)
            current_persona_name = t("status.unknown")
            if current_persona_info and isinstance(current_persona_info, dict):
                current_persona_name = current_persona_info.get("name") or t("status.unknown")

            learning_status = await self._progressive_learning.get_learning_status()
            if learning_status is None:
                learning_status = {
                    "learning_active": False,
                    "current_session": None,
                    "total_sessions": 0,
                }

            status_info = t("status.header", group_id=group_id)
            status_info += "\n\n" + t(
                "status.basic_config",
                message_capture=_on_off(t, self._config.enable_message_capture),
                auto_learning=_on_off(t, self._config.enable_auto_learning),
                realtime_learning=_on_off(t, self._config.enable_realtime_learning),
                web_interface=_on_off(t, self._config.enable_web_interface),
            )

            status_info += "\n\n" + t("status.persona_config")
            status_info += "\n" + t(
                "status.update_mode",
                mode=(
                    t("status.mode_manager")
                    if self._config.use_persona_manager_updates
                    else t("status.mode_legacy")
                ),
            )
            if self._config.use_persona_manager_updates:
                persona_manager_updater = self._service_factory.create_persona_manager_updater()
                status_info += "\n" + t(
                    "status.pm_state",
                    state=(
                        t("status.available")
                        if persona_manager_updater.is_available()
                        else t("status.unavailable")
                    ),
                )
                status_info += "\n" + t(
                    "status.auto_apply",
                    state=_on_off(t, self._config.auto_apply_persona_updates),
                )
            status_info += "\n" + t(
                "status.backup_before_update",
                state=_on_off(t, self._config.persona_update_backup_enabled),
            )

            status_info += "\n\n" + t(
                "status.capture_settings",
                target_qq=(
                    self._config.target_qq_list
                    if self._config.target_qq_list
                    else t("status.all_users")
                ),
                current_persona=current_persona_name,
            )

            if self._llm_adapter:
                provider_info = self._llm_adapter.get_provider_info()
                status_info += "\n\n" + t(
                    "status.model_config",
                    filter_model=provider_info.get("filter", t("status.not_configured")),
                    refine_model=provider_info.get("refine", t("status.not_configured")),
                )
            else:
                status_info += "\n\n" + t(
                    "status.model_config",
                    filter_model=t("status.no_framework_provider"),
                    refine_model=t("status.no_framework_provider"),
                )

            current_session = learning_status.get("current_session") or {}
            status_info += "\n\n" + t(
                "status.learning_stats",
                total_messages=collector_stats.get("total_messages", 0),
                filtered_messages=collector_stats.get("filtered_messages", 0),
                style_updates=current_session.get("style_updates", 0),
                last_learning_time=current_session.get(
                    "end_time", t("status.never_executed")
                ),
            )

            status_info += "\n\n" + t(
                "status.storage_stats",
                raw_messages=collector_stats.get("raw_messages", 0),
                unprocessed_messages=collector_stats.get("unprocessed_messages", 0),
                filtered_messages=collector_stats.get("filtered_messages", 0),
            )

            status_info += "\n\n" + t(
                "status.scheduler",
                status=(
                    t("status.running")
                    if learning_status.get("learning_active")
                    else t("status.stopped")
                ),
            )

            yield event.plain_result(status_info.strip())

        except Exception as e:
            logger.error(
                CommandMessages.ERROR_GET_LEARNING_STATUS.format(error=e),
                exc_info=True,
            )
            yield event.plain_result(t("status.query_failed", error=str(e)))

    # start_learning

    async def start_learning(self, event: Any) -> AsyncGenerator:
        """手动启动学习"""
        t = await self._t(event)
        try:
            group_id = event.get_group_id() or event.get_sender_id()

            stats = await self._message_collector.get_statistics(group_id)
            unprocessed_count = stats.get("unprocessed_messages", 0)

            if unprocessed_count < self._config.min_messages_for_learning:
                yield event.plain_result(
                    t(
                        "learning.insufficient",
                        count=unprocessed_count,
                        required=self._config.min_messages_for_learning,
                    )
                )
                return

            yield event.plain_result(
                t("learning.batch_started", count=unprocessed_count)
            )

            try:
                await self._progressive_learning._execute_learning_batch(group_id, from_force_learning=True)
                yield event.plain_result(t("learning.batch_done"))
            except Exception as batch_error:
                yield event.plain_result(
                    t("learning.batch_failed", error=str(batch_error))
                )

        except Exception as e:
            logger.error(
                CommandMessages.ERROR_START_LEARNING.format(error=e), exc_info=True
            )
            yield event.plain_result(t("learning.start_failed", error=str(e)))

    # stop_learning

    async def stop_learning(self, event: Any) -> AsyncGenerator:
        """停止学习"""
        t = await self._t(event)
        try:
            group_id = event.get_group_id() or event.get_sender_id()
            await self._progressive_learning.stop_learning()
            yield event.plain_result(t("learning.stopped", group_id=group_id))
        except Exception as e:
            logger.error(
                CommandMessages.ERROR_STOP_LEARNING.format(error=e), exc_info=True
            )
            yield event.plain_result(t("learning.stop_failed", error=str(e)))

    # force_learning

    async def force_learning(self, event: Any) -> AsyncGenerator:
        """强制执行一次学习周期"""
        t = await self._t(event)
        try:
            group_id = event.get_group_id() or event.get_sender_id()
            yield event.plain_result(t("learning.force_start", group_id=group_id))

            if group_id in self._force_learning_in_progress:
                yield event.plain_result(t("learning.force_busy", group_id=group_id))
                return

            self._force_learning_in_progress.add(group_id)
            try:
                await self._progressive_learning._execute_learning_batch(group_id, from_force_learning=True)
                yield event.plain_result(
                    t("learning.force_complete", group_id=group_id)
                )
            finally:
                self._force_learning_in_progress.discard(group_id)

        except Exception as e:
            logger.error(
                CommandMessages.ERROR_FORCE_LEARNING.format(error=e), exc_info=True
            )
            yield event.plain_result(t("learning.force_failed", error=str(e)))

    # remember

    async def remember(self, event: Any) -> AsyncGenerator:
        """手动记住一段对话上下文并链入表达方式和对话示例。"""
        t = await self._t(event)
        try:
            if not self._remember_service:
                yield event.plain_result(t("remember.service_missing"))
                return

            payload = self._extract_command_payload(event, "remember")
            quoted_context = self._extract_referenced_text(event)
            content = self._merge_remember_payload(quoted_context, payload)
            if not content:
                yield event.plain_result(t("remember.usage"))
                return

            group_id = event.get_group_id() or event.get_sender_id()
            sender_id = event.get_sender_id()
            persona_id = get_event_persona_scope(event, self._config)
            remember_kwargs = {
                "group_id": group_id,
                "sender_id": sender_id,
                "content": content,
                "persona_id": persona_id,
            }
            unified_origin = getattr(event, "unified_msg_origin", None)
            if unified_origin:
                remember_kwargs["unified_origin"] = unified_origin
            result = await self._remember_service.remember(**remember_kwargs)

            not_generated = t("remember.not_generated")
            ids = {
                "memory_id": (
                    t("remember.memory_blocked")
                    if getattr(result, "memory_denied", False)
                    else result.memory_id
                ),
                "exemplar_id": result.exemplar_id or not_generated,
                "style_review_id": result.style_review_id or not_generated,
            }
            key = (
                "remember.blocked"
                if getattr(result, "memory_denied", False)
                else "remember.success"
            )
            yield event.plain_result(t(key, **ids))

        except ValueError as e:
            yield event.plain_result(t("remember.failed", error=str(e)))
        except Exception as e:
            logger.error(f"remember 命令处理失败: {e}", exc_info=True)
            yield event.plain_result(t("remember.failed", error=str(e)))

    # clean_rag_cache

    async def clean_rag_cache(self, event: Any) -> AsyncGenerator:
        """清理 LightRAG LLM 响应缓存（issue #253 维护入口）

        用法：``/clean_rag_cache`` 清理全部群；``/clean_rag_cache 12345`` 或
        空格/逗号分隔的多个群号只清理指定群。
        """
        t = await self._t(event)
        try:
            knowledge_manager = getattr(
                self._v2_integration, "_knowledge_manager", None
            )
            if not hasattr(knowledge_manager, "clear_llm_response_cache"):
                yield event.plain_result(t("rag.not_lightrag"))
                return

            payload = self._extract_command_payload(event, "clean_rag_cache")
            group_ids = [
                group_id
                for group_id in payload.replace(",", " ").split()
                if group_id
            ]

            yield event.plain_result(t("rag.clearing"))
            result = await knowledge_manager.clear_llm_response_cache(
                group_ids=group_ids or None
            )

            freed_mb = result.get("freed_bytes", 0) / 1024 / 1024
            cleared = result.get("cleared", []) or []
            errors = result.get("errors", []) or []
            if group_ids:
                lines = [
                    t(
                        "rag.cleared_scoped",
                        requested=len(group_ids),
                        cleared=len(cleared),
                        freed_mb=freed_mb,
                    )
                ]
            else:
                lines = [
                    t("rag.cleared_all", cleared=len(cleared), freed_mb=freed_mb)
                ]
            if cleared:
                lines.append(
                    t("rag.cleared_groups", groups=", ".join(str(g) for g in cleared))
                )
            for error in errors:
                lines.append(t("rag.failed_entry", error=error))
            yield event.plain_result("\n".join(lines))

        except Exception as e:
            logger.error(f"clean_rag_cache 命令处理失败: {e}", exc_info=True)
            yield event.plain_result(t("rag.clean_failed", error=str(e)))

    # affection_status

    async def affection_status(self, event: Any) -> AsyncGenerator:
        """查看好感度状态"""
        t = await self._t(event)
        try:
            group_id = event.get_group_id() or event.get_sender_id()
            user_id = event.get_sender_id()

            if not self._config.enable_affection_system:
                yield event.plain_result(t("affection.disabled"))
                return

            if not self._affection_manager:
                yield event.plain_result(t("affection.manager_missing"))
                return

            affection_status = await self._affection_manager.get_affection_status(group_id)

            current_mood = None
            if self._config.enable_startup_random_mood:
                current_mood = await self._affection_manager.ensure_mood_for_group(group_id)
            else:
                current_mood = await self._affection_manager.get_current_mood(group_id)

            user_affection = await self._db_manager.get_user_affection(group_id, user_id)
            user_level = user_affection["affection_level"] if user_affection else 0

            status_info = t("affection.header", group_id=group_id)
            status_info += "\n\n" + t(
                "affection.user_level",
                user_level=user_level,
                max_affection=self._config.max_user_affection,
            )
            status_info += "\n" + t(
                "affection.total",
                total_affection=affection_status["total_affection"],
                max_total_affection=affection_status["max_total_affection"],
            )
            status_info += "\n" + t(
                "affection.user_count", user_count=affection_status["user_count"]
            )
            status_info += "\n\n" + t("affection.current_mood")

            if current_mood:
                status_info += "\n" + t(
                    "affection.mood_type", mood_type=current_mood.mood_type.value
                )
                status_info += "\n" + t(
                    "affection.mood_intensity", intensity=current_mood.intensity
                )
                status_info += "\n" + t(
                    "affection.mood_description", description=current_mood.description
                )
            else:
                status_info += "\n" + t("affection.no_mood")

            if affection_status["top_users"]:
                status_info += "\n\n" + t("affection.top_users")
                for i, user in enumerate(affection_status["top_users"][:3], 1):
                    status_info += "\n" + t(
                        "affection.user_rank",
                        rank=i,
                        user_id=user["user_id"],
                        affection_level=user["affection_level"],
                    )

            yield event.plain_result(status_info)

        except Exception as e:
            logger.error(
                CommandMessages.ERROR_GET_AFFECTION_STATUS.format(error=e),
                exc_info=True,
            )
            yield event.plain_result(t("affection.status_failed", error=str(e)))

    # set_mood

    async def set_mood(self, event: Any) -> AsyncGenerator:
        """手动设置 bot 情绪（通过增量人格更新）"""
        t = await self._t(event)
        try:
            if not self._config.enable_affection_system:
                yield event.plain_result(t("affection.disabled"))
                return

            if not self._temporary_persona_updater:
                yield event.plain_result(t("mood.updater_missing"))
                return

            if not self._affection_manager:
                yield event.plain_result(t("mood.manager_missing"))
                return

            args = event.get_message_str().split()[1:]
            if len(args) < 1:
                yield event.plain_result(t("mood.usage"))
                return

            group_id = event.get_group_id() or event.get_sender_id()
            mood_type = args[0].lower()

            valid_moods = {
                "happy": "心情很好，说话比较活泼开朗，容易表达正面情感",
                "sad": "心情有些低落，说话比较温和，需要更多的理解和安慰",
                "excited": "很兴奋，说话比较有活力，对很多事情都很感兴趣",
                "calm": "心情平静，说话比较稳重，给人安全感",
                "angry": "心情不太好，说话可能比较直接，不太有耐心",
                "anxious": "有些紧张不安，说话可能比较谨慎，需要更多确认",
                "playful": "心情很调皮，喜欢开玩笑，说话比较幽默风趣",
                "serious": "比较严肃认真，说话简洁直接，专注于重要的事情",
                "nostalgic": "有些怀旧情绪，说话带有回忆色彩，比较感性",
                "curious": "对很多事情都很好奇，喜欢提问和探索新事物",
            }

            if mood_type not in valid_moods:
                yield event.plain_result(
                    t("mood.invalid", valid_moods=", ".join(valid_moods))
                )
                return

            # Mood descriptions are persona instructions, not UI text: keep the
            # original wording so the model's behaviour does not change with the
            # operator's reply language.
            mood_description = valid_moods[mood_type]

            persona_success = (
                await self._temporary_persona_updater.apply_mood_based_persona_update(
                    group_id, mood_type, mood_description
                )
            )

            # 同时在 affection_manager 中记录情绪状态
            from ...services.state import MoodType, BotMood

            affection_success = False
            try:
                mood_enum = MoodType(mood_type)
                await self._affection_manager.db_manager.save_bot_mood(
                    group_id,
                    mood_type,
                    0.7,
                    mood_description,
                    self._config.mood_persistence_hours or 24,
                )
                mood_obj = BotMood(
                    mood_type=mood_enum,
                    intensity=0.7,
                    description=mood_description,
                    start_time=time.time(),
                    duration_hours=self._config.mood_persistence_hours or 24,
                )
                self._affection_manager.current_moods[group_id] = mood_obj
                affection_success = True
            except Exception as e:
                logger.warning(f"设置 affection_manager 情绪失败: {e}")

            if persona_success:
                status_msg = t(
                    "mood.applied", mood_type=mood_type, description=mood_description
                )
                if not affection_success:
                    status_msg += "\n" + t("mood.not_visible_warning")
                yield event.plain_result(status_msg)
            else:
                yield event.plain_result(t("mood.apply_failed"))

        except Exception as e:
            logger.error(
                CommandMessages.ERROR_SET_MOOD.format(error=e), exc_info=True
            )
            yield event.plain_result(t("mood.set_failed", error=str(e)))

    @staticmethod
    def _extract_command_payload(event: Any, command_name: str) -> str:
        message = event.get_message_str() or ""
        stripped = message.strip()
        if not stripped:
            return ""

        parts = stripped.split(maxsplit=1)
        if not parts:
            return ""
        token = parts[0].lstrip("/!#.")
        if token.lower() != command_name.lower():
            return stripped
        return parts[1].strip() if len(parts) > 1 else ""

    @classmethod
    def _merge_remember_payload(cls, quoted_context: str, payload: str) -> str:
        quoted_context = (quoted_context or "").strip()
        payload = (payload or "").strip()
        if not quoted_context:
            return payload
        if not payload:
            return quoted_context
        if cls._looks_like_pair_payload(payload):
            if payload.lstrip().startswith(("=>", "->", "→")):
                return f"{quoted_context} {payload}"
            return payload
        return f"{quoted_context} => {payload}"

    @staticmethod
    def _looks_like_pair_payload(payload: str) -> bool:
        return any(
            marker in payload
            for marker in ("=>", "->", "→", "回复：", "回答：", "回应：", "\nB:")
        )

    @classmethod
    def _extract_referenced_text(cls, event: Any) -> str:
        for getter_name in ("get_message", "get_messages", "get_raw_message"):
            getter = getattr(event, getter_name, None)
            if not callable(getter):
                continue
            try:
                text = cls._extract_text_from_candidate(getter())
            except Exception:
                continue
            if text:
                return text

        for attr_name in ("raw_event", "raw", "message_obj", "message"):
            try:
                text = cls._extract_text_from_candidate(getattr(event, attr_name, None))
            except Exception:
                continue
            if text:
                return text
        return ""

    @classmethod
    def _extract_text_from_candidate(cls, candidate: Any, depth: int = 0) -> str:
        if candidate is None or depth > 4:
            return ""
        if isinstance(candidate, str):
            return ""
        if isinstance(candidate, dict):
            for key in (
                "quote",
                "quoted_message",
                "reply",
                "reply_message",
                "referenced_message",
                "source",
            ):
                text = cls._extract_text_from_candidate(candidate.get(key), depth + 1)
                if text:
                    return text
            for key in ("text", "message", "content", "raw_message"):
                value = candidate.get(key)
                if isinstance(value, str) and value.strip():
                    return value.strip()
            return ""
        if isinstance(candidate, (list, tuple)):
            for item in candidate:
                text = cls._extract_text_from_candidate(item, depth + 1)
                if text:
                    return text
            return ""

        class_name = type(candidate).__name__.lower()
        candidate_type = str(
            getattr(candidate, "type", "")
            or getattr(candidate, "name", "")
            or getattr(candidate, "component_type", "")
        ).lower()
        is_reference = any(
            token in f"{class_name} {candidate_type}"
            for token in ("reply", "quote", "source")
        )
        if is_reference:
            for attr_name in ("text", "message", "content", "raw_message"):
                value = getattr(candidate, attr_name, None)
                if isinstance(value, str) and value.strip():
                    return value.strip()
                text = cls._extract_text_from_candidate(value, depth + 1)
                if text:
                    return text

        for attr_name in ("chain", "message", "messages", "components"):
            value = getattr(candidate, attr_name, None)
            text = cls._extract_text_from_candidate(value, depth + 1)
            if text:
                return text
        return ""
