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

    async def save_usage_frequency(
        self,
        jargon_id: int,
        group_id: str,
        usage_count: int = 0,
        last_used_at: Optional[float] = None,
        success_rate: Optional[float] = None,
        context_types: Optional[str] = None
    ) -> Optional[JargonUsageFrequency]:
        """
        保存黑话使用频率

        Args:
            jargon_id: 黑话 ID
            group_id: 群组 ID
            usage_count: 使用次数
            last_used_at: 最后使用时间戳
            success_rate: 理解成功率
            context_types: 使用场景类型（JSON字符串）

        Returns:
            Optional[JargonUsageFrequency]: 创建的记录
        """
        try:
            if last_used_at is None:
                last_used_at = time.time()

            return await self.create(
                jargon_id=jargon_id,
                group_id=group_id,
                usage_count=usage_count,
                last_used_at=last_used_at,
                success_rate=success_rate,
                context_types=context_types
            )
        except Exception as e:
            logger.error(f"[JargonUsageFrequencyRepository] 保存使用频率失败: {e}")
            return None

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

    async def get_top_used_jargons(
        self,
        group_id: str,
        limit: int = 20
    ) -> List[JargonUsageFrequency]:
        """
        获取使用最频繁的黑话

        Args:
            group_id: 群组 ID
            limit: 最大返回数量

        Returns:
            List[JargonUsageFrequency]: 使用频率列表
        """
        try:
            stmt = select(JargonUsageFrequency).where(
                JargonUsageFrequency.group_id == group_id
            ).order_by(desc(JargonUsageFrequency.usage_count)).limit(limit)

            result = await self.session.execute(stmt)
            return list(result.scalars().all())

        except Exception as e:
            logger.error(f"[JargonUsageFrequencyRepository] 获取高频黑话失败: {e}")
            return []

    async def increment_usage_count(
        self,
        jargon_id: int,
        group_id: str,
        increment: int = 1,
        success: Optional[bool] = None
    ) -> bool:
        """
        增加黑话使用次数并更新成功率

        Args:
            jargon_id: 黑话 ID
            group_id: 群组 ID
            increment: 增量
            success: 本次使用是否成功（用于更新成功率）

        Returns:
            bool: 是否成功
        """
        try:
            usage_freq = await self.get_by_jargon(jargon_id, group_id)
            if not usage_freq:
                return False

            new_count = usage_freq.usage_count + increment
            update_data = {
                "usage_count": new_count,
                "last_used_at": time.time()
            }

            # 如果提供了成功标志，更新成功率
            if success is not None and usage_freq.success_rate is not None:
                # 简单的移动平均更新
                old_success = usage_freq.success_rate
                new_success_rate = (old_success * (new_count - increment) + (1.0 if success else 0.0)) / new_count
                update_data["success_rate"] = round(new_success_rate, 3)

            return await self.update(usage_freq.id, **update_data)

        except Exception as e:
            logger.error(f"[JargonUsageFrequencyRepository] 增加使用次数失败: {e}")
            return False

    async def get_usage_statistics(
        self,
        group_id: str
    ) -> Dict[str, Any]:
        """
        获取黑话使用统计

        Args:
            group_id: 群组 ID

        Returns:
            Dict[str, Any]: 统计数据
        """
        try:
            # 总记录数
            total_stmt = select(func.count()).select_from(JargonUsageFrequency).where(
                JargonUsageFrequency.group_id == group_id
            )
            total_result = await self.session.execute(total_stmt)
            total_jargons = total_result.scalar() or 0

            # 总使用次数
            total_usage_stmt = select(func.sum(JargonUsageFrequency.usage_count)).where(
                JargonUsageFrequency.group_id == group_id
            )
            total_usage_result = await self.session.execute(total_usage_stmt)
            total_usage = total_usage_result.scalar() or 0

            # 平均成功率
            avg_success_stmt = select(func.avg(JargonUsageFrequency.success_rate)).where(
                and_(
                    JargonUsageFrequency.group_id == group_id,
                    JargonUsageFrequency.success_rate.isnot(None)
                )
            )
            avg_success_result = await self.session.execute(avg_success_stmt)
            avg_success_rate = avg_success_result.scalar() or 0

            return {
                "total_jargons": total_jargons,
                "total_usage_count": int(total_usage),
                "avg_success_rate": round(float(avg_success_rate), 3),
                "avg_usage_per_jargon": round(float(total_usage) / total_jargons, 2) if total_jargons > 0 else 0.0
            }

        except Exception as e:
            logger.error(f"[JargonUsageFrequencyRepository] 获取统计信息失败: {e}")
            return {
                "total_jargons": 0,
                "total_usage_count": 0,
                "avg_success_rate": 0.0,
                "avg_usage_per_jargon": 0.0
            }
