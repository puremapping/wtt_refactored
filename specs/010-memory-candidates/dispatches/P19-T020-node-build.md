# Dispatch P19：T020 Node 测试 + 构建 + 7 个禁改文件 SHA256 核对（只读源码）

- **状态**：人已指令「开始实现，免批派子代理」（2026-12-26）
- **覆盖 tasks.md**：T020
- **前置**：R3 通过（与 P18/P20 并行，只读源码）。
- **目标**：node 测试全过、`pnpm build` 成功、dist me 产物含新端点与 7 入口 HTML 齐全，并核对 7 个禁改前端文件 SHA256 未变。

## 写域

- **只读源码**（`web/dist` 为 gitignore 构建产物，允许重建）；日志写 `[LOCAL_TMP]/opencode/memory-polish-node/`；不改源码；不 `git add/commit/push`；零网络/LLM；不碰 `.env`；用 `.venv/Scripts/python.exe` 执行 Python（不要用系统 `python` 占位）。

## 执行

1. `node --test web/tests/memory-panel.test.js web/tests/evidence.test.js web/tests/source-feedback.test.js web/tests/evidence-search.test.js web/tests/walks.test.js` → 记录总 tests/pass/fail（预期全 pass）与 `memory-panel.test.js` 单文件 test 数。
2. `Push-Location web; pnpm build; Pop-Location` → 记录退出码与耗时。
3. Python 扫描 `web/dist` 产物 `.js` 文件确认含 `/api/memories` 与 `/api/memories/candidates` 字符串（列出命中的 bundle 文件名，**不打印 bundle 内容**）；并断言 `web/dist` 下 7 个入口 HTML（`index.html`、`chat.html`、`me.html`、`login.html`、`console.html`、`console-denied.html`、`admin.html`）全部存在；额外检查构建后的 `me.html`（或 me 入口 HTML）里包含 `pane-longterm` 与 `memory-panel`（或打包后对应 chunk 引用）。
4. 计算当前 7 个禁改前端文件的 SHA256：`web/src/me.js`、`app/static/me.js`、`web/src/me.css`、`app/static/me.css`、`web/src/style.css`、`web/src/app.js`、`app/static/app.js`——同时核对 `git diff --numstat` 对这 7 个文件（以及两份 `chat.html`）输出为空（0 行改动）；并把 7 个当前 SHA256 列在回报里（orchestrator 会与 P01 基线快照 SHA256 逐一比对确认完全相等）。
5. 确认 `data/wtt.db` 不存在。

## 验收判据

- node 全 pass；build exit 0；dist 命中 `/api/memories` 与 `/api/memories/candidates` 且 7 入口 HTML 齐全；7 个禁改文件 git diff 全空；`data/wtt.db` 不存在。

## 验证命令

```powershell
node --test web/tests/memory-panel.test.js web/tests/evidence.test.js web/tests/source-feedback.test.js web/tests/evidence-search.test.js web/tests/walks.test.js
```

## 体量估计

约 8 分钟。

## 回报格式

结论（node 数、build 退出码、dist 命中与 7 HTML、7 个 SHA256 列表） → 证据路径 → 下一步建议。禁止只读一句就结束。
