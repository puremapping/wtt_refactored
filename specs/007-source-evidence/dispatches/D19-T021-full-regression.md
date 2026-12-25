# Dispatch D19：T021 007 全量离线回归验证（只读）

- **状态**：已批准（人于 2026-12-25「批准全部」）
- **覆盖 tasks.md**：T021
- **前置**：007 全部实现任务（D01–D18）已完成。
- **目标**：跑全量离线 pytest 与 007 定向测试，确认无回归且 `data/wtt.db` 不受影响。

## 写域（严格只读仓库文件）

- 不修改仓库任何 tracked 文件，不新建仓库内文件；日志写到 `C:/Users/mengzhe/AppData/Local/Temp/opencode/evidence-polish/` 下。
- 不 `git add/commit/push`；零网络/LLM。并行有其他只读验证任务在跑，不要动它们的文件。

## 执行内容

1. 运行前检查 `data/wtt.db` 是否存在（预期不存在）。
2. 跑全量 pytest（见验证命令 1），记录 passed/failed/skipped、耗时与退出码。
3. 跑 007 全部新增后端测试定向文件（见验证命令 2），记录 passed/failed。
4. 运行后检查 `data/wtt.db`：若新出现文件（含 0 字节）**不要自行删除**，立即如实报告路径/大小/时间。

## 可机检验收判据

- 全量 pytest 退出码 0（0 failed）；007 定向测试退出码 0（0 failed）。
- `data/wtt.db` 运行前后均不存在。

## 验证命令

```powershell
.venv/Scripts/python.exe -m pytest tests/ products/miniapp/mvp/tests/ -o addopts="" -q
.venv/Scripts/python.exe -m pytest tests/test_evidence_model.py tests/test_evidence_cli.py tests/test_evidence_crosscheck.py tests/test_evidence_api.py tests/test_evidence_frontend.py tests/test_evidence_prompt.py -o addopts="" -q
```

## 体量估计

约 5 分钟：两条 pytest 命令顺序执行（同属后端 pytest 回归链），只读不改码。

## 回报格式

结论（全量与 007 定向的 passed/failed/skipped 与耗时、`data/wtt.db` 状态） → 证据路径（日志文件路径 + 关键输出） → 下一步建议。
