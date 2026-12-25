# Dispatch D22：T024 Node 测试 + 前端构建 + dist 核对（只读源码）

- **状态**：已批准（2026-12-25「批准全部」）
- **覆盖 tasks.md**：T024
- **前置**：R3 通过。
- **目标**：跑 node 三文件测试、`pnpm build`，确认 dist 产物含两新端点字符串、app.js diff 仅 2 处 1 行事件派发。

## 写域

- **只读源码**（`web/dist` 为 gitignore 构建产物，允许重建）；日志写 `C:/Users/mengzhe/AppData/Local/Temp/opencode/source-search-polish-node/`；不改源码；不 `git add/commit/push`；零真实网络/LLM；不碰 `.env`。

## 执行

1. `node --test web/tests/evidence-search.test.js web/tests/evidence.test.js web/tests/walks.test.js`（记录 pass/fail 数）。
2. `Push-Location web; pnpm build; Pop-Location`（记录退出码；若失败原样回报）。
3. 用 python 扫描 `web/dist` 产物 JS（列出 dist 资产文件名）确认含 `/api/evidence/search` 与 `/api/evidence/online-import` 字符串（不打印 bundle 全文）。
4. `git diff --numstat -- web/src/app.js app/static/app.js`（应各 `1 0` 或仅 1 行新增）与 `git diff -- web/src/app.js app/static/app.js`（确认新增行仅 `wtt:chat-result` 事件派发且不含 `source-evidence-panel`）。
5. 确认 `data/wtt.db` 不存在。

## 验收判据

- node 三文件全过；`pnpm build` exit 0；dist 含两端点字符串；app.js 每份仅 1 行新增且为事件派发；`data/wtt.db` 不存在。

## 验证命令

```powershell
node --test web/tests/evidence-search.test.js web/tests/evidence.test.js web/tests/walks.test.js
```

## 体量估计

约 8 分钟。

## 回报格式

结论（node 数、build 退出码、dist 文件与命中、app.js numstat） → 证据路径 → 下一步建议。禁止只读一句就结束。
