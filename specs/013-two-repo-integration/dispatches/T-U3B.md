# T-U3B · US3 平台级信源统一调权与发布门禁

- **对应任务**：T025（Phase 5 User Story 3）
- **目标**：扩展 `app/services/source_feedback.py` 实现按平台总体推荐满意度背后的支撑信源统一调权，与对话策略同级接受离线评估与发布门禁。
- **写域**：仅允许修改 `app/services/source_feedback.py`；禁止改 `evidence.py`、`routers/evidence.py`、`conversation/simulation/`（由 T-P3 收口）。
- **可机检验收判据**：
  1. 按 `data-model.md`「信源权重.source_key」「信源权重.weight」「信源权重.version」「信源权重.gate_result」实现上下限、时间衰减、探索保底与版本化回退。
  2. 不改交叉验证结论、不删任何来源；用户明确排除某来源的强意图高于平台权重；不做个人级显式信源打分，不按「点开」信号调权。
  3. 门禁不通过时 0 次发布；`tests/test_013_trust_and_consent.py` 全绿。
- **验证命令**：`.venv/Scripts/python.exe -m pytest tests/test_013_trust_and_consent.py -q`。
- **体量估计**：≤12 分钟；信源权重独立文件族，单独成包。
- **依赖**：T-U3A 完成；与 T-U1B、T-U2B、T-U3C 写域互斥，可并行。
- **硬约束**：确定性函数、无黑箱自学习；零真实模型调用、零真实外部服务；不 commit/push。
- **回报格式**：结论 → 证据路径 → 下一步建议；禁粘日志与代码全文。
