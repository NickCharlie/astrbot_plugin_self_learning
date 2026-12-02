"""Session-aware reply text for user-visible plugin messages.

AstrBot v4.30 added ``Context.get_locale(umo)``, which reports the reply
language configured for a session. The plugin keeps a small bilingual table
instead of translating every call site: each user-visible message has one
stable key, and :func:`render` picks the wording for the active locale.

Frameworks without the locale API (and any lookup failure) resolve to
``zh-CN``, so older AstrBot releases keep their previous single-language
behaviour.
"""

from __future__ import annotations

import string
from typing import Any

from .framework_compat import resolve_locale

DEFAULT_LOCALE = "zh-CN"

# Placeholder syntax shared with Python's ``str.format``: ``{name}`` and
# ``{value:.2f}`` both work, so translations can keep numeric formatting.
_MESSAGES: dict[str, dict[str, str]] = {
    # ---- shared fallbacks -------------------------------------------------
    "common.services_unavailable": {
        "zh-CN": "插件服务未就绪，请检查启动日志",
        "en-US": "Plugin services are not ready. Check the startup log.",
    },
    "common.not_initialized": {
        "zh-CN": "{component}未初始化，请检查启动日志",
        "en-US": "{component} is not initialized. Check the startup log.",
    },
    # ---- learning status --------------------------------------------------
    "status.header": {
        "zh-CN": "自学习插件状态报告 (会话ID: {group_id})：",
        "en-US": "Self-learning status report (session: {group_id}):",
    },
    "status.basic_config": {
        "zh-CN": (
            "基础配置：\n"
            "- 消息抓取: {message_capture}\n"
            "- 自主学习: {auto_learning}\n"
            "- 实时学习: {realtime_learning}\n"
            "- Web界面: {web_interface}"
        ),
        "en-US": (
            "Basic settings:\n"
            "- Message capture: {message_capture}\n"
            "- Auto learning: {auto_learning}\n"
            "- Realtime learning: {realtime_learning}\n"
            "- Web UI: {web_interface}"
        ),
    },
    "status.storage_stats": {
        "zh-CN": (
            "存储统计 (当前会话)：\n"
            "- 原始消息: {raw_messages} 条\n"
            "- 待处理消息: {unprocessed_messages} 条\n"
            "- 筛选过的消息: {filtered_messages} 条"
        ),
        "en-US": (
            "Storage (current session):\n"
            "- Raw messages: {raw_messages}\n"
            "- Pending messages: {unprocessed_messages}\n"
            "- Filtered messages: {filtered_messages}"
        ),
    },
    "status.scheduler": {
        "zh-CN": "调度状态 (当前会话): {status}",
        "en-US": "Scheduler (current session): {status}",
    },
    "status.persona_config": {
        "zh-CN": "人格更新配置：",
        "en-US": "Persona update settings:",
    },
    "status.update_mode": {
        "zh-CN": "• 更新方式: {mode}",
        "en-US": "• Update mode: {mode}",
    },
    "status.mode_manager": {
        "zh-CN": "PersonaManager 模式",
        "en-US": "PersonaManager mode",
    },
    "status.mode_legacy": {
        "zh-CN": "传统文件模式",
        "en-US": "Legacy file mode",
    },
    "status.pm_state": {
        "zh-CN": "• PersonaManager 状态: {state}",
        "en-US": "• PersonaManager state: {state}",
    },
    "status.auto_apply": {
        "zh-CN": "• 自动应用更新: {state}",
        "en-US": "• Apply updates automatically: {state}",
    },
    "status.backup_before_update": {
        "zh-CN": "• 更新前备份: {state}",
        "en-US": "• Back up before updating: {state}",
    },
    "status.capture_settings": {
        "zh-CN": "抓取设置：\n- 目标 QQ: {target_qq}\n- 当前人格: {current_persona}",
        "en-US": "Capture settings:\n- Target QQ: {target_qq}\n- Current persona: {current_persona}",
    },
    "status.all_users": {"zh-CN": "全部用户", "en-US": "all users"},
    "status.model_config": {
        "zh-CN": "模型配置：\n- 筛选模型: {filter_model}\n- 提炼模型: {refine_model}",
        "en-US": "Models:\n- Filter model: {filter_model}\n- Refine model: {refine_model}",
    },
    "status.not_configured": {"zh-CN": "未配置", "en-US": "not configured"},
    "status.no_framework_provider": {
        "zh-CN": "未配置框架 Provider",
        "en-US": "no framework provider configured",
    },
    "status.learning_stats": {
        "zh-CN": (
            "学习统计 (当前会话)：\n"
            "- 总收集消息: {total_messages}\n"
            "- 筛选消息: {filtered_messages}\n"
            "- 风格更新次数: {style_updates}\n"
            "- 最后学习时间: {last_learning_time}"
        ),
        "en-US": (
            "Learning (current session):\n"
            "- Collected messages: {total_messages}\n"
            "- Filtered messages: {filtered_messages}\n"
            "- Style updates: {style_updates}\n"
            "- Last run: {last_learning_time}"
        ),
    },
    "status.never_executed": {"zh-CN": "从未执行", "en-US": "never"},
    "status.unknown": {"zh-CN": "未知", "en-US": "unknown"},
    "status.enabled": {"zh-CN": "启用", "en-US": "on"},
    "status.disabled": {"zh-CN": "禁用", "en-US": "off"},
    "status.available": {"zh-CN": "可用", "en-US": "available"},
    "status.unavailable": {"zh-CN": "不可用", "en-US": "unavailable"},
    "status.running": {"zh-CN": "运行中", "en-US": "running"},
    "status.stopped": {"zh-CN": "已停止", "en-US": "stopped"},
    "status.query_failed": {
        "zh-CN": "查询学习状态失败：{error}",
        "en-US": "Failed to read learning status: {error}",
    },
    # ---- learning control -------------------------------------------------
    "learning.insufficient": {
        "zh-CN": "未处理消息数量不足（{count}/{required}），无法开始学习",
        "en-US": (
            "Not enough pending messages ({count}/{required}); "
            "learning did not start."
        ),
    },
    "learning.batch_started": {
        "zh-CN": "开始执行学习批次，处理 {count} 条未处理消息…",
        "en-US": "Running a learning batch over {count} pending messages…",
    },
    "learning.batch_done": {
        "zh-CN": "学习批次执行完成",
        "en-US": "Learning batch finished.",
    },
    "learning.batch_failed": {
        "zh-CN": "学习批次执行失败：{error}",
        "en-US": "Learning batch failed: {error}",
    },
    "learning.force_busy": {
        "zh-CN": "会话 {group_id} 的强制学习正在进行中，请等待完成",
        "en-US": "A forced learning cycle is already running for {group_id}.",
    },
    "learning.started": {
        "zh-CN": "自动学习已启动 (会话: {group_id})",
        "en-US": "Auto learning started (session: {group_id}).",
    },
    "learning.running": {
        "zh-CN": "自动学习已在运行中 (会话: {group_id})",
        "en-US": "Auto learning is already running (session: {group_id}).",
    },
    "learning.stopped": {
        "zh-CN": "自动学习已停止 (会话: {group_id})",
        "en-US": "Auto learning stopped (session: {group_id}).",
    },
    "learning.force_start": {
        "zh-CN": "开始强制学习周期 (会话: {group_id})…",
        "en-US": "Starting a forced learning cycle (session: {group_id})…",
    },
    "learning.force_complete": {
        "zh-CN": "强制学习周期完成 (会话: {group_id})",
        "en-US": "Forced learning cycle finished (session: {group_id}).",
    },
    "learning.start_failed": {
        "zh-CN": "启动学习失败：{error}",
        "en-US": "Failed to start learning: {error}",
    },
    "learning.stop_failed": {
        "zh-CN": "停止学习失败：{error}",
        "en-US": "Failed to stop learning: {error}",
    },
    "learning.force_failed": {
        "zh-CN": "强制学习失败：{error}",
        "en-US": "Forced learning failed: {error}",
    },
    # ---- affection --------------------------------------------------------
    "affection.disabled": {
        "zh-CN": "好感度系统未启用",
        "en-US": "The affection system is disabled.",
    },
    "affection.header": {
        "zh-CN": "好感度系统状态 (会话: {group_id})：",
        "en-US": "Affection status (session: {group_id}):",
    },
    "affection.user_level": {
        "zh-CN": "你的好感度：{user_level}/{max_affection}",
        "en-US": "Your affection: {user_level}/{max_affection}",
    },
    "affection.total": {
        "zh-CN": "总好感度：{total_affection}/{max_total_affection}",
        "en-US": "Total affection: {total_affection}/{max_total_affection}",
    },
    "affection.user_count": {
        "zh-CN": "用户数量：{user_count}",
        "en-US": "Users: {user_count}",
    },
    "affection.current_mood": {
        "zh-CN": "当前情绪：",
        "en-US": "Current mood:",
    },
    "affection.no_mood": {
        "zh-CN": "- 暂无情绪状态",
        "en-US": "- No mood recorded",
    },
    "affection.mood_type": {"zh-CN": "- 类型：{mood_type}", "en-US": "- Type: {mood_type}"},
    "affection.mood_intensity": {
        "zh-CN": "- 强度：{intensity:.2f}",
        "en-US": "- Intensity: {intensity:.2f}",
    },
    "affection.mood_description": {
        "zh-CN": "- 描述：{description}",
        "en-US": "- Description: {description}",
    },
    "affection.top_users": {"zh-CN": "好感度排行榜：", "en-US": "Affection ranking:"},
    "affection.user_rank": {
        "zh-CN": "{rank}. 用户 {user_id}：{affection_level} 点",
        "en-US": "{rank}. {user_id}: {affection_level}",
    },
    "affection.status_failed": {
        "zh-CN": "获取好感度状态失败：{error}",
        "en-US": "Failed to read affection status: {error}",
    },
    "affection.manager_missing": {
        "zh-CN": "好感度管理器未初始化，请检查启动日志",
        "en-US": "The affection manager is not initialized. Check the startup log.",
    },
    # ---- mood -------------------------------------------------------------
    "mood.usage": {
        "zh-CN": (
            "使用方法：/set_mood <mood_type>\n"
            "可用情绪: happy, sad, excited, calm, angry, "
            "anxious, playful, serious, nostalgic, curious"
        ),
        "en-US": (
            "Usage: /set_mood <mood_type>\n"
            "Available moods: happy, sad, excited, calm, angry, "
            "anxious, playful, serious, nostalgic, curious"
        ),
    },
    "mood.invalid": {
        "zh-CN": "无效的情绪类型。有效选项: {valid_moods}",
        "en-US": "Invalid mood. Valid options: {valid_moods}",
    },
    "mood.success": {
        "zh-CN": (
            "已设置新的情绪状态：\n类型: {mood_type}\n"
            "强度: {intensity:.2f}\n描述: {description}"
        ),
        "en-US": (
            "Mood updated:\nType: {mood_type}\n"
            "Intensity: {intensity:.2f}\nDescription: {description}"
        ),
    },
    "mood.set_failed": {
        "zh-CN": "设置情绪失败：{error}",
        "en-US": "Failed to set mood: {error}",
    },
    "mood.updater_missing": {
        "zh-CN": "临时人格更新器未初始化，无法设置情绪",
        "en-US": "The temporary persona updater is not initialized; cannot set a mood.",
    },
    "mood.manager_missing": {
        "zh-CN": "好感度管理器未初始化，无法设置情绪",
        "en-US": "The affection manager is not initialized; cannot set a mood.",
    },
    "mood.applied": {
        "zh-CN": "情绪状态已设置为：{mood_type}\n描述：{description}",
        "en-US": "Mood set to {mood_type}.\nDescription: {description}",
    },
    "mood.not_visible_warning": {
        "zh-CN": "注意：情绪状态可能无法在状态查询中正确显示",
        "en-US": "Note: the mood may not show up correctly in status queries.",
    },
    "mood.apply_failed": {
        "zh-CN": "设置情绪状态失败",
        "en-US": "Failed to set the mood.",
    },
    # ---- remember ---------------------------------------------------------
    "remember.service_missing": {
        "zh-CN": "remember 服务未初始化，请检查启动日志",
        "en-US": "The remember service is not initialized. Check the startup log.",
    },
    "remember.usage": {
        "zh-CN": (
            "使用方法：/remember <引用或上下文> => <期望表达示例>\n"
            "也可只写：/remember <需要记住的上下文>"
        ),
        "en-US": (
            "Usage: /remember <quoted context or text> => <expected wording>\n"
            "You can also send just: /remember <context to remember>"
        ),
    },
    "remember.failed": {
        "zh-CN": "remember 失败：{error}",
        "en-US": "remember failed: {error}",
    },
    "remember.success": {
        "zh-CN": (
            "已记住这段对话上下文，并同步到表达方式和对话示例。\n"
            "• memory_id: {memory_id}\n"
            "• exemplar_id: {exemplar_id}\n"
            "• style_review_id: {style_review_id}"
        ),
        "en-US": (
            "Context remembered and linked to expression patterns and examples.\n"
            "• memory_id: {memory_id}\n"
            "• exemplar_id: {exemplar_id}\n"
            "• style_review_id: {style_review_id}"
        ),
    },
    "remember.blocked": {
        "zh-CN": (
            "该群已被 LivingMemory 记忆黑名单拦截，未写入长期记忆；"
            "表达方式和对话示例仍已保存。\n"
            "• memory_id: {memory_id}\n"
            "• exemplar_id: {exemplar_id}\n"
            "• style_review_id: {style_review_id}"
        ),
        "en-US": (
            "This group is on the LivingMemory denylist, so long-term memory "
            "was skipped; expression patterns and examples were still saved.\n"
            "• memory_id: {memory_id}\n"
            "• exemplar_id: {exemplar_id}\n"
            "• style_review_id: {style_review_id}"
        ),
    },
    "remember.memory_blocked": {
        "zh-CN": "未写入（黑名单）",
        "en-US": "not written (denylisted)",
    },
    "remember.not_generated": {"zh-CN": "未生成", "en-US": "not generated"},
    # ---- RAG cache --------------------------------------------------------
    "rag.not_lightrag": {
        "zh-CN": "当前知识引擎不是 lightrag，无需清理 LightRAG 缓存",
        "en-US": "The current knowledge engine is not lightrag; nothing to clear.",
    },
    "rag.clearing": {
        "zh-CN": "正在清理 LightRAG LLM 响应缓存…",
        "en-US": "Clearing the LightRAG LLM response cache…",
    },
    "rag.cleared_scoped": {
        "zh-CN": "清理完成：指定 {requested} 个会话，涉及 {cleared} 个会话，释放 {freed_mb:.1f} MB",
        "en-US": "Done: {requested} requested, {cleared} cleared, {freed_mb:.1f} MB freed.",
    },
    "rag.cleared_all": {
        "zh-CN": "清理完成：{cleared} 个会话，释放 {freed_mb:.1f} MB",
        "en-US": "Done: {cleared} sessions cleared, {freed_mb:.1f} MB freed.",
    },
    "rag.cleared_groups": {
        "zh-CN": "涉及会话: {groups}",
        "en-US": "Sessions: {groups}",
    },
    "rag.failed_entry": {"zh-CN": "失败: {error}", "en-US": "Failed: {error}"},
    "rag.clean_failed": {
        "zh-CN": "清理 LightRAG 缓存失败：{error}",
        "en-US": "Failed to clear the LightRAG cache: {error}",
    },
}


def _formatter_keys(template: str) -> set[str]:
    """Return the placeholder names a template expects."""
    keys: set[str] = set()
    for _, field_name, _, _ in string.Formatter().parse(template):
        if field_name:
            keys.add(field_name.split(".", 1)[0].split("[", 1)[0])
    return keys


def render(key: str, locale: str = DEFAULT_LOCALE, **params: Any) -> str:
    """Render a user-visible message for *locale*.

    Args:
        key: Stable message key, e.g. ``"affection.disabled"``.
        locale: Reply language; unknown locales fall back to ``zh-CN``.
        **params: Values interpolated into the template.

    Returns:
        The localized message. Missing translations, unknown keys and
        templates that cannot be formatted degrade to the key itself, so a
        reply never raises inside a command handler.
    """
    entry = _MESSAGES.get(key)
    if entry is None:
        return key
    template = entry.get(locale) or entry.get(DEFAULT_LOCALE) or key
    missing = _formatter_keys(template) - set(params)
    if missing:
        return template
    try:
        return template.format(**params)
    except (KeyError, IndexError, ValueError):
        return template


async def locale_for_event(context: Any, event: Any) -> str:
    """Resolve the reply locale of the session *event* belongs to."""
    umo = getattr(event, "unified_msg_origin", None)
    return await resolve_locale(context, umo if isinstance(umo, str) else None)


class ReplyTranslator:
    """Render plugin replies in the locale of the session they answer.

    Commands resolve the locale once per invocation and then render every
    line through the same translator, so a status report cannot mix
    languages even if the session setting changes mid-command.
    """

    def __init__(self, locale: str = DEFAULT_LOCALE) -> None:
        self.locale = locale

    @classmethod
    async def for_event(cls, context: Any, event: Any) -> "ReplyTranslator":
        """Build a translator bound to *event*'s session locale."""
        return cls(await locale_for_event(context, event))

    def __call__(self, key: str, **params: Any) -> str:
        """Render one message in this translator's locale."""
        return render(key, self.locale, **params)
