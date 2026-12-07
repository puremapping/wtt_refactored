# CONTRIBUTING.md — 参与者指南

> 面向所有往这个仓库提交代码的人（包括 agent）。
> 讲清楚：项目结构长什么样、依赖怎么走、怎么开分支提交、哪些文件不该推。
>
> 本文由 `COLLAB-DESIGN.md`（wtt_core 共享包设计）扩展而来；
> 本地开发专用的细节见仓库本地的补充说明（不推送远端）。

---

## 一、项目结构（按依赖关系分组）

```
wtt_refactored/                      ← 单仓库、单 git 根
├── app/  wtt_core/  tests/          ← 后端：核心平台（main 的交付物）
├── web/                             ← 前端：Vite 多页应用，产物由后端托管
├── experiments/ux-refactor/         ← 回流 app 的试验田（短期）
├── products/miniapp/                ← 消费 app API 的独立产品（长期）
└── docs/                            ← 设计、调研、素材归档
```

前后端已拆成两个工作区，**可以并行开发**：

| 区域 | 谁改 | 怎么跑 |
|---|---|---|
| `app/` `wtt_core/` `tests/` | 后端线 | `uvicorn app.main:app --port 8100` |
| `web/` | 前端线 | `cd web && pnpm dev`（5173，`/api` 自动代理到 8100） |

**接口是两边唯一的耦合点**，由 `tests/test_openapi_contract.py` + `tests/baseline/openapi-baseline.json` 钉住。改接口必须同步更新 baseline，否则测试红——这是保护前端线的机制，不要绕过。

生产仍是**单进程同源**：`cd web && pnpm build` 生成 `web/dist`，后端启动时自动托管它（cookie、CORS 都不用改）。

**换前端（可插拔）**：后端读构建产物的目录由 `WTT_FRONTEND_DIST` 决定，默认 `web/dist`。新前端只要产出这 7 个文件——`index.html` `chat.html` `me.html` `login.html` `console.html` `console-denied.html` `admin.html` 加 `assets/`——把环境变量指向它即可，后端代码零改动。相对路径按项目根解析，绝对路径原样使用。

```bash
WTT_FRONTEND_DIST=products/my-frontend/out .venv/Scripts/python.exe -m uvicorn app.main:app --port 8100
```

⚠️ 文件名叫 `console-denied.html`（连字符），但回落模板叫 `console_denied.html`（下划线）——契约以连字符为准。缺任何一页，`tests/test_frontend_contract.py` 会失败，不会静默混用两套前端。

三类的区别，动手前先看懂：

| 目录 | 本质 | 依赖方向 | 生命周期 |
|---|---|---|---|
| `app/` | 核心平台 | — | 长期 |
| `experiments/ux-refactor/` | 对 app 的试验性优化 | **流入** app（成功后并回 `app/`） | 短，合并即结束 |
| `products/miniapp/` | 独立下游产品 | **消费** app API（`wtt_core` + 接口） | 长期 |

⚠️ 这不是主从关系，是两个相反的依赖方向：一个往上供，一个往下用。别把它们当成同类子项目。

（2026-11-21 前它们叫 `wtt_ux-refactor/`、`wtt_miniapp/` 等平铺目录；改名对照见历史 timeline。）

---

## 二、依赖关系（wtt_core 共享包）

### 为什么有这个包

子项目原本直接 import 父项目源码，甚至私有符号（如 `_PLACEHOLDER_VALUES`）。后果：父项目改实现 → 子项目静默坏；两人同时改 `app/` → 必冲突。

解法：把**真正无依赖的共享纯逻辑**抽到 `wtt_core/`，谁也不 import 谁的内部实现。

### 准入判据

一个符号要进 `wtt_core`，必须同时满足：
1. 纯计算，不碰 DB、不碰 config、不碰网络
2. 被两个以上项目（父/子）真实使用
3. 不依赖 `app.*` 里的其他模块

不满足的留在原处，按需 import 公开 API（**不 import 私有符号**）。

### 包内容

```
wtt_core/
├── __init__.py
├── profile.py   ← 动机七类、画像字段、占位词清洗、public_profile
└── auth.py      ← hash_password / verify_password（纯 hashlib）
```

**不进 core**：`recommend`（重依赖 DB + city）、router / 业务服务（只有父项目用）。

### 依赖方向

```
app/services/profile.py ─┐
app/services/auth.py    ─┼──► wtt_core（re-export，父项目公开 API）
products/miniapp/       ─┘    └── 直接 import wtt_core，不再 import app.*
experiments/ux-refactor/      └── 诊断脚本仍 import app.services.recommend（合理，重依赖）
```

re-export 的关键：父项目代码继续 `from app.services.profile import ...`，由该模块从 `wtt_core` 导入转发——父项目零改动，子项目走干净接口。

**依赖锁**：`uv.lock` 已入库，所有人装同一套版本。改依赖后要更新它。

---

## 三、怎么提交

### 分支与提交流程

```
1. 在 main 上开分支：git checkout -b <线>/<功能>    如 -b ux/score-fix
2. 提交前先 git status —— 确认待提交的是自己这条线的文件
3. 只 add 明确路径：git add experiments/ux-refactor/ app/services/recommend.py
   ⚠️ 绝不 git add -A —— 曾把另一条线整批提交进自己的 commit
4. commit message 标线：[ux] / [miniapp] / [parent]
5. push 前确保身份：gh auth switch --user puremapping && gh auth setup-git
   （credential manager 常回落到无权限账号，每次新会话可能复发）
```

### 跨线纪律

- 改 `experiments/ux-refactor/` 时，不碰 `products/miniapp/`，反之亦然
- 两条线都改 `app/` 时，后提交的一方 `git pull` 后手工对齐；改动前先 `git status` 确认干净
- 试验田（ux-refactor）的改动**验证成功后才回写 `app/`**，不在实验阶段直接改生产代码

### worktree / 多仓库

- **worktree**：同一仓库的多个检出目录，共用 `.git`；同一分支不能同时检出两次（main 仍只有一条）。本项目**已用** worktree 做多线并行；合并流程见 `CONTRIBUTING.md` 前文「分支与提交流程」。
- **不需要多仓库链**（submodule / 多 remote）——都是同一门课程作业、同一套依赖，单仓库够用。

---

## 四、哪些文件不该推

### 文件地图（谁维护、什么用途）

协作者会读、也会改的文件，各自职责如下——**写内容前先确认该写进哪一份**：

| 文件 | 管什么 | 维护规范 |
|---|---|---|
| `README.md` | **怎么跑起来**：部署、启动、测试、常见问题、维护命令 | 操作步骤变了才改。不写设计理由，不写决策 |
| `DESIGN.md` | **系统怎么设计**：架构图、核心流程、关键决策摘要、已知问题 | 架构或流程变了才改。决策的「为什么否掉 B」写进 `decisions.md`，这里只留一行结论 |
| `PROJECT-OVERVIEW.md` | **对外讲这个项目**：解决什么问题、思路、亮点、做到哪一步 | 答辩/评审向。**只写已落地的事实**，不把规划写成成果；更新时核对数字（测试数/数据量） |
| `CONTRIBUTING.md`（本文件） | **怎么参与**：结构、依赖、提交、文件边界 | 协作方式变了才改 |
| `docs/decisions.md` | **为什么这么决策**：难逆/反直觉/易被重新质疑的选择，含被否方案 | 见下方「决策记录维护规范」 |
| `docs/README.md` | `docs/` 的索引 | 新增/移动 docs 文件时同步 |
| `docs/research/` | 调研报告 | **只追加不改写**；结论被推翻时加新文件并在旧文件顶部标注 |
| `docs/archive/` | 归档 | 冻结，不再更新 |

**四个入口各管一件事，不要混写**：说明「怎么跑」进 README，说明「怎么设计」进 DESIGN，说明「为什么」进 decisions，说明「怎么参与」进 CONTRIBUTING。写错地方会导致同一件事有两个真相源、迟早分叉。

### 决策记录维护规范（`docs/decisions.md`）

**谁可以加**：任何改了核心逻辑的人（人或 agent）。不需要审批，但必须遵守下列判据。

**值得记的（满足任一）**：
1. **难逆** —— 改回来成本高（单仓库 vs 多仓库、不做前后端分离）
2. **反直觉** —— 别人第一反应会做成相反的样子（抽取与回复拆两次调用）
3. **容易被重新质疑** —— 有人已经问过一次「为什么不用 X」

**不该记的**：库版本选择、函数命名、一次性调试方案、临时绕过手段。这些改起来没成本，记了是噪音。

**每条只写三段**：
```
## D-xxx 标题
**决策**：一句话说清选了什么
**为什么**：支撑这个选择的实测证据或约束（不要写「我觉得」）
**被否**：另一个方案 + 一句为什么否掉
```

**不重复正文**：「为什么」若已在代码注释或某份文档里说透，这里只写一句结论并指向那里。

**格式**：编号 `D-001` 递增，不删旧条目。决策被推翻时，旧条目保留并在顶部加一行 `> 已被 D-xxx 取代`，不直接删除——保留认知路径。

### 推到远端

- 代码：`app/` `wtt_core/` `tests/` 及两条线的代码
- 对外文档：`PROJECT-OVERVIEW.md`（答辩向）、`DESIGN.md`、`README.md`、本文件、`docs/archive/REFACTOR_PLAN.md`
- 调研：`docs/research/`、`docs/reference/`

### 不推（本地开发文件，在 `.git/info/exclude`）

- 开发过程管理文件（进度台账、阶段计划、交接记录等）：这类文件用 `.git/info/exclude` 挡在本地，具体清单见仓库本地配置，不在此列举
- 课程作业素材（分镜、实体原型、演示视频等）：私人作业材料，同上不进远端

这些是开发过程管理文件，不是给协作者看的产品/代码。`.git/info/exclude` 只对这个 clone 生效、不随仓库分发。

⚠️ ignore/exclude 只对**未跟踪**文件生效——这些文件已 `git rm --cached` 移出索引，规则才接管。历史里的旧版本清不掉（要 rewrite + force push）。

---

## 五、开发前必跑

```bash
# 环境（后端）
uv sync                                    # 按 uv.lock 装依赖

# 环境（前端，首次或依赖变更）
cd web && pnpm install

# 测试基线（改任何代码前后都跑）
.venv/Scripts/python.exe -m pytest tests/ products/miniapp/mvp/tests/ -q

# 起后端（注意清代理，否则 dial tcp 127.0.0.1:7897 refused）
unset HTTP_PROXY HTTPS_PROXY http_proxy https_proxy ALL_PROXY all_proxy
.venv/Scripts/python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8100

# 起前端开发服务器（另开一个终端；/api 自动代理到 8100）
cd web && pnpm dev                         # → http://127.0.0.1:5173
```

改过代码后必须杀旧进程再起，否则看到的是旧代码在答。

**前端线的日常**：只跑 `pnpm dev`，改 `web/src/**` 即时热更新；要验证生产形态时 `pnpm build` 后重启后端，页面就由 `web/dist` 提供。
