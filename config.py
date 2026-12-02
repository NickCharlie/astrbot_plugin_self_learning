"""
自学习插件配置管理
"""
import os
import json
from typing import Any, Dict, List, Optional, Tuple

try:
    from .utils.logging_utils import get_astrbot_logger
except ImportError:  # 以顶层包（utils.*）导入时退回绝对路径
    from utils.logging_utils import get_astrbot_logger

logger = get_astrbot_logger()
from pydantic import BaseModel, Field, ConfigDict, ValidationError, field_validator

try:
    from .utils.logging_utils import apply_astrbot_log_level, normalize_log_level
except ImportError:
    from utils.logging_utils import apply_astrbot_log_level, normalize_log_level

FULL_LEARNING_TARGET_MARKERS = {"*", "all", "all_users", "all_groups", "全部", "全量", "全体", "所有"}
DEFAULT_DATA_DIR = "./data/plugin_data/astrbot_plugin_self_learning"
DEFAULT_DB_TYPE = "postgresql"
SUPPORTED_DB_TYPES = {"sqlite", "mysql", "postgresql"}
POSTGRESQL_DB_TYPE_ALIASES = {"postgres", "pg", "pgsql"}
HIGH_COST_LIGHTRAG_QUERY_MODES = {"hybrid", "mix"}
CACHE_FRIENDLY_LLM_HOOK_TARGET = "extra_user_content_parts"
LEGACY_LLM_HOOK_TARGETS = {"system_prompt", "prompt"}
ROLE_PROVIDER_ID_FIELDS = (
    "filter_provider_id",
    "refine_provider_id",
    "reinforce_provider_id",
)
LLM_HOOK_TARGET_ALIASES = {
    "extra_user_content_parts": CACHE_FRIENDLY_LLM_HOOK_TARGET,
    "extra_user_content": CACHE_FRIENDLY_LLM_HOOK_TARGET,
    "user_content": CACHE_FRIENDLY_LLM_HOOK_TARGET,
    "user_message_tail": CACHE_FRIENDLY_LLM_HOOK_TARGET,
    "system_prompt": "system_prompt",
    "prompt": "prompt",
}
LIGHTRAG_LIVINGMEMORY_COST_WARNING = (
    "当前配置选择 LightRAG 的 hybrid/mix 查询，并允许记忆委托给 LivingMemory；"
    "当 LivingMemory 插件已加载时，会叠加 LightRAG 全局/混合检索与 LivingMemory 记忆检索，"
    "可能显著增加 LLM 调用与 token 消耗。建议优先改为 local/naive，或只保留一种记忆/检索策略。"
)


def normalize_db_type(db_type: Any) -> Optional[str]:
    """Normalize configured database type, including PostgreSQL aliases."""
    value = str(db_type or DEFAULT_DB_TYPE).strip().lower()
    if value in POSTGRESQL_DB_TYPE_ALIASES:
        value = DEFAULT_DB_TYPE
    if value not in SUPPORTED_DB_TYPES:
        return None
    return value


def _read_config_value(config_like: Any, key: str, default: Any = None) -> Any:
    if isinstance(config_like, dict):
        if key in config_like:
            return config_like.get(key, default)
        for group_key in ("V2_Architecture_Settings", "Integration_Settings"):
            group = config_like.get(group_key)
            if isinstance(group, dict) and key in group:
                return group.get(key, default)
        return default
    return getattr(config_like, key, default)


def _read_grouped_or_flat(
    config_like: Dict[str, Any],
    group_key: str,
    field_key: str,
    default: Any = None,
) -> Any:
    group = config_like.get(group_key, {})
    if isinstance(group, dict) and field_key in group:
        return group.get(field_key, default)
    return config_like.get(field_key, default)


def _read_config_bool(config_like: Any, key: str, default: bool = False) -> bool:
    value = _read_config_value(config_like, key, default)
    if isinstance(value, bool):
        return value
    if value is None:
        return default
    if isinstance(value, str):
        return value.strip().lower() in {"1", "true", "yes", "on"}
    return bool(value)


def is_lightrag_livingmemory_high_cost_config(config_like: Any) -> bool:
    """Return True for the known high-cost LightRAG + LivingMemory combination."""
    knowledge_engine = str(
        _read_config_value(config_like, "knowledge_engine", "legacy") or "legacy"
    ).strip().lower()
    query_mode = str(
        _read_config_value(config_like, "lightrag_query_mode", "local") or "local"
    ).strip().lower()
    delegate_memory = _read_config_bool(config_like, "delegate_memory_to_livingmemory")

    return (
        knowledge_engine == "lightrag"
        and query_mode in HIGH_COST_LIGHTRAG_QUERY_MODES
        and delegate_memory
    )


def get_config_cost_warnings(config_like: Any) -> List[str]:
    """Return non-blocking warnings for expensive cross-feature config combinations."""
    if is_lightrag_livingmemory_high_cost_config(config_like):
        return [LIGHTRAG_LIVINGMEMORY_COST_WARNING]
    return []


def normalize_identifier_list(value: Any, *, full_learning_markers: bool = False) -> List[str]:
    """Normalize user/group identifier lists from AstrBot settings."""
    if value is None:
        return []

    if isinstance(value, str):
        raw_items = value.replace(",", "\n").splitlines()
    elif isinstance(value, (list, tuple, set)):
        raw_items = list(value)
    else:
        raw_items = [value]

    normalized: List[str] = []
    for item in raw_items:
        if item is None:
            continue
        text = str(item).strip()
        if not text:
            continue
        if full_learning_markers and text.lower() in FULL_LEARNING_TARGET_MARKERS:
            return []
        normalized.append(text)

    return normalized


# 目标列表里群组条目的前缀，与 ``core.factory.QQFilter`` 的 ``group_<群号>`` 格式一致。
GROUP_TARGET_PREFIX = "group_"


def split_learning_blacklist(blacklist: Any) -> Tuple[List[str], List[str]]:
    """把 ``target_blacklist`` 拆成 ``(排除的发送者 ID, 排除的群组 ID)``。

    issue #284：黑名单不能只在入站采集时生效，学习取数时也要排除；放在配置层提供
    统一语义，使 ``QQFilter``、MessageFacade 与各学习入口共用同一套匹配规则。

    Args:
        blacklist: ``group_<群号>`` 表示整群排除，其余条目按发送者 ID 精确匹配。

    Returns:
        去重后的 (发送者 ID, 群组 ID) 两个列表，均为已裁剪空白后的字符串。
    """
    sender_ids: List[str] = []
    group_ids: List[str] = []
    for item in normalize_identifier_list(blacklist):
        if item.startswith(GROUP_TARGET_PREFIX):
            group_id = item[len(GROUP_TARGET_PREFIX):].strip()
            if group_id and group_id not in group_ids:
                group_ids.append(group_id)
        elif item not in sender_ids:
            sender_ids.append(item)
    return sender_ids, group_ids


VALID_AFFECTION_SCOPES = ("per_group", "per_user")


def _normalize_affection_scope(value) -> str:
    """规范化好感度存储维度。

    Args:
        value: 配置里读到的原始值。

    Returns:
        ``per_group`` 或 ``per_user``；非法值会记录告警并回退到 ``per_group``。
    """
    scope = str(value or "per_group").strip().lower()
    if scope in VALID_AFFECTION_SCOPES:
        return scope
    logger.warning(
        "未知的 affection_scope=%r，可选值为 %s，已回退到 per_group",
        value,
        ", ".join(VALID_AFFECTION_SCOPES),
    )
    return "per_group"


class PluginConfig(BaseModel):
    """插件配置类"""

    model_config = ConfigDict(extra="ignore", populate_by_name=True)

    # 基础开关
    enable_message_capture: bool = True
    enable_auto_learning: bool = True
    enable_realtime_learning: bool = False
    enable_realtime_llm_filter: bool = False # 新增：控制实时LLM筛选
    enable_jargon_learning: bool = True # 启用黑话学习
    jargon_websearch_enabled: bool = True # 低提及黑话联网补充释义（复用 AstrBot 联网搜索配置；未配置搜索密钥时自动不生效）
    jargon_websearch_provider: str = "" # 黑话联网释义手动指定搜索厂商（tavily/bocha/exa/baidu/keenable/specstream，留空跟随 AstrBot；issue #293；keenable 仅手动选择时生效，Key 可选，留空走免密钥接口；specstream 仅手动选择时生效，必须填写 Key）
    jargon_websearch_api_key: str = "" # 黑话联网释义手动输入搜索 API Key（优先于 AstrBot 全局密钥；issue #293）
    enable_style_learning: bool = True # 启用对话风格学习
    enable_web_interface: bool = True
    enable_webui_password: bool = False # 启用 WebUI 登录密码，默认免密
    webui_initial_password: str = "" # WebUI 密码首次启用时的一次性初始密码
    web_interface_port: int = 7833 # 新增 Web 界面端口配置
    web_interface_host: str = "127.0.0.1" # Web 界面监听地址（默认仅本机；局域网访问需改 0.0.0.0 并开启登录密码）

    # MaiBot增强功能（默认启用）
    enable_maibot_features: bool = True # 启用MaiBot增强功能
    enable_expression_patterns: bool = True # 启用表达模式学习
    enable_expression_user_scope: bool = False # 启用表达模式 user_id 级个性化（默认关闭保持兼容）
    enable_expression_pair_llm_verify: bool = False # 用筛选模型校验相邻对话对（issue #311，默认关闭）
    enable_realtime_expression_learning: bool = False # 实时学习关闭时是否仍按消息触发表达学习
    enable_memory_graph: bool = True # 启用记忆图系统
    enable_knowledge_graph: bool = True # 启用知识图谱
    enable_time_decay: bool = True # 启用时间衰减机制

    # QQ号设置
    target_qq_list: List[str] = Field(default_factory=list)
    target_blacklist: List[str] = Field(default_factory=list) # 学习黑名单
    learning_ignore_patterns: List[str] = Field(default_factory=list) # 学习样本自定义忽略正则（issue #315）

    # LLM 提供商 ID（使用 AstrBot 框架的 Provider 系统）
    filter_provider_id: Optional[str] = None # 筛选模型使用的提供商ID
    refine_provider_id: Optional[str] = None # 提炼模型使用的提供商ID
    reinforce_provider_id: Optional[str] = None # 强化模型使用的提供商ID

    # v2 Architecture: Embedding provider (framework-managed)
    embedding_provider_id: Optional[str] = None

    # v2 Architecture: Reranker provider (framework-managed)
    rerank_provider_id: Optional[str] = None
    rerank_top_k: int = 5
    rerank_min_candidates: int = 3 # 候选文档数低于此阈值时跳过 rerank 以节省延迟
    provider_retry_interval_seconds: float = 10.0 # Provider 注册表未就绪时的重试间隔
    enable_realtime_v2_processing: bool = False # 实时学习关闭时是否仍按消息触发V2处理

    # v2 Architecture: Knowledge engine
    knowledge_engine: str = "legacy" # "lightrag" | "legacy"
    lightrag_query_mode: str = "local" # "naive" | "local" | "global" | "hybrid" | "mix"
    lightrag_enable_llm_cache: bool = False # LightRAG 缓存 LLM 响应；默认关闭避免 kv_store_llm_response_cache.json 无上限增长

    # v2 Architecture: Memory engine
    memory_engine: str = "legacy" # "mem0" | "legacy"

    # 功能融合：将重叠能力委托给专门插件
    delegate_memory_to_livingmemory: bool = True # 将长期记忆交给 LivingMemory
    livingmemory_plugin_name: str = "LivingMemory" # LivingMemory 插件名
    disable_local_memory_when_delegated: bool = True # 检测到 LivingMemory 时禁用本地长期记忆写入/注入
    delegate_reply_to_group_chat_plus: bool = True # 将回复决策和生成交给 Group Chat Plus
    group_chat_plus_plugin_name: str = "astrbot_plugin_group_chat_plus" # Group Chat Plus 插件名
    delegate_reply_to_livinghello: bool = False # 将回复决策交给 LivingHello（仅判定是否接话），默认关闭
    livinghello_plugin_name: str = "LivingHello" # LivingHello 插件名
    disable_local_reply_when_delegated: bool = True # 检测到 Group Chat Plus 时禁用本地回复器

    # 当前人格设置
    current_persona_name: str = ""

    # 学习参数
    learning_interval_hours: int = 6 # 学习间隔（小时）
    enable_learning_sweep: bool = False # 周期巡检活跃群组并触发自动学习（默认关闭）
    min_messages_for_learning: int = 50 # 最少消息数量才开始学习
    max_messages_per_batch: int = 200 # 每批处理的最大消息数量
    expression_learning_trigger_messages: int = 10 # 表达方式学习触发消息增量
    expression_learning_min_interval_seconds: int = 3600 # 表达方式学习最小触发间隔（秒）
    topic_detection_interval_messages: int = 10 # 话题检测触发消息增量
    topic_detection_min_interval_seconds: int = 300 # 话题检测最小触发间隔（秒）

    # 筛选参数
    message_min_length: int = 5 # 消息最小长度
    message_max_length: int = 500 # 消息最大长度
    confidence_threshold: float = 0.7 # 筛选置信度阈值
    relevance_threshold: float = 0.6 # 相关性阈值

    # 风格分析参数
    style_analysis_batch_size: int = 100 # 风格分析批次大小
    style_update_threshold: float = 0.6 # 风格更新阈值 (降低阈值，从0.8改为0.6)

    # 消息统计
    total_messages_collected: int = 0 # 收集到的消息总数

    # 机器学习设置
    enable_ml_analysis: bool = True # 启用ML分析
    max_ml_sample_size: int = 100 # ML样本最大数量
    ml_cache_timeout_hours: int = 1 # ML缓存超时

    # 人格备份设置
    auto_backup_enabled: bool = True # 启用自动备份
    backup_interval_hours: int = 24 # 备份间隔
    max_backups_per_group: int = 10 # 每群最大备份数
    auto_apply_approved_persona: bool = False # 审查批准后自动应用到默认人格（危险功能，默认关闭）

    # 高级设置
    debug_mode: bool = False # 调试模式
    log_level: str = "info" # AstrBot日志等级: error, warning, info, debug, trace
    save_raw_messages: bool = True # 保存原始消息
    auto_backup_interval_days: int = 7 # 自动备份间隔

    # 关停超时（秒）
    shutdown_step_timeout: int = 8       # 每个关停步骤的超时
    task_cancel_timeout: int = 3         # 后台任务取消等待超时
    service_stop_timeout: int = 5        # 单个服务停止超时
    enable_llm_hooks: bool = False       # 启用 LLM Hook 上下文注入，默认关闭以避免高频调用
    llm_hook_context_timeout: float = 3.0  # LLM Hook 单个上下文源超时（秒）
    enable_command_pass_through: bool = True # 命令消息直接放行：跳过 LLM Hook 上下文注入，保证命令响应速度
    enable_diversity_injection: bool = True # LLM Hook 多样性注入（随机风格/回复模式/表达变化/历史回复避重），关闭后只保留其他上下文（issue #325）
    enable_psychological_injection: bool = True # LLM Hook 深度心理状态注入，关闭后不再分析心理画像（issue #325）

    # PersonaUpdater配置
    persona_merge_strategy: str = "smart" # 人格合并策略: "replace", "append", "prepend", "smart"
    max_mood_imitation_dialogs: int = 20 # 最大对话风格模仿数量
    enable_persona_evolution: bool = True # 启用人格演化跟踪
    persona_compatibility_threshold: float = 0.6 # 人格兼容性阈值

    # 人格更新方式配置
    use_persona_manager_updates: bool = True # 使用PersonaManager进行增量更新（False=使用文件临时存储，True=使用PersonaManager）
    auto_apply_persona_updates: bool = True # 自动应用人格更新（仅在use_persona_manager_updates=True时生效）
    persona_update_backup_enabled: bool = True # 启用更新前备份

    # 好感度系统配置
    enable_affection_system: bool = True # 启用好感度系统
    max_total_affection: int = 250 # bot总好感度满分值
    max_user_affection: int = 100 # 单个用户最大好感度
    affection_decay_rate: float = 0.95 # 好感度衰减比例
    affection_scope: str = "per_group" # 好感度存储维度：per_group=按群分开，per_user=按 QQ 号统一
    daily_mood_change: bool = True # 启用每日情绪变化
    mood_affect_affection: bool = True # 情绪影响好感度变化

    # 情绪系统配置
    enable_daily_mood: bool = True # 启用每日情绪
    enable_startup_random_mood: bool = True # 启动时随机情绪初始化
    mood_change_hour: int = 6 # 情绪更新时间（24小时制）
    mood_persistence_hours: int = 24 # 情绪持续时间
    mood_half_life_minutes: float = 0.0 # 情绪强度半衰期（分钟），0 表示不衰减
    mood_fade_threshold: float = 0.0 # 强度低于该值视为情绪消退，0 表示不按强度失效
    mood_max_concurrent: int = 1 # 允许并存的情绪条数，1 表示新情绪直接顶掉旧的
    mood_startup_respect_existing: bool = False # 启动时保留淡化未过期的情绪，不重新随机

    # 情绪与学习联动配置
    enable_emotion_learning_gate: bool = True # 启用情绪学习闸门（情绪/好感度加权决定单条消息是否学习）
    emotion_gate_threshold: float = 0.3 # 学习放行阈值（0.05~0.95，加权分低于该值跳过本次表达/黑话学习）
    enable_expression_forgetting: bool = True # 启用表达/黑话三阶段遗忘
    forgetting_cycle_days: int = 7 # 遗忘周期（天），每个周期推进一次遗忘阶段
    forgetting_grace_days: int = 14 # 新条目宽限期（天），期内不参与遗忘
    forgetting_protect_global_jargon: bool = True # 全局黑话不参与遗忘
    forgetting_negative_fast_track: bool = True # 负反馈/手动标记反感直接进入遗忘二期

    # 存储路径（内部配置，用户通常不需要修改）
    messages_db_path: Optional[str] = None
    learning_log_path: Optional[str] = None

    # 用户可配置的存储路径（放在最后，用户可以自定义）
    data_dir: str = DEFAULT_DATA_DIR # 插件数据存储目录

    # 表达模式统计时间窗口
    expression_patterns_hours: int = 24 # 表达模式统计的小时数

    # API设置
    api_key: str = "" # 外部API访问密钥
    enable_api_auth: bool = False # 是否启用API密钥认证

    # 数据库设置
    db_type: str = DEFAULT_DB_TYPE # 数据库类型: postgresql、sqlite 或 mysql

    # MySQL 配置
    mysql_host: str = "localhost" # MySQL主机地址
    mysql_port: int = 3306 # MySQL端口
    mysql_user: str = "root" # MySQL用户名
    mysql_password: str = "" # MySQL密码
    mysql_database: str = "astrbot_self_learning" # MySQL数据库名

    # PostgreSQL 配置
    postgresql_host: str = "localhost" # PostgreSQL主机地址
    postgresql_port: int = 5432 # PostgreSQL端口
    postgresql_user: str = "postgres" # PostgreSQL用户名
    postgresql_password: str = "" # PostgreSQL密码
    postgresql_database: str = "astrbot_self_learning" # PostgreSQL数据库名
    postgresql_schema: str = "public" # PostgreSQL Schema

    # 连接池配置
    max_connections: int = 10 # 数据库连接池最大连接数
    min_connections: int = 2 # 数据库连接池最小连接数

    # 社交关系注入设置（与_conf_schema.json一致）
    enable_social_context_injection: bool = True # 启用社交关系上下文注入到prompt
    include_social_relations: bool = True # 注入用户社交关系网络信息
    include_affection_info: bool = True # 注入好感度信息
    include_mood_info: bool = True # 注入Bot情绪信息
    context_injection_position: str = "end" # 上下文注入位置: "start" 或 "end"

    # LLM Hook 注入位置设置
    # 动态上下文优先注入 req.extra_user_content_parts，避免改动稳定 system_prompt
    # 以提高 provider prefix cache 命中率；旧版 AstrBot 不支持时才按 legacy 目标回退。
    llm_hook_injection_target: str = CACHE_FRIENDLY_LLM_HOOK_TARGET

    # 目标驱动对话配置
    enable_goal_driven_chat: bool = False # 启用目标驱动对话
    goal_session_timeout_hours: int = 24 # 会话超时时间（小时）
    goal_auto_detect: bool = True # 自动检测对话目标
    goal_max_conversation_history: int = 40 # 最大对话历史（轮次*2）

    # 重构功能配置（新增）
    # 强制使用 SQLAlchemy ORM：统一 PostgreSQL、SQLite 和 MySQL 的表结构定义
    use_sqlalchemy: bool = True # 硬编码为 True，确保所有数据库操作使用 ORM 模型
    enable_memory_cleanup: bool = True # 启用记忆自动清理（每天凌晨3点）
    memory_cleanup_days: int = 30 # 记忆保留天数（低于阈值的旧记忆会被清理）
    memory_importance_threshold: float = 0.3 # 记忆重要性阈值（0-1，低于此值的旧记忆会被清理；记忆按 0-10 整数存储）

    # Repository数据访问层配置（新增）
    default_review_limit: int = 50 # 默认审查记录查询数量
    default_pattern_limit: int = 10 # 默认表达模式查询数量
    default_memory_limit: int = 50 # 默认记忆查询数量
    default_affection_limit: int = 50 # 默认好感度记录查询数量
    default_social_limit: int = 50 # 默认社交记录查询数量
    default_psychological_limit: int = 20 # 默认心理状态记录查询数量
    max_interaction_batch_size: int = 100 # 最大交互批处理数量
    top_patterns_limit: int = 10 # 顶级模式查询数量
    recent_interactions_limit: int = 20 # 近期交互查询数量
    trend_analysis_days: int = 7 # 趋势分析天数

    @field_validator("log_level", mode="before")
    @classmethod
    def _normalize_log_level_field(cls, value) -> str:
        normalized = normalize_log_level(value, fallback="")
        if normalized not in {"error", "warning", "info", "debug", "trace"}:
            raise ValueError("日志等级必须是 error、warning、info、debug 或 trace")
        return normalized

    @field_validator("target_qq_list", mode="before")
    @classmethod
    def _normalize_target_qq_list(cls, value) -> List[str]:
        return normalize_identifier_list(value, full_learning_markers=True)

    @field_validator("target_blacklist", mode="before")
    @classmethod
    def _normalize_target_blacklist(cls, value) -> List[str]:
        return normalize_identifier_list(value)

    @field_validator("learning_ignore_patterns", mode="before")
    @classmethod
    def _normalize_learning_ignore_patterns(cls, value) -> List[str]:
        """按行拆分字符串，但保留正则内部的逗号（如 ``{1,3}``）。"""
        if value is None:
            return []
        if isinstance(value, str):
            raw_items = value.splitlines()
        elif isinstance(value, (list, tuple, set)):
            raw_items = list(value)
        else:
            raw_items = [value]

        patterns: List[str] = []
        for item in raw_items:
            if item is None:
                continue
            text = str(item).strip()
            if text and text not in patterns:
                patterns.append(text)
        return patterns

    @field_validator("llm_hook_injection_target", mode="before")
    @classmethod
    def _normalize_llm_hook_injection_target(cls, value) -> str:
        target = str(value or CACHE_FRIENDLY_LLM_HOOK_TARGET).strip()
        normalized = LLM_HOOK_TARGET_ALIASES.get(target)
        if normalized:
            return normalized
        logger.warning(
            f"未知 LLM Hook 注入目标 {value!r}，"
            "已回退到 cache-friendly extra_user_content_parts"
        )
        return CACHE_FRIENDLY_LLM_HOOK_TARGET

    def model_post_init(self, __context) -> None:
        """Normalize and apply the configured AstrBot log level."""
        normalized_level = normalize_log_level(
            self.log_level,
            debug_mode=self.debug_mode,
            fallback="info",
        )
        self.log_level = normalized_level
        apply_astrbot_log_level(
            normalized_level,
            debug_mode=self.debug_mode,
            fallback="info",
        )

    @classmethod
    def create_from_config(cls, config: dict, data_dir: Optional[str] = None) -> 'PluginConfig':
        """从AstrBot配置创建插件配置"""

        # 确保 data_dir 不为空
        if not data_dir:
            data_dir = DEFAULT_DATA_DIR
            logger.warning(f"data_dir 为空，使用默认值: {data_dir}")

        # 从配置中提取各个配置组
        # 根据 _conf_schema.json 的结构，配置项是直接在顶层，而不是嵌套在 'self_learning_settings' 下
        basic_settings = config.get('Self_Learning_Basic', {})
        target_settings = config.get('Target_Settings', {})
        model_configuration = config.get('Model_Configuration', {})
        if not isinstance(model_configuration, dict):
            model_configuration = {}
        filter_provider_id = _read_grouped_or_flat(
            config, 'Model_Configuration', 'filter_provider_id', None
        )
        refine_provider_id = _read_grouped_or_flat(
            config, 'Model_Configuration', 'refine_provider_id', None
        )
        reinforce_provider_id = _read_grouped_or_flat(
            config, 'Model_Configuration', 'reinforce_provider_id', None
        )

        # 添加调试日志：显示原始配置数据
        logger.info(f" [配置加载] Model_Configuration原始数据: {model_configuration}")
        logger.info(f" [配置加载] filter_provider_id: {filter_provider_id}")
        logger.info(f" [配置加载] refine_provider_id: {refine_provider_id}")
        logger.info(f" [配置加载] reinforce_provider_id: {reinforce_provider_id}")

        learning_params = config.get('Learning_Parameters', {})
        filter_params = config.get('Filter_Parameters', {})
        style_analysis = config.get('Style_Analysis', {})
        advanced_settings = config.get('Advanced_Settings', {})
        debug_mode = advanced_settings.get('debug_mode', False)
        ml_settings = config.get('Machine_Learning_Settings', {})
        persona_backup_settings = config.get('Persona_Backup_Settings', {})
        affection_settings = config.get('Affection_System_Settings', {})
        mood_settings = config.get('Mood_System_Settings', {})
        emotion_gate_settings = config.get('Emotion_Learning_Settings', {})
        storage_settings = config.get('Storage_Settings', {})
        api_settings = config.get('API_Settings', {})
        database_settings = config.get('Database_Settings', {}) # 新增：数据库设置
        social_context_settings = config.get('Social_Context_Settings', {}) # 新增：社交上下文设置
        repository_settings = config.get('Repository_Settings', {}) # 新增：Repository配置
        goal_driven_chat_settings = config.get('Goal_Driven_Chat_Settings', {}) # 新增：目标驱动对话设置
        v2_settings = config.get('V2_Architecture_Settings', {}) # v2架构升级设置
        integration_settings = config.get('Integration_Settings', {}) # 功能融合设置
        maibot_enhancement = config.get('MaiBot_Enhancement', {})
        persona_evolution_settings = config.get('Persona_Evolution_Settings', {})
        runtime_internal_settings = config.get('Runtime_Internal_Settings', {})

        # 添加调试日志：显示目标驱动对话配置数据
        logger.info(f" [配置加载] Goal_Driven_Chat_Settings原始数据: {goal_driven_chat_settings}")
        logger.info(f" [配置加载] enable_goal_driven_chat: {goal_driven_chat_settings.get('enable_goal_driven_chat', 'NOT_FOUND')}")

        return cls(
            enable_message_capture=basic_settings.get('enable_message_capture', True),
            enable_auto_learning=basic_settings.get('enable_auto_learning', True),
            enable_realtime_learning=basic_settings.get('enable_realtime_learning', False),
            enable_realtime_llm_filter=basic_settings.get('enable_realtime_llm_filter', False),
            enable_jargon_learning=basic_settings.get('enable_jargon_learning', True),
            jargon_websearch_enabled=basic_settings.get(
                'jargon_websearch_enabled', True
            ),
            jargon_websearch_provider=str(
                basic_settings.get('jargon_websearch_provider', '') or ''
            ).strip().lower(),
            jargon_websearch_api_key=str(
                basic_settings.get('jargon_websearch_api_key', '') or ''
            ).strip(),
            enable_style_learning=basic_settings.get('enable_style_learning', True),
            enable_web_interface=basic_settings.get('enable_web_interface', True),
            enable_webui_password=basic_settings.get('enable_webui_password', False),
            webui_initial_password=basic_settings.get('webui_initial_password', ''),
            web_interface_port=basic_settings.get('web_interface_port', 7833),
            web_interface_host=basic_settings.get('web_interface_host', '127.0.0.1'),

            enable_maibot_features=maibot_enhancement.get('enable_maibot_features', True),
            enable_expression_patterns=maibot_enhancement.get('enable_expression_patterns', True),
            enable_expression_user_scope=maibot_enhancement.get('enable_expression_user_scope', False),
            enable_expression_pair_llm_verify=maibot_enhancement.get('enable_expression_pair_llm_verify', False),
            enable_realtime_expression_learning=maibot_enhancement.get('enable_realtime_expression_learning', False),
            enable_memory_graph=maibot_enhancement.get('enable_memory_graph', True),
            enable_knowledge_graph=maibot_enhancement.get('enable_knowledge_graph', True),
            enable_time_decay=maibot_enhancement.get('enable_time_decay', True),

            target_qq_list=target_settings.get('target_qq_list', []),
            target_blacklist=target_settings.get('target_blacklist', []),
            learning_ignore_patterns=target_settings.get('learning_ignore_patterns', []),
            current_persona_name=target_settings.get('current_persona_name', ''),

            filter_provider_id=filter_provider_id,
            refine_provider_id=refine_provider_id,
            reinforce_provider_id=reinforce_provider_id,

            # v2 Architecture
            embedding_provider_id=v2_settings.get('embedding_provider_id', None),
            rerank_provider_id=v2_settings.get('rerank_provider_id', None),
            rerank_top_k=v2_settings.get('rerank_top_k', 5),
            rerank_min_candidates=v2_settings.get('rerank_min_candidates', 3),
            provider_retry_interval_seconds=v2_settings.get(
                'provider_retry_interval_seconds', 10.0
            ),
            enable_realtime_v2_processing=v2_settings.get(
                'enable_realtime_v2_processing', False
            ),
            knowledge_engine=v2_settings.get('knowledge_engine', 'legacy'),
            lightrag_query_mode=v2_settings.get('lightrag_query_mode', 'local'),
            lightrag_enable_llm_cache=v2_settings.get(
                'lightrag_enable_llm_cache', False
            ),
            memory_engine=v2_settings.get('memory_engine', 'legacy'),

            # 功能融合设置
            delegate_memory_to_livingmemory=integration_settings.get('delegate_memory_to_livingmemory', True),
            livingmemory_plugin_name=integration_settings.get('livingmemory_plugin_name', 'LivingMemory'),
            disable_local_memory_when_delegated=integration_settings.get('disable_local_memory_when_delegated', True),
            delegate_reply_to_group_chat_plus=integration_settings.get('delegate_reply_to_group_chat_plus', True),
            group_chat_plus_plugin_name=integration_settings.get('group_chat_plus_plugin_name', 'astrbot_plugin_group_chat_plus'),
            delegate_reply_to_livinghello=integration_settings.get('delegate_reply_to_livinghello', False),
            livinghello_plugin_name=integration_settings.get('livinghello_plugin_name', 'LivingHello'),
            disable_local_reply_when_delegated=integration_settings.get('disable_local_reply_when_delegated', True),

            learning_interval_hours=learning_params.get('learning_interval_hours', 6),
            enable_learning_sweep=learning_params.get('enable_learning_sweep', False),
            min_messages_for_learning=learning_params.get('min_messages_for_learning', 50),
            max_messages_per_batch=learning_params.get('max_messages_per_batch', 200),
            expression_learning_trigger_messages=learning_params.get('expression_learning_trigger_messages', 10),
            expression_learning_min_interval_seconds=learning_params.get('expression_learning_min_interval_seconds', 3600),
            topic_detection_interval_messages=learning_params.get('topic_detection_interval_messages', 10),
            topic_detection_min_interval_seconds=learning_params.get('topic_detection_min_interval_seconds', 300),

            message_min_length=filter_params.get('message_min_length', 5),
            message_max_length=filter_params.get('message_max_length', 500),
            confidence_threshold=filter_params.get('confidence_threshold', 0.7),
            relevance_threshold=filter_params.get('relevance_threshold', 0.6),

            style_analysis_batch_size=style_analysis.get('style_analysis_batch_size', 100),
            style_update_threshold=style_analysis.get('style_update_threshold', 0.6),

            # 消息统计 (这个字段通常不是从外部配置加载，而是内部维护的，这里保留默认值)
            total_messages_collected=0,

            enable_ml_analysis=ml_settings.get('enable_ml_analysis', True),
            max_ml_sample_size=ml_settings.get('max_ml_sample_size', 100),
            ml_cache_timeout_hours=ml_settings.get('ml_cache_timeout_hours', 1),

            auto_backup_enabled=persona_backup_settings.get('auto_backup_enabled', True),
            backup_interval_hours=persona_backup_settings.get('backup_interval_hours', 24),
            max_backups_per_group=persona_backup_settings.get('max_backups_per_group', 10),
            auto_apply_approved_persona=advanced_settings.get('auto_apply_approved_persona', False),

            debug_mode=debug_mode,
            log_level=advanced_settings.get('log_level', 'debug' if debug_mode else 'info'),
            save_raw_messages=advanced_settings.get('save_raw_messages', True),
            auto_backup_interval_days=advanced_settings.get('auto_backup_interval_days', 7),

            # 好感度系统配置
            enable_affection_system=affection_settings.get('enable_affection_system', True),
            max_total_affection=affection_settings.get('max_total_affection', 250),
            max_user_affection=affection_settings.get('max_user_affection', 100),
            affection_decay_rate=affection_settings.get('affection_decay_rate', 0.95),
            affection_scope=_normalize_affection_scope(
                affection_settings.get('affection_scope', 'per_group')
            ),
            daily_mood_change=affection_settings.get('daily_mood_change', True),
            mood_affect_affection=affection_settings.get('mood_affect_affection', True),

            # 情绪与学习联动配置
            enable_emotion_learning_gate=emotion_gate_settings.get('enable_emotion_learning_gate', True),
            emotion_gate_threshold=emotion_gate_settings.get('emotion_gate_threshold', 0.3),
            enable_expression_forgetting=emotion_gate_settings.get('enable_expression_forgetting', True),
            forgetting_cycle_days=emotion_gate_settings.get('forgetting_cycle_days', 7),
            forgetting_grace_days=emotion_gate_settings.get('forgetting_grace_days', 14),
            forgetting_protect_global_jargon=emotion_gate_settings.get('forgetting_protect_global_jargon', True),
            forgetting_negative_fast_track=emotion_gate_settings.get('forgetting_negative_fast_track', True),

            # 情绪系统配置
            enable_daily_mood=mood_settings.get('enable_daily_mood', True),
            enable_startup_random_mood=mood_settings.get('enable_startup_random_mood', True),
            mood_change_hour=mood_settings.get('mood_change_hour', 6),
            mood_persistence_hours=mood_settings.get('mood_persistence_hours', 24),
        mood_half_life_minutes=float(mood_settings.get('mood_half_life_minutes', 0) or 0),
        mood_fade_threshold=float(mood_settings.get('mood_fade_threshold', 0) or 0),
        mood_max_concurrent=int(mood_settings.get('mood_max_concurrent', 1) or 1),
        mood_startup_respect_existing=bool(mood_settings.get('mood_startup_respect_existing', False)),

            # PersonaUpdater配置
            persona_merge_strategy=persona_evolution_settings.get(
                'persona_merge_strategy',
                config.get('persona_merge_strategy', 'smart'),
            ),
            max_mood_imitation_dialogs=persona_evolution_settings.get(
                'max_mood_imitation_dialogs',
                config.get('max_mood_imitation_dialogs', 20),
            ),
            enable_persona_evolution=persona_evolution_settings.get(
                'enable_persona_evolution',
                config.get('enable_persona_evolution', True),
            ),
            persona_compatibility_threshold=persona_evolution_settings.get(
                'persona_compatibility_threshold',
                config.get('persona_compatibility_threshold', 0.6),
            ),
            use_persona_manager_updates=persona_evolution_settings.get('use_persona_manager_updates', True),
            auto_apply_persona_updates=persona_evolution_settings.get('auto_apply_persona_updates', True),
            persona_update_backup_enabled=persona_evolution_settings.get('persona_update_backup_enabled', True),

            # API设置
            api_key=api_settings.get('api_key', ''),
            enable_api_auth=api_settings.get('enable_api_auth', False),

            # 数据库设置
            db_type=database_settings.get('db_type', DEFAULT_DB_TYPE),
            mysql_host=database_settings.get('mysql_host', 'localhost'),
            mysql_port=database_settings.get('mysql_port', 3306),
            mysql_user=database_settings.get('mysql_user', 'root'),
            mysql_password=database_settings.get('mysql_password', ''),
            mysql_database=database_settings.get('mysql_database', 'astrbot_self_learning'),
            postgresql_host=database_settings.get('postgresql_host', 'localhost'),
            postgresql_port=database_settings.get('postgresql_port', 5432),
            postgresql_user=database_settings.get('postgresql_user', 'postgres'),
            postgresql_password=database_settings.get('postgresql_password', ''),
            postgresql_database=database_settings.get('postgresql_database', 'astrbot_self_learning'),
            postgresql_schema=database_settings.get('postgresql_schema', 'public'),
            max_connections=database_settings.get('max_connections', 10),
            min_connections=database_settings.get('min_connections', 2),

            # 重构功能配置
            # 强制使用 SQLAlchemy ORM，忽略配置文件中的设置
            use_sqlalchemy=True, # 硬编码为 True
            enable_memory_cleanup=runtime_internal_settings.get(
                'enable_memory_cleanup',
                advanced_settings.get('enable_memory_cleanup', True),
            ),
            memory_cleanup_days=runtime_internal_settings.get(
                'memory_cleanup_days',
                advanced_settings.get('memory_cleanup_days', 30),
            ),
            memory_importance_threshold=runtime_internal_settings.get(
                'memory_importance_threshold',
                advanced_settings.get('memory_importance_threshold', 0.3),
            ),
            shutdown_step_timeout=runtime_internal_settings.get('shutdown_step_timeout', 8),
            task_cancel_timeout=runtime_internal_settings.get('task_cancel_timeout', 3),
            service_stop_timeout=runtime_internal_settings.get('service_stop_timeout', 5),
            enable_llm_hooks=runtime_internal_settings.get('enable_llm_hooks', False),
            llm_hook_context_timeout=float(runtime_internal_settings.get('llm_hook_context_timeout', 3.0)),
            enable_command_pass_through=runtime_internal_settings.get(
                'enable_command_pass_through', True
            ),
            enable_diversity_injection=runtime_internal_settings.get(
                'enable_diversity_injection', True
            ),
            enable_psychological_injection=runtime_internal_settings.get(
                'enable_psychological_injection', True
            ),
            llm_hook_injection_target=runtime_internal_settings.get(
                'llm_hook_injection_target',
                CACHE_FRIENDLY_LLM_HOOK_TARGET,
            ),

            # 社交上下文注入设置
            enable_social_context_injection=social_context_settings.get('enable_social_context_injection', True),
            include_social_relations=social_context_settings.get('include_social_relations', True),
            include_affection_info=social_context_settings.get('include_affection_info', True),
            include_mood_info=social_context_settings.get('include_mood_info', True),
            context_injection_position=social_context_settings.get('context_injection_position', 'end'),
            expression_patterns_hours=social_context_settings.get('expression_patterns_hours', 24),

            # 目标驱动对话设置
            enable_goal_driven_chat=goal_driven_chat_settings.get('enable_goal_driven_chat', False),
            goal_session_timeout_hours=goal_driven_chat_settings.get('goal_session_timeout_hours', 24),
            goal_auto_detect=goal_driven_chat_settings.get('goal_auto_detect', True),
            goal_max_conversation_history=goal_driven_chat_settings.get('goal_max_conversation_history', 40),

            # Repository数据访问层配置
            default_review_limit=repository_settings.get('default_review_limit', 50),
            default_pattern_limit=repository_settings.get('default_pattern_limit', 10),
            default_memory_limit=repository_settings.get('default_memory_limit', 50),
            default_affection_limit=repository_settings.get('default_affection_limit', 50),
            default_social_limit=repository_settings.get('default_social_limit', 50),
            default_psychological_limit=repository_settings.get('default_psychological_limit', 20),
            max_interaction_batch_size=repository_settings.get('max_interaction_batch_size', 100),
            top_patterns_limit=repository_settings.get('top_patterns_limit', 10),
            recent_interactions_limit=repository_settings.get('recent_interactions_limit', 20),
            trend_analysis_days=repository_settings.get('trend_analysis_days', 7),

            # 传入数据目录 - 优先级：外部传入 > 配置文件 > 存储设置 > 默认值
            data_dir=data_dir if data_dir else storage_settings.get('data_dir', DEFAULT_DATA_DIR)
        )

    @classmethod
    def create_from_runtime_sources(
        cls,
        config: dict,
        data_dir: Optional[str] = None,
        config_file: Optional[str] = None,
        astrbot_config_file: Optional[str] = None,
    ) -> 'PluginConfig':
        """Create config from the single AstrBot plugin settings source."""
        if config_file and os.path.exists(os.fspath(config_file)):
            logger.info(
                "检测到旧版 WebUI 配置副本，运行时已忽略该文件，"
                f"统一使用 AstrBot 插件配置: {config_file}"
            )
        return cls.create_from_config(config or {}, data_dir=data_dir)

    @classmethod
    def create_default(cls) -> 'PluginConfig':
        """创建默认配置"""
        return cls()

    def to_dict(self) -> dict:
        """转换为字典格式"""
        return self.model_dump()

    def validate_config(self) -> List[str]:
        """验证配置有效性，返回错误信息列表"""
        errors = []

        if self.learning_interval_hours <= 0:
            errors.append("学习间隔必须大于0小时")

        if self.min_messages_for_learning <= 0:
            errors.append("最少学习消息数量必须大于0")

        if self.max_messages_per_batch <= 0:
            errors.append("每批最大消息数量必须大于0")

        if self.expression_learning_trigger_messages <= 0:
            errors.append("表达方式学习触发消息数必须大于0")

        if self.expression_learning_min_interval_seconds < 0:
            errors.append("表达方式学习最小触发间隔不能小于0秒")

        if self.topic_detection_interval_messages <= 0:
            errors.append("话题检测触发消息数必须大于0")

        if self.topic_detection_min_interval_seconds < 0:
            errors.append("话题检测最小触发间隔不能小于0秒")

        if self.provider_retry_interval_seconds <= 0:
            errors.append("Provider重试间隔必须大于0秒")

        if self.message_min_length >= self.message_max_length:
            errors.append("消息最小长度必须小于最大长度")

        if not 0 <= self.confidence_threshold <= 1:
            errors.append("置信度阈值必须在0-1之间")

        if not 0 <= self.style_update_threshold <= 1:
            errors.append("风格更新阈值必须在0-1之间")

        if normalize_log_level(self.log_level, fallback="") not in {'error', 'warning', 'info', 'debug', 'trace'}:
            errors.append("日志等级必须是 error、warning、info、debug 或 trace")

        db_type = normalize_db_type(self.db_type)
        if db_type is None:
            errors.append("数据库类型必须是 postgresql、sqlite 或 mysql")
        if db_type == 'mysql' and self.mysql_port <= 0:
            errors.append("MySQL 端口必须大于0")
        if db_type == 'postgresql':
            if self.postgresql_port <= 0:
                errors.append("PostgreSQL 端口必须大于0")
            if not (self.postgresql_schema or '').strip():
                errors.append("PostgreSQL schema 不能为空")

        # 提示性警告而非错误
        errors.extend(f" {warning}" for warning in get_config_cost_warnings(self))

        provider_warnings = []
        if not self.filter_provider_id:
            provider_warnings.append("未配置筛选模型提供商ID，将尝试自动配置或使用备选模型")

        if not self.refine_provider_id:
            provider_warnings.append("未配置提炼模型提供商ID，将尝试自动配置或使用备选模型")

        if not self.reinforce_provider_id:
            provider_warnings.append("未配置强化模型提供商ID，将尝试自动配置或使用备选模型")

        # 只有当没有配置任何Provider时才作为错误
        if not self.filter_provider_id and not self.refine_provider_id and not self.reinforce_provider_id:
            errors.append("至少需要配置一个模型提供商ID，建议在AstrBot中配置Provider并在插件配置中指定")
        elif provider_warnings:
            # 将警告添加到错误列表用于信息展示（但不会阻止插件运行）
            errors.extend([f" {warning}" for warning in provider_warnings])

        return errors

    def save_to_file(self, filepath: str) -> bool:
        """保存配置到文件"""
        try:
            os.makedirs(os.path.dirname(filepath), exist_ok=True)
            with open(filepath, 'w', encoding='utf-8') as f:
                f.write(self.model_dump_json(indent=2))
            logger.info(f"配置已保存到: {filepath}")
            return True
        except Exception as e:
            logger.error(f"保存配置失败: {e}")
            return False

    @classmethod
    def load_from_file(cls, filepath: str, data_dir: Optional[str] = None) -> 'PluginConfig':
        """从文件加载配置"""
        try:
            if os.path.exists(filepath):
                with open(filepath, 'r', encoding='utf-8') as f:
                    config_data = json.load(f)

                # 设置 data_dir
                if data_dir:
                    config_data['data_dir'] = data_dir

                # 创建配置实例（extra="ignore" 会忽略未知字段）
                config = cls.model_validate(config_data)
                logger.info(f"配置已从文件加载: {filepath}")
                return config
            else:
                logger.info(f"配置文件不存在，使用默认配置: {filepath}")
                config = cls()
                if data_dir:
                    config.data_dir = data_dir
                return config
        except Exception as e:
            logger.error(f"加载配置失败: {e}，使用默认配置")
            config = cls()
            if data_dir:
                config.data_dir = data_dir
            return config
