# Polish Evidence — 002 核心链路质量加固（T032–T035）

**记录时间**：2026-12-24
**执行者**：orchestrator
**状态**：全部 35 项任务（T001–T035）完成并通过验收

## T032 全量离线回归

- 命令：`.venv/Scripts/python.exe -m pytest tests/ products/miniapp/mvp/tests/ -o addopts="" -q`
- 结果：**573 passed in 72.77s**（exit=0）
- 构成：基线 318 项 + 本特性新增 255 项
  - US1：`tests/test_narrative_guard.py` 21 项
  - US2：`tests/test_recommend_hardening.py` 36 项（第 2 轮 +1 双城矩阵）
  - US3：`tests/test_external_agent_hardening.py` 116 项（第 1 轮 85 + 第 2 轮 31）
  - US4：`tests/test_analytics_robustness.py` 60 项（第 1 轮 35 + 第 2 轮 25）
  - US5：`products/miniapp/mvp/tests/test_context_hardening.py` 22 项（第 1 轮 20 + 第 2 轮 2）
- 完整日志：`C:\Users\mengzhe\AppData\Local\Temp\opencode\002-full-suite-final.log`

## T033 前端与契约回归

| 检查 | 命令 | 结果 |
|---|---|---|
| 前端 Node 测试 | `node --test web/tests/walks.test.js` | **4 pass / 0 fail**（exit=0） |
| 前端生产构建 | `cd web && pnpm build` | 成功（exit=0，7 个 HTML 入口与 assets 产物齐全） |
| 接口与前端契约测试 | `.venv/Scripts/python.exe -m pytest tests/test_openapi_contract.py tests/test_frontend_contract.py -o addopts="" -q` | **8 passed**（exit=0） |

## T034 零副作用与写域/契约边界

- `data/wtt.db`：全量测试与构建后 `Test-Path data/wtt.db` → **False**（仓库无真实库副作用）。
- 契约文件 SHA-256 对照 `baseline-evidence.md`：**12/12 一致**，包含 `tests/baseline/openapi-baseline.json`、`app/core/db.py`、`tests/test_openapi_contract.py`、`tests/test_frontend_contract.py`、`web/vite.config.js` 与 7 个页面 HTML。
- 本特性修改文件（9 个，均属声明写域）：
  - `app/services/narrative.py`（US1）
  - `app/services/recommend.py`（US2）
  - `app/services/agents.py`、`app/services/agent_runtime.py`、`app/routers/agents.py`（US3）
  - `app/services/analytics.py`（US4）
  - `products/miniapp/mvp/platform/prompt_injection.py`、`products/miniapp/mvp/platform/server.py`（US5）
  - `tests/conftest.py`（F0）
- 本特性新增测试文件（5 个）：
  - `tests/test_narrative_guard.py`
  - `tests/test_recommend_hardening.py`
  - `tests/test_external_agent_hardening.py`
  - `tests/test_analytics_robustness.py`
  - `products/miniapp/mvp/tests/test_context_hardening.py`
- 未修改：OpenAPI baseline、DB schema、前端 `web/` 页面契约、既有测试断言、`wtt_core/`。
- **外部并行变更说明**：收口期间仓库 HEAD 出现外部提交 `e255037 ci: add verify workflow (pytest + node tests) on PR`，仅新增 `.github/workflows/verify.yml`，不是本特性产物，未计入上述写域清单，orchestrator 未修改或回退该文件。

## T035 收口与验收汇总

- 5 条故事线初始审查 + 4 条小修轮复核均由只读 reviewer 通过，详见 `sessions.md`。
- 小修轮引入的新增测试与生产改动已由同一批 reviewer 复核通过（US2/US3/US4/US5），无阻塞项。
- `tasks.md` 中 T001–T035 全部勾选为 `[X]`。
- 已知非阻塞残留（不阻塞本特性收口，已记入 `project-plan.md` Backlog）：
  1. M5：`update_agent` 非字符串 `auth` 归一与测试；`protocol`/`kind`/`region` 非字符串健壮性；SSRF 私网/回环地址限制评审；HTTPError 错误体限读与截断边界脱敏保护。
  2. M8：`/api/context` 导出层是否净化原文/明确下游只用 `injected_system_prompt`；`products/miniapp/mvp/README.md:120` “13 个字段”应为 12；`spec.md` “集合”措辞与 data-model 对齐；`sanitize_context_text(limit=1)` 边界；docstring 补 `must_see`。
  3. M7：US4 直测样本增加 40 天前旧记录，区分 30 与 3650 天窗口。
  4. M3：`/api/recommend` 路由层 `or 3`/`or 8` 与 service 归一化口径差异另立规格。
  5. M4：叙述 suspects 提示可读性优化；无 NER 下裸后缀拼接属已知限制。
