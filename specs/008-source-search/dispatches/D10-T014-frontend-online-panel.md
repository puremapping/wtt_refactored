# Dispatch D10：T014 前端联网区（双路径 `evidence.js/css`）（US2）

- **状态**：已批准（2026-12-25「批准全部」）
- **覆盖 tasks.md**：T014
- **前置**：D07（node 测试红灯）与 D08（静态测试红灯）已落盘。
- **目标**：在 `web/src/evidence.js` 与 `app/static/evidence.js` 追加 `credibilityLabel`/`renderOnlineCitation`/`renderOnlineResults` 与「联网查最新来源」子区，`evidence.css` 两份追加样式；使 node 测试与前端静态测试全绿。

## 必读（只读）

- `specs/008-source-search/data-model.md` §2、§5.2、§8
- `specs/008-source-search/contracts/evidence-search-contracts.md` K6
- `web/tests/evidence-search.test.js`（T009 断言）、`tests/test_source_search_frontend.py`（T010 断言）
- 现有 `web/src/evidence.js`、`web/src/evidence.css`、`app/static/evidence.js`、`app/static/evidence.css`（保持现有 007 面板逻辑与导出不变，只追加）

## 写域（只允许 4 个文件）

- `web/src/evidence.js`、`web/src/evidence.css`、`app/static/evidence.js`、`app/static/evidence.css`

禁止改 `app.js`、`chat.html`、`style.css`、7 入口、后端、测试；不 `git add/commit/push`；零真实网络（测试不发起请求）；不碰 `.env`。

## 实现要点

- 导出/定义（双路径同名实现）：
  - `credibilityLabel(c)`：high→「高可信」、medium→「中可信」、low→「低可信」、未知回退（按 data-model §8）。
  - `renderOnlineCitation(c)`：标题、`site_name`、`retrieved_at`、`published_date`（有则显示）、`snippet`、`rule_matches` 中文标签、可信度与 `credibility_reason`；全部动态文本 `escapeHtml`；链接仅 `safeUrl` 放行并带 `rel="noopener noreferrer"`。
  - `renderOnlineResults(resp)`：`from_cache` → 「缓存结果」+ 检索时间；`ok:false` → `degraded.message`；空 citations → 「本次未搜到相关公开来源」；正常渲染全部 citations。
- 在现有 `#source-evidence-panel` 顶部自挂载「联网查最新来源」子区：query/city/name 输入、强制刷新 checkbox、联网搜索/保存按钮、状态与结果区；**不自动搜索**。
  - 搜索：`GET /api/evidence/search?q=...&max_results=...&refresh=1`（encodeURIComponent）→ `renderOnlineResults`。
  - 保存：city/name 空时前端提示不发送；否则把 citations 映射为 6 个输入键 + city/name POST `/api/evidence/online-import`（`Content-Type: application/json`），成功后重新 `GET /api/evidence?limit=200` 刷新交叉验证区并显示导入摘要。
- `evidence.css` 追加 `.ev-online-*` 样式（不改既有样式）。
- 静态测试要求：两份 JS 均含 `/api/evidence/search`、`/api/evidence/online-import`、`credibilityLabel`、`renderOnlineCitation`、`renderOnlineResults`；`web/src/evidence.js` 用 `export`。

## 验收判据

- `node --test web/tests/evidence-search.test.js` 全 pass（0 fail）。
- `pytest tests/test_source_search_frontend.py -o addopts="" -q` 全绿。
- `pytest tests/test_evidence_frontend.py -o addopts="" -q` 仍全绿。
- 只改 4 文件；`web/src/app.js`/`app/static/app.js` 未改。

## 验证命令

```powershell
node --test web/tests/evidence-search.test.js
.venv/Scripts/python.exe -m pytest tests/test_source_search_frontend.py tests/test_evidence_frontend.py -o addopts="" -q
```

## 体量估计

约 12 分钟：双路径 JS/CSS 追加 + 两条测试链。

## 回报格式

结论 → 证据路径 → 下一步建议。禁止只读一句就结束。
