# Dispatch D16：T018 对话搜索预算辅助（`web_search.py` 末尾追加）

- **状态**：已批准（2026-12-25「批准全部」）
- **覆盖 tasks.md**：T018
- **前置**：D09 完成（`online_import` 已追加）；D13 测试已落盘。
- **目标**：在 `app/services/web_search.py` 末尾追加 `consume_chat_budget` 与 `clear_chat_budget`，使 `pytest tests/test_web_search_chat_tool.py -k budget` 全绿。

## 必读（只读）

- `specs/008-source-search/data-model.md` §10.2 G6（`ChatSearchBudget.session_key` / `user_day_key`、`Config.WEB_SEARCH_CHAT_PER_SESSION` / `Config.WEB_SEARCH_CHAT_PER_USER_DAY`）
- `specs/008-source-search/contracts/evidence-search-contracts.md` K8.2 第 6 条
- `tests/test_web_search_chat_tool.py` 的 `test_budget_*`
- `app/services/web_search.py` 现有结构

## 写域（只允许 1 个文件）

- `app/services/web_search.py`（末尾追加；不改已有函数行为）

禁止改测试/其他；不 `git add/commit/push`；零网络/LLM；不碰 `.env`；`data/wtt.db` 不得出现。

## 实现要点

- 模块级 `_CHAT_BUDGET: dict[str, int]` + `threading.Lock`（与缓存锁独立或复用均可）。
- `consume_chat_budget(session_id: str, user_id=None, *, now=None) -> bool`：
  - `now` 默认当前时间（`datetime.now()`）；`day = now.strftime("%Y-%m-%d")`。
  - 会话键 `f"session:{session_id}"`，上限动态读 `config.WEB_SEARCH_CHAT_PER_SESSION`（默认 3）。
  - 若 `user_id` 非空：用户键 `f"user:{user_id}:{day}"`，上限动态读 `config.WEB_SEARCH_CHAT_PER_USER_DAY`（默认 20）。
  - 两个上限任一已达 → 返回 False 且**不增计数**；否则两键各 +1 返回 True。
  - 动态读 config 属性以便测试 monkeypatch。
- `clear_chat_budget()`：清空 `_CHAT_BUDGET`。

## 验收判据

- `pytest tests/test_web_search_chat_tool.py -k budget -o addopts="" -q` 全绿。
- `pytest tests/test_web_search.py -o addopts="" -q` 仍全绿。
- 只改 1 文件；`data/wtt.db` 不存在。

## 验证命令

```powershell
.venv/Scripts/python.exe -m pytest tests/test_web_search_chat_tool.py -k budget -o addopts="" -q
```

## 体量估计

约 6 分钟：两函数 + 定向 pytest。

## 回报格式

结论 → 证据路径 → 下一步建议。禁止只读一句就结束。
