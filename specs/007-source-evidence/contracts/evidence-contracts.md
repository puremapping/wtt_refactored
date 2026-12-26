# Contracts: 多源证据模型与交叉验证展示

**Feature**: `specs/007-source-evidence/` | **Date**: 2026-12-25

本文件冻结 007 的证据输入批次、导入/校验结果、交叉验证 JSON、`GET /api/evidence`、前端面板与模型喂料契约。所有定义与 [data-model.md](../data-model.md) 一致。对既有系统的影响是**最小 additive**：`/api/chat`、`/api/recommend`、`/api/itinerary` 等**所有既有 HTTP 路径的请求/响应 schema 零变化**；OpenAPI baseline 仅有意增加 `GET /api/evidence` 一条路径；7 个前端入口文件名与 `assets/` 不变。

---

## K1. 证据输入字段与值域契约

单条 `EvidenceInput` 字段与值域严格按 `data-model.md` §1、§2.1：

- 枚举：
  - `dimension` ∈ `{ticket_free, level, crowd, transport, experience}`
  - `evidence_type` ∈ `{objective, subjective}`
  - `source_kind` ∈ `{official, manual, demo}`
  - `time_basis` ∈ `{published, collected, effective}`
  - `credibility` ∈ `{high, medium, low}`
- `value` 按 `dimension` 取值：
  - `ticket_free`：`free | paid`
  - `level`：`1A | 2A | 3A | 4A | 5A`
  - `crowd`：`low | medium | high`
  - `transport`：`convenient | moderate | inconvenient`
  - `experience`：`positive | neutral | mixed | negative`
- 长度（strip 后）：`city ≤ 30`、`name ≤ 100`、`summary ≤ 200`（均非空）、`source_name ≤ 100`（非空）、`source_url ≤ 500`、`source_ref ≤ 200`。
- `source_url`/`source_ref` 至少一个非空；`source_url` 非空时必须以 `http://` 或 `https://` 开头且不含空白/控制字符（`is_demo=true` 时额外允许 `demo://` 开头且非纯 `demo://` 前缀）；拒绝 `javascript:`、`data:`、`file:` 等危险协议（`invalid_url`）。
- `evidence_time` 必须是合法 ISO 日期（`YYYY-MM-DD`）或 ISO 日期时间（`datetime.fromisoformat` 可解析），否则 `invalid_time`；`time_basis` 标明该时间含义。
- `is_demo` 必须是 JSON **布尔值**（`true`/`false`，整数 `1/0` 不接受 → `invalid_type`），且必须满足 `is_demo == (source_kind == "demo")`（否则 `inconsistent_demo_flag`）。

---

## K2. 导入批次与离线校验契约

- 批次 payload：`{"version": "1.0", "items": [EvidenceInput, ...]}`；`items` 数量 `1..500`。
- `validate_evidence_batch(payload) -> dict`：纯内存、零 DB/文件/网络访问。返回：
  ```json
  {
    "ok": false,
    "count": 1,
    "errors": [
      { "index": 1, "field": "value", "code": "invalid_enum", "message": "dimension=ticket_free 时 value 只能是 free/paid" }
    ]
  }
  ```
- `index` 为 1 起始条目序号（批次级错误 `index=null`）；同一 item 多个独立字段错误全部报告；`ok == (len(errors) == 0)`。
- 固定 **13 个错误码**（集合封闭，拼写完全一致）：
  `invalid_payload`、`missing_field`、`invalid_version`、`empty_batch`、`batch_too_large`、`invalid_type`、`invalid_enum`、`out_of_range`、`invalid_time`、`invalid_url`、`inconsistent_demo_flag`、`duplicate_in_batch`、`db_error`。
- `duplicate_in_batch`：同一批次规范化后唯一键 `(city, name, dimension, source_name, source_url, source_ref)` 出现两次及以上 → 对第二次及之后条目报错（`index` 指向后出现的条目）。

---

## K3. 持久化与导入幂等/原子契约

- 表 `evidence_records`（17 列，DDL 见 `data-model.md` §3）由 `app/core/db.py` 的 `SCHEMA` 以 `CREATE TABLE IF NOT EXISTS` 建立，`UNIQUE (city, name, dimension, source_name, source_url, source_ref)`。
- `import_evidence_batch(payload, conn=None) -> ImportResult`：
  - 内部先 `validate_evidence_batch`；`ok=False` 时**不调用 `connect()`、不打开任何数据库文件**，返回 `{ok:false, count, inserted:0, updated:0, unchanged:0, errors}`。
  - 通过后在单事务 `SAVEPOINT evidence_batch` 内按唯一键 upsert：
    - 不存在 → `INSERT`；存在且业务字段 `(evidence_type, value, summary, source_kind, evidence_time, time_basis, credibility, is_demo)` 有差异 → `UPDATE` 这些字段与 `updated_at`（保留 `id/created_at`）；完全相同 → `unchanged`（不改 `updated_at`）。
    - 唯一键各列存规范化 strip 后字符串；`is_demo` 存 0/1，读出转 bool。
    - 任何异常 → `ROLLBACK TO` 后 `RELEASE` SAVEPOINT，返回 `ok=False`、`inserted/updated/unchanged=0`、单条 `code="db_error"` 错误（message 可含原因，不含敏感信息）。
  - 重复导入同一 payload → 第二次全部 `unchanged`（`inserted=updated=0`），行数不变；进程重启后记录完整可读。
- **不碰其他表**：导入只读写 `evidence_records`，不写 `attractions`/`transport`/`crowd_index`/`events`/`sessions`，不调用 `cities.invalidate()`、不改变 `cities.city_names()`（证据导入不代表城市加入官方景区数据边界）。

---

## K4. 交叉验证与来源引用 JSON 契约

纯函数与服务函数（均在 `app/services/evidence.py`）：
- `cross_check_records(city: str, name: str, dimension: str, records: list[dict]) -> dict`：纯函数，输入属于同一组的记录列表（可为空），输出 `DimensionCrossCheck`；空列表返回 `status="empty"` 的完整结构。
- `build_cross_checks(city=None, name=None, dimension=None, limit=50) -> dict`：从库查询并按 `(city, name, dimension)` 分组组装 `CrossCheckResponse`。

子块 `BlockSummary`：
- 字段固定：`status, status_label, distinct_values`（去重排序 list）`, record_count, distinct_sources`（按 `source_name` 去重计数）。
- 状态规则（见 `data-model.md` §6.3）：
  - 空组 → `empty`；不同 `value` 数 ≥2 → 客观块 `conflicting`、主观块 `divergent_opinion`；`value` 唯一且 `distinct_sources ≥ 2` → `consistent`；`value` 唯一且 `distinct_sources == 1` → `single_source`。

主状态 `DimensionCrossCheck.status`：
1. `objective.status == "empty"` 且 `subjective.status == "empty"` → `empty`；
2. `objective.status == "conflicting"` → `conflicting`；
3. `objective` 非空（`consistent` 或 `single_source`）→ 主 `status = objective.status`；
4. 仅 `subjective` 非空 → 主 `status = subjective.status`。

- `status_label` 固定中文映射：`consistent`→`来源一致`、`conflicting`→`客观事实冲突`、`divergent_opinion`→`主观观点分歧`、`single_source`→`单一来源`、`empty`→`暂无证据`。
- **不设 `winner`/`merged_value` 等合并结论字段**；`citations` 永远含该组全部 `record_count` 条 `SourceCitation`（冲突各方一条不少），排序为 `evidence_time` 降序、`source_name` 升序、`evidence_id` 升序。`demo_only` 为全组皆 `is_demo=true`（空组 `false`）。

`SourceCitation`（固定 13 键，来自库内真实记录）：
`evidence_id, source_name, source_kind, source_url, source_ref, evidence_time, time_basis, evidence_type, value, value_label, summary, credibility, is_demo`。

`CrossCheckResponse`：
```json
{
  "ok": true,
  "filters": { "city": null, "name": null, "dimension": null, "limit": 50 },
  "total_groups": 0,
  "groups": []
}
```

---

## K5. 只读 HTTP 端点与 OpenAPI 契约

### `GET /api/evidence`（新增唯一 HTTP 端点）

- **薄 router**：`app/routers/evidence.py`，`app/main.py` additive import + `include_router`（不改其他 router 顺序与既有路径）。路由只读，**不调用 `current_user_optional`/`require_user` 也不写用户/事件表**（公开非个人数据，匿名可读）、不调 LLM、不写库。
- **Query 参数**：`city: str = ""`、`name: str = ""`、`dimension: str = ""`、`limit: str = "50"`（全部按字符串接收，strip 后处理）：
  - `city`/`name` strip 后为空串 → 传 `None`（不过滤）；非空 → 精确匹配过滤。
  - `dimension` strip 后非空且 `not in DIMENSIONS` → 返回 **HTTP 400**（`JSONResponse({"detail": ...}, status_code=400)` 或 `HTTPException(400)`），body `{"detail": "<可读原因>"}`。
  - `limit` strip 后尝试 `int(...)`：非整数、`bool` 不涉（query 为 str）、或 `int` 后 `< 1` 或 `> 200` → 返回 **HTTP 400**。
- **成功 200 响应**：`CrossCheckResponse` JSON（`groups` 按 `city, name, dimension` 字典序取前 `limit` 组，`total_groups` 为截取前过滤后的总组数）。
- **OpenAPI baseline**：`tests/baseline/openapi-baseline.json` **只允许增加 `/api/evidence` 的 GET 定义**（query 参数定义以 FastAPI 生成或手工冻结为准；冻结要求所有参数可选、默认值如上，无 `response_model` 时 response 200 schema 可为 `{}`，与仓库既有端点风格一致）。实施后必须 `git diff` 核验 baseline 只多 `/api/evidence`，`POST /api/chat` 及其他所有既有路径节点 diff 为空；`test_openapi_contract.py` 断言代码不改。

---

## K6. 前端「来源与交叉验证」面板契约（双路径、XSS 安全、零框架）

### DOM 与资源挂载

- **Vite 路径**：`web/chat.html`
  - `<head>` 内加 `<link rel="stylesheet" href="/src/evidence.css">`；
  - `<aside class="side-pane" id="trip">` 内加固定面板块（建议在 `known-info-block` 之后、画像块之前）：
    `<div class="side-block evidence-block"><h3>来源与交叉验证</h3><div id="source-evidence-panel" class="source-evidence-panel"><div class="empty">加载来源中…</div></div></div>`
  - `<script type="module" src="/src/evidence.js"></script>` 放在 `/src/known-info.js` 之后、`/src/app.js` 之前（或之后均可，但固定位置且在 body 末尾）；入口 HTML 文件名不变。
- **模板回落路径**：`app/templates/chat.html`
  - `<head>` 加 `<link rel="stylesheet" href="/static/evidence.css?v={{ ASSET_V }}">`；
  - `<aside class="side-pane">` 加同样 `id="source-evidence-panel"` 面板块；
  - `<script src="/static/evidence.js?v={{ ASSET_V }}"></script>`（带 `ASSET_V`，非 module）。
- **静态资源文件**：`web/src/evidence.{js,css}` 与 `app/static/evidence.{js,css}` 四个新文件；**不修改 `style.css`、`web/src/app.js`、`app/static/app.js`**。

### JS 模块契约（`web/src/evidence.js` 与 `app/static/evidence.js` 行为一致）

- 请求端点常量：固定请求 `/api/evidence`（如 `fetch('/api/evidence?limit=200', ...)` 或常量 `EVIDENCE_ENDPOINT = '/api/evidence'`）；只用 `GET`，不加 `Content-Type` 写头。
- 导出/纯函数（`web/src/evidence.js` 用 `export` 供 `node --test` import；`app/static/evidence.js` 在 IIFE 内定义同名内部函数，Node 测试以 `web/src/evidence.js` 为准）：
  - `escapeHtml(value) -> string`：把 `& < > " '` 全部转义（顺序先 `&`），用于**所有**插入 HTML 字符串的动态文本字段（`source_name/summary/value_label/source_ref` 等）。
  - `safeUrl(url, isDemo) -> string`：仅当 `url` 非空字符串且 strip 后以 `http://` 或 `https://` 开头、不含空白/控制字符时返回原 url；其他（含 `javascript:...`、`demo://...`）返回 `""`（`demo://` 不生成可点击链接，按出处文本展示）。
  - `statusLabel(status) -> string` / `statusBadgeClass(status) -> string`：5 状态映射中文标签与固定 CSS class（如 `ev-consistent`/`ev-conflicting`/`ev-divergent_opinion`/`ev-single_source`/`ev-empty`）。
  - `renderCitation(citation) -> string`：渲染单条来源卡片 HTML 字符串，**包含**来源名、`evidence_time` 与 `time_basis` 标签、`evidence_type` 标签、`credibility` 标签、结论文本（`value_label`/`summary`），以及：
    - `citation.is_demo === true` 时必含文字 **`演示`**（如 `<span class="ev-demo-badge">演示</span>`）；
    - `safeUrl` 非空时输出 `<a href="..." target="_blank" rel="noopener noreferrer">出处链接</a>`（`href` 属性值也经 `escapeHtml`）；`safeUrl` 为空但有 `source_ref` 时输出转义后的 `source_ref` 纯文本。
  - `renderDimensionGroup(group) -> string`：渲染一个维度交叉验证卡片 HTML 字符串，含 `dimension_label`、`status_label` 徽章；若 `objective.status` 与 `subjective.status` 都有有效内容（`!= "empty"`），同时展示 `客观口径：<objective.status_label>` 与 `主观口径：<subjective.status_label>` 两个小标签（使主状态取客观时主观分歧仍可见）；若 `demo_only` 为 `true` 额外显示提示文字含 `演示`（如「仅演示数据」）；`citations` 全量调用 `renderCitation` 依次输出（`group.citations.length` 个来源卡片，不截断前 N 条）；`group.status === "empty"` 或 `groups` 为空数组时由面板渲染明确空态文字含「暂无来源记录」。
- **浏览器自挂载**：仅当 `typeof document !== "undefined"` 时自执行初始化（找 `#source-evidence-panel` 存在才 fetch，404/网络异常在容器内显示可读错误文字，不抛未捕获异常、不影响页面其他模块）；请求路径字符串 `/api/evidence` 必须出现在两份 JS 中供静态契约测试核对。

---

## K7. 模型喂料、CLI 与隔离/离线契约

### CLI（`app/scripts/import_evidence.py`）

```text
python -m app.scripts.import_evidence --file data/evidence/demo-samples.json [--check-only]
```

- `--file` 必填（JSON 文件路径）；UTF-8（可含 BOM，`utf-8-sig`）读取失败或 JSON 解析失败 → 返回退出码 1（按 `invalid_payload` 错误输出，不抛裸栈）。
- `main(argv=None) -> int`；`--check-only` 只调 `validate_evidence_batch` 打印 `ok`、条目数与逐条错误，**绝不调 `import_evidence_batch`、绝不打开数据库**（顶层不调用 `connect()`）。正常模式调 `import_evidence_batch` 打印结果。成功（`ok=True`）退出码 `0`，否则 `1`。

### 模型喂料（`build_prompt_evidence_text` 与 `_facts_block`）

- `build_prompt_evidence_text(city: str, limit: int = 12) -> str`：只查该 `city` 证据；无记录/表不存在/异常 → 返回 `""`；非空文本必须包含首行标题 `【多源证据与来源`、每个入选组的 `source_name` 与 `evidence_time` 与 `credibility` 对应中文标签，冲突/分歧组来源行覆盖该组全部不同 `value` 至少各 1 条（上限每组 4 行，非冲突组 2 行），`is_demo` 来源行带 `演示` 字样，末尾带含「不得编造链接、日期或来源」的约束句；**不输出伪造 URL**。
- `app/services/agent_runtime.py` 只改 `BuiltinAgent._facts_block`：保持原 `try: facts = fetch_facts(...); return format_facts(facts) except Exception: return ""` 结构语义，在其返回值基础上拼接 `build_prompt_evidence_text(self.region)`；**当证据文本为空字符串时返回值与原 `base` 字节完全一致**；异常捕获不影响原 facts 返回。`test_agent_facts.py` 原断言不改并全绿。

### 隔离、离线与其他公开契约

- 所有测试与 CLI 校验默认零真实 LLM、零网络、零真实 `data/wtt.db`；测试用 `tests/conftest.py` 的临时库（`tmp_db` 已 `init_db()` 自动建新表）。
- `/api/chat` 9 字段、`/api/recommend`、`/api/itinerary` 响应 schema 不变；7 个入口 HTML 与 `assets/` 契约不变；`recommend.py`/`itinerary.py`/`guidance.py`/`profile.py`/`wtt_core/` 不改；不引爬虫或第三方新依赖。
