# Implementation Plan: 已获知信息清单（可读、可纠正）

**Branch**: `parent/dialogue-guidance-eval`（规格目录 `005-known-info-list`；本次未创建独立 Git 分支，`.specify/extensions.yml` 无分支钩子） | **Date**: 2026-12-24 | **Spec**: [spec.md](./spec.md)

> 生成说明：锁定 orchestrator 的 shell 白名单不能运行 `.specify/scripts/powershell/setup-plan.ps1`/模板解析脚本，路径与分支按 `.specify/feature.json`、git 与 speckit 约定手动解析；`.specify/extensions.yml` 不存在（无 before/after 钩子或扩展/预设层），章节结构对齐同版本 speckit 1.5.1、同日生成并通过 reviewer 验收的 `specs/004-dialogue-guidance-eval/plan.md`。本文件与 research/data-model/contracts/quickstart 是 `/speckit.plan` Phase 0/1 设计产物，**尚未实现、未跑测试**；`tasks.md` 待 `/speckit.tasks`，implement 仍需任务书人工批准启动门。

## Summary

在 004 已把对话引导、画像合并、缺口识别做对的基础上，交付 G1 第二个特性：在现有 Web 对话界面侧边/对应区域展示“系统已获知的画像事实 + 仍缺关键信息”清单，并允许用户直接**修改 / 新增 / 删除 / 撤回**错误或过时字段。纠正经字段白名单、值校验、会话归属与匿名 TTL 边界后，以**零额外 LLM 调用**的确定性服务写回当前会话画像，复用既有 `_merge_profile`/`_remove`/校验与 `public_profile`，使后续对话引导、推荐、行程读取立即使用修正值、旧值不复活。

新增**一个**会话作用域结构化纠正写端点（独立薄 router + `main.py` additive include），读清单复用现有 `/api/chat`、`GET /api/session/{sid}` 的 `profile/summary/ready` 与一个纯视图函数；**不**复用 `/api/me/profile`（那是 `require_user` 的账号资料 `users.nickname/avatar_url/city/bio`，非旅行会话画像），**不**把清单编辑退化为自然语言 `/api/chat`（保留其既有纠正能力，但结构化操作需确定性校验/越权拒绝）。不建表、不迁移、不做长期记忆（G3）、反馈自学习（G2）、生成式 UI/地图（G4）；小程序 mvp 下游复用，不在本期强制交付。

## Technical Context

**Language/Version**: Python >=3.13（当前环境 CPython 3.14.x）；前端为既有 Vite 多页 + 原生 JS/CSS（无新框架）。

**Primary Dependencies**: FastAPI、Pydantic v2、pytest、标准库；**无新增第三方依赖**。

**Storage**: **不新增数据库表/迁移**。登录会话走既有 `sessions`/库存储（`app/services/conversation/store.py`、`history.py`），匿名会话走进程内存 TTL（`_ANON_SESSIONS`/`_anon_get`/`ANON_TTL`/`_ANON_LOCK`）；测试用 `tests/conftest.py` autouse 临时/内存库，不触真实 `data/wtt.db`。

**Testing**: 新增后端离线 pytest（假模型/TestClient/临时库）+ 既有对话/画像/契约回归；前端 `node --test web/tests/walks.test.js`、`cd web && pnpm build`、`test_frontend_contract.py`、`test_openapi_contract.py`。默认零真实 LLM/网络/业务库。

**Target Platform**: 本地/单机单进程同源 Web 应用（后端托管前端构建产物，dev 前端代理 `/api`）；本期是 004 之后**首个含 Web 对话页 UI 改动**的特性（004 为纯后端/评估，未动前端）。

**Project Type**: Web 全栈（会话画像读视图 + 纠正服务/端点 + 现有对话页清单组件）。

**Performance Goals**: 清单视图构建与纠正合并为纯 Python/内存操作，单次 <10ms、不新增网络或模型调用；写后响应直接返回最新画像/清单，前端无需重开会话。

**Constraints**:

- 不改 `POST /api/chat` 请求/响应字段与“抽取+回复”两次模型调用；004 C1/C3/C9 与 guidance/orchestrator/prompts/policies 行为保持。
- 复用而非修改 `wtt_core/profile.py`（`PROFILE_FIELDS/LIST_FIELDS/MOTIVATIONS/public_profile/clean_field_value`）；可编辑白名单 `EDITABLE_FIELDS` 与纠正 op 在 app 层定义，不膨胀共享内核。
- 纠正/撤回复用 `_merge_profile`/`_remove`/`primary/hours/intensity` 校验；标量清空仅在显式纠正服务内受控 `pop`，**不改聊天抽取合并语义**。
- 写归属：匿名仅内存 TTL、不触库；登录按 `user_id` 作用域；跨用户/无归属 403/404；不得照搬只读 `GET /api/session` 的无校验理由到写操作。
- 公开契约 additive：新端点/可选响应字段有意更新 OpenAPI baseline + 前端契约/walks；不绕过契约测试；7 个入口 HTML 与 `assets/` 文件名契约不变。
- 非目标：长期记忆/记忆审批（G3）、信源权重自学习（G2）、生成式卡片/地图/图片（G4）、推荐/行程/004 引导模拟门禁算法改动、小程序 mvp 同步编辑。

**Scale/Scope**: 2 个新后端服务模块（视图、纠正）+ 1 个新薄 router + `main.py` 一行 additive include + 现有对话页模板/静态资源增量 + 3 个新后端测试文件 + 前端 walks/契约增量；无新表、无新依赖、无新常驻服务。

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

- **I. 业务规则内聚，入口只做编排**：PASS。清单分组/缺口纯函数与纠正合并/校验/归属在 `app/services/conversation/`（`known_info.py`、`corrections.py`，复用 `profile.py`/`store.py`）；新 router `session_profile.py` 只做参数、鉴权依赖、调服务、组响应；不把业务规则写进路由或页面 JS。
- **II. 模型负责表达，代码负责约束**：PASS。字段白名单、op/形态/值校验、`primary/hours/intensity` 归一、列表 `_remove`/标量清空、归属与匿名边界全部服务端确定性执行；结构化纠正零额外 LLM 调用，不依赖提示词让模型“自觉改对”；聊天自然语言纠正作为既有通道保留，不替代确定性写。
- **III. 隔离与隐私默认安全**：PASS。`public_profile` 剔 `_`；纠正拒绝内部/策略/评估字段；匿名仅进程内存 TTL、不写库不跨重启，登录按 `user_id` 过滤，跨用户写 403/404、匿名落库 0；不写行为事件原文、不回显密钥；机构接管轮本地纠正不覆盖机构回复。写归属比只读 `GET /api/session` 更强（R4/K5）。
- **IV. 契约先行，写域互斥，离线可验**：PASS。K1–K6 契约先冻结；新端点/可选字段 additive 并有意更新 OpenAPI/前端 baseline 与测试；后端新增独立测试文件、前端 additive 扩展 walks/契约（不弱化既有断言）；默认假模型/临时库离线；共享文件 `main.py`、`store.py`（如需最小归属辅助）、OpenAPI baseline、对话页静态资源在切片内单一负责人收口。
- **V. 共享内核克制，实验提取转正**：PASS。**不修改 `wtt_core/`**，只复用其纯常量/函数（满足“被 2+ 项目使用、无 app.* 依赖”的既有准入）；`EDITABLE_FIELDS`/纠正 op/视图放在 app 层；不整目录搬迁 experiments/genui/spike；小程序仅经 `wtt_core`/`/api/context` 下游复用，不把 mvp 代码或探针直接并入生产 Web。

**Post-Design Re-check**：Phase 1（research/data-model/contracts/quickstart）完成后复核仍全部 PASS；唯一新增 HTTP 写面已在 research R1/R4 与 Complexity Tracking 论证（相对 `/api/me/profile` 与纯自然语言 `/api/chat` 被否方案），无未说明的宪法违规或新外部服务。

## Project Structure

### Documentation (this feature)

```text
specs/005-known-info-list/
├── spec.md                                  # /speckit.specify 已生成（31/… 不适用；005 新特性）
├── checklists/requirements.md              # 规格质量清单（13/13）
├── plan.md                                  # 本文件（/speckit.plan Phase 0/1）
├── research.md                              # Phase 0：通道/合并/读模型/归属/落点决策与被否方案
├── data-model.md                            # Phase 1：KnownInfoView/ProfileCorrection/归属模型/字段索引
├── quickstart.md                            # Phase 1：离线验收与端到端脚本化剧本（实施后执行）
├── contracts/
│   └── known-info-contracts.md              # K1–K6 会话清单读模型 + 纠正写契约（additive）
└── tasks.md                                 # 待 /speckit.tasks 生成；implement 启动门后写 dispatches/
```

### Source Code (repository root)

```text
app/
├── main.py                                  # additive：include 新 session_profile router（一行，共享文件单负责人）
├── routers/
│   ├── chat.py                              # 不改（004 冻结；/api/chat 契约不变）
│   ├── me.py                                # 不改（/api/me/profile 是账号资料，非会话画像）
│   └── session_profile.py                   # 新增薄 router：POST /api/session/{sid}/corrections（+可选 GET known-info），current_user_optional
├── services/
│   └── conversation/
│       ├── known_info.py                    # 新增纯函数：build_known_info_view / 缺口谓词 / 中文 label / 分组
│       ├── corrections.py                   # 新增：EDITABLE_FIELDS、CorrectionOp、整批校验、apply_profile_corrections（合并/_remove/标量 clear pop）、归属加载编排
│       ├── profile.py                       # 复用不改：_merge_profile/_is_ready/_norm_hours；LIST_FIELDS/MOTIVATIONS/PROFILE_FIELDS 经 wtt_core re-export
│       ├── store.py                         # 可能最小 additive：归属感知加载（匿名 _anon_get/内存 vs 登录 user_id 作用域）；不改公开 load/save 语义
│       ├── orchestrator.py / guidance.py / prompts.py / policies.py  # 不改（004 引导/抽取/兜底冻结）
│       └── __init__.py                      # 复用既有导出；如需导出新服务函数，additive 增补
├── templates/
│   └── chat.html                            # 现有对话页：侧边/对应区域清单 + 纠正/撤回控件（不重命名 7 入口）
└── static/                                  # 现有对话页 JS/CSS 增量（清单渲染、纠正→确认→刷新、错误提示）；不引重框架/模型直吐 HTML

tests/
├── test_known_info_view.py                  # 新增：分组/空态/最小暴露/缺口与 _is_ready·guidance 字段子集一致
├── test_profile_corrections.py              # 新增：replace/add/remove_value/clear、列表单删、标量 pop、校验、白名单、批次原子、旧值失效
├── test_session_corrections_api.py          # 新增：匿名内存可改不触库、登录 user 归属、跨用户/无归属 403/404、400/422、零 LLM/无 messages、响应形状、/api/chat 不变
├── test_openapi_contract.py                 # 既有：新端点 additive 后有意更新 baseline 并通过
├── test_frontend_contract.py                # 既有：7 入口/assets/前端契约 additive 用例
web/tests/walks.test.js                      # 既有前端走查：追加清单查看/纠正/撤回/错误提示用例（不弱化既有用例）
tests/baseline/openapi-baseline.json         # 有意更新：仅 additive 会话清单/纠正路径与可选字段
```

**Structure Decision**：沿用单仓库、单进程同源与既有分层（router 薄、service 内聚、`wtt_core` 共享内核只读复用）。后端新逻辑放 `conversation` 包内两个新模块 + 一个新 router，避免继续改 004 写过的 `routers/chat.py`/`orchestrator.py`/`guidance.py`；前端只动现有对话页模板与静态资源，不新增页面/入口/框架，不做小程序 mvp 编辑。

## Foundational Contract Freeze（并行前置）

用户故事/实现任务派发前，先冻结（详见 [contracts/known-info-contracts.md](./contracts/known-info-contracts.md) 与 [data-model.md](./data-model.md)）：

1. **字段与操作**：`EDITABLE_FIELDS = PROFILE_FIELDS − {summary}`、非 `_`/非策略评估域；`LIST_FIELDS={secondary,interests,avoid,must_see}`；op `replace|add|remove_value|clear` 与列表/标量适用矩阵；服务端内部生成 `_remove`，拒绝客户端直写 `*_remove`/`guidance*`/`strategy*`。
2. **合并/撤回语义**：列表走既有 `_merge_profile`/`_remove`（先删后加、去重累加、`primary/hours/intensity` 校验）；标量 `clear` 由纠正服务显式 `pop`，不改聊天抽取合并；整批先校验后写入、失败零部分写。
3. **归属与端点**：`POST /api/session/{session_id}/corrections`，`current_user_optional`；匿名仅 `_ANON_SESSIONS`/`_anon_get` + TTL、不触库；登录 `user_id` 作用域加载并校验归属，不符统一 404；写后 `save_session`，零 LLM、不追加 messages/tool_calls。
4. **读模型**：`KnownInfoView`（groups/missing/ready/turn/empty）由纯函数从 `public_profile`+`turn/ready` 计算，缺口字段与 `_is_ready`/guidance 字段条件一致；复用 `/api/chat`、`GET /api/session` 现有 profile/summary/ready，可选 additive `known_info`；`/api/chat` 字段不变。
5. **契约/前端 baseline**：新端点/可选字段为 additive，有意更新 `openapi-baseline.json`、`test_frontend_contract.py`、`web/tests/walks.test.js` 预期并留证据；7 入口与 `assets/` 文件名契约不变。

## Parallel Work Slices（Foundational 后可 `[P]`，写域互斥）

| Track | 写域 | 依赖 |
|---|---|---|
| **A. 后端核心：视图 + 纠正服务** | `conversation/known_info.py`、`conversation/corrections.py`、`conversation/store.py`（仅最小归属辅助，additive）、`conversation/__init__.py`（导出）、`tests/test_known_info_view.py`、`tests/test_profile_corrections.py` | 契约冻结；不碰 router/前端 |
| **B. API/归属/契约** | `routers/session_profile.py`、`main.py`（一行 include）、`tests/test_session_corrections_api.py`、`tests/baseline/openapi-baseline.json`、`test_openapi_contract.py` | 依赖 A 的服务/归属函数与 K2/K5；不碰模板/静态 |
| **C. Web 清单 UI** | `templates/chat.html`、`static/` 对话页 JS/CSS、`web/tests/walks.test.js`、`test_frontend_contract.py`（additive 用例） | 依赖 K2/K4 契约形状（可先按冻结契约/mock 并行），集成联调在 B 后；不碰后端 Python |

A 与 C 写域完全不重叠（Python 服务/测试 vs 模板/静态/前端走查），契约冻结后可并行；B 依赖 A 的服务函数与归属加载，建议 A→B 串行或同一后端 coder 顺序完成；reviewer 可分“后端 A+B（含越权/合并/契约）”与“前端 C（含 walks/build/入口契约）”两组只读验收，orchestrator 汇总。`/speckit.tasks` 与 dispatch 任务书最终确定 T-ID、`[P]` 与体量；implement 仍需人工批准启动门。

## Phase 0: Outline & Research

无 `NEEDS CLARIFICATION` 遗留（界面落点、通道、读模型、归属、持久化均有基于现有代码的合理默认与被否方案）。关键决策（详见 [research.md](./research.md)）：

1. **不复用 `/api/me/profile`**：它是 `require_user` 的账号资料（`users.nickname/avatar_url/city/bio`），非旅行会话画像，且排除匿名；会话纠正走独立会话级端点 + 现有画像/会话存储。
2. **不只靠自然语言 `/api/chat` 纠正**：既有 `_remove`/最新为准/合并已支持聊天纠正，但 LLM 非确定、有成本，难保证结构化单值删/撤回与非法越权 100% 拒绝；结构化清单编辑走确定性服务，聊天纠正作为既有能力保留。
3. **复用 `_merge_profile`，补标量清空**：列表撤回用 `_remove`；`_merge_profile` 空值跳过、`_remove` 仅列表，标量 clear 在纠正服务内受控 `pop`，不改抽取合并、不回归 004。
4. **读复用 + 纯视图函数**：不新增强制 GET 端点；`KnownInfoView` 后端纯函数保证缺口与 ready/guidance 字段一致，前端只渲染，避免 JS 规则漂移。
5. **写归属强于只读 GET**：`GET /api/session` 匿名内存只读无校验可接受；写必须匿名内存 TTL / 登录 `user_id` 归属，禁止盲 `load_session`+`save_session` 跨用户/跨存储。
6. **Web 先行、小程序下游**：004 未做前端，005 落地现有对话页清单；mvp 经 `wtt_core`/`/api/context` 复用，不本期同步编辑。

## Phase 1: Design & Contracts

- **Data Model**：见 [data-model.md](./data-model.md)。要点：不建表；`KnownInfoView(groups/missing/ready/turn/empty)` 是 `public_profile` 投影；`CorrectionBatch/CorrectionOp(replace/add/remove_value/clear)` + `EDITABLE_FIELDS`/`LIST_FIELDS` 与整批原子校验；列表 `_remove`、标量 `pop`；匿名内存 vs 登录 `user_id` 归属加载；`Conversation.profile`/`guidance` 内部字段不进视图/不可写。
- **Contracts**：见 [contracts/known-info-contracts.md](./contracts/known-info-contracts.md) K1–K6：读复用现有会话响应与可选 additive `known_info`；`POST /api/session/{sid}/corrections` 请求/`CorrectionResult`/错误码；op/字段/合并契约；归属隔离与 OpenAPI/前端 baseline 有意更新；`/api/chat` 与 004 C1/C9 不变；`/api/me/profile` 非本特性通道。
- **Quickstart**：见 [quickstart.md](./quickstart.md)：实施后离线跑 3 个新测试 + 004/画像/契约回归、`node --test walks`、`pnpm build`、契约测试、脚本化 TestClient 端到端剧本（纠正/撤回/非法原子/匿名与跨用户隔离/零 LLM/`data/wtt.db` 缺席）与全量 `pytest tests/ products/miniapp/mvp/tests/`。**当前为计划指南，测试尚未实现、命令预期失败，不作为通过证据。**

## Complexity Tracking

> 无宪法违规、无新外部服务/框架/表，无需 Complexity Tracking 豁免。唯一新增 HTTP 写面（会话纠正端点）的必要性与被否替代（`/api/me/profile` 账号资料、纯自然语言 `/api/chat`、长期记忆/新表）已在 research R1/R4 与 K6 论证；标量清空采用服务内受控 `pop` 而非改全局抽取合并，以把回归面限制在显式用户纠正。

## Risks & Mitigations

| 风险 | 缓解 |
|---|---|
| 写操作照搬只读 `GET /api/session` 无归属校验 → 跨用户/匿名落库越权 | 归属感知加载：匿名仅 `_anon_get`/内存 TTL 不触库，登录 `user_id` 过滤，不符统一 404；`test_session_corrections_api` 覆盖 A/B、TTL、匿名写库拒绝；reviewer 重点验收（K5/R4） |
| 标量撤回（companions/destination/hours）`_merge_profile` 不支持 | 纠正服务对显式 `clear`/`retract` 受控 `pop`；不改 LLM 抽取与 `_merge_profile` 聊天语义；`test_profile_corrections` 锁定列表 `_remove` 与标量 pop、旧值不复活 |
| 清单缺口与 guidance/ready 规则漂移、前端另写一套 | 单一纯函数 `build_known_info_view` + 字段谓词；离线测试对齐 `_is_ready`/guidance 字段子集；前端只渲染不重算规则（R3/K4） |
| OpenAPI/前端 baseline 非预期变更或误改 `/api/chat` | 仅 additive 新端点/可选字段并有意更新 baseline + walks/前端契约 + `pnpm build`；`/api/chat` schema 与 004 C1/C9 不变，非 additive 差异回退（K5） |
| 盲 `load_session`+`save_session` 跨匿名/库存储 | 经 store 归属/内存判定与 `_anon_get`、登录用户作用域；必要时 store 最小 additive 归属辅助；隔离/TTL/落库测试 + reviewer |
| 范围蔓延到 G3 长期记忆、G2 自学习、G4 生成式 UI/地图、小程序同步 | spec Non-Goals + research R1/R5/K6 明确排除；不建表/不迁移/不引框架/不做记忆审批；mvp 仅下游复用 |
| 前端 7 入口/assets 契约与缓存 | 只编辑现有 `chat.html` 与对话页静态资源，不重命名入口；`ASSET_V` 自动版本；walks + `test_frontend_contract` + `pnpm build` 把关 |
| 纠正后下一轮对话/模型抽取复活旧值或与 `_remove` 冲突 | 复用同一合并与“最新为准”；补“纠正→再跑一轮 `/api/chat`（假模型）”剧本，断言旧值不复活、`/api/chat` 响应字段不变（quickstart §5.5） |
