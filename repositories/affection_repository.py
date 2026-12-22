"""
好感度相关的 Repository
"""
import time
from sqlalchemy import select, and_
from typing import Optional, List, Dict
from astrbot.api import logger

from .base_repository import BaseRepository
try:
    from ..models.orm import (
        UserAffection,
        AffectionInteraction,
        UserConversationHistory,
        UserDiversity
    )
except ImportError:
    from models.orm import (
        UserAffection,
        AffectionInteraction,
        UserConversationHistory,
        UserDiversity
    )


class AffectionRepository(BaseRepository[UserAffection]):
    """好感度 Repository"""

    def __init__(self, session):
        super().__init__(session, UserAffection)

    async def get_by_group_and_user(
        self,
        group_id: str,
        user_id: str
    ) -> Optional[UserAffection]:
        """
        根据群组和用户获取好感度

        Args:
            group_id: 群组 ID
            user_id: 用户 ID

        Returns:
            Optional[UserAffection]: 好感度对象
        """
        return await self.find_one(group_id=group_id, user_id=user_id)

    async def update_level(
        self,
        group_id: str,
        user_id: str,
        delta: int,
        max_affection: int = 100
    ) -> UserAffection:
        """
        更新好感度等级

        Args:
            group_id: 群组 ID
            user_id: 用户 ID
            delta: 好感度变化量
            max_affection: 最大好感度

        Returns:
            UserAffection: 更新后的好感度对象
        """
        affection = await self.get_by_group_and_user(group_id, user_id)

        if affection:
            # 更新现有记录
            affection.affection_level = min(
                max_affection,
                max(0, affection.affection_level + delta)
            )
            affection.updated_at = int(time.time())
            return await self.update(affection)
        else:
            # 创建新记录
            return await self.create(
                group_id=group_id,
                user_id=user_id,
                affection_level=max(0, delta),
                max_affection=max_affection,
                created_at=int(time.time()),
                updated_at=int(time.time())
            )

    async def get_total_affection(self, group_id: str) -> int:
        """
        获取群组总好感度

        Args:
            group_id: 群组 ID

        Returns:
            int: 总好感度
        """
        try:
            from sqlalchemy import func

            stmt = select(func.sum(UserAffection.affection_level)).where(
                UserAffection.group_id == group_id
            )

            result = await self.session.execute(stmt)
            return result.scalar() or 0

        except Exception as e:
            logger.error(f"[AffectionRepository] 获取总好感度失败: {e}")
            return 0


class DiversityRepository(BaseRepository[UserDiversity]):
    """用户多样性 Repository"""

    def __init__(self, session):
        super().__init__(session, UserDiversity)

    async def get_or_create(
        self,
        group_id: str,
        user_id: str
    ) -> UserDiversity:
        """
        获取或创建用户多样性记录

        Args:
            group_id: 群组 ID
            user_id: 用户 ID

        Returns:
            UserDiversity: 多样性对象
        """
        diversity = await self.find_one(group_id=group_id, user_id=user_id)

        if not diversity:
            diversity = await self.create(
                group_id=group_id,
                user_id=user_id,
                topic_diversity=0.5,
                emotion_diversity=0.5,
                last_topics="[]",
                last_emotions="[]",
                created_at=int(time.time()),
                updated_at=int(time.time())
            )

        return diversity
