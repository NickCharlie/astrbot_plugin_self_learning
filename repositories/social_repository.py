"""
社交关系系统相关的 Repository
"""
import time
from sqlalchemy import select, and_
from typing import Optional, List
from astrbot.api import logger

from .base_repository import BaseRepository
from ..models.orm import (
    UserSocialProfile,
    UserSocialRelationComponent,
    SocialRelationHistory
)


class SocialRelationComponentRepository(BaseRepository[UserSocialRelationComponent]):
    """社交关系组件 Repository"""

    def __init__(self, session):
        super().__init__(session, UserSocialRelationComponent)

    async def get_components(
        self,
        profile_id: int
    ) -> List[UserSocialRelationComponent]:
        """
        获取档案的所有关系组件

        Args:
            profile_id: 档案 ID

        Returns:
            List[UserSocialRelationComponent]: 组件列表
        """
        return await self.find_many(profile_id=profile_id)

    async def update_component(
        self,
        profile_id: int,
        component_name: str,
        value: float,
        weight: float = 1.0
    ) -> Optional[UserSocialRelationComponent]:
        """
        更新关系组件

        Args:
            profile_id: 档案 ID
            component_name: 组件名称
            value: 组件值
            weight: 权重

        Returns:
            Optional[UserSocialRelationComponent]: 组件对象
        """
        component = await self.find_one(
            profile_id=profile_id,
            component_name=component_name
        )

        if component:
            component.value = value
            component.weight = weight
            component.updated_at = int(time.time())
            return await self.update(component)
        else:
            return await self.create(
                profile_id=profile_id,
                component_name=component_name,
                value=value,
                weight=weight,
                created_at=int(time.time()),
                updated_at=int(time.time())
            )
