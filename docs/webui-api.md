# WebUI API

WebUI 基于 FastAPI，经 `webui/compat.py` 提供 Quart 风格蓝图 API。Dashboard 是 Solid.js SPA，入口 `web_res/static/dashboard/index.html`（源码在 `web_src/`，`pnpm build` 产出）；`web_res/static/html/` 只剩 login / change_password / graph_share 三个独立页面。

认证分两种模式，由 `enable_webui_password` 决定：

- **免密（默认）**：`require_auth` 直接放行，但 `webui/middleware/local_guard.py` 限制仅本机可访问（回环 IP + Host 头双重校验，防 DNS 重绑定），跨站 Origin 一并拒绝。
- **开启密码**：`require_auth` 校验 session，未认证时 GET `/api/`、`/api/index` 重定向到登录页，其余请求返回 401。

## 应用创建

入口:

- `webui/manager.py`: 生命周期管理。
- `webui/server.py`: Hypercorn 守护线程。
- `webui/app.py`: Quart app factory。
- `webui/dependencies.py`: WebUI 服务容器。

根路径:

```http
GET /
```

重定向到:

```http
GET /api/
```

## Auth

蓝图: `webui/blueprints/auth.py`

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/api/` | Dashboard 入口（SPA） |
| GET | `/api/login` | 登录页 |
| POST | `/api/login` | 校验密码，失败 401，超限 429 |
| GET | `/api/index` | Dashboard 页面 |
| GET | `/api/plugin_change_password` | 修改密码页 |
| POST | `/api/plugin_change_password` | 开启密码时真正改密并失效会话；免密模式返回 410 |
| POST | `/api/webui_password/setup` | 首次设置 WebUI 密码 |
| GET | `/api/password_status` | 查询密码启用状态 |
| POST | `/api/logout` | 登出 |

认证实现:

- `webui/services/auth_service.py`
- `webui/middleware/auth.py`

免密模式下 `require_auth` 放行、`is_authenticated()` 恒为 `True`；开启 `enable_webui_password` 后两者按 session 判定。免密模式的本机限制见 `webui/middleware/local_guard.py`。

## 配置和依赖

蓝图: `webui/blueprints/config.py`

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/api/config` | 获取当前扁平配置 |
| GET | `/api/config/schema` | 获取 Dashboard 全量设置 schema |
| POST | `/api/config` | 更新配置 |
| POST | `/api/dependencies/install` | 手动安装插件依赖 |

依赖安装必须由 WebUI Dashboard 手动确认:

```json
{"manual_confirmed": true, "source": "webui_settings", "tier": "full"}
```

`tier`:

- `basic`: 基础能力依赖。
- `full`: 全能力依赖。

可通过环境变量关闭:

```powershell
$env:ASTRBOT_ENABLE_WEB_DEP_INSTALL="false"
```

## 功能融合

蓝图: `webui/blueprints/integrations.py`

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/api/integrations/status` | 获取 Self Learning、LivingMemory、Group Chat Plus 的委托状态、面板入口和开发 API 列表 |
| POST | `/api/integrations/worldbook/preview` | 预览 SillyTavern 世界书 JSON，可传 `payload`、`json_text` 或 `json_path` |
| POST | `/api/integrations/worldbook/import` | 导入 SillyTavern 世界书到人格待审记忆、黑话候选和知识图谱 |
| GET | `/api/integrations/worldbook/imports` | 从人格审查元数据读取最近世界书导入历史 |

返回字段:

| 字段 | 说明 |
| --- | --- |
| `delegation.memory_delegated` | 长期记忆是否委托给 LivingMemory |
| `delegation.memory_plugin` | 检测到的 LivingMemory 名称 |
| `delegation.reply_delegated` | 回复是否委托给 Group Chat Plus |
| `delegation.reply_plugin` | 检测到的 Group Chat Plus 名称 |
| `settings` | 当前 `Integration_Settings` |
| `dashboards` | 三个插件的面板入口、运行状态和 API 列表 |

详见 [功能融合](integrations.md)。

### SillyTavern 世界书导入

预览:

```http
POST /api/integrations/worldbook/preview
```

```json
{
  "payload": {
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
}
```

导入:

```json
{
  "payload": {},
  "default_group_id": "global",
  "import_memories": true,
  "import_jargons": true,
  "import_knowledge_graph": true,
  "include_disabled": false
}
```

导入器兼容 `entries` 为对象或数组。`content` 会进入
`persona_update_reviews` 待审队列；`key` 和 `secondaryKeys`
会进入 `jargon` 候选；知识图谱会写入世界书条目节点、关键词节点和
`触发关键词` 关系。导入历史不新增表，来自 `worldbook_entry`
人格审查记录的 metadata。

## Self Learning Hub API

蓝图: `webui/blueprints/hub.py`

Hub API 是给其他 AstrBot 插件调用的稳定中枢接口。它把本插件的学习、上下文构建、显式记忆、审查、图谱和指标能力按 MVC 拆分为:

- Controller: `webui/blueprints/hub.py`
- Service: `webui/services/hub_service.py`
- AOP 横切层: `webui/middleware/hub_aspects.py`

所有 Hub 响应都使用稳定 envelope:

```json
{"success": true, "message": "ok", "data": {}}
```

错误响应:

```json
{
  "success": false,
  "message": "Unauthorized",
  "error": {"code": "unauthorized", "message": "Unauthorized"}
}
```

鉴权:

- 当 `API_Settings.enable_api_auth=false` 时放行，便于本地同源插件调用。
- 当 `API_Settings.enable_api_auth=true` 时，必须发送 `Authorization: Bearer <api_key>` 或 `X-Self-Learning-Key: <api_key>`。
- 动态响应统一带 `Cache-Control: no-store`，避免 CDN 或浏览器缓存敏感数据。

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/api/hub/v1/manifest` | 获取版本、能力、鉴权方式、endpoint 列表和示例 payload |
| GET | `/api/hub/v1/status` | 获取运行健康、数据库降级状态、功能委托状态和可用能力 |
| POST | `/api/hub/v1/context` | 为伴随插件构建 prompt-ready 上下文 |
| POST | `/api/hub/v1/memories/remember` | 写入手动选择的记忆，并链入表达方式和对话示例 |
| POST | `/api/hub/v1/messages/ingest` | 将外部插件消息写入学习链路 |
| POST | `/api/hub/v1/learning/trigger` | 触发指定群组渐进式学习 |
| GET | `/api/hub/v1/reviews` | 获取待审队列 |
| POST | `/api/hub/v1/reviews/<review_id>/decision` | 审查通过或拒绝队列项 |
| GET | `/api/hub/v1/graphs/memory` | 获取记忆图谱 |
| GET | `/api/hub/v1/graphs/knowledge` | 获取知识图谱 |
| GET | `/api/hub/v1/metrics` | 获取智能、多样性、好感度指标 |

### 构建上下文

```http
POST /api/hub/v1/context
Authorization: Bearer <api_key>
Content-Type: application/json
```

```json
{
  "group_id": "group_123",
  "user_id": "user_456",
  "query": "最近这句话该怎么接？",
  "include": {
    "social": true,
    "jargon": true,
    "few_shots": true,
    "v2": true
  },
  "top_k": 5
}
```

返回 `data.context_text`、`data.parts[]`、`data.v2` 和 `data.few_shots`。社交上下文默认拼到调用方 prompt 的尾部更利于缓存命中。

### 显式记忆

```http
POST /api/hub/v1/memories/remember
```

```json
{
  "group_id": "group_123",
  "sender_id": "user_456",
  "content": "A: 这事怎么说？\nB: 可以这样接。"
}
```

该接口会复用 `RememberService`，把用户明确引用的片段写入手动记忆，同时尽量保存表达方式样本、few-shot exemplar 和风格审查记录。它适合其他插件实现“引用这段并学习”的交互。

返回字段含 `memory_id`、`memory_denied`、`expression_saved`、`exemplar_id`、`style_review_id`。若 LivingMemory 记忆委托已启用且该群命中其 `filtering_settings.group_blacklist`，接口返回 `memory_id=0`、`memory_denied=true`，不会写入本地记忆，但表达方式/示例等学习产物仍会保存。`unified_origin`/`session_id` 可选；与 `group_id` 不匹配的值会被忽略并回退到已记录的分组会话映射。

### 消息接入

```http
POST /api/hub/v1/messages/ingest
```

```json
{
  "group_id": "group_123",
  "sender_id": "user_456",
  "sender_name": "Alice",
  "message": "今晚继续测试自学习。",
  "platform": "companion_plugin",
  "message_id": "optional",
  "reply_to": "optional",
  "chat_type": "FriendMessage",
  "process_v2": true
}
```

`chat_type` 可选，取值 `GroupMessage` / `FriendMessage`。私聊调用方应显式传入：Hub 没有 AstrBot UMO，无法自行推断；缺省时按 `group_id == sender_id` 的旧约定回退。

Hub 会优先复用插件运行态的 `message_collector`，否则回退到数据库 `save_raw_message`。`process_v2=true` 时还会把标准 `MessageData` 交给 V2 学习集成。

### 审查和学习

触发学习:

```json
{"group_id": "group_123", "wait": false}
```

审查决定:

```json
{"decision": "approve", "comment": "确认采用", "modified_content": null}
```

## 学习内容和风格审查

蓝图: `webui/blueprints/learning.py`

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/api/style_learning/results` | 风格学习结果 |
| GET | `/api/style_learning/reviews` | 待审风格记录 |
| POST | `/api/style_learning/reviews/<review_id>/approve` | 批准风格学习 |
| POST | `/api/style_learning/reviews/<review_id>/reject` | 拒绝风格学习 |
| GET | `/api/style_learning/patterns` | 表达模式列表 |
| GET | `/api/style_learning/content_text` | 查看具体学习内容 |
| POST | `/api/relearn` | 触发重新学习 |

`content_text` 用于 Dashboard 查看原始消息、筛选消息、表达模式、风格审查、人格审查等具体学习材料。

## 人格管理和人格审查

蓝图:

- `webui/blueprints/personas.py`
- `webui/blueprints/persona_reviews.py`

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/api/persona_management/list` | 人格列表 |
| GET | `/api/persona_management/get/<persona_id>` | 人格详情 |
| POST | `/api/persona_management/create` | 创建人格 |
| POST | `/api/persona_management/update/<persona_id>` | 更新人格 |
| POST | `/api/persona_management/delete/<persona_id>` | 删除人格 |
| GET | `/api/persona_management/default` | 默认人格 |
| GET | `/api/persona_management/export/<persona_id>` | 导出人格 |
| POST | `/api/persona_management/import` | 导入人格 |
| GET | `/api/persona_updates` | 待审人格更新 |
| POST | `/api/persona_updates/<update_id>/review` | 审查人格更新 |
| GET | `/api/persona_updates/reviewed` | 已审人格更新 |
| POST | `/api/persona_updates/<update_id>/revert` | 回滚人格更新 |
| POST | `/api/persona_updates/<update_id>/delete` | 删除人格更新 |
| POST | `/api/persona_updates/batch_delete` | 批量删除 |
| POST | `/api/persona_updates/batch_review` | 批量审查 |

人格审查服务会统一处理传统人格更新、渐进式人格学习和风格学习来源。

## 黑话

蓝图: `webui/blueprints/jargon.py`

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/api/jargon/stats` | 黑话统计 |
| GET | `/api/jargon/list` | 黑话列表 |
| GET | `/api/jargon/search` | 搜索黑话 |
| DELETE | `/api/jargon/<jargon_id>` | 删除黑话 |
| POST | `/api/jargon/<jargon_id>/review` | 审查候选黑话 |
| POST | `/api/jargon/<jargon_id>/toggle_global` | 切换全局状态 |
| GET | `/api/jargon/groups` | 有黑话数据的群组 |
| POST | `/api/jargon/sync_to_group` | 同步全局黑话到群 |
| GET | `/api/jargon/global` | 全局黑话列表 |
| POST | `/api/jargon/<jargon_id>/set_global` | 设置全局状态 |

## 影子模式

蓝图: `webui/blueprints/shadow_mode.py`

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/api/shadow-mode` | 全部影子档案、启用中的档案和可用来源群组 |
| GET | `/api/shadow-mode/candidates` | 按 `source`（`live`/`imported`）和 `group_id` 查询可学习群友及样本量 |
| POST | `/api/shadow-mode/profiles` | 学习并创建影子档案，`activate=false` 时只学习不启用 |
| PUT | `/api/shadow-mode/profiles/<profile_id>` | 启用或停用档案，同一生效群组同时只启用一份 |
| DELETE | `/api/shadow-mode/profiles/<profile_id>` | 删除档案（含 traits 与示例，整行移除），成功 200 回显被删档案，不存在返回 404 |

学习请求体:

```json
{
  "source_type": "live",
  "source_group_id": "123456",
  "target_group_id": "123456",
  "sender_id": "10001",
  "activate": true
}
```

`target_group_id` 省略时默认与 `source_group_id` 相同。参数缺失或有效样本少于 3 条时返回 400。注入行为见 [使用指南](usage.md) 的影子模式章节；该注入受 `enable_llm_hooks` 总开关控制。

## 情绪中枢

蓝图: `webui/blueprints/emotion.py`（服务: `webui/services/emotion_board_service.py`）

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/api/emotion/board` | 面板聚合：各群活跃心情与历史、好感度分组统计与 TOP/BOTTOM 榜、用户主导情绪分布、闸门日统计与内存遥测、三阶段遗忘状态（阶段分布 + 候选） |
| GET | `/api/emotion/trends?days=14` | 走向分析：逐日好感度净变化、心情切换次数、闸门放行率与平均加权分（1~90 天） |
| POST | `/api/emotion/action` | 治理操作：`set_mood`（手动设置群心情）、`run_forgetting_cycle`（立即执行遗忘周期）、`mark_dislike` / `reset_stage` / `delete_item`（候选治理，`kind` 为 `expression`/`jargon`） |

情绪学习闸门与三阶段遗忘由 `Emotion_Learning_Settings` 配置组控制（`enable_emotion_learning_gate`、`emotion_gate_threshold`、`enable_expression_forgetting`、`forgetting_cycle_days`、`forgetting_grace_days`、`forgetting_protect_global_jargon`、`forgetting_negative_fast_track`），修改后重启插件生效。闸门加权分 = 好感度×0.35 + 消息情感×0.25 + Bot心情×0.20 + 情绪稳定性×0.20，情感判定走规则引擎不消耗 LLM；闸门只拦截学习步骤，原始消息采集不受影响。

## 图谱

蓝图: `webui/blueprints/graphs.py`

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/api/graphs/memory` | 记忆图数据 |
| GET | `/api/graphs/knowledge` | 知识图谱数据 |

返回是 ECharts 风格结构:

```json
{
  "nodes": [],
  "links": [],
  "categories": []
}
```

蓝图: `webui/blueprints/graph_share.py`

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/graph/share/<token>` | 分享页 |
| GET | `/api/public/social_graph/<token>` | 公开社交图谱数据 |

## 社交关系

蓝图: `webui/blueprints/social.py`

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/api/social_relations/<group_id>` | 群组社交关系 |
| GET | `/api/social_relations/groups` | 可分析群组 |
| POST | `/api/social_relations/<group_id>/analyze` | 触发分析 |
| DELETE | `/api/social_relations/<group_id>/clear` | 清空群组社交关系 |
| GET | `/api/social_relations/<group_id>/user/<user_id>` | 用户关系 |
| POST | `/api/social_relations/<group_id>/share` | 创建分享链接 |

## 聊天记录

蓝图: `webui/blueprints/chat.py`

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/api/chat/history` | 聊天记录列表 |
| GET | `/api/chat/history/<message_id>` | 单条消息详情 |
| DELETE | `/api/chat/history/<message_id>` | 删除单条消息 |
| GET | `/api/chat/statistics` | 聊天统计 |

## 指标和监控

蓝图:

- `webui/blueprints/metrics.py`
- `webui/blueprints/monitoring.py`

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/api/intelligence_metrics` | 智能指标 |
| GET | `/api/diversity_metrics` | 多样性指标 |
| GET | `/api/affection_metrics` | 好感度指标 |
| GET | `/api/metrics` | Dashboard 汇总指标 |
| GET | `/api/metrics/trends` | 指标趋势 |
| GET | `/api/analytics/trends` | 分析趋势 |
| GET | `/api/monitoring/metrics` | Prometheus 文本指标 |
| GET | `/api/monitoring/metrics/json` | JSON 指标 |
| GET | `/api/monitoring/health` | 健康检查 |
| GET | `/api/monitoring/functions` | 函数级性能 |
| GET | `/api/monitoring/profile/backends` | profiling 后端 |
| POST | `/api/monitoring/profile/start` | 开始 profiling |
| GET | `/api/monitoring/profile/<session_id>` | 获取 profiling 会话 |
| DELETE | `/api/monitoring/profile/<session_id>` | 停止 profiling |

`/api/metrics` 会直接返回 `cache_hit_rates` 和 `cache_hit_summary`，数据来自
`CacheManager.get_hit_rates()`，前端无需从 Prometheus hits/misses 样本自行测算缓存命中率。

## 数据管理

蓝图: `webui/blueprints/data_management.py`

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/api/data/statistics` | 数据表统计 |
| DELETE | `/api/data/clear/messages` | 清空消息 |
| DELETE | `/api/data/clear/persona_reviews` | 清空人格审查与人格学习 |
| DELETE | `/api/data/clear/style_learning` | 清空风格学习 |
| DELETE | `/api/data/clear/jargon` | 清空黑话 |
| DELETE | `/api/data/clear/learning_history` | 清空学习历史 |
| DELETE | `/api/data/clear/all` | 清空全部插件数据，包含记忆、知识图谱、人格学习、表达方式学习、黑话和运行态学习画像 |

`/api/data/statistics` 会返回 `messages`、`persona_reviews`、`style_learning`、`jargon`、`learning_history`、`memory`、`knowledge_graph`、`runtime_state` 等分类计数。

## Bug 报告

蓝图: `webui/blueprints/bug_report.py`

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/api/bug_report/config` | Bug 上报配置 |
| POST | `/api/bug_report` | 校验最低必填项并返回 GitHub issue 预填链接（`data.url`），不再对外提交 |
| GET | `/api/bug_report/history` | 上报历史 |

WebUI 上传大小由 `WebUIConfig.max_upload_size` 控制，默认 8 MB。

## 目标驱动对话

蓝图: `webui/blueprints/intelligent_chat.py`

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| POST | `/api/intelligent_chat/chat` | 目标驱动聊天 |
| GET | `/api/intelligent_chat/goal/status` | 当前目标状态 |
| DELETE | `/api/intelligent_chat/goal/clear` | 清除目标 |
| GET | `/api/intelligent_chat/goal/statistics` | 目标统计 |
| GET | `/api/intelligent_chat/goal/templates` | 目标模板 |
