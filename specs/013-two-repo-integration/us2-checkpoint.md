# T-U2E · US2 只读回归收口

日期：2026-12-29。执行依据：已批 T022 / `dispatches/T-U2E-checkpoint.md`。

## 结论

US2 主套件 **25 passed，exit 0**；并行路线、行程、城市包及天气坐标归属定向套件最终 **169 passed，exit 0**；另补雨天备选采纳状态测试 **1 passed，exit 0**。主库 `data/wtt.db` 在各次执行前后均不存在。此结论仅为定向自动化回归通过，不等于 US2 所有产品语义均已完整证明，更不等于工作区全绿。

既有 `route-feasibility.md` 记录全量 **90 项失败**；本次未重跑全量、未归因或排除这些失败。

## 安全与只读边界

- 仅新增本报告；不修改业务、测试、baseline 或任务台账，不 commit/push，不删库。
- 用项目 `.venv/Scripts/python.exe`；启动前在 PowerShell 配置隔离环境、Temp 路径及 `PYTHONPATH`，Python 启动时由 Temp `sitecustomize.py` 在导入配置和测试前屏蔽 `.env`、注入 FakeLLM、阻断 DNS/HTTP/socket 外联、重定向默认库，并禁止 SQLite 连接 Temp 之外文件。
- 测试只用临时数据库、MockTransport 和 ASGI 内存传输；关闭 pytest 缓存及字节码写入。每次重跑使用不同 basetemp，不清理已有临时库。
- 首轮扩展套件 **162 passed / 7 failed，exit 1**：禁网守卫拦截 Windows asyncio 的本地唤醒 socketpair。完整证据保留 `first-attempt/`。仅修正 Temp 守卫，允许调用栈明确为标准库 `_fallback_socketpair` 的回环连接，仍禁止业务网络；未修改或放宽测试断言。重跑 169 passed。

## spec.md US2 六场景对应

| 场景 | 本次实际证据 | 判定与边界 |
|---|---|---|
| 1 无等级普通地点与严格景区校验 | `test_us2_s1_*` 18 项通过；城市包 validation/import/isolation 套件通过；场景3使用普通地点构造行程 | 导入、校验、城市列表及普通地点排线有证据；不将其扩大为所有推荐入口端到端已验收 |
| 2 跨城同名隔离 | `test_us2_s2_*` 2 项与城市包 isolation 套件通过 | 合成同名资料、坐标与跨城包引用隔离通过；未另跑所有证据 API 查询入口 |
| 3 顺序与参考用时 | `test_us2_s3_demo_city_order_and_reference_time_basis`、`test_itinerary_algo.py`、`test_itinerary_endpoint.py`、路线套件通过 | 顺序、到达时间、降级与旧入口形状回归通过；主套件 time_basis 断言允许无持久行程记录，不能单凭该项证明公开入口完整标注。开放窗口约束求解不在现有实现中，不能宣称保证入场 |
| 4 坐标天气、预览与采纳 | `test_us2_s4_session_coordinates_weather_and_backup_rules`、天气坐标归属套件通过；单独运行 `test_weather_backup_only_replaces_main_itinerary_on_adoption` 通过 | 假天气请求坐标/日期、超时手动兜底及行程状态对象“采纳才替换”有证据；不是实网天气或完整天气→室内候选→采纳 API 链路验收 |
| 5 精准路线不可用降级 | `test_us2_s5_precise_route_unavailable_falls_back_to_reference`、`test_route_estimate.py`、路线端点超时测试通过 | 未配置、异常、超时、非法响应回退有证据；未新增专门配额耗尽假例，未实网验证配额。可读提示的公开入口完整消费仍须接缝负责人确认 |
| 6 粗细并存与缺口诚实 | `test_us2_s6_*` 2 项通过 | 合成西安粗粒度条目保留空坐标、空票价并记录缺失说明，显式临时连接不打开默认主库；未扩大为全国真实数据完整性背书 |

## 命令、逐项输出与退出码

证据根目录（绝对路径）：
`C:/Users/mengzhe/AppData/Local/Temp/opencode/us2-checkpoint-20261229/`

- `run.ps1`：完整启动环境和调用脚本；`sitecustomize.py`：启动守卫。
- `us2-command.txt` / `us2-output.log` / `us2-exit.txt` / `us2.xml`：主套件，25 passed，exit 0。
- `targeted-command.txt` / `targeted-output.log` / `targeted-exit.txt` / `targeted.xml`：7 个定向文件，169 passed，exit 0。
- `run-adoption.ps1` 与 `adoption-*` / `adoption.xml`：单节点采纳补验，1 passed，exit 0。
- `run-quota.ps1` 与 `quota-*` / `quota.xml`：再次运行场景5及既有路线套件，17 passed，exit 0。文件名只是本次执行标签，**并无配额耗尽专门测试，不得据名声称已验证配额**；此处17项与前述结果重复，不累加为独立覆盖。
- `*-db-before.json` / `*-db-after.json`：时间戳、主库不存在及退出码。
- `first-attempt/`：首次扩展执行的原始命令、输出、exit 1、XML、库检查及守卫/脚本快照，不覆盖失败记录。

所有 `*-command.txt` 保留项目虚拟环境的 pytest 命令原文；输出使用 `-vv` 保留逐项结果，详细日志不粘入报告。

## 下一步

1. 由接缝负责人确认会话坐标实际进入排线、公开 time_basis/降级提示，以及天气预览到采纳完整 API 链路；不要用本次通过掩盖上述覆盖边界。
2. 获授权后补齐专门的配额耗尽回放与公开入口验收；真实服务须另行人批。本次不联网、不启用真实 provider。
3. 全量90项已知失败由编排负责人在收敛快照另行归因；本报告不宣称全量恢复。
