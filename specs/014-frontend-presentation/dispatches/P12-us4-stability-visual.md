# P12 · US4 稳定性缺陷全修与视觉清零（含 memory-panel TDZ 必修）

依据：014 已批 T023–T029；用户拍板全修与残留清零；I2 查出 memory-panel 顶层自挂载 TDZ 隐患（真实 me.html 路径会抛错）列为必修。
写域（单写者串行）：`web/tests/stability-014.test.js`（新）、`web/src/app.js`、`web/src/known-info.js`、`web/src/g4-cards.js`、`web/src/memory-panel.js`、`web/src/evidence.css`、`web/src/known-info.css`、`web/src/discover.css`、`web/src/memory-panel.css`、`web/admin.html`、`web/src/style.css`（仅禁用态/输入边界与聚焦复用，token 已由 P1 冻结）。不改后端/baseline/evidence.js/browse.js/trip-view.js/me.js/trip-map.js/trip-model.js/helpers-014.js/既有断言。
修复清单：
1 严重：重试 host 堆叠可重复发消息（app.js）；清单 GET 非超时错误被吞并清 expired（known-info.js）。
2 必修 TDZ：memory-panel.js:362 顶层自挂载块先于 :369 PROFILE_DOC_DEFAULT_TITLE 声明，真实 me.html 浏览器路径抛错；把声明移到使用前（或懒求值），保证真实 me.html 不抛错且面板可用，不破坏 I2 动态导入挂载。
3 中等：忙碌/过期守卫分散与历史加载缺守卫、超时错误处理多套风格、提案失败残留无按钮旧卡、确认锁撤回后不重弹卡。
4 轻微：`#profile`/`ready` 多写入点等既有审查小项，酌情收敛。
视觉清零：evidence/known-info.css 旧蓝 hover 与旧灰、discover.css 独立 `:root`、memory-panel.css 缺 :focus-visible、admin.html 中性灰与旧蓝、style.css 禁用态透明度与输入边界声明；保留有明确用途的焦点蓝；低对比可按外部建议换 `#596B63`（约 5.66:1）；全站保持纸色深绿 token 单点定义与 WCAG ≥4.5:1。
验收：`web/tests/stability-014.test.js` 先红后绿覆盖全部 9 缺陷与 TDZ（真实 me.html 路径不抛错）；全量前端（既有 174 不退化）、`pnpm build`、前端/接口契约 14/14；旧蓝旧灰独立 :root 0 生效、键盘聚焦可见。
验证：先存全部目标 before/hash；纯 before→after diff；完整命令/逐项输出/exit/禁网 FakeLLM 临时库与主库缺席留 Temp。
≤15分钟，超时停报，不删断言、不联网读.env删库commit/push派子代理。
