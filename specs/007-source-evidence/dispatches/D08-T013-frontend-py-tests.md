# Dispatch D08：T013 前端 HTML 与静态资源 Python 契约测试先行

- **状态**：已批准（人于 2026-12-25「批准全部」）
- **覆盖 tasks.md**：T013（与 W3a/W3b 并行写域互斥）
- **目标**：编写 `tests/test_evidence_frontend.py`，核对两份 `chat.html` 接线、4 个静态文件与「不改 `app.js`」约束；当前预期失败。

## 必读输入（只读）

- `specs/007-source-evidence/contracts/evidence-contracts.md`（K6 DOM 与资源挂载节、K7 隔离契约）
- `web/chat.html`、`app/templates/chat.html`（现有结构，`known-info` 接线作参考）

## 写域（只允许新建 1 个文件）

- `tests/test_evidence_frontend.py`

禁止修改 `chat.html` 或任何静态文件；不 `git add/commit/push`、零网络。

## 测试分组要求（拆两组测试函数，方便后续 T016 单跑 `-k html_wiring`）

**A 组：`html_wiring`（函数名以 `test_html_wiring_` 开头，只读 HTML 文件，不检查静态文件是否存在，也不 import `app.main`）**
1. `test_html_wiring_vite_chat`：读 `web/chat.html`，断言：
   - 含 `id="source-evidence-panel"`（或 `id='source-evidence-panel'`）且面板标题含「来源与交叉验证」；
   - `<link` 中含 `/src/evidence.css`；
   - 含 `type="module"` 的 `<script` 指向 `/src/evidence.js`（可断言 `src="/src/evidence.js"` 出现在含 `type="module"` 的 script 标签中）；
   - `/src/evidence.js` 与 `/src/known-info.js` 均在 `/src/app.js` 之前或 `/src/evidence.js` 存在即可（不强制已知顺序除不删原引用）；原 `/src/app.js` 与 `/src/known-info.js` 引用仍在。
2. `test_html_wiring_template_chat`：读 `app/templates/chat.html`，断言：
   - 含 `id="source-evidence-panel"` 与「来源与交叉验证」；
   - 含 `/static/evidence.css?v={{ ASSET_V }}`；
   - 含 `<script src="/static/evidence.js?v={{ ASSET_V }}"></script>`（允许标签属性顺序但路径与 `ASSET_V` 都在同一 script 标签内，用正则匹配）；
   - 原 `/static/app.js?v={{ ASSET_V }}` 与 `/static/known-info.js?v={{ ASSET_V }}` 仍在。
3. `test_html_wiring_app_js_untouched_and_no_extra_panel_in_app`：`web/src/app.js` 与 `app/static/app.js` 文本**均不含** `source-evidence-panel`（本包契约约定不改 `app.js`）——此条现在即可通过（作保护断言）。

**B 组：`static_assets`（函数名以 `test_static_assets_` 开头）**
4. `test_static_assets_files_exist`：`web/src/evidence.js`、`app/static/evidence.js`、`web/src/evidence.css`、`app/static/evidence.css` 四个文件都存在且非空。
5. `test_static_assets_js_endpoint_and_exports`：读两份 JS 文本，均含 `/api/evidence`；`web/src/evidence.js` 文本含 `export` 与 `escapeHtml`、`safeUrl`、`renderDimensionGroup`（供 node 纯函数测试导入）。

## 可机检验收判据

- 文件能正常 collect（≥5 个测试函数，0 collection error）。
- 当前运行：`test_html_wiring_app_js_untouched_and_no_extra_panel_in_app` 通过，其余 A/B 组因尚未接线/文件未建而失败（`failed ≥ 4`）。
- 本包只新增本测试文件。

## 验证命令

```powershell
.venv/Scripts/python.exe -m pytest tests/test_evidence_frontend.py -o addopts="" -q
```

## 体量估计

约 6 分钟：1 个静态契约测试文件 + 1 条 pytest 命令；与并行 D06（服务代码）和 D07（node 测试）写域互斥。

## 回报格式

结论（收集数、passed/failed 分布与 `html_wiring` 组可独立运行的确认） → 证据路径 → 下一步建议。
