# I3-A · 画像文档重做：自然可读、可就地局部修改（反馈第 57 条）

依据：用户 2026-12-30 /me 页反馈——当前画像是「巨长无比的逐字段表单列表」，不是可编辑、可读、自然的 md 文档；方向对齐 Gemini Memory summary（按主题组织的自然语言摘要 + 单条就地编辑 + 独立变更历史，2026-12-30 已调研）。
写域：`web/src/memory-panel.js`、`web/src/memory-panel.css`、新增 `web/tests/profile-doc-014.test.js`。不改 app.js/me.js/chat.html/其他测试/baseline。
实现：
1. 整篇渲染为一篇自然语言文档：按主题小标题（## 级）组织的连贯段落，而非逐字段表单行；保留 013 后端 `profile_doc` markdown 与 `sections` 兼容解析。
2. 就地局部编辑：每一节可点击进入编辑（textarea/inline），保存/取消；保存经既有 `PUT /api/memories/profile-doc`；呈现「改的是哪一节」的上下文（节标题 + 简短前后对照），不做整篇覆盖式重写。
3. 编辑记录独立一区：可查看、可清空（既有 `GET/DELETE /api/memories/edit-log` 口径），与文档正文分离。
4. 文本全部转义防注入；保留 P12 的 TDZ 修复（常量声明在前）与 `__WTT_MEMORY_PANEL_HOSTED__` 托管标记语义；`mountProfilePanel` 导出签名与数据接口不变，app.js/me.html 既有挂载不破。
验收：新测试先红后绿（整篇渲染、逐节编辑保存、取消不写、编辑记录查看/清空、转义）；`node --test web/tests/*.test.js` 既有 187 不退化；`pnpm --dir web build` exit0；前端/接口契约 14/14；主库缺席。
验证：先存 before/hash；纯 before→after diff；完整命令/逐项输出/exit/禁网 FakeLLM 临时库与主库证据留 `Temp/opencode/i3a/`。
≤15分钟，超时停报，不删断言、不联网读.env删库commit/push派子代理。