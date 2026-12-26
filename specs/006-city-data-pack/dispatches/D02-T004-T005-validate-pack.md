# Dispatch D02：T004–T005 城市数据包离线校验器 validate_pack（B02，US1）

- **状态**：已批准（人于 2026-12-25「批准全部」）
- **对应 tasks.md**：T004、T005（US1，P1）
- **前置**：D01 已完成（规范文档 `docs/design/DESIGN-city-data-pack.md` 已存在；契约以 `specs/006-city-data-pack/contracts/city-data-pack-contracts.md` 与 `data-model.md` 为准）。
- **目标**：按 TDD 实现纯离线、零 DB 写入的 `validate_pack(pack_dir)` 与数据包规范常量。

## 必读输入（只读）

- `specs/006-city-data-pack/contracts/city-data-pack-contracts.md`（C1、C2、C3、C7）
- `specs/006-city-data-pack/data-model.md`（§2、§3、§4、§7）
- `specs/006-city-data-pack/research.md`（R1、R2）
- `tests/conftest.py`（`_isolated_default_db` autouse 临时库与 `tmp_db` fixture 用法）

## 写域（只允许新建/修改以下 2 个文件）

1. `app/services/city_pack.py`（**新建**：本任务只写规范常量 + `validate_pack` 及其私有辅助；预留/不要写 `import_pack`，留给 D05）
2. `tests/test_city_pack_validation.py`（**新建**：TDD 测试先行）

禁止碰：其他 `app/` 文件、`data/`、`docs/`、`tests/` 其他文件、baseline、前端；禁止 `git add`/`commit`/`push`；禁止网络调用与真实 LLM；禁止引入第三方依赖（只用 stdlib `csv/json/pathlib/re/datetime` 等）。

## 契约要点（以 contracts/data-model 为准，这里给执行摘要）

- 常量建议：`SCHEMA_VERSION = "1.0"`、`DATASET_NAMES = ("attractions", "transport", "crowd_index")`、`LEVELS = frozenset({"1A","2A","3A","4A","5A"})`、`ERROR_CODES`（13 个，固定字符串）、各表 `HEADERS`（完整表头顺序）与 `REQUIRED_COLUMNS`、范围常量。
- 三张 CSV 表头：
  - `attractions`：`name,city,district,level,address,lon,lat,ticket_free,price_high,price_low`（必需列：`name,city,district,level`，header 中 10 列全部检查？——**口径**：`missing_header` 按「必需 header 列」检查。为确定可测：把各表**全部上述列**视为必需 header 列（生成文件表头齐全），行内字段必填仅按必填字段。请在测试里按「缺任一上述列表头列 → `missing_header`」写，并在文档注释说明此实现口径）
  - `transport`：`attraction_name,city,district,level,metro,bus,highway,branch_road,airport,railway,town`（同上，header 全部上述列视为必需）
  - `crowd_index`：`name,city,saturation,ts`（同上）
  - 多余列忽略并在 `warnings` 记录（`ValidationError` 同结构，`code` 可用 `invalid_metadata` 或另加 warning 说明——warning 的 `code` 不受 13 错误码限制但建议用 `"warning_extra_column"` 类标识，测试不硬绑 warning code）。
- `validate_pack(pack_dir) -> dict` 返回 `ValidationReport`：`ok, city, schema_version, datasets（固定三键，status ∈ {"present","missing","invalid"}）, errors, warnings`；`ok` 当且仅当 `errors` 为空。`errors` 按数据集顺序（manifest → attractions → transport → crowd_index）与行号升序稳定排序。
- 校验规则（逐条对应 ErrorCode）：
  - `missing_file`：pack 目录不存在、`manifest.json` 不存在、dataset.file 指向的文件不存在。
  - `missing_metadata`：manifest 缺 `schema_version`/`city`/`datasets`/`datasets.<key>`。
  - `invalid_metadata`：manifest 非 JSON 或顶层非 dict、`schema_version != "1.0"`、`city` 空、数据集项二选一违反（`missing:true` 与存在字段混用或都不满足、存在时 `file`/`source` 空或缺、`retrieved_at` 缺失或非 `YYYY-MM-DD`/ISO 8601 日期时间、缺失时 `reason` 空、`missing` 为 true 以外的非布尔值）；`file` 含 `..` 或绝对路径或路径分隔符逃逸（建议直接用 `PurePath` 检查：禁止绝对路径与任何 `..` 组件，且 resolve 后仍在 pack 目录内）。
  - `encoding_error`：CSV 无法以 `utf-8-sig`（兼容 utf-8）解码。注意先用二进制读取判断 decode，再 `io.StringIO` + `csv.DictReader` 解析，避免 `open` 异常未捕获。
  - `missing_header`：CSV header 缺必需列（含文件完全为空无 header）。
  - `empty_dataset`：dataset 为 present 但解析后有效数据行（忽略全空行）为 0。
  - `missing_field`：必填字段去空白后为空；`lon`/`lat` 只填一个也报 `missing_field`（field 指向缺失的那个）。
  - `invalid_type`：数值字段（`lon/lat/price_high/price_low/saturation`）非数值解析失败、`ts` 非 ISO 8601 日期/日期时间（`ts` 允许 `YYYY-MM-DD` 或含时间的 ISO，如 `datetime.fromisoformat` 可解析；`retrieved_at` 同理允许日期或日期时间）。
  - `invalid_enum`：`level` 不在 `{1A,2A,3A,4A,5A}`（transport 的 `level` 非空时同样校验）、`ticket_free` 非 `""/"0"/"1"`（若 CSV 值是 `"0.0"` 也判 `invalid_enum`）。
  - `out_of_range`：长度超限（name>100、district>50、address/transport 文本列>200）、`saturation` 不在 `[0,100]`、`price_high/price_low < 0`、`lon` 不在 `[73,135]` 或 `lat` 不在 `[18,54]`（成对均填才查各自范围）。
  - `city_mismatch`：行 `city`（strip 后）≠ `manifest.city`（strip 后）。
  - `duplicate_key`：同一数据集内 `(name, city)`（attractions/crowd）或 `(attraction_name, city)`（transport）重复（报第二次及之后出现行，`field` 指名称字段）。
  - `missing_reference`：在包级（所有行解析与基础校验后）对 transport 的 `(attraction_name, city)` 与 crowd 的 `(name, city)` 检查：若该名称不在本包 attractions 的有效 `(name, city)` 集合中 → `missing_reference`（`file` 指向对应 CSV，`row` 指向该行）。注意：即便该行前面已有字段错误，引用检查只对 `city == manifest.city` 且名称非空的行做，避免级联误报。
- 行内错误不短路：同一行多个字段错误全部加入 `errors`（`row` = CSV 物理行号：header 为第 1 行，首条数据行 `row=2`；跳过空行但仍要按物理行号递增，所以用 `csv.reader` 枚举物理行号或手工跟踪行号最稳——建议用 `csv.reader` 读 list 再转 dict by header，保留 `enumerate(..., start=2)` 物理行号；若引号内含换行导致物理行偏移属极端情形，普通行测试以行为准）。
- **严格只读**：`validate_pack` 内不得 import 或调用 `app.core.db.connect`，不得打开任何 SQLite 文件，不得发网络请求；不修改输入文件。

## TDD 测试要求（先写测试并确认失败，再实现）

`tests/test_city_pack_validation.py` 在 `tmp_path` 造合成包 helper（合法三包基准 + 便捷变异），至少覆盖：
1. 正例：三表齐全的合法包 `ok=true`、`status` 全 `"present"`、`rows` 正确；transport/crowd 标 `missing:true+reason` 的合法包也 `ok=true` 且 `status=="missing"`；`ts` 写 `YYYY-MM-DD` 通过；`level` 为 `2A`/`1A` 合法。
2. 反例 ≥15 类，每类独立测试函数或参数化 case，断言 `ok is False` 且 `errors` 中存在对应 `code`，并核对该条 error 的 `dataset/file/row/field`（至少核 `dataset`/`code`/`row` 或 `field`，重点项全核）：缺目录/缺 manifest/manifest JSON 损坏、`schema_version` 错、缺 `city`、缺 `datasets.<key>`、`retrieved_at` 缺失与格式错、混用 missing 与 file、`reason` 空、`file` 路径穿越（`../x.csv`）或文件不存在；非 UTF-8 字节文件（`encoding_error`）；缺表头列（`missing_header`）；只有表头 0 行（`empty_dataset`）；必填 `name`/`district` 空（`missing_field`）；`level="9A"`（`invalid_enum`）；`ticket_free="2"`（`invalid_enum`）；`price_high="abc"`（`invalid_type`）；`saturation=120` 与 `-1`、`price_low=-5`（`out_of_range`）；`lon=200`/`lat=80`（越界）与经纬度颠倒（如 `lon=30.5, lat=104.0` → `out_of_range`）；只填 `lon`（`missing_field`）；`city="北京市"` 而 manifest `city="北京"` 或行 `city` 为另一城（`city_mismatch`）；`duplicate_key`（两城同名合法、同城同名重复报错）；`missing_reference`（transport/crowd 指向包内没有的景点）；单行同时缺 `district` 且 `level` 非法 → 两个错误都报。
3. 零副作用验证：用 `tmp_db` fixture（或 autouse 临时库），在调用 `validate_pack` 前后记录临时库文件字节/存在性及所有输入文件字节哈希，断言**完全不变**；断言 `data/wtt.db` 不存在。

## 可机检验收判据

- 新测试文件先跑出失败（实现前，ModuleNotFoundError/ImportError 或断言失败），再实现后全绿（passed ≥ 25 个用例/参数化实例，failed = 0）。
- `validate_pack` 可独立通过 `python -c` 对临时构造的合法包返回 `ok=True`。
- `git diff --name-only` 中 tracked 文件零改动（本包两个文件均为新建 untracked）。

## 验证命令

```powershell
.venv/Scripts/python.exe -m pytest tests/test_city_pack_validation.py -o addopts="" -q
```

## 体量估计

约 13 分钟：单服务模块 + 单测试文件 TDD 成对（同一 coder 完成，免交接），1 条验证命令链，无跨模块依赖。

## 回报格式（一次性回报）

结论（测试先行失败数 → 实现后 passed 数） → 证据路径（2 个文件路径 + pytest 输出摘要 + 零 DB/零副作用断言说明） → 下一步建议。禁止只读一句就结束回合；必须写完代码、跑通验证再回报。
