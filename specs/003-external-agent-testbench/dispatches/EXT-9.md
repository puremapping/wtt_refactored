# EXT-9：外站地址安全黑名单与错误体脱敏（M5）

- **状态**：外部线·已完成（PR #16 已 squash 合并，Issue #9 已关闭）
- **Issue**：https://github.com/puremapping/wtt_refactored/issues/9
- **写域**：`app/services/agent_runtime.py`、`tests/test_external_agent_hardening.py`、`tests/test_agent_runtime.py`、`tests/test_agent_testbench.py`
- **判据摘要**：生产 opener 拒私网/回环/云元数据地址且零外呼（已合并的回环假站用例需迁移为注入 opener 或受控开关，不得放宽生产黑名单）；合法公网地址不变；HTTPError 错误体限读与截断脱敏、不回显鉴权；全离线全绿。
- **交付**：基于最新 origin/main 开 `feat/issue-9` 提 PR 到 main，正文写 `Refs #9`，禁直推 main/禁自合并，附验证报告与文件清单。
