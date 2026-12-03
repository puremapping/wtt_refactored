# CONTRIBUTING.md — 参与者指南

> 面向所有往这个仓库提交代码的人（包括 agent）。
> 讲清楚：项目结构长什么样、依赖怎么走、怎么开分支提交、哪些文件不该推。
>
> 本文由 `COLLAB-DESIGN.md`（wtt_core 共享包设计）扩展而来；
> 本地开发专用的细节见各处的 `CHANGES.local.md`（不推送远端）。

---

## 一、项目结构（按依赖关系分组）

```
wtt_refactored/                      ← 单仓库、单 git 根
├── app/  wtt_core/  tests/          ← 核心平台（main 的交付物）
├── experiments/ux-refactor/         ← 回流 app 的试验田（短期）
├── products/miniapp/                ← 消费 app API 的独立产品（长期）
└── docs/                            ← 设计、调研、素材归档
```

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

- **worktree**：同一仓库的多个检出目录，同一分支不能同时检出两次（main 仍只有一条）。现在不建议开；真要并行，各自 clone 即可（天然隔离）。
- **不需要多仓库链**（submodule / 多 remote）——都是同一门课程作业、同一套依赖，单仓库够用。

---

## 四、哪些文件不该推

### 推到远端

- 代码：`app/` `wtt_core/` `tests/` 及两条线的代码
- 对外文档：`PROJECT-OVERVIEW.md`（答辩向）、`DESIGN.md`、`README.md`、本文件、`docs/archive/REFACTOR_PLAN.md`
- 调研：`docs/research/`、`docs/reference/`

### 不推（本地开发文件，在 `.git/info/exclude`）

- PMS 文档家族：`.pms.yml` `PLAN.md` `timeline.md` `sessions.md` `HANDOVER.md`（含各子目录下的）
- 本地改动说明：`CHANGES.local.md`

这些是开发过程管理文件，不是给协作者看的产品/代码。`.git/info/exclude` 只对这个 clone 生效、不随仓库分发。

⚠️ ignore/exclude 只对**未跟踪**文件生效——这些文件已 `git rm --cached` 移出索引，规则才接管。历史里的旧版本清不掉（要 rewrite + force push）。

---

## 五、开发前必跑

```bash
# 环境
uv sync                                    # 按 uv.lock 装依赖

# 测试基线（改任何代码前后都跑）
.venv/Scripts/python.exe -m pytest tests/ products/miniapp/mvp/tests/ -q
                                           # → 305 passed

# 起服务（注意清代理，否则 dial tcp 127.0.0.1:7897 refused）
unset HTTP_PROXY HTTPS_PROXY http_proxy https_proxy ALL_PROXY all_proxy
.venv/Scripts/python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8100
```

改过代码后必须杀旧进程再起，否则看到的是旧代码在答。
