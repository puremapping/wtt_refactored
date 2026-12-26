# Dispatch P04：T005 `app/core/db.py` 的 `SCHEMA` 追加 2 张记忆表 DDL

- **状态**：人已指令「开始实现，免批派子代理」（2026-12-26）
- **覆盖 tasks.md**：T005
- **前置**：P01 基线已完成。

## 写域（只允许 1 个文件）

- `app/core/db.py`：只在 `SCHEMA` 三引号字符串内部末尾（`source_feedback` 段之后、闭合 `"""` 之前）追加下面两段 DDL；不改 `_migrate`、`INDEXES_AFTER_MIGRATE` 或任何既有表。

追加 SQL（严格一致：`memory_candidates` **9 列**、`long_term_memories` **8 列**——注意记忆表物理列是 8 列，`Memory` 接口输出才 9 键）：
```sql
CREATE TABLE IF NOT EXISTS memory_candidates (
    id          TEXT PRIMARY KEY,
    user_id     TEXT NOT NULL,
    session_id  TEXT NOT NULL,
    field       TEXT NOT NULL,
    value       TEXT NOT NULL,
    evidence    TEXT NOT NULL DEFAULT '',
    status      TEXT NOT NULL DEFAULT 'pending',
    created_at  TEXT NOT NULL,
    decided_at  TEXT NOT NULL DEFAULT '',
    UNIQUE (user_id, session_id, field)
);

CREATE TABLE IF NOT EXISTS long_term_memories (
    id                TEXT PRIMARY KEY,
    user_id           TEXT NOT NULL,
    field             TEXT NOT NULL,
    value             TEXT NOT NULL,
    source_session_id TEXT NOT NULL DEFAULT '',
    evidence          TEXT NOT NULL DEFAULT '',
    created_at        TEXT NOT NULL,
    updated_at        TEXT NOT NULL,
    UNIQUE (user_id, field)
);
```

## 验收判据

- 在 `tempfile.mkdtemp()` 下的临时 `.db` 文件用 `sqlite3.connect` 直接 `executescript(SCHEMA)` 两次（**严禁调用 `init_db()` 建真实 `data/wtt.db`**）：
  - 两表都存在；`memory_candidates` 列数为 **9**、`long_term_memories` 列数为 **8**（列名集合分别为上面两段 SQL 的列名）；`memory_candidates.status` 默认 `'pending'`、`decided_at` 默认 `''`、`long_term_memories.evidence` 默认 `''`（两表维度列名是 `field`）；
  - 各自 `UNIQUE` 索引存在，重复 `(user_id, session_id, field)` / `(user_id, field)` 插入抛 `sqlite3.IntegrityError`；
  - 打印 `MEM_DDL_OK`。
- `data/wtt.db` 不存在；`git diff --numstat -- app/core/db.py` 0 删除行；不 `git add/commit/push`；不碰 `.env`；零网络/LLM。

## 验证命令

（用 `.venv/Scripts/python.exe` 跑临时库断言脚本并贴 `MEM_DDL_OK` 输出；另跑 `git diff --numstat -- app/core/db.py` 与 `Test-Path data/wtt.db`。）

## 体量估计

约 5 分钟：两段 DDL + 临时库断言。

## 回报格式

结论（`MEM_DDL_OK` 与列数核对） → 证据路径 → 下一步建议。禁止只读一句就结束。
