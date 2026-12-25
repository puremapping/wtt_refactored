# 验证证据：在线多源搜索与真实来源接入（008 / T026）

**日期**：2026-12-25 | **覆盖**：`specs/008-source-search/`（US1 搜索底座、US2 在线保存、US3 安全与降级、US4 对话助手联动）| **对应任务**：T026（写域复核 + 证据归档）

本文件只做**归档与复核记录**，不改动任何源码/测试/契约。数字全部来自 D01–D25 各包的真实测试日志与回报，未做任何推测或补写；写域复核命令于 2026-12-25 在本工作区只读执行。

---

## 1. 基线与最终测试结果

**1.1 全量回归（pytest）**

| 时点 | 命令 | 结果 | 耗时 | 退出码 |
| --- | --- | --- | --- | --- |
| 基线（T001，008 改动前） | `.venv/Scripts/python.exe -m pytest tests/ products/miniapp/mvp/tests/ -o addopts="" -q` | **1476 passed** | 204.61s | 0 |
| 最终（T023，008 全部落地后） | 同上 | **1672 passed / 0 failed / 0 skipped** | 219.28s | 0 |

- 净增 **196** 条测试，全部为新增文件与新增用例，无一条既有测试被改写。
- 两次全量运行前后 `data/wtt.db` 均不存在（最终确认 `Test-Path data/wtt.db` → `False`，`data/` 下仅 `city-packs`、`evidence`、`raw`）。
- 日志：`C:/Users/mengzhe/AppData/Local/Temp/opencode/source-search-polish/D21-T023-full-regression.log`（末尾 `1672 passed in 219.28s` / `EXIT=0`）；基线日志 `C:/Users/mengzhe/AppData/Local/Temp/opencode/baseline-d01.log`（`1476 passed in 204.61s`）。

**1.2 新增/相关测试文件逐项（pytest）**

| 文件 | passed | 说明 |
| --- | --- | --- |
| `tests/test_web_search.py` | **83** | US1 底座：规范化、可信度、规则、缓存、降级、适配器重试 |
| `tests/test_web_search_api.py` | **42** | 22 条服务级 + 20 条 API 级（`GET /api/evidence/search` / `POST /api/evidence/online-import`） |
| `tests/test_web_search_chat_tool.py` | **42** | 35 条基线 + R3 加固 7 条（G1–G7 闸门与预算） |
| `tests/test_web_search_safety.py` | **19** | 无 Key 零网络、密钥不泄露、429 限流、失败不缓存、重试 ≤1、预算、边界 400、离线隔离 |
| `tests/test_source_search_frontend.py` | **10** | 双路径 JS、`app.js` 仅 1 行事件、`chat.html`/`style.css` 无 008 标记、7 入口不变 |
| `tests/test_evidence_model.py` | **57** | 既有文件，未修改；`SOURCE_KINDS` 新增 `web` 后仍全绿 |
| `tests/test_evidence_api.py` + `tests/test_openapi_contract.py` | **22** | 既有文件，未修改；baseline 同步新增两路径后仍全绿 |
| 契约 4 文件（`test_openapi_contract.py` + `test_frontend_contract.py` + `test_evidence_frontend.py` + `test_source_search_frontend.py`） | **29** | 0.96s，全绿 |

> 本包（D24）另用 `pytest --collect-only` 复核了上述 6 个 pytest 文件的用例数：83 / 42 / 42 / 19 / 10 / 57，合计 **253**，与上表逐项一致。

**1.3 前端测试与构建**

| 项 | 结果 |
| --- | --- |
| `node --test web/tests/evidence-search.test.js web/tests/evidence.test.js web/tests/walks.test.js` | **50 pass / 0 fail**（19 + 15 + 16；`duration_ms ≈ 136.9`，exit 0） |
| 其中 `web/tests/evidence-search.test.js` | **19 pass** |
| `pnpm build`（workdir=`web`） | **exit 0**（built in 227ms） |
| dist 产物扫描 | `web/dist/assets/chat-Cw887Q25.js` 同时命中 `/api/evidence/search` 与 `/api/evidence/online-import` |

- 日志：`C:/Users/mengzhe/AppData/Local/Temp/opencode/source-search-polish-node/`（`node-test.log`、`pnpm-build.log`、`dist-scan.log`、`appjs-numstat.txt`、`summary.md`）。

**1.4 OpenAPI baseline 深度比对**

- `git diff --numstat -- tests/baseline/openapi-baseline.json` → **`112 0`**（仅新增，0 删除）。
- 深度比对（`git show HEAD:tests/baseline/openapi-baseline.json` vs 当前文件）：
  - `added_paths == ['/api/evidence/online-import', '/api/evidence/search']`
  - `removed_paths == []`
  - 其余 **39** 条 common paths 全等（`common=39 diff=[]`），`components` 全等，`other_top_level_equal == equal`
  - 新路径方法：`/api/evidence/search` → `['get']`；`/api/evidence/online-import` → `['post']`
  - 输出 `DEEP_COMPARE_PASS=True`
- 日志：`C:/Users/mengzhe/AppData/Local/Temp/opencode/source-search-polish-contract/`（`pytest.txt`、`deep_compare.txt`、`deep_compare.py`、`state.txt`）。

**1.5 写域复核（D24，只读执行）**

- `git status --porcelain -uall`：tracked 修改 **17** 个，全部落在允许范围；未跟踪新文件均为 008 文档/新增实现/新增测试（外加 `.opencode/`、`.specify/`、`specs/` 等既有台账类未跟踪文件，均非本 feature 写域内被改动的内容）。
- `git diff --name-only` 与逐文件 `git diff` 核对结果：
  - `app/services/evidence.py`：**仅 +1 行** `SOURCE_KINDS["web"] = "在线检索"`。
  - `web/src/app.js` 与 `app/static/app.js`：各 **+1 行**，均为 `window.dispatchEvent(new CustomEvent('wtt:chat-result', { detail: d }));`（numstat 均为 `1 0`）。
  - `tests/baseline/openapi-baseline.json`：**+112 / -0**，仅新增 `/api/evidence/search`（get）与 `/api/evidence/online-import`（post）两路径。
  - 其余 tracked 修改：`app/core/config.py`、`app/routers/evidence.py`、`app/routers/chat.py`、`app/services/tools.py`、`app/services/conversation/policies.py`、`app/services/conversation/orchestrator.py`、`web/src/evidence.js`、`app/static/evidence.js`、`web/src/evidence.css`、`app/static/evidence.css`、`docs/README.md`、`docs/decisions.md`、`.env.example`。
  - 未跟踪新增：`docs/design/DESIGN-source-search.md`、`app/services/web_search.py`、`tests/test_web_search.py`、`tests/test_web_search_api.py`、`tests/test_web_search_chat_tool.py`、`tests/test_web_search_safety.py`、`tests/test_source_search_frontend.py`、`web/tests/evidence-search.test.js`。
- **禁改清单 diff 全空**：`app/services/conversation/guidance.py`、`app/services/conversation/profile.py`、`app/services/simulation/*`、`app/services/recommend.py`、`app/services/itinerary*.py`、`app/services/agent_runtime.py`、`wtt_core/*`、`web/src/style.css`、`web/chat.html`、`app/templates/chat.html`，以及既有测试 `tests/test_evidence_model.py`、`tests/test_evidence_api.py`、`tests/test_evidence_crosscheck.py`、`tests/test_evidence_frontend.py`、`tests/test_openapi_contract.py`、`tests/test_orchestrator.py`、`tests/test_guidance_*`——逐项 `git diff --name-only -- <path>` 输出均为空。
- 未执行 `git add/commit/push`；零真实网络调用、零真实 LLM 调用；未读写 `.env`。

---

## 2. 搜索适配缓存与降级

**契约依据**：K1（适配器与规范化）、K3（缓存与刷新）、K4（降级与错误码）、K7（密钥/离线边界）。

- **适配器**（`app/services/web_search.py`）：`TavilyProvider` 走 `POST {TAVILY_BASE_URL}/search`，头 `Authorization: Bearer {TAVILY_API_KEY}`，body `search_depth="basic"`、`include_answer=false`、`include_raw_content=false`；`client` 可注入（测试用 `httpx.MockTransport` / fake provider），导入期不创建 HTTP 客户端、不连库。
- **规范化**：上游结果映射为固定 9 键 `OnlineCitation`（`title`/`url`/`snippet`/`site_name`/`published_date`/`retrieved_at`/`credibility`/`credibility_reason`/`rule_matches`）；缺/非法 `url` 丢弃；按去 fragment 的规范化 URL 去重保留首次；上限 `max_results`（`WEB_SEARCH_MAX_RESULTS` 默认 5，硬上限 10）；保持上游顺序不重排；`title` ≤200（空则回退 host）、`snippet` ≤300、`site_name` = host 去 `www.`。
- **缓存**：进程内 TTL 缓存，键 `(query.strip(), max_results)`，TTL `WEB_SEARCH_CACHE_TTL_SECONDS`（默认 21600 = 6h）；命中且未过期且 `force_refresh=False` → 直接返回、`from_cache=true`、**不调用上游**；成功（含 0 条）写缓存并刷新 `retrieved_at`/`expires_at`；**降级/异常不写缓存**，不覆盖已有未过期条目；`clear_search_cache()` 供测试/运维清空。
- **降级**：固定 5 码 `not_configured` / `timeout` / `rate_limited` / `upstream_error` / `invalid_response`，固定中文短句（如「未配置在线搜索服务」「在线搜索超时，请稍后再试」）；响应固定 7 键 `ok/query/from_cache/retrieved_at/expires_at/citations/degraded`；成功但 0 条为 `ok=true, citations=[], degraded=null`（非降级）。
- **重试**：仅对 timeout/429/5xx 最多重试 1 次；401/403 不重试。
- **未配置 Key**：`can_use_search()` 为假 → `not_configured`，**零网络调用**，应用正常启动不抛错。
- **验证覆盖**：`tests/test_web_search.py`（83 passed）覆盖规范化/缓存命中与过期/强制刷新/失败不缓存/5 码降级/重试上限/适配器请求形状；`tests/test_web_search_api.py` 覆盖端点参数校验（400 非 422）与 `refresh`/`max_results` 语义；`tests/test_web_search_safety.py` 覆盖无 Key 零网络、失败不缓存、超时重试 ≤1、401 不重试、边界 400 零上游调用。

---

## 3. 可信度分级与结论规则

**契约依据**：K2（确定性纯函数，无 LLM、无随机性）。

- **`credibility_for(url, title, snippet) -> (credibility, credibility_reason)`**，按固定顺序判定：
  1. host 为 `gov.cn` 或以 `.gov.cn` / `.gov` 结尾 → `high`「官方/政府域名」；
  2. `title+snippet` 含 `本文由AI生成` / `内容由AI生成` / `AI生成` / `AI 生成` → `low`「含 AI 生成标识」；
  3. host ∈ `LOW_QUALITY_DOMAINS`（初始 `{"bk.taobao.com"}`）→ `low`「低质聚合站点」；
  4. 其余 → `medium`「OTA/媒体/社区站点」。
  - 同输入两次调用结果完全相同（纯函数）。
- **`extract_rule_matches(title, snippet)`**：只产出两条客观规则，**歧义不产出**：
  - `ticket_free`：`FREE_RE` 命中且 `PAID_RE` 不中 → `free`；仅 `PAID_RE` 命中 → `paid`；两者皆中或皆不中 → 不产出。
  - `level`：`([1-5])\s*A\s*级` 去重后恰 1 个 → `f"{n}A"`；0 或 ≥2 个不同 → 不产出。
  - 输出顺序固定 `ticket_free` → `level`；每个 `RuleMatch` 4 键含中文 `label`（取自 `evidence.DIMENSIONS`）。
  - **R1 复审修订已落地**：`PAID_RE` 去掉裸 `收费`（避免「不收费/未收费/停车收费/园内交通收费」误判为 `paid`），改用显式词组 `收费开放|园中园收费|另行收费`；`(?<!无)需(要)?购票` 避免「无需购票」被 `需购票` 子串误判。data-model §4.1、契约 K2、设计文档三处文本一致。
- **验证覆盖**：`tests/test_web_search.py`（83 passed）中可信度四档与优先级、AI 标识、低质站点、规则歧义不产出、多 A 级不产出、`无需购票`/`不收费` 反例、输出顺序与 4 键结构；`tests/test_web_search_api.py` 覆盖端点响应里 `credibility`/`rule_matches` 形状；`web/tests/evidence-search.test.js`（19 pass）覆盖 `credibilityLabel` 三档映射、未知回退原值、`rule_matches` 中文标签渲染。

---

## 4. 在线证据保存与交叉验证

**契约依据**：K5（`POST /api/evidence/online-import`）、K2（服务端重算）、K7（只写 `evidence_records`、不建新表）。

- **端点**：`POST /api/evidence/online-import`，body `{city, name, citations}`；`citations` 1–10 条，每条**只采信 6 个输入键**（`title`/`url`/`snippet`/`site_name`/`published_date`/`retrieved_at`），客户端传来的 `credibility`/`credibility_reason`/`rule_matches`/`dimension`/`value` 一律忽略并由服务端重算。
- **校验**：失败 → **400** `{"detail": [{index, field, code, message}]}`，code ∈ `invalid_body`/`missing_field`/`invalid_url`/`invalid_time`/`out_of_range`/`too_many_citations`/`empty_citations`；整批不导入、不触库。
- **成功** → **200** 固定 7 键 `ok/count/inserted/updated/unchanged/skipped_unmatched/errors`，且 `count == inserted + updated + unchanged`；`skipped_unmatched` 为未命中任何规则、因而未生成 evidence item 的 citation 数（只展示不入库）。
- **落库映射**：`source_kind="web"`（`app/services/evidence.py` 仅 +1 行 `SOURCE_KINDS["web"] = "在线检索"`）、`evidence_type="objective"`、`is_demo=false`；`evidence_time`/`time_basis` 有 `published_date` 用 `published`，否则用 `retrieved_at` + `collected`；`summary` 取 snippet（空则 title）截 200；`source_name` 依次取 `site_name` → host → URL 截 100；经 `evidence.import_evidence_batch` **原子 upsert**（同 URL 幂等）。
- **交叉验证**：导入后复用 007 既有 `GET /api/evidence`（`build_cross_checks`）逻辑，前端在保存成功后重新拉取 `/api/evidence?limit=200` 刷新交叉验证区并展示导入摘要（插入/更新/跳过未判定条数）；冲突/一致/主观分歧状态判定与 007 既有规则一致，未新增表、未改迁移。
- **限流**：与搜索共用 `SlidingWindowLimiter` 两档（匿名 `WEB_SEARCH_RATE_ANON_PER_MIN` 默认 10 / 登录 `WEB_SEARCH_RATE_USER_PER_MIN` 默认 30，每分钟），超限 **429**。
- **验证覆盖**：`tests/test_web_search_api.py` 42 passed 中 20 条 API 级用例覆盖导入 400/200、7 键结果、`count` 恒等式、服务端重算（忽略客户端字段）、幂等 upsert、限流 429；`tests/test_web_search_safety.py` 覆盖导入边界 400 零写库与「只写 `evidence_records`、`attractions`/`cities` 等无关表不变」；`tests/test_evidence_model.py` 57 passed 与 `tests/test_evidence_api.py`（未改）在 `source_kind="web"` 新增后仍全绿。

---

## 5. 对话助手自动搜索与预算闸门

**契约依据**：K8（G1–G7 闸门、两次模型调用不变量、9 字段不变）、K8.4（前端事件联动）。

- **工具与开关（G1）**：`app/services/tools.py` 追加 `web_search`（`parameters.query` 必填，描述写明调用/不调用条件）；`get_tools(has_itinerary=False, allow_web_search=False)`，`allow_web_search` 默认 False 时返回值与改动前逐项一致（既有测试不改）；`orchestrator.py` 在回复生成前用 `web_search.can_use_search()`（即 `TAVILY_API_KEY` 非空）决定是否放行，无 Key 时模型拿不到该工具，即便返回也被丢弃。
- **意图白名单（G2）**：`_is_time_sensitive_intent(user_text)` 命中 `{现在, 目前, 最新, 近期, 最近, 预约, 门票, 票价, 多少钱, 开放时间, 营业时间, 开门, 关门, 暂停, 关闭, 公告, 评价, 口碑}` 任一子串才放行。
- **参数（G3）与每轮上限（G4）**：`args.query` 须为 str、strip 非空，截断 ≤200 后写回；同一轮 `tool_calls` 最多保留 1 个 `web_search`；`args` 非 dict 一律丢弃该项（R3 加固，防 `args.get` 抛 `AttributeError` 变 500）。
- **数据边界（G5）**：`blocked`（不支持城市）分支同时过滤 `generate_itinerary` 与 `web_search`；机构接管/引导兜底行为不变（`tool_calls` 非空轮不进入 guided 替换、不被接管）。
- **预算闸门（G6）**：`app/routers/chat.py` 执行前调 `web_search.consume_chat_budget(sid, uid)`——每会话 ≤ `WEB_SEARCH_CHAT_PER_SESSION`（默认 3）、登录用户每日（`YYYY-MM-DD`）≤ `WEB_SEARCH_CHAT_PER_USER_DAY`（默认 20）；超限则不调上游、不报错，并从 `result["tool_calls"]` 中移除该 `web_search` 项，避免前端误触发。
- **执行与缓存优先（G7）**：通过闸门后调 `search_with_cache(query, force_refresh=False)`，结果只进内存缓存、不写 DB、不追加响应字段；上游降级/异常全部捕获不影响回复。
- **编排不变式**：仍是「抽取 + 回复」两次模型调用，**不新增第三次模型调用**；`/api/chat` 9 字段集合与既有 OpenAPI schema 不变；`tool_calls` 项形状 `{"name":"web_search","args":{"query":"..."}}`；`_fallback_reply` 对 `web_search` 给固定话术「我帮你联网查一下最新的公开信息，来源链接见右侧「来源与交叉验证」。」，模型已有正文则保留正文；不把搜索结果写进 `conv.profile` 或消息正文。
- **验证覆盖**：`tests/test_web_search_chat_tool.py` **42 passed**（35 条基线 + R3 加固 7 条）覆盖可用+时效放行、无 Key 不提供/被拦、无时效意图丢弃并走无 tools 重问、每轮只留 1、query 空/超长/非 str、每会话与每日超限不调上游、缓存命中上游计数不增、`blocked` 过滤、机构接管不被抢、guided 不覆盖、空正文兜底话术、上游失败不影响回复；`tests/test_web_search_safety.py` **19 passed** 中覆盖「无 Key 时对话隐藏 `web_search` 且零上游」「会话 3 次封顶第 4 次」「每日 20 次封顶第 21 次」；既有 `tests/test_orchestrator.py`、`tests/test_guidance_*` 未修改且全量回归全绿。

---

## 6. 前端与公开契约

**契约依据**：K5（OpenAPI baseline 仅 +2 路径）、K6（双路径前端、安全渲染）、K8.4（`wtt:chat-result` 事件）。

- **双路径同步**：`web/src/evidence.js`（新增 456 行，现 672 行）与 `app/static/evidence.js`（新增 492 行，现 718 行）新增同名函数并保持一致——`credibilityLabel`、`renderOnlineCitation`、`renderOnlineResults`、`extractChatSearchQuery`；`web/src/evidence.css` 与 `app/static/evidence.css` 各新增 239 行、现各 442 行（同步）；两份 JS 文本均含字面量 `/api/evidence/search` 与 `/api/evidence/online-import`；Node 环境导入 `web/src/evidence.js` 不触发 DOM/fetch。
- **联网子区**：位于 `#source-evidence-panel` 内（现有离线来源列表上方），含查询/城市/对象名输入、强制刷新 checkbox、「联网搜索」与「保存可判定结论为证据」按钮、状态行、在线结果容器；**不自动搜索**（仅点击/提交后 fetch）；`from_cache=true` 显示「缓存结果 · 检索于 HH:MM」；`ok=false` 显示 `degraded.message`；空结果显示「本次未搜到相关公开来源」；保存成功后重新拉取 `/api/evidence?limit=200` 刷新交叉验证区。
- **安全渲染**：全部动态文本 `escapeHtml`，链接仅 `safeUrl` 放行（拦截 `javascript:`/`data:`/`demo://`）并加 `target="_blank" rel="noopener noreferrer"`。
- **`app.js` 最小改动**：`web/src/app.js` 与 `app/static/app.js` 各 **+1 行**（`window.dispatchEvent(new CustomEvent('wtt:chat-result', { detail: d }));`），不含 `source-evidence-panel`，渲染/流程逻辑零改动；`style.css`、两份 `chat.html`、7 个入口页面文件名均未改。
- **公开契约**：OpenAPI baseline 仅新增 `/api/evidence/search`（get）与 `/api/evidence/online-import`（post），`+112 / -0`，其余 39 paths 与 `components` 全等（见 §1.4）；`/api/chat` 及全部既有路径 schema 零变化。
- **验证覆盖**：
  - `node --test web/tests/evidence-search.test.js web/tests/evidence.test.js web/tests/walks.test.js` → **50 pass**（其中 `evidence-search.test.js` **19 pass**：`credibilityLabel`、`renderOnlineCitation` XSS 与危险协议拦截、`renderOnlineResults` 缓存标注/降级/空态、`extractChatSearchQuery` 四种输入、`escapeHtml`/`safeUrl`）。
  - `tests/test_source_search_frontend.py` → **10 passed**：双路径 JS 含两端点与函数标识符、`web/src/evidence.js` 导出、`app.js` 不含 `source-evidence-panel` 且 `wtt:chat-result` 恰派发 1 次、`evidence.js` 监听该事件并暴露 query 提取器、`chat.html`/`style.css` 无 008 标记、7 入口不变。
  - 契约 4 文件 → **29 passed**（0.96s）。
  - `pnpm build` → exit 0，`web/dist/assets/chat-Cw887Q25.js` 含两新端点。

---

## 7. 已知局限与非目标

**未做/非目标（如实声明）**

- **真实 Tavily 联调未做**：全部测试使用 fake provider 或 `httpx.MockTransport`，零真实网络。真实联调须单独审批任务，调用上限 **≤3 次**（≤3 credits）、失败即停、单次重试 ≤1、不碰 `data/wtt.db`，并做 `leak_hits=[]` 的 Key 原文扫描。
- **真实 Tavily 响应字段格式未实测**：`results[].title/url/content/published_date` 的映射与 `_parse_response` 按契约文档实现与 mock 覆盖，未对真实响应做字段级核对（并入真实联调任务一并验证）。
- **模型回复正文不合成搜索结果**：对话轮次只把 `web_search` 作为工具调用返回并触发面板展示，**不把搜索摘要塞进回复正文**，也不新增第三次模型调用；用户看到的来源在右侧「来源与交叉验证」面板。
- **`online-import` 无登录鉴权**：任何匿名调用者均可写入 `evidence_records`（`source_kind="web"`），仅靠限流（匿名 10/分钟、登录 30/分钟）与严格服务端校验（6 键采信、规则/可信度重算、整批 400 不落库）兜底；写鉴权/CSRF 属后续治理范围。
- **无 Key 时对话工具不提供**：`TAVILY_API_KEY` 为空时 `web_search` 不进 `get_tools`、模型返回也会被服务端丢弃，`/api/evidence/search` 返回 `not_configured` 且零网络；不存在「无 Key 仍尝试」的路径。

**已知 backlog（不阻塞验收，留档）**

- **R1 N2（规则边缘）**：`另行收费` / `收费开放` 的否定前缀边缘（如「无另行收费」「不另行收费」）仍可能被 `PAID_RE` 命中而判 `paid`；本轮只做了裸「收费」与「无需购票」的修订。
- **R2（非阻塞）**：① 限流检查早于参数校验（非法参数请求也消耗限流额度）；② `retrieved_at` 校验接受纯日期（`YYYY-MM-DD`）而非仅 ISO 日期时间；③ `db_error` 透传为 400；④ 缓存标注文案与设计示例略异（「缓存结果 · 检索于 HH:MM」）；⑤ `search_with_cache` 过期相关 docstring 描述略陈旧。
- **R3（非阻塞）**：① `_CHAT_BUDGET` 进程内字典无过期清理（会话键只增不减）；② 前端自动联动沿用强制刷新勾选与 `max_results` 固定 5 的缓存键口径（若用户曾勾选强制刷新，事件触发时会走 `refresh=1`）；③ 失败路径 `tool_calls` 保留导致双触发风险（服务端已捕获异常，但前端可能因保留项再触发一次面板查询）；④ 预算超限仍给兜底话术（移除了 `tool_calls` 但回复文案未专门说明预算已满）；⑤ 安全测试对 `.env` 中的限流阈值存在隐式依赖。
- **D19 备注**：联网区提示文案「不会自动搜索」表述略不准确——用户从对话触发 `web_search` 时面板会经 `wtt:chat-result` 自动发起查询，仅「用户未点击且对话未触发」时不自动搜索。
- **范围非目标**：不建新表/不迁移；不抓整页全文、不绕过验证页/登录墙；不做离线快照或定时全量预热；不让浏览器直连 Tavily（Key 不进前端）；不改 `/api/chat` 9 字段与既有契约；不改 `guidance.py`/`profile.py`/`simulation/*`/`recommend.py`/`itinerary*.py`/`agent_runtime.py`/`wtt_core/`。

---

**证据路径汇总**

- 全量回归：`C:/Users/mengzhe/AppData/Local/Temp/opencode/source-search-polish/D21-T023-full-regression.log`
- 基线：`C:/Users/mengzhe/AppData/Local/Temp/opencode/baseline-d01.log`
- 前端/构建/dist：`C:/Users/mengzhe/AppData/Local/Temp/opencode/source-search-polish-node/`（`node-test.log`、`pnpm-build.log`、`dist-scan.log`、`appjs-numstat.txt`、`summary.md`）
- 契约/深度比对：`C:/Users/mengzhe/AppData/Local/Temp/opencode/source-search-polish-contract/`（`pytest.txt`、`deep_compare.txt`、`deep_compare.py`、`state.txt`）
- 规范：`specs/008-source-search/`（`spec.md`、`plan.md`、`data-model.md`、`contracts/evidence-search-contracts.md`、`research.md`、`quickstart.md`）、`docs/design/DESIGN-source-search.md`、`docs/decisions.md`（D-012）
