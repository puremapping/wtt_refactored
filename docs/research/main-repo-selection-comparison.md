# 主仓库选型对照调研（research-20261228-main-repo-selection）

> 基准：A = `D:\fs\workspace\projects\wtt_refactored_devprojectsystem`（分支 `feat/012-g4-implement`，`origin/main = d89026f`，远端 `https://github.com/puremapping/wtt_refactored`）；B = `https://github.com/weige881/WhereToTravel`（`main` HEAD `ef53738f`，2.1.0）。
> 核实方式：**只读**。本调研子代理无 shell 执行工具，因此**未执行 clone**（未完成 `C:/Users/mengzhe/AppData/Local/Temp/opencode/wtt-compare/where-to-travel` 落点）；改用 GitHub REST API（`git/trees?recursive=1`、`commits`、`pulls`、repo metadata）与 `raw.githubusercontent.com` 直读 B 的原文，对 A 直接读本地文件。未跑构建/测试/服务、未连真模型、未读取 `.env` 或打印任何密钥值。B 的核实范围限于远端 `main` 的公开文件与 API 元数据，不含本地运行行为。
> 「实测/原文」指本次直接读到的文件内容；「推断」均已显式标注。

---

## 一、九维度对照主表

| # | 维度 | A（ours · wtt_refactored） | B（theirs · WhereToTravel 2.1.0） | 对合并/迁移的含义 |
|---|---|---|---|---|
| 1 | **技术栈与语言** | Python ≥3.13 + FastAPI + SQLite（`app/core/db.py`）+ Jinja2 回落模板 + Vite 5 MPA（原生 JS/CSS、Leaflet 1.9.4）；`pyproject.toml` version `0.8.0`，uv 锁定；`web/package.json` 仅 vite + leaflet | Node ≥22.13 内置 `http`/`node:sqlite`、`server/*.mjs` + React 19 / TypeScript / Vite 7 SPA（`src/*.tsx`）；`package.json` version `2.1.0`；随仓提交 `dist/` 构建产物与 20.5 MB 单文件离线 HTML | **不可文件级合并**：语言、运行时、Web 框架、状态管理均不同。只能按「功能/数据/设计资产移植」或「整体换基座（前端适配 7 入口、后端重写 API）」两条路走 |
| 2 | **数据模型与数据资产** | 单库 SQLite 20+ 表（`attractions`/`transport`/`crowd_index` 带 `city` 列，用户/会话/事件/团队/智能体/帖子/评论/证据/信源反馈/长期记忆）；**公开仓不含 `data/wtt.db` 与 `.research/`**；随仓含成都 A 级名录 103 行（无坐标/票价/交通/人流，`manifest.json` 显式标注缺失）+ `data/evidence/demo-samples.json`（成都示例证据）+ 3 张原创插画；README 记载原项目北京统计 315 景区/218 门票/216 交通/217 人流、12 数据集 119,518 行（**不在仓内**） | 无 SQLite 业务库入仓（本地 `.local/beijing/journey.sqlite` 6 表：`users/sessions/journeys/feedback/agencies`）；地点与资料以 JSON 静态资产入仓：`data/beijing.json`（38 处，含坐标/tags/aliases/开放时长/票价/风险/来源链接）、`evidence.json` 36.8 KB、`photos.json`、`maps.json`、`stations.json`、`wide.json`、`language.json`、`experiment.json`；38 张 Wikimedia 实景照片 + 2 张本地底图 + Noto Sans SC 字体 + `docs/地点资料索引.md` | A 强在**多城关系型数据模型、用户/证据/记忆持久化**；B 强在**开箱即用的北京 38 处结构化资料、实景照片、口碑与底图**。两库表结构/字段完全不同，需做数据映射而非直接拷库 |
| 3 | **许可与授权** | **根 LICENSE：未找到**；GitHub repo `license: null`。README §License 原文：课程作业项目；数据来自北京市公共数据开放平台（注明来源）；行程编排思路参考 ITINERA（GPL-3.0）。**第三方素材许可清单文件：未找到**（`web/chat.html` 有 Leaflet 许可说明槽、`web/src/place-images.js` 要求 `author/license/licenseUrl` 元数据，但未找到随仓署名清单） | **根 LICENSE：未找到**；GitHub repo `license: null`。有 `docs/THIRD-PARTY-NOTICES.txt`（React 19.3.1 MIT、scheduler 0.28.0 MIT、lucide-react 0.562.0 ISC、Noto Sans SC OFL 1.1）、`public/fonts/OFL.txt`、`docs/视觉素材.md` 逐张列出 38 张 Wikimedia 照片作者与 CC BY / CC BY-SA / CC0 许可及底图 OpenFreeMap/ODbL 1.0 署名 | **硬门槛**：两仓库自身代码均**未找到**开源授权文件，跨仓库复制代码/文案/素材缺少明确许可依据；B 的第三方与图片许可链可核查且含 **CC BY-SA**（相同方式共享），A 的第三方清单缺失。需人/法务确认授权后再迁移（推断：直接整目录合并的许可风险高于单方向经授权移植） |
| 4 | **API 契约与前端耦合** | FastAPI 自动生成 OpenAPI；`tests/baseline/openapi-baseline.json` 冻结 **50 个路径键**（6 页面 + 44 API 操作），契约测试守基线；前端 7 个 HTML 入口 + `assets/` 写死在 `tests/test_frontend_contract.py`，`WTT_FRONTEND_DIST` 可换构建产物目录；`/api/chat` 9 字段响应契约 | 手写 `http` 路由，约 **22 个 `/api/*` 端点**（`/api/health`、`/api/bootstrap`、`/api/me`、`/api/agency`、`/api/chat`、`/api/preview`、`/api/consent(/discard)`、`/api/weather`、`/api/latest`、`/api/agency/{draft,test,publish,unpublish}`、`/api/preferences`、`/api/trips/{save,remove}`、`/api/feedback`、`/api/upgrade`、`/api/register`、`/api/login`、`/api/logout`）；单页 React，`/api/bootstrap` 一次性下发全部地点/地图/状态字典，**无 OpenAPI** | 契约形态不兼容：A 的 `/api/chat` 为多轮会话+画像+tool_calls 语义，B 为 `text+state+action` 状态机语义。以 A 为基座移植 B 前端需重写 React 数据层以适配 A 的 44 个 API 与 7 入口；以 B 为基座则 A 的 14 个前后端契约模块（证据/反馈/记忆/机构测试台等）几乎全部重写 |
| 5 | **工程门禁与验证资产** | `.github/workflows/verify.yml`（PR + dispatch，Python 3.13 / Node 20 / pnpm 9，先 build 再 `pytest tests/ products/miniapp/mvp/tests/` + `node --test web/tests/*.test.js`）；68 个 pytest 文件 + 3 个小程序 pytest 文件，`.pytest_cache/v/cache/nodeids` 缓存 **2116 个用例节点**；PR #26 记录「全量 pytest 2053 passed、Node 129/129、前端与 OpenAPI 契约 14/14」（与缓存存在口径差异）；10 个 `web/tests/*.test.js`；宪法 v1.1.0 规定三层测试（CI 离线 / 真实模型人工验收 / 真实验证离线回放） | **未找到 CI 配置**（远端树无 `.github/`）；`npm test` 跑 6 个 `tests/*.test.mjs`（api/dialogue/everyday/integrations/planning/ratings）；`npm run evaluate` 7×24+12 本地策略回放；`npm run test:browser` 3 个 Playwright 脚本（`ui-smoke.mjs` 等）；`tests/manual/manual-cases.mjs` + `人工验收/行遇-人工全量测试清单.md` **288 项 / 18 模块**人工验收 + 课堂盲评页。无真实模型调用默认的自动化门禁 | A 的自动化门禁与契约回归密度显著更高、可直接沿用（若以 A 为基座）；B 的 288 项人工验收、策略回放、浏览器 smoke 与盲评页是**产品级验收资产**，不绑定语言但需按新基座逐项重跑与改写期望值 |
| 6 | **独有能力的重写成本** | 多源证据（007）、在线 Tavily 搜索（008）、信源反馈防茧房（009）、长期记忆候选与自动提取（010）、机构测试台与双轨智能体（003）、G4 卡片/时间线地图/确认锁（012）、城市数据包与多城隔离（006）、对话引导策略与模拟门禁（004）、已获知信息/画像纠正（005）、社区帖子/看板/小程序 | 策略实验室与随机盲评（7 种问法 7×24+12、评分权重敏感性、40 组口语难例、独立课堂盲评页）、离线 20.5 MB 单文件全功能体验、北京 38 处实景照片/口碑/出处与地点手记、机构演示工作台（`demo://guide/invalid/slow`、草稿-测试-发布与失败保旧版）、天气 Open-Meteo、PNG/ICS 导出 | 详见 §三「不可放弃清单」及 §四逐项标注（直接搬 / 改造搬 / 重写） |
| 7 | **产品定位与范围** | 「动机驱动 + 真实数据交叉」的旅游决策平台，目标多城市（城市名由 DB 现算，文档称「零改代码接入第二城」）；个人/文旅局双身份、社区内容与数据看板；当前随仓实际数据仅成都名录，北京业务数据需外部导入 | 「行遇 · 北京」低压力对话式出行助手，明确**本地课堂原型、只覆盖北京 5 区 38 处、一日行程**；多城市扩展未实现（`/api/health` 返回 `cities: 1`）；机构接入默认本机模拟，真实接入需部署者白名单授权，明确「不含真实政府授权」 | 目标范围不同：A 是可扩张的多城平台骨架（但缺开箱数据），B 是封闭但完整可演示的北京课堂产品（但无多城能力） |
| 8 | **部署与依赖成本** | Python 3.13+ / uv / Node+pnpm，构建 `web/dist` 后由 FastAPI 单进程托管（8100）；`SECRET_KEY` 缺失拒绝启动；外部依赖：智谱 GLM（`GLM_API_KEY`，`/api/chat` 真实计费）、高德 `AMAP_KEY`、北京公共数据 key、阿里云百炼 Embedding、Tavily 搜索（选配）；匿名会话内存 TTL 1h、事件不存原文、密钥仅 `.env` | Node ≥22.13，运行时零第三方依赖（仅内置模块），随仓 `dist` 与离线 HTML 开箱可用；`start.cmd` / `npm start` 监听 `127.0.0.1:4282`；默认**本地对话零密钥**；模型默认北邮校内网关 `qwen4-35b-a3b`（`low`），可换智谱 `glm-4.7-flash`；Open-Meteo 天气、付费搜索默认关闭；`AI_MAX_REQUESTS=120` 控量；不把访客原始聊天/画像写库 | B 的部署与课堂演示成本显著更低（单机、零密钥、离线页）；A 的外部服务与密钥面更广，对外服务能力强但需数据导入与配额管理 |
| 9 | **协作与历史** | 远端 95 commits、26 个 PR（#1–#26）、0 stars / 1 fork；作者含 `puremapping`、`Zephyr Vieuna`、`weige881`（PR #1/#17/#23/#24/#25 均由 weige881 提交，#25 关闭未合并，#26 写明「外部 PR #25 已关闭，其代码作为参考基线」）；Spec Kit 001–012 全套 spec/plan/tasks/dispatch + 宪法 v1.1.0 + `docs/decisions.md` + `sessions.md` / `project-plan.md` | 3 commits（均 2026-12-28，作者 `weige881`）、0 PR、0 stars / 0 forks、tag `v2.0.0`；`PRD-REQUIREMENTS.md`、8 份 `docs/` 报告、288 项人工验收清单与策略回放底稿；无 Spec Kit 流程与宪法 | A 已形成多作者 PR 评审与契约治理流程，承接需遵守宪法与 Spec Kit 纪律；B 为单人短历史快照，文档以叙事/验收档案为主，后续承接更依赖原作者 |

---

## 二、每维证据指针

### 维度 1 · 技术栈与语言
- A：`pyproject.toml`（`requires-python >=3.13`、fastapi/uvicorn/jinja2/openai/httpx/openpyxl、pytest、`version = "0.8.0"`）；`web/package.json`（vite ^5.4.10、leaflet 1.9.4）；`app/main.py`（FastAPI 装配 12 个 router）；`web/README.md`（7 个 HTML 入口）；`README.md` §架构。
- B：`package.json`（`engines.node >=22.13.0`、react ^19.2.0、react-dom、lucide-react；devDeps typescript ~5.9.3 / vite ^7.3.0 / esbuild / playwright）；`server/main.mjs`（`node:http`，静态托管 `dist`）；`server/store.mjs`（`node:sqlite` `DatabaseSync`）；`vite.config.ts`、`tsconfig.json`；`src/main.tsx`、`src/conversation.tsx`。
- 证据 URL：<https://github.com/weige881/WhereToTravel/blob/main/package.json>、<https://github.com/weige881/WhereToTravel/blob/main/server/main.mjs>。

### 维度 2 · 数据模型与数据资产
- A：`app/core/db.py`（SCHEMA 21 个 `CREATE TABLE` + 幂等迁移）；`README.md` §接入景区数据 / §数据源（明确「公开仓库不含 `data/wtt.db` 或 `.research/`」）；`data/city-packs/chengdu/manifest.json`（四川省文旅厅名录，transport/crowd_index 标 `missing: true`）；`data/city-packs/chengdu/attractions.csv`（104 行 = 1 表头 + 103 条，坐标/票价/交通列为空）；`data/evidence/demo-samples.json`；`web/src/art/{beihai,hutong,teahouse}.webp`；`docs/research/data-sources-report.md`（12 数据集 119,518 行实测）。
- B：`data/beijing.json`（38 处坐标/标签/别名/时间窗/风险/出处）、`data/evidence.json`（36,767 B）、`data/photos.json`（11,255 B）、`data/maps.json`、`data/wide.json`、`data/stations.json`、`data/language.json`、`data/experiment.json`（168,103 B）；`public/images/*.webp`（38 张）、`public/maps/{jing,jingwide}.webp`、`public/fonts/noto-sans-sc.woff2`；`docs/地点资料索引.md`（32,776 B）；`server/store.mjs`（6 张本地 SQLite 表）。
- 证据 URL：<https://github.com/weige881/WhereToTravel/tree/main/data>、<https://github.com/weige881/WhereToTravel/blob/main/server/store.mjs>。

### 维度 3 · 许可与授权（精确证据）
- A 自有代码许可：**未找到** LICENSE 文件；GitHub API <https://api.github.com/repos/puremapping/wtt_refactored> 返回 `"license": null`；本地根目录清单无 LICENSE。
- A 声明原文：`README.md` 末段「License」：「课程作业项目。数据来源为北京市公共数据开放平台（[开放协议](https://data.beijing.gov.cn)），使用时需注明数据来源。行程编排思路参考 [ITINERA](https://github.com/YihongT/ITINERA)（GPL-3.0）。」
- A 第三方/素材许可清单：**未找到**独立文件；仅有 `web/chat.html` 的「Leaflet · 许可说明」UI 槽与 `web/src/place-images.js` 的署名/许可元数据校验（真实图片目录默认空）。`web/src/art/*.webp` 的授权/署名文件**未找到**。
- B 自有代码许可：**未找到** LICENSE 文件；GitHub API <https://api.github.com/repos/weige881/WhereToTravel> 返回 `"license": null`；远端树无 LICENSE。
- B 第三方许可：**原文可核查** <https://github.com/weige881/WhereToTravel/blob/main/docs/THIRD-PARTY-NOTICES.txt>（react 19.3.1 MIT、react-dom 19.3.1 MIT、scheduler 0.28.0 MIT、lucide-react 0.562.0 ISC、Noto Sans SC SIL OFL 1.1）；<https://github.com/weige881/WhereToTravel/blob/main/public/fonts/OFL.txt>。
- B 图片/地图/字体署名：**原文可核查** <https://github.com/weige881/WhereToTravel/blob/main/docs/%E8%A7%86%E8%A7%89%E7%B4%A0%E6%9D%90.md>（38 张 Wikimedia Commons 逐张列作者、原图链接与 CC BY 2.0/3.0/4.0、CC BY-SA 2.0/3.0/4.0、CC0；底图 OpenFreeMap / OpenMapTiles / © OpenStreetMap contributors，ODbL 1.0；原创插画 `public/lake.webp`、`public/shore.webp` 声明为生成原创，未单列许可条款）。
- 跨作者归属线索：B 仓库 owner `weige881`（GitHub user id 366615501）与 A 的 PR #25 作者为同一账号；A 的 PR #1（merged, commit `58eb3c0`）、#17（commit `f9e5787`）、#23/#24（commits `9addd54`/`86e12fd`）、#25（closed unmerged）亦为 `weige881`；A 的 PR #26 正文写明「外部 PR #25 已关闭，其代码作为参考基线」。来源：<https://api.github.com/repos/puremapping/wtt_refactored/pulls?state=all&per_page=100>。
- **推断（非原文）**：两仓均无自有代码 LICENSE，跨仓代码/文本复用缺少明确授权前提；B 的 CC BY-SA 图片派生与 ODbL 底图在再分发时须保留署名与相应许可条件。

### 维度 4 · API 契约与前端耦合
- A：`tests/baseline/openapi-baseline.json`（50 个路径键，含 `/api/chat`、`/api/evidence*`、`/api/evidence/feedback*`、`/api/evidence/priorities`、`/api/memories*`、`/api/agents*`、`/api/session/{sid}/known-info`、`/api/session/{sid}/corrections`）；`tests/test_openapi_contract.py`、`tests/test_frontend_contract.py`；`app/main.py`；`web/README.md` §换掉整个前端；`.env.example` 中 `WTT_FRONTEND_DIST` 说明；`CONTRIBUTING.md`。
- B：`server/main.mjs` 的 `onRequest` 分支即完整端点清单；`src/transport.ts`（前端请求封装）；`src/model.ts`、`src/context.ts`；`tests/api.test.mjs`（15,283 B）。
- 证据 URL：<https://github.com/weige881/WhereToTravel/blob/main/server/main.mjs>、<https://github.com/weige881/WhereToTravel/blob/main/src/transport.ts>。

### 维度 5 · 工程门禁与验证资产
- A：`.github/workflows/verify.yml`；`.specify/memory/constitution.md` §IV 与 §Development Workflow & Quality Gates 第 6 条（v1.1.0）；`tests/` 下 68 个 `test_*.py` + `tests/conftest.py` + `tests/baseline/openapi-baseline.json` + `tests/sim-output/summary.json`；`products/miniapp/mvp/tests/` 3 个 py 文件；`web/tests/` 10 个 `*.test.js`；PR #26 验证记录（<https://github.com/puremapping/wtt_refactored/pull/26>）；`.pytest_cache/v/cache/nodeids` 2116 个节点（本地缓存，非本次实跑）。
- B：`package.json` scripts（`test`/`evaluate`/`test:browser`/`manual`/`check`）；`tests/*.test.mjs`（6 个）；`tests/browser/{ui-smoke,verify-manual-latest,verify-panel}.mjs`；`tests/manual/{manual-cases.mjs,manual-build.mjs,manual.html}`；`人工验收/行遇-人工全量测试清单.md`（288 项 / 18 模块 A–R）；`人工验收/行遇-逐项验收.html`、`行遇-课堂盲评.html`；`scripts/evaluate.mjs`、`scripts/check-language.mjs`、`scripts/score-blind.mjs`；`reports/strategy/simulation.json`（212,356 B）。CI 配置文件：**未找到**。
- 证据 URL：<https://github.com/weige881/WhereToTravel/blob/main/%E4%BA%BA%E5%B7%A5%E9%AA%8C%E6%94%B6/%E8%A1%8C%E9%81%87-%E4%BA%BA%E5%B7%A5%E5%85%A8%E9%87%8F%E6%B5%8B%E8%AF%95%E6%B8%85%E5%8D%95.md>。

### 维度 6 · 独有能力的重写成本（抽样对照）
| 能力 | 所在 | 若迁往另一侧的成本判断（**推断**，基于实现语言/耦合抽样） |
|---|---|---|
| 多源证据模型 + 交叉验证（007） | 仅 A | 改造搬：表/API/UI 契约清晰，可迁 B 的 JSON 资料模型，但 17 列 schema 与 6 个 API 要重写 |
| 在线 Tavily 搜索 + 引用规范化（008） | 仅 A | 改造搬：服务端适配器与降级码与 FastAPI 解耦度较高，迁 Node 需重写适配/闸门/前端事件 |
| 信源反馈与优先级学习（009） | 仅 A | 改造搬：纯函数权重公式可移植，存储/API/前端需重写；B 已有简化版 `weights` 与 `preferred` 可对接 |
| 长期记忆候选与自动提取（010） | 仅 A | 重写：2 张表 + 7 个 HTTP 操作 + 敏感闸 + 自动提取钩子，强依赖 A 的 chat/用户体系 |
| 机构测试台与双轨智能体（003） | 仅 A | 重写：依赖 `teams`/`agents` 表与 7 个 agents API；与 B 的机构演示工作台定位重叠但协议不同 |
| G4 对话卡片 / 时间线地图 / 确认锁（012） | 仅 A（PR #25 为 B 作者提供的参考基线） | 改造搬：原生 JS/CSS 实现，可迁 React 但需重写组件；PR #25 源码来自同一作者，可核查复用授权后作为桥梁 |
| 城市数据包规范与多城隔离（006） | 仅 A | 改造搬/重写：规范文档与校验器可借鉴，B 全链路写死北京单城（`cities: 1`），改造面大 |
| 已获知信息 / 画像纠正 / 引导模拟（004/005） | 仅 A | 重写：与 `conversation` 包和 OpenAPI 强耦合 |
| 策略实验室、7 问法盲评、评分权重敏感性、40 组口语难例 | 仅 B | 改造搬/重写：`experiments/*.mjs` 与 `data/experiment.json` 为 JS/JSON 资产，数据可直接搬，回放引擎需按 A 的对话/推荐接口重写或保留独立 Node 进程 |
| 离线 20.5 MB 单文件体验 | 仅 B | 直接搬（独立 HTML 文件，无后端依赖；但含 B 的照片/底图/字体，许可链见维度 3）；若要与 A 功能同步须长期双维护 |
| 北京 38 处实景资料、照片、口碑与出处 | 仅 B | 直接搬数据/素材（须保留 CC/ODbL 署名与 BY-SA 条件）；导入 A 需写适配脚本把 `beijing.json`/`evidence.json` 映射进 `attractions`/`evidence_records` |
| 机构演示工作台（`demo://` 三态、草稿-测试-发布保旧版、真实 HTTPS 白名单） | 仅 B | 改造搬：概念可映射到 A 的 agents 测试台，协议与安全边界（一次性同意/5 分钟凭据/CSP）需重写 |
| Open-Meteo 天气、PNG/ICS 导出、主动机确认锁 | 仅 B | 改造搬：前端能力，A 已有 `/api/chat`/行程结构，需按 A 接口重接 |
| 社区帖子/点赞/评论/消息、数据看板、微信小程序 | 仅 A | 重写/放弃：B 无对应用户资产与身份模型 |

### 维度 7 · 产品定位与范围
- A：`README.md` 开头与 §7「接入第二座城市（零改代码）」、§已知限制（「仅北京：其他省份数据未接入（管线已就绪）」）；`data/city-packs/chengdu/manifest.json`；`docs/design/DESIGN-city-data-pack.md`；`app/services/cities.py`。
- B：`README.md`「选择测试版本」「机构接入」「使用边界」；`PRD-REQUIREMENTS.md`；`server/main.mjs` `/api/health` 返回 `cities: 1, region: '北京', places: 38`；`docs/机构接入.md`（「当前实现使用部署级授权码…不含真实政府授权」）。
- 证据 URL：<https://github.com/weige881/WhereToTravel/blob/main/README.md>、<https://github.com/weige881/WhereToTravel/blob/main/PRD-REQUIREMENTS.md>。

### 维度 8 · 部署与依赖成本
- A：`README.md` §1/§2/§6；`scripts/{start,kill,dev}.bat`；`app/core/config.py`；`.env.example`（10 组外部/本地变量，仅列键名，不含值）；`docs/research/data-sources-report.md`（北京平台 key 为滚动值、高德日配额 5000/POI 100）。
- B：`README.md`「先打开体验」「模型与隐私」；`start.cmd`；`scripts/start.mjs`、`scripts/import-campus.mjs`、`scripts/check-campus.mjs`；`.env.example`（`AI_PROVIDER=bupt`、`BUPT_MODEL=qwen4-35b-a3b`、`BUPT_EFFORT=low`、`ZHIPU_MODEL=glm-4.7-flash`、`ENABLE_WEB_SEARCH=false`、`AI_MAX_REQUESTS=120`、`PORT=4282`）；`docs/模型实测报告.md`（40 次北邮请求 36 次业务通过、43,853 tokens；按 1:1 结算 20 组联调约 16.5 万 tokens；智谱 GLM-4-Flash-250414 / GLM-4.7-Flash 官方价表列为免费，Search-Std 0.01 元/次；校内余额/倍率不可从 `/models` 获取）。
- 证据 URL：<https://github.com/weige881/WhereToTravel/blob/main/docs/%E6%A8%A1%E5%9E%8B%E5%AE%9E%E6%B5%8B%E6%8A%A5%E5%91%8A.md>。

### 维度 9 · 协作与历史
- A：GitHub 95 commits / 26 PR / 0 stars / 1 fork（`https://github.com/puremapping/wtt_refactored`）；`specs/001-*` 至 `012-generative-ui`（12 个目录，008 有两个历史目录）；`.specify/memory/constitution.md`（v1.1.0）；`docs/decisions.md`、`docs/README.md`、`CONTRIBUTING.md`、`sessions.md`、`project-plan.md`；本地 `.git/logs/HEAD`。
- B：GitHub API 3 commits（2026-12-28 10:29/10:36/10:41 UTC，全为 `weige881`）、0 PR、0 stars / 0 forks、`created_at 2026-12-28T10:27:24Z`；`PRD-REQUIREMENTS.md`、`docs/` 8 份文档、`人工验收/` 3 份档案。
- 证据 URL：<https://api.github.com/repos/weige881/WhereToTravel/commits?per_page=100>、<https://api.github.com/repos/weige881/WhereToTravel/pulls?state=all&per_page=100>。

---

## 三、不可放弃清单

### 只能在 A（B 无对应实现，换到 B 等于从零建设）
1. **OpenAPI 基线 + 50 个路径契约 + 7 前端入口契约 + CI 门禁**（`.github/workflows/verify.yml`、2116 用例缓存、PR #26 证据）。
2. **多城数据模型与隔离**（`attractions`/`transport`/`crowd_index` 的 `city` 组合键、城市包校验/导入规范与成都示范包）。
3. **多源证据 → 在线搜索 → 信源反馈 → 长期记忆**完整证据与用户偏好管线（007–010 四套表/API/前端与宪法约束）。
4. **机构智能体测试台与双轨协议适配**（`teams`/`agents`、generic/dify/coze、发布前逐次重测与越权隔离）。
5. **用户/社区/看板/小程序产品面**（账号体系、帖子评论消息、行为事件分析、微信小程序 MVP）。
6. **Spec Kit 治理资产**（001–012 规格、dispatches、宪法 v1.1.0、`docs/decisions.md`、PR 评审历史）。

### 只能在 B（A 无对应实现或对应资产未入仓）
1. **北京 38 处开箱数据 + 38 张 Wikimedia 实景照片 + 本地底图/字体 + 逐项出处/口碑**（`data/*.json`、`docs/地点资料索引.md`、`docs/视觉素材.md`）——A 的公开仓不含北京 `wtt.db`。
2. **20.5 MB 离线单文件体验**（`行遇-离线体验.html`）：零服务、零密钥、零网络的课堂兜底。
3. **策略实验室与盲评资产**（7 问法 7×24+12 回放、评分权重敏感性、40 组口语难例、独立课堂盲评页、`reports/strategy/*`、`tests/manual/` 288 项清单）。
4. **低压力对话文案与本地语义引擎**（`server/understand.mjs`、`server/policy.mjs`、`server/dialogue.mjs`、`server/tone.mjs` 与 `data/language.json`）：「我好累」起步、最多两次主动追问、不出门也是有效决定。
5. **机构演示工作台与一次性同意流程**（`demo://` 三态、草稿/测试/发布保旧版、5 分钟一次性同意凭据、真实 HTTPS 白名单）。
6. **本机零密钥启动体验与北邮模型实测档案**（`start.cmd`、`docs/模型实测报告.md`）。

### 可移植（经授权后按目标基座适配）
- B → A：`data/beijing.json` / `evidence.json` / `photos.json` 结构化为城市包 + 证据记录；图片/底图/字体连同署名许可文件；288 项人工验收清单与 40 组口语难例（改写期望值）；`experiments/` 回放引擎（可作为独立 Node 工具）；离线单文件体验（独立运行，仅同步内容）。
- A → B：城市包规范与多城隔离算法、Tavily 搜索与证据/反馈/记忆的契约与纯函数、机构测试台的安全校验思想、Spec Kit 分层验收与 CI 门禁；`web-classic/` 已归档且与 A 的 PR #1 同源，可作为 B 作者与 A 前端契约之间的历史桥梁（须核对授权）。

---

## 四、按条件的迁移方向建议与代价（不替人拍板）

| 若目标是…… | 建议方向 | 主要代价 / 前置条件 |
|---|---|---|
| **保留多城平台、持续扩充证据/记忆/机构能力，同时把北京 38 处做成开箱体验** | 以 **A 为主仓库**，移植 B 的北京数据/实景素材/离线单文件/策略实验与验收档案 | ① **先解决许可**：两仓均无自有 LICENSE，B 素材含 CC BY-SA / ODbL，需人确认授权与署名保留方式；② 写数据适配层把 B 的 JSON 映射入 A 的 SQLite 城市包与 `evidence_records`（坐标/票价/口碑/来源字段语义不同）；③ 策略实验室与 288 项人工验收需按 A 接口重跑、改写期望值，离线单文件需长期双维护；④ 北京对话文案/低压力策略若要在 A 复现，需按 A 的 FastAPI 编排重写，不能直接搬 `.mjs` |
| **优先保证 2026-12-28 当天的课堂/答辩演示，零密钥、单机可跑、含完整北京实景与盲评** | 以 **B 为主仓库**，按需要挑选 A 的单项能力移植 | ① 放弃 A 的 50 路径 API 契约、2116 用例门禁、多城关系模型、证据/反馈/记忆/社区/小程序，或将其作为**独立参考仓**保留；② 若需多城或在线证据，等于在 Node 单城架构上重建 SQLite 用户/城市/证据层，成本接近重写后端；③ 无 CI 与 Spec Kit 治理，需补质量门禁；④ A 的 Python 资产无法直接文件级合并 |
| **两仓都保留、只做资产层互通（不做单一主仓库合并）** | A 继续平台演进，B 作为「北京内容/实验/离线演示」上游，定期单向同步资产 | 代价最低，但需明确单一真相源与同步责任人，避免 38 处资料、288 项清单在两处各自漂移；仍须先确认跨作者许可 |

### 不确定处与建议下一步
1. **clone 未执行**：本子代理无 shell 工具，B 的结论来自 GitHub API + raw 原文（覆盖完整文件树与关键文件），未在本地运行或核对 B 的动态行为；若需本地实测（如 `npm test`）须由具备 shell 权限的执行者按授权落点 clone 后复核。
2. **许可为当前最大硬门槛**：两仓 `license: null` 且未找到根 LICENSE；建议人先确认 weige881 对 A 与 B 双方代码的授权范围，以及 B 图片 CC BY-SA / 底图 ODbL 1.0 的再分发合规口径，再决定任何移植。
3. **测试规模口径差异**：A 的 `.pytest_cache/v/cache/nodeids` 为 2116 节点，PR #26 正文记 2053 passed、PR #25 记 2108 passed；本报告未实跑 pytest，建议以新环境 `uv run pytest` 实测为准。
4. **A 的北京数据不在仓内**：README 的 315 景区等为原项目导入规模，合并价值评估须以实际可获得的 `data/wtt.db` / `.research/` 为前提；B 的 38 处是唯一随仓可核查的北京实景资产。
