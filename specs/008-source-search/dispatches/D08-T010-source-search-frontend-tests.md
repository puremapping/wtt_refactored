# Dispatch D08：T010 前端静态契约测试先行（`tests/test_source_search_frontend.py`）

- **状态**：已批准（2026-12-25「批准全部」）
- **覆盖 tasks.md**：T010（US2 前端静态测试先行）
- **目标**：只写 `tests/test_source_search_frontend.py`，静态断言双路径 JS 标识符与端点、`app.js` 不含 `source-evidence-panel`、不改 `chat.html`/`style.css`/7 入口；跑出干净红灯。

## 必读（只读）

- `specs/008-source-search/contracts/evidence-search-contracts.md` K6、K7
- `specs/008-source-search/quickstart.md`
- 现有 `tests/test_evidence_frontend.py`（静态断言风格，如 `test_html_wiring_app_js_untouched_and_no_extra_panel_in_app`）
- `web/src/evidence.js`、`app/static/evidence.js`、`web/src/app.js`、`app/static/app.js`、`web/chat.html`、`app/templates/chat.html`、`web/src/style.css`

## 写域（只允许新建 1 个文件）

- `tests/test_source_search_frontend.py`

禁止改 `web/`、`app/` 或其他测试；不 `git add/commit/push`；零网络/LLM；`data/wtt.db` 不得出现。

## 断言内容（读文件文本，不 import 前端）

1. 两份 `evidence.js`（`web/src/evidence.js`、`app/static/evidence.js`）均含：`/api/evidence/search`、`/api/evidence/online-import`、`credibilityLabel`、`renderOnlineCitation`、`renderOnlineResults`。
2. `web/src/evidence.js` 含 `export` 这些函数名（如 `export function credibilityLabel` 或 `export {` 包含）。
3. 两份 `app.js` 不含 `source-evidence-panel`（保持 007 契约）。
4. `web/chat.html` 与 `app/templates/chat.html`、`web/src/style.css` 不含 008 新增标识（如 `ev-online-`、`联网查最新来源`），且 7 个入口文件名仍在（`web/index.html`、`web/chat.html`、`web/walks.html` 等按现有目录实际核对；若目录不同按真实文件断言）。
5. 不新增页面入口文件：`web/*.html` 集合与预期一致（或按现有测试的入口清单写法）。

## 验收判据

- `pytest tests/test_source_search_frontend.py -o addopts="" -q` collect 成功、当前全 failed（标识符缺失断言失败）、0 collection error；`data/wtt.db` 不存在；只新增 1 文件。

## 验证命令

```powershell
.venv/Scripts/python.exe -m pytest tests/test_source_search_frontend.py -o addopts="" -q
```

## 体量估计

约 6 分钟：单测试文件。

## 回报格式

结论（收集数/failed 数/失败原因） → 证据路径 → 下一步建议。禁止只读一句就结束。
