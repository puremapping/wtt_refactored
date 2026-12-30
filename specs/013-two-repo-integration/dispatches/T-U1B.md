# T-U1B · 每轮状态注入 + 模式判断

- **对应任务**：T010、T011（Phase 3 User Story 1）
- **目标**：在对话编排每轮注入当前行程表状态并保证 `action_result` 不失耦；实现模型每轮模式判断、用户显式指令覆盖、低置信兜底非任务式。
- **写域**：仅允许修改 `app/services/conversation/orchestrator.py`、`app/services/conversation/policies.py`、`app/services/conversation/guidance.py`；禁止改 `itinerary_state.py`、`correction_guard.py`、路由与 `app/main.py`。
- **可机检验收判据**：
  1. 每轮响应带 `contracts/integration-contracts.md` §1.1/§1.2 的 `action_result`（执行、待确认或明确未执行及原因），无「仅文本承诺、无动作与说明」。
  2. 模式每轮输出（非任务式聊天 / 任务式推荐），用户显式指令优先，置信不足兜底非任务式；非任务式下不追问、不弹行程动作但仍允许隐式抽取。
  3. US1 测试全绿，既有离线回归无新增失败。
- **验证命令**：`.venv/Scripts/python.exe -m pytest tests/test_013_conversation_contract.py -q`。
- **体量估计**：≤15 分钟；三文件同属对话编排文件族，单独成包避免跨模块写域过宽。
- **依赖**：T-U1A 完成。
- **硬约束**：保持每轮画像抽取与回复生成两次独立调用（宪法 II）；零真实模型调用、零真实外部服务；不 commit/push。
- **回报格式**：结论 → 证据路径 → 下一步建议；禁粘日志与代码全文。
