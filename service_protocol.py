"""Public AstrBot service contract for Self Learning."""

from typing import Protocol, TypedDict

from astrbot.api.star import service_contract


class LearningContext(TypedDict):
    """Prompt context from reviewed examples and confirmed jargon."""

    few_shots: list[str]
    jargon: str | None


@service_contract("learning-context")
class LearningContextService(Protocol):
    """Read approved prompts for a chat in the current AstrBot instance."""

    async def get_context(
        self, group_id: str, query: str = "", *, limit: int = 3
    ) -> LearningContext:
        """Return the chat's latest approved examples and jargon relevant to query.

        Use the same group_id as Self Learning (group ID in group chats, sender
        ID in private chats). Jargon includes confirmed shared terms and is None
        when query is empty, jargon is disabled, or nothing matches. An empty
        group_id or a limit outside 1–20 raises ValueError. The method uses local
        learning data and makes no model calls or writes.
        """
        ...
