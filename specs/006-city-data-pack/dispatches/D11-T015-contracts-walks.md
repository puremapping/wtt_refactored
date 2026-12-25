# Dispatch D11：T015 前端与公开契约回归验证（B08b，只读验证，与 D10 并行）

- **状态**：已批准（人于 2026-12-25「批准全部」）
- **对应 tasks.md**：T015
- **前置**：D01–D09 完成；006 预期对 HTTP 契约与前端零改动。
- **目标**：确认 OpenAPI baseline 哈希不变、OpenAPI/前端契约测试与前端 walks/build 全过、7 入口契约未破坏。

## 写域（严格只读仓库源码）

- **不修改仓库内 tracked 文件**；`cd web; pnpm build` 产生的 `web/dist/` 属 `.gitignore` 忽略产物，允许生成/更新（若其中 tracked 文件异常变动立即停止报告）。
- 日志可写到 `C:/Users/mengzhe/AppData/Local/Temp/opencode/city-pack-t015/`；不 commit/push、不 `git add`。

## 执行内容

1. 计算当前 `tests/baseline/openapi-baseline.json` 的 SHA256，并用 `git diff -- tests/baseline/openapi-baseline.json` 确认无改动；记录哈希。
2. 跑 `node --test web/tests/walks.test.js`，记录通过数。
3. 在 `web` 目录跑 `pnpm build`（若环境有 pnpm；若 pnpm 不可用，记录原因并报告），再回到仓库根确认 7 个入口文件未改名（`web/index.html` 等源入口未改；`git status --porcelain -uall` 中无新增 tracked 源码改动）。
4. 跑 `pytest tests/test_openapi_contract.py tests/test_frontend_contract.py -o addopts="" -q`，记录 passed 数。
5. 检查 `data/wtt.db` 仍不存在（或字节未变）。

## 可机检验收判据

- `walks.test.js` 全过；`pnpm build` 退出码 0；OpenAPI 与前端契约测试全过（14 passed 左右，记录实际数）；`openapi-baseline.json` diff 为空。
- `data/wtt.db` 不存在或哈希不变。

## 验证命令

```powershell
node --test web/tests/walks.test.js
cd web; pnpm build; cd ..
.venv/Scripts/python.exe -m pytest tests/test_openapi_contract.py tests/test_frontend_contract.py -o addopts="" -q
git diff --name-only -- tests/baseline/openapi-baseline.json
```

## 体量估计

约 8 分钟：纯只读验证与前端构建（产物忽略），不改源码，与并行 D10 写域不重叠。

## 回报格式

结论（walks / build / 契约测试 / baseline diff / `data/wtt.db` 各项结果） → 证据路径（日志路径与 `web/dist` 状态说明） → 下一步建议。禁止只读一句就结束。
