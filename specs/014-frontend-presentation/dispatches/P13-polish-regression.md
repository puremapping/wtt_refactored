# P13 · 014 契约收口与全量回归

- **对应任务**：T030–T032（Phase 7 Polish）
- **目标**：7 入口与 53 路径契约复核、按 quickstart 全量回归并归档证据、人工验收准备。
- **写域**：只读业务/测试/baseline；仅新增 `specs/014-frontend-presentation/validation-evidence.md` 与 Temp 证据；OpenAPI baseline 零改动（天气 3 路径 4 操作已由 013 T-P1 同步，014 不新增后端路径）。
- **依赖**：P9（US1 收口）、P10（US2）、P11（US3）、P12（US4）全部合并验收。
- **验收**：`pytest tests/test_frontend_contract.py tests/test_openapi_contract.py -q` 全绿；`pnpm --dir web build`、`node --test web/tests/*.test.js` 全绿；严格隔离全量 `pytest tests/ products/miniapp/mvp/tests/ -o addopts="" -q`（精确放行测试自身 127.0.0.1/::1 回环 HTTP 与 stdlib socketpair，其余外网/DNS/真实 OpenAI/工作区 SQLite/.env 读取全拒；15 分钟硬停，不自行重跑）；主库与 `.env` hash 留证；已知守卫误拦与任何残留失败逐项如实归因，不宣称全绿、不放宽断言。
- **人工验收**：按宪法 v1.1.0 报明模型（glm-4-flash）、预计用量（单轮数百 tokens，由用户操作产生）与隔离演示库；或记录人批豁免；人工验收不预设台词/步骤/预期。
- **硬约束**：不联网（除精确回环）、不读 `.env` 内容、不删库、不 commit/push、不派子代理；证据留 `Temp/opencode/014-final/`。
- **回报**：结论（passed/failed 计数与残留归因）→ 证据路径 → 下一步。
