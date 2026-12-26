# Dispatch P12：T013 `long_term_memory.py` 追加 US2 CRUD（编辑/删除/清空）

- **状态**：人已指令「开始实现，免批派子代理」（2026-12-26）
- **覆盖 tasks.md**：T013
- **前置**：R1 通过（或按批准流水线安排推进；至少 US1 的 `long_term_memory.py` 已完成）；P09 的 `tests/test_memory_manage.py` 已落盘（`test_svc_*` 红灯）。
- **目标**：在 `app/services/long_term_memory.py` **末尾追加** `update_memory`、`delete_memory`、`clear_memories` 三函数，使 `test_svc_*` 全绿且不回归 US1。

## 必读（只读）

- `specs/010-memory-candidates/data-model.md` §5（三函数精确语义与幂等规则）；contracts K3
- `tests/test_memory_manage.py` 的 `test_svc_*`（按测试断言对齐）
- `app/services/long_term_memory.py` 现有内部辅助（复用模块内已有的 `_ensure_tables`、行转 `Memory` 的辅助、`_iso(now)` 时间格式辅助——只读复用本模块内部函数允许）

## 写域（只允许 1 个文件）

- `app/services/long_term_memory.py`（**仅末尾追加**，不改已有函数代码行）

禁止改测试/router/其他；不 `git add/commit/push`；零网络/LLM；不碰 `.env`；不打含记忆原文的日志；`data/wtt.db` 不得出现。

## 实现要点

- `update_memory(user_id: str, memory_id: str, value, *, now=None) -> dict`：
  - `now_dt = now or datetime.now()`；`now_iso = now_dt.isoformat(timespec="seconds")`（与本模块 US1 格式一致）；
  - `with db.connect() as conn:` 先 `_ensure_tables(conn)`，再 `SELECT * FROM long_term_memories WHERE id=? AND user_id=?`（`conn.row_factory` 或按列名取值与模块现有写法一致）；无行 → `raise NotFoundError("记录不存在")`；
  - `new_value = validate_memory_value(row_field, value)`（**先校验后写库**，非法抛 `ValueError` 零写库）；
  - 若 `json.loads(row["value"]) == new_value`（或 `row["value"] == json.dumps(new_value, ensure_ascii=False)`）→ 直接返回现有行转出的 9 键 `Memory`（**不改 `updated_at`**）；
  - 否则 `UPDATE long_term_memories SET value=?, updated_at=? WHERE id=? AND user_id=?`（**只改这两列**，`source_session_id`/`evidence`/`created_at`/`field`/`user_id` 不动），重新 SELECT 该行返回 9 键 `Memory`。
- `delete_memory(user_id: str, memory_id: str) -> bool`：
  - `with db.connect() as conn:` `_ensure_tables(conn)`；`cur = conn.execute("DELETE FROM long_term_memories WHERE id=? AND user_id=?", (memory_id, user_id))`；确保 commit（看本模块 US1 写函数如何提交——`db.connect()` 若是上下文管理器自动 commit 则跟随现有模式）；返回 `cur.rowcount > 0`（删除成功 True，不存在或越权 False）。注意确认 `db.connect()` 的提交语义，读一下 `app/core/db.py` 的 `connect()` 或 US1 写函数写法确保 DELETE 真的落盘持久化（别漏 commit）。
- `clear_memories(user_id: str) -> int`：
  - `DELETE FROM long_term_memories WHERE user_id=?` → 返回 `int(cur.rowcount)`（≥0；无数据为 0）；确保提交落盘。

## 验收判据

- `.venv/Scripts/python.exe -m pytest tests/test_memory_manage.py -k test_svc_ -o addopts="" -q` **全绿**。
- `.venv/Scripts/python.exe -m pytest tests/test_long_term_memory.py tests/test_memory_api.py -o addopts="" -q` **仍全绿**（无回归）。
- 只改 1 文件且仅末尾追加；`data/wtt.db` 不存在。

## 验证命令

```powershell
.venv/Scripts/python.exe -m pytest tests/test_memory_manage.py -k test_svc_ -o addopts="" -q
.venv/Scripts/python.exe -m pytest tests/test_long_term_memory.py tests/test_memory_api.py -o addopts="" -q
```

## 体量估计

约 8 分钟：三函数追加 + 两条 pytest。

## 回报格式

结论（passed 数） → 证据路径 → 下一步建议。禁止只读一句就结束。
