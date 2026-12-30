# G4 外派任务书草稿 v2（高自由度 · 执行控制「需人评审」）

> 状态：**仅草稿，给人审阅，尚未创建 GitHub Issue**。日期：2026-12-26。
> 人拍板结果：① UI 技术路线由 assignee 自行尝试并选合适的；② 视觉规范用量化的 tokens + 原生微交互；③ 地图**按结果要求**（功能更全、UI 更完善、好看好用），不预设 Leaflet/MapLibre，库与瓦片方案由 assignee 自选对比；④ 图片含真实图源联调；⑤ 给 assignee 更多自由度（合并为 2 份宽边界任务书，不预拆 7 个细包）。
> 发前自检：`[外部任务]` 开放 Issue 查重为空；资料包已随 PR #20 合进 `main`，路径 `docs/research/x-collection-genui-frontend-design-2026-12-26.md`；本机 `inbox/...` 绝对路径不写进 Issue，关键取舍内联如下。

## 公共硬约束（覆盖两份任务书）
- 执行控制统一「需人评审」：**第一阶段只交方案文档 PR（或 Issue 评论出稿），不写生产代码、不改测试/CI/OpenAPI baseline**；人评审拍板后才授权实现阶段。
- 只维护 `web/`（Vite + 原生 JS 生态基线），`app/templates/**` 与 `app/static/**` 零改动；7 入口 HTML 集合与 `assets/` 契约不变。
- 模型不直写 HTML/JSX 执行面；用户原话与 `evidence` 原文不出平台（D1）；真实外部服务的联调、凭据与成本须**单独审批**，真实密钥永不入仓、入日志或响应。
- 参考资料包内联要点（源自 `docs/research/x-collection-genui-frontend-design-2026-12-26.md`）：
  - 生成式 UI 组第 1 条「OpenAI ChatGPT Intelligent UI：不让模型写 HTML，改用 Markdown + JSX」方向一致，但**不执行模型产出的 HTML/JSX**；第 2–5 条短推文/视频仅作灵感，不作规格依据。
  - 前端规范组：8 个动效/UI 库多为 React/Tailwind 生态，本项目按既有约束不整体引入 React/CopilotKit 重框架，视觉与微交互用**量化 tokens + 原生 CSS/JS** 落地；品牌 DESIGN.md 拆色板比例/字体规则/间距/对比度与「前后对比 + 避坑边界」评审法可直接吸收，避免「高级感」玄学提示词。
  - **补充参考：layla.ai**——可以参考复刻其对话到结构化卡片/地图的交互体验与视觉细节质感；只参考产品形态与交互观感，不照搬其专有代码、素材或需授权内容，仍须满足本项目只维护 `web/`、不引重框架、模型不直写 HTML/JSX 执行面、离线可验等硬约束。

---

## 任务书 A｜属性：设计｜G4 生成式 UI 与视觉规范（技术路线自选）

### 1. 属性
设计

### 2. 目标
产出一份完整的 G4 生成式 UI 与视觉设计方案，由 assignee 自主尝试并选择合适的实现路线，让对话与工具调用能呈现受控、可信、好看的结构化界面，同时给出可量化的视觉 tokens 与微交互规范，指导后续实现。

### 3. 边界
- 本阶段允许产出落点：仅新增 `docs/design/DESIGN-g4-ui-draft.md`（方案文档 PR）或 Issue 评论出稿；**不改任何代码、测试、`openapi-baseline.json`、`.github/workflows/`、既有 specs/docs**。
- 远端已有参考：`project-plan.md` G4 目标与过关信号、`docs/research/generative-ui-intelligent-ui-open-source-research-2026-12-24.md`、`docs/research/x-collection-genui-frontend-design-2026-12-26.md`。
- 禁碰：`app/**`、`web/**`、`app/templates/**`、`app/static/**`、`specs/**`、CI；新技术栈依赖、是否允许 JSX 受控渲染与构建改动属于**待评审决策点**，本阶段只提方案不落地。

### 4. 判据（设计类：必答问题、备选方案与取舍、约束与未知项）
- **必答问题**：
  1. 至少给出 2 种候选技术路线并自选推荐（例如：服务端白名单 JSON spec + 前端 `type→renderer` 注册表、受控 Markdown/JSX 子集沙箱、其它更合适的方案），逐项对比 XSS/执行面、构建依赖、离线可验性、与现有 `web/` 的融合成本；明确选择理由与放弃理由。
  2. 首批卡片范围（建议动机/场景选择卡、景点证据卡、行程卡，assignee 可调整）与未知类型/缺字段/加载/错误/空态的降级规则；可参考复刻 layla.ai 的卡片呈现与交互质感，用本项目量化 tokens 与原生实现落地。
  3. 量化视觉 tokens：色板比例、字体层级与行高、间距/圆角刻度、阴影层级、对比度 ≥4.5:1、焦点态、移动端断点、`prefers-reduced-motion`；微交互仅做轻量原生 CSS/JS 反馈，明确放弃的重动效。
  4. 服务端与前端的职责边界：谁生成/校验 UI spec、谁转义文本、谁决定降级；与 `web/src/evidence.js`、`web/src/known-info.js` 的视觉一致性。
- **约束与未知项**：不执行模型产出的 HTML/JSX 执行面；不整体引入 React/CopilotKit 重框架（如需局部依赖须列为待评审项）；G4 地图（任务书 B）对卡片尺寸与挂载点的约束待联动评审。

### 5. 执行控制
需人评审（先出方案或草稿，等人拍板后才准写实现；本阶段只交设计文档，不落代码）。

### 6. 交付
方案文档 PR 或 Issue 评论出稿，写清待评审决策点（特别是技术路线选型与任何新依赖）；**不要求跑全量测试**；人评审后才授权实现阶段。

---

## 任务书 B｜属性：设计｜G4 地图时间线联动与景点图片接入（含真实图源联调计划）

### 1. 属性
设计

### 2. 目标
产出地图时间线双向联动与景点图片接入的完整设计方案：地图以**「功能更全、UI 更完善、好看好用」**为结果标准（技术栈与具体库由 assignee 自选对比，不预设 Leaflet/MapLibre），实现 `selectedStopId` 单一状态源、编号 marker、顺序 polyline、fitBounds、移动端适配与已知清单联动；图片含真实图源选型与联调计划，保证域名白名单、作者/许可证/来源署名、缓存与失败降级纯文字。

### 3. 边界
- 本阶段允许产出落点：仅新增 `docs/design/DESIGN-g4-map-images-draft.md`（方案文档 PR）或 Issue 评论出稿；**不改任何代码、测试、`openapi-baseline.json`、`.github/workflows/`、既有 specs/docs**。
- 远端已有参考：`project-plan.md` G4-2/G4-3、`docs/research/map-interaction-patterns-research-2026-12-24.md`、`docs/research/x-collection-genui-frontend-design-2026-12-26.md`。
- 禁碰：`app/**`、`web/**`、`app/templates/**`、`app/static/**`、`specs/**`、CI；**不得在本阶段发起真实图源/瓦片联调或写入任何真实凭据**（真实联调方案只写进计划，待授权后执行）。
- 已定方向：地图以结果标准验收（功能更全、UI 更完善、好看好用，视觉遵循任务书 A 的量化 tokens），**库/瓦片/样式方案由 assignee 自选并给出对比取舍**；图片含真实图源联调（来源、许可、配额与凭据注入方式列为待评审决策点）。

### 4. 判据（设计类：必答问题、备选方案与取舍、约束与未知项）
- **地图必答问题**：① 候选地图库/方案对比（如 Leaflet、MapLibre 或更合适的方案，逐项比较功能完整度、UI 与交互质感、与视觉 tokens 的一致性、包体、瓦片/样式依赖、是否需要授权或 token、离线测试 mock 策略），并给出自选推荐（可参考复刻 layla.ai 的地图与对话联动观感，只参考产品形态与交互体验，不照搬专有代码或素材）；② `selectedStopId` 单一状态源与时间线/已知清单的事件流；③ 增删/超预算截断站点后编号、polyline 顺序与 fitBounds 重算；④ 移动端体验（手势、缩放、尺寸变化适配）与离线测试如何完全 mock 瓦片与地图容器，零真实外网。
- **图片必答问题**：① 真实图源候选对比（版权/许可证/署名要求、稳定性、配额/费用、是否需要 API Key、合规边界）；② 图片元数据契约（url、域名、作者、许可证、来源页、抓取/失效时间）与域名白名单准入与维护方式；③ 缓存策略（容量、TTL、失败不缓存、并发去重）；④ 缺署名、非白名单域名、超时、HTTP 错误、空结果时的纯文字降级与占位策略；⑤ 真实联调的**单独审批点**（凭据注入方式、成本上限、不在仓库/日志/响应中泄漏真实 Key）。
- **约束与未知项**：与任务书 A 的卡片与共享挂载点 `web/chat.html`、`web/src/app.js` 边界；模型永不编造图片 URL；一期不强求真实道路路线几何；不把 `experiments/`、`spike_sse_stream/` 探针原型直接搬入生产。

### 5. 执行控制
需人评审（先出方案或草稿，等人拍板后才准写实现；真实图源联调须单独审批，本阶段只出计划）。

### 6. 交付
方案文档 PR 或 Issue 评论出稿，列明待评审决策点（地图方案与瓦片/依赖、真实图源/许可/凭据/成本）；**不要求跑全量测试**；人评审拍板后才授权实现与真实联调。

---

## 发单顺序建议（待人批准）
1. 两份任务书可**同时发**成 `[外部任务]` Issue：写域分别仅 `docs/design/DESIGN-g4-ui-draft.md` 与 `docs/design/DESIGN-g4-map-images-draft.md`，互不重叠；
2. 两份方案均经人评审拍板后，再按方案授权实现阶段（可按模块再拆开发 Issue，写域互斥、独立成 PR）。
