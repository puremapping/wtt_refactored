# PR #24 外部线审查任务书（Issue #21 · G4 生成式 UI 与视觉规范设计）

- **PR**：https://github.com/puremapping/wtt_refactored/pull/24 （`feat/issue-21` → `main`，作者 `weige881`）
- **文件**：仅新增 `docs/design/DESIGN-g4-ui-draft.md`（+135/−0），完全落在 Issue #21 写域（`docs/design/DESIGN-g4-ui-draft.md`）内；未改代码/测试/CI/baseline。
- **CI**：`verify` pass（run 51971388908，1m15s）。
- **任务书副本**：`specs/012-generative-ui/dispatches/EXT-21.md`；基线 `94deec8`。
- **说明**：设计任务（`执行控制：需人评审`），reviewer 审合规与技术质量，方案拍板由人做；合并文档 ≠ 授权开发。orchestrator 在 Issue 参考资料里误写了未跟踪的 `project-plan.md`，作者已在正文指出，属任务书疏漏。

## Issue #21 判据核对要点
1. **技术路线候选与自选**：作者对比 3 路线——A 现有响应 → 浏览器本地白名单 JSON 视图（`v=1, cards[{type,ref,revision}]`）+ `type→renderer` 注册表（推荐，零新增依赖，不加服务端 `ui_spec`）；B 服务端下发版本化 JSON 卡片（另审聊天契约/baseline，多端共享时再评）；C 受限 Markdown 指令转 AST（拒）。明确不编译/执行任何模型 HTML/JSX/脚本/表达式，不解析 `reply` 代码块。请判断 A 是否满足「生成式 UI」的产品意图，还是过度收敛成「固定三张摘要卡片」——这是留给人的核心拍板点，reviewer 需从技术质量与约束角度给出事实评估（比如：`trip` 卡只列最多 3 站摘要、动机卡只提交单个 `primary/replace` 纠正，交互自由度是否足够）。
2. **首批卡片与降级**：`motivation`（同会话 `known-info` `missing` 含 `primary` 且无行程/提议，标签映射七类动机，`wtt_core/profile.py` 可核对）、`place_evidence`（城市+站名+维度唯一匹配 `GET /api/evidence` `groups`，展示状态/来源数/演示标识，「核对出处」定位原面板）、`trip`（最多 3 站摘要+另 N 站，`hours` 可用时间，`total_distance_km` 只标估算）；附加载/未知版本/超长/缺字段/空态/业务失败/并发失效降级表。核对本地 `wtt_core/profile.py` 的动机值与 `web/src/known-info.js`、`web/src/evidence.js` 是否匹配（注意 diff 写「提交为 `文化/沉浸`」等，核对 `MOTIVATIONS` 真实字符串）。
3. **安全与最小化**：纯 `textContent`/DOM 属性写文本，注册表精确分派不用原型查找/eval/动态 import，禁字符串事件处理器；卡片不持久化、不进 `evidence` 原文/用户原话/自由摘要/整段工具参数；ref 只在本页内存指向同会话同 `revision` 快照、不进卡片请求地址；不改 OpenAPI。检查「消除旧 `showProposal`/`renderProfile`/`renderItinerary` 的不安全重复渲染」是否会改到共享 `web/src/app.js`（属实现阶段议题，此处核方案是否写清边界）。
4. **量化视觉 tokens**：70/25/5 色板比例（允许 ±5、强调 ≤8%）与统计口径；token 色值与对比度表（`#163E3B` 11.76、`#475E57` 6.98、`#596B63` 5.66、`#0B655A` 6.95、`focus` `#2159A6` 6.90、`ok/warn/danger` 最低 4.94+），指出现有 `#64756E` 在浅绿底 4.32:1 不足 4.5 而改 `g4-muted`；字体（20/28、16/24、15/24、14/20、13/20 px，rem 等比）、间距（4/8/12/16/24/32）、圆角（8/12/16）、层级、44×44 热区、`:focus-visible` 2px 白间隔+3px 蓝环、反馈 120/80/160ms 且 `prefers-reduced-motion` 0ms。请用 WCAG 相对亮度公式复算其中 2–3 个色值在白底与浅绿底上的对比度是否准确（可用 Python 纯计算，不跑业务命令）。
5. **layla.ai 与资料包边界**：正文写「只借鉴对话与地点卡相互定位的交互思路，不复用第三方产品代码、图像或文案」，短视频只作灵感；设计 tokens/前后对照法吸收；不照搬专有内容。
6. **共享边界与验证**：与 PR #23 的交接（对话只放摘要；行程区共享一张地图一条时间线；B 管 `selectedStopId`，A 只读 `planRevision`/`stopId` 并发 `selectStop`；`web/chat.html`/`web/src/app.js` 由一个集成提交接线；>900 / ≤900 / ≤480 断点与尺寸和 #23 完全一致）；离线验证矩阵（替换全部外网含 CDN/字体/瓦片/Worker/DNS，固定视口基线对照，脚本执行/额外外呼/越权写入均为 0）与回退开关；无本机绝对路径或密钥。

## 输出要求
结论（通过 / 打回 + 逐条判据与上述 6 点）→ 证据路径（文档行号/本地文件:行号）→ 下一步建议（文档是否可 approve/merge 入库；给用户的方案拍板重点提示，尤其「A 客户端投影 vs B 服务端 `ui_spec`」与「动机卡/行程卡交互是否过窄」）。
