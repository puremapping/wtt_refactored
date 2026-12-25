# 007 多源证据与交叉验证 — 验证证据归档（T023）

- 特性目录：`specs/007-source-evidence/`
- 覆盖任务：T023（写域复核 + 证据文档归档，对应 Dispatch D22）
- 归档日期：2026-12-25
- 数据来源：T001（D01）、各阶段 TDD 先行实测、D19（T021 全量回归）、D20（T022 前端构建与 Node 测试）、D21（T022 契约测试与 baseline 深度比对）的实测记录，以及本任务（D22）现场只读 `git` 核对输出。未编造或改写任何数字。

## 1. 基线与最终测试结果

### 开工基线（T001 / D01 实测）

- 全量 pytest：**1340 passed**（耗时 **169.95s**）。
- OpenAPI + 前端契约测试：**14 passed**。
- 前端 walks 测试（`web/tests/walks.test.js`）：**16 pass**。
- `tests/baseline/openapi-baseline.json` 初始 SHA256：`f18fe13fb8e34e24a2e255e73a308656ad749e1ce038307d037b2cfaf58f7e57`。

### 各阶段测试先行（红 → 绿）实测口径（不同阶段口径如实区分，不直接相加）

| 阶段 | 先行红灯（实测） | 实现/汇合后绿灯（实测） |
| --- | --- | --- |
| 证据模型（T005→T006） | 57 failed | 57 passed |
| 导入 CLI（T007→T009） | CLI 测试先行 9 failed | CLI 汇合后「模型 + CLI」合并 66 passed |
| 交叉验证（T010→T012） | 37 failed（全部为 `AttributeError`） | crosscheck + model 合并 94 passed |
| 只读 API（T011→T015） | 11 failed（HTTP 404）+ 1 passed | D15 后 API + OpenAPI 14 passed |
| 前端 JS（T012 JS→T013 前端资产） | 模块未建导致 Node 测试加载红灯 | 实现后 `web/tests/evidence.test.js` 13 pass |
| 模型喂料 prompt（T018→T020） | `prompt_text` 4 failed（`AttributeError`）+ `facts_block` 2 保护通过 / 2 待实现 | D17 `prompt_text` 4 passed；D18 后 `prompt + agent_facts + agent_runtime` 合计 69 passed |
| 前端 Python 静态契约（T013） | — | `test_evidence_frontend.py` 汇合 5 passed |

### 最终验收实测（D19 / D20 / D21）

- **D19 最终全量（T021）**：
  - 全量 `pytest tests/ products/miniapp/mvp/tests/`：**1468 passed / 0 failed / 0 skipped**，pytest 耗时 **194.75s**（`0:03:14`），exit code **0**。日志尾行原文：`1468 passed in 194.75s (0:03:14)`。
  - 007 六个新后端测试文件定向：**128 passed / 0 failed / 0 skipped**，耗时 **11.94s**，exit code **0**（与基线核对：1340 + 128 = 1468）。
  - 六个新后端测试文件：`tests/test_evidence_model.py`、`tests/test_evidence_cli.py`、`tests/test_evidence_crosscheck.py`、`tests/test_evidence_api.py`、`tests/test_evidence_prompt.py`、`tests/test_evidence_frontend.py`。
  - 日志：`C:/Users/mengzhe/AppData/Local/Temp/opencode/evidence-polish/D19-T021-full-pytest.log`、`C:/Users/mengzhe/AppData/Local/Temp/opencode/evidence-polish/D19-T021-evidence-007.log`。**收口加固（D23）后全量复跑最终结果**：全量 `pytest tests/ products/miniapp/mvp/tests/` 实测 **1476 passed / 0 failed / 0 skipped**，pytest 耗时 **200.96s**（`0:03:20`），exit code **0**；日志尾行原文 `1476 passed in 200.96s (0:03:20)`，日志路径 `C:/Users/mengzhe/AppData/Local/Temp/opencode/evidence-polish/d23-post-hardening-full-pytest.log`。与 D19 数字关系：`1468` 为加固前 D19 全量结果，D23 在 `tests/test_evidence_api.py` 末尾新增 8 个 pytest 用例（7 个参数化 + 1 个边界函数），故最终复跑为 `1468 + 8 = 1476`；前端 Node 测试另由 13 增至 **15 pass / 0 fail**。
- **D20 前端构建与 Node 测试（T022 前端）**：
  - `node --test web/tests/evidence.test.js web/tests/walks.test.js`：**tests 29 / pass 29 / fail 0**（`evidence.test.js` 13 + `walks.test.js` 16 = 29），skipped/cancelled/todo 均为 0。
  - `pnpm build`：exit code **0**（构建耗时 **217ms**）。
  - 构建产物检查：`web/dist/chat.html` 包含 `source-evidence-panel`；bundle `web/dist/assets/chat-JzxzSMU7.js` 包含 `/api/evidence`（`dist-check.json` 复核 `chat_html_exists=true`、`chat_html_has_source_evidence_panel=true`）。
  - 日志与产物核对记录目录：`C:/Users/mengzhe/AppData/Local/Temp/opencode/evidence-polish-fe/`（含 `node-test.log`、`pnpm-build.log`、`dist-check.json`）。
- **D21 契约测试与 baseline 深度比对（T022 契约）**：
  - `pytest test_openapi_contract.py + test_frontend_contract.py + test_evidence_frontend.py`：**19 passed / 0 failed / 0 skipped**（**0.77s**；其中 OpenAPI + 前端契约既有 14 项 + `test_evidence_frontend.py` 5 项）。
  - 日志目录：`C:/Users/mengzhe/AppData/Local/Temp/opencode/evidence-polish-contract/`（含 `pytest-contract.log`、`baseline-deep-diff.txt`、`compare_baseline.py`）。
- **代码评审收口**：R1（US1）、R2（后端）、R3（前端）三轮 reviewer 均**通过（0 阻塞）**；三轮 reviewer 之后未再修改任何产品代码或测试文件（仅做只读验证与本次证据文档撰写）。

## 2. 证据模型与导入校验

实现位置：`app/services/evidence.py`、`app/core/db.py`（`SCHEMA` 新增 `evidence_records` 表，17 列，`CREATE TABLE IF NOT EXISTS`）、`app/scripts/import_evidence.py`、`data/evidence/demo-samples.json`。规范依据：`docs/design/DESIGN-source-evidence.md` 与 `specs/007-source-evidence/contracts/evidence-contracts.md`（K1–K3、K7 CLI 部分）。

- **五元元数据硬校验与持久保留**：来源名（`source_name`）、时间（`evidence_time` + 时间口径 `time_basis`）、出处（`source_url` / `source_ref`）、类型（`evidence_type` 客观/主观及 `source_kind`）、可信度（`credibility`：high/medium/low）全部由服务端代码校验并落库；`query_evidence` 读出字段完整、`is_demo` 转为 Python `bool`，跨连接/重启后可查。
- **字段与值域**：`dimension` 限 5 维（`ticket_free`/`level`/`crowd`/`transport`/`experience`），`value` 按维度受控编码，`summary` 仅作展示自由文本；长度、非空、ISO 时间（`invalid_time`）、批次版本 `"1.0"` 与 `items` 数量 `1..500` 均硬校验。
- **`is_demo` 强绑定**：`is_demo` 必须是 JSON 布尔值（整数 `1/0` 报 `invalid_type`），且必须满足 `is_demo == (source_kind == "demo")`，违反时报 `inconsistent_demo_flag`；`source_kind` 非法枚举时不会短路跳过类型/一致性错误汇总。
- **URL 白名单与出处约束**：`source_url` 与 `source_ref` 至少一个非空；`source_url` 非空时仅允许 `http://` 或 `https://` 且无空白/控制字符；仅当 `is_demo=true` 时额外允许非空前缀的 `demo://`；`javascript:`、`data:`、`file:` 等一律报 `invalid_url`。
- **13 个错误码封闭集合全部覆盖**：`invalid_payload`、`missing_field`、`invalid_version`、`empty_batch`、`batch_too_large`、`invalid_type`、`invalid_enum`、`out_of_range`、`invalid_time`、`invalid_url`、`inconsistent_demo_flag`、`duplicate_in_batch`、`db_error`。13 个错误码全部由 `tests/test_evidence_model.py` 测出：前 12 个逐一走字段/批次校验代码路径（多字段错误不短路、按序报告、`index` 1 起始），第 13 个 `db_error` 在该文件中通过数据库触发器制造事务中途失败、验证整批回滚覆盖；CLI 坏文件/非法输入另在 `tests/test_evidence_cli.py` 验证退出码 1 且不抛裸栈。
- **坏批零开库 / 零写入**：`validate_evidence_batch` 为纯内存校验（零 DB/文件/网络访问）；`import_evidence_batch` 先校验，`ok=False` 时断言不调用 `connect()`、不打开任何数据库文件，`inserted=updated=unchanged=0`，原 payload 不被修改；`--check-only` 仅校验并打印，绝不写库（含子进程测试验证不触碰仓库 `data/wtt.db`）。
- **幂等 upsert 与原子回滚**：单事务 `SAVEPOINT evidence_batch` 内按唯一键 `(city, name, dimension, source_name, source_url, source_ref)`（各列存 strip 后规范化字符串）upsert；新记录 `INSERT`，业务字段有差异才 `UPDATE` 并刷新 `updated_at`（保留 `id`/`created_at`），完全相同计 `unchanged` 不改 `updated_at`；重复导入整批 `unchanged` 且行数不变。任一步骤异常 → `ROLLBACK TO` + `RELEASE`，整批零部分写入并返回 `code="db_error"`。
- **示例 JSON 官方 vs 演示组成**（`data/evidence/demo-samples.json`，`version="1.0"`，共 **25** 条，`city` 全部为「成都」，已通过 `test_demo_samples_file_passes_validation`）：
  - `official`（`is_demo=false`）**14** 条：全部为 `dimension="level"` 的 A 级景区等级证据（`value` 为 `5A`/`4A`），`source_name` 为「四川省文化和旅游厅 A 级景区名录」，`source_url=""`、以 `source_ref` 指向本地真实条目 `data/raw/chengdu_attractions.csv 条目：<景区名>`，`credibility="high"`，不含演示标识。
  - `demo`（`is_demo=true`）**11** 条：集中在 3 个景点（宽窄巷子、成都大熊猫繁育研究基地、成都杜甫草堂博物馆），覆盖 `ticket_free`（3 条，含 `free`/`paid` 冲突样本）、`experience`（3 条，含 `positive`/`negative` 主观分歧样本）、`crowd`（3 条）、`transport`（2 条），URL 均为 `demo://demo-sample/...` 伪协议且 `summary`/`source_ref` 明示「演示样本数据（非真实平台）」。
- **对应测试文件路径与场景数**：`tests/test_evidence_model.py`（27 个测试函数，含参数化展开后计入 128 定向用例；覆盖混合合法批次、跨连接持久化、全部字段/枚举/长度/时间/URL 边界、13 错误码、零开库、幂等 upsert、SAVEPOINT 回滚、跨城隔离与 `cities` 边界不变）、`tests/test_evidence_cli.py`（6 个测试函数：CLI 导入与幂等、`--check-only` 合法/非法退出码 0/1 零写入、坏文件不抛栈、子进程不碰仓库库、示例 JSON 通过校验）。

## 3. 交叉验证与来源引用

实现位置：`app/services/evidence.py` 中纯函数 `cross_check_records` 与库查询组装函数 `build_cross_checks`。契约依据：`evidence-contracts.md` K4 与 `docs/design/DESIGN-source-evidence.md`。交叉验证 100% 由确定性代码完成，不调用 LLM。

- **5 种状态与固定中文标签**：
  - `consistent` → `来源一致`（value 唯一且按 `source_name` 去重的 `distinct_sources ≥ 2`）；
  - `conflicting` → `客观事实冲突`（客观块不同 `value` 数 ≥ 2）；
  - `divergent_opinion` → `主观观点分歧`（主观块不同 `value` 数 ≥ 2）；
  - `single_source` → `单一来源`（value 唯一但仅 1 个去重来源名）；
  - `empty` → `暂无证据`（空组）。
- **客观/主观分块与主状态 4 步优先级**：`objective` 与 `subjective` 各自独立计算 `BlockSummary`（`status`、`status_label`、`distinct_values` 去重排序、`record_count`、`distinct_sources` 按 `source_name` 去重——同一 `source_name` 不同 URL 仍计 1 个来源），主状态优先级严格为：① 双空 → `empty`；② 客观 `conflicting` → `conflicting`；③ 客观非空（`consistent` 或 `single_source`）→ 取客观状态（即使主观分歧，主状态仍取客观，同时保留主观子块供前端双标签展示）；④ 仅主观非空 → 取主观状态。
- **`citations` 全量不截断与固定 13 键**：`citations` 永远包含该组全部 `record_count` 条记录（`test_cross_check_citations_never_truncated` 专项验证），冲突各方一条不少；排序固定为 `evidence_time` 降序、`source_name` 升序、`evidence_id` 升序。每条 `SourceCitation` 固定 13 键：`evidence_id`、`source_name`、`source_kind`、`source_url`、`source_ref`、`evidence_time`、`time_basis`、`evidence_type`、`value`、`value_label`、`summary`、`credibility`、`is_demo`。明确**不设 `winner` / `merged_value`** 合并结论字段。
- **`demo_only` 语义**：当且仅当全组记录 `is_demo=true` 时为 `true`（空组为 `false`）；DB 读出后 `is_demo` 保持 Python `bool`。
- **跨城隔离与过滤/分组排序**：`build_cross_checks` 支持 `city` 精确、`name` 精确、`dimension` 精确组合过滤；同名景点在不同城市分组隔离（`test_build_cross_checks_city_filter_isolates_same_name`、`test_evidence_model.py` 与 `test_evidence_api.py` 跨城用例），证据导入不扩大城市边界；分组按 `(city, name, dimension)` 字典序排序，`limit`（默认 50）只截取返回的 `groups` 组数，不改 `total_groups` 过滤后总组数。
- **场景数与测试文件路径**：`tests/test_evidence_crosscheck.py` 共 **26 个测试函数**（覆盖空组完整结构、客观一致/冲突全值保留、同名不同 URL 去重、纯主观一致/分歧、主客观优先级 4 例、状态-中文标签映射、`citations` 排序决胜序列与 13 键契约、不截断、`demo_only`、`distinct_values` 与块键集合、响应 `filters`/`total_groups`/`groups` 形状、跨城同名隔离、`name`/`dimension` 过滤与排序、`limit` 截组不截总数、默认过滤与 limit=50、空库、DB 状态标签、`demo_only` 与 bool、组合过滤、DB 来源引用字段），并已计入 D19 的 007 六文件 **128 passed** 与全量 **1468 passed**。

## 4. 只读 API 与前端面板

### 只读 API（`app/routers/evidence.py`、`app/main.py`）

- `app/main.py` 仅新增 `evidence` import 并在 `include_router` 元组末尾追加 `evidence.router`（不改既有 router 顺序）。
- `GET /api/evidence` 是唯一新增 HTTP 端点：匿名可读（不依赖登录 cookie、不写用户/事件表）、只读查询、零写库、零 LLM。Query 参数 `city=""`、`name=""`、`dimension=""`、`limit="50"` 均按 `str` 接收并 strip；`city`/`name` 为空传 `None` 不过滤，`name` 精确匹配。
- **400 行为**：`dimension` 非空且不在 5 个合法维度内 → HTTP **400**（带可读 `detail`）；`limit` 非整数或 `<1` 或 `>200`（常规测试覆盖 `abc`/`0`/`-1`/`201` 等）→ HTTP **400**（带 `detail`），不抛 422。`limit` 合法范围 `1..200`，仅截取返回组数。
- 对应测试：`tests/test_evidence_api.py`（9 个测试函数：200 与响应形状、`city`/`name` 过滤、`dimension` 过滤、`limit` 截组不截 `total_groups`、非法 `dimension` 400、`limit` 非法/越界 400、无 cookie 匿名只读、导入不扩 `cities` 且引用不串城、既有 OpenAPI 路径契约不变）。

### OpenAPI baseline 深度比对（D21 实测）

- 本任务现场 `git diff --numstat -- tests/baseline/openapi-baseline.json` 为 **72 增 / 0 删**（仅新增 `/api/evidence` 节点及相邻结构闭合行），无删除、无既有节点修改。
- D21 对 HEAD 的深度比对结果（`baseline-deep-diff.txt` 原文结论）：
  - `added_paths == ['/api/evidence']`、`removed_paths == []`、`changed_paths == []`；
  - `components` 完全相等（`components_equal=True`），顶层非 `paths` 键无增删改；
  - `/api/evidence` 仅含方法 `['get']`（`evidence_methods=['get']`）；
  - `path_equal[/api/chat]=True`、`path_equal[/api/recommend]=True`、`path_equal[/api/itinerary]=True`，`DEEP_COMPARE_PASS=True`。
  - 因此代码里 `limit` 参数在 OpenAPI 中为 `type: string, default: "50"`（与路由签名一致），错误 422 schema 引用 `HTTPValidationError` 为 FastAPI 默认节点，不改动任何既有组件定义。

### 前端面板（双路径 DOM / 脚本接线、XSS 与 `safeUrl`）

- **双路径 additive 接线**：
  - Vite 路径 `web/chat.html`：`<head>` 引入 `<link rel="stylesheet" href="/src/evidence.css">`，侧栏 `known-info` 块后、画像块前插入 `<div id="source-evidence-panel" class="source-evidence-panel">`（标题「来源与交叉验证」），末尾以 `<script type="module" src="/src/evidence.js"></script>` 引入，位于 `known-info.js` 后、`app.js` 前。
  - 模板回落路径 `app/templates/chat.html`：同样插入 `#source-evidence-panel` 面板块，引入 `/static/evidence.css?v={{ ASSET_V }}` 与 `/static/evidence.js?v={{ ASSET_V }}`（非 module），均在 `app.js` 之前。
  - 4 个新静态文件：`web/src/evidence.js`、`web/src/evidence.css`、`app/static/evidence.js`、`app/static/evidence.css`（两份 JS 行为一致）。
- **XSS 转义与 `safeUrl` 测试结果**（`web/tests/evidence.test.js` **13 项全部 pass**，D20 合并 walks 后 **29/29 pass**）：
  - `escapeHtml` 对 `& < > " '` 完整转义（先转 `&`，不重复转义），非字符串输入不抛异常；
  - `renderCitation` 对 `source_name`/`summary`/`source_ref` 等注入文本全部转义，`href` 属性值亦经转义；外链仅在 `safeUrl` 通过时输出 `<a ... target="_blank" rel="noopener noreferrer">`；
  - `safeUrl` 仅放行无空白/控制字符的 `http://`、`https://`，拒绝 `javascript:`（含大小写混淆）、`data:`、带空白的伪协议与 `demo://`；`demo://` 不生成可点击链接，回落展示转义后的 `source_ref` 纯文本；
  - `is_demo=true` 渲染「演示」徽标、普通来源不显示演示徽标；`demo_only=true` 显示「仅演示数据」提示；主客观同时非空时同时显示「客观口径/主观口径」双标签；冲突组全量渲染全部来源卡片（测试 3 个来源一张不少）不截断；空态明确显示「暂无来源记录」；所有动态 CSS class 限定 `ev-` 前缀安全字符集。
- **`app.js` / `style.css` 未改证据**：本任务实跑 `git diff` 核对，`web/src/app.js`、`app/static/app.js`、`app/static/style.css`、`web/src/style.css` 的 diff 均为空（0 字节输出）；`tests/test_evidence_frontend.py` 中 `test_html_wiring_app_js_untouched_and_no_extra_panel_in_app` 与 `test_static_assets_*` 共 5 项在 D21 全绿。前端只请求固定常量 `/api/evidence`（`GET`、不加写 `Content-Type` 头），仅在 `typeof document !== "undefined"` 且存在 `#source-evidence-panel` 时自挂载，异常在面板内显示可读文字、不影响页面其他模块。

## 5. 模型喂料与公开契约

- **`build_prompt_evidence_text(city, limit=12)`**（`app/services/evidence.py`）：
  - 只查该 `city` 的证据；空 `city`、无记录、表不存在或任何异常 → 返回 `""`。
  - 非空文本首行为固定标题（`【多源证据与来源…】`），每组列出景点/维度中文名/状态中文标签（`demo_only` 组额外标注演示），来源行含真实 `source_name`、`evidence_time`（附 `time_basis` 中文口径标签）与 `credibility` 中文标签；冲突/分歧组来源行优先覆盖该组全部不同 `value`（上限每组 4 行），非冲突组取前 2 行；`is_demo` 来源行带「演示」字样；不输出 URL（杜绝伪造链接），末尾附「不得编造链接、日期或来源」类硬约束句。
  - 验证：`tests/test_evidence_prompt.py` 中 `test_prompt_text_empty_city_returns_empty`、`test_prompt_text_contains_real_sources_and_rules`、`test_prompt_text_conflict_includes_both_values_and_no_fake_url`、`test_prompt_text_city_isolation` 共 4 个场景（先行 4 failed `AttributeError` → D17 4 passed）。
- **`BuiltinAgent._facts_block` 拼接与无证据字节一致**（`app/services/agent_runtime.py`）：
  - `git diff` 确认该文件唯一改动即 `_facts_block`：先按原逻辑 `try: facts = fetch_facts(self.region, question); base = format_facts(facts) except Exception: return ""`，再独立 `try` 获取 `ev = build_prompt_evidence_text(self.region)`（异常回落 `ev=""`），返回规则为 `if base and ev: return base + "\n\n" + ev` 否则 `return ev or base`。
  - **无证据时返回值与原 `base` 字节完全一致**（`ev == ""` 时 `ev or base == base`），证据模块异常也不影响原 facts 返回；仅 `base` 为空但有证据时返回纯证据文本。`test_facts_block_unchanged_when_no_evidence`、`test_facts_block_appends_sources_and_keeps_base`、`test_facts_block_survives_evidence_error`、`test_facts_block_when_facts_empty_but_evidence_exists` 4 场景全过。D18 后 `prompt + agent_facts + agent_runtime` 合计 **69 passed**。
- **`test_agent_facts.py` 原断言通过**：未修改 `tests/test_agent_facts.py`（`git diff` 为空），其原断言随 D18 的 69 passed 及 D19 全量 **1468 passed** 一并通过。
- **单次模型调用不增加**：`_facts_block` 只是在原有 system prompt 组装前追加本地 DB 读取与字符串拼接（只读 SQLite 查询），不引入任何新的 LLM 调用；主对话与内置地区助手的模型调用次数与链路保持不变。
- **`/api/chat` 与推荐/行程 schema 零变化、`/api/chat` 9 字段不变**：`app/routers/chat.py`、`app/services/recommend.py`、`app/services/itinerary.py`、`app/services/itinerary_flow.py`、`app/services/conversation/guidance.py`、`app/services/conversation/profile.py`、`app/services/agent_facts.py`、`wtt_core/` 的 `git diff` 全部为空；D21 深度比对确认 `/api/chat`、`/api/recommend`、`/api/itinerary` 的 OpenAPI path 节点与 HEAD 完全相等，`components` 完全相等，OpenAPI 契约测试与前端契约测试 **19 passed**。
- **7 个前端入口不变**：7 个入口 HTML 文件名与 `web/dist/` 入口集合不变（`admin.html`、`chat.html`、`console-denied.html`、`console.html`、`index.html`、`login.html`、`me.html`），仅 `web/chat.html` 与模板 `app/templates/chat.html` 增加 additive 资源与面板标签，既有前端契约断言（14 项中的 `test_frontend_contract.py` 部分）全绿。

## 6. 隔离离线与写域复核

- **默认零真实 LLM / 零网络**：模型喂料、交叉验证、校验与导入均为纯本地确定性逻辑；测试通过 `tests/conftest.py` 的临时库隔离，不请求外部网络、不调用真实 LLM。本任务（D22）执行过程同样零网络/零外部 LLM 调用、未执行 `git add` / `git commit` / `git push`。
- **`data/wtt.db` 前后状态**：开工至 D22 复核全程 `data/wtt.db` 不存在；本任务现场用 `Test-Path` 实测 `data/wtt.db`、`data/wtt.db-wal`、`data/wtt.db-shm` 均为 **False**。示例数据尚未导入任何真实本地库文件。
- **导入不扩 `cities` 城市边界**：导入仅读写 `evidence_records` 单表（不写 `attractions`/`transport`/`crowd_index`/`events`/`sessions`），不调用 `cities.invalidate()`；`test_cross_city_isolation_and_city_boundaries` 与 `test_import_does_not_expand_cities_and_citations_not_cross_city` 验证导入前后 `cities.city_names()` 不变，且跨城同名证据引用互不串组。
- **本任务写域复核（任务书编号 T016 = tasks T023 前半写域复核步骤）实测**：
  - 现场执行并保存原始输出（本任务落盘于临时目录 `C:/Users/mengzhe/AppData/Local/Temp/opencode/evidence-doc-D22/`：`git-status-before.txt`、`git-diff-name-only-before.txt`、`git-diff-full.txt`；写证据文件前快照，写后仅多出本证据文件）。
  - **`git diff --name-only` 实测输出（8 个 tracked 修改，全部在允许清单内）**：
    - `app/core/db.py`（+22/-0：diff 仅 `SCHEMA` 字符串末尾新增 `evidence_records` 建表段与注释）
    - `app/main.py`（+2/-1：diff 仅 `from app.routers import (...)` 中新增 `evidence` 与 `include_router` 元组末尾追加 `evidence.router`）
    - `app/services/agent_runtime.py`（+9/-1：diff 仅 `BuiltinAgent._facts_block` 内部）
    - `app/templates/chat.html`（+9/-0：diff 仅 1 行 CSS link、`#source-evidence-panel` 面板 HTML 块、1 行 `<script src="/static/evidence.js...">`）
    - `web/chat.html`（+9/-0：diff 仅 1 行 CSS link、`#source-evidence-panel` 面板 HTML 块、1 行 `<script type="module" src="/src/evidence.js">`）
    - `docs/README.md`（+1/-0：diff 仅设计文档索引表新增 `DESIGN-source-evidence.md` 一行）
    - `docs/decisions.md`（+14/-0：diff 仅末尾追加 `D-011` 决策记录）
    - `tests/baseline/openapi-baseline.json`（+72/-0：diff 仅新增 `/api/evidence` GET 节点，无删行、无既有节点改动）
    - 统计合计：`8 files changed, 138 insertions(+), 2 deletions(-)`，无任何越界 tracked 修改，无 tracked 文件被删除。
  - **定向 diff 与禁改清单核对（以下 `git diff` 实测全部为空，0 行输出）**：
    - `app/services/recommend.py`、`app/services/itinerary_flow.py`、`app/services/itinerary.py`、`app/routers/itinerary.py`
    - `app/services/conversation/guidance.py`、`app/services/conversation/profile.py`（即 `app/services/conversation/` 目录）
    - `app/services/agent_facts.py`、`app/routers/chat.py`、`wtt_core/` 全目录
    - `web/src/app.js`、`app/static/app.js`、两份 `style.css`（`app/static/style.css`、`web/src/style.css`）
    - 既有测试源文件：`git diff --name-only -- "tests/test_*.py"` 输出为空（仅 `tests/baseline/openapi-baseline.json` 这一 JSON baseline 有上述纯新增）。
  - **`git status --porcelain -uall` 分类核对（写证据文件前快照）**：
    - tracked `M` 恰为上述 8 个文件，无其他 `M`/`A`/`D`。
    - 007 预期新建 untracked：`app/services/evidence.py`、`app/routers/evidence.py`、`app/scripts/import_evidence.py`、`data/evidence/demo-samples.json`、`docs/design/DESIGN-source-evidence.md`、4 个前端静态文件（`web/src/evidence.{js,css}`、`app/static/evidence.{js,css}`）、6 个新后端测试文件（`tests/test_evidence_{api,cli,crosscheck,frontend,model,prompt}.py`）+ `web/tests/evidence.test.js`，以及 `specs/007-source-evidence/` 下规格、契约、清单与 `dispatches/D01`–`D22` 文档（本任务新增 `validation-evidence.md` 同属该目录预期产物）。
    - 既往豁免 untracked（与 007 无关、保持原样未动）：`.opencode/commands/speckit.*.md`（10 个）、`.specify/`（26 个文件）、`handovers/wtt_refactored_devprojectsystem-orchestrator-s1.md` 与 `-s2.md`、`project-plan.md`、`sessions.md`、`docs/research/` 下 2 份调研文档（`agent-orchestration-open-source-research-2026-12-24.md`、`cultural-tourism-gov-agent-deployment-protocol-research-2026-12-24.md`）、`specs/003-external-agent-testbench/`（`spec.md` 与 `checklists/requirements.md`）。除上述两类外无其他 untracked 文件。
  - **核对结论**：写域与禁改清单复核**全部符合**，无越界改动；三轮 reviewer（R1/R2/R3）通过后未再修改产品代码或测试（本任务复核期间亦仅新增 `specs/007-source-evidence/validation-evidence.md` 一个文件）。

## 7. 已知局限与非目标

### 已知局限（均不阻塞本期验收）

1. **证据需先 CLI 导入本地库后界面才显示**：当前系统没有在线导入入口，真实 `data/wtt.db` 尚不存在、未导入示例数据。使用者需先执行 `python -m app.scripts.import_evidence --file data/evidence/demo-samples.json`（或自有合规 JSON）写入本地库后，侧栏「来源与交叉验证」面板与模型喂料才能查到数据；未导入时面板正常显示「暂无来源记录」。
2. **侧栏面板为手动查看 + 本地关键字筛选**：面板独立自挂载、请求 `GET /api/evidence?limit=200` 后在浏览器端做本地筛选展示，不随每轮聊天回答自动定位/跳转到对应景点维度卡片（为守住契约刻意未改 `app.js`）。
3. **模型喂料落在内置地区助手 `_facts_block`**：证据文本通过 `BuiltinAgent._facts_block` 拼接进入 system prompt；本地主对话链路（`/api/chat` 主流程）未强行注入证据文本块（为保持 `/api/chat` 9 字段契约、prompt 基线与单次模型调用不变）。
4. **可信度为静态标签，不参与排序或权重自学习**：`credibility`（`high`/`medium`/`low`）仅作展示与模型参考的静态元数据，不影响 `citations` 排序（排序固定按时间/来源名/ID），不参与 M3 推荐打分、M4 行程排序，也不根据点击/采纳/反馈自学习调整权重。

### 非阻塞 backlog 收口状态（前两项已于 D23 加固闭环，其余留待后续）

- **已修复闭环（D23）**：`app/routers/evidence.py` 的 `limit` 参数改用 `re.fullmatch(r"-?\d+", lim_str)` 校验并以 `try/except ValueError` 包裹 `int()` 转换，`"--1"`、`"²"`、`"1_0"`、`"+5"`、5000 位超长数字等全部统一返回 **400**（带 `detail`），`"05"` 返回 200、`"-0"` 返回 400；新增参数化与边界测试已通过（含于定向 `22 passed` 与全量复跑）。
- **已修复闭环（D23）**：两份前端 JS（`web/src/evidence.js`、`app/static/evidence.js`）的 `TIME_BASIS_LABELS` 已统一对齐为 `published`/`collected`/`effective` 三项（`发布时间`/`采集整理时间`/`生效时间`），删除多余的 `observed`/`updated`；新增 `effective` 与 `collected` 的 `renderCitation` 测试已通过（Node `15 pass / 0 fail`）。
- `BuiltinAgent` 在 `_facts_block` 返回非空（即 `facts_text` 非空）时统一追加「提到具体景区时只能用上面清单里的名字」约束：当原 facts 的 `base==""` 而仅证据块 `ev!=""` 时，system prompt 也会带上这条针对原 facts 清单的硬约束，与「纯证据块中提及的景点/来源」存在一定语义张力（模型可能过度保守只提证据块名字或声称清单外不知道；不影响事实准确性与安全性，后续可将该约束收窄到 facts 块非空时）。

### 非目标（明确排除在本特性范围之外）

- 媒体平台爬虫、逆向接口或逆向 MCP 接入（不抓小红书/点评/ OTA 等外部平台数据，不引入新第三方依赖）。
- 信源反馈学习（G2 #3）：不做点赞/踩、采纳率反馈改权、防茧房探索或信源可信度动态学习。
- 推荐、行程、引导算法改动：不改 `recommend.py`、行程生成/排序与引导/画像算法，不把证据或可信度接入既有打分公式。
- LLM 自动抽取证据入库：证据入库仅允许离线结构化 JSON 经 `validate_evidence_batch` 硬校验后由 CLI/导入服务写入，不用 LLM 自动抽取网页/评论文本落库，也不用 LLM 判定证据冲突。
- G3 / G4 阶段范围（后续阶段规划的能力扩展，不属于 007 交付边界）。
