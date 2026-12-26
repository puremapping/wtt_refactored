# Dispatch D12：T013 OpenAPI baseline 有意 additive 更新（US2）

- **状态**：已批准（2026-12-25「批准全部」）
- **覆盖 tasks.md**：T013
- **前置**：D11 完成（两路由已存在）。
- **目标**：在 `tests/baseline/openapi-baseline.json` 仅新增 `/api/evidence/search`（get）与 `/api/evidence/online-import`（post）两个节点；使 `test_openapi_contract.py` 与 `test_evidence_api.py` 全绿。

## 必读（只读）

- `specs/008-source-search/contracts/evidence-search-contracts.md` K5、K7
- `tests/test_openapi_contract.py`（baseline 比较方式）、`tests/test_evidence_api.py:217-228`
- `tests/baseline/openapi-baseline.json`（现有结构）

## 写域（只允许 1 个文件）

- `tests/baseline/openapi-baseline.json`（仅新增两路径节点，不改其他任何 paths/components/顺序可保持稳定）

禁止改测试源码/路由/其他；不 `git add/commit/push`；零网络/LLM；`data/wtt.db` 不得出现。

## 实现要点

- 用当前 `app.main:app` 的 `openapi()` 输出中两条新路径的真实 schema 节点写入 baseline（保持与文件既有格式/缩进一致，最好按现有排序位置插入；可先 `git show HEAD:tests/baseline/openapi-baseline.json` 读旧版做深度比对）。
- 深度比对：`added_paths == ["/api/evidence/search", "/api/evidence/online-import"]`、`removed_paths == []`、其余 paths 与 components 与 HEAD 完全相等；两新路径方法分别为 `["get"]` 与 `["post"]`。
- 不改 `tests/test_evidence_api.py` / `tests/test_openapi_contract.py` 断言。

## 验收判据

- `pytest tests/test_openapi_contract.py tests/test_evidence_api.py -o addopts="" -q` 全绿。
- 深度比对输出 `added==2 路径, removed==[]`, 其余相等。
- 只改 1 文件。

## 验证命令

```powershell
.venv/Scripts/python.exe -m pytest tests/test_openapi_contract.py tests/test_evidence_api.py -o addopts="" -q
```

（另用 python 对 `git show HEAD:tests/baseline/openapi-baseline.json` 与当前文件做深度比对并把结果写进回报。）

## 体量估计

约 10 分钟：baseline 两节点 + 契约测试。

## 回报格式

结论（测试通过数、深度比对结果） → 证据路径 → 下一步建议。禁止只读一句就结束。
