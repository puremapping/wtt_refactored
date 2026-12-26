# 004 启动门审批与执行摘要

**状态**：人工回复“go！”批准实施；Setup（T001–T002）已完成，FND（T003–T006）已派发。

## 任务包与批次（执行排班，不是正式层级）

| 批次 | 任务包 | T-ID | 写域 | 前置 |
|---|---|---|---|---|
| 第 0 批 | Setup（orchestrator） | T001–T002 | 只读 | 无（✅ 已完成） |
| 第 1 批 | FND | T003–T006 | `config.py`、`conversation/models.py`、`conversation/orchestrator.py`、`tests/test_guidance_mode_config.py` | Setup |
| 第 2 批（Foundational 通过后并行） | US1 | T007–T011 | `conversation/guidance.py`、`prompts.py`、`orchestrator.py`、两新测试 | FND |
| 第 2 批 | US2-A | T012,T017,T021 | `simulation/__init__.py`、`personas.py`、`benchmarks/g1_personas.json`、新测试 | FND |
| 第 2 批 | US2-B | T013,T018 | `simulation/metrics.py`、新测试 | FND |
| 第 2 批 | US2-C | T014,T019 | `simulation/replay.py`、新测试 | FND |
| 第 2 批 | US3 | T025–T027 | `simulation/gate.py`、新测试 | FND |
| 第 3 批 | US2-D | T015,T020,T022 | `simulation/simulators.py`、`harness.py`、新测试 | US2-A |
| 第 4 批 | US2-E | T016,T023,T024 | `app/scripts/run_guidance_eval.py`、新测试 | US2-A、US2-B、US2-D |
| 收口 | Polish（orchestrator） | T028–T031 | 只读验证 + `validation-evidence.md` | 全部包 + reviewer |

## 写域互斥

第 2 批各包写域两两不交：US1 只写 runtime 文件；US2-A/B/C 分别只写 personas、metrics、replay；US3 只写 gate。`orchestrator.py` 先由 FND 写，reviewer 通过后才由 US1 接入策略。`simulation/__init__.py` 只由 US2-A 写，其余包不得修改。

## 审查安排

- R-FND：FND 完成后单独只读审查，通过后才进入第 2 批。
- R-Runtime：US1 完成后审。
- R-Sim：US2 全部包 + US3 完成后合并审。
- 不过退回对应 coder，最多两轮；两轮不过上报人工决策。

## 统一规则

测试先行；默认零真实模型/网络/业务库副作用；不改既有测试断言与写域外文件；不 commit/push、不 `git add -A`、不派生子代理；回报格式：结论 → 证据路径 → 下一步建议。
