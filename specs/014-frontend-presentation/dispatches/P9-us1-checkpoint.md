# P9 · US1 收口回归

- **对应任务**：T011（Phase 3 User Story 1）
- **目标**：只读跑 US1 定向前端单测、生产构建与前端/接口契约测试，输出 US1 验收门结论。
- **写域**：无业务写域；只读执行并把结论回报（如需记录写 `specs/014-frontend-presentation/us1-checkpoint.md`）。
- **验收判据**：
  1. `node --test web/tests/g4-actions-014.test.js` 0 failed。
  2. `pnpm --dir web build` exit 0；`node --test web/tests/*.test.js` 既有单测不退化。
  3. `pytest tests/test_frontend_contract.py tests/test_openapi_contract.py -q` 全绿；主工作区 `data/wtt.db` 不存在。
- **验证命令**：上述四条；完整命令/逐项输出/exit/主库检查留 Temp。
- **体量估计**：≤8 分钟；只读回归。
- **依赖**：P5、P6、P7、P8 全部完成。
- **硬约束**：不联网、不改断言之凑绿、不 commit/push。
- **回报格式**：结论 → 证据路径 → 下一步建议；禁粘长日志与源码全文。
