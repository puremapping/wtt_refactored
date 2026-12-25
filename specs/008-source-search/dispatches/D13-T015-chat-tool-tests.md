# Dispatch D13：T015 对话工具闸门/预算测试先行（`tests/test_web_search_chat_tool.py`）

- **状态**：已批准（2026-12-25「批准全部」）
- **覆盖 tasks.md**：T015（US4 测试先行）
- **前置**：D05（`web_search.py` 底座）已完成；D09 进行中/已完成；`tools.py`/`policies.py`/`orchestrator.py`/`routers/chat.py` 尚未改。
- **目标**：只写 `tests/test_web_search_chat_tool.py`，覆盖预算函数、工具开关、白名单闸门、兜底话术、编排与 `/api/chat` 集成；跑出干净红灯（预算/tools/sanitize/fallback/orchestrator/chat_api 分组）。

## 必读（只读）

- `specs/008-source-search/data-model.md` §10（`WebSearchToolCall.*`、`ChatSearchBudget.*`、G1–G7、`Config.WEB_SEARCH_CHAT_*`）
- `specs/008-source-search/contracts/evidence-search-contracts.md` K8.1–K8.5
- `specs/008-source-search/quickstart.md` §6 场景 6
- 既有：`app/services/tools.py`、`app/services/conversation/policies.py`（`_sanitize_tool_calls`/`_fallback_reply`）、`app/services/conversation/orchestrator.py`、`app/routers/chat.py`
- 测试风格与假 LLM 写法：`tests/test_orchestrator.py`、`tests/test_guidance_strategy.py`、`tests/conftest.py`

## 写域（只允许新建 1 个文件）

- `tests/test_web_search_chat_tool.py`

禁止改 `app/` 或其他测试；禁止 `assert not hasattr` 占位；假 Key 只用 `tvly-TEST-SECRET-123`（monkeypatch `config.TAVILY_API_KEY`），绝不读 `.env`；不 `git add/commit/push`；零真实网络/LLM（假 LLM + mock provider）；`data/wtt.db` 不得出现（`tmp_db`）。

## 测试分组（函数名前缀便于 `-k`）

- `test_budget_*`：`web_search.consume_chat_budget(sid, uid, now=datetime)` 每会话上限 3（`WEB_SEARCH_CHAT_PER_SESSION`）、登录用户每日上限 20（`WEB_SEARCH_CHAT_PER_USER_DAY`，按 `now` 日期键 `YYYY-MM-DD`，跨日期重置）、匿名（uid=None）只查会话档、超限返回 False 不增计数、`clear_chat_budget()` 清空。
- `test_tools_*`：`get_tools()` 默认不含 `web_search` 且返回与既有工具逐项一致（`generate_itinerary`/`propose_modify_itinerary` 按 has_itinerary 规则）；`get_tools(allow_web_search=True)` 含 `web_search`（`parameters` 要求 `query` 必填）。
- `test_sanitize_*`：`policies._is_time_sensitive_intent` 正反例（「现在要预约吗」「门票多少钱」「最新开放时间」True；「我想排行程」「你好」False）；`_sanitize_tool_calls(..., allow_web_search=True)` 放行时效意图+合法 query；`allow_web_search=False` 丢弃；无时效意图丢弃；query 空/非 str 丢弃；>200 截断为 200；同轮两个 `web_search` 只留 1 个；`generate_itinerary` 既有行为不变。
- `test_fallback_*`：`_fallback_reply([{"name":"web_search","args":{"query":"x"}}], conv)` 返回固定话术（含「联网」与「来源」）。
- `test_orchestrator_*`：假 LLM 首轮返回 `web_search` tool_call、用户「宽窄巷子现在要预约吗」、`allow_web_search=True` → `conv.tool_calls` 含 `web_search`；`len(llm.calls)==2`（不新增第三次模型调用）；无 Key（`config.TAVILY_API_KEY=""`）→ 提供给 LLM 的 tools 不含 `web_search`、模型硬返回也被丢弃并走无 tools 重问路径；`blocked` 不支持城市（如「上海现在门票多少」）→ `web_search` 被过滤；`generate_itinerary` 行为不变。
- `test_chat_api_*`：TestClient `/api/chat` + 假模型 + `tmp_db` + 假 provider（monkeypatch `web_search` 内部 provider 或注入）：
  - 放行：响应 key 集合与改动前完全一致（9 字段：`session_id,reply,profile,summary,turn,ready,tool_calls,logged_in,delegated_to`）、`tool_calls` 含 `{"name":"web_search","args":{"query":...}}`、provider 调用 1 次；
  - 随后 `GET /api/evidence/search?q=<同词>` → `from_cache=True`、provider 计数仍 1；
  - 每会话第 4 次触发 → provider 不再调用且 `result["tool_calls"]` 不含 `web_search`；
  - 上游失败不影响回复（200，非 500）；
  - `data/wtt.db` 不存在。
- fixture 调 `clear_search_cache()`、`clear_chat_budget()`（try/except 容错便于红灯收集）；模块属性用 `importlib.import_module("app.services.web_search")` 延迟取。

## 验收判据

- `pytest --collect-only` 成功（≥15 项，0 collection error）；当前运行 `passed==0`、全部 failed（缺 `consume_chat_budget`/`web_search` 工具/新参数/路由分支），无语法错误；`data/wtt.db` 不存在；只新增 1 文件。

## 验证命令

```powershell
.venv/Scripts/python.exe -m pytest tests/test_web_search_chat_tool.py -o addopts="" -q
```

## 体量估计

约 10 分钟：单测试文件。

## 回报格式

结论（收集数/failed 数/失败原因） → 证据路径 → 下一步建议。禁止只读一句就结束。
