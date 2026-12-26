# T032：定位 US3 门禁污染率差异

- **批准**：用户明确批准本版任务书
- **模式**：串行；完成后由 reviewer 只读验收
- **审阅**：需要 reviewer
- **体量**：小，预计半天内

## 目标

查明默认基准中 `pollution.field_pollution_rate` 的 guided 值（1/73）高于 baseline（1/78）的原因，判定是实际新增污染还是分母/指标口径造成的差异。

## 范围与约束

- 只读检查 `metrics.py`、`harness.py`、默认基准 persona 与生成报告；可使用现有离线 CLI/测试复现并追踪污染样本。
- 不改产品代码、测试断言、门禁阈值或指标口径；不调用真实 LLM、网络或真实业务库。
- 输出写入任务证据文件之外的代码/规格文件一律禁止。本任务只提交结论、证据路径与验证结果，不改仓库文件。
- 不得 commit/push。

## 可机检验收判据

1. 默认基准离线复现成功；确认报告指纹与记录值 `sha256:9eb814667d77311c02432b23b069e15e6af8e0023aeae2f246f2cb1103ce6f62` 一致，或明确记录差异及可验证原因。
2. 定位污染计数对应的 persona、字段及轮次，并给出可追溯证据；若现有报告/轨迹不能映射到具体轮次，说明数据限制和已经验证的范围。
3. 对照 `metrics.py` 的实际计算过程解释 baseline 与 guided 分母差异，并判断该差异是否足以解释门禁失败。
4. 给出处置建议：若为真实策略污染，列出建议回到 US1 修复的范围；若为口径/合成轨迹问题，列出建议记录与复核的规格材料。不得直接实施修复。
5. 检查前后确认 `data/wtt.db` 均不存在或字节状态不变；如出现新建文件，不得自行删除，先报告来源和状态。

## 验证命令

按当前 Windows 环境以 `.venv/Scripts/python.exe` 运行默认基准 CLI，输出到系统临时目录；再运行相关 simulation 测试。命令必须在回报中逐条原样列出并附退出码/通过数量。至少包括：

- `python -m app.scripts.run_guidance_eval --benchmark g1-personas --strategies baseline,guided --output-dir <系统临时目录>`（使用项目虚拟环境解释器）
- `.venv/Scripts/python.exe -m pytest tests/test_simulation_metrics.py tests/test_simulation_harness.py tests/test_simulation_gate.py -o addopts="" -q`

## 回报格式

只按“结论 → 证据路径 → 下一步建议”回报；证据须为实际生成报告/现有文件路径和验证命令结果，不提交工具日志或推理过程全文。
