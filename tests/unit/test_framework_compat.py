"""AstrBot v4.29 plugin Pages→Views 改名的路由前缀门控测试。"""

import sys
import types
from pathlib import Path
from unittest.mock import patch

PACKAGE_ROOT = Path(__file__).resolve().parents[2]
PARENT = PACKAGE_ROOT.parent
if str(PARENT) not in sys.path:
    sys.path.insert(0, str(PARENT))

from astrbot_plugin_self_learning.utils import framework_compat


def _with_astrbot_version(version: str):
    fake = types.ModuleType("astrbot")
    fake.__version__ = version
    return patch.dict(sys.modules, {"astrbot": fake})


def test_prefix_uses_plugin_view_on_4_29_plus():
    with _with_astrbot_version("4.29.0"):
        assert framework_compat.plugin_page_hash_prefix() == "#/plugin-view"
    with _with_astrbot_version("4.30.1"):
        assert framework_compat.plugin_page_hash_prefix() == "#/plugin-view"


def test_prefix_keeps_legacy_route_before_4_29():
    with _with_astrbot_version("4.28.5"):
        assert framework_compat.plugin_page_hash_prefix() == "#/plugin-page"
    with _with_astrbot_version("4.14.0"):
        assert framework_compat.plugin_page_hash_prefix() == "#/plugin-page"


def test_prefix_falls_back_when_version_unparsable():
    with _with_astrbot_version("not-a-version"):
        assert framework_compat.plugin_page_hash_prefix() == "#/plugin-page"


def test_prefix_handles_prerelease_suffixes():
    # 预发布后缀不影响路由/目录是否存在：4.29.0rc1 已带 plugin-view 路由
    with _with_astrbot_version("4.29.0rc1"):
        assert framework_compat.plugin_page_hash_prefix() == "#/plugin-view"
        assert framework_compat.plugin_view_dir_names() == ("views", "pages")
    with _with_astrbot_version("4.28.9rc1"):
        assert framework_compat.plugin_page_hash_prefix() == "#/plugin-page"
        assert framework_compat.plugin_view_dir_names() == ("pages",)


def test_url_encodes_segments_and_uses_prefix():
    with _with_astrbot_version("4.29.0"):
        url = framework_compat.plugin_page_hash_url("astrbot_plugin_livingmemory", "dashboard")
        assert url == "#/plugin-view/astrbot_plugin_livingmemory/dashboard"
    with _with_astrbot_version("4.14.0"):
        url = framework_compat.plugin_page_hash_url("astrbot_plugin_livingmemory", "dashboard")
        assert url == "#/plugin-page/astrbot_plugin_livingmemory/dashboard"


def test_url_quotes_special_characters():
    with patch.object(
        framework_compat, "plugin_page_hash_prefix", return_value="#/plugin-view"
    ):
        url = framework_compat.plugin_page_hash_url("plugin with space", "page/1")
        assert url == "#/plugin-view/plugin%20with%20space/page%2F1"


def test_view_dir_names_follow_astrbot_version():
    with _with_astrbot_version("4.29.0"):
        assert framework_compat.plugin_view_dir_names() == ("views", "pages")
    with _with_astrbot_version("4.28.5"):
        assert framework_compat.plugin_view_dir_names() == ("pages",)
    with _with_astrbot_version("not-a-version"):
        assert framework_compat.plugin_view_dir_names() == ("pages",)


# --- v4.30 适配 -----------------------------------------------------------
# 4.30 新增 Context.get_locale() 和严格的 views 声明；探测必须两者都命中，
# 否则旧版会被误判为支持而拿到不存在的接口。


def test_locale_and_views_require_4_30_and_real_api():
    class WithLocale:
        async def get_locale(self, umo=None):
            return "en-US"

    class WithoutLocale:
        pass

    # 有 API 才视为支持：即使版本号是 4.30，缺少 get_locale 也不能宣称支持
    assert framework_compat.supports_plugin_locale(WithLocale()) is True
    assert framework_compat.supports_plugin_locale(WithoutLocale()) is False

    # 页面标题的 views.* 解析由 4.30 的服务端序列化引入，按版本门控
    with _with_astrbot_version("4.30.0"):
        assert framework_compat.resolves_page_title_i18n() is True
    with _with_astrbot_version("4.29.4"):
        assert framework_compat.resolves_page_title_i18n() is False


async def _resolve(context, umo=None):
    return await framework_compat.resolve_locale(context, umo)


def test_resolve_locale_falls_back_quietly():
    """旧版框架、异常 getter、空返回值都必须回落到 zh-CN，不能让命令崩。"""
    import asyncio

    class NoLocale:
        pass

    assert asyncio.run(_resolve(NoLocale())) == "zh-CN"

    class Broken:
        async def get_locale(self, umo=None):
            raise RuntimeError("boom")

    assert asyncio.run(_resolve(Broken())) == "zh-CN"

    class Empty:
        async def get_locale(self, umo=None):
            return ""

    assert asyncio.run(_resolve(Empty())) == "zh-CN"

    class English:
        async def get_locale(self, umo=None):
            return "en-US"

    assert asyncio.run(_resolve(English(), "aiocqhttp:x:y")) == "en-US"


def test_plugin_services_probe_follows_the_live_api_not_the_version():
    """服务注册看 Context.service.provide，而不是比版本号。"""
    from types import SimpleNamespace

    assert framework_compat.supports_plugin_services(
        SimpleNamespace(service=SimpleNamespace(provide=lambda *_: None))
    )
    assert not framework_compat.supports_plugin_services(SimpleNamespace(service=None))
    assert not framework_compat.supports_plugin_services(SimpleNamespace())


def test_compatibility_notes_report_each_degraded_capability():
    """4.30.3 之前两项能力都没有，应各出一条说明；4.30.4 起为空。"""
    from types import SimpleNamespace

    class LegacyContext:
        service = None

    with _with_astrbot_version("4.30.3"):
        notes = framework_compat.compatibility_notes(LegacyContext())
    assert len(notes) == 2
    assert any("learning-context" in note for note in notes)
    assert any("选择器" in note for note in notes)

    with _with_astrbot_version("4.30.3"):
        assert len(framework_compat.compatibility_notes(LegacyContext())) == 2

    class ModernContext:
        service = SimpleNamespace(provide=lambda *_: None)

    with _with_astrbot_version("4.30.4"):
        assert framework_compat.compatibility_notes(ModernContext()) == []
