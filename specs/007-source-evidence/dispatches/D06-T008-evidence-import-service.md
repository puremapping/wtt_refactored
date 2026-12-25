# Dispatch D06：T008 证据校验/导入/查询服务 US1 实现

- **状态**：已批准（人于 2026-12-25「批准全部」）
- **覆盖 tasks.md**：T008（US1 核心实现）
- **前置**：D01–D05 均已完成（规范、建表、模型测试、CLI 测试、示例 JSON 已就位）。
- **目标**：新建 `app/services/evidence.py` 的常量与 US1 三函数（校验/导入/查询），使 `tests/test_evidence_model.py` 全绿。**本任务不写交叉验证函数**（US2 追加）。

## 必读输入（只读）

- `specs/007-source-evidence/data-model.md`（§1–§5、§6.1、§7，唯一权威）
- `specs/007-source-evidence/contracts/evidence-contracts.md`（K1/K2/K3/K4 中表结构相关）
- `tests/test_evidence_model.py`（逐条读，按其精确断言实现）
- `app/core/db.py`（`connect()` 上下文管理器、`DB_PATH` 全局）
- `app/services/city_pack.py`（参考 SAVEPOINT 事务、校验报告写法风格，**不改它**）

## 写域（只允许新建 1 个文件）

- `app/services/evidence.py`

禁止改测试文件、禁止改 `db.py` 或其他任何 `app/` 文件；不 `git add/commit/push`；零网络/LLM；只用 Python stdlib（`json`/`re`/`sqlite3`/`datetime`/`collections` 等）。

## 必须实现的公开常量与函数签名（供后续 US2/US3 同文件追加与测试调用）

常量（建议名保持以下以便测试与复用）：
- `DIMENSIONS`：有序 dict（`ticket_free`, `level`, `crowd`, `transport`, `experience`），每项形如 `{"label": "是否免费", "values": {"free": "免费", "paid": "收费"}}`（严格按 data-model §1.1 的 5 维度与 `value` 中文标签）。
- 枚举常量与标签 dict：`EVIDENCE_TYPES = {"objective": "客观事实", "subjective": "主观观点"}`、`SOURCE_KINDS = {"official": "官方来源", "manual": "人工整理", "demo": "演示样本"}`、`TIME_BASES = {"published": "发布时间", "collected": "采集整理时间", "effective": "生效时间"}`、`CREDIBILITIES = {"high": "高", "medium": "中", "low": "低"}`；长度上限常量（city 30、name 100、summary 200、source_name 100、source_url 500、source_ref 200、batch max 500）；`ERROR_CODES`（含 data-model §4.1 的 13 个字符串，拼写完全一致）。

函数（本任务实现前 3 个；`cross_check_records`/`build_cross_checks`/`build_prompt_evidence_text` 后续任务再加）：
1. `validate_evidence_batch(payload) -> dict`：
   - **纯内存**，不 import/调用 `connect()`、不打开文件/数据库、不改输入 `payload`（用 `.strip()` 新字符串不改原 dict）。
   - 按 `data-model.md` §2/§4 校验：顶层非 dict 或 `items` 非 list → `invalid_payload`（`index=None`）；缺 `version` 或 `items` → `missing_field`；`version != "1.0"` → `invalid_version`；`items==[]` → `empty_batch`；`len>500` → `batch_too_large`。
   - 每个 item：若 item 非 dict → 单条 `invalid_payload`（`index=i+1`）；否则逐字段按「先缺失/类型 → 长度 → 枚举 → 时间/URL → 跨字段」收集错误（非字符串类型对字符串字段报 `invalid_type` 后跳过后续字符串规则；`is_demo` 非 `isinstance(v, bool)` 报 `invalid_type`；`dimension` 非法报 `invalid_enum` 后跳过 `value` 值域检查以免级联；`source_kind` 合法且 `is_demo` 是 bool 时才查 `inconsistent_demo_flag`）。`source_url` strip 后非空且非允许协议/含空白/超前缀（`demo://` 仅 `is_demo is True` 时允许且非纯 `demo://`）→ `invalid_url`；`source_url` 与 `source_ref` 皆空 → `missing_field`（`field="source_ref"`）。`evidence_time` 用 `datetime.date.fromisoformat`（若匹配 `^\d{4}-\d{2}-\d{2}$`）或 `datetime.fromisoformat` 校验，失败 → `invalid_time`。
   - `duplicate_in_batch`：对「规范化键字段全部为合法字符串」的 item 计算规范化唯一键 `(city.strip(), name.strip(), dimension, source_name.strip(), source_url.strip(), source_ref.strip())`（`source_url/source_ref` 非 str 时用 `""`），已在前面出现过的键 → 对当前项报 `duplicate_in_batch`（`field="source_name"`，`index=i+1`）；同键第一处不报。
   - 返回 `{ok: len(errors)==0, count: len(items) if isinstance(items,list) else 0, errors}`；`errors` 保持自然收集顺序（按 `index` 升序）。
2. `import_evidence_batch(payload, conn=None) -> dict`：
   - 先调 `validate_evidence_batch`；`not ok` → 直接返回 `{ok: False, count: r["count"], inserted: 0, updated: 0, unchanged: 0, errors: r["errors"]}`，**绝不调用 `connect()`**。
   - 事务与 SAVEPOINT：内部用 `_run_import(conn, items)` 在 `SAVEPOINT evidence_batch` 下执行；若有外部 `conn`：直接 `_run_import` 内部 catch `Exception` 做 `ROLLBACK TO` + `RELEASE`（`SAVEPOINT` 回滚异常本身也要兜住）并返回 `ok=False` 的 `db_error` 结果，不 commit 外层连接；若无外部 `conn`：在 `with connect() as c:` 内部调同一 `_run_import`（错误已在内层捕获回滚，不向外抛异常，外层 `with` 正常退出提交剩余事务——注意若回滚成功则无部分写入）。
   - upsert：按唯一键 `SELECT id, evidence_type, value, summary, source_kind, evidence_time, time_basis, credibility, is_demo, created_at FROM evidence_records WHERE city=? AND name=? AND dimension=? AND source_name=? AND source_url=? AND source_ref=?`；不存在 → `INSERT` 15 个业务列 + `created_at`/`updated_at`（`datetime.now().isoformat()`，`is_demo` 存 `1 if is_demo else 0`），`inserted += 1`；存在 → 比较业务元组（`is_demo` 比较 bool 或归一成 int 比较）无变化 → `unchanged += 1`（不动 `updated_at`），有变化 → `UPDATE` 上述业务列与 `updated_at` `WHERE id=?`（保留 `id`/`created_at`），`updated += 1`。
   - 返回 `{ok: True, count: len(items), inserted, updated, unchanged, errors: []}`（确保 `inserted+updated+unchanged == count`）。
3. `query_evidence(city=None, name=None, dimension=None, limit=None) -> list[dict]`：
   - 用 `connect()`（注意 `with connect()` 只读也会 commit 空事务无妨），先查 `sqlite_master` 判断 `evidence_records` 表是否存在，不存在 → 返回 `[]`；按非 None 过滤条件拼参数化 `WHERE`（`city=?`/`name=?`/`dimension=?`），`ORDER BY id ASC`，`limit` 为正整数时 `LIMIT ?`；每行转 dict 并把 `is_demo` 转成 `bool(row["is_demo"])`，其余字段原样保留（17 列键齐全）。

## 可机检验收判据

- `pytest tests/test_evidence_model.py -o addopts="" -q` 全部通过（0 failed，passed ≥25）。
- 不改测试文件：`tests/test_evidence_model.py` 内容保持 D03 交付原样（自证哈希或行数未变）。
- 仓库 `data/wtt.db` 不存在；`git diff --name-only` 无新增 tracked 修改（除并行任务的文件外你未改任何 tracked）。

## 验证命令

```powershell
.venv/Scripts/python.exe -m pytest tests/test_evidence_model.py -o addopts="" -q
```

## 体量估计

约 14 分钟：单模块约 350–420 行，1 个测试文件、1 条验证命令链；测试已由 D03 写好，本任务专注实现。

## 回报格式

结论（passed 数） → 证据路径（`app/services/evidence.py` 路径 + pytest 输出关键行 + 测试文件未改自证 + `data/wtt.db` 检查） → 下一步建议。
