# Implementation Plan: 多源证据模型与交叉验证展示

**Branch**: `parent/dialogue-guidance-eval`（规格目录 `007-source-evidence`；本次未创建独立 Git 分支，`.specify/extensions.yml` 无分支钩子） | **Date**: 2026-12-25 | **Spec**: [spec.md](./spec.md)

> 生成说明：orchestrator 的 shell 白名单不能运行 `.specify/scripts/powershell/setup-plan.ps1`/模板解析脚本，路径与分支按 `.specify/feature.json`、git 与 speckit 约定手动解析；`.specify/extensions.yml` 不存在（无 before/after 钩子或扩展/预设层），章节结构对齐已通过验收的 `specs/005-known-info-list/plan.md` 与 `specs/006-city-data-pack/plan.md`。本文件与 research/data-model/contracts/quickstart 是 `/speckit.plan` Phase 0/1 设计产物，**尚未实现、未跑测试**；`tasks.md` 待 `/speckit.tasks`，implement 仍需任务书人工批准启动门。

## Summary

在 006 已交付城市数据包（数据集级来源/时间）的基础上，交付 G2 第 2 个特性：**单条结论级的多源证据模型与交叉验证展示**。证据记录强制携带**来源名称、证据时间与口径、链接或出处说明、客观/主观类型、可信度等级、演示标识（`is_demo`）**，绑定 `(city, name)`（城市 + 对象名）与事实维度。起步只走**离线 JSON 人工导入（CLI）**：先整批硬校验（13 个封闭错误码，校验失败零开库零写入），单事务原子 upsert（唯一键去重/更正，防同源自相残杀与重复导入），持久化到一张新表 `evidence_records`（`CREATE TABLE IF NOT EXISTS` 幂等向后兼容）。

交叉验证由纯 Python 确定性函数计算（零 LLM）：同一 `(city, name, dimension)` 下把**客观证据**与**主观证据**分开算子状态（一致 / 客观冲突 / 主观分歧 / 单一来源 / 暂无证据），再汇总出维度主状态 `status` 与双块详情 `objective`/`subjective`，并附带全部参与来源的 `citations`（含出处/时间/类型/可信度/演示标签）。展示上：
1. 新增**唯一一个只读 HTTP 端点** `GET /api/evidence`（薄 router `app/routers/evidence.py`，`main.py` additive 一行 include），返回证据交叉验证汇总与来源引用；OpenAPI baseline 仅 additive 增加这一条路径，`/api/chat` 等所有既有路径 schema 零变化。
2. 对话页侧栏新增「来源与交叉验证」面板（沿用 005 `known-info` 的双路径落点：`web/chat.html` + `web/src/evidence.{js,css}` 与 `app/templates/chat.html` + `app/static/evidence.{js,css}`，模块自挂载，**不改 `app.js`**），拉取只读接口渲染五种状态徽章、冲突双方来源并列、演示标签、安全转义文本与 `http(s)` 外链。新增只读推荐/详情接口参数不改——面板按城市/对象名查询即覆盖推荐/景点详情与对话配套查看场景。
3. 对话智能体喂料增强：`BuiltinAgent._facts_block` 在原名录块后追加真实证据来源摘要（`build_prompt_evidence_text`，库中无证据或表不存在时返回空串，保持既有 prompt 字节不变），提示只引用给定真实来源、冲突如实说明；模型漏提来源时侧栏来源面板仍完整展示真实出处与冲突状态。

不采爬虫/逆向 MCP、不做信源权重自学习、不改推荐打分/行程排序/004 引导与 005 纠正、不让 LLM 自动抽证据直接入库、不引新依赖、默认测试离线零真实 LLM/网络/`data/wtt.db`。

## Technical Context

**Language/Version**: Python >=3.13（环境 CPython 3.14.x）；前端为既有 Vite 多页原生 ES Module JS/CSS + 模板回落原生 script，无新框架。

**Primary Dependencies**: FastAPI（既有）、pytest（既有）、Node `node --test`（前端纯函数测试）；Python 端只用 stdlib（`json/sqlite3/re/datetime`）；**无新增第三方依赖**。

**Storage**: 新增**一张表** `evidence_records`（在 `app/core/db.py::SCHEMA` 中以 `CREATE TABLE IF NOT EXISTS` + `UNIQUE(city, name, dimension, source_name, source_url, source_ref)` 定义，`init_db()` 幂等建表，向后兼容老库）；带唯一约束的左前缀索引直接服务 `(city, name, dimension)` 查询，不再建多余索引。演示/人工导入 JSON 文件放仓库静态目录（`data/evidence/`）。测试全走 `tests/conftest.py` 临时库。

**Testing**: 后端新增独立离线 pytest 文件（临时库/TestClient/假 LLM），前端新增 `node --test web/tests/evidence.test.js`（纯函数 `escapeHtml`/`safeUrl`/`statusLabel` 等）与新增 Python 契约测试 `tests/test_evidence_frontend.py`（核对 HTML/脚本接线与只读端点，不改既有测试断言）；既有 `test_openapi_contract.py` 在 baseline **仅 additive 加 `/api/evidence`** 后通过，`walks.test.js`/`test_frontend_contract.py` 原样通过。pytest 一律 `-o addopts=""`。

**Target Platform**: 本地单进程同源 Web 应用；证据导入为离线 CLI（与 006 同模式），查询接口同源只读。

**Project Type**: 后端证据治理/交叉验证服务 + 1 个只读 HTTP 查询端点 + 对话页侧栏展示面板 + 提示词喂料追加。

**Performance Goals**: 单景点 5 维证据查询与交叉验证为本地索引读取 + 内存集合运算（<10ms 级）；侧栏每次刷新只发 1 个只读 GET 请求，零额外模型调用；对话主路径只在现有 `_facts_block` 内多做一次本地只读查询（无证据时返回空串）。

**Constraints**:

- **`/api/chat` 与推荐/行程 schema 零变化**：`/api/chat` 请求/响应 9 字段不动；`/api/recommend` 与 `/api/itinerary` 不加字段；只新增只读 `GET /api/evidence`（OpenAPI baseline 仅 additive 加这一条路径并核 diff）。
- **不改算法**：`recommend.py` 打分公式/权重/排序、`itinerary.py` 排序、004 guidance/simulation/门禁、005 profile/corrections 一律不改；`agent_facts.py` 不改（新证据块写在 `evidence.py`，只在 `agent_runtime.py` 的 `_facts_block` 做最小 additive 追加）。
- **代码负责约束**：五元元数据（来源名/时间/出处/类型/可信度）、演示一致性、URL 协议安全、事实维度值域由服务端代码硬校验；交叉验证由确定性代码算，不靠提示词让模型判断冲突。
- **冲突与演示诚实**：客观冲突必须并列双方来源（`citations` 含全部参与记录），不静默二选一；`is_demo` 与 `source_kind=="demo"` 强一致，演示来源全程展示「演示」标签，纯演示组附 `demo_only=true` 提示。
- **多城市隔离**：证据写入/查询强制 `city` 非空且绑定 `(city, name)`；查证据接口不会把数据写进 `attractions`、不会扩大 `cities` 支持城市集合。
- **前端安全**：所有来源文本与摘要经 `escapeHtml` 转义；链接仅允许 `http:`/`https:`（JS `safeUrl` 二次拦截），加 `rel="noopener noreferrer"`；不引入 `innerHTML` 直接拼未转义文本。
- **默认离线**：零真实 LLM、零网络、零媒体平台请求、零真实 `data/wtt.db` 读写；不新增依赖。

**Scale/Scope**: 1 个新证据服务模块（`app/services/evidence.py`）+ 1 个新薄只读 router（`app/routers/evidence.py`）+ 1 个离线导入 CLI（`app/scripts/import_evidence.py`）+ `app/core/db.py` 一段 `CREATE TABLE IF NOT EXISTS` + `app/main.py` 两行 additive（import 与 include 列表加一项）+ `agent_runtime.py` `_facts_block` 约 6 行 additive 追加 + 1 份演示/官方示例 JSON（`data/evidence/demo-samples.json`）+ 双路径对话页侧栏 HTML/4 个新静态文件 + 4 个新后端测试文件 + 1 个前端 `node --test` 测试 + OpenAPI baseline 有意 additive 一条路径 + `docs/design/` 与 `docs/decisions.md`（D-011）文档。

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

- **I. 业务规则内聚，入口只做编排**：PASS。证据校验/upsert/查询/交叉验证/引用组装全在 `app/services/evidence.py`；router `app/routers/evidence.py` 只校验 query 参数、调服务、组响应；CLI 只读 JSON 文件调服务打印退出码；前端模块只渲染服务端已算好的状态与引用（不重算冲突逻辑）。
- **II. 模型负责表达，代码负责约束**：PASS。字段五元元数据、枚举/值域、URL 协议、演示一致由代码硬校验；交叉验证为纯函数；`build_prompt_evidence_text` 给模型的来源标识全部来自库内真实记录，并附「只引用给定来源、不编 URL/时间」硬约束；侧栏引用由服务端结构化数据兜底，不依赖模型自觉。
- **III. 隔离与隐私默认安全**：PASS。证据按 `(city, name)` 组合绑定，查询参数强制 `city` 校验（防跨城同名串）；证据为公开非个人数据（不涉 `user_id` 资产），只读 GET 不写库；不写 `events` 原文；URL 协议白名单防 `javascript:` XSS，前端 `escapeHtml` 防注入。
- **IV. 契约先行，写域互斥，离线可验**：PASS。K1–K7 契约先冻结（字段/唯一键/校验错误码/交叉验证规则/GET 端点/前端模型契约）；OpenAPI baseline 仅有意 additive 加 `GET /api/evidence` 并用 diff 核验，`/api/chat` 等既有路径 schema 不动；共享文件（`app/core/db.py`、`app/main.py`、`app/services/agent_runtime.py`、两份 `chat.html`）在各自任务里单一负责人顺序改，不并行争抢；默认临时库离线。
- **V. 共享内核克制，实验提取转正**：PASS。不改 `wtt_core/`（证据依赖 DB，不是纯无依赖内核，放 app 层）；不搬 `experiments/`；演示来源明确标 `is_demo`/`demo` 来源类型并在文档写清演示≠真实平台评价，未接任何未实测协议。

**Post-Design Re-check**：Phase 1 产物完成后复核仍全部 PASS；新增 1 张只增不改的旧库兼容表、1 个只读 GET 端点，必要性与被否方案（纯文件不建表 / 在线导入写端点 / 改 `/api/chat` 带 evidence 字段）见 research R1/R3/R5 与 Complexity Tracking；无未说明的宪法违规或新外部服务。

## Project Structure

### Documentation (this feature)

```text
specs/007-source-evidence/
├── spec.md                                  # /speckit.specify 已生成
├── checklists/requirements.md              # 规格质量清单（16/16）
├── plan.md                                  # 本文件
├── research.md                              # Phase 0：表/字段值域/导入通道/交叉验证规则/端点与展示落点/模型喂料决策
├── data-model.md                            # Phase 1：EvidenceRecord/批次/表结构/交叉验证块/引用/错误码/字段约束索引
├── quickstart.md                            # Phase 1：离线验收与端到端剧本（实施后执行）
├── contracts/
│   └── evidence-contracts.md                # K1–K7 证据输入/导入/交叉验证/GET 端点/前端契约/模型喂料/隔离契约
└── tasks.md                                 # 待 /speckit.tasks；implement 启动门后写 dispatches/
```

### Source Code (repository root)

```text
app/
├── core/
│   └── db.py                                # additive：SCHEMA 加 evidence_records（CREATE TABLE IF NOT EXISTS + UNIQUE）
├── main.py                                  # additive：import evidence router + include_router（其余不动）
├── routers/
│   └── evidence.py                          # 新增薄只读 router：GET /api/evidence
├── services/
│   ├── evidence.py                          # 新增：校验/导入/查询/交叉验证/引用组装/build_prompt_evidence_text（纯 stdlib + db.connect）
│   └── agent_runtime.py                     # 仅 BuiltinAgent._facts_block 末尾 additive 追加证据来源文本（无证据时原样）
└── scripts/
    └── import_evidence.py                   # 新增离线 CLI：python -m app.scripts.import_evidence --file <json> [--check-only]

data/
└── evidence/
    └── demo-samples.json                    # 新增示例批次：真实官方名录客观证据（is_demo=false）+ 显式 is_demo=true 演示证据（含一致/冲突/分歧样例）

web/
├── chat.html                                # additive：侧栏来源面板容器 + evidence.css + /src/evidence.js module（入口文件名不变）
└── src/
    ├── evidence.js                          # 新增：纯渲染函数（导出供 node --test）+ 浏览器自挂载；不改 app.js
    └── evidence.css                         # 新增：面板样式（不碰共享 style.css）

app/
├── templates/chat.html                      # additive：侧栏来源面板容器 + /static/evidence.css + /static/evidence.js
└── static/
    ├── evidence.js                          # 新增：非 module 版同源渲染脚本（自挂载）
    └── evidence.css                         # 新增：同源样式

tests/
├── test_evidence_model.py                   # 新增：字段校验 12+ 类坏包/13 错误码/演示一致性/URL 安全/导入原子与 upsert 幂等/重启保留
├── test_evidence_crosscheck.py              # 新增：5 状态 × 客观/主观分块/混合/纯演示/跨城同名隔离（≥20 场景）
├── test_evidence_api.py                     # 新增：GET /api/evidence 参数过滤/400/跨城隔离/不扩大城市注册表/与库内一致；/api/chat schema 不变
├── test_evidence_frontend.py                # 新增：两份 chat.html 与 evidence JS/CSS 接线、冻结端点字符串、7 入口不变
├── test_evidence_cli_prompt.py              # 新增：导入 CLI（--check-only/导入退出码/临时库幂等）与 _facts_block 来源文本/无证据原样不变
web/tests/
└── evidence.test.js                         # 新增 node --test：escapeHtml/safeUrl/statusLabel/渲染 HTML 转义与演示标签

tests/baseline/openapi-baseline.json         # 有意 additive：仅新增 /api/evidence GET（git diff 核验无其他路径变动）
```

**Structure Decision**：沿用 005 会话页模块面板与 006 服务+CLI 模式。证据逻辑集中在独立新文件 `app/services/evidence.py`，不塞进 `agent_facts.py`/`recommend.py`；共享文件只作最小 additive（`db.py` 一段建表 SQL、`main.py` 一行 import 加 router 名与 include 元组加一项、`agent_runtime.py` 一个函数内追加、`chat.html` 两处面板容器与资源标签），`app.js`、`style.css`、既有测试文件全部不碰。前端新增独立模块自挂载，避免改动 `app.js` 中的渲染与事件逻辑。

## Foundational Contract Freeze（并行前置）

实现任务派发前先冻结（详见 [contracts/evidence-contracts.md](./contracts/evidence-contracts.md) 与 [data-model.md](./data-model.md)）：

1. **K1 字段与值域**：`DIMENSIONS` 5 个（`ticket_free/level/crowd/transport/experience`）及各自 `value` 值域；`evidence_type ∈ {objective, subjective}`；`source_kind ∈ {official, manual, demo}`；`time_basis ∈ {published, collected, effective}`；`credibility ∈ {high, medium, low}`；`is_demo` 必须为布尔且与 `source_kind=="demo"` 强一致；`source_url`/`source_ref` 至少一项非空，`source_url` 只允许 `http(s)://`（`is_demo=true` 时额外允许 `demo://`）。
2. **K2 批次与校验**：JSON `{"version":"1.0","items":[...]}`（1–500 条）；13 个固定错误码（`invalid_payload/invalid_version/empty_batch/batch_too_large/missing_field/invalid_type/invalid_enum/out_of_range/invalid_time/invalid_url/inconsistent_demo_flag/duplicate_in_batch/db_error`）；`index` 为 1 起始条目序号；非空校验失败零开库。
3. **K3 导入与幂等**：唯一键 `(city, name, dimension, source_name, source_url, source_ref)`；批内重复键直接拒绝 `duplicate_in_batch`；与库内同键 → upsert 更新允许字段（保留 `id`/`created_at`、刷新 `updated_at`），单事务 SAVEPOINT，异常整体回滚；重启后可查。
4. **K4 交叉验证规则**：客观组 `O` 与主观组 `S` 分别算子状态（客观分歧值 → `conflicting`；主观分歧值 → `divergent_opinion`；1 值且多 `source_name` → `consistent`；1 值 1 来源 → `single_source`；空 → `empty`）。维度主 `status`：都空→`empty`；`O` 冲突→`conflicting`；`O` 非空→取 `O.status`；`O` 空→取 `S.status`。`citations` 始终含该维度**全部**记录（含冲突双方与演示记录）；`demo_only` 标识全组皆演示。`status` 与 `value` 的中文标签由服务端常量给出，前端只显示不另判规则。
5. **K5 `GET /api/evidence` 与 OpenAPI**：query `city?/name?/dimension?/limit?`（`city` 与 `name` 可独立或组合过滤；`limit` 默认 `"50"`，手动转整数须 1–200；非法 `dimension` 或非法/越界 `limit` 一律返回 400；都不传过滤条件时按组字典序返回前 `limit` 组），返回 `{ok, filters, total_groups, groups}` 结构；只读、零 LLM、不碰 `cities` 缓存；`main.py` additive include；baseline 只增 `/api/evidence`。
6. **K6 前端模块与 XSS 契约**：容器 id `source-evidence-panel`（或子容器固定 id），两份 chat.html 各自加载对应 `evidence.js/css`；纯函数导出 `escapeHtml(text)`、`safeUrl(url, isDemo)`、`statusBadgeClass(status)`、`renderEvidenceGroup(group)`；无证据显示空态，冲突组展示双方来源卡片；URL 链接只给 `http/https`（或 `is_demo` 的 `demo://` 展示为纯文本不跳转外链）。
7. **K7 模型喂料与隔离**：`build_prompt_evidence_text(city)` 只取该 `city` 的证据；无记录或表不存在返回 `""`；有记录时输出含真实 `source_name`、时间、`credibility` 与冲突状态说明的文本块，并带「仅引用上述真实来源名、不编造链接或日期、冲突需如实提及」指令；不修改 `_merge_profile`/guidance/两次模型调用；导入证据不触发 `attractions` 变化、不改 `cities.city_names()`。

## Parallel Work Slices（Foundational 后可 `[P]`，写域互斥）

| Track | 写域 | 依赖 |
|---|---|---|
| **A. 规范/决策文档 + 示例 JSON 数据** | `docs/design/DESIGN-source-evidence.md`、`docs/README.md`、`docs/decisions.md`、`data/evidence/demo-samples.json` | K1–K4 冻结；不碰代码与测试（示例 JSON 需 K1–K3 后用 `import_evidence_batch` 验证） |
| **B. 核心证据服务 + 单测** | `app/services/evidence.py`（校验/导入/交叉验证/查询/`build_prompt_evidence_text` 全部服务逻辑）、`app/core/db.py`（仅 additive 建表段）、`tests/test_evidence_model.py`、`tests/test_evidence_crosscheck.py` | K1–K4 冻结；不碰 router/main/agent_runtime/前端 |
| **C. 只读 API + OpenAPI additive** | `app/routers/evidence.py`、`app/main.py`、`tests/test_evidence_api.py`、`tests/baseline/openapi-baseline.json` | 依赖 B 的 `build_cross_checks` 接口与 K5（可在 B 后或按签名先行再联调；单 owner 串行更稳） |
| **D. 前端来源面板（双路径静态文件 + HTML + 测试）** | `web/chat.html`、`web/src/evidence.js`、`web/src/evidence.css`、`app/templates/chat.html`、`app/static/evidence.js`、`app/static/evidence.css`、`web/tests/evidence.test.js`、`tests/test_evidence_frontend.py` | K5/K6 形状冻结后可先行（纯函数测试不依赖后端）；联调在 C 后；不碰 `app.js`/`walks`/`test_frontend_contract.py` |
| **E. CLI + 模型喂料追加** | `app/scripts/import_evidence.py`、`app/services/agent_runtime.py`（仅 `_facts_block`）、`tests/test_evidence_cli_prompt.py` | 依赖 B；不碰 C/D 文件 |

并行建议：Foundational 后 **B 与 D 与 A 文档部分**可并行（写域完全不重叠）；B 完成后 **C** 与 **E** 可并行（C 改 router/main/baseline/`test_evidence_api.py`，E 改 script/`agent_runtime.py`/`test_evidence_cli_prompt.py`——写域零重叠），D 前端联调在 C 后进行；reviewer 合并审「后端服务+API+CLI+喂料」与「前端面板+契约」或单包合并审，orchestrator 汇总。`/speckit.tasks` 确定 T-ID 与 `[P]`，implement 仍需人工批准启动门。

## Phase 0: Outline & Research

无 `NEEDS CLARIFICATION` 遗留（持久化、维度值域、导入通道、交叉验证算法、查询端点与 UI 落点、模型喂料均有基于现有代码的合理默认与被否方案）。详见 [research.md](./research.md)：

1. **单表 `evidence_records` + 幂等 `CREATE TABLE IF NOT EXISTS`**（R1）：来源字段冗余在每行（来源不是独立维护实体），带 `UNIQUE(city,name,dimension,source_name,source_url,source_ref)` 实现同来源更正 upsert 与天然索引；优于两表 join 或纯 JSON 文件不持久。
2. **结构化 `value` 编码 + 可读 `summary` 双字段**（R2）：交叉验证只比较确定性 `value` 编码（如 `free`/`paid`），不对中文自由文本做模糊字符串相等，避免「免费」与「免费开放」被判冲突；`summary` 负责展示细节。
3. **导入走离线 JSON + CLI，不加 HTTP 写端点**（R3）：沿用 006 模式，避免后台管理鉴权/CSRF/文件上传写面；JSON 比 CSV 更适合含 URL/中文摘要/多可选字段的证据。
4. **交叉验证客观/主观分块 + 固定优先级汇总状态**（R4）：保证客观冲突一定显式升级、主观分歧不污染客观事实判定，且 `citations` 永远带全量来源。
5. **只读 `GET /api/evidence` + 对话页独立侧栏面板，不改 `/api/chat` 与 `app.js`**（R5）：新 GET 对公开数据无副作用、无鉴权越权面（非用户资产）；侧栏自挂载模块复用 005 已验证的接入位但省去改 `app.js`；OpenAPI baseline 仅 additive 一条路径。
6. **模型喂料在 `_facts_block` 追加证据段**（R6）：`BuiltinAgent` 单次调用内多给真实来源上下文，不新增 LLM 调用；无证据时 prompt 字节不变，保护 `test_agent_facts.py` 与既有断言。

## Phase 1: Design & Contracts

- **Data Model**：见 [data-model.md](./data-model.md)。实体与表列一一对应：`evidence_records` 17 列、13 个校验错误码、`DimensionCrossCheck`/`BlockSummary`/`SourceCitation`/`ImportResult` JSON 结构、`Entity.field` 字段约束索引与状态转移（upsert 更新规则）。
- **Contracts**：见 [contracts/evidence-contracts.md](./contracts/evidence-contracts.md) K1–K7：输入批次 JSON、导入/校验结果、`GET /api/evidence` 请求/响应/400 与 additive baseline 更新规则、前端纯函数与 DOM 契约、模型喂料契约、多城市隔离与公开契约零变化保证。
- **Quickstart**：见 [quickstart.md](./quickstart.md)：实施后离线跑新增测试 + 全量回归 + walks/build/契约、示例 JSON `--check-only` 与临时库导入、端到端剧本（坏包零写入/冲突并列/演示标识/跨城隔离/模型喂料真实来源/无证据 prompt 不变/`data/wtt.db` 缺席）。**当前为计划指南，代码未实现，命令预期失败，不作为通过证据。**

## Complexity Tracking

> 无宪法违规（已逐条核对五条原则）。有两项**有意的 additive 变更**在此说明必要性（非违规豁免）：
> 1. **新增 1 个只读 GET 端点 `GET /api/evidence`（并 additive 更新 OpenAPI baseline）**：比「改 `/api/chat` 响应塞 evidence 字段」更简单且不破坏 004/005 公开契约与基线测试；比「把证据硬塞进现有行程 stops JSON」解耦更好（不混行程算法与证据查询）。无新增写端点、无鉴权/越权面。
> 2. **新增 1 张 `evidence_records` 表**：`CREATE TABLE IF NOT EXISTS` 幂等、不动任何旧表数据，符合 constitution IV「幂等、向后兼容的增量迁移」；证据需跨进程/重启保留与按 `(city,name,dimension)` 索引查询，纯文件每次全量扫读劣于一张表，因此优于纯文件持久化。被否的在线导入 POST 端点见 research R3。

## Risks & Mitigations

| 风险 | 缓解 |
|---|---|
| 动 `app/core/db.py`/`main.py`/`agent_runtime.py` 影响既有测试或 schema | 全部为幂等/additive 追加；无证据时 `_facts_block` 返回原字符串；baseline 更新后核 `git diff` 只多 `/api/evidence`；T014 级全量回归 + 契约测试把关 |
| 客观与主观混在一起导致误报冲突或冲突被漏掉 | 客观/主观分开算子块 `objective`/`subjective`，主状态优先级写死在 K4 并有 ≥20 场景测试逐一断言；`citations` 永远全量保留 |
| 中文文本差异造成「假冲突」（如「免费」vs「免票」） | `value` 用受控编码枚举（`free`/`paid` 等）判一致性，自然语言细节放 `summary` 展示（R2） |
| 演示数据被当成真实平台背书 | `is_demo` 布尔强校验且与 `source_kind=="demo"` 绑定（不一致报错 `inconsistent_demo_flag`）；`citations` 每条带 `is_demo`、前端渲染「演示」徽章；`demo_only=true` 时显示提示 |
| XSS（来源 URL `javascript:`、摘要含 `<script>`） | 导入校验 URL 协议白名单（`http/https`，demo 允许 `demo://`）；前端 `escapeHtml` + `safeUrl` 双重拦截并有 `node --test` 注入测试 |
| 证据导入被误以为扩充城市支持范围 | 导入只写 `evidence_records`，不改 `attractions`，`test_evidence_api.py` 断言 `cities.city_names()` 不因证据导入变化 |
| 跨城同名证据串挂 | 所有查询/唯一键/引用都带 `city`；`GET /api/evidence` 过滤按 `city` 精确匹配；跨城隔离测试覆盖 |
| 前端双路径（`app/static` vs `web/src`）漂移或破坏 7 入口 | 两份 `chat.html` 只做 additive 容器与资源标签；新 Python 契约测试 + `test_frontend_contract.py` 原样通过 + `pnpm build` + `node --test` 双重验证 |
| OpenAPI baseline 重生成带入意外差异 | 优先只把新端点 schema 片段插入 baseline 或 `--update-baseline` 后立即 `git diff` 逐行核对仅 `/api/evidence` 新增；非 additive 差异回退 |
