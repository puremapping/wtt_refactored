# T-U2D 定点审查与回归门禁

2026-12-29：T-U2D 仅指定 US2 25 项与 route_estimate 定向通过，扩展回归不全绿，**不标完成、不放行全量收口**。

- reviewer session：`ses_d3e096683ffeJZfnSTu7CF2Z0P`，只读核实失败日志与既有契约冲突。
- 证据：`<LOCAL_TMP>/T-U2D/extended-pytest.log`、`route-feasibility.md`。
- 必须区分内部字段泄露与新增公开来源标注、并行编排临时失败；不得删除/放宽旧测试凑绿。
- 会话坐标向排线入口传递尚未接线，挂 T-U1B/T-U1C 接缝；最终必须有入口级验证。
- `_load_itinerary_state` 未定义挂编排负责人确认，当前不得归因为无关错误而忽略。
- 真实路线服务未调用、未验证；保持禁用，需另批预算与资源。
