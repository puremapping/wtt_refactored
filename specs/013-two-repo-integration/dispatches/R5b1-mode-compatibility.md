# R5b1 · 模式判定与原对话编排兼容修复

依据：已批T-U1B/C范围与用户持续推进；R5a第一轮返工验收通过后串行执行。
目标：消除缺失模式判断被一概强制固定闲聊回复引发的16项兼容失败中的模式门控根因，不降低非任务式和机构授权安全。
写域：仅 `app/services/conversation/orchestrator.py`、`policies.py`、`guidance.py`、新增 `tests/test_013_mode_compatibility.py`。不改既有测试/guard/profile/机构服务/路由/baseline。
范围：区分旧模型/旧调用方缺失mode数据与模型明确低置信/非任务判断；缺失不应吞普通正常回复、guided或工具拦截后no-tools重问。显式只聊聊/不出门仍优先，模糊低置信不能擅自生成行程；用户明确要推荐仍给结果。保留地区builtin接管，external需明确consent且拒绝零外发；保留每轮_delegated_to清理。不能强制所有缺失mode为task或关闭非任务保护。
验收：使用r5b_evidence/nodeids.json所列16原断言和新增真实模式边界、R5a测试进行定向；动态prompt随机session_id导致差异如仍在留R5b2，不冒称整组通过。测试不改不跳过，真实失败如实列。≤10分钟，仅定向；启动前禁网/env屏蔽/FakeLLM临时库，before→after纯diff/hash/完整命令结果exit主库证据留档。
