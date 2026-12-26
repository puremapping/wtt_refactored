# 启动门审批包 — 002 核心链路质量加固

**状态**：待人工批准（已停下，尚未派发任何 coder）
**批准方式**：人工回复“批准 002”（或指定要派发/暂缓的 T-ID）；任务书改版需重新批准。
**Feature 目录**：`specs/002-core-quality-hardening`

## 一、待派任务总览（35 项：T001–T035）

| 批次 | 任务 | 写域 / 模块 | 验证命令 | 体量 |
|---|---|---|---|---|
| 只读前置 | T001–T002 | 只读验证，不改文件 | pytest 全量基线、node 测试、pnpm build、契约文件哈希 | XS |
| F0 前置（**先做，阻塞后面**） | T003–T004 | `tests/conftest.py` | `pytest tests/test_agent_runtime.py tests/test_api.py` + 全量；检查 `data/wtt.db` 未生成 | S |
| 故事线 1（MVP，P1） | T005–T009 | `app/services/narrative.py`、`tests/test_narrative_guard.py` | `pytest tests/test_narrative_guard.py tests/test_llm_parse.py tests/test_itinerary_algo.py` | M |
| 故事线 2（P2） | T010–T014 | `app/services/recommend.py`、`tests/test_recommend_hardening.py` | `pytest tests/test_recommend_hardening.py tests/test_recommend_p2.py tests/test_multicity.py tests/test_api.py` | M |
| 故事线 3（P3） | T015–T020 | `app/services/agents.py`、`app/services/agent_runtime.py`、`app/routers/agents.py`、`tests/test_external_agent_hardening.py` | `pytest tests/test_external_agent_hardening.py tests/test_agent_runtime.py tests/test_agent_protocols.py tests/test_console_agents.py tests/test_agent_routing.py` | M |
| 故事线 4（P4） | T021–T025 | `app/services/analytics.py`、`tests/test_analytics_robustness.py` | `pytest tests/test_analytics_robustness.py tests/test_api.py` | S |
| 故事线 5（P5） | T026–T031 | `products/miniapp/mvp/platform/prompt_injection.py`、`products/miniapp/mvp/platform/server.py`、`products/miniapp/mvp/tests/test_context_hardening.py` | `pytest products/miniapp/mvp/tests/test_context_hardening.py products/miniapp/mvp/tests/test_prompt_injection.py` | M |
| 收口 Polish | T032–T035 | 只读验证 + 写 `sessions.md` | 全量 pytest + node 测试 + pnpm build + 契约测试 | S |

> 其余任务书分文件见同目录：`F0-*.md`、`D-US1-*.md`、`D-US2-*.md`、`D-US3-*.md`、`D-US4-*.md`、`D-US5-*.md`、`D-Polish.md`。

## 二、写域互斥确认

- 6 个写域交集为空：`tests/conftest.py`、`narrative.py`、`recommend.py`、`agents.py/agent_runtime.py/routers/agents.py`、`analytics.py`、`miniapp prompt_injection.py/server.py`。
- 新增测试文件互不重名（5 个）。
- 明确不碰：`tests/baseline/openapi-baseline.json`、`app/core/db.py`、`web/`、既有测试断言、`wtt_core/`、`docs/`。

## 三、基线事实（2026-12-24 已核验）

- 本地已有 `.venv`、`.env`（仅本地 SECRET_KEY）、`web/node_modules`、`web/dist`。
- 离线基线：`pytest tests/ products/miniapp/mvp/tests/` **318 passed**；`node --test web/tests/walks.test.js` **4 pass / 0 fail**；`pnpm build` 成功。
- 基线缺陷记录：未做 F0 前，单独运行 `tests/test_agent_runtime.py` 会在仓库创建 0 字节 `data/wtt.db`（已删除该临时产物）；F0 任务修复此隔离问题。

## 四、审批后执行序

1. 批准后派 T003–T004 给 1 个 coder（F0）；回报后 orchestrator 派 reviewer 合审。
2. F0 通过后，T005–US1 … T031–US5 五条故事线同批并行派 5 个 coder，各自按任务书写测试→实现→跑隔离测试。
3. 5 个 coder 回报后，派 1 个 reviewer 合并审本批改动（重点：跨故事接缝、契约未变、既有测试未削弱、零真实外部调用、`data/wtt.db` 未生成）。
4. 通过后执行 T032–T035 收口并更新 `sessions.md` 与 `tasks.md` 的 `[X]`。
