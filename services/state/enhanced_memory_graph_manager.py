"""
记忆图管理器 (增强版)
使用 CacheManager、Repository 和 TaskScheduler，与现有接口兼容。
基于 NetworkX 图结构实现概念关联和智能记忆融合。
"""
import time
import json
import math
from typing import Dict, List, Optional, Tuple, Any
from datetime import datetime
from dataclasses import dataclass, asdict
from collections import Counter

try:
    import networkx as nx
except ImportError:
    nx = None  # type: ignore[assignment]

try:
    from ...utils.logging_utils import get_astrbot_logger
except ImportError:  # 以顶层包（utils.*）导入时退回绝对路径
    from utils.logging_utils import get_astrbot_logger

logger = get_astrbot_logger()

from ...core.interfaces import MessageData
from ...core.framework_llm_adapter import FrameworkLLMAdapter
from ...config import PluginConfig
from ...utils.cache_manager import get_cache_manager, async_cached
from ...utils.task_scheduler import get_task_scheduler

# 导入 Repository
from ...repositories import (
    MemoryRepository,
    MemoryEmbeddingRepository,
    MemorySummaryRepository
)


class SimpleGraph:
    def __init__(self):
        self.nodes: Dict[str, Dict[str, Any]] = {}
        self._edges: Dict[str, Dict[str, Dict[str, Any]]] = {}

    def __contains__(self, node: str) -> bool:
        return node in self.nodes

    def has_edge(self, node1: str, node2: str) -> bool:
        return node2 in self._edges.get(node1, {})

    def add_node(self, node: str, **attrs):
        self.nodes.setdefault(node, {}).update(attrs)
        self._edges.setdefault(node, {})

    def add_edge(self, node1: str, node2: str, **attrs):
        self.add_node(node1)
        self.add_node(node2)
        self._edges[node1][node2] = dict(attrs)
        self._edges[node2][node1] = dict(attrs)

    def __getitem__(self, node: str) -> Dict[str, Dict[str, Any]]:
        return self._edges[node]

    def neighbors(self, node: str) -> List[str]:
        return list(self._edges.get(node, {}).keys())

    def number_of_nodes(self) -> int:
        return len(self.nodes)

    def number_of_edges(self) -> int:
        return sum(len(edges) for edges in self._edges.values()) // 2


# 数据类

@dataclass
class MemoryNode:
    """记忆节点"""
    concept: str
    memory_items: str
    weight: float
    created_time: float
    last_modified: float

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'MemoryNode':
        return cls(**data)


@dataclass
class MemoryEdge:
    """记忆边"""
    concept1: str
    concept2: str
    strength: float
    created_time: float
    last_modified: float

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'MemoryEdge':
        return cls(**data)


class MemoryGraph:
    """
    记忆图 - 使用 NetworkX 实现概念关联和记忆管理
    """

    def __init__(self):
        self.G = nx.Graph() if nx else SimpleGraph()

    def connect_concepts(self, concept1: str, concept2: str):
        """连接两个概念"""
        if concept1 == concept2:
            return

        current_time = time.time()

        if self.G.has_edge(concept1, concept2):
            self.G[concept1][concept2]["strength"] = self.G[concept1][concept2].get("strength", 1) + 1
            self.G[concept1][concept2]["last_modified"] = current_time
        else:
            self.G.add_edge(
                concept1, concept2,
                strength=1,
                created_time=current_time,
                last_modified=current_time,
            )

    async def add_memory_node(self, concept: str, memory: str, llm_adapter: Optional[FrameworkLLMAdapter] = None):
        """添加记忆节点，支持 LLM 智能记忆融合"""
        current_time = time.time()

        if concept in self.G:
            if "memory_items" in self.G.nodes[concept]:
                existing_memory = self.G.nodes[concept]["memory_items"]

                if existing_memory and llm_adapter:
                    try:
                        integrated_memory = await self._integrate_memories_with_llm(
                            existing_memory, str(memory), llm_adapter
                        )
                        self.G.nodes[concept]["memory_items"] = integrated_memory
                        current_weight = self.G.nodes[concept].get("weight", 0.0)
                        self.G.nodes[concept]["weight"] = current_weight + 1.0
                    except Exception as e:
                        logger.error(f"LLM 整合记忆失败: {e}")
                        self.G.nodes[concept]["memory_items"] = f"{existing_memory} | {memory}"
                else:
                    self.G.nodes[concept]["memory_items"] = str(memory)
            else:
                self.G.nodes[concept]["memory_items"] = str(memory)
                if "created_time" not in self.G.nodes[concept]:
                    self.G.nodes[concept]["created_time"] = current_time

            self.G.nodes[concept]["last_modified"] = current_time
        else:
            self.G.add_node(
                concept,
                memory_items=str(memory),
                weight=1.0,
                created_time=current_time,
                last_modified=current_time,
            )

    async def _integrate_memories_with_llm(self, old_memory: str, new_memory: str, llm_adapter: FrameworkLLMAdapter) -> str:
        """使用 LLM 智能整合记忆"""
        from ...statics.prompts import MEMORY_INTEGRATION_PROMPT

        prompt = MEMORY_INTEGRATION_PROMPT.format(
            old_memory=old_memory,
            new_memory=new_memory
        )

        response = await llm_adapter.generate_response(
            prompt, temperature=0.3, model_type="refine"
        )
        return response.strip()

    def get_memory_node(self, concept: str) -> Optional[Tuple[str, Dict[str, Any]]]:
        """获取记忆节点"""
        return (concept, self.G.nodes[concept]) if concept in self.G else None

    def get_related_concepts(self, topic: str, depth: int = 1) -> Tuple[List[str], List[str]]:
        """获取相关概念"""
        if topic not in self.G:
            return [], []

        first_layer_items = []
        second_layer_items = []

        neighbors = list(self.G.neighbors(topic))

        node_data = self.get_memory_node(topic)
        if node_data:
            _, data = node_data
            if "memory_items" in data:
                first_layer_items.append(data["memory_items"])

        for neighbor in neighbors:
            neighbor_data = self.get_memory_node(neighbor)
            if neighbor_data:
                _, data = neighbor_data
                if "memory_items" in data:
                    first_layer_items.append(data["memory_items"])

                    if depth > 1:
                        second_neighbors = list(self.G.neighbors(neighbor))
                        for second_neighbor in second_neighbors:
                            if second_neighbor != topic and second_neighbor not in neighbors:
                                second_data = self.get_memory_node(second_neighbor)
                                if second_data:
                                    _, second_node_data = second_data
                                    if "memory_items" in second_node_data:
                                        second_layer_items.append(second_node_data["memory_items"])

        return first_layer_items, second_layer_items

    def calculate_information_content(self, text: str) -> float:
        """计算文本信息熵"""
        char_count = Counter(text)
        total_chars = len(text)
        if total_chars == 0:
            return 0

        entropy = 0
        for count in char_count.values():
            probability = count / total_chars
            entropy -= probability * math.log2(probability)

        return entropy

    def get_graph_statistics(self) -> Dict[str, Any]:
        """获取图的统计信息"""
        nodes_count = self.G.number_of_nodes()
        edges_count = self.G.number_of_edges()
        if nx is None:
            density = 0.0 if nodes_count <= 1 else (2 * edges_count) / (nodes_count * (nodes_count - 1))
            return {
                "nodes_count": nodes_count,
                "edges_count": edges_count,
                "density": density,
                "connected_components": 0,
                "average_clustering": 0,
                "average_shortest_path": 0,
            }

        return {
            "nodes_count": nodes_count,
            "edges_count": edges_count,
            "density": nx.density(self.G),
            "connected_components": nx.number_connected_components(self.G),
            "average_clustering": nx.average_clustering(self.G) if nodes_count > 0 else 0,
            "average_shortest_path": nx.average_shortest_path_length(self.G) if nx.is_connected(self.G) else 0
        }


# 服务类


class EnhancedMemoryGraphManager:
    """
    增强型记忆图管理器

    改进:
    1. 使用 CacheManager 缓存记忆图和查询结果
    2. 使用 Repository 访问数据库
    3. 使用 TaskScheduler 管理定期清理任务
    4. 保持与原有接口的兼容性

    用法:
        # 创建管理器
        memory_mgr = EnhancedMemoryGraphManager.get_instance(config, db_manager, llm_adapter)
        await memory_mgr.start()
    """

    _instance = None
    _initialized = False

    def __new__(cls, *args, **kwargs):
        """单例模式"""
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance

    def __init__(
        self,
        config: PluginConfig = None,
        db_manager = None,
        llm_adapter: Optional[FrameworkLLMAdapter] = None,
        decay_manager = None
    ):
        """初始化增强型记忆图管理器"""
        if self._initialized:
            self.configure(config, db_manager, llm_adapter, decay_manager)
            return

        self.config = config
        self.db_manager = db_manager
        self.llm_adapter = llm_adapter
        self.decay_manager = decay_manager

        # 使用统一的缓存管理器
        self.cache = get_cache_manager()

        # 使用统一的任务调度器
        self.scheduler = get_task_scheduler()

        # 内存中的记忆图（不缓存到 CacheManager，保持原有逻辑）
        # 因为 MemoryGraph 对象包含 NetworkX 图，不适合序列化缓存
        self.memory_graphs: Dict[str, MemoryGraph] = {}

        self._initialized = True
        logger.info("[增强型记忆图] 初始化完成（使用缓存管理器）")

    @classmethod
    def get_instance(cls, config=None, db_manager=None, llm_adapter=None, decay_manager=None):
        """获取单例实例"""
        if cls._instance is None:
            cls._instance = cls(config, db_manager, llm_adapter, decay_manager)
        elif any(value is not None for value in (config, db_manager, llm_adapter, decay_manager)):
            cls._instance.configure(config, db_manager, llm_adapter, decay_manager)
        return cls._instance

    def configure(
        self,
        config: PluginConfig = None,
        db_manager = None,
        llm_adapter: Optional[FrameworkLLMAdapter] = None,
        decay_manager = None,
    ) -> None:
        """Fill late dependencies without replacing existing graph data."""
        if config is not None:
            self.config = config
        if db_manager is not None:
            self.db_manager = db_manager
        if llm_adapter is not None:
            self.llm_adapter = llm_adapter
        if decay_manager is not None:
            self.decay_manager = decay_manager

    async def start(self) -> bool:
        """启动记忆图管理器"""
        try:
            # 启动任务调度器
            await self.scheduler.start()

            # 添加定期清理旧记忆的任务（每天凌晨3点）
            if self.config and getattr(self.config, 'enable_memory_cleanup', True):
                self.scheduler.add_cron_job(
                    self._cleanup_old_memories_task,
                    job_id='memory_cleanup',
                    hour=3,
                    minute=0
                )

            # 添加定期保存记忆图的任务（每小时）
            self.scheduler.add_interval_job(
                self._auto_save_memory_graphs_task,
                job_id='memory_auto_save',
                hours=1
            )

            logger.info(" [增强型记忆图] 启动成功")
            return True

        except Exception as e:
            logger.error(f" [增强型记忆图] 启动失败: {e}")
            return False

    async def stop(self) -> bool:
        """停止记忆图管理器"""
        try:
            # 保存所有记忆图
            for group_id in list(self.memory_graphs.keys()):
                await self.save_memory_graph(group_id)

            # 移除定时任务
            self.scheduler.remove_job('memory_cleanup')
            self.scheduler.remove_job('memory_auto_save')

            # 清除缓存
            self.cache.clear('memory')

            logger.info(" [增强型记忆图] 已停止")
            return True

        except Exception as e:
            logger.error(f" [增强型记忆图] 停止失败: {e}")
            return False

    # 核心方法（与原接口兼容）

    def get_memory_graph(self, group_id: str) -> MemoryGraph:
        """
        获取记忆图（内存缓存）

        Args:
            group_id: 群组 ID

        Returns:
            MemoryGraph: 记忆图对象
        """
        if group_id not in self.memory_graphs:
            self.memory_graphs[group_id] = MemoryGraph()
            logger.debug(f"[增强型记忆图] 为群组 {group_id} 创建新记忆图")

        return self.memory_graphs[group_id]

    async def load_memory_graph(self, group_id: str):
        """
        从数据库加载记忆图

        Args:
            group_id: 群组 ID
        """
        try:
            # 使用 Repository 从数据库加载
            if hasattr(self.db_manager, 'get_session'):
                # 新的 SQLAlchemy 版本
                async with self.db_manager.get_session() as session:
                    memory_repo = MemoryRepository(session)
                    memories = await memory_repo.find_many(
                        group_id=group_id,
                        limit=1000
                    )

                    # 重建记忆图
                    memory_graph = MemoryGraph()
                    for memory in memories:
                        # 从 metadata 解析概念和关联
                        try:
                            metadata = json.loads(memory.metadata_) if memory.metadata_ else {}
                            concept = metadata.get('concept')
                            if concept:
                                await memory_graph.add_memory_node(
                                    concept,
                                    memory.content,
                                    self.llm_adapter
                                )
                                # 还原持久化的权重与时间戳，避免重载后再保存时
                                # 用默认 weight=1.0 覆盖原重要度
                                node = memory_graph.G.nodes[concept]
                                try:
                                    node['weight'] = max(0.0, min(1.0, float(memory.importance) / 10))
                                except (TypeError, ValueError):
                                    pass
                                if metadata.get('created_time') is not None:
                                    node['created_time'] = metadata['created_time']
                                if metadata.get('last_modified') is not None:
                                    node['last_modified'] = metadata['last_modified']
                        except Exception as e:
                            logger.debug(f"[增强型记忆图] 解析记忆失败: {e}")

                    self.memory_graphs[group_id] = memory_graph
                    logger.info(f"[增强型记忆图] 群组 {group_id} 加载了 {len(memories)} 条记忆")
            else:
                # 降级到原有实现
                logger.debug("[增强型记忆图] 使用原有数据库加载方式")
                # TODO: 调用原有的加载逻辑

        except Exception as e:
            logger.error(f"[增强型记忆图] 加载记忆图失败: {e}")

    async def save_memory_graph(self, group_id: str):
        """
        保存记忆图到数据库

        Args:
            group_id: 群组 ID
        """
        try:
            if group_id not in self.memory_graphs:
                return

            memory_graph = self.memory_graphs[group_id]

            # 使用 Repository 保存
            if hasattr(self.db_manager, 'get_session'):
                # 新的 SQLAlchemy 版本
                async with self.db_manager.get_session() as session:
                    memory_repo = MemoryRepository(session)

                    # 已有的概念记忆（concept -> 记录），自动保存时更新而非重复插入
                    existing_records = {}
                    try:
                        records = await memory_repo.find_many(
                            group_id=group_id,
                            memory_type='concept',
                            limit=None,
                        )
                        for record_item in records:
                            try:
                                record_meta = json.loads(record_item.metadata_) if record_item.metadata_ else {}
                                record_concept = record_meta.get('concept')
                                if record_concept:
                                    existing_records[record_concept] = record_item
                            except Exception:
                                continue
                    except Exception as e:
                        logger.debug(f"[增强型记忆图] 读取已有概念记忆失败: {e}")

                    # 遍历所有节点保存
                    total_nodes = 0
                    saved_count = 0
                    for concept in memory_graph.G.nodes():
                        node_data = memory_graph.G.nodes[concept]
                        memory_items = node_data.get('memory_items', '')

                        if not memory_items:
                            continue
                        total_nodes += 1

                        try:
                            importance = max(0, min(10, int(round(float(node_data.get('weight', 0.5)) * 10))))
                        except (TypeError, ValueError):
                            importance = 5

                        node_metadata = json.dumps({
                            'concept': concept,
                            'created_time': node_data.get('created_time'),
                            'last_modified': node_data.get('last_modified')
                        })

                        # 创建或更新记忆
                        existing_record = existing_records.get(concept)
                        if existing_record is not None:
                            existing_record.content = memory_items
                            existing_record.importance = importance
                            existing_record.metadata_ = node_metadata
                            existing_record.last_accessed = int(time.time())
                            record = await memory_repo.update(existing_record)
                        else:
                            record = await memory_repo.create_memory(
                                group_id=group_id,
                                user_id='', # 群组级别记忆
                                content=memory_items,
                                memory_type='concept',
                                importance=importance,
                                metadata=node_metadata
                            )
                        if record:
                            saved_count += 1
                        else:
                            logger.warning(
                                f"[增强型记忆图] 群组 {group_id} 概念节点 {concept} 保存失败"
                            )

                    logger.info(
                        f"[增强型记忆图] 群组 {group_id} 保存了 "
                        f"{saved_count}/{total_nodes} 个概念节点"
                    )
            else:
                # 降级到原有实现
                logger.debug("[增强型记忆图] 使用原有数据库保存方式")
                # TODO: 调用原有的保存逻辑

        except Exception as e:
            logger.error(f"[增强型记忆图] 保存记忆图失败: {e}")

    async def add_memory_from_message(self, message, group_id: str):
        """
        从消息添加记忆

        Args:
            message: 消息数据（MessageData 对象或 dict）
            group_id: 群组 ID
        """
        try:
            # 兼容 dict 和 MessageData 对象
            raw_text = message.get('raw_message', message.get('message', '')) if isinstance(message, dict) else getattr(message, 'raw_message', '')
            if not raw_text:
                return

            # 提取概念
            concepts = await self._extract_concepts_from_text(raw_text)

            if not concepts:
                return

            # 获取记忆图
            memory_graph = self.get_memory_graph(group_id)

            # 添加记忆节点
            for concept in concepts:
                await memory_graph.add_memory_node(
                    concept,
                    raw_text,
                    self.llm_adapter
                )

            # 连接概念
            for i in range(len(concepts)):
                for j in range(i + 1, len(concepts)):
                    memory_graph.connect_concepts(concepts[i], concepts[j])

            # 清除相关缓存
            self._invalidate_related_caches(group_id)

            logger.debug(
                f"[增强型记忆图] 从消息添加了 {len(concepts)} 个概念: "
                f"{', '.join(concepts[:3])}..."
            )

        except Exception as e:
            logger.error(f"[增强型记忆图] 添加记忆失败: {e}")

    @async_cached(
        cache_name='memory',
        key_func=lambda self, query, group_id, limit: f"related:{group_id}:{query}:{limit}"
    )
    async def get_related_memories(
        self,
        query: str,
        group_id: str,
        limit: int = 5
    ) -> List[str]:
        """
        获取相关记忆（带缓存）

        Args:
            query: 查询文本
            group_id: 群组 ID
            limit: 返回数量

        Returns:
            List[str]: 相关记忆列表
        """
        try:
            # 提取查询概念
            concepts = await self._extract_concepts_from_text(query)

            if not concepts:
                return []

            # 获取记忆图
            memory_graph = self.get_memory_graph(group_id)

            # 收集相关记忆
            related_memories = []
            for concept in concepts:
                related, _ = memory_graph.get_related_concepts(concept, depth=1)
                for rel_concept in related[:limit]:
                    node = memory_graph.get_memory_node(rel_concept)
                    if node:
                        related_memories.append(node[0])

            return related_memories[:limit]

        except Exception as e:
            logger.error(f"[增强型记忆图] 获取相关记忆失败: {e}")
            return []

    async def get_memory_graph_statistics(self, group_id: str) -> Dict[str, Any]:
        """
        获取记忆图统计信息

        Args:
            group_id: 群组 ID

        Returns:
            Dict: 统计信息
        """
        try:
            memory_graph = self.get_memory_graph(group_id)
            return memory_graph.get_graph_statistics()

        except Exception as e:
            logger.error(f"[增强型记忆图] 获取统计信息失败: {e}")
            return {}

    # 辅助方法

    async def _extract_concepts_from_message(self, message) -> List[str]:
        """从消息提取概念"""
        raw_text = message.get('raw_message', message.get('message', '')) if isinstance(message, dict) else getattr(message, 'raw_message', '')
        return await self._extract_concepts_from_text(raw_text)

    async def _extract_concepts_from_text(self, text: str) -> List[str]:
        """
        从文本提取概念

        简化实现: 使用分词和关键词提取
        实际可以使用 LLM 或 NLP 工具
        """
        # TODO: 实现更智能的概念提取
        # 这里使用简单的分词
        words = text.split()
        # 过滤短词和常用词
        concepts = [w for w in words if len(w) > 2][:5]
        return concepts

    def _invalidate_related_caches(self, group_id: str):
        """清除相关缓存"""
        # 清除该群组的所有相关记忆缓存
        # CacheManager 不支持模式匹配删除，所以这里只是示例
        logger.debug(f"[增强型记忆图] 清除群组 {group_id} 的相关缓存")

    # 任务调度方法

    async def _cleanup_old_memories_task(self):
        """清理旧记忆任务（由调度器调用）"""
        try:
            logger.info("[增强型记忆图] 执行旧记忆清理...")

            if hasattr(self.db_manager, 'get_session'):
                async with self.db_manager.get_session() as session:
                    memory_repo = MemoryRepository(session)

                    # memory_importance_threshold 为 0-1 浮点，记忆按 0-10 整数存储
                    raw_days = getattr(self.config, 'memory_cleanup_days', 30)
                    cleanup_days = 30 if raw_days is None else max(0, int(raw_days))
                    raw_threshold = getattr(self.config, 'memory_importance_threshold', 0.3)
                    raw_threshold = 0.3 if raw_threshold is None else float(raw_threshold)
                    importance_threshold = max(0, min(10, int(round(raw_threshold * 10))))

                    # 清理所有群组的过期的低重要性记忆
                    for group_id in self.memory_graphs.keys():
                        deleted = await memory_repo.clean_old_memories(
                            group_id=group_id,
                            days=cleanup_days,
                            importance_threshold=importance_threshold
                        )
                        logger.info(
                            f"[增强型记忆图] 群组 {group_id} 清理了 {deleted} 条旧记忆"
                        )

            logger.info("[增强型记忆图] 旧记忆清理完成")

        except Exception as e:
            logger.error(f"[增强型记忆图] 清理旧记忆失败: {e}")

    async def _auto_save_memory_graphs_task(self):
        """自动保存记忆图任务（由调度器调用）"""
        try:
            logger.debug("[增强型记忆图] 执行自动保存...")

            for group_id in list(self.memory_graphs.keys()):
                await self.save_memory_graph(group_id)

            logger.debug(
                f"[增强型记忆图] 自动保存完成，"
                f"共保存 {len(self.memory_graphs)} 个记忆图"
            )

        except Exception as e:
            logger.error(f"[增强型记忆图] 自动保存失败: {e}")

    # 缓存统计方法

    def get_cache_stats(self) -> dict:
        """获取缓存统计信息"""
        return self.cache.get_stats('memory')

    def clear_cache(self):
        """清除所有缓存"""
        self.cache.clear('memory')
        logger.info("[增强型记忆图] 已清除所有缓存")


# 向后兼容别名: 其他模块可以 from .enhanced_memory_graph_manager import MemoryGraphManager
MemoryGraphManager = EnhancedMemoryGraphManager
