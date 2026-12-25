# Dispatch D01：T001–T002 基线全量回归与变更前快照（只读）

- **状态**：已批准（人于 2026-12-26「批准全部」）
- **覆盖 tasks.md**：T001、T002
- **目标**：确认 009 开工前全量离线基线绿（预期约 1672 passed）并记录只读快照。

## 写域

- **只读源码**：不修改/新建任何仓库文件；日志与临时脚本写 `C:/Users/mengzhe/AppData/Local/Temp/opencode/source-feedback-baseline/`。
- 不 `git add/commit/push`；零真实网络/LLM；**绝不读取/打印 `.env`**；运行前后 `data/wtt.db`（含 `-wal`/`-shm`）必须不存在（若测试前有，只记录现象不删除，报告出来）。

## 执行内容

1. **T001 基线全量**：运行 `.venv/Scripts/python.exe -m pytest tests/ products/miniapp/mvp/tests/ -o addopts="" -q`（约 3.5–4 分钟，耐心等待），记录真实 `passed/failed/skipped`、耗时与退出码，保存完整日志到上述 Temp 目录。只读检查 `app/main.py` 是否调用 `init_db()` 及 `app/core/db.py` 的 `init_db()` 是否执行 `conn.executescript(SCHEMA)`（报告行号）。
2. **T002 快照**（报告逐项数字）：
   - `git rev-parse HEAD`（预期 `5fcf986...`）与当前分支；
   - `git show HEAD:tests/baseline/openapi-baseline.json` 的 SHA256（用 Python 计算）与当前文件是否一致；
   - `node --test web/tests/evidence.test.js web/tests/evidence-search.test.js` → 记录 pass/fail（预期 15+19=34 pass）；
   - `.venv/Scripts/python.exe -m pytest tests/test_openapi_contract.py tests/test_evidence_api.py tests/test_evidence_prompt.py -o addopts="" -q` → 记录 passed/failed；
   - `git status --porcelain -uall` 条目数与 `git diff --name-only`（预期 tracked diff 为空，untracked 仅 `.specify`、`.opencode`、`specs/009-*` 等既有未跟踪项）；
   - 记录 `web/*.html` 文件名集合（预期 7 个入口）供后续 7 入口守卫对比。

## 可机检验收判据

- 全量 pytest exit 0、0 failed；日志落 Temp 指定目录且可读；`data/wtt.db` 运行前后不存在（或如实记录异常）；`git diff --name-only` 为空（tracked 零改动）。

## 验证命令

```powershell
.venv/Scripts/python.exe -m pytest tests/ products/miniapp/mvp/tests/ -o addopts="" -q
node --test web/tests/evidence.test.js web/tests/evidence-search.test.js
.venv/Scripts/python.exe -m pytest tests/test_openapi_contract.py tests/test_evidence_api.py tests/test_evidence_prompt.py -o addopts="" -q
```

## 体量估计

约 6 分钟（主要是全量 pytest 等待 ~220s + 快照命令）。只读无写域冲突。

## 回报格式

结论（全量 passed/failed/skipped/耗时/exit code + 各项快照数字） → 证据路径（日志路径、`data/wtt.db` 状态、git 只读结果） → 下一步建议。禁止只读一句就结束。
