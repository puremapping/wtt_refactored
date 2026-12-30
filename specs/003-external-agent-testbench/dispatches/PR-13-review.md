# PR #13 外部线审查任务书（Issue #12 · 003 规格归档）

- **PR**：https://github.com/puremapping/wtt_refactored/pull/13 （`feat/issue-12` → `main`，作者 `weige881`）
- **对应 Issue**：Issue #12（任务书副本 `specs/003-external-agent-testbench/dispatches/EXT-12.md`）
- **CI**：`gh pr checks 13` → `verify pass`（1m15s，run 51929135448）
- **改动清单**：仅 3 个新增文件（+109/−0）：
  - `specs/003-external-agent-testbench/plan.md`（+47）
  - `specs/003-external-agent-testbench/tasks.md`（+24）
  - `specs/003-external-agent-testbench/validation-evidence.md`（+38）
- **完整 diff 原文**：见下方或直接从 GitHub 拉取（orchestrator 已读全量 diff，内容要点与核查点如下；文件本身不在当前工作区，请以本任务书摘录与判断要点审查，也可通过只读读取本地 `specs/003-external-agent-testbench/` 已有文件对照）。为便于 reviewer 无 shell 审 diff，下面附全文要点与原文关键行：

## Issue #12 验收判据
1. `tasks.md` 按已实现内容列出任务并全勾 `[X]`，明确标注实现 PR #6 与 10 条验收判据的对应关系。
2. `plan.md` 记录架构决策（复用 `ExternalAgent`、SQLite 动态建表、写事务门禁、团队限流、指纹与并发策略）与写域边界。
3. `validation-evidence.md` 基于最新 main 的真实 CI 与本地测试结果填写数字（pytest passed/failed/skipped、node pass、pnpm build、契约测试、verify CI 结论），不得编造或留占位。
4. 三个文件均不含本机绝对路径或真实密钥，统一使用 `[LOCAL_TMP]` 占位。
5. 写域：只新增上述 3 个文件；禁改代码、测试、`docs/**`、`.github/**`、既有 `specs` 与 `dispatches/**`。

## 已核对事实（orchestrator 预查）
- PR 文件列表恰为上述 3 个新增文件，`changedFiles=3`，`mergeable=MERGEABLE`，基于 main `8bbb9b4`（含 PR #5）。
- `verify` CI pass（run 51929135448）。
- PR #6 确实新增了 `tests/test_agent_testbench.py`（含 `test_only_own_agency_can_probe`、`test_invalid_input_no_request`、`test_unsaved_form_over_real_loopback_http`、`test_unknown_stored_result_is_safe_and_blocks_publish` 等用例），以及 `docs/design/DESIGN-agent-testbench.md`、`app/services/agent_testbench.py`（`agent_test_attempts` / `agent_test_results` 两张表、HMAC-SHA256 指纹、20 次/分默认限流、20s 超时/1 MiB 上限）。
- 相对链接格式：`specs/003-external-agent-testbench/plan.md` 中 `../../web/src/console.js` 解析为仓库根 `web/src/console.js`，路径层级正确。

## diff 内容核查要点（请逐条判断）
1. **数字真实性/口径诚实**：`validation-evidence.md` 明确写明「本次归档未在本地重跑测试，分版本列出引用来源」：
   - 第一组引用 PR #5 的 verify 日志（临时合并提交 `ddba45f` = `366dd9e` 合入 `6826ef0`，称与最终 squash `8bbb9b4` 的 49 个文件补丁一致）：pytest **1983 passed, 0 failed, 0 skipped, 3 warnings, 79.54s**、node **94 pass**、build **349ms**、verify run 51923734404 success；
   - 第二组引用 PR #6 修订版（`a025468`）本地与 CI 结果：pytest **1839 passed**、测试台 **42 passed**、契约 **14 passed**、node **79 pass**、verify run 51919920723 success，并明确标注「两组结果对应不同版本，不能相加」「CI 未单列契约两文件小计，14 项来自独立运行」；
   - 检查是否把「引用未重跑」如实披露、数字之间是否自洽（1983 = 1839 + PR #5 新增 144，42 = 41 + 1 个新增未知 code 用例，逻辑自洽）；是否满足 Issue #12「基于最新 main 的真实 CI 与本地测试结果填写」的要求（注意本 PR 自己的 CI verify 也 pass，文中是否补充了本 PR CI 数字或属于可接受偏差）。
2. **技术描述与代码一致性**：核对 `plan.md` 对 `ExternalAgent` 复用、20 秒超时、1 MiB+1 字节、不跟随重定向、HMAC-SHA256 指纹（含 Coze `external_id`）、`BEGIN IMMEDIATE` 两表与序号单调覆盖、`publish_agent`/`update_agent` 事务内门禁的描述是否与 PR #6 实际实现一致（可参考本地 `app/services/agent_testbench.py` 与 `docs/design/DESIGN-agent-testbench.md`，注意当前工作区在 `feat/010-auto-extract` 分支，但 PR #6 代码已在其中）。
3. **格式与卫生**：无本机路径、无密钥/占位符泄漏、无编造日志路径、无越界文件、链接未指错文件；tasks.md 10 项全 `[X]`。

## 回报格式
结论（通过 / 打回 + 逐条判据核对）→ 证据路径 → 下一步建议（是否可 approve/merge；若需补数字请注明）。
