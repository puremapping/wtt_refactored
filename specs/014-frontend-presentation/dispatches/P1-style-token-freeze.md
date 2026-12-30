# P1 · 公共样式 token 冻结

- **对应任务**：T003（Phase 2 Foundational）
- **目标**：确认并冻结 `web/src/style.css` 中 `:root` 单点纸色深绿 token 与公共样式变量，供 014 各入口复用；不改变已验收视觉基线。
- **写域**：仅允许修改 `web/src/style.css`（唯一写入者）；禁止改其他 CSS/JS/HTML、测试、配置。
- **验收判据**：
  1. `:root` 为纸色深绿 token 唯一单点定义；无新增独立 `:root` 或旧蓝旧灰生效规则。
  2. 014 新增控件所需公共变量（卡片、按钮状态、聚焦环等）在 `:root` 中有明确命名可复用；不改动既有色值与 WCAG 对比度基线。
  3. `pnpm --dir web build` exit 0；`node --test web/tests/*.test.js` 全绿；前端契约测试通过。
- **验证命令**：`pnpm --dir web build`、`node --test web/tests/*.test.js`、`pytest tests/test_frontend_contract.py -q`。
- **体量估计**：≤10 分钟；单文件、改动面小，避免与 US 任务写域冲突。
- **依赖**：无（与 P0、P2 写域互斥，可同批并行）。
- **硬约束**：不改后端、不联网、不 commit/push。
- **回报格式**：结论 → 证据路径 → 下一步建议；禁粘长日志与代码全文。
