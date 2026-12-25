# Dispatch D03：T005 证据校验/导入/查询模型测试先行（US1）

- **状态**：已批准（人于 2026-12-25「批准全部」）
- **覆盖 tasks.md**：T005（US1 测试先行；与并行 D04/D05 写域互斥）
- **前置**：D01（规范文档）与 D02（`evidence_records` 建表已入 `db.py::SCHEMA`）已完成。
- **目标**：只写 `tests/test_evidence_model.py`，跑出干净的 TDD 预期失败（`evidence.py` 尚不存在）。

## 必读输入（只读）

- `specs/007-source-evidence/data-model.md`（§1–§5、§7，权威字段/错误码/upsert 定义）
- `specs/007-source-evidence/contracts/evidence-contracts.md`（K1/K2/K3）
- `tests/conftest.py`（`tmp_db` monkeypatch `app.core.db.DB_PATH` 并 `init_db()`，现应已建 `evidence_records`）

## 写域（只允许新建 1 个文件）

- `tests/test_evidence_model.py`

禁止修改/新建其他文件（不改 `app/services/evidence.py`、不改 `db.py`）；禁止 `assert not hasattr(...)` 或「`evidence.py` 不应存在某函数」之类阶段占位断言（教训：后续实现会冲突）；禁止 `git add/commit/push`、零网络/LLM。

## 测试写法硬要求（保证 TDD 红灯是 test failed 而非 collection error）

- 文件顶层**不要** `from app.services.evidence import ...`；用辅助函数：
  ```python
  def _svc():
      import importlib
      return importlib.import_module("app.services.evidence")
  ```
  每个测试函数体内调 `_svc()` 拿模块再调 `validate_evidence_batch`/`import_evidence_batch`/`query_evidence`。这样模块未实现时所有测试用例在运行时失败（`ModuleNotFoundError`），`pytest --collect-only` 100% 收集成功、0 collection error。

## 覆盖用例（不少于 25 个测试函数或参数化实例总数 ≥40）

helper `_item(**overrides)` 生成一条完全合法的基准 item（如 `city="成都"`、`name="人民公园"`、`dimension="ticket_free"`、`evidence_type="objective"`、`value="free"`、`summary="官方公告免收门票"`、`source_kind="official"`、`source_name="测试官方平台"`、`source_url="https://example.gov.cn/a/1"`、`source_ref=""`、`evidence_time="2026-10-29"`、`time_basis="published"`、`credibility="high"`、`is_demo=False`）；helper `_batch(items)` 包装 `{"version":"1.0","items":items}`。

1. **正例与五元元数据持久保留**：混合官方（`source_kind="official", is_demo=False`）、人工（`manual`, False）、演示（`demo`, `True` + `source_url="demo://sample/1"` 或纯 `source_ref`）的合法批次（含 `dimension="level", value="4A"` 与 `experience` 合法 `value`）→ `validate` `ok=True`；`import_evidence_batch(payload)`（不传 `conn` 走临时库）`ok=True` 且 `inserted==count`、`updated=unchanged=0`；直接新建 sqlite 连接打开同一临时库文件重查 → 数据仍在；`query_evidence(city=...)` 返回列表非空，字段完整，`is_demo` 是 Python `bool` 且值正确；`query_evidence` 按 `city/name/dimension` 过滤准确。
2. **13 个错误码逐一触发**（除 `db_error` 在第 4 项测）：
   - `invalid_payload`：顶层 list、`items` 为 dict；
   - `missing_field`：缺 `version`（`field=="version"`）、缺 `city`、缺 `credibility`、`source_url` 与 `source_ref` 皆空或省略；
   - `invalid_version`：`version="0.9"`；
   - `empty_batch`：`items=[]`；
   - `batch_too_large`：501 条合法 item（各自不同 `source_name` 或 `source_url` 避免批内重复触发干扰断言——断言 errors 中含 `batch_too_large`）；
   - `invalid_type`：`is_demo=1`（整数）、`city=123`；
   - `invalid_enum`：非法 `dimension`（`"foo"`）、`dimension="ticket_free"` 配 `value="4A"`、`credibility="mid"`；
   - `out_of_range`：`summary` 为 201 字、`city` 为 31 字；
   - `invalid_time`：`evidence_time="昨天"` 或 `"2026-13-40"`；
   - `invalid_url`：`source_url="javascript:alert(1)"`、`"data:text/html,x"`、含空格 `"https://a b.com"`、非 demo 来源用 `"demo://abc"`；
   - `inconsistent_demo_flag`：`source_kind="official"` 配 `is_demo=True`、`source_kind="demo"` 配 `is_demo=False`；
   - `duplicate_in_batch`：两条规范化后相同的 item（或仅 `city`/`name` 首尾多空格归一后相同），第二条 `index==2` 报 `duplicate_in_batch`（若两条有相同 `source_name` 但 URL 不同则不算重复——顺带加 1 条正例断言 URL 不同不算重复）。
   每个错误断言 `ok is False` 且 `errors` 中存在对应 `code`（对单错 item 同时断言 `index==1` 与 `field` 合理）；单行同时缺 `district` 类无此字段——本模型改测「`summary` 为空且 `level` 非法」→ 同一 `index` 报出 `missing_field` 与 `invalid_enum` 两条错（多错不短路）。
3. **校验失败零开库零写入**：monkeypatch 把 `app.core.db.connect` 换成抛 RuntimeError 的函数，对坏包调 `import_evidence_batch` → 返回 `ok=False` 而不抛 RuntimeError（证明根本没调 connect）；临时库 `evidence_records` 行数为 0；校验前后输入 payload 的深拷贝完全未变（校验不修改输入）。
4. **upsert、幂等、保留 `created_at` 与异常回滚**：
   - 第二次导入完全相同 payload → `inserted==0, updated==0, unchanged==count`，表总行数不变；
   - 同一唯一键（同 city/name/dimension/source_name/source_url/source_ref）改 `value`（free→paid）与 `summary` 再导 → `updated` 增加，记录数不变，`value` 更新且 `id` 与 `created_at` 不变；
   - 临时库创建触发器（`CREATE TRIGGER fail_ev BEFORE INSERT ON evidence_records WHEN NEW.name='坏条目' BEGIN SELECT RAISE(ABORT,'boom'); END`），批次中第 1 条正常、第 2 条 `name='坏条目'` → `import_evidence_batch` 返回 `ok=False`、不抛异常、`errors` 含 `db_error`，查询临时库确认第 1 条**未残留**（行数与导入前一致）。
5. **跨城市隔离与不扩城市边界**：两城（成都/北京）同名「人民公园」证据分别导入 → 各自 `query_evidence(city=...)` 只回本城；导入前后 `cities.city_names()` 集合不变、`attractions` 行数不变；仓库 `data/wtt.db` 不存在。

## 可机检验收判据

- `pytest --collect-only` 收集成功（≥25 项），无 collection error / SyntaxError。
- 当前（`evidence.py` 未实现）运行：**passed == 0、failed == 全部收集数**（失败原因为 `ModuleNotFoundError` 或 `_svc()` 导入失败）。
- 本包只新增 `tests/test_evidence_model.py` 一个文件。

## 验证命令

```powershell
.venv/Scripts/python.exe -m pytest tests/test_evidence_model.py -o addopts="" -q
```

## 体量估计

约 10 分钟：单测试文件 + 一条 pytest 命令；与 D04（CLI 测试文件）、D05（示例 JSON）写域完全不重叠。

## 回报格式

结论（收集数、failed/passed 数与失败原因确认） → 证据路径（测试文件路径 + pytest 输出关键行 + `data/wtt.db` 检查） → 下一步建议。
