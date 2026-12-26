# 任务包 POLISH — 集成回归与验收证据（T028–T031）

- **批准**：用户明确批准本修订版任务书（2026-12-24）
- **执行模式**：流水线（当前无其他并行写域）；1 名 coder 串行 T028→T031，完成后派 reviewer 只读复核
- **写域**：仅新增 `specs/004-dialogue-guidance-eval/validation-evidence.md`；其余全部只读，验证产物写系统临时目录

## 硬约束

- 不改产品代码、测试、`simulation/gate.py` 默认阈值、`simulation/metrics.py` 分母口径或离线假模型（`OfflineTargetLLM`）关键词；不 commit/push、不派生代理。
- 默认测试与 CLI 零真实 LLM、零网络、零真实 `data/wtt.db` 副作用；CLI/报告输出到真实 Windows 系统临时目录（用显式 `C:/Users/.../Temp/...` 绝对路径，避免 MSYS `/c/...` 被原生 Python 解析到当前盘 `D:\c\...`）。
- `.gitignore` 的 `build/`、`dist/`、`*.log` 为**未授权越界例外，待人工裁决**；本任务**不得回退、修改或 stage 它**，只在 T030/T031 如实登记为“未授权、待人工裁决”，不得写成“全部变更均在声明写域内”。
- 端到端门禁 `pollution.field_pollution_rate` 红灯是**已知且在冻结口径下正确**的结果（T032 已验收：baseline 1/78=0.01282、guided 1/73=0.01370；分母 78→73 来自 guided 终态非空画像字段减少，分子 1 是两策略共有的 `OfflineTargetLLM` 动机关键词优先级造成的固定假污染 `info_first_food_02`/`primary`/第 1 轮，非 guided 新增真实污染）。**不得改阈值/口径/关键词使其转绿**；只验证门禁输出与既定阈值逻辑一致，并在证据中记录该红灯及 `data-model.md` §7.3/§8.1 规格复核为待人工决策项。

## T028 — quickstart 第 2–4 节离线验收

按 `specs/004-dialogue-guidance-eval/quickstart.md` 第 2–4 节执行：

- 运行 US1 测试（`tests/test_guidance_strategy.py`、`tests/test_guidance_enforcement.py`）与全部 simulation 测试；运行默认基准 CLI 到系统临时目录。
- 确认 `report.json` 与 `report.md` 数字一致（Markdown 由同一 JSON 渲染）、24 persona / 4 风格层 / 48 场景齐全、`hard_constraint_violation_count == 0`、`failed_scenario_ids` 为空。
- 验证记录门禁对合成报告给出与阈值一致的结果；对真实默认报告，确认 `pollution.field_pollution_rate` 为唯一失败项且 `passed=false`，其余规则通过；如实记录，不刷绿。

## T029 — 全量离线回归

逐条执行并原样记录命令、退出码与通过/失败数：

- `.venv/Scripts/python.exe -m pytest tests/ products/miniapp/mvp/tests/ -o addopts="" -q`
- `node --test web/tests/walks.test.js`
- `cd web && pnpm build`
- `.venv/Scripts/python.exe -m pytest tests/test_openapi_contract.py tests/test_frontend_contract.py -o addopts="" -q`

确认 `data/wtt.db` 运行前后均不存在（或字节/哈希不变）。`pnpm build` 产生的 `dist/` 等是构建工件，不是源码改动，不得提交；若构建写入被 `.gitignore` 忽略的目录，只记录不处理。

## T030 — 写域与契约只读复核

- 对照 `specs/004-dialogue-guidance-eval/baseline-hashes.json` 复核 13 个关键文件 SHA-256 未变（T033 已全 MATCH，可复跑确认），含 `tests/baseline/openapi-baseline.json`、`app/core/db.py`、`app/routers/chat.py`、`wtt_core/profile.py`、`wtt_core/auth.py`、`web/vite.config.js` 与 `web/` 入口 HTML。
- 对照 `plan.md` 声明范围与 T033 的 85 项逐项分类（范围内 47 / 豁免 37 / 待裁决 1）核对 `git status --porcelain`、`git diff` 与 untracked 清单；确认未改 `app/services/conversation/policies.py`、`app/routers/chat.py`、`wtt_core/`、前端源码、既有测试断言。
- **必须把 `.gitignore`（新增 `build/`、`dist/`、`*.log`）单列为未授权越界例外（待人工裁决）**；37 项豁免（`.opencode/`、`.specify/`、`handovers/`、`sessions.md`、`project-plan.md`、`specs/003-external-agent-testbench/`、`docs/research/`）登记为 orchestrator/脚手架/跨特性/调研流程域，不冒充 004 产品写域。不得声称“全部 tracked/untracked 变更均在 004 声明写域内”。

## T031 — 写验收证据文档

新增 `specs/004-dialogue-guidance-eval/validation-evidence.md`，记录：

- 各项测试数量与结果（T028 各文件、T029 全量 pytest / node walks / pnpm build / 契约测试）、命令与临时日志路径。
- 默认基准关键指标（baseline→guided）、报告临时路径与 `run_fingerprint = sha256:9eb814667d77311c02432b23b069e15e6af8e0023aeae2f246f2cb1103ce6f62`、24 persona/4 层/48 场景、`hard_constraint_violation_count=0`。
- 门禁现状：`pollution.field_pollution_rate` 1/78 vs 1/73、`passed=false` 为冻结口径下正确结果；分母效应 + 共享假目标固定假污染（`info_first_food_02`）；§7.3/§8.1 分母与 0pp 容差稳健性为待人工规格决策项；未改阈值/口径/关键词。
- 13 项契约/关键文件哈希复核结果、`data/wtt.db` 前后状态。
- 默认策略开关：`GUIDANCE_STRATEGY` 默认 `guided`，`/api/chat` 不接受客户端 strategy/persona 参数，`Conversation.guidance` 不进入 `to_dict()`/公开响应。
- 写域例外：`.gitignore` 未授权修改待人工裁决；37 项流程/跨特性豁免；T033 85 项分类计数。
- 重问分支限定：现有证据仅证明当前 baseline/guided 调用序列相同（该剧本每模式 3 次）、guided 兜底不新增调用；**无 004 改造前可执行版本的运行时等价证明**，强历史等价需另批只读取 git 历史/worktree 对照。
- 已知局限：`evidence_level=scripted_logic`，离线假模型/脚本模拟器不等于真实 GLM、真实网络或真实外部工具效果；真实模型录制（`--record`/`--allow-live`）需单独审批，且 `--allow-live` 不创建真实客户端。

## 验收与回报

- 所有验证命令 exit=0（门禁对真实报告判 failed 是业务结果，不是命令失败；CLI 本身 exit 0）；证据可追溯到临时目录一手日志/报告。
- 除 `validation-evidence.md` 外不写任何仓库文件；不 commit/push。
- 完成后按“结论 → 证据路径 → 下一步建议”回报；orchestrator 派 reviewer 只读复核，通过后才勾选 `tasks.md` T028–T031。
