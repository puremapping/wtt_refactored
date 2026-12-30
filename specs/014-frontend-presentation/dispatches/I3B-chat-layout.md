# I3-B · 聊天页布局调整：画像撤下、生成入口移侧栏、来源改回复内引用、位置条撤下（反馈第 53/55/56 条 + 54 的前端移除部分）

依据：用户 2026-12-30 /chat 页反馈。第 56 条为新决策，覆盖 G4 时期「来源与交叉验证侧栏默认展开」的旧布局。
写域：`web/src/app.js`、`web/chat.html`、`web/src/evidence.js`、新增 `web/tests/chat-layout-014.test.js`、`web/tests/us2-integration-014.test.js`（仅更新涉及已移除挂载的断言，不删其他用例）。不改 known-info.js/g4-cards.js/trip-view.js/memory-panel.js/其他测试/baseline。
实现：
1. **画像撤下聊天页（53）**：移除 app.js 中 mountProfilePanel 的聊天页动态宿主挂载与相关预热/归位代码；画像只保留在个人页（/me）。us2-integration 中断言「聊天页出现画像面板」的用例改为断言聊天页不挂载画像（语义反转，保留用例数）。
2. **生成行程入口移侧边栏（55）**：renderGenerateEntry 的宿主从聊天输入框上方移到右栏 `#trip` side-pane（已获知信息清单附近或行程块内，位置自行斟酌但以不遮挡主流程为准）；「生成行程/重新生成行程」文案切换、点击行为、与确认弹窗的关系不变。
3. **来源改回复内可展开引用（56）**：删除 chat.html 独立 `evidence-block` 侧栏面板与 app.js 对 `#source-evidence-panel` 的填充逻辑；AI 回复带来源时，在消息内渲染行内编号引用 + 可展开来源卡（`<details>`，复用/扩展 evidence.js 既有 renderCitation 等，evidence.js 如需新导出只增不改旧导出）；冲突来源双方并列可见；机构授权弹层（P11-B）逻辑不动。
4. **位置条撤下（54 前端部分）**：移除 app.js 对 mountLocationBar 的聊天页挂载；雨天备选卡（renderWeatherBackupCard）保留并继续读同会话坐标接口；trip-view.js 的 mountLocationBar 导出保留不删（避免跨包写域），标注待清理即可。
约束：不改 I1/I2/P11-B 已收口的生成/假设/确认/授权语义，只动挂载位置与呈现宿主；文本转义。
验收：新测试先红后绿；受影响的 us1/us2 集成断言最小更新并逐条列明；全量前端不退化；`pnpm --dir web build` exit0；契约 14/14；主库缺席。
验证：先存 before/hash；纯 diff；完整命令/逐项输出/exit/禁网 FakeLLM 临时库与主库证据留 `Temp/opencode/i3b/`。
≤15分钟，超时停报，不删断言（除上述语义反转项）、不联网读.env删库commit/push派子代理。