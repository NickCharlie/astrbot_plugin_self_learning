# Changelog

所有重要更改都将记录在此文件中。

## [6.0.1] - 2026-12-23

### 修复：数据目录识别与迁移的更名健壮性（市场审查回归）

6.0.0 市场审查发现：插件更名后 PLUGIN_NAME/DEFAULT_DATA_DIR 与 metadata.name 可能不一致，持久化数据会落到旧名目录。主仓库名称本身一致，此版把审查中验证过的健壮性增强落回主线：

- `uses_default_data_dir` 改为识别一组历史默认路径（`LEGACY_DEFAULT_DATA_DIRS`），旧配置里写着的默认路径仍被视为默认值，落到当前宿主目录。
- `_migrate_legacy_data_dir` 候选加入宿主 `plugin_data/<PLUGIN_NAME>` 与全部历史默认目录；目标目录非空时不覆盖，迁移经临时目录原子落位。
- 新增回归：PLUGIN_NAME/DEFAULT_DATA_DIR/内嵌页前缀与 metadata.name 一致性；历史默认路径识别与旧目录迁移不覆盖新数据。

审查过程在独立 fork（astrbot_plugin_self_learning_review）完成，6.0.1 已通过市场审核。

## [6.0.0] - 2026-12-22

### 架构重构：清除死代码与双路径导入（能力零变更）

按"保持所有能力不变"的约束做整体清理与架构收敛，净删约 1.27 万行。8 条管理命令、132 条 WebUI 路由、24 组 154 个配置项、60 张 ORM 表逐项对齐 5.0.5 基线。

**删除的死模块与孤儿服务**（全部经 AST 引用统计 + 全仓库调用点计数核实，零调用、零测试触达）：

- `core/llm_client.py`：早已被 `FrameworkLLMAdapter` 取代，全仓库无导入。
- `IntelligentResponder`（790 行）：调用点于 2025-11-26（8bdf3a1）移除后 13 个月无入口，lifecycle 仍构造但无人读取。删除服务、工厂方法、装配与 `IIntelligentResponder` 接口；`feature_delegation` 的回复委托判定、配置项与融合面板展示保留（服务于 companion 插件），委托日志措辞同步去掉已不存在的本地回复器。`disable_local_reply_when_delegated` 为历史保留项，现仅影响委托状态判定与面板展示。
- `AdvancedLearningService` / `IntelligenceEnhancementService`：在 lifecycle 被构造注册但从不 `start()`、无任何方法调用，内部方法只被死公开方法触达。
- `TrainingDataExporter`（676 行）：导出路由实际走 `MaiBotLearningImporter.export_json`，本模块从构造起无人调用。
- `maibot_integration_factory.py`、`persona_web_manager` 全局单例与 getter/setter、`PersonaAnalyzer`（实现本身含 int 与 list 比较的错误）、`services/sqlalchemy_database_manager.py` 转发 shim（9 个纯 `super()` 转发）。

**Repository 层收敛**：删除 28 个零实例化的类与 116 个零调用方法；Facade 对这些领域直接写 SQL，Repository 包装从构造起空转。jargon / jargon_expression / message / persona / knowledge_graph 五个模块清空后删除。**ORM 表定义全部保留**，建表与迁移能力不变；`repositories/__init__` 补上此前漏导出的 ExpressionPattern / ConversationGoal / Reinforcement* 活类。

**消除 96 处双路径导入**：`try: 相对导入 / except ImportError: 同名绝对导入` 是 4.4.0 事故的成因——相对层级写错时 fallback 恰好可解析，把 bug 掩盖到真实部署才炸。生产代码只保留包内相对导入；45 个测试文件统一到 `astrbot_plugin_self_learning.*` 包路径（此前 63 个包路径与 44 个顶层绝对导入并存，正是 fallback 的存在理由）；可选第三方依赖与 astrbot 内部路径的降级 guard 不变。新增结构化回归测试禁止再引入同名符号的绝对导入 fallback。

**死策略链**：`create_learning_strategy` 零调用者，下游 `StrategyFactory` / `ProgressiveLearningStrategy` / `BatchLearningStrategy` / `LearningContextBuilder` / `MaiBotLearningStrategy` / `ILearningStrategy` / `LearningStrategyType` 仅测试引用，代码与对应测试一并删除。`initialize_all_services` / `start_all_services` 失去唯一生产调用者后同删；活的学习启动走 `learning_scheduler` + `group_orchestrator`，debug/trace 接线另有两处活路径，不受影响。

**其余死代码**：死接口（IConfigurable / ILearningSession）、20 个零引用枚举/数据类（值也不出现在任何 prompt）、statics 10 个死常量类、4 个死 prompt、43 个零调用点方法（guardrails 5 个 parse_*、置信度链、persona 兼容转发、diversity 未接线方法等）、256 处未使用导入。保留的 8 处有意再导出加注释/noqa 显式标注（ruff F401 autofix 会误删它们）。`utils/schema_validator.py`（独立 CLI 运维工具）与 `EnhancedInteractionService`（消息流水线每条消息调用）明确保留。

### 文档：修正失真，收敛单一事实源

- **认证描述过期**：多份文档仍写"中间件直接放行/免密"，实际密码鉴权早已实现；补上遗漏的 `/api/webui_password/setup` 与 `/api/password_status` 路由，写明免密模式的本机限制（local_guard 回环 + Host 双重校验）。
- **WebUI host/port 实为热同步**（`_sync_webui_manager` 停旧 server 重建），五处"需重启"改正；重启清单补 `enable_learning_sweep` 与 `jargon_websearch_*`。
- 配置项数 143 → 154（24 组）；四份命令表补 `/clean_rag_cache`；`Server_Settings` 组不存在（实际在 `Self_Learning_Basic`）；`include_mood` 在 LLM Hook 已读配置（issue #325），文档仍称硬编码关闭；Dashboard 路径改为 Solid.js SPA（`web_res/static/dashboard/`）；SECURITY.md 支持版本 4.3.x → 5.0.x；已验证 AstrBot 版本 4.30.0 → 4.30.4；CONTRIBUTING/PR 模板的 develop 分支、行长 120、SQLite/MySQL 检查项改为 main / 100（ruff 强制值）/ PostgreSQL 默认。
- **configuration.md 双份维护消除**：手写表格与生成区重复维护 13 组字段且已漂移（Learning_Parameters 只列 3 项实际 8 项），手写区改为只写生成表无法表达的行为语义、联动、生效时机与成本取舍，字段一律以 `_conf_schema.json` 生成区为单一事实源。
- 跨文件重复收敛：源码入口三份清单 → docs/README 一份；Hub 11 条路由表 → webui-api.md 一份；依赖安装确认/档位/禁用开关四份 → usage.md 一份（档位按 `DEPENDENCY_TIERS` 校正，basic 含 asyncpg）；命令表 architecture 改实现映射 + 链接。
- CHANGELOG 结构：删除错位空 [Unreleased]，重名 Next-2.0.0 按日期区分。全部 md 链接与锚点校验 0 broken。

### 验证

- 全量测试 **1437 passed / 1 skipped**（较 5.0.5 少的 19 项均为已删符号的测试；skip 为可选依赖 json-repair 未装）。
- `data.plugins.astrbot_plugin_self_learning` 真实包路径导入 29/29 模块通过；ruff 与 compileall 全绿。
- **本地 AstrBot v4.30.5 真机端到端**：插件加载与三次配置热重载零报错；开放 API 确认 activated、schema 24 组 154 项与仓库一致；18 条内嵌页 API 桥全部 ok 且递归扫描零分区错误；真实消息走通 采集→落库→jieba 黑话预筛→好感度 LLM 分析→消息流水线，消息数 1→7 与发送数吻合；Hub `/context` 注入文本携带实时好感度（4/100）与完整 prompt 保护包装；`/learning_status` 命令直通（skip:system_or_command_sample）正常；Hub 11 路由、外部消息 ingest、独立 WebUI SPA 与 schema（24 组 154 字段、43 provider、零警告）全部正常。
- 主 LLM 注入钩子（on_llm_request）因实例 `provider_settings.enable=False` 未被触发，已验证其注册与共用服务链路（Hub /context 同源）；未改动实例全局配置。

## [5.0.5] - 2026-12-11

### 修复：截断响应中的 JSON 恢复边界（PR #334，@VailElla）

5.0.4 合入的解析器改动在截断响应上仍有两处会把破损内容当成结果。

- 未闭合容器内部的 Markdown fence 不再被当作独立结果边界。此前 `[{"word":"partial",\n```json\n[{"word":"embedded"}]\n```\n` 会返回 `embedded`，且掩盖后面的真实结果。
- 判断条件收紧为「容器仍开启且该处没有未闭合字符串」：未闭合字符串后的 fence 仍是有效的恢复边界，`test_unclosed_string_allows_separate_fenced_result` 保护的场景不受影响。
- `_ResumeBoundary` 改为持有完整响应加读取上界，恢复段不再复制递增前缀。
- 新增回归测试覆盖「fence 位于未闭合容器内」的两种 `auto_fix` 取值。

### 未采纳的审查建议

Sourcery 另提了两条，核对后不改：

- **未闭合引号包裹的对象**：与既有 `test_stray_quote_does_not_consume_inline_json` 结构同构——两者引号数相同、都以未闭合引号结尾、容器都在引号之后，无法用结构区分。任何足以拒绝前者的启发式都会破坏后者。
- **超线性恢复开销**：前缀复制已消除，剩余开销来自恢复段重复扫描。真实响应只有数 KB，此路径耗时为微秒级；重构分节方式超出该 PR 范围。

## [5.0.4] - 2026-12-11

### 上架规范修复

插件市场驳回 5.0.3：`webui/server.py` 的异步 `start()` 直接调用同步 `socket.socket()` / `connect_ex()` 做端口探测，会阻塞事件循环。

- 抽出 `_probe_tcp()` 同步实现，`_is_port_available()` 改为 `async def` 并经 `run_in_executor` 调用，探测期间事件循环不再被占用。
- `_verify_tcp()` 复用同一实现，两处探测的 host 归一化规则保持一致。
- 补回归测试：探测期间并发 ticker 仍在推进，且探测线程不是事件循环线程。

### 修复：LLM 返回的顶层对象数组被丢弃（PR #333，@VailElla）

黑话提取时模型返回 `[{...}, {...}]`，旧的 `extract_json_content` 会剥掉外层方括号，只剩第一个对象或直接得到非法 JSON，多条候选全部丢失。

- `extract_json_content` 改用 `JSONDecoder.raw_decode` 解码完整容器，不再以第一个 `{` 锚定边界；混合文本里跳过无关的方括号示例与更早的标量数组。
- 修复时保留容器原形，不改写字符串内部的标点、引号与关键词；`True` / `False` / `NaN` / `Infinity` 等非标准常量按 JSON 语义归一。
- 截断或非法容器不会把内层对象提升为结果，同时继续向后扫描后续有效结果。
- 新增回归覆盖 Markdown 代码块、混合散文、嵌套容器、转义引号与原文逐字保留。

## [5.0.3] - 2026-12-10

### 上架规范修复（插件市场两次驳回的共同原因）

插件市场驳回了 5.0.0 与 5.0.1，原因相同：`utils/logging_utils.py` 通过 `importlib` 加载内置 `logging`、自建 logger，还改写了 `logging.Logger`，违反「logger 必须且只能从 `astrbot.api` 导入」的硬性规范。

- 删除 `utils/logging_utils.py`，全仓 153 处调用点统一改为 `from astrbot.api import logger`。
- 移除 TRACE 自定义等级与 `_AstrBotRecordDefaults` 过滤器：这些补丁原本是为了让插件自己的 logger 满足 AstrBot 的格式化字段，改用官方 logger 后由框架负责。
- `log_level` 不再是插件自己的日志等级，改为「函数调用追踪」开关，取值只剩 `off` / `trace`，追踪记录输出到 DEBUG。旧配置里的 `error`/`warning`/`info`/`debug` 自动归一为 `off`。日志等级改在 AstrBot 日志面板按插件设置。
- `data_dir` 默认值改为空串，留空即跟随 `StarTools.get_data_dir()`；旧默认路径在迁移时仍被识别。

### 适配 AstrBot 4.30.4

- `embedding_provider_id` / `rerank_provider_id` 改用官方面板的 `_special: select_provider_embedding` / `select_provider_rerank`，可在插件页直接选择已启用的模型；旧面板忽略该键，仍按原来的 provider ID 文本处理。
- 新增 `learning-context` 插件服务（`service_protocol.py` + `contract/learning-context/__init__.pyi`）：同实例插件可按 `nickmo, eterultimate/astrbot_plugin_self_learning` 取到句柄，读取指定会话已审核的风格示例与匹配的已确认黑话。服务只在框架提供 `context.service.provide` 时注册，旧版 AstrBot 不受影响。
- `requirements.txt` 声明启动所需依赖。AstrBot 自 4.25 起会在导入插件前安装缺失项；更早的版本请用面板的「基础能力依赖」手动安装。

### 低版本回退

`metadata.yaml` 仍声明 `astrbot_version: ">=4.11.4"`，4.30.4 的两项新能力在旧版上逐项降级，不阻断加载：

- 插件服务看 `Context.service.provide` 是否存在，缺失则不注册；调用方改用 Hub HTTP 接口。
- 面板选择器看 AstrBot 版本，4.30.4 之前不展示。旧面板本来就会忽略未知 `_special` 并退化为文本框，因此写入 provider ID 仍然可用。
- 启动时 `compatibility_notes()` 把降级项逐条写进日志（前缀 `[兼容性]`），用户能直接看到少了什么。

### 修复

- `PluginConfig.create_from_config` 在 `data_dir` 为空时回落到常量 `./data/plugin_data/...`，相对当前工作目录；AstrBot 换工作目录启动就会把数据写到别处。改为走 `StarTools.get_data_dir()`。
- `ConfigService._apply_monitoring_settings` 的兜底导入写死了一个仓库目录名，且该模块里已没有 `importlib`。改为复用 `sys.modules` 里已在服务的 instrumentation 实例，缺失时按插件目录名导入，并补回导入。
- `LearningContextServiceImpl.get_context` 直接读 `jargon_query_service` 与 `plugin_config`，生命周期未跑完时抛 `AttributeError` 打断调用方插件。改为 `getattr` 读取，缺失时返回空上下文。
- `learning-context` 服务补 10 项单测，覆盖返回值、边界校验、开关关闭与生命周期缺失路径。

### 工程

- 伴随插件（Group Chat Plus / LivingHello）完成初始化后才参与委托判断，避免加载顺序导致误判。
- Group Chat Plus 面板探测改用 `aiohttp` 异步请求，同一事件循环内合并并发探测，不再占用线程池。
- 测试与 CI 改用真实目录名 `astrbot_plugin_self_learning` 导入，不再依赖 `self_learning_EterU` junction。CI 里的软链/junction 步骤一并删除，本地跑测试也不用再建这个别名。

## [5.0.2] - 2026-12-07

### 修复：私聊判定改用 AstrBot UMO 会话类型（PR #331）

- 5.0.1 用 `group_id == sender_id` 猜测私聊，有两个真实缺陷：成员 QQ 号恰好等于群号时群聊行被误判；不同平台相同 ID 无法区分。
- AstrBot 的 UMO 是 `platform:message_type:session_id`（`MessageSession.__str__`），`message_type` 段即 `GroupMessage` / `FriendMessage`，是框架给出的权威依据。
- `utils/learning_scope.py` 新增 `chat_type_from_umo` / `chat_type_from_event` / `normalize_chat_type`，取值顺序 UMO → `is_private_chat()` → `get_message_type()`。
- `raw_messages` 新增 `chat_type` 列，采集写库时从事件 UMO 写入；仓储、收集器、Facade 读写链路补齐。Hub 摄入接口接受可选 `chat_type` 并透传到 `MessageData` 与 V2 路径（Hub 没有 UMO，私聊调用方应显式传入）。
- `is_private_learning_scope` 优先用 `chat_type`；缺失时才回退旧约定，历史行为不变。
- 启动迁移对 `chat_type IS NULL AND group_id = sender_id COLLATE BINARY` 的历史私聊行回填一次，并用 `plugin_metadata` 记录完成标记，避免大表每次启动全表扫描。`COLLATE BINARY` 防止 MySQL 大小写不敏感排序规则把不同 ID 判成相等。

### 已知限制

历史行没有 UMO，只能按 ID 相等回填。因此“历史数据 + 成员号恰好等于群号”这一组合仍会被当成私聊；新写入数据不受影响。

### 验证

- 新增测试：同 ID 的群聊行仍是边界（`GroupMessage` 覆盖 ID 猜测）、私聊 UMO 即使 ID 不同也判私聊、采集落库后 `chat_type` 正确。
- 临时 SQLite 手工验证迁移：旧表自动补列，历史私聊行回填 `FriendMessage`，群聊行保持 NULL。
- 全量 1343 passed / 1 skipped；ruff 无告警；CI 15 项全绿。
- 本地 AstrBot 4.30.3 实例（`uv run main.py`，OpenAPI `http://localhost:6185/api/v1`）加载验证。

### 版本

- 版本号由 5.0.1 提升至 **5.0.2**。

## [5.0.1] - 2026-12-07

### 修复：私聊消息被 100% 标成 Bot 定向发言，学习链路停摆（issue #329，PR #330）

- 根因：AstrBot 在 `friend_message_needs_wake_prefix=false`（框架默认）时，会在 `waking_check/stage.py` 给每条私聊消息置 `is_at_or_wake_command=True`。`MessagePipeline._is_bot_target` 直接把它当成显式 @ Bot，私聊行于是全部存成 `is_bot_target=true`。
- 下游 `conversation_samples.is_human_learning_message` 与 `progressive_learning._filter_messages_with_context` 又把 `is_bot_target` 当作「Bot 自己发的消息」剔除，导致私聊批次样本被清空：`learning_batches`、`style_learning_reviews` 停止新增，日志只剩「直接学习 0 条原始消息」。
- 修复：`_is_bot_target` 在私聊场景直接返回 `False`，群聊仍按 @/唤醒词/引用 Bot 判定对话边界。批次过滤与人类样本判定只对**群聊行**应用 `is_bot_target` 边界；私聊历史行（`group_id == sender_id`）即使带旧的误标值也照常参与学习，不做破坏性数据回填。
- 可见性：批次过滤为空时输出 `warning` 并注明原始条数与过滤原因；实时表达学习有效消息不足 5 条时由 `debug` 升为 `info`，不再出现「只有开始、没有下文」。
- 已知限制：私聊历史行以 `group_id == sender_id` 识别，因为 `raw_messages` 没有 `chat_type` 列。极端情况下成员 QQ 号恰好等于群号会被误判为私聊行，只影响该条边界语义，不改写数据。彻底消除需新增会话类型列与取证查询，留待独立改动。
- `docs/learning-flow.md` 补充 `is_bot_target` 的私聊语义，并说明 `is_bot_target=0` 只是 4.7.3 增量迁移的默认值，不能作为历史样本基线。

### 验证

- 新增回归：私聊唤醒标志不计入 Bot 定向发言；历史私聊误标行仍进入批次。
- 全量单测 1246 passed / 1 skipped；CI（pytest、六组 smoke、Ruff、CodeQL、Sourcery）全绿。
- 未在真实私聊实例复测；本地 AstrBot 检出停在 v4.30.0，未对 v4.30.3 做运行期验证。v4.30.2/4.30.3 的改动集中在框架侧（JWT 校验、桥接路径、`send_message_to_user` 权限、插件安装/修复流程），未触及本插件使用的运行时接口。

### 版本

- 版本号由 5.0.0 提升至 **5.0.1**。

## [5.0.0] - 2026-12-02

### 适配 AstrBot 4.30

本轮针对 AstrBot v4.30.0（2026-12-01 发布）做兼容与能力接入。插件仍保留 `astrbot_version: ">=4.11.4"`，新逻辑都在运行时探测框架能力，旧版行为不变。

- **日志归属修正**：插件日志此前被 AstrBot 归到别的插件名下。根因在框架的调用方推断：`astrbot.api.logger` 按 `star_map` 的包前缀匹配调用方，而 `astrbot_plugin_irmia_devkit` 把 `data.plugins.astrbot_plugin_irmia_devkit` 这个**前缀**（而非模块全名）写进了 `star_map`，于是所有 `data.plugins.*` 模块的日志都被算到它头上。本插件改用框架约定的 `astrbot.plugin.astrbot_plugin_self_learning` logger，归属只取决于自己；WebUI 日志页的插件筛选与「每插件日志等级」也随之正确生效。
- **命令回复跟随会话语言**：接入 v4.30 新增的 `Context.get_locale(umo)`，`/learning_status`、`/affection_status`、`/set_mood`、`/remember`、`/clean_rag_cache` 等命令的输出按会话语言在中文/英文之间切换。框架没有该接口（4.30 之前）或查询失败时回落到中文，命令不会因为语言解析失败而报错。
- **页面声明与文案**：`metadata.yaml` 新增 `views` 声明（v4.30 起按 `ViewSpec` 严格校验）与 `category: ai_context`；`.astrbot-plugin/i18n` 同时提供 `views.dashboard` 与 `pages.dashboard`，因为 v4.30 的服务端序列化把页面标题的 i18n 键从 `pages.*` 换成了 `views.*`，只写旧键会让内嵌页标题退化成目录名 `dashboard`。
- 内嵌页 API（`/astrbot_plugin_self_learning/page/*`）在 v4.30 的 `plugin_scope` 机制下实测正常，无需改动。

### 工程

- 新增 `utils/reply_locale.py`：集中管理用户可见文案的中英两版，`render()` 对未知 key、未知语言、缺参数都做降级，不会在命令处理里抛异常。
- `utils/framework_compat.py` 增加能力探测（`supports_plugin_locale` / `resolve_locale` / `resolves_page_title_i18n`），把版本判断收敛到一处。
- 测试：`test_reply_locale.py` 覆盖语言切换、数值格式化、降级路径与 logger 命名；`test_framework_compat.py` 补充 4.30 能力探测的边界。

### 版本

- 版本号由 4.9.9 提升至 **5.0.0**（框架级兼容改造 + 新增会话语言能力）。

## [4.9.9] - 2026-11-27

### 修复：黑话联网释义「跟随 AstrBot 配置」永远读不到全局搜索密钥（issue #324）

- 根因：`core/plugin_lifecycle.py` 初始化联网释义服务时传入 `getattr(plugin, "config", None)`。AstrBot 传给插件的 `config` 是按插件 `_conf_schema.json` 生成的**插件级**配置（`star_manager.py` 中 `AstrBotConfig(config_path=.../{插件名}_config.json, schema=...)`），只含插件自己的分组，不存在 `provider_settings`；全局配置必须走 `context.get_config()`。因此 `WebSearchClient` 读到的 `provider_settings` 恒为空，`available()` 恒 `False`，联网补释义静默跳过——而启动日志仍提示「已启用」。
- 修复：新增 `_astrbot_global_config()`，优先 `context.get_config()`，旧版框架无该方法时保留原行为。
- 采纳 issue 中的补充建议，支持 AstrBot 多配置文件路由：新增可选 `config_resolver`，按 group_id → UMO 解析该会话的 `abconf` 档案；档案内含搜索密钥则优先使用，否则回落默认配置，单配置部署行为完全不变。`JargonMiner` 现将 `chat_id` 透传给 `supplement()`。

### 新增：注入源可独立开关（issue #325）

- 新增 `enable_diversity_injection`：此前开启 `enable_llm_hooks` 后会强制附带随机语言风格、推荐回复模式、句式指引与最近 5 条历史回复摘录，无法单独关闭。现可只保留黑话/好感/情绪等需要的上下文。
- 新增 `enable_psychological_injection`：此前 `include_psychological` 硬编码为 `True` 且无配置项。关闭后同时停掉行为指导的后台心理画像生成，而不只是隐藏输出。
- 修复 `include_mood_info` 在 LLM Hook 链路失效：该值此前被硬编码为 `include_mood=False`，而 `IntelligentResponder` 走的是配置值，同一开关在两条注入链路上行为相反。
- 修复一处耦合缺陷：`diversity_manager` 未初始化时 `LLMHookHandler.handle()` 直接 `return`，连带跳过社交、黑话、V2、few-shot、影子等全部注入。现改为只跳过多样性来源。
- 同步 `_conf_schema.json`、WebUI `runtime_fields` 与 `docs/configuration.md`（由 `gen_config_reference.py` 重新生成）。

### 修复：黑话统计预筛的健壮性与内存上限

- `_STOPWORDS` 原本在 `_is_stopword()` 内每次调用重建约 170 项 frozenset（实测 2.04 µs/次，提到模块级后 0.03 µs），而该函数位于每条消息每个 token 的热路径上。
- `jieba` 未安装时 `_ensure_jieba()` 的 `except ImportError` 不置位、`import jieba` 又在调用方，导致每条消息都抛 `ImportError` 且告警日志重复刷。现在只尝试一次，失败后降级为「无统计候选」，挖掘器自然回退到 LLM 提取。
- 删除只写不读的死状态 `_dirty_groups` 与 `_global_term_freq`。
- 群组表改为 LRU（上限 50），单群词表上限 2000，单个词条的发送者表上限 50；淘汰时同步清理辅助表，避免长跑后内存单调增长。
- 词表淘汰改为按（频次, 首次出现时间）双键排序：原先只按时间戳，同一批消息内时间相同会导致淘汰顺序不确定并可能丢失高频词。

### 修复：联网补释义写回不再覆盖并发更新

- `_supplement_via_web` 原先把读取到的整行快照重新提交，而 `update_jargon` 是逐字段覆盖，会回退掉读取之后并发写入的 `count` 与 `raw_content`。现只提交 `id` 与其释义相关字段。
- 手动指定搜索厂商但未填 API Key 时，不再因为会话档案中含有**其他**厂商的密钥而改走其他厂商。

### 版本

- 版本号由 4.9.8 提升至 **4.9.9**（缺陷修复 + 配置开关，patch）。

## [4.9.8] - 2026-11-26

### 修复：Bug 反馈改走 GitHub issue 模板（云函数已欠费停服）

- 旧实现把面板内容 POST 到禅道云函数 `zentao-g-submit-*.fcapp.run`，该云函数所属账号欠费后固定返回 `403 AccessDenied: Current user is in debt`，插件侧无法修复。现改为不发起任何网络请求：由面板整理字段、拼出仓库 `bug_report.yml` 的预填链接，再由用户在 GitHub 上确认提交。
- 预填键取自模板元素 `id`（GitHub 官方文档把 issue form 的 `id` 定为 URL query 预填的规范标识），并非 `?body=`——YAML issue form 不支持 `body` 预填。
- `POST /api/bug_report` 契约保持 `(success, message, data)`，`data.url` 为预填链接；双端面板改为打开该链接（独立 WebUI `window.open`，内嵌页同样新标签页打开），不再提示「已提交」。
- `.github/ISSUE_TEMPLATE/bug_report.yml` 补 `severity` / `priority` / `type` / `contact` 四项，让面板已有的维度成为正式字段；双端面板同步补 `description` / `expected`（模板必填项，原先打开后是空白必填框），这几项不再重复塞进复现步骤，只有模板没有落点的浏览器信息才追加到步骤末尾。
- 操作系统改为下拉（模板 dropdown 只认固定选项），默认值由浏览器 UA 推断报告者环境而非服务器 `platform.system()`，自由文本如 “Windows 11” 会归一到模板选项，无法识别则留空让用户选。
- 弹窗被浏览器拦截时不再清空草稿，改为提示可手动打开的链接；联系邮箱标注「会公开在 issue 中」。
- 清掉已无调用者的 `bug_cloud_url` / `bug_cloud_verify_code` 死配置，新增 `bug_report_repository`（可用 `ASTRBOT_BUG_REPORT_REPOSITORY` 覆盖，非 `owner/repo` 形式回退默认值）；`docs/webui-api.md` 同步新契约。
- 测试：新增 `test_bug_report_github_issue.py`，校验预填键必须由模板 `id` 声明（模板与代码漂移即失败）、必填项齐全、OS 归一与非法值留空、空白仓库名回退，且提交路径不触网（monkeypatch `aiohttp.ClientSession` 断言零调用）；前端用例覆盖打开预填链接与「弹窗被拦保留草稿」。

### 版本

- 版本号由 4.9.7 提升至 **4.9.8**（反馈通道失效的缺陷修复，patch）。

## [4.9.7] - 2026-11-26

### 修复：影子档案无法删除、反复学习后持续堆积（issue #321）

- 后端补齐清理入口：`DELETE /api/shadow-mode/profiles/<id>`，以及内嵌页 `page/shadow-mode/action` 的 `delete` 动作；档案数据（含 traits 与示例）全部存放在自身行内，删除即整行移除，不产生孤儿记录。重复删除同一 ID 返回 404；并发删除时若目标行已被另一请求删掉（`repository.delete` 影响 0 行），同样按 404 处理而不是回报成功。
- 双端都加了删除按钮与二次确认：独立 WebUI 影子档案行新增「删除」（危险色，确认文案带用户名与生效群组）；内嵌页沿用 `data-shadow-profile-action` 事件委托，新增 `delete` 取值走统一 `showConfirm`，成功后清理 `shadow-mode` / `shadow-candidates` 缓存并刷新。
- i18n 同步补齐 `shadow.deleteTitle` / `deleteMessage` / `deletedToast` / `deleteFailed` 中英两份 JSON；`docs/webui-api.md` 补上 DELETE 契约（成功回显被删档案，不存在 404）。
- 测试：路由集成测试覆盖删除后列表清空与重复删除 404；服务层覆盖并发删除影响 0 行时抛「影子档案不存在」；`test_page_api_shadow_worldbook.py` 覆盖内嵌页 `delete` 动作透传；前端 `ShadowModePage.test.tsx` 锁定「未确认不发请求、确认后以 DELETE 删除并提示」。

### 版本

- 版本号由 4.9.6 提升至 **4.9.7**（缺失清理入口的缺陷修复，patch）。

## [4.9.6] - 2026-11-24

### 兼容：LivingMemory 2.15 作用域、黑名单与 Group Chat Plus 显示名（PR #320）

- `remember` 直写镜像 LivingMemory 2.14+ 的 `filtering_settings.group_blacklist`，黑名单优先于白名单；支持群号、完整 UMO、前缀与尾段匹配。命中黑名单时不再回退本地 `memories`，返回 `memory_denied=true`，表达方式/示例/风格审查等学习产物仍保存。
- 镜像 `user_scope_ignore_platform`：开启后用户作用域为 `livingmemory:user:<身份>`，不再带平台段；同步兼容基线至 LivingMemory `2.15.0`。
- Hub `memories/remember` 接收的 `unified_origin`/`session_id` 必须与 `group_id` 一致，否则回退到已记录的分组会话映射；完整 UMO 黑名单条目在缺少可信会话时也按群匹配，防止伪造会话绕过。
- Group Chat Plus 检测新增 `chat_plus` 显示名别名，适配插件目录改名后的稳定识别。
- AstrBot 4.29.4 实机验证：官方插件页 API 返回 200，融合状态正确识别 `memory_delegated=true`（LivingMemory）。
- 新增作用域解析、黑名单优先级/匹配、Hub 会话归属与命令提示的回归测试。

### 版本

- 版本号由 4.9.5 提升至 **4.9.6**（依赖兼容性修复，patch）。

## [4.9.5] - 2026-11-14

### 新增：可配置的学习忽略正则，过滤媒体解析卡片与裸引用（PR #316，issue #315）

- 新增 `Target_Settings.learning_ignore_patterns`（默认空）：管理员按行填写 Python 正则，命中即视为非学习样本，入站与出站都生效；适合过滤 B 站等媒体解析插件回传的卡片文本（`🎬 标题：…`）与用户发送的 BV 号 / b23.tv 链接。
- 规则在启动时编译，WebUI 修改后即时重编译；无效正则或超大重复次数只记录告警并跳过，不影响其余规则。匹配只针对消息前 2000 字符，降低回溯爆炸时的最坏工作量。
- 统一闸门覆盖采集、学习取数、对话对、黑话挖掘（过滤后样本不足时自动扩大取数窗口）、记忆重放、社交关系分析，以及 Hub 入站（命中后不再进入 V2 摄取缓冲区）。
- 新增 `test_learning_ignore_patterns.py` 覆盖出站卡片、入站 BV、无效/溢出正则、长度上限与采集器拦截；`docs/configuration.md` 重新生成（151 → 152 项）。

### 新增：表达样本 LLM 语义校验（issue #311）

- 新增 `enable_expression_pair_llm_verify`（默认 `false`，位于 MaiBot 增强组）。规则抽取保持现状；开启后每轮最多取 10 条候选，用 `filter_provider` 一次批量判断「B 是否在语义上回应 A」，只保留确认的样本，控制单轮调用成本。
- 接入实时表达学习（`ExpressionPatternLearner`）与批量风格学习（`ExpressionLearningModule`）两条持久化链路；筛选模型未配置、调用失败或返回无法解析时保留原候选（fail-open），不会静默停止学习。
- 新增 `test_dialog_pair_verifier.py` 覆盖默认关闭、批量确认、单轮上限、字符串 ID、超时/解析失败回退，以及两条链路只保存确认样本。

### 修复：内嵌页设置分组标题与说明挤在一行（PR #317/#318，issue #314）

- 根因有两层：`.settings-groups` 的单列 auto 轨道按最长 hint 的 max-content 撑到约 1009px，列表出现横向滚动条；同时 `max-height: 40vh` 让 24 个 auto 行被压缩到一行高（约 21px），标题/说明溢出到下一行互相压住。
- 现固定单列宽度 `minmax(0, 1fr)`、行高 `grid-auto-rows: max-content` + `align-content: start`，分组按钮改为列向 flex 撑高；标题与说明各占一行并按省略号截断，窄窗口下不再横向溢出。
- 兼容旧标记（`strong`/`small` 直接挂在按钮下），并补回选中分组被 `border: 0` 覆盖的右缘信号楔。

### 版本

- 版本号由 4.9.4 提升至 **4.9.5**（一个小功能 + 相关修复，patch）。

## [4.9.4] - 2026-11-12

### 修复：关闭 Group Chat Plus 委托后 LivingHello 无法接管（PR #310，@AKIhunter）

- 根因：`reply_plugin_kind()` 按“插件是否已加载”决定目标，只要 Group Chat Plus 已加载就返回 `group_chat_plus`；随后 `should_delegate_reply()` 读取已关闭的 `delegate_reply_to_group_chat_plus` 直接返回 False，导致已开启的 `delegate_reply_to_livinghello` 永远不生效。
- 现改为按委托开关选择目标：两个开关都开启时 Group Chat Plus 优先；Group Chat Plus 委托关闭时由已开启委托的 LivingHello 接管；只加载未开启委托的插件仍显示为“已检测”，但不计入已委托。
- 新增 `reply_delegation()` 一次返回目标类型与插件，`PluginLifecycle` 用同一结果做决策与日志，避免注册表在两次查询间变化；旧 delegation 实现保留无参回退。LivingHello 日志明确为“接话判定接管，回复正文由宿主默认对话链路生成”。
- 功能融合页 `delegated` 徽标只归属实际生效的目标卡片；同步配置说明、两份 i18n 与 `docs/configuration.md`。兼容基线更新至 LivingHello 2.7.2。

### 修复：周期自动学习巡检链从未启动（PR #312，issue #309）

- 根因：`LearningScheduler.start()` 全仓库无调用点，循环调用的 `plugin._perform_learning_cycle()` 也不存在，`hasattr` 守卫使该链静默空转。
- 新增 `enable_learning_sweep`（默认 `false`，重启生效）；开启后在数据库就绪后启动调度器，每 `learning_interval_hours` 小时巡检活跃群组并复用 `smart_start_learning_for_group()` 的每群间隔/最少消息数节流。
- 单群异常或活跃群查询失败只记录日志，不中断整轮；非正数 `learning_interval_hours` 不再形成紧循环。新增 5 个调度器回归用例。

### 版本

- 版本号由 4.9.3 提升至 **4.9.4**（两个 bug 修复，patch）。

## [4.9.3] - 2026-11-11

### 修复：设置搜索中的中文标题被窄体字与大写字距挤乱（PR #308，@SB-TDM）

- 根因：`.result-group` / `.settings-result-group` 使用 `text-transform: uppercase` 与 `0.06–0.08em` 字距，字体栈以 `Arial Narrow` 开头且没有中文回退；汉字按窄体字宽渲染，分组标题显得错乱。
- 用 `@font-face` + `unicode-range` 新增仅覆盖汉字与全角符号的 `sl-cjk` 本地回退，西文仍优先 Inter / system-ui，中文字体里的拉丁字形不会抢走西文回退。搜索结果分组标题改用 `--font-ui` 并移除大写与字距；独立 WebUI 与内嵌页同步，重建 dashboard 产物并更新资源哈希。

### 版本

- 版本号由 4.9.2 提升至 **4.9.3**（UI bug 修复，patch）。

## [4.9.2] - 2026-11-11

### 修复：query_affection 拒绝无效的按用户范围映射（PR #302，@Dashu-Li）

- `affection_scope=per_user` 时，数据库范围解析器返回旧群键、空值或其他非共享键，或解析器抛错，不再把群/历史作用域的行标成共享分数；只接受数据库约定的 `__user__`，其他情况显式返回 `unavailable` 且不执行 SQL。`per_group` 行为不变。
- 把此前嵌在工具测试函数体内、从未被收集的两个范围测试提升为类方法，并补齐真实临时 SQLite 回归（26 passed / 28 subtests）。

### 新增：管理员完整好感度榜单（PR #303，@Dashu-Li）

- `query_affection` 在 `mode=ranking`、`limit=0` 时省略 SQL LIMIT，返回当前作用域全部已有记录；默认仍为前 10 名，`limit=1–20` 语义不变。并列名次、零分、`record_count`、`truncated` 与既有权限校验（成员/跨群）保留。
- 能力提示、工具参数说明与 README 同步；新增 30 条合成记录的全量/限额/权限回归。

### 新增：情绪强度半衰期衰减与可选并存情绪（PR #304，@SB-TDM，issue #301）

- 新增 `mood_half_life_minutes`（默认 0）与 `mood_fade_threshold`（默认 0）：读取时按半衰期折算强度，低于阈值视为情绪已过去；不写库、无累计漂移，默认保持旧行为。
- 新增 `mood_max_concurrent`（默认 1）：设为 2 时旧情绪降为底色保留一条，`bot_mood` 新增可空列 `secondary_moods`（JSON），提示词合成复合情绪；默认 1 仍是新情绪顶掉旧情绪。
- 新增 `mood_startup_respect_existing`（默认 false）：启动时保留未过期但已淡化的情绪，不再随机覆盖；重启时读回并存情绪，非法 JSON 安全降级为空列表。
- 配置项同步 `_conf_schema.json`、`docs/configuration.md` 与 `.astrbot-plugin/i18n/{zh-CN,en-US}.json`；新增情绪衰减/启动回归测试。

### 版本

- 版本号由 4.9.1 提升至 **4.9.2**（三个社区 PR：一个 bug 修复 + 两个功能增量，patch）。

## [4.9.1] - 2026-11-11

### 修复：定时风格学习把同一批表达模式重复写入 default 人格（PR #306，issue #305）

- 根因：`PersonaManagerService` 内层实际执行风格学习的 `PersonaUpdater` 从未拿到 `group_id → unified_msg_origin` 映射表，`_resolve_umo` 退回原始 group_id；AstrBot `get_default_persona_v3` 对未知 umo 恒兜底返回内置 default 人格，导致审查记录归属绑定人格、同一批「情境＋表达」又在 default 作用域多存一份。
- 生命周期编排新增 `_distribute_group_id_mapping()`，把同一份映射表按引用补发给缓存的 `PersonaUpdater`（与 `PersonaManagerService` / `TemporaryPersonaUpdater` / WebUI 共享实例）；`IPersonaUpdater` 显式声明映射契约，`PersonaUpdater.__init__` 未注入时保持原始 group_id 回退。
- 新增回归测试覆盖映射分发覆盖面、bootstrap 接线、注入前后 `_resolve_umo` 语义，以及有/无映射时表达模式学习的人格归属。
- 合并后 default 作用域不会继续新增重复记录；历史已写入的重复数据需另行清理（本次不迁移）。

### 版本

- 版本号由 4.9.0 提升至 **4.9.1**（bug 修复，patch）。

## [4.9.0] - 2026-11-08

### 新增：LivingHello 回复决策委托（PR #298，@AKIhunter）

- 新增 LivingHello 作为第二个回复决策委托目标：`delegate_reply_to_livinghello`（默认**关闭**，升级不静默改变现有行为；Group Chat Plus 仍默认开启且同时存在时优先）与 `livinghello_plugin_name` 检测名配置。LivingHello 只做接话判定与静默否决、不生成回复，委托后回复仍由宿主默认对话链路产生。
- `FeatureDelegation` 新增 `reply_plugin_kind()`（`group_chat_plus` / `livinghello`）按检测到的目标分派读取对应开关，`status()` 输出 `reply_plugin_kind`；功能融合页新增 LivingHello 状态卡片，Group Chat Plus 卡片不再误报"面板未启用"，并对不返回 `reply_plugin_kind` 的旧 delegation 实现保留回退。
- 兼容基线补充 LivingHello `2.7.0`（只做加载检测，不读取其内部结构）。

### 修复：反代场景 WebUI 一直提示"登录失败，请检查密码"（PR #300，issue #299）

- 根因是同源校验拦截而非密码错误：nginx 反代下浏览器 `Origin` 与转发的 `Host` 头不同源（nginx 缺省把 Host 换成 upstream 地址，`$host` 在非 443 端口会丢端口），登录 POST 被 403；而拦截响应体只有 `success`/`message` 键、登录页只读 `data.error`，只能显示兜底文案且服务端无日志。现 403 响应体补 `error` 键（与 `message` 同值）并以 warning 留痕（path/client/Host/Origin/原因），Origin 不同源的提示直接指向 `proxy_set_header Host $http_host;`。
- 登录页与改密页错误文案改 `data.error || data.message` 双键兜底；`docs/webui-remote-deployment.md` nginx 示例改用 `$http_host` 并新增"密码确认无误却一直登录失败"排查条目；新增 3 个守卫测试。

### 修复：query_affection per_user 缺范围解析支持时显式不可用

- `per_user` 范围解析此前依赖数据库管理器内部方法 `_affection_scope_key`，缺该方法时会在读取内静默跳过解析、按群范围读取并把行冒充按用户统一分数返回（返回值还标注 `scope="__user__"`）。现把范围解析上移到 `query()` 单点：缺解析支持时显式返回 `unavailable`（`system_enabled=true`），不发起任何 SQL 读取；`per_group`（默认）行为不变。

### 维护者落地（PR #298 合入时）

- 重生成 `docs/configuration.md` 配置参考（143→145 项，修复 `test_config_reference_matches_schema`）；补齐 `.astrbot-plugin/i18n/{zh-CN,en-US}.json` 中 `delegate_reply_to_livinghello` / `livinghello_plugin_name` 的中英文描述。

### 版本

- 版本号由 4.8.1 提升至 **4.9.0**（新功能委托目标 + 修复，+0.1）。

## [4.8.1] - 2026-11-07

### 新增：好感度只读查询工具（PR #297，@Dashu-Li）

- 新增 `query_affection` LLM 工具与能力提示：从数据库只读查询本人分数或当前群排行，不请求模型、不修改分数；独立于通用 `enable_llm_hooks` 开关。权限收口：普通成员仅本人，排行与查他人需事件角色与全局管理员名单双重校验，跨群仅限管理员私聊明确指定机器人已加入的群号；列级 SELECT 不加载互动历史，同分并列、未记录成员不按零分排名，`not_recorded/empty/unavailable/disabled/denied` 状态分离；`limit` 1–20 钳制、`qq_id` 纯数字校验、两处 `asyncio.wait_for` 超时；沿用现有 `affection_scope` 不迁移历史记录。298 行真实 SQLAlchemy 临时 SQLite 测试。

### 修复：可选 Guardrails 旧版与新版 OpenAI SDK 共存（PR #296，@Dashu-Li）

- 旧版 `guardrails-ai` 引用已移除的 `openai.error` 时抛 `AttributeError`（此前仅捕获 `ImportError`），导致目标管理等结构化校验服务无法初始化；现两种导入失败都沿用本地 Pydantic 后备，`Guard` 可用时行为不变。合成测试覆盖缺包、属性错误与正常导入三种路径。

### 修复：query_affection 的 AstrBot 边界导入（合入后维护者落地）

- `MessageType` 改走公开门面 `astrbot.api.platform`；`AiocqhttpMessageEvent` 无公开导出，加 `try/except ImportError` 守卫（内部路径变动时仅禁用 QQ 查询入口，不阻断插件加载），两处 `isinstance` 调用点同步短路；边界测试白名单登记。

### 文档

- 修正 `docs/README.md` 元数据版本行（4.8.0 发布时遗漏，自 4.7.4 同步至 4.8.1）。

### 版本

- 版本号由 4.8.0 提升至 **4.8.1**（两个外部贡献 PR + 边界修复，patch）。

## [4.8.0] - 2026-11-07

### 重构：双端 WebUI 切换 endfield 设计语言（ark-ui 契约 maximal 深度，PR #295）

- 独立 WebUI 与内嵌插件页统一为纸白/炭墨底、信号黄动作标记、方角工程面板的 endfield 视觉系统：token 层变量名全兼容，亮/暗双主题；display/tech/mono 三级字体角色、工程网格舞台、楔形与切角几何、擦除/呼吸动效、2px 信号焦点；`prefers-reduced-motion` 全覆盖。ECharts 注册 endfield-light/dark 主题；全部 UI 基件、浮层、业务组件方角化。ark-ui 启发式审计 0 errors / 0 warnings。

### 重构：内嵌插件页补齐总览与情绪中枢，双端逐路由对齐（14 路由）

- 内嵌页补 overview / emotion 分区与导航（与独立版同序），page_api 新增 `emotion/board|trends|action` 桥接路由。
- 全部 14 个路由以独立版为文案与结构基准做并集对齐：确认弹窗、提示、空态、批量操作、分页、搜索、徽标一致；双端互补移植缺失能力（独立版补入搜索/批量勾选/人格编辑删除/批次面板/图谱详情/融合设置/成本提醒/重启生效后缀等，内嵌页补入数据管理、Bug 反馈、社交关系图谱、布局切换、粘贴导出 JSON、逐行差异、原地编辑、未保存修改徽标与重新加载/重置等）；恢复全局「重新学习」到两端批次面板。
- 审查卡片完整移植逐行差异、示例对话变化、结构化信息与原始数据视图；世界书历史修复（两端此前读取不存在字段恒空白）；监修「刷新人格式」笔误、calls 未翻译、独立版模型调用恒 `--` 与健康详情 `[object Object]`、监控/情绪页 3 个不存在的 Material 图标名、内嵌侧栏长 URL 溢出、图谱详情 143px 横向溢出、非快照页状态徽标停留在「加载中」。

### 修复：内嵌页安全与数据缺陷

- 隐私：导入面板写死的开发机路径改为通用文案。
- 安全：依赖安装补「安装 Python 依赖」确认框（此前直接发送 `manual_confirmed=true` 绕过后端手动确认规则）。
- 数据：设置未保存修改残留（保存失败/刷新后旧编辑覆盖服务端值）——现仅保存成功后清空，强制重载即丢弃，保存失败保留编辑。

### 重构：只经 astrbot.api 公开门面依赖 AstrBot 本体

- 公开门面已导出的符号改走 `astrbot.api`（Provider / LLMResponse / ProviderType / Personality / MessageType / Plain，v4.11.4 起即有，重导出同一类，行为零差异）。
- 公开门面未导出的内部符号（get_astrbot_data_path、EmbeddingProvider、RerankProvider、RerankResult、TextPart）全部置于 `try/except ImportError` 守卫内：AstrBot 内部路径变动时仅降级对应能力（数据根由公开 `StarTools.get_data_dir()` 契约推导），不再阻断插件加载。新增 AST 边界测试禁止未守卫的 core 导入。零私有属性访问、零注册表直连、零猴子补丁。

### 性能

- 插件导入耗时与上一版持平（实测 237ms→247ms，噪声内）；学习/审查/注入等热路径零改动。
- `get_dashboard` 移除从未被消费的 content/settings/graphs 死重分区（内嵌对应路由均走专用桥接），60 秒自动刷新每次少付三份查询。
- 体积：独立版入口 +7.5KB gzip、CSS +1.9KB gzip（新功能与对齐增量）；内嵌页因内联五个整页新能力 +36KB gzip。

### 文档

- 配置参考由 `_conf_schema.json` 自动生成（`.github/scripts/gen_config_reference.py`，143 项 × 24 组，CI 防漂移测试）。
- README 界面章节重写：两套界面说明、14 路由表、4 张功能区编号标注截图与 11 张页面截图（endfield 新设计实拍）；docs 版本/基线（LivingMemory 2.9.1）/路由结构同步。

### 升级说明

- 无数据库迁移；配置变量无更名，旧配置完全兼容。
- 视觉上与 4.7.4 差异显著（endfield 设计语言），功能与数据完全一致；自定义 CSS 的样式钩子（`slx-*`）保持不变。
- 内嵌插件页新增情绪中枢与总览入口，AstrBot ≥ 4.29 完整支持。

### 版本

- 版本号由 4.7.4 提升至 **4.8.0**（整体视觉重构 + 双端功能对齐 + 接口边界治理，按 minor 升级）。

## [4.7.4] - 2026-11-07

### 修复：黑话联网释义支持插件级手动配置搜索厂商与 API Key（issue #293，PR #294）

- AstrBot v4.29 的联网搜索以 LLM 函数工具链形式注入（MCP 亦同），插件无法直接调用；全局 `provider_settings` 未配置搜索厂商密钥时，黑话联网释义此前会静默失效且用户无处手动输入 API。新增 `Self_Learning_Basic` 配置项 `jargon_websearch_provider`（手动指定 tavily/bocha/exa/baidu，留空保持跟随 AstrBot 配置）与 `jargon_websearch_api_key`（手动输入 API Key，优先于全局密钥），经 `_conf_schema.json` 渲染为插件配置页表单。
- 留空时行为与 4.7.3 完全一致；不接 MCP（agent 函数工具链无插件同步调用入口），不扩展厂商列表。

### 伴随插件兼容性核查

- LivingMemory 2.8.2 → 2.9.1：`initializer.memory_engine`、`graph_store`、`get_statistics().sessions`（UMO 键）、`get_graph_snapshot` 签名与插件注册名全部未变，无需适配改动；2.9.x 新增的 `adapter_access`/`shared_adapter_ids` 为 LM 内部或可选特性，不影响本插件只读统计路径。
- Group Chat Plus：无新提交，契约维持 V1.2.3.hotfix.2。

### 升级说明

- 无数据库迁移；两个新配置项默认留空，升级后行为不变。需要手动配置的用户在 AstrBot 插件配置页"黑话联网释义搜索厂商 / 搜索 API Key"填写即可。

### 版本

- 版本号由 4.7.3 提升至 **4.7.4**。

## [4.7.3] - 2026-11-06

### 修复：表达学习改用群友上下文并防止未审样本注入

- MaiBot 表达模式和基础对话风格统一提取群友 A → 群友 B 的相邻上下文；不合并 Bot 回复，校验有限时间间隔与显式引用，黑名单、命令及 Bot 定向发言保留为对话边界。
- 仅指定目标用户时，其他群友仅作为风格上下文，响应方按用户作用域学习；普通人格、记忆、黑话学习不消费专用上下文记录。基础学习不再依赖风格摘要中可选的 `expression_patterns` 字段。
- 风格样本经压平和限长后序列化为结构化 JSON；表达模式仅在对应风格审查批准后，按群组/人格/用户作用域进入 MaiBot、社交上下文或批准后的 `begin_dialogs`。
- 机器生成的正负黑话分类进入待审队列并可根据新上下文刷新；保留人工决策，关闭自动或 V2 学习开关后不消费触发状态。
- 人格候选不会在批准前写回框架。新增消息迁移标记、边界上下文采集、实际表达样本统计和完整来源隔离回归。

### 修复：面板统计与依赖安装布局

- 表达指标从已保存的表达样本独立计数，不再把审查数量当作表达模式数量。
- 内嵌与独立 Dashboard 修复依赖按钮尺寸、图标对齐和移动端溢出；更新生产静态构建。

### 升级说明

- 新增的 `is_bot_target` / `is_style_context` 字段由现有数据库增量迁移添加，旧行默认关闭。旧表达数据保留，历史缺少来源标记，无法可靠区分 Bot 样本；如需清理历史污染，可在面板手动清理后重新学习。
- 未连接实际生产 AstrBot 或 MySQL 实例；数据库迁移与行为在 SQLite 中验证。

### 版本

- 版本号由 4.7.2 提升至 **4.7.3**。

## [4.7.2] - 2026-11-04

### 修复：Provider 删除或同 ID 替换后仍调用旧实例（PR #285）

- `FrameworkLLMAdapter` 持有的是初始化时解析到的 Provider 对象；在 AstrBot 运行期删除模型提供商或用同一 ID 更新配置后，旧实例可能已被关闭，适配器却继续用它发起后台调用。筛选、提炼、强化三个角色现在每次调用前经 `_current_registered_provider()` 重新解析注册表中的当前实例并复核类型（非 CHAT_COMPLETION 视为不可用），同 ID 重新注册后可自动恢复。
- Provider 被删除或替换期间完成的旧请求结果直接丢弃，不再返回给上层、不再写入筛选缓存；不同实体的筛选缓存与 in-flight 去重键按实例隔离（`id(provider)` 前缀），避免旧实例结果串到新实例。
- 显式配置的 Provider ID 失效时不再自动改用第一个可用 Provider（避免悄悄切换供应商），只跳过本次调用并按 ID 去重告警（同一失效 ID 只警告一次，恢复后重新计数）；保留全部 ID 留空时的自动配置、未指定角色的既有备选回退，以及现有延迟初始化冷却。
- 新增 `tests/unit/test_framework_llm_adapter.py` 回归 54 例（同 ID 替换、删除中调用、在途结果丢弃、404 重绑不切换供应商、告警去重、懒初始化恢复等）。

### 修复：动态阶段规划收到空响应仍进入 JSON 解析产生二次报错（PR #286）

- `ConversationGoalManager._plan_dynamic_stages()` 在提炼模型返回空内容（`None`/空字符串/纯空白）或消毒后内容为空时，此前仍会继续走消毒与 JSON 解析路径，产生二次报错日志。现在两处均提前回退基础阶段模板。
- 有效响应的解析路径保持不变；新增 6 例参数化回归（空响应 3 例 + 消毒后为空 3 例）及 1 例有效响应对照，断言空内容不触达 `validate_and_clean_json` 与 `_parse_array_fallback`。

### 版本

- 版本号由 4.7.1 提升至 **4.7.2**。

## [4.7.1] - 2026-11-03

### 修复：AstrBot 面板页整段报「数据库管理器未初始化」（issue #283）

- 面板页依赖的 `ServiceContainer` 过去只在独立 WebUI 服务器（7833）的启动路径里绑定；关闭 `enable_web_interface`、WebUI 依赖缺失（fastapi/uvicorn）或端口占用导致服务器未创建/未启动时，容器始终为空，`persona_backups`、`settings`、`style_reviews`、`jargon_pending`、`groups`、人格列表等每个 section 都抛「数据库管理器未初始化 / Plugin config not initialized / PersonaManager未初始化」，重载、重装插件都无法恢复。
- 容器绑定与服务器启停解耦：`ServiceContainer.bind_plugin()` 在 `WebUIManager.create_server()` 开头用 bootstrap 阶段已创建好的插件服务同步绑定容器；`setup_and_start()` 无条件先绑定，再按开关与实例决定是否启动服务器；`bind_services()` 统一「先启动数据库、再完整注册」的路径，并只在拿到 AstrBot 人格管理器后置幂等标记，保证 on_load 还能重试。
- 面板页自愈：`PluginPageApi._container()` 发现容器未绑定时按 5 秒节流从当前插件实例补绑一次，覆盖面板先于 `initialize()` 打开、插件重载后容器错位等场景。
- 新增 `tests/unit/test_page_api_container_binding.py` 与 `tests/unit/test_webui_dependencies.py` 补测（WebUI 关闭、依赖缺失、服务器未创建三种形态均能绑定容器，以及补绑节流），共 9 例。

### 修复：学习黑名单只在入站采集生效，历史数据仍被学习（issue #284）

- `target_blacklist` 过去只被 `QQFilter.should_collect_message()` 在入站时用一次，批量/风格/表达/黑话等学习入口直接读 `raw_messages`、`filtered_messages` 且不判断黑名单，导致拉黑账号的历史消息（以及拉黑前已采集的记录）继续被消费：`filtered_messages` 里数千条记录的 `filter_reason` 全为 `style_learning_no_filter`。
- 新增统一语义 `config.split_learning_blacklist()`（条目=发送者 ID，`group_<群号>`=整群排除），`QQFilter` 与取数层共用同一实现；`BaseRepository._apply_exclusions()` 在 SQL 层用 `IS NULL OR NOT IN` 排除（归属不明的旧行不被误伤），`MessageFacade` 的 `get_unprocessed_messages`、`get_recent_raw_messages`、`get_messages_by_group_and_timerange`、`get_messages_for_replay`、`get_recent_filtered_messages`、`get_filtered_messages_for_learning` 全部按当前黑名单过滤，配置改动立即对旧数据生效、无需清洗。
- 学习入口兜底：`ProgressiveLearningService._filter_messages_with_context()` 再过滤一次并记录跳过条数；`LightweightMLAnalyzer` 两处直查 `RawMessage` 的读取同样排除。
- 采集层：bot 自身账号（`event.get_self_id()`）默认不写入 `raw_messages`，无需手动拉黑；黑名单群组的 Bot 出站消息不再写入 `BotMessage`，避免污染 few-shot 对话对。顺带修正 `normalize_identifier_list()` 把 `None` 变成字符串 `"None"` 的问题。
- 新增 `tests/unit/test_learning_blacklist_filter.py` 9 例（真实 SQLite 取数、黑名单变更后旧数据立即不再参与学习、NULL 归属行保留、批量学习漏斗、self_id 默认排除）。

### 修复：人格更新器被注入 prompts 而非数据库管理器

- `ComponentFactory.create_persona_updater()` 把 `service_factory.get_prompts()`（`statics.prompts` 模块）按位置传给了 `PersonaUpdater` 的第 5 个参数 `db_manager`，导致插件实例上的 `persona_updater.db_manager` 是 prompts 模块：人格更新审查记录的读写与 `ExpressionPatternLearner` 的数据库访问全部踩空。
- 改为与 `ServiceFactory.create_persona_updater()` 一致传 `create_database_manager()`，并改用关键字参数固定语义；新增 `tests/unit/test_persona_updater_factory.py` 2 例守卫（去掉修复后两例均失败）。

### 版本

- 版本号由 4.4.5 提升至 **4.7.1**。

## [4.4.5] - 2026-10-29

### 修复：MaiBot 增强质量指标恒为 0

- 质量评估不再从人格字典读取不存在的 `expression_patterns`/`memory_updates`/`knowledge_updates` 字段，改为在批次前后采集真实学习产物快照：`expression_patterns` 表、本地记忆图/`memories` 表或 LivingMemory 统计、知识图谱表。
- 学习落库后由 `refresh_learning_impact` 二次采集并重算增长指标，两处批量学习调用点均已接入；全 0 增长时保留首次评估/消息信号分数，避免把 `quality_score` 异常写成 0。
- `prompt_improvement` 改为真实文本差异评分（长度不变但内容变化也能得分），移除硬编码 0.3/0.4 兜底；无数据源的指标为 `n/a`，不再当作 0 拉低均值。
- 记忆委托 LivingMemory 时读取 `MemoryEngine.get_statistics().sessions` 按群作用域求和；`livingmemory:user:*` 无法归属到群时返回 N/A，不再用全库总量污染单群指标。

### 功能：适配 LivingMemory 2.8.2 与 Group Chat Plus 1.2.3

- `remember`/Hub 显式记忆在记忆委托时改走 LivingMemory `MemoryEngine.add_memory`：按 `memory_scope_mode` 解析 `session`/`user`/`global`/`legacy` 与 `isolated_sessions`，遵守 `access_control` 白名单与 `identity_aliases`，写入 `memory_origin`/`memorize_reason`；人格 ID 单独解析（不再混用表达作用域的 bot 账号 ID），缺少 UMO、人格无法解析、engine 未就绪或写入失败时回退本地 `memories` 表。
- 图谱读取在 `limit >= 300` 时优先 LivingMemory `get_full_graph_snapshot`，放宽节点/关系/记忆预算；`global` 作用域优先读 `livingmemory:global`，按群查询不再回退无过滤快照，避免跨群图谱泄漏。
- 功能融合页 LivingMemory 卡片新增 `memory_count`（`get_statistics().total_memories`）与插件 `version`；补全 Group Chat Plus 最新面板 API（heartbeat/logout/data sessions/session detail/chat-history 等）。
- 学习样本剥离图片/表情/引用图片占位（含 ChatPlus 的 `[引用 >>> 昵称(ID:x): [图片]]`），纯媒体消息不进入表达学习；补充 `GroupChatPlus` 日志过滤。
- 新增回归测试 4 个文件（媒体过滤、remember 委托、图谱适配、质量指标，合计 46 例）；本地 `tests/unit`：895 passed, 1 skipped；`ruff check .` 通过。

### 版本

- 版本号由 4.4.4 提升至 **4.4.5**。

## [4.4.4] - 2026-10-29

### 修复：WebUI 人格审核看不到修改内容、人格备份无法查看（issue #280）

- `ReviewCard` 此前只读取顶层的 `before_system_prompt`/`after_system_prompt`，而后端把逐行变更快照放在 `change_preview`（待审）或 `change_snapshot`（已审）中，导致「查看变更详情」整块不渲染、审查人无法看到修改内容。现统一解析嵌套快照，展示人格提示词逐行 diff、示例对话（begin_dialogs）diff、应用方式/影响字段/来源群组与建议内容原文，并新增「查看原始审查数据」折叠区。
- 人格备份「查看」此前只弹出「已读取备份」toast，随后丢弃接口返回的详情。现改为打开备份详情对话框，展示备份名称、群组、时间、原因、人格提示词、示例对话与原始 JSON。
- 新增 `web_src/src/lib/review.ts` 统一解析审查快照，并补充 `review.test.ts` 与 `PersonaLearningPage.test.tsx` 回归测试。

### 功能：补齐后端已实现但 WebUI 缺失的入口

- 人格学习页：新增人格列表（`/api/persona_management/list`）、人格详情（`/get/<id>`）与导出（`/export/<id>`）；新增最近已审查记录展示与撤回（`/api/persona_updates/reviewed` 此前已由 Dashboard 加载但无页面消费，`/revert` 无入口）。
- 设置页：新增数据管理面板，展示 `/api/data/statistics` 各模块行数并支持按模块/全部清空（`/api/data/clear/*`，均带二次确认）；新增 Bug 反馈面板（`/api/bug_report/config|history` 与提交）。
- 功能融合页：新增 MaiBot 学习数据预览/导入/导出（`/api/integrations/maibot-learning/*`）。
- 图谱页：新增「社交关系」视图，支持群组选择、关系图、重新分析、分享与清空（`/api/social_relations/*`）。

### 测试

- 新增前端测试：`review.test.ts`、`PersonaLearningPage.test.tsx`、`SettingsExtraPanels.test.tsx`、`MaiBotImportPanel.test.tsx`、`GraphsSocial.test.tsx`、`socialGraph.test.ts`；前端全套 82 个测试通过。
- 按 Sourcery review 修复：MaiBot 导入部分失败提示、图谱群组自动加载/操作互斥/旧响应覆盖、分享链接剪贴板失败回退、`content` 旧记录 diff 回退、对话框焦点陷阱、去除永远为空的 Bug 历史区块。
- 修复 `test_page_api_shadow_worldbook.py` 在 pytest-randomly 随机顺序下删除 `_FakeWorldbookImporter.preview` 污染后续用例的问题（CI 随机失败根因）。
- 版本号由 4.4.3 提升至 **4.4.4**。

## [4.4.3] - 2026-10-27

### 功能：好感度存储维度可选——按 QQ 号统一（affection_scope，issue #278 / PR #279）

- 新增配置 `affection_scope`（好感度设置组，默认 `per_group` 保持既有行为）：`per_user` 模式下，同一用户在私聊与所有群聊共用一份好感度记录（存储键统一映射为 `__user__`），切换后历史数据不会自动合并（配置说明与 WebUI 下拉提示均已注明）。
- 映射收口在 `SQLAlchemyDatabaseManager._affection_scope_key`：用户好感度的读取、更新、列表与总量查询统一接入；全库排查确认命令、响应器、社交注入、WebUI 指标等调用方均经过该路由层。
- **并发保护**（Sourcery review 修复）：`AffectionManager.update_affection` 的「读取当前值 → 计算变化 → 检查总量 → 写入」全序列持有一把 `asyncio.Lock` 串行化，避免 per_user 模式下跨会话并发更新基于同一旧值互相覆盖（加分丢失/共享总量突破 `max_total_affection` 上限）；`_redistribute_affection` 同锁覆盖。
- **学习门接入**（Sourcery review 修复）：`EmotionLearningGate._read_affection_level` 直查 ORM 前先走同一存储键映射（`getattr` 兼容未实现该方法的 `IDataStorage` 实现），否则 per_user 模式下好感度因子恒为中性。
- **配置校验**（Sourcery review 修复）：`_normalize_affection_scope` 只接受 `per_group`/`per_user`（大小写与空白归一），非法值告警并回退 `per_group`，不影响插件启动。
- 已知限制：per_user 模式下情绪看板的全表遥测会显示一个名为 `__user__` 的分组（只读展示，不影响功能）。

### 测试

- 新增回归测试 `tests/unit/test_affection_scope.py`（9 例）：配置校验（合法透传/大小写归一/非法回退）、作用域键映射（per_group 透传、per_user 固定键、旧配置缺字段兼容）、学习门直查 ORM 按同一映射解析存储键（含无 resolver 的兼容实现）。
- 本地全套测试：954 passed, 1 skipped（AstrBot 4.29.1 venv）。

### 版本

- 版本号由 4.4.2 提升至 **4.4.3**。

## [4.4.2] - 2026-10-25

### 修复：/affection_status「前5名」未按好感度排序，实为数据库任意前几行

- `services/state/affection_manager.py` 的 `get_affection_status` 此前直接对 `get_all_user_affections` 的结果切片 `[:5]`；而底层 `find_many` 未传 `order_by`，SQL 无 ORDER BY，返回顺序由数据库决定（通常为插入顺序）。因此命令展示的「好感度前3名」实际是该群最早入库的几个用户，并非好感度最高者。现已在切片前按 `affection_level` 降序排序（与同文件 `_redistribute_affection` 的既有做法一致）。聚合字段（total_affection/user_count/情绪状态）不受影响，WebUI 好感度指标自算聚合亦不受影响。
- 新增回归测试 `tests/unit/test_affection_status_ranking.py`：数据库按无序（模拟）返回 7 名用户，断言 top_users 为好感度最高的 5 人且降序；不足 5 人时全量返回。

### 版本

- 版本号由 4.4.1 提升至 **4.4.2**。

## [4.4.1] - 2026-10-25

### 修复：4.4.0 在真实 AstrBot 环境加载崩溃——models 相对导入层级错误

- `services/learning/forgetting_manager.py` 与 `services/state/emotion_learning_gate.py` 误用 `from ..models.orm`（两个点解析到不存在的 `services.models`）；fallback 的绝对导入 `from models.orm` 在真实部署（插件以 `data.plugins.*` 包路径加载、插件根不在 sys.path）同样失败，导致 4.4.0 一加载即抛 `ModuleNotFoundError: No module named 'models'`，消息收集器创建失败、插件加载失败。两处已改为正确的 `from ...models.orm`（三个点，与 `services/<子包>/` 下全部既有文件一致）。
- 本地测试此前未拦截的原因：测试环境的 fallback 绝对导入恰好可解析，掩盖了 try 分支的层级错误。新增 `tests/unit/test_relative_model_imports.py` 双保险：① 屏蔽绝对导入 `models` 后按包路径强制重载两个模块（精确复现真实部署的失败条件）；② 结构化扫描 `services/`、`webui/`、`core/` 全部 `.py` 的 `from <N 点>models` 导入，断言点数 = 目录深度 + 1（全仓库既有文件均符合该规则），杜绝同类错误再犯。
- 已在本地 AstrBot 4.29.1 环境按 `data.plugins.astrbot_plugin_self_learning.*` 包路径完成部署级导入验证：主模块、`services.core_learning` 崩溃链、`webui.blueprints` 全部导入成功，ORM 解析到插件包内 `models.orm.*`。

### 版本

- 版本号由 4.4.0 提升至 **4.4.1**（热修复）。

## [4.4.0] - 2026-10-25

### 功能：情绪中枢板块 + 情绪学习闸门 + 三阶段遗忘（参考 EmotionAI Pro 思路）

- **情绪学习闸门**（`services/state/emotion_learning_gate.py`）：每条进入学习流水线的消息按好感度(35%)/消息情感(25%)/Bot 心情(20%)/用户情绪稳定性(20%)计算 0~1 加权分，低于 `emotion_gate_threshold`（默认 0.3）时跳过本次表达/黑话/V2/风格学习（原始消息采集不受影响）。情感因子复用 AffectionManager 规则引擎（零 LLM 成本），闸门异常一律放行（fail-open）；接入点在 `MessagePipeline.process_learning` 第 2.7 步，拦截范围覆盖黑话挖掘、V2 实时处理、实时学习与风格学习编排。
- **三阶段遗忘**（`services/learning/forgetting_manager.py`）：按周期（默认 7 天，`forgetting_cycle_days`）推进表达与已确认黑话的遗忘阶段——周期内有使用（表达 `last_active_time` / 黑话 `updated_at` 落在窗口内）或正向反馈（表达生成结果 `user_feedback=positive`）重置为 0；否则 +1；连续三个周期无信号（阶段 3）删除（连带 `ExpressionGenerationResult`/`JargonUsageFrequency` 子记录）。负反馈或手动“标记反感”在 `forgetting_negative_fast_track` 下直接进入阶段 2，再有一个空周期即删。保护规则：新建条目 14 天宽限（`forgetting_grace_days`）、高权重表达（weight≥3）永不遗忘、全局黑话可配置保护、未过审黑话仍归审查流程。周期任务随插件启停（`plugin_lifecycle`），启动后先等一个完整周期再首次执行，避免重启即清理。
- **情绪中枢板块**（独立 WebUI 新页面 `#/emotion`，alpha 试验区）：Bot 心情状态（各群活跃心情 + 手动设置心情）、好感度概览（分组统计 + TOP/BOTTOM 榜）、走向分析（近 14 天好感度净变化/心情切换次数/闸门放行率与平均加权分 ECharts、用户主导情绪分布）、学习联动面板（闸门累计放行/拦截、近期因子均值、最近 20 条判定明细）、三阶段遗忘治理（阶段分布、候选列表、重置/标记反感/删除/立即执行周期）。新蓝图 `/api/emotion/board|trends|action`（`webui/blueprints/emotion.py` + `emotion_board_service.py`）。
- 数据层：`ExpressionPattern`/`Jargon` 新增 `forget_stage`、`forget_updated_at` 列（复用既有自动迁移补列）；新表 `learning_gate_daily_stats` 按天/群聚合闸门判定（含因子分值总和，用于走向分析）。配置组 `Emotion_Learning_Settings` 新增 7 项开关/阈值。
- 新增回归测试：`test_emotion_learning_gate.py`（正/负/中性组合的因子值与判定、缺数据回退中性、fail-open、阈值钳制、复用规则引擎）、`test_forgetting_manager.py`（推进/重置/删除/负反馈直达二期/正向重置/宽限/高权重与全局保护/治理操作/禁用不启动）、`EmotionBoardPage.test.tsx`（面板渲染、治理动作调用、候选汇总）与 App 冒烟测试 emotion 路由。
- 前端产物已同步重建（`web_res/static/dashboard`）。

### 功能：内嵌插件页补齐独立 WebUI 能力 + 远程容器部署连接文档

- 内嵌插件页（`pages/dashboard`）新增「影子模式」模块：来源切换（现有群聊/导入记录）、来源群组选择、可学习候选用户列表（样本不足置灰）、「学习并启用」、影子档案启用/停用；新增 `page/shadow-mode`、`page/shadow-mode/candidates`、`page/shadow-mode/action` 三个官方插件页端点，复用 `ShadowModeService`。
- 功能融合页新增「世界书导入」面板：JSON 粘贴、目标群组、记忆/黑话/图谱与禁用条目开关、预览统计（条目/关键词/Tokens/去向）、确认导入与最近导入记录；对应 `integrations/action` 新增 `worldbook_preview` / `worldbook_import` / `worldbook_history` 动作，与独立 WebUI 一致拒绝请求传入的服务器端路径（`json_path` 恒为 `None`）。
- QQ 聊天记录导入支持影子对象：预览返回的群友列表可点选，「导入并启用影子」在导入成功后链式创建并启用 imported 影子档案；样本不足（<3 条）的用户不可选。
- 黑话模块对齐独立 WebUI 的审查状态语义（issue #274 同款）：徽标三态（已确认/待审/已驳回，`is_complete` 且 `is_jargon` 未定为 false 时显示中性「已完成」），筛选新增「待审」档（透传 `pending=true`）；导入范围改为群组下拉（含全局共享，读 `/jargon/groups`），部分行失败时在导入面板内展示逐行失败明细，输入内容保留供修正重试。
- 监控页新增「模型调用」面板：按 Provider 汇总调用量、平均响应时间与失败数（`page/monitoring` 响应新增 `llm` 段，读取 `llm_adapter.get_call_statistics()` / `get_provider_info()`）。
- 图谱页支持按群组 ID 过滤；首页新增「消息与学习趋势」面板（近 14 天每日采集柱状图 + 学习批次摘要，读 `metrics.trends`）；首页快捷入口新增影子模式。
- 新增文档 `docs/webui-remote-deployment.md`：远程服务器 Docker 容器部署后的 WebUI 连接教程（AstrBot 面板 6185 与独立 WebUI 7833 双入口、docker run/compose 端口映射、云安全组与 ufw/firewalld/iptables 放行、Docker 绕过 ufw 的坑、SSH 隧道/Nginx 反代/Caddy、WebUI 密码与免密回环限制、三段式连通排查与常见问题 FAQ）；`docs/README.md`、`docs/usage.md`、`README.md` 增加对应入口与说明。
- 内嵌页 i18n 资源补齐 73 个新键（zh-CN / en-US 同步），保持 `test_embedded_plugin_page_i18n_resources_are_complete` 全绿。
- 内嵌页迁移本身未改动独立 WebUI 运行逻辑；本版本新增的「情绪中枢」则按既定分工首先落在独立 WebUI（alpha 试验区），验证后再同步内嵌页。
- 新增回归测试：`tests/unit/test_page_api_shadow_worldbook.py`（影子模式状态/候选/学习/启停参数透传与 ValueError 软失败、世界书预览/导入/历史的参数与 `json_path` 安全断言、limit 边界、未知动作拒绝）。

### 版本

- 版本号由 4.3.3 提升至 **4.4.0**（功能性大版本：情绪中枢 + 学习联动与遗忘机制、内嵌页功能对齐）。

## [4.3.3] - 2026-10-23

### 修复：黑话驳回后仍显示待审、待办数量偏高（issue #274）

- 黑话页状态徽标改为三态：`is_confirmed` 为真显示「已确认」，否则 `is_jargon` 明确为 `false` 且 `is_complete` 为真显示「已驳回」（danger），两者皆否才是「待审」。此前徽标只看 `is_confirmed`，驳回（`is_jargon=false` + `is_complete=true`）的词条会永远停留在「待审」。推断/导入只标记完成、`is_jargon` 仍为空的词条显示中性「已完成」，不会被误标为已驳回。
- 首页待办与「AI 巡检」的待审数量不再用 `total_candidates - confirmed_jargon` 倒推（该方法把已驳回候选算作待审），改为统一读取 `/api/jargon/list?pending=true` 分页信封的 `total`，与审查队列同源；新增共享助手 `jargonPendingTotal`（`web_src/src/pages/shared.ts`），旧版纯数组快照回退为列表长度。
- Dashboard 快照不再对 `/api/jargon/list` 的响应做 `data` 解包：该请求 `page_size=5`，解包后只剩数组，分页 `total` 丢失，待审超过 5 条时前端会少算；现在保留完整信封（`rawValue`），由使用方按需读取列表或总数。
- 黑话页的确认/驳回/删除/切换全局/编辑保存/批量导入完成后追加 `dashboard.refresh(true)`，审查动作即时反映到首页与 AI 巡检的全局快照，无需等待定时刷新（对齐审查队列页的既有行为）。
- Dashboard 刷新改为「最新一次提交」语义（递增令牌）：取消“加载中就直接返回”的提前退出，审查后的刷新不会被首轮刷新吞掉；定时静默刷新与审查后刷新并发时，先发后至的旧响应会被丢弃，不再覆盖新快照。待审队列请求自身失败（快照为空对象）时，待办数回退到 `jargon_stats` 估算，不再误报「队列已清空」。
- 新增回归测试：`web_src/src/pages/shared.test.ts`（信封 `total`、空队列、旧数组回退、缺失 `total`、无快照、请求失败回退 stats），`JargonRejectedReview.test.tsx`（驳回不计入首页待办、`total` 大于 `page_size` 时正确、驳回后徽标变「已驳回」且刷新全局快照、AI 巡检同源、推断完成不被误标为已驳回、首轮刷新未结束时仍会重新拉取待审队列）。

### 版本

- 版本号由 4.3.2 提升至 **4.3.3**。

## [4.3.2] - 2026-10-23

### 修复：PostgreSQL 写入原始消息失败——平台昵称含 NUL 字节（issue #273）

- aiocqhttp 网关可能把 protobuf 片段塞进 `sender.card`，`event.get_sender_name()` 随之返回带 `0x00` 的二进制串；PostgreSQL 的 text/varchar 拒绝 NUL 字节，asyncpg 绑参阶段即抛 `CharacterNotInRepertoireError`，该成员的每条消息都写入 `raw_messages` 失败、后续学习流水线拿不到数据。SQLite/MySQL 允许 NUL，因此默认配置下不易暴露。
- `utils/text_utils.py` 新增统一清理函数 `clean_db_text`：删除 PostgreSQL 硬性拒绝的 NUL 字节，并经 UTF-16 `surrogatepass` 往返把双重转义产生的合法代理对合并回真实字符（如 emoji）、仅丢弃驱动无法编码的未配对孤立代理，其余文本原样保留；`truncate_for_db` 改为先清理再计长。
- 三个 `raw_messages` 写入路径统一清理：`MessageFacade.save_raw_message`（消息收集器、数据库管理器、WebUI Hub 的唯一入口）对所有文本字段（`sender_id`/`sender_name`/`sender_qq`/`message`/`group_id`/`platform`/`message_id`/`reply_to`）在构造 ORM 对象前逐字段清理；`RawMessageRepository.save` 同步清理；QQ 聊天记录导入器 `_flush_batch` 的昵称、群组等非消息字段同样清理（此前仅 `message` 走截断清理，坏昵称会导致整批导入回滚）。非字符串值原样透传，行为不变。
- `MessagePipeline.process_learning` 在事件进入学习流水线时把 `event.get_sender_name()` 清理一次，消息收集与 V2 实时处理等下游消费者拿到的都是干净文本；昵称访问器自身抛异常时回退为 `sender_id` 并继续，不中断学习流水线。
- issue 模板 Database Type 下拉补充 PostgreSQL 选项。
- 新增回归测试：`tests/unit/test_text_utils.py`（NUL、合法/未配对代理、None/非字符串、截断与清理计长），`test_database_engine.py` 的 `save_raw_message` 与 `RawMessageRepository.save` 坏昵称入库回读（用 issue 里的真实坏昵称，断言不含 `\x00`；SQLite 原样保存 NUL，修复前必失败），`test_qq_chat_history_importer.py` 含 NUL 昵称记录的整批导入，`test_message_pipeline_sanitizes_sender_name_before_collection`（断言进入消息收集器与 V2 处理的 `sender_name` 已清理）。
- 已知同类风险（本期不处理）：`event.get_sender_name()` 还会进入用户画像（`user_profiles.qq_name`）等表，后续可考虑在 ORM 写入层统一兜底（如 `before_flush` 清理字符串属性）。

### 版本

- 版本号由 4.3.1 提升至 **4.3.2**。

## [4.3.1] - 2026-10-20

### 安全：网络层访问守卫与默认配置收紧（重要行为变更）

- **WebUI 默认监听地址由 `0.0.0.0` 收紧为 `127.0.0.1`**（`web_interface_host`，schema 默认值同步）。历史配置里已存量的 `0.0.0.0` 不受影响，但配合下一条守卫规则，免密 + 局域网的组合会被显式拒绝。
- **新增 `webui/middleware/local_guard.py` 网络层访问守卫（最外层中间件）**：免密模式（`enable_webui_password=false`，默认）下仅允许 loopback 客户端访问，且 `Host` 头必须指向本机（防 DNS 重绑定）；携带 `Origin` 头的请求必须与面板同源（浏览器跨站请求必带 Origin、服务器间调用不带），修复免密模式下 `CORS allow_origins=["*"]` 允许任意网页经受害者浏览器读取本机 API 响应的问题。局域网访问请开启 `enable_webui_password` 并设置登录密码。
- **Hub API（`/api/hub/v1/*`，11 个端点）在 `enable_api_auth=false` 时降级为仅本机可调用**：Hub 可写记忆、审批人格更新与注入消息，此前对局域网完全无门槛；伴随插件与本插件同机部署不受影响，跨机调用需配置 `api_key` 并启用 `enable_api_auth`。
- 守卫按 Sourcery 审查意见加固：本机判定改用 `ipaddress` 解析 IP 字面量（`127.evil.com` 之类前缀伪装域名不再放行）；Origin 同源比较补协议默认端口对齐；Hub loopback 检查叠加 Host 头校验（同机反代转发远程请求可被识别拒绝）。
- 兜底异常处理器不再把 `str(exc)` 回显给客户端（可能含内部路径/SQL 片段），详情只进日志。
- MySQL `CREATE DATABASE` 标识符改经反引号双写转义（对齐 PostgreSQL 侧既有实现），防配置可写的 `mysql_database` 注入。
- `_kill_port_holder` 由 shell 拼接命令（`netstat | findstr`、`taskkill /F /PID`）改为 `create_subprocess_exec` + 参数列表 + PID 数字校验（防御纵深）。
- 配置响应脱敏改为递归按键名匹配（此前仅顶层，配置分组化后会静默失效）。
- `LoginAttemptTracker` 增加不活跃 IP 记录清理，防长期运行内存缓慢增长。
- MaiBot 导入的 preview/export 响应不再回显服务器绝对路径（只保留文件名），与 worldbook 导入"WebUI 请求不收服务端路径"的策略对齐。
- `.gitignore` 补运行时敏感项：`/data/`（`.secret_key`、`password.json`、SQLite 库所在目录）、`*.db`/`*.sqlite*`、`coverage.xml`、任意层级的 `password.json`。

### 移除：伴随插件内嵌面板，只保留运行状态标识（issue #271）

- iframe 内嵌链路整体移除：删除 `/api/integrations/embed/<plugin_id>` 嵌入壳端点与 `_render_embed_shell`、`IntegrationService.get_embed_target`、X-Frame-Options/frame-ancestors 探测逻辑，以及 WebUI 的「回复策略」页（该页以 iframe 加载 GCP 面板）。GCP v1.2.x 固定返回 `X-Frame-Options: DENY`、AstrBot 官方插件页固定 `SAMEORIGIN`，内嵌必被浏览器拦截，屡次产生"空白面板"体验。
- 「功能融合」页的「插件面板」改为「伴随插件状态」：每张卡片只展示运行状态标识（`status.healthy`/`state`/`message`）+ 新窗口打开入口。Group Chat Plus 做面板端口可达性探测（结果缓存 60 秒，4xx 视为可达、5xx/拒连为异常），LivingMemory 以插件是否加载为准，未安装/面板未开启/端口不可达分别给出明确文案。
- `GET /api/integrations/status` 的 `dashboards[]` 新增 `status` 块（`healthy`/`state`/`message`）；`dashboard.url`（内嵌路由）与 `embeddable` 字段移除，`external_url` 保留为新窗口链接（GCP 不再带 `?embed=1`，`dev_api.base` 改为面板 origin，修正拼接 `/panel/api` 的无效地址）。AstrBot 官方插件页（`pages/dashboard`）的「回复策略」页整体移除（其内容与「功能融合」页的 GCP 状态卡重复），集成卡片同步展示健康标识。
- 导航与首页入口同步收敛：侧边导航、首页快捷卡与官方插件页导航均移除「回复策略」，GCP 状态在「功能融合」页查看；「打开面板」按钮有独立面板/官方面板链接时优先新窗口，无外部入口才退回内部路由，面板不可用时按钮禁用（不再出现"可点但无动作"）。
- 测试：重写 `tests/unit/test_integration_service.py`（状态块/可达性分级/嵌入端点移除断言），新增 `tests/unit/test_local_guard.py`（守卫规则与 Hub loopback 限制 11 项）。

### 版本

- 版本号由 4.2.9 提升至 **4.3.1**。

## [4.2.9] - 2026-10-16

### 修复：内嵌插件页黑话导入报"未知黑话操作：import_jargons"（issue #269）

- `core/page_api.py` 的 `post_jargon_action` 此前缺少 `import_jargons` 分支：`pages/dashboard` 导入按钮把 `action: "import_jargons"` 发往 `jargon/action`，落入"未知黑话操作"兜底；可用的实现只存在于 `post_reviews_action`（`reviews/action`）。现补齐该分支，`text`/`group_id`/`is_global` 透传 `JargonService.import_jargons`，与审查页行为一致。
- 存在失败行时按失败应答（`data.success=false`，含部分行失败）：内嵌页导入按钮据 `result.success` 区分成败并保留输入框内容供修正重试（服务对已入库行幂等，原样重提只计入 skipped），不再出现"报错却弹成功提示并清空输入"。
- 全局导入跨群查重：全局词条可能落在任意 `chat_id` 下（先在某群学习后标记全局），原先仅按 `(chat_id='', content)` 精确查询会漏掉它们造成同一词条重复入库。新增 `JargonFacade.get_global_jargon_by_content`（database_manager 同名委托，含未确认候选），`import_jargons` 在精确查询未命中且 `is_global` 时兜底查询——已确认词条计入 skipped、未确认候选走升级路径；旧版 DB 管理器无此方法时自动跳过兜底。已知限制：查重与插入非原子，与「把既有词条标记全局」的并发写之间仍有 TOCTOU 重复窗口（与黑话挖掘链路一致），彻底消除需跨行 partial unique index 迁移。
- 新增回归测试 `tests/unit/test_page_api_jargon_import.py`（成功导入 / 失败消息透传 / 部分行失败按失败应答 / 未知 action 仍被拒绝）与服务层跨群查重测试（`tests/unit/test_jargon_import.py`）。

### 兼容：AstrBot v4.29 插件 Pages→Views 改名

- AstrBot v4.29 将插件页面（Pages）更名为视图（Views），Dashboard hash 路由由 `/#/plugin-page/...` 变为 `/#/plugin-view/...`（旧路由保留为 legacy 别名，提交 4b049d1e5、8831d9502）。`utils/framework_compat.py` 新增 `plugin_page_hash_url`：运行时按 AstrBot 版本（≥4.29.0）生成新路由，旧版本回退 legacy 路由；`core/page_api.py` 快捷链接、`main.py` 注册日志与 LivingMemory 官方插件页入口统一走该 helper。
- 官方插件页目录约定跟随 AstrBot `PLUGIN_PAGE_ROOT_DIR_NAMES`：`_discover_plugin_pages` 经 `utils/framework_compat.plugin_view_dir_names()` 版本门控发现目录（v4.29+ 为 `views/`+`pages/` 合并去重、views 在前；旧版仅 `pages/`，避免向不发现 views 的旧页面服务暴露死链接），多页面时官方页链接优先指向 dashboard；LivingMemory 2.7.0-beta.2 仍用 `pages/`，不受影响。
- 新增 `tests/unit/test_framework_compat.py` 与集成服务路由门控测试，断言不随本机 AstrBot 版本漂移。

### 适配：伴随插件最新版集成面复核

- **LivingMemory 2.7.0-beta.2** 移除独立 WebUI（`webui_settings` 与端口服务已删，`/lmem webui` 仅输出指引），官方插件页成为唯一面板入口。集成服务保留对旧版本（2.6.x）独立面板的探测（向后兼容），注释同步更新；图谱直读链路（`MemoryEngine.graph_store` / `get_graph_snapshot(session_id, persona_id, limit_*)` 签名与 nodes/edges/entries/memories 快照结构）经逐项核对与 2.7.0-beta.2 完全兼容，无需改动。
- **Group Chat Plus V1.2.3.hotfix.2** 复核：`enable_web_panel`/`web_panel_host`/`web_panel_port` 属性被上游注释明确冻结（main.py「严禁重命名或删除」），`/panel` 与 dev_api 列出的全部端点仍在；新增的引用消息图片识别（#44、#48）属消息处理内部改动，不触及 self_learning 集成面，无需改动。

### CI：测试环境升级到 AstrBot 最新稳定版

- unit-tests 与 smoke-test 的 astrbot 钉版由 `>=4.14,<4.15`（smoke-test 的 3.14 分支为 `>=4.24,<5`）统一提升到 **`>=4.29,<5`**（PyPI 最新稳定版 4.29.0，与本地开发 venv 一致）。
- AstrBot ≥4.29 要求 Python ≥3.12：unit-tests 由 3.11 升到 3.12，ci/commit-lint/issue-triage 的 setup-python 同步升到 3.12；smoke-test 矩阵由 3.10–3.14 收敛为 **3.12–3.14**，原先「3.14 需单独装新版 astrbot」的双安装分支随之合并。
- 全部 workflow 的 `actions/checkout` v4→v7、`actions/setup-python` v5→v7、dashboard-ci 的 `actions/setup-node` v4→v7；`pnpm/action-setup@v4`、Node 22 与 `github/codeql-action@v4` 保持不变（仪表盘产物需与本地 pnpm 构建保持一致，Node/pnpm 工具链不动）。

### 修复：web_src/package.json 版本号漏更

- 4.2.8 的 bump 漏改 `web_src/package.json`（停在 4.2.7），`test_release_versions_are_synchronized` 在 main 上持续失败，但 unit-tests 工作流只在 PR 触发、直接推 main 的 bump 未被 CI 覆盖而未被发现；本 PR 补齐到 4.2.8。该字段不参与 Vite 构建产物，仪表盘产物无需重建。

## [4.2.8] - 2026-10-08

### 修复：`main.py` 中 `remember` 命令重复注册（PR #268）

- 删除 `main.py` 中与规范定义完全相同的第二个 `remember_command` 方法。两处 `@filter.command("remember")` 使用相同的命令名、权限与实现，Python 后定义会静默覆盖前定义，同时给 AstrBot 的命令注册路径带来重复声明的隐患；保留的一处也有规范的空行分隔，与周围代码风格一致。
- 由 @Joker-Principal 提交（PR #268），Sourcery AI 审核通过，CI 检查全绿。

### 版本

- 版本号由 4.2.7 提升至 **4.2.8**。

## [4.2.7] - 2026-10-01

### 修复：save_raw_messages 开关接入采集路径（issue #261）

- `MessageCollector.collect_message` 入口检查 `save_raw_messages` 配置，关闭时跳过落库并返回 `False`；此前该开关只有声明没有任何消费点，设为 `false` 后 `raw_messages` 仍被无条件写入。
- `HubService.ingest_message` 的无 collector 兜底路径（直接走 `database_manager.save_raw_message`）补同样的开关守卫，避免绕过。
- `_conf_schema.json`、i18n（中/英）与 `docs/configuration.md` 的说明同步注明：关闭后 `raw_messages` 不再写入，渐进学习、黑话挖掘、社交分析等依赖该表的学习功能将没有新数据。
- 新增回归测试：真实 sqlite 验证关闭时 0 行写入、开启时正常写入；hub 兜底路径同开关语义。

### 修复：记忆图持久化恒失败与 memories.importance 量纲统一（issue #262、#264）

- `MemoryRepository.create_memory` 此前向 ORM 传入 `tags`/`metadata`/`last_accessed_at`/`updated_at` 四个不存在的字段，`Base.create` 抛 `TypeError` 被吞掉返回 `None`，调用方仍打印成功日志——记忆图持久化静默失效。现补 `tags` 与 `metadata_` 列（沿用仓库 `metadata_` 命名惯例规避 SQLAlchemy 保留字，DB 列名仍为 `metadata`，缺失列由现有自动补列迁移处理），改用 `last_accessed` 列并去掉无中生有的 `updated_at`；`get_important_memories` 与 `update_access` 的 `last_accessed_at` 引用同步修正。
- `save_memory_graph` 检查写入结果并输出 `成功/总数` 日志（不再打印与实际不符的成功信息）；按 concept 先查后更新，周期性自动保存不再重复插入；`load_memory_graph` 还原持久化的权重（importance/10）与 created_time/last_modified，重启后再保存不会用默认权重把重要度覆盖成 10；既有概念查重回读改为 `limit=None`，概念数超过 1000 的群不会因截断而重复插入。
- `memories.importance` 保持 `Integer` 列，统一为 **0-10 整数量纲**：记忆图节点 weight（0-1）×10 映射并夹紧；`remember` 等整数写入方天然兼容。
- 清理任务改读 `memory_cleanup_days` / `memory_importance_threshold` 配置（0-1 阈值 ×10 换算到 0-10 量纲），不再硬编码 30 天 / 0.3；显式 0 值不被回退吞掉；`_conf_schema.json` 与 WebUI 配置说明同步换算关系。
- 新增真实 sqlite 回归测试：create_memory 真正落库、importance 夹紧、清理只删「超保留天数且低重要度」的行、记忆图保存幂等、清理阈值换算端到端生效、载入还原权重与时间戳。

### 修复：话题检测在上下文缓冲饱和后永久停止（issue #263）

- 话题检测限频基准此前取的是会截断到 100 条的缓冲区长度，缓冲区饱和后 `message_count - last_count` 恒为 0，群组话题检测从此不再触发。现维护按群单调递增的累计消息数作为基准，缓冲区截断不再影响触发节奏。
- 新增配置 `topic_detection_min_interval_seconds`（默认 300 秒，0 为禁用）：修复后话题检测按「每 N 条消息一次」的真实节奏调用筛选模型，活跃群需要时间维度限频保护（参照表达方式学习 `expression_learning_min_interval_seconds` 惯例）。时间基准在检测成功后落地，LLM 失败不吞掉整个时间窗口；过期上下文清理时同步移除按群簿记，避免内存缓慢累积。
- 新增回归测试：250 条消息把缓冲区压到上限后检测仍精确触发 25 次；时间限频与失败重试；清理簿记。

### 版本

- 版本号由 4.2.6 提升至 **4.2.7**。

## [4.2.6] - 2026-09-26

### 修复：对话目标分析 JSON 解析失败分类与修复能力（issue #259）

- 修复 `utils/guardrails_manager.py` 的 `validate_and_clean_json` 在模型返回纯文本/思考内容时连续报 `JSON 解析失败: Expecting value: line 1 column 1 (char 0)` 且无法定位原因的问题：
  - 解析前先剥离思考标签（`<think>` 等，推理型模型常见），思考内容不再干扰 JSON 提取。
  - 失败原因按类别记录：空响应（输入为空）/ 无 JSON 结构的纯文本回复 / 有 JSON 结构但损坏 / Pydantic 字段校验失败，分别给出明确日志。
  - 解析失败时的响应预览（前 200 字符）由 DEBUG 提升至 WARNING，便于用户直接从日志回贴定位。
  - 修复兜底接入 `json-repair`（可选依赖，AstrBot 环境通常自带；未安装时静默跳过），可恢复截断、未加引号键等常规正则修复覆盖不了的情况。
- `services/quality/conversation_goal_manager.py` 的初始目标分析与意图分析：LLM 返回为空或消毒后为空时显式归类（"提炼模型未返回内容" / "消毒后响应为空"）并直接走默认降级，不再流入误导性的 JSON 解析报错。
- 新增回归测试 `tests/unit/test_guardrails_json_parsing.py`：覆盖空响应、纯文本分类、思考标签包裹、单引号/尾逗号修复、截断 JSON 兜底、字段校验失败与目标管理器空响应短路径。

### 版本

- 版本号由 4.2.5 提升至 **4.2.6**。

## [4.2.5] - 2026-09-19

### 修复（表达模式学习链路隐患，延续 issue #257）

- 批量/审批链路的表达模式学习以前只拿到用户原始消息（`filtered_messages` 来自 `get_unprocessed_messages`，不含 bot 回复），而 `_extract_few_shot_pairs` 需要「用户→bot」相邻对话对，导致恒学习不到任何模式（issue #257 日志中的“未获得有效结果”）。现将合并数据库中 `BotMessage` 回复的逻辑下沉到 `ExpressionPatternLearner.trigger_learning_for_group`：仅在传入消息不含 bot 时按时间线自动合并，实时链路（已预合并）行为不变。
- 修正 `PersonaUpdater.analyze_persona_compatibility` 调用 `get_current_persona()` 未传必填 `group_id` 导致的潜在 `TypeError`（改为接受并透传 `group_id`）。
- 新增回归测试：以真实 sqlite 验证批量链路合并 bot 回复后能学到模式，并验证已含 bot / 无 db 时不重复查询。
- 响应评审加固：合并查询限定在这批用户消息的时间窗口（末条向后 1 小时宽容窗口）内，避免与无关/更晚的 bot 回复误配对；改为先多取候选（≥ 60）再在内存过滤并截断，避免被 ignore 样本占满 limit 导致有效回复被漏。

### 版本

- 版本号由 4.2.4 提升至 **4.2.5**。

## [4.2.4] - 2026-09-19

### 修复：表达模式学习按群组/人格隔离降级为 default（issue #257）

- 修复 `services/persona/persona_updater.py` 的 `_update_style_based_features_with_maibot`：该方法从 `current_persona` 上 `.get('group_id', 'default')` 取群组 ID，但 `current_persona` 是框架规范化后的人格对象，本身不含 `group_id` 字段，导致表达模式学习始终降级到 `group="default" / persona="default"`，真实群组学不到任何新模式、「按群组/按人格隔离学习」实际失效。
- 调用方 `update_persona_with_style(group_id, ...)` 现显式向该方法透传真实 `group_id` 与 `persona_id`（人格标识），`trigger_learning_for_group` 同步带上 `persona_id`；记忆图谱与知识图谱节点改用解析后的真实 `group_id`。
- 仅在调用方未传参时才回退到旧行为，保证向后兼容。
- 新增回归测试 `tests/unit/test_learning_chain_regressions.py`：覆盖调用方透传与方法内不再降级为 default 两个环节。

### 版本

- 版本号由 4.2.3 提升至 **4.2.4**。

## [4.2.3] - 2026-09-18

### 黑话联网释义补充（低提及防空缺）

- 补齐黑话学习流程的释义空缺缺口：提及次数不足首个推断阈值（3 次）的词条永远不会触发三步推断；推断时上下文不足（`no_info`）的含义也会留空——低提及词条的释义因此长期空缺、注入时被静默跳过。
- 新增 `JargonWebDefinitionService`（`services/jargon/web_search_definition.py`）：复用 AstrBot 联网搜索配置（`provider_settings` 中与内置 web search 同名的密钥，支持 Tavily / BoCha / Exa / 百度千帆，`websearch_provider` 优先、其余按序兜底），检索公开释义线索后交由筛选模型归纳为简明释义（要求模型无法给出可信解释时不落地）。
- 接入挖掘器两个空缺点：三步推断 `no_info` 分支、每轮学习中仍低于首推断阈值的低提及词条清扫（每轮最多 2 个、按出现次数降序，服务内部 10 秒全局限速）。
- 语义约束：联网补充将词条置为 `is_jargon=True` 并带「联网检索」来源标注，但 `is_complete` 保持 False——后续按阈值触发的三步推断仍可用群内上下文修正；写回前重读数据库，不覆盖人工编辑、并发推断或已完成词条。
- 开关：`jargon_websearch_enabled`（基础设置，默认开启）；未配置任何搜索密钥时自动不生效，零额外配置成本。文档同步更新（docs/learning-flow.md）。

### 版本

- 版本号由 4.2.2 提升至 **4.2.3**。

## [4.2.2] - 2026-09-18

### 命令消息直接放行（issue #254）

- 新增 `enable_command_pass_through` 开关（默认开启）：以系统级命令前缀（`/` `!` `#` `.` 等）开头的命令消息会跳过 LLM Hook 上下文注入直接处理，避免功能命令（如其他插件的管理/工具命令）的响应被上下文拉取拉长。
- 命令识别逻辑抽为 `CommandFilter.is_command_text`，与消息收集路径的命令过滤保持同一前缀约定。

### LightRAG LLM 响应缓存治理（issue #253）

- 修复 `kv_store_llm_response_cache.json` 无上限增长（长期运行单群可达 500MB+，冷加载 5~7 秒并触发 LLM Hook 批量超时）：插件构造 LightRAG 时显式关闭 `enable_llm_cache` 与 `enable_llm_cache_for_entity_extract`，可通过新增配置 `lightrag_enable_llm_cache`（默认关闭）开启。
- 缓存关闭时自动清理历史残留：知识管理器启动时与每个群实例创建前会删除旧的 `kv_store_llm_response_cache.json`（该文件为纯缓存，删除后 JsonKVStorage 以空缓存加载，不影响图谱与向量数据）。
- 新增管理员命令 `/clean_rag_cache`：手动清理全部（或指定）群的 LLM 响应缓存，热实例走 LightRAG `aclear_cache` API，冷群直接移除缓存文件，并报告释放空间。

### 审查修复

- `/clean_rag_cache` 的群号参数按安全格式校验（仅接受字母/数字/下划线/连字符/冒号，拒绝路径穿越）；缓存文件删除前校验目标路径始终位于 LightRAG 数据目录内。
- 缓存清理与群实例初始化共用同一把 per-group 锁并在锁内重新判定冷/热，消除并发初始化时"刚清理的缓存被新实例复活"的竞态。

### 版本

- 版本号由 4.2.1 提升至 **4.2.2**。

## [4.2.1] - 2026-09-12

### LivingMemory 2.7 适配

- 功能融合页新增 LivingMemory **官方面板**入口：LivingMemory 2.6.0 起移除独立 WebUI、改为自带 AstrBot 官方插件页（`pages/dashboard/index.html`）。集成服务现在会自动探测插件 `pages/` 目录与 AstrBot 主配置 `dashboard.host/port`，生成 `dashboard.official_page_url`（AstrBot Dashboard 前端 hash 路由 `/#/plugin-page/<插件名>/<页名>`）。
- 功能融合页 LivingMemory 卡片新增「官方面板」按钮（新窗口打开，复用浏览器内 AstrBot 会话 JWT）；LivingMemory 嵌入壳由「面板不可用」改为「面板禁止内嵌 + 新窗口打开」（官方插件页固定返回 `X-Frame-Options: SAMEORIGIN` 且资产需 JWT 换取，iframe 无法携带凭据，属预期行为，`embeddable` 相应置为 `false`）。
- 伴随插件契约核对（对照 livingmemory 2.7.0-beta.1、group_chat_plus V1.2.3.hotfix.2）：注册名、`initializer.memory_engine`、`memory_engine.graph_store`、`graph_store.get_graph_snapshot` 签名与返回键、`memory_engine.get_statistics` 全部保持，本地记忆图谱直读链路无需改动；LivingMemory 2.6.x 引入的全量快照防御上限只作用于本插件未调用的 `get_full_graph_snapshot`。
- AstrBot 兼容性核对至 v4.28（commit e606a3037）：本插件使用的全部 API 面（`astrbot.api.*`、`astrbot.api.event.filter`、`astrbot.api.web.request`、provider/star/config 工具）在 v4.28 中无变更。

### 版本

- 版本号由 4.2.0 提升至 **4.2.1**。

## [4.2.0] - 2026-09-05

### 黑话导入

- 黑话系统新增批量导入：可直接导入**关键词 + 解释**，导入即落库为已确认词条（`is_jargon` + `is_complete`），无需等待学习管线推断。
- 导入文本每行一条，支持「关键词 = 解释」「关键词：解释」「关键词|解释」及 Tab 分隔；`#` 或 `//` 开头视为注释；无释义的词条允许导入（可后续在词库中编辑补充）。
- 重复处理：目标范围内已确认的同名词跳过；同名的未确认候选升级为已确认并写入导入释义。
- 作用域：可导入到指定群组，也可选择**全局共享**（对所有群生效）；仅全局作用域的行不再在黑话群组列表中产生空白分组。
- 入口：独立 WebUI「黑话学习」页新增导入面板（范围选择 + 结果报告，含失败行明细）；AstrBot 官方插件页黑话模块同步提供导入入口（桥接 `import_jargons` action）；后端端点 `POST /api/jargon/import`。

### 审查修复

- 解析失败的行保留在导入报告的失败明细中并计入总数；全部无效时返回逐行明细而非笼统报错。
- `is_global` 严格解析（布尔与常见字符串形式，其余一律 False），宽松调用方传 `"false"` 不再误开全局；蓝图与插件页桥接原样透传由服务层统一解析。

### 版本

- 版本号由 4.1.1 提升至 **4.2.0**。

## [4.1.1] - 2026-09-05

### WebUI 自定义密码

- 新增「WebUI 访问密码」设置面板：免密模式下可直接设置**自定义密码**并启用密码保护（`POST /api/webui_password/setup`，带 `manual_confirmed` 确认标记与密码强度校验），不再只能依赖临时初始密码；已启用模式下支持在面板内直接修改密码（旧密码 + 新密码）。
- 启用 `enable_webui_password` 时显式调用 `save_config()` 持久化插件配置，避免重启后回退免密。
- 设置自定义密码与修改密码成功后都会**清空当前会话并整页跳转登录页**，要求输入新密码重新进入监控板；独立 `change_password.html` 页面沿用同一跳转。
- 设置页顶部导航滚动条改为无滚动条设计：滚轮直接横向滑动导航栏（垂直滚轮转横向，到两端时放行页面滚动）。
- 新增「自定义样式 (CSS)」设置面板：用户可在文本区编写自定义 CSS，`保存并应用` 即时生效（localStorage 持久化，按浏览器保存），`重置默认风格` 一键清除自定义 CSS 与主题覆盖并刷新恢复默认。前端所有组件挂载独一无二的 `slx-` 前缀稳定样式钩子（如 `slx-panel`、`slx-btn`、`slx-nav-item`、`#slx-app` 根容器与 `--primary`/`--radius` 等设计变量），用户可精准定位任意元素，不会与其它样式互相干扰；钩子清单内置于面板文档。
- 修复设置页开关控件渲染为无样式裸复选框的存量问题（`switch-field` 类名未被构建产物包含）。

## [4.0.0] - 2026-09-03

### 版本

- 因独立 WebUI 底层框架由 Quart 迁移至 FastAPI（破坏性架构变更，见 3.7.0 条目），版本号由 3.7.0 提升至 4.0.0；插件元数据、运行时包、Dashboard 和文档六处同步。

## [3.7.0] - 2026-09-02

### WebUI 框架重构（Quart → FastAPI）

- 独立 WebUI 底层由 Quart + Hypercorn 迁移至 FastAPI + uvicorn，与 AstrBot core v4.26+ 的 ASGI 技术栈对齐；新增 `webui/compat.py` 兼容层承载既有蓝图的 Quart 风格处理器（模块级 `request`/`session` 代理、`jsonify(...) , status` 元组返回），19 个蓝图文件仅需更换导入行，行为保持不变。
- 会话机制迁移到 starlette `SessionMiddleware`（itsdangerous 签名 cookie），保留 HttpOnly + SameSite=Lax 与 7 天有效期配置；旧 Quart 会话 cookie 将自然失效，需重新登录。
- 服务线程改用 `uvicorn.Server`（`install_signal_handlers=False` 非主线程安全模式），端口清理与启动校验逻辑保持不变。
- `requirements.txt` 由 `quart`/`quart-cors` 改为 `fastapi>=0.124.0`/`uvicorn>=0.30.0`/`itsdangerous>=2.2.0`（AstrBot core 自带，声明用于最小化安装）；WebUI「依赖安装」基础清单同步替换。
- 集成测试通过 `webui.compat` 的 Quart 兼容 test_client 原样运行（含重定向不跟随、`session_transaction` 语义）；`test_webui_manager_imports_without_manual_web_dependencies` 更新为新契约：禁用 quart/hypercorn 导入时服务器创建必须成功。

### 兼容性（AstrBot v4.26.0 → v4.27.5）

- 逐项核查 v4.26.0 至 v4.27.5 的 14 个版本对插件可见的变更：FastAPI 迁移与 `register_web_api` 桥接、插件页扫描路由、`PersonaManager.update_persona`/`get_default_persona_v3` 签名、`StarTools.get_data_dir`、消息媒体处理统一、`astrbot.api.logger` 插件级日志路由、KV 存储清理与插件/工具启用状态拆分等，确认全部兼容。
- 将 3 处已废弃的 `Context.get_using_provider()` 同步调用迁移至异步接口：新增 `utils/framework_compat.py` 兼容层，v4.27+ 优先使用 `get_using_provider_async()`（消除运行时 DeprecationWarning），旧版本自动回退同步接口。

### 安全加强

- WebUI 密码哈希由 MD5+盐值升级为 PBKDF2-HMAC-SHA256（390,000 次迭代）；历史**明文**口令在登录成功后自动透明迁移，无需用户干预。**旧版 MD5 哈希配置不再参与验证**（弱哈希直接拒绝登录并要求一次性重置；经查现有部署无 MD5 配置实例，实际无影响）；所有口令比较均使用恒定时间比较。
- WebUI 免密模式保持不变（防止用户把自己锁在面板外），新增 `/api/password_status` 状态端点，前端在免密时展示一次「建议启用 WebUI 密码」提醒，可一键关闭不再打扰。
- CORS 不再返回 `Access-Control-Allow-Credentials: true`（原 Quart 回退路径会对任意 Origin 反射凭据授权），避免免密会话数据被跨站读取。
- 所有 WebUI 响应新增 `X-Content-Type-Options`/`X-Frame-Options`/`Referrer-Policy`/`Permissions-Policy` 安全响应头。
- 端口占用探测由 `bind` 改为 `connect` 探测，消除对通配地址的绑定。

### 版本

- 将插件元数据、运行时包、Dashboard 和文档版本统一提升至 `3.7.0`。

## [3.6.4] - 2026-08-29

### 黑话学习

- 修复黑话被收录后长时间无法解释的问题，修复 [#245](https://github.com/NickCharlie/astrbot_plugin_self_learning/issues/245)：候选统计的排除查询未区分确认状态，把 `is_jargon IS NULL` 的待确认词条一并排除，导致候选出现次数始终无法累加到推断阈值。现显式传入 `only_confirmed=True`，仅排除已确认黑话；待确认候选继续参与统计，重复出现时正常累加 count，达到 3 次后触发含义推断。
- V2 学习批处理路径同步应用相同的确认状态过滤，避免启用 V2 学习时出现同样的问题；`_get_existing_jargon_terms()` 的方法说明同步更新为「返回已确认词条」。

### 测试

- 新增单元测试覆盖：统计查询正确传递 `only_confirmed=True`；旧版学习流程不再排除待确认候选；V2 黑话批处理流程使用相同的确认状态过滤。

### 版本

- 将插件元数据、运行时包、Dashboard 和文档版本统一提升至 `3.6.4`。

## [3.6.3] - 2026-08-28

### 集成兼容性

- 适配 Group Chat Plus 最新面板安全策略：其 Web 面板（v1.2.x 起）固定返回 `X-Frame-Options: DENY` 与 CSP `frame-ancestors 'none'`，且未支持 `?embed=1` 参数，导致「回复策略」页的内嵌 iframe 被浏览器静默拦截、只显示空白框。现由集成服务探测面板真实响应头（结果缓存 60 秒），被阻止时自动降级为 external 模式：嵌入壳展示明确提示与「新窗口打开」入口，面板可达性同时作为可用性依据。
- 复核 LivingMemory 2.6.0-beta.3 契约：插件注册名、`initializer.memory_engine`、`memory_engine.graph_store`、`get_graph_snapshot(...)` 签名与 `get_statistics()` 在 mixin 重构后全部保持不变，graph_store 直读适配器无需改动；其独立 WebUI 配置（`webui_settings`）已被官方插件页面机制取代，现有代码已按「本地图谱」模式优雅降级。

### 构建

- 修复 Dashboard `build` 工作流的产物一致性检查：`web_res/static/dashboard/index.html` 自 3.6.x 起（Windows 直接提交）为 CRLF，而 CI 在 Linux 上构建产出 LF，导致 `git diff --exit-code` 整文件报差异。现统一为 LF 并新增 `.gitattributes` 将 `web_src/index.html` 与该产物固定为 `text eol=lf`，避免双平台行尾漂移复发。

### 代码审查修正

- 按 Sourcery 审查意见修正嵌入探测实现：阻塞的 HTTP 探测移入 executor 执行并通过 in-flight future 合并同一面板的并发探测，避免卡住 Quart 事件循环；`frame-ancestors` 白名单改为按父页面（WebUI Dashboard）真实 origin 逐项匹配（含 `*.` 通配、端口与协议校验），修复 `'self'` 与显式放行源共存时被误判为禁止嵌入的问题；`IntegrationService.get_status/get_embed_target` 随之改为 async，同步更新 hub 服务、page_api 与相关测试桩。

### 版本

- 将插件元数据、运行时包、Dashboard 和文档版本统一提升至 `3.6.3`。

## [3.6.2] - 2026-08-21

### WebUI

- 修复设置页「人格合并策略」下拉框强制显示「替换」、无法单独保存的问题：Solid 编译产物先应用 select 的 value 属性、后插入选项，真实浏览器对无选项的 select 设置 value 不生效导致回退选中第一项，现由共享 Select 组件在挂载后再同步一次值，修复 [#243](https://github.com/NickCharlie/astrbot_plugin_self_learning/issues/243)。
- 新增组件级与设置页回归测试，并重建生产 Dashboard 静态资源。

### 版本

- 将插件元数据、运行时包、Dashboard 和文档版本统一提升至 `3.6.2`。

## [3.6.1] - 2026-07-26

### 元数据兼容性

- 将最低 AstrBot 版本约束迁移到框架正式识别的顶层 `astrbot_version` 字段，确保安装和加载阶段能够执行版本校验。
- 将支持平台迁移到正式的 `support_platforms` 字段，并移除 AstrBot 未定义的通用 `qq` 适配器 ID，修复 [#242](https://github.com/NickCharlie/astrbot_plugin_self_learning/issues/242)。
- 新增元数据回归测试，防止重新使用框架无法识别的旧字段。

### 版本

- 将插件元数据、运行时包、Dashboard 和文档版本统一提升至 `3.6.1`。

## [3.6.0] - 2026-07-25

### 影子模式

- 新增影子模式，可从现有群聊或导入的 QQ 聊天记录中按用户名和 QQ 号选择学习对象，并在学习完成后启用其表达风格。
- 影子画像持久化保存句长、标点、语气比例和代表性示例；每个目标群聊同一时间仅启用一个画像。
- LLM Hook 注入当前群聊的影子画像，同时加入身份冒充限制和提示词注入防护。

### 聊天记录导入

- QQ 聊天记录预览会陈列全部解析用户、QQ 号和消息数量，支持先选择目标用户再导入、学习并启用。
- 原始消息新增 QQ 号持久化字段，并为现有数据库提供自动迁移兼容。

### WebUI 与 API

- 新增影子模式管理页面、导航入口和候选用户选择流程，覆盖桌面端与移动端布局。
- 新增影子模式状态、候选用户、画像创建和画像更新 API，并补充服务层、路由和前端回归测试。
- 强化集成页的导入状态与错误处理，生产 Dashboard 静态资源同步更新。

### 版本

- 将插件发布版本号提升至 `3.6.0`。

## [3.4.2] - 2026-06-18

### 集成

- 新增 SillyTavern 世界书预览、导入与导入历史接口，可将世界书条目写入现有学习审查、黑话和知识图谱数据。
- WebUI 世界书导入不再接受请求传入的服务端路径，避免通过 `json_path`/`worldbook_path` 读取任意本地文件。
- 世界书导入器支持顶层数组格式 payload，并补充对应回归测试。

### 版本

- 将插件发布版本号提升至 `3.4.2`。

## [3.4.0] - 2026-06-14

### 自学习中枢

- 新增 `remember` 命令，支持学习用户引用的对话及其上下文，并链入表达方式和对话示例。
- 新增 `/api/hub/v1/*` HTTP API，将自学习能力按 AOP 与 MVC 分层暴露为可复用中枢接口，方便其他插件接入上下文构建、记忆写入、消息摄取、学习触发、审核、图谱和指标能力。
- 新增 Hub API 稳定响应信封、可选 API Key 鉴权、接口清单与集成文档，明确其他插件作为自学习平台消费者的对接方式。

### 集成

- 增加伴随插件发现与集成状态描述，便于 LivingMemory、Group Chat Plus 等插件按能力委托或复用 Self Learning 服务。
- 补充 Hub API、集成发现和静态资源相关测试覆盖。

### 版本

- 将插件发布版本号提升至 `3.4.0`。

## [3.3.0] - 2026-06-11

### 性能优化

- LLM Hook 动态上下文默认注入 AstrBot `extra_user_content_parts`，并在框架支持时标记为临时 `TextPart`，避免写入对话历史。
- 保持 `system_prompt` 稳定，减少每轮动态上下文对 provider prefix cache 命中的破坏。
- 保留旧版 AstrBot 的 `system_prompt` / `prompt` fallback，并更新 WebUI 设置提示与文档说明。

### 版本

- 将插件发布版本号提升至 `3.3.0`。

## [3.2.9] - 2026-06-11

### 配置提醒

- 在 LightRAG 使用 hybrid/mix 查询且允许委托 LivingMemory 时，配置校验、WebUI 设置页和集成状态页会显示非阻塞成本提醒。
- 独立 WebUI 与 AstrBot 内嵌 Dashboard 统一展示“成本提醒”，提示该组合可能叠加检索与记忆流程并显著增加 LLM 调用和 token 消耗。
- 补充配置与集成文档，说明高成本组合的影响以及建议改用 local/naive 或只保留一种记忆/检索策略。

### 版本

- 将插件发布版本号提升至 `3.2.9`。

## [3.2.8] - 2026-06-11

### 实时学习

- 修复关闭实时学习/筛选后仍可能产生高频模型调用的问题，并增加表达学习冷却开关。
- 默认关闭 LLM Hook 注入，减少非预期上下文构建与模型调用。

### WebUI 安全

- 新增可选 WebUI 密码认证，默认关闭。
- 移除硬编码默认 WebUI 密码，启用密码模式时必须显式配置初始密码或环境变量。

### 版本

- 将插件发布版本号提升至 `3.2.8`。

## [3.2.7] - 2026-06-10

### MaiBot 迁移

- 修复 MaiBot 学习数据导入结果展示混淆的问题，表达方式、黑话和 A_memorix 记忆现在明确进入各自的审查/学习目标。
- MaiBot 导入预览和导入结果增加分类去向与待审拆分统计，便于确认表达不会被误认为人格学习。
- 修复 Web 表单传入字符串布尔值时 `"false"` 被当作开启的问题，避免导入开关失效。

### 实时学习

- 修复关闭实时 LLM 筛选后仍把每条实时消息写入 `filtered_messages` 并增加筛选统计的问题，避免筛选模型调用与统计异常。
- LLM Hook 的社交上下文注入现在尊重 `enable_social_context_injection`，关闭后不再触发社交行为指导构建。

### WebUI 审查

- 为独立 WebUI 与 AstrBot 内嵌 Dashboard 增加人格更新、表达审查和黑话候选的批量通过/拒绝入口。
- 新增风格学习审查与黑话候选的批量审查 API，并复用现有单条审查逻辑以保持应用副作用一致。
- 新增表达审查和黑话候选的批量删除 API；内嵌 Dashboard 支持勾选后批量审核、拒绝和删除黑话、表达方式与人格审核项。
- 审查队列中的人格列表不再混入风格学习记录，避免“记忆/主题/表达都跑到人格那边”的观感。

### 版本

- 将插件发布版本号提升至 `3.2.7`。

## [3.2.6] - 2026-06-10

### 人格学习

- 修复实时学习、上下文分析和 MaiBot 记忆导入产生的主题、记忆与表达风格会直接写入 AstrBot 人格的问题。
- 学习到的人格上下文现在会先进入 WebUI 人格审查队列，待人工确认后再应用到当前人格。
- 对运行时上下文审查增加去重，避免同一群组重复堆积待审条目。

### 版本

- 将插件发布版本号提升至 `3.2.6`。

## [3.2.5] - 2026-06-09

### MaiBot 迁移

- 新增 MaiBot 学习数据导入/导出桥，支持从 MaiBot 主库读取表达方式、黑话、会话映射和聊天摘要记忆。
- 支持读取 A_memorix `metadata.db` 段落，并可从 `config/a_memorix.toml` 自动发现 `storage.data_dir`。
- 将 MaiBot 已确认表达导入为已批准表达方式学习记录，并同步写入表达模式；黑话与记忆段落导入到插件现有黑话与人格审查流程。

### WebUI

- 在独立 WebUI 和 AstrBot 内嵌 Dashboard 增加 MaiBot 学习数据预览、导出和导入入口。
- 导入开关支持字符串布尔值解析，避免 Web 表单传入 `"false"` 时被误判为启用。

### 版本

- 将插件发布版本号提升至 `3.2.5`。

## [3.2.4] - 2026-06-08

### AstrBot WebUI

- 修复内嵌插件页黑话、表达方式和人格条目的编辑操作无响应问题，补齐表达方式更新 API 与人格编辑保存流程。
- 优化右上角提示为单条可关闭通知，避免旧提示长时间残留或多条堆叠。
- 将人格配置默认值改为跟随 AstrBot 当前人格，并对 `default` 占位人格回退告警进行节流，避免日志刷屏。

### 版本

- 将插件发布版本号提升至 `3.2.4`。

## [3.2.3] - 2026-06-08

### AstrBot WebUI

- 修复内嵌插件页人格学习模块在长提示词、长备份名和窄屏布局下的横向溢出，提示词预览现在会在面板内滚动。
- 优化记忆图谱与知识图谱的内嵌页绘制逻辑，改为稳定中心布局、温和归位和固定比例画布，避免节点挤到四角或图表被拉伸。
- 收敛 Dashboard 物理动效强度，并支持 `prefers-reduced-motion`，使内嵌页动画更简洁温和。
- 修复内嵌设置页依赖安装按钮反馈不明显的问题，并兼容旧版插件页确认字段，确保手动安装请求能正确触发并显示输出。

### 版本

- 将插件发布版本号提升至 `3.2.3`。

## [3.2.2] - 2026-06-08

### AstrBot WebUI

- 将完整 WebUI 功能接入 AstrBot 官方内嵌插件页，新增 Dashboard、AI 巡检、监控、审查队列、黑话学习、表达方式学习、人格学习、学习内容、图谱、回复策略、功能融合和设置等独立子模块。
- 新增内嵌插件页桥接 API，覆盖模块聚合数据、学习内容、图谱、监控、集成、设置和审查操作，避免内嵌页依赖独立 WebUI 端口。
- 修复记忆图谱与知识图谱在内嵌页中被拉伸、节点挤到四角且无法拖拽的问题；图谱现在按容器尺寸同步画布、居中布局，并支持指针拖拽节点。

### 版本

- 将插件发布版本号提升至 `3.2.2`。

## [3.2.1] - 2026-06-07

### AstrBot WebUI

- 新增 AstrBot 官方内嵌插件页入口 `#/plugin-page/astrbot_plugin_self_learning/dashboard`，可在 AstrBot Dashboard 内直接查看自学习概览。
- 新增官方插件页后端 API `/astrbot_plugin_self_learning/page/overview`，复用现有运行时服务容器聚合黑话学习、表达方式学习、人格学习、人格备份和智能指标状态。
- 内嵌 Dashboard 提供模块化信息卡、快捷入口、可视化进度图和 iOS-like spring 物理反馈动效，同时保留独立 WebUI 的快捷跳转。

### 版本

- 将插件发布版本号提升至 `3.2.1`。

## [3.2.0] - 2026-06-07

### 学习模块

- 将黑话学习、表达方式学习和人格学习拆分为独立服务模块，学习流水线与渐进学习流程改为委托给专门模块处理。

### WebUI

- Dashboard 新增学习模块控制台，汇总全局学习效率、待办、内容样本和最近批次，并提供黑话、表达方式、人格、审查、内容和监控快捷入口。
- 新增黑话学习、表达方式学习、人格学习三个独立 WebUI 子模块页面，分别展示 KPI、列表、快捷操作和 ECharts 可视化图表。
- 增加 iOS-like 指针物理反馈、按压回弹和移动端响应式收敛，并尊重 `prefers-reduced-motion`。

### 版本

- 将插件发布版本号提升至 `3.2.0`。

## [3.0.15] - 2026-05-30

### WebUI

- Dashboard 黑话搜索在关键词搜索时会继续遵守全局/本地筛选，避免筛选后搜索结果越界。
- 更新 Dashboard 删除确认和黑话挖掘触发相关回归测试，使其覆盖当前自定义确认弹窗和消息计数缓存行为。

### 黑话

- LLM 黑话查询只注入已确认的本群黑话；全局回退只读取已确认且全局共享的黑话，避免未确认候选或其他群本地黑话进入回复上下文。

### 版本

- 将插件发布版本号提升至 `3.0.15`。

## [3.0.14] - 2026-05-28

### WebUI

- 人格审查和风格审查新增批准前后人格内容对比。待审项会展示当前人格与应用后的 `system_prompt` / `begin_dialogs` 预览，风格审查会明确标出追加到 `begin_dialogs`。
- 批准并自动应用人格变更后，会保存变更快照，并在最近已审人格记录中展示当时的前后 diff，便于事后排查。

### 版本

- 将插件发布版本号提升至 `3.0.14`。

## [3.0.13] - 2026-05-28

### WebUI

- 修复记忆图谱/知识图谱页面在 V2 Mem0 或 LightRAG 已有数据时仍显示 0 节点的问题。Dashboard 现在会读取运行中的 Mem0 记忆和 LightRAG GraphML 图谱，并继续保留 LivingMemory 委托空态提示。

### 数据库

- 修复 PostgreSQL 下黑话保存遇到重复 `(chat_id, content)` 时可能抛出唯一约束错误的问题。黑话保存现在对 PostgreSQL 使用原子 upsert。

### 版本

- 将插件发布版本号提升至 `3.0.13`。

## [3.0.12] - 2026-05-27

### 数据库

- PostgreSQL 配置不可用、连接失败或健康检查失败时，数据库管理器会自动回退到本地 SQLite `messages.db`，并继续同步 ORM 表结构和初始化服务 Facade，避免数据库功能完全不可用。

### 版本

- 将插件发布版本号提升至 `3.0.12`。

## [3.0.11] - 2026-05-27

### WebUI

- 修复数据库管理器启动失败时 WebUI Dashboard 也无法启动的问题。现在 PostgreSQL 配置错误或认证失败时，WebUI 会以数据库受限模式继续启动，便于进入全量设置修正数据库密码等配置。

### 版本

- 将插件发布版本号提升至 `3.0.11`。

## [3.0.10] - 2026-05-27

### WebUI

- WebUI 全量设置保存时改为全量透传到 AstrBot 插件设置页分组配置，并清理旧顶层兼容键，避免刷新后又读回旧值。
- WebUI 服务注册前会复用并启动插件生命周期中的数据库管理器，避免 PostgreSQL 已运行但 Dashboard 仍提示数据库尚未启动。

### 版本

- 将插件发布版本号提升至 `3.0.10`。

## [3.0.9] - 2026-05-27

### WebUI

- 修复 WebUI 全量设置刷新后可能重新读取旧值，导致插件设置页与 WebUI 设置不同步的问题。
- 新增 WebUI 手动保存设置按钮，并让保存按钮状态准确反映配置是否已加载、是否有未保存改动以及保存进度。
- 修复 AstrBot 插件设置页 `AstrBot日志等级` 选项显示为 `[object Object]` 的问题。
- 修复 `启用实时学习` 和 `启用实时LLM筛选` 在插件设置页已开启，但 WebUI 仍显示关闭的问题。

### 版本

- 将插件发布版本号提升至 `3.0.9`。

## [3.0.8] - 2026-05-26

### WebUI

- 修复数据库 JargonFacade 尚未初始化时 WebUI 黑话统计和黑话列表可能抛出 `NoneType.get_jargon_statistics` / `NoneType.get_jargon_count` 错误的问题。

### 版本

- 将插件发布版本号提升至 `3.0.8`。

## [3.0.7] - 2026-05-26

### WebUI

- 修复数据库 LearningFacade 尚未初始化时 WebUI 人格审查页可能抛出 `NoneType.get_pending_persona_learning_reviews` 错误的问题。

### 版本

- 将插件发布版本号提升至 `3.0.7`。

## [3.0.6] - 2026-05-26

### WebUI

- WebUI 全量设置保存后同步写入 AstrBot 插件设置页的分组配置，并刷新目标过滤和渐进学习等运行时缓存配置。

### 版本

- 将插件发布版本号提升至 `3.0.6`。

## [3.0.5] - 2026-05-26

### 版本

- 将插件发布版本号提升至 `3.0.5`。

## [3.0.4] - 2026-05-25

### 版本

- 将插件发布版本号提升至 `3.0.4`。

### 学习系统

- 避免将 AstrBot 指令、帮助输出、框架错误和超时提示写入学习样本、few-shot 对话对和训练导出数据。
- 收窄指令识别规则，只过滤显式命令白名单，避免误丢普通用户表达。

### WebUI

- 审查队列展示风格表达模式、few-shot 样例、黑话释义和上下文示例。
- LivingMemory 委托记忆后，图谱页面展示明确的数据来源和委托提示，不再只显示空图谱。

## [3.0.3] - 2026-05-23

### 版本

- 将插件发布版本号提升至 `3.0.3`。

### 功能融合

- 新增 LivingMemory / Group Chat Plus 检测与能力委托。
- LivingMemory 已加载时，跳过本插件本地长期记忆写入和注入。
- Group Chat Plus 已加载时，跳过本插件本地回复器。
- 新增 Dashboard `功能融合` 页面，展示 companion 插件状态、面板入口、开发 API 和 `Integration_Settings`。

### WebUI

- Dashboard 首页保留模块缩略入口，功能页按需加载，避免首页请求图谱和学习内容重接口。
- 依赖安装拆分为 `基础能力依赖` 和 `全能力依赖`。
- Provider 选择按 AstrBot Provider 类型过滤，Embedding / Reranker 不再混入聊天模型。
- 数据管理的一键清空现在覆盖黑话、表达方式、知识图谱、记忆、人格学习和运行态学习画像，并清理本地 LightRAG/Mem0 文件缓存。

### 文档

- 新增 `docs/integrations.md`。
- 更新配置、使用、WebUI API 和开发文档。

## [3.0.1] - 2026-05-23

### WebUI

- 将监控板拆分为模块首页和独立 hash 页面，主页面只保留模块缩略入口。
- 保留现有 WebUI API 与轻量运行时，新增模块入口和页面结构回归测试。

## [3.0.0] - 2026-05-22

### 版本

- 将插件发布版本号提升至 `3.0.0`。

## [Next-2.1.0] - 2026-03-11

### 新功能

#### 数据管理面板
- 系统偏好设置中新增「数据管理」，可按模块查看和清空插件数据
- 5 个独立清空按钮：消息数据、人格审查、对话风格、黑话、学习历史
- 一键清空全部数据，每次操作均有确认弹窗防止误触
- 实时显示各模块数据量

#### Bot 消息自动采集
- 自动记录 Bot 所有回复消息，用于对话风格学习中的对话对提取
- 通过 `enable_message_capture` 配置项开关控制

#### 黑话学习质量提升
- 新增词频过滤和批量预筛选，减少无意义词条进入黑话库

#### 社交关系图分享
- 支持生成分享链接，将社交关系图导出给他人查看

### Bug 修复

- **依赖冲突**：不再锁定与 AstrBot 框架重复的 7 个依赖版本，避免升级框架时出错
- **旧版 AstrBot 兼容**：部分导入在旧版本上不存在时自动降级，不再导致启动崩溃
- **插件加载失败无提示**：修复插件内部吞异常导致 AstrBot 误以为加载成功的问题，现在加载失败会正确显示在面板中
- **长消息存储溢出**：转发消息等超长内容会自动截断，不再因超出 MySQL 字段限制而报错
- **CORS 错误**：修复升级 quart 后 WebUI 接口全部 500 的问题
- **人格审查记录消失**：修复对话风格学习结果全部自动批准、不出现在审查面板中的问题
- **WebUI 会话丢失**：修复重启后需要重新登录的问题
- **社交关系分析报错**：改善分析过程中的错误处理，减少无意义的错误日志

## [Next-2.0.6] - 2026-03-02

### 新功能

#### WebUI 监听地址可配置
- 新增 `web_interface_host` 配置项，允许用户自定义 WebUI 监听地址（默认 `0.0.0.0`）

### Bug 修复

#### SQLite 并发访问错误
- 修复 SQLite 连接池使用 `StaticPool`（共享单连接）导致 WebUI 并发请求事务状态污染的问题
- 改为 `NullPool`，每个会话获取独立连接，消除 "Cannot operate on a closed database" 错误

#### 插件卸载 CPU 100%
- 移除 WebUI 关停流程中 `server.py` 和 `manager.py` 的两次 `gc.collect()` 调用
- 每次 `gc.collect()` 遍历 ~200 个模块的对象图耗时 80+ 秒，导致卸载期间 CPU 满载

#### 命令处理器空指针
- 为全部 6 个管理命令（`learning_status`、`start_learning`、`stop_learning`、`force_learning`、`affection_status`、`set_mood`）添加空值守卫
- 当 `bootstrap()` 失败导致 `_command_handlers` 为 `None` 时，返回友好提示而非抛出 `'NoneType' object has no attribute` 异常

#### 人格审查系统
- 修复撤回操作崩溃和已审查列表数据缺失问题
- 修复风格学习审查记录在已审查历史中显示空内容、类型"未知"、置信度 0.0% 的问题，补全 `StyleLearningReview` 到前端统一格式的字段映射
- WebUI 风格统计查询改用 Facade 而非直接 Repository 调用

#### MySQL 8 连接
- 禁用 MySQL 8 默认 SSL 要求，解决 `ssl.SSLError` 连接失败
- 强化会话生命周期管理

#### ORM 字段映射
- 修正心理状态和情绪持久化的 ORM 字段映射
- 使用防御性 `getattr` 处理 ORM-to-dataclass 组件映射中的缺失属性

#### 其他修复
- WebUI 使用全局默认人格代替随机 UMO
- WebUI 响应速度指标无 LLM 数据时使用中性回退值
- 黑话 meaning 字段 dict/list 类型序列化为 JSON 字符串后写入数据库
- 批量学习路径中正确保存筛选后的消息到数据库
- 防护 `background_tasks` 在关停序列中的访问安全

### 测试
- 新增核心模块单元测试，扩展覆盖率配置

## [Next-2.0.5] - 2026-02-24

### Bug 修复

#### 插件卸载/重载 CPU 100%（间歇性）
- 修复 `on_message` 中 `asyncio.create_task()` 产生的后台任务（`process_learning`、`process_affection`、`mine_jargon`、`process_realtime_background`）未被跟踪的问题，卸载时无法取消导致僵尸任务持续消耗 CPU
- `main.py` 新增 `_track_task()` 方法，所有 fire-and-forget 任务注册到 `background_tasks` 集合
- `MessagePipeline` 新增 `_subtasks` 跟踪集合和 `_spawn()` 方法，替代裸 `asyncio.create_task()`
- 新增 `cancel_subtasks()` 方法，关停时批量取消流水线内部子任务
- 新增 `_shutting_down` 标志位，关停序列第一步即设置，阻止 `on_message` 继续产生新任务
- 修复 `asyncio.shield(task)` 反模式：`wait_for` 超时后只取消 shield 而非实际任务，导致超时后任务变为不可回收的僵尸。已从 `plugin_lifecycle.py` 和 `group_orchestrator.py` 中移除 `asyncio.shield`
- 调整关停顺序：V2LearningIntegration 在服务工厂之前停止，确保 buffer flush 可使用完整服务

#### 插件重启后每条消息都触发学习任务
- 修复 `GroupLearningOrchestrator` 中 `_last_learning_start` 时间戳为纯内存字典，插件重启后清空导致每个群的首条消息无条件触发学习的问题
- 新增 `_load_last_learning_ts()` 懒加载方法，从 `learning_batches` 表恢复上次学习时间戳，每个群仅查询一次
- 修复学习触发条件使用 `total_messages`（累计总数）而非 `unprocessed_messages`（未处理数），导致活跃群组阈值检查形同虚设的问题

#### 插件卸载时阻塞
- 修复 `V2LearningIntegration.stop()` 中 buffer flush 无超时保护，LLM API 无响应时无限阻塞关停流程的问题。每个群的 flush 现在受 `task_cancel_timeout` 限制，超时后丢弃缓冲区继续关停
- 修复 `DatabaseEngine.close()` 中 `engine.dispose()` 无超时保护，MySQL 连接池在有未完成查询时可能无限等待的问题。每个引擎 dispose 现在带 5 秒超时

#### Mem0 记忆引擎 API 调用失败
- 修复 Mem0 通过提取 API 凭证重建 LLM / Embedding 客户端的方式，当凭证提取失败或模型名不可用时报 `api_key client option must be set` 或 `Model does not exist` 错误
- LLM 和 Embedding 均改为直接桥接框架 Provider：自定义 `LLMBase` / `EmbeddingBase` 子类通过 `asyncio.run_coroutine_threadsafe()` 调用框架的 `text_chat()` / `get_embedding()` 方法，无需提取任何 API 凭证
- 移除 `_extract_llm_credentials()` 和 `_extract_embedding_credentials()` 方法

#### MySQL 连接 Packet sequence number wrong
- 修复 `DatabaseEngine` 的 MySQL 引擎使用 `NullPool`（无连接池），高并发下连接状态混乱导致 `Packet sequence number wrong` 错误
- 改为 SQLAlchemy 默认 `QueuePool`（pool_size=5, max_overflow=10），启用 `pool_pre_ping=True` 自动检测失效连接，`pool_recycle=3600` 防止 MySQL 超时断开

#### 黑话并发插入 IntegrityError
- 修复 `jargon_miner` 中 TOCTOU 竞态：`get_jargon()` 与 `insert_jargon()` 之间无原子保护，并发任务同时插入相同 `chat_id + content` 触发唯一约束冲突
- `JargonFacade.insert_jargon()` 新增 `IntegrityError` 捕获，冲突时回退查询已有记录并返回其 ID

### 性能优化

#### LightRAG 首次查询冷启动优化
- 新增 `LightRAGKnowledgeManager.warmup_instances()` 方法，在插件启动后异步预创建活跃群组的 LightRAG 实例（storage 初始化 + pipeline 初始化），消除首次用户查询时的冷启动延迟，首次查询延迟降低约 80%
- `V2LearningIntegration` 新增 `warmup()` 方法，由 `PluginLifecycle.on_load()` 在后台调用
- 自动学习启动的群组间等待缩短约 80%，减少启动阶段日志中的间隔

## [Next-2.0.3] - 2026-02-24

### 性能优化

#### V2 上下文检索延迟优化（LLM Hook 响应加速）
- 新增查询结果级 TTL 缓存（基于 CacheManager），`get_enhanced_context` 缓存命中时延迟降低约 40%
- LightRAG 默认查询模式从 `hybrid` 调整为 `local`，省去全局社区聚合步骤，单次查询延迟降低约 35-40%
- ExemplarLibrary 查询 embedding 结果缓存至 CacheManager，避免相同 query 重复调用 embedding API
- Rerank 改为条件执行：候选文档数低于 `rerank_min_candidates`（默认 3）时跳过，减少不必要的 API 调用

#### 消息摄入架构重构（process_message 加速）
- 将 LightRAG 知识图谱摄入和 Mem0 记忆摄入从 Tier 1（每条消息执行）降级为 Tier 2（批量执行）
- Tier 1 延迟降低约 47%，仅执行轻量缓冲操作，重量级 LLM 操作在 Tier 2 批量触发
- 批量策略：每 5 条消息或 60 秒触发一次 flush，知识和记忆引擎并发处理
- 短消息过滤：长度低于 15 字符的消息跳过 LLM 摄入，减少无效 API 调用
- 关停时自动 flush 残余缓冲，防止数据丢失

#### CacheManager 扩展
- 新增 `context` TTL 缓存（128 条目, 5 分钟），用于 V2 上下文检索结果
- 新增 `embedding_query` TTL 缓存（256 条目, 10 分钟），用于查询 embedding 向量

### 新增配置项

| 配置项 | 默认值 | 说明 |
|--------|--------|------|
| `lightrag_query_mode` | `local` | LightRAG 检索模式（local/hybrid/naive/global/mix） |
| `rerank_min_candidates` | `3` | 触发 Reranker 的最低候选文档数 |

## [Next-2.0.2] - 2026-02-24

### Bug 修复

#### MySQL 方言兼容
- 修复 SQLAlchemy 列类型定义在 MySQL 方言下的兼容性问题

#### 监控模块可选依赖
- `prometheus_client` 导入失败时优雅降级，不再阻断插件启动

#### Windows 控制台兼容
- 新增 GBK 安全字符串转换辅助函数，防止 Windows 中文控制台输出含 emoji/特殊字符时崩溃

### 重构

#### 关停超时集中管理
- 将 `shutdown_step_timeout`、`task_cancel_timeout`、`service_stop_timeout` 三个超时参数集中到 `PluginConfig`

### CI/CD

- Issue triage workflow 重写为双段式报告格式

## [Next-2.0.1] - 2026-02-23

### 🔧 Bug 修复

#### 插件卸载/重载卡死 (100% CPU)
- 修复 5 个后台 `while True` 任务（`_daily_mood_updater`、`_periodic_memory_sync`、`_periodic_context_cleanup`、`_periodic_knowledge_update`、`_periodic_recommendation_refresh`）未被跟踪和取消的问题
- `plugin_lifecycle.py` 中 3 个 `asyncio.create_task()` 调用现在全部注册到 `background_tasks` 集合，确保关停时被取消
- 所有关停步骤添加 `asyncio.wait_for` 超时保护（每步 8s），避免单个服务阻塞整个关停流程
- `ServiceRegistry.stop_all_services()` 每个服务添加 5s 超时
- `GroupLearningOrchestrator.cancel_all()` 添加 per-task 超时
- `Server.stop()` 将 `thread.join()` 移至线程池执行器，避免阻塞事件循环
- `WebUIManager.stop()` 添加锁获取超时，防止死锁
- 关停时清理 `SingletonABCMeta._instances`，防止重载后单例残留

#### MySQL 兼容性修复
- 修复 `persona_content` 列 INSERT 时传入 `None` 导致 `IntegrityError (1048)` 的问题
- 修复 `TEXT` 列不能有 `DEFAULT` 值的 MySQL 严格模式错误
- 启用启动时自动列迁移，跳过 TEXT/BLOB/JSON 列的 DEFAULT 生成
- Facade 文件中 65 处方法内延迟导入移至模块级别，修复热重载后 `ModuleNotFoundError`

#### 人格审批修复
- 传统审批路径（纯数字 ID）改为通过 `PersonaWebManager` 路由，解决跨线程调用导致的卡死
- 修复 `save_or_update_jargon` 参数顺序和类型错误

## [Next-2.0.0] - 2026-02-22

### 🎯 新功能

#### Prometheus 性能监控模块
- 新增 `services/monitoring/` 子包，提供统一性能监控基础设施
- **指标收集** (`metrics.py`)：基于 `prometheus_client` 的 14 个预定义指标（LLM 延迟/调用/错误、消息处理、缓存命中、系统 CPU/内存、Hook 耗时等）
- **异步装饰器** (`instrumentation.py`)：`@timed`、`@count_errors`、`timer` 上下文管理器，兼容 `prometheus-async`，缺失时自动回退纯 Python 实现
- **函数级监控** (`instrumentation.py`)：`@monitored` 装饰器记录每函数调用次数、错误数、延迟直方图，通过 `debug_mode` 开关控制，关闭时零开销
- **指标采集器** (`collector.py`)：后台周期采集系统资源（CPU/内存）和缓存命中率，写入 Prometheus 注册表
- **健康检查** (`health_checker.py`)：5 项子系统健康检查（CPU/内存/LLM/缓存/服务注册表），返回 healthy/degraded/unhealthy 状态
- **性能分析** (`profiler.py`)：按需 CPU 分析（yappi/cProfile）和内存分析（tracemalloc），支持启动/停止会话式操作
- **REST API** (`webui/blueprints/monitoring.py`)：6 个端点 — `/metrics`（Prometheus 文本格式）、`/metrics/json`、`/health`、`/functions`（函数级指标）、`/profile/start`、`/profile/<id>`
- 新增 `prometheus_client` 和 `prometheus-async` 依赖
- `ServiceFactory` 注册 `MetricCollector` 和 `HealthChecker`，`ServiceContainer` 自动初始化

#### 性能监控 WebUI 应用
- 新增 macOS 风格「性能监控」应用，包含 3 个 Tab 页
- **系统概览**：5 个健康状态卡片（CPU/内存/LLM/缓存/服务）+ 2 个 ECharts 仪表盘图表
- **函数性能**（默认 Tab）：`el-table` 可排序表格，**默认按平均耗时降序排列**，实时展示最慢函数；支持搜索过滤、错误率颜色标签
- **性能分析**：CPU/内存分析启停控制，结果以表格展示 top 函数/分配热点
- 每 10 秒自动刷新数据
- `debug_mode` 关闭时函数性能 Tab 显示引导提示

#### 数据库自动列迁移
- 新增启动时自动检测并添加缺失列的机制
- ORM 模型新增列后无需手动迁移，`create_all` + `inspect` 自动补全
- 为 `PersonaBackup` 添加 `group_id`、`persona_content`、`backup_time` 列

### ⚡ 性能优化

#### 数据库引擎
- SQLite 连接池从 `NullPool` 切换为 `StaticPool`，复用单连接消除逐查询开销
- 启用 `mmap_size=256MB` 加速读取

#### 缓存系统
- `CacheManager.general_cache` 从无界 `dict` 改为 `LRUCache(maxsize=5000)`，防止内存无限增长
- 新增逐缓存命中/未命中计数和 `get_hit_rates()` API，供监控仪表盘消费
- `MultidimensionalAnalyzer` 分析缓存从无界 `dict` 改为 `TTLCache`（情感 15min、风格 30min）
- 新增社交关系 O(1) 索引（`(from_user, to_user, relation_type)` 元组键）

#### 社交上下文注入
- 5 个独立上下文查询改为 `asyncio.gather` 并发执行，总延迟降低
- 缓存 TTL 从 60 秒提升至 300 秒，匹配社交数据低频变更特性
- 新增 `invalidate_user_cache()` 主动失效机制

#### LLM 适配器
- Provider 延迟初始化从一次性尝试改为 30 秒冷却间隔重试，应对启动时 Provider 未就绪场景

#### 响应多样性
- 新增 5 秒去重缓存，同一群组短时间窗口内的重复调用直接返回缓存结果

#### 学习流程
- 表达模式保存从逐条 `session.add()` + `commit` 改为 `add_all()` 批量写入
- `_execute_learning_batch` 和 `reinforcement_memory_replay` 用显式 `from_force_learning` / `from_learning_batch` 参数替代 `inspect.currentframe()` 栈帧遍历

#### 模块生命周期
- `V2LearningIntegration` 的 `start()`/`stop()` 从串行 await 改为 `asyncio.gather` 并发
- `LightRAGKnowledgeManager` 新增统计结果缓存（TTL 5min），避免重复 GraphML 解析

### 🔧 Bug 修复

#### ORM 迁移后遗留修复
- `ExpressionPattern` Facade 查询列名修正
- `SocialContextInjector` 适配新 Facade 返回格式
- `SocialFacade` 的 `from_user`/`to_user` 映射到 ORM 列名
- 社交用户统计查询补充 `sender_name` 字段
- `CompositePsychologicalState` 模型补充缺失列
- `get_recent_week_expression_patterns` 补充 `hours` 参数
- `DatabaseManager` 别名兼容旧代码
- 学习会话记录改为 upsert 避免重复插入
- `MemoryGraphManager` 处理 dict 类型消息

#### 业务逻辑修复
- `LightRAGKnowledgeManager`：embedding 结果转换为 numpy array，避免类型错误
- `LightRAGKnowledgeManager`：缺失 embedding provider 时添加守护检查
- 黑话学习：`generate_response` 替代不存在的 `generate` 方法
- 黑话挖掘：增强过滤条件提升挖掘质量
- 社交关系：插入前先 get-or-create `UserSocialProfile`，避免外键约束失败
- 人格备份：`auto_backup_enabled` 作为唯一备份开关
- 插件初始化：bootstrap 异常不再阻断 handler 绑定
- 状态迭代：组件列表用 `list()` 迭代替代 dict 迭代

### 🔇 日志优化
- LLM Hook 注入流程的 10 处 `logger.info` 降级为 `logger.debug`，减少正常运行时的日志噪音

### 🗑️ 移除
- 删除未使用的 `DataAnalyticsService`
- 移除 `plotly`、`matplotlib`、`seaborn`、`wordcloud` 及 3 个未使用依赖

---

## [Next-2.0.0-arch] - 2026-02-21

### 🏗️ 架构重构

#### 全量 ORM 迁移（消除所有硬编码 SQL）
- 将 7 个服务文件中残留的硬编码 raw SQL 全部迁移至 SQLAlchemy ORM
- `expression_pattern_learner`：`_apply_time_decay`、`_limit_max_expressions`、`get_expression_patterns` 改用 `ExpressionPatternORM` 模型
- `time_decay_manager`：完全重写，消除 f-string SQL 注入风险，用显式 ORM 模型处理器替代动态表名拼接，移除对不存在表的引用
- `enhanced_social_relation_manager`：4 个方法改用 `UserSocialProfile`、`UserSocialRelationComponent`、`SocialRelationHistory` 模型
- `intelligent_responder`：3 个方法改用 `FilteredMessage`、`RawMessage` 模型及 `func.count`/`func.avg` 聚合
- `multidimensional_analyzer`：2 个 GROUP BY/HAVING 查询改用 ORM `select().group_by().having()`
- `affection_manager`：3 层级联查询改用 `RawMessage`、`FilteredMessage`、`LearningBatch` 模型
- `dialog_analyzer`：`get_pending_style_reviews` 改用 `StyleLearningReview` 模型
- `progressive_learning`、`message_facade`、`webui/learning` 蓝图同步迁移

#### 遗留数据库层清理（-7600 行）
- 删除 `services/database/database_manager.py`（6035 行硬编码 SQL 单体）
- 删除 `core/database/` 下 5 个遗留后端文件：`backend_interface.py`、`sqlite_backend.py`、`mysql_backend.py`、`postgresql_backend.py`、`factory.py`（共 1530 行）
- DomainRouter 移除 `_legacy_db` 回退、`get_db_connection()`/`get_connection()` shim、`__getattr__` 安全网
- `core/database/__init__.py` 精简为仅导出 `DatabaseEngine`
- `services/database/__init__.py` 移除 `DatabaseManager` 导出

#### 未使用资源清理
- 删除 `web_res/static/MacOS-Web-UI/` 源码目录（已迁移至 `static/js/macos/` 和 `static/css/macos/`）

#### 服务层重组
- 将 `services/` 下 51 个平铺文件重组为 14 个领域子包，提升内聚性和可维护性
- 每个子包职责明确：`learning/`、`social/`、`jargon/`、`persona/`、`expression/`、`affection/`、`psychological/`、`reinforcement/`、`message/` 等

#### 主模块瘦身
- 将 `main.py` 业务逻辑提取至独立生命周期模块（`initializer`、`event_handler`、`learning_scheduler` 等）
- 代码量从 2518 行精简至 207 行（减少 92%）

#### 数据库单体拆分
- 将 4308 行的 `SQLAlchemyDatabaseManager` 重写为约 800 行的薄路由层（DomainRouter）
- 引入 `BaseFacade` 基类和 11 个领域 Facade，实现关注点分离
- 所有 62 个消费者方法显式路由到对应 Facade，消除隐式回退

#### 领域 Facade 清单
| Facade | 职责 | 方法数 |
|--------|------|--------|
| `MessageFacade` | 消息存储、查询、统计 | 17 |
| `LearningFacade` | 学习记录、审查、批次、风格学习 | 29 |
| `JargonFacade` | 黑话 CRUD、搜索、统计、全局同步 | 14 |
| `SocialFacade` | 社交关系、用户画像、偏好 | 9 |
| `PersonaFacade` | 人格备份、恢复、更新历史 | 4 |
| `AffectionFacade` | 好感度、Bot 情绪状态 | 6 |
| `PsychologicalFacade` | 情绪画像 | 2 |
| `ExpressionFacade` | 表达模式、风格画像 | 8 |
| `ReinforcementFacade` | 强化学习、人格融合、策略优化 | 6 |
| `MetricsFacade` | 跨域统计聚合 | 3 |
| `AdminFacade` | 数据清理与导出 | 2 |

#### Repository 层扩展
- 新增 10 个类型化 Repository 类，总数从 29 增至 39
- 新增：`RawMessageRepository`、`FilteredMessageRepository`、`BotMessageRepository`、`UserProfileRepository`、`UserPreferencesRepository`、`EmotionProfileRepository`、`StyleProfileRepository`、`BotMoodRepository`、`PersonaBackupRepository`、`KnowledgeGraphRepository`

### 🔧 重构

#### PluginConfig 迁移
- 从 `dataclass` 迁移至 pydantic `BaseModel`
- 采用 `ConfigDict(extra="ignore", populate_by_name=True)` 实现健壮验证和未知字段容忍

#### 服务缓存优化
- 新增 `@cached_service` 装饰器，消除冗余服务实例化
- 替换手工单例模式，减少样板代码

#### 数据库连接清理
- 移除旧版 `DatabaseConnectionPool`，改用 SQLAlchemy 异步引擎内置连接池管理
- 移除未使用的 `EventBus`、`EventType`、`EventManager` 等事件基础设施

### ⚡ 性能优化

#### LLM 缓存命中率提升
- 上下文注入从 `system_prompt` 拼接改为 AstrBot 框架 `extra_user_content_parts` API
- 动态上下文（社交关系、黑话、多样性、V2 学习）作为额外内容块附加在用户消息之后，不再修改系统提示词
- **system_prompt 保持稳定不变**，最大化 LLM API 前缀缓存（prefix caching）命中率，显著降低 token 消耗和响应延迟
- 旧版 AstrBot 自动回退到 system_prompt 注入（附带缓存命中率下降警告）

#### 上下文检索并行化
- LLM Hook 的 4 个上下文提供者（社交、V2 学习、多样性、黑话）通过 `asyncio.gather` 并行执行
- Hook 总延迟降低约 60-70%（从串行累加改为取最慢单项）
- 每个提供者独立计时，便于识别性能瓶颈

#### 服务实例化缓存
- 29 个服务方法通过 `@cached_service` 装饰器缓存，避免重复创建服务实例
- `ServiceFactory` 和 `ComponentFactory` 共享同一缓存字典，跨工厂复用

#### 数据处理流水线优化
- 消息批量写入改为 `asyncio.gather` 并发插入
- 渐进式学习中消息筛选与人格检索并行执行
- 强化学习与风格分析并行执行
- DomainRouter 显式方法路由消除 `__getattr__` 运行时属性查找开销

### 📊 统计
- **净代码减少**：约 21,700 行（ORM 迁移 + 遗留层删除 + 未使用资源清理）
- **遗留 SQL 层**：6035 + 1530 = 7565 行硬编码 SQL 代码删除
- **ORM 迁移**：7 个服务文件、约 800 行 raw SQL 替换为类型安全的 ORM 查询
- **安全修复**：`time_decay_manager` f-string SQL 注入漏洞已消除
- **新增文件**：11 个 Facade + 10 个 Repository + 1 个 BaseFacade = 22 个文件
- **`SQLAlchemyDatabaseManager`**：4308 行 → ~777 行（减少 82%），零遗留回退
- **变更文件**：51+ 个服务文件重组、`main.py` 重构、数据库层完全重写

---

## [Next-1.2.9] - 2026-02-19

### 🔧 Bug 修复

#### 多配置文件人格加载失败
- `PersonaManagerService` 调用 `get_default_persona_v3()` 未传入 `umo` 参数，导致始终返回 default 配置的人格
- 新增 `_resolve_umo()` 方法和 `group_id_to_unified_origin` 映射，正确解析当前活跃配置
- `main.py` 将映射表引用传递给 `PersonaManagerService`
- `compatibility_extensions.py` 透传 `group_id` 参数

#### WebUI 人格不随配置切换更新
- `PersonaWebManager.get_default_persona_for_web()` 硬编码 `get_default_persona_v3()` 无 UMO，切换配置后仍显示旧人格
- 改为从 `group_id_to_unified_origin` 映射中获取 UMO，加载当前活跃配置的人格
- 同步修复 `dependencies.py` 和 `webui_legacy.py` 的映射注入

#### PersonaWebManager 跨线程 DB 访问
- WebUI 运行在守护线程（独立事件循环），直接调用框架 PersonaManager 的异步 DB 方法会失败
- 新增 `_run_on_main_loop()` 将协程调度到主事件循环执行
- 缓存优先从 PersonaManager 内存列表同步（无需跨线程 DB 调用）

#### WebUI 人格详情查询错误
- `PersonaService` 使用了插件的 `PersonaManagerService` 而非框架的 `PersonaManager`，导致 `get_persona` 方法不存在
- 改为使用 `container.astrbot_persona_manager`

#### 框架移除 `curr_personality` 属性
- AstrBot 框架已完全移除 `provider.curr_personality`，5 个文件共约 40 处引用报 `AttributeError`
- 全部改为通过 `context.persona_manager` API 访问人格

#### `session_updates` 初始化不可达
- `TemporaryPersonaUpdater.session_updates` 初始化代码位于 `return` 语句之后，永远不会执行
- 移至 `__init__` 方法

### 📝 其他

- `memory_graph_manager` 和 `knowledge_graph_manager` 的 `db_manager` 空值检查日志从 WARNING 降级为 DEBUG
- 版本号更新至 Next-1.2.9

---

## [Next-1.2.8] - 2026-02-19

### 🔧 Bug 修复

#### WebUI 服务器端口占用
- 将 WebUI 服务器从 `asyncio.create_task` 改为独立守护线程模式运行 Hypercorn
- 采用旧版经过验证的线程方案，确保 Windows/macOS/CentOS/Ubuntu 等系统上重启时端口可靠释放
- 使用 `SecureConfig` 创建带 `SO_REUSEADDR` + `SO_REUSEPORT` + `set_inheritable(False)` 的 socket
- 保留跨平台端口清理（Windows `taskkill` / Linux `lsof` + `kill -9`）

#### 单例重启问题
- 插件 `terminate()` 时重置 `MemoryGraphManager` 单例状态，防止重启后使用失效的 LLM 适配器
- `Server.stop()` 重置单例状态，确保重新初始化

#### WebUI 学习按钮异常
- 修复 `trigger_learning` 方法不存在的错误，改为正确的 `start_learning` 方法

#### MemoryGraphManager 空指针
- 为 `llm_adapter` 增加二次空值检查，防止并发场景下 `generate_response` 调用失败

### 📝 其他

- README（中英文）重写为卖点导向，突出功能价值，移除技术实现细节
- `persona_web_manager` 常规日志从 INFO 降级为 DEBUG，减少日志噪音
- 版本号更新至 Next-1.2.8

---

## [Next-1.2.5] - 2026-02-19

### 🎯 新功能

#### MacOS-Web-UI 桌面框架迁移
- 前端从 ModderUI 整体重写为 macOS 风格桌面模拟器
- 每个管理页面变为独立 macOS「应用窗口」，支持拖拽、缩放、最小化、最大化、层叠
- 基于 Vue 3 + Element Plus + Vuex 4 自托管加载（无 Node.js 构建步骤）
- 9 个业务应用：仪表盘、系统设置、学习状态、人格审查、人格管理、对话风格、社交关系、黑话学习、Bug反馈
- macOS 风格 Dock 栏、启动台、菜单栏、启动动画、登录界面

#### 状态栏实时指标
- 菜单栏实时显示消息总数和学习效率
- 每 30 秒自动刷新

#### 人格审查服务端分页
- 后端接受 `limit`/`offset` 参数，返回分页数据和 `total` 总数
- 前端仅加载当前页数据，翻页时按需加载
- 消除一次性加载全部记录的性能问题

#### 多配置人格支持
- 支持多份人格配置并行管理，可选自动应用
- 审批流程和批量审查接口中集成自动应用逻辑

### 🔧 Bug 修复

#### 前端运行时错误
- 修复 `styleProgress.map is not a function`：SQLAlchemy `get_style_progress_data()` 错误返回 Dict 而非 List，重写为通过 ORM 查询 `learning_batches` 表
- 修复 `id.substring is not a function`：`shortId()`、`escapeHtml()`、`truncateText()`、`getContentPreview()`、`getProposedPreviewHtml()` 统一增加 `String()` 类型转换
- 修复 `SocialRelationAnalyzer.analyze_group_relations` 方法名错误，改为 `analyze_group_social_relations`
- 修复 `get_jargon_statistics()` 传入无效 `chat_id` 参数
- 在 StyleLearning.js 和 Dashboard.js 中增加 `Array.isArray()` 防御检查

#### 后端与数据库
- 解决跨线程数据库访问时的 asyncio 事件循环冲突
- 处理 MySQL Boolean 列类型和默认值兼容问题
- 将 `kg_relations` VARCHAR 缩短至 191 以适配 MySQL utf8mb4 索引限制
- WebUI 数据库方法委托到 ORM 版本
- 修复知识图谱、记忆图谱、WebUI 服务器初始化错误
- 所有入口路由统一指向 `macos.html`

#### WebUI 界面修复
- 修复登录卡片大小和布局溢出
- 修复人格审查、风格学习、社交关系数据获取
- 修复深色模式切换、壁纸上传、Bug反馈图标
- 全局替换 Apple 图标为项目 Logo
- 跳过启动动画直接进入登录页
- Dock 添加计算器、修复启动台图标

### 📱 移动端适配
- Dock 图标增大（768px 下 40px，480px 下 36px）
- 关闭/最小化/最大化按钮增大（768px 下 18px，480px 下 16px）
- 菜单栏和标题栏高度增加，改善触控体验
- 桌面和启动台改为单击打开应用（原为双击）

### 🔧 重构
- WebUI 中全部 legacy raw SQL 替换为 ORM 查询
- 新增强化学习和 ML 分析器的 ORM 方法
- 实现基于 ORM 的黑话 CRUD 方法
- Repository 层 dict/list 自动 JSON 序列化
- WebUI 蓝图拆分为模块化包（原为单体 webui.py）
- ModderUI CSS 框架（iOS 液态玻璃主题，迁移过渡阶段）

### 📝 其他
- 版本号更新至 Next-1.2.5
- 移除废弃的注册装饰器（@SXP-Simon）
- CI 提交信息长度限制提升至 128 字符

---

## [Next-1.2.0] - 2026-02-18

### 🔥 关键修复

#### WebUI 跨线程数据库访问崩溃 (Critical)
- **根因**：WebUI 运行在独立线程的独立事件循环中，调用 legacy `get_db_connection()` 时触发 `RuntimeError: Task got Future attached to a different loop`
- **修复**：为 `DatabaseEngine` 实现按事件循环隔离的引擎池，非主线程自动创建独立 SQLAlchemy 引擎（NullPool），WebUI 的所有数据库操作改用 ORM

#### 强化学习保存 TypeError (Critical)
- **根因**：ORM Repository 层将 dict/list 直接赋给 Text 列，触发 `TypeError: dict can not be used as parameter`
- **修复**：在 `ReinforcementLearningRepository`、`PersonaFusionRepository`、`StrategyOptimizationRepository` 中添加 `json.dumps()` 序列化

#### 黑话学习无法保存数据
- **根因**：`insert_jargon`/`update_jargon`/`get_jargon` 未在 `SQLAlchemyDatabaseManager` 中实现，通过 `__getattr__` 委托给 legacy 代码，datetime 对象与 BigInteger 列类型不兼容导致静默失败
- **修复**：在 `SQLAlchemyDatabaseManager` 中实现 ORM 版本的三个黑话 CRUD 方法，自动处理时间戳类型转换

### 🔧 重构

#### WebUI 全面 ORM 迁移
- 替换 `webui.py` 中全部 10 处 `get_db_connection()` 原始 SQL 为 ORM 查询
- 涉及路由：`relearn_all`、`get_groups_info`、`analyze_all_groups`、`style_learning_all`、`expression_patterns`、`clear_group_social_relations`、`toggle_jargon_global` 等

#### ML 分析器 ORM 迁移
- 替换 `ml_analyzer.py` 中 3 处 `get_db_connection()` 为 ORM 查询
- `_get_user_messages`、`_get_recent_group_messages`、`_get_most_active_users` 改用 `RawMessage` ORM 模型

#### 强化学习方法 ORM 实现
- 在 `SQLAlchemyDatabaseManager` 新增 10 个 ORM 方法，拦截原本会委托给 legacy 的调用
- 包括：`get_learning_history_for_reinforcement`、`save_reinforcement_learning_result`、`get_persona_fusion_history`、`save_persona_fusion_result`、`get_learning_performance_history`、`save_learning_performance_record`、`save_strategy_optimization_result`、`get_messages_for_replay`、`get_message_statistics`

### 📝 其他
- 新增 `CONTRIBUTING.md`，规范 Conventional Commits 提交格式
- 新增 PR 提交信息 lint CI
- 登录界面适配移动端（@Radiant303）
- 精简 metadata.yaml 描述
- 更新版本号至 Next-1.2.0

### 📊 统计
- **变更文件**：main.py、webui.py、ml_analyzer.py、sqlalchemy_database_manager.py、reinforcement_repository.py、engine.py
- **新增约 500 行 ORM 代码**，替代 legacy raw SQL 调用

---

## [Next-1.1.9] - 2026-02-17

### 🔥 关键修复

#### SQLite 模式完全不可用 (Critical)
- **根因**：`_check_and_migrate_database()` 在首次启动时对不存在的数据库执行迁移，导致 `on_load()` 崩溃，`db_manager.start()` 永远不会执行
- **表现**：所有数据库操作报错 `数据库管理器未启动，engine不存在`
- **修复**：彻底移除数据库迁移系统，表结构由 SQLAlchemy ORM `Base.metadata.create_all` 幂等创建

#### 群聊限制不生效 (#28)
- **根因**：`_get_active_groups()` 查询所有群组时未应用 `target_qq_list` 白名单和 `target_blacklist` 黑名单
- **修复**：为 `QQFilter` 新增 `get_allowed_group_ids()` / `get_blocked_group_ids()` 方法，在三级渐进查询（24h → 7d → 全量）中统一应用 `.in_()` / `.notin_()` 过滤

#### 命令报错 (#24)
- **根因**：`/persona_info` 等命令引用了不存在的方法 `PersonaUpdater.format_current_persona_display`
- **修复**：移除 11 个已废弃命令，保留 6 个核心命令

#### 启动竞态条件
- 为 `on_message()` 添加数据库就绪检查，在 `on_load()` 完成前跳过消息处理，防止 "engine不存在" 错误

#### LLM 空响应崩溃
- `prompt_sanitizer.sanitize_response()` 在 LLM 返回 `None` 时触发 `TypeError`，已添加空值保护

### 🗑️ 移除

#### 数据库迁移系统 (完整移除)
- 删除 `utils/migration_tool.py`（v1 迁移工具）
- 删除 `utils/migration_tool_v2.py`（SmartDatabaseMigrator）
- 删除 `test_migration_quick.py`（迁移测试）
- 移除 `engine.py` 中的 `migrate_schema()`、`_migrate_mysql()`、`_migrate_sqlite()`
- 移除 `sqlite_backend.py`、`mysql_backend.py` 中的迁移调用
- 移除 `main.py` 中的 `_check_and_migrate_database()`、`_get_database_url()`、`_mask_url()`

#### 废弃命令 (11 个)
- `clear_data`、`export_data`、`analytics_report`
- `persona_switch`、`persona_info`、`temp_persona`
- `apply_persona_updates`、`switch_persona_update_mode`
- `clean_duplicate_content`、`migrate_database`、`db_status`

### ✅ 保留命令 (6 个)
- `learning_status`、`start_learning`、`stop_learning`
- `force_learning`、`affection_status`、`set_mood`

### 📝 其他
- 更新 README 标题和版本徽章至 Next-1.1.9
- 更新 `.gitignore` 排除导出目录

### 🤝 致谢
- 感谢 @NieiR 和 @sdfsfsk 在早期版本中的社区贡献

### 📊 统计
- **净减少约 2600 行代码**，删除 3 个文件
- **变更文件**：main.py、engine.py、factory.py、sqlite_backend.py、mysql_backend.py、prompt_sanitizer.py

---

## [Next-1.1.5] - 2026-01-17

### 🎯 新功能

#### 目标驱动对话系统
- **38种预设对话目标类型**，涵盖情感支持、知识问答、日常对话等8大类场景
- **智能目标识别与切换**，自动分析用户意图并调整对话策略
- **动态阶段规划**，根据对话进展自动调整互动流程
- **会话隔离机制**，基于 `MD5(group_id + user_id + date)` 实现24小时独立会话
- **RESTful API接口**，提供对话目标管理的编程接口

详细说明：
- 预设对话目标类型包括：情感支持（安慰、共情、鼓励等）、知识交流（答疑、科普、推荐等）、日常互动（闲聊、玩笑、吐槽等）
  更多类型交由LLM自主创建
- 拆解对话目标为阶段性目标，引导聊天对话朝目标靠近
- 自动检测对话主题变化和阶段完成信号，智能切换目标
- 集成到主消息流程，通过社交上下文注入器自动增强对话上下文

#### Guardrails-AI 集成
- **Pydantic模型验证**，为 LLM 输出提供类型安全保障
- **GoalAnalysisResult 模型**，验证对话目标分析结果（目标类型、话题、置信度）
- **ConversationIntentAnalysis 模型**，验证对话意图分析（目标切换、阶段完成、用户参与度等9个字段）
- **自动类型转换**，兼容 guardrails-ai 返回的多种数据类型（dict/Pydantic实例）
- **增强错误诊断**，详细的验证失败日志和响应预览

### 🔧 重要修复

#### LLM适配器延迟初始化
- **非阻塞式加载**：插件加载时 Provider 未就绪不再抛出异常
- **延迟初始化机制**：首次 LLM 调用时自动尝试初始化 Provider
- **优雅降级**：Provider 配置失败时只记录 WARNING，不影响插件其他功能
- 修复了 "创建框架LLM适配器失败：无法配置任何LLM提供商" 错误

#### 字符串索引越界修复
- 修复 `prompt_sanitizer.py` 中 LCS 算法的索引错误
- 添加空字符串检查和实际长度重新计算
- 解决了 `string index out of range` 崩溃问题

#### Pydantic 类型错误修复
- 修复 `'dict' object has no attribute 'goal_type'` 错误
- 在 `parse_json_direct`、`parse_goal_analysis`、`parse_intent_analysis` 中添加类型检查
- 自动将 dict 转换为 Pydantic 模型实例

#### 参数传递修复
- 修复 `goal_manager` 未传递到 `SocialContextInjector` 的问题
- 确保对话目标上下文能正确注入到 LLM 请求中

### 📝 文档更新

- **README.md 完整重构**（+175行）
  - 添加目标驱动对话系统详细说明
  - 38种对话目标类型列表和示例
  - 工作流程图和API端点文档
  - 配置项说明（Goal_Driven_Chat_Settings）
- **GitHub 项目描述优化**，突出目标驱动、俚语理解、社交关系管理等核心功能

### 🐛 Bug修复与优化

- **异常处理增强**：为对话目标管理器的3个 LLM 调用方法添加独立 try-except 块
- **日志优化**：关键步骤从 DEBUG 提升到 INFO 级别，添加对话目标上下文注入验证日志
- **JSON 解析改进**：添加空响应检查、响应长度记录、失败时显示前200字符预览
- **配置加载修复**：正确加载 `Goal_Driven_Chat_Settings` 到 `PluginConfig`
- **Guardrails 参数修复**：移除 `validate_and_clean_json()` 的错误 `fallback` 参数

### 🔨 技术改进

- **模型策略**：对话目标分析统一使用提炼（refine）模型，提升准确性
- **类型安全**：全面采用 Pydantic 验证替代简单 JSON 清洗
- **诊断能力**：添加目标驱动对话系统初始化诊断日志
- **代码质量**：改进错误处理、日志记录、参数验证

### 📊 统计

- **18个提交**，涵盖新功能开发、Bug修复、文档更新
- **核心文件变更**：
  - 新增 `services/conversation_goal_manager.py`（对话目标管理器）
  - 新增 `repositories/conversation_goal_repository.py`（数据访问层）
  - 增强 `utils/guardrails_manager.py`（Pydantic模型集成）
  - 优化 `core/factory.py`（延迟初始化）
  - 优化 `core/framework_llm_adapter.py`（重试机制）

---

## [Previous Versions]

更早版本的更新日志请参考 Git 历史记录。
