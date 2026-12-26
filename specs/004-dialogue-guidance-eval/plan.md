# Implementation Plan: 对话引导策略库与离线模拟评估

**Branch**: `004-dialogue-guidance-eval` | **Date**: 2026-12-24 | **Spec**: [spec.md](./spec.md)

## Summary

在不改变公开聊天接口契约的前提下，为本地对话助手增加一套确定性的**对话引导策略库**，解决“用户不知道去哪时还反问去哪”“一次连环问多个缺口”“明确要求排行程却被追问”等问题。策略由服务端计算并注入既有第二次 LLM 回复调用；若模型输出违反硬策略（尤其是“目的地开放”场景只抛回目的地问题），服务端用确定性话术替换/修正，不额外调用模型。

同时交付一套**离线模拟评估系统**：用带 ground-truth 的脚本 persona 与可插拔 LLM persona 模拟用户，在隔离的内存/临时环境中驱动现有对话编排；评估器只依据用户本轮实际披露的事实计算画像捕获率、污染率、无效提问率、ready 轮数等确定性指标；支持 `baseline` 与 `guided` 配对对比、record-replay 复现，以及发布门禁。默认基准 24 个 persona、4 个风格层，全部零真实模型/网络请求。

## Technical Context

**Language/Version**: Python >=3.13（当前环境为 CPython 3.14.7）

**Primary Dependencies**: FastAPI、Pydantic v2（既有依赖）、pytest；无新增第三方依赖。JSON/hashlib/tempfile/argparse 均用标准库。

**Storage**: 评估运行不持久化业务数据；匿名会话仍走进程内存；需要城市/景点支撑时由 harness 使用临时 SQLite fixture。真实用户会话与 `data/wtt.db` 不被读取或写入。

**Testing**: pytest 离线测试 + `app/scripts/run_guidance_eval.py` 本地基准命令；既有 573 项离线回归继续作为安全网。

**Target Platform**: 本地/单机服务；评估器为开发者 CLI 与进程内库。

**Project Type**: Web 应用（对话策略增强）+ 开发者评估工具（无前端页面改动）。

**Performance Goals**: 默认 G1 基准（24 persona × baseline/guided 配对）在本地 <60 秒完成；单轮对话策略计算 <10ms（纯 Python 决策，不新增网络调用）。

**Constraints**: 
- 默认测试零真实 LLM、零真实外站、零真实业务库副作用；
- 公开 `/api/chat` 请求/响应结构不变，OpenAPI baseline 预期不变；
- 不新增模型调用：正常轮仍为“抽取 + 回复”两次调用，既有工具拦截重问路径保持；
- 不削弱画像合并、证据校验、占位词清洗、工具白名单、数据边界硬拦截；
- 不修改推荐/行程算法；
- 不实现在线 A/B、自动自学习、长期记忆。

**Scale/Scope**: 1 个策略引擎、1 个模拟子包、1 个本地 CLI、约 24 个默认 persona；预计新增 6 组测试文件。

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

- **I. 业务规则内聚，入口只做编排**：PASS。引导策略与评估逻辑放 `app/services/conversation/guidance.py` 与 `app/services/conversation/simulation/`；公开 `/api/chat` router 不新增业务分支。
- **II. 模型负责表达，代码负责约束**：PASS。策略选择是确定性代码；硬策略违规由服务端确定性话术兜底；两次 LLM 调用与工具白名单保持不变。
- **III. 隔离与隐私默认安全**：PASS。模拟 persona ground-truth 不进生产会话/事件；评估默认匿名会话 + 临时库；报告不写密钥、不存 persona 未授权原文。
- **IV. 契约先行，写域互斥，离线可验**：PASS。公开聊天契约不变；内部 `chat(strategy_mode=...)` / guidance / simulator / metric contract 在 Foundational 冻结后允许并行任务；默认测试零外部调用。
- **V. 共享内核克制，实验提取转正**：PASS。不修改 `wtt_core/`；只复用 `experiments/genui-probe`、`spike_sse_stream`、既有调研中的模式，不搬迁目录。

**Post-Design Re-check**：Phase 1 设计完成后重新核对，仍全部 PASS，无 Complexity Tracking 违规。

## Project Structure

### Documentation (this feature)

```text
specs/004-dialogue-guidance-eval/
├── plan.md                                  # 本文件
├── research.md                              # Phase 0：决策与被否方案
├── data-model.md                            # Phase 1：策略/Persona/轨迹/指标/门禁模型
├── quickstart.md                            # Phase 1：离线验证与基准运行指南
├── contracts/
│   └── guidance-eval-contracts.md           # 内部契约冻结（供 tasks 并行使用）
└── tasks.md                                 # /speckit.tasks 后产出
```

### Source Code (repository root)

```text
app/
├── core/
│   └── config.py                            # 增加 GUIDANCE_STRATEGY 配置（默认 guided；仅服务端读取）
├── services/
│   └── conversation/
│       ├── guidance.py                      # 新增：确定性引导状态/策略/兜底话术
│       ├── prompts.py                       # guided 模式把引导指令注入回复 prompt；baseline 输出保持原样
│       ├── orchestrator.py                  # 画像合并后计算决策；回复后做硬策略兜底；不改变两次调用
│       ├── policies.py                      # 兜底回复与既有意图白名单/数据边界协作
│       └── simulation/
│           ├── __init__.py
│           ├── personas.py                  # PersonaCard / fact / script 的 Pydantic 校验
│           ├── simulators.py                # 脚本模拟器 + LLM persona 模拟器接口
│           ├── harness.py                   # 隔离驱动既有 conversation.chat 的多轮运行器
│           ├── metrics.py                   # 确定性指标计算
│           ├── replay.py                    # 目标模型/模拟器调用的 record-replay
│           ├── gate.py                      # 发布门禁纯函数
│           └── benchmarks/
│               └── g1_personas.json         # 默认 24 个 persona 数据
└── scripts/
    └── run_guidance_eval.py                 # 本地基准 CLI（JSON+Markdown 报告）

tests/
├── test_guidance_strategy.py                # 纯策略决策/状态映射
├── test_guidance_enforcement.py             # 两次调用不变、硬策略兜底、baseline/guided 切换
├── test_simulation_personas.py              # persona 校验/非法输入
├── test_simulation_metrics.py               # 指标公式、污染/捕获/无效提问边界
├── test_simulation_gate.py                  # 门禁通过/拒绝与空样本
├── test_simulation_replay.py                # record-replay 指纹与失配拒绝
└── test_guidance_eval_cli.py                # CLI 运行、报告生成、无外部调用
```

**Structure Decision**：沿用单仓库既有结构；策略运行代码放 `conversation` 包内，评估器放 `conversation/simulation/` 子包，CLI 放 `app/scripts/`。不新增前端页面、不改前端构建产物契约、不加数据库表、不改 `wtt_core/`。

## Foundational Contract Freeze（并行前置）

在用户故事任务开始前，必须先完成以下共享契约与配置：

1. `conversation.chat` 增加可选 `strategy_mode: str | None = None`：  
   - `None` 读取 `GUIDANCE_STRATEGY` 配置；  
   - `"baseline"` 强制旧行为；  
   - `"guided"` 使用新策略。  
   公开 router 不读取客户端 strategy 参数。
2. `GuidanceDecision`、`GuidanceAction`、`PersonaCard`、`SimulatedUserTurn`、`MetricReport`、`GateResult` 的字段与 JSON 形状冻结（见 `data-model.md` 与 `contracts/guidance-eval-contracts.md`）。
3. `GUIDANCE_STRATEGY` 默认值：`guided`；测试可显式传参覆盖。
4. 明确“baseline 模式下 `_build_reply_messages` / fallback 输出与改造前逐字节语义一致”，作为回归保护。

## Parallel Work Slices（Foundational 后可 `[P]`）

| Track | 写域 | 依赖 |
|---|---|---|
| **Runtime Guidance（M2 策略）** | `guidance.py`、`prompts.py`、`orchestrator.py`、`policies.py`、`app/core/config.py`、对应测试 | 依赖契约冻结；不碰 simulation 包 |
| **Simulation Harness（评估器）** | `conversation/simulation/*`、benchmark JSON、`app/scripts/run_guidance_eval.py`、对应测试 | 依赖契约冻结与 `conversation.chat` 可选参数；通过进程内调用被测系统 |
| **Contract/Regression 守护** | `tests/test_guidance_enforcement.py` + 既有回归确认 | 可与两条线并行，但只读其冻结契约；不写业务实现文件 |

不把 “Runtime Guidance” 与 “Simulation Harness” 合并成一个任务，因为它们文件写域互斥且可各自独立验收；也不把同一文件拆给两个人（例如 `orchestrator.py` 与 `policies.py` 都属 Runtime Guidance track）。

## Phase 0: Outline & Research

所有规格级不确定性已在 clarify 前置阶段处理；本阶段无 `NEEDS CLARIFICATION`。

1. **策略引擎不新增 LLM 调用**  
   决策由公开画像、轮数、当前用户文本意图信号与策略配置确定。
2. **策略表达分两层**  
   - prompt 注入：guided 模式向第二次回复调用加入当前策略指令；  
   - 服务端兜底：对硬策略违规（典型“只反问目的地”、忽略明确执行指令）确定性替换/修正。
3. **评估器与生产严格隔离**  
   persona ground-truth、模拟器披露事实、评估配置不进入生产会话/事件；模拟器只把用户话术传给被测系统。
4. **指标确定性优先**  
   先做规则可判指标；不引入 LLM judge；画像/约束用 deterministic checker。
5. **Record-replay 是扩展入口，不是默认开销**  
   默认脚本基准全部离线；真实模型录制必须显式批准。

详细决策与被否方案见 [research.md](./research.md)。

## Phase 1: Design & Contracts

### Data Model

核心模型与不变量见 [data-model.md](./data-model.md)。要点：

- `GuidanceDecision` 是不可变决策记录；`strategy_id` 稳定可断言。
- `PersonaCard` 必须可校验；事实披露以 `fact_id + evidence_span` 表达。
- `TruthTracker` 区分：当前 truth、历史已披露值、撤回/禁止值、被修正值。
- 指标必须输出分子/分母样本量，分母为 0 时不得静默当作通过。
- P50/P90 使用 nearest-rank，未 ready 会话按耐心/最大轮数上限计入分布，并单独报告未 ready 率。

### Contracts

内部契约见 [contracts/guidance-eval-contracts.md](./contracts/guidance-eval-contracts.md)，冻结：

- `chat(strategy_mode=...)` 语义；
- `GuidanceDecision` / `PersonaCard` / `SimulatedUserTurn` / `MetricReport` / `GateResult` JSON 形状；
- CLI 参数与默认输出；
- 隐私与测试边界。

### Quickstart

[quickstart.md](./quickstart.md) 提供零外部成本验证流程：运行策略测试、模拟基准、生成 JSON+Markdown 报告、确认 `data/wtt.db` 副作用为零。

## Complexity Tracking

> 无宪法违规，无需填写。

## Risks & Mitigations

| 风险 | 缓解 |
|---|---|
| guided 策略话术过机械 | 策略只约束硬规则和方向数量，不逐字模板化所有回复；prompt 中保留既有“像朋友聊天、简短”的风格要求 |
| 评估器与真实用户分布偏差 | 默认报告标注 `evidence_level=scripted_logic`；真实模型结论需另开预算并走 record-replay |
| 策略过强压掉用户明确指令 | `respect_explicit_command` 优先级最高；模拟器/测试显式覆盖“别问了直接排” |
| 静默改公开 API | 公开 router 不新增参数；契约测试保护 OpenAPI baseline |
| 误把 ground-truth 喂给被测系统 | 模拟器与 harness 只传用户话术；trace 记录披露事实，评估器使用 |
