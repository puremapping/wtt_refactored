# T-P1 · 契约与 OpenAPI 基线复核

- **对应任务**：T030（Phase 6 Polish）
- **目标**：由 T-B1 / T-U1C 同一负责人复核 `tests/baseline/openapi-baseline.json` 与前端 7 入口契约测试，确保全部变更 additive 且无绕过基线。
- **写域**：仅允许修改 `tests/baseline/openapi-baseline.json`（唯一写入者，与 T-B1 同一负责人）；禁止改业务代码与其他测试断言。
- **可机检验收判据**：全部 50 路径键的既有字段集合与类型不变，新增字段均为 additive；`pytest tests/test_openapi_contract.py tests/test_frontend_contract.py -q` 全绿；逐条列出基线变更。
- **验证命令**：`.venv/Scripts/python.exe -m pytest tests/test_openapi_contract.py tests/test_frontend_contract.py -q`。
- **体量估计**：≤10 分钟；共享基线唯一负责人收口。
- **依赖**：T-U1C 完成；与 T-P2、T-P3 写域互斥，可并行。
- **硬约束**：不改写测试断言掩盖非预期变更；不 commit/push。
- **回报格式**：结论 → 证据路径 → 下一步建议；禁粘日志与代码全文。
