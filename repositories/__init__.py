"""
Repository 层 - 数据访问对象

只保留领域 Facade 实际实例化的 Repository。Facade 直接写 SQL 的领域
（黑话、人格权重、对话聚类等）不再保留空转的 Repository 包装。
"""

from .base_repository import BaseRepository
from .shadow_profile_repository import ShadowProfileRepository

# 好感度
from .affection_repository import AffectionRepository

# 记忆
from .memory_repository import MemoryRepository

# 心理状态
from .psychological_repository import (
    PsychologicalStateRepository,
    PsychologicalComponentRepository,
    PsychologicalHistoryRepository
)

# 社交关系
from .social_repository import SocialRelationComponentRepository

# 学习系统
from .learning_repository import StyleLearningReviewRepository

# 消息三层
from .raw_message_repository import RawMessageRepository
from .filtered_message_repository import FilteredMessageRepository
from .bot_message_repository import BotMessageRepository

# 用户画像/偏好
from .user_profile_repository import UserProfileRepository
from .user_preferences_repository import UserPreferencesRepository

# 情绪画像 / 风格画像 / Bot 情绪
from .emotion_profile_repository import EmotionProfileRepository
from .style_profile_repository import StyleProfileRepository
from .bot_mood_repository import BotMoodRepository

# 人格备份
from .persona_backup_repository import PersonaBackupRepository

# 表达模式
from .expression_repository import ExpressionPatternRepository

# 对话目标
from .conversation_goal_repository import ConversationGoalRepository

# 强化学习
from .reinforcement_repository import (
    ReinforcementLearningRepository,
    PersonaFusionRepository,
    StrategyOptimizationRepository
)

__all__ = [
    'BaseRepository',
    'ShadowProfileRepository',
    'AffectionRepository',
    'MemoryRepository',
    'PsychologicalStateRepository',
    'PsychologicalComponentRepository',
    'PsychologicalHistoryRepository',
    'SocialRelationComponentRepository',
    'StyleLearningReviewRepository',
    'RawMessageRepository',
    'FilteredMessageRepository',
    'BotMessageRepository',
    'UserProfileRepository',
    'UserPreferencesRepository',
    'EmotionProfileRepository',
    'StyleProfileRepository',
    'BotMoodRepository',
    'PersonaBackupRepository',
    'ExpressionPatternRepository',
    'ConversationGoalRepository',
    'ReinforcementLearningRepository',
    'PersonaFusionRepository',
    'StrategyOptimizationRepository',
]
