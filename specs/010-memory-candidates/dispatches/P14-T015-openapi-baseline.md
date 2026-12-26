# Dispatch P14：T015 OpenAPI baseline 有意 additive 更新（010，仅 +4 新 path）

- **状态**：人已指令「开始实现，免批派子代理」（2026-12-26）
- **覆盖 tasks.md**：T015
- **前置**：P08（US1 4 操作）与 P13（管理 3 路由）完成；与 P15（前端 6 文件）并行，写域零重叠。
- **目标**：在 `tests/baseline/openapi-baseline.json` 仅新增 4 个 path key（6 个 operation）；使契约测试全绿。

## 写域（只允许 1 个文件）

- `tests/baseline/openapi-baseline.json`

禁止改测试源码/路由/其他；不 `git add/commit/push`；零网络/LLM；`data/wtt.db` 不得出现。

## 需新增的 4 个 path key（严格一致）

1. `/api/memories` → 方法含 `get` 和 `delete`
2. `/api/memories/candidates` → 方法含 `get` 和 `post`
3. `/api/memories/candidates/{cid}` → 仅 `post`
4. `/api/memories/{mid}` → 方法含 `put` 和 `delete`

从 `from app.main import app; spec = app.openapi()` 取这 4 个 path 的真实节点写入（保持原文件 indent=2、ensure_ascii=False、LF、末尾换行格式）。

## 深度比对（对 `git show HEAD:tests/baseline/openapi-baseline.json`）

- `set(added_paths) == {"/api/memories", "/api/memories/candidates", "/api/memories/candidates/{cid}", "/api/memories/{mid}"}` 且 `len(added_paths) == 4`；
- `removed_paths == []`；
- 其余 **44** 个 paths 与 HEAD 逐节点完全相等（`others_equal=True`）；
- `components` 与 HEAD 完全相等（`components_equal=True`——若因路由用了 Pydantic body 导致多出 schema，停下回报，不改原 components）；
- 方法集合分别符合：`["delete","get"]`、`["get","post"]`、`["post"]`、`["delete","put"]`（排序后）；
- 全部通过打印 `DEEP_COMPARE_PASS=True`。

## 验收判据

- `.venv/Scripts/python.exe -m pytest tests/test_openapi_contract.py tests/test_evidence_api.py tests/test_frontend_contract.py -o addopts="" -q` 全绿。
- `git diff --numstat` 0 删除行（仅新增）；`data/wtt.db` 不存在。

## 验证命令

```powershell
.venv/Scripts/python.exe -m pytest tests/test_openapi_contract.py tests/test_evidence_api.py tests/test_frontend_contract.py -o addopts="" -q
```

## 体量估计

约 8 分钟：baseline 4 节点 + 深度比对 + 契约 pytest。

## 回报格式

结论（passed 数、深度比对结果、numstat） → 证据路径 → 下一步建议。禁止只读一句就结束。
