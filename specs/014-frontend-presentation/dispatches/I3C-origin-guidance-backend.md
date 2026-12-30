# I3-C · 后端：出发位置纳入引导缺口与已获知信息清单（反馈第 54/58 条后端部分）

依据：用户 2026-12-30——出发位置不是独立部件，而是「已获知信息清单」的组成部分；推荐（引导）模式下 AI 按需询问出发位置，纯聊天模式不追问。013 契约只 additive，不改已验收行为。
写域：`app/services/conversation/guidance.py`、`app/services/conversation/known_info.py`、必要时 `app/services/conversation/profile.py`；测试：新增/更新 `tests/` 下 guidance 与 known-info 相关用例（新文件 `tests/test_origin_guidance_014.py` 或就近扩展，不删旧断言）。不改前端/web/tests/baseline/OpenAPI 基线文件。
实现：
1. `build_known_info_view`：origin（出发地）已在 FIELD_LABELS；确保有值时正常进 groups（现状核对即可），并把 origin 作为**非阻塞**缺口加入 missing（`blocking_ready=False`，优先级低于 primary/hours/companions/destination），不改变既有四字段的条件与优先级。
2. `build_guidance_decision`：guided 模式下，当既有缺口都齐/接近齐但 origin 缺失时，允许 `collect_single_constraint` 或等价动作把 origin 作为单一话题按需询问一次（不阻塞 ready、不重复追问、用户拒绝或忽略即止）；`strategy_mode != "guided"`（纯聊天/baseline）绝不产生 origin 追问。保持 PRIORITY、forbid_open_destination_question、single_topic 等既有契约不变。
3. 纯函数、零 LLM、零网络、零 DB 约束不变；同输入同输出。
验收：新用例先红后绿（origin 缺口进 missing 且非阻塞；guided 模式可问 origin；baseline/纯聊天不问；既有 guidance/known-info 测试全数通过不回归）；`.venv\Scripts\python.exe -m pytest` 相关测试文件 + `tests/test_frontend_contract.py tests/test_openapi_contract.py` 全绿；主库缺席。
验证：先存 before/hash；纯 diff；完整命令/逐项输出/exit/禁网 FakeLLM 临时库证据留 `Temp/opencode/i3c/`。
≤15分钟，超时停报，不删断言、不联网读.env删库commit/push派子代理。