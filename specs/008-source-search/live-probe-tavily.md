# LIVE-01 Tavily 真实联网联调探针报告

- 执行日期：2026-12-26
- `key_configured`（`bool(config.TAVILY_API_KEY.strip())`）：`True`
- 运行前 `data/wtt.db` 存在（Test-Path）：`False`；运行后：`False`
- 上游 `TAVILY_BASE_URL` host：`api.tavily.com`；`WEB_SEARCH_TIMEOUT_SECONDS`：10.0

**一句话结论**：008 `TavilyProvider`/`normalize_results` 适配器与真实 Tavily `/search` 返回**兼容**（真实上游 HTTP POST 共 3 次；规范化固定 9 键、URL/snippet/title 约束、可信度与规则抽取均通过；缓存命中 0 额外请求；`leak_hits=0`），差异/注意点见末节。

## 1. 真实 HTTP 请求次数与明细

- 真实发往 `https://api.tavily.com/search` 的 HTTP POST 次数：**3**（上限 3，第 4 次由 `CountingClient` 抛 `BudgetExceeded` 熔断）。
- `CountingClient.post` 被调次数（含被熔断拦截、未发出 HTTP 的调用）：3。
- 是否触发停止/熔断标记（halted）：`False`；原因：`None`。
- 被拦截未发出的调用记录：无

| 序号 | query | 参数确认 | HTTP 状态 | 耗时(ms) | 顶层 keys / 结果条数 |
| --- | --- | --- | --- | --- | --- |
| 1 | `成都 宽窄巷子 门票 开放时间` | depth=basic, max=5, answer=False, raw_content=False | 200 | 1394.0 | ['answer', 'follow_up_questions', 'images', 'query', 'request_id', 'response_time', 'results'] / 5 |
| 2 | `成都 宽窄巷子 门票 开放时间` | depth=basic, max=5, answer=False, raw_content=False | 200 | 352.2 | ['answer', 'follow_up_questions', 'images', 'query', 'request_id', 'response_time', 'results'] / 5 |
| 3 | `成都 武侯祠 门票 免费 预约` | depth=basic, max=5, answer=False, raw_content=False | 200 | 1000.4 | ['answer', 'follow_up_questions', 'images', 'query', 'request_id', 'response_time', 'results'] / 5 |

各步骤调用情况：
- 调用 1（直接 `provider.search`）：ok=`True`，provider 总耗时 1395.5 ms，调用后计数=1。
- 调用 2 第一次 `search_with_cache`：ok=`True`，from_cache=`False`，条数=5，耗时=352.5 ms，调用后上游计数=2。
- 调用 2 紧接着第二次 `search_with_cache`（同参数）：ok=`True`，from_cache=`True`，条数=5，耗时=0.0 ms，调用后上游计数=2。

## 2. 原始返回字段与 `published_date` 观察

- 调用 1（`成都 宽窄巷子 门票 开放时间`）：顶层 keys = `['answer', 'follow_up_questions', 'images', 'query', 'request_id', 'response_time', 'results']`，原始 `results` 条数 = 5，规范化后条数 = 5。
  - 字段名并集：`['content', 'id', 'raw_content', 'score', 'title', 'url']`
  - 第 1 条原始字段名集合：`['content', 'id', 'raw_content', 'score', 'title', 'url']`
  - 第 2 条原始字段名集合：`['content', 'id', 'raw_content', 'score', 'title', 'url']`
  - 第 3 条原始字段名集合：`['content', 'id', 'raw_content', 'score', 'title', 'url']`
  - 第 4 条原始字段名集合：`['content', 'id', 'raw_content', 'score', 'title', 'url']`
  - 第 5 条原始字段名集合：`['content', 'id', 'raw_content', 'score', 'title', 'url']`
  - 每条 `published_date` 键存在情况：`['absent', 'absent', 'absent', 'absent', 'absent']`
  - 每条 `published_date` 格式类别（仅格式分类，不含原始文本）：`['absent', 'absent', 'absent', 'absent', 'absent']`
  - 规范化后 `published_date` 满足（空串或合法 ISO 日期/时间）条数：5/5；`provider.search` 返回值与本地 `normalize_results(raw_results)` 逐字段一致（忽略 retrieved_at）：`True`。
- 调用 3（`成都 武侯祠 门票 免费 预约`）：顶层 keys = `['answer', 'follow_up_questions', 'images', 'query', 'request_id', 'response_time', 'results']`，原始 `results` 条数 = 5，规范化后条数 = 5。
  - 字段名并集：`['content', 'id', 'raw_content', 'score', 'title', 'url']`
  - 第 1 条原始字段名集合：`['content', 'id', 'raw_content', 'score', 'title', 'url']`
  - 第 2 条原始字段名集合：`['content', 'id', 'raw_content', 'score', 'title', 'url']`
  - 第 3 条原始字段名集合：`['content', 'id', 'raw_content', 'score', 'title', 'url']`
  - 第 4 条原始字段名集合：`['content', 'id', 'raw_content', 'score', 'title', 'url']`
  - 第 5 条原始字段名集合：`['content', 'id', 'raw_content', 'score', 'title', 'url']`
  - 每条 `published_date` 键存在情况：`['absent', 'absent', 'absent', 'absent', 'absent']`
  - 每条 `published_date` 格式类别（仅格式分类，不含原始文本）：`['absent', 'absent', 'absent', 'absent', 'absent']`
  - 规范化后 `published_date` 满足（空串或合法 ISO 日期/时间）条数：5/5；`provider.search` 返回值与本地 `normalize_results(raw_results)` 逐字段一致（忽略 retrieved_at）：`True`。

## 3. 规范化 9 键、可信度与规则命中统计

### 调用 1：`成都 宽窄巷子 门票 开放时间`

- 9 键校验：每条恰 9 键 = `True`（键集合：`['credibility', 'credibility_reason', 'published_date', 'retrieved_at', 'rule_matches', 'site_name', 'snippet', 'title', 'url']`）
- 约束校验：url 全为 http(s) = `True`；snippet 全 ≤300 = `True`（实测长度 [300, 300, 300, 300, 300]）；title 全 ≤200 = `True`（实测长度 [53, 12, 37, 16, 131]）；site_name 全非空 = `True`。
- `credibility_for` / `extract_rule_matches` 与规范化内嵌结果完全一致：`True`。
- 可信度分布：`{'medium': 5}`
- 门票规则（`ticket_free`）分布：`{'free': 1, 'unmatched': 3, 'paid': 1}`；等级（`level`）分布：`{'unmatched': 5}`
- 命中至少一条规则的条数：2；未命中任何规则的条数（含歧义不命中）：3。

| # | title | site_name | credibility | 命中 rule_matches | published_date 合规 |
| --- | --- | --- | --- | --- | --- |
| 1 | 成都周边古镇游：宽窄巷子、锦里、洛带古镇与街子古镇深度游攻略 四川旅游攻略 游记攻略 _西安康辉旅行社官网 | `m.029558.com` | medium | ticket_free=free | `True` |
| 2 | 超走心的万字成都旅行攻略 | `zhuanlan.zhihu.com` | medium | （未命中/歧义） | `True` |
| 3 | 【2027成都景点排名】四川成都及周边旅游必去十四大景点推荐！-奥德赛旅行 | `tibetcn.com` | medium | （未命中/歧义） | `True` |
| 4 | 太升南路站, 成都市: 游览指南 | `audiala.com` | medium | ticket_free=paid | `True` |
| 5 | Cuti-Trip 假日旅行 on Facebook: "成都必玩🔥十大景点游玩攻略：来成都玩一定要打卡这几个景点，才不算白来一趟🥰 🏤成都住宿推荐👉 https://invl.me/cln1g0q 📸成都拍照必备👉 https://invl.me/cln0…" | `facebook.com` | medium | （未命中/歧义） | `True` |

### 调用 3：`成都 武侯祠 门票 免费 预约`

- 9 键校验：每条恰 9 键 = `True`（键集合：`['credibility', 'credibility_reason', 'published_date', 'retrieved_at', 'rule_matches', 'site_name', 'snippet', 'title', 'url']`）
- 约束校验：url 全为 http(s) = `True`；snippet 全 ≤300 = `True`（实测长度 [300, 300, 300, 300, 300]）；title 全 ≤200 = `True`（实测长度 [27, 17, 43, 29, 22]）；site_name 全非空 = `True`。
- `credibility_for` / `extract_rule_matches` 与规范化内嵌结果完全一致：`True`。
- 可信度分布：`{'low': 1, 'medium': 4}`
- 门票规则（`ticket_free`）分布：`{'paid': 1, 'unmatched': 3, 'free': 1}`；等级（`level`）分布：`{'unmatched': 5}`
- 命中至少一条规则的条数：2；未命中任何规则的条数（含歧义不命中）：3。

| # | title | site_name | credibility | 命中 rule_matches | published_date 合规 |
| --- | --- | --- | --- | --- | --- |
| 1 | 武侯祠门票多少钱？一日游全攻略来了！-旅游-淘宝百科网 | `bk.taobao.com` | low | ticket_free=paid | `True` |
| 2 | 成都武侯祠 | LyrikTrip | `lyriktrip.com` | medium | （未命中/歧义） | `True` |
| 3 | 成都武侯祠實拍｜開放時間、預約門票與漢昭烈廟、惠陵動線 - GO CHINA 大陸包車 | `gochina.com.tw` | medium | （未命中/歧义） | `True` |
| 4 | 2025成都武侯祠旅游攻略+门票价格+开放时间-大河票务网 | `m.dahepiao.com` | medium | （未命中/歧义） | `True` |
| 5 | 2026成都武侯祠门票免费政策- 成都本地宝 | `cd.bendibao.com` | medium | ticket_free=free | `True` |

## 4. 缓存命中与 `retrieved_at` 一致性

- 测试前已调用 `web_search.clear_search_cache()`。
- 第一次 `search_with_cache`：ok=`True`，from_cache=`False`，上游计数变为 2。
- 第二次同参数 `search_with_cache`：from_cache=`True`，上游计数=2（未增加）。
- **缓存命中是否 0 额外请求**：`True`
- `retrieved_at` 一致性：第一次响应 `retrieved_at=2026-12-26T00:19:24`，所有 citations `retrieved_at` 与之一致 = `True`；第二次缓存响应 `retrieved_at=2026-12-26T00:19:24`，与第一次完全相同 = `True`，citations 全部字段与第一次一致 = `True`；缓存 citations 内 `retrieved_at` 自洽 = `True`。

## 5. Key 泄漏扫描与数据库状态

- 泄漏扫描方式：仅在 Python 内存中读取 `config.TAVILY_API_KEY` 字符串做 `text.count(key)` 比对，扫描范围覆盖：原始响应体全文（含未打印字段）、`provider.search` / `search_with_cache` 返回值 repr、异常 repr 文本、全部 stdout 文本、汇总 JSON 文本、本报告草稿全文。**从未打印、落盘或读取 `.env` 原文，从未输出 Key 原文或片段。**
- **`leak_hits`（全过程汇总文本中的 Key 命中总次数）**：**0**
- 命中位置类型：无（0 命中）
- 说明：本报告写入前已再次全文检索 Key，命中数为 0。
- `data/wtt.db`：运行前 Test-Path = `False`，运行后 Test-Path = `False`（始终不存在）。
- 全程未调用 `online_import` / `import_evidence_batch` 或任何 DB 写函数；未访问 `api.tavily.com` 以外域名；未打开任何搜索结果 URL 正文页；底层 `httpx.Client(follow_redirects=False)` 禁止跟随重定向出域。

## 6. 适配器差异 / 风险与后续建议（只记录，不改代码）

- 真实返回在 `include_raw_content=False`、`search_depth=basic` 下 `published_date` 基本缺失或为空 → `normalize_citation` 统一落为 `""`，后续若走在线保存会按设计回退使用 `retrieved_at`（`time_basis=collected`），新鲜度判断需注意这不是网页发布时间。
- `credibility_for` 仅按 gov.cn / AI 标识 / 黑名单判定 high/low/medium：本次结果中非政府站点全部归为 medium，站点权威性颗粒度较粗（如 OTA 与百科/自媒体同为 medium）。
- 主题 1 有 3/5 条结果未命中 `ticket_free`/`level` 规则（未命中可能源于 snippet 未含关键词，或 free/paid 同时命中触发歧义保护；探针按任务要求不展开完整 snippet 原文，未逐条区分两种成因），主题 3 同样有 3/5 条未命中（含标题写「门票价格」但 snippet 未命中正则的实例，如第 4 条大河票务网）：规则保守不误判，但若直接用于证据筛选会丢弃这些候选，需依赖人工挑选或后续查询改写。
- 原始 `results` 字段名集合实测为 `['content', 'id', 'raw_content', 'score', 'title', 'url']`：`raw_content` 字段即便在 `include_raw_content=False` 时也会作为键返回（值为空/null 由适配器忽略），适配器仅消费 `title`/`url`/`content`/`published_date` 互不冲突；`published_date` 键在两次真实查询中**均未返回（absent）**，规范化统一落为 `\"\"`。
- `TavilyProvider.search` 内部对超时/传输错误/429/5xx 自带最多 2 次尝试（第 2 次重试）；生产调用时单次逻辑请求最坏会产生 2 个真实上游 POST，做配额或限流预算时需按倍数估算。
- 缓存 key 为 `(query.strip(), max_results)` 且进程内 TTL 默认 21600s；跨进程/多 worker 不共享缓存，重启即失效（本次单进程内验证命中正常）。
- 探针侧 `CountingClient` 与失败即停熔断仅为本次测试保护；正式 `web_search.py` 未改动，未引入写库或正文抓取。
- 后续建议：若需在线保存前自动产出更多合规证据，可在产品层增加多 query 改写（如显式拼接「门票价格」「AAAA 级」等客观词）与去重合并，而非放宽 `PAID_RE`/`FREE_RE` 的歧义保护；并在正式任务预算中把上游重试次数计入外部 API 调用配额。
