# Dispatch D18：T020 `orchestrator.py` + `routers/chat.py` 执行 `web_search`（US4）

- **状态**：已批准（2026-12-25「批准全部」）
- **覆盖 tasks.md**：T020
- **前置**：D16（budget helpers）与 D17（tools/policies）已完成。
- **目标**：`orchestrator.py` 传 `allow_web_search` 并过滤 blocked；`routers/chat.py` 执行 `web_search`（预算闸门 + 缓存优先，不新增字段/不新增模型调用/不写库）。使 `tests/test_web_search_chat_tool.py` 全绿且既有编排/引导测试原样通过。

## 必读（只读）

- `specs/008-source-search/data-model.md` §10.2 G1/G5/G6/G7
- `specs/008-source-search/contracts/evidence-search-contracts.md` K8.2/K8.3
- `tests/test_web_search_chat_tool.py` 的 `test_orchestrator_*`、`test_chat_api_*`
- `app/services/conversation/orchestrator.py`、`app/routers/chat.py`、`app/services/tools.py`、`app/services/conversation/policies.py`（D17 后）

## 写域（只允许 2 个文件）

- `app/services/conversation/orchestrator.py`
- `app/routers/chat.py`

禁止改测试/其他；不 `git add/commit/push`；零真实网络/LLM；不碰 `.env`；不写 DB（除既有行为）；`data/wtt.db` 不得出现。

## 实现要点

- `orchestrator.py`：
  - `allow_web_search = web_search.can_use_search()`（延迟/局部 import 避免循环依赖）；`get_tools(has_itinerary=bool(current_itinerary), allow_web_search=allow_web_search)`；`_sanitize_tool_calls(..., allow_web_search=allow_web_search)`。
  - `blocked`（不支持城市数据边界）分支过滤 `web_search`（与 `generate_itinerary` 同处理）。
  - 其余步骤（抽取/回复两次模型调用、`_try_delegate`、引导兜底条件、profile/summary）不动。
- `routers/chat.py` 工具执行循环加 `elif name == "web_search":`：
  - 取 `sid`（当前会话 id）与 `uid`（登录用户 id，匿名 None）；`if not web_search.consume_chat_budget(sid, uid):` → 从 `result["tool_calls"]` 中移除该 `web_search` 项（不调上游、不报错）；
  - 否则调 `web_search.search_with_cache(query, force_refresh=False)`；任何异常吞掉不影响回复；
  - **不新增响应字段**（9 字段不变）、不新增模型调用、不写 DB、不往 reply 追加搜索摘要。
  - 注意 `result` 的 `tool_calls` 在响应中保留 `{"name":"web_search","args":{"query":...}}` 项。

## 验收判据

- `pytest tests/test_web_search_chat_tool.py -o addopts="" -q` 全绿。
- `pytest tests/test_orchestrator.py tests/test_guidance_strategy.py tests/test_guidance_enforcement.py -o addopts="" -q` 全绿。
- `pytest tests/test_chat_api.py`（若存在，含 9 字段断言）仍全绿。
- 只改 2 文件；`data/wtt.db` 不存在。

## 验证命令

```powershell
.venv/Scripts/python.exe -m pytest tests/test_web_search_chat_tool.py tests/test_orchestrator.py tests/test_guidance_strategy.py tests/test_guidance_enforcement.py -o addopts="" -q
```

## 体量估计

约 12 分钟：2 文件 additive + 回归链。

## 回报格式

结论 → 证据路径 → 下一步建议。禁止只读一句就结束。
