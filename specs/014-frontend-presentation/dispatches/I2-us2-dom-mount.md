# I2 · US2 组件挂载到真实页面（app.js 唯一写者）

依据：014 已批；P10 已交付 `mountProfilePanel`（memory-panel.js）、`mountAutoWriteState`/`renderAutoWriteState`（me.js）、`mountLocationBar`（trip-view.js）、`renderWeatherBackupCard`（g4-cards.js）等组件，页面挂载留待集成。
写域：仅 `web/src/app.js`（唯一写入者）。不改 memory-panel/me/trip-view/g4-cards/evidence/browse、测试、baseline、style.css。
任务：在真实聊天/个人页挂载 P10 组件：`mountProfilePanel` 接入个人页长term面板（`#pane-longterm`，缺失则动态宿主兜底）；`mountAutoWriteState` 接入设置面板；`mountLocationBar` 与 `renderWeatherBackupCard` 接入聊天页（动态宿主，与 I1 的生成入口/确认弹窗不冲突）；数据经既有接口真实读写，总闸关闭如实显示。不改 I1 已收口逻辑。
验收：新增 `web/tests/us2-integration-014.test.js`（新文件，仅本包）：先红后绿，覆盖画像面板挂载与局部编辑经聊天流、三态如实显示、位置挂载/输入/清空经真实接口、雨天预览采纳经真实接口、总闸关闭不自动写；`node --test web/tests/*.test.js`（既有 153 不退化）、`pnpm --dir web build` exit0、前端/接口契约 14/14；主库缺席。
验证：先存 app.js before/hash；纯 before→after diff；完整命令/逐项输出/exit/禁网 FakeLLM 临时库与主库缺席证据留 Temp。
≤15分钟，超时停报，不删断言、不联网读.env删库commit/push派子代理。
