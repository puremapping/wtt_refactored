# R5b · 编排兼容只读归因审计

## 结论

2026-12-29 23:18 起执行，8 分钟内停止。**首次锁定快照原样定向重跑：16 failed，exit 1；没有已恢复项，不能宣称编排兼容恢复。** 该次运行前后 app/tests/wtt_core/data 内 196 个受保护文件 SHA-256 全部一致，主库 `data/wtt.db*` 均不存在，未连接仓库库、未尝试外网。

**停止条件已触发：**之后仅改变 FakeLLM 返回的诊断对照出现 `orchestrator.py` 外部 hash 漂移，不能视为同一 R5a 快照。已停止后续运行，不修复、不覆盖他人改动。下表依据首次稳定快照的真实失败、原测试及当时生产代码；后续对照仅附带披露，不替代验收。未确定漂移作者及目的。

## 范围与隔离

- 工作区唯一新增交付文件为本报告；未写业务、测试、baseline、dispatches 或台账；未 commit/push/merge、未删库。
- 旧 16 nodeid 从 `C:/Users/mengzhe/AppData/Local/Temp/opencode/T-U1C-extended.txt` 的 FAILED 行正则提取，核验 2 orchestrator / 10 guidance / 4 agent routing。完整提取结果见证据 `nodeids.json`。
- 已读取全量 90 失败记录：`C:/Users/mengzhe/AppData/Local/Temp/opencode/T-U2D-fix.log` 尾部完整 FAILED 清单；来源由 `route-feasibility.md:42-48` 对齐。该清单还涉及 correction、memory、web search、OpenAPI 等，**本次没有运行、排除或宣称解决其余失败**。
- 启动应用导入前屏蔽 `.env` 的存在检查，不读真实 key；清除进程 key/token/secret/proxy 并注入离线测试值；禁用外部天气/精准路线；禁用 pytest 自动插件和缓存写入、禁写 pyc。临时库和 pytest basetemp 均在本次 Temp 证据目录。
- 先安装 socket connect/connect_ex/create_connection/DNS 禁网，再导入应用；只允许 Python 标准库 Windows `_fallback_socketpair` 内部回环建立事件循环，不允许业务外网。sqlite connect 拒绝仓库内任意数据库连接；config/db 初始路径重定向 Temp，测试夹具再切每例临时库。真实 LLM 构造替换为立即失败桩，原测试自行提供 FakeLLM/FakeLLMFull。首次运行两类禁止访问计数均为空。

## 根因分组与边界

**A：缺失模式判断被当作必须全链路硬约束的非任务式。** 原 FakeLLM 只返回旧画像 JSON，没有 `mode_judgment`。当时 `orchestrator.py:123-143` 解析出 `_judged` 却未消费，`policies.py:394-412` 缺失判断统一返回 `(non_task, fallback, True)`。继而 orchestrator 的 `not non_task` 闸同时跳过工具拦截后的无 tools 重问（约 286 行）、地区接管（约 312 行）和 guided 执行（约 356 行），并进入 `_fallback_reply(non_task=True)` / `_enforce_non_task_reply`。多数结果被压成固定句“好，你说着，我在这儿听着。”。

低置信回落非任务式、禁止无授权行程动作本身是已批功能；**将缺失判断与实际低置信判断不加区分，连普通回答、既有 guided、重问及本地机构问答一起截断，是兼容回归表现，不能用“旧断言过时”排除**。`_parse_mode_judgment` 的注释本身仍描述了区分旧调用方无判断数据的意图。最小候选修复域为 `app/services/conversation/orchestrator.py` 与 `policies.py` 的判断来源、动作限制和回复/接管限制边界；不要直接关闭 non_task 安全约束，也不要简单让所有缺失判断强制 task。此为已有 T-U1B 业务文件域，不代表 R5b 获得修复授权。

**B：动态状态 prompt 不具备对照确定性。** `orchestrator.py:232-241` 对完整 `itinerary_state.to_dict()` 做 JSON 注入，其中含随机 `session_id`。同输入分别新建 guided/baseline 会话，权威状态 system 消息也不同，所以除了策略指令外又多出一条不同消息。原测试 `test_guidance_enforcement.py:132-151` 要求 baseline/guided 只有一条策略 system 指令差异，且事实诚实/明确要求规则保留。最小候选域仅 `orchestrator.py` 的 prompt 状态投影/构建，保持真实行程状态注入、城市/顺序/用户手动标记，不能通过删断言、全局固定 UUID、抹除服务端所有权校验解决。属于 T-U1B 已批文件域；不需要将内部格式问题抛给人选择。

## 逐项结果（首次稳定快照，全部 FAILED）

“已批”只表示落在原 T-U1B/C 文件域及兼容恢复目标内；**本包仅审计，所有修复仍须下一包授权**。以下 nodeid 均为完整原 ID，没有改断言。

| nodeid | 预期 / 首个实际失败 | 根因与最小候选文件域 | 已批范围 / 新产品决策 |
|---|---|---|---|
| `tests/test_orchestrator.py::test_intercepted_tool_triggers_reask_without_tools` | 工具被拦、无正文时应再无 tools 重问，最终含“排行程”，调用为 extract/reply/reply；实际固定闲聊句，在第105行先失败 | A；orchestrator.py 重问门禁 + policies.py 模式来源 | 是 / 不需 |
| `tests/test_orchestrator.py::test_fallback_reply_when_content_empty_and_no_tools` | 空回复兜底应读本轮画像；首轮含“为什么”或“出去”，次轮问“多久”；实际首轮固定闲聊句，第203行失败，次轮断言未到达 | A；orchestrator.py 兜底选择 + policies.py | 是 / 不需 |
| `tests/test_guidance_enforcement.py::test_guided_reply_prompt_appends_strategy_instructions` | guided 比 baseline 仅增加1条 system 策略且保留原诚实规则；实际 extra 长度2，第147行失败 | B；orchestrator.py 状态 prompt 构建 | 是 / 不需 |
| `tests/test_guidance_enforcement.py::test_pure_destination_question_replaced_with_options` | guided 将纯目的地反问改为至少2个“可以选”，不新增调用；实际0个且为固定闲聊句，第162行失败 | A；orchestrator.py guided 门禁 + policies.py | 是 / 不需 |
| `tests/test_guidance_enforcement.py::test_baseline_keeps_violating_reply` | baseline 原样保留“你想去哪个城市”对照回复；实际固定闲聊句，第173行失败 | A；policies.py + orchestrator.py 本地回复约束边界 | 是 / 不需 |
| `tests/test_guidance_enforcement.py::test_intercepted_tool_reask_no_violation_in_guided` | 拦工具后重问仍执行 guided，至少2选项且不多于 baseline 调用；实际0选项固定句，第223行失败 | A；orchestrator.py 重问/guided 门禁 + policies.py | 是 / 不需 |
| `tests/test_guidance_enforcement.py::test_intercepted_tool_reask_compliant_reply_kept` | 重问得到合规句“想放松的话…”应原样保留；实际固定句，第241行失败 | A；orchestrator.py 重问 + policies.py | 是 / 不需 |
| `tests/test_guidance_enforcement.py::test_final_fallback_reply_enforced_in_guided` | 空正文兜底不反问目的地，应确认邀请推进，含“排”或“补充”；实际固定句，第256行失败 | A；orchestrator.py guided/兜底 + policies.py | 是 / 不需 |
| `tests/test_guidance_enforcement.py::test_baseline_final_fallback_unchanged` | baseline 兜底保留“想去哪个城市”对照行为；实际固定句，第264行失败 | A；orchestrator.py 兜底 + policies.py | 是 / 不需 |
| `tests/test_guidance_enforcement.py::test_region_agent_reply_not_overridden` | 返回“北京本地由我来答：故宫值得一看。”并保留 source、guidance；实际固定闲聊句，第297行失败 | A；orchestrator.py 接管门禁 + policies.py；不是 guidance 覆盖了已成功接管 | 是 / 不需 |
| `tests/test_guidance_enforcement.py::test_region_agent_degraded_falls_back_to_enforced_local_reply` | 机构降级后本地回答优先兜底，含“直说”或“查不到”；实际固定闲聊句，第315行失败 | A；orchestrator.py 接管/降级后 guided + policies.py | 是 / 不需 |
| `tests/test_guidance_enforcement.py::test_guidance_mode_respects_config_default` | strategy_mode=None 遵守 baseline 配置；显式 guided 优先；实际 baseline 阶段即被固定句覆盖，第345行失败，显式覆盖断言尚未到达 | A；policies.py + orchestrator.py；非配置读取失效的证据 | 是 / 不需 |
| `tests/test_agent_routing.py::test_api_chat_delegates_to_region_agent` | 已发布 builtin 北京智能体回答“故宫要提前预约。”、机构身份且调用1次；实际“本地引擎的回复”，第296行失败 | A；orchestrator.py 跳过接管 + policies.py；router 已传 region_agent | 是 / 不需 |
| `tests/test_agent_routing.py::test_delegated_to_hidden_from_profile` | delegated_to.name 为“北京小助手”，公开 profile 不含内部标记；实际“平台助手”，第369行失败；尚不能据此认定 profile 泄露 | A；orchestrator.py 接管门禁 + policies.py；不需改 public_profile | 是 / 不需 |
| `tests/test_agent_routing.py::test_delegated_to_cleared_on_next_turn` | 首轮机构接管，次轮无地区应 local 且原本地回复；实际首轮即“平台助手”，第386行失败，清理断言未到达 | A；orchestrator.py 接管门禁 + policies.py；不能推断清理代码坏了 | 是 / 不需 |
| `tests/test_agent_routing.py::test_delegated_to_cleared_when_switching_to_itinerary` | 首轮机构接管，次轮转行程应 local、不残留机构；实际首轮即“平台助手”，第405行失败，第二轮未到达 | A；orchestrator.py 接管门禁 + policies.py；保留每轮 pop 清理 | 是 / 不需 |

以上路径均以 `app/services/conversation/` 为业务文件前缀。没有失败要求修改测试、baseline、correction_guard/corrections、long_term_memory、机构协议或新增产品机制。若后续实现发现必须进入新文件域或改变产品行为，应停报，不由本报告扩大授权。

## 必须保持的兼容和安全边界

1. **纯聊天9字段与动作 additive：**当前 router `app/routers/chat.py:119-166` 的普通结果8字段加 delegated_to 为9字段；仅 `tool_calls`、需要确认或行程承诺时增加动作状态。保留该设计，不需要人为选择内部格式，也不应无条件给普通聊天添加 state。此次16集合不独立证明全部响应形状，本结论为只读调用核对。
2. **工具拦截后重问与 guided：**必须保留原断言及重问 no-tools 语义；拦截意外工具不意味着允许执行工具，也不能把用户正常问题吞为固定句。
3. **拒绝零外发：**当时 `_try_delegate:475-499` 在 answer 之前检查 CONSENT_STORE.is_local_only；external 必须有 row、disclosure 与明确 consent。不能为恢复 builtin 接管绕过 external 同意或拒绝门禁。此次16不覆盖拒绝流程，不把“本次网络计数0”冒充拒绝全链路已验收；已有 R5a US3 证据不等于本次重跑。
4. **接管标记清理：**当时 orchestrator 每轮 `conv.profile.pop('_delegated_to', None)` 仍在；后两项在首轮失败，不应误归因成清理回归。后续恢复首轮后必须跑到第二轮原断言，不删断言。
5. **动态 prompt：**保留真实当前行程和用户手动标记；相同业务输入的 guided/baseline 差异必须可确定，仅为必要策略差异，避免随机会话元数据污染。

## 验证命令与结果

证据根目录 `E = C:/Users/mengzhe/AppData/Local/Temp/opencode/r5b_evidence/`。

- `python E/run_audit.py`：启动失败 exit 9009（系统 Python 是 Microsoft Store 别名），没有运行测试；改用仓库既有解释器，不安装、不联网。
- `.venv/Scripts/python.exe E/run_audit.py`：16 failed in 6.87s，exit 1。完整参数在 `pytest-args.json`，即 `-vv --tb=short -p no:cacheprovider --basetemp=E/pytest-temp --junitxml=E/results.xml` 加 `nodeids.json` 的16项。该脚本在 pytest 启动前完成全部安全隔离。
- `.venv/Scripts/python.exe E/run_mode_task_probe.py`：**诊断非验收**，相同16原断言，仅用内存 pytest plugin 给 FakeLLM/FakeLLMFull 的画像返回补显式 `mode_judgment={mode:task,confidence:0.99}`；结果15 passed / 1 failed，exit 1，剩余动态 prompt 项。**诊断前及期间 hash 已变，故不能作为同快照因果证明或恢复结论。**未改变生产函数或测试文件；发现漂移即停止。
- 全量90清单只读，不执行全量；没有执行删库、更新 baseline、commit/push。

## Hash 与主库证据

- 首次 `before-hashes.json` / `after-hashes.json`：196 文件，changed=[]；其中 orchestrator SHA-256 均为 `271b8b52d84ca5f6b97c275e83c79f0528f4429b4ff13c57d466154d45f70edf`。涵盖 app（业务/路由/配置）、tests（含 baseline）、wtt_core、data 的全部非 pyc 文件，排除 __pycache__；没有把未采集的其他台账声称为 hash 覆盖。
- 诊断 `mode-task-diagnostic/before-hashes.json`：orchestrator 为 `f47c701e3e641409ff4288d660fdacf8b1a30598d821233149199c233a0e2af3`，已不同于首次。
- 诊断 `mode-task-diagnostic/after-hashes.json`：orchestrator 为 `b79a972f6e15153e074f0fcbb06264d74467b1e03b1188c8d443acae99cb9128`；诊断期间 changed 仅列该文件。无法将该漂移归给本审计或确定他人来源。
- 两组 `main-db-before.json` / `main-db-after.json` 均为 `{}`，即 data 下无 wtt.db 及其 sidecar，main_db_unchanged=true；两组 network_attempts/repo_db_attempts 均为空。未连接或删除主库。

## 证据索引与偏离项

- `E/run_audit.py`：完整隔离、nodeid提取、hash/主库采集、pytest启动及exit脚本。
- `E/commands.txt`、`pytest-args.json`、`nodeids.json`：完整命令、参数、输入集合。
- `E/validation.log`、`results.xml`、`exit.txt`、`summary.json`：首次逐项真实结果与exit/隔离结论。
- `E/before-hashes.json`、`after-hashes.json`、`main-db-before.json`、`main-db-after.json`：首次有效快照与主库证据。
- `E/run_mode_task_probe.py`、`mode-task-diagnostic.log`、`mode-task-diagnostic-exit.txt` 及 `mode-task-diagnostic/` 同名hash/XML/summary：受漂移影响的诊断原始证据，不能用其15通过覆盖首次16失败。
- 偏离：首次启动器别名不可用，改用项目 .venv；新增一个仅针对同16项的 FakeLLM 诊断对照，非生产修复；发现外部快照漂移后停止后续验证。未新增写域或产品决策。**最终交付是首次稳定快照归因 + 漂移阻塞证据，而非当前最新漂移后工作区的兼容验收。**
