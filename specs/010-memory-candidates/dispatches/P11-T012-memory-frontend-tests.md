# Dispatch P11：T012 前端静态契约测试先行（`tests/test_memory_frontend.py`）

- **状态**：人已指令「开始实现，免批派子代理」（2026-12-26）
- **覆盖 tasks.md**：T012（US2 前端静态测试先行，与 R1 流水线并行）
- **目标**：只写 `tests/test_memory_frontend.py`，静态核对两份 `me.html` 的固定节点/引用顺序与 4 个新前端文件、禁改守卫；跑出干净红灯。

## 必读（只读）

- `specs/010-memory-candidates/data-model.md` §7.2；contracts K6
- `tests/test_source_feedback_frontend.py`（静态测试风格参考，不修改它）
- `web/me.html` 与 `app/templates/me.html` 现有内容（记录 `me.js` script 标签精确写法：Vite `<script type="module" src="/src/me.js"></script>`；模板 `<script src="/static/me.js?v={{ ASSET_V }}"></script>`）

## 写域（只允许新建 1 个文件）

- `tests/test_memory_frontend.py`

禁止改 `web/`、`app/` 或其他测试；不 `git add/commit/push`；零网络/LLM；`data/wtt.db` 不得出现。

## 测试内容（≥6 个测试函数；守卫与正向断言合并确保当前全 failed）

1. 两份 `me.html` 均含：`data-pane="longterm"`、`id="pane-longterm"` 且该 section 含 `class="pane hidden"`（可用正则匹配 `<section[^>]*id="pane-longterm"[^>]*class="pane hidden"[^>]*>` 或两属性都存在 + 该标签内同时含两个属性——写稳健正则 `<section\b[^>]*\bclass="pane hidden"[^>]*\bid="pane-longterm"` 或直接断言 `'id="pane-longterm"' in html` 并断言 `'id="pane-longterm" class="pane hidden"' in html` **注意：HTML 标签属性顺序按 data-model 规定模板固定为 `<section id="pane-longterm" class="pane hidden">`，实现也严格按这个顺序写，因此直接断言精确子串 `id="pane-longterm" class="pane hidden"` 最稳**）。
2. 两份 `me.html` 均含固定节点 ID（双引号属性）：`id="ltm-candidates"`、`id="ltm-list"`、`id="ltm-session-input"`、`id="ltm-btn-extract"`、`id="ltm-btn-clear-all"`、`id="ltm-msg"`。
3. 两份 `me.html` 均含 `memory-panel.css` 与 `memory-panel.js` 引用；且 `html.index("memory-panel.js") > html.index("me.js")`（`memory-panel.js` script 在 `me.js` 后；注意 `memory-panel.js` 字符串也包含 `"me.js"`? 不，包含 `"panel.js"` 不含 `me.js`，但 `"/src/me.js"` 精确搜更稳：分别搜 `"/src/me.js"`（Vite）或 `"/static/me.js"`（模板）与 `"memory-panel.js"` 比 index，并断言模板版 `memory-panel.css`/`memory-panel.js` 带 `?v={{ ASSET_V }}`）。注意 `<link href="/src/memory-panel.css">` 不含 `.js` 不干扰。
4. 4 个新前端文件存在且非空：`web/src/memory-panel.js`、`web/src/memory-panel.css`、`app/static/memory-panel.js`、`app/static/memory-panel.css`；`web/src/memory-panel.js` 对 6 个函数名（`escapeHtml` 等）含 `export`（正则 `export\s+(?:function|const)\s+name` 或 `export\s*\{[^}]*name`）；两份 `memory-panel.js` 含 `/api/memories`；两份 CSS 含 `.ltm-`。
5. 静态守卫与正向合并（同文件其他正向失败即可，但这些守卫本身当前成立，可与正向断言放同用例或单独放并确保整体文件非全 pass 即可——直接单独写守卫用例允许它们 pass，只要实现前整个文件有 failed；**推荐分开写守卫**，让断言语义清晰，验收允许守卫 pass + 正向 failed）：
   - `web/src/me.js`、`app/static/me.js`、`web/src/me.css`、`app/static/me.css` 不含 `memory-panel` 与 `ltm-`；两份 `app.js` 不含 `memory-panel`；`web/src/style.css` 不含 `.ltm-`；
   - `web/*.html` 集合恰为原 7 个入口文件名（`index.html, chat.html, me.html, login.html, console.html, console-denied.html, admin.html`）。
6. 断言真实 `data/wtt.db` 不存在。

## 验收判据

- `--collect-only` 0 error；当前运行 `failed >= 5`、记录实际 passed/failed（正向全 failed、守卫 pass 正常）；`data/wtt.db` 不存在；只新增 1 文件。

## 验证命令

```powershell
.venv/Scripts/python.exe -m pytest tests/test_memory_frontend.py -o addopts="" -q
```

## 体量估计

约 5 分钟：单静态测试文件。

## 回报格式

结论（passed/failed 数，区分正向失败与守卫通过） → 证据路径 → 下一步建议。禁止只读一句就结束。
