"""
心理状态系统相关的 Repository
"""
import time
from sqlalchemy import select, and_
from typing import Optional, List
from astrbot.api import logger

from .base_repository import BaseRepository
try:
    from ..models.orm import (
        CompositePsychologicalState,
        PsychologicalStateComponent,
        PsychologicalStateHistory
    )
except ImportError:
    from models.orm import (
        CompositePsychologicalState,
        PsychologicalStateComponent,
        PsychologicalStateHistory
    )


class PsychologicalStateRepository(BaseRepository[CompositePsychologicalState]):
    """复合心理状态 Repository"""

    def __init__(self, session):
        super().__init__(session, CompositePsychologicalState)

    async def get_or_create(
        self,
        group_id: str,
        user_id: str
    ) -> CompositePsychologicalState:
        """
        获取或创建心理状态

        Args:
            group_id: 群组 ID
            user_id: 用户 ID

        Returns:
            CompositePsychologicalState: 心理状态对象
        """
        state = await self.find_one(group_id=group_id, user_id=user_id)

        if not state:
            state = await self.create(
                group_id=group_id,
                user_id=user_id,
                state_id=f"{group_id}:{user_id}",
                overall_state="neutral",
                state_intensity=0.5,
                last_transition_time=int(time.time()),
                created_at=int(time.time()),
                last_updated=int(time.time())
            )

        return state

class PsychologicalComponentRepository(BaseRepository[PsychologicalStateComponent]):
    """心理状态组件 Repository"""

    def __init__(self, session):
        super().__init__(session, PsychologicalStateComponent)

    async def get_components(
        self,
        state_id: int
    ) -> List[PsychologicalStateComponent]:
        """
        获取状态的所有组件

        Args:
            state_id: 复合心理状态记录的主键 ID

        Returns:
            List[PsychologicalStateComponent]: 组件列表
        """
        return await self.find_many(composite_state_id=state_id)

    async def update_component(
        self,
        state_id: int,
        component_name: str,
        value: float,
        threshold: float = None,
        group_id: str = "",
        state_id_str: str = ""
    ) -> Optional[PsychologicalStateComponent]:
        """
        更新组件值

        Args:
            state_id: 复合心理状态记录的主键 ID
            component_name: 组件类别名称(category)
            value: 组件值
            threshold: 阈值
            group_id: 群组 ID (创建新组件时使用)
            state_id_str: 状态标识符 (创建新组件时使用)

        Returns:
            Optional[PsychologicalStateComponent]: 组件对象
        """
        component = await self.find_one(
            composite_state_id=state_id,
            category=component_name
        )

        if component:
            component.value = value
            if threshold is not None:
                component.threshold = threshold
            return await self.update(component)
        else:
            now = int(time.time())
            return await self.create(
                composite_state_id=state_id,
                group_id=group_id,
                state_id=state_id_str or f"{group_id}:{component_name}",
                category=component_name,
                state_type=component_name,
                value=value,
                threshold=threshold or 0.3,
                start_time=now,
            )


class PsychologicalHistoryRepository(BaseRepository[PsychologicalStateHistory]):
    """心理状态历史 Repository"""

    def __init__(self, session):
        super().__init__(session, PsychologicalStateHistory)

    async def add_history(
        self,
        state_id: int,
        from_state: str,
        to_state: str,
        trigger_event: str = None,
        intensity_change: float = 0.0,
        group_id: str = "",
        category: str = ""
    ) -> Optional[PsychologicalStateHistory]:
        """
        添加历史记录

        Args:
            state_id: 状态 ID
            from_state: 起始状态
            to_state: 结束状态
            trigger_event: 触发事件
            intensity_change: 强度变化
            group_id: 群组 ID
            category: 状态类别

        Returns:
            Optional[PsychologicalStateHistory]: 历史记录
        """
        return await self.create(
            group_id=group_id,
            state_id=str(state_id),
            category=category or "unknown",
            old_state_type=from_state,
            new_state_type=to_state or "",
            old_value=0.0,
            new_value=intensity_change,
            change_reason=trigger_event,
            timestamp=int(time.time())
        )
