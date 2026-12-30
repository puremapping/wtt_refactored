# T-U1C-P · 对话四级优先级冲突矩阵（加开并行）

依据：已批 T-U1C 拆解中的优先级包；R4/R5不写本写域。
写域：仅 `app/services/conversation/correction_guard.py`、`app/services/conversation/corrections.py` 与新增 `tests/test_013_priority_matrix.py`。不改编排、路由、记忆画像、既有测试与基线。
范围：真实行为矩阵覆盖当下明确要求 > 会话级强意图 > 已确认长期记忆 > 模型自动候选；用户强意图同级按时间更近者胜、跨时区时间戳一致、当轮显式改序/覆盖被模型候选不得覆盖且须请示；已确认画像不被自动覆盖；不把纯聊天9字段与action_result争论扩大，不删/放宽既有断言；不实现R5生产接线。
验收：新测试与US1定向 `tests/test_013_conversation_contract.py` 真调用通过；临时库启动前禁网/FakeLLM/.env屏蔽；完整命令/逐项输出/exit/纯before→after diff/主库证据留Temp。
体量≤10分钟，不全量/联网/删库/commit/push。交reviewer，R5需写orchestrator与编排兼容，不与此包并行冲突。