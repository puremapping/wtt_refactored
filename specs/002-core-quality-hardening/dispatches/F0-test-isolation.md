# 任务书 F0 — 测试默认库隔离（T003–T004）

**状态**：待批准后派发
**模块**：F0 平台基座与契约守门（测试夹具）
**写域（唯一允许修改/新增）**：`tests/conftest.py`（本任务不新增测试文件）
**体量**：S

## 目标

1. 在 `tests/conftest.py` 新增 autouse fixture，为每个测试将 `app.core.db.DB_PATH` 通过 `monkeypatch` 重定向到该测试专属临时路径（如 `tmp_path / "autouse.db"`）。
2. 保持显式 `tmp_db` fixture 仍可覆盖为 `tmp_path / "test.db"` 并 `init_db()`，原有断言与测试行为不变。
3. 不修改任何生产代码与既有测试断言。

## 可机检验收判据

- [ ] 在仓库不存在 `data/wtt.db` 的前提下运行 `.venv/Scripts/python.exe -m pytest tests/test_agent_runtime.py -o addopts="" -q` 通过；
- [ ] 同上运行后 `Test-Path data/wtt.db` 为 `False`（若运行前已存在，则字节长度与运行前一致）；
- [ ] `.venv/Scripts/python.exe -m pytest tests/ products/miniapp/mvp/tests/ -o addopts="" -q` 全部通过（基线 318 passed，允许新增测试后数量增加，失败数为 0）；
- [ ] `git diff --name-only` 仅包含 `tests/conftest.py`（以及本任务回报中不涉及其他文件）。

## 验证命令

```powershell
Test-Path data/wtt.db   # 预期 False；若存在先记录长度，不得删除用户数据
.venv/Scripts/python.exe -m pytest tests/test_agent_runtime.py tests/test_api.py -o addopts="" -q
.venv/Scripts/python.exe -m pytest tests/ products/miniapp/mvp/tests/ -o addopts="" -q
Test-Path data/wtt.db
git diff --name-only
```

## 回报格式

结论 → 证据路径（测试输出摘要、`git diff --name-only`、`data/wtt.db` 检查结果）→ 下一步建议。
