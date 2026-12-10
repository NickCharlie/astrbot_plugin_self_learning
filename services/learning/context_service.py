"""Implementation of Self Learning's in-process AstrBot context service."""

from typing import TYPE_CHECKING

from ...service_protocol import LearningContext, LearningContextService

if TYPE_CHECKING:
    from ...main import SelfLearningPlugin


class LearningContextServiceImpl(LearningContextService):
    """Read-only view of approved prompts, served to other plugins in-process."""

    def __init__(self, plugin: "SelfLearningPlugin") -> None:
        self._plugin = plugin

    async def get_context(
        self, group_id: str, query: str = "", *, limit: int = 3
    ) -> LearningContext:
        group_id = str(group_id or "").strip()
        if not group_id:
            raise ValueError("group_id is required")
        if type(limit) is not int or not 1 <= limit <= 20:
            raise ValueError("limit must be between 1 and 20")

        return {
            "few_shots": await self._approved_few_shots(group_id, limit),
            "jargon": await self._jargon(group_id, query),
        }

    async def _approved_few_shots(self, group_id: str, limit: int) -> list[str]:
        """Return reviewed style examples; the facade already degrades to an empty list."""
        database = self._plugin.db_manager
        return await database.get_approved_few_shots(group_id, limit=limit) if database else []

    async def _jargon(self, group_id: str, query: str) -> str | None:
        """Return jargon explanations hit by *query*, or None when not applicable."""
        if not str(query or "").strip():
            return None

        config = getattr(self._plugin, "plugin_config", None)
        if config is not None and not getattr(config, "enable_jargon_learning", True):
            return None

        # 生命周期未跑完时该属性可能不存在，缺了按「没有黑话上下文」处理。
        jargon_service = getattr(self._plugin, "jargon_query_service", None)
        if jargon_service is None:
            return None
        return await jargon_service.check_and_explain_jargon(text=query, chat_id=group_id)