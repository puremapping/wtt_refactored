# Orchestrator s4 → s5 交接（2026-12-28）

## 0. 接手者第一个任务（最重要）
**与人一起定「整体项目推进路线」**。不预先派 coder、不预先改代码；把下面 §3 的 backlog 摊给人，用选择题/任务书逐项拍板，每次任务书都过启动门（人显式批准后才落 `dispatches/` 并派 coder）。

## 1. 当前状态快照
- **远端**：`origin/main = d89026f`（PR #26 squash 合并，2026-12-28 07:26Z）；`gh pr list --state open` 与 `gh issue list --state open` 均为空；外部 PR #25 已关闭（作者 weige881 弃坑，实现由本机完成）。**远端干净、0 未合 PR、0 未关 Issue。**
- **本地**：当前分支 `feat/012-g4-implement` 已推送并与远端同名分支跟踪，跟踪文件干净；`main` 本地分支仍在旧提交（未切回、未 pull，需要时再同步）。未跟踪的本地过程档案保留：`sessions.md`、`project-plan.md`、`.opencode/`、`.specify/`、`handovers/`、`inbox/`、`outbox/`、`docs/research/*-brief.md` 及若干旧 `EXT-*.md`/`PR-*-review.md`——**这些有意不入库，勿混入代码提交**。
- **本地演示服务**：8010 端口常驻 PID 29880（无窗口 `CREATE_NO_WINDOW`，PPID 已退出），加载主工作区 `feat/012-g4-implement` 代码 + `web/dist`（U-05 最新构建），演示库隔离在 `C:\Users\mengzhe\AppData\Local\Temp\opencode\g4-local-demo\wtt-demo.db`（成都 103 景区、25 条离线证据、演示账号 `demo014@example.invalid` / `test-pass-1234`、预置 5 站行程）。主工作区 `data/wtt.db` 不存在。用户已在此环境完成 G4 验收并回复「验收通过」。
- **宪法**：`.specify/memory/constitution.md` 已由人批准升级 **v1.1.0**（2026-12-27）：II 允许 AI 理解类功能用 LLM 语义抽取 + 代码硬校验与用户确认门禁；IV 三层测试与验收，**CI 离线 / 真实模型联调与人工验收必须真模型、隔离库、报明成本获批**；关口 6 须附真实模型验收证据或人批豁免。
- **凭证长期授权**：用户 2026-12-27「永久批准挪用」隔壁 `D:\fs\workspace\projects\wtt_refactored\.env` 的 `GLM_API_KEY` 供本项目真实模型联调/人工验收；已一次性只补缺写入本仓库 gitignored `.env`（只改空 `GLM_API_KEY=` 行，其它键未动），此后只读本仓库 `.env`、不再跨目录读文件，严禁任何密钥值入 git/日志/报告/回报。`.env` 中 `GLM_MODEL=glm-4-flash`；`/api/stats` `chat_configured=true`。
- **已合并进 main 的本轮成果（PR #26，`f11d791` → `d89026f`，51 文件）**：
  - G4 前端（基于 PR #25 参考基线）：对话卡片、行程时间线与离线地图/图片槽、动机卡「卡片即对话」确认后自动发 `/api/chat`（02B 补 GET 10 秒超时与失败重试）；右栏两面板默认展开；无 `unpkg.com`，Leaflet 1.9.4 本地异步分包 gzip 42.57 KiB。
  - 后端 T-G4-02D：`app/services/conversation/profile.py`/`corrections.py` 加 `_confirmed_primary` 内部锚点（存 `conv.profile` 下划线键，对外 `public_profile` 过滤），用户确认过的 `primary` 不被模型自动抽取覆盖；表结构与 OpenAPI 零改。
  - 后端 T-G4-03：`app/services/itinerary.py`/`app/routers/itinerary.py` 的 `/api/itinerary/modify` 响应补 `city`（仅取当前有效行程 `cur.get("city")`，不借画像；无上下文降 `""`），OpenAPI baseline additive。
  - U-01~U-05：`web-classic/` 声明暂时归档（目录与 23 源码零动）；全站 7 入口统一纸色深绿 token（`:root` 单点定义，沿用 `DESIGN-g4-ui-draft.md:92-104` 量化色板）；`pnpm build`、Node 129/129、契约 14/14、干净环境全量 pytest 2053 passed；WCAG 最低 4.94:1。
  - 验收证据：`specs/012-generative-ui/validation-evidence.md`（含 02 原包真模型调用 8 次超批准 4 次如实留档、02C 非全绿与干净环境复证、U-01~U-05 结果）；`specs/010-memory-candidates/validation-evidence.md:135-155`（010 真模型人工验收）。

## 2. 用户明确偏好与硬约束（必须延续）
1. **人工验收一律不预设**：不给预设台词、预设操作步骤、预设预期结果，也不替用户选「先说什么话再点哪里」；只把真实环境就绪、把待测能力说清楚，用户自行操作，事后按库与日志如实查证解释。用户 2026-12-28 明确批评并定为长期约束，已写入 `sessions.md` 顶部。
2. **AI 应用测试要用真模型**：不得拿种子/mock 替代模型能力的人工验收；CI 默认自动化仍离线零真调用。
3. **启动门**：新任务书先给人看、停下等明确批准才落 `dispatches/` 并派 coder；任务书改动要重新批准。已批未做的包才可续。
4. **拆包与超时**：单包 ≤15 分钟、写域不重叠、验收命令链短；本次曾因把实现+离线回归+真模型验收塞进一个「≤15 分钟」包导致 coder 严重超时并真模型调用 8/4 超预算，拆成 02A/02B/02C 才收口。严守时间上限、到点停止如实回报、不反复诊断、不追认超预算。
5. **回报口语化**：结论先行、白话、证据给指针不粘日志/代码全文；「白话翻译」触发语仅纯翻译不推进；正常回报「结论 → 证据路径 → 建议下一步」三行思想，不自行套槽位。
6. **权限与 git**：orchestrator 不写代码、不跑构建测试；shell 常收紧到仅 git 只读/`git add`/`git commit`/`git push`/`gh`，构建/起服务派 coder；git 写命令单条直跑、禁 `cd &&`/`;` 链；`git add` 只列明确路径、禁 `-A`/`-u`/`.`；不自行 merge 到 main、不 force push；commit/push/gh 写走 ask 弹窗；**自己开的 PR 不能自我 approve，须用户手动合并**（PR #26 即如此）。reviewer 常无 shell，写域独立验证有限，须声明限制。
7. **防闪窗**：起 uvicorn/python 常驻后台必须 `creationflags=CREATE_NO_WINDOW(0x08000000) | CREATE_NEW_PROCESS_GROUP(0x00000200)`，严禁裸 `DETACHED_PROCESS`（会弹 Windows Terminal 标题为 python.exe 的闪窗）、`os.execv`、`cmd /c start`、`wt.exe`；Temp 下 `start-uvicorn-with-env.py` 与 `start_detached.py` 已排雷。用户曾受此困扰，勿再触发。

## 3. 待定整体推进路线与 backlog（第一个任务opo 讨论这些）
1. **后端「模型说了但系统没做」缺口（用户验收实测，优先级建议最高）**：
   - 对话停在「好的，我会为你生成一个成都的休闲行程。稍等一下。」再无下文：模型只返回文本、未下 `itinerary`/`proposal`/`action_error`，前端 `app.js:323,337,458-464` 只渲染文字、无后续动作（会话 `1f78d820c446` 实证）。
   - D 步「把成都武侯祠移到最后」未弹确认按钮：`app/services/conversation/policies.py:96-101,151-158` 的 `_should_allow_propose` 关键词表不含「移/挪/最后/放到」，propose 工具调用被过滤；模型同时有正文回复故不重问；`/api/itinerary/modify` 0 次命中。附带：`reorder` 后端仅重跑 TSP 不认 target；`remove/replace` 前端 `g4-cards.js:292-293` 要求站名全名精确匹配。
   - 两起同属「模型自然语言承诺但系统未执行也未提示未执行」，需人定修法（后端补生成/补失败提示/提示词约束/前端识别，范围与写域待拍）。
2. **前端混乱整理（只读审查已出，人拍「先不改，记 backlog」）**：reviewer `ses_d4566e8acffeBwTuR1rYCG6fUd` 结论「轻度混乱、无新旧两套 JS 渲染并存」：2 严重（重试 host 堆叠可重复发消息 `app.js:419-421,270-274,359`+`g4-cards.js:143-156`；清单 GET 非超时错误被吞并清 expired `app.js:308-318`+`known-info.js:327-341`）、4 中等（confirmedPrimary 两真相源撤回后不重弹卡、忙碌/过期守卫散约 7 处且 `loadHistory` 缺 busy 守卫、超时错误处理多套风格、提案失败残留无按钮旧卡）、3 轻微（CSS token 三处定义、后续动作判定两处重复、`#profile`/`ready` 多写入点）。建议 02E（只修 2 严重，≤10 分钟）/ 02F（整理，≤15 分钟）。
3. **U-05 非阻塞视觉残留**：`known-info.css:82` 蓝色 hover、`evidence.css` 旧蓝与 12 处 `#6b7280`、`discover.css:4-10` 独立 `:root`、`style.css:155` 输入边界声明与 `:190` 禁用态透明度、`admin.html` 中性灰 `#777/#888/#999`、`memory-panel.css` 缺 `:focus-visible`。若要「全站零蓝/全站 WCAG 全覆盖」需另立授权包。
4. **前端版本管理原则（已讲给人，未全部落地）**：版本用 git 管、产物用构建管、视觉用 token 管，不靠复制目录；`web-classic/` 已声明归档但目录仍保留，是否将来移出历史区由人定。
5. **记忆家人词首轮漏抓**：「带我爸妈」首轮未归入 `companions`，强调后二轮成功；人拍「先记账收口」，未改代码；后续可评估 LLM 语义抽取候选或补强抽取规则（宪法 v1.1.0 II 已允许 LLM 抽取）。
6. **G3-011 / 机构智能体上下文方向**：`docs/research/scoped-memory-reading-brief.md` 为未提交的启动门简报（含后续授权透传给机构智能体 `context` 方向），未启动，需人决定是否立项。
7. **G4 真实底图/图片未接**：设计如此（默认零外联）；真实瓦片许可与坐标系（库内 GCJ-02，`app/core/db.py`）、真实作品清单与费用仍需独立审批；`docs/research/g4-external-taskbooks-brief.md` 等未跟踪草稿仅供参考。
8. **本地台账/过程文件处置**：`sessions.md`、`project-plan.md`、`.opencode/`、`.specify/`、`handovers/`、`inbox/`、`outbox/`、旧 `EXT-*.md`/`PR-*-review.md` 等未跟踪文件始终未入库，明确属本地治理档案，勿误加进未来代码 PR。

## 4. 证据与材料索引
- 台账：`sessions.md`（含 2026-12-27/28 全部决策、验收与超时教训，第一手脉络）；宪法 `.specify/memory/constitution.md`（v1.1.0）。
- 验收证据：`specs/012-generative-ui/validation-evidence.md`、`specs/010-memory-candidates/validation-evidence.md`。
- 任务书：`specs/012-generative-ui/dispatches/`（`T-G4-*`、`U-01~U-05`、`PR-23/24/25-review.md`、`EXT-21/22.md`）。
- 设计草案：`docs/design/DESIGN-g4-ui-draft.md`、`DESIGN-g4-map-images-draft.md`；参考资料包 `docs/research/x-collection-genui-frontend-design-2026-12-26.md`。
- 演示服务与日志：`C:\Users\mengzhe\AppData\Local\Temp\opencode\`（`uvicorn-g4-local-8010.log`、`g4-local-8010-*.json`、`pytest-clean-*`、`tg402c-*`、`U-05-*`）。
- 本交接对应会话：`ses_d4efd0c5affdM5F0AtAotvzSzC`（orchestrator s4）。

## 5. 给接手者的提醒
- 不要因为「远端干净」就自行开新任务：当前阶段是**先定路线**，等人对 §3 逐项拍板。
- 重启 8010 或手工验收前先确认服务与演示库现状；用户已验收通过，别擅自清理或重配 `.env`。
- 任何人批任务书仍按 §2 的启动门与超时纪律执行，特别防止再次超真模型调用预算。
