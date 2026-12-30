# PR #6 审查任务书（Issue #4 外部线 · 003 机构外站智能体接入测试台）

- **PR**：https://github.com/puremapping/wtt_refactored/pull/6 （`feat/issue-4` → `main`，作者 `weige881`）
- **关联 Issue**：#4（任务书副本 `specs/003-external-agent-testbench/dispatches/EXT-4.md`，10 条机检验收判据 + 写域白名单）
- **CI**：`verify` 当时 `pending`（actions/runs/51918511718）；PR 正文自报全量 pytest **1836 passed / 2 failed / 1 warning**，node **79 pass**，build 通过，契约 14 passed。
- **完整 diff 文件（只读）**：`C:/Users/mengzhe/.local/share/opencode/shell/f96007ea1755074136c3ffac297c2aa785ed655b/sh_2b15ba679001QYvyDkRuqWeq9y.out`（`gh pr diff 6` 原文，约 1825 行；请分段读完，重点文件均已包含）

## 写域白名单核对（Issue #4）
允许新增 4：`app/services/agent_testbench.py`、`tests/test_agent_testbench.py`、`web/tests/agent-testbench.test.js`、`docs/design/DESIGN-agent-testbench.md`
允许修改 8：`app/routers/agents.py`、`app/services/agents.py`、`app/services/agent_runtime.py`、`app/services/agent_protocols.py`、`web/console.html`、`web/src/console.js`、`web/src/console.css`、`tests/baseline/openapi-baseline.json`
PR 实际改动 **恰 12 文件**，与白名单完全一致；禁改路径（含 `app/core/db.py`、`app/core/config.py`、`app/main.py`、`app/templates/**`、`app/static/**`、`specs/**`、既有测试文件、`.github/workflows/**`）均未触碰。

## 逐条判据核对要点（请对照 diff 原文逐条给结论）
1. **FR-001 权限**：`/api/agents/test` `require_user` + `_require_agency`；未登录 401、非 agency 403、跨团队/不存在 404；被拒请求零外呼（`test_only_own_agency_can_probe`）。
2. **FR-002 输入校验**：合法 http/https、协议白名单、问题 1–2000 字、auth 非字符串/null 400；非法输入零外呼（`test_invalid_input_no_request`）。注意 `is_valid_endpoint` 改为 `urlsplit` 并校验 `.port`、反斜杠、空白、用户名，且不跟随重定向（`_NoRedirect`）。
3. **FR-003/004 生产等价**：`ExternalAgent._request` 被 `probe` 与 `answer` 共用（协议构造、Authorization、20 秒超时、1 MiB+1 字节上限）；`probe` 只返回固定结果码，不外泄上游正文；`strict=True` 严格解析区分格式错误与空回答。
4. **FR-005 结果分类与前端**：`passed`/`timeout`/`network_error`/`http_error`/`empty_answer`/`invalid_response`/`too_large`（含地址非法 400）；`web/console.html` + `web/src/console.js|css` 一次点击测试、测试中禁用重复与保存、结果面板显示原因/耗时/时间、Coze 未实测提示、发布按钮与 `test_status` 一致；7 入口 HTML 集合不变（`web/tests/agent-testbench.test.js` 7 项）。
5. **FR-006/007 凭证脱敏与三态**：`fingerprint` 用 `config.SECRET_KEY` 对 `endpoint/protocol/auth/region`（Coze 含 `external_id`）做 HMAC-SHA256；响应/状态/日志无凭证明文、无测试问题与回答原文；省略 auth 复用、非空覆盖、空串清除；`auth` 控制字符/非 ASCII 400。
6. **FR-008 团队限流**：`agent_test_attempts` 表在 `BEGIN IMMEDIATE` 短事务中清理 60 秒窗口并按团队计数，默认 20（`config.AGENT_TEST_RATE_PER_MIN`），超限 429 且零外呼；失败也计次。
7. **FR-009 状态持久化与并发**：`agent_test_results` 按 `(team_id, fingerprint)` 保存最近一次结论（attempt_id/code/elapsed_ms/tested_at），动态建表，重启可读（`test_new_form_can_be_tested_before_create_and_reused_after_restart` 用子进程复验）；`attempt_id` 单调递增保证先发后到旧响应不覆盖新结论（`test_slow_earlier_success_cannot_replace_newer_failure`）。
8. **FR-010/011/013 硬门禁**：`publish_agent` 与 `update_agent` 均在 `BEGIN IMMEDIATE` 写事务内 `require_pass`；关键配置变更（endpoint/protocol/有效 auth/region）使指纹变化，未测通拒绝整次更新、线上配置与发布状态不变；非关键字段（名称/描述）不失效；内置不受影响；既有已发布不自动下架；同配置重测失败撤销通过。
9. **FR-012 `/console` 页面**：测试问题、测试按钮、结果面板、发布提示；`formRequest`/`listVersion` 处理并发与关闭弹窗后旧响应。
10. **FR-014 离线与契约**：测试用注入 opener / 本机回环假站 / 内存 DOM，拦截 `socket.getaddrinfo` 禁止外网；OpenAPI baseline 仅 additive 新增 `/api/agents/test` 一个 path（+127/-0），`test_openapi_contract.py` + `test_frontend_contract.py` 14 passed 无 skip。

## 必须重点判定的合并阻塞
PR 正文自报**全量 pytest 有 2 项既有测试失败**（作者按写域限制未修改它们）：
- `tests/test_agent_runtime.py::test_create_and_route_external_end_to_end`（未测时服务层 `ok=false`）
- `tests/test_console_agents.py::test_publish_external_without_prompt_succeeds`（未测时 API 400）

GitHub `verify` CI 跑全量 pytest，因此这 2 项会令 CI 失败。请判定：
- 这是否属于「强制测试」门禁带来的**预期旧用例失效**（即门禁实现正确、旧用例假设过期），以及
- 放行合并是否需要先扩大写域允许外部作者更新这 2 个旧测试（在其发布步骤前补一次离线成功试调），或由本机后续跟进修复。

## 其他需审查的潜在问题
- `create_agent` 对 external 改用 `checked_protocol`（未知协议从原来回落 generic 改为抛 ValueError）是否破坏既有测试/契约。
- `agent_protocols.py` 的 `strict` 分支对正式对话（strict=False）是否保持完全兼容。
- `update_agent` 中 `BEGIN IMMEDIATE` 对 `cur.rowcount`、事务提交与异常处理的影响。
- `attach_status` 使用 `external[0]["team_id"]` 的前提是否总成立（单团队列表/详情）。
- 任何越界改动、真实密钥/占位符泄漏、SSRF 边界与文档一致性（Issue #4 假设明确「是否禁止私网/回环属后续安全专项，不在本规格改变默认行为」）。

## 回报格式
结论（通过 / 打回 + 逐条判据核对 + 2 项旧测试失败的归因与处置建议）→ 证据路径（文件:行号 / diff 位置）→ 下一步建议（是否可 approve/merge，是否需先补修 2 项旧测试）。
