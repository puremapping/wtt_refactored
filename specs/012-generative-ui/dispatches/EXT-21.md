# EXT-21：G4 生成式 UI 与视觉规范（设计 · 技术路线自选 · 需人评审）

- **状态**：外部线·设计草案已合并归档（PR #24 已合并，Issue #21 已关闭；实现待人工拍板 A1–A4 后另立项）
- **Issue**：https://github.com/puremapping/wtt_refactored/issues/21
- **属性**：设计；**执行控制**：需人评审（第一阶段只交方案文档 PR 或 Issue 评论出稿，不写生产代码，人评审后才进开发）
- **写域（设计阶段）**：仅新增 `docs/design/DESIGN-g4-ui-draft.md`；禁改代码、测试、OpenAPI baseline、CI 与既有 specs/docs
- **判据摘要**：至少 2 种候选技术路线对比与自选推荐（不执行模型产 HTML/JSX 执行面，不整体引入 React/CopilotKit 重框架）；首批卡片范围与降级规则（可参考复刻 layla.ai 卡片呈现与交互质感）；量化视觉 tokens（色板比例、字体层级、间距/圆角、对比度 ≥4.5:1、焦点态、reduced-motion）+ 原生 CSS/JS 微交互；服务端/前端职责边界
- **参考资料**：远端 `main` 已有 `project-plan.md`、`docs/research/generative-ui-intelligent-ui-open-source-research-2026-12-24.md`、`docs/research/x-collection-genui-frontend-design-2026-12-26.md`；正文已内联资料包要点与 layla.ai 参考边界
- **交付**：方案文档 PR 或 Issue 评论出稿，写清待评审决策点，不要求跑全量测试
