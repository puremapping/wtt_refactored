# EXT-10：/api/recommend 归一化口径统一（M3）

- **状态**：外部线·已完成（PR #18 已 squash 合并，Issue #10 已关闭）
- **Issue**：https://github.com/puremapping/wtt_refactored/issues/10
- **写域**：`app/routers/itinerary.py`、`app/services/recommend.py`、`tests/test_recommend_hardening.py`、`tests/test_recommend_p2.py`
- **判据摘要**：intensity/top_k 路由层与 service 层统一由单一归一化函数处理；参数矩阵覆盖 None/缺失/0/负数/超上界/字符串数字/小数/布尔值/对象；响应键集合与 OpenAPI baseline 不变；全离线全绿。
- **交付**：基于最新 origin/main 开 `feat/issue-10` 提 PR 到 main，正文写 `Refs #10`，禁直推 main/禁自合并，附验证报告与文件清单。
