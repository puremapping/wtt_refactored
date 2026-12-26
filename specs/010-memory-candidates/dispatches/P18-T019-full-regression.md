# Dispatch P18：T019 全量离线回归（010 Polish 只读验证）

- **状态**：人已指令「开始实现，免批派子代理」（2026-12-26）
- **覆盖 tasks.md**：T019
- **前置**：R3 通过。
- **目标**：只读跑全量离线 pytest 记录真实数字并统计 010 新增测试数；确认 `data/wtt.db` 不存在。

## 写域

- **只读源码**；日志写 `[LOCAL_TMP]/opencode/memory-polish/`；不改仓库任何文件；不 `git add/commit/push`；零网络/LLM；不碰 `.env`。

## 执行

1. 运行前后检查 `data/wtt.db`（含 `-wal`/`-shm`）不存在。
2. 运行 `.venv/Scripts/python.exe -m pytest tests/ products/miniapp/mvp/tests/ -o addopts="" -q`（约 4 分钟耐心等），完整日志落盘，记录真实 `passed/failed/skipped`、耗时、退出码。
3. 用 `.venv/Scripts/python.exe -m pytest --collect-only -o addopts="" -q` 分别对以下 4 个文件统计收集数（或一次对 4 个文件统计总数），日志落 Temp：`tests/test_long_term_memory.py`、`tests/test_memory_api.py`、`tests/test_memory_manage.py`、`tests/test_memory_frontend.py`；输出各自数量与总数。
4. 若全量有 failed：原样回报失败测试名与错误摘要，**不改代码**。

## 验收判据

- 退出码 0、0 failed；日志在指定 Temp 目录可读；4 个新文件收集数已记录；`data/wtt.db` 不存在。

## 验证命令

```powershell
.venv/Scripts/python.exe -m pytest tests/ products/miniapp/mvp/tests/ -o addopts="" -q
```

## 体量估计

约 5 分钟（含全量等待）。

## 回报格式

结论（全量 passed/failed/skipped/耗时/exit code + 4 个新文件收集数） → 证据路径（日志路径 + `data/wtt.db` 状态） → 下一步建议。禁止只读一句就结束。
