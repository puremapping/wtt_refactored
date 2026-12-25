# Dispatch D19：T020 Node 测试 + 前端构建 + dist/禁改核对（只读源码）

- **状态**：已批准（人于 2026-12-26「批准全部」）
- **覆盖 tasks.md**：T020
- **前置**：R3 通过（与 D18/D20 并行，均只读源码）。
- **目标**：跑 node 四文件测试与 `pnpm build`，核对 dist 产物含新端点字符串且禁改前端文件 diff 为空。

## 写域

- **只读源码**（`web/dist` 为 gitignore 构建产物，允许重建）；日志写 `C:/Users/mengzhe/AppData/Local/Temp/opencode/source-feedback-polish-node/`；不改源码；不 `git add/commit/push`；零网络/LLM；不碰 `.env`。

## 执行

1. `node --test web/tests/source-feedback.test.js web/tests/evidence.test.js web/tests/evidence-search.test.js web/tests/walks.test.js` → 记录 tests/pass/fail（预期全 pass、fail 0）。
2. `Push-Location web; pnpm build; Pop-Location` → 记录退出码与耗时。
3. 用 Python 扫描 `web/dist` 产物 `.js` 文件（列出文件名清单）确认同时存在文件包含 `/api/evidence/feedback` 与 `/api/evidence/priorities`（可同一 bundle 命中，报告命中的 bundle 文件名，**不打印 bundle 内容**）。
4. `git diff --numstat -- web/src/app.js app/static/app.js web/chat.html app/templates/chat.html web/src/style.css` → 应为空（0 行改动）；报告 `git diff --stat` 中这 5 个文件的检查结论。
5. 确认 `data/wtt.db` 不存在。

## 验收判据

- node 全 pass；`pnpm build` exit 0；dist 命中两端点；5 个禁改前端文件 diff 全空；`data/wtt.db` 不存在。

## 验证命令

```powershell
node --test web/tests/source-feedback.test.js web/tests/evidence.test.js web/tests/evidence-search.test.js web/tests/walks.test.js
```

（构建与扫描在 Temp 目录留脚本与日志。）

## 体量估计

约 8 分钟。

## 回报格式

结论（node 数、build 退出码、dist 命中文件名、禁改 diff 空确认） → 证据路径 → 下一步建议。禁止只读一句就结束。
