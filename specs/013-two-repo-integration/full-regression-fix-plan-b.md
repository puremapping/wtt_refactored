# FULL-1 分组归因 B：搜索工具编排/安全 + 智能体身份（只读）

## 结论

- 范围：`tests/test_web_search_chat_tool.py` 10 项、`tests/test_web_search_safety.py` 3 项、`tests/test_agent_identity.py::test_external_agent_identity_keeps_kind` 1 项，共 14 项。本次只读静态归因，未改业务/测试/baseline，未重跑测试。
- **搜索 13 项主根因（D）**：旧 `FakeLLM/FakeChatLLM.json_chat()` 返回 `{}`，不含 013 的 `mode`/`mode_judgment`/`confidence`。`_parse_mode_judgment` 判 `judged=False`（`policies.py:395`），`_decide_mode` 返回 `(MODE_NON_TASK, "legacy_missing", enforce_non_task=False)`（`policies.py:430-431`）。R5b1 在 `orchestrator.py:263-265` 把 `non_task=enforce_non_task(False)` 与 `action_non_task=turn_mode==MODE_NON_TASK(True)` 分离：回复/接管恢复，但动作授权仍全禁。随后 `orchestrator.py:272-274` 对 `action_non_task` 直接 `tools=[]`，`orchestrator.py:297-299` 再以 `non_task=True` 调用 `_sanitize_tool_calls` 丢弃全部工具（`policies.py:189-190`）。因此 web_search / generate_itinerary 既不提供给模型，模型硬返回也会被清空。
  - `TIME_SENSITIVE_TEXT="宽窄巷子现在要预约吗"` 不命中 `_EXPLICIT_NON_TASK_MARKERS`/`_EXPLICIT_TASK_PATTERNS`（`itinerary_state.py:47-55`，`policies.py:399-410`），所以走 `legacy_missing` 而非 task。
  - **这是 R5b1 门控对"全部工具"生效产生的真实行为变化，不只是测试过时**：web_search 是资讯检索，不是行程动作；旧行为（013 前）在无 mode 数据时仍会提供并按意图白名单放行 web_search。是否允许在 non_task/legacy_missing 下执行 web_search 属于产品决策，**需人决策**（`full-regression-audit.md:34` 已列为 D 类待决策）。
  - **旧测试契约迁移也是并行选项**：给旧 FakeLLM 补显式 `mode_judgment`（task/高置信）即可让工具装配恢复；但会掩盖真实旧模型缺 mode 时的行为，且 R5b1 明确"不能强制所有缺失 mode 为 task"，所以不得由执行方擅自选边或改断言。
- **`test_chat_api_not_configured_does_not_consume_budget`（E）** 与 R5b1 无关：测试 monkeypatch 的 `chat()` 直接返回含 `web_search` 的 `conv.tool_calls`，`routers/chat.py:132-145` 的 `seam_needed = bool(conv.tool_calls) or ...` 已追加 5 个 013 additive 字段；路由随后因无 Key 跳过执行（`routers/chat.py:219-220`），但响应已是 14 键。旧测试严格断言 9 键集合。需人确认 additive 响应契约（`full-regression-audit.md` E 类）。
- **次级连带（E，当前被 D 掩盖）**：另外 5 个 `test_chat_api_*` 若先修好 D、使 `tool_calls` 非空，会立刻在严格 9 键断言（`set(body)==CHAT_RESPONSE_KEYS` / `set(bodies[3]) <= CHAT_RESPONSE_KEYS`）上失败，根因同为 `routers/chat.py:132-145` 的 additive seam 与旧测试键集合契约冲突。需与 E 一并决策，不能盲改 OpenAPI baseline。
- **智能体身份 1 项（A）**：不是 R5b1 回归，也不是授权门错误。`orchestrator.py:613-622` 对 `kind=="external"` 强制要求 `region_agent.row` 为 dict 且 `CONSENT_STORE.get_decision` 非 None，否则 `return None`（并可能设置 `consent_disclosure`）。旧测试 `_agent()`（`tests/test_agent_identity.py:40-58`）只有 `kind="external"`，无 `row`、无首次知情同意流程，故被授权门安全降级为 local（`routers/chat.py:156-166`）。这是 R5a/R5b 首次知情授权（consent）的有意识契约变化；旧测试属"无 consent 场景需契约迁移"，**需人决策并上报，不得为绿灯绕过外联闸或擅自改断言**（`R5b1-mode-compatibility.md:6`、`test_013_mode_compatibility.py:95-112` 明确要求 external 先 disclosure/consent，拒绝零外发）。

## 逐项归因

> 行号：`o`=`app/services/conversation/orchestrator.py`，`p`=`app/services/conversation/policies.py`，`c`=`app/routers/chat.py`，`t1`=`tests/test_web_search_chat_tool.py`，`t2`=`tests/test_web_search_safety.py`，`ti`=`tests/test_agent_identity.py`。

| # | nodeid | 预期 / 首个实际失败 | 根因文件:行号 | 最小修复域 | 已批范围 | 需人决策 |
|---:|---|---|---|---|---|---|
| 1 | `t1::test_orchestrator_web_search_allowed_executes_with_two_llm_calls` | 期待 `conv.tool_calls==["web_search"]`；实际 `[]`（t1:491） | 抽取 `{}`→`p:395,430-431` legacy_missing；`o:263-265` action_non_task=True；`o:272-274` tools=[]；`o:297-299`+`p:189-190` 清空 | `o:261-299`、`p:173-190` 区分资讯工具与行程动作授权；或测试 fixture 补 mode_judgment（`t1:442-459`） | 文件域属 R5b1（orchestrator/policies）；产品语义未批 | 是：non_task/legacy_missing 是否允许 web_search |
| 2 | `t1::test_orchestrator_no_key_hides_tool_and_reasks_without_tools` | 对照分支期待 `conv_ok.tool_calls==["web_search"]`；实际 `[]`（t1:514） | 同 #1（对照分支即失败点） | 同 #1 | 同上 | 是 |
| 3 | `t1::test_orchestrator_blocked_destination_filters_web_search` | 北京分支期待 `["web_search"]`；实际 `[]`（t1:545） | 同 #1；`FakeLLM` extract 只有 `destination` 无 mode，`t1:541-544` | 同 #1 | 同上 | 是 |
| 4 | `t1::test_chat_api_web_search_allowed_keeps_response_shape` | 期待 `ws` 长度 1；实际 0（t1:680，t1:677 九键当前因工具为空而通过） | 主因同 #1（`t1:595-610` FakeChatLLM 返回 `{}`）。**修 D 后** `tool_calls` 非空将触发 `c:133-145` 追加 5 键，t1:677 严格九键失败 | D：`o:261-299`/`p`；E：`c:132-145` 与旧测试九键契约 | D 文件域同 #1；`routers/chat.py` 不在 R5b1 写域 | 是（D + E） |
| 5 | `t1::test_chat_api_search_cache_hit_after_chat` | 期待 `provider["calls"]==[SEARCH_QUERY]`；实际 `[]`（t1:694） | 同 #1（`t1:686-694` 无九键断言） | 同 #1 | 同上 | 是 |
| 6 | `t1::test_chat_api_fourth_call_blocked_by_session_budget` | 期待第 1 次 `ws` 长度 1；实际 0（t1:729） | 主因同 #1。**修 D 后** t1:735 `set(bodies[3]) <= CHAT_RESPONSE_KEYS` 会因 additive 5 键失败（`c:133-145`） | D 同 #1；E `c:132-145`/测试契约 | 同上 | 是（D + E） |
| 7 | `t1::test_chat_api_upstream_failure_still_returns_200` | 期待 `provider["calls"]==[SEARCH_QUERY]`；实际 `[]`（t1:752） | 主因同 #1。**修 D 后** t1:749 严格九键失败（`c:133-145`） | D 同 #1；E 同 #4 | 同上 | 是（D + E） |
| 8 | `t1::test_chat_api_not_configured_does_not_consume_budget` | 期待 `set(body)==CHAT_RESPONSE_KEYS`（9 键）；实际多出 `mode/action_result/needs_confirmation/reason/confirmation_prompt`（t1:779） | `t1:766-772` monkeypatch chat 返回 `web_search` tool_call；`c:132-145` seam_needed 仅看 `bool(conv.tool_calls)`，无 Key 跳过执行在 `c:219-220` 之后但 seam 已加；非 R5b1 | `c:132-145`（seam 判定）或按已批 additive 契约迁移该测试九键断言 | `routers/chat.py` 不在 R5b1 写域；E 类已列待决策 | 是：确认 additive 字段政策后定向修测试 |
| 9 | `t1::test_chat_api_cache_hit_does_not_consume_budget` | 期待 `ws` 长度 1；实际 0（t1:814） | 主因同 #1。**修 D 后** t1:806 严格九键失败（`c:133-145`） | D 同 #1；E 同 #4 | 同上 | 是（D + E） |
| 10 | `t1::test_chat_api_upstream_request_consumes_budget` | 期待 `provider["calls"]==[SEARCH_QUERY]`；实际 `[]`（t1:829） | 同 #1（无九键断言） | 同 #1 | 同上 | 是 |
| 11 | `t2::test_safety_no_key_chat_hides_web_search_tool_and_skips_upstream` | 期待 `"generate_itinerary" in _offered_tool_names(reply_calls[0])`；实际 `tools=[]`（t2:403，日志 `('reply', {'temperature':0.6,'tools':[]})`） | `t2:198-207` FakeChatLLM `json_chat→{}`→legacy_missing；`o:265,272-274` tools=[]。该断言还要求 legacy_missing 下仍向模型提供 `generate_itinerary`（但可被 `o:297-299` 丢弃不执行） | D：`o:261-274` 工具装配与动作执行授权分离；或 fixture 补 mode；若只恢复 web_search 不恢复 generate_itinerary 仍失败 | 文件域 orchestrator/policies；"缺失模式是否提供行程工具"未批，与 R5b1 `test_013_mode_compatibility.py:68-79` 只验"不执行"可兼容但需明确 | 是：行程工具装配 vs 执行授权边界 |
| 12 | `t2::test_safety_chat_session_budget_three_blocks_fourth` | 期待第 1 次 `ws` 长度 1；实际 0（t2:656） | 同 #1（`t2:198-207` FakeChatLLM 无 mode） | 同 #1 | 同上 | 是 |
| 13 | `t2::test_safety_chat_daily_budget_twenty_blocks_21st` | 期待第 1 次 `ws` 长度 1；实际 0（t2:691） | 同 #1 | 同 #1 | 同上 | 是 |
| 14 | `ti::test_external_agent_identity_keeps_kind` | 期待 `delegated_to.kind=="external"`；实际 `"local"`（ti:105；`c:159-166` 本地兜底） | `o:613-622`：external 需 `row` dict + `CONSENT_STORE.get_decision` 非 None，否则 `return None`；`ti:40-58` `_agent()` 无 `row`、测试无 consent；`o:647-652` 接管才写 kind | 测试契约迁移：`ti` fixture 补合法 `row` 并按 R5a/R5b 流程先取得 consent（或先断言 `consent_disclosure` 再接受）；业务侧不得绕过 consent | 否：`tests/test_agent_identity.py` 不在 R5b1 写域；绕过授权门被明确禁止 | 是：旧测试无 consent 场景需有意识迁移，不得擅改断言 |

## 证据路径

- `C:/Users/mengzhe/AppData/Local/Temp/opencode/FULL1-isolated-20261230/full-pytest.log:37-43,199-285,310-322`（14 项 trace 与 FAILED 清单）。
- `C:/Users/mengzhe/AppData/Local/Temp/opencode/FULL1-isolated-20261230/test-reports.jsonl`（逐项结果）。
- `specs/013-two-repo-integration/full-regression-isolated.md:57-67`（分组与初步候选）。
- `specs/013-two-repo-integration/full-regression-audit.md:29-37,44-72,152-159`（A/D/E 既有归因与决策项）。
- `specs/013-two-repo-integration/orchestration-compat-audit.md:19-23,50-56`（R5b 模式门控根因与兼容/安全边界）。
- `specs/013-two-repo-integration/dispatches/R5b1-mode-compatibility.md:5-7`（R5b1 写域与约束）。
- 代码：`app/services/conversation/orchestrator.py:124-147,259-299,334-336,345,613-652`；`app/services/conversation/policies.py:173-238,372-436`；`app/services/conversation/itinerary_state.py:47-55`；`app/routers/chat.py:132-166,211-235`；`tests/test_web_search_chat_tool.py:442-459,595-610,667-832`；`tests/test_web_search_safety.py:198-207,371-413,635-699`；`tests/test_agent_identity.py:40-58,95-105`；`tests/test_013_mode_compatibility.py:15-22,68-79,95-112`。

## 建议修复顺序

1. **先由人决策 3 个契约点**（执行方不擅自选边）：
   - D1：`non_task`/`legacy_missing` 下 `web_search` 资讯检索是否允许（建议区分"资讯检索"与"行程动作"，保留行程动作授权门）；若允许，旧测试无需改断言即可恢复大部分；若不允许，则需有意识把旧 FakeLLM 契约迁移为带 mode 判断的模型，并同步说明真实旧模型行为。
   - D2：`legacy_missing` 下是否向模型提供 `generate_itinerary`（执行仍由服务端丢弃），或迁移 `test_web_search_safety.py` 的旧工具列表期望。
   - E：确认 `/api/chat` additive 5 字段政策；据此在 `routers/chat.py` seam 判定或旧测试九键断言二者中定向修一处，不动 OpenAPI baseline。
2. **D 定向修复**（获授权后）：最小域 `orchestrator.py:261-299` + `policies.py:173-190/413-436`，保留 `test_013_mode_compatibility.py` 全部 R5b1 断言与低置信硬门，不把缺失 mode 强制成 task、不关闭 non_task 行程保护。修完先跑 D 组，再检查被 E 连带暴露的 5 个 `chat_api` 严格键断言。
3. **E 定向收口**（获授权后）：按已批 additive 契约决定改 `routers/chat.py:132-145` 还是迁移旧测试键集合；同步确认 `test_chat_api_not_configured_does_not_consume_budget`。
4. **A 测试契约迁移**（获授权后）：仅在 `tests/test_agent_identity.py` 为 external fixture 提供合法 `row` 并走 consent（或断言 disclosure 两段流程），保留 `orchestrator.py:613-622` 外联闸与拒绝零外发不变。
5. 所有改动后按 FULL-1 同等隔离（禁网、.env 屏蔽、FakeLLM、临时库、主库缺席）定向复跑 14 项，并记录 before/after hash。
