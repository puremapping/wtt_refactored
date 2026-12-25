# Dispatch D19：T021 前端事件联动（`evidence.js`×2 监听 + `app.js`×2 仅 1 行）（US4）

- **状态**：已批准（2026-12-25「批准全部」）
- **覆盖 tasks.md**：T021
- **前置**：D14（node 测试追加红灯）、D15（静态测试追加红灯）已落盘；D18 已完成。
- **目标**：`web/src/evidence.js` 与 `app/static/evidence.js` 追加 `extractChatSearchQuery` 与 `wtt:chat-result` 监听；`web/src/app.js` 与 `app/static/app.js` 各加**仅 1 行**事件派发。使 node 测试与静态 `chat_event` 测试全绿。

## 必读（只读）

- `specs/008-source-search/contracts/evidence-search-contracts.md` K8.4
- `web/tests/evidence-search.test.js`（含 D14 追加的 `extractChatSearchQuery` 用例）
- `tests/test_source_search_frontend.py`（含 D15 追加的 `chat_event` 断言）
- 现有 `web/src/evidence.js`、`app/static/evidence.js`、`web/src/app.js`、`app/static/app.js`（找到收到 `/api/chat` 响应对象的 `d` 变量处）

## 写域（只允许 4 个文件）

- `web/src/evidence.js`、`app/static/evidence.js`
- `web/src/app.js`、`app/static/app.js`（**仅各加 1 行**，不改任何其他行）

禁止改 `chat.html`/`style.css`/后端/测试；不 `git add/commit/push`；零网络（测试不发起请求）；不碰 `.env`。

## 实现要点

- `evidence.js`（双路径同名）：
  - 导出/定义 `extractChatSearchQuery(detail)`：`detail?.tool_calls` 中找 `name === 'web_search'` 且 `args?.query` 为 string 且 strip 非空的第一个 → 返回其 query；否则 `""`。
  - 挂载后 `window.addEventListener('wtt:chat-result', (e) => {...})`：`extractChatSearchQuery(e.detail)` 非空 → 填查询输入框并调用 `GET /api/evidence/search?q=<encodeURIComponent(query)>`（复用 D10 的搜索/渲染逻辑），展示结果与保存入口；**不自动保存**；若面板尚未挂载则忽略/挂载时补听（避免重复监听）。
- `app.js`（两份）：在 `/api/chat` 响应 JSON 对象（现有变量 `d` 或实际变量名）处加 **1 行**：
  `window.dispatchEvent(new CustomEvent('wtt:chat-result', { detail: d }));`
  - 该行不得含 `source-evidence-panel` 字样；`wtt:chat-result` 在每份文件出现次数必须 == 1。
  - 不改渲染/流程/其他逻辑。

## 验收判据

- `node --test web/tests/evidence-search.test.js` 全 pass。
- `pytest tests/test_source_search_frontend.py -o addopts="" -q` 全绿（含 `chat_event`）。
- `pytest tests/test_evidence_frontend.py -o addopts="" -q` 仍全绿。
- `git diff --numstat -- web/src/app.js app/static/app.js` 各为 `1 0`（或仅 1 行新增，0 删除）。

## 验证命令

```powershell
node --test web/tests/evidence-search.test.js
.venv/Scripts/python.exe -m pytest tests/test_source_search_frontend.py tests/test_evidence_frontend.py -o addopts="" -q
git diff --numstat -- web/src/app.js app/static/app.js
```

## 体量估计

约 8 分钟：4 文件小改 + 两条测试链。

## 回报格式

结论（含 app.js numstat） → 证据路径 → 下一步建议。禁止只读一句就结束。
