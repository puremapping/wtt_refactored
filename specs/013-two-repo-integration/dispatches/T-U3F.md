# T-U3F · US3 独立回归收口

- **对应任务**：T029（Phase 5 User Story 3）
- **目标**：完成 US3 独立离线回归并输出验收门结论。
- **写域**：无业务写域；只读执行测试并把结论回报给 orchestrator（如需记录写 `specs/013-two-repo-integration/us3-checkpoint.md`）。
- **可机检验收判据**：
  1. `pytest tests/test_013_trust_and_consent.py -q` 0 failed。
  2. 主工作区 `data/wtt.db` 运行前后不存在或字节长度不变；既有记忆与机构定向测试无新增失败。
  3. 回报逐条对应 `spec.md` US3 八个验收场景的结论与证据指针。
- **验证命令**：`.venv/Scripts/python.exe -m pytest tests/test_013_trust_and_consent.py -q`。
- **体量估计**：≤8 分钟；只读回归，单包收口。
- **依赖**：T-U3A、T-U3B、T-U3C、T-U3D、T-U3E 全部完成；与 T-U1D、T-U2E 写域互斥，可并行。
- **硬约束**：零真实模型调用、零真实外部服务；不 commit/push。
- **回报格式**：结论 → 证据路径 → 下一步建议；禁粘日志与代码全文。
