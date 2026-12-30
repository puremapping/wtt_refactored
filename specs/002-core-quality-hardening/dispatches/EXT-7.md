# EXT-7：小程序画像与行程端到端注入（M8/M1/M2/F0）

- **状态**：外部线·已完成（PR #19 已 squash 合并，Issue #7 已关闭）
- **Issue**：https://github.com/puremapping/wtt_refactored/issues/7
- **写域**：`products/miniapp/mvp/platform/server.py`、`products/miniapp/mvp/tests/test_context_hardening.py`、新增 `products/miniapp/mvp/tests/test_profile_itinerary_injection.py`；`app/**`、`web/**` 仅只读
- **判据摘要**：结构化画像/行程注入且读回一致；D1 原话不出平台（无 messages/prompt 原文/手机号/身份证）；非法输入 400 零半写；跨用户/会话拒绝；全离线且 `data/wtt.db` 不受影响。
- **交付**：基于最新 origin/main 开 `feat/issue-7` 提 PR 到 main，正文写 `Refs #7`，禁直推 main/禁自合并，附验证报告与文件清单。
