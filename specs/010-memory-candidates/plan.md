# Implementation Plan: 长期记忆候选与确认机制

**Branch**: `parent/dialogue-guidance-eval`（规格目录 `010-memory-candidates`；未新建 Git 分支，`.specify/extensions.yml` 不存在无分支钩子） | **Date**: 2026-12-26 | **Spec**: [spec.md](./spec.md)

> 生成说明：orchestrator 的 shell 白名单不能运行 `.specify/scripts/powershell/setup-plan.ps1`，路径按 `.specify/feature.json`（已指向 `specs/010-memory-candidates`）手动解析；`.specify/extensions.yml` 不存在（before/after 钩子均跳过）。本文件与 research/data-model/contracts/quickstart 是 `/speckit.plan` Phase 0/1 设计产物，**尚未实现、未跑测试**；`tasks.md` 待 `/speckit.tasks`，implement 仍需任务书人工批准启动门。

## Summary

在 004/005（会话画像与已知清单纠正）、009（`ec84754`）之上交付 G3 第 1 项「**长期记忆候选与确认机制**」：
- **候选 ≠ 记忆，必须用户确认**：登录用户对**自己的**会话（复用 005 `load_session_for_actor` 归属感知加载，越权/不存在统一 404）按公开确定性规则提取**稳定偏好候选**（4 字段：`pace` 紧凑/适中/松散、`companions` 独自/情侣/父母/朋友/带娃、`interests`/`avoid` 去重字符串列表；按字段一条候选；一次性字段与占位/空值/敏感词不生成），用户逐条 `confirm`（可带编辑后 `value`）/ `reject`。
- **确认才写入、全生命周期可管**：确认或编辑确认才写入独立表 `long_term_memories`（`UNIQUE(user_id, field)`，同字段异值生成「更新候选」且确认前不覆盖）；用户可在现有「我的」页第 5 个 tab「长期记忆」中查看、编辑、删除单条、一键清空全部，每条带来源会话/时间/证据片段摘要。
- **隔离与隐私硬约束**：全部接口 `Depends(require_user)`（未登录 401 可读）；SQL 全带 `user_id=?`（归属不符与不存在统一 404）；匿名会话不生成持久记忆（宪法 III）；敏感关键词在候选生成（跳过）与确认/编辑（400 拒绝）双重拦截；零 LLM 调用；不写 `events`/日志原文。
- **最小 additive 契约**：新增独立路由 `app/routers/memories.py`（前缀 `/api/memories`，与 `me.py` 的 `/api/me/memories` 旅游回忆区分）→ `app/main.py` 仅 +2 行注册；**4 个新 OpenAPI path key（6 个 operation）**；`/api/chat` 9 字段与两次模型调用、`/api/session/{sid}/known-info`/`corrections`、推荐/行程/引导全部不动；7 入口文件名不变。

## Technical Context

**Language/Version**: Python >=3.13；前端 Vite 多页 ESM（`web/me.html`）与 Jinja 模板 + 经典脚本（`app/templates/me.html`）双路径，无新框架。

**Primary Dependencies**: 既有 FastAPI、SQLite（`app.core.db`）、`require_user`/`current_user_optional`、`SlidingWindowLimiter`、公开 `load_session_for_actor`（`app.services.conversation`）、`wtt_core.profile`（`clean_field_value`/`is_placeholder`）与 `app.services.conversation` 字段常量；pytest、Node `node --test`；**无新增第三方依赖、零 LLM 调用**。

**Storage**: **新增 2 张独立表**（`memory_candidates`、`long_term_memories`，`CREATE TABLE IF NOT EXISTS` 幂等增量追加到 `app/core/db.py` 的 `SCHEMA`，服务写前 `_ensure_tables(conn)` 兜底）；不改动 `users`/`sessions`/`events` 等既有表结构；不写 `events` 表。测试全部用 `tmp_db` 临时库（绝不调用指向真实 `data/wtt.db` 的 `init_db()`）。

**Testing**: 新增后端 pytest：`tests/test_long_term_memory.py`（US1 服务纯函数/值域/敏感/候选提取/状态机/幂等）、`tests/test_memory_api.py`（US1 四操作 HTTP/401/400/404 + US3 追加 `test_guard_` 隔离/限流/隐私审计）、`tests/test_memory_manage.py`（US2 编辑/删除/清空服务与 PUT/DELETE 接口独立测试）、`tests/test_memory_frontend.py`（双路径 HTML 挂载与禁改契约）；前端新增 `web/tests/memory-panel.test.js`（Node 纯函数 + 转义）。既有测试文件一律不改。

**Target Platform**: 本地单进程同源 FastAPI + SQLite Web 应用。

**Performance Goals**: 无新增网络与 LLM 调用；候选提取 O(消息数) 字符串匹配 + 最多 4 字段 SQL 点查（`UNIQUE` 索引前缀覆盖）；记忆列表每用户 ≤4 条（按字段唯一），查询 O(1)–O(4)。

**Constraints**:

- **宪法 I/II**：业务规则全在 `app/services/long_term_memory.py`；路由只做参数/JSON 校验、限流、调服务、异常映射（`ValueError`→400、`NotFoundError`→404、限流 429）；零 LLM、候选与记忆值域/敏感词全代码硬执行。
- **宪法 III**：登录资产强制 `WHERE user_id=?`；身份只取服务端 `require_user`；body/query 中 `user_id` 一律不采信；不保存对话全文（`evidence` 仅 ≤60 字来源摘要，本人可读，不写 `events`）；会话读取复用 005 `load_session_for_actor`（登录走 `WHERE id=? AND user_id=?`，绝不裸 `load_session`）。
- **宪法 IV**：契约先冻结（K1–K7）；`app/core/db.py`、`app/main.py`、`app/routers/evidence.py`（本特性不改）、`web/me.html`、`app/templates/me.html` 单一写者；OpenAPI baseline 仅 +4 新 path；既有测试断言不改；新增表 `CREATE TABLE IF NOT EXISTS` 幂等；默认测试离线临时库、`data/wtt.db` 不变。
- **禁改清单**：`app/routers/me.py`、`app/routers/chat.py`、`app/services/evidence.py`、`app/services/source_feedback.py`、`orchestrator.py`、`policies.py`、`guidance.py`、`profile.py`（conversation 下）、`corrections.py`（只读公开接口？**只用公开 `wtt_core.profile` 与自有校验函数，不改 `corrections.py`**）、`recommend.py`、`itinerary*.py`、`agent_runtime.py`、`wtt_core/`（只读引用不改文件）、两份 `app.js`、`web/src/me.js`、`app/static/me.js`、`web/chat.html`、`style.css`、所有既有测试文件全部 diff 为空。

**Scale/Scope**: 新增 `app/services/long_term_memory.py`、`app/routers/memories.py`；additive 修改 `app/core/db.py`（SCHEMA +2 建表段）、`app/core/config.py`（+1 常量 `MEMORY_RATE_USER_PER_MIN=60`）、`app/main.py`（+2 行 import/元组注册）；前端新增 `web/src/memory-panel.js`、`web/src/memory-panel.css`、`app/static/memory-panel.js`、`app/static/memory-panel.css`，`web/me.html` 与 `app/templates/me.html` 各加 1 个 tab 按钮 + 1 个 `<section>` + 1 个 css link + 1 个 script 标签（`me.js`/`me.css` 零改动）；`.env.example`、设计文档、`docs/README.md`、`docs/decisions.md`（D-014）；4 个新后端 pytest 文件 + 1 个新 node 测试文件；OpenAPI baseline 仅 +4 新 path（44→48）。

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

- **I. 业务规则内聚，入口只做编排**：PASS。提取/值域/敏感/状态机/SQL 全在 `app/services/long_term_memory.py`；`app/routers/memories.py` 只做 HTTP 适配；前端 `memory-panel.js` 只渲染服务端字段与发请求。跨模块只用公开接口：`require_user`、`SlidingWindowLimiter`、`load_session_for_actor`（`conversation` 公开导出）、`wtt_core.profile` 公开函数；不 import 任何其他模块的私有符号（不 import `corrections._clean_str` 等私有函数，值域校验在自有服务内写纯函数）。
- **II. 模型负责表达，代码负责约束**：PASS。不新增任何 LLM 调用；候选生成是从已校验画像的稳定字段投影；枚举/长度/敏感词/去重/上限全代码硬执行。
- **III. 隔离与隐私默认安全**：PASS。长期记忆是**登录用户资产**：全部接口 `require_user`、SQL 强制 `user_id=?`、越权与不存在统一 404；匿名会话不落库（匿名调接口 401），符合「匿名数据不持久化」；`evidence` 仅为 ≤60 字来源片段供本人查看追溯，不写 `events`、不记日志。
- **IV. 契约先行，写域互斥，离线可验**：PASS。K1–K7 先冻结；baseline 仅 +4 新 path（6 operation）并深度比对；新增 2 表 `CREATE TABLE IF NOT EXISTS` 幂等增量不动既有表；共享文件（`db.py`、`main.py`、`me.html`×2）单一写者顺序改；测试全离线临时库。
- **V. 共享内核克制，实验提取转正**：PASS。不改 `wtt_core/`（只只读复用公开 `clean_field_value`/`is_placeholder`）；不加新框架/外部服务。

**Post-Design Re-check**：Phase 1 完成后复核全部 PASS。新增 2 表 + 1 新路由 + `me.html` 第 5 tab 的必要性与被否方案见 research R2/R3/R6 与 Complexity Tracking。

## Project Structure

### Documentation (this feature)

```text
specs/010-memory-candidates/
├── spec.md                                    # 已生成（US1–US3 / FR-001–013 / SC-001–007；示例与枚举一致）
├── checklists/requirements.md                # 16/16
├── plan.md                                   # 本文件
├── research.md                               # Phase 0：R1–R6
├── data-model.md                             # Phase 1：表结构/字段约束/状态机/端点/Entity.field 索引
├── quickstart.md                             # Phase 1：离线验收命令与端到端剧本
├── contracts/
│   └── memory-contracts.md                   # K1–K7 契约
└── tasks.md                                  # 待 /speckit.tasks；implement 启动门后写 dispatches/
```

### Source Code (repository root)

```text
app/
├── core/
│   ├── config.py                             # additive 1 常量：MEMORY_RATE_USER_PER_MIN（int 60）
│   └── db.py                                 # additive：SCHEMA 末尾 +2 段建表（memory_candidates、long_term_memories）
├── main.py                                   # additive 2 行：import memories + 元组加 memories.router
└── routers/
    └── memories.py                           # 新增：/api/memories 前缀 7 个操作 + 写限流 + 异常映射

app/services/long_term_memory.py              # 新增：字段/枚举/敏感词常量、值校验纯函数、证据片段提取、候选生成与状态机、记忆 CRUD

web/src/memory-panel.js, web/src/memory-panel.css         # 新增 ESM：纯函数 export + 浏览器 DOM 挂载（仅浏览器环境自动 init）
app/static/memory-panel.js, app/static/memory-panel.css  # 新增 IIFE：同名纯函数与挂载
web/me.html, app/templates/me.html                       # 各 additive：1 个 tab 按钮、1 个 section、pane 对应容器、1 css link、1 script 标签

.env.example                                             # additive：MEMORY_RATE_USER_PER_MIN 示例
docs/design/DESIGN-long-term-memory.md                   # 新增规范
docs/README.md / docs/decisions.md                       # +1 行登记 / 追加 D-014

tests/
├── test_long_term_memory.py                 # 新增：US1 服务与状态机/纯函数
├── test_memory_api.py                       # 新增：US1 HTTP + US3 守卫审计（末尾追加）
├── test_memory_manage.py                    # 新增：US2 编辑/删除/清空服务与 HTTP（独立新文件）
├── test_memory_frontend.py                  # 新增：HTML 挂载与双路径静态契约、禁改清单
web/tests/memory-panel.test.js               # 新增 node --test
tests/baseline/openapi-baseline.json         # 有意 additive：仅 +4 新 path（6 operation）
```

**Structure Decision**：业务逻辑独立新模块 `long_term_memory.py`；独立路由 `memories.py`（前缀 `/api/memories`）避免与 `me.py` 已有 `/api/me/memories`（旅游回忆）混淆；`main.py` 显式元组需 +2 行注册（单写者收口）；前端新独立 `memory-panel.js/css` 不碰 `me.js`，只利用 `me.js` 现成的 `.me-tab`/`data-pane` 切 pane 逻辑。

## Foundational Contract Freeze（并行前置）

1. **K1 字段、枚举与值域**：`MEMORY_FIELDS = ("pace", "companions", "interests", "avoid")`；`FIELD_LABELS` = 节奏偏好/常用同伴/兴趣点/避免项；`pace` ∈ `{紧凑,适中,松散}`；`companions` ∈ `{独自,情侣,父母,朋友,带娃}`；列表项为非空字符串、清洗后 1–60 字、去重保序、1–30 项；标量不在枚举 → 候选生成跳过、编辑/确认时抛 `ValueError`；`validate_memory_value(field, value)` 统一校验并返回归一值。
2. **K2 敏感保护**：`SENSITIVE_KEYWORDS` 固定词表（身份证/银行卡/手机号/电话/微信/住址/健康/病史/宗教/佛教/基督教/伊斯兰/政治/党员/同性恋/性取向/怀孕/工资/收入 等，具体在 data-model §2 冻结）；`is_sensitive(text)` 命中即拦截——候选生成阶段跳过该字段/项，确认/编辑时抛 `ValueError`（400）。
3. **K3 表与候选状态机**：`memory_candidates`（`UNIQUE(user_id, session_id, field)`，状态 `pending`/`accepted`/`rejected`）与 `long_term_memories`（`UNIQUE(user_id, field)`）；候选同值已有记忆跳过；已有 rejected 同值跳过（不复活）；异值 upsert 为 `pending`（`kind="update"`）；`confirm`（可带编辑 `value`）写入/覆盖记忆并置 `accepted`（同值重复确认不改 `updated_at`）；`reject` 置 `rejected` 不动记忆。
4. **K4 HTTP 7 操作 / 4 新 path**：`GET /api/memories`、`DELETE /api/memories`、`GET /api/memories/candidates`、`POST /api/memories/candidates`、`POST /api/memories/candidates/{cid}`、`PUT /api/memories/{mid}`、`DELETE /api/memories/{mid}`（参数/响应精确键集合/401/400/404/429 见 data-model §6）；写接口先限流（`MEMORY_RATE_USER_PER_MIN=60`，429 零写库）再解析/校验；body/query `user_id` 一律不采信；`POST /api/memories/candidates` 对不属于自己的 `session_id` 统一 404。
5. **K5 来源追溯**：每条候选含 `session_id`/`created_at`/`evidence`（≤60 字）；每条记忆含 `source_session_id`/`evidence`/`created_at`（首次确认）/`updated_at`（最近更新）；`field_label` 与 `value_text` 始终非空可读；不写 `events`/日志原文。
6. **K6 前端纯函数与挂载**：`web/src/memory-panel.js` 导出 `escapeHtml`/`memoryFieldLabel`/`renderMemoryItem`/`renderCandidateItem`/`formatProvenance`（纯函数转义）；`app/static/memory-panel.js` 同名实现（IIFE）；`web/me.html` 与 `app/templates/me.html` 各加 1 个 `.me-tab[data-pane="longterm"]`、`<section id="pane-longterm" class="pane hidden">`、对应 link/script 标签；不改 `me.js`/`me.css`/`app.js`/`chat.html`/`style.css`；7 入口文件名不变。
7. **K7 契约与离线**：OpenAPI baseline 仅 +4 新 path（`/api/memories` get+delete、`/api/memories/candidates` get+post、`/api/memories/candidates/{cid}` post、`/api/memories/{mid}` put+delete），其余 44 个 path 与 `components` 深度全等；`/api/chat` 9 字段与两次调用、005 会话清单/纠正、007/008/009 回归全绿；默认测试零网络/零 LLM/零 Key、`data/wtt.db` 不存在。

## Parallel Work Slices（Foundational 后可 `[P]`，写域互斥）

| Track | 写域 | 依赖 |
|---|---|---|
| **A. 文档/决策/配置样例** | `docs/design/DESIGN-long-term-memory.md`、`docs/README.md`、`docs/decisions.md`、`.env.example` | K1–K7；不碰代码 |
| **B. DB 表 + 配置 + 记忆核心服务** | `app/core/db.py`（SCHEMA 仅 +2 建表段）、`app/core/config.py`（仅 +1 常量）、`app/services/long_term_memory.py`（新）、`tests/test_long_term_memory.py`（新） | K1–K5；不碰 router/main/evidence/前端 |
| **C. 前端纯函数与 `me.html` 挂载** | `web/src/memory-panel.js`、`web/src/memory-panel.css`、`app/static/memory-panel.js`、`app/static/memory-panel.css`、`web/me.html`、`app/templates/me.html`、`web/tests/memory-panel.test.js`、`tests/test_memory_frontend.py` | K5/K6 冻结后先行（测试全 mock fetch，不依赖后端在线）；不碰 `me.js`/`me.css`/`app.js`/`style.css`/后端 |
| **D. 记忆路由 + main 注册 + baseline + 契约/隔离 API 测试** | `app/routers/memories.py`（新）、`app/main.py`（仅 +2 行）、`tests/test_memory_api.py`（新）、`tests/baseline/openapi-baseline.json` | 依赖 B（服务函数）与 K4/K7；写域与 B、C 互不重叠 |

并行建议：A∥C（文档/前端纯函数部分）可与 B 并行；B 完成后 D（路由/baseline/API 测试）与 C 的收尾并行（C 写前端文件，D 写后端路由/baseline/测试，写域零重叠）。reviewer 分 4 轮：R1（服务底座与纯函数 K1–K3/K5）、R2（后端路由/隔离/限流/baseline K4/K7）、R3（前端纯函数与 me 页集成 K6）、R4（终验写域/回归/证据）。

## Phase 0: Outline & Research

无 `NEEDS CLARIFICATION` 遗留；详见 [research.md](./research.md) R1–R6：
- R1 稳定偏好 4 字段、枚举严格匹配（非枚举跳过不猜）与按字段粒度；
- R2 新路由 `/api/memories` 而非塞进 `me.py`（避开 `/api/me/memories` 旅游回忆冲突）；
- R3 独立新表 + 会话画像只读加载（`load_session_for_actor` 公开接口）不改会话 `profile`；
- R4 候选粒度按字段、列表项在确认/编辑前整体编辑（保证 UNIQUE(user_id, field) 唯一清晰）与状态机设计；
- R5 敏感关键词双闸 + 证据片段 ≤60 字可追溯且不写 `events`；
- R6 前端独立 `memory-panel.js/css` 复用 `me.js` 现成 tab 切换，零改 `me.js`、双路径各自挂载。

## Phase 1: Design & Contracts

- **Data Model**：见 [data-model.md](./data-model.md)（配置、两表 DDL 与 `Entity.field`、值域/敏感词/状态转换表、HTTP 7 操作精确响应键、前端纯函数与 HTML 节点 ID 清单、兼容矩阵）。
- **Contracts**：见 [contracts/memory-contracts.md](./contracts/memory-contracts.md)（K1–K7）。
- **Quickstart**：见 [quickstart.md](./quickstart.md)（离线命令链、10 步端到端剧本、反作弊红线）。
- **当前为计划指南，未实现，命令预期失败（缺新模块/路由/前端文件）。**

## Complexity Tracking

> 无宪法违规。四项有意 additive 变更说明必要性：
> 1. **新增 2 张表（`memory_candidates`、`long_term_memories`）**：候选状态机（待确认/已拒绝不复活）需要持久化中间状态，长期记忆需要独立 `UNIQUE(user_id, field)` 唯一约束；被否：塞进 `sessions.profile`（那是会话级画像，混淆「本次」与「长期」且跨会话反复覆盖）、塞进 `users` JSON 列（失去候选状态隔离与行级唯一约束、改写 users 表语义）、存 `events`（行为流水不适合做可变用户资产、且不应存偏好原文）。
> 2. **新增独立路由文件 `app/routers/memories.py` 并在 `app/main.py` 注册（+2 行）**：`/api/memories` 语义独立清晰；被否：挂 `me.py` `/api/me/long-term-memories`（与已有 `/api/me/memories` 旅游回忆易混、路径冗长），虽然能省 `main.py` 2 行但语义不如独立路由清晰；`main.py` 由单一 owner 收口只加 2 行、baseline 仅 +4 新 path。
> 3. **新增 `memory-panel.js/css` 与 `me.html` 第 5 个 tab（不改 `me.js`）**：管理 UI 落在现有「我的」页符合 spec，不新增第 8 入口；独立文件不触碰 `me.js` 既有逻辑；被否：直接改 `me.js`（双路径 me.js 与模板耦合度高，回归风险大）、在对话页加面板（偏离「我的」资产管理语义且 007/008 面板已复杂）。

## Risks & Mitigations

| 风险 | 缓解 |
|---|---|
| 用户画像里 `pace`/`companions` 非标准枚举（如「慢」「和朋友」）被跳过导致候选少 | 这是**有意保守**：只把明确枚举值变成长期记忆，不猜不归一造新词；文档与 quickstart 用标准枚举样例验收，并在 §7 如实记录 |
| 来源会话不属于当前用户（跨用户拿 session_id 提取） | 只调公开 `load_session_for_actor(session_id, user)`（内部 `WHERE id=? AND user_id=?`），返回 None 统一 404；测试覆盖 |
| 敏感词误伤正常兴趣（如「讲政治历史」） | 词表聚焦明确敏感类别（身份证/手机/住址/健康/宗教/政治人物党派/性取向/收入等），偏保守宁可少记；测试同时验证正常兴趣（古建筑/咖啡馆/美食）不误伤 |
| `me.js` 切 pane 逻辑与新增 tab 冲突 | `me.js` 用 `.me-tab`/`data-pane` 通用切换（`#pane-longterm` 放 DOM 中默认 `hidden`），我们的按钮无 `active`；我们的 `memory-panel.js` 只用 `addEventListener` 监听点击加载数据，不改 `onclick` |
| OpenAPI baseline 意外带入 components/requestBody | POST/PUT 用 `Request` 手动解析 JSON（不用 Pydantic Body 模型），返回路径无新增 components；深度比对 `components` 与 HEAD 完全相等 |
| 证据片段泄露整段对话 | `evidence` 上限 60 字且只截单条用户消息窗口，不写 `events`/日志，本人接口才返回；隐私测试断言 `events` 表行数与内容不变 |
