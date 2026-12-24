# Quickstart Validation: 对话引导策略库与离线模拟评估

**Feature**: `004-dialogue-guidance-eval` | **Date**: 2026-12-24

本指南全部零真实 LLM、零真实外部服务、零真实业务库副作用。不需要真实 `GLM_API_KEY`；评估默认使用脚本/规则 persona 与确定性假模型输入。

## 1. 环境前提

- 已在仓库根目录完成本地依赖准备：
  - `.venv` 存在（或重新执行 `uv sync --frozen --extra dev`）；
  - `web/node_modules` / `web/dist` 已构建（用于契约回归，本 feature 不改前端）。
- 使用 `.venv/Scripts/python.exe` 运行测试与 CLI。
- 确认仓库不存在本地 `data/wtt.db`；若存在，先记录运行前字节长度，测试/评估后应保持不变。

## 2. 策略运行时验证

```powershell
.venv/Scripts/python.exe -m pytest tests/test_guidance_strategy.py tests/test_guidance_enforcement.py -o addopts="" -q
```

预期覆盖：

- 同一对话状态 + 同一策略配置重复计算得到相同 `strategy_id`；
- `baseline` 模式回复/兜底保持改造前语义；
- `guided` 模式在“目的地开放”场景给 2–3 个方向/候选，不输出纯目的地反问；
- 用户明确要求排行程/修改时既有工具与数据边界规则不被策略压制；
- 模型硬违规时服务端兜底替换，且模型调用次数不增加。

## 3. Persona / 指标 / 门禁验证

```powershell
.venv/Scripts/python.exe -m pytest tests/test_simulation_personas.py tests/test_simulation_metrics.py tests/test_simulation_gate.py tests/test_simulation_replay.py -o addopts="" -q
```

预期覆盖：

- 非法 persona（缺 ID、动机越界、耐心 <=0、fact_id 不存在）被拒绝；
- 指标按“已披露事实”计算，persona 有但未披露不计入幻觉；
- 撤回/纠正后的旧值残留被计为污染；
- 未 ready 会话按耐心/最大轮数计入分布，并单独报告未 ready 率；
- 分母为 0 时保留样本量；
- record-replay 相同指纹复现，指纹不匹配拒绝旧缓存；
- 空样本/分层缺失/污染率上升/目标改进不足时门禁不通过。

## 4. 默认 G1 基准运行

```powershell
# 报告写入系统临时目录；也可用 --output-dir 显式指定
.venv/Scripts/python.exe -m app.scripts.run_guidance_eval --benchmark g1-personas --strategies baseline,guided --output-dir .tmp-guidance-report
```

预期：

- 24 个 persona（4 个风格层 × 6 个）；
- baseline / guided 配对运行；
- 输出 `report.json` 与 `report.md`；
- `evidence_level=scripted_logic`；
- 不调用真实模型或网络；
- `data/wtt.db` 运行前后不存在或字节不变。

可核对报告中的最小指标：

- `personas.total == 24`
- 四个风格层每层样本量 >= 4
- `destination_open` 层无效提问率相对 baseline 下降 >=80% 或为 0
- `hard_constraint_violation_count == 0`
- 门禁结果与失败原因一致

## 5. 全量离线回归

```powershell
.venv/Scripts/python.exe -m pytest tests/ products/miniapp/mvp/tests/ -o addopts="" -q
node --test web/tests/walks.test.js
cd web; pnpm build; cd ..
.venv/Scripts/python.exe -m pytest tests/test_openapi_contract.py tests/test_frontend_contract.py -o addopts="" -q
```

预期：

- 既有 573 项测试 + 本 feature 新增测试全部通过；
- `pnpm build` 成功；
- OpenAPI / 前端契约测试通过；
- `data/wtt.db` 运行前后不存在或字节不变。

## 6. 关键反作弊 / 反退化检查

- 模拟器绝不能把 persona ground-truth 传给被测系统；
- 公开 `/api/chat` 不得新增 strategy/persona 输入参数；
- guided 模式不得新增模型调用（正常轮仍为抽取 + 回复两次）；
- 报告 JSON / Markdown 不得包含 `.env`、API key、鉴权明文或完整原始对话；
- 分母为 0 的指标不能被门禁当作通过；
- 未 ready 会话必须计入分布，不得被静默剔除。

## 7. 常见失败排查

| 症状 | 排查 |
|---|---|
| baseline 行为变化 | 检查是否误在 baseline 模式注入 guidance；对比 `_build_reply_messages` 输出 |
| guided 仍反问目的地 | 检查服务端策略兜底是否执行；确认回复替换发生在既有数据边界/工具校验之后且不影响其优先级 |
| 模型调用次数变多 | 确认策略决策是纯函数；兜底替换没有再次调用模型 |
| 指标虚高 | 检查未 ready 会话是否被剔除；确认比率输出分子/分母 |
| 报告包含敏感信息 | 检查 fingerprint 只含哈希，不含 `.env`；确认 CLI 不输出 API key |
