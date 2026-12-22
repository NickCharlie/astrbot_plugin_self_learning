"""
人格系统相关的 Repository
提供人格多样性、属性权重、演化快照的数据访问方法
"""
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, and_, desc, func
from typing import List, Optional, Dict, Any
from astrbot.api import logger
import time

from .base_repository import BaseRepository
try:
    from ..models.orm import (
        PersonaDiversityScore,
        PersonaAttributeWeight,
        PersonaEvolutionSnapshot
    )
except ImportError:
    from models.orm import (
        PersonaDiversityScore,
        PersonaAttributeWeight,
        PersonaEvolutionSnapshot
    )


class PersonaAttributeWeightRepository(BaseRepository[PersonaAttributeWeight]):
    """人格属性权重 Repository"""

    def __init__(self, session: AsyncSession):
        super().__init__(session, PersonaAttributeWeight)

    async def save_attribute_weight(
        self,
        group_id: str,
        persona_id: str,
        attribute_name: str,
        weight: float,
        adjustment_reason: Optional[str] = None,
        updated_at: Optional[float] = None
    ) -> Optional[PersonaAttributeWeight]:
        """
        保存人格属性权重

        Args:
            group_id: 群组 ID
            persona_id: 人格 ID
            attribute_name: 属性名称
            weight: 权重值 (0-1)
            adjustment_reason: 调整原因
            updated_at: 更新时间戳

        Returns:
            Optional[PersonaAttributeWeight]: 创建的权重记录
        """
        try:
            if updated_at is None:
                updated_at = time.time()

            return await self.create(
                group_id=group_id,
                persona_id=persona_id,
                attribute_name=attribute_name,
                weight=weight,
                adjustment_reason=adjustment_reason,
                updated_at=updated_at
            )
        except Exception as e:
            logger.error(f"[PersonaAttributeWeightRepository] 保存属性权重失败: {e}")
            return None
