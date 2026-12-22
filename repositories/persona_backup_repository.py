"""
人格备份 Repository — PersonaBackup 表的数据访问
"""
import time
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, desc, func, delete
from typing import List, Optional, Dict, Any

from astrbot.api import logger
from .base_repository import BaseRepository
try:
    from ..models.orm.psychological import PersonaBackup
except ImportError:
    from models.orm.psychological import PersonaBackup


class PersonaBackupRepository(BaseRepository[PersonaBackup]):
    """人格备份 Repository"""

    def __init__(self, session: AsyncSession):
        super().__init__(session, PersonaBackup)

    async def list_backups(
        self,
        group_id: Optional[str] = None,
        limit: int = 50,
        offset: int = 0
    ) -> List[PersonaBackup]:
        """
        列出所有备份（按时间倒序）

        Args:
            limit: 最大返回数量
            offset: 偏移量

        Returns:
            List[PersonaBackup]: 备份列表
        """
        try:
            stmt = select(PersonaBackup)
            if group_id:
                stmt = stmt.where(PersonaBackup.group_id == group_id)
            stmt = stmt.order_by(desc(PersonaBackup.timestamp)).offset(offset).limit(limit)
            result = await self.session.execute(stmt)
            return list(result.scalars().all())
        except Exception as e:
            logger.error(f"[PersonaBackupRepository] 列出备份失败: {e}")
            return []

    async def get_backup(self, backup_id: int) -> Optional[PersonaBackup]:
        """
        获取指定备份

        Args:
            backup_id: 备份 ID

        Returns:
            Optional[PersonaBackup]: 备份对象
        """
        return await self.get_by_id(backup_id)

    async def delete_backup(self, backup_id: int) -> bool:
        """
        删除指定备份

        Args:
            backup_id: 备份 ID

        Returns:
            bool: 是否成功
        """
        return await self.delete_by_id(backup_id)
