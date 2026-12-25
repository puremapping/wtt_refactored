---
description: "Task list — 008 在线多源搜索与真实来源接入（含对话助手自动搜索 B 并入）"
---

# Tasks: 在线多源搜索与真实来源接入

**Input**: `specs/008-source-search/` 的 plan.md、spec.md、research.md（R1–R7）、data-model.md（§1–§10）、contracts/evidence-search-contracts.md（K1–K8）、quickstart.md

**Prerequisites**: 007 已提交 `fd29dea`（分支 `parent/dialogue-guidance-eval`，8 个本地提交未 push）；全量基线 1476 passed、node 29 pass、契约 19 passed、`data/wtt.db` 不存在；用户已把 `TAVILY_API_KEY` 写入仓库根 `.env`（`.env` 被 gitignore，任何代码/测试/文档/回报不读不写不打印其值；测试环境默认无 Key）。

**Tests**: 按 constitution IV 与 spec FR-013/FR-014–017 测试先行（TDD）；新增独立测试文件，不修改既有测试断言；OpenAPI baseline 仅有意 additive 新增 `/api/evidence/search`（GET）与 `/api/evidence/online-import`（POST）两条路径（深度比对其余 paths/components 完全相等）。pytest 一律 `-o addopts=""`；默认零真实网络/零真实 Key 依赖/零真实 LLM/零真实 `data/wtt.db`。

**Organization**: Feature Phase = Setup → Foundational（文档/配置/枚举）→ US1（P1 搜索适配与缓存降级）→ US2（P2 在线来源接入证据与面板）→ US4（P2 对话助手自动联网搜索，用户选 B 并入）→ US3（P3 安全/配额/合规护栏审计）→ Polish。并行判据 = 写域不重叠 + 无未完成依赖。

> **启动门提醒（orchestrator）**：派发 coder 前 MUST 先把每批任务书写入 `specs/008-source-search/dispatches/` 交人工显式批准；reviewer 通过后 orchestrator 才勾 `[X]`。子代理不得 commit/push、不得派生、不得越写域。

## Path Conventions

- 后端：`app/core/config.py`（additive 9 常量）、`app/services/evidence.py`（仅 `SOURCE_KINDS` 1 行）、`app/services/web_search.py`（新增，跨 US1/US2/US4 单写者顺序追加）、`app/routers/evidence.py`（追加 2 路由 + 限流）、`app/services/tools.py`、`app/services/conversation/policies.py`、`app/services/conversation/orchestrator.py`、`app/routers/chat.py`。
- 前端：`web/src/evidence.js`、`web/src/evidence.css`、`app/static/evidence.js`、`app/static/evidence.css`（双路径扩展）；`web/src/app.js`、`app/static/app.js`（各仅 1 行事件派发）。不改 `chat.html`、`style.css`、7 入口。
- 文档/配置样例：`docs/design/DESIGN-source-search.md`、`docs/README.md`、`docs/decisions.md`、`.env.example`。
- 测试（新增独立文件）：`tests/test_web_search.py`、`tests/test_web_search_api.py`、`tests/test_web_search_chat_tool.py`、`tests/test_web_search_safety.py`、`tests/test_source_search_frontend.py`、`web/tests/evidence-search.test.js`；OpenAPI `tests/baseline/openapi-baseline.json` 仅 additive 加 2 路径。
- 只读复用不改：`app/services/conversation/guidance.py`、`profile.py`、`simulation/*`、`app/services/recommend.py`、`itinerary*.py`、`agent_runtime.py`、`wtt_core/`、既有测试文件、`tests/test_evidence_model.py`（其 `weird_kind` 非法枚举断言不受 `web` 新增影响）、`tests/test_evidence_api.py`（paths 集合比较两端同步新增后仍相等）。

---

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: 确认 007 提交后基线绿、记录快照；只读。

- [X] T001 运行离线基线 `.venv/Scripts/python.exe -m pytest tests/ products/miniapp/mvp/tests/ -o addopts="" -q` 确认 0 failed（预期约 1476 passed，记录实际数），运行前后检查 `data/wtt.db` 不存在；确认 `tests/conftest.py` 未设置 `TAVILY_API_KEY`（测试环境默认无 Key，`web_search.can_use_search()` 应为 False）。
- [X] T002 [P] 只读记录变更前快照：当前 `tests/baseline/openapi-baseline.json` 的 SHA256（007 提交后的新基线）、`node --test web/tests/evidence.test.js web/tests/walks.test.js` 与 `test_openapi_contract.py`/`test_frontend_contract.py` 当前通过数、`git status --porcelain -uall` 与 `git diff --name-only`（预期 tracked 0 修改）。

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: 文档/决策/配置样例、配置常量与 `web` 来源枚举（三者写域互不重叠，可并行）；全部完成前不进入 US 实现。

- [X] T003 [P] 编写在线搜索规范文档 `docs/design/DESIGN-source-search.md`（覆盖 K1–K8：适配器请求/9 键 `OnlineCitation`、可信度规则表与理由标签、两条结论规则正则与歧义不判、缓存 TTL/刷新/失败不缓存、降级 5 码与固定中文 message、两端点参数/400/429/响应形状、在线证据保存映射与 `source_kind="web"`、对话工具闸门 G1–G7 与预算、前端联网区与事件联动、密钥与合规边界）；在 `docs/README.md` 设计文档表加一行 `design/DESIGN-source-search.md`；在 `docs/decisions.md` 末尾追加 `D-012 在线搜索采用 Tavily 适配器 + 短 TTL 缓存 + 确定性规则 + 对话工具闸门`（被否：静态快照会腐烂、后端硬抓平台页、前端直连暴露 Key、加第三次 LLM 调用合成回答、LLM 判摘要结论）；在 `.env.example` 追加 `TAVILY_API_KEY=`（空值 + tavily.com 申请注释）、`TAVILY_BASE_URL`、`WEB_SEARCH_CACHE_TTL_SECONDS`、`WEB_SEARCH_MAX_RESULTS`、`WEB_SEARCH_TIMEOUT_SECONDS`、`WEB_SEARCH_RATE_ANON_PER_MIN`、`WEB_SEARCH_RATE_USER_PER_MIN`、`WEB_SEARCH_CHAT_PER_SESSION`、`WEB_SEARCH_CHAT_PER_USER_DAY` 注释示例（**绝不写入真实 Key**）。约束引用 contracts K1–K8、data-model §1–§10；只写上述 4 文件。
- [X] T004 [P] 在 `app/core/config.py` additive 追加 9 个配置常量（`os.environ.get` 风格、带默认值，缺失不抛错）：`TAVILY_API_KEY`（默认 `""`）、`TAVILY_BASE_URL`（`"https://api.tavily.com"`）、`WEB_SEARCH_CACHE_TTL_SECONDS`（int `21600`）、`WEB_SEARCH_MAX_RESULTS`（int `5`）、`WEB_SEARCH_TIMEOUT_SECONDS`（float `10`）、`WEB_SEARCH_RATE_ANON_PER_MIN`（int `10`）、`WEB_SEARCH_RATE_USER_PER_MIN`（int `30`）、`WEB_SEARCH_CHAT_PER_SESSION`（int `3`）、`WEB_SEARCH_CHAT_PER_USER_DAY`（int `20`）；不改既有常量与 `_load_env`。用 `.venv/Scripts/python.exe -c` 在清空相关 env 的子进程断言 9 个默认值正确且 `import app.core.config` 不报错。约束引用 `data-model.md` §7 `Config.TAVILY_API_KEY`、`Config.TAVILY_BASE_URL`、`Config.WEB_SEARCH_CACHE_TTL_SECONDS`、`Config.WEB_SEARCH_MAX_RESULTS`、`Config.WEB_SEARCH_TIMEOUT_SECONDS`、`Config.WEB_SEARCH_RATE_ANON_PER_MIN`、`Config.WEB_SEARCH_RATE_USER_PER_MIN`、`Config.WEB_SEARCH_CHAT_PER_SESSION`、`Config.WEB_SEARCH_CHAT_PER_USER_DAY`。
- [X] T005 [P] 在 `app/services/evidence.py` 的 `SOURCE_KINDS` additive 加一项 `"web": "在线检索"`（仅此 1 行，不改校验/导入/查询/交叉验证/喂料任何函数）。跑 `pytest tests/test_evidence_model.py -o addopts="" -q` 应仍 57 passed（其非法枚举样例 `weird_kind` 不受影响）。约束引用 `data-model.md` §9 Evidence 映射 `source_kind="web"`、contracts K5/K7。

**Checkpoint**: 文档/决策/`.env.example`、9 个配置常量与 `web` 枚举就绪；tracked 改动仅 `app/core/config.py`、`app/services/evidence.py`、`docs/README.md`、`docs/decisions.md`、`.env.example`。

---

## Phase 3: User Story 1 - 按需实时搜索与真实来源引用 (Priority: P1) 🎯 MVP

**Goal**: 交付 `app/services/web_search.py` 的搜索底座：Tavily 适配器（可注入 provider/httpx）、9 键规范化、可信度分级、两条结论规则、进程内 TTL 缓存与刷新、降级与重试、密钥零泄漏；纯服务层离线可测。

**Independent Test**: `tests/test_web_search.py` 全绿（mock provider + 假时钟）：规范化字段/去重/上限/URL 白名单；可信度 4 条规则；规则命中/歧义不判；缓存 TTL 内不调上游、过期/刷新重调、失败不缓存；无 Key 零网络降级、超时/429/5xx 重试 ≤1、401 不重试、畸形 JSON 降级；响应/错误/日志不含 Key 原文。

### Tests for US1 (write FIRST, expect FAIL)

- [X] T006 [P] [US1] 创建预期失败的 `tests/test_web_search.py`（顶层 `import importlib` + `_svc()` 内 `importlib.import_module("app.services.web_search")` 避免 collection error；用 mock provider 与 `httpx.MockTransport`；注入 `now` 假时钟；fixture 调 `clear_search_cache()`）：
  - 规范化：`normalize_citation`/provider 解析含缺 url/非 http(s)（`javascript:`/`data:`）丢弃、重复 URL 去重、`max_results` 上限、`title` 空用 host 兜底、`snippet` ≤300 截断、`published_date` 非法置空、`retrieved_at` 为本次时间、`site_name` 去 `www.`；返回固定 9 键。
  - 可信度：`.gov.cn`/`.gov` → `high`「官方/政府域名」；含 `本文由AI生成`/`AI生成` → `low`「含 AI 生成标识」；`bk.taobao.com` → `low`「低质聚合站点」；普通站 → `medium`；同输入两次结果一致。
  - 规则：`免费开放 无需购票`→`free`；`门票 ¥60`/`需购票`→`paid`；同文本含免费与收费→不产出（歧义）；`国家4A级`→`4A`；同时 3A 与 4A→不产出；`RuleMatch` 4 键含中文 label。
  - 缓存与刷新：首次调用上游计数 1、`from_cache=False`；TTL 内二次调用计数仍 1、`from_cache=True` 且 `retrieved_at` 不变；假时钟超 TTL 后计数 2；`force_refresh=True` 计数 +1 且 `from_cache=False`；上游降级/异常不写缓存（失败后缓存仍空或旧值不变）。
  - 降级：monkeypatch `config.TAVILY_API_KEY=""` → `ok=False, degraded.code=="not_configured"` 且 provider/httpx 未被调用；mock 超时/429/500 → 最多 2 次尝试后 `timeout`/`rate_limited`/`upstream_error`；401 只 1 次尝试不重试；畸形 JSON → `invalid_response`；`degraded.message` 不含上游原文。
  - 密钥零泄漏：monkeypatch 假 Key `tvly-TEST-SECRET-123` 后遍历成功/各类失败响应、异常对象字符串与 `caplog` 输出，断言均不含该串。
  约束引用 `data-model.md` §2 `OnlineCitation.title`、`OnlineCitation.url`、`OnlineCitation.snippet`、`OnlineCitation.site_name`、`OnlineCitation.published_date`、`OnlineCitation.retrieved_at`、`OnlineCitation.credibility`、`OnlineCitation.credibility_reason`、`OnlineCitation.rule_matches`、§3 可信度规则、§4 `RuleMatch.dimension`、`RuleMatch.dimension_label`、`RuleMatch.value`、`RuleMatch.value_label`、§5 `SearchResponse.ok`、`SearchResponse.query`、`SearchResponse.from_cache`、`SearchResponse.retrieved_at`、`SearchResponse.expires_at`、`SearchResponse.citations`、`SearchResponse.degraded`、`Degraded.code`、`Degraded.message`、§5.1 `CacheEntry.key`、`CacheEntry.citations`、`CacheEntry.retrieved_at`、`CacheEntry.expires_at`、contracts K1–K4。

### Implementation for US1

- [X] T007 [US1] 新建 `app/services/web_search.py` 实现 US1 底座：常量（`MAX_QUERY_LEN=200`、`MAX_RESULTS_CAP=10`、`DEFAULT_RESULTS=5`、`SNIPPET_MAX=300`、`TITLE_MAX=200`、`LOW_QUALITY_DOMAINS={"bk.taobao.com"}`、`FREE_RE`/`PAID_RE`/`LEVEL_RE`、`AI_MARKERS`、`DEGRADED_CODES`）；`credibility_for(url,title,snippet)`；`extract_rule_matches(title,snippet)`（复用 `evidence.DIMENSIONS` 取 label）；`normalize_url`/`site_name_from_url`/`_normalize_results`；`TavilyProvider`（`httpx.Client` 可注入，`POST {TAVILY_BASE_URL}/search` 带 Bearer Key、`search_depth="basic"`、`include_answer=False`、`include_raw_content=False`；异常映射 5 码、重试 ≤1 仅 timeout/429/5xx、401/403 不重试、不暴露 Key/上游原文）；进程内缓存 `_CACHE`+锁、`search_with_cache(query, max_results=None, force_refresh=False, *, now=None, provider=None)`、`clear_search_cache()`、`can_use_search()`。使 T006 全绿。**本任务不写 `online_import`/预算函数**（后续追加）。约束引用 `data-model.md` §1 `Config.TAVILY_API_KEY`、`Config.TAVILY_BASE_URL`、`Config.WEB_SEARCH_CACHE_TTL_SECONDS`、`Config.WEB_SEARCH_MAX_RESULTS`、`Config.WEB_SEARCH_TIMEOUT_SECONDS`、§2 `OnlineCitation.*` 9 字段、§3、§4 `RuleMatch.*`、§5 `SearchResponse.*`/`Degraded.*`/`CacheEntry.*`、contracts K1–K4。

**Checkpoint**: US1 可独立交付：`web_search` 搜索底座离线可测，mock provider 下所有规范化/分级/规则/缓存/降级/密钥测试全绿。

---

## Phase 4: User Story 2 - 在线来源接入 007 证据与交叉验证展示 (Priority: P2)

**Goal**: 在线来源显式保存为 007 证据（`source_kind="web"`、服务端重算规则/可信度、幂等 upsert）并进入交叉验证；新增 `GET /api/evidence/search` 与 `POST /api/evidence/online-import`（含限流、400 校验、降级 200）与 OpenAPI baseline 仅 additive 两路径；前端双路径扩展「联网查最新来源」区并渲染安全。

**Independent Test**: `tests/test_web_search_api.py`、`web/tests/evidence-search.test.js`、`tests/test_source_search_frontend.py` 全绿；保存后临时库出现 `source_kind="web"` 证据，冲突场景 `/api/evidence` 返回「客观事实冲突」且双方 `citations` 保留；`cities.city_names()`/`attractions` 不变；`/api/chat` 与既有 OpenAPI paths 深度不变。

### Tests for US2 (write FIRST, expect FAIL；3 个独立文件互不重叠)

- [X] T008 [P] [US2] 创建预期失败的 `tests/test_web_search_api.py`（测试函数名分组便于 `-k`：`test_service_online_import_*`、`test_api_search_*`、`test_api_online_import_*`；用 `tmp_db` 临时库与 TestClient，mock provider）：
  - 服务级（`-k service_online_import`）：`online_import(city,name,citations)` 校验 city/name/citations（空/超 10/坏 url/坏时间/超长 → 错误列表含固定 code）；服务端忽略客户端传入的 `credibility/rule_matches/dimension/value` 并重算；生成 item 字段（`source_kind="web"`、`is_demo=False`、`evidence_type="objective"`、`source_name`、`source_url`、`summary`、`evidence_time/time_basis`（有 published_date 用 published，否则 collected）、`credibility` 重算）；未命中规则计 `skipped_unmatched`；经临时库导入后 `query_evidence`/`build_cross_checks` 可见；重复保存全 `unchanged`；冲突场景（free vs paid 两条 citation）交叉验证 `status=="conflicting"` 且 `citations` 含双方；`cities.city_names()` 与 `attractions` 行数不变。
  - API 搜索（`-k api_search`）：`GET /api/evidence/search` 参数校验 400（空 `q`、`q` 201 字、`max_results=0/11/abc`、`refresh=yes`）；成功 200 形状 7 键与 `citations` 9 键、`from_cache`；`refresh=1` 绕过缓存；无 Key 降级 200 `ok=False, degraded.code=="not_configured"`；限流（把限流阈值 monkeypatch 为 1 后第 2 次 429）。
  - API 保存（`-k api_online_import`）：`POST /api/evidence/online-import` 400（缺 city/name、citations 空/超 10、坏 url/time）；成功 200 `OnlineImportResult` 7 键（`count==inserted+updated+unchanged`、`skipped_unmatched`）；`/api/chat` POST 存在且既有 paths 集合（除新增两路径外）与 baseline 一致。
  约束引用 `data-model.md` §6 `OnlineImportRequest.city`、`OnlineImportRequest.name`、`OnlineImportRequest.citations`、`OnlineImportResult.ok`、`OnlineImportResult.count`、`OnlineImportResult.inserted`、`OnlineImportResult.updated`、`OnlineImportResult.unchanged`、`OnlineImportResult.skipped_unmatched`、`OnlineImportResult.errors`、§7.1/§7.2 参数与错误码、contracts K5/K7。

- [X] T009 [P] [US2] 创建预期失败的 `web/tests/evidence-search.test.js`（`node:test` + `assert/strict`，import `../src/evidence.js` 的 `credibilityLabel`、`renderOnlineCitation`、`renderOnlineResults`；≥10 个 `test()`）：`credibilityLabel` 三档（high→高可信、medium→中可信、low→低可信、未知回退）；`renderOnlineCitation` 含标题/`site_name`/`retrieved_at`/`snippet`/`rule_matches` 标签（如「是否免费：免费」）/可信度与理由；注入 `<img src=x onerror=...>`、`<script>` 被转义；`safeUrl` 拦截 `javascript:`/`data:`/`demo://` 不生成 `<a href>`，安全 http(s) 链接带 `rel="noopener noreferrer"` 且 `href` 转义；`renderOnlineResults`：`from_cache:true` 含「缓存结果」与检索时间、`ok:false` 显示 `degraded.message`、空 citations 显示「本次未搜到相关公开来源」、正常结果渲染全部 citations 不截断。约束引用 contracts K6、data-model §2/§5.2/§8。
- [X] T010 [P] [US2] 创建预期失败的 `tests/test_source_search_frontend.py`：两份 JS（`web/src/evidence.js`、`app/static/evidence.js`）均含 `/api/evidence/search`、`/api/evidence/online-import`、`credibilityLabel`、`renderOnlineCitation`、`renderOnlineResults` 标识符；`web/src/evidence.js` 含 `export` 这些函数；两份 `app.js` 不含 `source-evidence-panel`（007 契约）；`web/chat.html` 与 `app/templates/chat.html`、7 入口文件名与 `style.css` 未改（可断言不存在新页面入口）。约束引用 contracts K6/K7。
- [X] T011 [US2] 在 `app/services/web_search.py` 末尾追加 `online_import(city, name, citations) -> dict` 与私有校验/映射辅助（只读复用 `evidence.DIMENSIONS` 与 `evidence.import_evidence_batch`，不改 evidence 模块）：按 K5/data-model §6 校验 6 个输入键、重算 `credibility_for`/`extract_rule_matches`、生成 evidence items（`source_kind="web"`、`is_demo=False`、`evidence_type="objective"`、`evidence_time/time_basis`、`source_name` 兜底、`source_url`、`source_ref=""`、`summary` 截断 200）、`skipped_unmatched` 计数、调用 `import_evidence_batch` 返回 7 键结果。使 `pytest tests/test_web_search_api.py -k service_online_import` 通过（T006 模型测试仍绿）。约束引用 `data-model.md` §6.1/§6.2/§6.3 `OnlineImportRequest.*`、`OnlineImportResult.*`、§9 Evidence 映射、contracts K5。
- [X] T012 [US2] 在 `app/routers/evidence.py` 追加两路由（不改现有 `GET /api/evidence`）：`GET /api/evidence/search`（`q`/`max_results`/`refresh` 按 str 接收手动校验、非法 400；调 `web_search.search_with_cache`；返回 7 键 `SearchResponse`；限流用新 `SlidingWindowLimiter` 匿名/登录两档读 `WEB_SEARCH_RATE_ANON_PER_MIN`/`WEB_SEARCH_RATE_USER_PER_MIN`，`current_user_optional`，超限 429）与 `POST /api/evidence/online-import`（JSON body 解析、校验失败 400 `detail` 列表/字符串、调 `web_search.online_import` 返回 7 键、共用限流器）；不写 DB 除 online_import 外、不调 LLM。使 `pytest tests/test_web_search_api.py -k api` 通过。约束引用 `data-model.md` §7.1/§7.2 参数/错误码、`SearchResponse.*` 7 键、`OnlineImportResult.*`、contracts K5。
- [X] T013 [US2] 有意 additive 更新 `tests/baseline/openapi-baseline.json`：仅新增 `/api/evidence/search`（get）与 `/api/evidence/online-import`（post）两个节点；用 Python 深度比对 HEAD 版本断言 `added_paths == ["/api/evidence/search", "/api/evidence/online-import"]`、`removed_paths == []`、其余 paths 与 components 完全相等（沿用 007 D15 方法）。使 `pytest tests/test_openapi_contract.py tests/test_evidence_api.py` 全绿（不改测试断言）。约束引用 contracts K5/K7。
- [X] T014 [US2] 实现前端联网区（写域 4 文件）：`web/src/evidence.js` 与 `app/static/evidence.js` 追加 `credibilityLabel`/`renderOnlineCitation`/`renderOnlineResults`（同名实现）并在现有 `#source-evidence-panel` 顶部自挂载「联网查最新来源」子区（query/city/name 输入、强制刷新 checkbox、联网搜索/保存按钮、状态与结果区；不自动搜索；搜索调 `GET /api/evidence/search?...`，保存把 6 键 citations + city/name POST `/api/evidence/online-import`（`Content-Type: application/json`），成功后重新 `GET /api/evidence?limit=200` 刷新交叉验证区并显示导入摘要，city/name 空时前端提示不发送）；`web/src/evidence.css` 与 `app/static/evidence.css` 追加 `.ev-online-*` 样式；全部动态文本 `escapeHtml`、链接仅 `safeUrl`+`rel="noopener noreferrer"`；不改 `chat.html`/`app.js`/`style.css`。使 `node --test web/tests/evidence-search.test.js` 与 `pytest tests/test_source_search_frontend.py` 全绿。约束引用 contracts K6、data-model §8。

**Checkpoint**: US2 可独立验收：两端点 + 限流 + baseline additive；在线来源保存进 007 证据并参与交叉验证（冲突双方保留）；前端联网区安全渲染与保存可用。

---

## Phase 5: User Story 4 - 对话助手按需自动联网搜索 (Priority: P2，用户选 B 并入)

**Goal**: 复用既有对话工具链接入 `web_search` 工具：仅可用时提供、服务端意图/参数/每轮/预算四道闸、router 执行（缓存优先、超限过滤 tool_calls）、兜底话术；`/api/chat` 9 字段与两次模型调用不变；前端 `app.js` 各 1 行事件派发 + `evidence.js` 监听自动拉缓存结果。

**Independent Test**: `tests/test_web_search_chat_tool.py` 全绿且既有 `test_orchestrator.py`/`test_guidance_*`/`test_agent_*`/模拟 harness 原样通过：默认无 Key 时 `get_tools` 输出与原来逐项相等；假 LLM 返回 `web_search` 时按闸门放行/拦截；响应 9 字段集合不变、`len(llm.calls)==2`；预算超限不调上游且 `result["tool_calls"]` 不含该项。

### Tests for US4 (write FIRST, expect FAIL)

- [X] T015 [P] [US4] 创建预期失败的 `tests/test_web_search_chat_tool.py`（函数名分组便于 `-k`：`test_budget_*`、`test_tools_*`、`test_sanitize_*`、`test_fallback_*`、`test_orchestrator_*`、`test_chat_api_*`；假 LLM + monkeypatch `config.TAVILY_API_KEY` / `web_search` provider / `clear_search_cache()` / `clear_chat_budget()`；`tmp_db`）：
  - `test_budget_*`：`consume_chat_budget(sid, uid, now=...)` 每会话上限 3、登录用户每日上限 20（跨日期重置）、匿名只查会话档、超限返回 False 不增计数、`clear_chat_budget()` 清空。
  - `test_tools_*`：`get_tools()` 默认不含 `web_search` 且与既有工具逐项一致；`get_tools(allow_web_search=True)` 含 `web_search`（参数 schema `query` 必填）。
  - `test_sanitize_*`：`_is_time_sensitive_intent` 正反例（「现在要预约吗」「门票多少钱」True；「我想排行程」「你好」False）；`_sanitize_tool_calls(..., allow_web_search=True)` 接受时效意图 + 合法 query；`allow_web_search=False` 丢弃；无时效意图丢弃；query 空/非 str 丢弃、>200 截断；同轮两个 `web_search` 只留 1 个；`generate_itinerary` 既有行为不变。
  - `test_fallback_*`：`_fallback_reply([{"name":"web_search",...}], conv)` 返回固定话术含「联网」「来源」。
  - `test_orchestrator_*`：假 LLM 第一轮返回 `web_search` tool_call（用户「宽窄巷子现在要预约吗」）→ `conv.tool_calls` 含 `web_search`；`len(llm.calls)==2`；无 Key（`allow_web_search=False`）时工具不在提供给 LLM 的 tools 列表中、模型即使返回也被丢弃并走无 tools 重问路径；`blocked` 不支持城市（如「上海现在门票多少」）时 `web_search` 被过滤；既有工具 `generate_itinerary` 行为不变。
  - `test_chat_api_*`：TestClient `/api/chat` + 假模型 + 临时库：放行时响应 **key 集合与改动前完全一致（9 字段）**、`tool_calls` 含 `web_search`、provider 调用 1 次；随后 `GET /api/evidence/search?q=<同词>` 命中缓存（`from_cache=True`、provider 计数仍 1）；每会话第 4 次触发时 provider 不再调用且 `result["tool_calls"]` 不含 `web_search`；上游失败不影响回复（200，非 500）；`data/wtt.db` 不存在。
  约束引用 `data-model.md` §10 `WebSearchToolCall.name`、`WebSearchToolCall.args.query`、`ChatSearchBudget.session_key`、`ChatSearchBudget.user_day_key`、`Config.WEB_SEARCH_CHAT_PER_SESSION`、`Config.WEB_SEARCH_CHAT_PER_USER_DAY`、§10.2 G1–G7、contracts K8。

- [X] T016 [P] [US4] 在 `web/tests/evidence-search.test.js` **末尾追加** `extractChatSearchQuery` 用例（不改已有 test）：传入含 `tool_calls:[{name:"web_search",args:{query:"宽窄巷子 预约"}}]` 的响应对象 → 返回 `"宽窄巷子 预约"`；无 tool_calls/空 query/非字符串 → 返回 `""`；多个 web_search 取第一个非空。当前 `web/src/evidence.js` 未导出该函数 → 预期失败。约束引用 contracts K8.4。
- [X] T017 [P] [US4] 在 `tests/test_source_search_frontend.py` **末尾追加**静态断言（不改已有函数）：`web/src/app.js` 与 `app/static/app.js` 均含 `wtt:chat-result` 事件派发字符串且**不含** `source-evidence-panel`；两份 `evidence.js` 均含 `wtt:chat-result` 监听与 `extractChatSearchQuery`；用 `git diff` 不适用（运行时测试）——改为断言两份 app.js 中 `wtt:chat-result` 出现次数为 1（1 行级 additive）。预期失败。约束引用 contracts K8.4。

### Implementation for US4

- [X] T018 [US4] 在 `app/services/web_search.py` 末尾追加对话预算辅助：`consume_chat_budget(session_id, user_id=None, *, now=None) -> bool`（进程内 `_CHAT_BUDGET` dict+锁；`session:<sid>` ≤ `Config.WEB_SEARCH_CHAT_PER_SESSION`；`user:<uid>:<YYYY-MM-DD>` ≤ `Config.WEB_SEARCH_CHAT_PER_USER_DAY`；超限不增计数返回 False；`now` 可注入）与 `clear_chat_budget()`。使 `pytest tests/test_web_search_chat_tool.py -k budget` 通过。约束引用 `data-model.md` §10.2 G6 `ChatSearchBudget.session_key`、`ChatSearchBudget.user_day_key`、`Config.WEB_SEARCH_CHAT_PER_SESSION`、`Config.WEB_SEARCH_CHAT_PER_USER_DAY`。
- [X] T019 [US4] 修改 `app/services/tools.py`（`TOOLS` 追加 `web_search` 工具定义；`get_tools(has_itinerary: bool = False, allow_web_search: bool = False)` 仅在 True 时包含它，默认行为与原来逐项一致）与 `app/services/conversation/policies.py`（新增 `_is_time_sensitive_intent(user_text)` 关键词集合 `现在|目前|最新|近期|最近|预约|门票|票价|多少钱|开放时间|营业时间|开门|关门|暂停|关闭|公告|评价|口碑`；`_sanitize_tool_calls(tool_calls, user_text, has_itinerary, allow_web_search=False)` 加 `web_search` 分支按 G2–G4 校验与每轮留 1 个；`_fallback_reply` 加 `web_search` 固定话术分支）。使 `pytest tests/test_web_search_chat_tool.py -k "tools or sanitize or fallback"` 通过且既有 `test_policies.py`/`test_orchestrator.py` 不回归。约束引用 `data-model.md` §10.1 工具定义、§10.2 G1–G4/G5、contracts K8.1/K8.2/K8.3。
- [X] T020 [US4] 修改 `app/services/conversation/orchestrator.py`（`allow_web_search = web_search.can_use_search()`；`get_tools(has_itinerary=..., allow_web_search=allow_web_search)`；`_sanitize_tool_calls(..., allow_web_search=allow_web_search)`；`blocked` 分支同时过滤 `web_search`；其余步骤/回复/引导兜底逻辑不动）与 `app/routers/chat.py`（工具执行循环加 `elif name == "web_search":`：`web_search.consume_chat_budget(sid, uid)` False → 从 `result["tool_calls"]` 过滤该 `web_search` 项且不调上游；True → 调 `web_search.search_with_cache(query, force_refresh=False)` 全部异常吞掉；**不新增响应字段、不新增模型调用、不写 DB**）。使 `pytest tests/test_web_search_chat_tool.py tests/test_orchestrator.py tests/test_guidance_strategy.py tests/test_guidance_enforcement.py` 全绿。约束引用 `data-model.md` §10.2 G1/G5/G6/G7、contracts K8.2/K8.3、`WebSearchToolCall.name`、`WebSearchToolCall.args.query`。
- [X] T021 [US4] 前端事件联动（写域 4 个 JS 文件）：`web/src/evidence.js` 与 `app/static/evidence.js` 追加导出/定义 `extractChatSearchQuery(detail)` 并在挂载后 `window.addEventListener('wtt:chat-result', ...)`（若解析出 query → 填查询输入框并调用 `GET /api/evidence/search?q=<encodeURIComponent(query)>` 渲染结果，复用现有展示/保存逻辑；不自动保存）；`web/src/app.js` 与 `app/static/app.js` 在收到 `/api/chat` 响应后各加 **仅 1 行** `window.dispatchEvent(new CustomEvent('wtt:chat-result', { detail: d }));`（不改其他逻辑、不引入 `source-evidence-panel` 字样）。使 `node --test web/tests/evidence-search.test.js` 全绿（`pytest tests/test_source_search_frontend.py -k chat_event` 将在 Polish 契约阶段复跑确认）。约束引用 contracts K8.4、`data-model.md` §10.2 `ChatEvent.detail.tool_calls`。

**Checkpoint**: US4 可独立验收：对话助手可被服务端闸门放行/拦截 `web_search`，`/api/chat` 9 字段与两次模型调用不变；前端收到 `web_search` tool_call 自动在来源面板展示缓存结果。

---

## Phase 6: User Story 3 - 配额、缓存、隐私与合规边界（安全审计） (Priority: P3)

**Goal**: 跨切面安全/合规/配额审计测试收口（缓存/预算/降级/限流/密钥/离线/真实库隔离），把 US1/US2/US4 已实现的护栏逐条机检验证；发现失败退回对应实现任务返工（最多两轮）。

**Independent Test**: `tests/test_web_search_safety.py` 全绿。

- [X] T022 [P] [US3] 创建 `tests/test_web_search_safety.py`（安全审计套件；mock provider + `tmp_db` + 假时钟 + TestClient）：
  - 无 Key 零网络：`config.TAVILY_API_KEY=""` 时 `GET /api/evidence/search?q=测试` 返回 200 降级且 provider/httpx 调用计数为 0；对话 `/api/chat` 不向 LLM 提供 `web_search` 工具且不调上游。
  - 密钥零泄漏：monkeypatch `config.TAVILY_API_KEY="tvly-TEST-KEY-0000"`（纯文本假测试 Key，非真实 Key）跑成功/超时/429/500/畸形 JSON/无 Key 各路径，收集所有响应 JSON 文本、异常 repr、caplog 记录，断言均不含该假 Key 串。
  - 限流 429：调小 `WEB_SEARCH_RATE_ANON_PER_MIN=1`（monkeypatch/重置限流器）后连续两次 `GET /api/evidence/search` → 第 2 次 429；`POST /api/evidence/online-import` 同样受控。
  - 失败不缓存 + 重试 ≤1：mock provider 第一次失败后同查询再次请求会重新调用上游（证明未缓存失败）；上游超时场景断言 provider 调用次数 ≤2（1 次重试）；401 场景次数 ==1。
  - 预算：对话每会话 3 次/用户每日 20 次上限按 `data-model.md` §10.2 G6 生效；超限时 provider 计数不再增加。
  - 输入边界：`q` 201 字、`max_results=11`、`citations` 11 条、URL 超 500 字 → 均 400 且零上游调用（搜索参数类）/零写库（保存类）。
  - 离线与隔离：`data/wtt.db` 全程不存在；`attractions`/`cities` 不被写；`events` 表不被写（若临时库有 events 表则行数不变）。
  约束引用 `data-model.md` §1 配置、§5.1/§5.2、§7 错误码、§10.2 G1–G7、contracts K3/K4/K7/K8。

**Checkpoint**: 安全与配额护栏可机检全绿；如某项失败，退回 T007/T011/T012/T018–T020 对应实现返工（不超过两轮）。

---

## Phase 7: Polish & Cross-Cutting

- [X] T023 [P] 全量离线回归 `.venv/Scripts/python.exe -m pytest tests/ products/miniapp/mvp/tests/ -o addopts="" -q` 全绿（0 failed，记录 passed 数与耗时）；运行前后 `data/wtt.db` 不存在（只读运行，日志可写 `C:/Users/mengzhe/AppData/Local/Temp/opencode/source-search-polish/`）。
- [X] T024 [P] 前端测试与构建：`node --test web/tests/evidence-search.test.js web/tests/evidence.test.js web/tests/walks.test.js` 全过；`Push-Location web; pnpm build; Pop-Location` 退出码 0，确认 `web/dist` 产物 JS bundle 含 `/api/evidence/search` 与 `/api/evidence/online-import` 字符串（用 python 读 dist 资产检查并记录文件名）；`git diff --name-only -- web/src/app.js app/static/app.js` 应仅为 T021 的两处 1 行事件派发（记录 diff 行数）。
- [X] T025 [P] 契约测试与 baseline 深度比对：`.venv/Scripts/python.exe -m pytest tests/test_openapi_contract.py tests/test_frontend_contract.py tests/test_evidence_frontend.py tests/test_source_search_frontend.py -o addopts="" -q` 全过；用 Python 深度比对 `git show HEAD:tests/baseline/openapi-baseline.json` 与当前文件：`added_paths == ["/api/evidence/search", "/api/evidence/online-import"]`、`removed_paths == []`、其余 paths 与 components 完全相等、两新路径方法分别为 `["get"]` 与 `["post"]`。
- [X] T026 写域复核与证据归档：只读跑 `git status --porcelain -uall`/`git diff --name-only`/逐文件 `git diff` 核对 tracked 修改仅为允许范围（`app/core/config.py`、`app/services/evidence.py`、`app/routers/evidence.py`、`app/services/tools.py`、`app/services/conversation/policies.py`、`app/services/conversation/orchestrator.py`、`app/routers/chat.py`、`web/src/app.js`、`app/static/app.js`、`docs/README.md`、`docs/decisions.md`、`.env.example`、`tests/baseline/openapi-baseline.json`），其中 `evidence.py` 仅 1 行、`app.js` 两份各仅 1 行事件派发、其余 additive；禁改清单（`guidance.py`、`profile.py`、`simulation/*`、`recommend.py`、`itinerary*.py`、`agent_runtime.py`、`wtt_core/`、`web/src/style.css`、`web/chat.html`、`app/templates/chat.html`、既有测试文件）diff 全空；仅新建 `specs/008-source-search/validation-evidence.md` 并写入 7 个 `## ` 小节（`## 1. 基线与最终测试结果`、`## 2. 搜索适配缓存与降级`、`## 3. 可信度分级与结论规则`、`## 4. 在线证据保存与交叉验证`、`## 5. 对话助手自动搜索与预算闸门`、`## 6. 前端与公开契约`、`## 7. 已知局限与非目标`），数字用 T023–T025 真实输出不编造；§7 如实写：真实 Tavily 联调未做（需单独审批 ≤3 次调用）、模型回复正文不含搜索结果合成（来源在面板展示）、`online-import` 为公开证据写面无登录鉴权但有限流与严格校验、无 Key 时对话工具不提供。约束引用 spec SC-001～SC-007、quickstart §6/§7。

---

## Dependencies & Execution Order

### Phase Dependencies

- **Setup（T001/T002）**：只读可并行 → **Foundational（T003 ∥ T004 ∥ T005）**（写域互不重叠可 `[P]`，全部完成后进入 US 实现）。
- **US1（T006→T007）**：依赖 Foundational；T006 测试先行 → T007 实现 `web_search.py` 底座。
- **US2（T008–T014）**：依赖 US1（`web_search.py` 底座）。T008（API 测试）∥ T009（node 测试）∥ T010（前端静态测试）三文件互不重叠可 `[P]`；实现顺序：T011（`web_search.py` 追加 `online_import`）→ T012（router 两路由 + 限流）→ T013（baseline additive + 契约）→ T014（前端 4 静态文件）。T014 依赖 T009/T010 测试先行。
- **US4（T015–T021）**：依赖 US2（端点 `GET /api/evidence/search` 已存在供前端缓存命中）+ US1（`web_search` 服务）。T015（chat tool 测试）∥ T016（node append）∥ T017（前端静态 append）可 `[P]`；实现顺序：T018（budget helpers，`web_search.py` 末尾追加）→ T019（`tools.py`+`policies.py`）→ T020（`orchestrator.py`+`routers/chat.py`）→ T021（前端 `evidence.js`×2 + `app.js`×2）。T018 与 T011/T007 同文件严格顺序。
- **US3（T022）**：依赖 US1/US2/US4 全部实现完成（审计测试应直接绿；失败退回对应实现任务，最多两轮）。
- **Polish（T023–T026）**：依赖所有 Story 完成；T023 ∥ T024 ∥ T025（只读验证）→ T026（写域复核 + 证据文档）。

### User Story Dependencies

- **US1（P1）**：不依赖其他故事，搜索底座独立可测（MVP）。
- **US2（P2）**：依赖 US1 底座，交付证据保存、端点与前端联网区。
- **US4（P2）**：依赖 US1（服务）与 US2（搜索端点供前端缓存命中），交付对话工具接入与事件联动。
- **US3（P3）**：跨切面安全审计，依赖 US1/US2/US4 实现。

### Parallel Opportunities

- 可 `[P]`：T001∥T002；T003∥T004∥T005；T008∥T009∥T010；T015∥T016∥T017；T023∥T024∥T025。
- 同文件严格串行：`app/services/web_search.py`（T007 → T011 → T018）、`web/tests/evidence-search.test.js`（T009 → T016 append）、`tests/test_source_search_frontend.py`（T010 → T017 append）、`app/routers/evidence.py`（T012 改既有文件）、`app.js`/`evidence.js`（T014 → T021）。

## Parallel Example

```text
US1: T006 tests/test_web_search.py → T007 app/services/web_search.py
US2: T008 API测试 ∥ T009 node测试 ∥ T010 前端静态测试
     → T011 online_import ∥ （前端可同时做 T014 静态文件）
     → T012 router 两路由 → T013 baseline → 契约
US4: T015 chat tool测试 ∥ T016 node append ∥ T017 静态 append
     → T018 budget helpers → T019 tools/policies → T020 orchestrator/chat router → T021 前端事件
US3: T022 安全审计（失败退回实现）
Polish: T023 ∥ T024 ∥ T025 → T026 证据归档
```

## Implementation Strategy

### MVP First (User Story 1 Only)

1. Setup + Foundational（T001–T005）→ 配置常量、`web` 枚举、文档就绪。
2. US1（T006–T007）→ 搜索底座（适配器/缓存/规则/降级/密钥）**独立停点验证 MVP**。
3. 继续 US2（端点 + 保存 + 面板）→ US4（对话助手自动搜索 + 前端联动）→ US3 安全审计 → Polish 收口。
4. 真实 Tavily 联调（可选，单独审批 ≤3 次调用）在 Polish 之后作为独立任务，不属默认测试。

### Incremental Delivery

- 每 Story 测试先行确认预期红灯（用 `_svc()`/模块属性延迟导入避免 collection error；禁止 `assert not hasattr` 类占位断言）；同文件单 owner 顺序扩展。
- 每批 coder 派发前由 orchestrator 拆小包写 `dispatches/<D-ID>.md` 任务书交人工批准（每包 ≤15 分钟、写域互斥、单验证命令链）。

## Notes

- 测试文件名与 007 一致不冲突（`test_web_search*.py` 等均为 008 新增）；不改既有测试文件。
- 前端双路径（`web/src` 与 `app/static`）各一份 `evidence.js/css` 同名实现；`app.js` 两份各仅 1 行 `wtt:chat-result` 事件派发（007 的 `test_html_wiring_app_js_untouched_and_no_extra_panel_in_app` 断言 app.js 不含 `source-evidence-panel`，仍成立）。
- 密钥：`TAVILY_API_KEY` 只存在 `.env`（gitignore）；代码/测试/文档只用空示例与假 Key `tvly-TEST-...`/`tvly-SAFETY-...`；真实联调另批。
- 只有 orchestrator 在 reviewer 通过、证据齐备后勾选 `[X]`；不自行 commit/push。
