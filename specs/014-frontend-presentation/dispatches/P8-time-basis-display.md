# P8 · 用时参考呈现核对（US1）

- **对应任务**：T010（Phase 3 User Story 1）
- **目标**：在 `web/src/trip-map.js` 与 `web/src/trip-model.js` 核对站点顺序与用时参考呈现，标注为「用时参考」，不冒充精准路线。
- **写域**：仅允许修改 `web/src/trip-map.js`、`web/src/trip-model.js`；禁止改其他 JS/CSS/HTML、测试、配置。
- **验收判据**：
  1. 按 `data-model.md`「行程表呈现对象.time_basis」呈现「用时参考」；若有精准路线结果，逐段标注真实来源，不与参考值混淆。
  2. 站点顺序与地图标记一致；不改既有地点数据与跨城隔离语义。
  3. T010 相关断言转绿；`pnpm --dir web build` exit 0。
- **验证命令**：`node --test web/tests/g4-actions-014.test.js`、`pnpm --dir web build`。
- **体量估计**：≤8 分钟；两文件小改动。
- **依赖**：P4 完成；与 P5、P6、P7 写域互斥可同批并行。
- **硬约束**：不联网、不读 `.env`、不改后端、不 commit/push。
- **回报格式**：结论 → 证据路径 → 下一步建议；禁粘长日志与代码全文。
