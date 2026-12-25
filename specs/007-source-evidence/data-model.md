# Phase 1 Data Model: 多源证据模型与交叉验证展示

**Date**: 2026-12-25 | **Feature**: `specs/007-source-evidence/`

本文件是 007 字段名、值域、约束、错误码、表结构与交叉验证 JSON 的**唯一权威定义**（tasks 与实现按此引用 `Entity.field`）。数据库只**新增 1 张表** `evidence_records`（`CREATE TABLE IF NOT EXISTS`，幂等、不修改任何旧表列或数据）。

---

## 1. 常量与值域（`app/services/evidence.py` 模块常量）

### 1.1 事实维度与 `value` 值域

`DIMENSIONS`（有序 dict：`dimension_code -> {"label": 中文标签, "values": {value_code: 中文标签}}`）：

| dimension 码 | 中文标签 `dimension_label` | 合法 `value` 码 → 中文标签 `value_label` |
|---|---|---|
| `ticket_free` | `是否免费` | `free`（免费）、`paid`（收费） |
| `level` | `景区等级` | `1A`、`2A`、`3A`、`4A`、`5A`（label 同码） |
| `crowd` | `人流拥挤程度` | `low`（宽松）、`medium`（适中）、`high`（拥挤） |
| `transport` | `交通便利度` | `convenient`（便利）、`moderate`（一般）、`inconvenient`（不便） |
| `experience` | `主观体验评价` | `positive`（好评）、`neutral`（中性）、`mixed`（褒贬不一）、`negative`（差评） |

`dimension` 只允许这 5 个码；`value` 必须 ∈ 该维度 `values` 的键（如 `level` 传 `"4A"` 合法、`ticket_free` 传 `"4A"` 报 `invalid_enum`）。

### 1.2 其他枚举与标签

| 字段 | 合法值（英文码） | 中文标签映射（服务端常量） |
|---|---|---|
| `evidence_type` | `objective` / `subjective` | `客观事实` / `主观观点` |
| `source_kind` | `official` / `manual` / `demo` | `官方来源` / `人工整理` / `演示样本` |
| `time_basis` | `published` / `collected` / `effective` | `发布时间` / `采集整理时间` / `生效时间` |
| `credibility` | `high` / `medium` / `low` | `高` / `中` / `低`（展示如「可信度：高」） |

交叉验证状态枚举 `status`（5 值，全局统一）：

| status 码 | 中文 `status_label` | 含义 |
|---|---|---|
| `consistent` | `来源一致` | 组内 `value` 唯一且至少 2 个不同 `source_name` |
| `conflicting` | `客观事实冲突` | 客观证据组内出现 ≥2 个不同 `value`（仅客观块使用） |
| `divergent_opinion` | `主观观点分歧` | 主观证据组内出现 ≥2 个不同 `value`（仅主观块使用） |
| `single_source` | `单一来源` | 组内 `value` 唯一但去重后只有 1 个 `source_name` |
| `empty` | `暂无证据` | 组内无记录 |

`BLOCK_STATUS_LABELS` 复用上表对应中文标签（`empty` 在空子块中显示为「暂无该口径记录」可另存 `block_status_label`，为免歧义统一用 `status_label` 同上，前端加「客观口径/主观口径」前缀说明）。

---

## 2. 输入批次与 EvidenceInput 字段约束

批次 payload（JSON 解析后的 dict）：

```json
{
  "version": "1.0",
  "items": [ { "...": "EvidenceInput" } ]
}
```

- 顶层必须是 `dict`（否则 `invalid_payload`）；`version` 必须严格等于 `"1.0"`（缺或为其他值：`version` 缺失按 `missing_field`？统一：`"version" not in payload` → `missing_field`（field=`"version"`）；`version != "1.0"` → `invalid_version`）。
- `"items"` 缺失 → `missing_field`（field=`"items"`）；`"items"` 非 list → `invalid_payload`（field=`"items"`）；空列表 → `empty_batch`；长度 > 500 → `batch_too_large`。

### 2.1 EvidenceInput 字段表

| 字段 | 必填 | 类型/约束 | 入库列（`evidence_records`） |
|---|---|---|---|
| `city` | ✅ | 字符串，strip 后非空，长度 ≤ 30 | `city`（存 strip 后值） |
| `name` | ✅ | 字符串，strip 后非空，长度 ≤ 100（对象/景点名；城市级话题可用城市名） | `name`（strip） |
| `dimension` | ✅ | 字符串 ∈ `DIMENSIONS` 键 | `dimension` |
| `evidence_type` | ✅ | 字符串 ∈ `{objective, subjective}` | `evidence_type` |
| `value` | ✅ | 字符串 ∈ `DIMENSION_VALUES[dimension]` | `value` |
| `summary` | ✅ | 字符串，strip 后非空，长度 ≤ 200（先 strip 再判长与入库） | `summary`（strip） |
| `source_kind` | ✅ | 字符串 ∈ `{official, manual, demo}` | `source_kind` |
| `source_name` | ✅ | 字符串，strip 后非空，长度 ≤ 100 | `source_name`（strip） |
| `source_url` | ❌ | 字符串（非字符串类型 → `invalid_type`），≤ 500；空串存 `""`；非空时必须以 `http://` 或 `https://` 开头（且不含空白字符或控制字符），若 `is_demo is True` 额外允许 `demo://` 开头（非空且非纯前缀 `demo://`）；`javascript:`/`data:`/`file:` 一律拒绝（`invalid_url`） | `source_url`（strip 后值，缺省 `""`） |
| `source_ref` | ❌ | 字符串，strip 后长度 ≤ 200，缺省 `""` | `source_ref`（strip） |
| `evidence_time` | ✅ | 字符串，ISO 日期 `YYYY-MM-DD`（`datetime.date.fromisoformat` 可解析）或 ISO 日期时间（`datetime.fromisoformat` 可解析，如 `2026-10-29T12:00:00`）；存原字符串（strip） | `evidence_time` |
| `time_basis` | ✅ | 字符串 ∈ `{published, collected, effective}` | `time_basis` |
| `credibility` | ✅ | 字符串 ∈ `{high, medium, low}` | `credibility` |
| `is_demo` | ✅ | **严格 JSON 布尔**（Python `isinstance(v, bool)`，`True`/`False`；整数 `1`/`0` 视为 `invalid_type`） | `is_demo`（DB 存整数 1 或 0） |

**跨字段一致性规则**：
1. `source_url`（strip 后）与 `source_ref`（strip 后）**至少一个非空**；两者皆空 → `missing_field`（`field="source_ref"`，`message` 说明「链接 source_url 与出处说明 source_ref 至少填一项」）。
2. `is_demo`（bool）必须满足 `is_demo == (source_kind == "demo")`；不满足 → `inconsistent_demo_flag`（例：`source_kind="official"` 却 `is_demo=true`，或 `source_kind="demo"` 却 `is_demo=false`）。
3. `source_kind` 合法前提下才校验上述一致性（`source_kind` 非法时跳过本条跨字段检查避免级联误报）。
4. **字段校验顺序**：先 `type`/`missing`（非字符串对字符串字段报 `invalid_type`，缺键或 None/空串报 `missing_field`），再长度（`out_of_range`），再枚举（`invalid_enum`），再专项（`invalid_time`/`invalid_url`），最后跨字段（`inconsistent_demo_flag`、URL/出处皆空 `missing_field`）。同一条 item 的多个独立字段错误**全部报告**（除上述依赖前置类型的项跳过以免异常），错误按 `index` 升序再字段顺序稳定排序。

---

## 3. 数据库表 `evidence_records`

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
    is_demo       INTEGER NOT NULL DEFAULT 0,   -- SQLite 0/1，服务读出转 bool
    created_at    TEXT NOT NULL,               -- 首次入库时间（ISO，系统生成）
    updated_at    TEXT NOT NULL,               -- 最近更新/写入时间（ISO，系统生成）
    UNIQUE (city, name, dimension, source_name, source_url, source_ref)
);
```

- 共 **17 列**；`UNIQUE` 约束自带索引左前缀 `(city, name, dimension)`，不再建冗余索引。
- 唯一键中的 `source_name/source_url/source_ref` 均使用校验后 strip 的字符串，保证唯一性判定确定。
- `created_at`/`updated_at` 是系统写入审计时间，**绝不**替代或覆盖 `evidence_time`（数据证据时间）。

---

## 4. 错误码与报告结构

### 4.1 固定 13 个错误码 `ERROR_CODES`

| code | 触发 |
|---|---|
| `invalid_payload` | 顶层非 dict、`items` 非 list、JSON 文件解析失败（CLI 层包装同码） |
| `missing_field` | `version`/`items` 缺键，或某 item 必填字段缺失/None/空串，`source_url` 与 `source_ref` 同时为空 |
| `invalid_version` | `version != "1.0"` |
| `empty_batch` | `items == []` |
| `batch_too_large` | `len(items) > 500` |
| `invalid_type` | 字符串字段传了非字符串（如 int/dict/list），或 `is_demo` 非 bool |
| `invalid_enum` | `dimension`/`evidence_type`/`value`/`source_kind`/`time_basis`/`credibility` 不在合法枚举内 |
| `out_of_range` | 字符串 strip 后长度超上限（city 30 / name 100 / summary 200 / source_name 100 / source_url 500 / source_ref 200） |
| `invalid_time` | `evidence_time` 格式非合法 ISO 日期/日期时间 |
| `invalid_url` | `source_url` 非空但不符合协议白名单、含空白字符，或长度/前缀异常（`javascript:` 等一律此码） |
| `inconsistent_demo_flag` | `is_demo` 与 `source_kind == "demo"` 不一致 |
| `duplicate_in_batch` | 同批次两条有效 item 的规范化唯一键 `(city,name,dimension,source_name,source_url,source_ref)` 完全相同（报第二条，`index` 指向第二条） |
| `db_error` | 校验通过但写库过程抛异常（含数据库 UNIQUE 约束冲突等），已回滚 |

### 4.2 校验与导入结果结构

`ValidationError`（dict）：
`{ "index": int | null, "field": str | null, "code": ErrorCode, "message": str }`
- `index`：**1 起始的批次条目序号**（第 1 条 `items[0]` 的 `index=1`）；批次级错误（`invalid_payload`/`invalid_version`/`empty_batch`/`batch_too_large`）`index=None`。

`validate_evidence_batch(payload) -> dict`：
`{ "ok": bool, "count": int, "errors": [ValidationError...] }`
- `count` = 通过校验前的 `items` 条数（若 `items` 为 list），否则 0；`ok` 当且仅当 `errors` 为空。纯内存计算，**不打开 DB**。

`import_evidence_batch(payload, conn=None) -> dict`（ImportResult）：
`{ "ok": bool, "count": int, "inserted": int, "updated": int, "unchanged": int, "errors": [ValidationError...] }`
- 校验失败：`ok=False`、`errors` 非空、`inserted=updated=unchanged=0`，**绝不调用 `connect()`**。
- 写库期错误：整体回滚 SAVEPOINT，返回 `ok=False`、`errors=[{"index": null, "field": null, "code": "db_error", "message": ...}]`、`inserted=updated=unchanged=0`。
- 成功：`ok=True`、`errors=[]`；`inserted + updated + unchanged == count`。
- `import_evidence_batch` 成功提交后调 `cities.invalidate()`？——**不需要**也不调用（证据不改 `attractions`/城市列表）；保留 `cities` 缓存不动。

---

## 5. 持久化与 upsert 状态转移

- 读取时 DB `is_demo` 0/1 转成 Python `bool`。
- 对每条通过校验的 item 规范化字段后按唯一键 `SELECT ... FROM evidence_records WHERE city=? AND name=? AND dimension=? AND source_name=? AND source_url=? AND source_ref=?`：
  - **不存在** → `INSERT` 全部 15 个业务列 + `created_at` + `updated_at`，`inserted += 1`。
  - **存在** → 比较可更新业务字段 `(evidence_type, value, summary, source_kind, evidence_time, time_basis, credibility, is_demo)`（注：`source_kind` 若变化但唯一键不含它，且 `is_demo` 一致性已保证；唯一键字段本身不变）：
    - 全部与库内现值相同 → `unchanged += 1`（不改 `updated_at`）；
    - 任一不同 → `UPDATE` 这些业务字段 + `updated_at`（保留 `id` 与 `created_at`），`updated += 1`。
- 幂等：同一 payload 导入第二次 → 全为 `unchanged`，`inserted=0`、`updated=0`、总行数不变。
- 事务：单事务 + `SAVEPOINT evidence_batch` 包裹整批（`conn=None` 时用 `with app.core.db.connect() as c:`，内部 catch 异常回滚 SAVEPOINT 不外抛，外层 `with` 正常提交已回滚后的事务）；外部传 `conn` 时同样不擅自 `commit()` 外层事务。

---

## 6. 查询、交叉验证与 SourceCitation 模型

### 6.1 底层查询

`query_evidence(city=None, name=None, dimension=None, limit=None) -> list[dict]`：
- 返回记录 dict 列表（DB 全部 17 列，`is_demo` 已转 bool；附加可选 `value_label` 不必，引用里给）。`WHERE` 条件精确匹配非 None 的 `city`/`name`/`dimension`；排序 `ORDER BY id ASC`；表不存在返回 `[]`。

### 6.2 SourceCitation（每条证据对应一个引用）

```json
{
  "evidence_id": 12,
  "source_name": "四川省文化和旅游厅 A 级景区名录",
  "source_kind": "official",
  "source_url": "",
  "source_ref": "data/raw/chengdu_attractions.csv 条目：成都大熊猫繁育研究基地",
  "evidence_time": "2026-10-29",
  "time_basis": "collected",
  "evidence_type": "objective",
  "value": "4A",
  "value_label": "4A",
  "summary": "官方名录等级为 4A",
  "credibility": "high",
  "is_demo": false
}
```

`SourceCitation` 固定 **13 个键**：`evidence_id, source_name, source_kind, source_url, source_ref, evidence_time, time_basis, evidence_type, value, value_label, summary, credibility, is_demo`。这些字段直接投影自库内记录，无任何凭空生成字段。

### 6.3 BlockSummary 与 DimensionCrossCheck

对维度组 `(city, name, dimension)`（记录非空或构造空组用于查询？`build_cross_checks` 只对**库中实际存在的组**生成组对象，故常规 `groups` 里 `status` 不会为 `empty`；但纯函数 `cross_check_records(city, name, dimension, records)` 接受空 `records` 时必须返回完整对象且 `status="empty"`，满足单测对「暂无证据」状态的直接验证）：

`BlockSummary`：
```json
{ "status": "consistent", "status_label": "来源一致", "distinct_values": ["free"], "record_count": 2, "distinct_sources": 2 }
```
- `distinct_values`：组内 `value` 去重后**排序**的列表。
- `objective` 块的 `status ∈ {consistent, conflicting, single_source, empty}`；`subjective` 块的 `status ∈ {consistent, divergent_opinion, single_source, empty}`。

`DimensionCrossCheck`：
```json
{
  "city": "北京",
  "name": "人民公园",
  "dimension": "ticket_free",
  "dimension_label": "是否免费",
  "status": "conflicting",
  "status_label": "客观事实冲突",
  "objective": { "status": "conflicting", "status_label": "客观事实冲突", "distinct_values": ["free", "paid"], "record_count": 2, "distinct_sources": 2 },
  "subjective": { "status": "empty", "status_label": "暂无证据", "distinct_values": [], "record_count": 0, "distinct_sources": 0 },
  "record_count": 2,
  "distinct_sources": 2,
  "demo_only": false,
  "citations": [ { "...SourceCitation..." } ]
}
```

- `distinct_sources`（顶层）按该组全部记录的不同 `source_name` 去重计数。
- `citations` 含该组全部记录的 SourceCitation（条数 == `record_count`），按 `evidence_time` **降序**、再 `source_name` 升序、再 `evidence_id` 升序排列（同天同来源多条时确定）。冲突/分歧时各方 `value` 的记录都必然在 `citations` 中。
- `demo_only`：`record_count > 0` 且每条 `is_demo` 均为 `True`（空组为 `False`）。

`build_cross_checks(city=None, name=None, dimension=None, limit=50) -> dict`（`build_cross_checks_response` 命名统一为 `build_cross_checks`）：
1. 查所有匹配过滤的记录，按 `(city, name, dimension)` 分组，组顺序按 `(city, name, dimension)` 升序；
2. `total_groups` = 过滤后全部组数（未截取 `limit` 前）；`groups` = 前 `limit` 个组（`limit` 为正整数，路由层已保证 `1 ≤ limit ≤ 200`，服务层直接 `groups_all[:limit]`）；
3. 返回 `{ "ok": true, "filters": {"city": city, "name": name, "dimension": dimension, "limit": limit}, "total_groups": total_groups, "groups": [...] }`。

### 6.4 模型喂料块（`build_prompt_evidence_text(city, limit=12) -> str`）

- `city` 为空或查无记录或表不存在/异常 → `""`。
- 组顺序与上同，取前 `limit` 组；每组一行标题与若干来源行（冲突/分歧组必须覆盖各不同 `value` 至少 1 条代表来源，组内行数上限 4 行，非冲突组取前 2 条代表）。
- 所有值来自 `DimensionCrossCheck`（真实记录），不得编造 URL（本块只写 `source_name`，不输出长 URL 以免污染上下文；出处说明 `source_ref` 若短可附括号，省略 URL 不违反模型不编造约束）。

---

## 7. 字段约束索引（Entity.field，供 tasks 精确引用）

- **BatchPayload**：`BatchPayload.version`（必填，== `"1.0"`，否则 `missing_field`/`invalid_version`）；`BatchPayload.items`（list，长度 1–500，空 → `empty_batch`、>500 → `batch_too_large`、非 list → `invalid_payload`）。
- **EvidenceRecord**（输入与表业务字段同名，除注明外）：
  - `EvidenceRecord.city`（必填 str，strip 后非空，≤30，表列 `city`）
  - `EvidenceRecord.name`（必填 str，strip 后非空，≤100，表列 `name`）
  - `EvidenceRecord.dimension`（必填，∈ `ticket_free/level/crowd/transport/experience`）
  - `EvidenceRecord.evidence_type`（必填，∈ `objective/subjective`）
  - `EvidenceRecord.value`（必填，∈ `DIMENSIONS[dimension].values` 键）
  - `EvidenceRecord.summary`（必填 str，strip 后非空且 ≤200）
  - `EvidenceRecord.source_kind`（必填，∈ `official/manual/demo`）
  - `EvidenceRecord.source_name`（必填 str，strip 后非空，≤100；交叉验证来源去重计数键）
  - `EvidenceRecord.source_url`（可选 str 默认 `""`，≤500；非空仅 `http(s)://` 且不含空白，`is_demo=true` 额外允许 `demo://`，否则 `invalid_url`）
  - `EvidenceRecord.source_ref`（可选 str 默认 `""`，strip 后 ≤200；与 `source_url` 至少一项非空）
  - `EvidenceRecord.evidence_time`（必填 str，ISO 日期或日期时间，否则 `invalid_time`；不存库时用 `created_at` 冒充）
  - `EvidenceRecord.time_basis`（必填，∈ `published/collected/effective`）
  - `EvidenceRecord.credibility`（必填，∈ `high/medium/low`）
  - `EvidenceRecord.is_demo`（必填严格 bool，且满足 `is_demo == (source_kind == "demo")`；DB 存 0/1）
  - 系统列：`id`（自增 PK）、`created_at`（首次插入 ISO 时间）、`updated_at`（最近变更时间）。
  - 唯一键：`evidence_records.unique_key = (city, name, dimension, source_name, source_url, source_ref)`。
- **ErrorReport**：`ValidationError.index`（int 或 None，1 起条目序号）；`ValidationError.code`（13 个固定码之一）；`ValidationError.field`；`ValidationError.message`；`ImportResult.ok`（`True` ⇔ `errors == []`）；`ImportResult.count`；`ImportResult.inserted` / `ImportResult.updated` / `ImportResult.unchanged`（`ok=True` 时三者之和 == `count`）。
- **CrossCheck**：`DimensionCrossCheck.status`（5 值之一）、`DimensionCrossCheck.objective` / `DimensionCrossCheck.subjective`（`BlockSummary`：`status/status_label/distinct_values/record_count/distinct_sources`）、`DimensionCrossCheck.citations`（长度 == `record_count`，含全部记录）、`DimensionCrossCheck.demo_only`、`SourceCitation.is_demo`（bool）与 13 个固定键、`CrossCheckResponse.total_groups` / `CrossCheckResponse.groups`（≤`limit` 条）。
- **HTTP 契约**：`GET /api/evidence` 的 `city`/`name`/`dimension`/`limit`（`limit` 默认 `"50"`，手动转整数且须在 1–200，`dimension` 若传须 ∈ `DIMENSIONS`；非法 `dimension` 或非法/越界 `limit` → HTTP **400**）。
