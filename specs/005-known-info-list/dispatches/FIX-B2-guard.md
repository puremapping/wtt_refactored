# FIX-B2：服务端确定性守卫（方案 B 第 2 包）

- **批准**：用户 2026-12-25「批准 B1–B3 全部」
- **执行模式**：串行 B1→B2→B3；依赖 B1 验收通过；本包完成后 reviewer 只读验收，通过才开 B3
- **体量**：小（≤15 分钟，1 名 coder 一轮）
- **方案依据**：`specs/005-known-info-list/dispatches/FIX-RESURRECTION-PLAN.md` §2 方案 B（B2）
- **基线**：B1 验收通过后的工作区

## 目标

新增纯函数守卫，在聊天抽取的证据过滤之后、`_merge_profile` 之前确定性拦截已纠正旧值与无证据 `origin`，使真实模型后续轮次无法复活旧值；仅过滤 `new_profile`，不改 `_merge_profile` 语义。

## 写域（唯一允许写入）

- 新增 `app/services/conversation/correction_guard.py`
- `app/services/conversation/orchestrator.py`（在证据过滤后、`_merge_profile` 前接入守卫）
- 新增 `tests/test_correction_guard.py`

## 硬约束

1. 守卫为纯函数，输入 `(conv, filtered, user_text, user_text_all)`（或等价签名），返回过滤后的 dict；接入点在 `orchestrator.py:112-127` 证据过滤之后、`_merge_profile` 之前，保持「抽取 → 画像合并 → 回复」两次独立模型调用与时序不变。
2. **墓碑拦截**：丢弃 `filtered` 中命中 `conv.profile["_void"]` 的标量、列表项与已 clear 字段；**仅当本轮用户新发言 `user_text` 明确肯定地重新提起该值才解禁**（允许用户改主意），否定语境（如「不去西安了」「不是成都」「不要兵马俑」）**不触发解禁**，须用可测的文本规则并覆盖正反例。
3. **`origin` 证据守卫**：基于全量历史用户原话 `user_text_all`，要求出现「从…出发/出发地/起点 X」证据且值出现在原话中；无证据则确定性丢弃（解决「成都」被误标为 `origin`）；覆盖常见口语出发地表达，避免误杀合法 `origin`。
4. 不改 `_merge_profile`、不新增模型调用、不改公开契约与 OpenAPI/前端契约、不改 004 `guidance.py`/`policies.py`/`simulation/**` 与 `wtt_core/**`、不改既有测试断言；零真实 LLM/网络/真实 `data/wtt.db`；不 commit/push、不派生代理、不用 `git add -A`。

## B1 验收后接入注意事项（reviewer 把关项）

1. 必须经 `corr.void_entries(conv.profile)` 读取解码后的 `old_value`，**勿直接比较 `_void` 中的转义串**；`decode_void_value` 对外部纯文本数字串（如 `"8"`）会转 `int`，B2 仅信任 B1 写入的编码条目或做类型兼容。
2. `op == "clear"`（含 `old_value is None` 整字段作废标记）按**字段级作废**拦截，不按值等值比对；`replace` 记为整旧值、`remove_value` 记为单列表项。
3. **守卫入口剥离 `filtered` 中所有 `_` 键（或仅放行 `PROFILE_FIELDS`）**：`orchestrator.py:112-127` 证据过滤与 `profile.py:110-137` `_merge_profile` 均不排除 `_` 键，若 LLM 输出含 `_void` 会污染/覆盖墓碑；prompt 暴露面留待 B3 处理。
4. ASCII 转义只隐藏非 ASCII 字符，纯 ASCII 旧值（如 `"Beijing"`、`8`）仍是明文，勿把它当通用脱敏手段。

## 可机检验收判据

1. `tests/test_correction_guard.py` ≥20 项离线断言：墓碑拦截标量/列表/clear、解禁肯定语境与否定语境不误放、`origin` 合法与误标、纯函数确定性、既有画像不污染；真实 GLM STEP4 抽取样本（西安/兵马俑/8 小时/`origin=成都`）作为离线输入应被全部拦掉。
2. 全量离线回归 ≥1077+（含 B1 新增）、walks 16 passed、契约 14 passed；004 两次调用与既有断言不变；`data/wtt.db` absent。
3. `git status --porcelain -uall` 仅写域内改动；`git diff -- tests/baseline/openapi-baseline.json` 相对 `12081a7` 无新变化。

## 验证命令

- `.venv/Scripts/python.exe -m pytest tests/test_correction_guard.py tests/test_correction_tombstone.py tests/test_profile_corrections.py tests/test_session_corrections_api.py -o addopts="" -q`
- `.venv/Scripts/python.exe -m pytest tests/ products/miniapp/mvp/tests/ -o addopts="" -q`
- `node --test web/tests/walks.test.js`
- `.venv/Scripts/python.exe -m pytest tests/test_openapi_contract.py tests/test_frontend_contract.py -o addopts="" -q`
- `git status --porcelain -uall`

## 回报格式

结论 → 证据路径 → 下一步建议；列明各命令退出码/通过数、守卫拦截的解禁边界与 `origin` 证据规则、`data/wtt.db` 状态。禁工具日志与代码全文。
