# Dispatch LIVE-01：Tavily 真实联网联调探针（≤3 次调用，只测不改代码）

- **状态**：已批准（人于 2026-12-26 回复「批准」，批准 `LIVE-01-tavily-live-probe.md` 任务书）
- **目标**：用 `.env` 中已配置的 `TAVILY_API_KEY`（通过 config 读取），实测 Tavily 真实返回与 008 `app/services/web_search.py` 适配器的字段映射、规范化、规则、可信度、缓存与密钥零泄漏。

## 硬安全约束（违反即停止）

1. **调用上限严格 ≤3 次上游 HTTP 请求**：写一个 `CountingClient`（包装 `httpx.Client` 或实现 `post(...)` 方法）统计发往 `TAVILY_BASE_URL` `/search` 的 POST 次数；一旦计数将超 3 次，直接抛出自定义 `BudgetExceeded` 异常熔断，不发第 4 个请求。
2. **失败即停**：任一次上游请求抛异常或返回降级/非 200/畸形 JSON，记录现象与降级码后**立即停止后续上游调用**，不为了「凑满 3 次」重试。直接用 `TavilyProvider(client=CountingClient(...))`（单次尝试路径，注意 `TavilyProvider.search` 内部若自带重试，确认其重试也走同一 client 因而计入 3 次上限；计数熔断兜底）。
3. **Key 零泄漏**：
   - **绝不读取/打开/打印 `.env` 文件**，不 `cat .env`、不 `Get-Content .env`。只通过 `from app.core import config` 访问 `config.TAVILY_API_KEY`，并只输出 `bool(config.TAVILY_API_KEY.strip())` 的 True/False。
   - 所有 stdout、日志、结果 JSON、异常 repr 汇总成文本后，用 Python 在**内存里**与 `config.TAVILY_API_KEY` 字符串比对：输出 `leak_hits = text.count(key)`（key 非空时）。若 `leak_hits > 0`，在报告中只写计数与出现位置类型（如「异常文本」），**绝不写出 Key 原文或片段**。
4. **不写库、不抓正文**：禁止调用 `online_import` / `import_evidence_batch` / 任何 DB 写函数；禁止访问 `api.tavily.com` 以外的域名；禁止抓搜索结果 URL 的正文页。运行前后确认 `data/wtt.db` 不存在（`Test-Path` 为 False）。
5. 不改任何源码和测试；不 `git add/commit/push`；`.env` 不动。

## 执行步骤

1. **前置检查**：`from app.core import config` → `key_configured = bool(config.TAVILY_API_KEY.strip())`（只打印 True/False；若为 False 立即停止并回报「Key 未加载」，不要读 `.env` 排查）；`Test-Path data/wtt.db` → False。
2. **调用 1（原始返回结构）**：用 `CountingClient` + `TavilyProvider` 查 `query="成都 宽窄巷子 门票 开放时间"`、`max_results=5`（确认 `search_depth="basic"`、`include_answer=False`、`include_raw_content=False`）。对返回结果：
   - 记录原始返回顶层 keys 与 `results` 条数；每条记录**原始字段名集合**（如 `title/url/content/raw_content/published_date/score`）以及是否有 `published_date`（若有值，只打印日期格式样例如 `YYYY-MM-DD` 或 ISO 字符串，不打印敏感内容）；
   - 本地跑 `normalize_results`（或 `normalize_citation`）→ 核对每条恰 9 键、`url` http(s)、`snippet`≤300、`title`≤200、`site_name`；跑 `credibility_for` 与 `extract_rule_matches` 统计各档可信度数量与规则命中条数；打印每条 `title`、`site_name`、`credibility`、命中的 `rule_matches`（标题是公开网页标题，可打印，但无需打印完整 snippet）。
3. **调用 2 + 缓存命中验证（`search_with_cache`）**：用同一个 `CountingClient` 包装的 `TavilyProvider` 作为 `provider` 参数，调 `web_search.clear_search_cache()` 后 `search_with_cache("成都 宽窄巷子 门票 开放时间", max_results=5, provider=p)`（这算第 2 次上游请求）→ 记录 `ok/from_cache`、条数、`retrieved_at` 与 `citations[*].retrieved_at` 是否一致；**紧接着同参数再调一次** `search_with_cache(...)` → 断言 `from_cache=True` 且 `CountingClient` 计数**未增加**（仍为 2），记录结果。
4. **调用 3（规则命中对比）**：若前 2 次均成功且计数仍 <3，调主题 ② `query="成都 武侯祠 门票 免费 预约"`、`max_results=5` → 同样本地规范化并统计 `free`/`paid`/`level` 规则命中与可信度分布（允许其中一条因歧义不命中——如实记录条数，不放宽规则）。若前 2 次已失败或计数达 3，跳过并写明原因。
5. **Key 泄漏扫描**：对全过程收集的响应 repr、stdout 文本、异常文本做内存比对，输出 `leak_hits`。
6. **写报告** `specs/008-source-search/live-probe-tavily.md`（新建，唯一仓库写域文件），包含：
   - 结论一句话（适配器与真实 Tavily 返回是否兼容 / 差异点）；
   - 真实 HTTP 请求次数（精确数字）与每次 query/状态/大致耗时；
   - 原始 `results` 字段名集合、`published_date` 是否返回及格式观察；
   - 规范化 9 键校验结果、可信度分布、规则命中统计（含歧义不命中实例若有）；
   - 缓存命中是否 0 额外请求、`retrieved_at` 一致性；
   - `leak_hits` 计数、`data/wtt.db` 状态（False）；
   - 发现的适配器差异/风险与后续建议（**只记录，不改代码**）。

## 写域

- 仓库内仅新建 `specs/008-source-search/live-probe-tavily.md`。
- 临时脚本/原始脱敏输出放 `C:/Users/mengzhe/AppData/Local/Temp/opencode/tavily-live-008/`（脚本里同样不得写 Key 原文；如需落盘中间 JSON，落盘前先做 `key` 替换为 `<REDACTED>` 的脱敏处理——只替换结果字符串，不打印原串）。

## 体量估计

约 8–10 分钟：单探针脚本（本地可反复调逻辑、上游最多 3 次）+ 1 份报告。

## 回报格式

结论（真实请求次数、是否兼容、缓存/规则/泄漏结论） → 证据路径（报告路径 + 关键统计数字，**不得含 Key**） → 下一步建议。禁止只读一句就结束。
