# 在线多源搜索与真实来源接入规范（Online Source Search & Real-Source Import Standard）

**状态**：规范已冻结（对齐 `specs/008-source-search/` 契约 K1–K8、`data-model.md` §1–§10、`research.md` R1–R7 与决策 `D-012`） | **日期**：2026-12-25

本文面向**搜索服务实现者、证据/路由维护者、对话编排维护者与前端维护者**，定义在线搜索适配器（Tavily）、在线来源引用 `OnlineCitation` 的固定 9 键与规范化约束、确定性可信度分级与结论规则、进程内短 TTL 缓存与刷新语义、5 个降级码、两个新增 HTTP 端点（`GET /api/evidence/search`、`POST /api/evidence/online-import`）、在线来源接入 007 证据体系的映射、对话助手 `web_search` 工具的服务端闸门 G1–G7、前端联网查询区与事件联动，以及密钥零泄漏与合规边界。所有字段名、正则、错误码与 JSON 键以 `specs/008-source-search/data-model.md` 与 `contracts/evidence-search-contracts.md` 为唯一权威；本文与二者冲突时以二者为准。

---

## 1. 定位与合规边界

### 1.1 G2 顺序调整后的特性定位

- 本特性是 008「在线多源搜索与真实来源接入」，接在 007「多源证据模型与交叉验证展示」（提交 `fd29dea`）之后；原 008「信源反馈与优先级学习」草稿作废并顺延为 009。
- 007 解决的是「来源标注与交叉验证展示」；008 解决的是**真实在线来源的按需接入**：用户按需查询 → 服务端调用正规搜索 API → 标准化为 `OnlineCitation` → 面板展示真实标题/链接/摘要/站点/时间/可信度；能按公开确定性规则判定的客观结论才以 `source_kind="web"` 进入 007 `evidence_records` 参与交叉验证。
- **与 006/007 的层次区别**：006 数据包 manifest 的 `source/retrieved_at` 是数据集级标注；007 是人工/官方/演示来源的单条结论级证据；008 是**实时搜索 API 返回的真实网页来源**（`source_kind="web"`，`is_demo=false`）。

### 1.2 合规与范围硬边界

- **不做爬虫、不绕过反爬**：不写任何平台爬虫，不接逆向 MCP，不模拟滑块/验证码，不绕过登录墙；实时来源**只来自正规搜索 API 的返回结果**。
- **不抓整页全文**：只使用搜索服务返回的标题、链接、摘要片段（`content`）与可选发布时间；不请求 `include_raw_content`，不保存整篇网页全文，不复制展示受版权保护正文。
- **不批量、不定时采集**：只按需（用户点击或单次对话请求内）查询；不做定时全量抓取、不做批量城市预热；6h 内存缓存只为省配额，不是永久快照。
- **不新增 LLM 调用**：可信度分级与结论规则 100% 确定性纯函数；不新增第三次模型调用，不用 LLM 判摘要结论、不用 LLM 合成回答。
- **契约最小 additive**：`/api/chat` 既有 9 个响应字段集合不变；OpenAPI baseline 仅新增 `/api/evidence/search` 与 `/api/evidence/online-import` 两条路径节点；7 个前端入口 HTML 与 `assets/` 不变；前端只维护 `web/` 一套，`web/src/app.js` 仅允许 1 行事件派发（`app/static/app.js` 已恢复原样、不再派发）。
- **不建新表/不迁移**：在线来源复用 007 `evidence_records`（`source_kind="web"`）；搜索缓存为进程内内存结构；`app/services/evidence.py` 仅 `SOURCE_KINDS` 新增 `"web": "在线检索"`。
- **默认离线**：自动化测试 100% 离线（fake provider 或 `httpx.MockTransport`），零真实网络、零真实 Key 依赖、零真实 LLM；测试前后 `data/wtt.db` 不存在或字节不变。
- **密钥零泄漏**：`TAVILY_API_KEY` 只从环境/`.env` 读取，真实值绝不进仓库文件、响应、日志、异常信息、前端代码、测试输出或文档；真实 Tavily 联调须单独审批（详见 §11）。

---

## 2. 配置清单（`app/core/config.py` additive）

| 配置名（env 变量） | 默认值 | 说明 |
|---|---|---|
| `TAVILY_API_KEY` | `""`（空） | 只从环境/`.env` 读取；空 → 在线搜索降级 `not_configured`，**不阻塞应用启动**（与 `SECRET_KEY` 不同） |
| `TAVILY_BASE_URL` | `"https://api.tavily.com"` | 上游基址（末尾斜杠容错） |
| `WEB_SEARCH_CACHE_TTL_SECONDS` | `21600`（6 小时，int） | 内存缓存 TTL 秒数 |
| `WEB_SEARCH_MAX_RESULTS` | `5`（int） | 默认返回条数；请求参数合法范围 1–10，越界按请求校验 400 |
| `WEB_SEARCH_TIMEOUT_SECONDS` | `10`（float） | 单次上游请求超时秒数 |
| `WEB_SEARCH_RATE_ANON_PER_MIN` | `10` | 匿名每分钟搜索/保存请求上限（router 读取） |
| `WEB_SEARCH_RATE_USER_PER_MIN` | `30` | 登录用户每分钟上限 |
| `WEB_SEARCH_CHAT_PER_SESSION` | `3` | 对话助手 `web_search` 工具每会话（匿名/登录会话）最多搜索次数 |
| `WEB_SEARCH_CHAT_PER_USER_DAY` | `20` | 对话助手 `web_search` 工具每登录用户每日最多搜索次数（按服务端本地日期 `YYYY-MM-DD`） |

`.env.example` 末尾追加「在线搜索（Tavily）」注释段，`TAVILY_API_KEY=` 保持**空值**并注明申请地址 `https://tavily.com/`；其余 8 项给默认示例值。示例文件不含任何真实 Key。

---

## 3. 搜索适配器与结果规范化（K1）

### 3.1 适配器接口

- 模块：`app/services/web_search.py`。
- `TavilyProvider`（默认）实现 `search(query, max_results) -> list[OnlineCitation]`，或抛出映射后的 `UpstreamError(code)`。
- `search_with_cache(query, max_results=None, force_refresh=False, *, now=None, provider=None)` 接受注入 `provider`（测试用 fake）与 `now`（测试用假时钟），默认 provider 为 `TavilyProvider`。
- 适配器为可替换接口，便于未来换博查等其他搜索服务。

### 3.2 上游请求

- 方法与路径：`POST {TAVILY_BASE_URL}/search`（默认 `https://api.tavily.com/search`）。
- 头：`Authorization: Bearer {TAVILY_API_KEY}`、`Content-Type: application/json`。
- body：`{"query": q, "search_depth": "basic", "max_results": n, "include_answer": false, "include_raw_content": false}`（`basic` 1 credit/次；不取 `raw_content` 控成本并遵守「不存全文」）。
- 客户端：同步 `httpx.Client`，`timeout=WEB_SEARCH_TIMEOUT_SECONDS`（默认 10s），`follow_redirects=True`；客户端/传输可注入以便测试用 `httpx.MockTransport` 零真实网络。

### 3.3 解析与去重

- 解析响应 `results`：逐条映射 `title/url/content/published_date` → `OnlineCitation` 9 键；防御式 `.get`。
- 缺 `url` 或 `url` 非 `http(s)` 的条目**丢弃**；按规范化 URL（去 `#fragment`）去重，保留**首次出现**；结果列表最多 `max_results` 条；保持上游返回顺序，不重排。

### 3.4 `OnlineCitation` 固定 9 键与每字段约束

| 字段 | 类型/约束 | 来源与规则 |
|---|---|---|
| `title` | str，strip 后非空，≤200 | Tavily `title`；空则用 URL host 兜底，仍空则丢弃该条 |
| `url` | str，仅 `http://`/`https://`，≤500 | Tavily `url`；去 `#fragment` 后作为去重键；非 http(s) 丢弃 |
| `snippet` | str，≤300，可为空串 | Tavily `content` strip 后截断（超出切片或加「…」） |
| `site_name` | str，≤100，非空 | URL host 去前导 `www.`（如 `gs.ctrip.com`、`xiaohongshu.com`、`wlt.sc.gov.cn`） |
| `published_date` | str，`""` 或合法 ISO 日期/日期时间（保留原字符串 strip） | Tavily `published_date` 可解析才保留，否则 `""`；**不用检索时间冒充** |
| `retrieved_at` | str，ISO 日期时间（服务端本地 `datetime.now().isoformat(timespec="seconds")`） | 本次检索时间；缓存命中时保留原检索时间 |
| `credibility` | `high` / `medium` / `low` | 服务端按 §4.1 确定性计算 |
| `credibility_reason` | 非空中文短标签 | 四选一：`官方/政府域名`、`含 AI 生成标识`、`低质聚合站点`、`OTA/媒体/社区站点` |
| `rule_matches` | list，元素为 `RuleMatch`（可空 list） | 服务端按 §4.2 确定性计算，按 `dimension` 固定顺序 |

`RuleMatch` 固定 4 键：`{"dimension": "ticket_free", "dimension_label": "是否免费", "value": "free", "value_label": "免费"}`；`dimension`/`value` 必须是 007 `DIMENSIONS` 合法码，两个 label 分别取自 `DIMENSIONS[dimension]["label"]` 与 `DIMENSIONS[dimension]["values"][value]`。

---

## 4. 可信度分级与结论规则（K2，确定性纯函数）

### 4.1 `credibility_for(url, title, snippet) -> (credibility, credibility_reason)`

按顺序命中第一条，确定性、无随机、无模型；同一输入两次调用结果完全相同。host 取小写，`www.` 前缀先剥离（`www.wlt.sc.gov.cn` → `wlt.sc.gov.cn` 仍命中 `.gov.cn`）。

| 顺序 | 条件 | `credibility` | `credibility_reason` |
|---|---|---|---|
| 1 | host 以 `.gov.cn` 或 `.gov` 结尾，或 host == `gov.cn` | `high` | `官方/政府域名` |
| 2 | `title + " " + snippet` 含 AI 生成标识子串：`本文由AI生成`、`内容由AI生成`、`AI生成`、`AI 生成` | `low` | `含 AI 生成标识` |
| 3 | host ∈ `LOW_QUALITY_DOMAINS`（常量集合，初始 `{"bk.taobao.com"}`） | `low` | `低质聚合站点` |
| 4 | 其他 | `medium` | `OTA/媒体/社区站点` |

规则 1 先于规则 2：政府域名不被 AI 标识规则降级。四个理由标签即上表第 4 列。

### 4.2 `extract_rule_matches(title, snippet) -> list[RuleMatch]`

输入文本 `text = title + " " + snippet`；只做两条客观维度规则，输出顺序固定 `ticket_free` 在前、`level` 在后；**歧义（同一维度可判出 ≥2 个不同 value）则不产出该维度 match**；不做其他维度（`crowd`/`transport`/`experience` 不做自动判定）；不调 LLM、无随机性。

**`ticket_free`（是否免费）**

- 免费正则 `FREE_RE`：`免费开放|无需购票|不需(要)?门票|不收门票|免门票|免费进入|免费参观|免费游览`
- 收费正则 `PAID_RE`：`门票\s*[¥￥]?\s*\d+|(?<!无)需(要)?购票|购票入园|门票收费|收费开放|园中园收费|另行收费|门票价格`
  - 说明（R1 复审修订）：去掉裸 `收费` 防止「不收费/未收费/停车收费/园内交通收费」被误判为 `paid`；`(?<!无)` 防止「无需购票」被 `需购票` 子串误判为 `paid`（须与 `FREE_RE` 一致，避免误产出或误判歧义）。
- 判定：仅 `FREE_RE` 命中 → `free`；仅 `PAID_RE` 命中 → `paid`；**两者都命中 → 不产出**（例「主街区免费开放，园中园收费」视为歧义）；都不命中 → 不产出。
- 命中 → `RuleMatch(dimension="ticket_free", dimension_label="是否免费", value="free"|"paid", value_label="免费"|"收费")`。

**`level`（景区等级）**

- 正则 `LEVEL_RE = r"([1-5])\s*A\s*级"`（`re.IGNORECASE`）；用 `re.findall` 取全部命中数字并去重。
- 恰 1 个不同等级 → `value=f"{n}A"`（如 `4A`，`value_label` 同码）；0 个或多个不同等级（如同时写 3A 与 4A）→ 不产出。
- 命中 → `RuleMatch(dimension="level", dimension_label="景区等级", value="4A", value_label="4A")`。

---

## 5. 缓存与刷新语义（K3）

- 存储：`web_search._CACHE`（进程内 dict + 锁）；键 `(query.strip(), max_results)`（`max_results` 为生效后的 int）；值 `{"citations": [...], "retrieved_at": str, "expires_at": str}`。
- TTL 读 `config.WEB_SEARCH_CACHE_TTL_SECONDS`（默认 `21600`）；`expires_at = retrieved_at + TTL`。
- `search_with_cache(query, max_results=None, force_refresh=False, *, now=None, provider=None)`：
  - `max_results` 为 None → 取 `config.WEB_SEARCH_MAX_RESULTS`；
  - 缓存有效（`now < expires_at`）且 `force_refresh=False` → 直接返回缓存内容，`from_cache=True`，`retrieved_at`/`expires_at` 保持原值，**不调用上游**；
  - 否则调用上游：成功（含 0 条结果）→ 写缓存，`from_cache=False`，`retrieved_at=now`、`expires_at=now+TTL`；
  - 降级/异常 → **不写缓存**：不把失败当有效结果，不覆盖已有未过期条目（过期键视为不存在）。
- `clear_search_cache()` 清空内存缓存（测试 fixture 与运维用，如 Key 轮换后）。
- 响应必带 `from_cache`、`retrieved_at`、`expires_at`（降级时后两者为 `null`）。
- 缓存不是持久化：重启清空可接受，不落 DB、不落文件（避免「陈旧快照」回潮）。

---

## 6. 降级与错误码（K4）

`degraded.code` 固定 **5 值**，`degraded.message` 为固定中文短句；**不包含** Key、上游 body、异常字符串、堆栈、内部路径或完整 URL 查询串。

| `code` | 触发条件 | `message`（固定中文短句） |
|---|---|---|
| `not_configured` | `TAVILY_API_KEY` 为空 | `未配置在线搜索服务`（**零网络调用**） |
| `timeout` | 上游超时 / 传输错误 | `在线搜索超时，请稍后再试` |
| `rate_limited` | 上游 429 | `在线搜索请求过于频繁，请稍后再试` |
| `upstream_error` | 上游 5xx、401/403 或其他异常 | `在线搜索暂时不可用，请稍后再试` |
| `invalid_response` | 非 JSON / 缺 `results` 列表 | `在线搜索返回异常` |

- **上游异常映射**：超时/传输错误 → `timeout`；429 → `rate_limited`；5xx 或 401/403/其他异常 → `upstream_error`；非 JSON/缺 `results` 列表 → `invalid_response`。
- **重试最多 1 次**：仅对 timeout / 429 / 5xx 重试，第 2 次仍失败即降级；401/403 不重试。
- **未配置 Key**：`not_configured` 且零网络调用（测试断言 `httpx` 未被调用）；应用正常启动，不因缺 `TAVILY_API_KEY` 抛错。
- **成功但 0 条结果**：`ok=true, citations=[], degraded=null`（**不是降级**；前端显示空态文案「本次未搜到相关公开来源」）。
- **失败不缓存**：降级响应不写入内存缓存。

---

## 7. HTTP 端点契约（K5）

两条新路径均追加于既有 `app/routers/evidence.py`；不新增 router 文件、不改 `main.py` 路由结构。OpenAPI baseline 仅新增这两条路径节点，其余 paths/components 深度不变。

### 7.1 `GET /api/evidence/search`

只读端点（不写 DB；仅写内存缓存）。query 参数全部按 `str` 接收、手动校验（非法返回 **400** 而非 422）：

| 参数 | 校验 | 默认 |
|---|---|---|
| `q` | strip 后非空且长度 ≤200（空 → 400 `invalid_param`；超长 → 400） | 无（必填） |
| `max_results` | 缺省/空 → 配置默认；否则须 `re.fullmatch(r"\d+", s)` 且 `1 ≤ int(s) ≤ 10`，否则 400 | `config.WEB_SEARCH_MAX_RESULTS`（5） |
| `refresh` | strip 小写 ∈ `{"", "0", "1", "true", "false"}`，否则 400；`"1"`/`"true"` → 强制刷新 | `"0"` |

> 说明：`refresh=1` 等价 `refresh=true`，跳过缓存直接重搜上游（成功后覆盖该键缓存）；`refresh=0`/缺省/空走缓存优先语义（见 §5）。

- **限流**：新 `SlidingWindowLimiter` 实例，匿名/登录两档（`WEB_SEARCH_RATE_ANON_PER_MIN` 默认 10、`WEB_SEARCH_RATE_USER_PER_MIN` 默认 30；`current_user_optional` 判登录，匿名档 key 为客户端 IP `request.client.host`）；超限 → **429**。
- **匿名可读**：本端点不要求登录（`current_user_optional` 只用于限流分档），匿名访客可直接搜索。
- **200 `SearchResponse`（固定 7 键）**：`ok`、`query`、`from_cache`、`retrieved_at`、`expires_at`、`citations`（`OnlineCitation` 9 键数组）、`degraded`。成功与降级都返回 200，降级时 `ok=false, citations=[], retrieved_at=null, expires_at=null, degraded={"code","message"}`。

### 7.2 `POST /api/evidence/online-import`

唯一新增写面；只写 `evidence_records`（`source_kind="web"`），不写用户/行为表。

- **需登录（B1 审查修复）**：端点依赖 `require_user`，未登录返回 **401** `{"detail": "请先登录"}`——避免匿名写全局 `evidence_records` 进入 `GET /api/evidence` 与模型喂料、或覆盖同唯一键的既有记录；`GET /api/evidence`、`GET /api/evidence/search` 保持匿名可读。
- **请求 body（JSON）**：`{city, name, citations}`；`citations` 为 list 且 **1–10 条**；每条 citation 服务端只采信 **6 个输入键**：`title`、`url`、`snippet`、`site_name`、`published_date`、`retrieved_at`（`snippet`/`site_name`/`published_date` 可空串，其余必填/格式校验同 §3.4）；**忽略**客户端传来的 `credibility`、`credibility_reason`、`rule_matches`、`dimension`、`value`（服务端重算）。
- **校验失败 → 400** `{"detail": [...]}`，错误项含 `index`/`field`/`code`/`message`；`code` 封闭集合：`invalid_body`、`missing_field`、`invalid_url`、`invalid_time`、`out_of_range`、`too_many_citations`、`empty_citations`（`GET` 的 query 参数非法统一用 `invalid_param`）；**整批不导入**。
- **限流**：登录档按 `user["id"]`（`WEB_SEARCH_RATE_USER_PER_MIN` 默认 30，口径同搜索端点）；超限 → 429。
- **成功 → 200 `OnlineImportResult`（固定 7 键）**：`ok`、`count`、`inserted`、`updated`、`unchanged`、`skipped_unmatched`、`errors`；其中 **`count == inserted + updated + unchanged`**（`count` 为生成的 evidence item 条数；每条 citation 最多可产出 2 个 item），`skipped_unmatched` 为未产出任何 item 的 citation 条数。

---

## 8. 在线证据映射（K5 / data-model §6.2）

对每条 citation，服务端重算 `credibility_for` 与 `extract_rule_matches`；对每个 `RuleMatch` 生成一条 007 `EvidenceInput`：

| EvidenceInput 字段 | 取值 |
|---|---|
| `city` / `name` | 请求的 `city` / `name`（strip 后；`city` ≤30 非空、`name` ≤100 非空） |
| `dimension` / `value` | 服务端重算的 `RuleMatch`（`ticket_free` 或 `level` 的合法码） |
| `evidence_type` | 固定 `"objective"`（只有两条客观规则会生成 item） |
| `summary` | `(snippet or title)` strip 后截断 ≤200 |
| `source_kind` | `"web"`（`SOURCE_KINDS` 新增 `"web": "在线检索"`，可与 `official`/`manual`/`demo` 区分） |
| `source_name` | `site_name`（空则取 URL host，仍空用 `url` 截 100） |
| `source_url` | `url`（http(s)，≤500） |
| `source_ref` | `""` |
| `evidence_time` | 有合法 `published_date` → 原值；否则 `retrieved_at` |
| `time_basis` | 有 `published_date` → `"published"`；否则 `"collected"` |
| `credibility` | 服务端重算值（`high`/`medium`/`low`） |
| `is_demo` | 固定 `False`（与 `source_kind == "web"` 一致；007 规则要求非 demo 来源 `is_demo=false`） |

- **未命中任何规则的 citation** → `skipped_unmatched += 1`，不生成 item，不入库（只在搜索响应与 6h 内存缓存中展示）。
- 生成后调用 `evidence.import_evidence_batch({"version": "1.0", "items": items})`（`SAVEPOINT evidence_batch` 单事务原子 upsert）；唯一键 `(city,name,dimension,source_name,source_url,source_ref)` 使**同 URL 重复保存幂等**（`unchanged`/`updated`，不重复堆积）。
- 不写 `attractions`/`transport`/`crowd_index`，不扩大 `cities` 城市边界，不覆盖/篡改既有官方/人工/演示证据；在线来源与库内既有来源共同进入 007 交叉验证，冲突双方来源全部保留。

---

## 9. 对话助手联网搜索工具闸门 G1–G7（K8，US4 / FR-014–017）

工具定义在 `app/services/tools.py` 的 `TOOLS` 追加 `web_search`（`parameters.query` 为 string 必填，描述写明时效性调用条件与不调用条件）；`get_tools(has_itinerary=False, allow_web_search=False)` 默认 False 时返回值与既有完全一致（既有测试零变化），仅 `allow_web_search=True` 时包含 `web_search`。**闸门全部在代码侧，模型不可绕过**：

| 闸门 | 规则 | 位置 |
|---|---|---|
| **G1 可用性** | `allow_web_search = web_search.can_use_search()`（`bool(TAVILY_API_KEY.strip())`，测试可 monkeypatch）；False 时不向模型提供工具，模型返回也被白名单丢弃 | `orchestrator.py` 回复生成前 |
| **G2 意图** | `_is_time_sensitive_intent(user_text)` 命中关键词集合任一子串即通过：`现在`、`目前`、`最新`、`近期`、`最近`、`预约`、`门票`、`票价`、`多少钱`、`开放时间`、`营业时间`、`开门`、`关门`、`暂停`、`关闭`、`公告`、`评价`、`口碑` | `policies._sanitize_tool_calls` |
| **G3 参数** | `args.query` 须为 str，strip 后非空，截断 ≤200 后写入 `tool_calls`；非 str/空 → 丢弃 | 同上 |
| **G4 每轮上限** | 同一轮 `tool_calls` 中最多保留 **1 个** `web_search`（第 2 个起丢弃） | 同上 |
| **G5 数据边界** | `blocked`（不支持城市）分支同时过滤 `web_search`（与 `generate_itinerary` 同处理）；`_try_delegate` 行为不变（`tool_calls` 非空不接管） | `orchestrator.py` blocked 分支 |
| **G6 预算** | 仅在确认会发起上游请求时扣：先 `can_use_search()`（未配置 Key 即 `not_configured`，不扣预算、不触达上游）；`is_cache_hit(query)` 命中未过期缓存不扣预算；否则调 `web_search.consume_chat_budget(sid, uid)`：每会话 ≤ `WEB_SEARCH_CHAT_PER_SESSION`（默认 3）、登录用户每日（服务端本地日期 `YYYY-MM-DD`）≤ `WEB_SEARCH_CHAT_PER_USER_DAY`（默认 20）；超限 → 不调用上游、不报错，且 `routers/chat.py` 直接从 `result["tool_calls"]` 过滤掉该 `web_search` 项（避免前端误触发） | `routers/chat.py` 工具执行循环 |
| **G7 缓存优先** | 通过闸门后 `await asyncio.to_thread(web_search.search_with_cache, query, force_refresh=False)`（搜索为同步 `httpx` 调用，放线程池执行，不阻塞事件循环）；结果只进内存缓存（不写 DB、不追加响应字段）；同查询 6h 内不重复计费；上游降级/异常全部捕获不影响回复 | `routers/chat.py` |

### 9.1 编排行为与契约不变式

- **不新增第三次模型调用**：仍为「抽取 + 回复」两次模型调用；不得为搜索增加第三次模型调用合成回答。被拦后 `reply` 与 `tool_calls` 双空且 `_raw_count>0` 时沿用既有「无 tools 重问」路径。
- **兜底回复**：`_fallback_reply` 对 `web_search` 返回固定话术「我帮你联网查一下最新的公开信息，来源链接见右侧「来源与交叉验证」。」；模型已有正文则保留正文。
- **聊天触发搜索只预热服务端缓存**：当轮 `reply` 正文不含搜索结果（不追加响应字段、不把搜索摘要写进回复），来源在右侧「来源与交叉验证」面板展示（前端收到 `wtt:chat-result` 后拉 `GET /api/evidence/search` 命中服务端刚写入的缓存）。
- **响应字段**：`/api/chat` 仍为既有 **9 字段**（`session_id, reply, profile, summary, turn, ready, tool_calls, logged_in, delegated_to`）；`tool_calls` 项形如 `{"name":"web_search","args":{"query":"..."}}`。
- **引导/接管/边界**：`web_search` 轮次 `tool_calls` 非空 → 与既有工具轮一致不进入 guided 兜底替换、不被机构接管；`blocked` 时过滤；不修改 `conv.profile` 或消息内容为搜索摘要。
- **预算实现**：进程内 dict 计数（`_CHAT_BUDGET`，带锁）；键 `session:<sid>`（上限 `WEB_SEARCH_CHAT_PER_SESSION`）与 `user:<uid>:<YYYY-MM-DD>`（上限 `WEB_SEARCH_CHAT_PER_USER_DAY`，`uid` 为 None 只查会话档）；超限返回 False 且不增计数；`clear_chat_budget()` 供测试。
- **回归**：`TAVILY_API_KEY` 默认空 → `allow_web_search=False` → `get_tools`/`_sanitize_tool_calls` 行为与改动前一致；既有 `tests/test_orchestrator.py`、`test_guidance_*`、`test_agent_*`、模拟 harness 全部原样通过。

---

## 10. 前端联网查询区与事件联动（K6 / K8.4）

### 10.1 前端导出函数（只维护 `web/`）

- 只维护 `web/src/evidence.js` 一份（ES module，需 `export` 供 `web/tests/evidence-search.test.js` 导入，Node 环境不得执行 DOM/fetch）；早期双路径的 `app/static/evidence.js` 回落副本已按 N2 选甲删除。新增并保持以下纯函数：
  - `credibilityLabel(level)`：`high` → `"高可信"`、`medium` → `"中可信"`、`low` → `"低可信"`，未知回退原值；
  - `renderOnlineCitation(c, index)`；
  - `renderOnlineResults(resp)`；
  - `extractChatSearchQuery(detail)`（从聊天响应提取 `web_search` 的 `args.query`，便于 Node 单测）。
- `web/src/evidence.js` 文本含字面量 `/api/evidence/search` 与 `/api/evidence/online-import`（前端静态测试只断言 `web/` 与 `web/*.html` 7 入口、`assets/` 契约）。

### 10.2 面板联网子区

- `#source-evidence-panel` 内现有离线来源列表**上方**新增联网子区：查询输入、城市输入、对象名输入、强制刷新 checkbox、按钮「联网搜索」与「保存可判定结论为证据」、状态行、在线结果容器。
- **不自动搜索**：仅在用户点击/提交后 `fetch`（首次渲染零上游调用、零配额）。
- 展示：每条结果含标题（`escapeHtml` 转义）、`site_name`、`credibilityLabel(credibility)` + `credibility_reason`、`retrieved_at`（以及 `published_date` 若有）、`snippet`（转义）、`rule_matches` 标签（如「是否免费：免费」）、安全外链（`safeUrl` 仅放行 `http(s)` + `target="_blank" rel="noopener noreferrer"`）；`from_cache=true` 显示「缓存结果 · 检索于 HH:MM」；`ok=false` 显示 `degraded.message`；空结果显示「本次未搜到相关公开来源」。
- 保存：把当前结果 citations（按 6 个输入键）与面板 `city`/`name` POST 到 `/api/evidence/online-import`；`city`/`name` 为空时前端提示必填、不发送请求；成功后重新拉取 `/api/evidence?limit=200` 刷新交叉验证区并显示导入摘要（插入/更新/跳过未判定条数）；失败显示可读错误，收到 **401** 时提示「保存证据需先登录」（`onlineImportErrorMessage(status, data)`）。
- 安全：全部动态文本 `escapeHtml`，链接仅 `safeUrl` 放行；不改 `web/src/style.css`、`web/chat.html`、7 入口文件名与 `assets/`（`app/templates/chat.html` 已按 N2 选甲恢复原样，只维护 `web/`）。

### 10.3 聊天事件联动（`wtt:chat-result`）

- `web/src/app.js`：收到 `/api/chat` 响应后加 **1 行** `window.dispatchEvent(new CustomEvent('wtt:chat-result', { detail: d }));`；不得添加其他逻辑，不得含 `source-evidence-panel` 字符串（保持 007 契约测试通过）；`app/static/app.js` 已恢复原样、不含该派发。
- `web/src/evidence.js`：挂载后 `window.addEventListener('wtt:chat-result', ...)`；若 `detail.tool_calls` 中存在 `name === 'web_search'` 且 `args.query` 非空 → 填入查询输入框并自动调用 `GET /api/evidence/search?q=<encodeURIComponent(query)>`（命中服务端刚写入的缓存，`from_cache=true` 不增上游调用），渲染结果与保存入口；**不自动保存入库**。

---

## 11. 密钥零泄漏、离线与真实联调边界（K7）

- **密钥读取**：`TAVILY_API_KEY` 只从环境/`.env` 读取（`app/core/config.py`）；仓库内出现的只是变量名与空示例（`.env.example` 中 `TAVILY_API_KEY=` 为空值）。
- **零泄漏**：任何响应、日志、异常、错误 message、前端代码、测试输出、文档与回报都**不得含 Key 原文**，也不得含上游响应体、异常字符串或完整 URL 查询串；对外只给 §6 的固定中文短句。
- **离线可验**：默认测试用 mock provider 或 `httpx.MockTransport`，零真实网络；未配置 Key 环境下全部测试通过；零真实 LLM 调用；测试前后 `data/wtt.db` 不存在或字节不变。
- **不改范围**：`app/services/evidence.py` 除 `SOURCE_KINDS` 加 `"web": "在线检索"` 外行为不变；不建新表/迁移；不改 `/api/chat` 及既有契约；不抓整页全文、不绕过验证页/登录墙。
- **真实 Tavily 联调（单独审批任务）**：调用上限 ≤3 次（≤3 credits）、失败即停、单次重试 ≤1、不碰 `data/wtt.db`（用临时库/不写库）、结果摘要与调用计数留档、全部输出/证据做 Key 原文扫描 `leak_hits=[]`。

---

## 12. 契约边界与相关文档

- **零变化**：`/api/chat`（含 9 字段）、`/api/evidence`、`/api/recommend`、`/api/itinerary` 既有 schema；007 交叉验证语义（一致/冲突/主观分歧/单一来源/暂无证据）；004/005 引导策略与模拟门禁；7 个前端入口与 `assets/`。
- **有意 additive**：`tests/baseline/openapi-baseline.json` 仅新增 `/api/evidence/search`（get）与 `/api/evidence/online-import`（post）两个节点；`SOURCE_KINDS` 新增 `"web"`；`web/src/app.js` 1 行事件派发。
- **权威来源**：`specs/008-source-search/data-model.md`（字段/规则/JSON 键）、`specs/008-source-search/contracts/evidence-search-contracts.md`（K1–K8）、`specs/008-source-search/research.md`（R1–R7）、`specs/008-source-search/spec.md`（FR-001–FR-017 / SC-001–SC-007）。
- **相关设计文档**：`docs/design/DESIGN-source-evidence.md`（007 证据模型与交叉验证，在线来源接入的目标体系）、`docs/design/DESIGN-city-data-pack.md`（006 官方数据包）、`docs/decisions.md`（决策 `D-012`）。
