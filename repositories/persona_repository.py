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

    async def get_attribute_weights(
        self,
        group_id: str,
        persona_id: str,
        attribute_name: Optional[str] = None,
        limit: int = 50
    ) -> List[PersonaAttributeWeight]:
        """
        获取人格属性权重列表

        Args:
            group_id: 群组 ID
            persona_id: 人格 ID
            attribute_name: 属性名称过滤（可选）
            limit: 最大返回数量

        Returns:
            List[PersonaAttributeWeight]: 权重列表
        """
        try:
            stmt = select(PersonaAttributeWeight).where(
                and_(
                    PersonaAttributeWeight.group_id == group_id,
                    PersonaAttributeWeight.persona_id == persona_id
                )
            )

            if attribute_name:
                stmt = stmt.where(PersonaAttributeWeight.attribute_name == attribute_name)

            stmt = stmt.order_by(
                desc(PersonaAttributeWeight.updated_at)
            ).limit(limit)

            result = await self.session.execute(stmt)
            return list(result.scalars().all())

        except Exception as e:
            logger.error(f"[PersonaAttributeWeightRepository] 获取属性权重列表失败: {e}")
            return []

    async def get_latest_weights(
        self,
        group_id: str,
        persona_id: str
    ) -> Dict[str, float]:
        """
        获取各属性的最新权重

        Args:
            group_id: 群组 ID
            persona_id: 人格 ID

        Returns:
            Dict[str, float]: {属性名: 最新权重}
        """
        try:
            stmt = select(
                PersonaAttributeWeight.attribute_name,
                PersonaAttributeWeight.weight,
                PersonaAttributeWeight.updated_at
            ).where(
                and_(
                    PersonaAttributeWeight.group_id == group_id,
                    PersonaAttributeWeight.persona_id == persona_id
                )
            ).order_by(desc(PersonaAttributeWeight.updated_at))

            result = await self.session.execute(stmt)
            rows = result.fetchall()

            # 按属性名去重，保留最新的
            attribute_weights = {}
            for attr_name, weight, _ in rows:
                if attr_name not in attribute_weights:
                    attribute_weights[attr_name] = weight

            return attribute_weights

        except Exception as e:
            logger.error(f"[PersonaAttributeWeightRepository] 获取最新属性权重失败: {e}")
            return {}

    async def update_attribute_weight(
        self,
        group_id: str,
        persona_id: str,
        attribute_name: str,
        new_weight: float,
        adjustment_reason: Optional[str] = None
    ) -> bool:
        """
        更新属性权重（通过插入新记录）

        Args:
            group_id: 群组 ID
            persona_id: 人格 ID
            attribute_name: 属性名称
            new_weight: 新权重值
            adjustment_reason: 调整原因

        Returns:
            bool: 是否成功
        """
        try:
            weight_record = await self.save_attribute_weight(
                group_id=group_id,
                persona_id=persona_id,
                attribute_name=attribute_name,
                weight=new_weight,
                adjustment_reason=adjustment_reason
            )
            return weight_record is not None

        except Exception as e:
            logger.error(f"[PersonaAttributeWeightRepository] 更新属性权重失败: {e}")
            return False
