# P6 · 拖拽改序与确认弹窗（US1）

- **对应任务**：T008（Phase 3 User Story 1）
- **目标**：在 `web/src/trip-view.js` 实现行程站点拖拽改序与等价上下移动、手动强意图回传、模型覆盖确认弹窗。
- **写域**：仅允许修改 `web/src/trip-view.js`（唯一写入者）；禁止改其他 JS/CSS/HTML、测试、配置。
- **验收判据**：
  1. 拖拽改序与上下移动均可用；按 `data-model.md`「行程表呈现对象.stops」「行程表呈现对象.user_overrides」回传手动强意图并带时间戳，按 `(名称, 城市)` 不串跨城同名。
  2. 收到 `data-model.md`「模式与动作呈现状态.needs_confirmation」时弹确认；未确认不改手动顺序，确认后才应用。
  3. 窄屏可用；文本转义防注入；T008 相关断言转绿；`pnpm --dir web build` exit 0。
- **验证命令**：`node --test web/tests/g4-actions-014.test.js`、`pnpm --dir web build`。
- **体量估计**：≤12 分钟；单文件写域。
- **依赖**：P4 完成且 P1 的确认弹窗公共样式可用；与 P5、P7、P8 写域互斥可同批并行。
- **硬约束**：不联网、不读 `.env`、不改后端、不 commit/push。
- **回报格式**：结论 → 证据路径 → 下一步建议；禁粘长日志与代码全文。
