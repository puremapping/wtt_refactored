# Dispatch D21：T023 全量离线回归（只读）

- **状态**：已批准（2026-12-25「批准全部」）
- **覆盖 tasks.md**：T023
- **前置**：R3 通过（US4+US3 验收）。
- **目标**：只读跑全量离线 pytest，记录真实数字；确认 `data/wtt.db` 不存在。

## 写域

- **只读源码**；日志写 `C:/Users/mengzhe/AppData/Local/Temp/opencode/source-search-polish/`；不改仓库任何文件；不 `git add/commit/push`；零真实网络/LLM。

## 执行

- 运行前后检查 `data/wtt.db`（含 `-wal`/`-shm`）不存在。
- 运行：
  `.venv/Scripts/python.exe -m pytest tests/ products/miniapp/mvp/tests/ -o addopts="" -q`
  （约 3–4 分钟，记录 passed/failed/skipped 与耗时、退出码）。
- 若出现 failed：原样回报失败测试名与错误摘要，不改代码。

## 验收判据

- 退出码 0、0 failed；日志落 Temp 路径；`data/wtt.db` 不存在；仓库 tracked/untracked 零新增改动（除已批准范围内的既有改动）。

## 验证命令

```powershell
.venv/Scripts/python.exe -m pytest tests/ products/miniapp/mvp/tests/ -o addopts="" -q
```

## 体量估计

约 5 分钟（含等待）。

## 回报格式

结论（passed/failed/skipped/耗时/退出码） → 证据路径（日志路径 + `data/wtt.db` 状态） → 下一步建议。禁止只读一句就结束。
