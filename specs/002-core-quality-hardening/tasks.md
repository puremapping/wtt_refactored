---
description: "Task list — Phase 1 core quality hardening"
---

# Tasks: 核心链路质量加固

**Input**: Design documents from `specs/002-core-quality-hardening/`

**Prerequisites**: plan.md, spec.md, research.md, data-model.md, contracts/quality-hardening-contracts.md, quickstart.md

**Tests**: 规格要求每个故事都有独立离线验收测试，故每个故事均包含“测试先行”的任务。

**Organization**: 任务按 Feature Phase（Setup → Foundational → US1..US5 → Polish）组织；每个故事写域互斥，可在 Foundational 完成后并行派发。

> **启动门提醒（orchestrator）**：本文件生成后 MUST 先产出 `specs/002-core-quality-hardening/dispatches/` 任务书交人工审批；**人工显式批准后才可派 coder**。批准后按 `sessions.md` 登记，reviewer 验收通过后由 orchestrator 勾选 `[X]`。

## Format: `[ID] [P?] [Story] Description`

- **[P]**: 同一 Feature Phase 内可并行：写域不同文件、无未完成依赖
- **[Story]**: 所属用户故事（仅 User Story Phase 使用）
- 每个任务描述都带精确文件路径；写域以文件白名单为准

## Path Conventions

- 后端服务：`app/services/`、`app/routers/`；后端测试：`tests/`
- 下游小程序平台桩：`products/miniapp/mvp/platform/`、测试：`products/miniapp/mvp/tests/`
- 前端 `web/` 本期不改，仅作为离线回归

---

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: 确认本地离线基线与环境前提；不修改业务代码。

- [X] T001 确认本地依赖与离线基线可运行：执行 `.venv/Scripts/python.exe -m pytest tests/ products/miniapp/mvp/tests/ -o addopts="" -q`、`node --test web/tests/walks.test.js`、`cd web && pnpm build`，记录结果并确认仓库 `data/wtt.db` 在运行前不存在（只读验证，不修改任何源码或测试断言）
- [X] T002 [P] 核对写域与契约冻结：确认 `tests/baseline/openapi-baseline.json`、`app/core/db.py`、`web/` 页面契约文件在基线提交中的内容与哈希，作为本 feature 结束时的“未变更”对照证据（只读验证，不改仓库文件）

**Checkpoint**: 基线测试结果与契约基准已记录，可进入 Foundational。

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: 修复测试默认数据库隔离，确保所有故事与回归测试零真实库副作用。

**⚠️ CRITICAL**: 本阶段完成前不派发任何用户故事实现任务。

- [X] T003 （F0）在 `tests/conftest.py` 新增 autouse fixture：为每个测试将 `app.core.db.DB_PATH` monkeypatch 到该测试专属临时路径（`tmp_path / "autouse.db"`），确保未显式请求 `tmp_db` 的测试也不会在仓库创建 `data/wtt.db`；保持显式 `tmp_db` fixture 的覆盖行为与既有测试断言不变
- [X] T004 （F0）验证 T003：在仓库无 `data/wtt.db` 的前提下运行 `.venv/Scripts/python.exe -m pytest tests/test_agent_runtime.py tests/test_api.py -o addopts="" -q` 与全量 `.venv/Scripts/python.exe -m pytest tests/ products/miniapp/mvp/tests/ -o addopts="" -q`，确认全部通过且测试后 `Test-Path data/wtt.db` 为 `False`（若原已存在则字节不变）

**Checkpoint**: 默认测试隔离生效，318 项基线仍全绿 → 可并行派发 US1–US5。

---

## Phase 3: User Story 1 - 行程叙述防幻觉校验与失败安全降级 (Priority: P1) 🎯 MVP

**Goal**: 修复“真实站名相邻夹带虚构地点被放过”的校验盲区；重写仍失败/为空时返回确定性安全叙述，绝不返回已知含幻觉原文。

**Independent Test**: 用假 LLM 与固定站点列表运行 `tests/test_narrative_guard.py` 与既有 `tests/test_llm_parse.py`：相邻真实+虚构片段必须报告、BUG-10 干净文本/简称不误报、重试成功/仍失败/为空路径调用次数 ≤ 2 且最终文本仅含真实站点。

**写域（M4）**: `app/services/narrative.py`、新增 `tests/test_narrative_guard.py`

### Tests for User Story 1 (write FIRST, expect FAIL) ⚠️

- [X] T005 [P] [US1] 参考 `specs/002-core-quality-hardening/data-model.md` §1 的 `NarrativeCheckResult` 与 `contracts/quality-hardening-contracts.md` C1，在 `tests/test_narrative_guard.py` 编写叙述校验测试：含真实站名相邻/同句夹带虚构后缀地点（如“天坛公园和中山公园”“天坛公园附近的中山公园”）必须报告；既有干净叙述/真实全称/合理简称不误报；空文本返回 `(True, [])`；`suspects` 最多 5 项；不调用真实 LLM
- [X] T006 [US1] 参考 `data-model.md` §1 的 `NarrativeFallback` 与 C1，在 `tests/test_narrative_guard.py` 编写 `narrate()` 测试（注入假 LLM）：首次成功调用 1 次；首次失败、重写成功调用 2 次并返回重写文本；首次+重写均失败或重写为空时返回确定性安全叙述（含真实站点名/到达时间/时长/动机，不含任何虚构地点），总调用次数 ≤ 2

### Implementation for User Story 1

- [X] T007 [US1] 在 `app/services/narrative.py` 实现 `_verify_narrative` 边界拆分/残留片段检测（参考 `data-model.md` §1 `NarrativeCheckResult` 与 `research.md` R1），修复相邻真实站名掩盖虚构地点问题，保留既有正例通过；确保空文本语义不变
- [X] T008 [US1] 在 `app/services/narrative.py` 实现 `narrate()` 的失败安全降级（参考 `data-model.md` §1 `NarrativeFallback` 与 C1）：首次为空或校验失败时最多重写 1 次；重写仍为空/失败返回仅用真实站点信息的确定性安全叙述；保留函数签名与返回类型 `str`
- [X] T009 [US1] 运行 `.venv/Scripts/python.exe -m pytest tests/test_narrative_guard.py tests/test_llm_parse.py tests/test_itinerary_algo.py -o addopts="" -q` 确认全绿；确认 `git diff --name-only` 仅含本故事写域文件

**Checkpoint**: US1 可独立验收，MVP 可交付。

---

## Phase 4: User Story 2 - 推荐输入边界归一化与解释/分项一致性 (Priority: P2)

**Goal**: 归一化强度/城市/top_k 边界，保证每条推荐有可读理由、分项与总分一致、排序稳定；不改 API 字段。

**Independent Test**: 运行 `tests/test_recommend_hardening.py` 与既有 `tests/test_recommend_p2.py`、`tests/test_multicity.py`：覆盖 7 类动机 × 强度边界 × 多城市/空库/异常输入，断言归一化、理由非空、分项一致、排序稳定。

**写域（M3）**: `app/services/recommend.py`、新增 `tests/test_recommend_hardening.py`

### Tests for User Story 2 (write FIRST, expect FAIL) ⚠️

- [X] T010 [US2] 参考 `data-model.md` §2 的 `RecommendationRequest` 与 C2，在 `tests/test_recommend_hardening.py` 编写输入边界测试：强度 0/负数/>5/非数值/布尔/缺失、城市空串/纯空白/未知/非字符串、top_k 0/负数/浮点/布尔/非数值/超大值；断言归一化规则、未知城市返回空、负切片不返回数据、不抛异常（若测试调用 `cities` 服务且未显式请求 `tmp_db`，在测试内自行 `cities_svc.invalidate()` 避免进程级缓存串场）
- [X] T011 [US2] 参考 `data-model.md` §2 的 `ScoredItem` 与 C2，在 `tests/test_recommend_hardening.py` 编写解释与一致性测试：7 类动机 × 归一化强度 1–5 下每条返回条目 `reasons` 至少 1 条非空、分项之和与 `score` 误差 < 1e-3、`to_dict()` 字段集合不变；重复调用与不同插入顺序下排序一致

### Implementation for User Story 2

- [X] T012 [US2] 在 `app/services/recommend.py` 实现 `recommend()` 与 `score_one()` 共用的强度归一化、城市规范化与 `top_k` 正整数校验（参考 `data-model.md` §2 `RecommendationRequest` 与 `research.md` R2），非法/空结果返回 `[]`，不抛异常
- [X] T013 [US2] 在 `app/services/recommend.py` 实现稳定并列排序键与截取后零理由条目的确定性基础理由补充（参考 `data-model.md` §2 `ScoredItem` 与 C2），保持 `to_dict()` 字段集合、`match_reasons`/`penalties` 现有语义不变
- [X] T014 [US2] 运行 `.venv/Scripts/python.exe -m pytest tests/test_recommend_hardening.py tests/test_recommend_p2.py tests/test_multicity.py tests/test_api.py -o addopts="" -q` 确认全绿；确认 `git diff --name-only` 仅含本故事写域文件

**Checkpoint**: US2 可独立验收。

---

## Phase 5: User Story 3 - 外部机构智能体接入安全校验与异常降级 (Priority: P3)

**Goal**: 外部智能体地址仅允许合法 http/https；响应超 1 MiB 降级不解析；错误原因不泄露鉴权凭证；存量非法地址运行期直接降级。

**Independent Test**: 运行 `tests/test_external_agent_hardening.py` 与既有 `tests/test_agent_runtime.py`、`tests/test_agent_protocols.py`、`tests/test_console_agents.py`：非法地址在创建/更新/发布/运行期四关口被拦或降级；超限/HTTP 错误回显凭证/超时均降级且原因不含密钥；正常 generic/Dify 响应保持通过。

**写域（M5）**: `app/services/agents.py`、`app/services/agent_runtime.py`、`app/routers/agents.py`、新增 `tests/test_external_agent_hardening.py`

### Tests for User Story 3 (write FIRST, expect FAIL) ⚠️

- [X] T015 [P] [US3] 参考 `data-model.md` §3 的 `ExternalAgentEndpoint` 与 C3，在 `tests/test_external_agent_hardening.py` 编写地址校验测试：创建/更新接口对 `file://`、`ftp://`、`javascript:`、无主机地址返回 400 且不落库；`_publish_problems` 拒绝非法地址；运行期外部智能体记录为脏地址时 `degraded=True` 且 opener 调用次数为 0；合法 `HTTP://`/`HTTPS://`、带端口/路径地址被接受
- [X] T016 [US3] 参考 `data-model.md` §3 的 `ExternalAnswer` 与 C3，在 `tests/test_external_agent_hardening.py` 编写响应安全与降级测试（注入假 opener）：响应 > 1 MiB 时 `degraded=True` 且不解析/不透传原文；HTTP 错误正文回显 `auth` 明文时原因中不出现该明文；超时/网络错误/空响应/解析异常降级不抛异常；既有 generic/Dify/Coze 行为与“未验证”标签不变

### Implementation for User Story 3

- [X] T017 [US3] 在 `app/services/agents.py` 新增外部地址校验并接入 `create_agent`、`update_agent`、`_publish_problems`（参考 `data-model.md` §3 `ExternalAgentEndpoint` 与 `research.md` R3）；在 `app/routers/agents.py` 的 `api_update_agent` 捕获 `ValueError` 并返回 400 结构化错误（参考 C3）
- [X] T018 [US3] 在 `app/services/agent_runtime.py` 的 `ExternalAgent.answer()` 实现运行期地址校验、`MAX_RESPONSE_BYTES = 1048576` 响应上限与 `degraded=True` 降级；对非 `bytes` 字符串响应按 UTF-8 字节长度判断超限后不透传原文（参考 `data-model.md` §3 `ExternalAnswer`、C3）
- [X] T019 [US3] 在 `app/services/agent_runtime.py` 实现降级原因凭证脱敏：将配置的 `auth` 明文从 `reason` 中替换为 `[已脱敏]`，保持 HTTP 错误正文最多 200 字符截断规则与默认 20 秒超时；确认 Coze 协议标签未变（参考 C3）
- [X] T020 [US3] 运行 `.venv/Scripts/python.exe -m pytest tests/test_external_agent_hardening.py tests/test_agent_runtime.py tests/test_agent_protocols.py tests/test_console_agents.py tests/test_agent_routing.py -o addopts="" -q` 确认全绿；确认 `git diff --name-only` 仅含本故事写域文件

**Checkpoint**: US3 可独立验收。

---

## Phase 6: User Story 4 - 分析看板对异常时间窗与脏 JSON 数据健壮 (Priority: P4)

**Goal**: 所有分析查询统一天数归一化（默认 30，上限 3650），畸形 profile/payload JSON 行不导致报告崩溃，合法统计不变。

**Independent Test**: 运行 `tests/test_analytics_robustness.py` 与既有 `tests/test_api.py`：空库、非法/极端 days、畸形 profile、畸形 payload、合法数据混合样本下各查询与完整报告不抛异常、合法计数正确、零分母比率为 0、报告可 JSON 序列化。

**写域（M7）**: `app/services/analytics.py`、新增 `tests/test_analytics_robustness.py`

### Tests for User Story 4 (write FIRST, expect FAIL) ⚠️

- [X] T021 [P] [US4] 参考 `data-model.md` §4 的 `AnalyticsWindow` 与 C4，在 `tests/test_analytics_robustness.py` 编写时间窗与空库测试：days 为 0/负数/非数值/布尔/超大值时的归一化（默认 30、上限 3650，`overview["days"]` 一致）；空库下所有查询与完整报告返回稳定零值/空列表且可 `json.dumps`（若测试调用 `cities` 服务且未显式请求 `tmp_db`，在测试内自行 `cities_svc.invalidate()` 避免进程级缓存串场）
- [X] T022 [US4] 参考 `data-model.md` §4 的 `AnalyticsRows` 与 C4，在 `tests/test_analytics_robustness.py` 编写脏 JSON 健壮性测试：临时库中插入合法会话/事件与畸形 `sessions.profile`、畸形 `events.payload`（含 NULL/空串/数组/对象/损坏文本），断言 `motivation_dist`、`modification_stats`、`report` 不抛异常、畸形行被安全跳过、合法数据统计正确

### Implementation for User Story 4

- [X] T023 [US4] 在 `app/services/analytics.py` 新增 `_normalize_days(days)` 并接入 `overview`、`motivation_dist`、`funnel`、`event_counts`、`user_activity`、`modification_stats` 与 `report`（参考 `data-model.md` §4 `AnalyticsWindow` 与 `research.md` R4），确保零分母比率继续为 0
- [X] T024 [US4] 在 `app/services/analytics.py` 的 `motivation_dist` 与 `modification_stats` 中对 JSON 派生字段加安全处理（参考 `data-model.md` §4 `AnalyticsRows`、C4）：仅对 `json_valid(...)` 为真的行调用 `json_extract` 或改用 Python 安全解析跳过畸形行，合法行统计与既有返回字段不变
- [X] T025 [US4] 运行 `.venv/Scripts/python.exe -m pytest tests/test_analytics_robustness.py tests/test_api.py -o addopts="" -q` 确认全绿（含 `test_analytics_token_via_header`）；确认 `git diff --name-only` 仅含本故事写域文件

**Checkpoint**: US4 可独立验收。

---

## Phase 7: User Story 5 - 下游讲解上下文对畸形画像与提示词注入加固 (Priority: P5)

**Goal**: 规范化畸形列表字段；净化上下文边界/换行注入；保持 `summary` 原话结构性不出平台；修复 `FIELD_USE` 重复键。

**Independent Test**: 运行 `products/miniapp/mvp/tests/test_context_hardening.py` 与既有 `products/miniapp/mvp/tests/test_prompt_injection.py`：单字符串列表不拆字、占位/非字符串被剔除；含边界标记与换行注入载荷的 prompt 真实边界各仅出现 1 次、恶意内容无法形成指令段；`/api/context` 与 prompt 永不出现原话；既有 20 项测试全绿。

**写域（M8）**: `products/miniapp/mvp/platform/prompt_injection.py`、`products/miniapp/mvp/platform/server.py`、新增 `products/miniapp/mvp/tests/test_context_hardening.py`

### Tests for User Story 5 (write FIRST, expect FAIL) ⚠️

- [X] T026 [P] [US5] 参考 `data-model.md` §5 的 `NormalizedGuideProfile` 与 C5，在 `products/miniapp/mvp/tests/test_context_hardening.py` 编写画像列表规范化测试：`avoid`/`interests`/`must_see`/`secondary` 为单字符串时按一个完整条目处理不拆字；元组、非字符串条目、空白、占位词、重复项按规则过滤去重保序；`hours` 为布尔值时不算有效数值；`mapping_table()` 无重复键并覆盖全部 `PROFILE_FIELDS`；稀薄/全占位/畸形画像安全退回通用版
- [X] T027 [US5] 参考 `data-model.md` §5 的 `SanitizedPromptContext` 与 C5，在 `products/miniapp/mvp/tests/test_context_hardening.py` 编写提示词注入与隐私测试：字段值与 `abstract` 含 `----- END VISITOR CONTEXT -----`、`----- BEGIN VISITOR CONTEXT -----`、换行伪造指令、角色篡改用例时，最终 prompt 中真实 BEGIN/END 边界各恰好出现 1 次且顺序正确、恶意文本不能形成新边界或指令段；既有声明保留；`summary` 原话绝不出现；`/api/context` 对畸形画像可正常返回、仍不含 `summary`、任何参数不可打开原话；全程不调真实 LLM/网络

### Implementation for User Story 5

- [X] T028 [US5] 在 `products/miniapp/mvp/platform/prompt_injection.py` 实现画像列表/标量规范化函数（参考 `data-model.md` §5 `NormalizedGuideProfile`、`research.md` R5），供本模块与 `server.py` 复用；删除 `FIELD_USE` 重复的 `"destination"` 键并确认仍覆盖全部 `PROFILE_FIELDS`
- [X] T029 [US5] 在 `products/miniapp/mvp/platform/prompt_injection.py` 实现上下文文本净化并接入 `build_system_prompt` 的字段、列表与 `abstract` 拼接（参考 `data-model.md` §5 `SanitizedPromptContext`、C5）：替换控制字符/换行、转义/替换伪造边界标记、限制单值长度，保证真实边界各 1 次且既有声明与 D1 约束不变
- [X] T030 [US5] 在 `products/miniapp/mvp/platform/server.py` 的 `get_context()` 导出前调用规范化函数清洗画像（保留既有非敏感字段与结构性移除 `summary`），再生成 `profile_summary`、`select_guide_version` 与 `build_system_prompt`，保持 `wtt.context/v0.2` 响应字段集合不变（参考 C5）
- [X] T031 [US5] 运行 `.venv/Scripts/python.exe -m pytest products/miniapp/mvp/tests/test_context_hardening.py products/miniapp/mvp/tests/test_prompt_injection.py -o addopts="" -q` 确认全绿；确认 `git diff --name-only` 仅含本故事写域文件

**Checkpoint**: US5 可独立验收。

---

## Phase 8: Polish & Cross-Cutting Concerns

**Purpose**: 跨故事集成验收、契约未变核对、汇总记录。

- [X] T032 运行全量离线回归：`.venv/Scripts/python.exe -m pytest tests/ products/miniapp/mvp/tests/ -o addopts="" -q`，确认 318 项基线 + 新增测试全部通过、失败数为 0
- [X] T033 运行前端与契约回归：`node --test web/tests/walks.test.js`、`cd web && pnpm build`、`.venv/Scripts/python.exe -m pytest tests/test_openapi_contract.py tests/test_frontend_contract.py -o addopts="" -q`，确认全绿
- [X] T034 核对零副作用与写域边界：确认测试运行后 `data/wtt.db` 不存在或与运行前字节一致；`git diff --name-only` 不包含 `tests/baseline/openapi-baseline.json`、`app/core/db.py`、`web/`、既有测试断言修改；对照 T002 的契约基准确认未变
- [X] T035 汇总验收证据到 `specs/002-core-quality-hardening/sessions.md` 与任务回报（结论 → 证据路径 → 建议下一步），提交人工收口

---

## Dependencies & Execution Order

### Feature Phase Dependencies

- **Phase 1 Setup (T001–T002)**: 无依赖，立即执行（只读验证）
- **Phase 2 Foundational (T003–T004)**: 依赖 Setup；**阻塞所有用户故事**（写 `tests/conftest.py`，与所有故事无文件冲突）
- **Phase 3–7 User Stories (US1–US5)**: 均在 Foundational 完成后开始；五者写域互不重叠，可全部并行
- **Phase 8 Polish (T032–T035)**: 依赖所有选定用户故事完成；T032–T034 可顺序执行，T035 由 orchestrator 收口

### User Story Dependencies

- **US1 (P1)**: 依赖 Phase 2；不依赖其他故事
- **US2 (P2)**: 依赖 Phase 2；不依赖其他故事
- **US3 (P3)**: 依赖 Phase 2；不依赖其他故事
- **US4 (P4)**: 依赖 Phase 2；不依赖其他故事
- **US5 (P5)**: 依赖 Phase 2；不依赖其他故事

### Within Each User Story

- 先写测试并确认失败，再实现生产代码
- 生产代码完成后运行该故事隔离测试与既有相关回归
- 每个故事只改声明写域，完成后交 reviewer 审查

### Parallel Opportunities

- T001 与 T002 可并行（只读验证）
- Foundational 完成后，US1–US5 五条故事线可同批派发并行
- 每个故事内的两个测试任务分步写同一测试文件（第二个测试任务不标 `[P]`，避免同文件并行写冲突）；跨故事任务写域互斥，可同批派发
- US1 是推荐 MVP：若资源有限，可先完成 T001–T009 独立交付

---

## Parallel Example: User Stories After Foundational

```text
Coder A (US1/M4): T005–T009 — app/services/narrative.py, tests/test_narrative_guard.py
Coder B (US2/M3): T010–T014 — app/services/recommend.py, tests/test_recommend_hardening.py
Coder C (US3/M5): T015–T020 — app/services/agents.py, app/services/agent_runtime.py, app/routers/agents.py, tests/test_external_agent_hardening.py
Coder D (US4/M7): T021–T025 — app/services/analytics.py, tests/test_analytics_robustness.py
Coder E (US5/M8): T026–T031 — products/miniapp/mvp/platform/prompt_injection.py, products/miniapp/mvp/platform/server.py, products/miniapp/mvp/tests/test_context_hardening.py
```

详见 `specs/002-core-quality-hardening/dispatches/` 中各任务书。

---

## Implementation Strategy

### MVP First

1. Phase 1 Setup → 确认基线
2. Phase 2 Foundational（F0 测试隔离）→ 阻塞解除
3. Phase 3 US1（叙述防幻觉 + 安全降级）→ 独立验收交付

### Incremental Delivery

1. Setup + Foundational 完成后，US1 先行作为 MVP
2. 其余 US2–US5 按剩余容量并行完成，各自独立验收
3. 全部完成后进入 Polish，run quickstart.md 验证

### Parallel Team Strategy

- F0 前置单 coder 完成并验证后，5 个故事线各派 1 个 coder 并行
- reviewer 默认合并审本批 5 个 coder 改动，重点看跨故事接缝、契约未变、既有测试未削弱

---

## Notes

- 本 feature 无数据库 schema 变更、无 HTTP 契约变更、无前端改动；任何发现需要改契约的情况必须停下上报，不得擅改基线或既有测试断言
- 默认测试零真实 LLM/网络/配额调用；真实外部验证一律另行审批
- 任务完成由 coder 回报“结论 → 证据路径 → 下一步建议”，orchestrator 更新 `sessions.md`，reviewer 通过后勾选 `[X]`
- 禁止 `git add -A`；只 add 本故事写域内的明确路径
