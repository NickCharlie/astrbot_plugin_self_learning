"""Implementation of Self Learning's in-process AstrBot context service."""

from typing import TYPE_CHECKING

from ...service_protocol import LearningContext, LearningContextService

if TYPE_CHECKING:
    from ...main import SelfLearningPlugin


class LearningContextServiceImpl(LearningContextService):
    def __init__(self, plugin: "SelfLearningPlugin") -> None:
        self._plugin = plugin

    async def get_context(
        self, group_id: str, query: str = "", *, limit: int = 3
    ) -> LearningContext:
        group_id = group_id.strip()
        if not group_id:
            raise ValueError("group_id is required")
        if type(limit) is not int or not 1 <= limit <= 20:
            raise ValueError("limit must be between 1 and 20")

        database = self._plugin.db_manager
        few_shots = await database.get_approved_few_shots(group_id, limit=limit) if database else []

        jargon = None
        jargon_service = self._plugin.jargon_query_service
        if query.strip() and jargon_service and self._plugin.plugin_config.enable_jargon_learning:
            jargon = await jargon_service.check_and_explain_jargon(text=query, chat_id=group_id)

        return {"few_shots": few_shots, "jargon": jargon}
