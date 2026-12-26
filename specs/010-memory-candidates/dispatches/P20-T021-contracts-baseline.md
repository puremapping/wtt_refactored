# Dispatch P20：T021 契约测试与 baseline 终检（只读）

- **状态**：人已指令「开始实现，免批派子代理」（2026-12-26）
- **覆盖 tasks.md**：T021
- **前置**：R3 通过（与 P18/P19 并行，只读）。
- **目标**：契约测试链 + 005 会话清单/纠正回归全绿；baseline 对 HEAD 深度比对（仅 +4 新 path）。

## 写域

- **只读**；日志写 `[LOCAL_TMP]/opencode/memory-polish-contract/`；不改仓库；不 `git add/commit/push`；零网络/LLM；不碰 `.env`；`data/wtt.db` 不得出现。

## 执行

1. `.venv/Scripts/python.exe -m pytest tests/test_openapi_contract.py tests/test_frontend_contract.py tests/test_evidence_api.py tests/test_memory_frontend.py tests/test_source_search_frontend.py tests/test_source_feedback_frontend.py -o addopts="" -q` → 记录 passed/failed/exit code。
2. `.venv/Scripts/python.exe -m pytest tests/ -k "corrections or known_info" -o addopts="" -q` → 记录 passed/failed/exit code（005 纠正与清单回归）。
3. Python 深度比对 `git show HEAD:tests/baseline/openapi-baseline.json` 与当前文件（脚本与输出落上述 Temp 目录）：
   - `set(added_paths) == {"/api/memories", "/api/memories/candidates", "/api/memories/candidates/{cid}", "/api/memories/{mid}"}` 且 `len(added_paths) == 4`；
   - `removed_paths == []`；
   - 其余 **44** 个 paths 与 HEAD 逐节点完全相等（`others_count=44`、`others_equal=True`）；
   - `components` 与 HEAD 完全相等（`components_equal=True`）、`openapi`/`info` 相等；
   - 四新路径方法排序后分别为 `["delete","get"]`、`["get","post"]`、`["post"]`、`["delete","put"]`；
   - 全部通过打印 `DEEP_COMPARE_PASS=True`。
4. 确认 `data/wtt.db` 不存在。

## 验收判据

- 两批 pytest 全绿 exit 0；`DEEP_COMPARE_PASS=True`；`data/wtt.db` 不存在。

## 验证命令

```powershell
.venv/Scripts/python.exe -m pytest tests/test_openapi_contract.py tests/test_frontend_contract.py tests/test_evidence_api.py tests/test_memory_frontend.py tests/test_source_search_frontend.py tests/test_source_feedback_frontend.py -o addopts="" -q
.venv/Scripts/python.exe -m pytest tests/ -k "corrections or known_info" -o addopts="" -q
```

## 体量估计

约 6 分钟。

## 回报格式

结论（两批 pytest passed 数、深度比对结果） → 证据路径 → 下一步建议。禁止只读一句就结束。
