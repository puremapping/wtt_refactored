# Dispatch D23：T025 契约测试 + OpenAPI baseline 深度比对（只读）

- **状态**：已批准（2026-12-25「批准全部」）
- **覆盖 tasks.md**：T025
- **前置**：R3 通过。
- **目标**：跑契约测试链；对 `tests/baseline/openapi-baseline.json` 与 `git show HEAD:tests/baseline/openapi-baseline.json` 做深度比对。

## 写域

- **只读**；日志写 `C:/Users/mengzhe/AppData/Local/Temp/opencode/source-search-polish-contract/`；不改仓库；不 `git add/commit/push`；零网络/LLM；`data/wtt.db` 不得出现。

## 执行

1. `pytest tests/test_openapi_contract.py tests/test_frontend_contract.py tests/test_evidence_frontend.py tests/test_source_search_frontend.py -o addopts="" -q`（记录 passed/failed）。
2. 用 python 读取 `git show HEAD:tests/baseline/openapi-baseline.json` 与当前文件做深度比对，断言并打印：
   - `added_paths == ["/api/evidence/search", "/api/evidence/online-import"]`（顺序不限，集合相等）
   - `removed_paths == []`
   - 其余 paths 完全相等；`components` 完全相等
   - 两新路径方法分别为 `["get"]` 与 `["post"]`
3. 确认 `data/wtt.db` 不存在。

## 验收判据

- 契约 pytest 全绿；深度比对全部通过并打印 `DEEP_COMPARE_PASS=True`；`data/wtt.db` 不存在。

## 验证命令

```powershell
.venv/Scripts/python.exe -m pytest tests/test_openapi_contract.py tests/test_frontend_contract.py tests/test_evidence_frontend.py tests/test_source_search_frontend.py -o addopts="" -q
```

## 体量估计

约 6 分钟。

## 回报格式

结论（契约 passed 数、深度比对结果） → 证据路径 → 下一步建议。禁止只读一句就结束。
