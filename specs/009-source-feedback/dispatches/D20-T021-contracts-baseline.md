# Dispatch D20：T021 契约测试与 baseline 终检（只读）

- **状态**：已批准（人于 2026-12-26「批准全部」）
- **覆盖 tasks.md**：T021
- **前置**：R3 通过（与 D18/D19 并行，只读）。
- **目标**：跑契约测试链与 `openapi-baseline.json` 对 HEAD 的深度比对（仅 +3 新 path）。

## 写域

- **只读**；日志写 `C:/Users/mengzhe/AppData/Local/Temp/opencode/source-feedback-polish-contract/`；不改仓库；不 `git add/commit/push`；零网络/LLM；不碰 `.env`。

## 执行

1. `.venv/Scripts/python.exe -m pytest tests/test_openapi_contract.py tests/test_frontend_contract.py tests/test_evidence_frontend.py tests/test_source_feedback_frontend.py tests/test_source_search_frontend.py -o addopts="" -q` → 记录 passed/failed/exit code。
2. Python 深度比对 `git show HEAD:tests/baseline/openapi-baseline.json` 与当前文件：
   - `set(added_paths) == {"/api/evidence/feedback", "/api/evidence/feedback/reset", "/api/evidence/priorities"}` 且 `len(added_paths) == 3`
   - `removed_paths == []`
   - 其余 41 个 paths 与 HEAD 逐节点完全相等（`others_equal=True`）；`components` 完全相等（`components_equal=True`）；`openapi`/`info` 相等
   - `/api/evidence/feedback` 方法排序后 == `["get", "post"]`；`/api/evidence/feedback/reset` == `["post"]`；`/api/evidence/priorities` == `["get"]`
   - 全部通过时打印 `DEEP_COMPARE_PASS=True`，把脚本与输出存到上述 Temp 目录。
3. 确认 `data/wtt.db` 不存在。

## 验收判据

- 契约 pytest 全绿；`DEEP_COMPARE_PASS=True`；`data/wtt.db` 不存在。

## 验证命令

```powershell
.venv/Scripts/python.exe -m pytest tests/test_openapi_contract.py tests/test_frontend_contract.py tests/test_evidence_frontend.py tests/test_source_feedback_frontend.py tests/test_source_search_frontend.py -o addopts="" -q
```

## 体量估计

约 5 分钟。

## 回报格式

结论（契约 passed 数、深度比对结果） → 证据路径 → 下一步建议。禁止只读一句就结束。
