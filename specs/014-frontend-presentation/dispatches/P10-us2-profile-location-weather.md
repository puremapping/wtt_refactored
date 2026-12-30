# P10 · US2 画像、位置与天气呈现

- **对应任务**：T012–T017（Phase 4 User Story 2）
- **目标**：画像 md 渲染与局部编辑、编辑记录查看/清空、自动记录三态如实显示、会话级位置输入/定位/清空、雨天备选预览与采纳。
- **写域**：`web/tests/profile-location-014.test.js`（新）、`web/src/memory-panel.js`、`web/src/me.js`、`web/src/g4-cards.js`（雨天卡，与 US1 已收口的生成/确认段不重叠）、`web/src/trip-view.js`（位置入口，与 US1 拖拽段不重叠）。共享 `g4-cards.js`/`trip-view.js` 须在 Wave C/P9 合并完成后串行进入，避免并行写同一文件。
- **依赖**：P1/P2 夹具与 token；US1（P5–P9）已合并；`contracts/frontend-presentation-contracts.md` §3、§4；`data-model.md` 画像/位置/天气实体字段。
- **验收**：`node --test web/tests/profile-location-014.test.js` 先红后绿；`memory-panel` 局部编辑/清记录/强意图约束、`me.js` 三态（user/global/effective，总闸关不宣称开）、位置手动为主+可选授权+清空不长期保存、雨天预览采纳才改行程/不可用手动晴雨；文本转义；`pnpm --dir web build` exit 0；既有前端单测不退化。
- **命令**：`node --test web/tests/profile-location-014.test.js`、`node --test web/tests/*.test.js`、`pnpm --dir web build`；隔离 Temp 启动器、禁网/FakeLLM/临时库、主库缺席；留 before/hash、纯 diff、逐项结果与 exit。
- **硬约束**：不改后端/契约基线/其他测试；不联网、不读 `.env`、不删库、不 commit/push；≤15 分钟，超时停报。
- **回报**：结论 → 证据路径 → 下一步；禁粘长日志与源码全文。
