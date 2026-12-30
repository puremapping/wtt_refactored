# I3-E · 收尾接线：origin 问过标记持久化 + 过时来源面板守卫更新

依据：I3-C 回报的写域外偏离（orchestrator 未写 `_origin_asked` 标记，「不重复追问」跨轮不生效）；I3-B 按用户 2026-12-30 第 56 条决策删除聊天页来源侧栏后，008 时代守卫 `tests/test_evidence_frontend.py::test_html_wiring_vite_chat` 仍断言 `#source-evidence-panel` 必须存在（已取证为 I3-B 合法改动导致的过时前提，非产品缺陷）。
写域：`app/services/conversation/orchestrator.py`、`tests/test_evidence_frontend.py`。不改其他文件。
改动：
1. orchestrator.py 5.5 节 `build_guidance_decision` 调用后：当 `guidance_decision is not None and guidance_decision.target_gap == "origin"` 时调用 `mark_origin_asked(conv.profile)`（I3-C 已在 guidance.py 导出）；确认画像保存路径随后落库，使「问过即止」跨轮生效；不改变其他决策分支。
2. test_evidence_frontend.py：把「chat.html 必须含 source-evidence-panel 与『来源与交叉验证』标题」的断言更新为新前提——侧栏面板已按 2026-12-30 用户决策移除，来源改为 AI 回复内行内引用；保留其余接线断言（evidence.css/evidence.js/app.js/known-info.js 引用不删）与严格度，注释注明决策来源；可加一条「chat.html 不再含 source-evidence-panel」的反向断言保留牙齿。
验收：`pytest tests/test_origin_guidance_014.py tests/test_evidence_frontend.py tests/test_guidance_strategy.py tests/test_known_info_view.py tests/test_session_known_info_api.py -q` 全绿；新增/更新用例能真实失败（探针验证）；`pytest tests/test_frontend_contract.py tests/test_openapi_contract.py -q` 14/14；主库缺席。
验证：先存 before/hash；纯 diff；逐项输出与 exit 留 `Temp/opencode/i3e/`。
≤10分钟，超时停报，不联网读.env删库commit/push派子代理。