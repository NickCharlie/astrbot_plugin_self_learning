"""
Repository 层 - 数据访问对象
提供对数据库的统一访问接口
"""

from .base_repository import BaseRepository
from .shadow_profile_repository import ShadowProfileRepository

# 好感度相关
from .affection_repository import (
    AffectionRepository,
    DiversityRepository
)

# 记忆相关
from .memory_repository import MemoryRepository

# 心理状态相关
from .psychological_repository import (
    PsychologicalStateRepository,
    PsychologicalComponentRepository,
    PsychologicalHistoryRepository
)

# 社交关系相关
from .social_repository import (
    SocialProfileRepository,
    SocialRelationComponentRepository,
    SocialRelationHistoryRepository
)

# 学习系统相关
from .learning_repository import (
    PersonaLearningReviewRepository,
    StyleLearningReviewRepository,
    LearningBatchRepository,
    LearningSessionRepository
)

# 人格系统相关
from .persona_repository import PersonaAttributeWeightRepository

# 消息与对话系统相关
from .message_repository import ConversationTopicClusteringRepository

# 黑话与表达系统相关
from .jargon_repository import (
    JargonRepository
)
from .jargon_expression_repository import JargonUsageFrequencyRepository

# 原始消息/筛选消息/Bot消息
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

__all__ = [
    'BaseRepository',
    'ShadowProfileRepository',

    # 好感度系统
    'AffectionRepository',
    'DiversityRepository',

    # 记忆系统
    'MemoryRepository',

    # 心理状态系统
    'PsychologicalStateRepository',
    'PsychologicalComponentRepository',
    'PsychologicalHistoryRepository',

    # 社交关系系统
    'SocialProfileRepository',
    'SocialRelationComponentRepository',
    'SocialRelationHistoryRepository',

    # 学习系统
    'PersonaLearningReviewRepository',
    'StyleLearningReviewRepository',
    'LearningBatchRepository',
    'LearningSessionRepository',

    # 人格系统
    'PersonaAttributeWeightRepository',

    # 消息与对话系统
    'ConversationTopicClusteringRepository',

    # 黑话与表达系统
    'JargonRepository',
    'JargonUsageFrequencyRepository',

    # 消息三层
    'RawMessageRepository',
    'FilteredMessageRepository',
    'BotMessageRepository',

    # 用户画像/偏好
    'UserProfileRepository',
    'UserPreferencesRepository',

    # 情绪/风格/Bot 情绪
    'EmotionProfileRepository',
    'StyleProfileRepository',
    'BotMoodRepository',

    # 人格备份
    'PersonaBackupRepository',
]
