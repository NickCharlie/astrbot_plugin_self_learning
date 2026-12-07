"""
原始消息 Repository — RawMessage 表的数据访问
"""
import time
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, update, and_, desc, func, delete
from typing import List, Optional, Dict, Any

try:
    from ..utils.logging_utils import get_astrbot_logger
except ImportError:  # 以顶层包（utils.*）导入时退回绝对路径
    from utils.logging_utils import get_astrbot_logger

logger = get_astrbot_logger()
from .base_repository import BaseRepository
try:
    from ..models.orm.message import RawMessage
    from ..utils.learning_scope import normalize_chat_type
    from ..utils.text_utils import clean_db_text, truncate_for_db
except ImportError:
    from models.orm.message import RawMessage
    from utils.learning_scope import normalize_chat_type
    from utils.text_utils import clean_db_text, truncate_for_db


class RawMessageRepository(BaseRepository[RawMessage]):
    """原始消息 Repository"""

    def __init__(self, session: AsyncSession):
        super().__init__(session, RawMessage)

    async def save(self, message_data: Dict[str, Any]) -> Optional[RawMessage]:
        """
        保存一条原始消息

        Args:
            message_data: 消息字段字典，至少包含 sender_id, message, timestamp

        Returns:
            Optional[RawMessage]: 创建的记录
        """
        try:
            now = int(time.time())
            return await self.create(
                sender_id=clean_db_text(message_data.get('sender_id', '')),
                sender_name=clean_db_text(message_data.get('sender_name', '')),
                sender_qq=clean_db_text(message_data.get('sender_qq')) or None,
                message=truncate_for_db(message_data.get('message', '')),
                group_id=clean_db_text(message_data.get('group_id', '')),
                timestamp=message_data.get('timestamp', now),
                platform=clean_db_text(message_data.get('platform', '')),
                message_id=clean_db_text(message_data.get('message_id')),
                reply_to=clean_db_text(message_data.get('reply_to')),
                is_bot_target=message_data.get('is_bot_target') is True,
                is_style_context=message_data.get('is_style_context') is True,
                chat_type=normalize_chat_type(message_data.get('chat_type')),
                created_at=now,
                processed=False,
            )
        except Exception as e:
            logger.error(f"[RawMessageRepository] 保存原始消息失败: {e}")
            return None

    async def get_unprocessed(
        self,
        limit: int = 100,
        group_id: Optional[str] = None,
        excluded_sender_ids: Optional[List[str]] = None,
        excluded_group_ids: Optional[List[str]] = None,
    ) -> List[RawMessage]:
        """
        获取未处理的消息

        Args:
            limit: 最大返回数量
            group_id: 群组 ID（可选）
            excluded_sender_ids: 学习黑名单里的发送者 ID，取数时直接排除
            excluded_group_ids: 学习黑名单里的群组 ID，取数时直接排除
        Returns:
            List[RawMessage]: 未处理消息列表（按时间升序）
        """
        try:
            stmt = (
                select(RawMessage)
                .where(RawMessage.processed == False)  # noqa: E712
                .where(RawMessage.is_style_context.is_(False))
            )
            if group_id:
                stmt = stmt.where(RawMessage.group_id == group_id)
            stmt = self._apply_exclusions(
                stmt,
                excluded_sender_ids=excluded_sender_ids,
                excluded_group_ids=excluded_group_ids,
            )
            stmt = stmt.order_by(RawMessage.timestamp.asc(), RawMessage.id.asc()).limit(limit)
            result = await self.session.execute(stmt)
            return list(result.scalars().all())
        except Exception as e:
            logger.error(f"[RawMessageRepository] 获取未处理消息失败: {e}")
            return []

    async def get_unprocessed_by_group(
        self,
        group_id: str,
        limit: int = 100,
        excluded_sender_ids: Optional[List[str]] = None,
        excluded_group_ids: Optional[List[str]] = None,
    ) -> List[RawMessage]:
        """获取指定群组的未处理消息（按时间升序）。"""
        try:
            stmt = (
                select(RawMessage)
                .where(
                    RawMessage.processed == False,  # noqa: E712
                    RawMessage.group_id == group_id,
                    RawMessage.is_style_context.is_(False),
                )
            )
            stmt = self._apply_exclusions(
                stmt,
                excluded_sender_ids=excluded_sender_ids,
                excluded_group_ids=excluded_group_ids,
            )
            stmt = stmt.order_by(RawMessage.timestamp.asc(), RawMessage.id.asc()).limit(limit)
            result = await self.session.execute(stmt)
            return list(result.scalars().all())
        except Exception as e:
            logger.error(f"[RawMessageRepository] 获取群组未处理消息失败: {e}")
            return []

    async def mark_processed(self, message_id: int) -> bool:
        """
        将消息标记为已处理

        Args:
            message_id: 消息 ID

        Returns:
            bool: 是否成功
        """
        try:
            stmt = (
                update(RawMessage)
                .where(RawMessage.id == message_id)
                .values(processed=True)
            )
            await self.session.execute(stmt)
            await self.session.commit()
            return True
        except Exception as e:
            await self.session.rollback()
            logger.error(f"[RawMessageRepository] 标记消息已处理失败: {e}")
            return False

    async def mark_batch_processed(self, message_ids: List[int]) -> int:
        """
        批量标记消息为已处理

        Args:
            message_ids: 消息 ID 列表

        Returns:
            int: 成功标记的数量
        """
        if not message_ids:
            return 0
        try:
            stmt = (
                update(RawMessage)
                .where(RawMessage.id.in_(message_ids))
                .values(processed=True)
            )
            result = await self.session.execute(stmt)
            await self.session.commit()
            return result.rowcount
        except Exception as e:
            await self.session.rollback()
            logger.error(f"[RawMessageRepository] 批量标记已处理失败: {e}")
            return 0

    async def get_recent(
        self,
        group_id: Optional[str] = None,
        limit: int = 50,
        excluded_sender_ids: Optional[List[str]] = None,
        excluded_group_ids: Optional[List[str]] = None,
    ) -> List[RawMessage]:
        """
        获取最近的消息

        Args:
            group_id: 群组 ID（为 None 时不过滤）
            limit: 最大返回数量
            excluded_sender_ids: 学习黑名单里的发送者 ID，取数时直接排除
            excluded_group_ids: 学习黑名单里的群组 ID，取数时直接排除

        Returns:
            List[RawMessage]: 消息列表（按时间倒序）
        """
        try:
            stmt = select(RawMessage).where(RawMessage.is_style_context.is_(False))
            if group_id:
                stmt = stmt.where(RawMessage.group_id == group_id)
            stmt = self._apply_exclusions(
                stmt,
                excluded_sender_ids=excluded_sender_ids,
                excluded_group_ids=excluded_group_ids,
            )
            stmt = stmt.order_by(desc(RawMessage.timestamp), desc(RawMessage.id)).limit(limit)
            result = await self.session.execute(stmt)
            return list(result.scalars().all())
        except Exception as e:
            logger.error(f"[RawMessageRepository] 获取最近消息失败: {e}")
            return []

    async def get_by_timerange(
        self,
        group_id: str,
        start_ts: int,
        end_ts: int,
        limit: int = 500,
        excluded_sender_ids: Optional[List[str]] = None,
        excluded_group_ids: Optional[List[str]] = None,
    ) -> List[RawMessage]:
        """
        按时间范围获取消息

        Args:
            group_id: 群组 ID
            start_ts: 开始时间戳
            end_ts: 结束时间戳
            limit: 最大返回数量
            excluded_sender_ids: 学习黑名单里的发送者 ID，取数时直接排除
            excluded_group_ids: 学习黑名单里的群组 ID，取数时直接排除

        Returns:
            List[RawMessage]: 消息列表
        """
        try:
            stmt = (
                select(RawMessage)
                .where(and_(
                    RawMessage.group_id == group_id,
                    RawMessage.timestamp >= start_ts,
                    RawMessage.timestamp <= end_ts,
                    RawMessage.is_style_context.is_(False),
                ))
            )
            stmt = self._apply_exclusions(
                stmt,
                excluded_sender_ids=excluded_sender_ids,
                excluded_group_ids=excluded_group_ids,
            )
            stmt = stmt.order_by(RawMessage.timestamp.asc(), RawMessage.id.asc()).limit(limit)
            result = await self.session.execute(stmt)
            return list(result.scalars().all())
        except Exception as e:
            logger.error(f"[RawMessageRepository] 按时间范围获取消息失败: {e}")
            return []

    async def get_style_learning_messages(
        self, group_id: str, limit: int = 200,
        start_time: Optional[float] = None, end_time: Optional[float] = None,
    ) -> List[RawMessage]:
        """Return the latest complete style timeline, including context boundaries."""
        stmt = select(RawMessage).where(RawMessage.group_id == group_id)
        if start_time is not None:
            stmt = stmt.where(RawMessage.timestamp >= start_time)
        if end_time is not None:
            stmt = stmt.where(RawMessage.timestamp <= end_time)
        stmt = stmt.order_by(desc(RawMessage.timestamp), desc(RawMessage.id)).limit(limit)
        result = await self.session.execute(stmt)
        return list(reversed(result.scalars().all()))

    async def count_all(self, group_id: Optional[str] = None) -> int:
        """
        统计消息总数

        Args:
            group_id: 群组 ID（为 None 时统计全部）

        Returns:
            int: 消息数量
        """
        try:
            stmt = select(func.count()).select_from(RawMessage).where(
                RawMessage.is_style_context.is_(False)
            )
            if group_id:
                stmt = stmt.where(RawMessage.group_id == group_id)
            result = await self.session.execute(stmt)
            return result.scalar() or 0
        except Exception as e:
            logger.error(f"[RawMessageRepository] 统计消息失败: {e}")
            return 0

    async def delete_by_group(self, group_id: str) -> int:
        """
        删除指定群组的所有消息

        Args:
            group_id: 群组 ID

        Returns:
            int: 删除的行数
        """
        try:
            stmt = delete(RawMessage).where(RawMessage.group_id == group_id)
            result = await self.session.execute(stmt)
            await self.session.commit()
            return result.rowcount
        except Exception as e:
            await self.session.rollback()
            logger.error(f"[RawMessageRepository] 删除群组消息失败: {e}")
            return 0

    async def get_sender_statistics(
        self,
        group_id: str,
        limit: int = 20
    ) -> List[Dict[str, Any]]:
        """
        获取发送者统计信息

        Args:
            group_id: 群组 ID
            limit: 最大返回数量

        Returns:
            List[Dict]: [{"sender_id": ..., "count": ...}, ...]
        """
        try:
            stmt = (
                select(
                    RawMessage.sender_id,
                    RawMessage.sender_name,
                    func.count().label('count')
                )
                .where(RawMessage.group_id == group_id)
                .where(RawMessage.is_style_context.is_(False))
                .group_by(RawMessage.sender_id, RawMessage.sender_name)
                .order_by(desc('count'))
                .limit(limit)
            )
            result = await self.session.execute(stmt)
            return [
                {"sender_id": row.sender_id, "sender_name": row.sender_name or row.sender_id, "count": row.count}
                for row in result.fetchall()
            ]
        except Exception as e:
            logger.error(f"[RawMessageRepository] 获取发送者统计失败: {e}")
            return []
