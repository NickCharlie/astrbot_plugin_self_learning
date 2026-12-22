"""
黑话与表达系统相关的 Repository
提供黑话使用频率、表达生成结果、自适应响应模板的数据访问方法
"""
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, and_, desc, func, or_
from typing import List, Optional, Dict, Any
from astrbot.api import logger
import time

from .base_repository import BaseRepository
try:
    from ..models.orm import (
        Jargon,
        JargonUsageFrequency,
        ExpressionPattern,
        ExpressionGenerationResult,
        AdaptiveResponseTemplate
    )
except ImportError:
    from models.orm import (
        Jargon,
        JargonUsageFrequency,
        ExpressionPattern,
        ExpressionGenerationResult,
        AdaptiveResponseTemplate
    )


class JargonUsageFrequencyRepository(BaseRepository[JargonUsageFrequency]):
    """黑话使用频率 Repository"""

    def __init__(self, session: AsyncSession):
        super().__init__(session, JargonUsageFrequency)

    async def get_by_jargon(
        self,
        jargon_id: int,
        group_id: str
    ) -> Optional[JargonUsageFrequency]:
        """
        根据黑话ID和群组ID获取使用频率记录

        Args:
            jargon_id: 黑话 ID
            group_id: 群组 ID

        Returns:
            Optional[JargonUsageFrequency]: 使用频率记录
        """
        try:
            stmt = select(JargonUsageFrequency).where(
                and_(
                    JargonUsageFrequency.jargon_id == jargon_id,
                    JargonUsageFrequency.group_id == group_id
                )
            )
            result = await self.session.execute(stmt)
            return result.scalar_one_or_none()

        except Exception as e:
            logger.error(f"[JargonUsageFrequencyRepository] 获取使用频率失败: {e}")
            return None
