# FIX-B1：会话内失效值墓碑（方案 B 第 1 包）

- **批准**：用户 2026-12-25「批准 B1–B3 全部」
- **执行模式**：串行 B1→B2→B3；本包完成后 reviewer 只读验收，通过才开 B2
- **体量**：小（≤15 分钟，1 名 coder 一轮）
- **方案依据**：`specs/005-known-info-list/dispatches/FIX-RESURRECTION-PLAN.md` §2 方案 B（B1）
- **基线**：提交 `12081a7`

## 目标

在当前会话画像内记录「已被用户纠正/撤回作废的旧值」墓碑，供 B2 确定性守卫使用；不改变公开 API 形状、不改 `_merge_profile` 语义。

## 写域（唯一允许写入）

- `app/services/conversation/models.py`（仅 additive `_void` 内部键说明/兼容，非新增 dataclass 字段）
- `app/services/conversation/corrections.py`（写入墓碑逻辑）
- `app/services/conversation/store.py`（旧会话缺 `_void` 时默认空墓碑的兼容读取，不改序列化结构）
- 新增 `tests/test_correction_tombstone.py`

## 硬约束

1. **墓碑存放**：`conv.profile["_void"]`（沿用 `_turns`/`_delegated_to` 等 `_` 内部键模式），**不新增 `Conversation` dataclass 字段、不改 store 序列化结构**；旧会话 JSON 缺 `_void` 时按默认空墓碑兼容。验收口径是「不进 `public_profile`/`known_info`/顶层 `summary`/`/api/chat` 公开 API 形状」——`Conversation.to_dict()["profile"]` 含 `_` 键属既有行为，不判为泄露。
2. `apply_profile_corrections` 成功合并写入时记 `(field, op, old_value, turn)`：`replace`/`clear` 记旧值或整字段清空，`remove_value` 记被删列表项；批次校验失败（整批零写入）时**不写墓碑**。
3. 不改 `_merge_profile` 语义、不改公开契约（`/api/chat` 9 字段、KnownInfoView 5 字段、CorrectionResult 8 字段、OpenAPI baseline 两条 additive 路径）、不改 004 guidance/simulation/gate、`wtt_core/**`、`app/routers/chat.py`/`me.py`、`web/**`、既有测试断言。
4. 零真实 LLM/网络/真实 `data/wtt.db`；不 commit/push、不派生代理、不用 `git add -A`。

## 可机检验收判据

1. 新增 `tests/test_correction_tombstone.py`：≥20 项离线断言覆盖 replace/clear/remove_value 三类墓碑写入、批次失败零墓碑、旧会话缺字段兼容、`public_profile`/`known_info`/顶层摘要不含 `_void`、重复纠正的墓碑合并去重。
2. 全量离线回归 ≥1077 passed；`node --test web/tests/walks.test.js` 16 passed；`test_openapi_contract.py`+`test_frontend_contract.py` 14 passed；`data/wtt.db` 前后 absent。
3. `git status --porcelain -uall` 相对 `12081a7` 仅写域内文件（与既有流程/脚手架 untracked、FIX-A/B 任务书文档区分），无产品代码越界。

## 验证命令

- `.venv/Scripts/python.exe -m pytest tests/test_correction_tombstone.py tests/test_profile_corrections.py tests/test_session_corrections_api.py -o addopts="" -q`
- `.venv/Scripts/python.exe -m pytest tests/ products/miniapp/mvp/tests/ -o addopts="" -q`
- `node --test web/tests/walks.test.js`
- `.venv/Scripts/python.exe -m pytest tests/test_openapi_contract.py tests/test_frontend_contract.py -o addopts="" -q`
- `git status --porcelain -uall`

## 回报格式

结论 → 证据路径 → 下一步建议；列明各命令退出码/通过数、墓碑结构与公开形状核对、`data/wtt.db` 状态。禁工具日志与代码全文。
