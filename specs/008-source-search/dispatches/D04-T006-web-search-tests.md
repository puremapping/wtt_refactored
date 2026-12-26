# Dispatch D04：T006 搜索服务底座测试先行（`tests/test_web_search.py`）

- **状态**：已批准（人于 2026-12-25「批准全部」）
- **覆盖 tasks.md**：T006（US1 测试先行）
- **前置**：W1 其余包（文档/配置/枚举）并行中；`app/services/web_search.py` 尚不存在。
- **目标**：只写 `tests/test_web_search.py`，覆盖 US1 服务底座全部行为，跑出干净的 TDD 预期失败。

## 必读输入（只读）

- `specs/008-source-search/data-model.md`（§1–§5、§9）
- `specs/008-source-search/contracts/evidence-search-contracts.md`（K1–K4、K7）
- `specs/008-source-search/quickstart.md` §2/§5
- `app/services/evidence.py`（`DIMENSIONS` 常量结构，用于 label 期望）

## 写域（只允许新建 1 个文件）

- `tests/test_web_search.py`

禁止改 `app/` 或其他测试文件；**禁止 `assert not hasattr` 占位断言**；禁止读取/打印 `.env` 或真实 `TAVILY_API_KEY`（测试里用 monkeypatch 假 Key `tvly-TEST-SECRET-123`）；不 `git add/commit/push`；零真实网络/LLM；`data/wtt.db` 不得出现。

## 测试写法硬要求

- 顶层不要 `from app.services.web_search import ...`；用辅助：
  ```python
  def _svc():
      import importlib
      return importlib.import_module("app.services.web_search")
  ```
  测试函数体内 `ev = _svc()` 再调属性 → 模块不存在时 collect 成功、运行全 failed（`ModuleNotFoundError`）。
- 假时钟：所有缓存/时间函数传 `now=datetime(...)` 注入；不 sleep。provider 用 fake 函数/类或 `httpx.MockTransport`（若用 `httpx` 需顶层可 import，已有依赖）。
- fixture（autouse 或显式）调用 `_svc().clear_search_cache()`（若属性不存在 try/except 容错以便红灯收集）。

## 必须覆盖（≥20 个测试函数/参数化实例）

1. **规范化与 URL**：合法 Tavily 响应 → `citations` 每条 9 键齐全；缺 url/`javascript:`/`data:` 条目丢弃；重复 URL（含仅 `#fragment` 不同）去重保留首次；`max_results` 上限生效；`title` 空用 host 兜底（≤200）；`snippet` >300 截断；`published_date` 非法置 `""`；`site_name` 去 `www.`；`retrieved_at` 为传入/当前时间 ISO；`rule_matches` 存在。
2. **可信度 `credibility_for`**：`https://wlt.sc.gov.cn/a`→`high`「官方/政府域名」；title 含「本文由AI生成」→`low`「含 AI 生成标识」；`https://bk.taobao.com/k/x`→`low`「低质聚合站点」；`https://gs.ctrip.com/a`→`medium`「OTA/媒体/社区站点」；同输入两次一致。
3. **规则 `extract_rule_matches`**：`免费开放 无需购票`→`ticket_free/free`（label 免费）；`门票 ¥60`、`需购票`→`paid`；`免费开放，园中园收费`（同时命中）→无 `ticket_free` match；`国家4A级旅游景区`→`level/4A`；`3A级…4A级`（多个）→无 `level` match；`RuleMatch` 恰 4 键 `dimension/dimension_label/value/value_label`；无任何规则命中返回 `[]`。
4. **缓存与刷新**：fake provider 计数：首次 `from_cache=False`、`retrieved_at/expires_at` 正确、上游 1 次；TTL 内二次 → `from_cache=True`、`retrieved_at` 不变、计数仍 1；`now` 推进超 TTL → 计数 2、`from_cache=False`；`force_refresh=True` 同 TTL 内也重调（计数 +1）；成功但 0 条结果也正常缓存（`ok=True,citations=[],degraded=None`）。
5. **降级与重试**：`config.TAVILY_API_KEY=""`（monkeypatch）→ `ok=False, degraded.code=="not_configured"`、provider/httpx 未调用、`citations==[]`、`retrieved_at is None`；provider 超时/429/500 → 重试后最多 2 次尝试、对应 `degraded.code` 为 `timeout`/`rate_limited`/`upstream_error`；401 不重试（1 次尝试）→ `upstream_error`；返回非 JSON/缺 results → `invalid_response`；**失败不写缓存**（失败后同查询再调仍会调上游；或缓存为空）；`degraded.message` 为中文固定短句、不含上游原文。
6. **密钥零泄漏**：monkeypatch 假 Key `tvly-TEST-SECRET-123`，遍历成功/超时/429/500/401/invalid_response 各响应 dict 序列化文本与 caplog 文本，断言 `tvly-TEST-SECRET-123` 不出现。
7. **SearchResponse 形状**：成功/降级响应均恰 7 键 `ok,query,from_cache,retrieved_at,expires_at,citations,degraded`。
8. **输入辅助**（若 `search_with_cache` 对空 query/超长直接抛/返回错误由实现约定——本测试统一约定：空/纯空白 `query` 由 `search_with_cache` 抛 `ValueError` 或返回降级由实现二选一？**冻结**：服务层 `search_with_cache` 对空/超长（>200）`query` 抛 `ValueError`（路由层负责转 400）；测试按此断言）；`max_results` 非 1–10 由调用方保证（路由层），服务层 clamp 或原样，测试不硬绑；`can_use_search()`：无 Key False、有假 Key True。

## 可机检验收判据

- `pytest --collect-only` 收集成功（≥20 项，0 collection error）。
- 当前运行 `passed == 0`、`failed == 收集数`（失败原因 `ModuleNotFoundError`/属性缺失）；`data/wtt.db` 不存在。
- 只新增 `tests/test_web_search.py`。

## 验证命令

```powershell
.venv/Scripts/python.exe -m pytest tests/test_web_search.py -o addopts="" -q
```

## 体量估计

约 10 分钟：单测试文件 ≥20 场景 + 1 条 pytest 命令；与 W1 其余包写域互不重叠。

## 回报格式

结论（收集数、failed/passed 与失败原因确认） → 证据路径（文件路径 + pytest 输出 + `data/wtt.db` 检查） → 下一步建议。禁止只读一句就结束。
