# FIX-B4：修 B2 守卫「同轮改主意被改时长连坐」误拦（残留 1）

- **批准**：用户 2026-12-25 明确批准本任务书
- **执行模式**：串行；1 名 coder 一轮，完成后 reviewer 只读验收
- **体量**：小（≤15 分钟）
- **基线**：提交 `12081a7` + B1/B2/B3 工作区改动（未提交）
- **起因**：B3 reviewer 非阻塞残留 1——同轮「还是改去西安吧，8小时改成6小时」中，后半句改时长触发 `_LATER_REVOKE_MARKERS`，被整轮全局判断连坐拦掉 `destination=西安` 的合法解禁（`correction_guard.py:52-56,181-186`）。

## 目标

把「同轮后续替换/撤回标记」从整轮全局判断改为**按字段或按旧值就近**判断，使改某字段的替换/撤回只作用于该字段，不连坐其他字段的合法改主意；同时不放松原有防过松不变量。

## 写域（唯一允许写入）

- `app/services/conversation/correction_guard.py`
- `tests/test_correction_guard.py`

## 硬约束

1. **不得放宽守卫迎合真实模型**；不改 B1 墓碑（`corrections.py`/`models.py`/`store.py`）、B3 prompt（`prompts.py`）、`orchestrator.py`、004 guidance/simulation/gate、`wtt_core/**`、`app/routers/chat.py`/`me.py`、OpenAPI/前端 baseline、既有测试断言；不 commit/push、不派生代理、不用 `git add -A`。
2. 必须保持原有 42 项守卫测试全绿、B1 接入 4 条注意事项（`void_entries` 解码、`clear` 字段级作废、`_` 键剥离、数字串类型兼容）、STEP4 真实抽取样本全拦、`origin` 证据规则不变。
3. **防过松不变量（不得回退）**：「我以前说去西安，现在改成成都」「之前定的是西安，后来删了」「想去西安，现在改成成都」「西安也去过，以成都为准」等过去时/引用/同轮替换语境**仍不解禁** `destination=西安`；「不去西安了」「8小时改成6小时」「不玩8小时了」「不是8小时」「8小时删了」等否定/替换语境仍拦住。
4. 零真实 LLM/网络/真实 `data/wtt.db`；如做可选真实佐证，共享凭证仅进程内注入、隔离库、≤2 次 `glm-4-flash`、密钥扫描零泄漏、实测差异如实记录不放宽守卫。

## 可机检验收判据

1. 新增正反例单测（先写确认失败，再实现转绿）：
   - 解禁：`user_text="还是改去西安吧，8小时改成6小时"` 且墓碑含 `destination=西安` → `destination=西安` 解禁，`hours=8` 仍被拦（时长自己的替换语境）。
   - 不解禁：上述 4 条过松反例 + 否定/替换语境仍不解禁/仍拦住。
   - 纯函数确定性、字段隔离（改时长不连坐目的地、改目的地不连坐时长）明确断言。
2. 守卫单测 ≥42+new 全绿；全量离线回归 ≥1166 passed；walks 16 passed；契约 14 passed；`data/wtt.db` absent。
3. `git status --porcelain -uall` 本轮仅 `correction_guard.py` 与 `tests/test_correction_guard.py` 变动（B1–B3 既有改动不算越界）；baseline diff 相对 `12081a7` 仅 B3 前既有两条 additive 路径、无新变化。

## 验证命令

- `.venv/Scripts/python.exe -m pytest tests/test_correction_guard.py tests/test_correction_tombstone.py tests/test_profile_corrections.py tests/test_session_corrections_api.py tests/test_extract_prompt_authority.py -o addopts="" -q`
- `.venv/Scripts/python.exe -m pytest tests/ products/miniapp/mvp/tests/ -o addopts="" -q`
- `node --test web/tests/walks.test.js`
- `.venv/Scripts/python.exe -m pytest tests/test_openapi_contract.py tests/test_frontend_contract.py -o addopts="" -q`
- `git status --porcelain -uall` 与 `data/wtt.db` 存在性

## 回报格式

结论 → 证据路径 → 下一步建议。列明修法（如何按字段/就近隔离）、新增用例与断言、各命令退出码/通过数、写域与 `data/wtt.db` 核对、是否做真实佐证。禁工具日志与代码全文。
