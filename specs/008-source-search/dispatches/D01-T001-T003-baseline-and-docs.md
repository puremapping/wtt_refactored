# Dispatch D01：T001–T003 基线快照 + 在线搜索规范文档 + D-012 + `.env.example`

- **状态**：已批准（人于 2026-12-25「批准全部」）
- **覆盖 tasks.md**：T001、T002、T003
- **目标**：跑 007 提交后的离线基线并记录快照；写出《在线多源搜索规范》设计文档、登记索引、追加决策 D-012、在 `.env.example` 加配置示例（**只空值，绝不写真实 Key**）。

## 必读输入（只读）

- `specs/008-source-search/contracts/evidence-search-contracts.md`（K1–K8）
- `specs/008-source-search/data-model.md`（§1–§10）
- `specs/008-source-search/research.md`（R1–R7）、`spec.md`（Non-Functional）
- `docs/README.md`、`docs/decisions.md`（末尾已有 D-011）
- `.env.example`、`tests/conftest.py`

## 写域（只允许修改/新建这 4 个文件）

1. `docs/design/DESIGN-source-search.md`（新建）
2. `docs/README.md`（设计文档表 +1 行 `design/DESIGN-source-search.md`）
3. `docs/decisions.md`（末尾追加 `D-012` 段）
4. `.env.example`（追加注释段）

**禁止读取/打印/复制 `.env`（含真实 Key）；禁止写任何真实 Key**；不改代码/测试/baseline；不 `git add/commit/push`；零网络/LLM；不创建 `data/wtt.db`。

## 执行内容

1. **T001 基线**：跑全量离线 pytest（见验证命令），记录 passed/failed/skipped 与耗时（预期约 1476 passed）；运行前后确认 `data/wtt.db` 不存在；确认 `tests/conftest.py` 未设置 `TAVILY_API_KEY`。
2. **T002 快照**（写进回报）：当前 `tests/baseline/openapi-baseline.json` SHA256、`node --test web/tests/evidence.test.js web/tests/walks.test.js` 结果、`pytest tests/test_openapi_contract.py tests/test_frontend_contract.py` 结果、`git status --porcelain -uall` 与 `git diff --name-only`（预期 tracked 0 修改）。
3. **T003 规范文档** `docs/design/DESIGN-source-search.md`，覆盖 K1–K8：
   - 适配器：Tavily `POST {TAVILY_BASE_URL}/search`（Bearer Key、`search_depth="basic"`、`include_answer=false`、`include_raw_content=false`）；`OnlineCitation` 固定 9 键及每字段约束（title≤200、url 仅 http(s) ≤500 去 fragment 去重、snippet≤300、site_name 去 www.、published_date 可空 ISO、retrieved_at ISO、credibility、credibility_reason、rule_matches）。
   - 可信度规则表（gov→high、AI 标识→low、`bk.taobao.com`→low、其余 medium）与两条结论规则正则（`ticket_free` FREE_RE/PAID_RE 歧义不判；`level` 唯一 1A–5A）及中文 label。
   - 缓存：内存键 `(query.strip(), max_results)`、TTL 21600 可配、`refresh=1` 强制、失败不缓存；响应 7 键 `ok/query/from_cache/retrieved_at/expires_at/citations/degraded`；降级 5 码 `not_configured/timeout/rate_limited/upstream_error/invalid_response` 与固定中文短句（无上游原文/无 Key）。
   - 端点：`GET /api/evidence/search` 参数与 400/429/200 规则；`POST /api/evidence/online-import` 6 个输入键、服务端重算、7 键结果（`count==inserted+updated+unchanged`、`skipped_unmatched`）、错误码集合。
   - 在线证据映射：`source_kind="web"`（`SOURCE_KINDS` 新增「在线检索」）、`is_demo=false`、`evidence_type="objective"`、`time_basis` published/collected、唯一键按 URL 幂等。
   - 对话工具闸门 G1–G7：仅 `TAVILY_API_KEY` 非空才给模型 `web_search` 工具；意图关键词表；query ≤200；每轮 1 次；`blocked` 过滤；每会话 3 次/每用户每日 20 次；缓存优先；不新增第三次模型调用；`/api/chat` 9 字段不变；`tool_calls` 含 `{"name":"web_search","args":{"query":...}}`；前端 `wtt:chat-result` 事件与面板联动；app.js 仅 1 行。
   - 前端联网区：双路径 `evidence.js/css`、导出 `credibilityLabel/renderOnlineCitation/renderOnlineResults/extractChatSearchQuery`、转义与 `safeUrl`、`rel="noopener noreferrer"`。
   - 配置清单（9 个 env 名与默认值）、合规边界（不抓整页/不绕验证页/不批量）、密钥零泄漏与真实联调单独审批。
4. `docs/README.md` 设计文档表加一行；`docs/decisions.md` 末尾按「决策 / 为什么 / 被否」追加 `D-012`（被否：静态快照会腐烂、后端硬抓平台页、前端直连暴露 Key、加第三次 LLM 调用合成回答、LLM 判摘要结论）。
5. `.env.example` 末尾追加「在线搜索（Tavily）」注释段：`TAVILY_API_KEY=`（空值 + `https://tavily.com/` 申请说明）、`TAVILY_BASE_URL=`、`WEB_SEARCH_CACHE_TTL_SECONDS=21600`、`WEB_SEARCH_MAX_RESULTS=5`、`WEB_SEARCH_TIMEOUT_SECONDS=10`、`WEB_SEARCH_RATE_ANON_PER_MIN=10`、`WEB_SEARCH_RATE_USER_PER_MIN=30`、`WEB_SEARCH_CHAT_PER_SESSION=3`、`WEB_SEARCH_CHAT_PER_USER_DAY=20`（全部示例值，无真实 Key）。

## 可机检验收判据

- 基线全量 pytest 退出码 0（0 failed）；`data/wtt.db` 不存在。
- 文档含 9 键字段名、5 降级码、4 个可信度理由标签、正则关键字、`G1`–`G7`、`wtt:chat-result`、`source_kind="web"`；README 含文档路径；decisions 含 `D-012`；`.env.example` 含 9 个新变量名且 `TAVILY_API_KEY=` 为空值。
- `git diff --name-only` 仅 `docs/README.md`、`docs/decisions.md`、`.env.example` 三项 tracked 修改 + 新建文档 untracked；无代码/测试/baseline 改动；`.env` 未被触碰。

## 验证命令

```powershell
.venv/Scripts/python.exe -m pytest tests/ products/miniapp/mvp/tests/ -o addopts="" -q
node --test web/tests/evidence.test.js web/tests/walks.test.js
.venv/Scripts/python.exe -m pytest tests/test_openapi_contract.py tests/test_frontend_contract.py -o addopts="" -q
```

辅助只读：python 断言文档关键字 + baseline SHA256；`git status --porcelain -uall`；`git diff --name-only`。

## 体量估计

约 12 分钟：先顺序跑基线与快照，再写 4 份文档/配置示例；单文档包，不碰代码。

## 回报格式

结论（基线数字、快照、文档/D-012/`.env.example` 完成情况） → 证据路径（4 文件路径 + 验证输出 + `data/wtt.db` 状态 + `git diff --name-only`） → 下一步建议。禁止只读一句就结束。
