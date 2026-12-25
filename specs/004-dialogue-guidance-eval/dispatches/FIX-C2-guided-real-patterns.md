# FIX-C2：004 guided 正则豁免缺口与城市候选确定性兜底

- **批准**：用户 2026-12-25「都批准」（C1 与 C2 并行；C3 按约定另开专项任务书再批）
- **执行模式**：流水线/并行；与 FIX-C1 写域零重叠；1 名 coder 一轮，完成后 reviewer 只读验收
- **体量**：小-中（≤15–20 分钟）
- **根因来源**：R2 真实 GLM 有限对照（`specs/004-dialogue-guidance-eval/real-glm-evidence.md`）：guided 样本「你想要去哪个城市旅行呢？我目前只有…这些城市的数据。」绕过 `_is_pure_destination_question`（仅列覆盖清单却被当候选豁免）；`offer_city_candidates` 决策下模型只给泛化场景方向、未给已支持城市候选，而 `enforce_guidance` 未触发替换。

## 目标

在 **guided 专属** 的 `app/services/conversation/guidance.py` 内修两处确定性缺口：①列「数据覆盖清单」不再被误判为给了 ≥2 个城市候选；②`offer_city_candidates` 在受硬规则约束时确保回复含 ≥2 个已支持城市候选（否则确定性替换为 `fallback_text`）。**绝不修改 004 既有测试断言**，绝不触碰 `baseline` 行为。

## 写域（唯一允许写入）

- `app/services/conversation/guidance.py`
- 新增 `tests/test_guidance_real_patterns.py`

严禁改：`tests/test_guidance_strategy.py`、`tests/test_guidance_enforcement.py`、`tests/test_guidance_mode_config.py`、一切既有测试文件与断言、`policies.py`、`orchestrator.py`、`prompts.py`、`profile.py`、`models.py`、`simulation/**`、`app/routers/**`、`app/scripts/**`、`wtt_core/**`、OpenAPI/前端 baseline；不 commit/push、不派生代理、不用 `git add -A`。零真实 LLM/网络/真实 `data/wtt.db`（本包纯离线确定性规则，**不做真实模型调用**）。

## 硬约束

1. **baseline 零影响**：`_is_pure_destination_question` 与 `enforce_guidance` 只在 `guided` 路径生效；不得改 `_merge_profile`/`policies.py`/`orchestrator.py` 或 004 两次模型调用；`baseline` 不产生决策、不走 `enforce_guidance` 的语义保持。
2. **覆盖清单 ≠ 候选**：`_is_pure_destination_question` 中「列出 ≥2 个支持城市名」的豁免，**不得**把「我目前只有 A、B、C 这些城市的数据/我能查的只有…」这类**数据覆盖说明**当成给了候选方向。要求：`reply` 命中目的地开放追问特征（可扩充 `_FORBIDDEN_DEST_PATTERNS`，覆盖「哪个城市旅行」「特别想去的城市/地方」「有没有想去的城市」等真实变体）且其城市提及仅出现在覆盖说明语境、回复没有给出明确选择/推荐/选项引导时，仍判为违规纯反问；同时避免把「北京、成都二选一，你更想去哪个」这类**真给了候选**的话误杀。
3. **`offer_city_candidates` 确定性兜底**：新增规则必须**不破坏任何 004 既有断言**。若「凡 `offer_city_candidates` 且回复城市名 <2 就替换」会导致既有测试失败，**不得改既有测试**，而应收紧触发条件（例如仅当 `decision.forbid_open_destination_question` 为真且回复含开放目的地追问特征、或回复未含 ≥2 城市名且属于追问/泛化方向时触发），在代码注释与回报中写明触发边界及理由。
4. `enforce_guidance` 仍零模型调用、不返回空串；`respect_explicit_command` 仍不纠偏（FR-004）。
5. 本包为纯离线包：默认测试零真实 LLM、零网络、零真实 `data/wtt.db`。

## 可机检验收判据

1. 新增 `tests/test_guidance_real_patterns.py` 全绿，至少覆盖：
   - R2 真实话术样本「你想要去哪个城市旅行呢？我目前只有（若干已支持城市列举）这些城市的数据。」被判为违规纯目的地反问，并在 `guided` 且 `forbid_open_destination_question` 的决策下被替换为含 ≥2 已支持城市的 `fallback_text`；
   - 反例不回归：真给 ≥2 已支持城市候选（如「北京还是成都，你更想去哪个？」）不被误替换；`respect_explicit_command` 不被替换；
   - `offer_city_candidates` 场景下模型只给泛化方向不给城市候选时按确定的触发条件被替换/或按注释说明的保留条件不误伤；
   - baseline 路径（`strategy_mode="baseline"`）不调用/不改变行为（与改造前一致）。
2. **004 既有测试断言零修改**：`tests/test_guidance_strategy.py`、`tests/test_guidance_enforcement.py` 原样通过，且 `git diff` 对这两个文件为空。
3. 全量离线回归 ≥1171 passed、`test_openapi_contract.py` + `test_frontend_contract.py` 14 passed、`node --test web/tests/walks.test.js` 16 passed、`data/wtt.db` absent。
4. `git status` 本轮仅 `guidance.py` 与新增测试文件变动，无 baseline 变化。

## 验证命令

- `.venv/Scripts/python.exe -m pytest tests/test_guidance_real_patterns.py tests/test_guidance_strategy.py tests/test_guidance_enforcement.py tests/test_guidance_mode_config.py -o addopts="" -q`
- `.venv/Scripts/python.exe -m pytest tests/ products/miniapp/mvp/tests/ -o addopts="" -q`
- `.venv/Scripts/python.exe -m pytest tests/test_openapi_contract.py tests/test_frontend_contract.py -o addopts="" -q`
- `node --test web/tests/walks.test.js`
- `git status --porcelain -uall` 与 `git diff --name-only tests/`

## 回报格式

结论 → 证据路径 → 下一步建议。列明正则/豁免与候选兜底的触发边界、覆盖清单与真候选的区分依据、各命令退出码/通过数、004 既有测试文件 `git diff` 为空证明、写域核对。禁工具日志与代码全文。
