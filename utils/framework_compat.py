"""Framework API compatibility helpers."""

import inspect
import re
from typing import Any, Optional


async def get_using_provider_compat(context: Any):
    """Resolve the current chat provider across AstrBot versions.

    AstrBot v4.27 deprecates the sync ``Context.get_using_provider()`` in
    favour of ``get_using_provider_async()`` (the sync version emits a
    runtime DeprecationWarning). Older versions only ship the sync one, so
    prefer the async accessor when it is a real coroutine function and fall
    back otherwise.

    Args:
        context: The plugin ``Context`` (or any compatible object).

    Returns:
        The active chat provider, or ``None`` when unavailable.
    """
    async_getter = getattr(context, "get_using_provider_async", None)
    if inspect.iscoroutinefunction(async_getter):
        return await async_getter()
    sync_getter = getattr(context, "get_using_provider", None)
    if sync_getter is None:
        return None
    return sync_getter()


_PLUGIN_VIEW_MIN_VERSION = (4, 29, 0)

# AstrBot v4.30 changed how plugins may interact with the framework. The
# probes below check the API itself wherever possible, so they stay meaningful
# rather than mirroring a version number.
PLUGIN_VIEW_SPEC_MIN_VERSION = (4, 30, 0)
"""``metadata.yaml`` views are validated as strict ``ViewSpec`` from v4.30."""

PLUGIN_SERVICE_MIN_VERSION = (4, 30, 4)
"""``Context.service`` and ``@service_contract`` landed in v4.30.4 (#11686)."""

PROVIDER_SELECTOR_MIN_VERSION = (4, 30, 4)
"""The ``select_provider_embedding`` / ``select_provider_rerank`` dashboard
fields arrived in v4.30.4 (#11681). Older dashboards ignore the unknown
``_special`` key and fall back to a plain text field holding the provider ID."""


def _parse_version_tuple(version: Any) -> Optional[tuple[int, ...]]:
    """Parse a leading dotted version string into an int tuple.

    Each chunk contributes its leading digits, so prerelease suffixes attach
    to their own segment (``4.29.0rc1`` → ``(4, 29, 0)``). Returns ``None``
    when nothing numeric can be parsed, so callers can fall back to the most
    conservative behaviour.
    """
    parts: list[int] = []
    for chunk in re.split(r"[.\-+ _]", str(version or "")):
        match = re.match(r"\d+", chunk)
        if match:
            parts.append(int(match.group()))
        elif parts:
            break
    return tuple(parts) or None


def _framework_version() -> Optional[tuple[int, ...]]:
    """Return the running AstrBot version as an int tuple, or None."""
    try:
        from astrbot import __version__
    except Exception:
        return None
    return _parse_version_tuple(__version__)


def plugin_page_hash_prefix() -> str:
    """Hash-router prefix of the AstrBot plugin view (formerly page) entry.

    AstrBot v4.29 renamed plugin Pages to Views and moved the dashboard
    route to ``/plugin-view/<plugin>/<page>``, keeping ``/plugin-page/...``
    only as a legacy alias (AstrBot commits 4b049d1e5, 8831d9502). Emit the
    new prefix on v4.29+ and keep the legacy one elsewhere — it resolves on
    every version this plugin supports.
    """
    parsed = _framework_version()
    if parsed and parsed >= _PLUGIN_VIEW_MIN_VERSION:
        return "#/plugin-view"
    return "#/plugin-page"


def plugin_page_hash_url(plugin_name: str, page_name: str) -> str:
    """Full in-dashboard hash URL for a plugin view page."""
    from urllib.parse import quote

    return (
        f"{plugin_page_hash_prefix()}"
        f"/{quote(str(plugin_name), safe='')}/{quote(str(page_name), safe='')}"
    )


def plugin_view_dir_names() -> tuple[str, ...]:
    """Plugin view directory conventions supported by the running AstrBot.

    AstrBot v4.29's plugin page service discovers ``views/`` first and keeps
    ``pages/`` for compatibility (``PLUGIN_PAGE_ROOT_DIR_NAMES``); older
    versions only discover ``pages/``, so advertising view-directory pages
    there would produce dead official-page links.
    """
    parsed = _framework_version()
    if parsed and parsed >= _PLUGIN_VIEW_MIN_VERSION:
        return ("views", "pages")
    return ("pages",)


def resolves_page_title_i18n() -> bool:
    """Whether the dashboard resolves view labels from ``views.*`` i18n keys.

    AstrBot v4.30 switched plugin page serialization to the ``views.<name>``
    key prefix (``serialize_plugin_page`` emits ``i18n_key="views.<name>"``)
    while the frontend keeps ``pages.*`` as an alias. Plugins that only ship
    the legacy key therefore lose the localized page title on v4.30+ shells,
    so the plugin writes both prefixes when this returns True.
    """
    parsed = _framework_version()
    return bool(parsed and parsed >= PLUGIN_VIEW_SPEC_MIN_VERSION)


async def resolve_locale(context: Any, umo: str | None = None) -> str:
    """Resolve the session reply language, defaulting to ``zh-CN``.

    Args:
        context: The plugin ``Context`` (or any compatible object).
        umo: Unified message origin of the session. None asks the framework
            for the active message's session, or the default profile.

    Returns:
        ``zh-CN`` or ``en-US``. Frameworks without ``Context.get_locale()``
        and failed lookups always yield ``zh-CN``, so callers never need a
        second fallback branch.
    """
    getter = getattr(context, "get_locale", None)
    if getter is None or not inspect.iscoroutinefunction(getter):
        return "zh-CN"
    try:
        locale = await getter(umo)
    except Exception:
        return "zh-CN"
    return locale if isinstance(locale, str) and locale else "zh-CN"


def supports_plugin_locale(context: Any = None) -> bool:
    """Whether the running AstrBot exposes per-session reply locale.

    Args:
        context: Optional instance to probe; the ``Context`` class is used
            when omitted.
    """
    target = context
    if target is None:
        try:
            from astrbot.api.star import Context

            target = Context
        except Exception:
            return False
    return inspect.iscoroutinefunction(getattr(target, "get_locale", None))


def supports_plugin_services(context: Any = None) -> bool:
    """Whether the running AstrBot can register in-process plugin services.

    Args:
        context: Optional ``Context`` instance or class to probe. The
            ``Context`` class is used when omitted.
    """
    target = context
    if target is None:
        try:
            from astrbot.api.star import Context

            target = Context
        except Exception:
            return False
    registry = getattr(target, "service", None)
    return callable(getattr(registry, "provide", None))


def supports_provider_selector() -> bool:
    """Whether the AstrBot dashboard renders the embedding/rerank selectors.

    Older dashboards silently ignore the unknown ``_special`` key, so declaring
    it is harmless — but the plugin's own WebUI mirrors the schema and would
    show a dead selector, hence this check.
    """
    return supports_version(PROVIDER_SELECTOR_MIN_VERSION)


def supports_version(minimum: tuple[int, ...]) -> bool:
    """Return whether the running AstrBot is at least *minimum*.

    An unreadable version string counts as "too old": every caller uses this
    to enable newer behaviour, so the conservative answer is the safe one.
    """
    parsed = _framework_version()
    return bool(parsed and parsed >= minimum)


def compatibility_notes(context: Any = None) -> list[str]:
    """Describe framework capabilities that degrade on the running AstrBot.

    Called once at startup so a downgraded install leaves a trace in the log
    instead of failing silently later. An empty list means full capability.

    Args:
        context: Optional ``Context`` instance or class to probe.

    Returns:
        Human-readable notes, one per degraded capability.
    """
    notes: list[str] = []
    if not supports_plugin_services(context):
        notes.append(
            "插件间服务 learning-context 未注册：需要 AstrBot 4.30.4+，"
            "其他插件请改用 Hub HTTP 接口读取学习上下文"
        )
    if not supports_provider_selector():
        notes.append(
            "嵌入/重排序模型选择器未启用：AstrBot 面板需 4.30.4+，"
            "当前版本请在插件页直接填写 provider ID"
        )
    return notes
