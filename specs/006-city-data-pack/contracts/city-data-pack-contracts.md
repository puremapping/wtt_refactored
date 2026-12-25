# Contracts: 城市官方数据包标准与示范城市接入

**Feature**: `specs/006-city-data-pack/` | **Date**: 2026-12-25

本文件冻结 006 的数据包格式、校验/导入接口、公开契约边界与隔离契约。它们是对既有系统（004/005 契约、`/api/chat`、OpenAPI baseline、7 入口前端契约）的**零修改增量**：**不新增 HTTP 路由、不修改 `/api/chat` 与任何既有端点、不改 OpenAPI baseline 与前端入口**。所有能力默认离线、零真实 LLM/网络/`data/wtt.db`。

---

## C1. 数据包目录与 manifest 契约

```text
data/city-packs/<slug>/
├── manifest.json
├── attractions.csv     # 当 manifest.datasets.attractions 存在
├── transport.csv       # 当 manifest.datasets.transport 存在
└── crowd_index.csv     # 当 manifest.datasets.crowd_index 存在
```

`manifest.json`：

```json
{
  "schema_version": "1.0",
  "city": "成都",
  "datasets": {
    "attractions": { "file": "attractions.csv", "source": "...", "retrieved_at": "2026-10-29", "notes": "..." },
    "transport":   { "missing": true, "reason": "..." },
    "crowd_index": { "missing": true, "reason": "..." }
  }
}
```

- `schema_version` 必须 `"1.0"`；`city` 非空（规范城市名，不带「市」后缀）；`datasets` 必须含且仅依赖三个固定键 `attractions` / `transport` / `crowd_index`。
- 每个数据集项二选一：
  - **存在**：`file`（相对 pack 目录的文件名，非空、无 `..`/绝对路径、文件存在）、`source`（非空，官方平台/数据集与获取方式）、`retrieved_at`（`YYYY-MM-DD` 或 ISO 8601 日期时间）；可选 `notes`。
  - **缺失**：`missing: true` + `reason` 非空。
- 违反任一 → 校验 `ok=false`，`errors` 含 `missing_metadata`/`invalid_metadata`/`missing_file`，**零写入**。
- `retrieved_at` 不得用导入日/生成日冒充；无法确知原始时间时在 `notes` 如实说明推断依据（如仓库提交日期）。

---

## C2. 数据集 CSV 契约

通用：UTF-8/UTF-8-SIG、逗号分隔、首行 header、空行忽略、单元格去首尾空白；必需列必须齐全（缺列 → `missing_header`）；多余列忽略并记 `warning`；存在的数据集 0 行 → `empty_dataset`；所有行 `city` 必须等于 `manifest.city`（`city_mismatch`）；`(名称, 城市)` 包内唯一（`duplicate_key`）；同一行多个字段错误全部报告（不短路）。

### C2.1 `attractions.csv`

必需 header 列：`name,city,district,level,address,lon,lat,ticket_free,price_high,price_low`

| 列 | 必填 | 约束 |
|---|---|---|
| `name` | ✅ | 非空，≤100 字 |
| `city` | ✅ | == manifest.city |
| `district` | ✅ | 非空，≤50 字 |
| `level` | ✅ | ∈ `{1A,2A,3A,4A,5A}` |
| `address` | ❌ | ≤200 字 |
| `lon` / `lat` | ❌ | 数值且成对（只填一个 → `missing_field`）；`lon∈[73,135]`、`lat∈[18,54]`（中国范围，越界/经纬度颠倒 → `out_of_range`） |
| `ticket_free` | ❌ | 空 / `0` / `1` |
| `price_high` / `price_low` | ❌ | 数值 ≥ 0 |

### C2.2 `transport.csv`

必需 header 列：`attraction_name,city,district,level,metro,bus,highway,branch_road,airport,railway,town`

- `attraction_name` 非空 ≤100；`city` == manifest.city；`district` ≤50；`level` 若填 ∈ `{1A..5A}`；其余文本列 ≤200。
- 唯一键 `(attraction_name, city)`；引用完整性：该 `(名称, 城市)` 必须能在包内 `attractions` 或（导入时）目标库 `attractions` 中找到同城景区，否则 `missing_reference`。

### C2.3 `crowd_index.csv`

必需 header 列：`name,city,saturation,ts`

- `name` 非空 ≤100；`city` == manifest.city；`saturation` 数值 `∈[0,100]`；`ts` ISO 8601 日期时间（`YYYY-MM-DD` 接受并补 `T00:00:00`）。
- 唯一键 `(name, city)`；引用完整性同 C2.2。

### C2.4 行 → 数据库列映射

| CSV | 目标表 | upsert 键 | 说明 |
|---|---|---|---|
| `attractions.csv` | `attractions` | `(name, city)` | `id` 自增（不指定）；`context` 按既有口径生成；`phone/postcode/embedding` 不写；包内无 `lon/lat` 时**保留**库内已有坐标；`ticket_free/price_*` 空单元格保留库内原值 |
| `transport.csv` | `transport` | `(attraction_name, city)` | 空单元格保留库内原值；不存在则插入 |
| `crowd_index.csv` | `crowd_index` | `(name, city)` | 存在则更新 `saturation/ts`；不存在则插入 |

---

## C3. ValidationReport 契约（`validate_pack`）

- 函数：`app.services.city_pack.validate_pack(pack_dir) -> dict`（纯文件读取；**不打开 DB、不联网、不调用模型、不修改输入**）。
- 结构：

```json
{
  "ok": false,
  "city": "成都",
  "schema_version": "1.0",
  "datasets": {
    "attractions": { "status": "present", "rows": 103, "source": "...", "retrieved_at": "2026-10-29" },
    "transport":   { "status": "missing", "reason": "..." },
    "crowd_index": { "status": "missing", "reason": "..." }
  },
  "errors": [
    { "dataset": "attractions", "file": "attractions.csv", "row": 12, "field": "level", "code": "invalid_enum", "message": "..." }
  ],
  "warnings": []
}
```

- `ok ⇔ errors 为空`；`datasets` 三个键齐全，`status ∈ {"present","missing","invalid"}`。
- `ValidationError`：`dataset ∈ {manifest,attractions,transport,crowd_index}`、`file`（manifest 为 `"manifest.json"`）、`row`（CSV 物理行号，header=1、数据行从 2 起，manifest 级错误可省略）、`field`（列名或 JSON 路径）、`code`、`message`（可读中文）。
- **ErrorCode 固定集合**：`missing_file`、`missing_metadata`、`invalid_metadata`、`encoding_error`、`missing_header`、`empty_dataset`、`missing_field`、`invalid_type`、`invalid_enum`、`out_of_range`、`city_mismatch`、`duplicate_key`、`missing_reference`。
- 校验失败/通过均不触碰任何数据库（零写入）；输入文件不被修改。

---

## C4. ImportSummary 与导入契约（`import_pack`）

- 函数：`app.services.city_pack.import_pack(pack_dir, conn=None) -> dict`；返回 `ImportSummary`：

```json
{
  "ok": true,
  "city": "成都",
  "counts": {
    "attractions": { "inserted": 103, "updated": 0, "unchanged": 0 },
    "transport":   { "inserted": 0, "updated": 0, "unchanged": 0 },
    "crowd_index": { "inserted": 0, "updated": 0, "unchanged": 0 }
  },
  "missing_datasets": ["transport", "crowd_index"],
  "errors": []
}
```

- **校验先行**：内部先调 `validate_pack`；`ok=false` → 直接返回失败（`errors` 同 ValidationReport），**不打开/不写库**。
- **单事务原子**：所有数据集写入在一个事务内；任何错误（含导入期 `missing_reference`、SQLite 约束错误）→ **整事务回滚、零部分写入**，`ok=false` + `errors` 非空。
- **幂等**：重复导入同一包 → 全部行 `unchanged`（或字段无变化），不产生重复行；已存在坐标不被无坐标的包覆盖；空单元格不覆盖已有非空值。
- **缺失类**：`missing:true` 的数据集跳过并列入 `missing_datasets`，不视为错误。
- **缓存**：成功后调用 `cities.invalidate()`（同进程内城市注册表立即反映新城市）。
- 错误码沿用 C3 集合；导入期新增错误用 `missing_reference`（引用目标库景区失败）。

### C4.1 CLI 契约（`app/scripts/import_city_pack.py`）

```text
python -m app.scripts.import_city_pack --pack data/city-packs/chengdu [--check-only]
```

- `--pack <dir>` 必填；`--check-only` 只跑 `validate_pack` 打印摘要/错误、不写库。
- 默认模式：校验通过 → 通过 `app.core.db.connect()` 导入 → 打印 ImportSummary（inserted/updated/unchanged、missing_datasets）。
- 退出码：`0` 成功；`1` 校验失败或导入失败（打印逐条错误）。不打印密钥、不联网、不调用模型。

---

## C5. 公开契约零变化

- **无新增 HTTP 路由**、不改 `app/main.py`；`tests/baseline/openapi-baseline.json` 不变；`test_openapi_contract.py` 原样通过。
- `POST /api/chat` 请求/响应字段、两次模型调用、画像先合并再回复、工具白名单、数据边界硬拦、`user_id`/`team_id` 隔离、匿名内存 TTL 等既有不变量**零改动**（004/005 契约继续成立）。
- 7 个前端入口（`index/chat/me/login/console/console-denied/admin`）与 `assets/` 不变；无前端源码改动；`test_frontend_contract.py`、`node --test web/tests/walks.test.js` 原样通过。
- 既有 `import_data.py`/`import_chengdu.py` 不删不改（新接入走统一数据包通道）。

---

## C6. 城市注册表与隔离契约

- **派生**：城市列表、区名、景区计数继续由 `app/services/cities.py` 从 `attractions.city`/`district` 派生；导入后 `cities.invalidate()`；不新增城市配置表。
- **`resolve_city` 匹配顺序**：① 完全等于城市名 → ② 城市名包含（长的优先）→ ③ 区名匹配（**唯一城市才返回；多城同名区/同名简称命中多城 → `None`**）→ ④ 别名。
- **三表关联**：`(名称, 城市)`；`recommend.py`（`load_candidates` 按 city 过滤 + `(名称, 城市)` join）、`itinerary_flow.py`（`build_candidates` 按 city 过滤 attractions/transport）、`agent_facts.py`（`WHERE city=?`）行为不变，以回归测试锁定。
- **向后兼容**：老库无 `city` 列时 `cities.py` 的单城市回退（`DEFAULT_CITY`）与 `db.py` 幂等迁移行为不变。
- 导入/校验不写 `events`、不碰 `users`/`sessions`/`teams`/`agents` 等表，不产生任何用户数据。

---

## C7. 离线与合规契约

- 校验、导入、全部新增测试：**零真实 LLM、零网络、零真实 `data/wtt.db` 读写**（测试用 `tests/conftest.py` 临时/内存库或注入连接）；运行前后仓库 `data/wtt.db` 不存在或字节不变。
- 数据来源仅官方开放数据/公开名录等合规渠道并在 manifest 记录 `source`/`retrieved_at`；不包含媒体平台爬虫、逆向 MCP、来源不明/许可证受限数据。
- 缺失数据集如实 `missing + reason`；不编造数据、不联网补坐标/抓取（联网地理编码属单独审批范围，不在本期）。
- 不引入新第三方依赖；`wtt_core/` 不改；不新增数据库表/迁移/索引约束。
