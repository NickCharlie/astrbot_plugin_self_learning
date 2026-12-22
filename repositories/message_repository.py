"""
消息与对话相关的 Repository
提供对话上下文、主题聚类、质量指标、相似度缓存的数据访问方法
"""
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, and_, desc, func
from typing import List, Optional, Dict, Any, Tuple
from astrbot.api import logger
import time

from .base_repository import BaseRepository
try:
    from ..models.orm import (
        ConversationContext,
        ConversationTopicClustering,
        ConversationQualityMetrics,
        ContextSimilarityCache
    )
except ImportError:
    from models.orm import (
        ConversationContext,
        ConversationTopicClustering,
        ConversationQualityMetrics,
        ContextSimilarityCache
    )


class ConversationTopicClusteringRepository(BaseRepository[ConversationTopicClustering]):
    """对话主题聚类 Repository"""

    def __init__(self, session: AsyncSession):
        super().__init__(session, ConversationTopicClustering)

    async def get_cluster_by_id(
        self,
        group_id: str,
        cluster_id: str
    ) -> Optional[ConversationTopicClustering]:
        """
        根据聚类 ID 获取聚类

        Args:
            group_id: 群组 ID
            cluster_id: 聚类 ID

        Returns:
            Optional[ConversationTopicClustering]: 聚类记录
        """
        try:
            stmt = select(ConversationTopicClustering).where(
                and_(
                    ConversationTopicClustering.group_id == group_id,
                    ConversationTopicClustering.cluster_id == cluster_id
                )
            )
            result = await self.session.execute(stmt)
            return result.scalar_one_or_none()

        except Exception as e:
            logger.error(f"[ConversationTopicClusteringRepository] 获取聚类失败: {e}")
            return None
