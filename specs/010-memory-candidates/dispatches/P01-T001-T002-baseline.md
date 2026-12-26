# Dispatch P01：T001–T002 基线全量回归与快照（只读）

- **状态**：人已指令「开始实现，免批派子代理」（2026-12-26），直接派发
- **覆盖 tasks.md**：T001、T002
- **目标**：确认 009 提交后的离线基线绿并记录快照；**只读源码，不改任何仓库文件**。

## 写域

- 只读源码；日志写 `[LOCAL_TMP]/opencode/memory-baseline/`；不 `git add/commit/push`；零网络/LLM；不读/不打印 `.env`；运行前后确认 `data/wtt.db`（含 `-wal`/`-shm`）不存在。

## 执行内容

1. **T001 基线全量**：运行 `.venv/Scripts/python.exe -m pytest tests/ products/miniapp/mvp/tests/ -o addopts="" -q`（约 4 分钟耐心等），记录真实 passed/failed/skipped、耗时与退出码，完整日志落 Temp。只读 grep 报告 `load_session_for_actor` 与 `save_session` 在 `app/services/conversation/__init__.py` 的导出位置（文件:行号）与定义位置（`store.py` 文件:行号）。
2. **T002 快照**（全部写进回报并存 Temp 文本）：
   - `git rev-parse HEAD`（预期 `ec84754...`）与 `git diff --name-only`（预期 tracked 全空；记录当前 untracked 条目数）；
   - 计算 `git show HEAD:tests/baseline/openapi-baseline.json` 的 SHA256 与其中 paths 键数量（预期 44）；
   - `.venv/Scripts/python.exe -m pytest tests/test_openapi_contract.py tests/test_frontend_contract.py tests/test_evidence_api.py -o addopts="" -q` 记录 passed/failed；
   - 用 Python 计算并原样列出 **7 个前端禁改文件** 的 SHA256（hex 字符串，供后续逐字节核对）：`web/src/me.js`、`app/static/me.js`、`web/src/me.css`、`app/static/me.css`、`web/src/style.css`、`web/src/app.js`、`app/static/app.js`；
   - `web/*.html` 7 个入口文件名集合（排序列出）。

## 验收判据

- 全量 pytest exit 0、0 failed（预期约 1790 passed）；日志在指定 Temp 目录可读；`data/wtt.db` 不存在；本 agent 运行前后自己未改任何文件（注：并行 P02 可能写文档/`.env.example`，如实区分归属，不算本任务越界）。

## 验证命令

```powershell
.venv/Scripts/python.exe -m pytest tests/ products/miniapp/mvp/tests/ -o addopts="" -q
.venv/Scripts/python.exe -m pytest tests/test_openapi_contract.py tests/test_frontend_contract.py tests/test_evidence_api.py -o addopts="" -q
```

## 体量估计

约 6 分钟（全量 pytest 约 250s + 快照）。只读无写域冲突。

## 回报格式

结论（全量数字/exit code + 7 个禁改文件 SHA256 列表 + 各快照数字） → 证据路径（日志路径 + `data/wtt.db` 状态） → 下一步建议。禁止只读一句就结束。
