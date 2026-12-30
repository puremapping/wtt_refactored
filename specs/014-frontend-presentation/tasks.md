---
description: "Task list — 014 frontend presentation and experience closure"
---

# Tasks: 前端呈现与体验收口（014）

**Input**: Design documents from `specs/014-frontend-presentation/`

**Prerequisites**: plan.md, spec.md, research.md, data-model.md, contracts/frontend-presentation-contracts.md, quickstart.md, `.specify/memory/constitution.md`

**Tests**: 本规格要求前端单测、生产构建、契约测试与全量回归全部通过（spec.md SC-008），故每个用户故事包含测试先行或定向验证任务；不删除、跳过或放宽既有断言。

**Organization**: 按 Feature Phase（Setup → Foundational → US1 → US2 → US3 → US4 → Polish）组织；并行判据 = 写域不重叠 + 无未完成依赖；共享文件 `web/src/app.js`、`web/src/style.css`、`web/src/g4.css` 各由单一负责人收口。

> **启动门提醒（orchestrator）**：生成 `tasks.md` 后 MUST 先产出 `specs/014-frontend-presentation/dispatches/` 任务书交人工审批；**人工显式批准后才可派 coder**。批准并验收后由 orchestrator 勾选 `[X]`。

## Format: `[ID] [P?] [Story] Description`

- **[P]**: 同阶段内可与其他 `[P]` 并行（写域文件互不相同、依赖已完成）
- **[Story]**: 仅 User Story phase 使用（`[US1]` / `[US2]` / `[US3]` / `[US4]`）
- Setup / Foundational / Polish 任务不带 story label

## Path Conventions

- 前端源码与入口：`web/src/`、`web/*.html`
- 前端测试：`web/tests/`
- 契约与基线：`tests/test_frontend_contract.py`、`tests/test_openapi_contract.py`、`tests/baseline/openapi-baseline.json`

---

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: 冻结基线事实，只读核对，不改业务代码。

- [ ] T001 [P] 只读记录基线：7 入口文件名契约（`tests/test_frontend_contract.py`）、OpenAPI 53 路径（`tests/baseline/openapi-baseline.json`）、`pnpm --dir web build`、Node 单测与全量 pytest 通过数、`data/wtt.db` 不存在；结果记入 `specs/014-frontend-presentation/baseline-snapshot.md`
- [ ] T002 [P] 只读核对 `specs/013-two-repo-integration/contracts/integration-contracts.md` §1.1–§1.5 与 `specs/014-frontend-presentation/contracts/frontend-presentation-contracts.md` 的字段映射一致性，列出任何未接线或语义缺口，不写业务代码

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: 冻结公共呈现工具与视觉 token，建立离线前端测试夹具；全部验收通过前不派发用户故事实现。

**⚠️ CRITICAL**: 共享文件 `web/src/style.css`、`web/src/app.js` 仅由本阶段对应单一任务写入，后续任务不得并行改同一文件。

- [ ] T003 在 `web/src/style.css` 冻结 `:root` 单点纸色深绿 token 与公共样式变量，供各入口复用（唯一写入者）
- [ ] T004 [P] 新增 `web/tests/helpers-014.js`：离线 DOM/事件测试夹具与假后端响应，覆盖 `data-model.md`「行程表呈现对象.stops」「模式与动作呈现状态.action_result」「画像文档呈现对象.profile_doc」「会话级位置呈现对象.coordinates」「证据与视频外链呈现对象.citations」「机构授权呈现对象.trust_decision」的合法与非法样例
- [ ] T005 [P] 只读核对 `web/vite.config.js` 与 `web/package.json` 无新增外部 CDN 与框架依赖，保持 7 入口与 `assets/` 构建契约不变

**Checkpoint**: Foundation ready - user story implementation can now begin in parallel.

---

## Phase 3: User Story 1 - 行程操作与对话呈现 (Priority: P1) 🎯 MVP

**Goal**: 用户可随时生成/重新生成行程、拖拽改序、模型覆盖须请示，非任务式聊天自然回应。

**Independent Test**: 在 `web/tests/` 离线回放信息不全生成、已有行程重新生成、拖拽改序与确认请示、只聊天、聊天中转推荐；核对无空承诺、无自动覆盖手动顺序。

### Tests for User Story 1

> **NOTE**: 先写测试并确认 FAIL 后再实现。

- [ ] T006 [P] [US1] 新增 `web/tests/g4-actions-014.test.js`：覆盖 US1 五个验收场景，断言 `data-model.md`「行程表呈现对象.stops」「行程表呈现对象.user_overrides」「模式与动作呈现状态.mode」「模式与动作呈现状态.needs_confirmation」的呈现与回传语义

### Implementation for User Story 1

- [ ] T007 [P] [US1] 在 `web/src/g4-cards.js` 实现常驻生成/重新生成入口与 `data-model.md`「行程表呈现对象.assumptions」假设说明呈现，按 `contracts/frontend-presentation-contracts.md` §2 对接；不改 `web/src/app.js`
- [ ] T008 [P] [US1] 在 `web/src/trip-view.js` 实现拖拽改序与等价上下移动，按 `data-model.md`「行程表呈现对象.stops」「行程表呈现对象.user_overrides」回传手动强意图，并处理 `data-model.md`「模式与动作呈现状态.needs_confirmation」确认弹窗，未确认不改顺序
- [ ] T009 [US1] 在 `web/src/app.js` 连接每轮模式与动作呈现，按 `data-model.md`「模式与动作呈现状态.mode」「模式与动作呈现状态.action_result」实现非任务式不追问不弹卡、显式推荐立即响应，普通聊天保持既有响应键集合；本包为 `app.js` 唯一写入者
- [ ] T010 [P] [US1] 在 `web/src/trip-map.js` 与 `web/src/trip-model.js` 核对站点顺序与用时参考呈现，标注 `data-model.md`「行程表呈现对象.time_basis」为用时参考，不冒充精准路线
- [ ] T011 [US1] 运行 US1 定向前端单测与 `pnpm --dir web build`，确认 0 failed

**Checkpoint**: User Story 1 独立可测，MVP 达成。

---

## Phase 4: User Story 2 - 个人画像、位置与天气呈现 (Priority: P2)

**Goal**: 画像文档整篇检查局部修改、编辑记录可查可清空、位置会话级可清空、雨天备选预览采纳。

**Independent Test**: 在 `web/tests/` 离线回放画像局部编辑、清记录、开关状态显示、手动位置与清空、拒绝定位、雨天备选采纳与不采纳、手动晴雨预览；核对状态与后端一致。

### Tests for User Story 2

> **NOTE**: 先写测试并确认 FAIL 后再实现。

- [ ] T012 [P] [US2] 新增 `web/tests/profile-location-014.test.js`：覆盖 US2 六个验收场景，断言 `data-model.md`「画像文档呈现对象.profile_doc」「画像文档呈现对象.edit_log」「画像文档呈现对象.auto_write_state」「会话级位置呈现对象.coordinates」「会话级位置呈现对象.source」「行程表呈现对象.weather_backup」的呈现与边界

### Implementation for User Story 2

- [ ] T013 [P] [US2] 在 `web/src/memory-panel.js` 实现画像文档整篇渲染与局部编辑、编辑记录查看与清空，按 `data-model.md`「画像文档呈现对象.profile_doc」「画像文档呈现对象.edit_log」「画像文档呈现对象.strong_intent_constraints」与 `contracts/frontend-presentation-contracts.md` §3 对接，文本转义防注入
- [ ] T014 [P] [US2] 在 `web/src/me.js` 呈现 `data-model.md`「画像文档呈现对象.auto_write_state」三值，总闸关闭时如实显示用户选择与平台状态，不宣称已开启
- [ ] T015 [US2] 在 `web/src/g4-cards.js` 实现雨天备选预览卡与采纳入口，按 `data-model.md`「行程表呈现对象.weather_backup」与 `contracts/frontend-presentation-contracts.md` §4 对接，未采纳不改行程，预报不可用提供手动晴雨预览
- [ ] T016 [US2] 在 `web/src/trip-view.js` 实现会话级位置手动输入、可选定位授权与清空入口，按 `data-model.md`「会话级位置呈现对象.coordinates」「会话级位置呈现对象.source」「会话级位置呈现对象.consent_expires_at」对接；拒绝定位不阻断排线
- [ ] T017 [US2] 运行 US2 定向前端单测与 `pnpm --dir web build`，确认 0 failed

**Checkpoint**: User Story 2 独立可测，US1 + US2 均可用。

---

## Phase 5: User Story 3 - 信息展示、出处与机构授权呈现 (Priority: P3)

**Goal**: 出处并列、视频外链、机构首次知情授权一次呈现且拒绝零外发。

**Independent Test**: 在 `web/tests/` 离线回放多来源冲突、视频外链、首次机构授权接受/拒绝、个性化数据默认不勾选；核对冲突并列、拒绝后零外发且不重复弹窗。

### Tests for User Story 3

> **NOTE**: 先写测试并确认 FAIL 后再实现。

- [ ] T018 [P] [US3] 新增 `web/tests/evidence-consent-014.test.js`：覆盖 US3 五个验收场景，断言 `data-model.md`「证据与视频外链呈现对象.citations」「证据与视频外链呈现对象.platform_aggregate」「证据与视频外链呈现对象.video_links」「机构授权呈现对象.agency_name」「机构授权呈现对象.deployer」「机构授权呈现对象.domain」「机构授权呈现对象.trust_decision」「机构授权呈现对象.personal_data_opt_in」「机构授权呈现对象.consent_expires_at」的呈现与边界

### Implementation for User Story 3

- [ ] T019 [P] [US3] 在 `web/src/evidence.js` 实现出处、时间、客观/主观、可信度与交叉验证状态展示，按 `data-model.md`「证据与视频外链呈现对象.citations」「证据与视频外链呈现对象.platform_aggregate」与 `contracts/frontend-presentation-contracts.md` §5 对接，冲突双方并列不隐藏
- [ ] T020 [P] [US3] 在 `web/src/browse.js` 与 `web/src/place-images.js` 实现 `data-model.md`「证据与视频外链呈现对象.video_links」外链入口与主观体验标注，仅合法外链、不抓取不嵌入；图片失败降级纯文字
- [ ] T021 [US3] 在 `web/src/g4-cards.js` 与 `web/src/app.js` 实现机构首次知情授权弹层，按 `data-model.md`「机构授权呈现对象.agency_name」「机构授权呈现对象.deployer」「机构授权呈现对象.domain」「机构授权呈现对象.trust_decision」「机构授权呈现对象.personal_data_opt_in」「机构授权呈现对象.consent_expires_at」与 `contracts/frontend-presentation-contracts.md` §5 对接；协议折叠或外链、个性化数据默认不勾选、拒绝后不再弹窗且继续本地对话
- [ ] T022 [US3] 运行 US3 定向前端单测与 `pnpm --dir web build`，确认 0 failed

**Checkpoint**: User Story 3 独立可测。

---

## Phase 6: User Story 4 - 界面稳定性与视觉一致性 (Priority: P4)

**Goal**: 修复 9 项既有前端缺陷，清零视觉残留并补齐键盘聚焦。

**Independent Test**: 按 12-28 前端只读审查清单逐项复测 2 严重、4 中、3 轻缺陷；全站视觉与键盘聚焦检查；前端单测与生产构建全绿。

### Tests for User Story 4

> **NOTE**: 先写测试并确认 FAIL 后再实现。

- [ ] T023 [P] [US4] 新增 `web/tests/stability-014.test.js`：覆盖重试 host 堆叠重复发消息、清单 GET 非超时错误被吞并清 expired、忙碌与过期守卫、超时错误风格与提案失败残留旧卡，不删既有断言

### Implementation for User Story 4

- [ ] T024 [US4] 在 `web/src/app.js` 修复重试 host 堆叠可重复发消息、忙碌/过期守卫分散与历史加载缺守卫、超时错误处理多套风格；本包为 `app.js` 唯一写入者，不破坏 US1/US3 已接线行为
- [ ] T025 [P] [US4] 在 `web/src/known-info.js` 修复清单 GET 非超时错误被吞并清 expired，明确区分超时与非超时错误
- [ ] T026 [US4] 在 `web/src/g4-cards.js` 修复提案失败残留无按钮旧卡与确认锁两真相源撤回后不重弹卡，保持 US1/US3 已接线行为
- [ ] T027 [P] [US4] 在 `web/src/evidence.css`、`web/src/known-info.css`、`web/src/discover.css`、`web/src/memory-panel.css`、`web/admin.html` 清除旧蓝 hover、旧灰与独立 `:root` 生效规则，补齐 `:focus-visible`
- [ ] T028 [US4] 在 `web/src/style.css` 收敛禁用态透明度与输入边界声明，保持纸色深绿 token 单点定义与 WCAG 最低对比度不低于 4.5:1；本包为 `style.css` 唯一写入者
- [ ] T029 [US4] 运行 US4 定向前端单测、生产构建与全站视觉/聚焦检查，确认 0 failed

**Checkpoint**: 四个用户故事均独立可测。

---

## Phase 7: Polish & Cross-Cutting Concerns

**Purpose**: 契约收口、全量验证与证据归档。

- [ ] T030 [P] 复核 `tests/test_frontend_contract.py` 与 `tests/test_openapi_contract.py`，确保 7 入口与 53 路径契约无破坏性变更，OpenAPI 基线零改动
- [ ] T031 [P] 按 `specs/014-frontend-presentation/quickstart.md` 执行构建、Node 单测、契约测试与严格隔离全量回归，汇总至 `specs/014-frontend-presentation/validation-evidence.md`
- [ ] T032 [P] 人工验收准备：按宪法 v1.1.0 报明模型、成本/配额上限与隔离库，或记录任务书显式「真实模型验收豁免（人批）」；人工验收不预设台词、步骤与预期结果

---

## Dependencies & Execution Order

### Phase Dependencies

- **Setup (Phase 1)**: 无依赖，立即执行
- **Foundational (Phase 2)**: 依赖 Setup 完成；**BLOCKS 所有用户故事**
- **User Stories (Phase 3–6)**: 均依赖 Foundational；US1 为 MVP；US2/US3/US4 写域部分重叠（`app.js`、`g4-cards.js`、`trip-view.js`、`style.css`），按写域互斥分批派发，不盲目同批
- **Polish (Phase 7)**: 依赖所需用户故事完成

### User Story Dependencies

- **User Story 1 (P1)**: 依赖 Foundational；不依赖其他故事
- **User Story 2 (P2)**: 依赖 Foundational；可与 US1 的 `trip-view.js`/`g4-cards.js` 写域串行，其他文件并行
- **User Story 3 (P3)**: 依赖 Foundational；与 US1/US2 的 `app.js`/`g4-cards.js` 写域串行
- **User Story 4 (P4)**: 依赖 US1–US3 对接完成，集中修 `app.js`/`g4-cards.js`/`style.css` 共享文件与视觉残留

### Within Each User Story

- 测试任务先写并确认 FAIL，再实现
- 共享文件单一负责人收口；同一文件不得有两个并行任务写入
- 旧断言不得删除、跳过或放宽

### Parallel Opportunities

- Setup T001、T002 可并行
- Foundational T004、T005 可并行（T003 为 `style.css` 唯一写入者）
- US1 T006、T007、T008、T010 可并行；T009 独占 `app.js`
- US2 T012、T013、T014 可并行；T015 与 T016 视 US1 的 `g4-cards.js`/`trip-view.js` 是否已收口
- US3 T018、T019、T020 可并行；T021 独占 `app.js`/`g4-cards.js` 接缝
- US4 T023、T025、T027 可并行；T024 独占 `app.js`，T026 独占 `g4-cards.js`，T028 独占 `style.css`

---

## Parallel Example: User Story 1

```bash
# 同时启动 US1 测试与独立组件：
Task: "T006 [P] [US1] 新增 web/tests/g4-actions-014.test.js"
Task: "T007 [P] [US1] 在 web/src/g4-cards.js 实现生成/重新生成入口"
Task: "T008 [P] [US1] 在 web/src/trip-view.js 实现拖拽改序与确认弹窗"
Task: "T010 [P] [US1] 在 web/src/trip-map.js 与 web/src/trip-model.js 核对用时参考"

# app.js 接缝单独收口：
Task: "T009 [US1] 在 web/src/app.js 连接每轮模式与动作呈现"
```

---

## Implementation Strategy

### MVP First (User Story 1 Only)

1. Phase 1 Setup → Phase 2 Foundational
2. Phase 3 User Story 1
3. **STOP and VALIDATE**: `node --test web/tests/g4-actions-014.test.js` + `pnpm --dir web build`
4. 确认行程入口、拖拽改序与请示、非任务式自然回应后进入 US2

### Incremental Delivery

1. Setup + Foundational → token 与接缝冻结
2. US1 → 独立测试 → MVP（行程操作可信）
3. US2 → 独立测试 → 画像、位置与天气可用
4. US3 → 独立测试 → 出处、视频外链与机构授权闭环
5. US4 → 独立测试 → 缺陷全修与视觉清零
6. Polish → 构建、契约、全量回归、证据归档

### Parallel Team Strategy

Foundational 完成后，US1 的卡片/行程组件与 US2 的画像/开关组件写域不重叠可并行；`app.js`、`g4-cards.js`、`trip-view.js`、`style.css` 始终由单一负责人收口，US4 集中修复共享文件。

---

## Notes

- [P] 任务 = 不同文件、无未完成依赖；[Story] 标签对应 spec.md 用户故事
- 所有受约束字段均显式引用 `data-model.md` 的 `Entity.field`，不在任务中重复或改写规范约束
- 本特性不改 013 已验收后端行为与公开接口契约；前端入口与 `assets/` 契约保持不变
- 启动门：先产出任务书给人显式批准，再派 coder；coder 只回报「结论 → 证据路径 → 下一步建议」
