# FULL-FIX-A · 缺表降级与工具门控收窄

批准：用户 2026-12-30 全量归因四选甲（2甲：只有模型明确判非任务式或用户明确只想聊聊才限制工具；缺模式判断的旧调用不触发清空）。
写域：仅 `app/services/conversation/orchestrator.py`、`policies.py`。不改测试、correction_guard/corrections、路由、baseline、配置。
修复1（C组3项）：恢复 _build_reply_messages 缺表降级（R5b2把该调用提到try外导致 no such table: attractions 未捕获），缺表时安全降级不崩，不吞非预期异常。
修复2（D组13项）：区分 legacy_missing（缺mode字段的旧调用/旧替身）与模型明确判 non_task/显式只想聊聊；仅后者限制工具，legacy_missing 不置 tools=[]、不清空已产生的 web_search/generate_itinerary 工具调用；保留 R5b1 明确低置信硬门、行程动作授权、external consent拒绝零外发、每轮_delegated_to清理；不强制缺失mode为task。
验证：临时库启动前禁网/FakeLLM/.env屏蔽/主库缺席，定向 test_web_search_chat_tool.py、test_web_search_safety.py、test_profile_corrections.py、test_013_mode_compatibility.py、R5a、旧16nodeid；不改任何断言，不删测试。≤15分钟，纯before→after diff、完整命令逐项结果exit、主库与hash证据留Temp。失败如实报，不全量/联网/删库/commit/push。
