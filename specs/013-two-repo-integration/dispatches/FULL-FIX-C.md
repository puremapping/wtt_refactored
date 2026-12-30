# FULL-FIX-C · 已批契约迁移（1甲/3甲/4甲 的测试侧落实）

批准：用户 2026-12-30 明确选择1甲（收窄锚点）、3甲（迁移旧严格9字段为允许additive）、4甲（迁移机构身份夹具补授权两段）；另2甲业务修复已由FULL-FIX-A落地。
写域：仅测试文件——`tests/test_web_search_chat_tool.py`、`tests/test_chat_api.py`（如存在严格9键断言）、`tests/test_agent_identity.py`、`tests/test_013_priority_matrix.py`、`tests/test_013_r5_wiring.py`。禁改业务/路由/baseline/守卫；严禁删用例、跳过或放成恒真断言。
迁移清单：
1 E类3甲：web_search_chat_tool 5项及chat_api严格9键断言（含不配置不扣预算等），改为「原有9键全部存在且既有值不变 + 允许013 additive 5字段（若有）」，仍断言业务结果与预算语义，不删既有断言。
2 A类4甲：test_agent_identity.py::test_external_agent_identity_keeps_kind 补合法机构row与首次知情授权两段，保留external身份与拒绝零外发断言，不绕过orchestrator外联闸。
3 1甲衍生4项：test_013_priority_matrix.py 的replace/clear两项与test_013_r5_wiring.py 的 test_real_priority_confirmed_session_and_current、test_later_pace_replacement_does_not_promote_stale_model_value，按「普通字段恢复旧墓碑语义只拦旧值放行新值、仅确认过的primary单值保留确认锁」改期望方向，保留四级优先级与时间更近规则断言。
验证：隔离启动前禁网/FakeLLM/.env屏蔽/临时库/主库缺席，定向上述5文件 + 既有依赖套件全绿；每个迁移点逐条列出「原断言→新断言→保留的不变量」供reviewer核查。
≤15分钟，纯before→after diff、完整命令/逐项结果/exit、主库与hash证据留Temp；不得用全量代替定向验证。
