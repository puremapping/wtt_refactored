# R5b2F · 原始行程叶子类型旁路定点修复

授权：R5b2两轮打回上报后，用户明确批准此一次定点修复。
目标：在ItineraryState恢复将name/city字符串化之前，为进入模型上下文的数据验证原始叶子类型，阻断嵌套所有权数据的字符串化旁路。
写域：仅 `app/services/conversation/orchestrator.py` 与 `tests/test_013_prompt_state_projection.py`。不修改状态类、prompt模块、旧测试、持久化规则、归属检查或其他文件。
验收：真实chat/FakeModel链路以主站点name={owner_user_id:PRIVATE_OWNER}（不混精确坐标或敏感词）注入，整个模型messages不含键和值；city等同类原始叶子亦校验；合法站点/顺序/确认/雨天语义保持；旧16及既有投影/R5a/模式边界定向通过。
证据：实施前采集app/tests/wtt_core全受保护文件hash、两目标before，纯before→after diff、完整命令逐项结果exit、禁网与主库缺席观测留Temp。
限10分钟，启动前.env屏蔽/FakeLLM/socket守卫与Temp库；不全量/外联/删库/commit/push。到点或新写域需求停止回报，不扩成重构。完成后独立reviewer定点审查；不得据定向绿宣称全项目通过。
