# Quickstart Validation: 在线多源搜索与真实来源接入

**Feature**: `specs/008-source-search/` | **Date**: 2026-12-25

> ⚠️ **计划指南（实施前）**：本文件是 `/speckit.plan` 产出的离线验收路径，对应 spec FR-001～FR-013 与 SC-001～SC-006。008 尚未实现、`tasks.md` 未生成；以下测试/端点/命令在 implement 完成前**预期不存在或失败**，不作为已通过证据。

## 1. 环境前提

- 仓库根：`D:\fs\workspace\projects\wtt_refactored_devprojectsystem`；Python `.venv/Scripts/python.exe`；pytest 一律 `-o addopts=""`。
- **默认全程离线**：mock provider / `httpx.MockTransport`，零真实网络、零真实 Key 依赖、零真实 LLM、零真实 `data/wtt.db`（`tmp_db` 临时库）。
- 真实 Key 只放仓库根 `.env` 的 `TAVILY_API_KEY=`（已 gitignore）；**测试不得读取或断言真实 Key 值**；任何输出/日志/测试不得打印 Key。

## 2. 计划新增测试（均独立新文件，不改既有测试）

| 测试文件（拟） | 覆盖重点 | 对应 |
|---|---|---|
| `tests/test_web_search.py` | 规范化（9 键/URL 仅 http(s)/去重/上限/截断/`published_date` 口径）；可信度分级（gov→high、AI 标识→low、`bk.taobao.com`→low、其余 medium + 理由）；规则判定（免费/收费/歧义不判/`4A`/多等级不判）；缓存 TTL（假时钟：TTL 内不再调上游、过期重调、强制刷新、失败不写缓存）；降级（无 Key 零网络、超时/429/5xx 重试 ≤1、401 不重试、畸形 JSON）；**Key 零泄漏**（响应/错误/日志扫描）；`online_import` 生成证据项（`source_kind="web"`、`is_demo=False`、`evidence_type="objective"`、`time_basis`、`source_name`、`credibility` 重算、忽略客户端结论）、`skipped_unmatched`、经临时库导入幂等 | FR-001～FR-008/FR-010/FR-013、SC-001～SC-005、K1–K5 |
| `tests/test_web_search_api.py` | `GET /api/evidence/search` 参数校验 400（空/超长 `q`、非法 `max_results`/`refresh`）、成功 200 形状 7 键、降级 200 `ok=false`、强制刷新绕过缓存、限流 429（阈值调小后触发）；`POST /api/evidence/online-import` 400 校验（空 citations/超 10/坏 URL/坏时间/缺 city/name）、成功导入后 `/api/evidence` 可见且交叉验证出现「客观事实冲突」双方保留、重复保存幂等；`/api/chat` 与既有 `/api/evidence` schema 不变；OpenAPI baseline 仅新增两条路径（深度比对） | FR-006～FR-012、SC-004/SC-006、K5 |
| `tests/test_source_search_frontend.py` | 两份 JS 含 `/api/evidence/search` 与 `/api/evidence/online-import` 及 `renderOnlineCitation`/`renderOnlineResults`/`credibilityLabel` 标识符；`web/src/evidence.js` 含 `export`；两份 `app.js` 仅新增 1 行 `wtt:chat-result` 事件派发且不含 `source-evidence-panel`（007 契约仍过）；`style.css`/两份 `chat.html`/7 入口未改 | FR-009/FR-012/FR-017、K6/K8.4 |
| `tests/test_web_search_chat_tool.py` | 对话工具闸门与预算：假 LLM 返回 `web_search` → 可用+时效意图放行并执行、响应 `tool_calls` 含该项且 9 字段集合不变、不增模型调用（`len(llm.calls)` 仍为 2）；无 Key 不提供工具；无时效意图丢弃并走无 tools 重问；每轮多调用留 1；query 空/超长处理；每会话/每用户每日超限不调上游且 `result["tool_calls"]` 不含该项；缓存命中上游计数不增；`blocked` 不支持城市过滤；接管/引导兼容；空正文兜底话术；上游失败不影响回复 | FR-014–017、SC-007、K8 |
| `web/tests/evidence-search.test.js`（Node `node --test`） | `credibilityLabel` 三档映射；`renderOnlineCitation` 转义（标题/摘要含 `<img onerror>`/`<script>`）、`safeUrl` 拦截 `javascript:`/`data:`、安全外链带 `rel="noopener noreferrer"`、`rule_matches` 标签文案、`published_date` 与 `retrieved_at` 展示；`renderOnlineResults` 空结果文案、降级 message 展示、`from_cache` 缓存标注；`extractChatSearchQuery(detail)` 对含/不含 `web_search` 工具调用的解析 | FR-002/FR-004/FR-009/FR-017、SC-001、K6/K8.4 |

## 3. 后端离线验证（实施后）

```powershell
# 008 新增后端测试（4 个新文件）
.venv/Scripts/python.exe -m pytest tests/test_web_search.py tests/test_web_search_api.py tests/test_web_search_chat_tool.py tests/test_source_search_frontend.py -o addopts="" -q

# 重点回归：007 证据/交叉验证/前端接线/OpenAPI 契约 + 004/005 对话编排/引导/模拟
.venv/Scripts/python.exe -m pytest tests/test_evidence_model.py tests/test_evidence_api.py tests/test_evidence_crosscheck.py tests/test_evidence_frontend.py tests/test_openapi_contract.py tests/test_orchestrator.py tests/test_guidance_strategy.py tests/test_guidance_enforcement.py -o addopts="" -q
```

预期全绿；`data/wtt.db` 不存在；未配置 Key 也不影响（测试 mock provider）。

## 4. 前端与契约验证（实施后）

```powershell
node --test web/tests/evidence-search.test.js
node --test web/tests/evidence.test.js web/tests/walks.test.js
Push-Location web; pnpm build; Pop-Location
.venv/Scripts/python.exe -m pytest tests/test_openapi_contract.py tests/test_frontend_contract.py tests/test_source_search_frontend.py -o addopts="" -q
```

- `openapi-baseline.json` 的 `git diff` 必须只新增 `/api/evidence/search` 与 `/api/evidence/online-import` 两节点，其余路径/components 深度相等；7 入口不变。

## 5. 端到端离线剧本（mock provider + 临时库）

1. **搜索**：注入 fake provider 返回 5 条（含重复 URL、gov 域名、AI 标识、含「免费开放 无需购票」、含「门票 ¥60」）→ `GET /api/evidence/search?q=...` → `citations` 去重后 4 条、9 键齐全、可信度/理由符合规则、`rule_matches` 正确、`from_cache=false`。
2. **缓存与刷新**：立刻再查同词 → `from_cache=true` 且 fake provider 调用计数不增加；`refresh=1` → 计数 +1、`from_cache=false`；假时钟推进超 TTL 后再查 → 计数再 +1。
3. **降级**：无 Key（monkeypatch `config.TAVILY_API_KEY=""`）→ `ok=false, degraded.code="not_configured"` 且 httpx/ provider 未被调用；mock 上游 500 → 最多 2 次尝试（1 次重试）后 `upstream_error`；响应文本不含 Key。
4. **保存为证据**：用搜索响应中的 citations（带 `city="成都", name="宽窄巷子"`）POST `/api/evidence/online-import` → 规则命中的生成 `source_kind="web"` 证据（`is_demo=false`），未命中的计入 `skipped_unmatched`；再 POST 一次 → 全 `unchanged`；`GET /api/evidence?city=成都&name=宽窄巷子&dimension=ticket_free` 出现「客观事实冲突」（免费与收费来源都在 `citations`）；`cities.city_names()` 与 `attractions` 不变。
5. **前端**：`node --test` 转义/安全链接/降级/空态/缓存标注全过；`pnpm build` 成功且产物 bundle 含新端点字符串。
6. **对话助手自动搜索（B 并入）**：假 LLM 返回 `web_search` tool_call + 用户消息含「现在要预约吗」+ 测试注入可用 provider → `/api/chat` 响应 9 字段集合不变、`tool_calls` 含 `web_search`、上游调用 1 次、`len(llm.calls)==2`；再次调用 `/api/evidence/search?q=<同词>` 命中缓存 `from_cache=true` 且上游调用仍 1 次；无时效意图（如「我想排行程」）误调用被丢弃不调上游；无 Key（默认环境）时不提供工具；每会话第 4 次调用被预算拦下且 `result["tool_calls"]` 不含 `web_search`；不支持城市 blocked 轮过滤 `web_search`。
7. **契约**：`/api/chat` 响应字段与既有 OpenAPI 路径深度不变；`data/wtt.db` 不存在。

## 6. 可选：真实 Tavily 联调（单独审批，不属默认测试）

实施 + reviewer 通过后，如人工批准：
- 写一个临时脚本（放 `Temp/opencode/...`，不提交）用 `.env` 真实 Key 跑 **≤3 次** `search_with_cache` 真实查询（如「宽窄巷子 门票 预约」「成都大熊猫繁育研究基地 票价」），验证真实响应字段与规范化/分级/规则在真实数据上的表现；
- 记录调用次数、耗时、返回条数摘要（不存 Key、不打印 Key）；对输出/日志做 Key 原文扫描断言 `leak_hits=[]`；
- 失败即停、单次重试 ≤1；不写真实 `data/wtt.db`（临时库或不入库）；结果如实写入证据文档（差异不掩盖）。

## 7. 全量回归与反作弊

```powershell
.venv/Scripts/python.exe -m pytest tests/ products/miniapp/mvp/tests/ -o addopts="" -q
```

- 运行前后检查 `data/wtt.db` 不存在或字节不变。
- 反作弊：不得放宽可信度/规则为「全部 medium/全部入库」；不得在规则歧义时硬判；不得为了过测试改既有 007/004/005 测试断言或 baseline 其他节点；不得把 Key 写进仓库/测试/文档；不得引入真实网络到默认测试；不得抓整页全文或绕过验证页；不得为让 `web_search` 工具生效而默认开启它（无 Key 时 `get_tools` 必须与原来一致）；不得为对话搜索新增第三次 LLM 调用或往 `/api/chat` 响应加字段。

## 8. 常见失败排查

- **`not_configured`**：`.env` 没写 `TAVILY_API_KEY` 或未重载配置（测试里应 mock provider，不要依赖真实 Key）。
- **`invalid_param` 400**：`q` 空或 >200、`max_results` 非 1–10 整数、`refresh` 不在白名单。
- **保存后 `skipped_unmatched` 偏多**：摘要没有命中 `ticket_free`/`level` 规则（或同时含免费与收费被判歧义）→ 属预期保守行为，不是 bug。
- **OpenAPI 契约失败**：只允许 baseline 新增两条路径；其余差异回退。
- **缓存测试相互影响**：测试 fixture 需调 `clear_search_cache()` 并注入独立 `now`。
