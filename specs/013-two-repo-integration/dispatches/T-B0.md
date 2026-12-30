# T-B0 · 只读基线核对

- **对应任务**：T001、T002（Phase 1 Setup）
- **目标**：冻结 013 开工前的基线事实，不改业务代码；核对本地 B 仓 2.2.1 可借鉴方法与许可边界是否与 `specs/013-two-repo-integration/research.md` R4/R6/R7/R10 一致。
- **写域**：仅允许新增 `specs/013-two-repo-integration/baseline-snapshot.md`；禁止修改两仓任何代码、测试、配置或台账。
- **可机检验收判据**：
  1. 快照含 OpenAPI 基线路径键数（50）、`web/` 7 入口文件名契约、pytest 基线全量通过数、`data/wtt.db` 不存在四项事实。
  2. 快照含 B 仓 `D:\fs\workspace\projects\WhereToTravel`（`89ca8d2`，2.2.1）与 `research.md` R4/R6/R7/R10 的一致性核对结论及证据指针；若不一致如实列出差异。
  3. 两仓 `git status --short` 与开工前一致，无新增或修改的业务文件。
- **验证命令**：只读查询 + `.venv/Scripts/python.exe -m pytest tests/ products/miniapp/mvp/tests/ -o addopts="" -q`（一条基线命令）。
- **体量估计**：≤8 分钟；只读核对且无写域冲突，单包收口。
- **依赖**：无。
- **硬约束**：不真实调用模型或外部服务；不读取或打印 `.env` 与密钥；不 commit/push；遇卡点如实回报，不反复诊断。
- **回报格式**：结论 → 证据路径 → 下一步建议；禁粘工具日志、代码全文与自述当证据。
