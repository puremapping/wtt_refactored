# 验收证据 — 004 对话引导策略库与离线模拟评估（POLISH T028–T031）

- **日期**：2026-12-24
- **执行者**：coder（POLISH-T028-T031 任务包，串行 T028→T031）
- **执行模式**：全程离线；零真实 LLM、零网络、零真实 `data/wtt.db` 副作用；未 commit/push、未派生代理。
- **本任务写域**：仅新增本文件 `specs/004-dialogue-guidance-eval/validation-evidence.md`；其余仓库文件全部只读，所有命令日志、报告、核验脚本均写入系统临时目录。
- **临时证据目录（一手日志/报告/脚本）**：
  `C:\Users\mengzhe\AppData\Local\Temp\opencode\polish-t028-t031\`
- **默认基准报告**：
  - `C:\Users\mengzhe\AppData\Local\Temp\opencode\polish-t028-t031\g1-report\report.json`
  - `C:\Users\mengzhe\AppData\Local\Temp\opencode\polish-t028-t031\g1-report\report.md`
- **运行环境**：Windows；原生解释器 `.venv/Scripts/python.exe`（MSYS bash 仅作 shell，输出目录一律用显式 `C:/Users/...` 绝对路径，未使用 `/c/...` MSYS 路径）。

> 计数口径说明：T030/T033 的 **85 项 = 范围内 47 / 豁免 37 / 待裁决 1** 是**写入本证据文件之前**的工作树基线（`git status --porcelain -uall`）。本文件是 T031 唯一新增的授权写域产物，写入后 untracked 总数由 85 变为 86（+1，即本文件，位于 `specs/004-dialogue-guidance-eval/`），不改变 47/37/1 的历史分类，也不改变 `.gitignore` 的待裁决例外状态。**本任务不宣称“全部 tracked/untracked 变更均在 004 声明写域内”**：存在 1 项未授权 `.gitignore` 修改（待人工裁决）与 37 项流程/跨特性/调研豁免。

---

## 1. T028 — quickstart 第 2–4 节离线验收

### 1.1 命令、退出码与结果

| 步骤 | 命令（仓库根目录执行） | exit | 结果 | 日志（临时目录） |
|---|---|---|---|---|
| §2 US1 策略/强制 | `.venv/Scripts/python.exe -m pytest tests/test_guidance_strategy.py tests/test_guidance_enforcement.py -o addopts="" -q` | 0 | **49 passed** in 7.55s | `t028-us1.log` |
| §3 simulation 四件套 | `.venv/Scripts/python.exe -m pytest tests/test_simulation_personas.py tests/test_simulation_metrics.py tests/test_simulation_gate.py tests/test_simulation_replay.py -o addopts="" -q` | 0 | **166 passed** in 0.72s | `t028-sim-4.log` |
| §3 补：harness + 评估 CLI | `.venv/Scripts/python.exe -m pytest tests/test_simulation_harness.py tests/test_guidance_eval_cli.py -o addopts="" -q` | 0 | **57 passed** in 58.45s | `t028-sim-extra.log` |
| §4 默认 G1 基准 CLI | `.venv/Scripts/python.exe -m app.scripts.run_guidance_eval --benchmark g1-personas --strategies baseline,guided --output-dir C:/Users/mengzhe/AppData/Local/Temp/opencode/polish-t028-t031/g1-report` | 0 | personas=24 / scenarios=48；生成 report.json + report.md | `t028-cli.log` |
| 报告/门禁独立核验 | `.venv/Scripts/python.exe C:/Users/mengzhe/AppData/Local/Temp/opencode/polish-t028-t031/verify_gate_and_report.py` | 0 | **31/31 断言通过**（`ALL_VERIFY_OK`） | `t028-gate-verify.log`；脚本 `verify_gate_and_report.py` |

说明：quickstart §3 文档列名的是四件套（166）；“全部 simulation 测试”另含 `test_simulation_harness.py` 与评估 CLI `test_guidance_eval_cli.py`（57），均已补跑通过。

### 1.2 报告结构与一致性（report.json ↔ report.md）

独立核验脚本对 JSON 与 Markdown 做了逐项断言，全部通过：

- `report_version=guidance-eval.v1`、`benchmark_id=g1-personas`、`evidence_level=scripted_logic`。
- `run_fingerprint = sha256:9eb814667d77311c02432b23b069e15e6af8e0023aeae2f246f2cb1103ce6f62`，与 T032/T033 记录值一致；该指纹同时出现在 report.json 与 report.md。
- `strategies=["baseline","guided"]`；`personas.total=24`，4 个风格层 `info_first / drip_feed / destination_open / change_or_adversarial` 各 6（每层样本量 ≥4）。
- 配对运行：每策略 24 个 scenario（`scenario_count: 24`），双策略合计 **48 场景**；`failed_scenario_ids=[]`（无失败/异常 persona）。
- 全部策略 × 全部风格层 `hard_constraint_violation_count == 0`。
- Markdown 由同一 JSON 渲染：逐层 `field_pollution_rate`（含分子/分母）、`hard_constraint_violation_count`、`persona_count` 等数字均能在 report.md 对应行找到，无手工覆盖；`## Warnings` 仅含离线假目标固定提示。

### 1.3 默认基准关键指标（baseline → guided，overall 层，取自 report.md/json）

| 指标 | baseline | guided |
|---|---|---|
| `field_pollution_rate` | 0.0128（**1/78**） | 0.0137（**1/73**） |
| `invalid_question_rate`（overall） | 0.7708（37/48） | 0.2162（8/37） |
| `hard_constraint_violation_count` | 0 | 0 |
| `ready_turns_p50` | 5 | 5 |
| `never_ready_rate` | 0.5417（13/24） | 0.5417（13/24） |
| `patience_abandon_rate` | 0.4583（11/24） | 0.2500（6/24） |
| `field_capture_rate` | 0.8105（77/95） | 0.8571（72/84） |
| `new_facts_per_turn` | 1.5400（77/50） | 1.8000（72/40） |

关键分层：

- **destination_open**：无效提问率 `1.0000（15/15）→ 0.0000（0/10）`，即降到 0，满足 §8.1 “相对 baseline 下降 ≥80% 或归零”；该层污染 `0/15 → 0/15`、硬违规 0、ready P50 `2 → 2`。
- **info_first**：污染 `0.0435（1/23）→ 0.0435（1/23）`，两策略分子均为 `primary` 字段的同一个 1（与 T032 定位的共享假目标固定假污染一致，见 §2）。
- 其余层（drip_feed、change_or_adversarial）污染均为 0，硬违规均为 0。

---

## 2. 门禁现状：`pollution.field_pollution_rate` 红灯（冻结口径下正确，不刷绿）

对真实默认报告调用 `app.services.conversation.simulation.gate.evaluate_gate`（只读 import，未改 `gate.py`）：

- **`passed = false`**。
- `failures` **恰好 1 条**：
  - `rule = "pollution.field_pollution_rate"`
  - `expected = "<=baseline(+0pp)"`
  - `actual = "candidate=0.0137, baseline=0.0128"`
- 其余 §8.1 规则经核验**全部通过**，无对应失败项：
  - 总样本量 24 ≥ 20；4 风格层均存在且每层 6 ≥ 4；
  - candidate `hard_constraint_violation_count == 0`（总体 + 逐层）；
  - destination_open 无效提问归零（15/15→0/10）；
  - drip_feed / destination_open 的 ready P50 不高于 baseline（均持平 2）；
  - 无 `manual_review_persona_ids`（`evidence.manual_review` 通过；报告 `warnings` 是离线假模型提示，不是未复核样本）；baseline 指标存在；无非法阈值覆盖。

### 2.1 为什么 1/78 vs 1/73 是冻结口径下的正确红灯

- 门禁比较为 `cand_v > base_v + pollution_tolerance(0.0) + 浮点 eps`（`gate.py` 污染规则）。guided overall `1/73 = 0.01370` 高于 baseline `1/78 = 0.01282`，在 **0 个绝对百分点容差**下必然判失败；这是阈值逻辑的一致结果，不是门禁误报。
- **分母效应（78→73）**：overall 非空可比画像字段分母，baseline = companions 17 + destination 17 + hours 20 + primary 24 = **78**；guided = companions 16 + destination 14 + hours 19 + primary 24 = **73**（guided 终态非空画像字段减少：companions −1、destination −3、hours −1）。
- **分子 1 是两策略共有的固定假污染**：`primary` 字段 numerator=1 在 baseline 与 guided 完全相同；按 T032 已验收的根因定位，它来自共享 `OfflineTargetLLM` 的动机关键词优先级造成的固定假阳性（persona `info_first_food_02` / 字段 `primary` / 第 1 轮），**并非 guided 新增的真实污染**。guided 分母变小使同一固定分子的比率从 0.01282 升到 0.01370，从而越过 0pp 容差。
- **未改任何阈值/口径/关键词**：`simulation/gate.py` 默认阈值（20 / 4 / 0.8 / 0.0）、`simulation/metrics.py` 分母口径、`OfflineTargetLLM` 关键词均保持不变。合成核验脚本额外断言 `DEFAULT_CONFIG == {min_total_samples:20, min_style_samples:4, invalid_question_reduction:0.8, pollution_tolerance:0.0}` 未被修改；任何试图把样本门槛改 0、未知配置键、负容差等非法覆盖都会产生 `config.illegal_override` 且门禁仍不通过（回退默认值，空样本/分层检查不可跳过）。

### 2.2 待人工规格决策项（只记录，不自行改规格）

- `data-model.md` **§7.3** `field_pollution_rate` 的分母定义（“系统非空可比画像字段”，随终态非空字段数变化）与 **§8.1** 污染规则“允许误差 0 个绝对百分点”的容差稳健性：在小分母、分母随策略变化时，同一固定分子可产生 +约 0.088pp 的比率抬升并触发红灯。是否引入分母/样本量稳健性处理、容差或分层口径调整，属于**人工规格决策**；本任务仅如实记录该红灯与 §7.3/§8.1 的复核结论，不调阈值、不改口径、不改关键词使其转绿。

### 2.3 合成报告阈值一致性（31/31 断言的一部分）

- 全绿合成报告（污染持平、destination_open 归零、样本足、无违规）→ `passed=true`、`failures=[]`。
- 仅 overall 污染回退（candidate 高于 baseline +0pp）→ `passed=false` 且唯一失败为 `pollution.field_pollution_rate`（镜像真实报告）。
- 单层污染回退 → 触发带层后缀的 `pollution.field_pollution_rate.info_first`。
- 空样本/缺风格层 → `passed=false`，触发 `sample_size.total`、`style_layer.missing.<style>`、`sample_size.style.<style>`；空样本/分母为 0 不被当作通过。
- 非法阈值覆盖（`min_total_samples=0`、未知键、`pollution_tolerance=-0.5`）→ 均 `config.illegal_override` 且 `passed=false`，默认阈值不变。

---

## 3. T029 — 全量离线回归

| # | 命令 | exit | 通过/结果 | 日志（临时目录） |
|---|---|---|---|---|
| 1 | `.venv/Scripts/python.exe -m pytest tests/ products/miniapp/mvp/tests/ -o addopts="" -q` | 0 | **855 passed** in 142.00s（无 F/E） | `t029-pytest-full.log` |
| 2 | `node --test web/tests/walks.test.js` | 0 | tests **4** / pass **4** / fail **0**（node v24.19.0） | `t029-node-walks.log` |
| 3 | `cd web && pnpm build`（pnpm 11.21.0） | 0 | `✓ built`（约 194ms），产物写入 `web/dist/` | `t029-pnpm-build.log` |
| 4 | `.venv/Scripts/python.exe -m pytest tests/test_openapi_contract.py tests/test_frontend_contract.py -o addopts="" -q` | 0 | **8 passed** in 0.64s | `t029-contract.log` |

- **`data/wtt.db`**：T028 运行前、默认 CLI 后、T029 全量 pytest 后、契约测试后及最终复核，均为**不存在**（`stat data/wtt.db` → NOT EXISTS）；无业务库创建或改动。
- **构建工件**：`pnpm build` 刷新 `web/dist/`（HTML/assets 等），属构建产物而非源码改动；`web/dist` 未出现在 `git status`（工作树 `.gitignore` 的 `dist/` 规则使其被忽略）。本任务未提交、未 stage、未处理这些工件，也未修改 `.gitignore`（见 §5）。
- 全量 855 项已包含本 feature 新增的 guidance/simulation/CLI/契约等测试；T001 基线为 573 passed，当前工作树全量为 855 passed，全部通过。

---

## 4. T030 — 写域与契约只读复核

### 4.1 13 项关键/契约文件 SHA-256（对照 `baseline-hashes.json`）

复算脚本逐项比对，结果 **13/13 MATCH，exit=0**（完整哈希见 `t030-hashes.log`）：

- `tests/baseline/openapi-baseline.json`
- `app/core/db.py`
- `app/routers/chat.py`
- `wtt_core/profile.py`
- `wtt_core/auth.py`
- `web/vite.config.js`
- `web/index.html`、`web/chat.html`、`web/me.html`、`web/login.html`、`web/console.html`、`web/console-denied.html`、`web/admin.html`（7 个入口 HTML）

### 4.2 禁改路径与 staged 状态

- `git diff --name-only` 的 tracked 修改仅 5 个：`.gitignore`、`app/core/config.py`、`app/services/conversation/models.py`、`app/services/conversation/orchestrator.py`、`app/services/conversation/prompts.py`。
- 以下禁改路径**均不在** tracked diff（逐项 clean）：`app/services/conversation/policies.py`、`app/routers/chat.py`、`wtt_core/profile.py`、`wtt_core/auth.py`、`app/core/db.py`、`web/vite.config.js`、`web/index.html`、`web/chat.html` 等；`wtt_core/`、`web/`（源码）、`tests/`（既有测试断言）**无 tracked 修改**——新增测试均为 untracked 新文件（`??`），未改动既有测试断言。
- `git diff --cached --name-only` 为空：**staged 文件数 0**（无任何 stage）。

### 4.3 85 项逐项分类（`git status --porcelain -uall`，写入本证据前）

分类脚本与清单：`classify_changes.py`、`t030-classification.log`、`t030-classify-run.log`、`t030-git-status.txt`。计数 **85 = 范围内 47 + 豁免 37 + 待裁决 1**，与 T033 口径一致，脚本 exit=0。

- **待裁决 1（未授权越界例外）**：` M .gitignore`。
- **豁免 37（orchestrator/脚手架/跨特性/调研/流程域，不冒充 004 产品写域）**：
  - `.opencode/commands/speckit.*.md` × 9；
  - `.specify/` × 21（scripts/templates/workflows/integrations/memory 等脚手架）；
  - `docs/research/` × 2（调研）；
  - `handovers/wtt_refactored_devprojectsystem-orchestrator-s1.md` × 1；
  - `project-plan.md` × 1、`sessions.md` × 1（orchestrator 台账）；
  - `specs/003-external-agent-testbench/` × 2（跨特性：`spec.md`、`checklists/requirements.md`）。
- **004 声明范围内 47（T001–T027/T032/T033 等既有特性产物，非本 POLISH 任务新写）**：
  - tracked 修改 4：`app/core/config.py`、`app/services/conversation/models.py`、`orchestrator.py`、`prompts.py`；
  - 新增 app 文件 10：`app/scripts/run_guidance_eval.py`、`app/services/conversation/guidance.py`、`app/services/conversation/simulation/`（`__init__.py`、`gate.py`、`harness.py`、`metrics.py`、`personas.py`、`replay.py`、`simulators.py`、`benchmarks/g1_personas.json`）；
  - `specs/004-dialogue-guidance-eval/` 文档 24（spec/plan/tasks/quickstart/data-model/research/contracts/checklists/dispatches/基线与证据等）；
  - 新增测试 9：`tests/test_guidance_strategy.py`、`test_guidance_enforcement.py`、`test_guidance_mode_config.py`、`test_guidance_eval_cli.py`、`test_simulation_personas.py`、`test_simulation_metrics.py`、`test_simulation_gate.py`、`test_simulation_harness.py`、`test_simulation_replay.py`。

> 本 POLISH（T028–T031）任务自身的写域只有本证据文件；上述 47 项是工作树中既有的 004 特性变更，并非本任务逐条写入。

---

## 5. 写域例外：`.gitignore` 未授权修改（待人工裁决，不回退/不修改/不 stage）

`git diff -- .gitignore`（日志 `t030-gitignore-diff.log`）显示在 `.pytest_cache/` 后新增三行：

```diff
+build/
+dist/
+*.log
```

- 该修改**不在** 004 声明写域内，登记为“**未授权越界例外，待人工裁决**”。
- 本任务**未回退、未修改、未 stage** `.gitignore`；它保持为 unstaged 工作树修改（` M .gitignore`）。
- 因该项与 37 项流程/跨特性豁免的存在，本证据**不声称“全部 tracked/untracked 变更均在 004 授权写域内”**。`build/`、`dist/`、`*.log` 与 `pnpm build` 产物的最终处置（保留/回退/另行授权）由人工裁决。

---

## 6. 默认策略开关与契约/隐私边界（只读代码证据）

- **默认 guided**：`app/core/config.py:30`
  `GUIDANCE_STRATEGY = os.environ.get("GUIDANCE_STRATEGY", "guided").strip().lower()`
  —— 环境变量可覆盖，但缺省值为 `guided`。
- **公开 `/api/chat` 不接受 strategy/persona 入参**：`app/routers/chat.py` 全文检索 `strategy|persona|guidance` **无匹配**；路由未新增客户端可传的策略/画像参数。OpenAPI 基线 `tests/baseline/openapi-baseline.json` 哈希 MATCH（§4.1）且 `test_openapi_contract.py` 通过（含于 T029 契约 8 passed），公开 schema/参数与锁定基线一致。
- **策略内部状态不外泄**：`app/services/conversation/models.py:20` `Conversation.guidance: dict | None = None`，紧邻注释明确“**绝不进 `to_dict()` —— 公开 API 不外泄策略内部状态**”；`to_dict()`（同文件 22–30 行）仅返回 `session_id / messages / profile / turn / ready / created_at` 六个公开字段，不含 `guidance`（亦不含 `tool_calls`、`itinerary`）。

---

## 7. 重问分支与历史等价的证据限定（不夸大）

- **现有证据能证明的范围**：当前版本下，baseline 与 guided 在既有脚本剧本中的模型调用序列相同（该剧本每模式 3 次调用），guided 服务端兜底替换/重问处理**不新增模型调用**；“硬违规时兜底替换且模型调用次数不增加”由 `tests/test_guidance_enforcement.py` 等当前测试断言覆盖（T028 §2：strategy+enforcement 49 passed），并与 T033 runtime 证据一致。
- **不能证明的部分**：**没有针对 004 改造前可执行版本的运行时等价证明**。当前工作树的 baseline 模式语义保持，是由现有测试、未改动的锁定文件/哈希（chat.py、policies.py、wtt_core、openapi baseline 等）与代码审查共同支撑；但“与改造前逐次调用/回复完全等价”的**强历史等价**，需要另批只读取 git 历史 / worktree，对父提交可执行版本做对照运行。该对照**不在 T028–T031 写域内，本任务未执行**，不得据现有材料推断为已证明。

---

## 8. 已知局限：`scripted_logic` ≠ 真实模型

- 报告 `evidence_level=scripted_logic`。`OfflineTargetLLM`、脚本 persona 与模拟器均为确定性离线假模型/假用户，其指标、门禁与调用序列结论**不等于**真实 GLM 表现、真实网络行为或真实外部工具效果；本任务全程未使用 `GLM_API_KEY`、未访问网络或真实业务库。
- 真实模型录制（`--record` / `--allow-live`）需**单独审批**；即便获批，`--allow-live` 也**不会创建真实外部客户端**（按任务书与 CLI 约束）。本次默认基准未使用 `--record` 或任何 live/真实模型选项。

---

## 9. 复现命令与证据索引

临时根目录：`C:\Users\mengzhe\AppData\Local\Temp\opencode\polish-t028-t031\`

- T028：`t028-us1.log`、`t028-sim-4.log`、`t028-sim-extra.log`、`t028-cli.log`、`t028-gate-verify.log`、`verify_gate_and_report.py`；报告 `g1-report\report.json`、`g1-report\report.md`。
- T029：`t029-pytest-full.log`、`t029-node-walks.log`、`t029-pnpm-build.log`、`t029-contract.log`。
- T030：`t030-hashes.log`、`t030-classification.log`、`t030-classify-run.log`、`t030-git-status.txt`、`t030-gitignore-diff.log`、`t030-tracked-modified.log`、`t030-staged.log`（空，0 字节）、`classify_changes.py`。

所有验证命令 exit=0；唯一的业务级“失败”是门禁对真实默认报告判 `passed=false`（`pollution.field_pollution_rate` 红灯），这是冻结口径下的正确结果而非命令失败，已在 §2 如实记录并列为待人工规格决策项，未做任何刷绿修改。
