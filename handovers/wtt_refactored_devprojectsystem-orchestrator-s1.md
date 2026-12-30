# wtt_refactored_devprojectsystem — orchestrator 交接 s1

- **日期**：2026-12-24
- **项目**：wtt_refactored_devprojectsystem
- **agent**：orchestrator（⚠️ 实际执行会话的 agent 字段为 `build`，见下方「会话事实」）
- **会话序号**：s1
- **交接类型**：session 级
- **事实源指针**：权威进度在 `specs/004-dialogue-guidance-eval/tasks.md`（27/31）与 `sessions.md`；本文件只装「下一个会话不看就会踩的坑」，不复制 tasks/spec 全文。

> **会话事实（API 记录，非推断）**：本交接由标题为 `wtt_refactored_devprojectsystem-orchestrator` 的会话写出，但该会话全部 138 条消息的 agent 字段均为 `build`（first=build，last=build）。因此 orchestrator 的系统提示词、edit/shell 白名单、handovers 命名规则在该会话**从未加载**——这是它写出大写 `HANDOVER.md` 而非 `handovers/...` 的原因，不是违规。新会话必须确认实际选中的 agent 是 orchestrator。

---

## ① 一句话现状

004 的代码（FND + US1 + US2-A/B/C/D/E + US3）已全部落盘，并经 orchestrator 离线复跑：**全量 855 passed**；`tasks.md` 勾 **27/31**，剩 **T028–T031（Polish 收口）** 与**合并 reviewer 复核**。

进 Polish 前必须先处理一个收口发现：用 US3 门禁评估默认基准报告时，唯一失败项是 `pollution.field_pollution_rate`（guided 0.0137 > baseline 0.0128），其余门禁规则全部通过。

---

## ② 已验证事实（orchestrator 亲自复跑）

| 验证项 | 命令 | 结果 | 日志/证据 |
|---|---|---|---|
| 全量离线回归（含 miniapp 测试） | `.venv/Scripts/python.exe -m pytest tests/ products/miniapp/mvp/tests/ -o addopts="" -q` | **855 passed in 134.26s**，exit 0 | `C:\Users\mengzhe\AppData\Local\Temp\opencode\004-full.log` |
| US1 策略+兜底 | `pytest tests/test_guidance_strategy.py tests/test_guidance_enforcement.py -o addopts="" -q` | **49 passed** | — |
| US1 含回归验收 | 上述 + `test_guidance_mode_config / test_orchestrator / test_policies / test_profile / test_openapi_contract` | **102 passed** | — |
| US2-A Persona | `pytest tests/test_simulation_personas.py` | **93 passed** | — |
| US2-B 指标 | `pytest tests/test_simulation_metrics.py` | **21 passed** | — |
| US2-C 回放 | `pytest tests/test_simulation_replay.py` | **33 passed** | — |
| US2-D Harness+模拟器 | `pytest tests/test_simulation_harness.py tests/test_simulation_personas.py` | **136 passed in 20.25s** | — |
| US3 门禁 | `pytest tests/test_simulation_gate.py` | **19 passed** | — |
| US2 合并回归 | harness + personas + metrics + replay + gate | **209 passed in 18.01s** | — |
| US2-E CLI | `pytest tests/test_guidance_eval_cli.py` | **14 passed in 40.43s** | `004-cli-verify.log` |
| CLI 实跑（默认基准） | `python -m app.scripts.run_guidance_eval --benchmark g1-personas --strategies baseline,guided --output-dir <tmp>` | exit 0；24 persona / 4 风格×6 / 48 场景；11.3s；`failed=[]` | `...\004-cli-report\{report.json,report.md}`；证据目录 `004-cli-evidence\` |

- **CLI 报告指纹**：`run_fingerprint = sha256:9eb814667d77311c02432b23b069e15e6af8e0023aeae2f246f2cb1103ce6f62`
- **报告一致性**：`render_markdown(json) == report.md` 为 True（数字全部由同一份 JSON 渲染）。
- **`data/wtt.db`**：全程不存在（运行前后均 `ABSENT`），测试/CLI 都走临时库隔离。
- **离线**：默认测试与 CLI 零真实 LLM / 网络 / 业务库副作用（假模型 + 脚本模拟器）。
- **T029 仍需单独复跑**：`node --test web/tests/walks.test.js`、`cd web && pnpm build`、`pytest tests/test_openapi_contract.py tests/test_frontend_contract.py`（后两者已含在 855 passed 中，但 T029 要求单独跑）、T030 的 13 文件 SHA-256 复核。

### 默认基准关键指标（baseline → guided）

| 指标（overall） | baseline | guided |
|---|---|---|
| `invalid_question_rate` | 37/48 = 0.7708 | 8/37 = 0.2162 |
| `destination_open` 无效提问率 | 1.0000 | 0.0000 |
| `field_capture_rate` | 0.8105 | 0.8571 |
| `field_pollution_rate` | 1/78 = 0.01282 | 1/73 = 0.01370 ⚠️ |
| `patience_abandon_rate` | 0.4583 | 0.2500 |
| `hard_constraint_violation_count` | 0 | 0 |
| `ready_turns_p50` / `p90` | 5 / 7 | 5 / 7 |
| `never_ready_rate` | 0.5417 | 0.5417 |

### 本轮调研产出（报告已落盘）

| 报告 | 结论（摘要） | 后续建议 |
|---|---|---|
| `docs/research/agent-orchestration-open-source-research-2026-12-24.md`（约 36KB） | 现有 Python 编排能支撑，**现阶段不建议整体替换**；机构运行时继续 `RegionAgent` 隔离、不打包第三方运行时；明确不采用自主循环、自动工具执行、模型 handoff 直接接管。 | 优先补强阶段顺序回归、默认禁外呼；需要长任务恢复或人工暂停时再评估 LangGraph PoC。 |
| `docs/research/cultural-tourism-gov-agent-deployment-protocol-research-2026-12-24.md`（约 33KB） | 部署以省市统一底座复用 / 云端采购 / 受控私有化 / 分级混合并存；未找到足够一手证据证明「云模型+内网知识库」普遍采用，且**知识库本地存储 ≠ 检索内容不出域**。协议优先级：修正现有契约 → OpenAI 兼容 → SSE 流式+安全鉴权 → 机构定制网关 → MCP/语音按需。静态核查发现 Coze 非流式缺任务查询与消息获取流程、Dify 固定用户标识且仅支持 blocking（均未联调验证）。 | 纳入后续 G2/G3 机构接入任务的协议差距清单；向目标机构索取网络边界、接口文档、脱敏样例、鉴权与备案信息后再做沙箱联调。 |

---

## ③ 未完成与阻塞

**唯一未决阻塞：门禁污染率单条失败（进 Polish/T028 前先处理）。**

用 `simulation.gate.evaluate_gate(report)` 评估上面的真实基准报告（三种输入形状都试过，结果一致）：

- **唯一失败项**：`pollution.field_pollution_rate`，`expected: <=baseline(+0pp)`，`actual: candidate=0.0137, baseline=0.0128`。
- 其余规则全部通过：硬约束违规=0、`destination_open` 无效提问率降幅 100% 且归零、容器/分层样本齐全、P50 未变差、无 manual-review 失败。
- **可能原因（未定位）**：guided 轮数更少导致污染率分母变化（1/73 vs 1/78），分子其实都是 1；也可能是真实新增污染。**尚未定位是哪一个字段 / 哪一个 persona 的哪一轮**。
- 另：review 时关注 `info_first` 层污染率两策略相同（0.0435），overall 差异是否纯属分母伪影。

**Polish T028–T031 未做**（任务书 `specs/004-dialogue-guidance-eval/dispatches/POLISH-T028-T031.md`，写域只新增 `validation-evidence.md`）：

- T028 按 `quickstart.md` 第 2–4 节：US1 测试、simulation 测试、CLI 到系统临时目录；确认报告一致、24 persona/4 层齐全、SC-002 可达、门禁与阈值一致。
- T029 全量离线回归：pytest 855、`node --test web/tests/walks.test.js`、`cd web && pnpm build`、契约测试；确认 `data/wtt.db` 不存在。
- T030 对照 `baseline-hashes.json` 复核 13 个关键文件 SHA-256；对照 `plan.md` 写域复核 `git diff --name-only` + untracked。
- T031 写 `specs/004-dialogue-guidance-eval/validation-evidence.md`（测试数、基准指标、报告临时路径、哈希结果、默认开关、`scripted_logic`≠真实 GLM 效果、真实模型录制需单独审批）。

**合并 reviewer 复核尚未派**：Runtime reviewer 审 US1 + FND；Simulation reviewer 审 US2 全部 + `run_guidance_eval.py` + `gate.py` 与对应测试。reviewer 只读，给通过/打回，结论写回 `sessions.md`。

---

## ④ 已定决策与约束

### 运行时与文件（供 reviewer 复核）

- **US1**：`app/services/conversation/guidance.py`（新增，不可变 `GuidanceDecision` C2 全 13 字段、确定性 `build_guidance_decision`、`build_guidance_instructions`、`enforce_guidance`）；`prompts.py`（改，仅 guided 追加策略 system 段）；`orchestrator.py`（改，`chat(..., strategy_mode=None)`，画像合并+ready 后建决策写入内部 `conv.guidance`，末段仅对未被接管/未被数据边界拦截/无 tool_calls 的本地回复兜底）。未改 `policies.py`、`routers/chat.py`、`wtt_core/`、既有测试断言。
  - US1 偏离：①匿名会话内存同引用（`store._ANON_SESSIONS` 第二轮原地改写第一轮 `Conversation`），未改 `store.py`（超写域），改为测试每轮立即快照；②兜底收紧为状态级硬规则：目的地开放即禁纯反问，`respect_explicit_command` 除外；③多缺口识别按「命中 ≥2 个不同缺口关键词」，不按问号数；④两处测试断言按现有 ready 判据校正，未改 ready 判据。
- **FND（已 review 通过）**：`app/core/config.py` 加 `GUIDANCE_STRATEGY` 环境变量（默认 `guided`）；`models.py` 加 `Conversation.guidance`（`to_dict()` 排除）；`tests/test_guidance_mode_config.py` 10 项。FND reviewer 非阻塞建议：补 `pytest.raises(ValueError, match="未知策略模式")`、部分 chat 测试绑定 config fixture。
- **US2 模拟评估**：`simulation/personas.py`（Pydantic v2 `extra="forbid"`，`ScriptTurn` 加 `corrections`/`retractions`，`acceptance_rules` 白名单 3 个）；`benchmarks/g1_personas.json` 24 persona；`metrics.py` 纯函数不 import harness/personas/simulators/replay/gate（偏离：`needs_manual_review` 计入 `failed_scenario_ids`、不支持城市经 `supported_cities` 注入、`new_facts_per_turn` 用新增捕获字段数近似）；`replay.py`（passthrough/record/replay、原子写、无密钥）；`simulators.py`（脚本模拟器 + `LLMPersonaSimulator`，evidence_span 必须为话术子串）；`harness.py`（`TruthTracker`、临时 SQLite fixture、六种 `terminal_reason`、完整 `SimulationTrace`）；`app/scripts/run_guidance_eval.py`（C8 参数、`main(argv)`、不 import gate.py、写 report.json/report.md；偏离：`--record`/`--allow-live` 必须成对、`CheckedReplayLLM` 防 replay 缺缓存被吞异常、离线假模型统一 `sort_keys` 保证指纹稳定、`--allow-live` 不创建真实客户端且 `evidence_level` 恒为 `scripted_logic`）。
- **US3 门禁**：`simulation/gate.py` 纯函数 `evaluate_gate`，输出 `gate_version="guidance-gate.v1"`/`passed`/`failures`/`details`/`affected_persona_ids`；空样本/缺层/manual review 未清不通过；非法阈值覆盖写 `config.illegal_override` 并回退默认。`tests/test_simulation_gate.py` 19 项。

### 流程与环境约束

- **离线验证**：默认测试与 CLI 不得触真实 LLM/网络/真实 `data/wtt.db`；`data/wtt.db` 现在不存在，若出现 0 字节文件先确认来源，只清理确认后的空文件。
- **运行测试必须加 `-o addopts=""`**（项目有既有 pytest addopts），例：`.venv/Scripts/python.exe -m pytest tests/xxx.py -o addopts="" -q`。
- **写域**：不改 `policies.py`、`routers/chat.py`、`wtt_core/`、前端源码、既有测试断言；`simulation/__init__.py` 只由 T017 管理；`gate.py` 归 US3。
- **公开契约**：`/api/chat` 契约与 `tests/baseline/openapi-baseline.json` 必须字节不变（T030 复核）。
- **Spec Kit 流程**：任务书在 `specs/004-dialogue-guidance-eval/dispatches/`；子代理不得 commit/push、不得派生代理、不得越写域。
- **未提交**：当前分支 `parent/dialogue-guidance-eval`，全部改动为工作区未提交状态（`M`：`.gitignore`、`app/core/config.py`、`models.py`、`orchestrator.py`、`prompts.py`；其余 `??`：`guidance.py`、`simulation/`、`run_guidance_eval.py`、6 个新测试、`specs/004-dialogue-guidance-eval/`、`specs/003-...`（已停靠，非主线）、`docs/research/` 两份新报告、`project-plan.md`、`sessions.md`、`.opencode/`、`.specify/`）。**不要自行 commit/push，等用户明确确认。**
- **工具故障记录**：本会话出现过工具间歇性 `not available in given tool list`（Code Mode 机制，见 opencode issue #50312；服务端拒绝不写日志）。状态全部已落盘；新会话直接读 `tasks.md` + `sessions.md` 可接手。orchestrator/reviewer/researcher 已加 `execute: deny` 关闭 Code Mode（2026-12-24，Hermes 侧操作）。

---

## ⑤ 已排除的路（每条附出处，防重走）

1. **不整体替换现有 Python 编排为 LangGraph**。出处：本轮开源调研结论——「能支撑，但现阶段不建议整体替换」；现有编排已有「工具被拦后重问 / JSON 回退 / 机构委派例外」，不能把「两次调用」误设为严格两次网络请求。仅在需要长任务恢复或人工暂停时再评估 PoC。
2. **不采用自主循环、自动工具执行、模型 handoff 直接接管**。出处：同一份调研明确排除项。
3. **不私改 `gate.py` 阈值或 `metrics.py` 口径来「凑通过」**。出处：原 §3 处置要求。污染率失败必须先定位根因；真实策略污染回 US1 轨道修，评估口径/合成轨迹问题按 Spec Kit 记录偏离并复核 `data-model.md` §8.1。
4. **不自行 commit/push**。出处：原 §5 第 4 步、§7「未提交」——等用户明确要求。
5. **不越写域、不派生、不提交**：子代理不得改 `policies.py`/`routers/chat.py`/`wtt_core/`/前端/既有断言，不得派生代理，不得 commit/push。出处：原 §7 写域与流程。

---

## ⑥ 下一步（按执行顺序）

1. **先定位污染率失败**（见 ③）：查清该 1 个污染是哪个 persona/字段/轮次，判定真实污染还是分母口径伪影；按 ⑤.3 的流程处置，不私改阈值。
2. **派两个只读 reviewer**（orchestrator 有 subagent allow）：Runtime reviewer 审 US1 + FND；Simulation reviewer 审 US2 + `run_guidance_eval.py` + `gate.py` 与测试。通过后才继续 T028–T031；结论写回 `sessions.md`。
3. **Polish T028–T031**：按 ③ 所列四项执行，写 `validation-evidence.md`，勾完 `tasks.md` 至 31/31。
4. Polish 全过并写证据后，向用户汇报；**不自行 commit/push**。
5. **把两条调研结论登记进 `project-plan.md`** 的「调研结论 → 主线落点」表（目前只加了「待派调研备忘」）。

---

## ⑦ 待接任方决策

1. **污染率失败的最终修法**：根因定位后，若为真实策略污染 → 回 US1 轨道派 coder 修策略（会动已通过的 US1 代码与测试）；若为评估口径/合成轨迹分母伪影 → 按 Spec Kit 记偏离并复核 `data-model.md` §8.1，不改产品代码。原文给了处置流程与倾向，但**未评估两条路各自的代价/工期**，需接任 orchestrator 或人补判断。
2. **是否 commit/push 004 成果**：当前全部在 `parent/dialogue-guidance-eval` 工作区未提交；原会话被明确要求等用户确认。是否提交、是否开 PR，由人决定。
3. **两条调研结论的主线落点**：报告已落盘，登记进 `project-plan.md` 的动作未做；是否纳入 G2/G3 机构接入任务与后续协议差距清单，由人/orchestrator 定优先级。

---

## 附录 A：索引

- 权威任务清单（27/31）：`specs/004-dialogue-guidance-eval/tasks.md`
- 会话语账（12+ 条 coder/researcher 记录）：`sessions.md`
- 规格/计划/数据模型/契约/快速开始：`specs/004-dialogue-guidance-eval/{spec,plan,research,data-model,quickstart}.md`、`contracts/guidance-eval-contracts.md`
- 基线证据：`specs/004-dialogue-guidance-eval/baseline-evidence.md`、`baseline-hashes.json`
- 任务包：`specs/004-dialogue-guidance-eval/dispatches/`
- 全局路线图 + 调研备忘：`project-plan.md`
- 临时证据：`C:\Users\mengzhe\AppData\Local\Temp\opencode\004-full.log`、`...\004-cli-report\`、`...\004-cli-evidence\`、`...\004-setup-baseline.log`

## 附录 B：新会话开工提示（可直接复制）

```text
继续 004。先读 specs/004-dialogue-guidance-eval/tasks.md、sessions.md、handovers/wtt_refactored_devprojectsystem-orchestrator-s1.md。
当前 27/31，剩 T028–T031（Polish）+ 合并 reviewer；全量 pytest 855 passed，data/wtt.db 不存在。
注意：上一个写 HANDOVER.md 的会话实际 agent 是 build；本会话先确认我是 orchestrator。
1) 先定位 US3 门禁唯一失败项 pollution.field_pollution_rate（guided 0.0137 > baseline 0.0128），查清是真实污染还是分母口径伪影，按流程处置，不要私改 gate/metrics 阈值；
2) 派只读 reviewer 审 US1（Runtime）与 US2/US3（Simulation+CLI）；
3) 通过后做 T028–T031（quickstart、node --test web/tests/walks.test.js、pnpm build、契约测试、13 文件哈希、写 validation-evidence.md），勾完 31 项；
4) 把 handover 附录调研结论登记进 project-plan.md 的「调研结论 → 主线落点」表。
不要 commit/push，除非用户明确要求。
```
