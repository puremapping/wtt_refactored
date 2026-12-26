# Phase 0 Research: 多源证据模型与交叉验证展示

**Date**: 2026-12-25 | **Feature**: `specs/007-source-evidence/` | **Spec**: [spec.md](./spec.md)

所有未知项由 orchestrator 离线只读核对当前代码与既有决策解决（零真实 LLM/网络/业务库），未派外部调研 agent——数据治理与展示规则属于本项目内部设计，外部调研报告（媒体平台合规）已就绪。代码事实来源：`app/core/db.py`（`SCHEMA`/`init_db`/`connect`）、`app/services/recommend.py`（`Scored`/`match_reasons`/`data_confidence`）、`app/services/agent_facts.py`（`fetch_facts`/`format_facts`）、`app/services/agent_runtime.py`（`BuiltinAgent._facts_block` 与 `answer`）、`app/main.py`、`app/templates/chat.html`、`web/chat.html`、`web/src/app.js`、`web/src/known-info.js`、`tests/test_agent_facts.py`、`tests/test_openapi_contract.py`、`tests/conftest.py`。

---

## R1. 持久化：单表 `evidence_records`（来源字段冗余在行内），`CREATE TABLE IF NOT EXISTS` 幂等建表

### Decision

在 `app/core/db.py::SCHEMA` 末尾增加 `CREATE TABLE IF NOT EXISTS evidence_records (...)`，包含 `UNIQUE(city, name, dimension, source_name, source_url, source_ref)`。`source_url`/`source_ref` 列定义为 `TEXT NOT NULL DEFAULT ''`（空串而非 NULL），确保 SQLite UNIQUE 约束对「无 URL 只有出处说明」的行同样生效。`init_db()` 启动即执行 `executescript(SCHEMA)` 自动建表（幂等，老库无感）；服务查询层额外用 `sqlite_master` 检查表存在性，表不存在（如手工建表但未 `init_db` 的旧单测库）时按「无证据」安全返回。

### Rationale

- 每条证据的来源属性（`source_kind/source_name/source_url/source_ref/credibility/is_demo`）就是这条证据的出处快照；本项目第一期不做「信源注册中心 + 信源权重表」（那是 G2 #3）。一张表省去两表 join 与来源表 upsert 冲突，upsert 直接按证据唯一键 `ON CONFLICT` 或 SELECT-then-INSERT/UPDATE 处理。
- `UNIQUE` 六元组 `(city, name, dimension, source_name, source_url, source_ref)` 同时充当业务去重键：同一来源对同一对象同一维度的同一条 URL/出处更正时，覆盖更新而非新增一条造成「同源自说自话冲突」；不同来源（不同 `source_name` 或不同 URL/出处）各自成行、互不覆盖。左前缀 `(city, name, dimension)` 正好支撑交叉验证主查询，不需额外普通索引。
- `CREATE TABLE IF NOT EXISTS` 是 constitution IV 允许的幂等、向后兼容增量迁移（只增不改旧表），`tmp_db` fixture 调 `init_db()` 后自动具备新表。

### Alternatives considered

- **两张表（`evidence_sources` + `evidence_items`）外键关联**：来源实体可复用，但要维护来源表先查/先插与多来源同名/改名合并规则，写面与测试复杂度翻倍；第一期来源无需独立管理。**否决**。
- **不建表，纯 JSON 文件存证据**：每次读全文件扫、多进程并发写风险、无唯一键约束与索引；spec 要求重启保留与按 `(city,name)` 高频查询，SQLite 表天然合适。**否决**。
- **改 `attractions` 表加 `sources` JSON 列**：污染核心景点表结构、破坏 `(名称, 城市)` 行语义与既有迁移，多来源多维度无法一行塞下。**否决**。

---

## R2. 可比较结论：结构化 `value` 编码 + 自由文本 `summary` 展示双字段

### Decision

每条证据同时有：
- `value`：受控编码字符串，按 `dimension` 限定值域（见 data-model §3）：`ticket_free → free|paid`、`level → 1A..5A`、`crowd → low|medium|high`、`transport → convenient|moderate|inconvenient`、`experience → positive|neutral|mixed|negative`。
- `summary`：1–200 字的人类可读摘要（如「旺季门票 60 元，淡季 40 元」「工作日早上很安静」），展示给用户看；交叉验证**只比较 `value` 编码**，不比较 `summary` 文本。

### Rationale

- 若直接拿 `summary` 中文文本判等，「免费」「免费开放」「免门票」会被误判为冲突；若用 LLM 判语义一致又违反「确定性交叉验证 + 离线零模型」边界。用固定编码枚举 `value` 判相等/冲突完全确定性、可 100% 单测；`summary` 保留人话细节与出处上下文。
- `level` 用既有等级 `1A–5A` 与 `attractions.level` 对齐；`experience` 是主观维度，配 `positive/neutral/mixed/negative` 方向码，其 `evidence_type` 通常为 `subjective`（模型允许任意合法 `evidence_type` 通过值域校验，交叉验证按记录的 `evidence_type` 分组，不按维度硬写死——满足 spec Edge Case「同一维度主客观证据并存」）。

### Alternatives considered

- **无固定 `value` 值域，只存自由文本**：无法确定性判一致/冲突，SC-003「判定准确率 100%」不可测。**否决**。
- **只用数值 0/1 打分**：不直观且无法覆盖 `level`/`transport` 多档语义；中文枚举值在 API 展示上需另映射，用英文稳定码 + 服务端中文 label 表最清晰（与 004 `match_reasons.code` 惯例一致）。**否决**。

---

## R3. 导入通道：本地 JSON 批次文件 + 离线 CLI（`--check-only`），不加 HTTP 导入写端点

### Decision

- 导入批次 JSON 格式：`{"version": "1.0", "items": [ <EvidenceInput>, ... ]}`（`items` 长度 1–500）。
- 服务函数：`validate_evidence_batch(payload: dict) -> dict`（纯 dict 内存校验，**完全不碰 DB/文件/网络**，批内重复键靠内存 set 检测）与 `import_evidence_batch(payload: dict, conn=None) -> dict`（先 validate，失败零开库返回 `ok=False`；通过后用 SAVEPOINT 单事务 upsert，异常整体回滚）。
- CLI `app/scripts/import_evidence.py`：`python -m app.scripts.import_evidence --file data/evidence/demo-samples.json [--check-only]`；读 UTF-8 JSON 文件调服务；退出码 `0` 成功、`1` 校验或导入失败（JSON 解析失败归入 `invalid_payload`）。测试进程内调 `main([...])` 走 monkeypatch 临时库；subprocess 仅测 `--check-only`（不触库）。
- 仓库附带示例批次 `data/evidence/demo-samples.json`：包含两类真实可辨数据——① 官方名录客观证据（`source_kind="official"`, `is_demo=false`，来源为四川省文旅厅 A 级景区名录，取部分成都景区真实 `level`/`district` 等级，出处指仓库 `data/raw/chengdu_attractions.csv` 具体条目名，时间 `2026-10-29`）；② 明确演示证据（`source_kind="demo"`, `is_demo=true`, `source_url` 用 `demo://...` 形式），特意覆盖「多源一致 / 免费 vs 收费客观冲突 / 主观好评差评分歧」用于演示交叉验证。

### Rationale

- 与 006 `import_city_pack` CLI 完全同构，复用已 reviewer 验证过的临时库测试模式；JSON 能自然表达可选 URL/出处说明与长摘要，且无需 CSV 逗号转义烦恼。
- **不加 HTTP 导入 POST 端点**：证据导入是低频数据治理动作；加 POST 就要处理鉴权（管理员/机构？）、限流、CSRF、OpenAPI 写契约与安全审计，收益低。查询是公开非敏感数据，用只读 GET 即可。

### Alternatives considered

- **新增 `POST /api/evidence/import` 在线导入接口**：写鉴权与误写风险大，前端或外部调用方可向证据库灌演示数据。**否决**。
- **CSV 导入**：`summary` 与出处说明含标点换行转义较繁琐，JSON 更直接；CSV 留给 006 大批量结构化名录更合适。**否决**（不阻碍未来扩展 CSV 适配器转成同一 payload dict）。

---

## R4. 交叉验证：客观块与主观块分开算子状态，主状态按固定优先级汇总，引用全量保留

### Decision

对单组 `(city, name, dimension)` 的记录按 `evidence_type` 分成客观组 `O`、主观组 `S`。每组子状态 `compute_block(records, kind)` 规则：
1. 组内记录数为 0 → `status="empty"`，`distinct_values=0`，`distinct_sources=0`。
2. 组内不同 `value` 数 ≥ 2：
   - `kind="objective"` → `status="conflicting"`（客观事实冲突）；
   - `kind="subjective"` → `status="divergent_opinion"`（主观观点分歧）。
3. 组内不同 `value` 数 == 1 且不同 `source_name` 数 ≥ 2 → `status="consistent"`（来源一致；同一来源不同 URL 只算 1 个来源，防同一家刷屏冒充交叉验证）。
4. 其余（`value` 唯一且只有 1 个不同 `source_name`）→ `status="single_source"`。

维度主 `status` 汇总优先级（确定性）：
- `O` 与 `S` 都 `empty` → `empty`；
- `O.status == "conflicting"` → `conflicting`（客观冲突最优先显式提示）；
- `O` 非空（`O.status` 为 `consistent` 或 `single_source`）→ 主 `status = O.status`（主观块状态仍独立保留在 `subjective` 字段并在 UI 展示其标签）；
- `O` 为空（只有主观记录）→ `status = S.status`（即 `consistent`/`divergent_opinion`/`single_source`）。

同时计算 `demo_only = len(records) > 0 and all(r["is_demo"] for r in records)`；`citations` **始终包含组内全部记录**转换出的引用（不去重丢弃冲突方，不做 `top 1` 截断），按 `(evidence_time desc, source_name, id)` 稳定排序。

### Rationale

- 满足 spec FR-005 与 Edge Case「客观一致性只由客观证据比较」：客观一致但主观差评不冲突，主观好评很多也不能掩盖官方免费 vs 收费的冲突。
- 固定优先级写成 5 行纯函数，配合 `objective`/`subjective` 两个子块 JSON，前端既能显示主徽章，也能并排显示「客观口径：一致」「主观评价：观点分歧」双标签——信息不丢、规则可 100% 测。

### Alternatives considered

- **只返回一个合并 `value` 作为「最佳结论」**：违反「冲突不被静默二选一」原则。**否决**（不设 `winner`/`merged_value` 字段）。
- **主状态把主观分歧排在客观一致之前**：会把「门票客观一致、体验主观分歧」的维度标签标成观点分歧，误导用户以为票价不一致；主状态优先呈现客观事实状态更合理，主观分歧由子块徽章并列呈现。**否决**（并在 K4 明确说明 UI 双块都渲染）。
- **按 `source_url` 去重计来源数**：同一家网站发两篇稿就被算成「多源一致」，误导。**否决**，来源数按 `source_name` 去重（冲突判断仍看全部 `value`）。

---

## R5. 查询端点与前端展示：唯一只读 `GET /api/evidence` + 对话页侧栏自挂载面板（不改 `/api/chat` 与 `app.js`）

### Decision

- 新增薄 router `app/routers/evidence.py`：
  - `GET /api/evidence`，query 参数 `city?: str`、`name?: str`、`dimension?: str`、`limit?: int = 50`（`limit` 合法范围 `1..200`，非整数由 FastAPI 自动 422；`dimension` 若传但不在 `DIMENSIONS` 返回 `400`；`city`/`name` 若传了纯空白按未传处理或返回空——统一：strip 后空串视为 None，不报错）。
  - 返回 `{ok: true, filters: {city, name, dimension, limit}, total_groups: <过滤后总维度组数>, groups: [<前 limit 个 DimensionCrossCheck>...]}`。`groups` 排序：有冲突/分歧优先还是按 city/name/dimension？用确定性业务友好排序：按 `city, name, dimension` 字典序（稳定、测试可预期）。
  - 纯只读：不调用 LLM、不写库、不写 events、不动 `cities` 缓存。
- `app/main.py` additive：`from app.routers import ... evidence ...`（import 元组加一项）与 `include_router` 元组加 `evidence.router`。
- OpenAPI baseline：**仅 additive 增加 `/api/evidence`**（实现时用代码生成新路径 schema 片段插入 baseline JSON，或 `--update-baseline` 后核 `git diff` 只多 `/api/evidence`，其余字节/结构不动）；`test_openapi_contract.py` 不改断言。
- 前端：对话页右栏（`aside.side-pane`）在「已获知信息清单」块下方新增 `<div class="side-block evidence-block">`（固定容器 `id="source-evidence-panel"` 与内部挂载点）：
  - `web/chat.html`：`<link rel="stylesheet" href="/src/evidence.css">` + `<script type="module" src="/src/evidence.js"></script>`（在 `/src/app.js` 前）；
  - `app/templates/chat.html`：`<link rel="stylesheet" href="/static/evidence.css?v={{ ASSET_V }}">` + `<script src="/static/evidence.js?v={{ ASSET_V }}"></script>`（在 `/static/app.js` 前）；
  - JS 模块在浏览器环境自执行 `initSourceEvidencePanel(document)`（监听 DOMContentLoaded 或脚本在 body 末尾直接初始化），拉取 `/api/evidence?limit=50` 展示各对象/维度来源卡片；顶部一个简单文本筛选输入框（按城市或景点名本地过滤，纯前端，无需额外请求）；**不改 `web/src/app.js` 与 `app/static/app.js`**（面板独立工作，用户打开对话页即可查看证据与冲突，满足 FR-007/US2 与 FR-009「配套可查可看」；后续若要跟随当前行程自动定位可另加 hook，本期不绑 `app.js`）。

### Rationale

- 005 在对话页侧栏放清单已被 reviewer 与用户接受，同位置加一块「来源与交叉验证」最自然，且不新增第 8 个页面入口。
- 不改 `app.js` 意味着不碰对话主循环/005 清单/渲染函数（既有 backlog 提到的 `renderProfile` 转义问题也不会被我们触碰），写域冲突和回归风险最小。JS 自挂载 + 纯函数导出（`export function escapeHtml...`）使 `node --test` 可直接 import `web/src/evidence.js` 测纯函数而不触发 DOM。
- `GET /api/evidence` 只返回公开城市景点来源数据，无需用户归属过滤（不涉用户资产/会话），无匿名越权问题；同时路由不新增写方法，安全面最小。

### Alternatives considered

- **给 `/api/chat` 响应加 `evidence` 字段**：要改 `routers/chat.py`（004 冻结共享文件）与 `/api/chat` OpenAPI schema（005/004 明令不破坏），且模型回复时机与侧栏刷新耦合。**否决**。
- **给 `POST /api/recommend` 或行程 `stops` 加来源字段**：改 M3/M4 返回结构与基线，且 `POST /api/recommend` 无 session 概念；独立只读 GET 按 `(city,name)` 查更通用（对话页、推荐页、将来详情页都能调）。**否决**（本期保持推荐/行程 schema 字节不变）。
- **改 `app.js` 在每次聊天后调用 `panel.refreshFromChat(d)`**：需同时改 `web/src/app.js` 和 `app/static/app.js` 两份大文件，增加写域和 005 测试回归面；首版面板自带城市/名称过滤即可独立验收。**暂缓**（列入可选增强 backlog）。

---

## R6. 模型喂料：`_facts_block` 末尾 additive 追加真实证据来源文本，无证据时字节不变

### Decision

在 `app/services/evidence.py` 实现 `build_prompt_evidence_text(city: str, limit: int = 12) -> str`：
- 只查该 `city` 的证据记录；若表不存在、查询异常或 0 条记录 → 返回 `""`。
- 非空时输出文本块（中文）：
  - 首行标题：`【多源证据与来源（真实记录，仅供参考出处）】`
  - 按 `(name, dimension)` 分组取前 `limit` 组（优先含客观冲突或有记录较新的组？保持确定性：按 `name, dimension` 排序取前 `limit` 组），每组一行摘要：`{name} · {dimension_label}：{主状态中文标签}`，其下最多 3–5 条代表来源行（优先保留冲突双方：当组状态为 `conflicting`/`divergent_opinion` 时按 `value` 分组各取至少 1 条代表，保证 prompt 里冲突双方都在！），每条写 `- {value_label}（{summary}）— 来源：{source_name}，时间：{evidence_time}（{time_basis_label}），{客观|主观}，可信度：{高|中|低}` +（`is_demo` 时加 `【演示数据，非真实平台评价】`）。
  - 末尾附硬约束行：`来源约束：提到上述事实时只可引用上面列出的真实来源名；不得编造链接、日期或来源；不同来源不一致时请如实说明存在不同说法。`
- 修改 `app/services/agent_runtime.py` `BuiltinAgent._facts_block(self, question)`（仅这一个方法内）：
  ```python
  base = format_facts(facts)
  try:
      from app.services.evidence import build_prompt_evidence_text
      ev = build_prompt_evidence_text(self.region)
  except Exception:
      ev = ""
  return (base + "\n\n" + ev) if (base and ev) else (ev or base)
  ```
  保持原有 `try/except` 包裹 `fetch_facts/format_facts` 结构不变；当库中无证据时 `ev == ""` → 返回 `base` 与原先**完全字节一致**（保护 `test_agent_facts.py` 断言与 prompt token 基线）。

### Rationale

- `BuiltinAgent.answer`（`agent_runtime.py:150-164`）把 `_facts_block` 拼进 system 并附「只能用上面清单里的名字」硬约束；在 facts 块后面追加证据块且不破坏该字符串，能自然进入模型上下文，**不增加模型调用次数**（仍是轨道内一次模型调用），也**不改**本地主对话抽取/回复两次调用架构。
- 冲突双方代表都放进 prompt，模型更容易在回答里自然说出「有来源说免费、也有来源说收费」；即使模型漏说，侧栏面板（R5）仍完整展示双方来源。
- 返回空串时不影响任何现有单测（`test_agent_facts.py` 只往 `attractions` 插数据，`evidence_records` 为空）。

### Alternatives considered

- **改 `agent_facts.py::format_facts` 直接改名录行**：影响 `test_agent_facts.py` 精确格式断言，且把「官方名录」与「多源观点」混进同一个「只能用的清单」容易混淆。**否决**，独立段落更清晰。
- **对话主流程（`orchestrator.py`）新增一次证据抽取工具调用**：动 004/005 核心编排与两次模型调用不变量，工具白名单要改，回归面大。**否决**（本期通过内置地区助手 `_facts_block` 与侧栏只读面板覆盖「回答引用来源可查」场景；本地普通闲聊不强行改主链）。

---

## 未决项处置

无 `NEEDS CLARIFICATION` 遗留。字段名、表列、错误码与交叉验证 JSON 结构以 [data-model.md](./data-model.md) 与 [contracts/evidence-contracts.md](./contracts/evidence-contracts.md) 为唯一权威。
