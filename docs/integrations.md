# 功能融合

Self Learning 负责学习、审查、黑话、表达方式和 LLM 上下文注入。长期记忆交给 LivingMemory，回复决策和生成交给 Group Chat Plus，回复决策也可以交给 LivingHello（只判断是否接话，不生成回复）。

## AstrBot 插件服务

AstrBot 4.30.4 起，同实例的插件可以通过 `learning-context` 读取指定会话已审核的风格示例和与查询匹配的已确认黑话。群聊传入群 ID，私聊传入发送者 ID。`limit` 限制风格示例数量，范围为 1 到 20，默认 3。

```python
from astrbot.api.star import ServiceUnavailableError

try:
    service = await self.context.service.require(
        plugin_id="nickmo, eterultimate/astrbot_plugin_self_learning",
        service_id="learning-context",
        timeout=0,
    )
    result = await service.get_context(group_id, query="今天群里说的这个词是什么意思？")
except ServiceUnavailableError:
    result = {"few_shots": [], "jargon": None}
```

在使用时获取句柄，Self Learning 重载后即可取到新实例。对于可选集成，服务缺失时可继续使用调用方自己的逻辑。模块类型存根位于 `contract/learning-context/__init__.pyi`，旧版 AstrBot 可使用现有的 Hub HTTP 接口。

## 职责边界

| 能力 | 默认归属 | 委托后行为 |
| --- | --- | --- |
| 消息采集 | Self Learning | 保持不变 |
| 人格审查 | Self Learning | 保持不变 |
| 风格审查 | Self Learning | 保持不变 |
| 黑话学习 | Self Learning | 保持不变 |
| few-shot 注入 | Self Learning | 保持不变 |
| 长期记忆写入 | Self Learning | 后台学习跳过本地写入；`remember`/Hub 显式记忆改由 LivingMemory `MemoryEngine.add_memory` 写入 |
| 长期记忆注入 | Self Learning | LivingMemory 已加载时跳过本地 V2 记忆注入 |
| 回复决策 | Self Learning 兼容回复器 | Group Chat Plus 委托生效时跳过本地回复器；或 LivingHello 已加载且显式开启委托时跳过本地回复器 |
| 回复生成 | Self Learning 兼容回复器 | Group Chat Plus 委托生效时跳过本地回复器；LivingHello 不生成回复，交给宿主默认对话链路 |

## 配置

配置组: `Integration_Settings`

| 字段 | 默认值 | 说明 |
| --- | --- | --- |
| `delegate_memory_to_livingmemory` | `true` | 允许把长期记忆委托给 LivingMemory |
| `livingmemory_plugin_name` | `LivingMemory` | LivingMemory 检测名 |
| `disable_local_memory_when_delegated` | `true` | 委托生效时禁用本地长期记忆写入和注入 |
| `delegate_reply_to_group_chat_plus` | `true` | 允许把回复决策和生成委托给 Group Chat Plus。关闭后可由已开启委托的 LivingHello 接管 |
| `group_chat_plus_plugin_name` | `astrbot_plugin_group_chat_plus` | Group Chat Plus 检测名 |
| `delegate_reply_to_livinghello` | `false` | 允许把回复决策委托给 LivingHello。默认关闭，避免升级后静默改变现有行为 |
| `livinghello_plugin_name` | `LivingHello` | LivingHello 检测名 |
| `disable_local_reply_when_delegated` | `true` | 委托生效时禁用本地回复器 |

兼容基线（2026-11 实测）:

- LivingMemory `2.15.0`（`metadata.yaml` name `astrbot_plugin_livingmemory` / display `LivingMemory`；2.9.1→2.15.0 契约面逐项核对兼容：`initializer.memory_engine`、`graph_store`、`get_statistics().sessions`（UMO 键）、`get_graph_snapshot` 签名、注册名均未变；2.14+ 的 `add_memory` 只新增关键字参数 `embedding` / `visibility` / `disclosed`，旧调用保持兼容；2.14+ 新增 `filtering_settings.group_blacklist` 与 `user_scope_ignore_platform`，本插件 remember 直写路径已同步镜像黑名单优先判定与无平台段用户作用域）
- Group Chat Plus `V1.2.3.hotfix.2`（面板属性 ABI：`enable_web_panel` / `web_panel_port` / `web_panel_host`，禁止重命名；`display_name: chat_plus` 已纳入检测别名）
- LivingHello `2.7.2`（`metadata.yaml` name `astrbot_plugin_LivingHello` / display `LivingHello`；本插件只做加载检测，不读取其内部结构。2.7.0→2.7.2 仅调整回复链路内部行为，检测名与显示名未变）

两个插件更新时优先检查以下契约:

- LivingMemory 插件结构 `star.star_cls.initializer.memory_engine`（`graph_store` / `add_memory` / `get_statistics`）
- LivingMemory `filtering_settings.group_blacklist` 优先于白名单；`user_scope_ignore_platform=true` 时用户作用域为 `livingmemory:user:<身份>`（不再包含平台段）
- `remember` 命中黑名单时不再回退本地记忆（返回 `memory_denied=true`，表达方式/示例等学习产物仍保存）；Hub 调用传入与 `group_id` 不匹配的 `unified_origin`/`session_id` 会被忽略并改用已记录映射
- LivingMemory 记忆注入为 add-only `extra_user_content_parts`，本插件同样只追加临时片段，不改写宿主对话历史
- Group Chat Plus 引用纯图片会渲染为 `[引用 >>> 昵称(ID:x): [图片]]`，本插件在学习样本过滤阶段会剥离媒体占位，纯媒体消息不进入表达学习

检测别名:

- LivingMemory: `LivingMemory`, `astrbot_plugin_livingmemory`
- Group Chat Plus: `astrbot_plugin_group_chat_plus`, `Group Chat Plus`, `ChatPlus`, `chat_plus`
- LivingHello: `astrbot_plugin_LivingHello`, `LivingHello`

委托只在目标插件已加载、激活且存在 `star_cls` 时生效。未检测到目标插件时，本插件自动回退到本地能力。

Group Chat Plus 与 LivingHello 同时加载时，按各自委托开关选择目标：两个开关都开启时 Group Chat Plus 优先；`delegate_reply_to_group_chat_plus=false` 时，已开启 `delegate_reply_to_livinghello` 的 LivingHello 可以接管。只加载但未开启委托的插件仍会在功能融合页显示为“已检测”，但不会被当成已委托。LivingHello 只负责接话判定与静默否决，不接管回复生成，所以委托后回复仍由宿主默认对话链路产生。

成本提示: 如果 V2 架构同时选择 `knowledge_engine="lightrag"`、
`lightrag_query_mode="hybrid"`/`"mix"`，并开启 LivingMemory 记忆委托，
一次上下文增强可能同时触发 LightRAG 全局/混合检索与 LivingMemory 记忆检索。
设置页和功能融合页会显示非阻塞提醒。需要控制成本时，优先将 LightRAG 查询模式改为
`local`/`naive`，或只保留一种记忆/检索策略。

## 运行路径

### 记忆委托

```python
feature_delegation.should_delegate_memory()
```

调用点:

- `services/core_learning/v2_learning_integration.py`: 跳过本地 memory engine 写入和检索。
- `services/hooks/llm_hook_handler.py`: 跳过本地 V2 记忆上下文注入。
- `services/persona/persona_updater.py`: 跳过本地记忆图谱更新。
- `services/learning/remember_service.py`: `remember`/Hub 显式记忆转写 LivingMemory `MemoryEngine.add_memory`（按 LivingMemory `filtering_settings.memory_scope_mode` 解析 `session`/`user`/`global`/`legacy` 作用域，遵守 `access_control` 白名单；engine 未就绪、白名单拒绝或写入失败时回退本地 `memories` 表）。

### 回复委托

```python
feature_delegation.should_delegate_reply()
```

调用点:

- `core/plugin_lifecycle.py`: 跳过本地 `IntelligentResponder` 创建和启动。

## Dashboard

入口:

```text
Dashboard -> 功能融合
```

页面内容:

- Self Learning 当前面板。
- LivingMemory 状态、官方插件页/外部面板入口和本地图谱适配 API 列表。
- Group Chat Plus 状态、面板入口和开发 API 列表。
- LivingHello 状态卡片：只表示是否已加载及是否已委托回复决策。
- `Integration_Settings` 快速编辑。
- Self Learning Hub 稳定 HTTP 契约和可对接能力。

## Self Learning Hub

Self Learning 现在也可以作为学习中枢供其他插件调用。伴随插件可以把“构建上下文”“引用一段对话并学习”“写入外部消息”“触发学习”“读取审查/图谱/指标”视为稳定 HTTP 能力，而不是直接依赖本插件内部 Python 对象。

### 发现方式

优先读取功能融合状态:

```http
GET /api/integrations/status
```

返回中的 `hub` 字段包含 `base_path`、`manifest_url`、`status_url`、`auth`、`capabilities` 和 `endpoints`。

也可以直接读取:

```http
GET /api/hub/v1/manifest
GET /api/hub/v1/status
```

### 推荐调用顺序

1. 读取 `manifest`，确认版本、鉴权和 endpoint 列表。
2. 读取 `status`，检查数据库和能力是否可用。
3. 调用 `context` 构建 prompt-ready 上下文。
4. 需要学习时调用 `memories/remember` 或 `messages/ingest`。
5. 需要编排学习过程时调用 `learning/trigger`。

## WebUI API

### `GET /api/integrations/status`

返回:

```json
{
  "delegation": {
    "memory_delegated": true,
    "memory_plugin": "LivingMemory",
    "reply_delegated": true,
    "reply_plugin": "Group Chat Plus"
  },
  "settings": {
    "delegate_memory_to_livingmemory": true,
    "livingmemory_plugin_name": "LivingMemory",
    "disable_local_memory_when_delegated": true,
    "delegate_reply_to_group_chat_plus": true,
    "group_chat_plus_plugin_name": "astrbot_plugin_group_chat_plus",
    "disable_local_reply_when_delegated": true
  },
  "dashboards": [],
  "hub": {
    "base_path": "/api/hub/v1",
    "manifest_url": "/api/hub/v1/manifest",
    "status_url": "/api/hub/v1/status",
    "endpoints": []
  }
}
```

`dashboards[]` 字段:

| 字段 | 说明 |
| --- | --- |
| `id` | `self_learning`, `livingmemory`, `group_chat_plus` |
| `title` | 面板标题 |
| `role` | 插件职责 |
| `active` | 是否检测到插件 |
| `delegated` | 当前能力是否已委托 |
| `plugin` | AstrBot star 元信息（含 `version`） |
| `status` | 运行状态标识：`healthy`（`true`/`false`/`null`=未知）、`state`（`ok`/`degraded`/`offline`/`not_installed`/`unknown`）、`message`（人读原因）。Group Chat Plus 会对面板端口做可达性探测（结果缓存 60 秒）；LivingMemory 以插件是否加载为准 |
| `memory_count` | LivingMemory 已就绪时的全局记忆总数（`MemoryEngine.get_statistics().total_memories`），不可读为 `null` |
| `dashboard` | 面板入口：`external_url`（新窗口打开的独立面板/官方面板链接）、`route`（本监控板内路由，如 LivingMemory 的 `#/graphs`）、`label`。插件面板不再以 iframe 内嵌（issue #271：GCP v1.2.x 固定 `X-Frame-Options: DENY`、AstrBot 官方插件页固定 `SAMEORIGIN`，内嵌必被浏览器拦截），一律新窗口打开 |
| `dashboard.official_page_url` | 伴随插件自带 AstrBot 官方插件页时的入口（LivingMemory 2.6.0+）。指向 AstrBot Dashboard 前端 hash 路由 `/#/plugin-page/<插件名>/<页名>`（v4.29 起 `/#/plugin-view/...`），由集成服务探测插件 `views|pages/<页名>/index.html` 与主配置 `dashboard.host/port` 自动生成；该页面需 AstrBot 会话 JWT，只能新窗口打开 |
| `dev_api` | 该插件公开 API 列表 |
| `settings_group` | 相关配置组 |

### Hub API

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/api/hub/v1/manifest` | Hub 契约、能力列表、MVC/AOP 说明和请求示例 |
| GET | `/api/hub/v1/status` | 健康状态、数据库降级状态、集成状态和可用能力 |
| POST | `/api/hub/v1/context` | 构建 prompt-ready 上下文 |
| POST | `/api/hub/v1/memories/remember` | 写入用户显式选择的记忆，并链入表达方式和示例样本 |
| POST | `/api/hub/v1/messages/ingest` | 接收外部插件标准化消息，进入学习管道 |
| POST | `/api/hub/v1/learning/trigger` | 触发指定群组学习 |
| GET | `/api/hub/v1/reviews` | 获取待审队列 |
| POST | `/api/hub/v1/reviews/<review_id>/decision` | 提交审查决定 |
| GET | `/api/hub/v1/graphs/memory` | 读取记忆图 |
| GET | `/api/hub/v1/graphs/knowledge` | 读取知识图 |
| GET | `/api/hub/v1/metrics` | 读取 Hub 级指标 |

## Companion API 列表

### Self Learning

- `GET /api/integrations/status`
- `POST /api/integrations/worldbook/preview`
- `POST /api/integrations/worldbook/import`
- `GET /api/integrations/worldbook/imports`
- `GET /api/hub/v1/manifest`
- `GET /api/hub/v1/status`
- `POST /api/hub/v1/context`
- `POST /api/hub/v1/memories/remember`
- `POST /api/hub/v1/messages/ingest`
- `POST /api/hub/v1/learning/trigger`
- `GET /api/hub/v1/reviews`
- `POST /api/hub/v1/reviews/<review_id>/decision`
- `GET /api/hub/v1/graphs/memory`
- `GET /api/hub/v1/graphs/knowledge`
- `GET /api/hub/v1/metrics`
- `GET /api/config/schema`
- `POST /api/config`
- `GET /api/metrics`
- `GET /api/graphs/memory`
- `GET /api/graphs/knowledge`
- `GET /api/persona_updates`
- `GET /api/jargon/list`
- `GET /api/style_learning/content_text`

## SillyTavern 世界书导入

Self Learning 支持导入 SillyTavern 世界书 JSON。导入器接受标准格式:

```json
{
  "name": "世界书名称",
  "entries": {
    "0": {
      "key": ["关键词"],
      "secondaryKeys": ["辅助关键词"],
      "content": "设定正文",
      "constant": false,
      "order": 100,
      "insertion_order": 0
    }
  }
}
```

`entries` 也可以是数组。当前导入路径复用现有表:

- `content` 写入 `persona_update_reviews`，作为 `worldbook_entry` 待审记忆。
- `key` 和 `secondaryKeys` 写入 `jargon` 候选池。
- 世界书条目、关键词及触发关系写入 `kg_entities` 和 `kg_relations`。

导入历史通过 `GET /api/integrations/worldbook/imports` 从审查记录
metadata 聚合，不需要额外迁移表。

### LivingMemory

Self Learning 不再调用 LivingMemory 的 Page 图谱 API。Dashboard 的
`#/graphs` 模块会在 LivingMemory 已加载时直读其
`initializer.memory_engine.graph_store` 后端对象，并通过本插件接口暴露
ECharts 图谱 payload。记忆图和知识图谱都会优先读取 LivingMemory 后端；
当后端不可用或快照为空时，仍保留 Self Learning 本地记忆、LightRAG 和
本地 KG 表作为回退方案:

- `GET /api/graphs/memory`
- `GET /api/graphs/knowledge`

LivingMemory `2.8.x` 新增 `get_full_graph_snapshot`（取消固定节点截断）。
当本插件图谱请求的 `limit >= 200` 时优先使用全量快照，普通概览仍使用
`get_graph_snapshot` 轻量快照；节点/关系/记忆预算与看板容量对齐。
读取时会根据 LivingMemory `memory_scope_mode` 优先尝试 `livingmemory:global`
作用域，最后回退到无会话过滤快照，避免切换作用域模式后图谱页空白。

### Group Chat Plus

- `POST /api/auth/login`
- `GET /api/auth/status`
- `GET /api/auth/heartbeat`
- `POST /api/auth/logout`
- `GET /api/config`
- `PUT /api/config`
- `POST /api/config/reload`
- `GET /api/config/download`
- `GET /api/data/overview`
- `GET /api/data/status`
- `GET /api/data/sessions`
- `GET /api/data/session-detail/{session}`
- `GET /api/session/list`
- `POST /api/session/reset/{session}`
- `POST /api/session/clean-ghosts`
- `GET /api/session/chat-history/{session}`
- `PUT /api/session/chat-history/{session}`
- `GET /api/security/access-log`

## 排查

| 现象 | 检查 |
| --- | --- |
| Dashboard 显示未委托 | 目标插件是否已加载、启用、名称是否匹配 |
| LivingMemory 已安装但仍写入本地记忆 | `delegate_memory_to_livingmemory` 和 `disable_local_memory_when_delegated` 是否为 `true`；`remember` 会在 `memory_engine` 未就绪时回退本地并记录 debug 日志 |
| 纯图片/引用图片消息被学成表达 | 检查日志中的样本过滤；`services/learning/sample_filter.py` 会剥离 `[图片]` / `[CQ:image,...]` / `[引用 >>> ...: [图片]]` 占位，纯媒体消息不进入学习 |
| Group Chat Plus 已安装但仍创建本地回复器 | `delegate_reply_to_group_chat_plus` 和 `disable_local_reply_when_delegated` 是否为 `true` |
| 面板入口为空 | 目标插件 Web 面板是否开启；LivingMemory 2.6.0+ 由集成服务自动探测其官方插件页（`pages/` 目录 + AstrBot 主配置 `dashboard` 段），图谱模块仍可通过本插件 `/api/graphs/*` 查看 |
| Group Chat Plus 嵌入壳显示"面板禁止内嵌" | 该面板自 v1.2.x 起返回 `X-Frame-Options: DENY`，无法被 iframe 嵌入，属预期行为；集成服务会探测响应头并自动改用新窗口入口 |
| LivingMemory 嵌入壳显示"面板禁止内嵌" | AstrBot 官方插件页固定返回 `X-Frame-Options: SAMEORIGIN` 且资产需 JWT 换取，iframe 内无法携带凭据，属预期行为；请用嵌入壳或功能融合页的「官方面板」新窗口打开 |
| API 列表不匹配 | 以目标插件当前开发 API 为准，更新 `webui/services/integration_service.py` |

## 测试

```powershell
python -m pytest tests\unit\test_feature_delegation.py tests\unit\test_integration_service.py tests\integration\test_webui_static_assets.py
```
