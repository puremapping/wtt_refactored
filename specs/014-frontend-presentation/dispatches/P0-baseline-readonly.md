# P0 · 014 只读基线核对

- **对应任务**：T001、T002、T005（Phase 1 Setup / Foundational）
- **目标**：只读记录 014 开工前基线，核对 013→014 接缝映射缺口，确认前端无新增外部 CDN 与框架依赖。
- **写域**：仅允许新增 `specs/014-frontend-presentation/baseline-snapshot.md`；禁止修改任何代码、测试、配置、`.env` 或台账。
- **验收判据**：
  1. 快照含 7 入口文件名契约（`tests/test_frontend_contract.py`）、OpenAPI 53 路径（`tests/baseline/openapi-baseline.json`）、`pnpm --dir web build` exit 0、`node --test web/tests/*.test.js` 通过数、`data/wtt.db` 不存在；全量 pytest 引用 `specs/013-two-repo-integration/full-regression-final.md`（2306/2307，唯一红项为守卫本机回环误拦），不重跑全量。
  2. 列出 `specs/013-two-repo-integration/contracts/integration-contracts.md` §1.1–§1.5 与 `specs/014-frontend-presentation/contracts/frontend-presentation-contracts.md` 的字段映射缺口（若有）。
  3. 确认 `web/vite.config.js` 与 `web/package.json` 无外部 CDN、无 React 等新框架依赖。
- **验证命令**：只读查询 + `pnpm --dir web build` + `node --test web/tests/*.test.js` + 两条契约测试 pytest。
- **体量估计**：≤10 分钟；只读与短命令链，单包收口。
- **依赖**：无。
- **硬约束**：不重跑全量、不联网、不读 `.env` 密钥、不 commit/push。

- **回报格式**：结论 → 证据路径 → 下一步建议；禁粘长日志与源码全文。
