"""
学习系统相关的 Repository
提供人格学习和风格学习的数据访问方法
"""
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, and_, desc, func
from typing import List, Optional, Dict, Any
from astrbot.api import logger

from .base_repository import BaseRepository
from ..models.orm import PersonaLearningReview, StyleLearningReview, LearningBatch, LearningSession


class StyleLearningReviewRepository(BaseRepository[StyleLearningReview]):
    """风格学习审核 Repository"""

    def __init__(self, session: AsyncSession):
        super().__init__(session, StyleLearningReview)

    async def get_statistics(self) -> Dict[str, Any]:
        """
        获取风格学习统计

        Returns:
            Dict[str, Any]: 统计数据，字段名与前端API期望一致
        """
        try:
            from datetime import datetime

            # 1. 统计不同学习类型数量 (unique_styles)
            unique_types_stmt = select(func.count(func.distinct(StyleLearningReview.type)))
            unique_types_result = await self.session.execute(unique_types_stmt)
            unique_styles = unique_types_result.scalar() or 0

            # 2. 计算平均置信度 (avg_confidence) - 暂时返回批准率
            total_stmt = select(func.count()).select_from(StyleLearningReview)
            total_result = await self.session.execute(total_stmt)
            total_patterns = total_result.scalar() or 0

            approved_stmt = select(func.count()).select_from(StyleLearningReview).where(
                StyleLearningReview.status == 'approved'
            )
            approved_result = await self.session.execute(approved_stmt)
            approved_patterns = approved_result.scalar() or 0

            # 平均置信度 = 批准率
            avg_confidence = round((approved_patterns / total_patterns * 100), 1) if total_patterns > 0 else 0.0

            # 3. 获取原始消息总数 (total_samples)
            # 从 style_learning_reviews 表获取累计的消息数量
            # 注意：这个字段可能不存在，需要根据实际情况调整
            total_samples = total_patterns # 暂时用总模式数代替

            # 4. 最后更新时间 (latest_update)
            # 使用 timestamp 而不是 updated_at，因为 timestamp 是数值类型
            last_update_stmt = select(func.max(StyleLearningReview.timestamp))
            last_update_result = await self.session.execute(last_update_stmt)
            latest_timestamp = last_update_result.scalar()

            # 转换 Unix 时间戳为可读格式
            latest_update = None
            if latest_timestamp:
                latest_update = datetime.fromtimestamp(latest_timestamp).strftime('%Y-%m-%d %H:%M:%S')

            return {
                "unique_styles": unique_styles,
                "avg_confidence": avg_confidence,
                "total_samples": total_samples,
                "latest_update": latest_update
            }

        except Exception as e:
            logger.error(f"[StyleLearningReviewRepository] 获取统计数据失败: {e}")
            return {
                "unique_styles": 0,
                "avg_confidence": 0.0,
                "total_samples": 0,
                "latest_update": None
            }
