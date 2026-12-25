# Dispatch D04：T005 `app/core/db.py` 的 `SCHEMA` 追加 `source_feedback` 表

- **状态**：已批准（人于 2026-12-26「批准全部」）
- **覆盖 tasks.md**：T005
- **前置**：W1（T001 基线）已完成。
- **目标**：在 `app/core/db.py` 的 `SCHEMA` 字符串末尾（`evidence_records` 段后）追加 `CREATE TABLE IF NOT EXISTS source_feedback (...)`，不改任何既有表或 `_migrate`。

## 写域（只允许 1 个文件）

- `app/core/db.py`：仅修改 `SCHEMA` 三引号字符串内部末尾，追加下面一段建表 SQL（保持原 SQL 的闭合 `"""` 不变）；不改 `_migrate`、`INDEXES_AFTER_MIGRATE`、其他表。

禁止改其他文件；验证时禁止触碰真实 `data/wtt.db`（用临时目录或内存库）；不 `git add/commit/push`；零网络/LLM；不碰 `.env`。

## 追加的 SQL（严格一致）

```sql
CREATE TABLE IF NOT EXISTS source_feedback (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id     TEXT NOT NULL,
    source_key  TEXT NOT NULL,
    source_kind TEXT NOT NULL DEFAULT '',
    source_name TEXT NOT NULL DEFAULT '',
    dimension   TEXT NOT NULL DEFAULT '*',
    value       TEXT NOT NULL,
    reason      TEXT NOT NULL DEFAULT '',
    created_at  TEXT NOT NULL,
    updated_at  TEXT NOT NULL,
    UNIQUE (user_id, source_key, dimension)
);
```

## 可机检验收判据

- 在**临时目录**（`tempfile.mkdtemp` 下 `.db` 文件，测完清理，不碰仓库 `data/`）里执行 `SCHEMA` 两次（验证幂等）→ 表 `source_feedback` 存在；列名集合恰为 `{id, user_id, source_key, source_kind, source_name, dimension, value, reason, created_at, updated_at}`（10 列，`SourceFeedback.*` 11 个字段含 evidence_id 仅请求参数不在表列——以本 SQL 10 列为准）；`dimension` 默认值 `'*'`；`PRAGMA index_list('source_feedback')` 存在唯一索引 `sqlite_autoindex_source_feedback_1`；插入两行同 `(user_id, source_key, dimension)` 触发 `sqlite3.IntegrityError`。
- `pytest tests/test_evidence_model.py tests/test_evidence_api.py -o addopts="" -q` 原样全绿；`data/wtt.db` 不存在；`git diff --numstat -- app/core/db.py` 0 删除行。

## 验证命令

```powershell
.venv/Scripts/python.exe -m pytest tests/test_evidence_model.py tests/test_evidence_api.py -o addopts="" -q
git diff --numstat -- app/core/db.py
```

（另写一段 python 脚本用 `tempfile` 临时库 `executescript` 两次并断言列/唯一约束/IntegrityError，把 `DDL_OK` 输出贴进回报。）

## 体量估计

约 6 分钟：一段 DDL + 临时库约束断言 + 证据回归测试。

## 回报格式

结论（`DDL_OK` 与回归 passed 数） → 证据路径 → 下一步建议。禁止只读一句就结束。
