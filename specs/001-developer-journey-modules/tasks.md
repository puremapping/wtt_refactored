# Tasks: 开发者模块写者矩阵与契约清单

**Input**: `specs/001-developer-journey-modules/spec.md`、`plan.md`
**Tests**: 文档型交付物，无代码测试；以只读结构/覆盖/边界校验作为验收。

## Format: `[ID] [P?] [Story] Description`

- [P] 仅用于同阶段写域不同、无依赖的任务；本 feature 全部文档写入同一文件，故不标 `[P]`
- 每个任务带精确文件路径

## Phase 1: Setup

- [X] T001 读取事实来源并冻结核验基线：`README.md`、`DESIGN.md`、`PROJECT-OVERVIEW.md`、`CONTRIBUTING.md`、`docs/decisions.md`、`docs/README.md`、`specs/002-core-quality-hardening/polish-evidence.md`、`specs/002-core-quality-hardening/baseline-evidence.md` 及对应代码/测试文件（只读，不改文件）

## Phase 2: User Story 1 - 模块负责人按写者矩阵认领开发范围 (Priority: P1)

**Goal**: 产出 9 张模块卡、唯一写入者矩阵、契约/不变量清单与依赖图。
**Independent Test**: 仅凭文档能对 8 个典型变更场景确定主责模块、协作模块、禁止直接修改文件与验证关口。

- [X] T002 [US1] 在 `docs/design/DEVELOPER-MODULE-MAP.md` 写入核验基线/证据分级、9 个执行模块（F0 + M1–M8）的标准模块卡（每张含使命、纳入范围、非目标、独占文件/页面、对外契约、依赖、下游、不可破坏不变量、独立验证方式、成熟度/缺口、主要证据位置）与模块依赖关系图（参考 `specs/001-developer-journey-modules/spec.md` FR-001~FR-003、FR-008）
- [X] T003 [US1] 在 `docs/design/DEVELOPER-MODULE-MAP.md` 写入“文件/共享热点 → 唯一写入模块”写者矩阵（覆盖 `app/main.py`、`app/core/*`、`app/routers/deps.py`、`app/routers/pages.py`、`app/routers/chat.py`、`app/routers/itinerary.py`、`app/services/llm.py`、`app/services/conversation/*`（`routing.py` 归 M5 例外）、`wtt_core/*`、OpenAPI baseline、前端契约测试、`tests/conftest.py`、`style.css`/`browse.css` 与各页面入口）（参考 FR-004）

## Phase 3: User Story 2 - 新加入开发者沿轻量旅程导航快速上手 (Priority: P2)

**Goal**: 三条轻量轨道 + 文档口径冲突记录。
**Independent Test**: 新开发者仅凭导航能回答环境/空库/外部智能体边界/小程序导出原话等常见问题。

- [X] T004 [US2] 在 `docs/design/DEVELOPER-MODULE-MAP.md` 写入三条轻量开发者旅程导航（核心平台贡献者、机构接入开发者、下游/替代前端集成开发者；每条含入口/前置、关键步骤与触点、常见卡点与排障、完成/验证信号、对应模块）（参考 FR-007）
- [X] T005 [US2] 在 `docs/design/DEVELOPER-MODULE-MAP.md` 写入口径冲突记录表（文档说法 vs 当前证据口径/影响/建议核对位置，至少覆盖前后端形态、支持城市、目录索引路径、测试是否触碰真实库；不改写归档/调研历史）（参考 FR-009）

## Phase 4: User Story 3 - 维护者依据契约清单和冲突记录守住边界 (Priority: P3)

**Goal**: 契约/不变量清单、典型变更场景速查表与索引更新。
**Independent Test**: 任意跨模块提案可按清单指出契约、责任模块、同步基线/样例与验证关口；索引可定位新文档。

- [X] T006 [US3] 在 `docs/design/DEVELOPER-MODULE-MAP.md` 写入跨模块契约与冻结规则清单、核心业务与安全不变量清单（覆盖 FR-005、FR-006 全部条目）及“典型变更场景 → 主责模块 → 协作模块 → 必守契约/验证关口”速查表（至少覆盖 FR-012 七类场景）
- [X] T007 [US3] 更新 `docs/README.md` 设计文档索引，新增 `design/DEVELOPER-MODULE-MAP.md` 一行说明（参考 FR-011）

## Phase 5: Polish & Cross-Cutting Concerns

- [X] T008 只读验收：检查 `docs/design/DEVELOPER-MODULE-MAP.md` 含 9 张模块卡且 FR-003 字段齐全、写者矩阵/契约/不变量覆盖 FR-004~FR-006、三条轨道/冲突表/速查表存在、`docs/README.md` 已索引；确认 `git diff --name-only` 仅含文档与 001 规格产物，契约文件 SHA-256 与 002 基线 12/12 一致，`data/wtt.db` 不存在
- [X] T009 记录 001 验收证据到 `specs/001-developer-journey-modules/polish-evidence.md`，由 orchestrator 勾选任务并整理 `[parent] docs: add developer module map (001)` 提交（仅文档、001 规格与索引）

## Dependencies & Execution Order

- T001 → T002 → T003 → T004 → T005 → T006 → T007 → T008 → T009
- 所有文档任务串行写入 `docs/design/DEVELOPER-MODULE-MAP.md`（同一文件，不可并行）；T007 为不同文件但依赖文档定稿

## Implementation Strategy

- 单个 coder 按 T001–T007 顺序完成文档与索引，回报后由 orchestrator 做 T008 只读验收与 T009 收口；用户已通过“1->2”明确批准 P1 文档交付
