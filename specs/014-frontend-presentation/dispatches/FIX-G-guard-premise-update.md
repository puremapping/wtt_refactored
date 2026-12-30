# FIX-G · 旧记忆守卫前提更新（人批「你把关」）

依据：014 全量唯一失败为 `tests/test_memory_frontend.py::test_guard_untouched_js_css_no_ltm_markers`；用户把裁决权交 orchestrator「你把关」。裁决：选甲，更新守卫前提而非删断言。
理由：该守卫的原始目标是防「双路径并存」（010 时代 app/static/memory-panel.js 与 web/src/memory-panel.js 两套并存）；014 已按 FR-012/013 只维护 web/，旧双路径目录归档不再写入，守卫前提过时但保护意图仍需保留——改为检查旧双路径目录不得重新出现 memory-panel 引用，保留守卫的牙齿。web/src/app.js 引用 ./memory-panel.js 是 014 US2 已验收的合法集成（R5a/R5b、I2 均通过）。
写域：仅 `tests/test_memory_frontend.py`；不改 web/src/app.js、web/src/memory-panel.js、其他测试/断言/baseline。
改动：把「web/src/app.js 不得含 memory-panel 子串」的断言前提更新为「app/static/ 与 app/templates/ 旧双路径目录不得出现 memory-panel 引用或文件」，并加注释说明 014 已把画像面板合法集成进 web/src/app.js（原前提过时，防双路径目标不变）；保留守卫其余断言不放宽。
验收：`pytest tests/test_memory_frontend.py -q` 全绿（0 failed）；`web/src/app.js`、`web/src/memory-panel.js` 未改动（hash 一致）；旧双路径检查有真实断言（非恒真）。
验证：先存 before/hash；纯 before→after diff；完整命令/逐项输出/exit/禁网 FakeLLM 临时库与主库缺席证据留 Temp。
≤10分钟，超时停报，不全量/联网/删库/commit/push/派子代理。
