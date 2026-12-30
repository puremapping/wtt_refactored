# P5 · 生成/重新生成入口与假设说明（US1）

- **对应任务**：T007（Phase 3 User Story 1）
- **目标**：在 `web/src/g4-cards.js` 实现常驻生成/重新生成入口与假设说明呈现；不改 `web/src/app.js`。
- **写域**：仅允许修改 `web/src/g4-cards.js`（唯一写入者）；禁止改其他 JS/CSS/HTML、测试、配置。
- **验收判据**：
  1. 无行程时显示「生成行程」、已有行程时文案变「重新生成行程」，点击真实触发对应动作（不出现无效果控件）。
  2. 呈现 `data-model.md`「行程表呈现对象.assumptions」假设说明，不伪装成已确认事实；按 `contracts/frontend-presentation-contracts.md` §2 对接。
  3. 文本转义防注入；`node --test web/tests/g4-actions-014.test.js` 中 T007 相关断言转绿；`pnpm --dir web build` exit 0。
- **验证命令**：`node --test web/tests/g4-actions-014.test.js`、`pnpm --dir web build`。
- **体量估计**：≤12 分钟；单文件写域。
- **依赖**：P4 完成；与 P6、P7、P8 写域互斥可同批并行。
- **硬约束**：不联网、不读 `.env`、不改后端与契约基线、不 commit/push。
- **回报格式**：结论 → 证据路径 → 下一步建议；禁粘长日志与代码全文。
