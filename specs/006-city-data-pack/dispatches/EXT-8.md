# EXT-8：真实路线距离与耗时离线底座（M4/F0/M6）

- **状态**：外部线·已完成（PR #17 已 squash 合并，Issue #8 已关闭）
- **Issue**：https://github.com/puremapping/wtt_refactored/issues/8
- **写域**：新增 `app/services/route_estimate.py`、`tests/test_route_estimate.py`；修改 `app/services/itinerary_flow.py`、`tests/test_itinerary_algo.py`、`tests/test_itinerary_endpoint.py`
- **判据摘要**：RouteProvider 接口 + 距离/耗时/来源标记；失败/超时/非法响应/provider 缺失降级直线估算；离线单测覆盖成功与异常；`/api/chat`、`/api/itinerary` 与 OpenAPI baseline 不变；本轮不选服务、不联调真实路线、不用真实密钥。
- **交付**：基于最新 origin/main 开 `feat/issue-8` 提 PR 到 main，正文写 `Refs #8`，禁直推 main/禁自合并，附验证报告与文件清单。
