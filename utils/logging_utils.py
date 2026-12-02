"""Logging helpers for the plugin."""

from __future__ import annotations

import importlib
from typing import Any, Optional


_logging = importlib.import_module("logging")
TRACE_LEVEL = 5
_PLUGIN_LOGGER_NAME = "astrbot_plugin_self_learning"
_PLUGIN_TAG = "[Plug]"
_FILTER_FLAG = "_self_learning_log_record_defaults"

# AstrBot 给每个插件准备的名字为 ``astrbot.plugin.<插件名>`` 的 logger，WebUI
# 日志页的「插件」筛选和每插件日志等级都按这个前缀（core/log.py 的
# PLUGIN_LOGGER_PREFIX）。这里直接按 metadata.yaml 的 name 取 logger，而不是
# 走 ``astrbot.api.logger`` 的调用方推断：那个推断按 ``star_map`` 的包前缀
# 匹配，任何插件往 star_map 写错一个前缀键（实测
# astrbot_plugin_irmia_devkit 就把 ``data.plugins.astrbot_plugin_irmia_devkit``
# 当键写入），本插件日志就会被算到对方名下。用固定名字后归属只取决于本插件。
_PLUGIN_LOGGER_FULL_NAME = f"astrbot.plugin.{_PLUGIN_LOGGER_NAME}"
_LEGACY_LOGGER_NAME = "self_learning"
"""Pre-5.0 child-logger prefix, still accepted by ``get_astrbot_logger``."""


def _trace(self: Any, message, *args, **kwargs) -> None:
    if self.isEnabledFor(TRACE_LEVEL):
        self._log(TRACE_LEVEL, message, args, **kwargs)


_logging.addLevelName(TRACE_LEVEL, "TRACE")
if not hasattr(_logging.Logger, "trace"):
    _logging.Logger.trace = _trace  # type: ignore[attr-defined]

_LOG_LEVELS = {
    "trace": TRACE_LEVEL,
    "error": _logging.ERROR,
    "warning": _logging.WARNING,
    "info": _logging.INFO,
    "debug": _logging.DEBUG,
}

_LEVEL_ALIASES = {
    "warn": "warning",
    "err": "error",
    "fatal": "error",
    "critical": "error",
}


class _AstrBotRecordDefaults(_logging.Filter):
    """Ensure plugin child loggers satisfy AstrBot's formatter fields."""

    def filter(self, record: Any) -> bool:
        if not hasattr(record, "plugin_tag"):
            record.plugin_tag = _PLUGIN_TAG
        if not hasattr(record, "short_levelname"):
            record.short_levelname = record.levelname[:4].upper()
        if not hasattr(record, "astrbot_version_tag"):
            record.astrbot_version_tag = ""
        if not hasattr(record, "source_file"):
            record.source_file = record.name
        if not hasattr(record, "source_line"):
            record.source_line = record.lineno
        if not hasattr(record, "is_trace"):
            record.is_trace = record.levelno == TRACE_LEVEL
        if not hasattr(record, "ansi_prefix"):
            record.ansi_prefix = ""
        if not hasattr(record, "ansi_reset"):
            record.ansi_reset = ""
        return True


def _ensure_record_defaults(logger_obj: Any) -> Any:
    has_filter = any(getattr(existing, _FILTER_FLAG, False) for existing in logger_obj.filters)
    if not has_filter:
        record_filter = _AstrBotRecordDefaults()
        setattr(record_filter, _FILTER_FLAG, True)
        logger_obj.addFilter(record_filter)
    return logger_obj


def normalize_log_level(
    level_name: Optional[str],
    *,
    debug_mode: bool = False,
    fallback: str = "info",
) -> str:
    """Return a supported lowercase log level name."""
    candidate = str(level_name or "").strip().lower()
    candidate = _LEVEL_ALIASES.get(candidate, candidate)

    if not candidate:
        return "debug" if debug_mode else fallback

    if candidate in _LOG_LEVELS:
        return candidate

    return "debug" if debug_mode else fallback


def resolve_log_level(
    level_name: Optional[str],
    *,
    debug_mode: bool = False,
    fallback: str = "info",
) -> int:
    """Return the numeric logging level."""
    normalized = normalize_log_level(
        level_name,
        debug_mode=debug_mode,
        fallback=fallback,
    )
    return _LOG_LEVELS[normalized]


def apply_astrbot_log_level(
    level_name: Optional[str],
    *,
    debug_mode: bool = False,
    fallback: str = "info",
) -> str:
    """Apply the selected level to this plugin's AstrBot logger tree."""
    normalized = normalize_log_level(
        level_name,
        debug_mode=debug_mode,
        fallback=fallback,
    )
    _logging.getLogger(_PLUGIN_LOGGER_FULL_NAME).setLevel(_LOG_LEVELS[normalized])
    return normalized


def get_astrbot_logger(name: Optional[str] = None) -> Any:
    """Return a logger under AstrBot's per-plugin namespace.

    The logger is always ``astrbot.plugin.astrbot_plugin_self_learning`` with
    *name* appended as a child suffix. That prefix is what the framework tags
    as this plugin's records, it still propagates to the root ``astrbot``
    handlers on older releases, and it keeps the plugin's own level setting
    isolated from other plugins.

    Args:
        name: Optional child suffix, e.g. ``"monitoring.trace"``. A leading
            plugin name (``astrbot_plugin_self_learning.``) or the legacy
            ``self_learning.`` prefix is stripped, so existing call sites keep
            working unchanged.
    """
    logger_name = _PLUGIN_LOGGER_FULL_NAME
    suffix = str(name or "").strip(".")
    for prefix in (_PLUGIN_LOGGER_NAME, _LEGACY_LOGGER_NAME):
        if suffix == prefix:
            suffix = ""
            break
        if suffix.startswith(f"{prefix}."):
            suffix = suffix[len(prefix) + 1 :]
            break
    if suffix:
        logger_name = f"{_PLUGIN_LOGGER_FULL_NAME}.{suffix}"
    return _ensure_record_defaults(_logging.getLogger(logger_name))


__all__ = [
    "apply_astrbot_log_level",
    "get_astrbot_logger",
    "normalize_log_level",
    "resolve_log_level",
    "TRACE_LEVEL",
]
