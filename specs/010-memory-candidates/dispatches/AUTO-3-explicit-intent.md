# Dispatch AUTO-3：显式「你记住 / 不喜欢 / 别再安排」意图捕获

- **批准**：用户明确指令「显式你记住的意图捕获也要」（2026-12-26）。
- **分支**：`feat/010-auto-extract`（续接 AUTO-1 实现，在其上增量）

## 写域（只允许这些文件）
- `app/services/long_term_memory.py`
- `app/routers/chat.py`
- `tests/test_memory_auto_extract.py`

禁改其他文件（前端 `ltm-auto-extract` 开关由 AUTO-2 负责）。

## 背景与问题
现有 `refresh_candidates` 只看上游 `conv.profile` 的四个字段：用户说「你记住我不喜欢 xx」而上游没把 `xx` 放进 `avoid` 时，不会生成候选。需加一层显式意图定向捕获，但仍只产 **pending 候选**，绝不自动确认。

## 实现口径（本地确定性规则，零额外 LLM 调用，离线可验）
1. **触发短语（显式强信号）**：正则/字符串匹配用户角色消息，覆盖：
   - `记住` / `记住我` / `你记住` / `别忘` / `别忘了`
   - `我不喜欢` / `我讨厌` / `我受不了` / `别再给我`（搭配 `安排|推荐|去` 等）/ `千万不要` / `别安排` / `别推荐`
   - `我喜欢` / `我超爱`（仅在带显式记忆或强偏好信号，或自然短句中直接指向喜好时，避免把「我想去博物馆看看」这种一次性行程意图误判为长期兴趣——**保守优先**：纯 `我想去 X` 不触发，只有 `我喜欢 X`/`我超爱 X` 触发 `interests`）
2. **字段映射与清洗**：从触发词后截取目标短语，去除前缀（如「我」、「不喜欢」、「别再给我安排」、「千万不要」）与尾部语气/标点（`了、啦、吧、啊、呀、。、！、！、，、,`），strip 后作为候选项。
   - `不喜欢` / `讨厌` / `受不了` / `别再…安排|推荐` / `千万不要` / `别安排` / `别推荐` → `avoid` 列表项；
   - `记住…` 句式：句中含「不」/`别`/`少`（如「不喜欢」「别再」）优先归 `avoid`，含明确 `喜欢`/`爱`/`偏好` 归 `interests` 或 `pace`（匹配 `紧凑|适中|松散` 时归 `pace` 标量），无法确定字段则不猜、不生成。
   - 每项长度 ≤60 字、去空/去占位；清洗后为空则不生成。
3. **合并防覆盖**：若该用户该字段已有 `long_term_memories` 记录（已确认记忆），新候选值 = **当前生效记忆列表 ∪ 新增项**（或 `avoid` 追加项合并；若是 `confirm` 后确认候选才写记忆），`kind` 由现有 `_candidate_to_dict` 判为 `update`，避免用户确认新候选时覆盖掉旧偏好。`pace` 标量直接给新值（异值更新）。
4. **硬闸**：所有候选项与合并值必须过 `validate_memory_value`（枚举/长度/敏感）与 `is_sensitive`，失败则跳过该项/该字段、零写库；`evidence` 取该条显式原话 ≤60 字截断并过现有证据三闸（敏感词或 ≥11 连续数字置 `""`）。
5. **upsert pending**：复用/对齐现有 `refresh_candidates` 的 upsert 规则（`UNIQUE(user_id, session_id, field)`、保留首次 `created_at`、非 pending 重置为 `pending` 并清空 `decided_at`、同值跳过、`rejected` 同值不复活），只写 `memory_candidates`，绝不写 `long_term_memories`、不改 `sessions.profile`、不写 `events`、不打印用户原话到日志。
6. **接入点**：`app/routers/chat.py` 的自动提取分支中，在 `refresh_candidates(...)` 之后（同一 try/except 内、同一 `MEMORY_AUTO_EXTRACT_ENABLED` 与 `auto_extract_enabled(uid)` 开关与同一 `_auto_extract_limiter` 限流之后）调用显式意图提取函数（如 `refresh_explicit_memory_intents({"id": uid}, sid)`），确保：开关关闭/限流超限/匿名时不执行，异常不影响 `/api/chat` 9 字段响应。
7. **测试**（在 `tests/test_memory_auto_extract.py` 追加，不改已有断言）：
   - 「你记住，我不喜欢排队」→ `avoid` 含「排队」的 pending 候选，`long_term_memories` 为空；
   - 已有已确认 `avoid=["人多"]` 时「你记住别再给我安排爬山了」→ 候选值为 `["人多","爬山"]`（或等效保序集合）且 `kind="update"`，未确认前记忆仍是 `["人多"]`；
   - 「你记住我喜欢紧凑的节奏」→ `pace` 候选 `"紧凑"`；「我喜欢古建筑，你记住」→ `interests` 含「古建筑」；
   - 普通「我想去博物馆看看」（无喜欢/记住/否定信号）不触发显式捕获（若上游 profile 有值走原逻辑）；
   - 含敏感词或 11+ 数字的目标项被跳过、DB 无敏感残留；目标超长被跳过；
   - 用户开关关闭时显式意图也不提取；开关开启但重提同值符合既有 `rejected` 不复活规则；
   - `/api/chat` 响应 9 字段不变、`data/wtt.db` 不存在。

## 验证命令
- `.venv/Scripts/python.exe -m pytest tests/test_memory_auto_extract.py tests/test_memory_api.py tests/test_memory_manage.py -o addopts="" -q`
- `.venv/Scripts/python.exe -m pytest tests/ products/miniapp/mvp/tests/ -o addopts="" -q`（全量，贴真实数字）

## 回报格式
结论（触发短语与映射表摘要 + 测试数字 + 开关/限流约束核对）→ 证据路径 → 下一步建议。
