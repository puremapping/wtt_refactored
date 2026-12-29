# wtt_refactored_devprojectsystem — orchestrator 交接 s2

- **日期**：2026-12-25
- **项目**：wtt_refactored_devprojectsystem
- **agent**：orchestrator（主调度；新会话请先确认实际选中的 agent 是 orchestrator）
- **会话序号**：s2（接 s1；s1 在 `handovers/wtt_refactored_devprojectsystem-orchestrator-s1.md`，只作 004 前期背景）
- **交接类型**：session 级
- **事实源指针**：进度看 `specs/004-dialogue-guidance-eval/tasks.md`（31/31）、`specs/005-known-info-list/tasks.md`（19/19）、`sessions.md`（本会话全量台账，顶部为最新）；本文件只装「不看就会踩的坑」与决策，不复制 spec/tasks 全文。

---

## ① 一句话现状

004（对话引导策略与离线评估）与 005（已获知信息清单 可读可纠正）**全部完成并本地提交**；真实 GLM 加量测试暴露的 4 组问题（B1–B4 旧值复活、C1 守卫 clear/解禁、C2 guided 覆盖清单与候选兜底、C3 排行程生成意图）**全部修复、reviewer 验收通过、已提交**。当前 HEAD `5e4f7b4`，分支 `parent/dialogue-guidance-eval`，**6 个本地提交均未 push**，工作区只剩流程/脚手架/台账/调研等豁免 untracked。主线下一站 **G2 第 1 个特性「城市官方数据包标准与示范城市接入」**：需求草案已给用户，**等用户跑 `/speckit.specify`**（预期编号 006）。

## ② 已验证事实（本会话，最新）

| 项 | 结果 |
|---|---|
| 最新全量离线回归 | **1232 passed**（C3 时；`tests/ tests/ products/miniapp/mvp/tests/ -o addopts="" -q`） |
| 前端 walks | `node --test web/tests/walks.test.js` → 16 passed |
| 契约 | `test_openapi_contract.py` + `test_frontend_contract.py` → 14 passed |
| `data/wtt.db` | 全程不存在（`data/` 仅 `raw/`） |
| 004 tasks | 31/31（T028–T031 Polish 已勾，reviewer 通过） |
| 005 tasks | 19/19（reviewer 通过） |

**本地提交（均未 push）**：
- `244c4f2` feat(004) 对话引导策略库与离线模拟评估（49 文件）
- `12081a7` feat(005) 已获知信息清单（可读、可纠正）（39 文件）
- `40f4d4f` fix(005) 真实 GLM 纠正后旧值复活：B1 墓碑 + B2 守卫 + B3 prompt + B4 字段隔离
- `a95ec3a` docs: 真实 GLM 加量测试证据（R1 005 多场景、R2 004 有限对照）
- `d2c4aed` fix(005/004) C1 clear/解禁边界 + C2 guided 覆盖清单与候选兜底
- `5e4f7b4` fix(004) C3 `_is_generate_intent` 支持「排行程」

**真实 GLM 证据**（共享凭证、仅进程内注入、隔离库、密钥零泄漏）：
- 005：`specs/005-known-info-list/validation-evidence.md` §8（REAL-GLM-005，4 次，旧值复活）、§9（B3 修复后 6 次，9 DIFF 全消、49 PASS）、§10（R1 10 剧本 41 次，258 PASS / 0 FAIL / 2 DIFF → 后由 C1 修复 S04/S10）
- 004：`specs/004-dialogue-guidance-eval/real-glm-evidence.md`（R2 4 persona × 2 策略 × 2 轮 = 34 次；严格口径 0 违规；宽松口径 guided 仍有 1 次开放目的地追问；后由 C2 修）
- 临时原始产物：`C:/Users/mengzhe/AppData/Local/Temp/opencode/{real-glm-005,fix-a,fix-b3,real-glm-expand-005,real-glm-expand-004,fix-c1,polish-005,...}`

**本会话完成的修复链**：
- **B1–B4**（005）：`conv.profile["_void"]` 墓碑（ASCII 转义、`void_entries()` 解码、跨次去重）→ `correction_guard.py` 纯函数守卫（在 `orchestrator.py` 证据过滤后、`_merge_profile` 前；`_` 键剥离、`clear` 处理、解禁边界、`origin` 证据）→ `prompts.py` 抽取 prompt 只送 `public_profile` + 失效值声明 → B4 按 `num`/`text` 字段域 + 就近旧值隔离替换。
- **C1**（005）：`clear` 只作废被清旧值（不再整字段封禁新值）；无撤回标记的后续分句（如「从天津出发」）不连坐；3 处旧断言按授权更新为「旧值不复活+新值可写入」加强断言。
- **C2**（004 guided）：`guidance.py` 覆盖清单识别改为「触发词起点 → 下一询问分句/句末标点」+ 候选守卫 `_CANDIDATE_STRUCTURE_RE`（含 可选/二选一/二挑一/候选/选择/挑选/还是/或者/推荐/可以选/选项）；`offer_city_candidates` 收紧兜底；`_pure_destination_fallback` 对 `confirm_and_propose` 保留确认话术并拼城市候选。**004 既有测试与 baseline 零改动**。
- **C3**（004）：`policies.py::_is_generate_intent` 函数体内 +10 行（`排\s*[个下]?\s*行程单?` 且排除疑问句特征）；不放宽成裸「排」。

## ③ 未完成 / 待人工

- **G2 #1 尚未起 spec**：需求草案已在会话给用户（`/speckit.specify` 一行命令），等用户执行；特性编号预期 `006`。`.specify/feature.json` 仍指向 `specs/005-known-info-list`。
- **未 push**：6 个本地提交均未推送，未开 PR（用户明确「先不推」；要 push 必须人工明确批准）。
- **已知非阻塞 backlog**（均如实记档、未修）：
  1. D4 `renderProfile` 未转义：`app/static/app.js:146-172` 与 `web/src/app.js` 两条路径（既有问题）。
  2. `test_frontend_contract.py` 的 dist 断言在未 build 环境 `pytest.skip`（CI 应先 `pnpm build`）。
  3. `known_info` 200 OpenAPI schema 为 `{}`（未声明 `response_model`）。
  4. B4/C1 残留：`num` 域合并 `hours`/`primary_intensity`，数值字段间可能连坐；含数字汉字地名（如「三亚」）可能多判 `num` 域（偏保守）。
  5. C2 已知边界：纯覆盖声明本身含「或者/推荐/可以选/选项/还是」时保守不剥离；`只覆盖/仅覆盖` 未入触发词；两处 docstring 滞后（`_strip_coverage_clauses`、`enforce_guidance`）。
  6. C3 已知边界：带「吗/？」的「排行程」请求仍不触发（与既有 `安排/排个` 无条件匹配口径不同）；排除词整句匹配的极端句误排。
  7. 004 门禁 `pollution.field_pollution_rate` 红灯（分母效应 + 共享假目标固定假污染，T032 已验收）→ 待人工规格复核 `data-model.md` §7.3/§8.1，**不得私改阈值/口径**。
- **豁免 untracked 仍在工作区**（未提交，按 004/005 惯例排除）：`.opencode/`、`.specify/`、`docs/research/`（2 份新报告）、`handovers/`、`project-plan.md`、`sessions.md`、`specs/003-external-agent-testbench/`。`project-plan.md` 是否入库由人定（当前未纳入 git）。

## ④ 已定决策与流程约束（新会话必读，防踩坑）

### 权限与工具（本环境实测）
- **文件写白名单**：`sessions.md`、`specs/*/dispatches/*.md`、`specs/*/tasks.md`、`handovers/*.md`。
  - `project-plan.md` 首次 edit 被硬拒（`permission.rejected: edit`），用户说「重试写入」后成功 → 根级文档可能需重试或用户批准；不要自行绕路派 coder 写人属文件。
  - `specs/005-known-info-list/spec.md`、`checklists/`、`.specify/feature.json` 在用户跑 `/speckit.specify` 后首次写入曾拒、重试成功（特性目录内文档可写）。
- **shell 白名单**：仅 `ctx_probe.py` 与 git 查询/推拉/`gh pr`；**不能跑 pytest/pnpm/脚本**（派 coder）。
  - **git 写命令必须单条直跑**，禁止 `&&`/`;` 链（会落 `shell * deny` 硬拒）。
  - **`git commit` 多条 `-m` 含中文标点/引号会被 shell 扫描器判 `invalid-structure` 拒绝** → 用**单条简短 `-m`**（本会话多次验证）。
  - `git ls-files` 被拒；`git status --porcelain -uall`、`git diff --name-only`、`git diff -- <path>`、`git log --oneline -N` 可用。
- **子代理白名单**：只能派 `coder`/`reviewer`/`researcher`；不得派生其他 agent，也不许子代理再派生。coder 不 commit/push；reviewer 只读且**无 shell**（不能跑 pytest/git）。
- **启动门**：任务书先给人看 → 等**明确**「批准/可以开始/同意/都批准」（针对已展示任务书）→ 才写 `dispatches/` 并派 coder。**「你把关」「继续推进」不算对任务书的批准**（本会话已向用户说明并坚持）。reviewer 通过后 orchestrator 才勾 `tasks.md [X]`；免审只认任务书上人工标的 `免审`。
- **执行模式**：流水线模式（用户开启）；写域不重叠可并行派 coder；依赖链（B1→B2→B3、R1→R2、C1/C2 后 C3）串行。每批完成后 reviewer 只读验收，打回最多两轮；两轮不过**停手上报人工**（C2 就走到第 3 轮且由用户裁决「A」破例）。
- **子代理「只读一句就结束」故障**：本会话多次出现 coder/reviewer 只输出「我先读文件」就结束回合（回合被截断）。**续接同一 sessionID 并加强制指令**（禁止只读/只表态，先写测试确认失败再实现、每文件写完立即跑测试、最后只回报一次）后成功；不要马上换新 session，也不要反复盲试。
- **MCP 抖动**：magpie MCP 曾下线/恢复；其在线时 reviewer 曾报 `structural_tag grammar ... HTTP 400`，下线后恢复。遇同类报错不要循环重试，停下报告或等环境变化。
- **真实外部服务**：须单独批准、明确调用上限与成本；本会话用户给了共享凭证 `D:\fs\workspace\projects\wtt_refactored\.env`（`GLM_API_KEY`、`GLM_MODEL=glm-4-flash`、`SECRET_KEY` 等），**只进程内注入、绝不写进仓库/日志/回报/脚本**；隔离库临时目录 + `sqlite3.connect` 路径守卫；**绝不创建/改动真实 `data/wtt.db`**；密钥扫描 `leak_hits=[]`；失败即停、单次重试≤1、禁用 `glm-4.7`；用户说「额度不够跟我说」。
- **Orchestrator 自检**：每批 coder 回报后先自己 `git status --porcelain -uall` / `git diff --name-only` 核实写域再派 reviewer；reviewer 只做静态核码（无 shell），动态测试数字采信 coder 日志。
- **Speckit 脚本**：`.specify/extensions.yml` 不存在（无 hooks）；`setup-*.ps1`/`resolve-template.ps1` 我的 shell 不能跑 → 手动按 `.specify/feature.json` + 同版本 004/005 文档结构对齐。`/speckit.*` 命令体由用户在 TUI 触发（注入为 user message），本会话 005 的 specify/plan/tasks 由 orchestrator 直接执行命令体产出（spec.md 写入曾需重试放行）。

### 内容/产品决策
- `/api/me/profile` 是登录账号资料（`users.nickname/avatar_url/city/bio`），**不是**旅行会话画像，不复用为清单纠正通道。
- 会话纠正走 `POST /api/session/{sid}/corrections`（结构化、零 LLM、白名单/校验/批次原子/归属隔离）；自然语言 `/api/chat` 纠正作为既有能力保留；不建表、不迁移、不做 G3 长期记忆。
- OpenAPI baseline 有意 additive 两条路径（`GET /api/session/{sid}/known-info`、`POST /api/session/{sid}/corrections`）；`/api/chat` 9 字段零变化；7 入口与 `assets/` 未改名。
- 不修改 `_merge_profile` 聊天抽取语义（标量清空只在纠正服务显式 pop；B2/C1 守卫只过滤 `new_profile`）；不改 004 `policies.py` 除 `_is_generate_intent` 外的函数；不改 guidance/门禁阈值。
- `.gitignore` 三行（`build/`、`dist/`、`*.log`）已经人工授权保留并随 004 提交。
- `D:\c\...` 误路径残留（T032 的 Git Bash `/c/...` 映射）用户明确**不删**（仓库外，无害）。
- `project-plan.md` 已更新 004/005 状态、调研结论表 +2 行（开源编排、文旅政务部署协议）、待派调研备忘标记完成；文件仍未纳入 git。
- 本会话用户偏好：小白、要「傻瓜报告」/通俗语言；喜欢高效并行；要求如实记录差异、不掩盖、不放宽守卫/阈值迎合模型；每次提交都要先批（本会话未 push 过）。

## ⑤ 已排除的路（防重走）

1. 不把 `/api/me/profile` 当会话画像纠正通道（账号 vs 会话两个实体）。
2. 不用纯自然语言 `/api/chat` 作为唯一清单纠正通道（非确定、有 LLM 成本、无法 100% 校验/越权拒绝）。
3. 不改 `_merge_profile` 语义；不把 `clear` 当整字段永久封禁（C1 已改为只作废旧值）。
4. 不靠固定「收尾词」吃覆盖清单（C2 前两轮打地鼠后改为触发词起点 → 询问分句边界 + 候选守卫）。
5. 不改 004 既有测试断言/门禁阈值/`baseline` 行为来让 guided 变绿；C3 不改 `policies.py` 其他函数、不放宽成裸「排」。
6. 不自行 push、不自行 merge、不 force push/reset --hard/git clean。
7. 不把真实 GLM 默认塞进测试/CLI（默认 `scripted_logic` 离线；真实调用单独批准、限额、隔离）。
8. 不整体替换编排为 LangGraph、不采用自主循环/自动工具执行/模型 handoff 接管（调研结论，同 s1）。

## ⑥ 下一步（按执行顺序）

1. **等用户跑 `/speckit.specify` 开 G2 #1**「城市官方数据包标准与示范城市接入」（需求草案已给；预期 `specs/006-...`）。用户注入命令体后按 005 流程执行 specify → plan → tasks（无 extensions 钩子、手动解析路径、对齐 004/005 模板；写 `spec.md/checklists/feature.json` 若被拒让用户批准或「重试写入」）。
2. `tasks.md` 出来后：给用户看任务书 → 批准后落 `dispatches/` → 并行派 coder（写域不重叠）→ reviewer 只读 → 勾 `[X]`。体量超 15 分钟/跨模块/多命令链必拆小包。
3. 如用户要 push/开 PR：人工明确批准后单条 `git push`（白名单允许、ask 弹窗），或 `gh pr`；当前 6 个提交未推。
4. 可选 backlog 修复（见 ③）：D4 转义（两条路径）、CI 先 build、C2/C3 已知边界、门禁 §7.3/§8.1 规格复核。
5. `project-plan.md` 是否入库、`sessions.md`/`handovers/` 等豁免文件去向由人工定。

## ⑦ 待接任方决策

- 是否 `push` / 开 PR（当前 `parent/dialogue-guidance-eval` 领先远端 6 个提交，用户一直说先不推）。
- G2 #1 的示范城市选哪个、数据包格式（由 `/speckit.specify` + clarify/plan 定；`data/raw/chengdu_attractions.csv` 现成可参考）。
- 是否修 backlog 里 D4 转义 / 004 门禁规格复核 / 其他已知边界。

## 附录 A：索引

- 004：`specs/004-dialogue-guidance-eval/{spec,plan,tasks,research,data-model,quickstart,validation-evidence,real-glm-evidence}.md`、`contracts/`、`dispatches/`（含 `FIX-C2-guided-real-patterns.md`、`FIX-C3-generate-intent-pai.md`、`REAL-GLM-EXPAND-R2.md`）
- 005：`specs/005-known-info-list/{spec,plan,tasks,research,data-model,quickstart,validation-evidence}.md`、`contracts/known-info-contracts.md`、`dispatches/`（BE-1/BE-2/FE-1/FE-2/POLISH-005/REAL-GLM-005/REAL-GLM-EXPAND-R1/FIX-A/FIX-B1–B4/FIX-C1/FIX-C3…）
- 台账：`sessions.md`（顶部最新，含全部 sessionID 与每轮回报）
- 路线图：`project-plan.md`（G1→G4；当前在 G2 起点）
- 调研：`docs/research/` 6 份（含本会话 2 份新报告）
- 临时证据：`C:/Users/mengzhe/AppData/Local/Temp/opencode/` 下多个目录（见 ②）

## 附录 B：新会话开工提示（可直接复制）

```text
继续 wtt_refactored_devprojectsystem。先读 handovers/wtt_refactored_devprojectsystem-orchestrator-s2.md、sessions.md 顶部、project-plan.md 的 G2 段。
现状：004（31/31）与 005（19/19）完成；真实 GLM 修复 B1–B4、C1–C3 全部 reviewer 通过并提交；HEAD 5e4f7b4（parent/dialogue-guidance-eval），6 个本地提交未 push，工作区只剩豁免 untracked；最新全量 1232 passed、walks 16、契约 14、data/wtt.db 不存在。
主线下一步：G2 第 1 个特性「城市官方数据包标准与示范城市接入」，等用户跑 /speckit.specify（预期 006）。
硬规矩：启动门（任务书先给人看、等明确批准才派 coder）；shell 只给 git 查询/推拉与 ctx_probe，git 写命令单条直跑；git commit 用单条简短 -m；不能跑 pytest（派 coder）；真实 GLM 共享凭证仅进程内注入、隔离库、不碰 data/wtt.db、密钥零泄漏；未 push 不要自行 push。
```
