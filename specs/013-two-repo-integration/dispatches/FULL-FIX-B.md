# FULL-FIX-B · 纠正锚点收窄

批准：用户 2026-12-30 选1甲——收窄锚点，只冻结用户确认过的单值字段（如 primary），列表字段回到旧墓碑语义「只拦旧值、放行新值」，并修列表传参 bug。
写域：仅 `app/services/conversation/correction_guard.py`、`corrections.py`。不改测试、orchestrator/policies、路由、baseline。
修复 B组11项 + C组:563：corrections.py:508-528 不再对普通纠正字段写全覆盖强意图锚点，仅对确认过的 primary 单值保留确认锁；correction_guard.py:414-422 恢复旧墓碑语义（只拦已删/已纠正旧值、放行新值），列表不再整段丢弃且不能把列表值直接传给只接受标量的 _affirmative_remention。保留 013 四级优先级纯函数接缝与「用户手动动作同级取时间更近」已验收语义，不退回 R5a/R5b 已验收能力。
验证：临时库启动前禁网/FakeLLM/.env屏蔽/主库缺席，定向 test_correction_guard.py、test_profile_corrections.py、tests/test_013_priority_matrix.py、US1/US3；不改任何既有断言，不删测试。≤15分钟，纯before→after diff、完整命令逐项结果exit、主库与hash证据留Temp。失败如实报，不全量/联网/删库/commit/push。
