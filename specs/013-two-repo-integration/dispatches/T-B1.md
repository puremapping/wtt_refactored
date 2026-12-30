# T-B1 · 契约与 OpenAPI 基线冻结

- **对应任务**：T003（Phase 2 Foundational）
- **目标**：按 `specs/013-two-repo-integration/contracts/integration-contracts.md` 冻结 013→014 接缝字段与 OpenAPI additive 变更清单，由单一负责人同步更新基线。
- **写域**：仅允许修改 `tests/baseline/openapi-baseline.json`（唯一写入者）；可只读 `contracts/integration-contracts.md` 与 `spec.md`；禁止改业务代码、前端契约测试与其他基线。
- **可机检验收判据**：
  1. `tests/baseline/openapi-baseline.json` 仅做 additive 扩展，既有 50 路径键的字段集合与类型不变。
  2. `pytest tests/test_openapi_contract.py tests/test_frontend_contract.py -q` 全绿，7 入口文件名契约无变化。
  3. 变更清单在回报中逐条列出（新增路径或新增可选字段）。
- **验证命令**：`.venv/Scripts/python.exe -m pytest tests/test_openapi_contract.py tests/test_frontend_contract.py -q`。
- **体量估计**：≤10 分钟；共享基线单一负责人，独立成包避免写域冲突。
- **依赖**：T-B0 完成。
- **硬约束**：不绕过或改写测试断言掩盖非预期变更；不真实调用模型或外部服务；不 commit/push。
- **回报格式**：结论 → 证据路径 → 下一步建议；禁粘日志与代码全文。
