# EXT-4：003 机构外站智能体接入测试台（强制测试）· 外部线任务书副本

- **状态**：外部线·已完成（PR #6 已 squash 合并）
- **GitHub Issue**：https://github.com/puremapping/wtt_refactored/issues/4
- **外部 PR**：https://github.com/puremapping/wtt_refactored/pull/6 （`feat/issue-4`，审查 `PR-6-review.md` 打回 → `PR-6-review-r2.md` 通过，verify pass，CODEOWNER approve + squash merge 2026-12-26 08:15Z）
- **发起**：2026-12-26（用户选定外派 003 强制测试台）
- **规格依据**：本机 `specs/003-external-agent-testbench/spec.md`（Draft，2026-12-24；含「强制测试」澄清：未通过测试不允许保存关键配置修改，线上继续用原配置）；该草稿尚未进入远端 main，故 Issue 正文已自包含需求。

## 目标与写域
- 目标：为 `kind=external` 外站智能体做机构专用测试台 + 服务端发布/保存硬门禁。
- 允许新增：`app/services/agent_testbench.py`、`tests/test_agent_testbench.py`、`web/tests/agent-testbench.test.js`、`docs/design/DESIGN-agent-testbench.md`
- 允许修改：`app/routers/agents.py`、`app/services/agents.py`、`app/services/agent_runtime.py`、`app/services/agent_protocols.py`、`web/console.html`、`web/src/console.js`、`web/src/console.css`、`tests/baseline/openapi-baseline.json`（仅 additive 新增本特性 path）
- 禁改：`app/core/db.py`、`app/core/config.py`、`app/main.py`、`app/templates/**`、`app/static/**`、`web/me.html`、`web/chat.html`、`web/src/app.js`、`specs/**`、`docs/decisions.md`、`docs/README.md`、`.github/workflows/**`、既有测试文件（避免与本机 010 线及 N2 甲冲突）。
- 实现约束：测试状态表在 `agent_testbench.py` 内用动态 `db.connect` + 建表兜底；配置项用 `getattr` 动态读取。

## 验收判据（Issue 正文 10 条）
1. 仅已登录 agency 同团队可调用，401/403/404 且外呼 0 次。
2. 非法地址/协议/测试问题空或超 2000 字/非字符串鉴权 → 400 且外呼 0。
3. 当前表单有效配置（含未保存修改），不写草稿、不改发布状态、不建会话；复用正式协议构造/鉴权头/20 秒超时/1 MiB 上限；六类异常可区分。
4. 鉴权三态纳入配置指纹；响应与状态日志零凭证明文；不持久保存测试问题与回答原文。
5. 按团队限流默认 20 次/分，超限 429 且外呼 0。
6. `(team_id, 配置指纹)` 持久状态，重启可读；指纹对 endpoint/protocol/有效鉴权/region 敏感，名称描述不敏感；同配置重测失败记最新失败。
7. 服务端发布硬门禁：未测/失败/关键配置变更/跨团队记录拒绝，最新通过放行；内置不受影响；既有已发布不自动下架。
8. 已发布智能体关键配置未测通整条保存拒绝、线上保持不变；测通后保存生效；仅非关键字段随时可保存。
9. `/console` 表单一次点击测试、测试中禁用重复、结果面板（含 Coze 未实测提示）与发布提示；7 入口 HTML 集合不变。
10. 默认测试 100% 离线（假外站/MockTransport），`data/wtt.db` 前后不存在或字节不变；OpenAPI baseline 仅 additive 更新，不绕过契约测试。

## 验证命令
- `.venv/Scripts/python.exe -m pytest tests/ products/miniapp/mvp/tests/ -o addopts="" -q`
- `node --test web/tests/*.test.js`
- `pnpm --dir web install --frozen-lockfile`、`pnpm --dir web build`
- `pytest tests/test_openapi_contract.py tests/test_frontend_contract.py`

## 交付要求
基于最新 `origin/main` 开分支 `feat/issue-4`，向 `puremapping/wtt_refactored` 的 `main` 提 PR，正文写 `Refs #4`；禁直推 main、禁改 main、禁自我合并；附本地验证报告与文件改动清单。

## 台账规则
- 不主动轮询 GitHub；人告知被认领或 PR 提上来时，用 `gh pr list/view/checks/diff` 核对 CI 与写域白名单，出 `specs/003-external-agent-testbench/dispatches/PR-<n>-review.md`，派本机 reviewer 审；全过后走弹窗批准与 squash 合并。
