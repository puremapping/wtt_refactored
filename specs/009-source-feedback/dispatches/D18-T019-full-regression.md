# Dispatch D18：T019 全量离线回归（009 收口只读验证）

- **状态**：已批准（人于 2026-12-26「批准全部」）
- **覆盖 tasks.md**：T019
- **前置**：R3 通过。
- **目标**：只读跑全量离线 pytest，记录真实数字；确认 `data/wtt.db` 不存在。

## 写域

- **只读源码**：不修改/新建仓库任何文件；日志写 `C:/Users/mengzhe/AppData/Local/Temp/opencode/source-feedback-polish/`；不 `git add/commit/push`；零真实网络/LLM；绝不读取/打印 `.env`。

## 执行

- 运行前后检查 `data/wtt.db`（含 `-wal`/`-shm`）不存在（若存在则记录 mtime/字节数前后比对不变化并报告）。
- 运行 `.venv/Scripts/python.exe -m pytest tests/ products/miniapp/mvp/tests/ -o addopts="" -q`（约 3.5–4 分钟，耐心等待），记录 `passed/failed/skipped`、耗时、退出码，完整日志落盘。
- 若出现 failed：原样回报失败测试名与错误摘要，**不改代码**。

## 验收判据

- 退出码 0、0 failed；日志在指定 Temp 路径可读；`data/wtt.db` 不存在（或前后字节未变）；tracked diff 无新增变化。

## 验证命令

```powershell
.venv/Scripts/python.exe -m pytest tests/ products/miniapp/mvp/tests/ -o addopts="" -q
```

## 体量估计

约 5 分钟（含等待）。

## 回报格式

结论（passed/failed/skipped/耗时/退出码） → 证据路径（日志路径 + `data/wtt.db` 状态） → 下一步建议。禁止只读一句就结束。
