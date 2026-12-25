# Dispatch D20：T022 前端构建与 Node 测试验证（只读源码）

- **状态**：已批准（人于 2026-12-25「批准全部」）
- **覆盖 tasks.md**：T022（前端构建与 Node 测试部分；契约 pytest 由 D21 负责）
- **目标**：验证 `evidence.test.js` 与 `walks.test.js` 全绿，`pnpm build` 成功生成包含新面板的产物，源码 tracked 无意外变化。

## 写域

- 不修改仓库 tracked 源文件；`web/dist/` 是 `.gitignore` 忽略构建产物，允许生成/更新。
- 日志写到 `C:/Users/mengzhe/AppData/Local/Temp/opencode/evidence-polish-fe/`；不 `git add/commit/push`。
- 并行有其他只读验证任务在跑，不碰其文件；本任务**不要**重复跑全量 pytest（避免与 D19 抢资源），只跑下面的 node 与 build。

## 执行内容

1. 跑 `node --test web/tests/evidence.test.js web/tests/walks.test.js`（一条 node 命令测两文件），记录 tests/pass/fail 与退出码。
2. 在 `web` 目录执行构建：`Push-Location web; pnpm build; Pop-Location`（PowerShell 避免 `cd &&` 问题），记录退出码；确认 `web/dist/chat.html` 生成且包含 `source-evidence-panel` 与构建后的 `evidence` 资源（用 python/node 读 `web/dist/chat.html` 或 assets 里搜 `/api/evidence` 验证面板已打包进产物！这是重要的端到端打包核对）。
3. 核对 `web/src/app.js`、`app/static/app.js`、`web/src/style.css` 的 `git diff` 为空（未改共享源码）。

## 可机检验收判据

- node 两测试文件合计 0 fail；`pnpm build` 退出码 0。
- 构建产物 `web/dist` 中包含来源面板痕迹（`chat.html` 含 `source-evidence-panel` 或对应 bundle 含 `/api/evidence`），证明 Vite 接线真实生效。
- `app.js`/`style.css` 无 diff。

## 验证命令

```powershell
node --test web/tests/evidence.test.js web/tests/walks.test.js
Push-Location web; pnpm build; Pop-Location
```

## 体量估计

约 8 分钟：前端 node 测试 + Vite 构建链（同属前端 Node/Vite 工具链）+ 只读产物检查。

## 回报格式

结论（node pass/fail、build 退出码、dist 中面板核对结果） → 证据路径（日志路径 + `dist` 核对详情） → 下一步建议。
