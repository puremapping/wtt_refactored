# EXT-22：G4 地图时间线联动与景点图片接入（设计 · 含真实图源联调计划 · 需人评审）

- **状态**：外部线·设计草案已合并归档（PR #23 已合并，Issue #22 已关闭；实现与真实联调待人工拍板 B1–B5 后另立项）
- **Issue**：https://github.com/puremapping/wtt_refactored/issues/22
- **属性**：设计；**执行控制**：需人评审（第一阶段只交方案文档 PR 或 Issue 评论出稿，不写生产代码、不发起真实联调；人评审与真实联调单独审批后才进开发）
- **写域（设计阶段）**：仅新增 `docs/design/DESIGN-g4-map-images-draft.md`；禁改代码、测试、OpenAPI baseline、CI 与既有 specs/docs
- **判据摘要**：地图以「功能更全、UI 更完善、好看好用」为结果标准，库/瓦片/样式方案由 assignee 自选对比并给推荐（可参考复刻 layla.ai 地图与对话联动观感，不照搬专有代码/素材），`selectedStopId` 单一状态源、编号 marker、顺序 polyline、fitBounds、移动端适配、离线测试全 mock；图片含真实图源候选对比（版权/许可/署名/配额/成本）、元数据契约、域名白名单、缓存、失败降级纯文字与真实联调单独审批点，模型永不编图片 URL
- **参考资料**：远端 `main` 已有 `project-plan.md`、`docs/research/map-interaction-patterns-research-2026-12-24.md`、`docs/research/x-collection-genui-frontend-design-2026-12-26.md`；正文已内联资料包要点与 layla.ai 参考边界
- **交付**：方案文档 PR 或 Issue 评论出稿，写清待评审决策点，不要求跑全量测试
