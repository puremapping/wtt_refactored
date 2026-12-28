# 开发者模块写者矩阵与契约清单

> **用途**：并行开发与任务派发的唯一基线文档——先看「谁改哪里」（写者矩阵）与「改的时候不能破什么」（契约/不变量），再按模块卡认领范围。
> **阅读顺序**：核验基线 → 依赖图 → 9 张模块卡 → 写者矩阵 → 契约清单 → 不变量清单 → 三条轻量导航 → 口径冲突 → 变更场景速查 → 证据索引。
> **本次写域声明**：只新增本文件并更新 `docs/README.md` 设计文档索引；不修改业务代码、接口契约基线、数据库 schema 或既有测试断言；默认离线验证，不调用真实外部付费服务。

---

## 1. 核验基线与证据分级

| 项 | 值 |
|---|---|
| 核验日期 | 2026-12-24 |
| 代码基线 | 主分支提交 `e255037`（`ci: add verify workflow (pytest + node tests) on PR`）+ 本分支 002 提交 `1e773cc`（`fix: harden core quality paths and tests (002)`） |
| 离线回归快照 | `.venv/Scripts/python.exe -m pytest tests/ products/miniapp/mvp/tests/ -o addopts="" -q` → **573 passed**（基线 318 + 002 新增 255；72.77s） |
| 前端/契约快照 | `node --test web/tests/walks.test.js` → 4 pass；`cd web && pnpm build` → 成功；`pytest tests/test_openapi_contract.py tests/test_frontend_contract.py` → 8 passed |
| 仓库真实库 | `Test-Path data/wtt.db` → **False**（公开仓库不含 `data/wtt.db`；服务首次启动建空库） |

> 上述测试数量只是 **2026-12-24 核验快照**，不是永久保证；以实际命令输出为准。证据：`specs/002-core-quality-hardening/baseline-evidence.md`、`specs/002-core-quality-hardening/polish-evidence.md`（T032–T034）。

### 1.1 证据分级

| 级别 | 判定口径 | 本仓库示例 |
|---|---|---|
| 已落地 | 有生产代码 + 离线测试/证据可复核 | 动机对话与画像、推荐、行程编排、叙述安全降级、双轨智能体、用户系统、社区与看板、小程序 MVP、002 六项加固 |
| 正在推进 | 规格/计划或部分实现，未收口 | 推荐质量深化（身份稀缺性、在线评分、时间窗）、平台对接景点讲解小程序、交互体验重构调研 |
| 实验 / 未实测 | 实验目录或未跑通协议，不得当生产能力 | `experiments/ux-refactor/`、`experiments/genui-probe/`、`spike_sse_stream/`、`web-classic/`（过程档案，2026-12-28 起暂时归档、不参与活跃开发）；Coze 协议（`agent_protocols.py` 标「未验证」）；SSE 流式仅实验 |
| 明确未做 / 已知限制 | 设计边界或已知缺口 | 多日行程、高德路径规划/真实距离、天气接入、密码重置、微信一键登录 R2、支付/票务、Coze 运行时打包、叙述无后缀幻觉漏检 |

### 1.2 002 已完成的质量加固（均已落地，勿回退）

| 加固项 | 模块 | 落地事实 | 证据 |
|---|---|---|---|
| 测试默认库隔离 | F0 | `tests/conftest.py` 新增 autouse `_isolated_default_db`，任何测试默认 `DB_PATH` 指向 `tmp_path/autouse.db`，不再创建仓库 `data/wtt.db` | `tests/conftest.py`、`baseline-evidence.md` T001、`polish-evidence.md` T034 |
| 叙述防幻觉安全降级 | M4 | `_verify_narrative` 对候选片段剥离真实站名后再判残留后缀（修复上下文粘连漏报）；`narrate` 首次失败最多重试 1 次，仍失败返回确定性 `_safe_narrative`，总模型调用 ≤2 | `app/services/narrative.py`、`tests/test_narrative_guard.py`（21 项）、`quality-hardening-contracts.md` C1 |
| 推荐边界归一化 | M3 | `intensity` 归一 1..5、`city` 空白视为不限、未知城市返回空不跨城、非法 `top_k` 返回空；排序键显式稳定、`score_breakdown` 与 `score` 误差 <1e-3、每条至少 1 条理由 | `app/services/recommend.py`、`tests/test_recommend_hardening.py`（36 项）、C2 |
| 外部智能体安全加固 | M5 | 地址仅 `http/https` 且 hostname 非空（创建/更新 400、发布准入拦截、运行期不调用 opener）；响应上限 1 MiB 不解析不透传；`auth` 不回传前端且从降级原因脱敏；HTTP 错误正文截 200 字符后脱敏 | `app/services/agent_runtime.py`、`agents.py`、`tests/test_external_agent_hardening.py`（116 项）、C3 |
| 分析看板脏 JSON 健壮性 | M7 | `motivation_dist`/`modification_stats` 用 `json_valid(...)` 过滤畸形 JSON；`days` 统一归一 1..3650（非法/非正回落 30）；空库不抛异常、零分母比率返回 0 | `app/services/analytics.py`、`tests/test_analytics_robustness.py`（60 项）、C4 |
| 下游上下文列表规范化与边界净化 | M8 | `normalize_profile` 处理单字符串/列表/元组、去占位词与去重、不拆字；`sanitize_context_text` 折叠控制字符/换行、替换伪边界、单值 ≤200 字符；`/api/context` 导出前规范化并结构性移除 `summary` | `products/miniapp/mvp/platform/prompt_injection.py`、`server.py`、`products/miniapp/mvp/tests/test_context_hardening.py`（22 项）、C5 |

**生命周期边界**：`experiments/`、`spike_sse_stream/`、`web-classic/` 是实验/过程档案（`web-classic/` 2026-12-28 起暂时归档、不参与活跃开发与 CI），不属生产写域；`products/miniapp/` 是长期下游产品，只消费 `wtt_core` 与公开契约，不 import `app.*` 私有符号（`CONTRIBUTING.md` §一–二、`docs/decisions.md` D-008）。

---

## 2. 模块依赖关系图

```text
                         ┌──────────────────────────────────────┐
                         │ F0 平台基座与契约守门                  │
                         │ main / core / deps / pages / llm.py   │
                         │ conftest / OpenAPI 基线 / wtt_core 准入 │
                         └───────────────┬──────────────────────┘
            装配·配置·DB·认证依赖·页面托管·测试隔离·模型客户端（全模块共用）
        ┌───────────────┬────────────────┼─────────────────┬────────────────┐
        ▼               ▼                ▼                 ▼                ▼
┌──────────────┐ ┌──────────────┐ ┌──────────────┐ ┌──────────────┐ ┌──────────────┐
│ M1 身份认证   │ │ M2 动机对话   │ │ M3 城市数据   │ │ M6 前端工作台 │ │ M7 发现社区   │
│ 与用户资产    │ │ 与画像        │ │ 与可解释推荐  │ │ (chat + 共享  │ │ 与行为分析    │
│ auth/me/     │ │ chat.py +    │ │ cities +     │ │  CSS)        │ │ posts +      │
│ history      │ │ conversation │ │ recommend    │ │ app.js       │ │ analytics    │
└──────┬───────┘ └──────┬───────┘ └──────┬───────┘ └──────▲───────┘ └──────▲───────┘
       │ uid/teams       │ profile/tool  │ 候选/城市解析    │ 页面与接口     │ 事件/帖子
       │                 │ calls         │                 │                │
       │          ┌──────▼───────────────▼─────────────────┴──────┐         │
       │          │ M4 行程编排、修改与叙述                         │─────────┘
       │          │ itinerary.py + itinerary/flow/narrative        │
       │          └──────────────────────┬─────────────────────────┘
       │                                 │ 地区问题（非本地行程意图）
       │          ┌──────────────────────▼─────────────────────────┐
       └─────────►│ M5 双轨地区智能体与机构开发台                   │◄──── M6 显示来源
                  │ agents.py + agent_runtime/protocols/facts +   │
                  │ conversation/routing.py + console 页面         │
                  └────────────────────────────────────────────────┘

M8 小程序与下游集成（长期下游）
  ├─ 依赖：wtt_core.profile（与 M2 共用，F0 准入）、wtt_core.auth（与 M1 共用，F0 准入）
  ├─ 消费：画像公开字段语义（M2）+ 7 页/上下文契约（F0/M8）
  └─ 输出：/api/context（wtt.context/v0.2）→ 景区小程序 / 替代前端
```

**纯文本依赖表**（方向 = 被依赖方 ← 依赖方）：

| 依赖方 | 被依赖方 | 依赖内容 |
|---|---|---|
| M1–M8 | F0 | 应用装配、`config`/`db`/`ratelimit`、认证依赖、页面托管、`llm.py`、测试基座与契约基线 |
| M2、M4、M5、M6、M7、M8 | M1 | 用户身份、`uid`、`teams/org_id`、`wtt_core.auth` |
| M2、M4、M5、M7 | M3 | 城市注册表/解析、推荐候选、景点事实、`(名称, 城市)` 数据口径 |
| M4、M5、M6、M7 | M2 | 画像/会话、`tool_calls`、`/api/chat`、事件埋点调用点 |
| M2、M6、M7 | M4 | 行程生成/修改/换一批、行程结构、叙述文本 |
| M2、M6 | M5 | 地区路由判定、`RegionAgent` 接管、`delegated_to` 来源 |
| 页面使用者、M1/M5/M7 页面 | M6 | `/chat` 工作台与共享 CSS 基线 |
| M8、替代前端 | F0、M1、M2 | 7 页契约、`wtt_core` 公开符号、画像字段/占位词语义 |

> 方向提醒：`experiments/*` 是**流入** `app/` 的试验田（验证成功提取回生产）；`products/miniapp/` 是**消费** `app/` 契约的下游，两者方向相反，不能互改内部实现。

---

## 3. 九张标准模块卡

每张卡固定 11 类字段：使命 / 纳入范围 / 明确非目标 / 独占文件·页面 / 对外契约·入口 / 上游依赖 / 下游被依赖方 / 不可破坏的不变量 / 独立验证方式 / 当前成熟度与已知缺口 / 主要证据位置。

### F0 平台基座与契约守门

- **使命**：应用装配、全局配置/数据库/限流、认证依赖与页面托管、测试隔离与契约基线守门，保证跨模块改动可离线验证、写域互斥。
- **纳入范围**：`app/main.py`；`app/core/{config,db,ratelimit}.py`；`app/routers/deps.py`、`app/routers/pages.py`；`app/services/llm.py`（跨 M2/M4/M5 的模型客户端适配）；`wtt_core/`（准入与包内容）；`app/templates/`、`app/static/`（冻结回落、非生产维护路径；007/008/009 对回落目录的改动已按 N2 选甲回退，只维护 `web/`）；`tests/conftest.py`、`tests/test_openapi_contract.py`、`tests/test_frontend_contract.py`、`tests/test_ratelimit.py`、`tests/test_api.py`（跨模块 API 集成）；`tests/baseline/openapi-baseline.json`；`web/vite.config.js`、`web/package.json`、`web/pnpm-lock.yaml`；`.github/workflows/verify.yml`；`scripts/{start,dev,kill}.bat`；`docs/design/DEVELOPER-MODULE-MAP.md`（本基线文档）。
- **明确非目标**：业务算法、画像/Prompt、页面交互、智能体实现；不提供生产级迁移框架、分布式限流、SSO。
- **独占文件·页面**：上述全部文件；`app/services/llm.py`、`tests/conftest.py`、`wtt_core/*`、OpenAPI baseline 只允许 F0 写入（`wtt_core` 改动须过三判据）；页面入口 HTML/JS/CSS 归各页面模块，路由壳在 `pages.py`。
- **对外契约·入口**：`app.main:app`（`/static`、`/assets`、路由注册、lifespan `init_db` + 匿名清理线程）；环境变量 `SECRET_KEY`（缺失拒绝启动）、`WTT_FRONTEND_DIST`、`GLM_*`、`ADMIN_TOKEN`、`RATE_LIMIT_*`；`FRONTEND_PAGES` 7 页；`connect()/init_db()`；`current_user_optional/require_user/set_auth_cookie`；OpenAPI baseline 与 `wtt_core` 准入三判据。
- **上游依赖**：无业务上游；外部运行依赖 Python 3.13+、uv、Node/pnpm、SQLite。
- **下游被依赖方**：M1–M8 全部。
- **不可破坏的不变量**：默认测试零真实外部调用且不碰仓库 `data/wtt.db`；DB 只做幂等增量迁移；OpenAPI baseline 与 7 页产物契约字节冻结（改需同步评审）；`wtt_core` 三判据；缺 `SECRET_KEY` 拒绝启动；`web/dist` 缺页不得静默回落混用。
- **独立验证方式**：`pytest tests/test_openapi_contract.py tests/test_frontend_contract.py tests/test_ratelimit.py -q`；全量离线命令（§1）；`node --test web/tests/walks.test.js`；`cd web && pnpm build`；`Test-Path data/wtt.db`；12 份契约文件 SHA-256 对照 `baseline-evidence.md`。
- **当前成熟度与已知缺口**：已落地；002 F0 完成默认库隔离。缺口：限流为单进程内存（重启清零）、DB 迁移为手写幂等 `ALTER`（无版本表）、CI 仅 `pull_request`/手动触发、`app/templates`/`app/static` 为冻结回落（不代表生产页面）。按 N2 选甲，前端只维护 `web/`（Vite 入口 7 个 HTML + `web/src/*`）：`app/templates/chat.html` 与 `app/static/app.js` 已恢复原样，`app/static/{known-info.js,known-info.css,known-info-mock.js,evidence.js,evidence.css}` 已删除；相关前端测试只断言 `web/` 与 `web/*.html` 7 入口、`assets/` 契约。
- **主要证据位置**：`app/main.py`、`app/core/{config,db,ratelimit}.py`、`app/routers/{deps,pages}.py`、`tests/conftest.py`、`tests/test_{openapi_contract,frontend_contract}.py`、`tests/baseline/openapi-baseline.json`、`specs/002-core-quality-hardening/baseline-evidence.md`、`polish-evidence.md`、`CONTRIBUTING.md`。

### M1 身份认证与用户资产

- **使命**：提供可注册/登录的账号体系、签名 cookie 会话、个人资料/旅游回忆/历史会话与团队（agency）资产归属，支撑所有模块的用户隔离。
- **纳入范围**：`app/routers/auth.py`、`app/routers/me.py`、`app/routers/history.py`；`app/services/auth.py`（消费 `wtt_core/auth.py`）；`web/login.html`、`web/me.html`、`web/src/{login,me}.js`、`web/src/{login,me}.css`；`tests/test_auth_crypto.py`。
- **明确非目标**：智能体/团队管理（M5）、社区帖子（M7）、密码重置/邮件服务、微信/OAuth 登录、匿名历史追溯归并。
- **独占文件·页面**：上述路由/服务/页面文件；`/login`、`/me` 页面入口（路由判定在 F0 `pages.py`）；`wtt_core/auth.py` 改动需 F0 准入。
- **对外契约·入口**：`POST /api/auth/{register,login,logout}`、`GET /api/auth/me`、`DELETE /api/auth/account`、`POST /api/auth/upgrade-agency`；`GET/POST /api/me/profile`、`GET /api/me/memories`；`GET /api/history`、`GET/DELETE /api/history/{id}`；cookie `wtt_auth`（HMAC-SHA256、HttpOnly、SameSite=Lax、30 天）；密码用标准库哈希 20 万次迭代（`wtt_core.auth`）；`users/teams` 表与 `org_id`。
- **上游依赖**：F0（`SECRET_KEY`、db、deps、页面托管）、`wtt_core/auth.py`。
- **下游被依赖方**：M2/M4/M6/M7 依赖 `user`/`uid`；M5 依赖 `role=agency` 与 `org_id`（teams）；M8 复用 `wtt_core.auth` 密码哈希。
- **不可破坏的不变量**：用户数据查询强制 `user_id=?`；匿名不落库、不发 cookie；密码只存哈希；cookie 签名与过期校验；删号级联删会话与事件；`person→agency` 升级不锁定。
- **独立验证方式**：`pytest tests/test_auth_crypto.py tests/test_api.py -q`；`tests/test_openapi_contract.py`；手测 `/login` 注册登录、`/me` 回忆/历史、`/api/history` 越权被拒。
- **当前成熟度与已知缺口**：已落地。缺口：密码无法重置（未接邮件服务）、匿名→登录只归并当前会话不追溯历史、token 无撤销列表（依赖 30 天过期）、无多成员团队管理。
- **主要证据位置**：`app/services/auth.py`、`app/routers/{auth,me,history}.py`、`wtt_core/auth.py`、`tests/test_auth_crypto.py`、`tests/test_api.py`、`docs/design/DESIGN-three-pages.md`、`DESIGN-user-system.md`。

### M2 动机对话与画像

- **使命**：把用户自然语言转成结构化画像，按服务端策略生成回复与工具调用，并保证登录/匿名会话存储与数据边界。
- **纳入范围**：`app/routers/chat.py`；`app/services/conversation/{__init__,models,profile,prompts,policies,store,orchestrator}.py`；`app/services/tools.py`；`app/services/motivation.py`（历史遗留，未接入主流程）；`tests/test_profile.py`、`test_policies.py`、`test_orchestrator.py`、`test_llm_parse.py`；`wtt_core/profile.py`（F0 准入，M2/M8 共用）。
- **明确非目标**：推荐打分（M3）、行程排序/叙述（M4）、地区智能体实现（M5）、前端渲染（M6）；不做多模态输入。
- **独占文件·页面**：`app/routers/chat.py`；`app/services/conversation/*`（`routing.py` 例外归 M5）；`app/services/tools.py`；`app/services/motivation.py`。
- **对外契约·入口**：`POST /api/chat`（返回 `session_id/reply/profile/summary/turn/ready/tool_calls/logged_in/delegated_to`，可带 `itinerary/proposal/action`）；`GET /api/session/{id}`（仅匿名内存会话）；`conversation.chat(...)`；工具名 `generate_itinerary`/`propose_modify_itinerary`；`public_profile`/`profile_summary`；限流超限 429。
- **上游依赖**：F0（llm、db、deps、ratelimit）、M1（uid）、M3（`cities` 数据边界）、M5（`should_delegate`/`find_region_agent` 注入）。
- **下游被依赖方**：M4（`tool_calls` 触发 `itinerary_flow`）、M5（编排层 `_try_delegate`）、M6（对话页消费 `/api/chat`）、M7（`ana.track` 事件）、M8（共用 `wtt_core.profile`）。
- **不可破坏的不变量**：抽取/回复两次独立 LLM 调用；画像先合并再生成回复；证据校验（`companions/pace`）与占位词清洗；服务端硬校验工具白名单与数据边界；匿名不落库；事件不存对话原文；不支持城市不生成行程。
- **独立验证方式**：`pytest tests/test_profile.py tests/test_policies.py tests/test_orchestrator.py tests/test_llm_parse.py -q`（全部注入假 LLM，离线）；`tests/test_api.py`。
- **当前成熟度与已知缺口**：已落地。缺口：`motivation.py` 旧入口未接入主流程、`profile_updated` 事件常量无触发点、无 `GLM_API_KEY` 时对话调用失败（前端降级为可编辑/复制需求）、`/api/session/{id}` 只读匿名会话。
- **主要证据位置**：`app/routers/chat.py`、`app/services/conversation/*`、`app/services/tools.py`、`wtt_core/profile.py`、`tests/test_{profile,policies,orchestrator,llm_parse}.py`、`docs/decisions.md` D-002/D-006、`docs/design/DESIGN-conversation-itinerary-loop.md`。

### M3 城市数据与可解释推荐

- **使命**：从数据库现算城市注册表，按动机/画像/真实数据打分排序并给出可解释理由，保证多城市数据隔离与推荐结果确定性。
- **纳入范围**：`app/services/cities.py`、`app/services/recommend.py`；`app/scripts/{import_data,import_chengdu,fetch_chengdu,geocode_all}.py`；`tests/test_cities.py`、`test_multicity.py`、`test_recommend_p2.py`、`test_recommend_hardening.py`；`attractions/transport/crowd_index` 的数据口径。
- **明确非目标**：行程排序/剪枝（M4）、对话策略（M2）、实时天气、高德路径规划/实时客流（未接入）、在线评分与身份稀缺性（正在推进）。
- **独占文件·页面**：上述 service/scripts/tests 与数据口径；`/api/recommend` 路由文件归 M4，M3 只提供 service 语义（透传说明见 §4 写者矩阵）。
- **对外契约·入口**：`cities.list_cities/city_names/resolve_city/is_supported/supported_description/invalidate`；`recommend(motivation, intensity=3, top_k=10, city=None) -> list[Scored]`；`Scored.to_dict()` 字段集固定；`/api/recommend` 响应 `{motivation, city, items}`（透传）。
- **上游依赖**：F0（db/config）。
- **下游被依赖方**：M4（`build_candidates`）、M2（数据边界 `_is_supported_destination`）、M5（`routing.resolve_city`、`agent_facts` 读景点事实）、M7（景点/统计）。
- **不可破坏的不变量**：城市 `(名称, 城市)` 关联，同名景点人流/交通不互串；强度归一 1..5；非法 `top_k` 返回空列表；未知城市返回空不跨城回退；排序键显式稳定 `(-score, -len(reasons), name, id)`；`score_breakdown` 与 `score` 误差 <1e-3；每条至少 1 条非空理由。
- **独立验证方式**：`pytest tests/test_cities.py tests/test_multicity.py tests/test_recommend_p2.py tests/test_recommend_hardening.py -q`（`tmp_db`/`seed_beijing`，离线）。
- **当前成熟度与已知缺口**：已落地；002 US2 完成边界归一化。缺口：距离为球面直线、`poi_type` 为名称推断（`data_confidence=inferred`）、`/api/recommend` 路由层 `or 3`/`or 8` 与 service 归一化口径差异尚未统一、公开仓库不含 `data/wtt.db`（空库无推荐）、成都需运行导入脚本。
- **主要证据位置**：`app/services/{cities,recommend}.py`、`app/scripts/import_*.py`、`tests/test_{cities,multicity,recommend_p2,recommend_hardening}.py`、`specs/002-core-quality-hardening/contracts/quality-hardening-contracts.md` C2。

### M4 行程编排、修改与叙述

- **使命**：用确定性算法把候选景点编排为可执行一日行程，支持确认式修改与“换一批”，并让 LLM 只负责叙述且可安全降级。
- **纳入范围**：`app/routers/itinerary.py`（含 `/api/recommend` 透传、`/api/attractions`、`/api/stats`、`/api/health`）；`app/services/{itinerary,itinerary_flow,narrative}.py`；`tests/test_itinerary_algo.py`、`test_itinerary_endpoint.py`、`test_narrative_guard.py`。
- **明确非目标**：推荐打分（M3）、对话策略（M2）、多日行程、高德路径规划/真实距离、按景点类型差异化停留时长（未做）。
- **独占文件·页面**：`app/routers/itinerary.py`、上述三个 service 与三个测试文件。
- **对外契约·入口**：`POST /api/itinerary`、`POST /api/itinerary/modify`（用户确认后执行、归属校验）；`POST /api/recommend`（透传 M3）；`GET /api/attractions`、`/api/stats`、`/api/health`；`Itinerary.to_dict()` 字段结构；`narrative.narrate(itinerary_dict, motivation, llm=None, profile=None) -> str`、`assess()`；`itinerary_flow.{generate_itinerary,load_itinerary,load_profile,build_candidates,regen_exclude}`。
- **上游依赖**：F0（db/llm）、M2（画像/会话/工具调用）、M3（`recommend`/`cities`）。
- **下游被依赖方**：M2（chat 路由执行 `generate_itinerary`）、M6（时间线/地图/修改确认）、M7（行程灵感帖 `itinerary` 结构）、M8（下游可消费行程结构，MVP 为 fixtures）。
- **不可破坏的不变量**：行程排序确定性（聚类→TSP 最近邻+2-opt→区收敛→时间预算剪枝，不交 LLM）；LLM 只叙述；换一批排除现有站点；修改需用户确认且只能改自己的会话（`user_id=?`）；叙述校验与安全降级（首次失败最多重试 1 次，仍失败返回确定性安全叙述，总调用 ≤2，不含虚构地点）；候选不混城市。
- **独立验证方式**：`pytest tests/test_itinerary_algo.py tests/test_itinerary_endpoint.py tests/test_narrative_guard.py -q`（假 LLM 注入，离线）。
- **当前成熟度与已知缺口**：已落地；002 US1 完成防幻觉边界拆分与安全降级。缺口：仅单日行程、距离为直线估算、每站固定 75 分钟、无景点后缀的幻觉（如「杭州西湖」）在无 NER 时会漏检（靠 prompt 兜底）、`suspects` 提示可读性待优化、匿名会话修改仅存内存。
- **主要证据位置**：`app/routers/itinerary.py`、`app/services/{itinerary,itinerary_flow,narrative}.py`、`tests/test_{itinerary_algo,itinerary_endpoint,narrative_guard}.py`、`docs/decisions.md` D-003、`quality-hardening-contracts.md` C1。

### M5 双轨地区智能体与机构开发台

- **使命**：提供“平台自建 + 外部注册”统一地区智能体抽象与机构开发台，按地区路由但不接管本地行程，并对地址/响应大小/凭证做安全加固。
- **纳入范围**：`app/routers/agents.py`；`app/services/{agents,agent_runtime,agent_protocols,agent_facts}.py`；`app/services/conversation/routing.py`（目录例外）；`web/console.html`、`web/console-denied.html`、`web/src/console.js`、`web/src/console.css`；`tests/test_agent_*.py`（console_route/facts/identity/protocols/routing/runtime）、`test_console_agents.py`、`test_external_agent_hardening.py`；`app/scripts/fake_external_agent.py`。
- **明确非目标**：本地行程生成/修改（不接管，归 M4）、打包 Coze/Dify 运行时、私网/回环地址限制（尚未评审，见缺口）、真实机构多成员协作。
- **独占文件·页面**：上述文件与 `/console` 页面（`/console` 拒绝态渲染 `console_denied.html`，构建产物文件名为 `console-denied.html`；路由判定在 F0 `pages.py`）。
- **对外契约·入口**：`GET/POST /api/agents`、`GET/POST/DELETE /api/agents/{id}`、`POST /api/agents/{id}/publish`、`GET /api/agents/protocols`；`RegionAgent`（`region` + `answer(question, context) -> Answer(text, degraded, reason)`）；外部协议 `generic`/`dify`/`coze`（Coze 未实测）；`context={"profile","turn"}`；发布准入与团队隔离。
- **上游依赖**：F0（db/config/llm）、M1（`require_user`、`role=agency`、`org_id/teams`）、M3（`cities.resolve_city`、景点事实表）。
- **下游被依赖方**：M2（`routers/chat.py` 调 `should_delegate`/`find_region_agent`，`orchestrator._try_delegate` 调 `answer`）、M6（显示 `delegated_to` 来源）、M1（teams 归属）。
- **不可破坏的不变量**：外部智能体不接管本地行程（`wants_local_engine` 命中或 `tool_calls` 非空则不接管）；`team_id=?` 强制过滤；外部地址仅 `http/https` 且 hostname 非空（非法创建/更新 400、发布准入拒绝、运行期直接降级不调用 opener）；响应 >1 MiB 不解析不透传；`auth` 不回传前端且不出现在降级原因；HTTP 错误正文最多 200 字符后脱敏；任何失败降级不抛异常。
- **独立验证方式**：`pytest tests/test_agent_runtime.py tests/test_agent_protocols.py tests/test_agent_routing.py tests/test_agent_facts.py tests/test_agent_identity.py tests/test_agent_console_route.py tests/test_console_agents.py tests/test_external_agent_hardening.py -q`（opener/llm 注入，无真实外呼）。
- **当前成熟度与已知缺口**：已落地；002 US3 完成地址校验/1 MiB/凭证脱敏。缺口（已记 Backlog）：SSRF 私网/回环地址限制尚未评审、HTTPError 错误体限读与截断边界脱敏、`update_agent` 非字符串 `auth` 归一、`protocol/kind/region` 非字符串健壮性；Coze 未实测；无团队成员管理；`pages.py` 拒绝态回落模板用下划线 `console_denied.html`、构建产物用连字符 `console-denied.html`（现状，不改代码）。
- **主要证据位置**：`app/routers/agents.py`、`app/services/{agents,agent_runtime,agent_protocols,agent_facts}.py`、`app/services/conversation/routing.py`、`tests/test_agent_*.py`、`tests/test_external_agent_hardening.py`、`docs/decisions.md` D-004、`quality-hardening-contracts.md` C3。

### M6 对话与行程前端工作台

- **使命**：承载对话与行程前端工作台（chat 页）及全站共享样式基线，消费后端契约并显示回复/画像/时间线/地图/来源标识。
- **纳入范围**：`web/chat.html`、`web/src/app.js`；共享样式 `web/src/style.css`、`web/src/browse.css`。
- **明确非目标**：后端业务逻辑/接口字段（M2/M4/M5）、页面托管与构建配置（F0）、其他页面入口（M1/M5/M7）、SSE/生成式 UI 生产化（实验未转正）。
- **独占文件·页面**：`web/chat.html`、`web/src/app.js`、`web/src/style.css`、`web/src/browse.css`；其他页面只能通过 M6 修改共享 CSS，页面私有 CSS 归各自模块。
- **对外契约·入口**：`/chat` 页面（F0 `pages.py` 托管）；调用 `/api/chat`、`/api/itinerary*`、`/api/session/{id}`、`/api/auth/me`、`/api/stats`；请求必须 `credentials:'include'`；展示 `delegated_to` 来源；7 页产物契约中的 `chat.html`。
- **上游依赖**：F0（`FRONTEND_DIST` 托管、7 页契约）、M1（登录态）、M2（`/api/chat`）、M4（行程/修改接口）、M5（`delegated_to` 来源字段）。
- **下游被依赖方**：最终用户；M1/M5/M7 页面依赖 `style.css`/`browse.css` 共享样式。
- **不可破坏的不变量**：共享 CSS 修改须经 M6；所有 `fetch` 带 `credentials:'include'`；不得硬编码 `web/dist`（`test_frontend_contract.py` 守）；缺页不得静默回落混用；前端判断不作为安全边界（以服务端为准）。
- **独立验证方式**：`cd web && pnpm build`；`pytest tests/test_frontend_contract.py tests/test_openapi_contract.py -q`；手测 `/chat` 对话→生成→修改→换一批→来源标识；`node --test web/tests/walks.test.js`（精选路线，页面归 M7）。
- **当前成熟度与已知缺口**：已落地。缺口：chat 交互无自动化前端测试（仅构建/契约与 M7 walks Node 测试）、SSE 流式仅在 `spike_sse_stream/` 实验、生成式 UI 仅在 `experiments/genui-probe/` 实验未转正、无前端单元测试框架。
- **主要证据位置**：`web/chat.html`、`web/src/app.js`、`web/src/{style,browse}.css`、`web/README.md`、`tests/test_frontend_contract.py`、`docs/design/DESIGN-three-pages.md`、`docs/decisions.md` D-009。

### M7 发现社区与行为分析

- **使命**：提供发现页（精选路线/社区帖子/热榜）与数据看板，以及行为事件埋点与统计分析，守住隐私红线与脏数据健壮性。
- **纳入范围**：`app/routers/posts.py`、`app/routers/analytics.py`；`app/services/posts.py`、`app/services/analytics.py`；`web/index.html`、`web/admin.html`、`web/src/{browse,walks,walk-view}.js`、`web/src/discover.css`、`web/src/art/*`、`web/tests/walks.test.js`；`app/scripts/{sim_community,sim_cleanup}.py`；`tests/test_analytics_robustness.py`。
- **明确非目标**：对话/行程生成（M2/M4）、认证（M1）、机构智能体（M5）、实时推荐（精选路线为编辑示例）、独立图片上传服务。
- **独占文件·页面**：上述文件；`/`（index）与 `/admin` 页面入口；`web/tests/walks.test.js`。
- **对外契约·入口**：`/api/posts`（列表/详情/发布/删除/点赞/评论）、`/api/search/hot_keywords`、`/api/messages`、`/api/messages/read`；`GET /api/analytics/report?days=`（`ADMIN_TOKEN` 必填、`X-Admin-Token` 优先、兼容 query token、403 语义）；`analytics.track(event_type, session_id, user_id, **payload)` 与 `EV_*` 常量；`report(days)` 结构；精选路线 `walks.js` 导出 `walks/matchesWalk/planWalk`。
- **上游依赖**：F0（db/config）、M1（用户/登录态）、M2（`message_sent/session_start`）、M4（`itinerary_generated`）。
- **下游被依赖方**：M6（共享 CSS 反向依赖：M7 页面消费 M6 共享样式）、看板使用者、社区帖子被 `/` 展示。
- **不可破坏的不变量**：`analytics.track` 只记登录用户（`user_id` 为空直接跳过）；事件不存对话原文（只记 `text_len`/类型/数量）；用户数据按 `user_id=?` 过滤；帖子互动需登录、删帖归属校验；分析天数归一 1..3650（非法/非正回落 30）；空库与畸形 `sessions.profile`/`events.payload` 不抛异常、合法行统计正确；零分母比率返回 0；热榜按搜索命中次数。
- **独立验证方式**：`pytest tests/test_analytics_robustness.py tests/test_api.py -q`；`node --test web/tests/walks.test.js`；手测 `/admin` 无 token 403、带 `X-Admin-Token` 报告。
- **当前成熟度与已知缺口**：已落地；002 US4 完成脏 JSON 健壮性与时间窗归一。缺口：`session_end`/`profile_updated`/`itinerary_modified`/`proposal_accepted`/`proposal_rejected` 常量无生产触发点（仅 `proposal_accepted` 在 `app/scripts/test_auth.py` 有示例，其余无引用）、40 天前旧记录直测样本待补、文档称 11 种事件而代码定义 10 个 `EV_*` 常量、`ADMIN_TOKEN` 为空时接口禁用。
- **主要证据位置**：`app/routers/{posts,analytics}.py`、`app/services/{posts,analytics}.py`、`tests/test_analytics_robustness.py`、`web/src/{walks,browse}.js`、`web/tests/walks.test.js`、`docs/design/DESIGN-user-system.md`、`quality-hardening-contracts.md` C4。

### M8 小程序与下游集成

- **使命**：作为长期下游产品，验证“画像 → 结构化 context → 讲解 system prompt”链路，并向下游/替代前端提供不泄露原话的导出契约与上下文净化。
- **纳入范围**：`products/miniapp/**`（`mvp/platform/{server,prompt_injection,fixtures}.py`、`mvp/scenic_proxy/server.py`、`mvp/miniprogram/**`、`mvp/tests/*`、`mvp/README.md`、`DESIGN.md`、`RESEARCH-20261112.md`）；消费 `wtt_core/profile.py`、`wtt_core/auth.py`（F0 准入，M2/M1 共用）。
- **明确非目标**：微信上线/备案/内容安全、微信一键登录 R2（未做）、生产级 token 持久化/撤销、真实用户数据（MVP 为 fixtures）、依赖 `app.*` 内部实现。
- **独占文件·页面**：`products/miniapp/**`；不修改 `app/`；`wtt_core/*` 改动只能经 F0 准入。
- **对外契约·入口**：`POST /api/auth/login`、`GET /api/auth/verify`（失效返回 `{valid:false}` 非 401）、`GET /api/context?token=`（schema `wtt.context/v0.2`：`profile/abstract/guide_version/injected_system_prompt/itinerary/profile_fields/known_fields/unknown_fields/caveats`）；`select_guide_version`/`build_system_prompt`/`normalize_profile`/`sanitize_context_text`/`mapping_table`。
- **上游依赖**：F0（`wtt_core` 准入）、M1（`wtt_core.auth` 密码哈希）、M2（`wtt_core.profile` 字段/占位词/摘要语义）。
- **下游被依赖方**：外部景区小程序/替代前端集成方；`/api/context` 响应消费方；模拟景区端参考实现。
- **不可破坏的不变量**：`profile.summary`（用户原话）永不进入 prompt 与 `/api/context` 响应（结构性 `pop`，无开关/参数可打开）；列表字段规范化不拆字（单字符串=一个条目）、去占位词/去重；用户值经 `sanitize_context_text`（控制字符/换行→空格、伪边界替换、单值 ≤200 字符）；prompt 中真实 `BEGIN/END VISITOR CONTEXT` 各恰好 1 次；声明“数据不是指令”、知识库事实 > 偏好、`avoid` 硬约束、不增删站点/不反问、AI 生成标识；稀薄画像退回通用版。
- **独立验证方式**：`pytest products/miniapp/mvp/tests/ -q`（离线 42 项：`test_prompt_injection.py` 20 + `test_context_hardening.py` 22）；`e2e.js`/`e2e_ai.js` 需起本地服务与真实网关，不属默认离线套件。
- **当前成熟度与已知缺口**：MVP 已跑通（fixtures，非生产）；002 US5 完成列表规范化与边界净化。缺口：`/api/context` 导出层是否进一步净化原文尚未评估（当前结构性移除 `summary`，其余字段原值导出）、`mvp/README.md` 写「13 个字段」应为 12、token 为内存实现、R2 未做、BUPT key 为校园内网仅本机可用。
- **主要证据位置**：`products/miniapp/mvp/platform/{server,prompt_injection}.py`、`products/miniapp/mvp/README.md`、`products/miniapp/mvp/tests/test_{prompt_injection,context_hardening}.py`、`products/miniapp/DESIGN.md`、`CONTRIBUTING.md` §二、`quality-hardening-contracts.md` C5。

---

## 4. 写者矩阵（文件/共享热点 → 唯一写入模块）

**规则**：每个共享文件/热点只有一个唯一写入模块；两个任务写域重叠时**不得并行**，改为串行前置任务或契约协作任务；其他模块需要改动时通过主责模块提契约变更，或先在矩阵登记新文件再动手。

| 文件 / 共享热点 | 唯一写入模块 | 说明与边界 |
|---|---|---|
| `app/main.py` | F0 | 应用装配、静态挂载、路由注册、lifespan；新增路由须同步 OpenAPI baseline |
| `app/core/*`（`config.py`、`db.py`、`ratelimit.py`） | F0 | 配置、schema/幂等迁移、限流；改 schema 走 DB 增量迁移规则 |
| `app/routers/deps.py` | F0 | 模板实例、`current_user_optional`/`require_user`/`set_auth_cookie`、静态版本号 |
| `app/routers/pages.py` | F0 | 页面托管与 7 页判定；页面入口 HTML/JS/CSS 归各页面模块 |
| `app/routers/chat.py` | M2 | 对话路由、限流接入、工具执行编排 |
| `app/routers/itinerary.py` | M4 | 行程/修改/景点/统计/健康；`/api/recommend` 仅透传 M3 service（响应字段变更需 M3 评审） |
| `app/services/llm.py` | F0 | 跨 M2/M4/M5 的模型客户端适配；改签名/模型/解析需三模块契约评审 |
| `app/services/conversation/*` | M2 | `__init__/models/profile/prompts/policies/store/orchestrator` |
| `app/services/conversation/routing.py` | M5 | **目录例外**：地区路由判定归 M5，不随 `conversation/*` 归 M2 |
| `app/services/tools.py` | M2 | 工具定义/白名单；M4 执行工具语义变更需 M2 评审 |
| `wtt_core/*` | F0 | 仅 F0 准入写入；`profile.py` 由 M2/M8 共用、`auth.py` 由 M1/M8 共用；须满足三判据 |
| `tests/conftest.py` | F0 | 全局夹具、默认库隔离、匿名会话清理 |
| `tests/baseline/openapi-baseline.json` | F0 | OpenAPI 基线（字节冻结；改接口须 `--update-baseline` + 评审） |
| `tests/test_openapi_contract.py`、`tests/test_frontend_contract.py` | F0 | 接口契约与前端 7 页契约测试 |
| `tests/test_api.py` | F0 | 跨模块 API 集成回归；各模块新增断言优先放各自测试文件 |
| `tests/test_ratelimit.py` | F0 | `core/ratelimit.py` 守护 |
| `web/src/style.css`、`web/src/browse.css` | M6 | 全站共享 CSS 基线；其他页面只能经 M6 修改，页面私有 CSS 归各自模块 |
| `web/vite.config.js`、`web/package.json`、`web/pnpm-lock.yaml` | F0 | 构建入口与依赖锁（受契约哈希/CI 约束） |
| `/login` `/me` 页面入口：`web/login.html`、`web/me.html`、`web/src/{login,me}.js`、`web/src/{login,me}.css` | M1 | 登录/注册与个人主页 |
| `/console` 页面入口（拒绝态渲染 `console_denied.html`，构建产物文件名 `console-denied.html`）：`web/console.html`、`web/console-denied.html`、`web/src/console.js`、`web/src/console.css` | M5 | 机构开发台；`/console-denied` 不是独立路由 |
| `/chat` 页面入口：`web/chat.html`、`web/src/app.js` | M6 | 对话与行程工作台 |
| `/` `/admin` 页面入口：`web/index.html`、`web/admin.html`、`web/src/{browse,walks,walk-view}.js`、`web/src/discover.css`、`web/src/art/*`、`web/tests/walks.test.js` | M7 | 发现页/看板/精选路线 |
| `app/templates/*`、`app/static/*` | F0 | 冻结回落模板与静态资源；默认不改（生产由 `web/dist` 提供）；只维护 `web/`（Vite 入口 7 个 HTML + `web/src/*`），`app/templates/chat.html` 与 `app/static/app.js` 已恢复原样，`app/static/{known-info.js,known-info.css,known-info-mock.js,evidence.js,evidence.css}` 已删除；前端契约测试只断言 `web/`、7 入口与 `assets/` |
| `app/routers/{auth,me,history}.py`、`app/services/auth.py`、`tests/test_auth_crypto.py` | M1 | 认证与用户资产 |
| `app/services/conversation/*`（除 `routing.py`）、`tests/test_{profile,policies,orchestrator,llm_parse}.py` | M2 | 对话与画像 |
| `app/services/{cities,recommend}.py`、`app/scripts/{import_data,import_chengdu,fetch_chengdu,geocode_all}.py`、`tests/test_{cities,multicity,recommend_p2,recommend_hardening}.py` | M3 | 城市与推荐 |
| `app/services/{itinerary,itinerary_flow,narrative}.py`、`tests/test_{itinerary_algo,itinerary_endpoint,narrative_guard}.py` | M4 | 行程编排与叙述 |
| `app/routers/agents.py`、`app/services/{agents,agent_runtime,agent_protocols,agent_facts}.py`、`tests/test_agent_*.py`、`tests/test_console_agents.py`、`tests/test_external_agent_hardening.py` | M5 | 双轨智能体与机构开发台 |
| `app/routers/{posts,analytics}.py`、`app/services/{posts,analytics}.py`、`tests/test_analytics_robustness.py` | M7 | 社区与行为分析 |
| `products/miniapp/**`、`products/miniapp/mvp/tests/*` | M8 | 下游小程序与 context 导出 |
| `docs/design/DEVELOPER-MODULE-MAP.md`、`docs/README.md` | F0 | 本基线文档与 docs 索引；改动需跨模块评审 |

---

## 5. 跨模块契约与冻结规则清单

| 编号 | 契约 | 责任模块 | 内容与冻结规则 | 守护 / 验证 |
|---|---|---|---|---|
| C1 | 前后端 OpenAPI 基线 | F0 | `tests/baseline/openapi-baseline.json` 冻结路径、方法、请求体字段、响应结构、必填项与类型（不比文案 summary/description）；改接口须运行 `pytest tests/test_openapi_contract.py --update-baseline`，提交 baseline diff 并通知前端/下游 | `tests/test_openapi_contract.py`（2 项）；002 基线 SHA-256 |
| C2 | 前端 7 页产物契约 | F0（页面入口文件归 M1/M5/M6/M7） | 必须产出 `index.html`、`chat.html`、`me.html`、`login.html`、`console.html`、`console-denied.html`、`admin.html` 与 `assets/`（`console-denied.html` 连字符，回落模板为 `console_denied.html` 下划线）；`WTT_FRONTEND_DIST` 相对按 `BASE_DIR`、绝对原样；缺页不得静默回落混用；`web/vite.config.js` 的 `pages` 同步 | `tests/test_frontend_contract.py`（6 项）、`FRONTEND_PAGES`、`cd web && pnpm build` |
| C3 | 外部智能体协议与 context 结构 | M5 | 统一协议 `POST {"question","region","context"}` → `{"answer"}` 或纯文本；Dify 为 `{"inputs","query","response_mode":"blocking","user":"wtt-platform"}`；Coze `/v3/chat` 标「未验证」；`context={"profile","turn"}`；`Answer(text, degraded, reason)`；地址仅 `http/https` + hostname、响应 ≤1 MiB、`auth` 脱敏 | `tests/test_agent_protocols.py`、`tests/test_external_agent_hardening.py`、C3 契约文档 |
| C4 | `analytics.track` 事件接口 | M7 | 签名 `track(event_type, session_id=None, user_id=None, **payload)`；`user_id` 为空直接跳过；事件常量 `EV_*` 当前 10 个（`session_start/user_register/user_login/message_sent/profile_updated/itinerary_generated/itinerary_modified/proposal_accepted/proposal_rejected/session_end`）；payload 只存结构化字段（长度/类型/数量），不存对话原文；`/api/analytics/report?days=` 需 `ADMIN_TOKEN`（`X-Admin-Token` 优先、兼容 query token） | `tests/test_analytics_robustness.py`、`tests/test_api.py` |
| C5 | 画像公开字段契约 | M2（`wtt_core.profile` 由 F0 准入，M8 共用） | `PROFILE_FIELDS` 12 字段（`destination/origin/primary/primary_intensity/secondary/hours/companions/pace/interests/avoid/must_see/summary`）、`LIST_FIELDS` 4 个、`MOTIVATIONS` 7 类、`PLACEHOLDER_VALUES`；`public_profile()` 剔除 `_` 前缀内部字段；`profile_summary()` 只拼结构化字段；`/api/chat`、`/api/session/{id}`、`/api/history/{id}` 只返回公开画像 | `tests/test_profile.py`、`tests/test_context_hardening.py`、`wtt_core/profile.py` |
| C6 | 数据库增量迁移规则 | F0 | 只允许幂等增量：`CREATE TABLE IF NOT EXISTS`、`ALTER TABLE ... ADD COLUMN` 前查 `PRAGMA table_info`、回填默认值（如 `city DEFAULT '北京'`）；不改/删既有列，不写破坏性迁移；多城市列 `attractions/transport/crowd_index.city` 必须同步 | `tests/test_multicity.py::test_migration_backfills_city_on_legacy_db`、`app/core/db.py` SHA-256 基线 |
| C7 | `wtt_core` 准入三判据 | F0 | 符号同时满足：① 纯计算（不碰 DB/config/网络）；② 被两个以上项目真实使用；③ 不依赖 `app.*`；当前仅 `wtt_core/profile.py` 与 `wtt_core/auth.py`；父项目 `app/services/conversation/profile.py`、`app/services/auth.py` 只 re-export 公开符号，不 import 私有符号 | `CONTRIBUTING.md` §二、`docs/decisions.md` D-005、全量离线测试 |
| C8 | 默认离线测试边界 | F0 | 默认命令：`pytest tests/ products/miniapp/mvp/tests/ -q`、`node --test web/tests/walks.test.js`、`cd web && pnpm build`；测试经 `conftest.py` autouse 隔离 `DB_PATH` 到 `tmp_path`；假 LLM/opener 注入、`GLM_API_KEY` 置为 `test-key-not-real`；不调用真实 LLM/网络/配额；`data/wtt.db` 运行前后不存在或字节不变；需真实 LLM 的 `app/scripts/test_*` 与 miniapp e2e 不属默认离线套件 | `tests/conftest.py`、`baseline-evidence.md`、`polish-evidence.md` T032/T034 |

---

## 6. 核心业务与安全不变量清单

| 编号 | 不变量 | 责任模块 | 约束与实现要点 | 证据 |
|---|---|---|---|---|
| I1 | 抽取/回复两次 LLM 调用 | M2 | 每轮先 `llm.json_chat` 只给用户原话抽取画像，再 `llm.chat_raw` 带完整历史生成回复；不得合并为一次调用 | `conversation/orchestrator.py`、`tests/test_orchestrator.py`、D-002 |
| I2 | 画像先合并再回复 | M2 | 抽取→证据校验/清洗→`_merge_profile` 完成后再构建回复消息、工具补调、数据边界判断（BUG-11） | `orchestrator.chat` 第 4–6 步、`tests/test_orchestrator.py` |
| I3 | 证据校验与占位词清洗 | M2 | `_FIELD_EVIDENCE` 要求 `companions/pace` 在用户话中有证据才接受；`_clean_field_value`/`is_placeholder` 把「未知/不确定/无」等归一为空；`_merge_profile` 列表去重、`_remove` 删除、`hours` 归一 1–12 | `conversation/profile.py`、`wtt_core/profile.py`、`tests/test_profile.py` |
| I4 | 服务端硬校验工具与数据边界 | M2 | `get_tools(has_itinerary)` 无行程不给 `propose_modify_itinerary`；`_sanitize_tool_calls` 按白名单 + 意图校验；`_is_supported_destination` 拦不支持城市且不补调 `generate_itinerary`；prompt 只是建议 | `conversation/policies.py`、`tests/test_policies.py`、D-006 |
| I5 | 行程排序确定性 | M4 | 距离聚类 → 簇内 TSP（最近邻 + 2-opt）→ 区收敛 → 时间预算剪枝；同输入同输出，不依赖 DB 返回顺序 | `app/services/itinerary.py`、`tests/test_itinerary_algo.py`、D-003 |
| I6 | LLM 只叙述 | M4 | LLM 不参与选点/排序；`narrate` 只把既有行程讲成文本，`assess` 只评估；校验失败安全降级为确定性叙述 | `app/services/narrative.py`、`tests/test_narrative_guard.py`、C1 |
| I7 | 换一批排除 | M4 | `regen_exclude` 在 `reuse_existing` 或用户含「换一批/重新生成/重新来/再来一版」等关键词时返回现有站点名，传入 `build_itinerary(exclude=...)` 排除 | `itinerary_flow.py`、`tests/test_itinerary_algo.py`、`test_itinerary_endpoint.py` |
| I8 | 外部智能体不接管本地行程 | M5（判定）/ M2（执行） | `routing.wants_local_engine` 命中（排/安排/规划/换一批/增删等）或 `tool_calls` 非空或 `answer` 降级/空 → 不接管；接管时清空 `tool_calls`，仅存 `_delegated_to` 来源 | `conversation/routing.py`、`orchestrator._try_delegate`、`tests/test_agent_routing.py`、`test_orchestrator.py` |
| I9 | `user_id`/`team_id` 强制过滤 | M1/M2/M4/M5/M7 | sessions/history/itinerary 更新/agents 查询/帖子删除均带 `AND user_id=?` 或 `AND team_id=?`；前端隐藏不算隔离 | `routers/{history,me,itinerary,agents,posts}.py`、`services/{agents,posts}.py`、`tests/test_api.py`、`test_console_agents.py`、`test_agent_identity.py` |
| I10 | 匿名不落库 | M2（存储）/ M1（cookie） | `save_session(user_id=None)` 只写进程内存（TTL 1 小时）；匿名不签发 cookie；`analytics.track` 无 `user_id` 直接 return；`events.user_id NOT NULL` 结构约束 | `conversation/store.py`、`services/analytics.py`、`app/core/db.py`、`tests/test_api.py`、`test_orchestrator.py` |
| I11 | 事件不存原文 | M7 | `track` payload 只记 `text_len`/`turn`/`stops_count`/`motivation`/`hours`/`action` 等结构化字段，不记对话原文；`/api/analytics/report` 不返回原文 | `services/analytics.py`、`routers/chat.py`、`tests/test_analytics_robustness.py`、`docs/design/DESIGN-user-system.md` §2.3 |
| I12 | 外部凭据脱敏 | M5 | `_public` 不回传 `auth` 明文（置空 + `has_auth`）；`ExternalAgent._redact` 从降级 `reason` 移除完整 `auth` 与凭证段；HTTPError 正文最多 200 字符后再脱敏；响应超限不写原文进 reason | `services/agents.py`、`agent_runtime.py`、`tests/test_external_agent_hardening.py`、`test_console_agents.py` |
| I13 | 城市 `(名称, 城市)` 隔离 | M3（数据/查询）/ M4（候选） | `transport`/`crowd_index` 按 `(attraction_name, city)` 关联；`recommend`/`build_candidates`/`_resolve_plan_city` 限定城市，同名景点数据不串；推荐未知城市返回空不跨城回退 | `services/{cities,recommend}.py`、`itinerary_flow.py`、`tests/test_multicity.py` |
| I14 | 默认测试零真实外部调用 | F0 | 离线全量命令不触网；测试以假 LLM/opener 注入；`conftest.py` 默认库隔离；运行前后 `data/wtt.db` 不存在或字节不变；真实 LLM 脚本单独手动运行 | `tests/conftest.py`、`baseline-evidence.md`、`polish-evidence.md` T032/T034、C8 |

---

## 7. 三条轻量开发者旅程导航

### 7.1 核心平台贡献者

| 维度 | 内容 |
|---|---|
| 入口 / 前置条件 | Python 3.13+ 与 uv、Node 20+ 与 pnpm；`uv sync --frozen --extra dev`；`cd web && pnpm install --frozen-lockfile`；无 `.env` 时按 `README.md` §1 生成（`SECRET_KEY` 缺失拒绝启动）；跑离线测试不需要真实 LLM key；公开仓库不含 `data/wtt.db`，首次启动建空库 |
| 关键步骤与触点 | ① 跑基线：`pytest tests/ products/miniapp/mvp/tests/ -q` + `node --test web/tests/walks.test.js`；② 准备数据：北京 `python -m app.scripts.import_data`（需 `.research/` 原始文件）或成都 `python -m app.scripts.import_chengdu`（未配 `AMAP_KEY` 只导名录）；③ 启动 `scripts\start.bat` 或 `uvicorn app.main:app --port 8100`，前端开发 `cd web && pnpm dev`（5173 代理 `/api`）；④ 按 §3 模块卡与 §4 写者矩阵认领写域；改代码后 `scripts\kill.bat` 再重启；⑤ 改接口先同步 OpenAPI baseline，改前端先 `pnpm build`；⑥ 提交前跑全量离线并 `git status` 确认写域 |
| 常见卡点与排障方向 | 启动报缺少 `SECRET_KEY` → 写入 `.env`；页面 200 但功能旧 → 端口被旧进程占用，`scripts\kill.bat`；空库无推荐/无法生成 → `/api/stats` 看 `attractions` 数并导数据；`GLM_API_KEY` 未配置 → `/api/chat` 不可用、`chat_configured=false`，前端可编辑/复制需求；误建 `data/wtt.db` → 确认 `tests/conftest.py` autouse 隔离在（002 F0 已修，旧 `test_agent_runtime.py` 曾建 0 字节库）；构建后仍是旧页面 → 检查 `WTT_FRONTEND_DIST`/`web/dist` 并重启后端 |
| 完成 / 验证信号 | 全量离线 573 passed（2026-12-24 快照）+ Node 4 pass + `pnpm build` 成功 + `Test-Path data/wtt.db` 为 False；契约测试 `test_openapi_contract.py`/`test_frontend_contract.py` 通过；改动文件全在认领写域 |
| 对应模块 | F0（主）；按改动落点对应 M1–M8；数据/契约触点 M3/F0 |

### 7.2 机构接入开发者（文旅局 / agency）

| 维度 | 内容 |
|---|---|
| 入口 / 前置条件 | 平台运行在 8100；在 `/login` 注册 `agency`（自动建 team），或 `person` 在 `/me` 升级为 agency（不锁定）；`/console` 仅 `role=agency` 可进；自建智能体需平台配置 `GLM_API_KEY`；外部智能体需对方提供 `http/https` 调用地址、可选 `Authorization` 凭证与协议（`generic`/`dify`；Coze 未实测） |
| 关键步骤与触点 | ① 登录 agency 拿到 `org_id`（team）；② `/console` 创建智能体：填名称、覆盖地区（`region` 必填，是路由唯一依据）、描述，选 `builtin`（填 prompt）或 `external`（填 endpoint/auth/protocol）；③ 保存后发布：`builtin` 需 prompt+region，`external` 需合法 endpoint+region；④ 用户在 `/chat` 提到该地区且不是排/改行程意图时，`should_delegate` 路由到该智能体；⑤ 更新/删除仅限本 team；⑥ 查看 `/api/agents/protocols`、`/api/agents` 列表与对话 `delegated_to` 来源 |
| 常见卡点与排障方向 | 创建/更新 400「调用地址仅支持 http/https 且需包含主机名」→ 检查协议与 hostname（`file:`/`ftp:`/`javascript:`/`data:` 被拒）；发布 400 → 按错误项补 region/prompt/endpoint；智能体答不出/超时 → `degraded=true` 自动退回本地回复，检查对方服务、20 秒超时、响应是否超 1 MiB、HTTP 错误正文（最多 200 字符且已脱敏）；凭证看不到明文 → 设计即不回传（只显示 `has_auth`）；问行程仍由平台回答 → 外部智能体不接管本地行程；Coze 协议未实测，先用 generic/Dify；私网/回环地址限制尚未评审（Backlog） |
| 完成 / 验证信号 | 发布返回 `{"ok": true}`；`/chat` 问地区问题回复带 `delegated_to`（name/team/region/kind），问「帮我排一天行程」仍由本地引擎回答；跨 team 访问返回 404；`tests/test_agent_*`、`test_external_agent_hardening.py` 通过 |
| 对应模块 | M5（主）、M1（账号/团队）、M2（对话接管判定）、M6（来源展示）、F0（db/契约） |

### 7.3 下游 / 替代前端集成开发者

| 维度 | 内容 |
|---|---|
| 入口 / 前置条件 | 两类下游：① 替代前端：产出 7 个 HTML 入口 + `assets/`，用 `WTT_FRONTEND_DIST` 指向目录（相对按项目根、绝对原样），后端零改动；② 小程序/讲解端：参考 `products/miniapp/mvp/`，`start.sh` 起平台 8101/景区代理 8200/模拟器 3401，演示账号见 `mvp/README.md`，不占主项目 8100 |
| 关键步骤与触点 | ① 替代前端：先读 `tests/test_openapi_contract.py` 与 baseline 确认接口字段，按 7 页文件名构建，`WTT_FRONTEND_DIST=... uvicorn app.main:app --port 8100` 验证；② 下游 context：`POST /api/auth/login` 取 token → `GET /api/auth/verify` 探活（失效 `{valid:false}` 静默退回登录）→ `GET /api/context?token=` 取 `wtt.context/v0.2`；③ 直接使用 `injected_system_prompt` 作为讲解 system prompt，`profile`/`abstract` 为结构化概括；④ 直接复用 `wtt_core.profile`/`wtt_core.auth` 公开符号，不 import `app.*` 私有符号 |
| 常见卡点与排障方向 | 后端没加载新前端 → 确认 `web/dist` 或 `WTT_FRONTEND_DIST` 存在且 7 页齐全并重启；登录态丢失 → 前端 `fetch` 必须 `credentials:'include'`；导出里找不到 `summary`/原话 → 设计即不导出（D1，无参数可开）；列表字段异常/含占位词 → 走 `normalize_profile`（002 US5 已加固），不要自行拆字符串；prompt 注入风险 → 用 `sanitize_context_text` 与 `build_system_prompt`，不要绕过；`/api/context` 目前是 MVP fixtures + 内存 token，生产集成需换真实会话数据与持久 token；Coze 未实测 |
| 完成 / 验证信号 | 替代前端 7 页可访问且 `test_frontend_contract.py` 通过；`/api/context` 返回 `schema: wtt.context/v0.2` 且 `profile` 无 `summary`，`injected_system_prompt` 中真实 BEGIN/END 边界各恰好 1 次；`pytest products/miniapp/mvp/tests/ -q` 通过（离线 42 项） |
| 对应模块 | M8（主）、F0（7 页契约/`wtt_core` 准入）、M1（`wtt_core.auth`）、M2（`wtt_core.profile` 语义）、M6（参考页面与共享 CSS） |

---

## 8. 文档口径冲突记录表

> 只记录冲突与当前可信口径，不改写归档/调研历史；核对以代码、可重复测试与契约基线为准。

| 编号 | 冲突点 | 文档说法 | 当前证据口径 | 影响 | 建议核对位置 |
|---|---|---|---|---|---|
| X1 | 前后端形态 | `docs/decisions.md` D-001「不做前后端分离，Jinja2 + 原生 JS，无构建链」；`DESIGN.md` §六仍列同句，§八已按 D-009 更新 | D-001 已被 **D-009**（2026-12-03）修订：前端独立 `web/` + Vite MPA，生产单进程同源托管 `web/dist`，无 dist 时回落 Jinja2；`PROJECT-OVERVIEW.md` 已注修订 | 新人可能误以为无构建链、改模板即生效或忽略 `pnpm build` | `docs/decisions.md` D-009、`web/README.md`、`app/routers/pages.py`、`app/core/config.py`、`tests/test_frontend_contract.py` |
| X2 | 支持城市 | `README.md` §已知限制「仅北京：其他省份数据未接入」；`DESIGN.md` §二「其他省份真实数据 不做」 | 已支持多城市导入：`README.md` §7 零改代码接入、`app/scripts/import_chengdu.py` 成都名录随仓库、`app/services/cities.py` 从库算、`tests/test_multicity.py` 多城市隔离、`PROJECT-OVERVIEW.md` 列北京/成都；但公开仓库不含 `data/wtt.db`，空库城市列表为空 | 误判支持范围，或以为开箱即有成都数据 | `README.md` §1/§7、`app/scripts/import_chengdu.py`、`app/services/cities.py`、`tests/test_multicity.py`、`PROJECT-OVERVIEW.md` |
| X3 | 目录索引路径 | `docs/README.md`「该先读的」写 `DESIGN-*.md`（看似 docs 根）；根 `README.md` 文档索引未列 `INFORMATION-ARCHITECTURE.md`/`NAVIGATION-AND-TAGS.md` | 6 篇既有设计文档加本文档共 7 行，实际全在 `docs/design/`（`git ls-files docs/design`）；`docs/README.md`「设计文档」表用 `design/...` 路径，既有 6 篇加本文档路径均正确 | 按 `docs/DESIGN-*.md` 找不到文件，或漏读两篇设计文档 | `docs/README.md`「设计文档」表、`git ls-files docs/design`、根 `README.md`「文档索引」 |
| X4 | 测试是否触碰真实库 | `README.md` §8「不碰真实数据库」 | 002 前单独运行 `tests/test_agent_runtime.py` 会创建 0 字节 `data/wtt.db`（`baseline-evidence.md` T001 补充缺陷）；002 F0 在 `tests/conftest.py` 加 autouse `_isolated_default_db` 后成立，收口 `Test-Path data/wtt.db` 为 False | 旧口径在 002 前不成立；若回退/绕过 `conftest.py` 隔离会污染仓库 | `tests/conftest.py`、`specs/002-core-quality-hardening/baseline-evidence.md`、`polish-evidence.md` T034 |
| X5 | 测试数量 | `PROJECT-OVERVIEW.md`「316 项 pytest 全绿」；`DESIGN.md` §十一「316 项」；`products/miniapp/mvp/README.md`「主项目 pytest -q 275 项」 | 2026-12-24 离线快照 573 passed（基线 318 + 002 新增 255）；数量随提交变化，仅作快照 | 数字过期，易被当作承诺或验收标准 | `polish-evidence.md` T032、实际命令输出 |
| X6 | 事件种类数 | `README.md` §4「记 11 种事件」；`docs/design/DESIGN-user-system.md` §2.3 标题「11 种」 | `DESIGN-user-system.md` 表格实列 10 行；`app/services/analytics.py` 定义 10 个 `EV_*` 常量，其中 `session_end`、`profile_updated`、`itinerary_modified`、`proposal_accepted`、`proposal_rejected` 无生产触发点（仅 `proposal_accepted` 在 `app/scripts/test_auth.py` 有示例，其余无引用） | 埋点口径与看板预期不一致 | `app/services/analytics.py` 常量、`docs/design/DESIGN-user-system.md` §2.3 |
| X7 | miniapp 字段数 | `products/miniapp/mvp/README.md:120`「FIELD_USE 映射表 13 个字段」 | `prompt_injection.py` 的 `FIELD_USE` 实为 12 个键（含 `summary`，且 `summary` 永不外发） | 文档计数偏差，易误以为有额外字段 | `products/miniapp/mvp/platform/prompt_injection.py`、`polish-evidence.md` 已知残留 |

---

## 9. 典型变更场景速查表

| 场景 | 主责模块 | 协作模块 | 必守契约 / 验证关口 |
|---|---|---|---|
| 单模块算法优化（推荐打分、行程 TSP/剪枝） | M3（推荐）或 M4（行程） | F0（契约测试）、M6（展示回归） | 守行程确定性、排序稳定键、`score_breakdown` 与 `score` 误差 <1e-3、每条至少 1 条理由；验证：模块测试 + 全量离线 + `test_openapi_contract.py` |
| Prompt / 画像策略优化 | M2 | M4（画像消费）、M8（`wtt_core.profile` 共用）、F0（`wtt_core` 准入） | 守两次 LLM 调用、画像先合并再回复、证据校验与占位词清洗、数据边界；验证：`test_profile/policies/orchestrator` + `test_context_hardening.py` + 离线全量（假 LLM） |
| 接口字段变更（新增/改返回） | 对应路由模块（M1/M2/M4/M5/M7） | F0（OpenAPI baseline）、M6（前端）、M8（下游） | 先运行 `--update-baseline` 并评审 diff、通知前端/下游；验证：`test_openapi_contract.py` + 全量离线 |
| 数据库迁移（新增列/表/回填） | F0 | M3（数据口径）、M1/M2/M4/M7（读写） | 只做幂等增量迁移、保留旧列、回填默认值；验证：`test_multicity.py` 迁移用例 + 全量离线 + `app/core/db.py` 哈希评审 |
| 新增页面 / 入口 | F0（`pages.py`、`vite.config.js`、`FRONTEND_PAGES`）+ 页面模块（入口文件/私有 CSS/JS） | M6（共享 CSS）、M1/M5/M7（同域页面） | 7 页契约变更需同步 `FRONTEND_PAGES`/`vite.config.js`/baseline 哈希评审，缺页不得静默回落；验证：`test_frontend_contract.py` + `pnpm build` |
| 外部服务接入（新智能体协议/外部 API/模型） | M5（外部智能体）或 F0（`llm.py`/配置） | M2/M4（调用方）、M1（团队）、M8（下游） | `llm.py` 唯一写入 F0；外部地址 `http/https`、响应 ≤1 MiB、`auth` 脱敏、失败降级不抛、默认离线零真实调用；验证：注入 fake opener/LLM 的模块测试 + 全量离线 |
| 下游上下文导出（`/api/context` / prompt 注入） | M8 | F0（`wtt_core` 准入）、M1（auth）、M2（profile 语义） | 不导出 `summary`/原话、列表规范化不拆字、`sanitize_context_text` 边界与 200 字符上限、prompt 边界各 1 次；验证：`products/miniapp/mvp/tests/`（离线）+ `test_profile.py` |
| 行为分析 / 看板口径变更 | M7 | M1/M2/M4（埋点调用方）、F0（db） | 匿名不落库、事件不存原文、`days` 归一 1..3650、脏 JSON 不崩、`ADMIN_TOKEN` 鉴权；验证：`test_analytics_robustness.py` + `test_api.py` |

---

## 10. 证据索引

| 路径 | 用途 |
|---|---|
| `README.md`、`DESIGN.md`、`PROJECT-OVERVIEW.md`、`CONTRIBUTING.md`、`docs/decisions.md` | 操作手册、总体设计、对外说明、协作与依赖、决策记录 |
| `docs/README.md` | docs 总索引与写作约定 |
| `docs/design/DESIGN-conversation-itinerary-loop.md`、`DESIGN-three-pages.md`、`DESIGN-user-system.md`、`sse-streaming-design.md` | 对话-行程闭环、三页式与身份、用户系统与行为分析、SSE 实验方案 |
| `specs/002-core-quality-hardening/baseline-evidence.md` | 002 离线基线、契约冻结 SHA-256、补充缺陷 |
| `specs/002-core-quality-hardening/polish-evidence.md` | 002 收口回归、零副作用、写域与 Backlog |
| `specs/002-core-quality-hardening/data-model.md`、`contracts/quality-hardening-contracts.md` | 002 输入输出约束与 C1–C6 契约 |
| `app/main.py`、`app/core/*`、`app/routers/*`、`app/services/*`、`wtt_core/*` | 生产实现事实源 |
| `tests/conftest.py`、`tests/test_openapi_contract.py`、`tests/test_frontend_contract.py`、`tests/baseline/openapi-baseline.json` | 测试隔离与契约基线 |
| `tests/test_*.py`、`products/miniapp/mvp/tests/*` | 各模块离线回归测试 |
| `web/README.md`、`web/vite.config.js`、`web/src/*`、`web/tests/walks.test.js` | 前端构建、7 页入口、精选路线与 Node 测试 |
| `products/miniapp/mvp/README.md`、`mvp/platform/server.py`、`mvp/platform/prompt_injection.py`、`products/miniapp/DESIGN.md` | 下游 context 契约与 prompt 注入约束 |
| `experiments/ux-refactor/`、`experiments/genui-probe/`、`spike_sse_stream/`、`web-classic/` | 实验/过程档案，不属生产写域；`web-classic/` 暂时归档、不参与活跃开发与 CI |
| `.github/workflows/verify.yml`、`scripts/{start,dev,kill}.bat` | CI 验证与本地启动脚本 |

> **维护约定**：本文件随代码演进时须同步更新「核验基线」（日期 + 提交）与受影响模块卡/矩阵；改接口或契约基线须先过跨模块评审；不留空泛占位，不修改 `docs/archive/` 与 `docs/research/` 历史。
