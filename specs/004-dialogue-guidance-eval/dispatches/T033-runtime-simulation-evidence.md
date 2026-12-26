# T033：补齐 Runtime / Simulation 验收证据

- **批准**：用户明确批准本版任务书
- **模式**：流水线；本任务是证据补齐，完成后交 reviewer 复核
- **审阅**：需要 reviewer
- **体量**：中，预计一轮

## 目标

为 004 合并审查补齐可复核的一手验证证据与变更清单；澄清 US1 工具被拦后重问路径在 baseline/guided 下的模型调用序列和次数。此任务只验证与记录，不修代码、不调整测试断言、不改变契约/门禁/指标。

## 范围与硬约束

- 只读检查 Runtime/FND、Simulation/US3 的当前实现、测试、规格和既有任务证据；可运行离线测试与默认 CLI，必须使用临时 DB/临时输出，不触发真实 LLM 或网络。
- 不修改仓库中的产品代码、测试、spec/data-model/contracts；不修复发现的问题。若发现实现缺陷或验收口径冲突，只报告具体路径/行号/证据，待另行批准任务书。
- 不 commit/push，不删除任何数据文件。
- 变更清单须同时覆盖 tracked diff、staged/unstaged 变更及 untracked 文件；排除 `.git` 内部内容，逐项核对是否落在 `plan.md` 声明范围与任务写域内。
- 证据输出只写系统临时目录，不在仓库新增文件。

## 可机检验收判据

1. **Runtime/FND 测试**：运行 T011 测试集（guidance strategy/enforcement/config + orchestrator/policies/profile/openapi contract），记录原样命令、退出码、通过/失败数；另运行 `tests/test_frontend_contract.py` 并记录结果。
2. **Simulation/US3 测试**：运行全部 simulation 相关测试：`tests/test_simulation_personas.py`、`tests/test_simulation_metrics.py`、`tests/test_simulation_replay.py`、`tests/test_simulation_harness.py`、`tests/test_guidance_eval_cli.py`、`tests/test_simulation_gate.py`，记录原样命令、退出码、通过/失败数。
3. **默认 CLI 证据**：离线运行默认基准到系统临时目录，记录准确命令、退出码、样本量/分层、报告 JSON/Markdown 路径、报告一致性及 fingerprint；不得 `--record` 或启用真实模型。
4. **工具拦截重问分支**：只读定位现有分支与相关测试，列出 baseline/guided 的实际调用序列与次数；明确“策略不新增调用”是否已由现有断言证明。若缺少可执行的 baseline 前版本证据或存在规格歧义，明确标注“无法由现有材料证明”，不得自行推断为通过。
5. **契约与 DB**：对照 `baseline-hashes.json` 复核全部 13 项哈希，另确认 `/api/chat` OpenAPI baseline 哈希；记录运行前后 `data/wtt.db` 的存在性与字节数/哈希，确认未创建或未改动。
6. **写域清单**：生成仓库当前 tracked/staged/unstaged/untracked 全量文件清单，并逐项标注属于已批准 plan/task 写域或越界；不能仅列 `git diff --name-only`。记录命令、输出路径及最终分类计数。
7. **结果回报**：将各项结果、阻塞与非阻塞观察、复现命令和临时证据路径汇总回报；不生成仓库文件，不把缺证据包装成通过。

## 验证命令

必须至少逐条执行并原样记录（使用 `.venv/Scripts/python.exe`，均带 `-o addopts=""`）：

- `.venv/Scripts/python.exe -m pytest tests/test_guidance_strategy.py tests/test_guidance_enforcement.py tests/test_guidance_mode_config.py tests/test_orchestrator.py tests/test_policies.py tests/test_profile.py tests/test_openapi_contract.py -o addopts="" -q`
- `.venv/Scripts/python.exe -m pytest tests/test_frontend_contract.py -o addopts="" -q`
- `.venv/Scripts/python.exe -m pytest tests/test_simulation_personas.py tests/test_simulation_metrics.py tests/test_simulation_replay.py tests/test_simulation_harness.py tests/test_guidance_eval_cli.py tests/test_simulation_gate.py -o addopts="" -q`
- `.venv/Scripts/python.exe -m app.scripts.run_guidance_eval --benchmark g1-personas --strategies baseline,guided --output-dir <真实系统临时目录>`

哈希、DB 状态、变更清单与工具调用路径按实际平台选择只读命令，并将原文和输出保存在系统临时目录。

## 回报格式

结论 → 证据路径 → 下一步建议。必须区分已验证事实、未能验证项和发现的阻塞；证据为临时文件路径与真实命令输出，不提交工具日志或推理过程全文。
