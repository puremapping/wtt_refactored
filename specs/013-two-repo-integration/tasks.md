---
description: "Task list — 013 two-repo integration backend contracts and data layer"
---

# Tasks: 两仓迁移整合 · 后端契约与数据层（013）

**Input**: Design documents from `specs/013-two-repo-integration/`

**Prerequisites**: plan.md, spec.md, research.md, data-model.md, contracts/integration-contracts.md, quickstart.md, `.specify/memory/constitution.md`

**Tests**: 本规格要求每个用户故事至少一项可独立运行的离线自动化回归（spec.md US1–US3 Independent Test 与宪法 IV），故每个用户故事包含测试先行任务；新增测试均放在独立新文件，不修改既有测试断言。

**Organization**: 按 Feature Phase（Setup → Foundational → US1 → US2 → US3 → Polish）组织；并行判据 = 写域不重叠 + 无未完成依赖；同一文件只能有一个任务写入。

> **启动门提醒（orchestrator）**：生成 `tasks.md` 后 MUST 先产出 `specs/013-two-repo-integration/dispatches/` 任务书交人工审批；**人工显式批准后才可派 coder**。批准并验收后由 orchestrator 勾选 `[X]`。

## Format: `[ID] [P?] [Story] Description`

- **[P]**: 同阶段内可与其他 `[P]` 并行（写域文件互不相同、依赖已完成）
- **[Story]**: 仅 User Story phase 使用（`[US1]` / `[US2]` / `[US3]`）
- Setup / Foundational / Polish 任务不带 story label

## Path Conventions

- 后端服务与路由：`app/services/`、`app/routers/`、`app/core/`
- 测试：`tests/`（全部为新增独立文件，除只读回归）
- 契约与基线：`tests/baseline/openapi-baseline.json`、`specs/013-two-repo-integration/contracts/`

---

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: 冻结基线事实，只读核对，不改业务代码。

- [X] T001 [P] 只读记录基线：`tests/baseline/openapi-baseline.json`（50 路径键）、`web/` 7 入口契约、`.venv/Scripts/python.exe -m pytest tests/ products/miniapp/mvp/tests/ -o addopts="" -q` 基线通过数、`data/wtt.db` 不存在；结果记入 `specs/013-two-repo-integration/baseline-snapshot.md`
- [X] T002 [P] 只读核对本地 B 仓 `D:\fs\workspace\projects\WhereToTravel`（`89ca8d2`）可借鉴方法与许可边界，确认与 `specs/013-two-repo-integration/research.md` R4/R6/R7/R10 一致，不写两仓代码

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: 冻结接缝契约、单一负责人收口共享文件、建立离线测试夹具；本阶段全部验收通过前不派发 US1/US2/US3 任务。

**⚠️ CRITICAL**: 共享文件 `app/core/db.py`、`app/core/config.py`、`app/main.py`、`tests/baseline/openapi-baseline.json` 各仅由本阶段对应单一任务写入，后续任务不得并行改同一文件。

- [X] T003 冻结 `specs/013-two-repo-integration/contracts/integration-contracts.md` 的接缝字段与 OpenAPI additive 变更清单，由同一负责人同步更新 `tests/baseline/openapi-baseline.json`（唯一写入者）
- [X] T004 在 `app/core/db.py` 完成幂等、向后兼容增量迁移，建立 `data-model.md`「行程表.session_id」「行程表.city」「行程表.stops」「行程表.time_basis」「行程表.user_overrides」「行程表.assumptions」「行程表.weather_backup」「用户所在地.session_id」「用户所在地.coordinates」「用户所在地.source」「用户所在地.city_hint」的持久化或会话内载体（唯一写入者）
- [X] T005 [P] 在 `app/core/config.py` 增加会话级坐标、天气、精准路线可插拔与模式判断开关配置，只经环境变量注入，不提交密钥（唯一写入者）
- [X] T006 [P] 在 `app/main.py` 完成本 feature 所需路由装配与依赖收口，不改 7 入口文件名契约（唯一写入者）
- [X] T007 [P] 新增离线测试夹具 `tests/fixtures_013.py`：合成城市资料、合成证据、可控假模型与假天气传输，保证零真实模型调用与零外部服务配额消耗

**Checkpoint**: Foundation ready - user story implementation can now begin in parallel.

---

## Phase 3: User Story 1 - 行程表成为对话中的持久对象，承诺与动作不再失耦 (Priority: P1) 🎯 MVP

**Goal**: 消除「模型承诺但系统未执行」与「用户手动改动被自动覆盖」，确立模式判断与强意图优先级，冻结 013→014 对话接缝。

**Independent Test**: 用离线模拟用户与可控假模型回放信息不全要求生成、重新生成、调整站序、手动改序后模型提议再改、聊着聊着转推荐、推荐中转回纯聊天；核对 action_result 不失耦、强意图优先级与请示规则全部成立。

### Tests for User Story 1

> **NOTE**: 先写测试并确认 FAIL 后再实现。

- [X] T008 [P] [US1] 新增 `tests/test_013_conversation_contract.py`：覆盖 spec.md US1 七个验收场景，断言无「仅文本承诺、无动作与说明」响应，断言 `data-model.md`「行程表.user_overrides」时间戳优先级与模型请示规则

### Implementation for User Story 1

- [X] T009 [P] [US1] 新增 `app/services/conversation/itinerary_state.py` 实现会话内行程表持久对象，按 `data-model.md`「行程表.session_id」「行程表.city」「行程表.stops」「行程表.time_basis」「行程表.assumptions」「行程表.weather_backup」校验站点顺序、城市一致与参考用时口径
- [X] T010 [US1] 扩展 `app/services/conversation/orchestrator.py` 每轮注入当前行程表状态，并保证响应带 `contracts/integration-contracts.md` §1.1/§1.2 的 `action_result`（执行、待确认或明确未执行及原因），依赖 T009
- [X] T011 [P] [US1] 扩展 `app/services/conversation/policies.py` 与 `app/services/conversation/guidance.py` 实现模型每轮模式判断、用户显式指令覆盖与低置信兜底非任务式，非任务式下不追问不弹行程动作但仍允许隐式抽取
- [X] T012 [US1] 扩展 `app/services/conversation/correction_guard.py` 与 `app/services/conversation/corrections.py` 实现全局优先级「当下明确要求 > 会话级强意图 > 已确认长期记忆 > 模型自动抽取候选」，按 `data-model.md`「行程表.user_overrides」判定同级时间更近者优先与模型覆盖请示
- [X] T013 [US1] 扩展 `app/routers/chat.py` 与 `app/routers/itinerary.py` 暴露 `contracts/integration-contracts.md` §1.1/§1.2 的 additive 接缝字段，不改既有字段集合
- [X] T014 [US1] 扩展 `app/services/conversation/simulation/` 离线评估与发布门禁，加入 US1 场景回放与模式误判率指标
- [X] T015 [US1] 运行 US1 独立离线回归 `pytest tests/test_013_conversation_contract.py` 与相关契约测试，确认 0 failed

**Checkpoint**: User Story 1 独立可测，MVP 达成。

---

## Phase 4: User Story 2 - 分层城市数据支撑全国候选与演示城市细粒度排线 (Priority: P2)

**Goal**: 普通地点可入库参与推荐排线；全国粗粒度与演示城市细粒度分层；用时参考排线、天气与雨天备选、外部精准路线可行性验证。

**Independent Test**: 合成数据导入无等级普通地点、跨城同名地点与带坐标演示城市；核对普通地点参与推荐排线、跨城不串数据、排线给出顺序与明确参考用时、天气与雨天备选按会话级坐标工作、外部精准路线不可用时退回参考档。

### Tests for User Story 2

> **NOTE**: 先写测试并确认 FAIL 后再实现。

- [X] T016 [P] [US2] 新增 `tests/test_013_city_data_and_weather.py`：覆盖 spec.md US2 六个验收场景，断言 `data-model.md`「普通地点与城市资料.level」空值不构成拒绝、「普通地点与城市资料.name」「普通地点与城市资料.city」组合隔离与「行程表.time_basis」参考口径

### Implementation for User Story 2

- [X] T017 [P] [US2] 扩展 `app/services/city_pack.py` 新增普通地点入口，保留景区包 1A–5A 严格校验；按 `data-model.md`「普通地点与城市资料.place_kind」「普通地点与城市资料.level」「普通地点与城市资料.granularity」「普通地点与城市资料.source」「普通地点与城市资料.collected_at」校验
- [X] T018 [US2] 扩展 `app/services/cities.py` 并按 `data-model.md`「普通地点与城市资料.name」「普通地点与城市资料.city」「普通地点与城市资料.lon」「普通地点与城市资料.lat」「普通地点与城市资料.opening_window」「普通地点与城市资料.ticket_info」「普通地点与城市资料.indoor_outdoor」实现分层数据访问与 `(名称, 城市)` 隔离；涉及 `app/core/db.py` 时由 T004 同一负责人收口
- [X] T019 [US2] 扩展 `app/services/itinerary.py` 与 `app/services/route_estimate.py` 实现确定性用时参考排线与可插拔精准路线降级，按 `data-model.md`「行程表.time_basis」标注参考值与「用户所在地.coordinates」确定出发地，不可用时不阻断主流程
- [X] T020 [P] [US2] 新增 `app/services/weather.py` 与 `app/routers/weather.py`，按 `data-model.md`「用户所在地.session_id」「用户所在地.coordinates」「用户所在地.source」「用户所在地.city_hint」和「行程表.weather_backup」实现 7 天查询、超时与响应体上限、限流、手动晴雨预览兜底，采纳后才改行程；`app/main.py` 路由装配由 T006 同一负责人收口
- [X] T021 [US2] 完成外部精准路线接入可行性验证，产出 `specs/013-two-repo-integration/route-feasibility.md`（覆盖配额、费用、许可、降级与单城少量站验证结论），不把精准路线设为默认硬依赖
- [X] T022 [US2] 运行 US2 独立离线回归 `pytest tests/test_013_city_data_and_weather.py`，确认 0 failed 且主工作区 `data/wtt.db` 不被创建

**Checkpoint**: User Story 2 独立可测，US1 + US2 均可用。

---

## Phase 5: User Story 3 - 可信出处、平台级信源权重、可控画像与透明机构授权 (Priority: P3)

**Goal**: 出处与分歧可核查、平台级信源统一调权与发布门禁、隐式画像与编辑记录强意图、机构首次知情授权与通用协议、演示态三态与视频外链。

**Independent Test**: 合成证据与假模型离线回放多源一致/客观冲突/主观分歧/单一来源/零证据、平台级调权前后交叉验证结论与来源完整性、隐式画像写入与敏感拦截、编辑记录提炼强意图后模型不得改回、机构首次授权默认不勾选与拒绝后不重复弹窗。

### Tests for User Story 3

> **NOTE**: 先写测试并确认 FAIL 后再实现。

- [X] T023 [P] [US3] 新增 `tests/test_013_trust_and_consent.py`：覆盖 spec.md US3 八个验收场景，断言 `data-model.md`「证据与出处.cross_validation_status」在调权前后零变化、「机构授权决定.personal_data_opt_in」默认关闭、「用户画像文档与编辑记录.strong_intent_constraints」不可被模型改回

### Implementation for User Story 3

- [X] T024 [P] [US3] 扩展 `app/services/evidence.py` 与 `app/routers/evidence.py` 接入出处台账、平台聚合分（按既有公开可信度规则）与视频外链；按 `data-model.md`「证据与出处.target」「证据与出处.city」「证据与出处.dimension」「证据与出处.conclusion」「证据与出处.source_name」「证据与出处.source_time」「证据与出处.source_ref」「证据与出处.subjectivity」「证据与出处.credibility」「证据与出处.cross_validation_status」及「地图与视频外链.video_url」「地图与视频外链.platform」「地图与视频外链.source」「地图与视频外链.license_note」校验
- [X] T025 [US3] 扩展 `app/services/source_feedback.py` 实现平台级统一调权与发布门禁，按 `data-model.md`「信源权重.source_key」「信源权重.weight」「信源权重.version」「信源权重.gate_result」执行上下限、时间衰减、探索保底与版本化回退，不改交叉验证结论、不删来源
- [X] T026 [P] [US3] 扩展 `app/services/long_term_memory.py` 与 `app/routers/memories.py` 实现隐式画像自动记录、敏感拦截、单一结构化画像文档与编辑记录强意图，按 `data-model.md`「用户画像文档与编辑记录.profile_doc」「用户画像文档与编辑记录.auto_write_enabled」「用户画像文档与编辑记录.edit_log」「用户画像文档与编辑记录.strong_intent_constraints」校验；人侧宪法口径修订完成后启用
- [X] T027 [US3] 扩展 `app/services/conversation/profile.py` 补强家人词、同伴类首轮抽取，按 `data-model.md`「用户画像文档与编辑记录.profile_doc」写入并经硬校验
- [X] T028 [P] [US3] 扩展 `app/services/agent_protocols.py`、`app/services/agent_runtime.py`、`app/services/agent_testbench.py` 与 `app/routers/agents.py`，按 `data-model.md`「机构授权决定.agency_name」「机构授权决定.deployer」「机构授权决定.domain」「机构授权决定.trust_decision」「机构授权决定.personal_data_opt_in」「机构授权决定.issued_at」「机构授权决定.expires_at」实现首次知情授权、通用协议与演示态三态模拟，去掉逐次预览
- [X] T029 [US3] 运行 US3 独立离线回归 `pytest tests/test_013_trust_and_consent.py`，确认 0 failed

**Checkpoint**: 三个用户故事均独立可测。

---

## Phase 6: Polish & Cross-Cutting Concerns

**Purpose**: 契约收口、授权台账、全量验证与证据归档。

- [X] T030 由 T003 同一负责人复核 `tests/baseline/openapi-baseline.json` 与前端 7 入口契约测试，确保全部变更 additive 且无绕过基线
- [X] T031 [P] 汇总出处与第三方素材署名台账至 `specs/013-two-repo-integration/asset-attribution.md`，逐条记录作者、原图、许可版本与改动说明；未授权真实资产不接入
- [X] T032 [P] 扩展 `app/services/conversation/simulation/` 的平台级调权与画像机制门禁回放，确认新机制全部纳入离线评估与发布门禁
- [X] T033 按 `specs/013-two-repo-integration/quickstart.md` 全量验证（离线 pytest、Node 单测、`pnpm --dir web build`、契约测试、门禁回放），汇总结果至 `specs/013-two-repo-integration/validation-evidence.md`
- [ ] T034 [P] 真模型联调与人工验收证据（仅在任务书显式批准时执行）：按宪法 v1.1.0 报明模型、成本/配额上限、隔离库与人工结论，或记录任务书显式「真实模型验收豁免（人批）」至 `specs/013-two-repo-integration/validation-evidence.md`

---

## Dependencies & Execution Order

### Phase Dependencies

- **Setup (Phase 1)**: 无依赖，立即执行
- **Foundational (Phase 2)**: 依赖 Setup 完成；**BLOCKS 所有用户故事**
- **User Stories (Phase 3–5)**: 均依赖 Foundational 完成；US1 为 MVP，US2 / US3 可独立并行（若写域不重叠），推荐按 P1 → P2 → P3 顺序
- **Polish (Phase 6)**: 依赖所需用户故事完成

### User Story Dependencies

- **User Story 1 (P1)**: 依赖 Foundational；不依赖其他故事
- **User Story 2 (P2)**: 依赖 Foundational；可独立测试，排线引用 US1 的行程表状态时以 `contracts/integration-contracts.md` §1.1 为准
- **User Story 3 (P3)**: 依赖 Foundational；可独立测试，机构授权与画像引用 US1 的强意图规则与 `data-model.md`「用户画像文档与编辑记录.strong_intent_constraints」

### Within Each User Story

- 测试任务先写并确认 FAIL，再实现
- 模型 / 状态载体先于服务，服务先于路由，核心实现先于集成
- 同一文件只能有一个任务写入

### Parallel Opportunities

- Phase 1 的 T001、T002 可并行
- Phase 2 的 T005、T006、T007 可并行（T003、T004 各为共享文件唯一写入者）
- Phase 3 的 T008 与 T009、T011 可并行；T010 依赖 T009
- Phase 4 的 T016、T017、T020 可并行
- Phase 5 的 T023、T024、T026、T028 可并行

---

## Parallel Example: User Story 1

```bash
# 同时启动 US1 测试与独立状态载体：
Task: "T008 [P] [US1] 新增 tests/test_013_conversation_contract.py"
Task: "T009 [P] [US1] 新增 app/services/conversation/itinerary_state.py"
Task: "T011 [P] [US1] 扩展 app/services/conversation/policies.py 与 guidance.py"

# 状态载体完成后再接入编排与路由：
Task: "T010 [US1] 扩展 app/services/conversation/orchestrator.py（依赖 T009）"
Task: "T013 [US1] 扩展 app/routers/chat.py 与 itinerary.py（依赖 T010）"
```

---

## Implementation Strategy

### MVP First (User Story 1 Only)

1. Phase 1 Setup → Phase 2 Foundational
2. Phase 3 User Story 1
3. **STOP and VALIDATE**: 独立运行 `tests/test_013_conversation_contract.py` 与契约测试
4. 确认承诺→动作不失耦、模式判断与强意图请示后，再进入 US2

### Incremental Delivery

1. Setup + Foundational → 接缝契约冻结
2. US1 → 独立测试 → MVP（对话行程契约可信）
3. US2 → 独立测试 → 分层数据与排线天气可用
4. US3 → 独立测试 → 出处、调权、画像与机构授权闭环
5. Polish → 全量回归、证据归档、契约收口

### Parallel Team Strategy

Foundational 完成后：一条线做 US1，另一条线做 US2 的数据与天气（写域不重叠）；US3 独占证据/记忆/机构服务写域，可按容量并行。共享文件与 OpenAPI baseline 始终由单一负责人收口。

---

## Notes

- [P] 任务 = 不同文件、无未完成依赖；[Story] 标签对应 spec.md 用户故事
- 每个用户故事应可独立完成与独立测试，不得引入跨故事写域冲突
- 所有受约束字段均显式引用 `data-model.md` 的 `Entity.field`，不在任务中重复或改写规范约束
- 本 feature 不改 `web/` 源码，前端呈现与视觉合作留待 feature 014
- 启动门：先产出任务书给人显式批准，再派 coder；coder 只回报「结论 → 证据路径 → 下一步建议」
