# Dispatch D13：T015 前端「来源与交叉验证」4 个静态文件实现

- **状态**：已批准（人于 2026-12-25「批准全部」）
- **覆盖 tasks.md**：T015
- **前置**：D07 `web/tests/evidence.test.js` 已写；契约 K6 冻结。
- **目标**：编写 `web/src/evidence.js`、`app/static/evidence.js`（行为一致双版本）与两份 CSS，使 node 纯函数测试全绿并支持浏览器自挂载渲染。

## 必读输入（只读）

- `specs/007-source-evidence/contracts/evidence-contracts.md`（K4、K6 全部细节）
- `tests` 旁对应 `web/tests/evidence.test.js`（逐条读它的精确断言，如 `safeUrl` 大小写混写、`renderDimensionGroup` 双标签/空态文案等）
- `web/src/known-info.js`（模块写法参考，**不改它**；本任务**不改 `app.js`**）

## 写域（只允许新建以下 4 个文件）

1. `web/src/evidence.js`（ES module）
2. `app/static/evidence.js`（非 module IIFE 普通脚本）
3. `web/src/evidence.css`
4. `app/static/evidence.css`（可与 `web/src/evidence.css` 同内容）

禁止改 `chat.html`（由并行 D14 负责）、`app.js`、`style.css` 或任何其他文件；不 `git add/commit/push`；零外部依赖。

## JS 实现要求（严格对齐契约 K6 与测试断言）

- 导出函数（`web/src/evidence.js` 用 `export function ...`）：
  - `escapeHtml(value)`：`null`/`undefined` → `""`，其余 `String(value)` 后先替换 `&` → `&amp;`，再 `<` `>` `"` `'`（`'` 可转 `&#39;` 或 `&#x27;`）。
  - `safeUrl(url, isDemo)`：`typeof url !== "string"` → `""`；`s = url.trim()`；空串 → `""`；含空白/控制字符 → `""`；小写开头为 `http://` 或 `https://` → 返回 `s`；其余一律返回 `""`（`demo://` 也不返回链接 URL，防止跳非 http 链接）。注意 `JavaScript:` 大小写混写因转小写后以 `javascript:` 开头不匹配 `http` → 安全拦截。
  - `statusLabel(status)`：5 状态中文映射（与 `STATUS_LABELS` 一致），未知状态回退 `String(status || "")`。
  - `statusBadgeClass(status)`：返回 `ev-` + 安全 status 字符串（仅允许 `[a-z_]` 字符，防 class 注入）。
  - `renderCitation(citation)`：返回 HTML 字符串；所有文本字段（`source_name`、`evidence_time`、`source_ref`、`summary`、`value_label` 等）一律经 `escapeHtml`；包含来源名、`evidence_time`、`value_label`（`value_label` 存在就显示，同时也可显示 `summary`）、`credibility` 标签或中文等级字（如「可信度：高」或含「高」）；若 `citation.is_demo === true` 输出 `<span class="ev-demo-badge">演示</span>`；`safeUrl(citation.source_url, citation.is_demo)` 非空 → 输出 `<a href="${escapeHtml(u)}" target="_blank" rel="noopener noreferrer">出处链接</a>`，否则若 `source_ref` 非空 → 输出转义后的 `source_ref` 文本（不输出空 href 或 `javascript:`）。
  - `renderDimensionGroup(group)`：返回 HTML 字符串；包含 `dimension_label`（转义）、主状态徽章（`statusLabel(group.status)` 与 `statusBadgeClass`）；若 `group.objective` 与 `group.subjective` 的 `status` 均 `!== "empty"`（两者都存在）→ 额外渲染含 `客观口径：` + `objective.status_label` 和 `主观口径：` + `subjective.status_label` 的两个子标签（因此主观分歧在主状态为客观时依然可见文字「主观观点分歧」）；若 `group.demo_only` 为 true → 输出含「演示」提示的标记（如 `<div class="ev-demo-note">仅演示数据</div>`）；遍历 `group.citations || []` **全量**调用 `renderCitation` 拼接（不 `.slice()` 截断，使测试里 3 条/多条全出现）；当 `group.status === "empty"` 或 `citations` 为空且状态为 empty → 输出含「暂无来源记录」的明确空态文字。
- 浏览器自挂载与面板交互（`web/src/evidence.js` 与 `app/static/evidence.js` 都有）：
  - 仅当 `typeof document !== "undefined"` 且 `typeof window !== "undefined"` 时执行初始化（用 IIFE/顶层函数包住，Node import 时因 `document` undefined 完全不执行 DOM/fetch 代码！）。
  - 找 `document.getElementById('source-evidence-panel')`：找不到就直接返回，不报错。
  - 找到则调用 `fetch('/api/evidence?limit=200', { method: 'GET', credentials: 'include' })`（代码里含字面字符串 `/api/evidence` 以便静态契约测试断言）；渲染顶部一个简单筛选输入框（`<input ... placeholder="按城市或景点名筛选来源">`，纯前端本地 filter 重新渲染过滤后的 `groups`）+ 各组 `renderDimensionGroup` 结果；`groups` 为空时面板显示「暂无来源记录」；fetch 非 2xx 或网络异常 → 在面板内显示可读错误提示（文本经转义，不抛未捕获 promise rejection，用 `.catch(...)` 兜住）。
  - `app/static/evidence.js` 内部实现同样的纯函数（包在 IIFE 里避免污染全局，非 module 语法兼容普通 `<script>`；确保文件含 `/api/evidence` 字样与 `escapeHtml`、`safeUrl`、`renderDimensionGroup` 标识符——`tests/test_evidence_frontend.py` 的 `static_assets` 组会检查 `web/src/evidence.js` 含 `export` 及上述名字，两份 JS 保持同名实现即可）。
- 两份 CSS：定义 `.evidence-block`、`.ev-badge`、`.ev-consistent`、`.ev-conflicting`、`.ev-divergent_opinion`、`.ev-single_source`、`.ev-empty`、`.ev-demo-badge`、`.ev-citation` 等样式（清爽紧凑，不覆盖全局样式）。

## 可机检验收判据

- `node --test web/tests/evidence.test.js` 全绿（0 fail）。
- `node --check app/static/evidence.js` 退出码 0（普通 script 语法无 `export` 报错）；`web/src/evidence.js` 能被 node ESM 正常 import（已由测试证明）。
- 4 个目标文件存在且非空；未改 `chat.html`/`app.js`/`style.css`。

## 验证命令

```powershell
node --test web/tests/evidence.test.js
node --check app/static/evidence.js
```

## 体量估计

约 12 分钟：两份同源 JS + 两份小 CSS（4 个同属前端静态模块文件）+ 一条 node 测试命令。

## 回报格式

结论（node 测试通过数与语法检查） → 证据路径（4 个文件路径 + 测试输出） → 下一步建议。
