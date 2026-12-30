# R5b2 · 行程上下文业务投影稳定化

依据：R5b1根因A验收通过；既批每轮行程状态注入与策略对照确定性要求，串行收口根因B。
目标：同样业务状态的baseline/guided对照只差必要策略指令，不因随机会话元数据多出prompt差异，同时不丢真实行程或用户手改标记。
写域：仅 `app/services/conversation/orchestrator.py` 与新增 `tests/test_013_prompt_state_projection.py`。不改policies/guidance/guard/profile/旧测试/路由/baseline。
实现边界：为提供给模型的状态建立最小安全业务投影，去掉随机session_id/内部所有权键等不影响旅行语义元数据，保留城市、真实站点顺序/用时假设、用户手动修改与确认状态。不能固定全局UUID或去掉服务端所有权校验，不能删状态消息以凑断言。避免将精确坐标、编辑历史、敏感数据放prompt。
验收：原16旧断言全部通过；新真实两会话相同业务内容prompt相同，手改业务状态变化prompt相应变化；R5a+模式兼容测试保持。启动前.env屏蔽/FakeLLM/socket禁网/temp库，先存before/hash，纯before→after diff、完整命令结果exit、主库检查留Temp。
限10分钟；不全量/联网/删库/commit/push，超时或跨域停止。
