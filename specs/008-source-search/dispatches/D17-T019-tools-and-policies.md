# Dispatch D17：T019 `tools.py` + `policies.py` 接入 `web_search` 工具（US4）

- **状态**：已批准（2026-12-25「批准全部」）
- **覆盖 tasks.md**：T019
- **前置**：D13 测试已落盘。
- **目标**：`app/services/tools.py` 加 `web_search` 工具定义与 `get_tools(..., allow_web_search=False)`；`app/services/conversation/policies.py` 加 `_is_time_sensitive_intent`、`_sanitize_tool_calls` 的 `web_search` 分支、`_fallback_reply` 分支。使 `-k "tools or sanitize or fallback"` 全绿且既有测试不回归。

## 必读（只读）

- `specs/008-source-search/data-model.md` §10.1、§10.2 G1–G5
- `specs/008-source-search/contracts/evidence-search-contracts.md` K8.1–K8.3
- `tests/test_web_search_chat_tool.py` 的 `test_tools_*`/`test_sanitize_*`/`test_fallback_*`
- `app/services/tools.py`、`app/services/conversation/policies.py` 现有实现与 `tests/test_policies.py`（若有）

## 写域（只允许 2 个文件）

- `app/services/tools.py`
- `app/services/conversation/policies.py`

禁止改 orchestrator/chat router/测试/其他；不 `git add/commit/push`；零网络/LLM；不碰 `.env`。

## 实现要点

- `tools.py`：
  - `TOOLS` 追加 `web_search`：`{"type":"function","function":{"name":"web_search","description":"仅在用户问时效性/事实性外部信息时调用：现在/最新/预约/门票/票价/开放时间/营业时间/近期评价/公告等；query 用简短中文包含城市/景点名+事项；闲聊、描述需求、排行程不要调用","parameters":{"type":"object","properties":{"query":{"type":"string","description":"简短中文搜索词，包含城市/景点名与想查的事项，≤200 字"}},"required":["query"]}}}`（结构与现有 `TOOLS` 项一致，按现有格式）。
  - `get_tools(has_itinerary: bool = False, allow_web_search: bool = False)`：仅在 `allow_web_search` 为真时包含 `web_search`；默认 False 时返回值与改动前**逐项相等**（现有调用方零改动）。
- `policies.py`：
  - `_is_time_sensitive_intent(user_text) -> bool`：关键词子串命中（`现在`、`目前`、`最新`、`近期`、`最近`、`预约`、`门票`、`票价`、`多少钱`、`开放时间`、`营业时间`、`开门`、`关门`、`暂停`、`关闭`、`公告`、`评价`、`口碑`）；非 str/空 → False。
  - `_sanitize_tool_calls(tool_calls, user_text, has_itinerary, allow_web_search: bool = False)`：新参数默认 False；`name == "web_search"` 分支：须 `allow_web_search` 且 `_is_time_sensitive_intent(user_text)` 且 `args.query` 为 str、strip 非空（截断 ≤200 后保留）；同轮最多保留 1 个 `web_search`（多余丢弃）；既有 `generate_itinerary`/`propose_modify_itinerary` 行为不变。
  - `_fallback_reply(tool_calls, conv)`：新增 `web_search` 分支 → 固定话术「我帮你联网查一下最新的公开信息，来源链接见右侧「来源与交叉验证」。」（保持既有其他分支不变）。

## 验收判据

- `pytest tests/test_web_search_chat_tool.py -k "tools or sanitize or fallback" -o addopts="" -q` 全绿。
- `pytest tests/test_orchestrator.py -o addopts="" -q`（及 `tests/test_policies.py` 若存在）仍全绿。
- 只改 2 文件；`data/wtt.db` 不存在。

## 验证命令

```powershell
.venv/Scripts/python.exe -m pytest tests/test_web_search_chat_tool.py -k "tools or sanitize or fallback" -o addopts="" -q
```

## 体量估计

约 10 分钟：2 个文件 additive。

## 回报格式

结论 → 证据路径 → 下一步建议。禁止只读一句就结束。
