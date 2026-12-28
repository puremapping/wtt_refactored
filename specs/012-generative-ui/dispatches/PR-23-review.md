# PR #23 外部线审查任务书（Issue #22 · G4 地图与图片设计方案）

- **PR**：https://github.com/puremapping/wtt_refactored/pull/23 （`feat/issue-22` → `main`，作者 `weige881`）
- **文件**：仅新增 `docs/design/DESIGN-g4-map-images-draft.md`（+156/−0），完全落在 Issue #22 写域（`docs/design/DESIGN-g4-map-images-draft.md`）内；未改代码/测试/CI/baseline。
- **CI**：`verify` pass（run 51971392476，55s）。
- **任务书副本**：`specs/012-generative-ui/dispatches/EXT-22.md`；基线 `94deec8`。
- **说明**：本任务为设计任务（`执行控制：需人评审`），**reviewer 审合规与技术质量即可，方案拍板由人负责**；合并文档 ≠ 授权开发。另外：orchestrator 在 Issue 参考资料里写了 `project-plan.md`，但它未入 git 跟踪（作者已主动在 PR 正文指出），属任务书疏漏，不追责作者。

## Issue #22 判据核对要点
1. 地图以「功能更全、UI 更完善、好看好用」为结果标准，**不预设库**：作者对比 Leaflet 1.9.4、MapLibre GL JS、原生 SVG 三方案后自选 Leaflet 1.9.4（沿用 `web/chat.html` 已从 unpkg 加载 Leaflet 的现状，建议改 Vite 本地按需加载，首开地图新增 JS+CSS ≤80 KiB gzip 预算，首屏不加载分包）；明确说明 UI/视觉、包体、授权、离线 mock 取舍。请核对 `web/chat.html` 是否确实从 unpkg 加载 Leaflet（可读本地 `web/chat.html`）。
2. `selectedStopId` 单一状态源（控制器唯一写入者，只读选择不增 `planRevision`）、`stopId` 非下标/名称/经纬度的本地唯一 ID、四种来源枚举（摘要/时间线/地图/清单）、不循环与键盘/拖拽分离规则是否自洽可实现。
3. 增删/超预算截断/坐标缺失/重叠标记下编号（原序 index+1）、相邻有效点才连线（缺坐标断线不跨站连）、重算全部有效点 bounds、先 `invalidateSize` 再全览等规则是否无矛盾；与 #24 PR 的共享边界是否一致（PR #24 已在本机有 diff：对话摘要与卡片归 A，时间线/地图/图片槽归 B，挂载点 `#trip #result-block`，共享 `selectedStopId` 控制器）。
4. 移动端与无障碍：断点 >900 / ≤900 / ≤480 与 A 方案一致（可对照 PR #24 diff 摘要：>900px 右栏 400px 地图 260px，≤900px `selectPane` 地图 `clamp(200px,36dvh,320px)`，≤480px 12px）；44px 热区、`prefers-reduced-motion`、Esc/焦点恢复、嵌入态手势开关。
5. 已知清单边界：只对 `must_see` 精确唯一匹配提供定位第 N 站，不提交 `corrections`、不清草稿、不推算 missing/ready、不自动重排或搜索；与 `web/src/known-info.js` 的职责是否相容。
6. 图片部分：含真实图源候选对比（机构自有授权目录优先、Wikimedia Commons CC BY 4.0/CC0 作首个外部候选、Unsplash 因热链与缓存冲突本期不接）与许可/署名/修改说明义务；元数据契约含 `rightsUntil`/`policyVersion`、禁止 SVG/HTML/EXIF 位置信息；域名白名单与用途隔离、SSRF 防护（只收目录 ID 不收任意 URL、拒内网/重定向、TLS 主机校验）；正缓存容量/TTL/上限与 `no-store`、并发去重、失败纯文字降级无占位图。
7. 真实联调「单独审批」：B5 明确方案通过不自动开通，真实请求 0、费用 0 元；图片试点 ≤3 景点、30 分钟、≤6 请求、并发 1、间隔 ≥10s、≤4 MiB、0 付费、无自动重试，凭据不进前端/`VITE_*`/仓库/日志，瓦片另行审批。是否符合 Issue #22 与宪法 IV（真实外部服务验证单独审批）。
8. 离线验证矩阵与 layla.ai 边界：作者写「采用对话缩略卡到地点详情的交互方式，所有图形和文案独立设计」（对应 layla.ai 参考且不照搬专有内容）；离线测试拒绝 CDN/瓦片/Worker/DNS/模型外联；无本机绝对路径、无真实密钥。

## 输出要求
结论（通过 / 打回 + 逐条判据与上述 8 点）→ 证据路径（文档行号或本地代码:行号）→ 下一步建议（文档是否可 approve/merge 入库；给用户的方案评审重点提示，区分「文档质量验收」与「方案拍板授权」）。
