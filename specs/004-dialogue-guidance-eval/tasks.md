---
description: "Task list — 004 dialogue guidance strategy library and offline simulation evaluation"
---

# Tasks: 对话引导策略库与离线模拟评估

**Input**: Design documents from `specs/004-dialogue-guidance-eval/`

**Prerequisites**: plan.md, spec.md, research.md, data-model.md, contracts/guidance-eval-contracts.md, quickstart.md

**Tests**: 本规格要求离线可验测试与 TDD 回归，故每个用户故事包含测试先行任务；新增测试均放在独立新文件，不修改既有测试断言。

**Organization**: 按 Feature Phase（Setup → Foundational → US1 → US2 → US3 → Polish）组织。并行判据 = 写域不重叠 + 无未完成依赖；同一文件只能有一个任务写入。

> **启动门提醒（orchestrator）**：生成 `tasks.md` 后 MUST 先产出 `specs/004-dialogue-guidance-eval/dispatches/` 任务书交人工审批；**人工显式批准后才可派 coder**。批准并验收后由 orchestrator 勾选 `[X]`。

## Format: `[ID] [P?] [Story] Description`

- **[P]**: 同阶段内可与其他 `[P]` 并行（写域文件互不相同、依赖已完成）
- **[Story]**: 仅 User Story phase 使用（`[US1]` / `[US2]` / `[US3]`）
- Setup / Foundational / Polish 任务不带 story label

## Path Conventions

- 策略与模拟器代码：`app/services/conversation/` 与 `app/services/conversation/simulation/`
- 本地 CLI：`app/scripts/`
- 测试：`tests/`（全部为新增独立文件，除只读回归）

---

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: 确认基线与契约未变基准，只读检查，不改业务代码。

- [X] T001 运行离线基线并记录结果：`.venv/Scripts/python.exe -m pytest tests/ products/miniapp/mvp/tests/ -o addopts="" -q`，确认既有 573 项测试通过（或记录更高基线）、失败数为 0；确认 `data/wtt.db` 运行前不存在或记录其字节长度（涉及 `tests/`、`products/miniapp/mvp/tests/`、`data/wtt.db`）
- [X] T002 [P] 只读计算契约与关键文件 SHA-256 作为本 feature 未变对照：`tests/baseline/openapi-baseline.json`、`app/core/db.py`、`app/routers/chat.py`、`wtt_core/profile.py`、`wtt_core/auth.py`、`web/vite.config.js` 与 `web/` 下 7 个入口 HTML（只读，不修改文件）

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: 冻结 `strategy_mode` 服务端开关、配置默认值与内部 guidance 存储字段；公开聊天契约不变。

**⚠️ CRITICAL**: 本阶段全部验收通过前，不派发 US1 / US2 / US3 用户故事任务。

- [X] T003 先写并运行预期失败的测试文件 `tests/test_guidance_mode_config.py`：验证 `GUIDANCE_STRATEGY` 默认 `guided`、`Conversation` 存在内部 `guidance` 字段且 `to_dict()` 不输出它、`conversation.chat` 接受可选 `strategy_mode`（`baseline`/`guided`/None）且非法值抛 `ValueError`、客户端通过 `/api/chat` body 传 `strategy_mode` 不会改变服务端模式（依据 `contracts/guidance-eval-contracts.md` C1）
- [X] T004 [P] 在 `app/core/config.py` 增加 `GUIDANCE_STRATEGY = os.environ.get("GUIDANCE_STRATEGY", "guided").strip().lower()`（默认 `guided`；合法性校验由调用方执行），不改其他配置项（依赖 T003）
- [X] T005 [P] 在 `app/services/conversation/models.py` 为 `Conversation` 增加可选内部字段 `guidance: dict | None = None`（默认 `None`），并从 `to_dict()` 中排除该字段以保持公开序列化不变（依赖 T003）
- [X] T006 在 `app/services/conversation/orchestrator.py` 的 `chat` 签名末尾增加可选 `strategy_mode: str | None = None`：None 读取 `GUIDANCE_STRATEGY`，非 `baseline`/`guided` 抛 `ValueError`；本阶段先保持 `guided` 走原编排行为并置 `conv.guidance = None`（US1 再接入策略）；运行 `tests/test_guidance_mode_config.py` 与 `tests/test_orchestrator.py`、`tests/test_openapi_contract.py` 确认通过（依赖 T004、T005）

**Checkpoint**: `strategy_mode` 内部参数与配置就绪，公开契约未变 → 三条用户故事轨道可并行开始。

---

## Phase 3: User Story 1 - 智能体按对话缺口选择引导方式，不再把“去哪”抛回给用户 (Priority: P1) 🎯 MVP

**Goal**: 提供确定性 `guided` 策略与全路径兜底；`baseline` 完全保持原行为；硬策略违规由服务端确定性话术修正且不新增模型调用。

**Independent Test**: 只用本故事新测试文件（`test_guidance_strategy.py` + `test_guidance_enforcement.py`）与既有对话回归测试即可验证，不依赖 US2/US3 代码。

**写域（唯一写入）**: `app/services/conversation/guidance.py`、`app/services/conversation/prompts.py`、`app/services/conversation/orchestrator.py`、`tests/test_guidance_strategy.py`、`tests/test_guidance_enforcement.py`（只读复用 `app/services/conversation/policies.py`，不修改它）

### Tests for User Story 1 (write FIRST, expect FAIL)

- [X] T007 [P] [US1] 创建并运行预期失败的 `tests/test_guidance_strategy.py`：覆盖缺动机/目的地开放、有动机但缺时长或同伴、ready 已满、首轮信息极全但轮数未达门槛、明确生成指令、明确拒答、事实问答、用户修正/撤回、跨团队/城市无关纯状态计算；断言决策确定性、动作枚举、优先级、`baseline` 不产生 `GuidanceDecision`、`guided` 默认不产生额外模型调用（约束引用：`data-model.md` `GuidanceDecision.strategy_id` / `action` / `target_gap` / `priority` / `reason_codes` / `destination_open` / `forbid_open_destination_question`）
- [X] T008 [P] [US1] 创建并运行预期失败的 `tests/test_guidance_enforcement.py`（FakeLLM + 临时库 fixture）：验证正常两轮/多轮模型调用次序与次数在 `guided` 与 `baseline` 下一致（抽取→回复，不新增模型调用）、模型回复含“你想去哪个城市”纯反问时被服务端替换为含 ≥2 选项的兜底话术、明确排行程不被追问压制、工具被拦后重问/最终兜底也不输出违规纯反问、不支持城市硬拦截与机构接管回复不被覆盖、`conv.guidance` 记录决策但 `public_profile`/`to_dict` 不泄露（依赖 `tests/test_guidance_mode_config.py` 已就绪）

### Implementation for User Story 1

- [X] T009 [US1] 实现新文件 `app/services/conversation/guidance.py`：定义不可变 `GuidanceDecision` 数据结构、确定性 `build_guidance_decision(...)`（使用现有意图规则/支持城市集合，不直接改画像）、策略 prompt 指令构造函数与 `enforce_guidance(...)` 确定性硬策略兜底（常见“只问去哪个城市/想去哪里玩且无方向”识别、多缺口连环问识别、明确执行指令跳过策略替换），话术简短且每组 2–3 个选项，不得硬编码不支持城市（约束引用：`data-model.md` `GuidanceDecision.strategy_mode`, `GuidanceDecision.strategy_version`, `GuidanceDecision.strategy_id`, `GuidanceDecision.action`, `GuidanceDecision.target_gap`, `GuidanceDecision.priority`, `GuidanceDecision.reason_codes`, `GuidanceDecision.destination_open`, `GuidanceDecision.forbid_open_destination_question`, `GuidanceDecision.single_topic`, `GuidanceDecision.max_options`, `GuidanceDecision.required_elements`, `GuidanceDecision.fallback_text`；依赖 T007、T008）
- [X] T010 [US1] 集成 `app/services/conversation/prompts.py` 与 `app/services/conversation/orchestrator.py`：`_build_reply_messages` 增加默认 `None` 的可选 `guidance` 参数（None/`baseline` 输出与改造前一致），`guided` 时在第二次回复 prompt 追加策略指令且保留原“事实诚实/城市边界/明确指令优先/简短风格”规则；`orchestrator.chat` 在画像合并与 ready 判定后构建 `GuidanceDecision`、写入内部 `conv.guidance`，并在工具清洗/数据边界/强制生成补调/机构接管之后仅对未被接管、未被数据边界拦截、无工具调用的本地回复执行 `enforce_guidance`（回复为空时优先用合规 `fallback_text` 或既有 `_fallback_reply`），全程不新增模型调用；不修改 `app/routers/chat.py`（依赖 T009）
- [X] T011 [US1] 运行 US1 独立验收与回归：`.venv/Scripts/python.exe -m pytest tests/test_guidance_strategy.py tests/test_guidance_enforcement.py tests/test_guidance_mode_config.py tests/test_orchestrator.py tests/test_policies.py tests/test_profile.py tests/test_openapi_contract.py -o addopts="" -q` 确认全绿；只读检查 `git diff --name-only` 中本故事仅含声明写域文件

**Checkpoint**: US1 可独立交付（MVP）。

---

## Phase 4: User Story 2 - 开发者用可复现的模拟用户比较引导效果 (Priority: P2)

**Goal**: 实现可校验 Persona、脚本/可插拔模拟器、隔离 harness、确定性指标、record-replay 与 JSON+Markdown 基准报告 CLI；不依赖 US1 的 guided 改进效果即可独立测试运行器与指标正确性（在 US1 完成后才验证策略改进幅度）。

**Independent Test**: 仅运行本故事的新测试文件与 CLI 即可验证 persona 校验、披露/撤回语义、指标、回放和报告生成；测试只断言报告结构、样本量与确定性，不在本故事单独断言 `guided` 优于 `baseline`。

**写域（唯一写入）**: `app/services/conversation/simulation/personas.py`、`app/services/conversation/simulation/simulators.py`、`app/services/conversation/simulation/metrics.py`、`app/services/conversation/simulation/replay.py`、`app/services/conversation/simulation/harness.py`、`app/services/conversation/simulation/__init__.py`、`app/services/conversation/simulation/benchmarks/g1_personas.json`、`app/scripts/run_guidance_eval.py` 及本故事 5 个新增测试文件（**不修改** `gate.py`，`gate.py` 归 US3）

### Tests for User Story 2 (write FIRST, expect FAIL)

- [X] T012 [P] [US2] 创建并运行预期失败的 `tests/test_simulation_personas.py`：覆盖合法 Persona 校验、四个风格枚举、允许 11 个画像业务字段、禁止 `summary`/`_` 内部字段、动机七类、时长/强度范围、事实 ID 唯一且 `turns` 披露引用存在、非法输入与 extra 字段报错、默认基准加载（约束引用：`data-model.md` `PersonaCard.persona_id` / `style` / `attributes` / `facts` / `turns` / `forbidden_values` / `acceptance_rules` / `patience_turns` / `destination_flexible` / `max_options_per_question`）
- [X] T013 [P] [US2] 创建并运行预期失败的 `tests/test_simulation_metrics.py`：用合成轨迹验证 `RatioMetric` 分子/分母与零分母、nearest-rank P50/P90、未 ready 按有效上限计入且单独报未 ready 率、当前 truth 捕获率、历史未披露不计污染、撤回值/修正后旧值残留计污染、无效提问率（已知字段非纠正重问、`destination_flexible` 纯反问）、分层与 `ready` 时字段捕获、JSON→Markdown 数字一致（约束引用：`data-model.md` `RatioMetric` / `MetricReport` 全部字段）
- [X] T014 [P] [US2] 创建并运行预期失败的 `tests/test_simulation_replay.py`：覆盖 `passthrough`/`record`/`replay` 三种模式、`json_chat` 与 `chat_raw`（含 tool_calls）序列化往返、回放零外部调用且响应一致、文件名安全规则、metadata/prompt/策略指纹不匹配时报 replay mismatch 而不静默返回旧结果、不写 API key（约束引用：`data-model.md` `RecordReplayEntry` / `ReplayMetadata` 全部字段）
- [X] T015 [P] [US2] 创建并运行预期失败的 `tests/test_simulation_harness.py`（全用脚本模拟器 + 假模型）：验证 ground-truth/fact_id/披露规则绝不作为参数传给 `conversation.chat`，只传 `message` 与 `user_id=None`；验证临时 DB/城市缓存隔离、匿名会话清理、`TruthTracker` 三种状态流转、`effective_turn_cap = min(patience_turns, max_turns)`、六种 `terminal_reason` 覆盖、披露 `evidence_span` 非子串时标记 `needs_manual_review=true` 与一致性警告（不依赖 US1 guided 结果断言）
- [X] T016 [P] [US2] 创建并运行预期失败的 `tests/test_guidance_eval_cli.py`：通过 CLI `main(argv)` 或模块调用指定 `tmp_path` 输出目录，断言生成 `report.json` 与 `report.md`、Markdown 数字由 JSON 一致渲染、`evidence_level` 默认 `scripted_logic`、样本量与分层键齐全、不传 `--output-dir` 时写临时目录、参数非法时报错、报告不含 `.env`/API key/鉴权串、默认运行零外部网络调用（不在本任务断言 guided 优于 baseline）

### Implementation for User Story 2

- [X] T017 [P] [US2] 创建 `app/services/conversation/simulation/__init__.py` 并实现 `app/services/conversation/simulation/personas.py`：用 Pydantic v2（`extra="forbid"`）实现 `PersonaCard`、`PersonaFact`、`ScriptTurn`、`ScriptCondition` 与列表/基准加载器，执行允许字段/动机/范围/fact 引用/唯一 ID 校验，并提供从属性构造 facts 的辅助函数（约束引用：`data-model.md` `PersonaCard.persona_id`, `PersonaCard.style`, `PersonaCard.attributes`, `PersonaCard.facts`, `PersonaCard.turns`, `PersonaCard.forbidden_values`, `PersonaCard.acceptance_rules`, `PersonaCard.patience_turns`, `PersonaCard.destination_flexible`, `PersonaCard.max_options_per_question`, `PersonaFact.fact_id`, `PersonaFact.field`, `PersonaFact.value`, `ScriptTurn.id`, `ScriptTurn.message_template`, `ScriptTurn.disclosures`, `ScriptTurn.conditions`, `ScriptCondition.always`, `ScriptCondition.match_any`；依赖 T012）
- [X] T018 [P] [US2] 实现 `app/services/conversation/simulation/metrics.py`：只消费 `SimulationTrace` dict（不 import harness 避免循环依赖），实现字段值规范化匹配、`RatioMetric` 构造、nearest-rank P50/P90、未 ready 截断与未 ready 率、字段捕获率、字段污染率、无效提问率、放弃率、硬约束违规计数、`ready` 字段捕获、`overall`+4 风格层聚合及 `MetricReport` 组装与 JSON→Markdown 渲染（所有比率带分子/分母/sample_size；约束引用：`data-model.md` `RatioMetric.value`, `RatioMetric.numerator`, `RatioMetric.denominator`, `RatioMetric.sample_size`, `MetricReport.report_version`, `MetricReport.benchmark_id`, `MetricReport.evidence_level`, `MetricReport.created_at`, `MetricReport.run_fingerprint`, `MetricReport.strategies`, `MetricReport.personas`, `MetricReport.metrics`, `MetricReport.failed_scenario_ids`, `MetricReport.warnings`；依赖 T013）
- [X] T019 [P] [US2] 实现 `app/services/conversation/simulation/replay.py`：实现可注入 LLM 的 `ReplayableLLM`（`json_chat`/`chat_raw`/`chat`）与回放存储，`passthrough`/`record`/`replay` 模式、canonical JSON 请求哈希、`request_hash.replace(':', '_') + '.json'` 安全文件名、metadata 比对失配抛错、原子写入、`chat_raw` message/tool_calls 序列化与还原；绝不写入 API key（约束引用：`data-model.md` `RecordReplayEntry.cache_version`, `RecordReplayEntry.request_hash`, `RecordReplayEntry.metadata`, `RecordReplayEntry.response`, `ReplayMetadata.component`, `ReplayMetadata.persona_id`, `ReplayMetadata.persona_hash`, `ReplayMetadata.strategy_mode`, `ReplayMetadata.strategy_version`, `ReplayMetadata.prompt_hash`, `ReplayMetadata.model_id`, `ReplayMetadata.params`；依赖 T014）
- [X] T020 [P] [US2] 实现 `app/services/conversation/simulation/simulators.py`：定义只含 persona、用户可见历史轮与本地状态、**不含**系统 profile/ready 的 `SimulatorContext`；实现脚本模拟器（按 `ScriptTurn.conditions` 确定性选步、渲染模板、生成 evidence span）与 `LLMPersonaSimulator`（接收可注入模型/客户端接口、解析 JSON 输出、校验 fact_id 与 evidence_span 子串并产出一致性警告/人工复核标记），统一输出 `SimulatedUserTurn`（约束引用：`data-model.md` `SimulatedUserTurn.message`, `SimulatedUserTurn.disclosures`, `SimulatedUserTurn.corrections`, `SimulatedUserTurn.retractions`, `SimulatedUserTurn.revealed_fact_ids`, `SimulatedUserTurn.consistency_warnings`, `SimulatedUserTurn.needs_manual_review`, `Disclosure.fact_id`, `Disclosure.evidence_span`, `Correction.old_fact_id`, `Correction.new_fact_id`；依赖 T012、T017）
- [X] T021 [P] [US2] 创建 `app/services/conversation/simulation/benchmarks/g1_personas.json`（先确保父目录存在）：写入 **24 个**合法 persona（4 个风格各 **6 个**），覆盖缺动机/目的地开放、缺时长/同伴、有必去与避忌、中途修正/撤回、明确拒答或对抗；每个 persona 的脚本 step 包含合法 `disclosures` 与对应话术片段、非空 `patience_turns`，加载后用 `PersonaCard` 全部校验通过（约束引用：`data-model.md` `PersonaCard.persona_id`, `PersonaCard.style`, `PersonaCard.attributes`, `PersonaCard.facts`, `PersonaCard.turns`, `PersonaCard.patience_turns`, `PersonaCard.destination_flexible`；依赖 T017）
- [X] T022 [US2] 实现 `app/services/conversation/simulation/harness.py` 并跑 `tests/test_simulation_harness.py` 与 `tests/test_simulation_personas.py`：实现 `TruthTracker`（应用 disclosures/corrections/retractions 到各集合）与 `trace_truth_snapshot`；实现临时 SQLite fixture 上下文（只改 `app.core.db.DB_PATH`、初始化并写入确定性北京/成都支撑行、进出时 invalidate `cities` 缓存并还原路径）与匿名会话清理；驱动 `conversation.chat`（`user_id=None`、注入 `strategy_mode` 与目标模型）时**只传 `SimulatedUserTurn.message`**，产出完整 `SimulationTrace`（含 `truth_snapshot`）与终止判定（约束引用：`data-model.md` `TruthTracker.current_fact_by_field`, `TruthTracker.ever_disclosed_fact_ids`, `TruthTracker.ever_disclosed_values_by_field`, `TruthTracker.forbidden_values_by_field`, `TruthTracker.superseded_fact_ids`, `SimulationTrace.persona_id`, `SimulationTrace.style`, `SimulationTrace.strategy_mode`, `SimulationTrace.strategy_version`, `SimulationTrace.run_fingerprint`, `SimulationTrace.turns`, `SimulationTrace.ready_turn`, `SimulationTrace.terminal_reason`, `SimulationTrace.effective_turn_cap`, `SimulationTrace.needs_manual_review`, `SimulationTrace.consistency_warnings`, `TraceTurn.turn`, `TraceTurn.user_message`, `TraceTurn.assistant_reply`, `TraceTurn.tool_calls`, `TraceTurn.system_profile`, `TraceTurn.guidance_decision`, `TraceTurn.disclosed_fact_ids`, `TraceTurn.truth_snapshot`, `TruthSnapshot.current`, `TruthSnapshot.ever_values`, `TruthSnapshot.forbidden_values`, `TruthSnapshot.superseded_values`；依赖 T020）
- [X] T023 [US2] 实现 `app/scripts/run_guidance_eval.py` 并跑 `tests/test_guidance_eval_cli.py`：实现 C8 参数解析与 `main(argv)`；默认读取内置 `g1_personas` 基准，用脚本模拟器与离线假目标模型（不触发 `itinerary_flow` 的 LLM 叙述或真实推荐外部调用）分别按 `--strategies` 跑配对轨迹、调用 `metrics.py` 组装 `MetricReport`、计算 canonical JSON 的 `run_fingerprint`、从 JSON 生成 Markdown，写入 `--output-dir`（默认系统临时目录）`report.json` 与 `report.md`；非法 `--strategies`/`--benchmark` 返回非零退出码；不调用 gate 模块（US2 独立）（依赖 T018、T020、T021、T022）
- [X] T024 [US2] 运行 US2 独立验收：`tests/test_simulation_personas.py`、`tests/test_simulation_metrics.py`、`tests/test_simulation_replay.py`、`tests/test_simulation_harness.py`、`tests/test_guidance_eval_cli.py` 全绿；CLI 默认基准运行到临时目录耗时 <60s 且报告样本量正确；确认仓库 `data/wtt.db` 未创建/未变化

**Checkpoint**: US2 模拟评估器与报告工具可独立运行（在 US1 完成后进入 Polish 验证改进幅度）。

---

## Phase 5: User Story 3 - 维护者用统一发布门禁决定是否启用新策略 (Priority: P3)

**Goal**: 提供不依赖 US1/US2 代码、只消费 `MetricReport` dict 的纯函数发布门禁；可完全独立测试。

**Independent Test**: 只运行 `tests/test_simulation_gate.py`，用合成报告覆盖全部通过/拒绝分支即可验收。

**写域（唯一写入）**: `app/services/conversation/simulation/gate.py`、`tests/test_simulation_gate.py`

- [X] T025 [P] [US3] 创建并运行预期失败的 `tests/test_simulation_gate.py`：用合成报告覆盖通过、空样本、总样本 <20、任一风格层缺失或样本 <4、硬约束违规非零、画像污染率高于基线、`destination_open` 无效提问率下降 <80% 且未归零、`drip_feed`/`destination_open` P50 高于基线、存在 `needs_manual_review=true` 未复核样本、阈值覆盖合法性、纯函数确定性（约束引用：`data-model.md` §8 规则）
- [X] T026 [US3] 实现 `app/services/conversation/simulation/gate.py`（**不修改** `app/scripts/run_guidance_eval.py`）：实现纯函数 `evaluate_gate(report: dict, gate_config: dict | None = None)`（或接收明确 baseline/candidate 字典的等价签名并在文档注明），按 §8.1 规则逐项判定并输出 `GateResult`；失败项记录 rule/expected/actual，受影响 persona ID 去重排序，保证同输入同输出；空样本/缺失分层/Manual review 样本一律不通过（约束引用：`data-model.md` `GateResult.gate_version`, `GateResult.passed`, `GateResult.failures`, `GateResult.details`, `GateResult.affected_persona_ids`, `GateFailure.rule`, `GateFailure.expected`, `GateFailure.actual`；依赖 T025）
- [X] T027 [US3] 运行 `.venv/Scripts/python.exe -m pytest tests/test_simulation_gate.py -o addopts="" -q` 确认全绿；确认本故事只改 `gate.py` 与 `test_simulation_gate.py`

**Checkpoint**: US3 发布门禁可独立交付。

---

## Phase 6: Polish & Cross-Cutting Concerns

**Purpose**: 跨故事集成验证、全量离线回归、契约与隐私边界复核、验收证据落盘。

- [X] T028 执行 `specs/004-dialogue-guidance-eval/quickstart.md` 第 2–4 节：运行 `tests/test_guidance_strategy.py`、`tests/test_guidance_enforcement.py`、全部 simulation 测试文件及 `app/scripts/run_guidance_eval.py`（输出到系统临时目录），确认 `report.json` 与 `report.md` 一致、24 个 persona/4 层齐全、在 US1 完成后满足 SC-002 与 `hard_constraint_violation_count == 0`，并验证记录门禁对合成报告给出与阈值一致的结果
- [X] T029 执行全量离线回归：`.venv/Scripts/python.exe -m pytest tests/ products/miniapp/mvp/tests/ -o addopts="" -q`、`node --test web/tests/walks.test.js`、`cd web && pnpm build`、`pytest tests/test_openapi_contract.py tests/test_frontend_contract.py` 全部通过；确认 `data/wtt.db` 运行前后不存在或字节一致
- [X] T030 只读复核写域与契约：对照 T002 哈希确认 `tests/baseline/openapi-baseline.json`、`app/core/db.py`、`app/routers/chat.py`、`wtt_core/profile.py`、`wtt_core/auth.py`、`web/vite.config.js` 与 `web/` 入口 HTML 未变；`git diff --name-only` 与 untracked 新文件均在 `plan.md` 声明范围内，未改 `policies.py`、`wtt_core/`、前端源码或既有测试断言
- [X] T031 写入验收证据文件 `specs/004-dialogue-guidance-eval/validation-evidence.md`：记录各项测试数量、基准报告关键指标与临时报告路径、契约哈希复核结果、默认策略开关说明、已知局限（`scripted_logic` 不等于真实 GLM 效果，真实模型录制需单独审批）；供 orchestrator 收口勾选任务与后续提交审批

---

## Dependencies & Execution Order

### Phase Dependencies

- **Setup (Phase 1, T001–T002)**: 无依赖，只读执行
- **Foundational (Phase 2, T003–T006)**: 依赖 Setup；**阻塞所有用户故事**
- **User Story 1 (Phase 3, T007–T011)**: 依赖 Foundational
- **User Story 2 (Phase 4, T012–T024)**: 依赖 Foundational；不依赖 US1 代码（独立验收不断言策略改进幅度）
- **User Story 3 (Phase 5, T025–T027)**: 依赖 Foundational；不依赖 US1/US2 代码
- **Polish (Phase 6, T028–T031)**: 依赖 US1、US2、US3 全部完成；串行收口

### User Story Dependencies

- **US1 (P1)**: 独立；T007/T008 → T009 → T010 → T011
- **US2 (P2)**: 独立；测试 T012–T016 并行先行；实现依赖链：
  - 并行组 A（测试完成后）：T017（personas）、T018（metrics）、T019（replay）
  - 并行组 B（T017 完成后）：T020（simulators）、T021（benchmark JSON）
  - 串行汇合：T020 → T022（harness）；T018 + T021 + T022 → T023（CLI）→ T024
- **US3 (P3)**: 独立；T025 → T026 → T027

### 写域冲突规则

- `orchestrator.py` 先由 Foundational T006 写，US1 开始后由 T010 独占写，绝不同时派。
- `personas.py`（T017）与 `simulators.py`（T020）有先后依赖，不并行写。
- `simulation/__init__.py` 只由 T017 创建/写入；其他 simulation 任务不改它。
- US2 的 `run_guidance_eval.py` 与 US3 的 `gate.py` 分属不同文件，故 US2/US3 可以并行推进；US3 不修改 US2 的 CLI。

### Parallel Opportunities

1. Setup：T001 与 T002 可并行（只读）。
2. Foundational：T004 与 T005 在 T003 完成后可并行；T006 等二者完成后执行。
3. Foundational 完成后，**三条故事轨道可并行启动**（US1 写 runtime 文件、US2 写 simulation 文件、US3 写 gate 文件，写域两两不交）。同一轨道内未标 `[P]` 的任务由该轨道负责人顺序执行。
4. US1 内部：T007 与 T008 可并行。
5. US2 内部：T012–T016 可并行；T017/T018/T019 可并行；T020 与 T021 可并行。

### Parallel Example（Foundational 完成后）

```text
Track US1 (Runtime Guidance, 1 coder):
  T007 + T008 (测试文件不同，可同 coder 顺序写或两测试任务并行) → T009 → T010 → T011

Track US2 (Simulation Harness, 内部按依赖分批，可由 1 coder 主导或按写域拆任务):
  T012–T016 测试先行 → 并行组 A (T017/T018/T019) → 并行组 B (T020/T021) → T022 → T023 → T024

Track US3 (Release Gate, 1 coder):
  T025 → T026 → T027
```

> 若希望减少 coder 数量，US1、US2、US3 三个大轨道各派 1 个 coder 并行即可；US2 内部也可按上述依赖再拆成写域互斥的并行任务，但不得让两人同时写同一文件。

---

## Implementation Strategy

### MVP First

1. Setup + Foundational
2. 完成 US1（对话引导策略与兜底）
3. **STOP and VALIDATE**：单独运行 US1 测试确认对话行为改善、公开契约不变

### Incremental Delivery

1. US1 独立交付对话策略改进
2. US2 加入离线模拟与对比报告
3. US3 加入发布门禁
4. Polish 跑完整基准与全量回归后收口

### Parallel Team Strategy

- Foundational 由 1 个 coder 串行完成。
- 之后最多并行派 3 个故事线 coder（US1 / US2 / US3）；若要更细粒度并行，US2 按上文并行组 A/B 写域互斥任务分批派发，同一任务不得跨写域。
- reviewer 默认对同批改动合并审查；若 Runtime 与 Simulation 测试规模过大，可分两个 reviewer 各审一块，再由 orchestrator 汇总。
- 启动门：在 `/speckit.implement` 先写 `dispatches/` 任务书并停下等人工批准。

---

## Notes

- 测试先行：每个新测试文件先写并确认失败，再写对应实现。
- 公开 `/api/chat` 不接受客户端 strategy/persona 参数；OpenAPI baseline 预期字节不变。
- 默认测试与 CLI 均零真实模型/外部服务请求，不触碰真实 `data/wtt.db`。
- 只有 orchestrator 在验收通过后勾选 `[X]`。
