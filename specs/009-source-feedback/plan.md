# Implementation Plan: 信源反馈与优先级学习（防茧房）

**Branch**: `parent/dialogue-guidance-eval`（规格目录 `009-source-feedback`；未新建 Git 分支，`.specify/extensions.yml` 不存在无分支钩子） | **Date**: 2026-12-26 | **Spec**: [spec.md](./spec.md)

> 生成说明：orchestrator 的 shell 白名单不能运行 `.specify/scripts/powershell/setup-plan.ps1`/模板解析脚本，路径按 `.specify/feature.json`（已指向 `specs/009-source-feedback`）手动解析；`.specify/extensions.yml` 不存在（before/after 钩子均跳过）。本文件与 research/data-model/contracts/quickstart 是 `/speckit.plan` Phase 0/1 设计产物，**尚未实现、未跑测试**；`tasks.md` 待 `/speckit.tasks`，implement 仍需任务书人工批准启动门。

## Summary

在 007（证据与交叉验证，`fd29dea`）与 008（在线搜索与真实来源接入，`755952f`/`5fcf986`）之上交付 G2 第 4 项「**信源反馈与优先级学习（防茧房）**」：
- **反馈闭环**：用户对信源表达「有用 `up` / 不靠谱 `down` / 撤销 `clear`」（可选白名单原因标签 + 可选维度作用域，默认全局 `*`）。`up/down` 设值幂等（同一主体同一 `(source_key, dimension)` 至多 1 条有效反馈），`clear` 删除；支持单信源/一键重置。
- **主体隔离与存储分层**（符合宪法 III）：登录用户存 SQLite 新表 `source_feedback`（强制 `user_id` 过滤，`UNIQUE(user_id, source_key, dimension)`，幂等 `CREATE TABLE IF NOT EXISTS`）；匿名访客存**进程内内存 dict + 锁 + 滑动 TTL（默认 24h，重启清空，不落库）**，以请求头 `X-Feedback-Anon-Id` 携带的白名单格式标识隔离。权重只作用于该主体自己的视图，伪造匿名标识只能影响自身视图。
- **可解释有界权重 + 时间衰减**：纯确定性公式 `factor = clamp(1.0 + step * net, min_w, max_w)`，默认 `[0.6, 1.8]`、`step=0.1`、半衰期 30 天；无反馈恒 `1.0`；按反馈 `updated_at` 指数衰减（半衰期 `0.5^(age/half_life)`），支持注入时钟离线精确断言。
- **防茧房优先级应用**：权重只改变**展示排序与模型喂料代表选取**，不改交叉验证 `status`/计数/全量引用、不改公开 `credibility` 标签；模型代表优先覆盖不同结论值 + 非主导 `source_kind` 探索保底；无反馈主体所有默认输出与改动前逐字/深度一致。
- **来源时间口径**：`published`→「发布时间」、`collected`→「采集整理时间/采集时间」、`effective`→「生效时间」，无真实发布时间绝不标「发布时间」（补纯函数标签与跨端一致性断言）。

关键设计（详见 [research.md](./research.md) R1–R7）：
- **不动公开默认契约**：`GET /api/evidence` 与 `cross_check_records` 原样不动；新增 **4 个端点操作（3 个新 OpenAPI path key）**（OpenAPI baseline 仅新增这 3 个 path，其余 paths/components 深度全等）。
- **模型喂料只加可选参数**：`evidence.build_prompt_evidence_text(city, limit=12, weights=None)` 在 `weights is None` 时走原代码行（字节级不变），不改 `agent_runtime.py`、不动 `/api/chat` 9 字段与两次模型调用；按主体生成文本由新端点/服务函数显式提供，便于离线断言。
- **前端零侵入既有测试**：`renderCitation(citation, weightInfo=None)` 与 `renderDimensionGroup(group, options=None)` 第二参数可选——省略时 HTML 与原来一字不差；权重映射排序/信源键/偏好标签均为导出纯函数，Node 离线测。

## Technical Context

**Language/Version**: Python >=3.13；前端 Vite 多页 + 原生 ES Module / IIFE 双路径（无新框架）。

**Primary Dependencies**: 既有 FastAPI、SQLite（`app.core.db`）、`SlidingWindowLimiter`、`current_user_optional`、pytest、Node `node --test`；**无新增第三方依赖、不调 LLM、不连外部服务**。

**Storage**: 新增 **1 张表** `source_feedback`（仅登录用户行；追加进 `app/core/db.py` 的 `SCHEMA`，`CREATE TABLE IF NOT EXISTS` + `UNIQUE(user_id, source_key, dimension)`，`init_db()` 自动幂等建表，`_migrate` 无需改、既有列/表不动）；匿名反馈存 `app/services/source_feedback.py` 进程内 `_ANON_STORE`（带锁与 TTL 过期清理）。测试全用 `tmp_db` 临时库（服务写路径防御性 `CREATE TABLE IF NOT EXISTS` 兜底临时库初始化顺序）。

**Testing**: 新增后端 pytest（`tests/test_source_feedback.py` 服务/权重/衰减/存储隔离、`tests/test_source_feedback_api.py` 四端点/限流/400/OpenAPI/优先级视图、`tests/test_source_feedback_prompt.py` 模型喂料代表覆盖/探索保底/无反馈逐字相等/时间口径）与 `tests/test_feedback_safety.py`（安全审计可合并进前 2 文件以减少文件数——**本 plan 定为 3 个后端测试文件**，安全审计用例并入 `test_source_feedback_api.py` 的 `test_safety_*` 组）；前端新增 `web/tests/source-feedback.test.js`（Node 纯函数）与 `tests/test_source_feedback_frontend.py`（双路径静态契约 + `app.js` 未改）。既有测试文件一律不改。默认零真实网络、零真实 Key、零真实 LLM。

**Target Platform**: 本地单进程同源 FastAPI + SQLite Web 应用。

**Performance Goals**: 权重计算与排序为 O(N log N) 内存纯函数（N 为单组引用数，通常 ≤10；权重列表项通常 ≤100）；无新增网络调用与 LLM 调用；单请求 SQL 仅访问 `source_feedback`（按 `(user_id)` 前缀索引/唯一键）与只读 `evidence_records`。

**Constraints**:

- **宪法 II/III**：权重计算与排序/代表选取全确定性代码；无 LLM 调用；登录资产强制 `user_id` 过滤；匿名反馈仅进程内存 + TTL 不落库；行为事件表不写反馈原文（本特性不写 `events` 表）；不存敏感推断数据。
- **宪法 IV**：契约先冻结（K1–K7）；共享文件（`db.py`、`config.py`、`evidence.py`、`routers/evidence.py`、两份 `evidence.js/css`、baseline）单一写者顺序改；baseline 仅 +3 个新 path（4 个 operation），其余全等；既有测试断言不改。
- **事实与可信度隔离**：不改 `evidence_records` 任何列值（`credibility`/`value`/`is_demo` 等）；不改交叉验证状态/计数；公开可信度标签与「我的偏好」标签分开显示。
- **禁改清单**：`guidance.py`、`profile.py`、`simulation/*`、`recommend.py`、`itinerary*.py`、`agent_runtime.py`、`agent_facts.py`、`wtt_core/`、`routers/chat.py`、`services/tools.py`、`policies.py`、`orchestrator.py`、`chat.html`、`style.css`、`app.js`（两份）、7 入口、既有测试文件全部 diff 为空。

**Scale/Scope**: 新增 1 服务模块 `app/services/source_feedback.py`（约 400–500 行）；additive 修改 `app/core/db.py`（SCHEMA 追加 1 段 `CREATE TABLE IF NOT EXISTS`）、`app/core/config.py`（+7 配置常量）、`app/services/evidence.py`（`build_prompt_evidence_text` 加可选 `weights=None` + 私有权重选代表函数 + 公开 `time_basis_label` 辅助，原路径字节不变）、`app/routers/evidence.py`（+4 路由 + 限流/匿名 ID 校验）、两份 `evidence.js/css`（导出纯函数 + 可选渲染参数 + 权重拉取与反馈控件挂载）、`.env.example`、`docs/design/DESIGN-source-feedback.md`、`docs/README.md`、`docs/decisions.md`（D-013）；新增 3 个后端 pytest 文件 + 1 个 node 测试 + 1 个前端静态 pytest 文件；OpenAPI baseline 仅 +3 个新 path。

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

- **I. 业务规则内聚，入口只做编排**：PASS。反馈 CRUD/唯一约束、权重公式、衰减、排序与代表选取全在 `app/services/source_feedback.py`；模型喂料文本组装留在 `evidence.py`（通过公开 `build_prompt_evidence_text(..., weights=None)`，不跨模块 import 私有符号）；`routers/evidence.py` 新增路由只做鉴权主体解析、匿名 ID 格式校验、限流、参数校验与调服务。
- **II. 模型负责表达，代码负责约束**：PASS。权重/衰减/上下限/冲突值覆盖/探索保底全由确定性代码硬执行；不新增 LLM 调用、不改「抽取+回复」两次调用；模型代表只是候选来源子集，文案与 prompt 约束原样保留。
- **III. 隔离与隐私默认安全**：PASS（关键约束）。**登录用户反馈行强制 `WHERE user_id=?`**，登录身份只取服务端 `current_user_optional`（忽略 body 里任何 `user_id`）；**匿名反馈不落库**，仅进程内 `_ANON_STORE` 带 24h 滑动 TTL（重启清空），符合宪法「匿名会话只在进程内存并遵守 TTL，不落库、不跨重启保留」；查询权重只返回当前主体；不记录自由长文本/对话原文（原因只允许白名单 code）。
- **IV. 契约先行，写域互斥，离线可验**：PASS。K1–K7 先冻结；`GET /api/evidence` 与 `cross_check_records` 不动；`build_prompt_evidence_text` 默认 `weights=None` 走原代码行；OpenAPI baseline 仅 +3 个新 path（4 个 operation）并深度比对；新增 1 表用 `CREATE TABLE IF NOT EXISTS` 幂等增量（不动既有表结构）；默认测试全离线临时库/内存、`data/wtt.db` 不变。
- **V. 共享内核克制，实验提取转正**：PASS。不动 `wtt_core/`；权重公式仅 app 层使用，不放入 `wtt_core`；LIVE-01 真实联调结论（`published_date` 缺失回退 `collected`）如实写入设计与时间口径规则。

**Post-Design Re-check**：Phase 1 完成后复核全部 PASS（含匿名内存 TTL 对 III 的符合性、`evidence.py` 可选参数对 IV 默认契约的保护）。无宪法违规需豁免；新增 1 表 + 4 端点 + `build_prompt_evidence_text` 可选参数的必要性见 Complexity Tracking。

## Project Structure

### Documentation (this feature)

```text
specs/009-source-feedback/
├── spec.md                                    # 已生成（US1–US3 / FR-001–018 / SC-001–007；存储假设已同步匿名内存 TTL）
├── checklists/requirements.md                # 16/16
├── plan.md                                   # 本文件
├── research.md                               # Phase 0：R1–R7
├── data-model.md                             # Phase 1：字段约束/公式/排序与代表规则/端点/索引（Entity.field）
├── quickstart.md                             # Phase 1：离线验收命令与端到端剧本
├── contracts/
│   └── evidence-feedback-contracts.md        # K1–K7 契约
└── tasks.md                                  # 待 /speckit.tasks；implement 启动门后写 dispatches/
```

### Source Code (repository root)

```text
app/
├── core/
│   ├── config.py                             # additive：SOURCE_FEEDBACK_* 7 常量
│   └── db.py                                 # additive：SCHEMA 末尾 +1 段 CREATE TABLE IF NOT EXISTS source_feedback
├── services/
│   ├── evidence.py                           # additive：build_prompt_evidence_text(..., weights=None)（默认路径原样）+ 私有加权选代表 + time_basis_label 公开函数
│   └── source_feedback.py                    # 新增：信源键规范化、登录 DB 存储、匿名内存 TTL 存储、反馈三态/重置/限流无关纯逻辑、权重/衰减公式、权重映射
└── routers/
    └── evidence.py                           # additive：GET/POST /api/evidence/feedback、POST /api/evidence/feedback/reset、GET /api/evidence/priorities + 写限流

web/src/evidence.js, web/src/evidence.css          # additive：sourceKeyFromCitation/sortCitationsByWeight/preferenceLabel/timeBasisLabel 导出 + renderCitation/renderDimensionGroup 可选参数 + 拉权重与反馈控件
app/static/evidence.js, app/static/evidence.css   # additive：IIFE 同名实现与样式同步

.env.example                                     # additive：SOURCE_FEEDBACK_* 示例
docs/design/DESIGN-source-feedback.md            # 新增规范
docs/README.md / docs/decisions.md               # +1 行登记 / 追加 D-013

tests/
├── test_source_feedback.py                    # 新增：纯公式/衰减/边界/信源键/登录与匿名存储隔离/幂等/重置
├── test_source_feedback_api.py                # 新增：4 端点/主体隔离（含越权尝试）/限流 429/400 参数/OpenAPI additive/安全审计（test_safety_*）
├── test_source_feedback_prompt.py             # 新增：模型喂料代表权重优选、冲突覆盖、探索保底、无反馈逐字相等、状态/计数不变、时间口径
├── test_source_feedback_frontend.py           # 新增：双路径 JS 标识符与导出、app.js 未改、7 入口/chat.html/style.css 未改
web/tests/source-feedback.test.js              # 新增 node --test
tests/baseline/openapi-baseline.json           # 有意 additive：仅 +3 个新 path（4 个 operation）
```

**Structure Decision**：反馈与权重逻辑集中在独立新模块 `app/services/source_feedback.py`（跨 US1/US2/US3 单文件单写者顺序扩展）；模型喂料文本格式化逻辑留在 `evidence.py` 内（避免跨模块 import `_format_prompt_citation`/`_PROMPT_EVIDENCE_HEADER` 私有符号）；HTTP 路由沿用 `app/routers/evidence.py`（证据域同一路由文件、无需改 `app/main.py`）。

## Foundational Contract Freeze（并行前置）

1. **K1 信源键与主体键**：`source_key_for(source_url, source_kind, source_name)`：http(s) 合法 URL 取 `urlsplit(url).hostname` 小写去 `www.` → `"domain:<host>"`；否则 `"kind:<source_kind>:<source_name strip>"`。主体：`("user", user_id)`（登录）或 `("anon", anon_id)`（匿名，header `X-Feedback-Anon-Id` 匹配 `^[A-Za-z0-9_-]{8,64}$`）。
2. **K2 反馈记录与三态**：字段与校验见 data-model §2；`value ∈ {"up","down","clear"}`；`dimension` ∈ `{"*"}` ∪ `DIMENSIONS`；`reason` ∈ `REASON_LABELS` 键或 `""`；登录存表 `UNIQUE(user_id, source_key, dimension)`，匿名内存同键覆盖 + TTL。
3. **K3 权重公式与衰减**：`net(scope)` = 匹配反馈方向符号 × `0.5**(age/half_life_seconds)` 之和（`clear` 不存行 → 贡献 0）；`net_total = net("*") + net(dimension)`（`dimension=="*"` 时只算一次，不重复累加）；`factor = min(max_w, max(min_w, 1.0 + step * net_total))`；默认 `min_w=0.6, max_w=1.8, step=0.1, half_life_days=30`；无反馈 `net_total=0` → `factor=1.0`。
4. **K4 优先级排序与代表规则**：`sort_citations(citations, weight_lookup)` 稳定排序键 `(-weight, 原索引)`（`weight` 取 `weight_lookup(c)` 或默认 1.0），输入列表不改写；`select_priority_representatives(group, weights, max_items=4)`：多值/冲突组先按权重优选覆盖 `distinct_values`（值顺序按各值最高权重降序，值并列按原值序；每值取该值最高权重、并列原索引靠前的引用），剩余名额优先补未出现过的 `source_kind`（探索保底），再按全局排序补满 `min(len(citations), max_items)`；单值组取前 `min(n, 2)` 个，第 2 个优先选与第 1 个不同 `source_kind` 的最高权重候选（若第 2 个存在其他来源候选则保底非主导类型，具体见 data-model §4）。默认 `weights=None` 时模型喂料函数走 007 原代码行。
5. **K5 HTTP 四操作 / 3 个新 path**：`GET /api/evidence/feedback`、`POST /api/evidence/feedback`（同一路径节点）、`POST /api/evidence/feedback/reset`、`GET /api/evidence/priorities`（OpenAPI 新增 **3 个 path key**；参数/响应/错误码 400/429 见 data-model §5）；写端点限流匿名 `20/min`、登录 `60/min`（env 可配，复用 `SlidingWindowLimiter`），超限 429 零写库。
6. **K6 前端纯函数与可选渲染参数**：`sourceKeyFromCitation`、`sortCitationsByWeight`、`preferenceLabel`、`timeBasisLabel` 导出（IIFE 同名定义）；`renderCitation(c, weightInfo)` / `renderDimensionGroup(g, options)` 第二参数可选，省略时输出与原版完全一致；`credibility` 标签不改，偏好另起徽标/按钮状态；面板拉 `/api/evidence/feedback` 获取权重后用 `sortCitationsByWeight` 排序展示，反馈按钮调 POST/clear/reset 并刷新。
7. **K7 契约与离线**：OpenAPI baseline 仅 +3 个新 path（4 个 operation）、其余深度全等；`/api/chat` 9 字段与两次模型调用不变、`GET /api/evidence` 默认响应不变、7 入口/`chat.html`/`style.css`/`app.js` 不变；默认测试零网络/零 Key/零 LLM/`data/wtt.db` 不变；无 Key 环境全绿。

## Parallel Work Slices（Foundational 后可 `[P]`，写域互斥）

| Track | 写域 | 依赖 |
|---|---|---|
| **A. 文档/决策/配置样例** | `docs/design/DESIGN-source-feedback.md`、`docs/README.md`、`docs/decisions.md`、`.env.example` | K1–K7；不碰代码 |
| **B. DB 表 + 配置 + 反馈核心服务** | `app/core/db.py`（仅 SCHEMA 追加段）、`app/core/config.py`（仅 +7 常量）、`app/services/source_feedback.py`（新）、`tests/test_source_feedback.py`（新） | K1–K3；不碰 evidence/router/前端 |
| **C. 模型喂料优先级与交叉验证兼容** | `app/services/evidence.py`（仅 `build_prompt_evidence_text` 加可选 `weights` 与内部私有助手 + `time_basis_label`）、`tests/test_source_feedback_prompt.py`（新） | K4（不依赖 B 的 DB 存储，测试直接传 weights dict）；不碰 source_feedback.py/router/前端 |
| **D. 反馈与优先级 HTTP 端点 + baseline + 安全审计** | `app/routers/evidence.py`、`tests/test_source_feedback_api.py`、`tests/baseline/openapi-baseline.json` | 依赖 B（服务函数）、C（预览模型代表可用 `evidence` 公开能力）；写域与 C 不重叠（C 只改 service 与 prompt 测试） |
| **E. 前端反馈 UI 与优先级排序** | `web/src/evidence.js`、`web/src/evidence.css`、`app/static/evidence.js`、`app/static/evidence.css`、`web/tests/source-feedback.test.js`、`tests/test_source_feedback_frontend.py` | K5/K6 冻结后可先行写纯函数与测试；联调依赖 D 端点（测试全 mock/fetch stub） |

并行建议：A∥B∥C∥E（测试/纯函数部分）可并行启动（写域互不重叠；注意 B 与 C 同时都依赖 D？不，B 改 `db.py/config.py/source_feedback.py`，C 改 `evidence.py`，零重叠）；B、C 完成后 D（路由 + baseline）与 E（前端实现）并行。reviewer 分 4 轮：R1（反馈底座与 DB/服务）、R2（模型喂料优先级与防茧房纯规则 + 前端纯函数）、R3（端点集成 + 安全审计 + 前端联动）、R4（终验写域/baseline/证据）。`/speckit.tasks` 定 T-ID/`[P]`，implement 仍需人工批准启动门。

## Phase 0: Outline & Research

无 `NEEDS CLARIFICATION` 遗留；详见 [research.md](./research.md) R1–R7：
- R1 权重按主体隔离而非全局权重（防刷、防带偏）；
- R2 匿名反馈存进程内存 + TTL 而非落 SQLite（宪法 III 硬约束）；
- R3 设值三态 `up/down/clear` + 唯一键而非事件累加日志（幂等防刷、可解释）；
- R4 指数时间衰减 + 线性有界因子 `clamp(1 + step*net)`（优于 `tanh`：无需求导也能看懂、半衰期处因子偏移恰为一半便于测试）；
- R5 模型喂料用 `build_prompt_evidence_text(..., weights=None)` 可选参数而非改 `agent_runtime.py` 或 `/api/chat`（007 prompt 测试与机构运行时零回归、不碰两次模型调用不变量）；
- R6 前端双 fetch（保留 `/api/evidence` 主数据 + 拉 `/api/evidence/feedback` 权重）与可选渲染参数而非改 `/api/evidence` 默认响应或 `app.js`；
- R7 查询词改写提升规则命中率明确排除（留后续议题）；采集时间口径补纯函数与一致性测试。

## Phase 1: Design & Contracts

- **Data Model**：见 [data-model.md](./data-model.md)（配置、反馈表与 `Entity.field` 约束、权重/衰减公式、排序/代表/探索规则、四端点 schema 与错误码、前端纯函数签名、兼容矩阵）。
- **Contracts**：见 [contracts/evidence-feedback-contracts.md](./contracts/evidence-feedback-contracts.md)（K1–K7 冻结，含 OpenAPI baseline 精确深度比对断言）。
- **Quickstart**：见 [quickstart.md](./quickstart.md)（离线命令链、8 步端到端验收剧本、反作弊与禁改清单）。
- **当前为计划指南，未实现，命令预期失败（缺新文件/端点）。**

## Complexity Tracking

> 无宪法违规。三项有意 additive 变更说明必要性：
> 1. **新增表 `source_feedback`（`CREATE TABLE IF NOT EXISTS`，不动既有表）**：登录用户反馈需要跨请求持久化与 `(user_id, source_key, dimension)` 唯一约束防并发重复；被否：塞进 `evidence_records`（会污染证据行且违反不改事实表约束）、复用 `events`（事件表语义是行为流水，含原文风险且查询约束不匹配）、复用用户画像 JSON（权重跨维度共享与重置语义不符）。
> 2. **新增 4 个 HTTP 端点**（权重查询、反馈写、重置、优先级/模型代表预览）：权重可查看/可重置（spec FR-005/006）与前端安全调用必需；被否：塞进 `GET /api/evidence` 响应（会改 007 响应 schema 断言/语义，违反「默认响应不变」）、前端 localStorage 自己算（模型代表预览无法复用、跨设备不同步且不可服务端校验）。
> 3. **`build_prompt_evidence_text` 增加可选参数 `weights=None`**：让模型代表选取得以离线精确复用同一格式化器，同时 `weights=None` 走原代码行保证 007 调用方输出逐字不变；被否：修改 `agent_runtime.py` 传用户主体（越禁改清单、影响机构问答行为与 007 测试）、改 `/api/chat` prompt（破坏两次调用/画像 prompt 不变量与 007 backlog 语义）。

## Risks & Mitigations

| 风险 | 缓解 |
|---|---|
| 匿名持久化踩宪法 III | 匿名反馈强制进程内 `_ANON_STORE` + 24h TTL + 锁，重启清空；测试断言匿名提交后 `source_feedback` 表行数为 0 |
| 登录身份被请求体伪造 | 登录主体只取 `current_user_optional` 的 `user["id"]`；body 里即使传 `user_id` 字段也在参数校验阶段忽略或 400（冻结：忽略未知键、绝不采信）；服务 SQL 强制 `user_id=?` |
| 模型把错误信源当客观高可信 | 公开 `credibility` 不改；喂料行仍带「可信度：低/中/高」与「演示」标签；反馈只改选入顺序，冲突必覆盖不同结论 |
| 时间衰减测试受系统时间波动影响 | 所有权重/排序函数支持 `now` 显式注入（datetime），测试不用 sleep；`age=max(0, ...)` 防时钟回拨负值放大 |
| `.env` 本地自定义阈值干扰测试 | 纯函数接收显式公式参数；fixture 显式 monkeypatch `SOURCE_FEEDBACK_*` 与限流阈值并调 `reset_feedback_limiters()` + `clear_feedback_state()` |
| 前端双路径漂移或改坏 007 渲染测试 | `renderCitation`/`renderDimensionGroup` 第二参数可选、省略时原 HTML 字节不变；node 测试覆盖旧 15 条 + 新纯函数，pytest 静态契约双路径核对导出与端点；CSS 类统一 `ev-fb-*` |
| baseline 意外改动其他路径/组件 | 用 Python 深度比对 `git show HEAD:tests/baseline/openapi-baseline.json`：added 恰 4 路径、removed=[]、其余 41 个 paths 与 components 完全相等、新路径只含预期方法 |
