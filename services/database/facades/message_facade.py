"""
消息 Facade — 原始消息、筛选消息、Bot消息的业务入口
"""
import time
from typing import Dict, List, Optional, Any


from ._base import BaseFacade
from sqlalchemy import and_, desc, distinct, func, or_, select
try:
    from ....repositories.raw_message_repository import RawMessageRepository
    from ....repositories.filtered_message_repository import FilteredMessageRepository
    from ....repositories.bot_message_repository import BotMessageRepository
    from ....models.orm.memory import Memory
    from ....models.orm.message import BotMessage, FilteredMessage, RawMessage
    from ....models.orm.social_relation import SocialRelation
    from ....utils.text_utils import clean_db_text
    from ....utils.learning_scope import (
        mark_style_context_messages, mask_blacklisted_messages, normalize_chat_type,
    )
except ImportError:
    from models.orm.memory import Memory
    from repositories.raw_message_repository import RawMessageRepository
    from repositories.filtered_message_repository import FilteredMessageRepository
    from repositories.bot_message_repository import BotMessageRepository
    from models.orm.message import BotMessage, FilteredMessage, RawMessage
    from models.orm.social_relation import SocialRelation
    from utils.text_utils import clean_db_text
    from utils.learning_scope import (
        mark_style_context_messages, mask_blacklisted_messages, normalize_chat_type,
    )


class MessageFacade(BaseFacade):
    """消息管理 Facade"""

    # ---- 原始消息 ----

    async def save_raw_message(self, message_data) -> int:
        """保存原始消息

        Args:
            message_data: 消息数据（对象或字典）

        Returns:
            int: 消息 ID（失败返回 0）
        """
        try:
            async with self.get_session() as session:

                if hasattr(message_data, '__dict__'):
                    data = message_data.__dict__
                else:
                    data = message_data

                raw_msg = RawMessage(
                    sender_id=clean_db_text(str(data.get('sender_id', ''))),
                    sender_name=clean_db_text(data.get('sender_name', '')),
                    sender_qq=clean_db_text(data.get('sender_qq')) or None,
                    message=clean_db_text(data.get('message', '')),
                    group_id=clean_db_text(str(data.get('group_id', ''))),
                    timestamp=int(data.get('timestamp', time.time())),
                    platform=clean_db_text(data.get('platform', '')),
                    message_id=clean_db_text(data.get('message_id')),
                    reply_to=clean_db_text(data.get('reply_to')),
                    is_bot_target=data.get('is_bot_target') is True,
                    is_style_context=data.get('is_style_context') is True,
                    chat_type=normalize_chat_type(data.get('chat_type')),
                    created_at=int(time.time()),
                    processed=False,
                )
                session.add(raw_msg)
                await session.commit()
                await session.refresh(raw_msg)
                return raw_msg.id
        except Exception as e:
            self._logger.error(f"[MessageFacade] 保存原始消息失败: {e}")
            return 0

    async def save_manual_memory(
        self,
        group_id: str,
        user_id: str,
        content: str,
        memory_type: str = "manual_remember",
        importance: int = 9,
    ) -> int:
        """保存手动 remember 记忆。"""
        try:
            async with self.get_session() as session:
                now = int(time.time())
                record = Memory(
                    group_id=group_id,
                    user_id=user_id,
                    content=content,
                    importance=importance,
                    memory_type=memory_type,
                    created_at=now,
                    last_accessed=now,
                    access_count=0,
                )
                session.add(record)
                await session.commit()
                await session.refresh(record)
                return record.id
        except Exception as e:
            self._logger.error(f"[MessageFacade] 保存手动记忆失败: {e}")
            return 0

    async def get_recent_raw_messages(
        self, group_id: str, limit: int = 200
    ) -> List[Dict[str, Any]]:
        """获取最近的原始消息（已按学习黑名单排除发送者与群组）"""
        blocked_senders, blocked_groups = self._learning_blacklist_exclusions()
        try:
            async with self.get_session() as session:
                repo = RawMessageRepository(session)
                messages = await repo.get_recent(
                    group_id=group_id,
                    limit=limit,
                    excluded_sender_ids=blocked_senders,
                    excluded_group_ids=blocked_groups,
                )
                return [
                    {
                        'id': msg.id, 'sender_id': msg.sender_id,
                        'sender_name': msg.sender_name, 'sender_qq': msg.sender_qq,
                        'message': msg.message,
                        'group_id': msg.group_id, 'timestamp': msg.timestamp,
                        'platform': msg.platform, 'message_id': msg.message_id,
                        'reply_to': msg.reply_to, 'created_at': msg.created_at,
                        'is_bot_target': msg.is_bot_target,
                        'is_style_context': msg.is_style_context,
                        'chat_type': msg.chat_type,
                        'processed': msg.processed,
                    }
                    for msg in messages
                ]
        except Exception as e:
            self._logger.error(f"[MessageFacade] 获取最近原始消息失败: {e}")
            raise RuntimeError(f"无法获取群组 {group_id} 的最近原始消息: {e}") from e

    async def get_unprocessed_messages(
        self, limit: Optional[int] = None, group_id: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        """获取未处理的原始消息（已按学习黑名单排除发送者与群组）

        学习批次就从这条链路取数（issue #284）：黑名单必须在这里也生效，
        否则入站后已写入的 raw_messages 会持续被风格学习消费。
        """
        blocked_senders, blocked_groups = self._learning_blacklist_exclusions()
        try:
            async with self.get_session() as session:
                repo = RawMessageRepository(session)
                messages = await repo.get_unprocessed(
                    limit=limit or 100,
                    group_id=group_id,
                    excluded_sender_ids=blocked_senders,
                    excluded_group_ids=blocked_groups,
                )
                return [
                    {
                        'id': msg.id, 'sender_id': msg.sender_id,
                        'sender_name': msg.sender_name, 'sender_qq': msg.sender_qq,
                        'message': msg.message,
                        'group_id': msg.group_id, 'platform': msg.platform,
                        'timestamp': msg.timestamp,
                        'message_id': msg.message_id, 'reply_to': msg.reply_to,
                        'is_bot_target': msg.is_bot_target,
                        'is_style_context': msg.is_style_context,
                        'chat_type': msg.chat_type,
                    }
                    for msg in messages
                ]
        except Exception as e:
            self._logger.error(f"[MessageFacade] 获取未处理消息失败: {e}")
            raise RuntimeError(f"获取未处理消息失败: {e}") from e

    async def get_style_learning_messages(
        self, group_id: str, limit: int = 200,
        start_time: Optional[float] = None, end_time: Optional[float] = None,
    ) -> List[Dict[str, Any]]:
        """Read human context without removing excluded turns from the timeline."""
        _, blocked_groups = self._learning_blacklist_exclusions()
        if str(group_id) in blocked_groups:
            return []
        async with self.get_session() as session:
            messages = await RawMessageRepository(session).get_style_learning_messages(
                group_id, limit, start_time, end_time,
            )
            # The stored flag isolates ordinary learning; response eligibility
            # in this dedicated timeline follows the current target selection.
            rows = [
                {**self._row_to_dict(message), "is_style_context": False}
                for message in messages
            ]
        rows = mark_style_context_messages(
            rows, getattr(self.config, "target_qq_list", []), group_id=group_id,
        )
        return mask_blacklisted_messages(
            rows, getattr(self.config, "target_blacklist", []), group_id=group_id,
        )

    async def mark_messages_processed(self, message_ids: List[int]) -> bool:
        """批量标记消息为已处理"""
        if not message_ids:
            return True
        try:
            async with self.get_session() as session:
                repo = RawMessageRepository(session)
                count = await repo.mark_batch_processed(message_ids)
                return count > 0
        except Exception as e:
            self._logger.error(f"[MessageFacade] 标记已处理失败: {e}")
            return False

    async def get_messages_by_timerange(
        self, group_id: str, start_time: int, end_time: int, limit: int = 500
    ) -> List[Dict[str, Any]]:
        """按时间范围获取消息"""
        return await self.get_messages_by_group_and_timerange(
            group_id, start_time, end_time, limit
        )

    async def get_messages_by_group_and_timerange(
        self, group_id: str, start_time: int, end_time: int, limit: int = 500
    ) -> List[Dict[str, Any]]:
        """按群组和时间范围获取消息（已按学习黑名单排除发送者与群组）"""
        blocked_senders, blocked_groups = self._learning_blacklist_exclusions()
        try:
            async with self.get_session() as session:
                repo = RawMessageRepository(session)
                messages = await repo.get_by_timerange(
                    group_id,
                    start_time,
                    end_time,
                    limit,
                    excluded_sender_ids=blocked_senders,
                    excluded_group_ids=blocked_groups,
                )
                return [
                    {
                        'id': msg.id, 'sender_id': msg.sender_id,
                        'sender_name': msg.sender_name, 'message': msg.message,
                        'group_id': msg.group_id, 'timestamp': msg.timestamp,
                    }
                    for msg in messages
                ]
        except Exception as e:
            self._logger.error(f"[MessageFacade] 按时间范围获取消息失败: {e}")
            return []

    async def get_messages_for_replay(
        self, group_id: str, days: int = 30, limit: int = 100
    ) -> List[Dict[str, Any]]:
        """获取用于记忆重放的消息（已按学习黑名单排除发送者与群组）"""
        blocked_senders, blocked_groups = self._learning_blacklist_exclusions()
        try:
            async with self.get_session() as session:

                cutoff_time = time.time() - (days * 24 * 3600)
                conditions = [
                    RawMessage.group_id == group_id,
                    RawMessage.timestamp > cutoff_time,
                    RawMessage.processed == True,  # noqa: E712
                    RawMessage.is_style_context.is_(False),
                ]
                if blocked_senders:
                    conditions.append(
                        or_(RawMessage.sender_id.is_(None), RawMessage.sender_id.notin_(blocked_senders))
                    )
                if blocked_groups:
                    conditions.append(
                        or_(RawMessage.group_id.is_(None), RawMessage.group_id.notin_(blocked_groups))
                    )
                stmt = (
                    select(RawMessage)
                    .where(and_(*conditions))
                    .order_by(desc(RawMessage.timestamp))
                    .limit(limit)
                )
                result = await session.execute(stmt)
                return [
                    {
                        'message_id': msg.id, 'message': msg.message,
                        'sender_id': msg.sender_id, 'group_id': msg.group_id,
                        'timestamp': msg.timestamp,
                    }
                    for msg in result.scalars().all()
                ]
        except Exception as e:
            self._logger.error(f"[MessageFacade] 获取记忆重放消息失败: {e}")
            return []

    # ---- 筛选消息 ----

    async def get_recent_filtered_messages(
        self, group_id: str, limit: int = 20
    ) -> List[Dict[str, Any]]:
        """获取最近的筛选消息（已按学习黑名单排除发送者与群组）"""
        blocked_senders, blocked_groups = self._learning_blacklist_exclusions()
        try:
            async with self.get_session() as session:
                repo = FilteredMessageRepository(session)
                messages = await repo.get_recent(
                    group_id=group_id,
                    limit=limit,
                    excluded_sender_ids=blocked_senders,
                    excluded_group_ids=blocked_groups,
                )
                return [
                    {
                        'id': msg.id, 'raw_message_id': msg.raw_message_id,
                        'message': msg.message, 'sender_id': msg.sender_id,
                        'group_id': msg.group_id, 'timestamp': msg.timestamp,
                        'confidence': msg.confidence, 'quality_scores': msg.quality_scores,
                        'filter_reason': msg.filter_reason, 'created_at': msg.created_at,
                        'processed': msg.processed,
                    }
                    for msg in messages
                ]
        except Exception as e:
            self._logger.error(f"[MessageFacade] 获取筛选消息失败: {e}")
            raise RuntimeError(f"无法获取群组 {group_id} 的最近筛选消息: {e}") from e

    async def get_filtered_messages_for_learning(
        self, limit: int = 20
    ) -> List[Dict[str, Any]]:
        """获取待学习的筛选消息（已按学习黑名单排除发送者与群组）"""
        blocked_senders, blocked_groups = self._learning_blacklist_exclusions()
        try:
            async with self.get_session() as session:
                repo = FilteredMessageRepository(session)
                messages = await repo.get_for_learning(
                    limit=limit,
                    excluded_sender_ids=blocked_senders,
                    excluded_group_ids=blocked_groups,
                )
                return [
                    {
                        'id': msg.id, 'message': msg.message,
                        'sender_id': msg.sender_id, 'group_id': msg.group_id,
                        'timestamp': msg.timestamp, 'confidence': msg.confidence,
                    }
                    for msg in messages
                ]
        except Exception as e:
            self._logger.error(f"[MessageFacade] 获取待学习筛选消息失败: {e}")
            return []

    async def add_filtered_message(self, filtered_data: Dict[str, Any]) -> int:
        """添加筛选后的消息"""
        try:
            async with self.get_session() as session:
                repo = FilteredMessageRepository(session)
                msg = await repo.add(filtered_data)
                return msg.id if msg else 0
        except Exception as e:
            self._logger.error(f"[MessageFacade] 添加筛选消息失败: {e}")
            return 0

    # ---- Bot 消息 ----

    async def save_bot_message(
        self, group_id: str, message: str, timestamp: int = None
    ) -> bool:
        """保存 Bot 消息"""
        try:
            async with self.get_session() as session:
                repo = BotMessageRepository(session)
                result = await repo.save({
                    'group_id': group_id,
                    'message': message,
                    'timestamp': timestamp or int(time.time()),
                })
                return result is not None
        except Exception as e:
            self._logger.error(f"[MessageFacade] 保存 Bot 消息失败: {e}")
            return False

    async def get_recent_bot_responses(
        self, group_id: str, limit: int = 10
    ) -> List[str]:
        """获取最近的 Bot 回复（仅文本）"""
        try:
            async with self.get_session() as session:
                repo = BotMessageRepository(session)
                messages = await repo.get_recent_responses(group_id, limit)
                return [msg.message for msg in messages]
        except Exception as e:
            self._logger.error(f"[MessageFacade] 获取 Bot 回复失败: {e}")
            return []

    # ---- 统计 ----

    async def get_message_statistics(
        self, group_id: str = None
    ) -> Dict[str, Any]:
        """获取消息统计信息"""
        if not group_id:
            return await self.get_messages_statistics()

        try:
            async with self.get_session() as session:

                total_stmt = select(func.count()).select_from(RawMessage).where(
                    RawMessage.group_id == group_id,
                    RawMessage.is_style_context.is_(False),
                )
                total = (await session.execute(total_stmt)).scalar() or 0

                unprocessed_stmt = select(func.count()).select_from(RawMessage).where(
                    RawMessage.group_id == group_id,
                    RawMessage.processed.is_(False),
                    RawMessage.is_style_context.is_(False),
                )
                unprocessed = (await session.execute(unprocessed_stmt)).scalar() or 0

                filtered_stmt = select(func.count()).select_from(FilteredMessage).where(
                    FilteredMessage.group_id == group_id
                )
                filtered = (await session.execute(filtered_stmt)).scalar() or 0

                return {
                    'total_messages': total,
                    'unprocessed_messages': unprocessed,
                    'filtered_messages': filtered,
                    'raw_messages': total,
                    'group_id': group_id,
                }
        except Exception as e:
            self._logger.error(f"[MessageFacade] 获取消息统计失败: {e}")
            return {
                'total_messages': 0, 'unprocessed_messages': 0,
                'filtered_messages': 0, 'raw_messages': 0, 'group_id': group_id,
            }

    async def get_messages_statistics(self) -> Dict[str, Any]:
        """获取全局消息统计"""
        try:
            async with self.get_session() as session:

                raw_count = (await session.execute(
                    select(func.count()).select_from(RawMessage).where(RawMessage.is_style_context.is_(False))
                )).scalar() or 0
                filtered_count = (await session.execute(
                    select(func.count()).select_from(FilteredMessage)
                )).scalar() or 0
                bot_count = (await session.execute(
                    select(func.count()).select_from(BotMessage)
                )).scalar() or 0

                return {
                    'total_messages': raw_count,
                    'raw_messages': raw_count,
                    'filtered_messages': filtered_count,
                    'bot_messages': bot_count,
                }
        except Exception as e:
            self._logger.error(f"[MessageFacade] 获取全局统计失败: {e}")
            return {
                'total_messages': 0, 'raw_messages': 0,
                'filtered_messages': 0, 'bot_messages': 0,
            }

    async def get_group_messages_statistics(
        self, group_id: str
    ) -> Dict[str, Any]:
        """获取群组消息统计"""
        return await self.get_message_statistics(group_id)

    async def get_group_user_statistics(
        self, group_id: str
    ) -> Dict[str, Dict[str, Any]]:
        """获取群组用户消息统计"""
        try:
            async with self.get_session() as session:
                repo = RawMessageRepository(session)
                stats = await repo.get_sender_statistics(group_id, limit=50)
                return {
                    s['sender_id']: {
                        'message_count': s['count'],
                        'sender_name': s.get('sender_name', s['sender_id']),
                    }
                    for s in stats
                }
        except Exception as e:
            self._logger.error(f"[MessageFacade] 获取用户统计失败: {e}")
            return {}

    async def get_groups_for_social_analysis(self) -> List[Dict[str, Any]]:
        """获取有消息记录的群组列表（用于社交分析）

        返回每个群组的消息数、成员数和社交关系数，供 SocialService 消费。
        使用两个独立查询避免 LEFT JOIN 子查询的兼容性问题。
        """
        try:
            async with self.get_session() as session:

                # 查询 1: 从 RawMessage 获取群组列表、消息数、成员数
                msg_stmt = (
                    select(
                        RawMessage.group_id,
                        func.count().label('message_count'),
                        func.count(distinct(RawMessage.sender_id)).label('member_count'),
                    )
                    .where(RawMessage.is_style_context.is_(False))
                    .group_by(RawMessage.group_id)
                    .order_by(func.count().desc())
                )
                msg_result = await session.execute(msg_stmt)
                groups = []
                for row in msg_result.fetchall():
                    groups.append({
                        'group_id': row.group_id,
                        'message_count': row.message_count,
                        'member_count': row.member_count,
                        'relation_count': 0,
                    })

                # 查询 2: 从 SocialRelation 获取每个群组的关系数（可选）
                if groups:
                    try:
                        rel_stmt = (
                            select(
                                SocialRelation.group_id,
                                func.count().label('relation_count'),
                            )
                            .group_by(SocialRelation.group_id)
                        )
                        rel_result = await session.execute(rel_stmt)
                        rel_map = {
                            row.group_id: row.relation_count
                            for row in rel_result.fetchall()
                        }
                        for g in groups:
                            g['relation_count'] = rel_map.get(g['group_id'], 0)
                    except Exception as rel_err:
                        self._logger.debug(
                            f"[MessageFacade] 获取社交关系计数失败（不影响群组列表）: {rel_err}"
                        )

                return groups
        except Exception as e:
            self._logger.error(f"[MessageFacade] 获取分析群组列表失败: {e}")
            return []
