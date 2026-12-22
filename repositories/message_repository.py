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

    async def save_cluster(
        self,
        group_id: str,
        cluster_id: str,
        topic_keywords: str,
        message_count: int = 0,
        representative_messages: Optional[str] = None,
        cluster_center: Optional[bytes] = None
    ) -> Optional[ConversationTopicClustering]:
        """
        保存主题聚类

        Args:
            group_id: 群组 ID
            cluster_id: 聚类 ID
            topic_keywords: 主题关键词（JSON字符串）
            message_count: 消息数量
            representative_messages: 代表性消息（JSON字符串）
            cluster_center: 聚类中心向量

        Returns:
            Optional[ConversationTopicClustering]: 创建的聚类记录
        """
        try:
            return await self.create(
                group_id=group_id,
                cluster_id=cluster_id,
                topic_keywords=topic_keywords,
                message_count=message_count,
                representative_messages=representative_messages,
                cluster_center=cluster_center
            )
        except Exception as e:
            logger.error(f"[ConversationTopicClusteringRepository] 保存主题聚类失败: {e}")
            return None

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

    async def get_all_clusters(
        self,
        group_id: str,
        order_by_message_count: bool = True,
        limit: int = 100
    ) -> List[ConversationTopicClustering]:
        """
        获取所有主题聚类

        Args:
            group_id: 群组 ID
            order_by_message_count: 是否按消息数量排序
            limit: 最大返回数量

        Returns:
            List[ConversationTopicClustering]: 聚类列表
        """
        try:
            stmt = select(ConversationTopicClustering).where(
                ConversationTopicClustering.group_id == group_id
            )

            if order_by_message_count:
                stmt = stmt.order_by(desc(ConversationTopicClustering.message_count))

            stmt = stmt.limit(limit)

            result = await self.session.execute(stmt)
            return list(result.scalars().all())

        except Exception as e:
            logger.error(f"[ConversationTopicClusteringRepository] 获取聚类列表失败: {e}")
            return []

    async def update_cluster(
        self,
        group_id: str,
        cluster_id: str,
        topic_keywords: Optional[str] = None,
        message_count: Optional[int] = None,
        representative_messages: Optional[str] = None,
        cluster_center: Optional[bytes] = None
    ) -> bool:
        """
        更新主题聚类

        Args:
            group_id: 群组 ID
            cluster_id: 聚类 ID
            topic_keywords: 新的主题关键词
            message_count: 新的消息数量
            representative_messages: 新的代表性消息
            cluster_center: 新的聚类中心向量

        Returns:
            bool: 是否成功
        """
        try:
            cluster = await self.get_cluster_by_id(group_id, cluster_id)
            if not cluster:
                return False

            update_data = {}
            if topic_keywords is not None:
                update_data["topic_keywords"] = topic_keywords
            if message_count is not None:
                update_data["message_count"] = message_count
            if representative_messages is not None:
                update_data["representative_messages"] = representative_messages
            if cluster_center is not None:
                update_data["cluster_center"] = cluster_center

            if update_data:
                return await self.update(cluster.id, **update_data)
            return True

        except Exception as e:
            logger.error(f"[ConversationTopicClusteringRepository] 更新聚类失败: {e}")
            return False

    async def increment_message_count(
        self,
        group_id: str,
        cluster_id: str,
        increment: int = 1
    ) -> bool:
        """
        增加聚类的消息计数

        Args:
            group_id: 群组 ID
            cluster_id: 聚类 ID
            increment: 增量

        Returns:
            bool: 是否成功
        """
        try:
            cluster = await self.get_cluster_by_id(group_id, cluster_id)
            if not cluster:
                return False

            new_count = cluster.message_count + increment
            return await self.update(cluster.id, message_count=new_count)

        except Exception as e:
            logger.error(f"[ConversationTopicClusteringRepository] 增加消息计数失败: {e}")
            return False

    async def get_cluster_statistics(
        self,
        group_id: str
    ) -> Dict[str, Any]:
        """
        获取聚类统计信息

        Args:
            group_id: 群组 ID

        Returns:
            Dict[str, Any]: 统计数据
        """
        try:
            # 总聚类数
            total_stmt = select(func.count()).select_from(ConversationTopicClustering).where(
                ConversationTopicClustering.group_id == group_id
            )
            total_result = await self.session.execute(total_stmt)
            total_clusters = total_result.scalar() or 0

            # 总消息数
            total_msg_stmt = select(func.sum(ConversationTopicClustering.message_count)).where(
                ConversationTopicClustering.group_id == group_id
            )
            total_msg_result = await self.session.execute(total_msg_stmt)
            total_messages = total_msg_result.scalar() or 0

            # 平均每个聚类的消息数
            avg_msg_stmt = select(func.avg(ConversationTopicClustering.message_count)).where(
                ConversationTopicClustering.group_id == group_id
            )
            avg_msg_result = await self.session.execute(avg_msg_stmt)
            avg_messages = avg_msg_result.scalar() or 0

            return {
                "total_clusters": total_clusters,
                "total_messages": int(total_messages),
                "avg_messages_per_cluster": round(float(avg_messages), 2)
            }

        except Exception as e:
            logger.error(f"[ConversationTopicClusteringRepository] 获取统计信息失败: {e}")
            return {
                "total_clusters": 0,
                "total_messages": 0,
                "avg_messages_per_cluster": 0.0
            }
