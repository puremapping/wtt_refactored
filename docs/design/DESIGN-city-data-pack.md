# 城市官方数据包规范（City Data Pack Standard）

**状态**：规范已冻结（对齐 `specs/006-city-data-pack/` 契约 C1–C7、data-model §2–§4/§7、research R1/R3/R4/R5/R6） | **日期**：2026-12-25

本文面向**数据包制作者与接入维护者**，定义「接一座新城市」的标准静态数据包格式、字段约束、校验报告、导入语义与离线合规边界。新城市接入 = 放置一个合规数据包目录 + 运行一条离线 CLI 命令，**零业务代码改动**。

---

## 1. 适用范围与目录结构

### 1.1 适用范围

- 适用于城市景区名录（`attractions`）、景区交通信息（`transport`）、景区饱和/人流指数（`crowd_index`）三类官方数据的离线接入。
- 数据包是仓库内静态文件，落盘于 `data/city-packs/<slug>/`（`<slug>` 为小写英文/拼音城市标识，如 `chengdu`）。`.gitignore` 只忽略 `data/*.db`、`data/*.db-wal` 等数据库文件，**不忽略 `data/city-packs/`**，数据包可正常入库审计与 diff。
- 复用既有数据库三表 `attractions` / `transport` / `crowd_index`（`city` 列已由既有幂等迁移保证），**不新增数据库表、不做迁移、不新增第三方依赖、不改 `wtt_core/`**。
- 既有 `import_data.py` / `import_chengdu.py` 保留不删不改；**新城市接入统一走本数据包规范与统一导入通道**。

### 1.2 目录结构

```text
data/city-packs/<slug>/
├── manifest.json            # 必需：元数据与数据集声明
├── attractions.csv          # 当 manifest.datasets.attractions 为「存在」时必需
├── transport.csv            # 当 manifest.datasets.transport 为「存在」时必需
└── crowd_index.csv          # 当 manifest.datasets.crowd_index 为「存在」时必需
```

### 1.3 CSV 通用规则

| 规则 | 约定 | 违反时的结果 |
|---|---|---|
| 编码 | UTF-8 或 UTF-8-SIG（带 BOM 可识别） | `encoding_error` |
| 分隔与表头 | 逗号分隔，首行为 header，单元格去首尾空白 | — |
| 必需 header 列 | 各表列出的全部表头列均须在 CSV header 中（行内取值必填另看字段表） | 缺列 → `missing_header` |
| 多余列 | 忽略，不阻塞导入，记入 `warnings` | 产生 warning（不报错） |
| 空行 | 整行空白忽略，不计入数据行 | — |
| 行数 | 声明为「存在」的数据集必须有 ≥1 行有效数据（与「缺失 `missing:true`」语义严格区分） | 0 行 → `empty_dataset` |
| 城市一致性 | 所有行的 `city` 去空白后必须 **严格等于** `manifest.city`（不做「市」后缀模糊归一） | `city_mismatch` |
| 包内唯一性 | 各表按 `(名称, 城市)` 在包内唯一 | `duplicate_key` |
| 单行多错 | 同一行多个字段错误全部报告，不短路 | 逐条列入 `errors` |

---

## 2. `manifest.json` 字段规范

### 2.1 字段约束表

| 字段 | 必填 | 约束 |
|---|---|---|
| `schema_version` | ✅ | 必须等于 `"1.0"`（不匹配 → `invalid_metadata`） |
| `city` | ✅ | 非空字符串（去首尾空白后非空）；**规范城市名，不带「市」后缀**（如 `"成都"`，不是 `"成都市"`） |
| `datasets` | ✅ | JSON 对象，必须含三个固定键 `attractions` / `transport` / `crowd_index`（缺键 → `missing_metadata`） |
| `datasets.<ds>`（存在形态） | 二选一 | `{ "file": "...", "source": "...", "retrieved_at": "...", "notes": "..." }` |
| `datasets.<ds>`（缺失形态） | 二选一 | `{ "missing": true, "reason": "..." }` |

「存在」形态子字段：

| 子字段 | 必填 | 约束 |
|---|---|---|
| `file` | ✅ | 非空字符串；相对 pack 目录的文件名；**禁止路径穿越（`..`）与绝对路径**（违规 → `invalid_metadata`）；对应文件必须存在（不存在 → `missing_file`） |
| `source` | ✅ | 非空字符串，写明官方平台/数据集名称与获取方式（缺失或为空 → `invalid_metadata`） |
| `retrieved_at` | ✅ | `YYYY-MM-DD` 或 ISO 8601 日期时间（如 `2026-10-29` / `2026-10-29T12:00:00`）；非法格式 → `invalid_metadata`。**不得用导入当天/生成当天冒充**；无法确知原始下载时间时，在 `notes` 如实写明推断依据（如仓库提交日期） |
| `notes` | ❌ | 可选说明字符串：缺失细节、时间推断依据、源数据已知笔误说明等 |

「缺失」形态子字段：

| 子字段 | 必填 | 约束 |
|---|---|---|
| `missing` | ✅ | 必须为布尔值 `true` |
| `reason` | ✅ | 非空字符串，说明官方未公开或不合规不采集等具体原因（空 → `invalid_metadata`） |

**互斥规则**：同一数据集项同时出现「存在字段（`file`/`source`/`retrieved_at`）」与 `missing: true`，或两种形态都不满足（如既无 `file` 又无 `missing:true`）→ `invalid_metadata`。`missing` 的数据集不视为错误，导入时跳过并列入 `missing_datasets`。

### 2.2 完整 JSON 示例（成都示范包结构）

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

---

## 3. 数据集 CSV 字段与校验规则表

### 3.1 `attractions.csv`（目标表 `attractions`）

Header 必需列：`name,city,district,level,address,lon,lat,ticket_free,price_high,price_low`（header 十列均需出现；字段是否允许空值见「必填」列）。

| 列名 | 必填 | 类型与约束 | 目标库列（`attractions`） |
|---|---|---|---|
| `name` | ✅ | 非空字符串，长度 ≤ 100 | `name` |
| `city` | ✅ | 非空，== `manifest.city`（否则 `city_mismatch`） | `city` |
| `district` | ✅ | 非空，长度 ≤ 50 | `district` |
| `level` | ✅ | 枚举，∈ `{1A, 2A, 3A, 4A, 5A}`（否则 `invalid_enum`） | `level` |
| `address` | ❌ | 字符串，长度 ≤ 200 | `address` |
| `lon` | ❌ | 数值；必须与 `lat` **成对填写**（只填一个 → `missing_field`）；`lon ∈ [73, 135]`（越界 → `out_of_range`） | `lon`（REAL） |
| `lat` | ❌ | 数值；与 `lon` 成对；`lat ∈ [18, 54]`（中国范围，可检出经纬度颠倒：如成都经纬颠倒后 `lat`（原经度数值）超出 `[18,54]`） | `lat`（REAL） |
| `ticket_free` | ❌ | 空 / `0` / `1`（其他值 → `invalid_enum`；空入库为 NULL） | `ticket_free`（INTEGER） |
| `price_high` | ❌ | 数值 ≥ 0（负数 → `out_of_range`，非数值 → `invalid_type`） | `price_high`（REAL） |
| `price_low` | ❌ | 数值 ≥ 0 | `price_low`（REAL） |

- 包内唯一键：`(name, city)`。
- 导入附加说明：`context` 由导入器按既有口径生成（`"{name}，位于{city}市{district}，等级{level}，地址{address}"`）；`id` 自增不指定，`phone` / `postcode` / `embedding` 不由数据包写入。

### 3.2 `transport.csv`（目标表 `transport`）

Header 必需列：`attraction_name,city,district,level,metro,bus,highway,branch_road,airport,railway,town`（11 列）。

| 列名 | 必填 | 类型与约束 | 目标库列（`transport`） |
|---|---|---|---|
| `attraction_name` | ✅ | 非空字符串，长度 ≤ 100 | `attraction_name` |
| `city` | ✅ | 非空，== `manifest.city` | `city` |
| `district` | ❌（列在 header 必需） | 字符串，长度 ≤ 50 | `district` |
| `level` | ❌ | 若填写必须 ∈ `{1A, 2A, 3A, 4A, 5A}` | `level` |
| `metro` | ❌ | 文本，长度 ≤ 200 | `metro` |
| `bus` | ❌ | 文本，长度 ≤ 200 | `bus` |
| `highway` | ❌ | 文本，长度 ≤ 200 | `highway` |
| `branch_road` | ❌ | 文本，长度 ≤ 200 | `branch_road` |
| `airport` | ❌ | 文本，长度 ≤ 200 | `airport` |
| `railway` | ❌ | 文本，长度 ≤ 200 | `railway` |
| `town` | ❌ | 文本，长度 ≤ 200 | `town` |

- 包内唯一键：`(attraction_name, city)`。
- 引用完整性：`(attraction_name, city)` 必须能关联到景区——包内 `attractions` 存在该 `(name, city)`，**或**（导入时）目标库 `attractions` 已有同城该名称景区；否则报 `missing_reference`（纯文件校验阶段查包内，导入阶段补查目标库）。

### 3.3 `crowd_index.csv`（目标表 `crowd_index`）

Header 必需列：`name,city,saturation,ts`（4 列）。

| 列名 | 必填 | 类型与约束 | 目标库列（`crowd_index`） |
|---|---|---|---|
| `name` | ✅ | 非空字符串，长度 ≤ 100 | `name` |
| `city` | ✅ | 非空，== `manifest.city` | `city` |
| `saturation` | ✅ | 数值，`saturation ∈ [0, 100]`（越界 → `out_of_range`） | `saturation`（REAL） |
| `ts` | ✅ | ISO 8601 日期时间（如 `2026-10-25T10:00:00`）；`YYYY-MM-DD` 亦接受并自动补为 `T00:00:00` | `ts` |

- 包内唯一键：`(name, city)`。
- 引用完整性：同 3.2，`(name, city)` 必须引用包内或目标库同城景区，否则 `missing_reference`。

---

## 4. 错误码与 ValidationReport

### 4.1 固定 13 个错误码（ErrorCode 集合封闭）

| code | 触发场景 |
|---|---|
| `missing_file` | pack 目录不存在、`manifest.json` 不存在、或 `dataset.file` 声明的 CSV 文件不存在 |
| `missing_metadata` | `manifest.json` 缺 `schema_version` / `city` / `datasets` 顶层必需字段，或 `datasets` 缺 `attractions` / `transport` / `crowd_index` 某数据集键（即 `datasets.<key>` 顶层必需键） |
| `invalid_metadata` | `schema_version` 非 `"1.0"`、`city` 为空、`file` 为空或含路径穿越/绝对路径、`retrieved_at` 格式非法、`missing:true` 与存在字段混用或两种形态都缺、`missing` 非 `true`、`reason` 为空、`source` 为空等元数据值非法 |
| `encoding_error` | CSV 无法按 UTF-8 / UTF-8-SIG 解码 |
| `missing_header` | CSV header 缺少该表规定的必需列 |
| `empty_dataset` | 声明为「存在」的数据集解析后有效数据行为 0 行 |
| `missing_field` | 行内必填字段为空（如 `name`/`district` 空）、坐标 `lon`/`lat` 只填一个 |
| `invalid_type` | 数值（`lon`/`lat`/`price_*`/`saturation`）解析失败，或日期时间 `ts` 无法解析 |
| `invalid_enum` | `level` 不在 `{1A,2A,3A,4A,5A}`、`ticket_free` 非 `""`/`0`/`1` |
| `out_of_range` | 数值超出允许范围（经纬度超中国范围、票价 < 0、`saturation` 超 `[0,100]`），或字符串长度超上限（如 `name` > 100、`district` > 50、`address`/交通文本 > 200） |
| `city_mismatch` | CSV 行的 `city` ≠ `manifest.city` |
| `duplicate_key` | 包内同一表出现重复的 `(名称, 城市)` 键 |
| `missing_reference` | `transport` / `crowd_index` 的 `(名称, 城市)` 在包内及（导入阶段补查的）目标库同城 `attractions` 中均无对应景区 |

### 4.2 ValidationReport 结构

校验入口：`app.services.city_pack.validate_pack(pack_dir) -> dict`。

| 字段 | 类型 | 含义 |
|---|---|---|
| `ok` | bool | `ok ⇔ errors 为空` |
| `city` | str \| null | `manifest.city`（manifest 不可读时为 `null`） |
| `schema_version` | str \| null | `manifest.schema_version`（不可读时为 `null`） |
| `datasets` | object | 固定含 `attractions` / `transport` / `crowd_index` 三键；每项含 `status ∈ {"present","missing","invalid"}`；`present` 时附 `rows`/`source`/`retrieved_at`，`missing` 时附 `reason` |
| `errors` | list[ValidationError] | 校验错误列表（按 datasets 顺序 + 行号升序稳定排序） |
| `warnings` | list[ValidationError] | 非阻塞告警（如多余列被忽略），不影响 `ok` |

### 4.3 ValidationError 结构

| 字段 | 类型 | 含义 |
|---|---|---|
| `dataset` | str | ∈ `{"manifest", "attractions", "transport", "crowd_index"}` |
| `file` | str | 相对 pack 目录的文件名（manifest 级错误为 `"manifest.json"`） |
| `row` | int? | **CSV 物理行号**：header 为第 1 行（`header=1`），首数据行为 `row=2`；manifest 级错误可省略/为 `null` |
| `field` | str? | 列名或 JSON 路径（如 `"level"`、`"datasets.transport.reason"`） |
| `code` | str | 上述 13 个 ErrorCode 之一 |
| `message` | str | 可读中文错误说明 |

报告 JSON 示例：

```json
{
  "ok": false,
  "city": "成都",
  "schema_version": "1.0",
  "datasets": {
    "attractions": { "status": "present", "rows": 103, "source": "四川省文化和旅游厅 A 级景区名录", "retrieved_at": "2026-10-29" },
    "transport": { "status": "missing", "reason": "官方未公开" },
    "crowd_index": { "status": "missing", "reason": "官方未公开" }
  },
  "errors": [
    { "dataset": "attractions", "file": "attractions.csv", "row": 12, "field": "level", "code": "invalid_enum", "message": "level 必须为 1A..5A" }
  ],
  "warnings": []
}
```

### 4.4 校验的纯文件级保证

- `validate_pack` **只读文件**：不打开任何数据库、不联网、不调用任何真实 LLM/模型、不修改输入文件。
- 校验失败零写入；即使校验通过，`validate_pack` 本身也绝不触碰数据库。
- 单行内多个可判定的错误**全部报告（不短路）**，方便一次性修完数据。

---

## 5. 导入语义与多城市隔离

### 5.1 `import_pack` 导入契约

入口：`app.services.city_pack.import_pack(pack_dir, conn=None) -> dict`，返回 `ImportSummary`：

```json
{
  "ok": true,
  "city": "成都",
  "counts": {
    "attractions": { "inserted": 103, "updated": 0, "unchanged": 0 },
    "transport": { "inserted": 0, "updated": 0, "unchanged": 0 },
    "crowd_index": { "inserted": 0, "updated": 0, "unchanged": 0 }
  },
  "missing_datasets": ["transport", "crowd_index"],
  "errors": []
}
```

- `ImportSummary` 字段：`ok` / `city` / `counts`（三键齐全，每键含 `{inserted, updated, unchanged}`，missing 数据集三项全 0）/ `missing_datasets`（如 `["transport", "crowd_index"]`，`⊆ {attractions, transport, crowd_index}`）/ `errors`（`ok=false` 时非空，`ok ⇔ errors 为空` 口径在导入摘要中体现为失败必有错误说明）。

导入规则：

1. **校验先行**：内部先调 `validate_pack`；存在非 `missing_reference` 的校验错误时，`import_pack` 直接返回失败（`ok=False`，`errors` 同 ValidationReport）且**不打开库**；若仅剩 `missing_reference`，进入事务按包内 + 目标库 `attractions` 补查后再决定。
2. **单事务原子 upsert**：校验通过后按 `attractions → transport → crowd_index` 顺序在**单个事务**内写入：
   - `attractions`：按 `(name, city)` 查找；存在则更新 `level/district/address/context` 以及包内实际提供的字段——**包内未提供 `lon/lat`（无坐标）时保留库内已有坐标**，`ticket_free` / `price_high` / `price_low` **空单元格保留库内原值**；不存在则 `INSERT`（`id` 自增）。
   - `transport`：按 `(attraction_name, city)` upsert；已存在记录仅更新包内提供的非空文本字段，**空单元格视为「不提供」保留原值**；不存在则插入。
   - `crowd_index`：按 `(name, city)` upsert，存在则更新 `saturation/ts`，不存在则插入。
3. **引用补查**：`transport`/`crowd_index` 的 `(名称, 城市)` 若不在包内 `attractions` 中，则查目标库同城 `attractions`；仍无对应景区 → 记 `missing_reference` 并中止。
4. **失败整体回滚**：任何错误（含导入期 `missing_reference`、SQLite 约束错误）→ **整事务回滚、零部分写入**，返回 `ok=false` + 非空 `errors`。
5. **幂等**：同一数据包重复导入，第二次所有行均为 `unchanged`（字段无变化），不产生新增/重复行，也不覆盖已补坐标。
6. **缺失数据集**：`missing:true` 的数据集跳过写入并列入 `missing_datasets`，不视为错误。
7. **缓存刷新**：事务提交成功后调用 `cities.invalidate()`，使同进程城市注册表缓存立即失效并看到新城市。
8. 导入不写 `events`，不碰 `users` / `sessions` / `teams` / `agents` 等任何用户数据表；不新增数据库唯一索引约束（唯一性由导入器按 `(名称, 城市)` 查重保证）。

### 5.2 多城市隔离与 `resolve_city`

- **三表关联**：一律按 `(名称, 城市)` 关联与过滤——`recommend.py`（`load_candidates` 按 `city` 过滤，`LEFT JOIN ... ON name/attraction_name AND city`）、`itinerary_flow.py`（`build_candidates` 按 `city` 过滤 attractions/transport）、`agent_facts.py`（`WHERE city=?`）既有行为保持不变，由回归测试锁定。
- **城市注册表派生**：城市列表、区名与景区计数继续由 `app/services/cities.py::list_cities()` 从 `attractions.city` / `attractions.district` 派生（`GROUP BY city` 等），**不维护第二份城市配置表**。老库无 `city` 列时的既有单城市回退（`DEFAULT_CITY`）与 `db.py` 幂等迁移行为不变。
- **`resolve_city(dest)` 匹配顺序**（严格按序，前一步命中即返回）：
  1. **城市名完全匹配**：`dest` 完全等于某城市名 → 返回该城市；
  2. **城市名包含**：城市名出现在 `dest` 文本中（长的优先匹配）→ 返回该城市（因此「去北京朝阳区」在此步命中「北京」）；
  3. **区名匹配**：收集区名或其去后缀简称命中的所有城市；**仅当命中唯一城市时才返回该城市；多城同名区或同名简称命中多个城市时返回 `None`（歧义不猜）**；
  4. **别名匹配**：查 `CITY_ALIASES` 别名表 → 命中返回对应城市，否则 `None`。

### 5.3 公开契约零变化

- **不新增任何 HTTP 端点/路由**，不修改 `app/main.py`；导入只走离线服务函数与 CLI。
- 不修改 `POST /api/chat` 请求/响应字段及 004/005 全部对话/画像/工具白名单/数据边界不变量；`tests/baseline/openapi-baseline.json` 保持不变，`test_openapi_contract.py` 原样通过。
- 7 个前端入口（`index` / `chat` / `me` / `login` / `console` / `console-denied` / `admin`）与 `assets/` 零改动，`test_frontend_contract.py` 与 `node --test web/tests/walks.test.js` 原样通过。

---

## 6. 合规与离线边界

- **来源合规**：数据只来自官方开放数据平台、文旅部门公开名录等合规渠道；每个存在的数据集必须在 `manifest.json` 中如实记录 `source` 与 `retrieved_at`。
- **明确禁止**：不采集媒体平台内容、不使用逆向 MCP、不引入来源不明或许可证受限的数据（如第三方转载的景区交通/人流数据）。
- **诚实不编造**：不编造缺失的交通、人流、坐标或票价数据；缺失类数据集必须显式写 `{ "missing": true, "reason": "..." }`，禁止用「存在但填 0 行」冒充缺失（后者报 `empty_dataset`）。官方名录中的字段原样保留，源数据个别笔误在 `notes` 说明而非擅自篡改。
- **默认全离线**：校验、导入、测试全部默认**零网络、零真实 LLM、零真实 `data/wtt.db` 读写**（测试通过 `tests/conftest.py` 临时库或注入 `conn` 隔离）。运行前后仓库 `data/wtt.db` 应不存在或字节不变。
- **联网补坐标需单独审批**：通过高德地理编码等外部服务补全坐标涉及 API Key、配额与网络访问，**属于单独审批范围**，不在本规范默认流程内，也不随校验/导入自动触发。

---

## 7. 示范城市成都摘要（规范对照预告）

- **数据包位置**：`data/city-packs/chengdu/`（`manifest.json` + `attractions.csv`）。
- **数据规模与来源**：`attractions.csv` 共 **103 行**官方 A 级景区名录，源自仓库内 `data/raw/chengdu_attractions.csv`（四川省文化和旅游厅 A 级景区名录，随仓库提交 `1b4f9ab`）。转换时仅将 `city` 列由「成都市」显式规范为「成都」，保留 `name` / `district` / `level` / `address`，不填名录中本就没有的坐标与票价。
- **`retrieved_at` 口径**：记录为 `"2026-10-29"`（对应仓库提交日期），并在 `notes` 中注明「原始下载时间未记录，取仓库提交日期」——绝不使用执行导入当天的日期冒充获取时间。
- **缺失类声明**：`transport` 与 `crowd_index` 在成都官方开放平台未公开对应数据集，按规范声明 `missing: true` + `reason`，不采集第三方转载源、不编造数据。
- **完整接入指南**：接入与示范城市核验步骤详见本文第 9 节。

---

## 8. CLI 使用方式

命令模块：`app/scripts/import_city_pack.py`（薄 CLI，只解析参数、调用服务层、打印结果与退出码）。

### 8.1 仅校验（`--check-only`，推荐先跑）

```powershell
python -m app.scripts.import_city_pack --pack data/city-packs/chengdu --check-only
```

- `--pack <dir>` 必填，指向数据包目录。
- `--check-only` 只运行 `validate_pack`，打印数据集摘要（status/rows/source/retrieved_at 或 reason）与逐条 `errors`；`warnings` 仅包含在 `validate_pack` 返回值中，CLI 当前不打印 warnings。**绝不打开或写入数据库**，可安全在任何环境离线执行。

### 8.2 正式导入（不带 `--check-only`）

```powershell
python -m app.scripts.import_city_pack --pack data/city-packs/chengdu
```

- 默认模式：先跑 `validate_pack`，通过后通过 `app.core.db.connect()` 连接本地数据库执行单事务 `import_pack`，打印 `ImportSummary`（各数据集 `inserted` / `updated` / `unchanged` 计数与 `missing_datasets`）或失败原因。

### 8.3 退出码约定

| 退出码 | 含义 |
|---|---|
| `0` | 成功：`--check-only` 模式校验通过；或默认模式校验通过且导入事务提交成功 |
| `1` | 失败：校验失败（`validate_pack` 返回 `ok=false`）或导入失败（引用缺失/事务回滚等）；终端逐条打印错误（含文件、行号、字段、错误码与中文说明） |

CLI 运行过程不打印任何密钥、不发起网络请求、不调用模型。

---

## 9. 新城市接入与示范城市核验指南

本节即第 7 节预告的完整接入与核验指南（D09 补充），不改前文规范约束；校验、导入与核验全程默认离线执行。

### 9.1 新城市接入 4 步

1. **建包与编写元数据**：按第 1–3 节规范创建 `data/city-packs/<slug>/` 目录（`<slug>` 为小写英文/拼音标识），放置 `manifest.json` 及声明为「存在」的 CSV（如 `attractions.csv`、`transport.csv`、`crowd_index.csv`）。
   - `manifest.city` 与各 CSV 行的 `city` 统一写**不带「市」后缀的规范城市名**（如 `成都`，不是 `成都市`），二者严格相等（否则报 `city_mismatch`）。
   - `retrieved_at` 写真实获取日期（`YYYY-MM-DD` 或 ISO 8601）；若只能推断（如取自仓库提交日期），在 `notes` 中如实写明推断依据，不得用导入当天日期冒充。
   - 官方未公开的数据集写 `{ "missing": true, "reason": "..." }`，不要造空 CSV（0 行会报 `empty_dataset`）；若提供 `transport` / `crowd_index`，确保 `(名称, city)` 能关联到景区，避免 `missing_reference`。
2. **本地只校验、不碰库**（零数据库读写、零网络，推荐在仓库根目录先跑）：

   ```powershell
   python -m app.scripts.import_city_pack --pack data/city-packs/<slug> --check-only
   ```

   终端输出 `ok=True/False`、各数据集 `status`（`present` 含行数、`missing` 含原因）及逐条错误的 `dataset/file/row/field/code/message`（对应第 4 节 13 个错误码，ErrorCode 集合封闭不变）。
3. **正式导入（人工显式执行）**：确认 `--check-only` 通过后，由人工显式运行（写入本地数据库，演示或测试请先用临时库/备份库，勿在 CI 默认流程直接跑真实 `data/wtt.db`）：

   ```powershell
   python -m app.scripts.import_city_pack --pack data/city-packs/<slug>
   ```

4. **检查退出码**：退出码 **`0` = 成功**（校验通过或导入事务提交成功），**`1` = 失败**（校验失败或导入失败/回滚，详见第 8.3 节）。失败时库内零部分写入，按打印的错误码与行号修复后重跑即可。

### 9.2 接入后核验清单（全部离线 / 本地可查）

> 核验应在临时库（如 `tests/conftest.py` fixture）或注入 `conn` 的隔离环境进行；同进程内若先查询过城市列表再导入，导入器已调用 `cities.invalidate()` 刷新缓存（手工改库后需自行调用 `cities.invalidate()`）。

- [ ] **城市注册表可见且规模一致**：`app.services.cities.city_names()` 包含该规范城市名；`cities.list_cities()` 中该城市项的 `count` 等于包内 `attractions.csv` 有效行数，`districts` 集合与 CSV `district` 列去重集合一致（源数据笔误值也会原样出现在 `districts` 中，见 9.3）。
- [ ] **支持与解析正确**：`cities.is_supported(<城市名>)` 为 `True`；`cities.resolve_city(<城市名>)` 与 `cities.resolve_city("去<城市名>游玩")` 返回该城市；唯一区名可被 `resolve_city` 识别，而**多城同名区或同简称歧义返回 `None`**（不猜首命中，如两城均有「朝阳区」时 `resolve_city("朝阳区") is None`，但带城市名的「北京朝阳区」可命中北京）。
- [ ] **推荐与行程只回本城数据**：`recommend.load_candidates(city=<城市名>)` 与 `itinerary_flow.build_candidates(profile, city=<城市名>)`（或 `profile` 中 `destination` 为该城市）返回的候选全部属于本城；跨城同名景点（如两城都有「人民公园」）的交通/人流按 `(名称, city)` 关联、不互串。
- [ ] **缺失数据集如实留空**：`ImportSummary.missing_datasets` 列出 manifest 中声明 `missing: true` 的数据集，`counts` 中对应项 `inserted/updated/unchanged` 全为 `0`，目标表不为该城写入编造行，推荐与行程按既有降级正常运行不报错。
- [ ] **重复导入幂等与保坐标**：对同一数据包再次执行导入或 `import_pack`，第二次 `inserted=0`、所有已有行均为 `unchanged`，库内无重复 `(名称, city)` 行；包内 `lon/lat` 留空时不覆盖库内已补坐标。
- [ ] **失败原子性（可选负向核验）**：在包副本中制造引用缺失（如 `transport` 指向不存在的景区，触发 `missing_reference`）或其他导入错误，确认返回/打印 `ok=false`（退出码 `1`）且目标库整体回滚、与导入前一致。

### 9.3 示范城市成都的事实说明与 5 项已知局限

**基本事实**：示范包位于 `data/city-packs/chengdu/`（`manifest.json` + `attractions.csv`），`city` 为 `"成都"`；`attractions.csv` 共 **103 行**景区记录（103 个景区），来自**四川省文化和旅游厅 A 级景区名录**，仓库源文件为 `data/raw/chengdu_attractions.csv`（提交 `1b4f9ab`）。转换时仅将 `city` 列由「成都市」规范为「成都」，其余字段忠实于官方源。以下 5 项为已知局限（属数据缺口或源特征，非导入缺陷）：

1. **名录范围与字段有限（103 行景区，无票价）**：数据规模固定为官方名录的 103 行 A 级景区，不含非 A 级景点；名录未提供票价，包内 `ticket_free` / `price_high` / `price_low` 留空（入库为 NULL 或保留库内已有值），不编造票价。
2. **`retrieved_at` 为仓库提交日期而非原始下载时间**：manifest 中 `retrieved_at: 2026-10-29`（`2026-10-29`）对应源文件随仓库提交的日期（commit `1b4f9ab`），**原始下载时间未记录**；这一点已在 manifest `notes` 中明确说明，可追溯至具体提交，但未冒充精确下载时刻。
3. **交通与人流数据集缺失（`missing` 降级）**：`transport`（交通）与 `crowd_index`（人流/饱和指数）在成都市官方开放平台未公开，第三方转载源不合规不予采集；manifest 以 `{ "missing": true, "reason": "..." }` 如实标注（FR-007）。导入后 `transport` 与 `crowd_index` 两张表中**成都不写入新行**（摘要 `missing_datasets` 包含二者），推荐与行程按**既有缺失交通/人流降级逻辑**（如按等级等可用维度排序）运行。
4. **无经纬度坐标（坐标降级）**：官方名录不含经纬度，包内 `lon/lat` 留空；**不联网补高德坐标**（联网地理编码涉及 API Key、配额与外部服务，需单独审批）。因此依赖坐标的距离计算/排序或地图展示按**既有缺失坐标行为降级**；若库内同名同城景区已有坐标，导入保留原坐标不覆盖。
5. **源行政区字段个别笔误原样保留（如 `江堰市`）**：源名录中存在个别行政区字段笔误，例如 `江堰市`（对应规范区划应为都江堰相关表述，且名录中同时存在规范的 `都江堰市`）、`浦江县` 等。**按官方源数据原样保留、不擅自修改**，原因是保证与官方源文件逐条可追溯、避免无依据篡改官方记录而破坏审计一致性；本节作说明。核验时 `districts` 包含 `江堰市` 等原样值属预期现象；`resolve_city` 对这类带「市」尾缀的区名做去后缀简称匹配时行为可能与规范区名不同，接入方须知悉此源数据特征。

### 9.4 合规与离线边界

- **来源合规（FR-012）**：数据来源严格限于官方开放数据平台、文旅部门公开名录等合规渠道，并在 manifest 中记录 `source` 与 `retrieved_at`。**不采集小红书、携程、虎扑等媒体/点评平台的爬虫内容，不接逆向 MCP，不使用来源不明或许可证受限的数据**。
- **诚实不编造**：缺失的交通、人流、坐标、票价等一律留空或声明 `missing: true` + `reason`，绝不编造数值或用「存在但 0 行」冒充缺失；源数据个别笔误原样保留并注释说明，不暗改。
- **默认全离线、隔离真实库**：校验（含 `--check-only`）、自动化测试与核验默认**零网络、零真实 LLM、零真实 `data/wtt.db` 读写**。测试使用 `tests/conftest.py` 临时库 fixture 或向 `import_pack(pack_dir, conn=...)` 注入临时连接；运行前后仓库 `data/wtt.db` 应不存在或字节不变。任何联网补坐标、外部抓取或真实库写入操作均须人工显式发起并另行审批，不随默认接入/测试流程自动触发。
