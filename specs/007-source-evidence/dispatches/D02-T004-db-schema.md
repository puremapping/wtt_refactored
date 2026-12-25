# Dispatch D02：T004 `evidence_records` 幂等建表迁移

- **状态**：已批准（人于 2026-12-25「批准全部」）
- **覆盖 tasks.md**：T004
- **目标**：在 `app/core/db.py` 的 `SCHEMA` 中新增 `evidence_records` 表的 `CREATE TABLE IF NOT EXISTS`，与代码/文档并行不冲突。

## 必读输入（只读）

- `specs/007-source-evidence/data-model.md` §3（精确 DDL：17 列、类型、NOT NULL、DEFAULT、UNIQUE 约束）
- `specs/007-source-evidence/contracts/evidence-contracts.md` K3
- `app/core/db.py`（`SCHEMA` 结构末尾、`_migrate`、`init_db`）

## 写域（只允许修改 1 个文件）

- `app/core/db.py`：**仅允许**在 `SCHEMA` 三引号字符串末尾（最后一张 `CREATE TABLE IF NOT EXISTS` 之后、闭合 `"""` 之前）追加一段 `evidence_records` 建表 SQL。不得改其他表定义、不改 `_migrate`/`INDEXES_AFTER_MIGRATE`/`connect()`/任何 Python 逻辑。

禁止改测试/其他代码/`data/`；不 `git add/commit/push`；零网络/LLM；不在仓库内创建数据库文件。

## DDL 要求（严格按 data-model §3）

列依次为：`id INTEGER PRIMARY KEY AUTOINCREMENT`、`city TEXT NOT NULL`、`name TEXT NOT NULL`、`dimension TEXT NOT NULL`、`evidence_type TEXT NOT NULL`、`value TEXT NOT NULL`、`summary TEXT NOT NULL`、`source_kind TEXT NOT NULL`、`source_name TEXT NOT NULL`、`source_url TEXT NOT NULL DEFAULT ''`、`source_ref TEXT NOT NULL DEFAULT ''`、`evidence_time TEXT NOT NULL`、`time_basis TEXT NOT NULL`、`credibility TEXT NOT NULL`、`is_demo INTEGER NOT NULL DEFAULT 0`、`created_at TEXT NOT NULL`、`updated_at TEXT NOT NULL`（共 17 列），约束 `UNIQUE (city, name, dimension, source_name, source_url, source_ref)`。带简短 SQL 注释说明 `(名称, 城市)` 与多源证据用途；**不要**额外加 `CREATE INDEX`（UNIQUE 左前缀已覆盖）。

## 可机检验收判据

- 在系统临时目录（`tempfile.TemporaryDirectory()`）新建 db 文件，monkeypatch/临时替换 `app.core.db.DB_PATH` 指向它后调用 `init_db()` 两次（验证幂等不报错）；`PRAGMA table_info(evidence_records)` 返回 17 列且列名/默认值符合上述；存在包含上述 6 列的唯一索引（查 `PRAGMA index_list`/`index_info` 或插入两行完全相同键验证第二次触发 `IntegrityError`）。
- 现有测试表（如 `attractions`、`users`）在临时库正常创建；仓库 `data/wtt.db` 不存在。
- `git diff -- app/core/db.py` 仅为 `SCHEMA` 内一段新增 `CREATE TABLE IF NOT EXISTS evidence_records`；`git diff --name-only` 本包只有 `app/core/db.py`（并行 D01 可能改 docs/README 或 decisions，与本文件不重叠）。

## 验证命令

```powershell
.venv/Scripts/python.exe -c "import tempfile, sqlite3; from pathlib import Path; import app.core.db as m; d=tempfile.TemporaryDirectory(); m.DB_PATH=Path(d.name)/'t.db'; m.init_db(); m.init_db(); conn=sqlite3.connect(m.DB_PATH); cols=[r[1] for r in conn.execute('PRAGMA table_info(evidence_records)')]; print('cols=',len(cols),cols); assert len(cols)==17; conn.close(); d.cleanup(); assert not Path('data/wtt.db').exists(); print('OK')"
```

（若 `app.core.config.DB_PATH` 被缓存导致上面需重绑，可同时在测试脚本中 monkeypatch `m.DB_PATH` 即可，因为 `connect()` 读模块全局 `DB_PATH`。）

## 体量估计

约 6 分钟：一段 DDL + 一条临时目录验证命令；写域仅 `app/core/db.py`，与 D01（docs）可并行。

## 回报格式

结论 → 证据路径（`app/core/db.py` diff 摘要 + 验证输出） → 下一步建议。
