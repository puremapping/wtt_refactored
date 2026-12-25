# Dispatch D10：T014 全量离线回归验证（B08a，只读验证，与 D11 并行）

- **状态**：已批准（人于 2026-12-25「批准全部」）
- **对应 tasks.md**：T014
- **前置**：D01–D09 全部完成（代码与文档已就位）。
- **目标**：在干净离线环境跑全量后端回归，确认本特性无回归、`data/wtt.db` 不受影响。

## 写域（严格只读）

- **不修改仓库内任何 tracked 文件**（代码、测试、文档、配置一律不改）；如需保存日志，写到 `C:/Users/mengzhe/AppData/Local/Temp/opencode/city-pack-t014/` 下。
- 不 commit/push、不 `git add`；不联网、不调真实模型。

## 执行内容

1. 运行前记录：`data/wtt.db` 是否存在；若存在记录大小与 SHA256（预期不存在）。
2. 跑全量 pytest（见验证命令），记录通过数、失败数、跳过数、耗时。
3. 运行后再次检查 `data/wtt.db`：若新出现文件（含 0 字节）**不要自行删除**，立即如实报告路径、大小与时间。
4. 顺带跑 006 的定向测试确认数字：`.venv/Scripts/python.exe -m pytest tests/test_city_pack_validation.py tests/test_city_pack_import.py tests/test_city_resolve_ambiguous.py tests/test_city_pack_isolation.py -o addopts="" -q`。

## 可机检验收判据

- 全量 pytest 退出码 0（0 failed）；006 四个测试文件也全绿（0 failed）。
- 运行前后 `data/wtt.db` 不存在或字节/SHA256 完全未变。

## 验证命令

```powershell
.venv/Scripts/python.exe -m pytest tests/ products/miniapp/mvp/tests/ -o addopts="" -q
```

## 体量估计

约 5 分钟：纯测试执行与结果核对，只读不改代码，不与并行 D11（前端/契约）的写域重叠。

## 回报格式

结论（全量 passed/failed/skipped 数与耗时、006 定向 passed 数、`data/wtt.db` 前后状态） → 证据路径（日志文件路径，若有） → 下一步建议。禁止只读一句就结束。
