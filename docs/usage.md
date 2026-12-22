# 使用指南

本文按当前代码行为描述。WebUI 默认免密，打开 Dashboard 直接进入页面，但免密模式仅允许本机访问；局域网/公网访问需开启 `enable_webui_password` 并设置密码。

## 安装

进入 AstrBot 插件目录:

```powershell
cd C:\path\to\AstrBot\data\plugins
git clone https://github.com/NickCharlie/astrbot_plugin_self_learning.git astrbot_plugin_self_learning
```

重启 AstrBot 或在插件管理页重新加载插件。

## 依赖安装

AstrBot 4.25 起在导入插件前安装 `requirements.txt` 中缺少的运行依赖。可选功能按需安装依赖。

安装完成后:

1. 打开 AstrBot 插件管理。
2. 进入 self-learning 设置页或 WebUI 系统设置。
3. 点击 `基础能力依赖` 或 `全能力依赖`。

依赖档位:

| 档位 | `tier` | 用途 |
| --- | --- | --- |
| 基础能力依赖 | `basic` | WebUI（FastAPI/uvicorn）、SQLite/PostgreSQL、黑话分词、人格审查、表达方式学习 |
| 全能力依赖 | `full` | 基础能力 + MySQL、监控指标、图谱与 ML 分析、LightRAG、mem0 |

包清单的权威定义在 `webui/blueprints/config.py::DEPENDENCY_TIERS`。

依赖安装接口只接受 WebUI 明确确认后的请求:

```json
{"manual_confirmed": true, "source": "webui_settings", "tier": "basic"}
```

如果部署环境禁止 WebUI 安装依赖:

```powershell
$env:ASTRBOT_ENABLE_WEB_DEP_INSTALL="false"
```

## 启动 WebUI

默认地址:

```text
http://127.0.0.1:7833
```

如果 `web_interface_host=0.0.0.0`，局域网内可用服务器 IP 访问:

```text
http://<server-ip>:7833
```

WebUI 相关配置:

- `enable_web_interface`
- `web_interface_host`
- `web_interface_port`

修改 host/port 后 WebUI 会热同步（停旧 server 再按新值重建），不需要重启插件。

远程服务器 / Docker 容器环境下的端口映射、防火墙与安全组放行、WebUI 密码与 SSH 隧道访问，见 [远程部署与连接指南](webui-remote-deployment.md)。内嵌面板则通过 AstrBot 管理面板（默认 `http://127.0.0.1:6185`）的插件管理进入，无需额外端口。

## 基础配置顺序

### 1. 备份人格

使用前先在 AstrBot 原生人格管理中手动备份当前人格。人格学习和审查虽然有保护，但仍建议保留外部备份。

### 2. 设置学习目标

`Target_Settings.target_qq_list`:

- 默认全量学习: 为空、空行或填写 `all`/`*`/`全部`/`全量` 时学习所有非黑名单消息。
- 填用户 QQ: 只学习指定用户。
- 填群组格式: 按当前代码的 QQ 过滤规则处理群组目标。

`Target_Settings.target_blacklist`:

- 排除指定用户或群组（群组写 `group_<群号>`）。
- 黑名单不只在入站采集时生效：风格/表达/黑话/社交分析等学习入口从 `raw_messages`、
  `filtered_messages` 取数时同样在 SQL 层排除，因此拉黑后已经写入的历史消息也不会再
  被学习，无需清洗数据；修改保存后立即生效（下一个学习周期起）。
- bot 自身账号（`self_id`）默认不进入学习数据，不需要手动拉黑；黑名单群组的 Bot 出站
  消息也不再写入 `BotMessage`。

### 3. 设置 Provider

至少建议配置一个 AstrBot Provider:

- `filter_provider_id`: 轻量筛选。
- `refine_provider_id`: 深度提炼。
- `reinforce_provider_id`: 强化学习。

未配置 Provider 时插件仍可加载，但 LLM 相关功能会降级。

### 4. 配置数据库

默认 PostgreSQL:

```json
{
  "Database_Settings": {
    "db_type": "postgresql",
    "postgresql_host": "localhost",
    "postgresql_port": 5432,
    "postgresql_user": "postgres",
    "postgresql_password": "",
    "postgresql_database": "astrbot_self_learning",
    "postgresql_schema": "public"
  }
}
```

插件会在启动时自动创建缺失的 PostgreSQL 数据库、schema 和 ORM 表。默认数据库用户需要具备连接 `postgres` 维护库、创建数据库、创建 schema 和建表权限。

SQLite 回退:

```json
{
  "Database_Settings": {
    "db_type": "sqlite"
  }
}
```

MySQL:

```json
{
  "Database_Settings": {
    "db_type": "mysql",
    "mysql_host": "localhost",
    "mysql_port": 3306,
    "mysql_user": "root",
    "mysql_password": "password",
    "mysql_database": "astrbot_self_learning"
  }
}
```

数据库类型和连接参数修改后需要重启。

## 常用开关

| 功能 | 配置 |
| --- | --- |
| 消息采集 | `enable_message_capture` |
| 自动学习 | `enable_auto_learning` |
| 实时学习 | `enable_realtime_learning` |
| 表达模式 | `enable_expression_patterns` |
| 黑话学习 | `enable_jargon_learning` |
| WebUI | `enable_web_interface` |
| 好感度 | `enable_affection_system` |
| 目标驱动对话 | `enable_goal_driven_chat` |
| 记忆图 | `enable_memory_graph` |
| 知识图谱 | `enable_knowledge_graph` |

## 管理命令

所有命令需要 AstrBot 管理员权限。

| 命令 | 说明 |
| --- | --- |
| `/learning_status` | 查看学习状态和统计 |
| `/start_learning` | 手动启动学习 |
| `/stop_learning` | 停止学习 |
| `/force_learning` | 强制执行一次学习 |
| `/remember <引用或上下文> => <表达示例>` | 手动记住对话上下文，并链入表达方式和对话示例 |
| `/clean_rag_cache [群号]` | 清理 LightRAG LLM 响应缓存（省略群号清全部） |
| `/affection_status` | 查看好感度状态 |
| `/set_mood <类型>` | 设置 Bot 情绪 |

### 好感度只读查询工具（LLM tool）

`query_affection` 查询数据库中的本人分数或当前群排行，不请求模型、不修改分数。普通成员只能查询本人；排行和他人查询需全局管理员，跨群查询仅限管理员私聊明确指定机器人已加入的群号。查询沿用现有 `affection_scope`，不迁移或合并历史记录。

该工具独立于通用 `enable_llm_hooks`，不会为查询开启社交分析或人格学习。数据库未就绪、查询失败和缺少记录分别返回状态；同分用户并列，未记录成员不按零分排名。排行默认返回前 10 名，`limit=1` 至 `20` 返回前 N 名；管理员要求完整榜单时使用 `mode=ranking`、`limit=0`，返回当前作用域全部已有记录。

## Dashboard 使用

Dashboard 共 14 个路由（模块入口 / 总览 / AI 巡检 / 运行监控 / 审查队列 / 黑话学习 / 表达学习 / 人格学习 / 影子模式 / 情绪中枢 / 学习内容 / 图谱 / 功能融合 / 设置），**独立 WebUI 与 AstrBot 内嵌插件页逐路由一致**，任选其一使用即可（平台固有限制见 [文档索引](README.md#文档列表)）。带功能区标注的界面截图见 [README](../README.md#webui-dashboard)。

### 模块入口与总览

模块入口是指挥台总貌：学习效率、待办总量、内容样本、最近批次四个读数，四张学习模块卡和八个系统入口的实时状态卡。总览路由展示消息/学习趋势与当前状态快照。AI 巡检按当前快照生成可执行的关注事项（积压、过滤、健康、降级、委托）。

### 全量设置

通过系统设置页读取 `/api/config/schema`，可编辑所有公开配置项。

注意:

- 标记为只读的字段不应编辑。
- 标记为重启生效的字段保存后需要重启插件。
- 日志等级可立即生效。

### 功能融合

入口: `#/integrations`

用途:

- 查看 Self Learning、LivingMemory、Group Chat Plus 状态。
- 打开各插件 Dashboard 或 AstrBot Pages。
- 查看 companion 插件开发 API。
- 编辑 `Integration_Settings`。

默认策略:

- LivingMemory 存在时，长期记忆写入和注入交给 LivingMemory。
- Group Chat Plus 存在时，回复决策和生成交给 Group Chat Plus。
- 目标插件不存在时，本插件自动使用本地降级能力。

### 审查队列（人格 / 风格 / 黑话）

三个审查栏集中处理学习结果，每条记录展开可见逐行变更差异、示例对话变化与原始审查数据；支持逐条通过 / 驳回 / 删除（均有确认）与全部 / 所选批量操作。

- **待审人格**: 批准后应用或进入后续应用流程；支持对已审记录撤回（回到人格学习页的「最近已审查」）。
- **风格审查**: 批准后会成为 LLM Hook 可注入的 few-shot，可在审查中直接编辑释义。
- **黑话审查**: 审查候选是否成立；黑话学习页提供词库检索、原地编辑、全局/本地范围筛选、批量工具条与导入。
- **最近学习批次**: 查看批次质量与时间，支持重跑学习与删除批次（均有确认）。

### 影子模式

入口: `#/shadow-mode`

影子模式从插件已学习到的群聊记录中选取一位群友，分析其语言行为（句长、语气结尾、标点、问句/感叹比例、代表性表达），生成一份语言行为档案。机器人回复时会把这份档案注入 LLM 请求，使回复模仿该用户的语言节奏和表达习惯。

行为边界:

- 被动生效: 只影响机器人本来就发出的回复，不会让机器人主动发言，也不会产生额外回复。
- 只模仿语言风格，不冒充身份: 提示词明确要求不声称拥有该用户的身份、经历或观点。
- 对群内完全静默: 机器人不会提示影子模式或档案的存在，因此效果只能从回复风格变化上观察。

使用前提:

1. 已配置数据库，且插件已采集到目标群的消息（`live` 来源），或已通过功能融合页导入 QQ 聊天记录（`imported` 来源）。
2. 已开启 LLM Hook 总开关: 设置页 → `运行与内部` → `启用 LLM Hook 上下文注入`（`enable_llm_hooks`，默认关闭）。社交上下文、记忆、黑话、few-shot 和影子模式档案都经由该开关注入，开关关闭时不会注入任何内容。

操作步骤:

1. 打开 Dashboard `影子模式` 页。
2. 选择聊天记录来源: `live`（插件实时采集）或 `imported`(导入的历史记录)。
3. 选择来源群组，候选列表会显示每位群友的消息数；至少 3 条有效文本才会标记为可学习。
4. 填写生效群组: 档案在哪个群生效，通常与来源群组相同。
5. 选择群友并点击 `学习并启用`。学习会分析该用户最近最多 500 条消息中的有效文本（长度不小于 2、非纯媒体占位、不含指令性内容），同一来源重复学习会覆盖并更新档案。
6. 在生效群组正常与机器人对话，观察回复的句长、语气词、标点和表达习惯变化。

规则与限制:

- 同一生效群组同时只启用一份档案，启用新档案会自动停用该群组其它档案。
- 上下文检索与其它 LLM Hook 上下文并行执行，单源超时由 `llm_hook_context_timeout`（默认 3 秒）控制。
- 档案包含统计数据和最多 10 条代表性表达，注入位置为用户消息尾部的 `<context>` 块（`extra_user_content_parts`），不修改 system prompt，不影响 provider 前缀缓存。

启用了档案但群里看不到变化时，按 [常见问题](#影子模式启用了但没有效果) 排查。

### 学习内容查看

`/api/style_learning/content_text` 汇总展示学习链路中的具体内容，包括:

- 原始消息。
- 筛选消息。
- 表达模式。
- 风格学习记录。
- 人格审查记录。
- 学习批次和会话。

用于定位学习没有产出时卡在哪一层。

### 图谱

Dashboard 支持:

- 记忆图: `/api/graphs/memory`
- 知识图谱: `/api/graphs/knowledge`
- 社交关系图谱和分享链接。

返回数据是节点、边、分类结构，前端按可视化图渲染。

## 日志等级

在 AstrBot 日志面板将本插件的日志等级设为 `DEBUG` 可以查看候选、注入耗时和内部状态。需要跟踪函数调用时，在插件的高级设置中开启「函数调用追踪」。

## 常见问题

### 插件加载失败: 缺少依赖

确认 AstrBot 已安装 `requirements.txt` 声明的运行依赖。可选功能缺少依赖时，可以在 Self Learning 面板中手动安装对应档位。

### WebUI 打不开

检查:

1. `enable_web_interface=True`
2. 端口 `7833` 是否被占用。
3. AstrBot 日志中是否有 `[WebUI] Web服务器启动成功`。
4. 如果改过 host/port，确认 WebUI 已按新地址重建（看启动日志）。

### AstrBot 面板里的插件页报「数据库管理器未初始化」

AstrBot 官方面板页只依赖插件的 `ServiceContainer`，不依赖 7833 独立服务，因此
关闭 `enable_web_interface`、WebUI 依赖缺失或端口占用都不会影响面板页。
若仍出现整页报错，按顺序排查:

1. AstrBot 日志里插件是否加载成功（`bootstrap` 或 `initialize` 报错会让服务未就绪）。
2. 是否有 `[WebUI] 服务容器已绑定` 日志；缺失说明插件未走到生命周期启动。
3. 数据库是否启动成功（`[DomainRouter] 数据库启动成功`），失败时面板会显示空数据而不是报未初始化。
4. 重载插件后重试；面板页会在新服务就绪时自动补绑定容器。

### 学不到内容

检查:

1. `enable_message_capture=True`
2. 当前用户未被黑名单排除。
3. `RawMessage` 是否增长。
4. 消息长度是否满足阈值。
5. `enable_expression_patterns=True`
6. Bot 是否有出站文本进入 `BotMessage`。
7. 群组消息是否达到 `min_messages_for_learning`。
8. 是否有待审记录未批准。
9. Provider 是否可用。

### 功能融合未生效

检查:

1. Dashboard `功能融合` 页是否检测到目标插件。
2. 目标插件是否已启用且加载成功。
3. `Integration_Settings` 中两个委托开关和两个禁用本地能力开关是否为 `true`。
4. 插件名是否与实际 AstrBot star 名称匹配。
5. 日志等级设为 `debug` 后查看 `[功能融合]` 和 `[V2Integration]` 日志。

### 影子模式启用了但没有效果

影子模式只在 LLM Hook 注入开启时生效，且效果体现在回复风格上，本身较为克制。按顺序检查:

1. 设置页 → `运行与内部` → `启用 LLM Hook 上下文注入`（`enable_llm_hooks`）是否开启。该开关默认关闭，关闭时影子档案不会注入，这是最常见的原因。
2. 影子模式页的 `影子档案` 列表中，目标群组的档案是否处于启用状态。
3. 档案的生效群组是否与实际对话的群号完全一致；私聊场景下为发送者 QQ。
4. 机器人回复是否经由 LLM 生成。影子模式只改写风格，不产生额外回复。
5. 日志等级设为 `debug` 后，回复前应出现 `[LLM Hook] 已准备影子模式档案` 日志；如果出现 `总开关未启用，跳过上下文注入`，即为第 1 条原因。

### 数据库建表失败

检查:

1. 数据库驱动是否已安装。
2. 用户是否有创建数据库和 schema 的权限。
3. PostgreSQL schema 名称不为空且不包含非法字符。
4. SQLite 数据目录可写。

### 修改配置后没变化

数据库连接参数、数据目录、周期学习巡检开关、黑话联网释义厂商/Key 需要重启。WebUI host/port 热同步，日志等级和大部分学习阈值可立即生效。
