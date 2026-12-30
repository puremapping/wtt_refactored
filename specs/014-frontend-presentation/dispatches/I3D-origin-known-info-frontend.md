# I3-D · 前端：出发位置作为已获知信息清单条目（反馈第 54 条前端部分）

依据：用户 2026-12-30——出发位置应自然融入「已获知信息清单」，用户可在清单内输入/修改/清空；AI 在推荐模式下按需询问（询问侧由 I3-C 负责）。独立位置条由 I3-B 撤下，本包不碰 app.js/chat.html。
写域：`web/src/known-info.js`、`web/src/known-info.css`、新增 `web/tests/known-info-origin-014.test.js`。不改 app.js/chat.html/g4-cards.js/trip-view.js/其他测试/baseline。
实现：
1. 清单渲染出发位置（origin）为普通条目，与目的地/时长/同伴等并列：有值显示、无值显示为空槽位（不渲染成独立大控件）。
2. 条目支持就地输入/修改/清空：复用既有清单编辑通道（`app/routers/session_profile.py` 的更正/编辑端点与 known-info 刷新机制），不发明新接口；清空后清单如实显示为空、下次引导可再问。
3. 会话级语义：出发位置不进长期画像展示口径（与 013 一致）；文本转义防注入；键盘可操作（焦点可见，沿用 P1/P12 token）。
4. 与 I3-C 的字段契约：groups[].field === "origin"、missing[].field === "origin"（非阻塞）；按现有 group 渲染结构自然融入，不为 origin 写特例大组件。
验收：新测试先红后绿（origin 条目渲染、输入/修改/清空经真实端点、清空回显、转义）；`node --test web/tests/*.test.js` 既有不退化；`pnpm --dir web build` exit0；前端/接口契约 14/14；主库缺席。
验证：先存 before/hash；纯 diff；完整命令/逐项输出/exit/禁网 FakeLLM 临时库证据留 `Temp/opencode/i3d/`。
≤15分钟，超时停报，不删断言、不联网读.env删库commit/push派子代理。