"""
记忆系统相关的 Repository
"""
import time
from sqlalchemy import select, and_, or_
from typing import Optional, List
from astrbot.api import logger

from .base_repository import BaseRepository
try:
    from ..models.orm import Memory, MemoryEmbedding, MemorySummary
except ImportError:
    from models.orm import Memory, MemoryEmbedding, MemorySummary


class MemoryRepository(BaseRepository[Memory]):
    """记忆 Repository"""

    def __init__(self, session):
        super().__init__(session, Memory)

    async def create_memory(
        self,
        group_id: str,
        user_id: str,
        content: str,
        memory_type: str,
        importance: int = 5,
        tags: str = "[]",
        metadata: str = "{}"
    ) -> Optional[Memory]:
        """
        创建记忆

        Args:
            group_id: 群组 ID
            user_id: 用户 ID
            content: 记忆内容
            memory_type: 记忆类型
            importance: 重要性（0-10 整数）
            tags: 标签 JSON
            metadata: 元数据 JSON

        Returns:
            Optional[Memory]: 记忆对象，创建失败时为 None
        """
        importance = max(0, min(10, int(round(importance))))
        return await self.create(
            group_id=group_id,
            user_id=user_id,
            content=content,
            memory_type=memory_type,
            importance=importance,
            tags=tags,
            metadata_=metadata,
            access_count=0,
            last_accessed=int(time.time()),
            created_at=int(time.time())
        )

    async def get_by_type(
        self,
        group_id: str,
        memory_type: str,
        limit: int = 50
    ) -> List[Memory]:
        """
        根据类型获取记忆

        Args:
            group_id: 群组 ID
            memory_type: 记忆类型
            limit: 返回数量

        Returns:
            List[Memory]: 记忆列表
        """
        try:
            stmt = select(Memory).where(
                and_(
                    Memory.group_id == group_id,
                    Memory.memory_type == memory_type
                )
            ).order_by(
                Memory.importance.desc(),
                Memory.created_at.desc()
            ).limit(limit)

            result = await self.session.execute(stmt)
            return list(result.scalars().all())

        except Exception as e:
            logger.error(f"[MemoryRepository] 根据类型获取记忆失败: {e}")
            return []

    async def get_important_memories(
        self,
        group_id: str,
        threshold: int = 7,
        limit: int = 20
    ) -> List[Memory]:
        """
        获取重要记忆

        Args:
            group_id: 群组 ID
            threshold: 重要性阈值（0-10）
            limit: 返回数量

        Returns:
            List[Memory]: 记忆列表
        """
        try:
            stmt = select(Memory).where(
                and_(
                    Memory.group_id == group_id,
                    Memory.importance >= threshold
                )
            ).order_by(
                Memory.importance.desc(),
                Memory.last_accessed.desc()
            ).limit(limit)

            result = await self.session.execute(stmt)
            return list(result.scalars().all())

        except Exception as e:
            logger.error(f"[MemoryRepository] 获取重要记忆失败: {e}")
            return []

    async def update_access(self, memory_id: int) -> bool:
        """
        更新访问记录

        Args:
            memory_id: 记忆 ID

        Returns:
            bool: 是否更新成功
        """
        try:
            memory = await self.get_by_id(memory_id)
            if memory:
                memory.access_count += 1
                memory.last_accessed = int(time.time())
                await self.update(memory)
                return True
            return False

        except Exception as e:
            logger.error(f"[MemoryRepository] 更新访问记录失败: {e}")
            return False

    async def clean_old_memories(
        self,
        group_id: str,
        days: int = 30,
        importance_threshold: int = 3
    ) -> int:
        """
        清理旧记忆

        Args:
            group_id: 群组 ID
            days: 保留天数
            importance_threshold: 重要性阈值（0-10，低于此值的旧记忆会被删除）

        Returns:
            int: 删除的记录数
        """
        try:
            from sqlalchemy import delete

            cutoff_time = int(time.time()) - (days * 24 * 3600)

            stmt = delete(Memory).where(
                and_(
                    Memory.group_id == group_id,
                    Memory.created_at < cutoff_time,
                    Memory.importance < importance_threshold
                )
            )

            result = await self.session.execute(stmt)
            await self.session.commit()
            return result.rowcount

        except Exception as e:
            await self.session.rollback()
            logger.error(f"[MemoryRepository] 清理旧记忆失败: {e}")
            return 0
