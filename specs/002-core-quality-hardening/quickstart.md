# Quickstart Validation: 核心链路质量加固

**Feature**: `002-core-quality-hardening` | **Date**: 2026-12-24

本指南只做离线验证，不调用真实 LLM、高德或其他外部服务，不读取/输出 `.env` 中的真实密钥。

## 1. 环境前提

- 已在仓库根目录完成本地依赖准备（`uv sync --frozen --extra dev`、`cd web && pnpm install --frozen-lockfile && pnpm build`）。
- 使用 `.venv/Scripts/python.exe` 运行 pytest（不要使用系统 `python` 别名）。
- 确认仓库不存在本地 `data/wtt.db`，或记录其运行前字节长度；全量测试后应保持不变。

## 2. 分故事验证（可独立运行）

```powershell
# F0 前置：测试隔离（全量测试后检查 data/wtt.db 未被创建/修改）
.venv/Scripts/python.exe -m pytest tests/ -o addopts="" -q
Test-Path data/wtt.db   # 若运行前不存在，应为 False

# US1 / M4 叙述防幻觉与安全降级
.venv/Scripts/python.exe -m pytest tests/test_narrative_guard.py tests/test_llm_parse.py -o addopts="" -q

# US2 / M3 推荐边界与解释/分项一致性
.venv/Scripts/python.exe -m pytest tests/test_recommend_hardening.py tests/test_recommend_p2.py tests/test_multicity.py -o addopts="" -q

# US3 / M5 外部智能体安全与容错
.venv/Scripts/python.exe -m pytest tests/test_external_agent_hardening.py tests/test_agent_runtime.py tests/test_agent_protocols.py tests/test_console_agents.py -o addopts="" -q

# US4 / M7 分析看板健壮性
.venv/Scripts/python.exe -m pytest tests/test_analytics_robustness.py tests/test_api.py -o addopts="" -q

# US5 / M8 下游上下文加固
.venv/Scripts/python.exe -m pytest products/miniapp/mvp/tests/test_context_hardening.py products/miniapp/mvp/tests/test_prompt_injection.py -o addopts="" -q
```

## 3. 全量离线回归

```powershell
.venv/Scripts/python.exe -m pytest tests/ products/miniapp/mvp/tests/ -o addopts="" -q
node --test web/tests/walks.test.js
cd web; pnpm build; cd ..

# 契约未变：以下测试必须全绿，且 git diff 不包含 baseline / 前端契约 / schema 变化
.venv/Scripts/python.exe -m pytest tests/test_openapi_contract.py tests/test_frontend_contract.py -o addopts="" -q
```

基线参考（2026-12-24）：后端+小程序 318 项通过，Node 4 项通过，`pnpm build` 成功。新增测试后总项数应大于等于基线，失败数必须为 0。

## 4. 预期验收结果

- `data/wtt.db` 在测试前后不存在或字节一致（F0 生效）。
- 5 个新增测试文件分别覆盖对应规格的 Acceptance Scenarios 与 Edge Cases，且可单独运行通过。
- 无真实网络请求：测试中的外部调用均使用注入的假 opener/假 LLM/临时 SQLite 库。
- `git diff --name-only` 仅包含 `plan.md` 允许的写域文件与规格文档，不包含 `tests/baseline/openapi-baseline.json`、`app/core/db.py`、`web/` 或既有测试断言修改。

## 5. 手工快速核对（可选，不启动真实模型）

```powershell
# 直接调用服务层核对边界行为（不访问网络）
@'
from app.services import recommend as rec
print(rec.recommend("探索/新奇", intensity=99, top_k=0, city="   "))
print(rec.recommend("探索/新奇", intensity=-5, top_k=3, city="不存在的城市"))
from app.services import analytics as ana
print(ana.overview(days=0))
'@ | .venv/Scripts/python.exe -
```

预期：前两行返回 `[]`（无城市/空 top_k/未知城市），`overview(days=0)` 不抛异常且 `days` 归一化为 30；若本机没有可用的 `data/wtt.db`，应避免直接调用依赖真实库的查询函数，改用测试夹具验证。
