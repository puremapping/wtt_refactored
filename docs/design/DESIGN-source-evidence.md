# 多源证据模型与交叉验证规范（Source Evidence & Cross-Check Standard）

**状态**：规范已冻结（对齐 `specs/007-source-evidence/` 契约 K1–K7、`data-model.md` §1–§7、`research.md` R1–R6 与决策 `D-011`） | **日期**：2026-12-25

本文面向**证据批次制作者、导入/查询服务实现者与前端维护者**，定义多源证据的字段值域、硬校验规则、13 个封闭错误码、单表存储与原子 upsert 语义、确定性交叉验证与来源引用模型、只读查询 API、侧栏「来源与交叉验证」面板、模型喂料与离线 CLI。所有字段名、错误码与 JSON 键以 `specs/007-source-evidence/data-model.md` 与 `contracts/evidence-contracts.md` 为唯一权威。

---

## 1. 定位与合规边界

### 1.1 G2 #2 定位：单条结论级证据

- 本特性是全局主线 **G2 的第 2 个特性（G2 #2）**：多源证据模型与交叉验证展示，接在 006「城市官方数据包标准与示范城市接入」之后。
- **与 006 的层次区别**：006 数据包 manifest 中的 `source` / `retrieved_at` 是**数据集级（整个 CSV/数据包）**的来源标注；007 是**单条信息/结论级**的证据——每条「是否免费、几 A 等级、人多不多、交通方不方便、体验好不好」都独立记录来源名称、证据时间及其口径、链接或出处说明、客观/主观类型与可信度。006 的数据包格式本期**不改动**（把官方名录转为客观证据仅属可选便利集成，非必须）。
- **解决的核心问题**：用户看到推荐或回答中的事实结论时，能查到「谁说的、什么时候说的、依据什么口径、是不是演示数据」，并在不同来源说法不一致时同时看到冲突双方，而不是被静默二选一。

### 1.2 合规与范围硬边界

- **来源仅限人工导入与显式演示数据**：官方开放数据人工摘录、公开合规出处人工整理（`source_kind` 为 `official`/`manual`，`is_demo=false`），或明确标注的演示样本（`source_kind="demo"`、`is_demo=true`）。
- **不采媒体平台、不碰反爬、不接逆向 MCP**：不写小红书、携程、虎扑、大众点评、马蜂窝、抖音等爬虫，不接许可证受限或无许可的社区逆向 MCP，不抓取平台 UGC 原文，不引入任何第三方新依赖。
- **演示数据与真实来源严格区分**：`is_demo` 必须是严格 JSON 布尔且与 `source_kind == "demo"` 强一致；演示数据只用于离线验证模型与界面，前端必须带「演示」徽章、`demo_only` 组带额外提示，模型喂料带「演示」字样，绝不冒充真实平台评价或官方来源。`demo://` 链接仅作演示标识，前端不渲染为可点击链接。
- **可信度为静态标签，不做 G2 #3 自学习**：`credibility`（`high`/`medium`/`low`）是显式静态元数据，仅供展示与参考；不做点赞/采纳/反馈改变信源权重、不做防茧房探索或黑箱权重自学习（那是后续 G2 #3），也**不自动接入 M3 推荐打分公式或 M4 行程排序**。
- **不用 LLM 自动抽证据入库**：证据写入前全部经过代码级确定性硬校验，不让 LLM 从网页/笔记自动批量抽取后直接入库；模型只在给定证据范围内表达。
- **契约最小 additive、核心不变量不动**：`/api/chat`（含 9 字段）、`/api/recommend`、`/api/itinerary` 的请求/响应 schema 零变化；004 引导策略/模拟门禁、005 画像纠正语义不改；OpenAPI baseline **仅 additive 新增 `/api/evidence`** 一条路径；前端 **7 个入口 HTML 文件名与 `assets/` 不变**；不做 G3 长期记忆/机构路由授权、不做 G4 生成式 UI 卡片引擎（不引 React/Vue、不让模型直吐 HTML）。
- **默认离线与真实库隔离**：测试与验收默认零真实 LLM、零网络、零媒体平台访问、绝不读写仓库真实 `data/wtt.db`（`tests/conftest.py` 的 autouse fixture 把 `DB_PATH` 重定向到临时路径，`tmp_db` fixture 在临时库上执行 `init_db()` 自动建好新表并清理 `cities` 缓存）。

---

## 2. 事实维度与值域表

### 2.1 5 个 `dimension` 与合法 `value` 码

模块常量 `DIMENSIONS` 为有序 dict（`dimension_code -> {"label": 中文标签, "values": {value_code: 中文标签}}`）。`dimension` 只允许下表 5 个码；`value` 必须属于对应维度的 `values` 键，跨维度误用（如 `ticket_free` 传 `"4A"`）报 `invalid_enum`。

| `dimension` 码 | 中文标签 `dimension_label` | 合法 `value` 码 → 中文标签 `value_label` |
|---|---|---|
| `ticket_free` | `是否免费` | `free`（免费）、`paid`（收费） |
| `level` | `景区等级` | `1A`（`1A`）、`2A`（`2A`）、`3A`（`3A`）、`4A`（`4A`）、`5A`（`5A`） |
| `crowd` | `人流拥挤程度` | `low`（宽松）、`medium`（适中）、`high`（拥挤） |
| `transport` | `交通便利度` | `convenient`（便利）、`moderate`（一般）、`inconvenient`（不便） |
| `experience` | `主观体验评价` | `positive`（好评）、`neutral`（中性）、`mixed`（褒贬不一）、`negative`（差评） |

> 说明：交叉验证只比较受控编码 `value`，不比较自由文本 `summary`；`value_label` 由服务端按本表投影生成。`evidence_type` 按记录自身字段分组，不按 `dimension` 硬写死（允许同一维度客观与主观证据并存）。

### 2.2 其余枚举码与中文标签

| 字段 | 合法值（英文码） | 中文标签映射 |
|---|---|---|
| `evidence_type` | `objective` / `subjective` | `客观事实` / `主观观点` |
| `source_kind` | `official` / `manual` / `demo` | `官方来源` / `人工整理` / `演示样本` |
| `time_basis` | `published` / `collected` / `effective` | `发布时间` / `采集整理时间` / `生效时间` |
| `credibility` | `high` / `medium` / `low` | `高` / `中` / `低`（展示如「可信度：高」） |

交叉验证 `status` 的 5 个状态码与 `status_label` 中文标签见 §6.2（`consistent`、`conflicting`、`divergent_opinion`、`single_source`、`empty`）。

---

## 3. 字段约束与校验规则

### 3.1 批次格式（BatchPayload）

- JSON 顶层必须是 `dict`，结构固定为 `{"version": "1.0", "items": [EvidenceInput, ...]}`。
- `"version"` 缺键报 `missing_field`（`field="version"`）；存在但不严格等于字符串 `"1.0"` 报 `invalid_version`。
- `"items"` 缺键报 `missing_field`（`field="items"`）；非 list 报 `invalid_payload`（`field="items"`）；空列表报 `empty_batch`；长度 `> 500` 报 `batch_too_large`。合法条目数范围为 **1–500 条**。

### 3.2 `EvidenceInput` 字段表

| 字段 | 必填 | 类型与约束（长度均为 strip 后判定） | 入库列 |
|---|---|---|---|
| `city` | ✅ | 字符串，strip 后非空且长度 ≤ **30** | `city`（存 strip 后值） |
| `name` | ✅ | 字符串，strip 后非空且长度 ≤ **100**（景点/对象名；城市级话题可用城市名） | `name`（strip） |
| `dimension` | ✅ | 字符串 ∈ `DIMENSIONS` 的 5 个键 | `dimension` |
| `evidence_type` | ✅ | 字符串 ∈ `{objective, subjective}` | `evidence_type` |
| `value` | ✅ | 字符串 ∈ `DIMENSIONS[dimension].values` 的键 | `value` |
| `summary` | ✅ | 字符串，先 strip，非空且长度 ≤ **200**，入库与展示均用 strip 后值 | `summary`（strip） |
| `source_kind` | ✅ | 字符串 ∈ `{official, manual, demo}` | `source_kind` |
| `source_name` | ✅ | 字符串，strip 后非空且长度 ≤ **100**（交叉验证来源去重计数键） | `source_name`（strip） |
| `source_url` | ❌ | 字符串，缺省 `""`；strip 后长度 ≤ **500**，空串存 `""`；协议规则见 §3.3 | `source_url`（strip） |
| `source_ref` | ❌ | 字符串，缺省 `""`；strip 后长度 ≤ **200**（文件路径/条目名/公开出处文字说明） | `source_ref`（strip） |
| `evidence_time` | ✅ | 字符串，合法 ISO 日期 `YYYY-MM-DD`（`datetime.date.fromisoformat` 可解析）或 ISO 日期时间（`datetime.fromisoformat` 可解析，如 `2026-10-29T12:00:00`）；存 strip 后原字符串，否则 `invalid_time` | `evidence_time` |
| `time_basis` | ✅ | 字符串 ∈ `{published, collected, effective}`，标明 `evidence_time` 的时间口径 | `time_basis` |
| `credibility` | ✅ | 字符串 ∈ `{high, medium, low}` | `credibility` |
| `is_demo` | ✅ | **严格 JSON 布尔**（Python `isinstance(v, bool)`；整数 `1`/`0` 不接受，报 `invalid_type`） | `is_demo`（SQLite 存 0/1，读出转 bool） |

系统审计列 `id`（自增主键）、`created_at`（首次入库时间）、`updated_at`（最近变更时间）由数据库/服务生成，**不由导入方传入**。

### 3.3 链接、出处、时间与演示标识规则

- **`source_url` 协议白名单与危险协议拒绝**：`source_url` 非字符串报 `invalid_type`，超长报 `out_of_range`。strip 后非空时，必须以 `http://` 或 `https://` 开头且不含任何空白字符或控制字符；仅当 `is_demo is True` 时额外允许 `demo://` 开头且非空、非纯前缀（如 `demo://guide/1` 合法，裸 `demo://` 非法）。`javascript:`、`data:`、`file:` 等危险协议一律拒绝并报 `invalid_url`。校验顺序中，超长等长度问题报 `out_of_range`，协议/空白/前缀异常报 `invalid_url`。
- **`source_url` 与 `source_ref` 至少一项非空**：两者 strip 后同时为空 → `missing_field`（`field="source_ref"`，message 说明「链接 source_url 与出处说明 source_ref 至少填一项」）。保证每条证据 100% 有可追溯出处。
- **`evidence_time` 口径，不得拿入库时间冒充**：证据时间必须是来源真实发布、采集整理或生效时间，并由 `time_basis` 说明口径；`created_at` / `updated_at` 只是系统写入审计时间，**绝不替代或覆盖 `evidence_time`**，也禁止用导入当天日期冒充来源时间。
- **`is_demo` 严格布尔与 `source_kind` 强一致**：必须满足 `is_demo == (source_kind == "demo")`，否则报 `inconsistent_demo_flag`（如 `source_kind="official"` 配 `is_demo=true`，或 `source_kind="demo"` 配 `is_demo=false`）。仅在 `source_kind` 本身枚举合法时才执行此跨字段一致性检查，避免级联误报。

### 3.4 校验顺序与批内去重

- **单字段校验顺序**：先缺键/`None`/必填空串（`missing_field`）与类型（`invalid_type`），再 strip 后长度（`out_of_range`），再枚举（`invalid_enum`），再专项格式（`invalid_time` / `invalid_url`），最后跨字段规则（`inconsistent_demo_flag`、`source_url`/`source_ref` 皆空 `missing_field`）。
- **全量报告、稳定排序**：同一 item 的多个相互独立字段错误**全部报告**（依赖前置类型/枚举通过的派生检查在前置失败时跳过以免异常），错误按 `index` 升序、再按字段顺序稳定排序；`ok` 当且仅当 `errors` 为空。
- **批内重复键 `duplicate_in_batch`**：同一批次中两条通过规范化（各字符串字段 strip）的条目，若业务唯一键 `(city, name, dimension, source_name, source_url, source_ref)` 完全相同，对第二次及之后出现的条目报 `duplicate_in_batch`（`index` 指向后出现的条目）。

---

## 4. 错误码与报告结构

### 4.1 固定 13 个错误码 `ERROR_CODES`

错误码集合**封闭**，共 **13 个**，拼写必须完全一致，不得自造新码：

| # | `code` | 触发条件 |
|---|---|---|
| 1 | `invalid_payload` | 顶层非 dict、`items` 非 list、CLI 层 JSON 文件读取/解析失败（包装同码） |
| 2 | `missing_field` | `version`/`items` 缺键，或某 item 必填字段缺失/`None`/空串，`source_url` 与 `source_ref` 同时为空 |
| 3 | `invalid_version` | `version` 存在但 `!= "1.0"` |
| 4 | `empty_batch` | `items == []` |
| 5 | `batch_too_large` | `len(items) > 500` |
| 6 | `invalid_type` | 字符串字段传了非字符串（如 int/dict/list），或 `is_demo` 非 bool（含整数 0/1） |
| 7 | `invalid_enum` | `dimension`/`evidence_type`/`value`/`source_kind`/`time_basis`/`credibility` 不在合法枚举内 |
| 8 | `out_of_range` | 字符串 strip 后长度超上限（city 30 / name 100 / summary 200 / source_name 100 / source_url 500 / source_ref 200） |
| 9 | `invalid_time` | `evidence_time` 非合法 ISO 日期或 ISO 日期时间 |
| 10 | `invalid_url` | `source_url` 非空但不符合协议白名单、含空白/控制字符、或 `demo://` 裸前缀等异常 |
| 11 | `inconsistent_demo_flag` | `is_demo` 与 `source_kind == "demo"` 不一致 |
| 12 | `duplicate_in_batch` | 同批次两条有效 item 的规范化唯一键完全相同（报第二条，`index` 指向第二条） |
| 13 | `db_error` | 校验通过但写库过程抛异常（含 UNIQUE 约束冲突等），已整体回滚 |

### 4.2 `ValidationError`、`validate_evidence_batch` 与 `ImportResult`

`ValidationError`（dict）固定 4 键：

```json
{ "index": 1, "field": "value", "code": "invalid_enum", "message": "dimension=ticket_free 时 value 只能是 free/paid" }
```

- `index`：**1 起始**的批次条目序号（`items[0]` 对应 `index=1`）；批次级错误（如 `invalid_payload` 顶层错误、`invalid_version`、`empty_batch`、`batch_too_large`）及写库期 `db_error` 的 `index` 为 **`null`**（Python `None`）。
- `field`：出错字段名（批次级或无法归属单一字段时可为 `null`）；`code`：上述 13 码之一；`message`：可读中文原因（不含密钥等敏感信息）。

`validate_evidence_batch(payload) -> dict` 返回：

```json
{ "ok": false, "count": 1, "errors": [ { "index": 1, "field": "value", "code": "invalid_enum", "message": "..." } ] }
```

- **纯内存、零 DB/文件/网络访问**：只读入参 dict 与模块常量，绝不调用 `connect()`、不读文件、不发请求；批内重复键用内存 set 检测。
- `count`：`items` 为 list 时取 `len(items)`（校验前条数），否则 `0`；`ok == (len(errors) == 0)`。

`import_evidence_batch(payload, conn=None) -> dict`（`ImportResult`）固定 6 键：

```json
{ "ok": true, "count": 2, "inserted": 2, "updated": 0, "unchanged": 0, "errors": [] }
```

- 校验失败：`ok=False`、`errors` 非空、`inserted=updated=unchanged=0`，**绝不调用 `connect()`、不打开任何数据库文件**，零部分写入。
- 写库期异常：整体回滚 SAVEPOINT，返回 `ok=False`、`errors=[{"index": null, "field": null, "code": "db_error", "message": ...}]`、`inserted=updated=unchanged=0`（不向外抛裸异常）。
- 成功：`ok=True`、`errors=[]`，且恒有 `inserted + updated + unchanged == count`。

---

## 5. 存储、唯一键与导入原子语义

### 5.1 单表 `evidence_records`（17 列）

表由 `app/core/db.py` 的 `SCHEMA` 以 `CREATE TABLE IF NOT EXISTS` 建立（`init_db()` 幂等执行，老库无感、不改任何旧表列或数据）：

```sql
CREATE TABLE IF NOT EXISTS evidence_records (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    city          TEXT NOT NULL,
    name          TEXT NOT NULL,
    dimension     TEXT NOT NULL,
    evidence_type TEXT NOT NULL,
    value         TEXT NOT NULL,
    summary       TEXT NOT NULL,
    source_kind   TEXT NOT NULL,
    source_name   TEXT NOT NULL,
    source_url    TEXT NOT NULL DEFAULT '',
    source_ref    TEXT NOT NULL DEFAULT '',
    evidence_time TEXT NOT NULL,
    time_basis    TEXT NOT NULL,
    credibility   TEXT NOT NULL,
    is_demo       INTEGER NOT NULL DEFAULT 0,
    created_at    TEXT NOT NULL,
    updated_at    TEXT NOT NULL,
    UNIQUE (city, name, dimension, source_name, source_url, source_ref)
);
```

- 共 **17 列**：14 个输入字段对应 14 个业务列（其中 `is_demo` 以 INTEGER 0/1 存储），外加 `id`、`created_at`、`updated_at` 3 个系统列。
- **17 列清单**：`id`、`city`、`name`、`dimension`、`evidence_type`、`value`、`summary`、`source_kind`、`source_name`、`source_url`、`source_ref`、`evidence_time`、`time_basis`、`credibility`、`is_demo`、`created_at`、`updated_at`。
- `source_url`/`source_ref` 用 `NOT NULL DEFAULT ''`（空串而非 NULL），保证「只有出处说明、无 URL」的行也能被 SQLite `UNIQUE` 约束正确去重。
- `UNIQUE` 自带索引的左前缀 `(city, name, dimension)` 正好支撑主查询，不再建冗余索引。来源属性冗余在每行内（出处快照），不建独立信源表。

### 5.2 业务唯一键与 upsert 状态转移

- **业务唯一键**：`UNIQUE(city,name,dimension,source_name,source_url,source_ref)`（即 DDL 中的 `UNIQUE (city, name, dimension, source_name, source_url, source_ref)`），各列一律使用校验后 **strip** 的字符串，`is_demo` 存 `0`/`1`（读出转 `bool`）。
- 对每条规范化后的 item 按六元组查询：
  - **不存在** → `INSERT` 全部业务列与 `created_at`、`updated_at`，`inserted += 1`。
  - **已存在** → 比较 8 个可更新业务字段 `(evidence_type, value, summary, source_kind, evidence_time, time_basis, credibility, is_demo)`：
    - 任一不同 → `UPDATE` 这 8 个业务字段与 `updated_at`，**保留 `id` 与 `created_at`**，`updated += 1`；
    - 全部相同 → 计 `unchanged`（`unchanged += 1`），**不改 `updated_at`**、不写行。
- **幂等**：重复导入同一 payload，第二次全部计 `unchanged`（`inserted=0`、`updated=0`），表总行数不变；进程重启后记录完整可读。
- 同键更正（如同一来源同一 URL 修正结论）覆盖更新而不新增重复行，避免「同源自说自话冲突」；不同 `source_name` 或不同 URL/出处各自成行，互不覆盖。

### 5.3 单事务原子回滚与表隔离边界

- **单事务 `SAVEPOINT evidence_batch`**：整批 upsert 包裹在同一事务的 `SAVEPOINT evidence_batch` 内。`conn=None` 时用 `with app.core.db.connect() as c:`；任一异常执行 `ROLLBACK TO` 后 `RELEASE` SAVEPOINT，整批零部分写入；外层 `with` 正常结束只提交已回滚后的事务状态。外部传入 `conn` 时同样使用 SAVEPOINT，且**不擅自 `commit()` 外层事务**。
- **只写 `evidence_records`**：导入只读写 `evidence_records`，绝不写 `attractions`、`transport`、`crowd_index`、`events`、`sessions` 等表，**不改 `attractions` 的等级/门票字段**。
- **不扩 `cities` 城市边界**：不调用 `cities.invalidate()`、不改变 `cities.city_names()`、不动 `cities` 缓存——证据导入不代表该城市已进入官方景区数据边界；查询层对表不存在（旧测试库未 `init_db`）安全按空列表处理。

---

## 6. 交叉验证规则与来源引用模型

### 6.1 纯函数与服务函数

- `cross_check_records(city: str, name: str, dimension: str, records: list[dict]) -> dict`：纯函数，输入同一 `(city, name, dimension)` 组的记录列表，输出 `DimensionCrossCheck`；`records` 为空时也必须返回完整结构且 `status="empty"`、`demo_only=False`、`citations=[]`。
- `query_evidence(city=None, name=None, dimension=None, limit=None) -> list[dict]`：按非 `None` 条件精确匹配查询，返回全部 17 列（`is_demo` 转 `bool`），`ORDER BY id ASC`，表不存在返回 `[]`。
- `build_cross_checks(city=None, name=None, dimension=None, limit=50) -> dict`：查匹配记录按 `(city, name, dimension)` 分组并升序排序，**只对库中实际存在的组**生成组对象；`total_groups` 为截取前过滤后的总组数，`groups` 取前 `limit` 组（`groups_all[:limit]`）。

### 6.2 子块 `BlockSummary` 与 5 个 `status` / `status_label`

按 `evidence_type` 把组内记录分为客观块 `O`（`objective`）与主观块 `S`（`subjective`），各自独立计算子状态。`BlockSummary` 固定 5 键：

`{ "status", "status_label", "distinct_values", "record_count", "distinct_sources" }`

- `distinct_values`：块内 `value` 去重后**排序**的 list；`record_count`：块内记录条数；`distinct_sources`：按 **`source_name` 去重**计数的不同来源数（同一 `source_name` 不同 URL 只算 1 个来源，**防同一家刷屏冒充多源一致**）。
- 子块状态判定（按优先级）：
  1. 块内 0 条记录 → `empty`；
  2. `distinct_values` 数量 ≥ 2 → 客观块为 `conflicting`，主观块为 `divergent_opinion`；
  3. `value` 唯一（数量 == 1）且 `distinct_sources >= 2` → `consistent`；
  4. `value` 唯一且 `distinct_sources == 1` → `single_source`。

因此客观块 `status ∈ {consistent, conflicting, single_source, empty}`，主观块 `status ∈ {consistent, divergent_opinion, single_source, empty}`。

5 个全局统一 `status` 码与 `status_label` 中文标签（`BLOCK_STATUS_LABELS` 复用同一映射）：

| `status` 码 | `status_label` 中文标签 | 含义与使用范围 |
|---|---|---|
| `consistent` | `来源一致` | `value` 唯一且至少 2 个不同 `source_name`（客观/主观均可用） |
| `conflicting` | `客观事实冲突` | 客观证据内出现 ≥2 个不同 `value`（仅客观块） |
| `divergent_opinion` | `主观观点分歧` | 主观证据内出现 ≥2 个不同 `value`（仅主观块） |
| `single_source` | `单一来源` | `value` 唯一但去重后只有 1 个 `source_name`（客观/主观均可用） |
| `empty` | `暂无证据` | 块/组内无记录 |

### 6.3 主状态 4 步优先级、`DimensionCrossCheck` 与 `demo_only`

维度组主 `status` 按以下 **4 步固定优先级**判定：

1. `objective.status == "empty"` 且 `subjective.status == "empty"` → `status = "empty"`；
2. `objective.status == "conflicting"` → `status = "conflicting"`（客观事实冲突最优先提示，不被主观好评掩盖）；
3. `objective` 非空（`consistent` 或 `single_source`）→ 主 `status = objective.status`（主观分歧仍保留在 `subjective` 子块并在 UI 并列展示）；
4. 仅 `subjective` 非空（`objective` 为 `empty`）→ 主 `status = subjective.status`（`consistent`/`divergent_opinion`/`single_source`）。

`DimensionCrossCheck` 字段：`city`、`name`、`dimension`、`dimension_label`、`status`、`status_label`、`objective`（BlockSummary）、`subjective`（BlockSummary）、`record_count`（全组记录数）、`distinct_sources`（全组按 `source_name` 去重计数）、`demo_only`、`citations`。

- **`demo_only`**：`record_count > 0` 且组内每条记录 `is_demo` 均为 `True`；空组恒为 `False`。存在任一真实来源（`is_demo=False`）即为 `False`。
- **不设合并结论字段**：不输出 `winner`、`merged_value`、`best_value` 等任何「最佳结论」字段，不静默二选一。

### 6.4 `SourceCitation` 固定 13 键与 `citations` 永不截断

`SourceCitation` 固定 **13 个键**，全部直接投影自库内真实证据记录，无凭空生成字段：

`evidence_id, source_name, source_kind, source_url, source_ref, evidence_time, time_basis, evidence_type, value, value_label, summary, credibility, is_demo`

其中 `evidence_id` 对应表内 `id`（int），`is_demo` 为 bool，`value_label` 由 `dimension` + `value` 查 §2.1 表得到。

- **`citations` 永不截断**：`citations` 长度恒等于 `record_count`，包含该组全部记录的 `SourceCitation`——**冲突/分歧双方（各方所有不同 `value`）一条不少地全保留**，绝不 `top 1`、不去重丢弃异见、不做前 N 条截断。
- **稳定排序**：按 `evidence_time` **降序**（ISO 字符串字典序），再按 `source_name` **升序**，再按 `evidence_id` **升序**。

---

## 7. 只读 API 与前端展示契约

### 7.1 `GET /api/evidence`（唯一新增 HTTP 端点）

- **薄 router 与挂载**：新建 `app/routers/evidence.py`，在 `app/main.py` 中 additive import 并在 `include_router` 元组追加 `evidence.router`（不改其他 router 顺序与既有路径）。
- **只读公开端点**：只用 `GET`；不调用 `current_user_optional`/`require_user`（公开非个人数据、匿名可读），不写用户/事件表、不写库、不调 LLM。
- **与写端点的鉴权边界**：`GET /api/evidence` 与 008 的 `GET /api/evidence/search` 保持匿名可读；`POST /api/evidence/online-import` 现要求登录（`require_user`，未登录返回 **401** `{"detail": "请先登录"}`，避免匿名写全局 `evidence_records` 进入 `GET /api/evidence` 与模型喂料）；前端 `web/src/evidence.js` 保存收到 401 时提示「保存证据需先登录」。
- **Query 参数**（全部先按字符串接收并 strip）：

| 参数 | 默认值 | 处理规则与 400 错误 |
|---|---|---|
| `city` | `""` | strip 后为空串 → 传 `None`（不过滤）；非空 → 精确匹配过滤 |
| `name` | `""` | strip 后为空串 → 传 `None`（不过滤）；非空 → 精确匹配过滤 |
| `dimension` | `""` | strip 后非空且 `not in DIMENSIONS` → **HTTP 400**；合法则精确匹配过滤 |
| `limit` | `"50"` | strip 后转 `int`；非整数、或 `< 1`、或 `> 200` → **HTTP 400**；合法范围 **1–200**，默认 **50** |

- 非法参数 400 响应 body 为 `{"detail": "<可读原因>"}`（`JSONResponse(..., status_code=400)` 或 `HTTPException(400)`）。
- 成功 200 响应为 `CrossCheckResponse` JSON：

```json
{
  "ok": true,
  "filters": { "city": null, "name": null, "dimension": null, "limit": 50 },
  "total_groups": 0,
  "groups": []
}
```

其中 `groups` 按 `(city, name, dimension)` 字典序排列的前 `limit` 组，`filters` 回显解析后的 `city/name/dimension/limit`。

### 7.2 OpenAPI baseline 最小 additive

- `tests/baseline/openapi-baseline.json` **只允许新增 `/api/evidence` 的 GET 定义**（4 个 query 参数全部可选、默认值如上；无 `response_model` 时 200 response schema 可为 `{}`，与既有端点风格一致）。
- 实施后必须用 `git diff` 核验 baseline 只多 `/api/evidence`：`POST /api/chat` 及所有既有路径节点 diff 为空；`tests/test_openapi_contract.py` 断言代码不改、不使用 `--update-baseline` 掩盖非预期变更。

### 7.3 侧栏「来源与交叉验证」面板（只维护 `web/`、固定容器）

固定挂载容器 **`id="source-evidence-panel"`**（class `source-evidence-panel`），放在对话页右栏 `<aside class="side-pane" ...>` 的 `side-block evidence-block` 内（`<h3>来源与交叉验证</h3>`），建议位于「已获知信息清单」`known-info-block` 之后、画像块之前。**前端只维护 `web/` 一套（Vite 入口 7 个 HTML + `web/src/*`）**，文件位置如下：

| 路径 | HTML 页面与挂载片段 | 新增静态资源文件 |
|---|---|---|
| **Vite 路径（唯一维护）** | `web/chat.html`：`<head>` 加 `<link rel="stylesheet" href="/src/evidence.css">`；`<aside class="side-pane" id="trip">` 内加 `<div class="side-block evidence-block"><h3>来源与交叉验证</h3><div id="source-evidence-panel" class="source-evidence-panel"><div class="empty">加载来源中…</div></div></div>`；body 末尾加 `<script type="module" src="/src/evidence.js"></script>`（固定位置，在 `/src/known-info.js` 之后、`/src/app.js` 之前或之后均可） | `web/src/evidence.js`、`web/src/evidence.css` |

- **N2 选甲（只维护 `web/`）**：早期方案曾同时维护模板回落副本（双路径），PR #2 审查后已回退——`app/templates/chat.html` 与 `app/static/app.js` 已恢复原样，`app/static/{known-info.js,known-info.css,known-info-mock.js,evidence.js,evidence.css}` 已删除；相关前端测试只断言 `web/` 与 `web/*.html` 7 个入口、`assets/` 契约。
- **严禁改动既有前端文件**：**不修改 `web/src/app.js`、`web/src/style.css`**，不新增第 8 个页面入口，不改 7 个入口文件名与 `assets/`。
- **零框架原生 JS**：`web/src/evidence.js` 用 `export` 导出纯函数供 `node --test` 直接 import（Node 环境不执行 DOM/fetch）；不存在 `app/static/evidence.js` 回落副本。

### 7.4 前端 JS 纯函数与展示规则

- 请求端点固定常量 `/api/evidence`（如 `fetch('/api/evidence?limit=200', ...)`，路径字符串 `/api/evidence` 必须出现在 `web/src/evidence.js` 中供静态契约测试核对；只维护 `web/` 一套前端）；只发 `GET`，不加 `Content-Type` 写头。
- **`escapeHtml(value) -> string`**：把 `&`、`<`、`>`、`"`、`'` 全部转义（**先转义 `&`**，避免二次转义）。**所有**插入 HTML 字符串的动态文本字段（`source_name`、`summary`、`value_label`、`source_ref`、`evidence_time`、标签等）必须经过 `escapeHtml`；`href` 属性值也经 `escapeHtml`。
- **`safeUrl(url, isDemo) -> string`**：仅当 `url` 是非空字符串且 strip 后以 `http://` 或 `https://` 开头、不含空白/控制字符时返回该 url；其他一律返回 `""`——包括 `javascript:...`、`data:...` 以及 **`demo://...`（演示链接不生成可点击链接，按出处文本展示）**。
- **`statusLabel(status) -> string` / `statusBadgeClass(status) -> string`**：映射 §6.2 的 5 个状态中文标签（`来源一致`/`客观事实冲突`/`主观观点分歧`/`单一来源`/`暂无证据`）与固定 CSS class（`ev-consistent` / `ev-conflicting` / `ev-divergent_opinion` / `ev-single_source` / `ev-empty`）。
- **`renderCitation(citation) -> string`**：渲染单条来源卡片 HTML，必含来源名 `source_name`、`evidence_time` 与 `time_basis` 标签、`evidence_type` 标签（客观事实/主观观点）、`credibility` 可信度标签、结论文本（`value_label`/`summary`），以及：
  - **`演示` 徽章**：`citation.is_demo === true` 时必含文字 **`演示`**（如 `<span class="ev-demo-badge">演示</span>`）；
  - **链接或纯文本出处**：`safeUrl(citation.source_url, citation.is_demo)` 非空时输出 `<a href="..." target="_blank" rel="noopener noreferrer">出处链接</a>`（必须带 `rel="noopener noreferrer"` 防 tabnabbing）；`safeUrl` 为空但有 `source_ref` 时输出转义后的 `source_ref` 纯文本。
- **`renderDimensionGroup(group) -> string`**：渲染一个 `(city, name, dimension)` 交叉验证卡片，含 `name`/`dimension_label` 与主状态 `status_label` 徽章，并满足：
  - **主客观双口径标签**：若 `objective.status != "empty"` 且 `subjective.status != "empty"`，同时展示 `客观口径：<objective.status_label>` 与 `主观口径：<subjective.status_label>` 两个小标签——保证主状态取客观时，主观观点分歧仍然可见（5 状态均可在对应位置展示）；
  - **`demo_only` 提示**：`group.demo_only === true` 时额外显示含 **`演示`** 的提示文字（如「仅演示数据」）；
  - **引用全量渲染**：对 `group.citations` 依次调用 `renderCitation` 输出全部 `group.citations.length` 个来源卡片，**不截断前 N 条**，冲突双方来源与各自结论完整并列。
- **空态与异常态**：`group.status === "empty"` 或接口返回的 `groups` 为空数组时，面板显示明确空态文字，必须含 **`暂无来源记录`**；拉取 404/网络异常时在容器内显示可读错误文字，不抛未捕获异常、不影响页面其他模块。
- **浏览器自挂载**：仅当 `typeof document !== "undefined"` 时自执行初始化（找到 `#source-evidence-panel` 存在才 `fetch`，因此 `node --test` import 纯函数不会触发 DOM 或网络）。

---

## 8. 模型喂料契约

### 8.1 `build_prompt_evidence_text(city: str, limit: int = 12) -> str`

位于 `app/services/evidence.py`，只查该 `city` 的真实证据记录并组装注入 system prompt 的纯文本块：

- **返回空串场景**：`city` 为空、查无记录、表不存在或查询抛异常时，一律捕获并返回 **`""`**。
- **首行标题**：非空文本首行以 **`【多源证据与来源`** 开头（如 `【多源证据与来源（真实记录，仅供参考出处）】`）。
- **分组与行数上限**：按 `(city, name, dimension)` 升序取前 `limit`（默认 12）组；每组一行摘要（`{name} · {dimension_label}：{status_label}`）加若干代表来源行：
  - **冲突/分歧组**（`status` 为 `conflicting` 或 `divergent_opinion`）：来源行必须**覆盖该组全部不同 `value`，每个不同 `value` 至少 1 条代表来源**（冲突双方都在 prompt 中），组内行数上限 **4 行**；
  - **非冲突组**：取前 **2 行**代表来源。
- **每条来源行必含真实元数据**：来自真实记录的 `value_label`/`summary`、真实 **`source_name`**、时间 **`evidence_time`**（附 `time_basis` 中文口径标签）、客观/主观标签与 **`credibility` 对应中文标签**（高/中/低，如「可信度：高」）。
- **演示提示**：`is_demo` 为 `True` 的来源行必须带 **`演示`** 字样（如 `【演示数据，非真实平台评价】`）。
- **不输出伪造 URL**：本块只写 `source_name`（短 `source_ref` 可附括号说明），**不输出 URL**（避免长 URL 污染上下文），所有文字均来自真实 `DimensionCrossCheck` 数据，绝不编造来源、链接或日期。
- **末尾硬约束句**：最后一行附带来源约束句，必须包含原句 **`不得编造链接、日期或来源`**（如：`来源约束：提到上述事实时只可引用上面列出的真实来源名；不得编造链接、日期或来源；不同来源不一致时请如实说明存在不同说法。`）。

### 8.2 `BuiltinAgent._facts_block` 拼接规则

在 `app/services/agent_runtime.py` 中**只改 `BuiltinAgent._facts_block` 这一个方法**，保持原 `try: facts = fetch_facts(...); base = format_facts(facts) ... except Exception: return ""` 的结构语义，在 `base` 基础上 additive 拼接证据文本：

```python
base = format_facts(facts)
try:
    from app.services.evidence import build_prompt_evidence_text
    ev = build_prompt_evidence_text(self.region)
except Exception:
    ev = ""
return (base + "\n\n" + ev) if (base and ev) else (ev or base)
```

- **无证据时字节完全一致**：当 `ev == ""` 时返回值与原 `base` **逐字节一致**（不多加换行、不改空白），保证 `tests/test_agent_facts.py` 原断言不改且全绿、prompt token 基线不漂移。
- **异常兜底不拖垮 facts**：`build_prompt_evidence_text` 抛任何异常都被局部捕获降级为 `""`，绝不影响原 `facts` 文本返回；`fetch_facts`/`format_facts` 原有异常仍返回 `""`。
- **不新增 LLM 调用**：证据块随既有 `_facts_block` 进入内置地区助手的 system prompt，轨道内模型调用次数不变，主对话两次模型调用架构不变。

---

## 9. CLI 使用与示例批次

### 9.1 离线 CLI 命令

脚本入口：`app/scripts/import_evidence.py`（提供 `main(argv=None) -> int`），在仓库根目录运行：

```bash
# 1. 仅离线校验（不打开数据库、绝不写库）
python -m app.scripts.import_evidence --file data/evidence/demo-samples.json --check-only

# 2. 正式导入（先 validate_evidence_batch，通过后走 SAVEPOINT 单事务 upsert）
python -m app.scripts.import_evidence --file data/evidence/demo-samples.json
```

- **`--file`**：必填参数，JSON 批次文件路径，按 UTF-8 读取（支持 BOM，编码 `utf-8-sig`）。
- **`--check-only` 行为**：**只调用 `validate_evidence_batch`**，打印 `ok`、条目数与逐条错误（`index/field/code/message`）；**绝不调用 `import_evidence_batch`、绝不打开数据库**（CLI 顶层不调用 `connect()`）。
- **正常模式行为**：调用 `import_evidence_batch` 并打印 `ok/count/inserted/updated/unchanged/errors` 结果。
- **退出码**：
  - `0`：成功（校验或导入结果 `ok=True`）；
  - `1`：失败（`ok=False`；文件读取失败或 JSON 解析失败也归入 `invalid_payload` 错误按格式输出并返回 `1`，**不抛裸栈**）。

### 9.2 示例批次 `data/evidence/demo-samples.json`

仓库随附示例文件 `data/evidence/demo-samples.json`（遵循 `{"version": "1.0", "items": [...]}`，1–500 条），刻意包含两类可明确区分的记录：

1. **真实官方名录客观证据**：`source_kind="official"`、`is_demo=false`、`source_url=""`、`source_ref` 指向仓库 `data/raw/chengdu_attractions.csv` 具体条目（如「`data/raw/chengdu_attractions.csv` 条目：成都大熊猫繁育研究基地」），`evidence_time` 取名录采集整理日期（如 `2026-10-29`）、`time_basis="collected"`，来源为四川省文化和旅游厅 A 级景区名录等真实官方来源，覆盖真实景区 `level` 等等级事实。
2. **显式演示证据**：`source_kind="demo"`、`is_demo=true`，`source_url` 使用合法 `demo://...` 形式（如 `demo://...` 非裸前缀），用于演示多源一致、免费 vs 收费客观冲突（`conflicting`）以及主观好评 vs 差评分歧（`divergent_opinion`）等交叉验证状态。前端与模型喂料均对其显示「演示」标识。
