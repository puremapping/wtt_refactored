# Dispatch D21：T022 OpenAPI 与前端契约回归验证（只读）

- **状态**：已批准（人于 2026-12-25「批准全部」）
- **覆盖 tasks.md**：T022（契约测试与 baseline diff 核对部分）
- **目标**：确认契约测试全绿、OpenAPI baseline 差异**严格只有 `/api/evidence` 新增**、7 入口未变。

## 写域（严格只读）

- 不修改仓库任何 tracked 文件（若发现契约失败也不改 baseline，直接如实报告失败详情）；日志可写 `C:/Users/mengzhe/AppData/Local/Temp/opencode/evidence-polish-contract/`。
- 不 `git add/commit/push`；零网络/LLM。并行 D20 可能正在重建 `web/dist`：若跑 `test_frontend_contract.py` 时恰遇 dist 目录短暂替换，可重试一次并注明；更好做法是先跑 Python 深度比对 baseline 再跑 pytest。

## 执行内容

1. 跑契约与前端接线 pytest（见验证命令），记录 passed/failed/skipped 与退出码（应无意外 skip；若 `test_frontend_contract.py` 因 dist 尚在构建中 skip 可在 D20 完成后复跑一次说明）。
2. 用 Python 深度比对「`git show HEAD:tests/baseline/openapi-baseline.json` 的 JSON」与当前工作区 `tests/baseline/openapi-baseline.json` 的 JSON：
   - 顶层除 `paths` 外其他键完全一致；
   - `paths` 中**当前比 HEAD 多出的键恰好是 `["/api/evidence"]`**；没有任何被删除的 path；其余每个 path 下的 JSON 深度相等（尤其 `/api/chat`、`/api/recommend`、`/api/itinerary` 深度完全相等！）；
   - 检查 `/api/evidence` 下只有 `get`（或仅含新增 get 无意外方法）。
   把深度对比结果打印出来留证。
3. 检查 `data/wtt.db` 不存在；`git diff --name-only` 核对 tracked 改动列表。

## 可机检验收判据

- 契约 pytest 0 failed。
- 深度比对：`added_paths == ["/api/evidence"]`、`removed_paths == []`、其余每个 path 完全相等、`components`（若有）完全相等。

## 验证命令

```powershell
.venv/Scripts/python.exe -m pytest tests/test_openapi_contract.py tests/test_frontend_contract.py tests/test_evidence_frontend.py -o addopts="" -q
```

辅助只读：`.venv/Scripts/python.exe -c` 跑 `subprocess.check_output(['git','show','HEAD:tests/baseline/openapi-baseline.json'])` 与当前文件 JSON 深度比对脚本；`git diff --name-only`。

## 体量估计

约 5 分钟：1 条契约 pytest 命令 + 只读 Python baseline 深度比对。

## 回报格式

结论（pytest 结果与 baseline 深度比对结论） → 证据路径（日志与比对输出） → 下一步建议。
