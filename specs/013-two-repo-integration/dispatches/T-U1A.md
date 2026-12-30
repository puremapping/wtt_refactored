# T-U1A · US1 测试先行 + 行程表状态对象

- **对应任务**：T008、T009（Phase 3 User Story 1）
- **目标**：先写 US1 离线测试并确认 FAIL，再新增会话内行程表持久对象，覆盖 `spec.md` US1 七个验收场景。
- **写域**：仅允许新增 `tests/test_013_conversation_contract.py` 与 `app/services/conversation/itinerary_state.py`；禁止改 `orchestrator.py`、`policies.py`、路由与 `app/core/*`。
- **可机检验收判据**：
  1. 测试先写并确认 FAIL（记入回报），再实现状态对象后转绿。
  2. 状态对象按 `data-model.md`「行程表.session_id」「行程表.city」「行程表.stops」「行程表.time_basis」「行程表.assumptions」「行程表.weather_backup」校验站点顺序、城市一致与参考用时口径。
  3. 测试断言无「仅文本承诺、无动作与说明」响应，且「行程表.user_overrides」时间戳优先级与模型请示规则成立。
- **验证命令**：`.venv/Scripts/python.exe -m pytest tests/test_013_conversation_contract.py -q`（先红后绿，记录两次结果）。
- **体量估计**：≤12 分钟；测试与状态载体同属一个可独立验收切片，单包内不自跨模块写域。
- **依赖**：T-B2、T-B3 完成。
- **硬约束**：零真实模型调用、零真实外部服务、零主工作区 `data/wtt.db` 写入；不 commit/push。
- **回报格式**：结论 → 证据路径 → 下一步建议；禁粘日志与代码全文。
