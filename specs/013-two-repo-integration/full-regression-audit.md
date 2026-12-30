# 013 最新工作区全量回归审计（未通过严格验收）

## 结论

2026-12-30 01:10–01:21（本地时间）执行。全量候选结果：**2278 passed / 29 failed / 0 skipped，2307 项，exit 1**。数量由日志进度字符与全量 collect-only 交叉核对；当前 pytest 配置未打印最终数值汇总。

历史 T-U2D 90 项中，61 项本次通过，29 项仍失败，新增失败 0。**“已在历史报告出现”不等于“013 之前既有缺陷”**：没有 pre-013 同条件运行证据，不能把剩余 29 项免责归类为既有历史失败。R5b-A 16 项均不在本次失败清单。T-U3A 的 14 项仅找到台账汇总（记录自身写有证据域11/城市域3/机构域2，计数不一致），未取得逐项 nodeid，不能宣称逐项核销。

本次不作为正式离线验收通过证据，原因：

1. 启动前保存 hash 并将根 `.env` 临时改名；未读取其内容，结束已恢复且 hash 一致。清空 AMAP/TAVILY/DASHSCOPE Key，设置测试用 GLM/SECRET 值，但**没有进程级禁网拦截，也没有统一 FakeLLM 兜底**。测试本身的 FakeLLM 不能代替完整安全边界。无法证明零外联或零真实模型实例化。
2. 前后 625 项 hash 清单中，仅 `sessions.md` 改变（其他会话台账写入）；发现后停止追加诊断。业务、测试、基线的清单内文件一致，但不是完全冻结工作区。
3. hash 清单覆盖 git tracked 文件、`.env`、data 顶层文件，未覆盖所有未跟踪 013 文件；不能声称对所有当前业务文件完成完整性证明。
4. `data/wtt.db` 结束不存在；测试 conftest 默认将 DB_PATH 指向临时库，但未安装连接级主库拒绝门禁，不能证明运行全程主库缺席。

## 执行与偏离

- 原目标命令：`pytest tests/ products/miniapp/mvp/tests/ -q`。
- 实际：`.venv/Scripts/python.exe -m pytest tests/ products/miniapp/mvp/tests/ -q --tb=short -p no:cacheprovider --durations=10`，exit 1。
- 首次 `python` 命中 Windows Store 占位器（9009），随后改用仓库 `.venv`，未触发测试。
- 额外执行全量 collect-only 三次以查明配置省略的收集数；最终 2307。
- **超出用户“全量之外不额外请求”范围**：追加了五文件合并诊断（不是逐文件独立运行），仍复现同一 29 项；不得据此认定完全排除文件间串扰。本报告保留该偏离，不追加测试。
- 未修改业务、测试、基线；仅新增本文。未 push/merge。

## 剩余失败归因与最小修复域

以下为源码与 trace 支持的候选归因，不替代满足安全前置条件的冻结快照复跑。

| 组 | 数量 | 归因 | 最小修复域 | 是否需人决策 |
|---|---:|---|---|---|
| A | 1 | 外部 agent 身份预期 external，实际降级 local；可能触发 013 外联授权/降级门禁。仅凭身份断言无法断定门禁错误或旧 fixture 缺授权 | agent runtime/授权接线及该离线测试 fixture | 是：确认未授权 external 的预期，不得为绿灯绕过外联闸 |
| B | 11 | 013 `apply_profile_corrections` 新建 `_strong_intent`，`guard_filtered_profile` 先按整个结果保护，拒绝与当前值不同且未在本轮肯定重提的候选；旧测试仅要求 tombstone 阻止被删旧值、允许第三个新值，契约冲突 | `conversation/corrections.py`、`correction_guard.py` 及对应契约测试 | 是：强意图是否冻结整个字段（含列表新增项）还是只拦旧值；禁止直接移除保护 |
| C | 4 | prompt 构建查询城市支持信息，临时库未初始化 attractions，报 `sqlite3.OperationalError: no such table: attractions`，断言尚未运行。属于测试隔离/初始化依赖候选，不是确认锁失败的直接证据 | `tests/test_profile_corrections.py` fixture 与 `tests/conftest.py` 初始化契约；必要时城市查询空库容错 | 通常否；需先分清应初始化还是允许空库 |
| D | 12 | 旧 FakeLLM 提取不提供 013 mode judgment，orchestrator `action_non_task = turn_mode == MODE_NON_TASK` 隐藏/过滤工具；web_search 调用与预算断言因此为空；generate_itinerary 也未提供。不能靠默认授予任务模式修绿 | `conversation` mode/tool 兼容层、web_search 离线 fixture | 是：资讯检索能否在非任务模式执行；行程动作必须继续授权 |
| E | 1 | `/api/chat` 返回增加 013 的 mode/reason/needs_confirmation/confirmation_prompt/action_result，旧测试严格比较键集合失败 | chat 响应兼容契约、该测试期望；不应盲改 OpenAPI 基线 | 是：确认 additive 响应字段政策后定向修测试 |

A–E 共 29 项。全部在 T-U2D 历史 90 中已出现，但 B/D/E 与 013 变更/契约直接相关，不能归为无关历史债；C/A 的引入时间未证实。

### 逐项 nodeid

下表由本次真实 FAILED 清单生成，保留完整测试标识（移除 pytest 的断言摘要）。
| nodeid | 归因组 |
|---|---|
| `tests/test_agent_identity.py::test_external_agent_identity_keeps_kind` | A |
| `tests/test_correction_guard.py::test_tombstone_new_scalar_value_allowed` | B |
| `tests/test_correction_guard.py::test_tombstone_remove_value_blocks_only_deleted_item` | B |
| `tests/test_correction_guard.py::test_tombstone_replace_list_blocks_whole_old_list_items` | B |
| `tests/test_correction_guard.py::test_tombstone_clear_blocks_old_value_but_allows_new_value` | B |
| `tests/test_correction_guard.py::test_tombstone_clear_null_marker_does_not_block_new_values` | B |
| `tests/test_correction_guard.py::test_tombstone_clear_list_blocks_old_items_but_allows_new_items` | B |
| `tests/test_correction_guard.py::test_affirmative_remention_unblocks_removed_list_item` | B |
| `tests/test_correction_guard.py::test_guard_is_pure_and_deterministic` | B |
| `tests/test_correction_guard.py::test_real_glm_step4_sample_all_resurrections_blocked` | B |
| `tests/test_correction_guard.py::test_change_back_list_item_unblocks` | B |
| `tests/test_correction_guard.py::test_clear_old_values_never_resurrect_without_affirmative_remention` | B |
| `tests/test_profile_corrections.py::test_primary_confirm_lock_prevents_model_override_and_persists` | C |
| `tests/test_profile_corrections.py::test_primary_confirm_lock_reconfirm_and_clear` | C |
| `tests/test_profile_corrections.py::test_primary_confirm_lock_session_isolation_and_reset` | C |
| `tests/test_profile_corrections.py::test_primary_unconfirmed_keeps_original_merge_and_chat_behavior` | C |
| `tests/test_web_search_chat_tool.py::test_orchestrator_web_search_allowed_executes_with_two_llm_calls` | D |
| `tests/test_web_search_chat_tool.py::test_orchestrator_no_key_hides_tool_and_reasks_without_tools` | D |
| `tests/test_web_search_chat_tool.py::test_orchestrator_blocked_destination_filters_web_search` | D |
| `tests/test_web_search_chat_tool.py::test_chat_api_web_search_allowed_keeps_response_shape` | D |
| `tests/test_web_search_chat_tool.py::test_chat_api_search_cache_hit_after_chat` | D |
| `tests/test_web_search_chat_tool.py::test_chat_api_fourth_call_blocked_by_session_budget` | D |
| `tests/test_web_search_chat_tool.py::test_chat_api_upstream_failure_still_returns_200` | D |
| `tests/test_web_search_chat_tool.py::test_chat_api_not_configured_does_not_consume_budget` | E |
| `tests/test_web_search_chat_tool.py::test_chat_api_cache_hit_does_not_consume_budget` | D |
| `tests/test_web_search_chat_tool.py::test_chat_api_upstream_request_consumes_budget` | D |
| `tests/test_web_search_safety.py::test_safety_no_key_chat_hides_web_search_tool_and_skips_upstream` | D |
| `tests/test_web_search_safety.py::test_safety_chat_session_budget_three_blocks_fourth` | D |
| `tests/test_web_search_safety.py::test_safety_chat_daily_budget_twenty_blocks_21st` | D |

## 历史 90 项中本次已恢复的 61 项

仅证明本次全量未失败；恢复来自多包交付，不能逐项推断由某一个提交修复，也不能一概称为原先串扰。
- `tests/test_agent_identity.py::test_delegated_identity_has_all_fields`
- `tests/test_agent_identity.py::test_source_attached_to_message`
- `tests/test_agent_routing.py::test_api_chat_delegates_to_region_agent`
- `tests/test_agent_routing.py::test_delegated_to_hidden_from_profile`
- `tests/test_agent_routing.py::test_delegated_to_cleared_on_next_turn`
- `tests/test_agent_routing.py::test_delegated_to_cleared_when_switching_to_itinerary`
- `tests/test_evidence_api.py::test_existing_openapi_paths_contract_unchanged`
- `tests/test_guidance_enforcement.py::test_guided_reply_prompt_appends_strategy_instructions`
- `tests/test_guidance_enforcement.py::test_pure_destination_question_replaced_with_options`
- `tests/test_guidance_enforcement.py::test_baseline_keeps_violating_reply`
- `tests/test_guidance_enforcement.py::test_intercepted_tool_reask_no_violation_in_guided`
- `tests/test_guidance_enforcement.py::test_intercepted_tool_reask_compliant_reply_kept`
- `tests/test_guidance_enforcement.py::test_final_fallback_reply_enforced_in_guided`
- `tests/test_guidance_enforcement.py::test_baseline_final_fallback_unchanged`
- `tests/test_guidance_enforcement.py::test_region_agent_reply_not_overridden`
- `tests/test_guidance_enforcement.py::test_region_agent_degraded_falls_back_to_enforced_local_reply`
- `tests/test_guidance_enforcement.py::test_guidance_mode_respects_config_default`
- `tests/test_guidance_eval_cli.py::test_report_pairing_rendering_and_privacy`
- `tests/test_guidance_eval_cli.py::test_record_replay_stays_offline`
- `tests/test_guidance_real_patterns.py::test_baseline_orchestrator_keeps_r2_reply_and_guided_replaces_without_extra_calls`
- `tests/test_memory_auto_extract.py::test_login_chat_auto_extracts_pending_candidates_only`
- `tests/test_memory_auto_extract.py::test_anonymous_chat_zero_extract_zero_db_write`
- `tests/test_memory_auto_extract.py::test_config_global_switch_off_disables_auto_extract`
- `tests/test_memory_auto_extract.py::test_user_switch_off_disables_only_self`
- `tests/test_memory_auto_extract.py::test_auto_extract_rate_limit_blocks_extract_but_chat_still_200`
- `tests/test_memory_auto_extract.py::test_auto_extract_exception_is_swallowed`
- `tests/test_memory_auto_extract.py::test_explicit_dislike_creates_pending_avoid_only`
- `tests/test_memory_auto_extract.py::test_explicit_avoid_merges_with_confirmed_memory_no_overwrite`
- `tests/test_memory_auto_extract.py::test_explicit_pace_and_interest_examples`
- `tests/test_memory_auto_extract.py::test_ordinary_visit_intent_not_captured_explicitly`
- `tests/test_memory_auto_extract.py::test_explicit_sensitive_digit_and_overlong_targets_skipped`
- `tests/test_memory_auto_extract.py::test_explicit_respects_switch_limiter_and_anonymous`
- `tests/test_memory_auto_extract.py::test_explicit_rejected_same_value_not_revived`
- `tests/test_memory_auto_extract.py::test_explicit_merge_preserves_profile_field_items`
- `tests/test_memory_auto_extract.py::test_explicit_renshao_not_misclassified_as_avoid`
- `tests/test_memory_auto_extract.py::test_owner_avoid_noise_and_relay_cases_produce_no_candidate[\u4ed6\u8ba8\u538c\u6324\u5730\u94c1]`
- `tests/test_memory_auto_extract.py::test_owner_avoid_noise_and_relay_cases_produce_no_candidate[\u5979\u4e0d\u559c\u6b22\u6392\u961f]`
- `tests/test_memory_auto_extract.py::test_owner_avoid_noise_and_relay_cases_produce_no_candidate[\u53d7\u4e0d\u4e86\u6211\u5ba4\u53cb]`
- `tests/test_memory_auto_extract.py::test_owner_avoid_noise_and_relay_cases_produce_no_candidate[\u6211\u4e0d\u662f\u4e0d\u559c\u6b22\u535a\u7269\u9986]`
- `tests/test_memory_auto_extract.py::test_owner_avoid_noise_and_relay_cases_produce_no_candidate[\u6211\u4e0d\u8ba8\u538c\u65e9\u8d77]`
- `tests/test_memory_auto_extract.py::test_owner_avoid_noise_and_relay_cases_produce_no_candidate[\u4ed6\u8ba9\u6211\u8bb0\u4f4f\u4ed6\u559c\u6b22\u65e9\u8d77]`
- `tests/test_memory_auto_extract.py::test_owner_avoid_noise_and_relay_cases_produce_no_candidate[\u4f60\u8bb0\u4f4f\u6211\u4e0d\u662f\u4e0d\u559c\u6b22\u535a\u7269\u9986]`
- `tests/test_memory_auto_extract.py::test_owner_relay_utterance_produces_no_interests_or_avoid`
- `tests/test_memory_auto_extract.py::test_owner_shopping_store_pair_both_produce_clean_avoid[\u5343\u4e07\u4e0d\u8981\u53bb\u8d2d\u7269\u5e97]`
- `tests/test_memory_auto_extract.py::test_owner_shopping_store_pair_both_produce_clean_avoid[\u5343\u4e07\u522b\u53bb\u8d2d\u7269\u5e97]`
- `tests/test_memory_auto_extract.py::test_remind_umbrella_still_zero_output[\u522b\u5fd8\u5e26\u4f1e]`
- `tests/test_memory_auto_extract.py::test_remind_umbrella_still_zero_output[\u522b\u5fd8\u4e86\u5e26\u4f1e]`
- `tests/test_memory_auto_extract.py::test_refresh_candidates_failure_still_runs_explicit_in_thread`
- `tests/test_memory_auto_extract.py::test_r2_interpersonal_targets_strip_my_prefix_and_skip[\u53d7\u4e0d\u4e86\u6211\u7537\u670b\u53cb-\u7537\u670b\u53cb]`
- `tests/test_memory_auto_extract.py::test_r2_interpersonal_targets_strip_my_prefix_and_skip[\u53d7\u4e0d\u4e86\u6211\u540c\u4e8b-\u540c\u4e8b]`
- `tests/test_memory_auto_extract.py::test_r2_interpersonal_targets_strip_my_prefix_and_skip[\u53d7\u4e0d\u4e86\u6211\u670b\u53cb-\u670b\u53cb]`
- `tests/test_memory_auto_extract.py::test_r2_interpersonal_targets_strip_my_prefix_and_skip[\u53d7\u4e0d\u4e86\u6211\u5ba4\u53cb-\u5ba4\u53cb]`
- `tests/test_memory_auto_extract.py::test_r2_remember_double_negative_not_polluting_interests`
- `tests/test_openapi_contract.py::test_openapi_matches_baseline`
- `tests/test_orchestrator.py::test_intercepted_tool_triggers_reask_without_tools`
- `tests/test_orchestrator.py::test_fallback_reply_when_content_empty_and_no_tools`
- `tests/test_session_corrections_api.py::test_corrections_then_chat_does_not_resurrect_old_values`
- `tests/test_session_known_info_api.py::test_chat_response_fields_unchanged`
- `tests/test_simulation_harness.py::TestTerminalReasons::test_ready_proposed`
- `tests/test_web_search_chat_tool.py::test_chat_api_non_dict_args_returns_200_without_web_search[raw_args0]`
- `tests/test_web_search_chat_tool.py::test_chat_api_non_dict_args_returns_200_without_web_search[x]`

## 证据路径

以下均为本机路径，未粘贴日志全文。

- `C:/Users/mengzhe/AppData/Local/Temp/opencode/audit-full-rerun.log`：本次全量进度、29 项 trace 与 FAILED 清单。
- `C:/Users/mengzhe/AppData/Local/Temp/opencode/audit-solo-clusters.log`：追加五文件合并诊断（越界项，非正式验收）。
- `C:/Users/mengzhe/AppData/Local/Temp/opencode/audit-hash-pre-20261230-011014.txt`：执行前 625 项 SHA-256。
- `C:/Users/mengzhe/AppData/Local/Temp/opencode/audit-hash-post.txt`、`audit-hash-diff.txt`：事后及差异，仅 sessions.md。
- `C:/Users/mengzhe/AppData/Local/Temp/opencode/audit-status-pre-20261230-011014.txt`、`audit-status-post.txt`：工作区状态。
- `C:/Users/mengzhe/AppData/Local/Temp/opencode/audit-restored-nodeids.txt`：历史90减当前29的61项。
- `C:/Users/mengzhe/AppData/Local/Temp/opencode/T-U2D-fix.log:2850-2941`：历史90项。
- `specs/013-two-repo-integration/orchestration-compat-audit.md`：R5b-A 16项历史归因。

## 建议修复顺序

1. **先重做安全审计前置条件**：独占冻结快照；进程级 .env 屏蔽、禁网、LLM拒真/FakeLLM、主库连接拒绝、完整 tracked+untracked 受保护清单；仅跑一次用户要求的全量。当前报告不替代该门禁。
2. C（4项）：先恢复临时库测试初始化，解除断言前异常。
3. B（11项）：由负责人确认强意图与旧 tombstone 契约边界，再最小修复，保护 013 不被回退。
4. D（12项）：确认资讯检索/任务动作分界，修 mode fixture 或兼容逻辑；不得给无判断请求隐式动作授权。
5. A（1项）：核对 external 授权降级预期，保留外联门禁。
6. E（1项）：按已批准 additive 响应契约更新严格键集合测试；无批准不改基线。
