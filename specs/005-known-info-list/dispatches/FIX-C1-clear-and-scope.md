# FIX-C1：B4 守卫误拦合法解禁（R1 S04 / S10）

- **批准**：用户 2026-12-25「都批准」（C1 与 C2 并行；C3 按约定另开专项任务书再批）
- **执行模式**：流水线/并行；与 FIX-C2 写域零重叠；1 名 coder 一轮，完成后 reviewer 只读验收
- **体量**：小（≤15 分钟）
- **根因来源**：R1 真 LLM 多场景加量回归 S04/S10（`validation-evidence.md` §10.3）与 B2 reviewer 对 clear 语义的既有约定

## 根因与目标

1. **S04（无撤回标记后续分句被当整轮撤回）**：`还是改去西安吧，从天津出发` 中后半句「从天津出发」无撤回标记，`_revoke_scopes` 返回空集，被 `_is_past_or_revoked` 当整轮撤回 → 连坐 `destination=西安` 不解禁（`origin=天津` 写入正确）。
2. **S10（clear 按整字段封禁误伤新值）**：B2 对 `op=="clear"` 按**字段级作废**拦截，导致该字段在后续轮次里连**用户新给的新值**也写不进去（如「改成和朋友一起去」的「朋友」不是旧值却被拦）。

**目标**：修正守卫语义，使「明确作废的旧值」不被复活，同时**允许用户明确给出新值/改主意**；不因本包放宽防过松与否定语境规则。

## 写域（唯一允许写入）

- `app/services/conversation/correction_guard.py`
- `tests/test_correction_guard.py`

严禁改：B1 墓碑（`corrections.py`/`models.py`/`store.py`）、`prompts.py`、`orchestrator.py`、004 `guidance.py`/`policies.py`/`simulation/**`、`wtt_core/**`、OpenAPI/前端 baseline、公开契约；不 commit/push、不派生代理、不用 `git add -A`。零真实 LLM（离线测试）；如需可选真实佐证，按单独批准的真实调用纪律执行（共享凭证进程内注入、隔离库、≤4 次 `glm-4-flash`、密钥扫描 `leak_hits=[]`、实测差异如实记录不放宽守卫）。

## 硬约束（语义修正说明）

- **`clear` 改为「只作废被清的旧值」**：B1 墓碑 `clear` 条目已带 `old_value`（被清旧值；字段原本不存在时为 `None`）。因此：
  - `old_value is not None`：只拦截 `filtered` 中**等于该旧值**的候选，不再封禁该字段的其他新值；
  - `old_value is None`（原本就无值的 clear）：不做字段封禁，不拦截任何新值（无旧值可复活）。
  - **明确授权更新测试断言**：`tests/test_correction_guard.py` 中若存在「clear 后整字段任何新值都被拦」的旧断言（来自 B2 按字段级作废的写法），**允许按上述新语义更新为更强断言**（同时验证「旧值不复活 + 新值可写入」），须在回报与代码注释中逐条列出改了哪些旧断言及理由；**不得**删除/弱化任何防过松、否定语境、`origin`、STEP4 样本全拦、`void_entries` 解码、`_` 键剥离断言。
- **空撤回标记不连坐**：`_revoke_scopes` 为空集（后续分句没有撤回/替换标记，如「从天津出发」）时，**只**按「该分句是否否定/替换本字段旧值」判断，**不再整轮撤回**；对「从 X 出发 / X 是出发地」等明确属于 `origin` 的分句视为与 `destination`/`hours`/`companions` 无关。
- 保留 B1 四条注意事项（`void_entries` 解码、数字串类型兼容、`_` 键与 `*_remove` 剥离、ASCII 转义非通用脱敏）与纯函数确定性。

## 可机检验收判据

1. 新增/更新测试（先写确认失败，再实现转绿）：
   - S04 回归：`还是改去西安吧，从天津出发` + 墓碑 `destination=西安` → `destination` 解禁、`origin=天津` 按 `origin` 规则放行；
   - S10 回归：墓碑 `companions` 被 clear（旧值「父母」或非 None）后，`filtered={"companions":"朋友"}`（或「改成和朋友一起去」抽出的新值）**写入新值不被拦**，而 `filtered` 若仍等于旧值「父母」且无本轮重提则被拦；
   - clear 旧值本身不复活；无旧值的 clear 不封禁任何新值；防过松 4 条反例（「我以前说去西安，现在改成成都」「之前定的是西安，后来删了」「想去西安，现在改成成都」「西安也去过，以成都为准」）与否定语境（「不去西安了」「8小时改成6小时」等）全部不回退；STEP4 样本全拦仍通过。
2. 守卫测试全绿；全量离线回归 ≥1171 passed（允许因明确授权的语义断言更新而持平或上升，不得删除用例）；walks 16 passed；契约 14 passed；`data/wtt.db` absent。
3. 回报列出每一处被更新的旧断言及理由（新断言必须同时覆盖「旧值不复活」与「新值生效」），`git status` 本轮仅写域两文件变动，baseline diff 无新变化。

## 验证命令

- `.venv/Scripts/python.exe -m pytest tests/test_correction_guard.py tests/test_correction_tombstone.py tests/test_profile_corrections.py tests/test_session_corrections_api.py tests/test_extract_prompt_authority.py -o addopts="" -q`
- `.venv/Scripts/python.exe -m pytest tests/ products/miniapp/mvp/tests/ -o addopts="" -q`
- `node --test web/tests/walks.test.js`
- `.venv/Scripts/python.exe -m pytest tests/test_openapi_contract.py tests/test_frontend_contract.py -o addopts="" -q`
- `git status --porcelain -uall`

## 回报格式

结论 → 证据路径 → 下一步建议。列明语义修正点、更新的旧断言清单与理由、新增用例、各命令退出码/通过数、写域与 DB 核对。禁工具日志与代码全文。
