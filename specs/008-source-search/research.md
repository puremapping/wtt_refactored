# Phase 0 Research: 在线多源搜索与真实来源接入

**Date**: 2026-12-25 | **Feature**: `specs/008-source-search/` | **Spec**: [spec.md](./spec.md)

所有技术未知项已由 orchestrator 在本地只读核对代码、并用一次真实搜索/读取探针（`Temp/opencode/search-probe/probe-result.json`）与官方价目页解决；未派外部调研 agent（无新框架选型）。代码事实来源：`app/core/config.py`（`.env` 加载、配置常量风格）、`app/services/evidence.py`（`SOURCE_KINDS`/`DIMENSIONS`/`import_evidence_batch`/`build_cross_checks`）、`app/routers/evidence.py`（007 只读路由）、`app/core/ratelimit.py` 与 `app/routers/chat.py`（`SlidingWindowLimiter` 用法）、`web/src/evidence.js`/`app/static/evidence.js`（007 面板与纯函数）、`tests/test_evidence_model.py`（非法枚举样例 `weird_kind`）、`tests/test_evidence_api.py:217-228`（paths 比较口径）、`app/scripts/import_chengdu.py`（`httpx` 用法先例）。

---

## R1. 搜索适配器：服务端调用 Tavily REST API（`httpx`），适配器可替换

### Decision

新模块 `app/services/web_search.py` 提供 `search_with_cache(query, max_results=None, force_refresh=False, *, now=None, provider=None)`；默认 provider 为 `TavilyProvider`（可用 `provider` 参数注入 mock 供测试）：
- `POST {TAVILY_BASE_URL}/search`（默认 `https://api.tavily.com/search`），头 `Authorization: Bearer <TAVILY_API_KEY>`、`Content-Type: application/json`；body `{"query": q, "search_depth": "basic", "max_results": n, "include_answer": false, "include_raw_content": false}`（basic 1 credit/次；不取 raw_content 以控成本并遵守「不存全文」）。
- 解析响应 `results: [{title, url, content, score, published_date?}]`；防御式 `.get`；缺 `url` 或 `url` 非 http(s) 的条目丢弃。
- 用项目已有 `httpx.Client`（同步，与 `import_chengdu.py` 一致），`timeout=WEB_SEARCH_TIMEOUT_SECONDS`（默认 10s），`follow_redirects=True`；客户端/传输可通过参数注入（测试用 `httpx.MockTransport` 或 fake provider，零真实网络）。
- 上游错误统一映射：`timeout`（TimeoutException/TransportError）、`rate_limited`（429）、`upstream_error`（5xx/其他异常/401/403 统一为「搜索服务暂不可用」不区分鉴权细节）、`invalid_response`（非 JSON/缺 `results`）；对外只给中文可读 `message`，**不透传上游响应体或异常字符串**。

### Rationale

- 用户已选定 Tavily 并写入 `.env`（免费 1,000 credits/月，basic 搜索 1 credit/次；接口简单、返回标题/链接/摘要/发布时间）。
- 实测（`Temp/opencode/search-probe`）：后端裸 `httpx` 直连携程 302 到验证页拿不到正文；小红书虽本次可读但不稳定；而**搜索服务自身返回的摘要**（`content`）已包含可用的票价/预约/点评信息——因此搜索 API 是唯一稳定且合规的实时来源；适配器抽象便于日后换博查等。
- 由服务端代调而非前端直连：Key 不进浏览器，且可统一做缓存、限流、重试、降级与审计。

### Alternatives considered

- **前端直连 Tavily**：Key 暴露在浏览器，无法服务端缓存/限流/脱敏。**否决**。
- **后端硬抓搜索到的网页全文**（携程/小红书直连）：实测携程直接 302 验证页；绕过反爬合规风险高、稳定性差。**否决**为默认行为（且本期不做任何正文直抓）。
- **只做离线快照导入**：用户明确否掉（「A 会腐烂，完全丧失搜索的意义」）。**否决**。

---

## R2. 规范化、可信度分级与确定性结论规则

### Decision

**规范化（`normalize_citation`）**：从 Tavily 结果映射为固定 9 键 `OnlineCitation`：`title`（strip，≤200）、`url`（http/https，去 `#fragment`，作为去重键）、`snippet`（`content` strip，截断 ≤300）、`site_name`（host 去 `www.`，≤100）、`published_date`（有效 ISO 日期/日期时间则保留，否则 `""`）、`retrieved_at`（本次检索 ISO 时间）、`credibility`、`credibility_reason`、`rule_matches`。按 URL 去重、最多 `max_results`（默认 5，允许 1–10）。

**可信度规则（`credibility_for(url, title, snippet)`，确定性、按顺序命中）**：
1. host 以 `.gov.cn` 或 `.gov` 结尾（或等于 `gov.cn`）→ `high`，理由「官方/政府域名」；
2. title+snippet 含 AI 生成标识（子串 `本文由AI生成`、`内容由AI生成`、`AI生成`、`AI 生成`）或 host ∈ `LOW_QUALITY_DOMAINS`（初始集合 `{"bk.taobao.com"}`，可常量扩展）→ `low`，理由「含 AI 生成标识」/「低质聚合站点」；
3. 其余 → `medium`，理由「OTA/媒体/社区站点」。

**结论规则（`extract_rule_matches(title, snippet)`，只看 `title + " " + snippet`）**：
- `ticket_free`：免费正则 `免费开放|无需购票|不需(要)?门票|不收门票|免门票|免费进入|免费参观|免费游览`；收费正则 `门票\s*[¥￥]?\s*\d+|需(要)?购票|购票入园|门票收费|收费开放|门票价格`。仅免费命中 → `free`（免费）；仅收费命中 → `paid`（收费）；两者都命中 → **歧义，不产出**（如「主街区免费、园中园收费」）。
- `level`：正则 `([1-5])\s*A\s*级`（忽略大小写）；命中等级集合去重后恰 1 个 → `nA`；多个不同等级 → 不产出。
- 每条 match 为 `{dimension, dimension_label, value, value_label}`（label 取自 007 `DIMENSIONS`，与面板展示一致）。
- 不做其他维度规则（`crowd`/`transport`/`experience` 语义模糊不做自动判定）；不调用 LLM。

### Rationale

- 用实测到的真实网页文案校验规则：携程页「免费开放 无需购票」→ `free`；新浪 AI 稿「本文由AI生成」→ `low`；新闻/LyrikTrip 对「预约」说法不一但无规则可判 → 只展示不硬判，避免误造冲突。
- 可信度按域名/AI 标识这类**公开可见、可解释**的特征分级，满足 FR-013 可解释性，不用黑箱模型打分。
- 歧义不判是保守正确性底线（007 的交叉验证冲突必须来自真实相反结论，不能来自规则误抽）。

### Alternatives considered

- **用 LLM 从摘要抽结构化结论**：增加模型成本与不确定性、违背「默认不新增 LLM 调用」；**否决**（未来如需要单独评估）。
- **用语义相似度/中文分词判冲突**：不可复算且易误判；**否决**。
- **所有摘要都强塞一个 dimension/value**：会制造假冲突与脏证据；**否决**（未命中只展示）。

---

## R3. 缓存：进程内 TTL 缓存（默认 6 小时）+ 强制刷新 + 失败不缓存

### Decision

- `web_search.py` 模块级 `_CACHE: dict[tuple[str,int], dict]` + `threading.Lock`；键 `(query.strip(), max_results)`；条目 `{citations, retrieved_at, expires_at}`；TTL 读取 `config.WEB_SEARCH_CACHE_TTL_SECONDS`（默认 `21600` 秒，可在测试中 monkeypatch 配置或用注入 `now` 验证过期）。
- `search_with_cache(..., force_refresh=False, now=None)`：未过期且未强制刷新 → 返回缓存（`from_cache=True`，原 `retrieved_at/expires_at`，不调上游）；否则调上游，成功写缓存（`from_cache=False`）；上游降级/失败**不写缓存**（并保留旧缓存或清空该键？决定：失败时删除该键以避免继续命中过期旧值？——若旧值已过期自然不命中；若强制刷新失败，保留现有未过期缓存不动并返回降级提示，避免把可用旧缓存弄丢。实现：仅成功时覆盖；过期键视为不存在）。
- `clear_search_cache()` 供测试与运维（如 key 轮换后）。
- 响应永远带 `from_cache`、`retrieved_at`、`expires_at`；前端据此显示「缓存结果 · 检索于 HH:MM」或「刚刚检索」。

### Rationale

- 单进程同源部署（constitution Additional Constraints），内存缓存最简单、无迁移、无 DB 写入；重启清空可接受（缓存只为省配额，不是数据持久化）。
- 失败不缓存避免把一次故障放大为 TTL 内的持续错误。

### Alternatives considered

- **DB 缓存表**：多一张表/迁移与清理任务，收益为零（单进程、6h TTL、重启清空可接受）。**否决**。
- **持久化文件缓存**：会出现「陈旧快照」回潮，与用户反对的 A 方案边界模糊。**否决**。
- **无缓存**：每次查询都花 1 credit 且上游限流风险高。**否决**。

---

## R4. 在线来源入库：复用 `evidence_records` + `source_kind="web"` 枚举扩展，服务端重算一切结论字段

### Decision

- `app/services/evidence.py` 的 `SOURCE_KINDS` additive 增 `"web": "在线检索"`（仅此 1 行；校验逻辑 `source_kind in SOURCE_KINDS` 自动接受；`is_demo == (source_kind=="demo")` 规则使 `web` 必须 `is_demo=False`；`test_evidence_model.py` 非法枚举样例是 `weird_kind`，不受影响）。
- `web_search.online_import(city, name, citations) -> dict`：
  - 校验 `city`（≤30 非空）、`name`（≤100 非空）、`citations`（list 1–10）；逐条校验 citation 结构（`url` http(s) ≤500、`title` ≤200 非空、`snippet` ≤300、`site_name` ≤100（空则取 host）、`published_date` 合法 ISO 或空、`retrieved_at` 合法 ISO 时间）。
  - **不采信**客户端传的 `credibility`/`rule_matches`/`dimension`/`value`；服务端重新跑 `credibility_for` 与 `extract_rule_matches`。
  - 对每个 citation 的每个 rule match 生成一条 007 `EvidenceInput`：`city, name, dimension, value, summary=(snippet or title)[:200], source_kind="web", source_name=site_name or host, source_url=url, source_ref="", evidence_time=(valid published_date ? published_date : retrieved_at), time_basis=(published_date ? "published" : "collected"), credibility=重算值, is_demo=False, evidence_type="objective"`。
  - 未命中任何规则的 citation → 计入 `skipped_unmatched`，不生成 item。
  - 调用 `evidence.import_evidence_batch({"version":"1.0","items": items})`（原子 upsert，唯一键 `(city,name,dimension,source_name,source_url,source_ref)` 天然按 URL 幂等；同 URL 重存只 `unchanged`/`updated`）。
  - 返回 `{ok, count, inserted, updated, unchanged, skipped_unmatched, errors}`（`ok=False` 时 errors 透传校验错误）。

### Rationale

- 不新增表：在线来源与官方/人工/演示来源共享 007 交叉验证、排序与展示；`citations` 全量保留冲突方。
- `source_kind="web"` 让「在线检索」与 `official/manual/demo` 可区分，`is_demo=False` 诚实表示真实网页来源（不冒充官方公告）。
- 服务端重算结论/可信度防止客户端伪造证据值或洗白低质来源。

### Alternatives considered

- **新建 `online_citations` 表存未判定摘要**：多一套存储/查询/清理，且与 007 交叉验证割裂；**否决**（未命中规则的引用只在搜索响应与 6h 缓存中展示，不入库）。
- **让前端传 dimension/value**：可被伪造脏证据；**否决**。
- **新增 `dimension="general"` 之类通用值**：污染 007 交叉验证语义与既有维度校验；**否决**。

---

## R5. 端点与前端：`GET /api/evidence/search` + `POST /api/evidence/online-import`（追加进现有 `routers/evidence.py`）；前端扩展 007 面板

### Decision

- **`GET /api/evidence/search`**（只读 + 上游调用 + 内存缓存，无 DB 写）：
  - query 参数按 `str` 接收：`q`（必填 strip 非空 ≤200，否则 400）、`max_results`（可选，缺省用 `config.WEB_SEARCH_MAX_RESULTS`；纯数字且 1–10，否则 400）、`refresh`（`"0"/"1"/"true"/"false"/""`，其他 400；真值 → `force_refresh=True`）。
  - 返回 HTTP 200：`SearchResponse`（成功 `ok:true` + 9 键 citations + `from_cache/retrieved_at/expires_at`；降级 `ok:false, citations:[], degraded:{code,message}`，HTTP 仍 200 由前端展示提示）。
  - 限流：复用 `app/core/ratelimit.py::SlidingWindowLimiter`（参考 `chat.py` 的匿名/登录双限流器写法，`current_user_optional` 区分）：新增 env `WEB_SEARCH_RATE_ANON_PER_MIN`（默认 10）、`WEB_SEARCH_RATE_USER_PER_MIN`（默认 30）；超限 429。
- **`POST /api/evidence/online-import`**（唯一新增写面）：
  - body JSON `{city, name, citations: [...]}`；参数/结构错误 → 400 `{"detail": [...]}`（可读错误列表，含 `index/field/message`）；`citations` >10 或空 → 400。
  - 调 `web_search.online_import`；200 返回结果对象（`ok/inserted/updated/unchanged/skipped_unmatched/count/errors`）。
  - 共用同一限流器；只写 `evidence_records`，不写用户/行为表。
- **OpenAPI baseline**：仅在 `paths` 追加 `/api/evidence/search`（GET）与 `/api/evidence/online-import`（POST）两节点，其余 paths/components 深度不变（007 D15 的深度比对脚本方法复用；`test_evidence_api.py:217-228` 的 paths 集合比较在 app 与 baseline 同步新增后仍通过）。
- **前端**（扩展 `web/src/evidence.js` + `app/static/evidence.js` 及对应 CSS）：
  - 在 `#source-evidence-panel` 顶部（现有来源列表之前）渲染「联网查最新来源」子区：输入 `query`、输入 `city`/`name`（保存为证据需要）、勾选「强制刷新」、按钮「联网搜索」、按钮「保存可判定结论为证据」、状态行与在线结果列表；首次渲染不自动联网（只读不花配额）。
  - 纯函数导出（两份 JS 同名实现）：`credibilityLabel(level)`（high→「高可信」、medium→「中可信」、low→「低可信」）、`renderOnlineCitation(c, index)`、`renderOnlineResults(resp)`（含 `degraded` 文案、空结果空态、缓存/刚刚检索标记、rule_matches 标签）；全部动态字段过 `escapeHtml`、链接过 `safeUrl` + `rel="noopener noreferrer"`；保存成功后重新拉 `/api/evidence?limit=200` 刷新交叉验证区。
  - 不改 `app.js`、`style.css`、两份 `chat.html`、7 入口；不新增页面。

### Rationale

- 沿用 007 的 `evidence.py` 路由文件与前端 `evidence.js` 双路径模块，改动最小、无新入口、无 `main.py` 改动。
- 搜索 GET 不写库（只读语义，除了内存缓存）；保存是显式用户动作 POST，边界清楚、可限流、可单测。
- 拒绝在前端直连搜索 API：Key 安全 + 统一缓存/限流。

### Alternatives considered

- **合并在一个 POST 端点里搜索+自动保存**：读操作隐式写库、容易在用户只是查看时产生脏证据；**否决**（拆成 GET 搜索 + POST 显式保存）。
- **新增独立 `routers/web_search.py` 并改 `main.py`**：多改共享文件，收益低；**否决**（追加到现有 evidence router）。
- **前端自动跟随每次聊天搜索**：涉及改 `app.js` 与每轮花配额/延迟；**否决**（按需手动触发，面板内输入）。

---

## R6. 密钥、配置与降级

### Decision

- `app/core/config.py` additive：
  - `TAVILY_API_KEY = os.environ.get("TAVILY_API_KEY", "")`
  - `TAVILY_BASE_URL = os.environ.get("TAVILY_BASE_URL", "https://api.tavily.com")`
  - `WEB_SEARCH_CACHE_TTL_SECONDS = int(os.environ.get("WEB_SEARCH_CACHE_TTL_SECONDS", "21600"))`
  - `WEB_SEARCH_MAX_RESULTS = int(os.environ.get("WEB_SEARCH_MAX_RESULTS", "5"))`
  - `WEB_SEARCH_TIMEOUT_SECONDS = float(os.environ.get("WEB_SEARCH_TIMEOUT_SECONDS", "10"))`
  - 速率限制在 router 内按 `chat.py` 方式读取 env（默认 10/30）。
- `.env.example` 增注释段（`TAVILY_API_KEY=` 空值 + 申请地址 `https://tavily.com/` 说明），不含真实 Key。
- 未配置 Key 时不阻塞启动（与 `SECRET_KEY` 不同）；`search_with_cache` 返回 `degraded.code="not_configured"`，零网络调用。
- 所有对外错误 message 固定中文短句（如「未配置在线搜索服务」「在线搜索暂时不可用，请稍后再试」「在线搜索请求过于频繁，请稍后再试」），不透传上游 body/异常/URL/Key。
- 真实联调（单独审批任务）：用 `.env` 的真实 Key 跑 ≤3 次真实查询，记录结果摘要与调用次数，输出/日志/证据文件做 Key 原文扫描 `leak_hits=[]`，失败即停。

### Rationale

- 与既有 `GLM_API_KEY`/`AMAP_KEY` 配置风格一致（`os.environ.get`，缺失给空串）；用户已把 Key 写入 `.env`（`.env` 被 gitignore）。
- 不把 Key 放 `SECRET_KEY` 那种启动硬校验，是因为在线搜索是可选增强，缺失时应优雅降级而非阻塞整个应用。

### Alternatives considered

- **Key 缺失时启动报错**：会破坏无 Key 环境（CI、默认测试、普通部署）；**否决**。
- **把 Key 写进 `app/core/config.py` 默认值**：泄漏风险；**否决**。

---

## R7. 对话助手自动联网搜索（用户选 B 并入）：复用既有工具链 + 服务端四道闸，不加第三次模型调用

### Decision

在既有对话工具调用机制上做最小 additive：
- `app/services/tools.py`：`TOOLS` 加 `web_search` 工具（参数 `query` string 必填，描述限定「仅在用户问**时效性/事实性外部信息**时调用：现在/最新/预约/门票/票价/开放时间/营业时间/近期评价等，query 用简短中文包含城市/景点名+事项；闲聊、描述需求、排行程不要调用」）；`get_tools(has_itinerary=False, allow_web_search=False)` 默认不返回该工具（向后兼容，无 Key 时与原来逐项相等）。
- `app/services/conversation/orchestrator.py`：`allow_web_search = web_search.can_use_search()`（`TAVILY_API_KEY` 非空；测试可 monkeypatch）传给 `get_tools(...)` 与 `_sanitize_tool_calls(..., allow_web_search=...)`；`blocked`（不支持城市数据边界）分支过滤 `web_search`（与 `generate_itinerary` 同等处理）；其余步骤不动。
- `app/services/conversation/policies.py`：新增 `_is_time_sensitive_intent(user_text)`（关键词：`现在|目前|最新|近期|最近|预约|门票|票价|多少钱|开放时间|营业时间|开门|关门|暂停|关闭|公告|评价|口碑`）；`_sanitize_tool_calls(tool_calls, user_text, has_itinerary, allow_web_search=False)` 加分支：`name=="web_search"` 时须 `allow_web_search` 且 `_is_time_sensitive_intent(user_text)` 且 `args.query` strip 非空（截断 ≤200），并**每轮最多保留 1 个** `web_search`；`_fallback_reply` 加 `web_search` 分支返回确定性话术「我帮你联网查一下最新的公开信息，来源链接见右侧「来源与交叉验证」。」。
- `app/routers/chat.py`：工具执行循环加 `elif name == "web_search":` → 先 `web_search.consume_chat_budget(sid, uid)`（每会话 `WEB_SEARCH_CHAT_PER_SESSION=3`、每用户每日 `WEB_SEARCH_CHAT_PER_USER_DAY=20`；匿名按会话、登录按 user_id+日期；超限不调上游、不报错）→ 执行 `web_search.search_with_cache(query, force_refresh=False)`（结果进缓存；不写 DB、不追加响应字段）→ `result` 仍为既有 9 字段；上游降级/异常全部吞掉不影响回复。
- 前端：`web/src/app.js` 与 `app/static/app.js` 在收到 `/api/chat` 响应处各加 **1 行** `window.dispatchEvent(new CustomEvent('wtt:chat-result', { detail: d }));`；`evidence.js` 挂载后监听 `wtt:chat-result`，若 `d.tool_calls` 含 `web_search` → 填面板查询框为 `args.query` 并调用 `/api/evidence/search?q=<query>`（命中服务端刚写入的缓存 → `from_cache=true`、上游调用计数不增）渲染来源与「保存」按钮。
- **不加第三次模型调用**：搜索结果不进当轮 prompt 重新生成（保持「抽取 + 回复」两次模型调用不变量与既有调用计数测试）；模型未写正文时走 `_fallback_reply` 确定性话术；模型写了正文则保留其文本（可能基于自身知识，但真实来源与链接由面板侧服务端数据兜底）。

### Rationale

- 项目已有完整的工具调用通道（`tools.py`→`get_tools`→`orchestrator` 第 6 步→`_sanitize_tool_calls`→`conv.tool_calls`→`/api/chat` 响应 `tool_calls`→`routers/chat.py` 执行），加 `web_search` 是顺着走，改动面小、可离线假模型测试。
- 成本/滥用控制必须由代码做（宪法 II）：四道闸（无 Key 不给工具 / 意图关键词 / 每轮 1 次 / 每会话+每用户每日预算）保证模型即使乱调也不烧配额；缓存优先避免重复计费。
- 不加第三次 LLM 调用：若加「带搜索结果的第二次回复合成」会破坏 004/005 反复强调的「两次独立模型调用」不变量并冲击既有调用计数测试；用「服务端执行 + 面板展示真实来源 + 兜底话术」在零额外模型调用下实现体验闭环。
- 前端事件派发仅 1 行/文件，避免把 `evidence.js` 逻辑塞进 `app.js`，同时 007 的 `test_html_wiring_app_js_untouched_and_no_extra_panel_in_app`（断言 app.js 不含 `source-evidence-panel`）仍成立。

### Alternatives considered

- **加第三次模型调用把搜索结果合成进回复文本**：破坏两次调用不变量、影响 004 引导/模拟与既有计数断言、增加延迟与成本；**否决**（留作未来单独评估）。
- **前端收到 `tool_calls` 后直接调 Tavily/搜索接口**：绕开服务端预算闸门，可能重复计费；**否决**（改由服务端执行并缓存，前端读缓存）。
- **代码规则自动触发搜索（不经模型）**：可行但会把「搜什么词」交给模板；本期选模型提议 query + 服务端关键词/预算批准，后续可再评估纯规则触发。
- **把搜索摘要写进 `conv.profile`/消息历史**：污染公开画像与历史消息；**否决**（只经 `tool_calls` + 面板展示）。

## 未决项处置

无 `NEEDS CLARIFICATION` 遗留。字段名、规则正则、错误码、端点参数与返回形状以 [data-model.md](./data-model.md) 与 [contracts/evidence-search-contracts.md](./contracts/evidence-search-contracts.md) 为唯一权威。
