# FULL-1 · 严格隔离全量回归

依据：已批T-P4全量验证与用户持续推进；先前全量2278通过29失败未安装禁网/统一FakeLLM，非正式验收，仅作候选失败清单。
写域：仅新增 `specs/013-two-repo-integration/full-regression-isolated.md`；不得修改、移动、重命名、删除.env或任何工作区业务/测试/配置/数据库。Temp可写启动器与证据。
强制前置：应用和pytest导入之前屏蔽.env读取（仅进程内）、真实模型客户端构造拒绝、HTTP/socket/DNS阻断（Windows标准库socketpair内部回环例外精确限定）、SQLite审计拒绝工作区所有真实库连接，默认DB指向Temp。测试自身FakeLLM允许使用，不以固定答案替代所有用例期望。
启动全量前先自检：非法外联/真实模型/主库连接各主动探测被拒绝，.env文件只做字节hash不打印内容；自检失败立即停止不能跑pytest。覆盖app/tests/wtt_core/data所有受跟踪+未跟踪非缓存文件，存前后hash清单。仅sessions治理档案变化可单列不停止；业务快照漂移则测试报告标无效。
执行：项目venv pytest tests/ products/miniapp/mvp/tests/ -o addopts="" -q --tb=short（单次，不加其他诊断或collect-only）；15分钟到点停止，不让测试进后台无人管理。记录passed/failed/skipped/exit、完整失败nodeid及根因候选，不改断言，不追加测试。最终代码下R5a46旧例覆盖随全量结果明确列出。
证据：完整启动脚本、守卫自检、命令日志exit、网络/模型/主库拒绝计数与归因、前后hash、主库缺席观测、.env前后hash（不可有内容），输出可独立审阅。先前29失败仅作对照，不称013前已有失败。
