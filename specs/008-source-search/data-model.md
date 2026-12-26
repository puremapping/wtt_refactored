# Phase 1 Data Model: 在线多源搜索与真实来源接入

**Date**: 2026-12-25 | **Feature**: `specs/008-source-search/`

本文件是 008 字段名、规则、错误码与接口 JSON 的**唯一权威定义**（tasks 与实现按此引用 `Entity.field`）。**不新增数据库表/迁移**：在线来源保存复用 007 `evidence_records`（`source_kind="web"`）；搜索缓存为进程内内存结构；`app/services/evidence.py` 仅 `SOURCE_KINDS` additive 增一项。

---

## 1. 配置常量（`app/core/config.py` additive）

| 配置名 | 默认值 | 说明 |
|---|---|---|
| `TAVILY_API_KEY` | `""`（空） | 只从环境/`.env` 读取；空 → 在线搜索降级 `not_configured`，不影响启动 |
| `TAVILY_BASE_URL` | `"https://api.tavily.com"` | 上游基址（末尾斜杠容错） |
| `WEB_SEARCH_CACHE_TTL_SECONDS` | `21600`（6 小时） | 短 TTL 缓存秒数（int） |
| `WEB_SEARCH_MAX_RESULTS` | `5` | 默认返回条数（1–10，越界按请求校验 400） |
| `WEB_SEARCH_TIMEOUT_SECONDS` | `10`（float） | 单次上游请求超时秒数 |
| `WEB_SEARCH_RATE_ANON_PER_MIN` | `10` | 匿名每分钟搜索/保存请求上限（router 读取） |
| `WEB_SEARCH_RATE_USER_PER_MIN` | `30` | 登录用户每分钟上限 |
| `WEB_SEARCH_CHAT_PER_SESSION` | `3` | 对话助手工具调用每会话（匿名/登录会话）最多搜索次数 |
| `WEB_SEARCH_CHAT_PER_USER_DAY` | `20` | 对话助手工具调用每登录用户每日最多搜索次数（按服务端本地日期） |

`.env.example` 同步加注释示例（`TAVILY_API_KEY=` 空值），不含真实 Key。

---

## 2. 在线来源引用 `OnlineCitation`（固定 9 键）

| 字段 | 类型/约束 | 来源与规则 |
|---|---|---|
| `title` | str，strip 后非空，≤200 | Tavily `title`（空则用 URL host 兜底，仍空则丢弃该条） |
| `url` | str，仅 `http://`/`https://`，≤500；去 `#fragment` 后作为去重键 | Tavily `url`；非 http(s) 丢弃 |
| `snippet` | str，≤300（超出截断加「…」或直接切片），可为空串 | Tavily `content`（strip） |
| `site_name` | str，≤100，非空 | URL host 去前导 `www.`（如 `gs.ctrip.com`、`www.xiaohongshu.com`→`xiaohongshu.com`、`wlt.sc.gov.cn`） |
| `published_date` | str，`""` 或合法 ISO 日期/日期时间（保留原字符串 strip） | Tavily `published_date`（若有且可解析，否则 `""`；**不用检索时间冒充**） |
| `retrieved_at` | str，ISO 日期时间（服务端本地 `datetime.now().isoformat(timespec="seconds")`） | 本次检索时间（缓存命中时保留原检索时间） |
| `credibility` | `high` / `medium` / `low` | 见 §3 可信度规则（服务端确定性计算） |
| `credibility_reason` | 非空中文短标签 | 见 §3（如「官方/政府域名」「含 AI 生成标识」「低质聚合站点」「OTA/媒体/社区站点」） |
| `rule_matches` | list，元素为 `RuleMatch`（可空 list） | 见 §4 结论规则（确定性，按 `dimension` 固定顺序） |

`RuleMatch`（固定 4 键）：`{ "dimension": "ticket_free", "dimension_label": "是否免费", "value": "free", "value_label": "免费" }`（`dimension/value` 必须是 007 `DIMENSIONS` 合法码；label 取自 `DIMENSIONS[dimension]["label"]` 与 `DIMENSIONS[dimension]["values"][value]`）。

去重与上限：同一规范化 `url` 只保留**首次出现**（按上游返回顺序）；结果列表最多 `max_results` 条。

---

## 3. 可信度规则 `credibility_for(url, title, snippet) -> (credibility, reason)`

按顺序命中第一条（确定性、无随机、无模型）：

| 顺序 | 条件 | credibility | reason |
|---|---|---|---|
| 1 | host 以 `.gov.cn` 或 `.gov` 结尾，或 host == `gov.cn` | `high` | `官方/政府域名` |
| 2 | `title + " " + snippet` 含 AI 生成标识（子串：`本文由AI生成`、`内容由AI生成`、`AI生成`、`AI 生成`） | `low` | `含 AI 生成标识` |
| 3 | host ∈ `LOW_QUALITY_DOMAINS`（常量集合，初始 `{"bk.taobao.com"}`） | `low` | `低质聚合站点` |
| 4 | 其他 | `medium` | `OTA/媒体/社区站点` |

- host 判断取小写；`www.` 前缀先剥离不影响规则（`www.wlt.sc.gov.cn` → `wlt.sc.gov.cn` 仍 `.gov.cn` 命中）。
- 规则 2 对 host 为政府域名不适用（顺序 1 先命中；AI 标识检查不覆盖官方）。

---

## 4. 结论规则 `extract_rule_matches(title, snippet) -> list[RuleMatch]`

输入文本 `text = title + " " + snippet`；只做两条客观维度规则，按 `ticket_free` → `level` 顺序输出；**歧义（同一维度可判出 ≥2 个不同 value）则不产出该维度 match**；不调 LLM、不做其他维度。

### 4.1 `ticket_free`（是否免费）

- 免费正则 `FREE_RE`：`免费开放|无需购票|不需(要)?门票|不收门票|免门票|免费进入|免费参观|免费游览`
- 收费正则 `PAID_RE`：`门票\s*[¥￥]?\s*\d+|(?<!无)需(要)?购票|购票入园|门票收费|收费开放|园中园收费|另行收费|门票价格`（R1 复审修订：去掉裸 `收费` 以免「不收费/未收费/停车收费/园内交通收费」误判为 `paid`；`(?<!无)` 避免「无需购票」被 `需购票` 子串误判）
- 判定：仅 `FREE_RE` 命中 → `free`；仅 `PAID_RE` 命中 → `paid`；**两者都命中 → 不产出**（例：「主街区免费开放，园中园收费」视为歧义）；都不命中 → 不产出。
- 命中 → `RuleMatch(dimension="ticket_free", dimension_label="是否免费", value="free"|"paid", value_label="免费"|"收费")`。

### 4.2 `level`（景区等级）

- 正则 `LEVEL_RE = r"([1-5])\s*A\s*级"`（`re.IGNORECASE`）；取全部命中数字去重集合。
- 恰 1 个不同等级 → `value=f"{n}A"`（如 `4A`，label 同码）；0 个或多个不同等级（如同时写 3A 与 4A）→ 不产出。
- `RuleMatch(dimension="level", dimension_label="景区等级", value="4A", value_label="4A")`。

---

## 5. 缓存与搜索响应

### 5.1 内存缓存条目（`web_search._CACHE`，进程内）

键 `(query.strip(), max_results)`（`max_results` 为生效后的 int）；值 `{ "citations": [OnlineCitation...], "retrieved_at": str, "expires_at": str }`。TTL 读取 `config.WEB_SEARCH_CACHE_TTL_SECONDS`；`expires_at = retrieved_at + TTL`。仅**成功**（含 0 条结果的成功）写缓存；降级/异常不写。`clear_search_cache()` 清空（测试与运维）。

### 5.2 `SearchResponse`（`GET /api/evidence/search` 200 响应）

```json
{
  "ok": true,
  "query": "宽窄巷子 门票 预约",
  "from_cache": false,
  "retrieved_at": "2026-12-25T14:32:00",
  "expires_at": "2026-12-25T20:32:00",
  "citations": [ { "...OnlineCitation 9 键..." } ],
  "degraded": null
}
```

降级响应（HTTP **200**，`ok=false`）：

```json
{
  "ok": false,
  "query": "宽窄巷子 门票 预约",
  "from_cache": false,
  "retrieved_at": null,
  "expires_at": null,
  "citations": [],
  "degraded": { "code": "not_configured", "message": "未配置在线搜索服务" }
}
```

`degraded.code` 固定集合（6 个）：`not_configured`、`timeout`、`rate_limited`、`upstream_error`、`invalid_response`、`empty_results`？——**空结果不是降级**：成功且 0 条时 `ok=true, citations=[], degraded=null`（前端显示「本次未搜到相关公开来源」）。故 `degraded.code` 固定 **5 个**：`not_configured`、`timeout`、`rate_limited`、`upstream_error`、`invalid_response`。`degraded.message` 固定中文短句，不透传上游内容或 Key。

`SearchResponse` 固定 **8 键**：`ok, query, from_cache, retrieved_at, expires_at, citations, degraded` — 数一下：ok(1) query(2) from_cache(3) retrieved_at(4) expires_at(5) citations(6) degraded(7) → **固定 7 键**（实现与测试按 7 键核对）。

---

## 6. 在线保存 `OnlineImportRequest / OnlineImportResult`

### 6.1 请求（`POST /api/evidence/online-import` body）

```json
{
  "city": "成都",
  "name": "宽窄巷子",
  "citations": [
    { "title": "...", "url": "https://...", "snippet": "...", "site_name": "gs.ctrip.com", "published_date": "", "retrieved_at": "2026-12-25T14:32:00" }
  ]
}
```

- 服务端只采信 citation 的 **6 个输入键**：`title, url, snippet, site_name, published_date, retrieved_at`（`published_date`/`snippet`/`site_name` 可空串，其余必填/格式校验同 §2）；**忽略/不接受**客户端传的 `credibility`、`credibility_reason`、`rule_matches`、`dimension`、`value`（服务端重算）。
- 校验：`city` strip 非空 ≤30；`name` strip 非空 ≤100；`citations` 为 list 且 1–10 条；每条 citation 按 §2 校验 url/title/snippet/site_name/published_date/retrieved_at（非法 → HTTP 400，`detail` 为错误列表 `[{index, field, message}]`，整批不导入）。
- 校验错误码（沿用可读 `message` + 固定短码，供测试断言）：`invalid_body`、`missing_field`、`invalid_url`、`invalid_time`、`out_of_range`、`too_many_citations`、`empty_citations`。

### 6.2 证据条目生成（服务端）

对每条 citation 重算 `credibility_for` 与 `extract_rule_matches`；对每个 `RuleMatch` 生成一条 007 `EvidenceInput`：

| EvidenceInput 字段 | 取值 |
|---|---|
| `city` / `name` | 请求的 `city` / `name`（strip 后） |
| `dimension` / `value` | 来自服务端重算的 `RuleMatch` |
| `evidence_type` | 固定 `"objective"`（只有两条客观规则会生成 item） |
| `summary` | `(snippet or title)` strip 后截断 ≤200 |
| `source_kind` | `"web"`（在线检索；`evidence.py` `SOURCE_KINDS` 新增键） |
| `source_name` | `site_name`（空则取 url host，仍空用 `url` 截 100） |
| `source_url` | `url`（http(s)，≤500） |
| `source_ref` | `""` |
| `evidence_time` | 合法 `published_date` 存在 → 原值；否则 `retrieved_at` |
| `time_basis` | 有 `published_date` → `"published"`；否则 `"collected"` |
| `credibility` | 服务端重算值（`high/medium/low`） |
| `is_demo` | `False`（必须；与 `source_kind=="web"` 一致规则要求 `is_demo==False`） |

未命中任何规则的 citation → `skipped_unmatched += 1`，不生成 item。生成后调 `evidence.import_evidence_batch({"version": "1.0", "items": items})`（单事务原子 upsert；唯一键 `(city,name,dimension,source_name,source_url,source_ref)` 使同 URL 重复保存幂等）。

### 6.3 响应 `OnlineImportResult`（固定 8 键）

```json
{ "ok": true, "count": 2, "inserted": 1, "updated": 0, "unchanged": 1, "skipped_unmatched": 1, "errors": [] }
```
数键：ok(1) count(2) inserted(3) updated(4) unchanged(5) skipped_unmatched(6) errors(7) → **固定 7 键**。`count = len(citations)`（输入条数）；`inserted+updated+unchanged = 实际生成并导入的 item 数 = count - skipped_unmatched`（每条 citation 最多 2 个规则命中（ticket_free+level）时 item 数可能 > citation 数！注意：`count` 定义为 **生成的 evidence item 条数** 更准确。修订：`count = len(items)` 生成 item 数；响应另加 `citations_count`? 保持 7 键简单：`count` 表示**生成的 evidence item 条数**，`skipped_unmatched` 表示未产出任何 item 的 citation 条数。文档写清：`count == inserted+updated+unchanged`）。

---

## 7. HTTP 端点与错误码

### 7.1 `GET /api/evidence/search`

| 参数（query, str 接收） | 校验 | 默认 |
|---|---|---|
| `q` | strip 后非空，长度 ≤200 | 无（必填） |
| `max_results` | strip 后空 → 用配置默认；否则纯整数且 1–10（`re.fullmatch(r"\d+", s)` 且 int 范围） | `config.WEB_SEARCH_MAX_RESULTS`（5） |
| `refresh` | strip 后小写 ∈ `{"", "0", "1", "true", "false"}`；`"1"/"true"` → 强制刷新 | `"0"` |

- 参数非法 → HTTP **400** `{"detail": "可读原因"}`（不 422）。
- 限流超限 → HTTP **429**（复用 `SlidingWindowLimiter`）。
- 正常/降级 → HTTP **200**（形状见 §5.2）。

### 7.2 `POST /api/evidence/online-import`

- body 非 JSON / 非 dict / 字段校验失败 → HTTP **400** `{"detail": [...]}` 或 `{"detail": "..."}`（测试按具体用例断言可读 detail 存在即可）。
- 限流超限 → 429。
- 成功 → HTTP **200** `OnlineImportResult`（§6.3）。

### 7.3 OpenAPI baseline

`tests/baseline/openapi-baseline.json` **仅新增** `/api/evidence/search`（get）与 `/api/evidence/online-import`（post）两个节点；其余所有 paths、components 与 HEAD 深度相等。既有 `/api/chat`、`/api/evidence` 等 schema 不变。

---

## 8. 前端契约要点（详见 contracts K6）

- 两份 JS（`web/src/evidence.js` ES module 与 `app/static/evidence.js` IIFE）新增并导出/定义同名函数：`credibilityLabel(level)`、`renderOnlineCitation(c, index)`、`renderOnlineResults(resp)`；含端点字面量 `/api/evidence/search` 与 `/api/evidence/online-import`。
- 面板内新增联网查询区（输入框/城市/对象名/强制刷新/搜索按钮/保存按钮/状态区/结果区），全部动态文本 `escapeHtml`、链接 `safeUrl` + `rel="noopener noreferrer"`；不自动发起搜索。
- 不改 `web/src/app.js`、`app/static/app.js`、`style.css`、两份 `chat.html`、7 入口文件名。

---

## 9. 字段约束索引（Entity.field，供 tasks 精确引用）

- **Config**：`Config.TAVILY_API_KEY`（str 默认空，不入日志/响应/仓库）、`Config.TAVILY_BASE_URL`、`Config.WEB_SEARCH_CACHE_TTL_SECONDS`、`Config.WEB_SEARCH_MAX_RESULTS`、`Config.WEB_SEARCH_TIMEOUT_SECONDS`、`Config.WEB_SEARCH_RATE_ANON_PER_MIN`、`Config.WEB_SEARCH_RATE_USER_PER_MIN`。
- **OnlineCitation**（9 键）：`OnlineCitation.title`、`OnlineCitation.url`、`OnlineCitation.snippet`、`OnlineCitation.site_name`、`OnlineCitation.published_date`、`OnlineCitation.retrieved_at`、`OnlineCitation.credibility`、`OnlineCitation.credibility_reason`、`OnlineCitation.rule_matches`。
- **RuleMatch**（4 键）：`RuleMatch.dimension`、`RuleMatch.dimension_label`、`RuleMatch.value`、`RuleMatch.value_label`。
- **SearchResponse**（7 键）：`SearchResponse.ok`、`SearchResponse.query`、`SearchResponse.from_cache`、`SearchResponse.retrieved_at`、`SearchResponse.expires_at`、`SearchResponse.citations`、`SearchResponse.degraded`；`Degraded.code`（5 值）/`Degraded.message`（固定中文短句、无上游原文/无 Key）。
- **OnlineImportRequest**：`OnlineImportRequest.city`（≤30 非空）、`OnlineImportRequest.name`（≤100 非空）、`OnlineImportRequest.citations`（list 1–10，每项 6 个输入键）；服务端忽略 `credibility/credibility_reason/rule_matches/dimension/value` 客户端值。
- **OnlineImportResult**（7 键）：`OnlineImportResult.ok`、`OnlineImportResult.count`（生成 item 数 == inserted+updated+unchanged）、`OnlineImportResult.inserted`、`OnlineImportResult.updated`、`OnlineImportResult.unchanged`、`OnlineImportResult.skipped_unmatched`、`OnlineImportResult.errors`。
- **Evidence 映射**：`source_kind="web"`（`evidence.SOURCE_KINDS` 新键）、`is_demo=False`、`evidence_type="objective"`、`time_basis ∈ {"published","collected"}`、`credibility ∈ {"high","medium","low"}`、`evidence_time` 合法 ISO、`summary` ≤200、`source_name` ≤100、`source_url` ≤500 http(s)、`source_ref=""`。
- **HTTP 校验错误码**（400 detail 项）：`invalid_body`、`missing_field`、`invalid_url`、`invalid_time`、`out_of_range`、`too_many_citations`、`empty_citations`、`invalid_param`（`q`/`max_results`/`refresh` 非法统一用 `invalid_param` 可读 detail）。
- **缓存**：`CacheEntry.key = (query.strip(), max_results)`、`CacheEntry.citations`、`CacheEntry.retrieved_at`、`CacheEntry.expires_at`。

---

## 10. 对话助手联网搜索工具与预算（B 并入，FR-014–017 / K8）

### 10.1 工具定义（`app/services/tools.py`）

- `web_search`（追加进 `TOOLS`）：
  - `parameters`：`{"type":"object","properties":{"query":{"type":"string","description":"简短中文搜索词，包含城市/景点名与想查的事项，≤200 字"}},"required":["query"]}`。
  - `description` 明确调用条件（时效性外部信息：现在/最新/预约/门票/票价/开放时间/营业时间/近期评价/公告等）与不调用条件（闲聊、描述需求、排行程、生成/修改行程）。
- `get_tools(has_itinerary: bool = False, allow_web_search: bool = False) -> list`：仅当 `allow_web_search is True` 时才包含 `web_search`；默认 False 时返回值与 007 时点逐项相等（既有测试零变化）。

### 10.2 服务端闸门（`policies.py` / `orchestrator.py` / `routers/chat.py`）

| 闸门 | 规则 | 位置 |
|---|---|---|
| G1 可用性 | `allow_web_search = web_search.can_use_search()`（`TAVILY_API_KEY` 非空；测试可 monkeypatch）；False 时不向模型提供工具 | `orchestrator.py` 回复生成前 |
| G2 意图 | `_is_time_sensitive_intent(user_text)` 关键词命中：`现在`、`目前`、`最新`、`近期`、`最近`、`预约`、`门票`、`票价`、`多少钱`、`开放时间`、`营业时间`、`开门`、`关门`、`暂停`、`关闭`、`公告`、`评价`、`口碑`（任一子串命中即通过） | `policies._sanitize_tool_calls` |
| G3 参数 | `args.query` 须 str，strip 非空，截断 ≤200；否则丢弃 | 同上 |
| G4 每轮上限 | 同轮 `web_search` 最多保留 1 个（多余丢弃） | 同上 |
| G5 数据边界 | `blocked`（不支持城市）时从 `tool_calls` 过滤 `web_search`（与 `generate_itinerary` 同处理） | `orchestrator.py` blocked 分支 |
| G6 预算 | 执行前 `consume_chat_budget(sid, uid)`：每会话 ≤ `WEB_SEARCH_CHAT_PER_SESSION`(3)、登录用户每日 ≤ `WEB_SEARCH_CHAT_PER_USER_DAY`(20)；超限返回 False → 不调上游、不报错 | `routers/chat.py` 工具执行循环 |
| G7 缓存优先 | 执行 `search_with_cache(query, force_refresh=False)`；同查询 6h 内不重复计费 | `routers/chat.py` |

- `_sanitize_tool_calls(tool_calls, user_text, has_itinerary, allow_web_search=False)`：新参数默认 False（既有调用签名兼容）；新增 `elif name == "web_search": ...` 分支按 G2–G4 判定。
- `_fallback_reply(tool_calls, conv)`：新增 `web_search` 分支 → 固定话术「我帮你联网查一下最新的公开信息，来源链接见右侧「来源与交叉验证」。」。
- `web_search.can_use_search() -> bool`：`bool(config.TAVILY_API_KEY.strip())`（测试 monkeypatch config 即可）。
- `web_search.consume_chat_budget(session_id, user_id=None, *, now=None) -> bool`：进程内 dict 计数（`_CHAT_BUDGET`，带锁）；键 `session:<sid>` 计数上限 `WEB_SEARCH_CHAT_PER_SESSION`，`user:<uid>:<YYYY-MM-DD>` 计数上限 `WEB_SEARCH_CHAT_PER_USER_DAY`（`uid` 为 None 只查会话档）；超限返回 False 且不增计数；`clear_chat_budget()` 供测试。
- **不新增响应字段**：`/api/chat` 仍为既有 9 字段（`session_id, reply, profile, summary, turn, ready, tool_calls, logged_in, delegated_to`）；`tool_calls` 项形如 `{"name": "web_search", "args": {"query": "..."}}`（可选保留既有 `forced` 语义不适用）；不新增模型调用（仍为抽取 + 回复两次）。
- **前端联动**：`app.js`（两份各 1 行）在 chat 响应后 `window.dispatchEvent(new CustomEvent('wtt:chat-result', { detail: d }));`；`evidence.js` 监听 `wtt:chat-result`：若 `detail.tool_calls` 含 `name==="web_search"` 且 `args.query` 非空 → 填查询框并 `GET /api/evidence/search?q=<encodeURIComponent(query)>`（命中缓存）渲染结果，展示/保存沿用 §8/K6 规则。
- **Entity.field 补充**：`WebSearchToolCall.name`（固定 `"web_search"`）、`WebSearchToolCall.args.query`（str 非空 ≤200）、`ChatSearchBudget.session_key` / `ChatSearchBudget.user_day_key`、`Config.WEB_SEARCH_CHAT_PER_SESSION`、`Config.WEB_SEARCH_CHAT_PER_USER_DAY`、`ChatEvent.detail.tool_calls`（前端事件载荷，既有 `/api/chat` 响应对象）。
