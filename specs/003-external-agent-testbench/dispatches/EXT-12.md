# EXT-12：003 机构外站智能体测试台规格归档

- **状态**：外部线·已完成（PR #13 已 squash 合并，Issue #12 已关闭）
- **外部 PR**：https://github.com/puremapping/wtt_refactored/pull/13 （3 文件 +109/−0，verify pass，任务书 `PR-13-review.md`）
- **Issue**：https://github.com/puremapping/wtt_refactored/issues/12
- **写域**：仅新增 `specs/003-external-agent-testbench/{plan.md,tasks.md,validation-evidence.md}`；禁改代码、测试、docs 与既有 specs
- **判据摘要**：基于已合并的 PR #6 与 Issue #4 核心规格，tasks.md 全勾 [X] 并对应 10 条判据；plan.md 记录架构与写域决策；validation-evidence.md 用最新 main 真实 CI/测试数字；无本机绝对路径或密钥，统一 `[LOCAL_TMP]` 占位。
- **交付**：基于最新 origin/main 开 `feat/issue-12` 提 PR 到 main，正文写 `Refs #12`，禁直推 main/禁自合并，附文件清单与证据来源。
