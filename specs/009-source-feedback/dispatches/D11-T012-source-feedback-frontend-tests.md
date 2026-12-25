# Dispatch D11：T012 前端静态契约测试先行（`tests/test_source_feedback_frontend.py`）

- **状态**：已批准（人于 2026-12-26「批准全部」）
- **覆盖 tasks.md**：T012（US2 前端静态测试先行）
- **目标**：只写 `tests/test_source_feedback_frontend.py`，静态断言双路径 JS 的 009 标识符/端点/header 名与禁改文件边界；跑出干净红灯。

## 必读（只读）

- `specs/009-source-feedback/contracts/evidence-feedback-contracts.md` K6、K7
- `tests/test_source_search_frontend.py`（008 静态测试风格参考，不修改它）
- `web/src/evidence.js`、`app/static/evidence.js` 当前文本

## 写域（只允许新建 1 个文件）

- `tests/test_source_feedback_frontend.py`

禁止改 `web/`、`app/` 或其他测试；不 `git add/commit/push`；零网络/LLM；`data/wtt.db` 不得出现。

## 断言内容（纯读文件文本）

1. 两份 `evidence.js`（`web/src/evidence.js` 与 `app/static/evidence.js`）都包含：
   - 6 个函数名：`sourceKeyFromCitation`、`sortCitationsByWeight`、`preferenceLabel`、`timeBasisLabel`、`onlineTimeLabel`、`renderFeedbackControls`；
   - 端点字符串：`/api/evidence/feedback`、`/api/evidence/feedback/reset`、`/api/evidence/priorities`；
   - 请求头名：`X-Feedback-Anon-Id`（大小写按此字面量断言）；
   - localStorage 键或事件标识：`wtt_feedback_anon_id` 与 `data-fb-action`（渲染/委托标识）。
2. `web/src/evidence.js` 含上述 6 个函数的 `export`（正则如 `export\s+(?:function|const)\s+name\b` 或 `export\s*\{[^}]*\bname\b`）。
3. 禁改面守卫（这些守卫当前本就成立；为拿到全红灯可把每条守卫和一条「双路径 JS 应含对应 009 标识」的正向断言合在同一测试函数里——沿用 008 T010 的做法并在文件注释说明）：
   - 两份 `app.js` 文本不含 `ev-fb-`、不含 `/api/evidence/feedback`，且仍不含 `source-evidence-panel`（007 契约不破）；
   - `web/chat.html`、`app/templates/chat.html`、`web/src/style.css` 不含 `ev-fb-` 与 `/api/evidence/feedback`；
   - `web/*.html` 文件集合恰为 `{'index.html','chat.html','me.html','login.html','console.html','console-denied.html','admin.html'}`（先核对目录真实 7 文件再断言）。

## 可机检验收判据

- `pytest tests/test_source_feedback_frontend.py --collect-only -o addopts="" -q` collect 0 error；当前运行 `passed==0`、`failed>0`；`data/wtt.db` 不存在；只新增 1 文件。

## 验证命令

```powershell
.venv/Scripts/python.exe -m pytest tests/test_source_feedback_frontend.py -o addopts="" -q
```

## 体量估计

约 5 分钟：单静态测试文件 + 1 条 pytest。

## 回报格式

结论（收集数/failed 数） → 证据路径 → 下一步建议。禁止只读一句就结束。
