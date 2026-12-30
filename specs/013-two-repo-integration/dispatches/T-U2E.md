# T-U2E · US2 独立回归收口

- **对应任务**：T022（Phase 4 User Story 2）
- **目标**：完成 US2 独立离线回归并输出验收门结论。
- **写域**：无业务写域；仅可只读执行测试并把结论回报给 orchestrator（如需记录写 `specs/013-two-repo-integration/us2-checkpoint.md`）。
- **可机检验收判据**：
  1. `pytest tests/test_013_city_data_and_weather.py -q` 0 failed。
  2. 主工作区 `data/wtt.db` 运行前后不存在或字节长度不变；既有离线回归无新增失败。
  3. 回报逐条对应 `spec.md` US2 六个验收场景的结论与证据指针。
- **验证命令**：`.venv/Scripts/python.exe -m pytest tests/test_013_city_data_and_weather.py -q`。
- **体量估计**：≤8 分钟；只读回归，单包收口。
- **依赖**：T-U2A、T-U2B、T-U2C、T-U2D 全部完成；与 T-U1D、T-U3F 写域互斥，可并行。
- **硬约束**：零真实模型调用、零真实外部服务；不 commit/push。
- **回报格式**：结论 → 证据路径 → 下一步建议；禁粘日志与代码全文。
