# Dispatch D05：T008 import_pack 导入服务实现（B04，US2）

- **状态**：已批准（人于 2026-12-25「批准全部」）
- **对应 tasks.md**：T008
- **前置**：D02（`validate_pack` 已存在且绿）、D03（`tests/test_city_pack_import.py` 已写）、D04（成都示范包已生成）均已完成。
- **目标**：在 `app/services/city_pack.py` 中实现 `import_pack(pack_dir, conn=None) -> dict`，使 D03 测试全部转绿，保持 `validate_pack` 与 D02 测试绿。

## 必读输入（只读）

- `specs/006-city-data-pack/contracts/city-data-pack-contracts.md`（C4、C4.1、C6、C7）
- `specs/006-city-data-pack/data-model.md`（§3 DB 映射、§5 ImportSummary 与导入流程）
- `app/services/city_pack.py`（现有 `validate_pack` 与常量/解析结构——尽量复用 `validate_pack` 内部解析结果，避免重复实现不一致）
- `tests/test_city_pack_import.py`（必须逐条读，按其断言实现）
- `app/core/db.py`（`connect()` 上下文管理器：yield 后 commit、异常 rollback、finally close）、`app/services/cities.py`（`invalidate()`）

## 写域（只允许修改以下 1 个文件）

- `app/services/city_pack.py`（在既有内容基础上追加 `import_pack` 及其私有辅助；**不得改坏/放宽 `validate_pack` 既有通过行为**，`tests/test_city_pack_validation.py` 必须原样全绿）

禁止修改测试文件（若认为 D03 测试有错误，停止并在回报中说明，不擅自改测试）、禁止碰其他 `app/` 文件、不碰真实 `data/wtt.db`（测试全走 `tmp_db`/`seed_beijing` 临时库）、不 commit/push、零网络/LLM。

## 实现要求

1. **接口**：`def import_pack(pack_dir, conn=None):` 返回 dict `ImportSummary`：`{ok, city, counts: {"attractions":{"inserted","updated","unchanged"}, "transport":{...}, "crowd_index":{...}}, missing_datasets: [...], errors: [...]}`。
2. **校验先行**：调 `validate_pack(pack_dir)`；`not ok` → 返回 `ok=False`、`city=report["city"]`、`counts` 全 0、`missing_datasets` 按 datasets status=="missing" 收集、`errors=report["errors"]`；**绝不调用 `connect()`、绝不打开数据库**。
3. **解析数据行**：复用或新增私有解析函数把 CSV 解析为 dict 行（strip 后字符串；数值列转为 float/int 或 None：`ticket_free` 转 int 0/1 或 None，`lon/lat/price_high/price_low/saturation` 转 float 或 None，`ts` 为 `YYYY-MM-DD` 时补 `T00:00:00`）。
4. **连接与事务边界**：
   - `conn is None`：用 `with app.core.db.connect() as own:`（它自动 commit/rollback/close），在其内部用 SAVEPOINT 包裹整个导入（`SAVEPOINT city_pack_import` … `RELEASE`；异常时 `ROLLBACK TO city_pack_import` 再 `RELEASE`）或直接捕获异常让 `connect()` rollback；为兼容外部传入已开事务的 `conn`，**推荐统一用 SAVEPOINT 方案**：
     - 执行 `conn.execute("SAVEPOINT wtt_city_pack_import")`；
     - try: 写数据 + 引用补查；有错误 → `conn.execute("ROLLBACK TO wtt_city_pack_import")` + `conn.execute("RELEASE wtt_city_pack_import")`，返回 `ok=False`；
     - 成功 → `conn.execute("RELEASE wtt_city_pack_import")`；若本次是自己通过 `with connect()` 开的连接，退出 with 自动 commit；若是外部 `conn` 且 sqlite3 默认隐式事务未提交，由调用方提交（测试用 `conn=None` 默认路径即已 commit）。注意 `connect()` 是 contextmanager，用它时把事务逻辑放在 `with` 块内，块内 raise 会触发其 rollback 重抛——需在自己内层 catch 住错误并做 SAVEPOINT 回滚，避免异常冒到外层 with 之外。结构：
       - 若有外部 `conn`：`_run_with_savepoint(conn, ...)`（内部 catch `Exception` 回滚并返回结果 dict，不 re-raise）。
       - 若无外部 `conn`：`with connect() as c: result = _run_with_savepoint(c, ...)`；返回 `result`（无异常冒出，`connect()` 正常 commit；若 SAVEPOINT 已回滚，commit 空事务无副作用）。
5. **upsert 规则（按 `(名称, 城市)` 查重）**：
   - `attractions`：`SELECT id, name, level, district, address, lon, lat, ticket_free, price_high, price_low FROM attractions WHERE name=? AND city=?`。
     - 不存在：`INSERT INTO attractions (name,city,level,district,address,lon,lat,ticket_free,price_high,price_low,context) VALUES (?,?,?,?,?,?,?,?,?,?,?)`（`id` 不指定；`context = f"{name}，位于{city}市{district}，等级{level}，地址{address}"`）→ `inserted += 1`。
     - 存在：新值合并——`level/district/address` 非空才覆盖（空保留原值）；`context` 按新 level/district/address 重算；`lon/lat` 包内非 None 才覆盖（包内无坐标保留库内坐标！）；`ticket_free/price_high/price_low` 包内非 None 才覆盖。比较合并后值与原值：有变化 `UPDATE attractions SET level=?,district=?,address=?,lon=?,lat=?,ticket_free=?,price_high=?,price_low=?,context=? WHERE id=?` 且 `updated += 1`，无变化 `unchanged += 1`。
   - `transport`：按 `(attraction_name, city)` 查 `SELECT * FROM transport WHERE attraction_name=? AND city=?`（可能有多行同键——取全部行 id，更新全部或首行？稳妥：对查到的每行更新，计数按「条目」计 1 个 updated/unchanged，不重复插入）；不存在则 `INSERT INTO transport (attraction_name,city,district,level,metro,bus,highway,branch_road,airport,railway,town) VALUES (?,?,?,?,?,?,?,?,?,?,?)`；存在则仅更新包内非空文本字段（空单元格保留原值），无变化计 `unchanged`。
   - `crowd_index`：按 `(name, city)` 查；不存在 `INSERT INTO crowd_index (name,city,saturation,ts) VALUES (?,?,?,?)`；存在更新 `saturation/ts`；比较后计 `updated/unchanged`。
   - 写顺序固定 `attractions → transport → crowd_index`；`missing` 的数据集跳过（counts 保持 0），并把键名加入 `missing_datasets`。
6. **引用补查（在单事务内、写入本包 attractions 之后或写 transport/crowd 前）**：对每个待写 transport 的 `(attraction_name, city)` 与 crowd 的 `(name, city)`，检查本包已加载 attractions 名称集合或目标库 `SELECT 1 FROM attractions WHERE name=? AND city=?`；任一不存在 → 记录 `{"dataset":..., "file":..., "row":..., "field":..., "code":"missing_reference", "message":"..."}`（行号从 CSV 解析结果带过来），全部检查完一次性回滚 SAVEPOINT 返回 `ok=False`（或立即回滚返回单条，测试只断言至少含 `missing_reference` 与整体回滚——一次性收集更友好）。
7. **异常处理**：`_run_with_savepoint` 捕获 `Exception` → 回滚 SAVEPOINT → 返回 `ok=False` + `errors=[{"dataset":"...","file":"...","field":None,"row":None,"code":"invalid_metadata"或通用可读错误,"message":f"导入失败已回滚: {e}"}]`。注意：`code` 必须在 13 个固定错误码内（用 `"invalid_metadata"` 或 `"missing_reference"`，建议事务性失败用 `"invalid_metadata"` 并在 message 写明已回滚与原因），不要新造未声明 code；不要泄露敏感路径以外的机密（普通文件路径与 sqlite 错误信息可含）。
8. **缓存刷新**：`result["ok"] is True` 时调用 `cities.invalidate()`（`from app.services import cities as cities_svc`）；失败时也调一次 `invalidate()` 无害（确保缓存不残留）。
9. **零副作用**：不写 `events/sessions` 等表；不打印日志刷屏；不触网络/LLM。

## 可机检验收判据

- `tests/test_city_pack_import.py` 全绿（含示范包导入、幂等、保坐标、引用补查、引用失败回滚、触发器异常回滚、校验失败零写入）。
- `tests/test_city_pack_validation.py` 原样全绿（`validate_pack` 未退化）。
- `git diff --name-only` tracked 改动只有 `app/services/city_pack.py`（且它本就为 untracked 新文件，`git status` 核实没有动其他 tracked 文件）；`data/wtt.db` 不存在。

## 验证命令

```powershell
.venv/Scripts/python.exe -m pytest tests/test_city_pack_import.py tests/test_city_pack_validation.py -o addopts="" -q
```

## 体量估计

约 13 分钟：在单一服务文件追加一个函数及私有辅助，复用既有校验解析，单条 pytest 命令链验证（同时覆盖 import 与 validation 两个测试文件，同属该模块测试）。

## 回报格式

结论（两个测试文件 passed 数） → 证据路径（`app/services/city_pack.py` + pytest 输出关键行 + `data/wtt.db` 检查） → 下一步建议（D06 CLI）。禁止只读一句就结束；必须跑通测试再回报。
