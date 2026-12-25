# Dispatch D11：T012 `app/routers/evidence.py` 追加两路由 + 限流（US2）

- **状态**：已批准（2026-12-25「批准全部」）
- **覆盖 tasks.md**：T012
- **前置**：D09 完成（`web_search.online_import` 已实现）；D06 测试已落盘。
- **目标**：在 `app/routers/evidence.py` 追加 `GET /api/evidence/search` 与 `POST /api/evidence/online-import` 及限流，使 `pytest tests/test_web_search_api.py -k api` 全绿。

## 必读（只读）

- `specs/008-source-search/data-model.md` §7.1/§7.2（参数/错误码/限流）、§5.2/§6
- `specs/008-source-search/contracts/evidence-search-contracts.md` K4、K5、K7
- `tests/test_web_search_api.py` 的 `test_api_*`（对齐 400/429/200 细节）
- 现有 `app/routers/evidence.py`（不改现有 `GET /api/evidence`）、`app/core/ratelimit.py`（`SlidingWindowLimiter` 既有实现，按其 API 复用）、`current_user_optional` 依赖位置（参考现有路由用法）

## 写域（只允许 1 个文件）

- `app/routers/evidence.py`（追加；不改现有 `GET /api/evidence` 行为）

禁止改测试/web_search/其他路由；不 `git add/commit/push`；零网络/LLM；不碰 `.env`；`data/wtt.db` 不得出现（测试用 tmp_db）。

## 实现要点

- `GET /api/evidence/search`：参数 `q`（必填 str，非空、≤200）、`max_results`（可选 str，默认配置值，须整数 1–10）、`refresh`（可选，仅 `0`/`1`，其他 400）；非法一律 400。调 `web_search.search_with_cache(q, max_results=..., force_refresh=(refresh=="1"))`；返回 7 键 `SearchResponse`。限流：两个 `SlidingWindowLimiter` 或一个带档位的限流器，匿名用 `WEB_SEARCH_RATE_ANON_PER_MIN`（10/min）、登录用 `WEB_SEARCH_RATE_USER_PER_MIN`（30/min）；`current_user_optional` 取用户；超限 429；测试 monkeypatch 阈值后生效（限流器需能读到 monkeypatch 后的 config 值或提供重置函数——按测试断言实现）。
- `POST /api/evidence/online-import`：JSON body 解析；调 `web_search.online_import(city, name, citations)`；校验失败返回 400（`detail` 为错误列表/字符串，按测试断言）；成功 200 返回 7 键结果；共用同一限流器。
- 路由只做校验/限流/调服务/组响应，业务逻辑在 `web_search`。
- 若 `SlidingWindowLimiter` 构造参数或 key 规则不适用，读其源码后最小适配（不改 ratelimit 模块本身——若必须改，停下回报，不越写域）。

## 验收判据

- `pytest tests/test_web_search_api.py -k api -o addopts="" -q` 全绿。
- `pytest tests/test_evidence_api.py -o addopts="" -q` 全绿（既有断言不受影响；注意 paths 集合比较：新增两路径后 `test_evidence_api.py:217-228` 需与 baseline 同步——若该测试在 baseline 更新（D12）前失败，记录并说明是预期中间态，不要改测试）。
- 只改 1 文件；`data/wtt.db` 不存在。

## 验证命令

```powershell
.venv/Scripts/python.exe -m pytest tests/test_web_search_api.py -k api -o addopts="" -q
```

## 体量估计

约 12 分钟：单路由文件追加 + 定向 pytest。

## 回报格式

结论（含 `test_evidence_api.py` 是否因 baseline 未更新而预期失败） → 证据路径 → 下一步建议。禁止只读一句就结束。
