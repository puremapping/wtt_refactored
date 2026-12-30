# AMAP-1 · 高德真实路线适配器与单城三站受限联调

批准：用户 2026-12-30「我帮你写好环境变量了 测试吧」，按既定门禁与 `route-feasibility.md` 单城3站、最多3次真实请求执行；此前已报个人认证5000次/日、免费额度内、只用库内GCJ-02坐标。
写域：`app/services/route_estimate.py`、新增 `app/services/amap_route.py`、新增 `tests/test_013_amap_route.py`。不改 `app/core/config.py` 默认值（PRECISE_ROUTE_ENABLED 保持 False）、不改路由/接口基线/tests既有断言/前端。
功能：高德 Web 服务步行路径规划 `https://restapi.amap.com/v3/direction/walking`（经度在前纬度在后、6位小数、GCJ-02）。Key 仅从 `PRECISE_ROUTE_API_KEY` 读取；任何日志、错误体、异常栈、响应摘要必须脱敏，禁止打印 Key 或带 Key 的完整 URL。只发送相邻有向路段坐标；不发画像、聊天、身份等额外字段。超时≤3秒、响应体≤70KB、无自动重试；失败/超时/非200/非法数值退回参考档并保留 `route_fallback`/`route_note` 在计算对象。公开来源固定「高德路线」，不透传内部 provider 键或内部 route_id；合格公开引用才标 `public_ref`，否则 `id_basis=local_leg`。
真实验证预算：**最多 3 次真实 HTTP 请求**，只用库内 GCJ-02 坐标、单城 3 站；超限立即停止。核对返回的时长/距离是否合理、公开字段与降级链路，记录实际请求数、HTTP状态、耗时、距离与估算配额消耗；不把单次结果当作实时路况保证。
离线测试用假传输覆盖成功、超时、非200、非法数值、脱敏与公开出处分层。启动前屏蔽.env打印（允许读取该单一键）、禁真实模型；真调用之外不得联网。日志、命令、逐项输出、退出码、脱敏请求计数与主库缺席证据留Temp。
≤15分钟，超时或需扩大写域/预算立即停报，不全量/删库/commit/push。
