# Dispatch D06：T008 搜索/保存 API 与在线导入服务测试先行（`tests/test_web_search_api.py`）

- **状态**：已批准（2026-12-25「批准全部」）
- **覆盖 tasks.md**：T008（US2 测试先行）
- **前置**：W2 与 D05 并行；`web_search.online_import` 与路由尚不存在。
- **目标**：只写 `tests/test_web_search_api.py`，覆盖服务级 `online_import`、API 两端点、限流、降级、baseline 无关的契约断言；跑出干净红灯。

## 必读（只读）

- `specs/008-source-search/data-model.md` §6、§7（`OnlineImportRequest.*`/`OnlineImportResult.*`/参数/错误码/限流）、§9
- `specs/008-source-search/contracts/evidence-search-contracts.md` K5、K7
- `specs/008-source-search/quickstart.md`
- 007 测试风格：`tests/test_evidence_api.py`、`tests/conftest.py`（`tmp_db` fixture、TestClient 写法）、`app/routers/evidence.py`

## 写域（只允许新建 1 个文件）

- `tests/test_web_search_api.py`

禁止改 `app/` 或其他测试；禁止 `assert not hasattr` 占位；禁止读/打印 `.env` 或真实 Key（假 Key 用 `tvly-TEST-SECRET-123`）；不 `git add/commit/push`；零真实网络/LLM；`data/wtt.db` 不得出现。

## 测试分组（函数名带前缀便于 `-k`）

- `test_service_online_import_*`（`-k service_online_import`）：
  - 校验：缺 city/name、citations 空/超 10、坏 url（非 http(s)/超 500）、坏时间（非法 ISO）、超长字段 → 返回错误列表含固定 code（按 data-model §6.2 错误码集合）。
  - 客户端传入的 `credibility`/`rule_matches`/`dimension`/`value` 被忽略，服务端重算（构造一条标题/摘要含「免费开放」的 citation → `dimension=ticket_free, value=free`；gov URL → high）。
  - 生成 evidence item：`source_kind="web"`、`is_demo=False`、`evidence_type="objective"`、`source_name`、`source_url`、`summary` 截断 200、`evidence_time/time_basis`（有 published_date → published；否则 collected）、`credibility` 重算。
  - 未命中规则计 `skipped_unmatched`（不入库）。
  - 经 `tmp_db` 导入后 `evidence.query_evidence` / `evidence.build_cross_checks` 可见；重复保存全 `unchanged`；冲突场景（free vs paid 两条 citation）交叉验证 `status=="conflicting"` 且 `citations` 含双方。
  - `cities.city_names()` 与 `attractions` 行数不变。
- `test_api_search_*`（`-k api_search`）：
  - `GET /api/evidence/search` 参数 400：空 `q`、`q` 201 字、`max_results=0/11/abc`、`refresh=yes`。
  - 成功 200：响应恰 7 键、`citations` 每条 9 键、`from_cache` 首次 False 二次 True；`refresh=1` 绕过缓存。
  - 无 Key 降级 200：`ok=False, degraded.code=="not_configured"`。
  - 限流：monkeypatch 阈值（`WEB_SEARCH_RATE_ANON_PER_MIN=1` 并重置限流器）→ 第 2 次 429。
- `test_api_online_import_*`（`-k api_online_import`）：
  - `POST /api/evidence/online-import` 400（缺 city/name、citations 空/超 10、坏 url/time）。
  - 成功 200 `OnlineImportResult` 7 键（`ok,count,inserted,updated,unchanged,skipped_unmatched,errors`，`count==inserted+updated+unchanged`）。
  - `POST /api/chat` 路径存在且 `/api/evidence/search`、`/api/evidence/online-import` 在 OpenAPI 中。
- 所有需要模块的函数用 `importlib.import_module("app.services.web_search")` 延迟导入；路由通过 `from app.main import app`（若路由未实现，404 或属性缺失即失败）。
- fixture 调用 `clear_search_cache()`（容错 try/except 便于红灯收集）。

## 验收判据

- `pytest --collect-only` 成功（≥15 项，0 collection error）；当前运行 `passed==0`、全部 failed（`AttributeError`/`ModuleNotFoundError`/404 断言失败）；`data/wtt.db` 不存在；只新增 1 文件。

## 验证命令

```powershell
.venv/Scripts/python.exe -m pytest tests/test_web_search_api.py -o addopts="" -q
```

## 体量估计

约 10 分钟：单测试文件。

## 回报格式

结论（收集数/failed 数/失败原因） → 证据路径 → 下一步建议。禁止只读一句就结束。
