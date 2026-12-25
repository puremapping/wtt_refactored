# Implementation Plan: 在线多源搜索与真实来源接入

**Branch**: `parent/dialogue-guidance-eval`（规格目录 `008-source-search`；本次未创建独立 Git 分支，`.specify/extensions.yml` 无分支钩子） | **Date**: 2026-12-25 | **Spec**: [spec.md](./spec.md)

> 生成说明：orchestrator 的 shell 白名单不能运行 `.specify/scripts/powershell/setup-plan.ps1`/模板解析脚本，路径与分支按 `.specify/feature.json`、git 与 speckit 约定手动解析；`.specify/extensions.yml` 不存在（无 before/after 钩子或扩展/预设层），章节结构对齐已通过验收的 `specs/007-source-evidence/plan.md`。本文件与 research/data-model/contracts/quickstart 是 `/speckit.plan` Phase 0/1 设计产物，**尚未实现、未跑测试**；`tasks.md` 待 `/speckit.tasks`，implement 仍需任务书人工批准启动门。
>
> **2026-12-25 修订（用户选 B）**：在原「面板手动搜索」方案上并入 **US4「对话助手按需自动联网搜索」**（FR-014–017 / SC-007），复用既有对话工具调用机制，`/api/chat` 9 字段不变、不新增第三次模型调用。改动点：`tools.py`（+1 工具）、`policies.py`（白名单加分支）、`orchestrator.py`（传工具开关）、`routers/chat.py`（执行工具 + 预算）、`app.js`（两份各 1 行事件派发）、`evidence.js`（监听事件并拉取缓存结果）、新测试 `tests/test_web_search_chat_tool.py`。

## Summary

在 007（证据模型/交叉验证/来源面板，提交 `fd29dea`）基础上，交付 G2 的「**在线多源搜索与真实来源接入**」：
1. **搜索底座**：按需实时调用 **Tavily**（适配器可替换）→ 9 键真实来源引用（标题、真实 http(s) URL、摘要、站点名、可选发布时间、**本次检索时间**、公开规则的可信度分级与依据、确定性规则命中的客观结论）→ 进程内 **短 TTL 缓存**（默认 6h）+ 强制刷新 + 失败不缓存 → 展示在对话页既有「来源与交叉验证」面板的联网查询区；可把可明确判定的来源**显式保存**为 007 证据（`source_kind="web"`「在线检索」、`is_demo=false`），与库内官方/人工/演示来源一起进入 007 交叉验证（客观冲突双方全保留）。
2. **对话助手自动搜索（B 并入）**：在现有对话工具机制里新增可选 `web_search` 工具；仅当搜索服务可用时向模型提供；服务端闸门校验「时效意图关键词 + `query` 合法性 + 每轮 ≤1 次 + 每会话/每用户每日预算」后执行搜索（复用同一 `search_with_cache`）；**不加第三次 LLM 调用**——结果由服务端在回复后执行并写入缓存，`/api/chat` 既有 9 字段不变（`tool_calls` 既有字段含 `web_search` 项），前端由 `evidence.js` 监听聊天结果事件后以同一 query 拉取搜索接口（命中缓存、不重复计费）展示来源与「保存」入口；模型未写正文时确定性兜底话术指引用来源区。

关键设计（详见 [research.md](./research.md) R1–R7）：
- **不腐烂**：按需实时 + 短 TTL 缓存（默认 6h，`WEB_SEARCH_CACHE_TTL_SECONDS`）+ 刷新强制重搜；响应必带 `from_cache/retrieved_at/expires_at`；失败不缓存。
- **不硬爬**：只用搜索 API 返回的标题/链接/摘要/发布时间；不抓整页全文、不绕验证页/登录墙、不批量定时采集。
- **代码负责约束**：可信度分级、URL 白名单、去重、上限、客观结论规则（仅 `ticket_free` 与 `level`，歧义不判）、工具意图关键词、预算闸门全部确定性代码；默认零 LLM 判定/总结，不新增模型调用。
- **密钥零泄漏**：`TAVILY_API_KEY` 仅环境读取，缺失不阻塞启动并走 `not_configured` 降级；不进响应/日志/异常/前端/仓库。
- **最小 additive 契约**：不建新表（复用 `evidence_records`）；`SOURCE_KINDS` 加 `web`；`routers/evidence.py` 追加 `GET /api/evidence/search` + `POST /api/evidence/online-import`（OpenAPI baseline 仅加两条路径）；`/api/chat` 9 字段与推荐/行程/引导算法不变；7 入口不变。

## Technical Context

**Language/Version**: Python >=3.13；前端既有 Vite 多页 + 原生 ES Module JS / 模板回落普通脚本，无新框架。

**Primary Dependencies**: 既有 FastAPI、`httpx`（项目已依赖，`import_chengdu.py` 在用，用于调 Tavily REST API）、pytest、Node `node --test`；**无新增第三方依赖**。

**Storage**: **不新增表/迁移**。在线来源保存复用 007 `evidence_records`（`source_kind="web"`）；搜索缓存与对话搜索预算计数为**进程内内存 dict + 线程锁**（单进程同源部署，重启清空可接受）。测试全走 `tests/conftest.py` 临时库。

**Testing**: 新增后端离线 pytest（mock provider / `httpx.MockTransport` + 注入假时钟 + `tmp_db` + TestClient + 假 LLM），前端新增 `web/tests/evidence-search.test.js`（Node 纯函数）与 `tests/test_source_search_frontend.py`；新增 `tests/test_web_search_chat_tool.py` 覆盖对话工具闸门/预算/兜底/回归。既有测试文件不改（已核对：`test_evidence_model.py:318` 非法枚举用 `weird_kind`，加 `web` 不影响；`test_evidence_api.py:217-228` paths 集合比较两端同步新增后仍相等；默认无 `TAVILY_API_KEY` 时 `get_tools` 返回与原来完全一致，既有编排/引导/模拟测试行为零变化）。默认零真实网络、零真实 Key 依赖、零真实 LLM。

**Target Platform**: 本地单进程同源 Web 应用；在线搜索由服务端按需调用 Tavily 公共 REST API（联网仅真实使用时发生）。

**Performance Goals**: 搜索 API 超时默认 10s、失败重试最多 1 次；缓存命中 <1ms；结果上限默认 5（1–10）；单次查询上游调用 1 次（`include_answer=false`、`search_depth="basic"`，1 credit/次）；对话工具调用每轮最多 1 次搜索。

**Constraints**:

- **合规与不腐烂**：按需查询 + 短 TTL 缓存 + 强制刷新；不抓整页全文、不绕验证页/登录墙、不做批量/定时抓取、不写平台爬虫/逆向 MCP。
- **密钥安全**：`TAVILY_API_KEY` 仅环境变量读取；未配置不阻塞启动；响应/错误/日志/测试输出不得出现 Key 原文。
- **代码负责约束**：可信度/URL/去重/上限/规则判定/意图关键词/预算闸门全确定性；默认不新增 LLM 调用（包括对话工具轮次也不加第三次模型调用）；规则歧义宁可不判。
- **冲突保留**：在线来源入库后进入 007 交叉验证；可信度只影响标签/排序，不删冲突任一方；`citations` 全量保留。
- **对话契约**：`/api/chat` 既有 9 字段集合不变；既有两次模型调用架构不变；数据边界（不支持城市）同样过滤 `web_search`；机构接管判定不变；引导策略/模拟 harness 既有行为不回归；`/api/recommend`/`/api/itinerary` 零变化；7 入口与 `assets/` 不变；OpenAPI baseline 仅 additive 新增 2 条路径。
- **默认离线**：测试与未配置 Key 场景零真实网络；真实 Tavily 联调单独审批（≤3 次调用）并做密钥零泄漏扫描；`data/wtt.db` 测试前后不存在或字节不变。

**Scale/Scope**: 新增 `app/services/web_search.py`（搜索适配/缓存/分级/规则/入库/预算/工具闸门辅助）；修改 `app/core/config.py`（配置常量）、`app/services/evidence.py`（`SOURCE_KINDS` 加 `web` 1 行）、`app/routers/evidence.py`（追加 2 路由 + 限流）、`app/services/tools.py`（+1 工具 + `get_tools` 可选参数）、`app/services/conversation/policies.py`（`_sanitize_tool_calls` 加 `web_search` 分支与 `_is_time_sensitive_intent`、`_fallback_reply` 分支）、`app/services/conversation/orchestrator.py`（传 `allow_web_search`、边界过滤）、`app/routers/chat.py`（执行 `web_search` + 预算）、两份 `evidence.js/css`（联网区）、两份 `app.js`（各 1 行事件派发）、`.env.example`、`docs/design/DESIGN-source-search.md`、`docs/README.md`、`docs/decisions.md`；新增 4 个后端测试文件 + 1 个 node 测试 + 1 个前端静态契约测试；OpenAPI baseline 仅加 2 条路径。

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

- **I. 业务规则内聚，入口只做编排**：PASS。搜索/缓存/分级/规则/预算/证据转换全在 `app/services/web_search.py`；`routers/evidence.py` 与 `routers/chat.py` 只做参数校验、限流、调服务、组响应；`policies.py`/`orchestrator.py` 只做工具白名单判定与传开关；前端只渲染服务端结果。
- **II. 模型负责表达，代码负责约束**：PASS。可信度/规则/意图关键词/预算闸门/URL 白名单全部代码硬执行；模型只能提议 `web_search(query)`，是否执行、调几次、花多少由服务端决定；不新增第三次模型调用；不让模型编来源。
- **III. 隔离与隐私默认安全**：PASS。Key 只从环境读取、不入日志/响应/错误；不落用户数据、不写行为事件原文；写入仅限共享公开证据表 `evidence_records`（`source_kind="web"`、`is_demo=false`），服务端重算结论字段不采信客户端；联网入口限流（复用 `SlidingWindowLimiter`），对话工具受每轮/每会话/每用户每日预算约束；不把搜索摘要写进公开画像。
- **IV. 契约先行，写域互斥，离线可验**：PASS。K1–K8 契约先冻结；OpenAPI baseline 仅有意 additive 两条路径；`/api/chat` 9 字段与既有两次调用不变、默认无 Key 时工具集与旧行为完全一致；共享文件（`evidence.py`、`routers/evidence.py`、`routers/chat.py`、`orchestrator.py`、`policies.py`、`tools.py`、`config.py`、两份 `evidence.js`、两份 `app.js`）均单一写者顺序改；默认离线 mock。
- **V. 共享内核克制，实验提取转正**：PASS。不改 `wtt_core/`；不搬 `experiments/`；搜索适配器是 app 层服务；Tavily 真实返回结构在真实联调任务中实测并如实记录。

**Post-Design Re-check**：Phase 1 完成后复核仍全部 PASS；新增 2 个端点 + 1 个对话工具的必要性与被否方案见 research R1/R5/R7 与 Complexity Tracking。

## Project Structure

### Documentation (this feature)

```text
specs/008-source-search/
├── spec.md                                  # 已生成（含 US4/FR-014–017/SC-007）
├── checklists/requirements.md              # 规格质量清单（16/16）
├── plan.md                                  # 本文件（含 B 并入修订）
├── research.md                              # Phase 0：R1–R7
├── data-model.md                            # Phase 1：字段/规则/缓存/端点/预算闸门/字段约束索引
├── quickstart.md                            # Phase 1：离线验收与端到端剧本
├── contracts/
│   └── evidence-search-contracts.md         # K1–K8 契约
└── tasks.md                                 # 待 /speckit.tasks；implement 启动门后写 dispatches/
```

### Source Code (repository root)

```text
app/
├── core/config.py                           # additive：TAVILY_API_KEY / TAVILY_BASE_URL / WEB_SEARCH_* / 对话预算配置
├── services/
│   ├── web_search.py                        # 新增：Tavily 适配器、规范化、可信度、规则、内存 TTL 缓存、在线证据转换、对话预算、工具闸门
│   ├── evidence.py                          # additive 1 行：SOURCE_KINDS 加 "web": "在线检索"
│   ├── tools.py                             # additive：web_search 工具定义 + get_tools(has_itinerary, allow_web_search=False)
│   └── conversation/
│       ├── policies.py                      # additive：_is_time_sensitive_intent + _sanitize_tool_calls 的 web_search 分支 + _fallback_reply 分支
│       └── orchestrator.py                  # additive：传 allow_web_search；blocked 分支同样过滤 web_search
├── routers/
│   ├── evidence.py                          # additive：GET /api/evidence/search、POST /api/evidence/online-import + 限流
│   └── chat.py                              # additive：执行 web_search（预算闸门 + 缓存优先），9 字段不变
.env.example                                 # additive：TAVILY_API_KEY / WEB_SEARCH_* 注释示例
docs/design/DESIGN-source-search.md          # 新增规范
docs/README.md / docs/decisions.md           # +1 行登记 / 追加 D-012

web/src/evidence.js, evidence.css            # additive：联网查询区 + 导出纯函数 + 监听聊天事件
app/static/evidence.js, evidence.css         # additive：IIFE 同步
web/src/app.js, app/static/app.js            # additive 各 1 行：派发 wtt:chat-result 事件（不改渲染/流程）

tests/
├── test_web_search.py                       # 新增：规范化/可信度/规则/缓存/降级/重试/密钥/证据转换/预算
├── test_web_search_api.py                   # 新增：search/online-import 端点/400/429/降级/OpenAPI additive/契约
├── test_web_search_chat_tool.py             # 新增：对话工具闸门/意图/预算/执行/兜底/边界/引导与接管兼容/9 字段不变
├── test_source_search_frontend.py           # 新增：双路径 JS 新函数与端点、app.js 仅事件行、7 入口未改
web/tests/evidence-search.test.js            # 新增 node --test
tests/baseline/openapi-baseline.json         # 有意 additive：仅 +2 路径
```

**Structure Decision**：搜索/规则/预算逻辑集中在 `app/services/web_search.py`；对话接入只做最小 additive（工具定义 1 项、白名单 1 分支、编排传 1 个布尔、router 执行 1 分支、app.js 各 1 行事件派发），不触碰 004 引导算法/005 纠正/推荐/行程；前端沿用 007 双路径 `evidence.js/css` 模块。

## Foundational Contract Freeze（并行前置）

1. **K1 搜索适配与规范化**：Tavily `POST {TAVILY_BASE_URL}/search`（`Authorization: Bearer <key>`；`search_depth="basic"`、`include_answer=false`、`include_raw_content=false`）；`OnlineCitation` 固定 **9 键**；URL 仅 http(s)、去重、上限 `max_results`（默认 5，1–10）；`snippet≤300`、`title≤200`。
2. **K2 可信度与规则**：gov 域名→`high`；AI 生成标识或 `LOW_QUALITY_DOMAINS`→`low`；其余 `medium`；规则仅 `ticket_free`（免费/收费，歧义不判）与 `level`（唯一 1A–5A）。
3. **K3 缓存与刷新**：内存键 `(query.strip(), max_results)`；TTL `WEB_SEARCH_CACHE_TTL_SECONDS`（21600）；`refresh=1` 强制重搜；失败不缓存；响应 7 键含 `from_cache/retrieved_at/expires_at`。
4. **K4 降级与安全**：`degraded.code` 5 值（`not_configured/timeout/rate_limited/upstream_error/invalid_response`）；中文固定 message 无上游原文/无 Key；未配置 Key 零网络；参数非法 400；限流 429。
5. **K5 在线证据保存**：`POST /api/evidence/online-import` 只采信 6 个输入键，服务端重算 credibility/rule_matches；生成 `source_kind="web"`、`is_demo=false`、`evidence_type="objective"` 证据项经 `import_evidence_batch` 原子 upsert；结果 7 键（`count==inserted+updated+unchanged`，`skipped_unmatched`）。
6. **K6 前端联网区**：`#source-evidence-panel` 顶部联网子区；导出 `credibilityLabel/renderOnlineCitation/renderOnlineResults`；转义 + `safeUrl` + `rel="noopener noreferrer"`；不自动搜索；保存后刷新 `/api/evidence`。
7. **K7 契约与离线**：OpenAPI baseline 仅 +2 路径；`/api/chat` 等零变化；默认离线 mock 零 Key 零 LLM。
8. **K8 对话工具接入**：`tools.py` 加 `web_search` 工具（`get_tools(has_itinerary, allow_web_search=False)` 默认不加 → 既有行为字节一致）；`_sanitize_tool_calls(..., allow_web_search=False)` 新分支：需 allow + `_is_time_sensitive_intent(user_text)`（关键词 `现在|目前|最新|近期|最近|预约|门票|票价|多少钱|开放时间|营业时间|开门|关门|暂停|关闭|公告|评价|口碑`）+ `query` strip 非空截断 ≤200 + 每轮只留 1 个；`_fallback_reply` 加 `web_search` 兜底话术；`orchestrator` 传 `allow_web_search=web_search.can_use_search()`（Key 可用且未超全局预算）并在 `blocked` 分支过滤 `web_search`；`routers/chat.py` 执行 `web_search` 前调 `web_search.consume_chat_budget(sid, uid)`（每会话 `WEB_SEARCH_CHAT_PER_SESSION=3`、每用户每日 `WEB_SEARCH_CHAT_PER_USER_DAY=20`，超限不调上游），执行 `search_with_cache(query, force_refresh=False)`；**不新增模型调用**、不新增响应字段（`tool_calls` 既有字段含 `{"name":"web_search","args":{"query":...}}`）；`app.js` 各加 1 行 `window.dispatchEvent(new CustomEvent('wtt:chat-result', { detail: d }));`，`evidence.js` 监听并填查询/拉 `/api/evidence/search?q=...`（命中缓存）展示。

## Parallel Work Slices（Foundational 后可 `[P]`，写域互斥）

| Track | 写域 | 依赖 |
|---|---|---|
| **A. 文档/决策/配置样例** | `docs/design/DESIGN-source-search.md`、`docs/README.md`、`docs/decisions.md`、`.env.example` | K1–K8；不碰代码 |
| **B. 搜索服务 + 枚举 + 配置 + 单测** | `app/services/web_search.py`（新）、`app/services/evidence.py`（仅 `SOURCE_KINDS`）、`app/core/config.py`、`tests/test_web_search.py` | K1–K4/K8 服务函数；不碰 router/编排/前端 |
| **C. 证据路由端点 + OpenAPI** | `app/routers/evidence.py`、`tests/test_web_search_api.py`、`tests/baseline/openapi-baseline.json` | 依赖 B；不碰前端/对话 |
| **D. 前端联网区 + 事件联动** | `web/src/evidence.js`、`web/src/evidence.css`、`app/static/evidence.js`、`app/static/evidence.css`、`web/src/app.js`（1 行）、`app/static/app.js`（1 行）、`web/tests/evidence-search.test.js`、`tests/test_source_search_frontend.py` | K6/K8 冻结后先行；不碰后端 |
| **E. 对话工具接入（B 并入）** | `app/services/tools.py`、`app/services/conversation/policies.py`、`app/services/conversation/orchestrator.py`、`app/routers/chat.py`、`tests/test_web_search_chat_tool.py` | 依赖 B（`can_use_search`/`search_with_cache`/预算函数）与 K8；写域与 C/D 不重叠（C 改 evidence router，E 改 chat/tools/policies/orchestrator） |

并行建议：A∥B∥D（测试先行部分）可同时；B 完成后 C 与 E 并行（写域零重叠）；reviewer 分「后端服务+端点+对话工具」与「前端联动」两组。`/speckit.tasks` 定 T-ID/`[P]`，implement 仍需人工批准启动门。

## Phase 0: Outline & Research

无 `NEEDS CLARIFICATION` 遗留；详见 [research.md](./research.md) R1–R7。新增 **R7（用户选 B）**：复用既有工具链（`tools.py`/`_sanitize_tool_calls`/`tool_calls`/router 执行）接入 `web_search`，意图关键词+预算闸门+缓存优先；**不加第三次 LLM 调用**（被否：加 tool-result 合成调用会破坏两次模型调用不变量与既有调用计数测试；被否：让前端直接调搜索 API 展示（会绕过预算且可能重复计费）——改用服务端执行+缓存命中）；`/api/chat` 9 字段不变；默认无 Key 时工具不提供，既有测试零变化。

## Phase 1: Design & Contracts

- **Data Model**：见 [data-model.md](./data-model.md)（新增 §10 对话工具与预算：`ChatSearchBudget`、意图关键词、`web_search` 工具参数、`allow_web_search` 语义、`Entity.field` 索引补充）。
- **Contracts**：见 [contracts/evidence-search-contracts.md](./contracts/evidence-search-contracts.md)（新增 **K8 对话工具调用契约**）。
- **Quickstart**：见 [quickstart.md](./quickstart.md)（新增对话工具离线剧本与 `test_web_search_chat_tool.py` 验收）。
- **当前为计划指南，未实现，命令预期失败。**

## Complexity Tracking

> 无宪法违规。三项有意 additive 变更说明必要性：
> 1. **新增 2 个 HTTP 端点**（`GET /api/evidence/search` 服务端代调防 Key 泄漏；`POST /api/evidence/online-import` 为显式保存最小写面）。被否：前端直连（Key 暴露）、只做 CLI（在线场景需保存）。
> 2. **`SOURCE_KINDS` 枚举加 `web`**：1 行、无迁移、既有非法枚举测试不受影响。
> 3. **对话新增 `web_search` 工具**（`tools.py`/`policies.py`/`orchestrator.py`/`routers/chat.py` 各一处 additive）：复用既有工具调用机制与 `tool_calls` 字段，不加模型调用、不加响应字段、默认无 Key 不启用，故对 004/005 既有行为零影响；被否：加第三次 LLM 调用合成回答（破坏两次调用不变量）、让模型直接返回搜索 URL（不可信/易幻觉）。

## Risks & Mitigations

| 风险 | 缓解 |
|---|---|
| Key 泄漏 | 仅服务端读取并只用于 Authorization 头；错误映射固定 message 不透传上游/异常；测试与真实联调均做 Key 原文扫描断言零命中 |
| 模型乱调搜索烧配额 | 服务端四道闸：仅 Key 可用时给工具；意图关键词规则；每轮 ≤1 次；每会话 3 次/每用户每日 20 次（可配 env）；缓存优先；超限/被拦只丢调用不报错 |
| 新工具破坏 004/005 既有行为/测试 | 默认 `allow_web_search=False`（无 Key 时 `get_tools` 输出与原来逐项相等）；`_sanitize_tool_calls` 新参数默认 False；`blocked` 分支同样过滤 `web_search`；不新增模型调用；`/api/chat` 9 字段不变；全量回归把关 |
| 上游超时/限流/畸形 500 | 超时 10s、重试 ≤1、统一降级；服务层捕获所有上游异常；失败不写缓存 |
| 规则误判（免费+收费并存/多等级） | 歧义不判；仅两条保守规则；≥12 例边界单测；未命中只展示不入库 |
| 缓存显旧 | 响应带 `from_cache/retrieved_at/expires_at`，前端标「缓存结果 · 检索于 HH:MM」；默认 6h 可配；强制刷新绕过；失败不缓存 |
| 前端双路径漂移/XSS | 两份 JS 同名实现 + Node 纯函数测试（转义/safeUrl/标签/空态）+ 静态契约测试核对端点与导出；`app.js` 仅加 1 行事件派发，不碰渲染 |
| 写入被刷/脏数据 | `online-import` 逐字段校验 ≤10 条；服务端重算规则/可信度忽略客户端结论；upsert 幂等；限流复用 `SlidingWindowLimiter` |
| OpenAPI baseline 意外差异 | 仅插 2 个节点并深度比对其余 paths/components 完全相等 |
