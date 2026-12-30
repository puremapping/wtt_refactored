# T-U1D · 离线评估回放 + US1 独立验收门

- **对应任务**：T014、T015（Phase 3 User Story 1）
- **目标**：把 US1 场景回放与模式误判率纳入 004 既有离线模拟评估与发布门禁，完成 US1 独立离线回归收口。
- **写域**：仅允许修改 `app/services/conversation/simulation/` 下文件；禁止改业务编排、路由、测试基线。
- **可机检验收判据**：
  1. 离线评估含 US1 场景回放与模式误判率指标，门禁按分层硬约束判定，无退步放行。
  2. `pytest tests/test_013_conversation_contract.py -q` 0 failed；回放零真实模型调用、零外部服务配额消耗。
  3. 输出 US1 独立验收门结论与证据路径。
- **验证命令**：004 既有离线评估入口 + `.venv/Scripts/python.exe -m pytest tests/test_013_conversation_contract.py -q`。
- **体量估计**：≤12 分钟；评估资产独立写域，作为 US1 独立验收门。
- **依赖**：T-U1C 完成。
- **硬约束**：自动化离线、零真实模型调用、零外部服务；不 commit/push。
- **回报格式**：结论 → 证据路径 → 下一步建议；禁粘日志与代码全文。
