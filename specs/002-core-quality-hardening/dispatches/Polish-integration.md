# 任务书 Polish — 集成验收与收口（T032–T035）

**状态**：待所有用户故事完成后派发/执行
**写域**：只读验证 + 由 orchestrator 更新 `specs/002-core-quality-hardening/sessions.md` 与 `tasks.md` 勾选
**体量**：S

## 目标

1. T032：运行全量离线回归 `.venv/Scripts/python.exe -m pytest tests/ products/miniapp/mvp/tests/ -o addopts="" -q`，失败数必须为 0；记录总项数（应 ≥ 基线 318）。
2. T033：运行 `node --test web/tests/walks.test.js`、`cd web && pnpm build`、`.venv/Scripts/python.exe -m pytest tests/test_openapi_contract.py tests/test_frontend_contract.py -o addopts="" -q`，全部通过。
3. T034：确认测试运行后 `data/wtt.db` 不存在或与运行前字节一致；`git diff --name-only` 不包含 `tests/baseline/openapi-baseline.json`、`app/core/db.py`、`web/`、既有测试断言修改；对照 T002 记录的契约文件哈希确认未变。
4. T035：由 orchestrator 汇总每个 coder/reviewer 的回报到 `sessions.md`，更新 `tasks.md` 勾选状态，向人工输出收口报告（结论 → 证据路径 → 建议下一步）。

## 验证命令

```powershell
.venv/Scripts/python.exe -m pytest tests/ products/miniapp/mvp/tests/ -o addopts="" -q
node --test web/tests/walks.test.js
cd web; pnpm build; cd ..
.venv/Scripts/python.exe -m pytest tests/test_openapi_contract.py tests/test_frontend_contract.py -o addopts="" -q
Test-Path data/wtt.db
git diff --name-only
```

## 回报格式

结论 → 证据路径（测试摘要、构建输出摘要、文件清单对照）→ 下一步建议。
