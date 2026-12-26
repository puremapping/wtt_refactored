# 003 机构外站智能体接入测试台 · 验收清单

以下编号逐项对应 [Issue #4](https://github.com/puremapping/wtt_refactored/issues/4) 的 10 条验收判据。全部实现来自 [PR #6](https://github.com/puremapping/wtt_refactored/pull/6)，[Issue #12](https://github.com/puremapping/wtt_refactored/issues/12) 仅归档。后端用例名均可在[测试台回归测试](../../tests/test_agent_testbench.py)中查找。

## 试调与隔离

- [X] **01 权限** · PR #6 仅允许已登录的同团队 agency 试调。未登录 401、非机构 403、跨团队 404，外呼均为 0 次。对应 `test_only_own_agency_can_probe`。
- [X] **02 参数** · PR #6 拒绝非法地址、未知协议、空白或超过 2000 字的问题、非字符串或非法鉴权。返回 400，外呼 0 次。对应 `test_invalid_input_no_request`。
- [X] **03 当前表单试调** · PR #6 使用未保存的有效配置及正式协议和鉴权头，不写草稿、不改发布状态、不建会话。超时 20 秒、上限 1 MiB，区分地址非法、超时、HTTP 错误、空回答、格式错误和超限。对应 `test_unsaved_form_over_real_loopback_http`、`test_failed_retest_revokes_previous_pass`。
- [X] **04 鉴权和隐私** · PR #6 将复用、新值、清空解析为有效鉴权后纳入 HMAC-SHA256 指纹。响应、状态和日志无凭证明文，不持久化测试问题或回答原文。对应 `test_auth_states_and_no_credential_or_content_in_results`。
- [X] **05 团队限流** · PR #6 默认每团队每分钟 20 次，跨用户和智能体共享。超限 429 且外呼 0 次。对应 `test_rate_limit_shared_by_team_not_by_agent_or_user` 和 `test_rate_limit_reads_current_config_and_counts_failed_probes`。

## 结论与写入

- [X] **06 状态持久化** · PR #6 按团队和配置指纹存储，重启可读。地址、协议、有效鉴权或地区变化要求匹配新指纹，改名或修改描述不影响结论。重测失败撤销通过，旧响应不能覆盖新结论。对应 `test_new_form_can_be_tested_before_create_and_reused_after_restart`、`test_each_effective_change_requires_its_own_pass`、`test_slow_earlier_success_cannot_replace_newer_failure`。
- [X] **07 发布门禁** · PR #6 在写事务内检查必填项及本团队当前配置的最新通过记录。未测、失败、未知结果、变更未重测和跨团队记录均不能放行。内置智能体不受影响，既有已发布外站不自动下架。对应 `test_publish_requires_own_team_pass_and_existing_fields`、`test_unknown_stored_result_is_safe_and_blocks_publish`。
- [X] **08 线上编辑门禁** · PR #6 在写事务内校验已发布外站的新配置，未通过则拒绝整条保存，线上配置与发布状态不变。通过后可保存，仅改名称或描述无需重测。对应 `test_published_agent_rejects_entire_edit_until_success`。

## 控制台与回归

- [X] **09 控制台** · PR #6 在 `/console` 提供问题输入、单击试调、重复提交保护、结果与失败原因、耗时、时间、Coze 未实测提示及发布提示，保留原有 7 个 HTML 入口。对应[控制台 7 项测试](../../web/tests/agent-testbench.test.js)与[前端契约](../../tests/test_frontend_contract.py)。
- [X] **10 离线及契约** · PR #6 的测试使用临时 SQLite、回环假站和注入传输，零真实外网、模型及配额请求。原库未改变，OpenAPI 基线仅增 `POST /api/agents/test`。对应[OpenAPI 契约](../../tests/test_openapi_contract.py)、[运行时测试](../../tests/test_agent_runtime.py)和[控制台接口测试](../../tests/test_console_agents.py)。

[架构决策](plan.md) · [验证数字与来源](validation-evidence.md)
