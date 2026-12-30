# T-P4 · 全量验证与证据归档

- **对应任务**：T033（Phase 6 Polish）
- **目标**：按 `specs/013-two-repo-integration/quickstart.md` 跑全量验证，汇总结果至 `validation-evidence.md`。
- **写域**：仅允许新增 `specs/013-two-repo-integration/validation-evidence.md`；禁止改业务代码、测试与基线（验证失败则如实回报，交对应负责人修复）。
- **可机检验收判据**：
  1. 离线 pytest 全量 0 failed、0 skipped；Node 单测全绿；`pnpm --dir web build` exit 0；契约测试与门禁回放全绿。
  2. 主工作区 `data/wtt.db` 运行前后不存在或字节长度不变；`.env` 未被改动；零真实模型与外部服务调用。
  3. 证据文档含每条命令真实输出摘要、基线数字与未验证项声明。
- **验证命令**：`quickstart.md` 第 1–5 条路径（离线 pytest、Node、`pnpm --dir web build`、契约、门禁回放）。
- **体量估计**：≤15 分钟；只读验证 + 单一证据文档，单包收口。
- **依赖**：Wave 1–6 全部完成且 T-P1、T-P2、T-P3 完成。
- **硬约束**：验证失败立即停止并如实回报，不反复诊断、不修改业务代码掩盖；不 commit/push。
- **回报格式**：结论 → 证据路径 → 下一步建议；禁粘长日志与代码全文。
