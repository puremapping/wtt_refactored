# PR-25-review：G4 生成式 UI 卡片 + 地图时间线/图片槽 实现草稿只读审查任务书

## 任务性质与权限
- **只读审查**，禁止修改任何仓库文件、禁止 git 写操作、禁止评论/approve/merge PR。
- 审查完成后向 orchestrator 交回结构化报告；不派生子代理。
- 远端 PR：`https://github.com/puremapping/wtt_refactored/pull/25`
- base：`main@86e12fdd70012ce6b407c4d431b5704e8876c361`（当前最新 main）
- head：`681031cc73591daa54b1fa6e78f4009bf9549e5f`（分支 `feat/g4-ui-map`，`isDraft: true`）
- CI：GitHub Actions `verify` 在 head 上已 `pass`（run `51981180210`）。

## 背景与评审标尺（重要）
1. 本 PR 合并并实现了两份已归档设计草案：
   - `docs/design/DESIGN-g4-ui-draft.md`（原 PR #24，A 路线：纯前端业务结果投影卡片，F1–F4 见 PR #24 review 评论）
   - `docs/design/DESIGN-g4-map-images-draft.md`（原 PR #23，B 路线：地图时间线联动 + 窄准入图片槽）
2. **人（用户）已把 A1–A4、B1–B5 技术选型全权交给 assignee 自定**，且用户已知悉 assignee 自行实现。因此：
   - 不得以「没选当初 orchestrator 推荐的默认项」为打回理由；重点审 **assignee 自选方案是否自洽、安全、无回归、兑现其 PR 正文与草案中的承诺**。
   - 作者 PR 正文承诺：① 仅改 `web/`；② 动机确认只提交一项清单纠正、修改建议单独确认、未知卡片/无效数据/地图加载失败保留文字；③ 摘要/时间线/地图/清单「必去」共用选中站，重排/截断/缺坐标/同址访问按最终站序处理，距离标估算；④ 本地按需加载 Leaflet 1.9.4 替换 CDN 与公共瓦片请求；图片目录默认空，仅允许通过元数据校验的同源缩略图，无真实外联；⑤ F1–F4 四条按正文口径落地；⑥ 外部请求为 0（模拟验收下）。
3. 当前 PR 为 **Draft**（草稿），即使代码审查通过也不能直接合并；报告只需给「代码质量是否通过 + 发现项严重度分级 + 建议是否同意其转 Ready 后合并」。

## 已核实的文件清单（15 个，均在 web/）
`web/chat.html`、`web/package.json`、`web/pnpm-lock.yaml`、`web/src/app.js`、`web/src/evidence.js`、`web/src/g4-cards.js`、`web/src/g4.css`、`web/src/known-info.js`、`web/src/place-images.js`、`web/src/trip-map.js`、`web/src/trip-model.js`、`web/src/trip-view.js`、`web/tests/g4-cards.test.js`、`web/tests/place-images.test.js`、`web/tests/trip-map.test.js`（+1972 / −246）。

## 审查读取方式
- orchestrator 已执行 `git fetch origin main pull/25/head`，本地可直接只读：
  - `git diff 86e12fdd70012ce6b407c4d431b5704e8876c361 681031cc73591daa54b1fa6e78f4009bf9549e5f --stat`
  - `git diff <base> <head> -- <file>` 看逐文件 diff；`git show <head>:<path>` 读 PR 后完整文件；`git show <base>:<path>` 读改动前文件。
- 也可使用只读 `gh pr view/diff/checks`；不要运行构建或启动服务器，不要改工作区文件（工作区当前在 `main` 且有一份未提交的证据文档，严禁 checkout/switch/clean/stash）。

## 逐项审查判据

### C1 写域、契约与依赖安全
- 实际 diff 是否严格只有上述 15 个 `web/` 文件（后端 `app/**`、OpenAPI baseline、`tests/**` Python 测试、CI、7 入口 html 文件名是否零改动）。
- `chat.html` 中 unpkg 或任何外部 `<script src>` / 外部样式 / 外部字体是否移除干净；`package.json` 与 `pnpm-lock.yaml` 的 Leaflet 版本与完整性是否一致（lockfile 里 resolved/integrity 对应官方包，无莫名新依赖或可疑 git/url 依赖）；Leaflet 是否按需动态 `import()` 分包而非全站同步加载。

### C2 XSS 与 DOM 安全（上一轮 reviewer 点名的高危区）
- 基线旧代码 `web/src/app.js` 的 `renderProfile`、`showProposal`、`renderItinerary` 及地图弹窗存在字符串拼 HTML 未转义问题。核对 PR 接入 `g4-cards.js`/`trip-view.js`/`trip-map.js` 后：
  - 新卡片、行程摘要、时间线、地图 marker 弹窗（`bindPopup` 等）是否一律用 `textContent`/DOM 属性或严格转义，绝不把站名/城市/用户文本/证据字段拼进 HTML 字符串；`icon`/`divIcon` 的 HTML 内容若含动态文本同样须检查。
  - 接入新渲染后，旧的未转义模板路径是被替换、转义，还是仍会在回退/开关关闭/错误分支被调用？（若回退路径仍执行未转义 innerHTML，须如实标出风险与触发条件。）
  - 卡片分派是否 Map/白名单精确匹配，防原型键（`__proto__`、`constructor`）、无 `eval`/`new Function`/动态 import 用户字符串。

### C3 F1–F4 落地与既有模块回归（`known-info.js` / `evidence.js` / `app.js`）
- **F1**：`place_evidence` 当前站来源、唯一站名匹配、维度优先级（冲突/分歧优先）、维度切换是否成立；修改返回缺 `city` 时是否确实不借用画像或上版城市（安全降级清空关联而非错配）。
- **F2**：`evidence.js` 新增的只读订阅/查询接口是否：① 不泄漏内部可变数组引用导致外部篡改面板；② citations 顺序与侧栏一致（非空 `priority_citations` 优先，否则原 `citations`）；③ `demo_only` 或单条 `is_demo` 演示标识正确；④ 卡片消费不触发额外 `/api/evidence/search` 请求（注意基线 `evidence.js` 原有 `wtt:chat-result` 监听器既有行为，区分「新增外呼」与「基线既有外呼」）；⑤ 现有信源面板功能无回归。
- **F3**：`.planner` 作用域 `--fg-mute` 是否映射 `#596B63` 且 `g4.css` 色板与对比度达标。
- **F4**：动机触发是否用 `missing` 元素 `.field === 'primary'`（而非 `includes('primary')`）；七个中文标签到 `wtt_core/profile.py` 的 `MOTIVATIONS` 七个 key 是否一一精确（对照 `wtt_core/profile.py:14-22`）。
- `known-info.js` 改动：确认只走既有 `primary` + `replace` 等已授权纠正提交、一次确认只提交一项、不自动确认修改建议；`buildCorrectionBatch` 原有校验与清单面板行为无回归。

### C4 地图 / 时间线 / 选中站一致性（`trip-model.js` / `trip-map.js` / `trip-view.js`）
- 选中站是否单一写入者、卡片与地图/时间线/「必去」联动不会互相触发死循环；异步 `import()` Leaflet 完成后若行程已重排/切换会话/清空，过期回调是否不会把旧地图或旧选中写回来（`planRevision`/代次守卫）。
- 重排（`replace` 顺序变化）、截断（最多 N 站）、缺坐标站点、同址多站、切历史会话、重新打开页面时的 `stopId`/`planRevision` 沿用与清空是否符合 PR 正文（按最终站序处理、不串站）。
- 地图离线模式：不请求公共 OSM/unpkg 瓦片（检查 `L.tileLayer` 默认 url、是否默认就不创建瓦片层）；无瓦片时编号 marker/连线/相对位置与「距离为估算」文案是否清晰、无坐标时优雅降级且保留文字行程。

### C5 图片槽准入与零外联（`place-images.js`）
- 默认图片目录为空时是否零网络请求；是否拒绝任意外部 `http(s)` 图片 URL（防追踪像素/外联）与 `data:`/`svg` 脚本风险（或严格白名单 MIME）；`<img>` `alt`、`referrerpolicy`、加载失败回退是否安全；授权/来源页/作者/有效期等元数据校验逻辑是否与测试断言一致。

### C6 测试覆盖与作者自报可信度
- 3 个新 Node 测试文件（`g4-cards`、`trip-map`、`place-images`）覆盖了哪些核心分支，是否存在「只测 happy path、把安全降级断言写成恒真」的情况；PR 正文声称的 Node 115 通过、Python 2108 通过、外部请求 0 是否有合理测试支撑（reviewer 只做静态审查，可指出哪些自报项无法从 diff 直接证实）。

## 输出格式要求（交回 orchestrator）
1. **总结论**：`代码质量通过（建议同意转 Ready 后合并）` / `有条件通过（需小改）` / `打回`，并给一句话理由。
2. **逐项核对表**：C1–C6 每项给 `通过/部分通过/不通过` + 关键证据（`文件:行号`，行号以 PR head 文件为准）。
3. **发现列表**：按 `阻塞（合并前必改）` / `非阻塞（建议后续或评论记录）` 分级，每条写清位置、触发路径、后果、最小修改建议。
4. **给用户的决策提示**：该 PR 当前为 Draft，作者请维护者评审；指出若用户满意代码，合并前需要作者把 PR 转为 Ready（或用户在网页操作），以及是否有需要留评论交代的事项。
