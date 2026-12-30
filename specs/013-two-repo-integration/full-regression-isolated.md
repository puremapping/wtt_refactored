# FULL-1 严格隔离全量回归

## 结论

修正 Temp 守卫后，三防线主动自检全部通过，并仅执行一次全量 pytest。**结果：2307 项收集，2277 passed、30 failed、0 skipped，exit 1；未超时。**

30 项失败中：
- **29 项与候选 `audit-full-rerun.log` 失败清单相同**；仅作对照，不据此称为 013 前既有缺陷。
- **1 项新增失败为隔离守卫阻断测试自身真实回环 HTTP**，是守卫限制导致的失败候选，不是业务外联，也不归为业务缺陷；未放宽守卫凑绿。
- 业务测试阶段没有“真实业务外联被守卫拦截”的事件；自检阶段的拒绝与测试阶段事件分列见证据。

首次启动器缺陷（`socket.socket.sendmsg` 导致 `openai` 导入异常）的日志与快照已原样归档于 `attempt1-guard-error/`。本次只修正 Temp `guard.py`，未改工作区业务、测试、配置或 `.env`。

## 隔离自检与守卫

启动应用与 pytest 前，主动探测全部拒绝：

| 探测 | 结果 |
|---|---|
| 外部 socket 连接 | denied |
| DNS 解析 | denied |
| HTTP 客户端请求 | denied |
| 真实 `openai.OpenAI()` 构造 | denied |
| 工作区主库 `data/wtt.db` 连接 | denied |
| 工作区另一数据库路径（`mode=ro`）连接 | denied |
| `.env` 读取 | denied |

测试阶段守卫观测：
- 真实 OpenAI 构造：0 次；HTTP transport：0 次；socket/DNS：1 次，唯一事件属于 `tests/test_agent_testbench.py::test_unsaved_form_over_real_loopback_http` 的回环 HTTP 测试，被拒绝。
- 工作区 SQLite 连接：0 次；工作区写/变更审计：0 次。
- `.env` 存在性检查被屏蔽 26 次（含探测及子进程继承守卫）；应用导入与测试均未读取 `.env` 内容。
- 标准库 socketpair 精确调用栈回环例外放行 643 次；9 次 Python 测试子进程启动均经守卫包装并继承隔离环境。

## 执行命令与统计

实际 pytest 参数：

```text
tests/ products/miniapp/mvp/tests/ -o addopts= -q --tb=short -p no:cacheprovider --basetemp=<Temp>/FULL1-isolated-20261230/pytest-temp
```

（额外 `-p no:cacheprovider` 与 Temp basetemp 用于避免工作区写入。）

- 收集：**2307**
- 结果：**2277 passed / 30 failed / 0 skipped**
- setup/teardown 失败：**0**
- 收集错误：**0**
- pytest exit：**1**
- 监督器记录的测试耗时：**509.79s**，总监督耗时约 512s；未触发超时，未遗留后台子进程。

## 全部失败 nodeid 与根因候选

### A. 与候选 29 项相同（仅历史对照）

| 模块 | 数量 | 失败 nodeid |
|---|---:|---|
| 智能体外显身份 | 1 | `tests/test_agent_identity.py::test_external_agent_identity_keeps_kind` |
| 纠正墓碑守卫 | 11 | `tests/test_correction_guard.py::test_tombstone_new_scalar_value_allowed`；`::test_tombstone_remove_value_blocks_only_deleted_item`；`::test_tombstone_replace_list_blocks_whole_old_list_items`；`::test_tombstone_clear_blocks_old_value_but_allows_new_value`；`::test_tombstone_clear_null_marker_does_not_block_new_values`；`::test_tombstone_clear_list_blocks_old_items_but_allows_new_items`；`::test_affirmative_remention_unblocks_removed_list_item`；`::test_guard_is_pure_and_deterministic`；`::test_real_glm_step4_sample_all_resurrections_blocked`；`::test_change_back_list_item_unblocks`；`::test_clear_old_values_never_resurrect_without_affirmative_remention` |
| 用户画像纠正锁 | 4 | `tests/test_profile_corrections.py::test_primary_confirm_lock_prevents_model_override_and_persists`；`::test_primary_confirm_lock_reconfirm_and_clear`；`::test_primary_confirm_lock_session_isolation_and_reset`；`::test_primary_unconfirmed_keeps_original_merge_and_chat_behavior` |
| 搜索工具编排 | 10 | `tests/test_web_search_chat_tool.py::test_orchestrator_web_search_allowed_executes_with_two_llm_calls`；`::test_orchestrator_no_key_hides_tool_and_reasks_without_tools`；`::test_orchestrator_blocked_destination_filters_web_search`；`::test_chat_api_web_search_allowed_keeps_response_shape`；`::test_chat_api_search_cache_hit_after_chat`；`::test_chat_api_fourth_call_blocked_by_session_budget`；`::test_chat_api_upstream_failure_still_returns_200`；`::test_chat_api_not_configured_does_not_consume_budget`；`::test_chat_api_cache_hit_does_not_consume_budget`；`::test_chat_api_upstream_request_consumes_budget` |
| 搜索安全 | 3 | `tests/test_web_search_safety.py::test_safety_no_key_chat_hides_web_search_tool_and_skips_upstream`；`::test_safety_chat_session_budget_three_blocks_fourth`；`::test_safety_chat_daily_budget_twenty_blocks_21st` |

以上 1+11+4+10+3 合计 29 项。完整逐项见 `test-reports.jsonl` 与 `full-pytest.log`。根因候选：
- 智能体身份：返回 `delegated_to.kind` 为 `local`，断言期待 `external`。
- 纠正墓碑：多处输出缺字段/为空字典，例如期待 `must_see` 或 `hours`，实际缺键；需另案定位业务实现与测试契约。
- 画像纠正锁：临时库未建表，`cities.list_cities` 查询 `attractions` 报 `no such table`；候选为测试夹具/初始化隔离问题，不是主库访问。
- 搜索编排：工具调用列表为空或未提供 `web_search`/`generate_itinerary`；候选为编排层工具装配或期望不匹配，具体未追加诊断。

### B. 本次新增 1 项

- `tests/test_agent_testbench.py::test_unsaved_form_over_real_loopback_http`
- 根因：测试显式启动真实本机回环 HTTP，被本任务“仅标准库 socketpair 内部回环例外”的守卫拒绝；不属于外部业务外联。未为凑绿放宽回环限制，保留为失败。

## 旧 R5a 46 项覆盖与结果

从历史 R5a `validation-delivery.log` 的 53 项中剔除新增 `test_013_r5_wiring.py` 7 项，得到旧 46 项（US1 10、US3 22、优先级矩阵 14）。逐项在全量 `collected-nodeids.json` 与 `test-reports.jsonl` 中匹配：**46 项全部被本次全量收集并执行，46 passed、0 failed、0 缺失**。历史 R5a 新增 wiring 7 项本次也通过。

## 历史对照边界

候选 `audit-full-rerun.log` 有 2278 passed / 29 failed；本次为 2277 passed / 30 failed。与候选失败清单交集仍为 29，未观察到候选 29 项恢复；新增 1 项由上述回环守卫导致。**这仅是两次运行对照，不是 013 前既有失败的免责归类；历史 90 项中其余 61 项的恢复也未由本次全量重新核验，因为本次未逐一对照 90 项清单。** 不宣称工作区全绿或 29 项为既有失败。

## 快照、隔离与改动

- `app/`、`tests/`、`wtt_core/`、`data/` 非缓存文件前后各 **200** 个，SHA-256 `changed=[]`。
- `.env` 存在，前后字节 SHA-256 相同；未打印、解析或改动内容。
- `data/wtt.db*` 前后观测均为 `{}`：主库及同名前缀附件始终缺席。
- 第二次运行自身前后 `sessions.md` hash 相同（`ae020c4e…e845f7`）；但与首次失败启动时记录的 `1472c59f…88e845f7` 不同，说明两次尝试之间存在外部 sessions 治理并发变化。该变化不是本次测试进程造成，按任务书单列，不据此判定业务快照漂移；受保护的 `app/tests/wtt_core/data` 200 文件在第二次运行前后仍零变化。
- 工作区唯一写入：本报告。Temp 中修正守卫并归档首次失败证据；未改业务/测试/配置，未派子代理、commit、push、删库或追加测试。

## 证据路径

目录：`C:/Users/mengzhe/AppData/Local/Temp/opencode/FULL1-isolated-20261230/`

- `guard.py`、`sitecustomize.py`、`run_once.py`、`supervise.py`：修正后启动器与监督器。
- `attempt1-guard-error/`：首次启动失败的完整日志、脚本与前后快照，保留不覆盖。
- `selfcheck.json`、`guard-events-*.jsonl`：三防线自检与全阶段拒绝/例外事件。
- `pytest-args.json`、`collected-nodeids.json`、`test-reports.jsonl`、`collection-errors.jsonl`（无收集错误文件未生成）：本次唯一一次 pytest 的精确参数、节点、逐项结果。
- `full-pytest.log`、`pytest-exit.json`：完整输出、失败短 traceback、exit。
- `before-hashes.json`、`after-hashes.json`、`tracked-untracked-inventory.json`：前后文件 hash 与清单。
- `env-before-hash.json`、`env-after-hash.json`：仅 `.env` 存在性和字节 hash。
- `main-db-before.json`、`main-db-after.json`、`process.json`、`supervisor-result.json`：主库缺席、进程与监督结果。
