# R5a · 每轮对话接入画像与优先级规则

依据：已批画像恢复五包第5步 + T-U1C-P优先级矩阵已验收；R4路由与R4S三态开关已验收。
写域：仅 `app/services/conversation/orchestrator.py`、`policies.py`、`guidance.py` 与新增 `tests/test_013_r5_wiring.py`；不改 correction_guard/corrections（已冻结）、long_term_memory/memories、路由、baseline或既有测试断言。
范围：真实每轮对话消费 `auto_update_profile_doc`（仅当R4S effective_enabled为真，总闸默认关闭不擅开）、消费 `resolve_profile_priority` 四级优先级纯函数接缝、保持 `_all_user_text` 紧邻 `_merge_profile` 或显式传user_text（T-U3D ContextVar约束）、保持画像抽取与回复生成两次独立模型调用（宪法II）；敏感轮次零画像内容写入、会话级坐标/行程表不进长期画像。纯聊天自然回应，不因接线给普通聊天额外要求。
不处理T-U1C扩展16项编排兼容（留R5b单独写orchestrator，串行），不实现014界面。
验收：新增真实行为断言与US1、US3定向在启动前禁网/FakeLLM/.env屏蔽临时库通过；命令、逐项结果、exit、纯before→after diff、主库证据留Temp。旧断言不得放宽或跳过；超10分钟停止并如实回报。
