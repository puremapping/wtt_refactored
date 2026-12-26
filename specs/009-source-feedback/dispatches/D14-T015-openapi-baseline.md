# Dispatch D14：T015 OpenAPI baseline 有意 additive 更新（009，仅 +3 个新 path）

- **状态**：已批准（人于 2026-12-26「批准全部」）
- **覆盖 tasks.md**：T015
- **前置**：D08（反馈三操作路由）与 D13（priorities 路由）完成（与 D15 前端文件并行，写域零重叠）。
- **目标**：在 `tests/baseline/openapi-baseline.json` 仅新增 **3 个 path key**（4 个 operation）：`/api/evidence/feedback`（get+post）、`/api/evidence/feedback/reset`（post）、`/api/evidence/priorities`（get）；使契约测试全绿。

## 写域（只允许 1 个文件）

- `tests/baseline/openapi-baseline.json`

禁止改测试源码/路由/其他；不 `git add/commit/push`；零网络/LLM；`data/wtt.db` 不得出现。

## 实现要点

- 从 `from app.main import app; spec = app.openapi()` 取上述 3 个 path 的真实节点，按现有 baseline 格式（indent=2、ensure_ascii=False、LF、末尾换行，路径位置插在 `/api/evidence` 相关节点附近保持整洁）写入；其余节点与 HEAD 保持完全一致。
- 深度比对 `git show HEAD:tests/baseline/openapi-baseline.json` 与当前文件：
  - `set(added_paths) == {"/api/evidence/feedback", "/api/evidence/feedback/reset", "/api/evidence/priorities"}` 且 `len(added_paths) == 3`
  - `removed_paths == []`
  - 其余 paths（应为 41 个）与 HEAD 完全相等；`components` 与 HEAD 完全相等（若 FastAPI 自动往 components 注入了 schema——因为本特性 POST 用 `Request` 手动解析 JSON，不应新增 components；若发现 `components` 有新增，停下检查路由签名是否用了 Pydantic Body 模型，只改路由回 `Request` 需通知 orchestrator，**不要改 components 原有项**，并在回报说明）
  - `/api/evidence/feedback` 方法排序后 `["get", "post"]`、`/api/evidence/feedback/reset` 为 `["post"]`、`/api/evidence/priorities` 为 `["get"]`。

## 验收判据

- `pytest tests/test_openapi_contract.py tests/test_evidence_api.py tests/test_web_search_api.py -o addopts="" -q` 全绿。
- 深度比对通过并打印 `DEEP_COMPARE_PASS=True`；`git diff --numstat` 仅新增行（0 删除）；只改 1 文件。

## 验证命令

```powershell
.venv/Scripts/python.exe -m pytest tests/test_openapi_contract.py tests/test_evidence_api.py tests/test_web_search_api.py -o addopts="" -q
```

## 体量估计

约 8 分钟：baseline 3 节点 + 深度比对 + 契约测试。

## 回报格式

结论（passed 数、深度比对结果） → 证据路径 → 下一步建议。禁止只读一句就结束。
