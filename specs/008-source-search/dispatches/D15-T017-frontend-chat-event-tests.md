# Dispatch D15：T017 前端静态契约追加 `wtt:chat-result` 断言（US4）

- **状态**：已批准（2026-12-25「批准全部」）
- **覆盖 tasks.md**：T017
- **前置**：D08/D10 完成（`tests/test_source_search_frontend.py` 已存在且全绿）。
- **目标**：在 `tests/test_source_search_frontend.py` **末尾追加** `chat_event` 静态断言（不改已有函数），当前 `app.js`/`evidence.js` 尚未含事件 → 预期红灯。

## 必读（只读）

- `specs/008-source-search/contracts/evidence-search-contracts.md` K8.4
- `tests/test_source_search_frontend.py` 现有内容（只追加）
- `web/src/app.js`、`app/static/app.js`、`web/src/evidence.js`、`app/static/evidence.js`

## 写域（只允许 1 个文件）

- `tests/test_source_search_frontend.py`（**仅末尾追加**）

禁止改 `web/`、`app/` 或其他测试；不 `git add/commit/push`；零网络/LLM；`data/wtt.db` 不得出现。

## 追加断言（函数名带 `chat_event` 便于 `-k chat_event`）

- `web/src/app.js` 与 `app/static/app.js` 均含 `wtt:chat-result` 字符串，且**出现次数 == 1**（1 行级 additive 派发）；两份 `app.js` 仍不含 `source-evidence-panel`。
- 两份 `evidence.js` 均含 `wtt:chat-result`（监听）与 `extractChatSearchQuery`。
- 追加后运行：`pytest tests/test_source_search_frontend.py -k chat_event -o addopts="" -q` 预期 failed（当前缺事件/函数），原有用例仍 pass。

## 验收判据

- `pytest tests/test_source_search_frontend.py -k chat_event -o addopts="" -q` collect 成功、failed；不加 `-k` 时原有用例仍 pass；只改 1 文件且仅末尾追加。

## 验证命令

```powershell
.venv/Scripts/python.exe -m pytest tests/test_source_search_frontend.py -k chat_event -o addopts="" -q
.venv/Scripts/python.exe -m pytest tests/test_source_search_frontend.py -o addopts="" -q
```

## 体量估计

约 5 分钟：追加静态断言。

## 回报格式

结论 → 证据路径 → 下一步建议。禁止只读一句就结束。
