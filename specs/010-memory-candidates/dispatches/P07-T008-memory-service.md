# Dispatch P07：T008 `app/services/long_term_memory.py` US1 底座实现

- **状态**：人已指令「开始实现，免批派子代理」（2026-12-26）
- **覆盖 tasks.md**：T008
- **前置**：P04 两张表 DDL 已落盘；P05 的 `tests/test_long_term_memory.py` 已先行红灯。
- **目标**：新建 `app/services/long_term_memory.py` 实现 US1 服务与状态机，使 `test_long_term_memory.py` 全绿（不改测试）。

## 必读（只读）

- `specs/010-memory-candidates/tasks.md` 顶部「冻结的服务公开接口与测试 mock 约定」
- `specs/010-memory-candidates/data-model.md` §1–§5（含 35 个敏感词、状态机精确规则）、contracts K1–K3/K5
- `tests/test_long_term_memory.py`（逐条对齐断言；若测试与 data-model 矛盾，回报说明，不偷改测试）
- `app/core/db.py`（`connect()` 与刚加的 2 表 DDL）、`app/services/conversation/__init__.py` 公开的 `load_session_for_actor`、`wtt_core/profile.py` 公开的 `clean_field_value`

## 写域（只允许 1 个文件）

- `app/services/long_term_memory.py`（新建）

禁止改测试/config/db/router/其他；**不实现** US2 的 `update_memory`/`delete_memory`/`clear_memories`；不 `git add/commit/push`；零网络/LLM（不 import LLM 客户端）；不读 `.env`；不写 `events`、不打含记忆/证据原文的日志；测试只用临时库，`data/wtt.db` 不得出现。

## 实现要点

1. 常量与异常严格按 tasks 顶部清单：9 组常量 + `SENSITIVE_KEYWORDS`（data-model §3 的 35 词逐字一致，`len==35`）、`_UNSET = object()` 哨兵、`class NotFoundError(Exception): pass`。
2. 纯函数：
   - `is_sensitive(text)`：子串命中（`str(text)` 原样包含即可，与测试对齐）。
   - `validate_memory_value(field, value)`：按 data-model §3 严格规则（列表内空/占位项跳过；非空项超长 >60 或敏感 → 抛 `ValueError`；未知 field/非枚举/空列表/超 30 项/非 list 类型 → `ValueError`）。
   - `format_value_text(field, value)`：列表 `"、".join(str(x) for x in value)`，标量 `str(value)`。
   - `find_evidence_snippet(messages, field, value, max_len=EVIDENCE_MAX_LEN)`：只遍历 `role=="user"` 且 `content` 为 str 的消息，找第一个含 `key` 的消息，截取 `max(0, pos-10)` 起最多 `max_len` 字并 strip，返回 ≤60 字；找不到 `""`。
   - `extract_profile_candidates(profile, messages)`：按 `MEMORY_FIELDS` 顺序提取，每个 `(field, norm_value, evidence)` 返回 dict `{"field": f, "value": val, "evidence": ev}`（恰 3 键）；非法/非枚举/占位/敏感列表 → 跳过该字段不抛错。
3. 存储辅助：用 `from app.core import db` 的 `db.connect()`；每次写操作在事务里先 `_ensure_tables(conn)`（执行两句 `CREATE TABLE IF NOT EXISTS`）；所有 SQL 强制 `user_id=?`（查单条候选/记忆用 `WHERE id=? AND user_id=?`）；`now` 默认 `datetime.now()`，ISO 用 `now.isoformat(timespec="seconds")`；值 JSON 用 `json.dumps(val, ensure_ascii=False)`。
4. 候选与记忆 CRUD（US1 范围）：
   - `list_memories(user_id)`：SELECT `WHERE user_id=?` → 转成 9 键 `Memory` dict（`field_label`、`value`=`json.loads` 解码、`value_text`），按 `MEMORY_FIELDS` 顺序排序。
   - `list_candidates(user_id, session_id=None)`：SELECT `WHERE user_id=? AND status='pending'`（`session_id` 非空追加 `AND session_id=?`），再逐条计算 `kind`（查该用户该字段现有 memory，存在且现有 memory JSON != 候选 value JSON → `"update"` 否则 `"new"`），并**过滤掉候选值与当前记忆值完全相等的项**，转成 11 键 `Candidate`，按 `MEMORY_FIELDS` 顺序。
   - `refresh_candidates(user, session_id, *, now=None)`：校验 `user` 非空 dict 且有 `user.get("id")`（否则 `ValueError`）、`session_id` 为 str 且 strip 非空且 `len<=100`（否则 `ValueError`）；调 `load_session_for_actor(session_id.strip(), user)` → None 抛 `NotFoundError("会话不存在")`；对 `extract_profile_candidates(conv.profile, conv.messages)` 每项：
     - 查该用户该字段现有 memory 值，若与候选归一值相等（比较解码后值）→ 跳过（不 INSERT）；
     - 否则 SELECT 既有 `(user_id, session_id, field)` 候选：若存在且 `status=='rejected'` 且 `value` JSON 与候选相同 → 跳过；否则 INSERT（新 `id="mc_"+uuid4().hex`）或 UPDATE（更新 `value`/`evidence`；若旧 `status != 'pending'` 则同时 `status='pending', decided_at=''`；保留原 `created_at`）。
     - 返回 `list_candidates(user["id"], session_id.strip())`（只返回该会话 pending 项）。
   - `act_on_candidate(user_id, candidate_id, action, *, value=_UNSET, now=None)`：
     - `action not in CANDIDATE_ACTIONS` → `ValueError`；SELECT 候选 `WHERE id=? AND user_id=?` → 无 → `NotFoundError("记录不存在")`。
     - `action == "reject"`：UPDATE candidate `status='rejected', decided_at=now_iso`；**不动记忆表**；返回 `{"candidate": <更新后 11 键 Candidate>, "memory": None}`。
     - `action == "confirm"`：`new_value` = 候选 `json.loads(value)` 若 `value is _UNSET` 否则调用方传入的 `value`；统一过 `validate_memory_value(row["field"], raw_value)`（若显式传了 `None` 这里会抛 `ValueError`）；**先算好 `json_text` 再开写事务**，写库：查现有 memory 行，若存在且 `value == json_text` 且候选当前已是 `accepted` 且 `source_session_id == 候选session_id` → 不改 `updated_at`（幂等返回现有 memory）；否则 upsert `long_term_memories`（新 `id="m_"+uuid4().hex`；INSERT 含 `created_at=now_iso, updated_at=now_iso`，UPDATE 只改 `value/source_session_id/evidence/updated_at` 保留 `created_at`）；UPDATE candidate `status='accepted', value=json_text, decided_at=now_iso`（若幂等分支则不动 decided_at 或保持原值——测试只断言 `status` 与记忆 `updated_at`）；返回 `{"candidate":..., "memory":...}`。

## 验收判据

- `.venv/Scripts/python.exe -m pytest tests/test_long_term_memory.py -o addopts="" -q` **全绿**（passed == 收集数）。
- 只新建 1 文件；`data/wtt.db` 不存在；测试无真实网络。

## 验证命令

```powershell
.venv/Scripts/python.exe -m pytest tests/test_long_term_memory.py -o addopts="" -q
```

## 体量估计

约 14 分钟：单服务文件 + 1 条 pytest。

## 回报格式

结论（passed 数、实现说明） → 证据路径 → 下一步建议。禁止只读一句就结束。
