# T-U1C · 强意图请示 + 路由接缝 + 应用装配

- **对应任务**：T012、T013、T006（Phase 3 User Story 1 + Phase 2 装配收口）
- **目标**：实现全局优先级与强意图时间戳请示规则；暴露 additive 接缝字段；由唯一负责人收口 `app/main.py` 路由装配。
- **写域**：仅允许修改 `app/services/conversation/correction_guard.py`、`app/services/conversation/corrections.py`、`app/routers/chat.py`、`app/routers/itinerary.py`、`app/main.py`（唯一写入者）；禁止改 `app/core/*`、OpenAPI baseline、其他路由。
- **可机检验收判据**：
  1. 全局优先级「当下明确要求 > 会话级强意图 > 已确认长期记忆 > 模型自动抽取候选」成立；按 `data-model.md`「行程表.user_overrides」判定同级时间更近者优先，模型覆盖性提议须请示。
  2. 路由仅暴露 `contracts/integration-contracts.md` §1.1/§1.2 的 additive 接缝字段，不改既有字段集合；`app/main.py` 装配不破坏 7 入口契约。
  3. US1 + OpenAPI + 7 入口契约测试全绿。
- **验证命令**：`.venv/Scripts/python.exe -m pytest tests/test_013_conversation_contract.py tests/test_openapi_contract.py tests/test_frontend_contract.py -q`。
- **体量估计**：≤15 分钟；共享 `main.py` 由本包单一收口，强意图与路由接缝成套验收。
- **依赖**：T-U1B 完成，且 T-B1 的基线冻结已生效。
- **硬约束**：路由层只做参数校验、调用服务与组装响应（宪法 I）；零真实模型调用、零真实外部服务；不 commit/push。
- **回报格式**：结论 → 证据路径 → 下一步建议；禁粘日志与代码全文。
