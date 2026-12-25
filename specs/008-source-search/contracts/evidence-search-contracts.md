# Contracts: 在线多源搜索与真实来源接入

**Feature**: `specs/008-source-search/` | **Date**: 2026-12-25

本文件冻结 008 的在线搜索适配、规范化/分级/规则、缓存、降级、HTTP 端点、前端与安全契约。定义与 [data-model.md](../data-model.md) 一致；对既有系统是最小 additive：`/api/chat` 等**所有既有 HTTP 路径 schema 零变化**，OpenAPI baseline 仅新增 `/api/evidence/search` 与 `/api/evidence/online-import` 两条路径，7 个前端入口与 `assets/` 不变。

---

## K1. 搜索适配器与结果规范化

- 适配器入口（`app/services/web_search.py`）：`TavilyProvider`（默认）实现 `search(query, max_results) -> list[OnlineCitation]` 或抛出映射后的 `UpstreamError(code)`；`search_with_cache(...)` 接受注入 `provider`（测试用 fake）与 `now`（测试用假时钟）。
- 上游请求：`POST {TAVILY_BASE_URL}/search`，头 `Authorization: Bearer {TAVILY_API_KEY}`、`Content-Type: application/json`；body `{"query": q, "search_depth": "basic", "max_results": n, "include_answer": false, "include_raw_content": false}`；超时 `WEB_SEARCH_TIMEOUT_SECONDS`（默认 10s），`follow_redirects=True`。
- 解析 `results`：逐条映射 `title/url/content/published_date` → `OnlineCitation` 9 键（见 data-model §2）；缺/非法 url 丢弃；按规范化 URL（去 fragment）去重保留首次；最多 `max_results` 条；按上游顺序（不重排）。
- 规范化细则：`title` strip ≤200（空 → host 兜底）；`snippet` strip ≤300；`site_name` = host 去 `www.`（≤100）；`published_date` 仅合法 ISO 日期/时间保留否则 `""`；`retrieved_at` = 服务端本次时间 ISO 秒级；`credibility/credibility_reason` 按 K2；`rule_matches` 按 K2。
- 上游异常映射：超时/传输错误 → `timeout`；429 → `rate_limited`；5xx 或 401/403/其他异常 → `upstream_error`；非 JSON/缺 `results` 列表 → `invalid_response`。**重试最多 1 次**（仅对 timeout/429/5xx，第 2 次仍失败即降级；401/403 不重试）。对外 message 固定中文短句，**不含**上游响应体、异常字符串、URL 查询串或 Key。

---

## K2. 可信度分级与结论规则（确定性纯函数）

- `credibility_for(url, title, snippet) -> (credibility, credibility_reason)`：按顺序——① host 以 `.gov.cn`/`.gov` 结尾或为 `gov.cn` → `high`「官方/政府域名」；② title+snippet 含 `本文由AI生成`/`内容由AI生成`/`AI生成`/`AI 生成` → `low`「含 AI 生成标识」；③ host ∈ `LOW_QUALITY_DOMAINS`（初始 `{"bk.taobao.com"}`）→ `low`「低质聚合站点」；④ 其余 → `medium`「OTA/媒体/社区站点」。同输入两次调用结果完全相同。
- `extract_rule_matches(title, snippet) -> list[RuleMatch]`（仅两条客观规则，歧义不产出）：
  - `ticket_free`：`FREE_RE = 免费开放|无需购票|不需(要)?门票|不收门票|免门票|免费进入|免费参观|免费游览`；`PAID_RE = 门票\s*[¥￥]?\s*\d+|(?<!无)需(要)?购票|购票入园|门票收费|收费开放|园中园收费|另行收费|门票价格`（R1 复审修订：去掉裸 `收费` 防「不收费/停车收费/园内交通收费」误判；`(?<!无)` 防「无需购票」误判收费）。仅 FREE 命中 → `free`；仅 PAID 命中 → `paid`；两者皆中或皆不中 → 不产出。
  - `level`：`re.findall(r"([1-5])\s*A\s*级", text, re.I)` 去重后恰 1 个 → `f"{n}A"`；0 或 ≥2 个不同 → 不产出。
  - 输出顺序固定 `ticket_free` 在前、`level` 在后；每个 `RuleMatch` 4 键含 label（来自 `evidence.DIMENSIONS`）。
- 不允许任何 LLM 调用或随机性参与分级/规则。

---

## K3. 缓存与刷新语义

- 内存缓存键 `(query.strip(), max_results)`；TTL 读 `config.WEB_SEARCH_CACHE_TTL_SECONDS`（默认 21600）。
- `search_with_cache(query, max_results=None, force_refresh=False, *, now=None, provider=None)`：
  - 规范化参数：`max_results` None → `config.WEB_SEARCH_MAX_RESULTS`；
  - 缓存有效（`now < expires_at`）且 `force_refresh=False` → 直接返回缓存内容，`from_cache=True`，`retrieved_at/expires_at` 保持原值，**不调用上游**；
  - 否则调用上游：成功（含 0 条）→ 写缓存，`from_cache=False`，`retrieved_at=now`、`expires_at=now+TTL`；降级/异常 → **不写缓存**（不覆盖已有未过期条目；不把失败当有效结果）。
- `clear_search_cache()` 清空内存缓存（测试 fixture 与运维用）。
- 响应必带 `from_cache`、`retrieved_at`、`expires_at`（降级时为 `null`）。

---

## K4. 降级与错误码

- `degraded.code` 固定 5 值：`not_configured`、`timeout`、`rate_limited`、`upstream_error`、`invalid_response`。
- `degraded.message` 固定中文短句（示例：`未配置在线搜索服务` / `在线搜索超时，请稍后再试` / `在线搜索请求过于频繁，请稍后再试` / `在线搜索暂时不可用，请稍后再试` / `在线搜索返回异常`）；**不包含** Key、上游 body、堆栈或内部路径。
- 未配置 Key：`not_configured`，**零网络调用**（测试断言 httpx 未被调用）；应用正常启动（不得因缺 `TAVILY_API_KEY` 抛错）。
- 成功但 0 条结果：`ok=true, citations=[], degraded=null`（不是降级；前端显示空态文案「本次未搜到相关公开来源」）。

---

## K5. HTTP 端点契约

### `GET /api/evidence/search`

- 追加于既有 `app/routers/evidence.py`；query 参数全部 `str` 接收、手动校验（非法返回 **400** 而非 422）：
  - `q`：strip 非空且长度 ≤200（空 → 400 `invalid_param`；超长 → 400）；
  - `max_results`：缺省/空 → `config.WEB_SEARCH_MAX_RESULTS`；否则须 `re.fullmatch(r"\d+", s)` 且 `1 ≤ int(s) ≤ 10`，否则 400；
  - `refresh`：strip 小写 ∈ `{"", "0", "1", "true", "false"}`，否则 400；`"1"/"true"` → 强制刷新。
- 限流：新 `SlidingWindowLimiter` 实例（匿名/登录两档，env `WEB_SEARCH_RATE_ANON_PER_MIN` 默认 10、`WEB_SEARCH_RATE_USER_PER_MIN` 默认 30；`current_user_optional` 判登录；超限 **429**）。
- 返回 **200** `SearchResponse` 7 键（成功与降级都 200，形状见 data-model §5.2）。只读（不写 DB；仅写内存缓存）。

### `POST /api/evidence/online-import`

- body JSON：`{city, name, citations}`；`citations` 1–10 条，每条采信 6 个输入键（`title/url/snippet/site_name/published_date/retrieved_at`），其余客户端字段忽略。
- 校验失败 → **400** `{"detail": [...]}`（错误项含 `index/field/code/message`，code ∈ `invalid_body/missing_field/invalid_url/invalid_time/out_of_range/too_many_citations/empty_citations`）；整批不导入。
- 成功 → **200** `OnlineImportResult` 7 键：`ok, count, inserted, updated, unchanged, skipped_unmatched, errors`；`count == inserted+updated+unchanged`（生成的 evidence item 数）；`skipped_unmatched` 为未产出任何 item 的 citation 数。
- 服务端重算：忽略客户端 `credibility/credibility_reason/rule_matches/dimension/value`；按 K2 生成证据项并经 `evidence.import_evidence_batch` 原子 upsert（同 URL 幂等）。
- 限流同上（429）；只写 `evidence_records`（`source_kind="web"`）。

### OpenAPI baseline

- 仅新增上述两条路径节点；`git diff` 核对无其他 path/components 变化；既有 `test_evidence_api.py:217-228` 的 paths 集合比较在 app 与 baseline 同步新增后仍通过；`test_openapi_contract.py` 不改断言。

---

## K6. 前端联网查询区契约（双路径、安全）

- 两份 JS（`web/src/evidence.js` 与 `app/static/evidence.js`）新增同名纯函数并保持一致：`credibilityLabel(level)`（`high→"高可信"`、`medium→"中可信"`、`low→"低可信"`，未知回退原值）、`renderOnlineCitation(c, index)`、`renderOnlineResults(resp)`；两份 JS 文本均含字面量 `/api/evidence/search` 与 `/api/evidence/online-import`。
- `web/src/evidence.js` 需 `export` 上述函数供 `web/tests/evidence-search.test.js` 导入；Node 环境不得执行 DOM/fetch。
- 面板 `#source-evidence-panel` 内新增联网子区（现有离线来源列表上方）：查询输入、城市输入、对象名输入、强制刷新 checkbox、按钮「联网搜索」与「保存可判定结论为证据」、状态行、在线结果容器；**不自动搜索**（仅在用户点击/提交后 fetch）。
- 展示：每条在线结果含标题（转义）、`site_name`、`credibilityLabel(credibility)` + `credibility_reason`、`retrieved_at`（以及 `published_date` 若有）、`snippet`（转义）、`rule_matches` 标签（如「是否免费：免费」）、安全外链（`safeUrl` + `target="_blank" rel="noopener noreferrer"`）；`from_cache=true` 显示「缓存结果 · 检索于 HH:MM」；`ok=false` 显示 `degraded.message`；空结果显示「本次未搜到相关公开来源」。
- 保存：把当前结果 citations（按 6 个输入键）与面板 `city`/`name` POST 到 `/api/evidence/online-import`；`city`/`name` 为空时前端提示必填、不发送请求；成功后重新拉取 `/api/evidence?limit=200` 刷新交叉验证区并显示导入摘要（插入/更新/跳过未判定条数）；失败显示可读错误。
- 不改 `web/src/app.js`、`app/static/app.js` 的渲染/流程逻辑（**B 并入后仅允许各加 1 行** `window.dispatchEvent(new CustomEvent('wtt:chat-result', { detail: d }));`，见 K8）；`style.css`、两份 `chat.html`、7 入口文件名不改；全部动态文本 `escapeHtml`、链接仅 `safeUrl` 放行。

---

## K7. 密钥、离线与契约边界

- `TAVILY_API_KEY` 只从环境/`.env` 读取（`app/core/config.py`）；出现在代码/测试/文档中的只是变量名与空示例（`.env.example` 中 `TAVILY_API_KEY=` 空值）；**任何响应/日志/异常/测试输出不得含 Key 原文**（真实联调任务须做 `leak_hits=[]` 扫描）。
- 默认测试：mock provider 或 `httpx.MockTransport`，零真实网络；未配置 Key 环境下全部测试通过；零真实 LLM 调用；测试前后 `data/wtt.db` 不存在或字节不变。
- 不改 `evidence.py` 除 `SOURCE_KINDS` 加 `"web": "在线检索"` 之外的行为；不建新表/迁移；不改 `/api/chat` 及既有契约；不抓整页全文、不绕过验证页/登录墙。
- 真实 Tavily 联调单独审批任务：调用上限 ≤3 次（≤3 credits）、失败即停、单次重试 ≤1、不碰 `data/wtt.db`（用临时库/不写库）、结果摘要与调用计数留档、Key 原文扫描零命中。

---

## K8. 对话助手联网搜索工具契约（B 并入，US4/FR-014–017）

### K8.1 工具定义与开关

- `app/services/tools.py` 的 `TOOLS` 追加 `web_search` 工具（`parameters.query: string` 必填，描述写明时效性调用条件与不调用条件）；`get_tools(has_itinerary: bool = False, allow_web_search: bool = False)`：`allow_web_search` 默认 False 时返回值与既有完全一致（既有测试不改）；仅 True 时包含 `web_search`。
- `orchestrator.py` 回复生成前：`allow_web_search = web_search.can_use_search()`（`bool(TAVILY_API_KEY.strip())`，测试可 monkeypatch config 或函数）→ 传入 `get_tools(..., allow_web_search=...)` 与 `_sanitize_tool_calls(..., allow_web_search=...)`。

### K8.2 服务端闸门（全部在代码侧，模型不可绕过）

1. **可用性**：`allow_web_search=False` → 模型拿不到工具；即便返回也被白名单丢弃。
2. **意图**：`_is_time_sensitive_intent(user_text)` 命中关键词集合 `{现在, 目前, 最新, 近期, 最近, 预约, 门票, 票价, 多少钱, 开放时间, 营业时间, 开门, 关门, 暂停, 关闭, 公告, 评价, 口碑}` 任一子串。
3. **参数**：`args.query` 须 str；strip 后非空；截断 ≤200 后写入 `tool_calls`；非 str/空 → 丢弃。
4. **每轮上限**：同一轮 `tool_calls` 中最多保留 1 个 `web_search`（第 2 个起丢弃）。
5. **数据边界**：`blocked`（不支持城市）分支同时过滤 `web_search`（与 `generate_itinerary` 同处理）；`_try_delegate` 行为不变（`tool_calls` 非空不接管，沿用既有条件）。
6. **预算**：`routers/chat.py` 执行前调 `web_search.consume_chat_budget(sid, uid)`：每会话 ≤ `WEB_SEARCH_CHAT_PER_SESSION`（默认 3）、登录用户每日（本地日期 `YYYY-MM-DD`）≤ `WEB_SEARCH_CHAT_PER_USER_DAY`（默认 20）；超限 → 不调用上游、不报错（`tool_calls` 仍可保留项供前端展示？——**契约**：预算超限时从 `conv.tool_calls` 中移除该 `web_search` 项或标记不执行均可，但**前端不得因此自动发起外部搜索**；统一实现：预算超限时 `routers/chat.py` 直接从 `result["tool_calls"]` 过滤掉该 `web_search` 项，避免前端误触发）。
7. **执行与缓存**：通过闸门后调 `web_search.search_with_cache(query, force_refresh=False)`；结果只进内存缓存（不写 DB、不追加响应字段）；上游降级/异常全部捕获不影响回复。

### K8.3 编排行为与契约不变式

- **模型调用次数不变**：仍是「抽取 + 回复」两次；不得为搜索增加第三次模型调用；被拦后 `reply` 与 `tool_calls` 双空且 `_raw_count>0` 时沿用既有「无 tools 重问」路径。
- **兜底回复**：`_fallback_reply` 对 `web_search` 返回固定话术「我帮你联网查一下最新的公开信息，来源链接见右侧「来源与交叉验证」。」；模型已有正文则保留正文。
- **响应字段**：`/api/chat` 9 字段集合与既有 OpenAPI schema 不变；`tool_calls` 项为 `{"name":"web_search","args":{"query":"..."}}`。
- **引导/接管/边界**：`web_search` 轮次 `tool_calls` 非空 → 与既有工具轮一致不进入 guided 兜底替换、不被机构接管；`blocked` 时过滤；不修改 `conv.profile` 或消息内容为搜索摘要。
- **回归**：`TAVILY_API_KEY` 默认空 → `allow_web_search=False` → `get_tools`/`_sanitize_tool_calls` 行为与改动前一致；既有 `tests/test_orchestrator.py`、`test_guidance_*`、`test_agent_*`、模拟 harness 等全部原样通过。

### K8.4 前端事件联动

- `web/src/app.js` 与 `app/static/app.js`：收到 `/api/chat` 响应后各加 1 行 `window.dispatchEvent(new CustomEvent('wtt:chat-result', { detail: d }));`（不得添加其他逻辑；不得含 `source-evidence-panel` 字符串，保持 007 契约测试通过）。
- `evidence.js`（两份）：挂载后 `window.addEventListener('wtt:chat-result', ...)`；若 `detail.tool_calls` 中存在 `name === 'web_search'` 且 `args.query` 非空 → 填入查询输入框并自动调用 `GET /api/evidence/search?q=<encodeURIComponent(query)>`（命中缓存，`from_cache=true` 不增上游调用）渲染结果与保存入口；不自动保存入库。
- `web/tests/evidence-search.test.js` 追加测试（或新增同文件用例）覆盖 `renderOnlineResults`/`renderOnlineCitation` 已定义行为；新增前端事件处理可用纯函数抽出（如 `extractChatSearchQuery(detail)`）以便 Node 测试。

### K8.5 离线测试与预算清理

- 新增 `tests/test_web_search_chat_tool.py`：假 LLM 返回 `web_search` tool_call（覆盖：可用+时效意图放行执行并响应 `tool_calls` 含该项且 9 字段集合不变；无 Key 不提供工具/被拦；无时效意图丢弃并走无 tools 重问；每轮多调用只留 1；query 空/超长清洗或丢弃；每会话超限不调上游且 `result["tool_calls"]` 不含该项；登录每日超限；缓存命中上游调用计数不增；`blocked` 不支持城市过滤；机构接管轮不被 web_search 抢；guided 轮不覆盖工具轮回复；模型空正文走兜底话术；上游失败不影响回复；`data/wtt.db` 不存在）。
- 测试 fixture 需 `clear_search_cache()` + `clear_chat_budget()`；预算/时钟可注入 `now` 或 monkeypatch 上限。
