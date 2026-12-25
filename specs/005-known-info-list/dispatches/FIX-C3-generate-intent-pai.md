# FIX-C3：`_is_generate_intent` 支持「排行程」类明确指令（专项，含双轨回归）

- **批准**：用户 2026-12-25「提交然后C3」明确批准（C1+C2 已提交 `d2c4aed` 后执行）
- **执行模式**：建议在 FIX-C1/C2 完成验收后单独执行，避免并行 coder 写中间态代码干扰全量回归
- **体量**：小-中（≤15–20 分钟）
- **根因来源**：R2 真实 GLM 对照——「别问了，直接给我排行程吧」在 `baseline`/`guided` 下均未触发 `generate_itinerary`（`app/services/conversation/policies.py:54-60` 触发词与正则未覆盖「排行程」口语）。

## 目标

让「排行程」类**明确指令**能命中 `_is_generate_intent` 白名单；同时不引入误触发、不改变 `baseline`/`guided` 的其他语义、不破坏任何既有断言。

## 写域（唯一允许写入）

- `app/services/conversation/policies.py`（**仅限 `_is_generate_intent` 函数内部**）
- 新增 `tests/test_generate_intent_pai.py`

严禁改：`policies.py` 其他函数（`_clean_reply`、工具白名单、数据边界等）、`guidance.py`（含 C2 改动）、`orchestrator.py`、`prompts.py`、`profile.py`、`models.py`、`simulation/**`、`app/routers/**`、`wtt_core/**`、OpenAPI/前端 baseline、一切既有测试文件与断言；不 commit/push、不派生代理、不用 `git add -A`。零真实 LLM/网络/真实 `data/wtt.db`。

## 硬约束

1. **共享文件最小改动**：只改 `_is_generate_intent`（`policies.py:43` 起），与现有白名单风格一致——追加明确的「排行程/排下行程/排个行程/排行程单」类短语或受控正则，**不放宽成裸「排」单字**（防「排队/排练」误触），**不改变**现有触发词与否定处理方式。
2. **baseline 双轨影响必须正面处理**：本函数在 `baseline` 与 `guided` 都生效。若新增触发词导致既有 `test_policies.py`/`test_orchestrator.py`/`test_api.py` 等断言失败，**不得修改既有断言**，而应收紧触发正则（例如要求明确指令语境而非一般疑问句「你想让我排行程吗」），并在回报中写明收窄后的边界；仍无法两全则停并报回，不强推。
3. 保持 004 的 `respect_explicit_command` 优先与强制生成补调既有逻辑（`orchestrator.py`）不动；本包不改两次模型调用结构。

## 可机检验收判据

1. 新增 `tests/test_generate_intent_pai.py` 全绿，覆盖：
   - 正例：`别问了，直接给我排行程吧`、`帮我排行程`、`排个行程`、`给我排下行程` → `_is_generate_intent` 为 True；
   - 反例不误触：`排队`、`排练`、`你在排行程吗`、`你想让我排行程吗`（问句/非指令）→ False 或按注释说明的边界；
   - 既有触发词行为不回退（抽样覆盖 `生成/安排/规划/北京帮我排一天的行程`）。
2. **baseline 与 guided 双轨回归**：`test_policies.py`、`test_orchestrator.py`、`test_api.py`、`test_guidance_strategy.py`、`test_guidance_enforcement.py` 全部原样通过且 `git diff` 对这些文件为空。
3. 全量离线回归 ≥1171 passed、`test_openapi_contract.py` + `test_frontend_contract.py` 14 passed；`data/wtt.db` absent。
4. `git diff -- app/services/conversation/policies.py` 只落在 `_is_generate_intent` 函数体内；`git status` 本轮仅 `policies.py` 与新增测试文件变动。

## 验证命令

- `.venv/Scripts/python.exe -m pytest tests/test_generate_intent_pai.py tests/test_policies.py tests/test_orchestrator.py tests/test_api.py tests/test_guidance_strategy.py tests/test_guidance_enforcement.py -o addopts="" -q`
- `.venv/Scripts/python.exe -m pytest tests/ products/miniapp/mvp/tests/ -o addopts="" -q`
- `.venv/Scripts/python.exe -m pytest tests/test_openapi_contract.py tests/test_frontend_contract.py -o addopts="" -q`
- `git diff -- app/services/conversation/policies.py` 与 `git status --porcelain -uall`

## 回报格式

结论 → 证据路径 → 下一步建议。列明触发词/正则精确改动、收窄边界与理由、baseline/guided 双轨回归结果、各命令退出码/通过数、`policies.py` diff 范围核对。禁工具日志与代码全文。
