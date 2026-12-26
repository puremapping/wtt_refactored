# Dispatch D05：T007 搜索服务底座 `app/services/web_search.py`（US1）

- **状态**：已批准（2026-12-25「批准全部」）
- **覆盖 tasks.md**：T007
- **依赖**：T004（config 常量）、T005（SOURCE_KINDS web）已落盘；T006 测试文件 `tests/test_web_search.py` 已先行红灯。
- **目标**：实现 US1 底座使 `tests/test_web_search.py` 全绿。**不写** `online_import` / `consume_chat_budget`（后续任务追加）。

## 必读（只读）

- `specs/008-source-search/data-model.md` §1–§5（字段约束、可信度规则、结论规则、缓存、响应/降级码）
- `specs/008-source-search/contracts/evidence-search-contracts.md` K1–K4
- `specs/008-source-search/research.md` R1–R4
- `tests/test_web_search.py`（T006 写的测试，按它对齐函数名/签名；若测试里对某个签名约定不同，以测试为准并在回报中说明）
- `app/core/config.py`、`app/services/evidence.py`（`DIMENSIONS` 取 label）

## 写域（只允许 1 个文件）

- `app/services/web_search.py`（新建）

禁止改测试/config/evidence/其他任何文件；不改 `tests/test_web_search.py` 断言（若发现测试本身与契约矛盾，回报说明，不要偷偷改测试）；不 `git add/commit/push`；零真实网络（用注入 provider / `httpx.MockTransport`）；不读 `.env`；`data/wtt.db` 不得出现。

## 实现要点

- 常量：`MAX_QUERY_LEN=200`、`MAX_RESULTS_CAP=10`、`DEFAULT_RESULTS=5`、`SNIPPET_MAX=300`、`TITLE_MAX=200`、`URL_MAX=500`、`LOW_QUALITY_DOMAINS={"bk.taobao.com"}`、`AI_MARKERS`、`FREE_RE`/`PAID_RE`/`LEVEL_RE`、`DEGRADED_CODES`、固定中文降级 message（5 码）。
- `credibility_for(url, title, snippet)` → `(credibility, reason)`：gov（`.gov.cn` / `.gov` 域名或 `gov.` 子域）→ `high`「官方/政府域名」；title/snippet 含 AI 生成标识（`本文由AI生成`/`AI生成`）→ `low`「含 AI 生成标识」；`bk.taobao.com` → `low`「低质聚合站点」；其余 → `medium`「OTA/媒体/社区站点」。优先级按契约顺序（gov 优先？——按契约/data-model §3 顺序，测试为准）。
- `extract_rule_matches(title, snippet)`：`ticket_free` 免费/收费双命中→不产出；`level` 唯一 1A–5A 才产出；`RuleMatch` 恰 4 键 `dimension/dimension_label/value/value_label`，label 取 `evidence.DIMENSIONS`（不可变引用）。
- URL 规范化：仅 http(s)、去 fragment、去重保留首次、`title` 空用 host 兜底、`snippet` 截断 300、`published_date` 非法置 `""`、`site_name` 去 `www.`。
- `TavilyProvider`：`httpx.Client` 可注入；`POST {TAVILY_BASE_URL}/search`，`Authorization: Bearer <key>`，body `query/search_depth="basic"/include_answer=False/include_raw_content=False/max_results`；异常映射 5 码；重试 ≤1 仅 timeout/429/5xx；401/403 不重试；绝不把 Key 或上游原文放进响应/异常/日志。
- 缓存：模块级 `_CACHE` dict + `threading.Lock`；key `(query.strip(), max_results)`；TTL 读 `config.WEB_SEARCH_CACHE_TTL_SECONDS`；`force_refresh=True` 绕过；失败不缓存；`clear_search_cache()`。
- `search_with_cache(query, max_results=None, force_refresh=False, *, now=None, provider=None)`：空/纯空白或 >200 抛 `ValueError`；返回 7 键 dict；`can_use_search()` = `bool(config.TAVILY_API_KEY.strip())`（动态读 config 属性以便 monkeypatch）。
- `normalize_citation` 等辅助函数名尽量与测试对齐。

## 验收判据

- `pytest tests/test_web_search.py -o addopts="" -q` 全绿（0 failed）。
- `pytest tests/test_evidence_model.py -o addopts="" -q` 仍 57 passed（无副作用）。
- 只新增 1 文件；`data/wtt.db` 不存在；测试无真实网络（可在测试/回报中确认 provider 均为注入）。

## 验证命令

```powershell
.venv/Scripts/python.exe -m pytest tests/test_web_search.py -o addopts="" -q
```

## 体量估计

约 14 分钟：单服务文件 + 1 条 pytest。

## 回报格式

结论（passed/failed、关键实现差异说明） → 证据路径（文件路径 + pytest 输出 + `data/wtt.db` 检查） → 下一步建议。禁止只读一句就结束。
