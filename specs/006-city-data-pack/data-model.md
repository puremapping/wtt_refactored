# Phase 1 Data Model: 城市官方数据包标准与示范城市接入

**Date**: 2026-12-25 | **Feature**: `specs/006-city-data-pack/`

本特性**不新增数据库表、不做迁移**。数据包是仓库内静态文件（`data/city-packs/<slug>/`），校验/导入是纯文件 + 既有 SQLite 三表的确定性操作：`attractions`、`transport`、`crowd_index`（`app/core/db.py::SCHEMA`，`city` 列由既有幂等迁移 `_migrate_attractions_city` / `_migrate_city_columns` 保证）。城市注册表继续从 `attractions.city` 派生（`app/services/cities.py`），不维护第二份真相。

---

## 1. 实体总览

```text
CityPack（数据包目录）
├── manifest.json            → Manifest
├── attractions.csv          → [AttractionRow]     （可选：manifest.datasets.attractions）
├── transport.csv            → [TransportRow]      （可选：manifest.datasets.transport）
└── crowd_index.csv          → [CrowdRow]          （可选：manifest.datasets.crowd_index）

validate_pack(pack_dir) → ValidationReport { ok, city, schema_version, datasets, errors[], warnings[] }
import_pack(pack_dir)   → ImportSummary    { ok, city, counts{...}, missing_datasets[], errors[] }
```

---

## 2. Manifest（`manifest.json`）

```json
{
  "schema_version": "1.0",
  "city": "成都",
  "datasets": {
    "attractions": {
      "file": "attractions.csv",
      "source": "四川省文化和旅游厅 A 级景区名录（仓库 data/raw/chengdu_attractions.csv，提交 1b4f9ab）",
      "retrieved_at": "2026-10-29",
      "notes": "名录无坐标与票价；city 由「成都市」规范为「成都」；原始下载时间未记录，取仓库提交日期"
    },
    "transport": {
      "missing": true,
      "reason": "成都市官方开放平台未公开景区交通数据集；第三方转载源不合规，不采集"
    },
    "crowd_index": {
      "missing": true,
      "reason": "成都市官方开放平台未公开景区人流/饱和指数数据集；第三方转载源不合规，不采集"
    }
  }
}
```

| 字段 | 必填 | 约束 |
|---|---|---|
| `schema_version` | ✅ | 必须 `"1.0"`（不匹配 → `invalid_metadata`） |
| `city` | ✅ | 非空字符串（去首尾空白后）；作为本包所有行的规范城市名（如 `成都`，不带「市」后缀） |
| `datasets` | ✅ | 对象，必须含 `attractions` / `transport` / `crowd_index` 三个键（缺键 → `missing_metadata`） |
| `datasets.<ds>` | ✅ | 二选一：**存在** `{file, source, retrieved_at, notes?}` 或 **缺失** `{missing: true, reason}` |
| `file` | 存在时 ✅ | 非空；相对 pack 目录的文件名（禁止路径穿越 `..`/绝对路径）；文件必须存在（否则 `missing_file`） |
| `source` | 存在时 ✅ | 非空字符串（官方平台/数据集名称与获取方式） |
| `retrieved_at` | 存在时 ✅ | `YYYY-MM-DD` 或 ISO 8601 日期时间（如 `2026-10-29` / `2026-10-29T12:00:00`）；非法 → `invalid_metadata` |
| `notes` | ❌ | 可选说明字符串（如缺失细节、源数据笔误说明） |
| `missing` | 缺失时 ✅ | 必须为 `true` |
| `reason` | 缺失时 ✅ | 非空字符串（缺失原因） |

- 同时出现「存在字段」与 `missing:true`、或两者都不满足 → `invalid_metadata`。
- 不得用导入当天/生成当天冒充 `retrieved_at`（规范要求如实记录；`notes` 说明推断依据）。

---

## 3. 数据集行模型与 CSV 契约

通用：UTF-8 或 UTF-8-SIG、逗号分隔、首行 header；空行忽略；单元格去首尾空白；header 必须包含下表全部必需列（缺列 → `missing_header`），多余列忽略并记 `warning`（见 contracts C2）。所有行的 `city` 必须 **等于** `manifest.city`（否则 `city_mismatch`）。

### 3.1 AttractionRow（`attractions.csv`）

Header：`name,city,district,level,address,lon,lat,ticket_free,price_high,price_low`

| 字段 | 必填 | 类型/约束 | 映射 DB 列（`attractions`） |
|---|---|---|---|
| `name` | ✅ | 非空；长度 ≤ 100 | `name` |
| `city` | ✅ | 非空且 == manifest.city | `city` |
| `district` | ✅ | 非空；长度 ≤ 50 | `district` |
| `level` | ✅ | ∈ `{1A,2A,3A,4A,5A}`（`invalid_enum`） | `level` |
| `address` | ❌ | 长度 ≤ 200 | `address` |
| `lon` | ❌ | 数值；与 `lat` 成对（只填一个 → `missing_field`/`invalid_type`）；`73 ≤ lon ≤ 135` | `lon` |
| `lat` | ❌ | 数值；`18 ≤ lat ≤ 54`（中国范围，可检出经纬度颠倒） | `lat` |
| `ticket_free` | ❌ | ∈ `{"", 0, 1}` | `ticket_free`（空 → NULL） |
| `price_high` | ❌ | 数值 ≥ 0 | `price_high` |
| `price_low` | ❌ | 数值 ≥ 0 | `price_low` |

- 唯一键：`(name, city)` 包内唯一（`duplicate_key`）。
- 导入时附加生成 `context`（与既有脚本同口径：`"{name}，位于{city}市{district}，等级{level}，地址{address}"`）；`embedding`/`phone`/`postcode`/`id` 不由数据包写入（`id` 自增；已存在记录按 `(name, city)` 定位更新）。
- 包内无坐标时导入 **保留** 目标库该记录已有 `lon/lat`（不覆盖已补坐标）。

### 3.2 TransportRow（`transport.csv`）

Header：`attraction_name,city,district,level,metro,bus,highway,branch_road,airport,railway,town`

| 字段 | 必填 | 类型/约束 | 映射 DB 列（`transport`） |
|---|---|---|---|
| `attraction_name` | ✅ | 非空；长度 ≤ 100 | `attraction_name` |
| `city` | ✅ | == manifest.city | `city` |
| `district` | ❌ | 长度 ≤ 50 | `district` |
| `level` | ❌ | 若填 ∈ `{1A,2A,3A,4A,5A}` | `level` |
| `metro` / `bus` / `highway` / `branch_road` / `airport` / `railway` / `town` | ❌ | 长度 ≤ 200 | 同名列 |

- 唯一键：`(attraction_name, city)` 包内唯一（`duplicate_key`）。
- 引用完整性：`(attraction_name, city)` 必须能关联到景区——包内 `attractions` 存在该 `(name, city)`，**或**（导入时）目标库 `attractions` 已有该 `(name, city)`；否则 `missing_reference`（校验阶段只查包内；导入阶段补查目标库）。
- 跨城同名景点靠 `(attraction_name, city)` 与景区 join 隔离（既有 `recommend.py`、`itinerary_flow.py` 已按 `t.city = a.city` / `WHERE city=?`）。

### 3.3 CrowdRow（`crowd_index.csv`）

Header：`name,city,saturation,ts`

| 字段 | 必填 | 类型/约束 | 映射 DB 列（`crowd_index`） |
|---|---|---|---|
| `name` | ✅ | 非空；长度 ≤ 100 | `name` |
| `city` | ✅ | == manifest.city | `city` |
| `saturation` | ✅ | 数值，`0 ≤ saturation ≤ 100` | `saturation` |
| `ts` | ✅ | ISO 8601 日期时间（如 `2026-10-25T10:00:00`；`YYYY-MM-DD` 亦接受并补 `T00:00:00`） | `ts` |

- 唯一键：`(name, city)` 包内唯一（`duplicate_key`）。
- 引用完整性同 3.2（`(name, city)` 关联景区）。

---

## 4. ValidationReport

```text
ValidationReport
├── ok: bool                       # errors 为空 → true
├── city: str | null               # manifest.city（manifest 不可读时为 null）
├── schema_version: str | null
├── datasets: {                    # 固定三个键
│   "attractions"|"transport"|"crowd_index": {
│     "status": "present" | "missing" | "invalid",
│     "rows": int?,                # present 时
│     "source": str?,              # present 时
│     "retrieved_at": str?,        # present 时
│     "reason": str?               # missing 时
│   }
│ }
├── errors: [ValidationError]      # 逐条；按 datasets 顺序 + 行号升序稳定排序
└── warnings: [ValidationError]    # 不阻塞（如多余列、空 notes）
```

```text
ValidationError
├── dataset: "manifest" | "attractions" | "transport" | "crowd_index"
├── file: str                      # 相对 pack 目录的文件名（manifest 错误为 "manifest.json"）
├── row: int?                      # CSV 物理行号（1 = header；数据行从 2 起）
├── field: str?                    # 列名/JSON 路径（如 "level"、"datasets.transport.reason"）
├── code: ErrorCode
└── message: str                   # 可读中文说明
```

**ErrorCode 固定集合**：

| code | 触发 |
|---|---|
| `missing_file` | pack 目录不存在、manifest 不存在、dataset.file 不存在 |
| `missing_metadata` | manifest 缺 `schema_version`/`city`/`datasets`/某数据集键 |
| `invalid_metadata` | schema_version 非 `"1.0"`、city 空、`file` 为空或路径穿越、`retrieved_at` 非法、`missing` 与存在字段混用/都缺、`reason` 空 |
| `encoding_error` | CSV 无法按 UTF-8/UTF-8-SIG 解码 |
| `missing_header` | CSV header 缺必需列 |
| `empty_dataset` | 存在的数据集 0 行数据 |
| `missing_field` | 必填字段为空 / 坐标只填一半 |
| `invalid_type` | 数值/整数/日期时间解析失败 |
| `invalid_enum` | `level` 非法、`ticket_free` 非 0/1/空 |
| `out_of_range` | 数值超范围（坐标/票价/饱和指数/长度上限） |
| `city_mismatch` | 行 `city` ≠ manifest.city |
| `duplicate_key` | 包内 `(名称, 城市)` 重复 |
| `missing_reference` | transport/crowd 的 `(名称, 城市)` 无对应景区（包内或导入时目标库） |

> 行内多个字段错误：该行所有可判定的错误都报告（不短路），便于一次修完。

---

## 5. ImportSummary 与导入语义

```text
ImportSummary
├── ok: bool
├── city: str | null
├── counts: {
│     "attractions"|"transport"|"crowd_index": { "inserted": int, "updated": int, "unchanged": int }
│   }                              # missing 数据集全 0
├── missing_datasets: [str]        # 如 ["transport", "crowd_index"]
└── errors: [ValidationError]      # 校验失败或导入期引用/事务错误（ok=false 时非空）
```

导入流程（`import_pack(pack_dir, conn=None)`）：

1. `report = validate_pack(pack_dir)`；`not report["ok"]` → 返回 `ok=false` + errors，**不打开/不写入任何库**。
2. 取连接（`conn` 注入用于测试；否则 `app.core.db.connect()`），在**单个事务**内按数据集顺序 `attractions → transport → crowd_index` 写入：
   - **attractions**：`SELECT id, lon, lat FROM attractions WHERE name=? AND city=?`；存在 → 更新 `level/district/address/context` 及包内提供了的 `lon/lat/ticket_free/price_*/`（未提供则保留原值）；不存在 → `INSERT`（不指定 `id`，自增）；按字段值是否变化区分 `updated` / `unchanged`。
   - **transport**：按 `(attraction_name, city)` 查找；存在 → 更新非空字段（空值不覆盖已有值？——**口径**：仅更新包内提供的非空文本字段，空单元格视为「不提供」保留原值；与景区坐标保留同原则）；不存在 → `INSERT`；`unchanged` 若全部相同。
   - **crowd_index**：按 `(name, city)` 查找；存在 → 更新 `saturation/ts`；不存在 → `INSERT`。
   - 引用补查：transport/crowd 的 `(名称, 城市)` 若不在包内 attractions，则查目标库 `attractions`；仍无 → 记 `missing_reference` 并中止（回滚）。
3. 全部成功 → 提交；任何错误 → 回滚并返回 `ok=false` + errors（**零部分写入**）。
4. 成功后调用 `cities.invalidate()`（清进程内城市缓存）。
5. 幂等：同一数据包重复导入第二次 → 所有行 `unchanged`，无新增/重复行。

> 事务边界说明：`conn` 注入时由调用方连接事务；内部使用 `SAVEPOINT`/显式 `rollback()` 保证错误回滚，不提交外层连接以外的状态。

---

## 6. 城市注册表与隔离（复用 + 一处修改）

- **城市列表/区名/计数**：继续由 `app/services/cities.py::list_cities()` 从 `attractions.city` 派生（`GROUP BY city`、`DISTINCT district WHERE city=?`）；导入后 `invalidate()` 即可见新城市。**不新增注册表/配置表**。
- **`resolve_city(dest)` 匹配顺序（修改后）**：
  1. 完全等于某城市名 → 该城市；
  2. 城市名包含在文本（长的优先）→ 该城市；
  3. **区名匹配（修改）**：收集所有「区名或其去后缀简称命中」的城市；**唯一城市 → 返回该城市；多城命中 → 返回 `None`**（歧义不猜）；
  4. 别名（`CITY_ALIASES`）→ 该城市。
- **数据边界**：`recommend.py::load_candidates` 按 `city` 过滤，`LEFT JOIN crowd_index c ON c.name = a.name AND c.city = a.city`、`LEFT JOIN transport t ON t.attraction_name = a.name AND t.city = a.city`（既有）；`itinerary_flow.py::build_candidates` 按 `city` 过滤 `attractions` 与 `transport`（既有）；`agent_facts.py::fetch_facts` 按 `city=?`（既有）。本特性不修改这些文件，用回归测试锁定。

---

## 7. 字段约束索引（Entity.field）

- **Manifest**：`Manifest.schema_version == "1.0"`；`Manifest.city` 非空；`Manifest.datasets` 三键齐全。
- **DatasetSpec**：`DatasetSpec.file`（非空、相对文件名、无路径穿越、文件存在）；`DatasetSpec.source`（非空）；`DatasetSpec.retrieved_at`（ISO 日期/时间）；`DatasetSpec.notes`（可选）；`DatasetSpec.missing`（若填必 `true`）；`DatasetSpec.reason`（缺失时非空）。
- **AttractionRow**：`name` 非空≤100；`city`==manifest.city；`district` 非空≤50；`level∈{1A..5A}`；`address`≤200；`lon/lat` 成对、数值、`lon∈[73,135]`、`lat∈[18,54]`；`ticket_free∈{"",0,1}`；`price_high/price_low≥0`；`(name,city)` 唯一。
- **TransportRow**：`attraction_name` 非空≤100；`city`==manifest.city；`level` 若填∈`{1A..5A}`；文本列≤200；`(attraction_name,city)` 唯一且引用景区。
- **CrowdRow**：`name` 非空≤100；`city`==manifest.city；`saturation∈[0,100]`；`ts` ISO 日期时间；`(name,city)` 唯一且引用景区。
- **ValidationReport**：`errors[].code ∈ ErrorCode`；`row ≥ 2`（数据行）；`ok ⇔ errors 为空`。
- **ImportSummary**：`counts` 三键齐全；`ok=false ⇒ errors 非空`；`missing_datasets ⊆ {attractions,transport,crowd_index}`。
- **DB（复用，不新建表）**：`attractions/transport/crowd_index` 的 `city` 列非空；唯一性由导入器按 `(名称, 城市)` 查重保证（不新增数据库唯一约束，避免既有数据迁移风险）；老库无 `city` 列时既有迁移回填 `DEFAULT_CITY` 行为不变。
