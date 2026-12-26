# Dispatch P15：T016 前端 `memory-panel` 模块与两份 `me.html` 挂载

- **状态**：人已指令「开始实现，免批派子代理」（2026-12-26）
- **覆盖 tasks.md**：T016
- **前置**：P10（`web/tests/memory-panel.test.js`）与 P11（`tests/test_memory_frontend.py`）测试已落盘（红灯）。与 P14（baseline JSON）并行，写域零重叠。
- **目标**：实现前端 6 个纯函数 + DOM 交互 + 双 CSS，并把「长期记忆」第 5 个 tab 挂载进两份 `me.html`（`me.js` 零改动）。

## 必读（只读）

- `specs/010-memory-candidates/data-model.md` §7.1/§7.2/§7.3；contracts K6
- `web/tests/memory-panel.test.js`（按测试断言对齐纯函数输入输出与属性名）
- `tests/test_memory_frontend.py`（按静态断言对齐精确子串，如 `<section id="pane-longterm" class="pane hidden">`）
- 现有 `web/me.html` 与 `app/templates/me.html`（看 `me.css` link 位置、`settings` tab 按钮位置、`pane-settings` 结束 `</section>` 与外层 `me-content` 结束 `</div>`、`me.js` script 标签位置）、`web/src/me.js` 第 25–37 行（确认通用 `.me-tab` 切 pane 机制）

## 写域（只允许 6 个文件）

新建 4 个：
- `web/src/memory-panel.js`（ESM）
- `web/src/memory-panel.css`
- `app/static/memory-panel.js`（经典 IIFE 脚本，不用 `export`）
- `app/static/memory-panel.css`（与 Vite 版 CSS 内容一致）

修改 2 个（各加规定 4 处，其余行一字不动）：
- `web/me.html`
- `app/templates/me.html`

**严禁改**：`web/src/me.js`、`app/static/me.js`、`web/src/me.css`、`app/static/me.css`、`style.css`、两份 `app.js`、两份 `chat.html`、后端任何文件、测试文件。不 `git add/commit/push`；零网络/LLM（Node 测试不发 fetch）；不碰 `.env`。

## 实现要点

### 1. 6 个纯函数（规则严格按 `web/tests/memory-panel.test.js` 与 data-model §7.1）

- `escapeHtml(value)`：单次 replace 先 `&` 再 `< > " '`（用 `String` 转换；`null`/`undefined` → `''`），保证不重复转义。
- `memoryFieldLabel(field)`：映射 `pace` 节奏偏好、`companions` 常用同伴、`interests` 兴趣点、`avoid` 避免项；未知字段返回 `String(field || '')`（非空字符串回退：若为空给 `'偏好'` 或原字符串，按测试期望）。
- `formatProvenance(item, isMemory)`：**返回纯文本（未转义）**，含来源会话 id（`isMemory` 或 item 有 `source_session_id` 时用 `source_session_id`，否则用 `session_id`）与时间（`updated_at || created_at`）及非空 `evidence`，例如 `'来自会话 ses_abc · 2026-12-26T10:00:00 · 依据：我想松散'`；`item` 为空对象时不报错返回 `'来源未知'`。
- `renderMemoryItem(item)`：用 `escapeHtml` 转义每个动态字段，返回 `<div class="ltm-item">...</div>` 含 `field_label || memoryFieldLabel(field)`、`value_text || String(value)`、来源文本（调用 `escapeHtml(formatProvenance(item, true))`）以及按钮 `<button type="button" data-mem-edit="1" data-mem-id="...">编辑</button>` 和 `<button type="button" data-mem-del="1" data-mem-id="...">删除</button>`；在该 item 容器旁再放一个编辑输入框 `<input type="text" class="ltm-edit-input" data-mem-input="..." value="<转义后的当前文本>" maxlength="200">`（方便编辑按钮读取）。
- `renderCandidateItem(item)`：`item.kind === 'update'` 时含文本「更新偏好」（可在 `<span class="ltm-kind">更新偏好</span>` 中）；否则**不含**「更新偏好」字样；含 `field_label`、`value_text`、来源（`escapeHtml(formatProvenance(item, false))`）、一个预填值文本的 `<input type="text" class="ltm-cand-input" value="...">` 以及 `<button type="button" data-cand-act="confirm" data-cand-id="...">记住</button>`、`<button type="button" data-cand-act="reject" data-cand-id="...">不用了</button>`；空 `evidence` 时来源不含 `undefined`/`null` 字样。
- `parseMemoryInputValue(field, text)`：列表字段（`interests`/`avoid`）→ `String(text ?? '').split(/[,，、]/)` 逐项 trim 并过滤空项返回 list；标量 → `String(text ?? '').trim()`。

### 2. 模块加载零副作用与浏览器 DOM 挂载

- `web/src/memory-panel.js`：**顶层只定义纯函数**，`fetch`/`document` 全部包在 `if (typeof document !== 'undefined') { ... }` 内部（Node 测试 stub 了 `globalThis.fetch` 并断言模块 import 时 `fetchCalls === 0`）。
- `app/static/memory-panel.js`：经典 IIFE `(function(){ ... })();` 内部定义同名函数与 DOM 挂载（若 `typeof document === 'undefined'` 直接 return），两个文件逻辑保持一致。

### 3. 浏览器交互（DOM 挂载内部）

- 只在 `#pane-longterm` 存在时执行（`document.getElementById('pane-longterm')`）。复用现有 `me.html` 里 `.me-tab` 的通用切换：我们的按钮在 HTML 里是 `<button class="me-tab" data-pane="longterm">长期记忆</button>`，`me.js` 的 `btn.onclick` 会先处理显隐；我们额外 `btn.addEventListener('click', ...)` 在点击时调 `refreshAll()` 加载数据（注意 `me.js` 设置的是 `.onclick` 属性，与 `addEventListener` 互不覆盖，都会执行）。
- `api` 封装：`fetch(url, { credentials: 'include', ... })` 带 JSON header（有 body 时）；401 时把「请先登录」显示到 `#ltm-msg` 并清空列表；其他非 2xx 读取响应 JSON 的 `detail` 显示到 `#ltm-msg`。
- `refreshAll()`：并行拉 `GET /api/memories` 与 `GET /api/memories/candidates` → 分别填充 `#ltm-list`（`items.map(renderMemoryItem).join('')`）与 `#ltm-candidates`（`items.map(renderCandidateItem).join('')`）；空数组时显示友好空态文案（如「暂无」）。
- 「从会话提取偏好候选」`#ltm-btn-extract` 点击：读 `#ltm-session-input` 的 value.trim()，**若为空**：`#ltm-msg` 显示「请先输入会话 ID」且**不发请求**；非空则 `POST /api/memories/candidates` JSON `{session_id}` → 成功后用返回的 `items` 更新 `#ltm-candidates` 并调 `refreshAll()`（或直接用返回结果渲染候选区再刷记忆区）；错误把 `detail` 显示到 `#ltm-msg`。
- `#ltm-btn-refresh` 点击调 `refreshAll()`。
- 事件委托挂在 `#pane-longterm`（用一个模块级 flag 确保只绑一次）：
  - 点击 `[data-cand-act]`：从按钮的 `data-cand-id` 取 cid、所在 `.ltm-cand` 容器找候选对象或 field 属性（在 `renderCandidateItem` 根 div 上加 `data-field="${escapeHtml(item.field)}"` 方便读字段）与 `.ltm-cand-input` 的当前文本：若按钮是 `confirm` 且输入框文本与初始文本不同（或简单约定：若输入框值存在则传编辑值——**更简单且符合测试期望**：读取该候选原值 `value_text` 比较，若输入框 trim 文本 !== 原 `value_text` 则附带 `value: parseMemoryInputValue(field, text)`，否则发 `{action:'confirm'}` 不带 `value`）；`reject` 发 `{action:'reject'}`；POST `/api/memories/candidates/` + encodeURIComponent(cid) → 成功后 `refreshAll()`。
  - 点击 `[data-mem-edit]`：取 `data-mem-id` 与同行 `.ltm-edit-input` 文本、`data-field` → `PUT /api/memories/` + encodeURIComponent(mid) body `{value: parseMemoryInputValue(field, text)}` → `refreshAll()`。
  - 点击 `[data-mem-del]`：`DELETE /api/memories/` + encodeURIComponent(mid) → `refreshAll()`。
  - 点击 `#ltm-btn-clear-all`：`DELETE /api/memories` → `refreshAll()`。

### 4. CSS

`web/src/memory-panel.css` 与 `app/static/memory-panel.css` 写相同样式（`.ltm-card`、`.ltm-extract`、`.ltm-item`、`.ltm-cand`、`.ltm-edit-input`、`.ltm-cand-input`、`.ltm-kind`、`.ltm-clear-row` 等，简洁卡片/间距/按钮间距即可）。

### 5. 两份 `me.html` 各加 4 处（严格按测试断言的子串）

- `<head>` 在 `me.css` link 后一行：
  - Vite：`  <link rel="stylesheet" href="/src/memory-panel.css">`
  - 模板：`  <link rel="stylesheet" href="/static/memory-panel.css?v={{ ASSET_V }}">`
- `.me-tabs` 内在 `settings` 按钮后一行：`<button class="me-tab" data-pane="longterm">长期记忆</button>`（无 `active`）。
- `pane-settings` 结束 `</section>` 后插入 `<section id="pane-longterm" class="pane hidden">`（**属性顺序严格 `id` 在前、`class="pane hidden"` 在后**，内部含 `id="ltm-session-input"`、`id="ltm-btn-extract"`、`id="ltm-msg"`、`id="ltm-candidates"`、`id="ltm-list"`、`id="ltm-btn-clear-all"` 以及刷新按钮 `id="ltm-btn-refresh"`，节点 ID 带双引号精确匹配测试）。
- 末尾在 `me.js` 的 `<script>` 行后一行加：
  - Vite：`<script type="module" src="/src/memory-panel.js"></script>`
  - 模板：`<script src="/static/memory-panel.js?v={{ ASSET_V }}"></script>`（不带 `type="module"`，普通 script）。

## 验收判据

- `node --check web/src/memory-panel.js` 与 `node --check app/static/memory-panel.js` exit 0。
- `node --test web/tests/memory-panel.test.js` **全 pass（0 fail）**；`node --test web/tests/evidence.test.js` 不受影响。
- `pytest tests/test_memory_frontend.py tests/test_frontend_contract.py -o addopts="" -q` **全绿**。
- 两份 `me.html` 除新增 4 处外其余行未改；7 个前端禁改文件（`me.js`×2、`me.css`×2、`style.css`、`app.js`×2）diff 为空；`data/wtt.db` 不存在。

## 验证命令

```powershell
node --check web/src/memory-panel.js
node --test web/tests/memory-panel.test.js
.venv/Scripts/python.exe -m pytest tests/test_memory_frontend.py tests/test_frontend_contract.py -o addopts="" -q
```

## 体量估计

约 14 分钟：6 前端文件 + node/pytest 两条前端验证链。

## 回报格式

结论（node pass 数、pytest passed 数、禁改文件 diff 空确认） → 证据路径 → 下一步建议。禁止只读一句就结束。
