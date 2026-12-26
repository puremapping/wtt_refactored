# 任务书 US1 — 行程叙述防幻觉校验与失败安全降级（T005–T009）

**状态**：待批准后派发
**模块**：M4 行程编排、修改与叙述
**写域（唯一允许修改/新增）**：`app/services/narrative.py`、新增 `tests/test_narrative_guard.py`
**体量**：M
**依赖**：F0（T003–T004）完成

## 目标

- 修复 `_verify_narrative` 当前“候选片段里任意位置包含真实站名就整体放行”的粗粒度判断：真实站名相邻/同句夹带虚构后缀地点（如“天坛公园和中山公园”“天坛公园附近的中山公园”）必须被报告；保留 BUG-10 干净叙述/真实全称与简称不误报；空文本返回 `(True, [])`；`suspects` 最多 5 项。
- `narrate()` 在首次输出为空或校验失败时最多重写 1 次；重写仍为空/失败时返回由真实站点 `name`/`arrive`、`hours`、`motivation` 拼出的确定性安全叙述，绝不返回已知含虚构地点的原文；函数签名与返回类型 `str`、行程接口响应结构不变。
- 测试先行：先写 `tests/test_narrative_guard.py` 并确认失败，再实现。

## 必读

- `specs/002-core-quality-hardening/spec.md`（US1、FR-001~FR-003）
- `data-model.md` §1（`NarrativeCheckResult`、`NarrativeFallback`）
- `contracts/quality-hardening-contracts.md` C1
- `research.md` R1

## 可机检验收判据

- [ ] `tests/test_narrative_guard.py` 覆盖：相邻/同句真实+虚构片段检测、干净叙述/简称不误报、空文本、`suspects` 上限；
- [ ] `narrate()` 假 LLM 测试覆盖：首次成功 1 次调用；重写成功 2 次调用；重写仍失败/为空返回安全叙述且不含虚构地点、总调用 ≤ 2；
- [ ] `.venv/Scripts/python.exe -m pytest tests/test_narrative_guard.py tests/test_llm_parse.py tests/test_itinerary_algo.py -o addopts="" -q` 全绿；
- [ ] `git diff --name-only` 仅含本任务写域文件；不调用真实 LLM；不改 `wtt_core/`、OpenAPI baseline、既有测试。

## 验证命令

```powershell
.venv/Scripts/python.exe -m pytest tests/test_narrative_guard.py tests/test_llm_parse.py tests/test_itinerary_algo.py -o addopts="" -q
git diff --name-only
```

## 回报格式

结论 → 证据路径（新增测试列表与运行摘要、改动文件列表）→ 下一步建议。
