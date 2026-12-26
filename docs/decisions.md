# docs/decisions.md — 决策记录

> 记录**难逆、反直觉、或容易被重新质疑**的技术决策。
> 每条只写三样：决策是什么 / 为什么 / 被否掉的替代方案。
>
> 不记：库的选型细节、函数命名、一次性调试方案——这些改起来没成本，记了是噪音。
> 已经写进代码注释或文档正文的，这里只在「被否方案」一栏补一句，不复述正文。

---

## D-001 不做前后端分离

**决策**：FastAPI + Jinja2 服务端渲染 + 原生 JS，单进程单服务部署，无构建链。

**为什么**：这是课程作业规模的产品，加一层前端构建会把「clone 下来就能跑」变成「先 npm install 再 build」。地图用 Leaflet 直接引 CDN 即可，不需要打包器。

**被否**：评估过 Chainlit（AI 应用框架），放弃原因是它的地图组件要自己写，且依赖重（50+ opentelemetry 传递依赖）。也考虑过 React/Vue SPA，放弃原因是现值不值得——没有一个前端需求强到需要构建链。

> **已被 D-009 修订**（2026-12-03）：前端独立成 `web/`，引入 Vite 构建。原决策的前提是「只有一个人/一个 agent 顺序开发」，该前提已变。

---

## D-009 前端拆出 web/ 目录，引入 Vite（MPA）

**决策**：前端源码独立到 `web/`，用 Vite 构建成静态产物（多页应用，一个 HTML 一个入口，URL 结构不变）。后端在 `web/dist` 存在时托管产物，不存在时回落 Jinja2 模板。

**为什么**：目的是**前后端由不同的人/agent 并行开发**，需要工作区不重叠。同时接口已经先解耦了——44 个端点齐备、前端早已全走 `fetch`、模板几乎不注入业务数据，只剩「页面壳由谁托管」。另外 `tests/test_openapi_contract.py` 把接口契约钉住，前端可放心依赖。

**被否**：
- 继续单目录混开发——两条线改同一批文件，`git status` 必然重叠
- 拆成两个独立部署域名——要改 cookie `sameSite`、加 CORS、重跑越权测试，收益不抵
- 保持 Jinja2 不引入构建链——但要并行开发就必须让前端有独立的开发服务器与热更新

**关键约束**：生产仍是**单进程同源**（FastAPI 托管 dist），cookie 不用改、无 CORS。开发期 vite 代理 `/api` → 8100。

**前端可插拔**（2026-12-03 补）：构建产物目录由 `WTT_FRONTEND_DIST` 指定（默认 `web/dist`，相对路径按 BASE_DIR 解析）。换前端 = 换个目录 + 设环境变量，后端代码零改动。文件名契约（7 个入口）由 `tests/test_frontend_contract.py` 守着——缺一个就报错，不允许静默回落到 Jinja2 模板造成新旧混用。实测：8101 设环境变量指向替代目录返回替代页面，8100 同时跑原前端不受影响。

---

## D-002 抽取与回复拆成两次独立 LLM 调用

**决策**：每轮对话调两次模型——第一次只给用户原话做画像抽取，第二次带完整历史生成回复。

**为什么**：实测发现，带 assistant 历史做抽取时，模型会「续写对话」而不是抽字段，`response_format` 也救不了。合并成一次调用看起来省一半 token，实际会让抽取质量崩掉。

**被否**：一次调用同时输出 `{抽取字段, 回复文本}`。省一次往返，但抽取准确率断崖下降。

---

## D-003 行程排序不交给 LLM，只交给算法

**决策**：距离聚类 → 簇内 TSP（最近邻 + 2-opt）→ 区域收敛 → 时间预算剪枝，全部是确定性代码。LLM 只负责把结果叙述成自然语言。

**为什么**：排序需要**可复算、稳定**——同样的输入必须给同样的行程，否则用户点两次得到两个结果，信任立刻崩。模型擅长表达，不擅长保证一致性。

**被否**：让 LLM 直接输出行程顺序。看起来省事，但每次结果不同、无法测试、无法解释为什么这么排。

---

## D-004 双轨智能体统一成 `region + 可调用` 抽象

**决策**：平台自建智能体（填 prompt 调 GLM）和外部注册智能体（填 endpoint 转发 HTTP）在代码层是**同一个东西**——都实现 `RegionAgent`（region + answer()）。主流程只认这个抽象。

**为什么**：如果主流程分别处理两种智能体，每加一个合作机构就要改主流程。统一抽象后，接入新机构 = 注册一条数据，代码零改动。同时把 Coze 的 12 个容器从「必选项」降为「进阶用户自选」——平台不打包对方运行时。

**被否**：全用 Coze（部署重、依赖外部平台）；或自建可视化编排（成本高，课程作业不值得）。

---

## D-005 wtt_core 只抽无依赖纯逻辑，不搬整个 app

**决策**：`wtt_core/` 只放符合三条判据的符号——纯计算、被两个以上项目使用、不依赖 `app.*`。目前只有 `profile`（常量/占位词清洗）和 `auth`（密码哈希）。

**为什么**：子项目原本直接 import 父项目私有符号（如 `_PLACEHOLDER_VALUES`），父项目一改实现子项目静默坏。但把整个 `app/` 抽成包会让所有业务代码都变成「共享库」，反而失去边界。

**被否**：把所有共享代码搬进 `wtt_core`（等于没有边界）；或让子项目各自复制一份（两份会漂移）。

---

## D-006 密钥与用户数据边界靠服务端硬拦，不靠 prompt

**决策**：
- 服务端校验 `tool_calls` 白名单（模型不能自己想调什么就调什么）
- 数据边界服务端拦截（模型声称「我有上海数据」时直接拒，不给它编的机会）
- 匿名会话不落库、不存对话原文（`events.user_id` 用 `NOT NULL` 从结构上挡住）

**为什么**：实测模型会无视 prompt 里的「不要调用」「不要推测」，小模型尤其严重。**prompt 是建议，代码才是约束。**

**被否**：只靠 prompt 声明边界。实测无效——模型会声称有数据并静默给出错误城市的行程。

---

## D-008 实验目录是过程档案，转正靠提取而非搬迁

**决策**：`experiments/ux-refactor/` 这类实验目录留在原地不动。试验成功后，把验证过的逻辑**提取进 `app/`**，实验目录作为过程档案保留。

**为什么**：曾尝试把 `spike_sse_stream/` 移进 `experiments/`，发现它 import 写死（`from spike_sse_stream.xxx`、`uvicorn spike_sse_stream.app`），移走即断，要改十几处引用。这暴露了本质——**搬目录不是转正**，提取增量才是。

**被否**：把实验目录整体升格为生产目录。会带来大量路径修正，且实验代码与生产代码的职责本就不同。

---

## D-010 城市官方数据包标准与离线统一导入

**决策**：接新城市统一采用仓库内静态数据包目录 `data/city-packs/<slug>/`（`manifest.json` + `attractions.csv`/`transport.csv`/`crowd_index.csv`），manifest 固定 `schema_version="1.0"` 与规范城市名（不带「市」后缀），每个数据集要么声明 `{file, source, retrieved_at}`（`retrieved_at` 不得用导入日冒充，推断依据写 `notes`），要么显式声明 `{missing: true, reason}`。提供纯文件级零 DB/网络/LLM 的 `validate_pack` 与单事务原子 upsert 的 `import_pack`（按 `(名称, 城市)` 关联三表、未提供坐标与空单元格保留原值、失败整体回滚、幂等、成功后 `cities.invalidate()`），只通过离线服务函数与 CLI（`python -m app.scripts.import_city_pack`，支持 `--check-only`）接入，不新增 HTTP 路由，不改 `/api/chat`、OpenAPI baseline 与 7 个前端入口。城市注册表继续从 `attractions.city` 派生，`resolve_city` 顺序为城市名完全匹配 → 城市名包含 → 区名（唯一城市才返回，多城同名区/同名简称歧义返回 `None`）→ 别名。规范全文见 `docs/design/DESIGN-city-data-pack.md`。

**为什么**：此前接城市靠零散专用脚本（如 `import_chengdu.py`），来源/时间/缺失原因散落在脚本注释里，无统一机器校验，坏数据容易半截写库；多城同名行政区按列表首命中解析会静默串城。目录 + manifest + CSV 对齐既有三表 schema 与仓库官方 CSV 现状，纯 stdlib 即可解析和 diff，无需新依赖、新表或新路由；把来源可追溯、缺失不编造、原子回滚、多城隔离做成确定性代码约束（而非文档约定），新增城市才能零业务代码改动接入。默认离线且绝不触碰真实 `data/wtt.db`，保证可复算与安全测试。

**被否**：
- 每城专用脚本：继续为每座城写一套 Python 导入脚本与手工约定——无统一校验、无来源/缺失元数据约束，重复造轮子且质量不可控（旧脚本保留不删，新接入统一走数据包）。
- 在线管理 HTTP 端点：新增 `POST /api/admin/city-packs/import` 之类的在线导入接口——导入是低频离线运维动作，在线化会带来 `ADMIN_TOKEN` 鉴权、限流、越权测试面与 OpenAPI baseline 变更，收益不抵成本。
- 宽松城市名「市」后缀归一：校验/导入时自动把「成都市」去「市」或模糊匹配——属于隐式魔法，会掩盖真实城市错配；改由数据包制作者在生成时显式规范 `city` 与 `manifest.city`，行级不一致直接报 `city_mismatch`。
- 区名歧义保持首命中：`resolve_city` 区名分支继续返回景区数排序后第一个命中城市——多城同名区（如两城都有「朝阳区」）会串到别的城市；改为唯一城市才返回、多城歧义返回 `None`，由用户显式给出城市名。

---

## D-011 多源证据采用编码值判一致、只读查询与侧栏展示

**决策**：多源证据（G2 #2）以受控编码 `value`（按 5 个 `dimension` 限定值域）判定一致/冲突、自由文本 `summary` 仅作展示；客观块与主观块分开计算子状态（`conflicting` 与 `divergent_opinion` 分开），主状态按「双空 `empty` → 客观 `conflicting` → 客观非空取其状态 → 否则取主观状态」4 步优先级汇总，来源数按 `source_name` 去重，`citations` 全量保留且不设 `winner`/`merged_value`。证据落单表 `evidence_records`（17 列，唯一键 `(city,name,dimension,source_name,source_url,source_ref)`），只走离线 JSON + CLI（`--check-only`）经 `SAVEPOINT evidence_batch` 单事务 upsert，不写 `attractions`、不调 `cities.invalidate()`；查询只新增只读 `GET /api/evidence`（OpenAPI baseline 仅 additive 加这一条），对话页侧栏用独立自挂载的 `source-evidence-panel` 面板展示，模型喂料在 `BuiltinAgent._facts_block` 末尾拼接 `build_prompt_evidence_text`（无证据时字节不变）。规范全文见 `docs/design/DESIGN-source-evidence.md`。

**为什么**：自由文本判等会把「免费」「免门票」误判为冲突，而用 LLM 判语义又破坏确定性与离线零模型边界；受控编码值使交叉验证 100% 可单测、结果可复算。主客观混判会把「门票一致但体验差评」误报成事实冲突，拆子块 + 固定优先级既保住客观冲突优先级又不丢主观分歧。证据导入是低频数据治理动作，离线单表 SAVEPOINT 导入零鉴权/CSRF 负担、不污染官方景区表与城市边界；只读 GET + 独立侧栏面板不碰 `/api/chat` 9 字段、`app.js` 与 7 入口契约，`_facts_block` 空证据字节不变保护既有 facts 断言与 prompt 基线。

**被否**：
- 自由文本判冲突：直接拿 `summary` 中文文本或 LLM 语义判等判冲突——同义表述被误判为冲突、结果不可复算、引入 LLM 调用与离线测试不确定性。
- 改 `/api/chat` 塞证据字段：在 `/api/chat` 响应里加 `evidence` 字段——破坏 004/005 冻结的 `/api/chat` 契约与 OpenAPI baseline，迫使改 `routers/chat.py` 与 `app.js` 主循环，回归面大。
- 在线 HTTP 导入写端点：新增 `POST /api/evidence/import` 等在线导入接口——低频治理动作却要承担写鉴权、限流、CSRF 与演示数据被在线灌库的安全风险，收益不抵成本。
- 主客观混判冲突：把客观证据与主观评价放进同一池子判冲突、或只返回一个合并 `winner` 值——会把「票价客观一致、体验主观分歧」误标为事实冲突，或把客观冲突静默二选一、抹掉冲突方来源。

---

## D-012 在线来源走正规搜索 API 服务端代调、确定性规则判结论、对话工具四道闸

**决策**：008「在线多源搜索与真实来源接入」由服务端经可替换适配器（默认 `TavilyProvider`，`POST {TAVILY_BASE_URL}/search`，`search_depth="basic"`、不取 `answer`/`raw_content`）按需调用正规搜索 API，结果规范化为固定 9 键 `OnlineCitation`（`title`/`url`/`snippet`/`site_name`/`published_date`/`retrieved_at`/`credibility`/`credibility_reason`/`rule_matches`），按去 fragment 的 URL 去重、最多 `max_results` 条；可信度按域名/AI 标识/低质站点表确定性分级（`gov` 域名→`high`、AI 标识或 `bk.taobao.com`→`low`、其余 `medium`，四理由标签公开可解释），客观结论只由两条确定性正则规则产出（`ticket_free` 的 FREE_RE/PAID_RE 歧义不判、`level` 唯一 1A–5A），不用 LLM。查询结果走进程内短 TTL 缓存（键 `(query.strip(), max_results)`、默认 21600 秒、`refresh=1` 强制刷新、失败不缓存），响应固定 7 键 `ok/query/from_cache/retrieved_at/expires_at/citations/degraded`，降级固定 5 码 `not_configured/timeout/rate_limited/upstream_error/invalid_response` 与固定中文短句（无上游原文、无 Key），上游重试 ≤1 次；未配置 `TAVILY_API_KEY` 时零网络调用且不阻塞启动。HTTP 只新增两条：`GET /api/evidence/search`（参数手动校验 400、限流 429、成功与降级都 200）与 `POST /api/evidence/online-import`（服务端只采信 6 个输入键并重算可信度/规则、返回 7 键结果 `count == inserted+updated+unchanged` 与 `skipped_unmatched`），在线来源以 `source_kind="web"`（`SOURCE_KINDS` 新增「在线检索」）、`is_demo=false`、`evidence_type="objective"`、`time_basis` 取 `published`/`collected` 复用 007 `evidence_records` 并按 URL 幂等。对话助手 `web_search` 工具只在 Key 非空时给模型，经服务端 G1–G7 闸门（可用性、时效意图关键词表、query ≤200、每轮 1 次、`blocked` 过滤、每会话 3 次/每用户每日 20 次、缓存优先），**不新增第三次模型调用**，`/api/chat` 9 字段不变，`tool_calls` 项为 `{"name":"web_search","args":{"query":...}}`，前端经 `wtt:chat-result` 事件联动面板（`app.js` 仅 1 行）。前端联网区双路径 `evidence.js/css`，导出 `credibilityLabel/renderOnlineCitation/renderOnlineResults/extractChatSearchQuery`，全部转义 + `safeUrl` + `rel="noopener noreferrer"`。规范全文见 `docs/design/DESIGN-source-search.md`。

**为什么**：实时性只能来自正规搜索 API——实测后端直连携程 302 到验证页、小红书可读但不稳定，而搜索 API 自带的摘要已含票价/预约/点评信息；服务端代调让 Key 不进浏览器，并可统一做缓存、限流、重试、降级与脱敏。可信度与结论规则必须确定性、可解释、可复算：域名/AI 标识是公开可见特征，歧义不判是防止把规则误抽变成 007 的假冲突；只让能明确判定的客观结论入库，未命中规则只展示不入库，避免脏证据污染交叉验证。内存 6h 缓存 + 失败不缓存既省配额又不把一次故障放大成 TTL 内的持续错误，不落 DB/文件避免「陈旧快照」回潮。对话侧四道闸由代码做（宪法 II：prompt 是建议、代码才是约束），模型乱调也烧不到配额；不加第三次模型调用保住 004/005「两次独立模型调用」不变量与既有调用计数测试，用「服务端执行 + 面板展示真实来源 + 兜底话术」在零额外模型成本下闭环；`app.js` 仅 1 行事件派发让 007 的 `app.js` 不含 `source-evidence-panel` 契约测试继续成立。未配置 Key 时优雅降级而不阻塞启动，保证 CI 与无 Key 环境全绿。

**被否**：
- 静态快照会腐烂：把搜索结果做成离线快照/定时全量抓取预热——快照随时间失效，完全丧失搜索的意义，且滑向「陈旧快照冒充实时结果」。
- 后端硬抓平台页：后端 `httpx` 直抓携程/小红书等平台页取正文——实测 302 验证页、稳定性差，绕过反爬合规风险高，且违反「不抓整页全文/不绕过验证页」边界；只用搜索 API 摘要。
- 前端直连暴露 Key：浏览器直接调 Tavily——Key 暴露在前端、无法服务端缓存/限流/脱敏，也绕开预算闸门。
- 加第三次 LLM 调用合成回答：把搜索结果塞回 prompt 再生成一次回复——破坏「抽取 + 回复」两次调用不变量、冲击既有调用计数与引导/模拟回归、增加延迟与费用。
- LLM 判摘要结论：用 LLM 从摘要抽 `dimension`/`value` 或判冲突——增加模型成本与不确定性、不可复算、违背「默认不新增 LLM 调用」；改为确定性正则 + 歧义不判。

---

## D-013 信源反馈按主体隔离 + 匿名内存 TTL + 有界衰减权重 + 冲突覆盖防茧房

**决策**：009「信源反馈与优先级学习（防茧房）」的偏好权重严格按**反馈主体隔离**（登录取服务端 `current_user_optional` 的 `user["id"]`、内部键 `user:<id>`，忽略 body `user_id`；匿名取 `X-Feedback-Anon-Id` 头、正则 `^[A-Za-z0-9_-]{8,64}$`、内部键 `anon:<id>`），**不存在全站共享权重**。存储分层：登录落新表 `source_feedback`（10 列，DDL 与 `data-model.md` §2.3 一致，`UNIQUE(user_id, source_key, dimension)`，SQL 强制 `WHERE user_id=?`）；匿名只存进程内存 `_ANON_STORE` + `threading.Lock` + 24h 滑动 TTL（默认 86400s，重启清空，绝不落 SQLite，遵守宪法 III）。反馈采用三态设值幂等 `up/down/clear`（`dimension` 默认 `"*"`、显式 `""` 非法；原因限 5 个白名单 code `accurate`/`helpful`/`spammy`/`outdated`/`unreliable` 或空串；同 `(value, reason, dimension)` 重复提交不刷新 `updated_at` 防刷衰减时钟；`clear` 删行并幂等返回 `cleared=true, item.value="clear", weight=1.0, updated_at=""`）。权重由公开确定性纯函数 `compute_weight` 计算：半衰期衰减 `0.5**(age/half_life)` + 线性有界截断 `clamp(1.0 + step*net, min_w, max_w)`（默认 0.6/1.8/0.1/30 天，无匹配行精确中性 1.0，`dimension="*"` 只算全局一次）。优先级应用走显式参数与独立预览接口：`build_prompt_evidence_text(city, limit=12, weights=None)` 以 `evidence_id` 为键，全 1.0 中性短路委托原 `_select_prompt_citations` 保证无反馈逐字不变；冲突/多值组优先覆盖不同结论值（≤4 个值 100% 覆盖）+ 剩余名额补未出现 `source_kind` 探索保底，单值组第 2 个优先不同 `source_kind`；展示排序 `priority_citations` 全量保留只重排并附 `preference_weight`/`preference_label`，公开 `credibility` 与交叉验证统计/状态不动。HTTP 仅新增 3 个 path key（`/api/evidence/feedback` GET+POST、`/api/evidence/feedback/reset` POST、`/api/evidence/priorities` GET，共 4 个操作；POST 用 `request: Request` 手动解析 JSON 保证 400 而非 422，写限流匿名 20/分、登录 60/分超限 429 且零写库）；前端双路径 `evidence.js` 导出 6 个纯函数（`sourceKeyFromCitation`、`sortCitationsByWeight`、`preferenceLabel`、`timeBasisLabel`、`onlineTimeLabel`、`renderFeedbackControls`），`renderCitation`/`renderDimensionGroup` 可选第二参数省略时逐字不变，匿名 ID 存 localStorage `wtt_feedback_anon_id`，事件委托挂 `#source-evidence-panel` 不改 `app.js`。时间口径严格区分「发布时间/采集整理时间/生效时间/检索时间」（`onlineTimeLabel` 无 `published_date` 时标「检索时间」）。规范全文见 `docs/design/DESIGN-source-feedback.md`。

**为什么**：全站共享权重会被单用户刷赞带偏所有人和模型参考，主体级隔离让「伪造匿名 ID」只能改自己的视图，从结构上消除跨用户操纵；宪法 III 明文要求匿名会话/数据只存进程内存并遵守 TTL、不落库，匿名内存 24h 滑动 TTL 零豁免成本即可合规提供匿名反馈体验。三态设值而非 toggle/流水累加消除前后端状态不同步与重复刷票；同值重复提交不刷新 `updated_at` 堵住「连点刷新半衰期时钟」漏洞；指数半衰期（30/60 天精确 50%/25% 衰减）配线性 clamp 到 `[0.6, 1.8]` 既让偏好随时间自然淡化、又永不归零或无限放大，公式透明可解释。模型代表「冲突结论优先覆盖 + 异 `source_kind` 探索保底 + 全量引用只重排不删」保证用户给一方点赞也挤不掉反对结论或小众来源类型，公开 `credibility` 与个人偏好标签分离，防茧房硬约束不被权重突破。`weights=None`/全 1.0 短路 + 可选第二参数省略逐字不变 + 独立 `/api/evidence/priorities` 预览，让 007/008 默认契约、`agent_runtime.py` 与 `/api/chat` 零回归；时间口径准确标注避免 008 basic 搜索缺 `published_date` 回退采集时间后被误读为发布时间。

**被否**：
- 全站共享权重：做全站聚合/平均信源权重（或按 IP 聚合匿名反馈）——1 个用户或脚本刷赞即可带偏全部用户的展示排序与模型参考，NAT 下按 IP 还会互相污染并涉隐私追踪，违背「我的反馈只影响我自己」与防操纵初衷。
- 匿名落 SQLite（违反宪法 III）：把匿名访客反馈也写进 SQLite 表跨重启持久化——与宪法 III「匿名会话 MUST 只保存在进程内存并遵守 TTL，不落库、不跨重启保留」字面冲突，需 Complexity Tracking 豁免且隐私收益不匹配；改采进程内存 `_ANON_STORE` + 锁 + 24h 滑动 TTL。
- 历史流水累加积分：只追加点赞/点踩事件流水按历史次数累加积分（或同值重复提交也刷新时间）——可被反复点击无限刷高权重、改判解释困难；改为每 `(主体, source_key, dimension)` 至多 1 条当前态记录、设值幂等且同值不改 `updated_at`。
- 改 `/api/evidence` 默认响应或 `agent_runtime.py`：直接在 `GET /api/evidence` 默认响应里替换/删减排好序的引用，或改 `agent_runtime.py` / `routers/chat.py` / `orchestrator.py` 把个性化权重塞进 `/api/chat` 默认 prompt——破坏 007 默认接口断言、冲击机构智能体 prompt 基线与 `/api/chat` 9 字段/两次模型调用不变量；改为 `weights` 可选参数中性短路 + 独立 `priority_citations`/`prompt_text` 预览接口。
- 黑箱 ML 学习权重：引入机器学习/协同过滤模型或调 LLM 从反馈文本学习权重——不可解释、不可复算、违背默认零 LLM 调用与「不做不可解释的纯黑箱权重自学习」原则，规则参数无法公开核查。
- 查询词改写凑规则命中率：为提升客观规则命中率在 009 顺手做查询词改写/多 query 扩展——改变搜索召回语义、放大 Tavily 配额消耗，混淆「偏好权重」与「搜索召回」两个独立问题；明确列为非目标留待后续独立评估。

---

## D-014 长期记忆采用候选确认制 + 四字段有界值域 + 按主体独立建表

**决策**：010「长期记忆」只沉淀用户跨会话稳定偏好，采用**候选确认制**：从会话画像只读提取 `pace`（节奏偏好）/`companions`（常用同伴）/`interests`（兴趣点）/`avoid`（避免项）4 个字段的候选，经用户显式「记住」（confirm）后才写入长期记忆表，「不用了」（reject）仅置候选为 rejected 且同值不复活、绝不动已有记忆。值域有界：`pace` 限 `紧凑/适中/松散`、`companions` 限 `独自/情侣/父母/朋友/带娃`（非枚举标量提取时跳过不猜、确认/编辑时 400），`interests`/`avoid` 为 1–30 项、每项 1–60 字去重保序的字符串列表；敏感词表 `SENSITIVE_KEYWORDS` 做「候选提取跳过 + 确认/编辑写入 400」双闸保护。存储按登录主体隔离独立建表（候选表 9 列 / 记忆表 8 列（Memory 接口输出 9 键））：`memory_candidates`（`UNIQUE(user_id, session_id, field)`）与 `long_term_memories`（`UNIQUE(user_id, field)`），所有 SQL 强制 `user_id=?`；来源证据只截取 `role=="user"` 消息匹配位置前 10 字起 ≤60 字片段。HTTP 走独立 `app/routers/memories.py`（前缀 `/api/memories`，7 个操作占 4 个 OpenAPI path key，写限流 `MEMORY_RATE_USER_PER_MIN` 默认 60/分，POST/PUT 手动解析 JSON 返回 400 而非 422），前端只维护 `web/` 一套：独立 `web/src/memory-panel.js`（ESM，导出 6 个纯函数）与 `web/src/memory-panel.css` 在 `web/me.html` 加第 5 个 tab，`me.js` 零改动、7 入口不变；原 ESM/IIFE 双路径与两份 `me.html` 挂载属历史决策文字，已按 N2 甲回退/删除（`app/static/memory-panel.*` 已删除、`app/templates/me.html` 回退基线版本）。规范全文见 `docs/design/DESIGN-long-term-memory.md`。

**N2 甲对齐补记（2026-12-26）**：与 004–009 一致，010 前端只维护 `web/` Vite 一套；回落目录已回退/删除，不再维护第二套前端实现与静态契约断言。

**为什么**：会话画像属于「这一次旅行」，长期记忆属于「这个人跨会话的稳定偏好」，候选确认制把「AI 推断」与「用户认可的事实」隔开，符合 FR「不把推断/模糊值当事实」与用户掌控感；四字段与枚举/有界值域保证记忆跨会话可精确比较（同值去重、异值 `kind="update"` 提示更新、确认前不覆盖），非枚举跳过不造近义词垃圾。敏感双闸与 ≤60 字证据片段在最小化隐私暴露的同时可解释「哪句话让系统以为你偏好这个」，且明确子串词表不放宽泛单字防误伤「古建筑/博物馆」类兴趣。按 `user_id` 独立建表 + 三态幂等（重复 confirm 同值不改 `updated_at`、rejected 同值不复活）保证重启后拒绝记录仍在、状态可追溯；独立路由与独立面板脚本保护 `/api/chat` 9 字段、两次模型调用、旅游回忆 `/api/me/memories`、`me.js` 与 7 入口契约零回归，OpenAPI baseline 仅 additive +4 path 且 `components` 不变。

**被否**（6 项）：
- 自动写入 `sessions.profile` / 自动写入长期记忆（免确认直接落库）：从对话抽取后直接覆盖记忆或画像——推断错误与一次性偏好会被当成事实永久保存，用户失去掌控与纠错入口；必须经候选显式 confirm。
- 一次性参数全纳入：把 `destination`/`origin`/`hours`/`primary`/`secondary`/`must_see` 等本次旅行动机与参数一并纳入长期记忆——这次去成都、下次去海边属正常变化，混进长期记忆会污染跨会话稳定性；只保留 4 个稳定偏好字段。
- 自由文本标量强行映射枚举：允许 `pace="慢"`、`companions="和爸妈一起"` 自由文本入库，或用模糊规则/词表硬映射成枚举——近义词并存导致同值比较与「更新偏好」判定失真、硬猜映射造词违背原意；非枚举提取时跳过、写入时 400。
- localStorage 存长期记忆：把长期记忆只存在浏览器 `localStorage`（或匿名/本地缓存持久化）——换设备/换浏览器/清缓存即丢失、无法按登录主体跨会话同步，且匿名落库/本地持久化边界混乱；只存服务端两张表并按 `user_id` 隔离。
- LLM 抽取候选：调 LLM 从对话历史抽取长期记忆候选或判敏感/判更新——引入额外模型调用与费用、输出不可复算、违背默认 100% 离线与零 LLM 契约，且敏感判断不可靠；改从已抽取画像确定性筛选 + 固定敏感词子串双闸。
- 回写会话画像：确认或编辑长期记忆时顺手回写 `sessions.profile`——混淆「这一次会话历史画像」与「跨会话长期记忆」边界，破坏 005 known-info/会话纠正语义与「记忆操作前后 `sessions.profile` 文本不变」断言；`sessions` 只经 `load_session_for_actor` 只读加载。
