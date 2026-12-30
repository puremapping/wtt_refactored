# I1 · US1 端到端 DOM 与聊天流集成接线

依据：014 已批 US1–US4 与 Wave C 合并验收；reviewer 与 P9 一致确认 P5/P6/P7 仅完成接缝级纯函数/组件，**真实页面尚不可达**，须在 P10/P11/P12（共享 app.js/g4-cards.js/trip-view.js）之前串行接线。
写域：`web/src/app.js`、`web/src/g4-cards.js`、`web/src/trip-view.js`（同一单写者串行，避免并行写冲突）、新增 `web/tests/us1-integration-014.test.js`。不改后端、`tests/baseline/openapi-baseline.json`、`web/tests/helpers-014.js`、`web/tests/g4-actions-014.test.js`、style.css。
接线内容：
1 `app.js`：`exchangeChat`/`send` 真实聊天路径消费响应的 `mode`/`action_result`/`needs_confirmation` 并调用 `presentTurn`；非任务式不追问不弹行程卡、倾听时弱化生成入口；`needs_confirmation` 时调用 `renderConfirmation`/`applyNeedsConfirmation`，确认后才门控模型提议的 apply；`onReorder` 回传接 `/api/itinerary/modify`（或对应强意图接口）。
2 `g4-cards.js`：挂载 `renderGenerateEntry` 与 `renderAssumptions`，假设「可修改」的 `onEdit` 落地；保持既有动机卡与卡片类型注册表不退化。
3 `trip-view.js`：`renderConfirmation`/`applyNeedsConfirmation` 与 app.js 门控对齐；用户本地拖拽乐观改序属强意图即时生效，不与模型覆盖确认门混淆。
4 统一转义层：`presentTurn` 输出的预转义字符串与 innerHTML 渲染一致，textContent 场景不二次转义；reply/action_description/假设/确认文案均覆盖。
验收：新增集成测试先红后绿，真实离线 DOM/聊天流覆盖正常生成、拒绝/取消确认、过期/失败四态、只聊聊不弹卡、拖拽 onReorder 回传与模型覆盖请示、XSS 注入断言（`<img onerror=...>` 不执行）；`node --test web/tests/*.test.js`（既有 134 项不退化）、`pnpm --dir web build`、前端/接口契约 14 项全绿；主库缺席、禁网/FakeLLM/临时库、留 before/hash、纯 diff、逐项输出与 exit 于 Temp。
≤15分钟，超时停报，不美化未接通项、不删既有断言、不联网读.env删库commit/push。
